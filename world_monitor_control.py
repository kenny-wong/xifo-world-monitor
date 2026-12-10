"""World monitor: start and stop the server from the Server tab (2026-12-03).

Start runs the launcher's own start for a world without its window, launcher_world.py run (the database, the
rules, the five game servers, as PLAY does), started on its own so that closing the launcher or restarting this
program does not stop it. A world takes the launcher's lock, so it cannot start while the launcher window is open:
the launcher's own start is the one to use then.

Stop asks a world this program (or anyone) started to stop through its stop request file (launcher_world.py,
logs/world-stop.request): it stops as for Ctrl+C, the database too when it is the kit's own. Game servers that the
launcher window or nobody holds are stopped one by one (as the launcher does). While a real player is logged in to
the game, Stop needs to be confirmed.

Each game server can also be started and stopped on its own (2026-12-03): Map comes with the database (the map server
needs it, so a Map start starts the kit's MariaDB first when it does not answer; a Map stop leaves the database, which
the other servers use too). A world started as a whole stops when one of its servers goes, so its servers are not
started or stopped one by one.

The state (who holds the server, what can be done) is worked out by state() and program_actions() from what the
caller read, so it is tested without starting anything.
"""
import socket
import json
import os
import subprocess
import sys
import tempfile
import threading
import time

import world_monitor_paths as paths  # (puts the kit's launcher modules on the path)
try:
    import launcher_core as core
except ImportError:         # (no kit anywhere: the monitor cannot show or start the server's programs)
    raise SystemExit("World monitor: the XI: Forever Offline kit was not found (its launcher_core.py). Start the monitor "
                     "with --kit <the kit folder>, or set XIFO_KIT.")
import world_monitor_perf as perf
import world_monitor_version as version

LAUNCHER_MUTEX = "XIForeverOfflineLauncher"     # launcher_gui.pyw and launcher_world.py take it (one at a time)
STATUS_FILE = "world-status.json"               # launcher_world.py's, in logs
LOG_FILE = "world.log"
STOP_REQUEST = "world-stop.request"
NOT_STOPPED = ("%s did not stop. It was most likely started by the launcher window with administrator rights, which this "
               "page cannot stop: restart it from the launcher (PLAY restarts the map server when its files changed), "
               "or close the launcher.")
NO_STOP_REQUEST = ("This kit's launcher_world.py does not take stop requests: stop the world where it runs (Ctrl+C, or "
                   "its service).")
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


LAUNCHER_ALIVE = "launcher-alive.json"         # a launcher that takes requests says so here (in logs), every few s
LAUNCHER_REQUEST = "launcher-request.json"
LAUNCHER_RESPONSE = "launcher-response.json"
LAUNCHER_FRESH_S = 20
LAUNCHER_WAIT_S = 90                            # a restart stops the map server (up to 20 s) and starts it again


def launcher_link(kit, now=None):
    """The launcher window's own report when it takes requests from this page ({"pid", "state": "running" (a game
    session) | "kept" (only the map server) | "idle", ...}), or None (an older launcher, or none running). The launcher
    runs the game servers with administrator rights, which this program may not stop; it carries the request out."""
    now = time.time() if now is None else now
    try:
        with open(os.path.join(kit, "logs", LAUNCHER_ALIVE), "r", encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    if not d.get("requests") or now - float(d.get("at") or 0) > LAUNCHER_FRESH_S:
        return None
    return d


def ask_launcher(kit, action, wait=LAUNCHER_WAIT_S, sleep=time.sleep, now=time.time):
    """Leaves a request ("start" | "stop" | "restart") for the launcher window and waits for its answer. Returns
    {"ok", "message"}."""
    import uuid
    rid = uuid.uuid4().hex
    logs = os.path.join(kit, "logs")
    try:
        os.remove(os.path.join(logs, LAUNCHER_RESPONSE))
    except OSError:
        pass
    tmp = os.path.join(logs, LAUNCHER_REQUEST + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"id": rid, "action": action, "at": now(), "from": "world monitor"}, f)
    os.replace(tmp, os.path.join(logs, LAUNCHER_REQUEST))
    end = now() + wait
    while now() < end:
        try:
            with open(os.path.join(logs, LAUNCHER_RESPONSE), "r", encoding="utf-8") as f:
                r = json.load(f)
            if r.get("id") == rid:
                return {"ok": bool(r.get("ok")), "message": r.get("message") or ""}
        except (OSError, ValueError):
            pass
        sleep(0.5)
    return {"ok": False, "message": "The launcher did not answer within %d s." % wait}


def state(programs, lock_held, world, world_up, players, busy=None, launcher=None):
    """What the Server tab may offer. programs: {name: running} of the five game servers; lock_held: the launcher's
    lock is taken (by its window or by a world); world / world_up: the world's status and whether it runs now;
    players: real players logged in (None when unknown); busy: a start or stop this program is doing; launcher: the
    launcher window's report when it takes requests (launcher_link), so its servers are asked of it."""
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
    elif owner == "launcher" and launcher:
        out["via"] = "launcher"
        out["can_start"] = launcher.get("state") == "idle" and not running
        out["why_start"] = "" if out["can_start"] else "The server is running."
        out["can_stop"] = bool(running)
        out["why_stop"] = "" if running else "Nothing is running."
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
    # (2026-12-03) Restart server: a world that runs is stopped and started again; programs the launcher window or
    # nobody holds are stopped and started again
    if busy:
        out["can_restart"], out["why_restart"] = False, busy
    elif owner == "world":
        out["can_restart"] = world.get("state") == "running"
        out["why_restart"] = "" if out["can_restart"] else "The world is %s." % world.get("state")
    else:
        out["can_restart"] = bool(running)
        out["why_restart"] = "" if running else "Nothing is running: start it instead."
    return out


LABELS = {"xi_connect": "Login", "xi_world": "World", "xi_search": "Search", "xi_profile": "Profile",
          "xi_map": "Map + Database"}
NEEDS_CONFIRM = ("xi_map", "xi_world")         # stopping these logs a player out


def program_actions(programs, owner, db_up, busy=None, launcher=None):
    """One card per game server for the Server tab: [{key, label, running, can_start, can_stop, why}]; the Map card
    also says whether the database answers (db)."""
    out = []
    for key in core.SERVERS:
        running = bool(programs.get(key))
        row = {"key": key, "label": LABELS[key], "running": running, "can_start": False, "can_stop": False, "why": ""}
        if key == "xi_map":
            row["db"] = bool(db_up)
        if busy:
            row["why"] = busy
        elif owner == "world":
            row["why"] = "The server was started as a whole (Start server): stop it as a whole."
        elif owner == "launcher" and launcher and key != "xi_map":
            row["why"] = "The launcher runs it with the game: use the launcher (PLAY / STOP)."
        elif owner == "launcher" and launcher:
            # (2026-12-04, the user: "I cannot start the server now") a map server that stopped during a game (its
            # watchdog, a crash) is started again by a launcher that says it can (map_restart), the game left running
            mid_game = launcher.get("state") == "running" and bool(launcher.get("map_down"))
            can_restart_map = mid_game and bool(launcher.get("map_restart"))
            row["can_start"] = not running and (launcher.get("state") == "idle" or can_restart_map)
            row["can_stop"] = running
            if not running and not row["can_start"]:
                row["why"] = ("The map server stopped during the game. This launcher cannot start it on its own: use "
                              "its STOP, then PLAY." if mid_game else
                              "The game is running from the launcher: close the game or use its STOP, then start "
                              "the map.")
        else:
            row["can_start"], row["can_stop"] = not running, running
        out.append(row)
    return out


def port_open(port, host="127.0.0.1"):
    try:
        with socket.create_connection((host, int(port)), timeout=0.3):
            return True
    except (OSError, ValueError, TypeError):
        return False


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
    return launcher_world.world_running(paths.kit_dir())


def pid_alive(pid):
    return perf.process_started(pid) is not None


def world_takes_stop_requests():
    """True when the kit's launcher_world.py watches its stop request file; a
    world started by an older or plain kit would never see it, and Stop / Restart would only wait."""
    try:
        import launcher_world
    except ImportError:
        return False
    return getattr(launcher_world, "STOP_REQUEST", None) == STOP_REQUEST


def spawn_detached(cmd, cwd, out=None, err=None):
    """Starts a program that outlives this one and is not in its process tree (the launcher stops the World monitor
    with its tree). Windows: through PowerShell's Start-Process, hidden (a console of its own keeps a game server's
    input open, as the launcher's pipe does). out: a file for what it prints (its errors go to out + ".err", or to err:
    (2.13.0) Ollama writes its log to its error output). Returns its pid, or None.
    (2.10.6) PowerShell gets no pipes from us and writes the pid to a file: with a redirected output Start-Process
    lets the program inherit PowerShell's handles, so a game server held the pipe we read PowerShell's answer from,
    the read never ended, and the Server tab said "Starting the database and the map server..." for ever."""
    if os.name != "nt":
        log = open(out, "ab") if out else subprocess.DEVNULL
        errors = open(err, "ab") if err else subprocess.STDOUT
        proc = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.PIPE, stdout=log, stderr=errors,
                                start_new_session=True)
        return proc.pid
    quote = lambda s: "'%s'" % str(s).replace("'", "''")  # noqa: E731
    args = " -ArgumentList @(%s)" % ", ".join(quote('"%s"' % a if " " in a else a) for a in cmd[1:]) if len(cmd) > 1 else ""
    redirect = " -RedirectStandardOutput %s -RedirectStandardError %s" % (quote(out), quote(err or out + ".err")) if out else ""
    fd, pid_file = tempfile.mkstemp(prefix="world-monitor-start-", suffix=".txt")
    os.close(fd)
    script = "(Start-Process -FilePath %s%s -WorkingDirectory %s -WindowStyle Hidden%s -PassThru).Id | Set-Content -Encoding ascii -LiteralPath %s" % (
        quote(cmd[0]), args, quote(cwd), redirect, quote(pid_file))
    try:
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30, creationflags=core.NO_WINDOW)
        with open(pid_file, "r", encoding="ascii", errors="replace") as f:
            text = f.read().strip().splitlines()
    except (OSError, subprocess.SubprocessError):
        text = []
    finally:
        try:
            os.remove(pid_file)
        except OSError:
            pass
    return int(text[-1]) if text and text[-1].strip().isdigit() else None


RESTART_WAIT_S = 20                             # how long a restart waits for the old program to be gone
WORLD_STOP_WAIT_S = 180                         # how long a restart waits for a world to stop (visitors get a minute)
SERVER_GAP_S = 3                                # between the starts of two game servers (as PLAY does)


def match_running(procs):
    """The game servers in a process list [(name, pid)], as their names in core.SERVERS."""
    names = {name for name, _ in procs or []}
    return {n for n in core.SERVERS if core.exe_name(n).lower() in names}


class Detached:
    """What launcher_setup.start_mariadb expects of the process it starts (poll), for one started on its own."""
    def __init__(self, pid):
        self.pid = pid

    def poll(self):
        return None if self.pid and pid_alive(self.pid) else 1


class Control:
    def __init__(self, kit=None, players=None, cfg=None):
        """players(): real players logged in, or None when unknown. cfg: the kit's config.json (server_dir, the
        database: mariadb_dir or mariadb_service, db_port)."""
        self.kit = kit or paths.kit_dir()
        self.cfg = cfg if cfg is not None else {}
        self.players = players or (lambda: None)
        self.list_procs = perf.list_processes        # (the tests stand one in)
        self.version = version.Version(self.cfg.get("server_dir"), core.exe_name("xi_map"), kit=self.kit)   # (2.58.0) the Map card's
        self.busy = None
        self.message = ""
        self.waiting = None                          # (pid, message, done) of a world Start / Restart started
        self.lock = threading.Lock()

    def waiting_for(self, pid, message, done):
        """The message of a world just started, kept until that world is ready (then done) or gone (settle)."""
        self.message = message
        self.waiting = (pid, message, done)

    def settle(self, world, up):
        """(2.50.1) "The server is starting again..." stayed on the Server tab after the world was ready: a Start or
        Restart message now gives way once the world it started (its pid) runs, or stopped. A message set since
        (Stop, a program button) is left alone."""
        wait = self.waiting
        if not wait or self.message != wait[1]:
            self.waiting = None
            return
        if not world or world.get("pid") != wait[0]:
            if not pid_alive(wait[0]):               # (it ended before it wrote a status)
                self.message, self.waiting = "The server stopped while starting: see logs/world.log.", None
            return                                   # (the new world has not written its status yet)
        if world.get("state") == "running" and up:
            self.message, self.waiting = wait[2], None
        elif not up:
            self.message, self.waiting = "The server stopped while starting: its last lines are below.", None

    def report(self, server):
        programs = (server or {}).get("programs") or {}
        world = read_world(self.kit)
        up = world_alive(world, time.time(), pid_alive)
        self.settle(world, up)
        try:
            players = self.players()
        except Exception:
            players = None
        link = launcher_link(self.kit)
        out = state(programs, launcher_lock_held(), world, up, players, self.busy, launcher=link)
        out["programs"] = program_actions(programs, out["owner"], port_open(self.cfg.get("db_port", 3306)), self.busy,
                                          launcher=link)
        for row in out["programs"]:
            if row["key"] == "xi_map":
                row["version"] = self.version.read()
        out["log"] = log_tail(self.kit) if world else []
        out["message"] = self.message
        return out

    def via_launcher(self, action, busy):
        """Hands an action to the launcher window (ask_launcher) in the background; its answer becomes the message."""
        self.busy = busy
        self.message = ""

        def work():
            try:
                answer = ask_launcher(self.kit, action)
                self.message = answer["message"] or ("Done." if answer["ok"] else "The launcher could not do it.")
            except Exception as e:
                self.message = "The request to the launcher failed: %s" % e
            finally:
                self.busy = None

        threading.Thread(target=work, daemon=True).start()
        return {"ok": True, "how": "launcher"}

    def start(self, server):
        with self.lock:
            st = self.report(server)
            if not st["can_start"]:
                return {"ok": False, "error": st["why_start"]}
            if st.get("via") == "launcher":
                return self.via_launcher("start", "Asking the launcher to start the map server...")
            pid = spawn_detached(core.py_cmd(os.path.join(self.kit, "launcher_world.py"), "run"), self.kit)
            if pid is None:
                return {"ok": False, "error": "the world could not be started"}
            self.waiting_for(pid, "Starting the server (launcher_world.py run, pid %d)..." % pid,
                             "The server is running: the world is ready.")
            return {"ok": True, "pid": pid}

    def restart(self, server, confirmed=False):
        """The whole server stopped and started again: a world through its stop request and a new world; programs
        the launcher window holds one by one (its lock keeps a world out), the database first; programs nobody holds
        by a new world (which applies the rules)."""
        with self.lock:
            st = self.report(server)
            if not st["can_restart"]:
                return {"ok": False, "error": st["why_restart"]}
            if st["players"] and not confirmed:
                who = "A player is" if st["players"] == 1 else "%d players are" % st["players"]
                return {"ok": False, "confirm": True,
                        "error": "%s logged in to the game: restarting logs them out. Restart anyway?" % who}
            if st["owner"] == "world" and not world_takes_stop_requests():
                return {"ok": False, "error": NO_STOP_REQUEST}
            if st.get("via") == "launcher":
                return self.via_launcher("restart", "Asking the launcher to restart the map server...")
            self.busy = "Restarting the server..."
            self.message = ""
            threading.Thread(target=self._restart, args=(st["owner"], st["running"]), daemon=True).start()
            return {"ok": True, "how": st["owner"]}

    def _restart(self, owner, running):
        try:
            if owner == "world":
                with open(os.path.join(self.kit, "logs", STOP_REQUEST), "w", encoding="utf-8") as handle:
                    handle.write("%d" % int(time.time()))
                self.busy = "Restarting the server: waiting for the world to stop..."
                deadline = time.time() + WORLD_STOP_WAIT_S
                while time.time() < deadline and (world_alive(read_world(self.kit), time.time(), pid_alive) or launcher_lock_held()):
                    time.sleep(1)
                if launcher_lock_held():
                    raise RuntimeError("the world did not stop within %d s" % WORLD_STOP_WAIT_S)
            else:
                self.busy = "Restarting the server: stopping the game servers..."
                for name in reversed([n for n in core.SERVERS if n in running]):
                    core.kill(name)
                deadline = time.time() + RESTART_WAIT_S
                while time.time() < deadline and match_running(self.list_procs()):
                    time.sleep(0.5)
            if owner == "launcher":
                # (the launcher window's lock keeps a world out: the five servers are started one by one, the database
                # first, with the settings already in place)
                self.start_database()
                pids = []
                for name in core.SERVERS:
                    self.busy = "Restarting the server: starting %s..." % name
                    pids.append(self._launch(name))
                    time.sleep(SERVER_GAP_S)
                self.message = "The server was restarted (the five game servers started again; loading the world takes a minute or two)."
            else:
                pid = spawn_detached(core.py_cmd(os.path.join(self.kit, "launcher_world.py"), "run"), self.kit)
                if pid is None:
                    raise RuntimeError("the world could not be started")
                self.waiting_for(pid, "The server is starting again (launcher_world.py run, pid %d)..." % pid,
                                 "The server was restarted: the world is ready.")
        except Exception as e:
            self.message = "The restart did not finish: %s" % e
            print("[world monitor] restart: %s" % e, file=sys.stderr)
        finally:
            self.busy = None

    def stop(self, server, confirmed=False):
        with self.lock:
            st = self.report(server)
            if not st["can_stop"]:
                return {"ok": False, "error": st["why_stop"]}
            if st["players"] and not confirmed:
                who = "A player is" if st["players"] == 1 else "%d players are" % st["players"]
                return {"ok": False, "confirm": True,
                        "error": "%s logged in to the game: stopping logs them out. Stop anyway?" % who}
            if st.get("via") == "launcher":
                return self.via_launcher("stop", "Asking the launcher to stop the server...")
            if st["owner"] == "world":
                if not world_takes_stop_requests():
                    return {"ok": False, "error": NO_STOP_REQUEST}
                with open(os.path.join(self.kit, "logs", STOP_REQUEST), "w", encoding="utf-8") as handle:
                    handle.write("%d" % int(time.time()))
                self.message = "Asked the world to stop: the game servers and its database are stopping..."
                return {"ok": True, "how": "world"}
            self.busy = "Stopping the game servers..."
            threading.Thread(target=self._stop_programs, args=(st["running"],), daemon=True).start()
            return {"ok": True, "how": "programs"}

    # ----- one game server at a time (2026-12-03) -----
    def start_one(self, name, server):
        with self.lock:
            st = self.report(server)
            row = next((r for r in st["programs"] if r["key"] == name), None)
            if row is None:
                return {"ok": False, "error": "no such game server"}
            if not row["can_start"]:
                return {"ok": False, "error": row["why"] or "%s is running." % row["label"]}
            if st.get("via") == "launcher":
                return self.via_launcher("start", "Asking the launcher to start the map server...")
            self.busy = "Starting %s..." % ("the database and the map server" if name == "xi_map" and not row["db"] else name)
            threading.Thread(target=self._start_one, args=(name,), daemon=True).start()
            return {"ok": True}

    def _launch(self, name):
        """Starts one game server on its own, its output in the kit's logs. Returns its pid."""
        server_dir = self.cfg.get("server_dir") or ""
        exe = os.path.join(server_dir, core.exe_name(name))
        if not os.path.exists(exe):
            raise RuntimeError("%s is missing: did the build finish?" % exe)
        os.makedirs(os.path.join(self.kit, "logs"), exist_ok=True)
        pid = spawn_detached([exe], server_dir, out=os.path.join(self.kit, "logs", name + ".log"))
        if pid is None:
            raise RuntimeError("%s could not be started" % name)
        return pid

    def _start_one(self, name, verb="started"):
        try:
            if name == "xi_map":
                self.start_database()
            pid = self._launch(name)
            self.message = "%s %s (pid %d)%s." % (name, verb, pid, ": loading the world takes a minute or two" if name == "xi_map" else "")
        except Exception as e:
            self.message = "%s did not start: %s" % (name, e)
            print("[world monitor] start %s: %s" % (name, e), file=sys.stderr)
        finally:
            self.busy = None

    def start_database(self):
        """The database answers before the map server starts: the kit's own MariaDB is started (on its own, like
        the servers), or the Windows service named in config.json."""
        port = self.cfg.get("db_port", 3306)
        if port_open(port):
            return
        if self.cfg.get("mariadb_dir"):
            import launcher_setup
            launcher_setup.start_portable(self.cfg, popen=lambda cmd, cwd=None, **_kw: Detached(spawn_detached(cmd, cwd)))
        elif not core.ensure_service(self.cfg.get("mariadb_service") or "MariaDB"):
            raise RuntimeError("the database service would not start")

    def stop_one(self, name, server, confirmed=False):
        with self.lock:
            st = self.report(server)
            row = next((r for r in st["programs"] if r["key"] == name), None)
            if row is None:
                return {"ok": False, "error": "no such game server"}
            if not row["can_stop"]:
                return {"ok": False, "error": row["why"] or "%s is not running." % row["label"]}
            if name in NEEDS_CONFIRM and st["players"] and not confirmed:
                who = "A player is" if st["players"] == 1 else "%d players are" % st["players"]
                return {"ok": False, "confirm": True, "error": "%s logged in to the game: stopping %s logs them out. Stop anyway?" % (who, name)}
            if st.get("via") == "launcher":
                return self.via_launcher("stop", "Asking the launcher to stop the map server...")
            self.busy = "Stopping %s..." % name
            threading.Thread(target=self._stop_programs, args=([name],), daemon=True).start()
            return {"ok": True}

    def restart_one(self, name, server, confirmed=False):
        """Stops one game server and starts it again (Map: the database answers first). Asked first as for a stop."""
        with self.lock:
            st = self.report(server)
            row = next((r for r in st["programs"] if r["key"] == name), None)
            if row is None:
                return {"ok": False, "error": "no such game server"}
            if not row["can_stop"]:
                return {"ok": False, "error": row["why"] or "%s is not running: start it instead." % row["label"]}
            if name in NEEDS_CONFIRM and st["players"] and not confirmed:
                who = "A player is" if st["players"] == 1 else "%d players are" % st["players"]
                return {"ok": False, "confirm": True, "error": "%s logged in to the game: restarting %s logs them out. Restart anyway?" % (who, name)}
            if st.get("via") == "launcher":
                return self.via_launcher("restart", "Asking the launcher to restart the map server...")
            self.busy = "Restarting %s..." % name
            threading.Thread(target=self._restart_one, args=(name,), daemon=True).start()
            return {"ok": True}

    def _restart_one(self, name):
        try:
            core.kill(name)
            # (the old one must be gone before the new one starts: both would want the same ports)
            deadline = time.time() + RESTART_WAIT_S
            while time.time() < deadline and name in match_running(self.list_procs()):
                time.sleep(0.5)
        except Exception as e:
            self.message = "%s did not stop: %s" % (name, e)
            self.busy = None
            return
        if name in match_running(self.list_procs()):
            # (2026-12-03) a new copy would only fail on the ports the old one still holds, and the page said
            # "restarted" while the old one carried on: say so instead
            self.message = NOT_STOPPED % name
            self.busy = None
            return
        self._start_one(name, verb="restarted")

    def _stop_programs(self, names):
        try:
            for name in reversed([n for n in core.SERVERS if n in names]):     # (the map server first, as it saves)
                core.kill(name)
            time.sleep(1)
            left = [n for n in names if n in match_running(self.list_procs())]
            if left:
                self.message = NOT_STOPPED % ", ".join(left)
            else:
                self.message = "%s stopped." % names[0] if len(names) == 1 else "The game servers were stopped."
        except Exception as e:
            self.message = "Stopping failed: %s" % e
            print("[world monitor] stop: %s" % e, file=sys.stderr)
        finally:
            self.busy = None
