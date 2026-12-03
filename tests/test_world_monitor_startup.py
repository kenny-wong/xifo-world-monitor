"""World monitor 2.1.0: the desktop icon. start_world_monitor.pyw (open the page when the monitor runs, else start it
without a console window and open the page once it answers; the port held by another program; a monitor that ends at
once), world_monitor/icon.ico (tools/make_icon.py) and what the shortcut holds (tools/make_desktop_shortcut.py), plus a
real start on a spare port.

    python tests/test_world_monitor_startup.py

No server needed. The real start needs the kit's config.json (skipped without it).
"""
import importlib.util
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))   # this project
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import world_monitor_paths as wmp  # noqa: E402
import make_desktop_shortcut as shortcut  # noqa: E402
import make_icon  # noqa: E402

spec = importlib.util.spec_from_file_location("start_world_monitor", os.path.join(ROOT, "start_world_monitor.pyw"))
sw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sw)

os.environ["XIFO_WM_NO_ADDON"] = "1"   # real starts of the monitor leave the game server's add-on alone
PNG_SIG = bytes([137, 80, 78, 71, 13, 10, 26, 10])   # every PNG file starts so
passed = failed = 0


def check(cond, label):
    global passed, failed
    if cond:
        passed += 1
    else:
        failed += 1
        print("FAIL:", label)


class Proc:
    def __init__(self, ends=False):
        self.ends = ends

    def poll(self):
        return 1 if self.ends else None


tmp = tempfile.mkdtemp(prefix="xifo-wm-startup-")
try:
    log = os.path.join(tmp, "logs", "world_monitor.log")

    print("== already running")
    started = []
    url, why = sw.start(8870, popen=lambda *a, **k: started.append(a) or Proc(), answers=lambda p: True,
                        monitor=lambda p: True, log_path=log)
    check(url == "http://127.0.0.1:8870/" and why is None and not started, "the page only: nothing started")
    url, why = sw.start(8870, popen=lambda *a, **k: started.append(a) or Proc(), answers=lambda p: True,
                        monitor=lambda p: False, log_path=log)
    check(url is None and "Another program is using port 8870" in why and not started, "another program on the port: says so")

    print("== not running: started, then the page")
    calls = []
    state = {"n": 0}

    def answers(port):
        state["n"] += 1
        return state["n"] > 3       # down at first, then up

    def popen(cmd, **kw):
        calls.append((cmd, kw))
        return Proc()

    url, why = sw.start(8871, kit=r"C:\Kit", popen=popen, answers=answers, monitor=lambda p: True, sleep=lambda s: None,
                        log_path=log)
    check(url == "http://127.0.0.1:8871/" and why is None, "it comes up: the page (%s)" % why)
    cmd, kw = calls[0]
    check(cmd[1] == os.path.join(ROOT, "world_monitor.py") and cmd[2:] == ["--no-browser", "--port", "8871", "--kit", r"C:\Kit"],
          "world_monitor.py --no-browser --port --kit (%s)" % cmd)
    check(kw["cwd"] == ROOT and kw["stdin"] == subprocess.DEVNULL, "in this folder, no input")
    if os.name == "nt":
        check(kw["creationflags"] & 0x08000000 and kw["creationflags"] & 0x00000008, "no console window, detached")

    print("== a monitor that ends at once")
    with open(log, "a", encoding="utf-8") as f:
        f.write("an older line\n")

    def popen_dies(cmd, **kw):
        kw["stdout"].write(b"Traceback: ModuleNotFoundError: No module named 'mariadb'\n")
        return Proc(ends=True)

    url, why = sw.start(8872, popen=popen_dies, answers=lambda p: False, sleep=lambda s: None, log_path=log)
    check(url is None and "did not start" in why and "mariadb" in why and "older line" not in why and log in why,
          "says so, with this start's log lines and where the log is (%s)" % why)
    url, why = sw.start(8872, popen=lambda *a, **k: (_ for _ in ()).throw(OSError("no python")), answers=lambda p: False,
                        log_path=log)
    check(url is None and "could not be started: no python" in why, "a Python that cannot be run: says so")

    print("== pythonw for no console window")
    fake = os.path.join(tmp, "py")
    os.makedirs(fake)
    for n in ("python.exe", "pythonw.exe"):
        open(os.path.join(fake, n), "w").close()
    check(sw.python_for(os.path.join(fake, "python.exe")) == os.path.join(fake, "pythonw.exe"), "python.exe: its pythonw.exe")
    check(sw.python_for(os.path.join(fake, "pythonw.exe")) == os.path.join(fake, "pythonw.exe"), "pythonw.exe: itself")
    os.remove(os.path.join(fake, "pythonw.exe"))
    check(sw.python_for(os.path.join(fake, "python.exe")) == os.path.join(fake, "python.exe"), "no pythonw.exe: python.exe")

    print("== the icons (tools/make_icon.py from art/icon-source.png)")
    with open(make_icon.ICO, "rb") as f:
        data = f.read()
    reserved, kind, count = struct.unpack("<HHH", data[:6])
    check((reserved, kind, count) == (0, 1, len(make_icon.ICO_SIZES)), "an icon file with %d images" % len(make_icon.ICO_SIZES))
    sizes = []
    for i in range(count):
        w, h, _, _, planes, bits, size, off = struct.unpack("<BBBBHHII", data[6 + 16 * i:22 + 16 * i])
        sizes.append(w or 256)
        check(data[off:off + 8] == PNG_SIG and off + size <= len(data) and bits == 32, "image %d: a 32-bit PNG" % i)
    check(sizes == list(make_icon.ICO_SIZES), "sizes %s" % sizes)
    for size in make_icon.PNG_SIZES:
        path = os.path.join(make_icon.PAGE_DIR, "icon-%d.png" % size)
        with open(path, "rb") as f:
            head = f.read(26)
        w, h, depth, ctype = struct.unpack(">IIBB", head[16:26])
        check(head[:8] == PNG_SIG and (w, h) == (size, size) and ctype == 6,
              "icon-%d.png: %d px with transparency (corners cut)" % (size, size))
    check(os.path.isfile(make_icon.SOURCE), "the source picture is kept (art/icon-source.png)")
    check(make_icon.ico([(16, b"a"), (256, b"bc")])[:6] == struct.pack("<HHH", 0, 1, 2), "ico(): its header")
    page = open(os.path.join(ROOT, "world_monitor", "index.html"), encoding="utf-8").read()
    check('href="icon-32.png"' in page and 'src="icon-128.png"' in page, "the page uses them: tab icon and header logo")

    print("== the desktop shortcut's fields")
    f = shortcut.shortcut_fields("World monitor", None, exe=os.path.join(fake, "python.exe"))
    check(f["WM_TARGET"] == os.path.join(fake, "python.exe")
          and f["WM_ARGS"] == '"%s"' % os.path.join(ROOT, "start_world_monitor.pyw"), "runs start_world_monitor.pyw (%s)" % f["WM_ARGS"])
    check(f["WM_DIR"] == ROOT and f["WM_ICON"] == make_icon.ICO and f["WM_NAME"] == "World monitor", "its folder and icon")
    f = shortcut.shortcut_fields("World monitor", r"C:\My Kit")
    check(f["WM_ARGS"].endswith(' --kit "C:\\My Kit"') and f["WM_TARGET"].lower().endswith("pythonw.exe"),
          "with a kit, quoted; pythonw.exe (%s %s)" % (f["WM_TARGET"], f["WM_ARGS"]))
    ran = []

    def run(cmd, **kw):
        ran.append((cmd, kw))
        return subprocess.CompletedProcess(cmd, 0, "C:\\Desktop\\World monitor.lnk\n", "")

    check(shortcut.run_powershell(shortcut.PS_MAKE, f, run=run) == "C:\\Desktop\\World monitor.lnk", "the path made")
    icons = os.path.join(tmp, "icons")
    src = os.path.join(tmp, "a.ico")
    with open(src, "wb") as fh:
        fh.write(b"first icon")
    first = shortcut.icon_copy(src, icons)
    check(shortcut.icon_copy(src, icons) == first and os.path.basename(first).startswith("icon-"), "the same icon: the same copy")
    with open(src, "wb") as fh:
        fh.write(b"a new icon")
    second = shortcut.icon_copy(src, icons)
    check(second != first and os.listdir(icons) == [os.path.basename(second)],
          "a changed icon: a new file name (Explorer reads it afresh), the old copy removed")
    check(ran[0][1]["env"]["WM_ARGS"] == f["WM_ARGS"] and "$env:WM_TARGET" in ran[0][0][-1], "paths go in as variables")

    print("== a real start on a spare port")
    if not os.path.exists(wmp.kit_file("config.json")):
        print("  (no config.json in the kit: skipped)")
    else:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        url, why = sw.start(port, wait=30)
        try:
            check(url and why is None, "started (%s)" % why)
            with urllib.request.urlopen(url, timeout=5) as res:
                check(b"XIFO World Monitor" in res.read(), "its page comes up")
            url2, why2 = sw.start(port)
            check(url2 == url and why2 is None, "the icon again: the same monitor, nothing new")
        finally:
            try:
                import json
                with urllib.request.urlopen(url + "api/program", timeout=5) as res:
                    pid = json.loads(res.read())["pid"]
                if os.name == "nt":
                    subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)
                else:
                    os.kill(pid, 9)
            except Exception:
                pass
        time.sleep(0.5)
        check(not sw.port_answers(port), "  stopped again")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
