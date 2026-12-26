"""The page on other PCs of the home network: off until the switch in the page's top bar turns it on.

The program itself listens on 127.0.0.1 only. While this is on it also listens on this PC's own home-network addresses
(10.x, 172.16-31.x, 192.168.x, 100.64-127.x), never on all addresses, and only for looking: view_only() makes a handler
that answers GET and refuses everything else, whatever the request says about itself. So a request made by hand on
another PC, with "127.0.0.1" written into it, changes nothing either. Requests from outside those networks are dropped.

Every CHECK_S the addresses are looked at again, so the page comes back after the router gave this PC another address,
after sleep, or when the network was not up yet as the program started. There is no password: who is on the network can look.
"""
import json
import os
import socket
import socketserver
import sys
import threading

CHECK_S = 15
READ_S = 30             # a visitor that says nothing is let go of
BODY_MAX = 65536        # what is read of a refused request, so that the answer reaches the page
REFUSED = "this page is view only here: change it on the PC that runs the monitor"


def private(ip):
    """True for an IPv4 address of a home network or a private one between PCs (100.64-127.x)."""
    try:
        a, b, c, d = (int(n) for n in str(ip).split("."))
    except ValueError:
        return False
    if not all(0 <= n <= 255 for n in (a, b, c, d)):
        return False
    return a == 10 or (a == 172 and 16 <= b <= 31) or (a == 192 and b == 168) or (a == 100 and 64 <= b <= 127)


def addresses():
    """This PC's home-network addresses, the one it reaches other networks with first."""
    found = []
    try:        # nothing is sent: connecting a UDP socket only picks the address that would be used
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))
            found.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        found += sorted(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    return [ip for ip in dict.fromkeys(found) if private(ip)]


def view_only(handler, hosts):
    """The page's handler for other PCs: GET only, and only under a name in hosts() (another site's name pointed at this
    PC must not read the page)."""
    class ViewOnly(handler):
        view_only = True
        timeout = READ_S

        def parse_request(self):
            if not super().parse_request():
                return False
            if (self.headers.get("Host") or "").lower() not in hosts():
                self.send(403, {"error": "open the page with the address the monitor shows"})
                return False
            if self.command != "GET":
                try:
                    length = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    length = 0
                if length > 0:
                    self.rfile.read(min(length, BODY_MAX))
                self.send(403, {"error": REFUSED})
                return False
            return True

    return ViewOnly


class Lan:
    """The switch, kept in a file per port, and the listeners behind it. server: the program's HTTP server class."""

    def __init__(self, port, handler, server, store, find=addresses, allowed=private, name=None):
        self.port, self.store, self.find = port, store, find
        self.name = (socket.gethostname() if name is None else name).lower()
        self.handler = view_only(handler, self.hosts)

        class Server(server):
            daemon_threads = True

            def server_bind(self):      # (HTTPServer's own asks DNS for the address's name, up to 5 s, and nothing uses it)
                socketserver.TCPServer.server_bind(self)
                self.server_name, self.server_port = self.server_address[:2]

            def verify_request(self, request, client_address):
                return allowed(client_address[0])

            def handle_error(self, request, client_address):
                if not isinstance(sys.exc_info()[1], OSError):      # (a visitor left while the page loaded)
                    super().handle_error(request, client_address)

        self.server = Server
        self.lock = threading.RLock()
        self.open = {}          # {address: its server}
        self.errors = {}        # {address: why it could not be opened}
        self.found = []
        self.on = port in self._read()
        self.running = False
        self.wake = threading.Event()

    # ---------------------------------------------------------------- the setting
    def _read(self):
        """The ports it is on for: a second copy on another port, for a try-out, does not open by itself."""
        try:
            with open(self.store, encoding="utf-8") as f:
                ports = json.load(f)["on"]
            return [p for p in ports if isinstance(p, int)]
        except (OSError, ValueError, KeyError, TypeError):
            return []

    def change(self, body):
        """{"on": true | false} from the page. ValueError for anything else, OSError when it cannot be kept."""
        on = body.get("on") if isinstance(body, dict) else None
        if not isinstance(on, bool):
            raise ValueError("on must be true or false")
        with self.lock:
            ports = sorted(set(self._read()) - {self.port} | ({self.port} if on else set()))
            os.makedirs(os.path.dirname(self.store) or ".", exist_ok=True)
            tmp = self.store + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"on": ports}, f)
            os.replace(tmp, self.store)
            self.on = on
            self.look()
        return self.report()

    # ---------------------------------------------------------------- the listeners
    def hosts(self):
        """What a browser may call this PC: its open addresses, or its name."""
        names = list(self.open) + [self.name, self.name + ".local"]
        return {"%s:%d" % (n, self.port) for n in names} | (set(names) if self.port == 80 else set())

    def _answers(self, ip):
        try:
            with socket.create_connection((ip, self.port), timeout=1):
                return True
        except OSError:
            return False

    def _close(self, ip):
        httpd = self.open[ip]
        httpd.shutdown()
        httpd.server_close()
        del self.open[ip]       # (last: hosts() still knows the address for a request under way)

    def look(self):
        """Opens and closes listeners so that they match the switch and the addresses this PC has now."""
        with self.lock:
            self.found = self.find() if self.on and self.running else []
            for ip in list(self.open):
                if ip not in self.found or not self._answers(ip):   # (a listener can be dead after sleep)
                    self._close(ip)
            self.errors = {}
            for ip in self.found:
                if ip in self.open:
                    continue
                try:
                    httpd = self.server((ip, self.port), self.handler)
                except OSError as e:
                    self.errors[ip] = "port %d could not be opened on this address: %s" % (self.port, e.strerror or e)
                    continue
                self.open[ip] = httpd
                threading.Thread(target=httpd.serve_forever, args=(0.1,), daemon=True).start()

    def _loop(self, wake):
        while not wake.is_set():
            try:
                self.look()
            except Exception as e:      # the next look tries again
                print("[world monitor] other PCs: %s" % e, file=sys.stderr)
            wake.wait(CHECK_S)

    def start(self):
        """Once the program has its own port."""
        with self.lock:
            if self.running:
                return
            self.running = True
            self.wake = threading.Event()
        threading.Thread(target=self._loop, args=(self.wake,), daemon=True).start()

    def stop(self):
        """Lets go of the port, for the fresh copy of a restart."""
        with self.lock:
            self.running = False
            self.wake.set()
            for ip in list(self.open):
                self._close(ip)

    def report(self):
        """What the page shows (GET /api/lan)."""
        with self.lock:
            rows = [{"url": "http://%s:%d/" % (ip, self.port), "error": self.errors.get(ip)} for ip in self.found]
            return {"on": self.on, "addresses": rows,
                    "name": "http://%s:%d/" % (self.name, self.port) if self.open else None,
                    # what Windows Firewall calls this program
                    "program": (os.path.splitext(os.path.basename(sys.executable))[0] if getattr(sys, "frozen", False)
                                else "Python") if os.name == "nt" else None}
