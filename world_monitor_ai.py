"""World monitor: is the server running, and the local AI (Ollama) - is it running, which models it holds in memory and
how much RAM and VRAM they take (used by world_monitor.py).

Server: the five programs (xi_connect, xi_world, xi_search, xi_profile, xi_map) from this PC's process list.
Ollama: its own API (/api/version, /api/ps: each loaded model), the memory of its processes (the server and one runner
per loaded model), the graphics memory those processes really hold (Windows: the "GPU Process Memory" counters, read
with typeperf), and the whole card's memory from nvidia-smi when it is there.
(2026-12-01) Ollama's own /api/ps said gemma4:12b took 1.1 GB of VRAM while its runner (llama-server.exe) held 8.8 GB,
so the VRAM shown is what Windows measures, with Ollama's figure beside it. Reading the counters takes over a second,
so everything is read by a background thread every few seconds and the page gets the last reading.

(2.11.0) The Local AI tab's Load and Unload buttons ask Ollama to load an installed model or drop a loaded one
(load_model / unload_model, Status.act): the same requests Ollama's own "ollama run" and "ollama stop" send.
(2.13.0) Its Start Ollama button starts `ollama serve` when Ollama is not running (Status.start_ollama), and (2.14.0)
its Stop Ollama button stops the Ollama answering at the page's address (Status.stop_ollama). Nothing else is started
or stopped here.
"""
import json
import os
import re
import shutil
import signal
import subprocess
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse

import world_monitor_perf as perf

SERVERS = ["xi_connect", "xi_world", "xi_search", "xi_profile", "xi_map"]
DEFAULT_URL = "http://127.0.0.1:11434"
CACHE_S = 4                 # the page asks every 5 s; the process list, the counters and nvidia-smi are read this often
MB = 1024 * 1024
KEEP_ALIVE = "30m"          # a model loaded from the page stays as long as after a chat (the game's helpers ask "30m")
LOAD_TIMEOUT_S = 600        # loading a big model from a slow disk can take minutes
UNLOAD_TIMEOUT_S = 30
START_WAIT_S = 20           # (2.13.0) how long Start Ollama waits for it to answer (a first start can be slow)
LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1", "0.0.0.0")
STOP_WAIT_S = 15            # (2.14.0) how long Stop Ollama waits for it to stop answering
REFUSED_WAIT_S = 2          # (2.26.1) and how long when the system refused to stop one of its processes
NOT_STOPPED_ADMIN = ("Ollama was not stopped: it runs as administrator (most likely the launcher started it, and the "
                     "launcher runs as administrator), and this page cannot stop a program like that. Stop it from the "
                     "launcher, or close the launcher.")
TRAY_APP = "ollama app.exe"  # Ollama's Windows tray app: it starts the server again when the server alone is stopped


# ---------------------------------------------------------------- the numbers (DOM-free, tested)
def server_status(processes):
    """{program: True/False} from a process list ([(name, pid)]), and 'up': True when xi_map runs (the world itself).
    None when the process list could not be read."""
    if processes is None:
        return None
    names = {name for name, _pid in processes}
    programs = {n: (n in names or n + ".exe" in names) for n in SERVERS}
    return {"programs": programs, "up": programs["xi_map"], "all": all(programs.values())}


def ollama_pids(processes):
    """The pids of Ollama's processes: the tray app, the server and its model runners. (2026-12-01) Ollama 0.40 runs a
    model in llama-server.exe (started by ollama.exe), which holds the model's memory, so that counts too."""
    return [pid for name, pid in (processes or []) if name.startswith("ollama") or name.startswith("llama-server")]


def parse_ps(data, now=None):
    """Ollama's /api/ps answer -> one row per loaded model: total size, the part in VRAM and the part in RAM (MB), the
    share on the graphics card, the context size and the seconds until Ollama unloads it by itself."""
    now = time.time() if now is None else now
    rows = []
    for m in (data or {}).get("models") or []:
        size = int(m.get("size") or 0)
        vram = min(size, int(m.get("size_vram") or 0))
        rows.append({
            "name": m.get("name") or m.get("model") or "?",
            "size_mb": round(size / MB),
            "vram_mb": round(vram / MB),
            "ram_mb": round((size - vram) / MB),
            "gpu_pct": round(100 * vram / size) if size else 0,
            "ctx": m.get("context_length"),
            "params": (m.get("details") or {}).get("parameter_size") or "",
            "quant": (m.get("details") or {}).get("quantization_level") or "",
            "expires_in": _seconds_until(m.get("expires_at"), now),
        })
    return rows


def parse_tags(data):
    """Ollama's /api/tags answer -> the installed models, by name: size (MB), parameters, quantization, and whether it
    is an embedding model (loaded through /api/embed: /api/generate refuses those)."""
    rows = []
    for m in (data or {}).get("models") or []:
        caps = m.get("capabilities") or []
        rows.append({
            "name": m.get("name") or m.get("model") or "?",
            "size_mb": round(int(m.get("size") or 0) / MB),
            "params": (m.get("details") or {}).get("parameter_size") or "",
            "quant": (m.get("details") or {}).get("quantization_level") or "",
            "embed": "embedding" in caps and "completion" not in caps,
        })
    return sorted(rows, key=lambda r: r["name"].lower())


def model_request(action, name, embed=False):
    """(path, body) of the Ollama request that loads (action "load") or unloads ("unload") a model. A request with no
    prompt only loads the model; keep_alive 0 drops it at once (after an answer being written ends)."""
    if action == "load":
        return ("/api/embed" if embed else "/api/generate"), {"model": name, "keep_alive": KEEP_ALIVE}
    return "/api/generate", {"model": name, "keep_alive": 0}


def check_action(action, name, installed, loaded):
    """None when the action may be sent, else why not (said on the page). installed / loaded: lists of model names."""
    if action not in ("load", "unload"):
        return "action must be load or unload"
    if not name:
        return "no model named"
    if action == "load":
        if name not in installed:
            return "%s is not installed in Ollama" % name
        if name in loaded:
            return "%s is already loaded" % name
    elif name not in loaded:
        return "%s is not loaded" % name
    return None


def _seconds_until(stamp, now):
    """Seconds from now to an RFC 3339 time ("2026-12-01T23:59:01.123456789+00:00"), or None."""
    if not stamp:
        return None
    from datetime import datetime
    text = str(stamp)
    if "." in text:                          # Python reads at most 6 digits of a fraction
        head, rest = text.split(".", 1)
        digits = "".join(ch for ch in rest if ch.isdigit())
        zone = rest[len(digits):]
        text = head + "." + digits[:6] + zone
    text = text.replace("Z", "+00:00")
    try:
        when = datetime.fromisoformat(text).timestamp()
    except ValueError:
        return None
    if when < 0:                             # Ollama says year 0001 or so for "never" (keep_alive -1)
        return None
    left = int(when - now)
    return left if left < 10 * 365 * 86400 else None


def parse_gpu_counters(text):
    """typeperf "\\GPU Process Memory(*)\\Dedicated Usage" -sc 1 output -> {pid: bytes of graphics memory}. Each
    process has one column per graphics adapter (pid_1234_luid_..._phys_0); they are added up."""
    import csv
    import re
    rows = [r for r in csv.reader((text or "").splitlines()) if r]
    if len(rows) < 2:
        return {}
    head, values = rows[0], rows[1]     # (typeperf prints "Exiting, please wait..." lines after the values)
    out = {}
    for name, value in zip(head[1:], values[1:]):
        m = re.search(r"\(pid_(\d+)_", name)
        try:
            amount = float(value)
        except ValueError:
            continue
        if m:
            out[int(m.group(1))] = out.get(int(m.group(1)), 0) + int(amount)
    return out


def parse_nvidia(text):
    """nvidia-smi --query-gpu=name,memory.used,memory.total,utilization.gpu --format=csv,noheader,nounits
    -> [{name, used_mb, total_mb, util}]."""
    out = []
    for line in (text or "").splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 4:
            continue
        try:
            out.append({"name": parts[0], "used_mb": int(float(parts[1])), "total_mb": int(float(parts[2])),
                        "util": int(float(parts[3]))})
        except ValueError:
            continue
    return out


# ---------------------------------------------------------------- reading this PC
def ollama_url(kit):
    try:
        with open(os.path.join(kit, "squad-chat", "config.json"), encoding="utf-8-sig") as f:
            return str(json.load(f).get("ollama_url") or DEFAULT_URL).rstrip("/")
    except (OSError, ValueError, AttributeError):
        return DEFAULT_URL


def _get(url, timeout=1.5):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.load(r)


def _post(url, body, timeout):
    """POST a JSON body to Ollama -> its JSON answer. Ollama's own error text ({"error": ...}) is raised as a
    RuntimeError, so the page can show it (out of memory, model not found)."""
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            text = json.load(e).get("error") or ""
        except (ValueError, AttributeError):
            text = ""
        raise RuntimeError(text or "Ollama answered %d" % e.code)


def nvidia_smi():
    exe = shutil.which("nvidia-smi")
    if not exe and perf.IS_WINDOWS:
        guess = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "nvidia-smi.exe")
        exe = guess if os.path.isfile(guess) else None
    if not exe:
        return []
    try:
        out = subprocess.run([exe, "--query-gpu=name,memory.used,memory.total,utilization.gpu",
                              "--format=csv,noheader,nounits"], capture_output=True, text=True, errors="replace",
                             timeout=5, creationflags=perf.NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return []
    return parse_nvidia(out.stdout) if out.returncode == 0 else []


def gpu_memory_by_pid():
    """(Windows) {pid: bytes of graphics memory} from the GPU Process Memory counters, or None when they can't be read."""
    if not perf.IS_WINDOWS:
        return None
    try:
        out = subprocess.run(["typeperf", r"\GPU Process Memory(*)\Dedicated Usage", "-sc", "1"], capture_output=True,
                             text=True, errors="replace", timeout=15, creationflags=perf.NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return None
    found = parse_gpu_counters(out.stdout)
    return found or None


def find_ollama(kit=None):
    """(2.13.0) ollama(.exe): on the PATH or where its installer puts it (the kit's ollama/bin on Linux), or None."""
    found = shutil.which("ollama")
    if found:
        return found
    if perf.IS_WINDOWS:
        guesses = [os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe"),
                   os.path.join(os.environ.get("ProgramFiles", ""), "Ollama", "ollama.exe")]
    else:
        guesses = [os.path.join(kit, "ollama", "bin", "ollama") if kit else "", "/usr/local/bin/ollama", "/usr/bin/ollama"]
    return next((g for g in guesses if g and os.path.isfile(g)), None)


def parse_listeners(text, port):
    """(2.14.0) The pids listening on a TCP port, from `netstat -ano -p TCP` (Windows) or `ss -ltnpH` (Linux) output."""
    pids = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 5 and parts[0].upper() == "TCP" and parts[3].upper() == "LISTENING":
            if parts[1].rsplit(":", 1)[-1] == str(port) and parts[4].isdigit():
                pids.append(int(parts[4]))
        elif len(parts) >= 4 and parts[0] == "LISTEN" and parts[3].rsplit(":", 1)[-1] == str(port):
            pids += [int(p) for p in re.findall(r"pid=(\d+)", line)]
    return sorted(set(pids))


def listeners(port):
    """The pids listening on a TCP port of this PC ([] when it cannot be read)."""
    cmd = ["netstat", "-ano", "-p", "TCP"] if perf.IS_WINDOWS else ["ss", "-ltnpH"]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=10,
                             creationflags=perf.NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return []
    return parse_listeners(out.stdout or "", port)


def processes_with_parents():
    """[(name, pid, parent pid)] of this PC's processes ([] when they cannot be read)."""
    if perf.IS_WINDOWS:
        try:
            return perf._toolhelp_processes(parents=True) or []
        except Exception:
            return []
    out = []
    for name in os.listdir("/proc") if os.path.isdir("/proc") else []:
        if name.isdigit():
            try:
                with open("/proc/%s/stat" % name) as f:
                    stat = f.read()
                comm = stat[stat.index("(") + 1:stat.rindex(")")].lower()
                out.append((comm, int(name), int(stat[stat.rindex(")") + 2:].split()[1])))
            except (OSError, ValueError, IndexError):
                continue
    return out


def ollama_to_stop(port, procs, listening):
    """(2.14.0) The processes Stop Ollama stops: the Ollama server listening on the port and, when Ollama's tray app
    started it, the tray app too (it would start the server again). [] when what listens there is not Ollama: then
    nothing is stopped. Its model runners go with it (stopped as its process tree)."""
    by_pid = {pid: (name, parent) for name, pid, parent in procs}
    out = []
    for pid in listening:
        name, parent = by_pid.get(pid, ("", 0))
        if not name.startswith("ollama"):
            continue
        out.append(pid)
        if by_pid.get(parent, ("", 0))[0] == TRAY_APP:
            out.append(parent)
    return out


def kill_tree(pid):
    """Stops a process and the processes it started (Windows: taskkill /T; Linux: its process group, else itself).
    (2.26.1) Returns False when the system refused (a process running as administrator, started by a launcher that
    runs as administrator, cannot be stopped by this program), else True."""
    if perf.IS_WINDOWS:
        done = subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, timeout=15,
                              creationflags=perf.NO_WINDOW)
        return done.returncode == 0
    try:
        if os.getpgid(pid) == pid:
            os.killpg(pid, signal.SIGTERM)
        else:
            os.kill(pid, signal.SIGTERM)
    except PermissionError:
        return False
    except OSError:
        pass
    return True


def autostart_on():
    """True when Ollama's Windows Startup shortcut is there (Ollama then runs from login, not only with the game)."""
    if not perf.IS_WINDOWS:
        return False
    return os.path.isfile(os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs",
                                       "Startup", "Ollama.lnk"))


class Status:
    """The server's programs and the local AI, read at most every CACHE_S seconds."""

    def __init__(self, kit, get=None, post=None, find=None, spawn=None, kill=None, listening=None, procs=None):
        self.kit = kit
        self.lock = threading.Lock()
        self.cache, self.cache_at = None, 0
        self.busy = {}              # model name -> "load" / "unload" while that request runs (shown on every open page)
        self.get, self.post = get or _get, post or _post
        self.find = find or find_ollama     # (2.13.0) Start Ollama: where it is installed, and how it is started
        self.spawn = spawn
        self.starting = False
        self.kill = kill or kill_tree       # (2.14.0) Stop Ollama: who listens on its port, and how it is stopped
        self.listening = listening or listeners
        self.procs = procs or processes_with_parents
        self.stopping = False

    def refresh(self):
        processes = perf.list_processes()
        reading = {"server": server_status(processes), "ai": self._ai(processes)}
        with self.lock:
            self.cache, self.cache_at = reading, time.time()
        return reading

    def read(self):
        """The last reading; read now when there is none yet, or when no background thread keeps it fresh."""
        with self.lock:
            if self.cache is not None and time.time() - self.cache_at < CACHE_S * 3:
                return self.cache
        return self.refresh()

    def run_forever(self):
        while True:
            try:
                self.refresh()
            except Exception as e:      # keep reading; the page shows the last good reading meanwhile
                print("[world monitor] status reading failed: %s" % e)
            time.sleep(CACHE_S)

    def start(self):
        threading.Thread(target=self.run_forever, daemon=True).start()

    def server(self):
        """The server's programs now. (2.10.5) Read from the process list alone, which takes milliseconds: going through
        read() made the first page after a start wait for the whole AI reading (typeperf takes over a second)."""
        return server_status(perf.list_processes())

    def act(self, action, name):
        """Load or unload one model: {"ok": True, "seconds"} or {"ok": False, "error"}. Checked against what Ollama
        has now, one request per model at a time; the reading is taken again afterwards, so the page shows the change."""
        name = str(name or "").strip()
        url = ollama_url(self.kit)
        try:
            installed = parse_tags(self.get(url + "/api/tags"))
            loaded = [m["name"] for m in parse_ps(self.get(url + "/api/ps"))]
        except Exception:
            return {"ok": False, "error": "Ollama is not running (nothing answers at %s)" % url}
        problem = check_action(action, name, [m["name"] for m in installed], loaded)
        if problem:
            return {"ok": False, "error": problem}
        with self.lock:
            if name in self.busy:
                return {"ok": False, "error": "%s is already %s" % (name, "loading" if self.busy[name] == "load" else "unloading")}
            self.busy[name] = action
        embed = any(m["name"] == name and m["embed"] for m in installed)
        path, body = model_request(action, name, embed)
        started = time.time()
        try:
            self.post(url + path, body, LOAD_TIMEOUT_S if action == "load" else UNLOAD_TIMEOUT_S)
            result = {"ok": True, "seconds": round(time.time() - started, 1)}
        except Exception as e:
            result = {"ok": False, "error": "Ollama did not %s %s: %s" % (action, name, e)}
        finally:
            with self.lock:
                self.busy.pop(name, None)
        try:
            self.refresh()
        except Exception:
            pass
        return result

    def start_ollama(self, wait=START_WAIT_S):
        """(2.13.0) Starts `ollama serve` on its own (it keeps running when this program or the launcher closes; the
        launcher stops it when it closes, as an Ollama it started), its log in the kit's logs/ollama.log, where the
        AI activity reads it. Waits until it answers: {"ok": True, "seconds"}, or {"ok": False, "error"}."""
        url = ollama_url(self.kit)
        try:
            self.get(url + "/api/version")
            return {"ok": False, "error": "Ollama is already running"}
        except Exception:
            pass
        if (urlparse(url).hostname or "") not in LOCAL_HOSTS:
            return {"ok": False, "error": "Ollama is set to %s (squad-chat/config.json), not this PC: start it there" % url}
        exe = self.find(self.kit)
        if not exe:
            return {"ok": False, "error": "Ollama is not installed on this PC: get it from ollama.com"}
        with self.lock:
            if self.starting:
                return {"ok": False, "error": "Ollama is already starting"}
            self.starting = True
        started = time.time()
        try:
            spawn = self.spawn
            if spawn is None:
                import world_monitor_control as control
                spawn = control.spawn_detached
            logs = os.path.join(self.kit, "logs") if self.kit else None
            if logs:
                os.makedirs(logs, exist_ok=True)
            pid = spawn([exe, "serve"], os.path.dirname(exe),
                        out=os.path.join(logs, "ollama-serve.out") if logs else None,
                        err=os.path.join(logs, "ollama.log") if logs else None)
            if pid is None:
                return {"ok": False, "error": "Ollama did not start (%s)" % exe}
            while time.time() - started < wait:
                try:
                    self.get(url + "/api/version")
                    return {"ok": True, "seconds": round(time.time() - started, 1)}
                except Exception:
                    time.sleep(0.5)
            return {"ok": False, "error": "Ollama started (pid %d) but did not answer within %d s: see logs/ollama.log" % (pid, wait)}
        except Exception as e:
            return {"ok": False, "error": "Ollama did not start: %s" % e}
        finally:
            with self.lock:
                self.starting = False
            try:
                self.refresh()
            except Exception:
                pass

    def stop_ollama(self, wait=STOP_WAIT_S):
        """(2.14.0) Stops the Ollama answering at this page's address (and its model runners, and its tray app when that
        started it), not any other Ollama on this PC. Waits until it no longer answers: {"ok": True, "seconds"}, or
        {"ok": False, "error"}. Not while a model is loading or Ollama is starting."""
        url = ollama_url(self.kit)
        try:
            self.get(url + "/api/version")
        except Exception:
            return {"ok": False, "error": "Ollama is not running"}
        parsed = urlparse(url)
        if (parsed.hostname or "") not in LOCAL_HOSTS:
            return {"ok": False, "error": "Ollama is set to %s (squad-chat/config.json), not this PC: stop it there" % url}
        with self.lock:
            if self.starting:
                return {"ok": False, "error": "Ollama is starting: wait for it, then stop it"}
            if any(act == "load" for act in self.busy.values()):
                return {"ok": False, "error": "a model is loading: wait for it, or it fails half way"}
            if self.stopping:
                return {"ok": False, "error": "Ollama is already stopping"}
            self.stopping = True
        started = time.time()
        try:
            port = parsed.port or 11434
            pids = ollama_to_stop(port, self.procs(), self.listening(port))
            if not pids:
                return {"ok": False, "error": "the program answering on port %d is not Ollama: nothing was stopped" % port}
            # (2.26.1, the user: Ollama started by the launcher cannot be stopped here) a refused stop is said at once,
            # with the reason, instead of "still answers" after the whole wait
            refused = [pid for pid in pids if self.kill(pid) is False]
            if refused:
                wait = min(wait, REFUSED_WAIT_S)
            while time.time() - started < wait:
                try:
                    self.get(url + "/api/version")
                    time.sleep(0.5)
                except Exception:
                    return {"ok": True, "seconds": round(time.time() - started, 1)}
            if refused:
                return {"ok": False, "error": NOT_STOPPED_ADMIN}
            return {"ok": False, "error": "Ollama still answers after %d s" % wait}
        except Exception as e:
            return {"ok": False, "error": "Ollama was not stopped: %s" % e}
        finally:
            with self.lock:
                self.stopping = False
            try:
                self.refresh()
            except Exception:
                pass

    def _ai(self, processes):
        url = ollama_url(self.kit)
        with self.lock:
            busy = dict(self.busy)
        out = {"url": url, "running": False, "version": None, "models": [], "installed": [], "busy": busy,
               "keep_alive": KEEP_ALIVE, "processes": 0, "ram_mb": 0, "gpus": nvidia_smi(), "autostart": autostart_on(),
               "starting": self.starting, "stopping": self.stopping, "installed_exe": bool(self.find(self.kit))}
        pids = ollama_pids(processes)
        out["processes"] = len(pids)
        for pid in pids:
            times = perf.process_times(pid)
            if times:
                out["ram_mb"] += int(times[1])
        try:
            out["version"] = self.get(url + "/api/version").get("version")
            out["running"] = True
            out["models"] = parse_ps(self.get(url + "/api/ps"))
            out["installed"] = parse_tags(self.get(url + "/api/tags"))
        except Exception:
            pass
        out["vram_mb"] = sum(m["vram_mb"] for m in out["models"])
        out["model_ram_mb"] = sum(m["ram_mb"] for m in out["models"])
        # what Ollama's processes really hold on the graphics card (None: not measurable here, use Ollama's figure)
        by_pid = gpu_memory_by_pid() if pids else None
        out["gpu_mb"] = round(sum(by_pid.get(pid, 0) for pid in pids) / MB) if by_pid is not None else None
        return out
