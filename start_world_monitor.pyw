"""Start the World monitor and open its page: what the desktop icon runs (tools/make_desktop_shortcut.py).

    pythonw start_world_monitor.pyw [--port 8870] [--kit <kit folder>]

When the monitor already answers on the port (started by the launcher's Open World monitor, or by this icon before),
only the page is opened. Otherwise world_monitor.py is started on its own, with no console window, its output in the
kit's logs/world_monitor.log, and the page is opened once it answers. It keeps running after the page is closed, as
when the launcher starts it; the launcher's Open World monitor then finds it already running.

A problem (the port held by another program, a monitor that ends at once) is shown in a message box, with the end of
its log.
"""
import argparse
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import world_monitor_paths as paths  # noqa: E402

DEFAULT_PORT = 8870
WAIT_S = 20
TITLE = "World monitor"


def port_answers(port, timeout=0.3):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout):
            return True
    except OSError:
        return False


def is_monitor(port):
    """True when the program on the port is a World monitor (it says what it is at /api/program)."""
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/api/program" % port, timeout=3) as res:
            return "version" in json.loads(res.read())
    except Exception:
        return False


def python_for(exe=sys.executable):
    """pythonw.exe beside the Python running this (no console window for the monitor), else that Python itself."""
    folder, name = os.path.split(exe)
    if name.lower() == "python.exe" and os.path.isfile(os.path.join(folder, "pythonw.exe")):
        return os.path.join(folder, "pythonw.exe")
    return exe


def monitor_cmd(port, kit=None, exe=None):
    cmd = [python_for(exe or sys.executable), os.path.join(HERE, "world_monitor.py"), "--no-browser", "--port", str(port)]
    return cmd + (["--kit", kit] if kit else [])


def log_tail(path, start=0, lines=8):
    try:
        with open(path, "rb") as f:
            f.seek(start)
            text = f.read().decode("utf-8", errors="replace")
    except OSError:
        return ""
    return "\n".join(text.strip().splitlines()[-lines:])


def start(port=DEFAULT_PORT, kit=None, popen=subprocess.Popen, answers=port_answers, monitor=is_monitor,
          wait=WAIT_S, sleep=time.sleep, log_path=None):
    """Returns (url, None) when the page can be opened, else (None, why)."""
    url = "http://127.0.0.1:%d/" % port
    if answers(port):
        if monitor(port):
            return url, None
        return None, ("Another program is using port %d, so the World monitor cannot start there. Close it, or start "
                      "the monitor on another port (--port)." % port)
    log_path = log_path or paths.kit_file("logs", "world_monitor.log")
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    start_at = os.path.getsize(log_path) if os.path.exists(log_path) else 0
    flags = 0x00000008 | 0x00000200 | 0x08000000 if os.name == "nt" else 0   # detached, own group, no window
    with open(log_path, "ab") as log:
        try:
            proc = popen(monitor_cmd(port, kit), cwd=HERE, stdin=subprocess.DEVNULL, stdout=log,
                         stderr=subprocess.STDOUT, creationflags=flags)
        except OSError as e:
            return None, "The World monitor could not be started: %s" % e
    end = time.time() + wait
    while time.time() < end:
        if answers(port):
            return url, None
        if proc.poll() is not None:
            break
        sleep(0.25)
    tail = log_tail(log_path, start_at)
    return None, ("The World monitor did not start.%s\n\nIts log: %s" % ("\n\n" + tail if tail else "", log_path))


def show_error(text):
    if os.name == "nt":
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, TITLE, 0x10)       # MB_ICONERROR
    else:
        print(text, file=sys.stderr)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--kit", help="the XI: Forever Offline kit folder; found by itself when left out")
    args = ap.parse_args(argv)
    url, problem = start(args.port, args.kit)
    if problem:
        show_error(problem)
        return 1
    webbrowser.open(url)
    return 0


if __name__ == "__main__":
    sys.exit(main())
