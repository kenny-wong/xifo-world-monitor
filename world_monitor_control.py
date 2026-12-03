"""World monitor: start and stop the server from the Server tab (2026-12-03).

Start runs the launcher's own start for a world without its window, launcher_world.py run (the database, the
rules, the five game servers, as PLAY does), started on its own so that closing the launcher or restarting this
program does not stop it. A world takes the launcher's lock, so it cannot start while the launcher window is open:
the launcher's own start is the one to use then.

Stop asks a world this program (or anyone) started to stop through its stop request file (launcher_world.py,
logs/world-stop.request): it stops as for Ctrl+C, the database too when it is the kit's own. Game servers that the
launcher window or nobody holds are stopped one by one (as the launcher does). While a real player is logged in to
the game, Stop needs to be confirmed.

The state (who holds the server, what can be done) is worked out by state() from what the caller read, so it is
tested without starting anything.
"""
import json
import os
import subprocess
import sys
import threading
import time

import launcher_core as core
import world_monitor_perf as perf

HERE = os.path.dirname(os.path.abspath(__file__))
LAUNCHER_MUTEX = "XIForeverOfflineLauncher"     # launcher_gui.pyw and launcher_world.py take it (one at a time)
STATUS_FILE = "world-status.json"               # launcher_world.py's, in logs
LOG_FILE = "world.log"
STOP_REQUEST = "world-stop.request"
WORLD_FRESH_S = 90                              # a running world writes its state every half minute


# ---------------------------------------------------------------- what is there (DOM-free, tested)
def read_world(kit):
    """launcher_world.py's last state (logs/world-status.json), or None."""
    try:
        with open(os.path.join(kit, "logs", STATUS_FILE), encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return None


def log_tail(kit, lines=3):
    """The last lines of the world's log (logs/world.log), without their time stamps."""
    try:
        with open(os.path.join(kit, "logs", LOG_FILE), "rb") as handle:
            handle.seek(0, os.SEEK_END)
            handle.seek(max(0, handle.tell() - 4096))
            text = handle.read().decode("utf-8", "replace")
    except OSError:
        return []
    out = []
    for line in text.splitlines()[-lines:]:
        parts = line.split(" ", 2)
        out.append(parts[2] if len(parts) == 3 and parts[0].count("-") == 2 else line)
    return out


def world_alive(status, now, alive):
    """True when the world's status file is from a world that runs now: starting or running, written lately, and
    its process still there (alive(pid) -> bool)."""
    if not status or status.get("state") not in ("starting", "running", "stopping"):
        return False
    if now - (status.get("updated") or 0) > WORLD_FRESH_S:
        return False
    return bool(status.get("pid")) and alive(int(status["pid"]))


def state(programs, lock_held, world, world_up, players, busy=None):
    """What the Server tab may offer. programs: {name: running} of the five game servers; lock_held: the launcher's
    lock is taken (by its window or by a world); world / world_up: the world's status and whether it runs now;
    players: real players logged in (None when unknown); busy: a start or stop this program is doing."""
    running = [n for n in core.SERVERS if programs.get(n)]
    if world_up:
        owner = "world"
    elif lock_held:
        owner = "launcher"
    elif running:
        owner = "none"
    else:
        owner = None
    out = {"owner": owner, "running": running, "players": players, "busy": busy,
           "world": {k: world.get(k) for k in ("state", "since", "problem", "pid")} if world else None}
    if busy:
        out["can_start"] = out["can_stop"] = False
        out["why_start"] = out["why_stop"] = busy
    elif owner == "launcher":
        out["can_start"] = False
        out["why_start"] = "The launcher window is open: start the server from it (PLAY), or close it first."
        out["can_stop"] = bool(running)
        out["why_stop"] = "" if running else "Nothing is running."
    else:
        all_up = len(running) == len(core.SERVERS)
        out["can_start"] = not all_up and not (owner == "world" and world.get("state") in ("starting", "stopping"))
        out["why_start"] = ("The server is running." if all_up else
                            "The world is %s." % world.get("state") if not out["can_start"] else "")
        out["can_stop"] = bool(running) or (owner == "world" and world.get("state") == "starting")
        out["why_stop"] = "" if out["can_stop"] else "Nothing is running."
    return out


# ---------------------------------------------------------------- doing it
def launcher_lock_held():
    """True when the launcher's lock is taken (its window, or a world). Windows: the named mutex, looked at without
    taking it; elsewhere: launcher_world's own check."""
    if os.name == "nt":
        import ctypes
        k32 = ctypes.windll.kernel32
        k32.OpenMutexW.restype = ctypes.c_void_p
        handle = k32.OpenMutexW(0x00100000, False, LAUNCHER_MUTEX)      # SYNCHRONIZE
        if handle:
            k32.CloseHandle(ctypes.c_void_p(handle))
            return True
        return False
    import launcher_world
    return launcher_world.world_running(HERE)


def pid_alive(pid):
    return perf.process_started(pid) is not None


def spawn_detached(cmd, cwd):
    """Starts a program that outlives this one and is not in its process tree (the launcher stops the World monitor
    with its tree). Windows: through PowerShell's Start-Process, hidden. Returns its pid, or None."""
    if os.name != "nt":
        proc = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, start_new_session=True)
        return proc.pid
    quote = lambda s: "'%s'" % str(s).replace("'", "''")  # noqa: E731
    script = "(Start-Process -FilePath %s -ArgumentList @(%s) -WorkingDirectory %s -WindowStyle Hidden -PassThru).Id" % (
        quote(cmd[0]), ", ".join(quote('"%s"' % a if " " in a else a) for a in cmd[1:]), quote(cwd))
    out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True,
                         text=True, timeout=30, creationflags=core.NO_WINDOW)
    text = (out.stdout or "").strip().splitlines()
    return int(text[-1]) if text and text[-1].strip().isdigit() else None


class Control:
    def __init__(self, kit=HERE, players=None):
        """players(): real players logged in, or None when unknown."""
        self.kit = kit
        self.players = players or (lambda: None)
        self.busy = None
        self.message = ""
        self.lock = threading.Lock()

    def report(self, server):
        programs = (server or {}).get("programs") or {}
        world = read_world(self.kit)
        up = world_alive(world, time.time(), pid_alive)
        try:
            players = self.players()
        except Exception:
            players = None
        out = state(programs, launcher_lock_held(), world, up, players, self.busy)
        out["log"] = log_tail(self.kit) if world else []
        out["message"] = self.message
        return out

    def start(self, server):
        with self.lock:
            st = self.report(server)
            if not st["can_start"]:
                return {"ok": False, "error": st["why_start"]}
            pid = spawn_detached(core.py_cmd(os.path.join(self.kit, "launcher_world.py"), "run"), self.kit)
            if pid is None:
                return {"ok": False, "error": "the world could not be started"}
            self.message = "Starting the server (launcher_world.py run, pid %d)..." % pid
            return {"ok": True, "pid": pid}

    def stop(self, server, confirmed=False):
        with self.lock:
            st = self.report(server)
            if not st["can_stop"]:
                return {"ok": False, "error": st["why_stop"]}
            if st["players"] and not confirmed:
                who = "A player is" if st["players"] == 1 else "%d players are" % st["players"]
                return {"ok": False, "confirm": True,
                        "error": "%s logged in to the game: stopping logs them out. Stop anyway?" % who}
            if st["owner"] == "world":
                with open(os.path.join(self.kit, "logs", STOP_REQUEST), "w", encoding="utf-8") as handle:
                    handle.write("%d" % int(time.time()))
                self.message = "Asked the world to stop: the game servers and its database are stopping..."
                return {"ok": True, "how": "world"}
            self.busy = "Stopping the game servers..."
            threading.Thread(target=self._stop_programs, args=(st["running"],), daemon=True).start()
            return {"ok": True, "how": "programs"}

    def _stop_programs(self, names):
        try:
            for name in reversed([n for n in core.SERVERS if n in names]):     # (the map server first, as it saves)
                core.kill(name)
            self.message = "The game servers were stopped."
        except Exception as e:
            self.message = "Stopping failed: %s" % e
            print("[world monitor] stop: %s" % e, file=sys.stderr)
        finally:
            self.busy = None
