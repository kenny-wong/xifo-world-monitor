"""World monitor: is the server running, and the local AI (Ollama) - is it running, which models it holds in memory and
how much RAM and VRAM they take (used by world_monitor.py).

Server: the five programs (xi_connect, xi_world, xi_search, xi_profile, xi_map) from this PC's process list.
Ollama: its own API (/api/version, /api/ps: each loaded model), the memory of its processes (the server and one runner
per loaded model), the graphics memory those processes really hold (Windows: the "GPU Process Memory" counters, read
with typeperf), and the whole card's memory from nvidia-smi when it is there.
(2026-12-01) Ollama's own /api/ps said gemma4:12b took 1.1 GB of VRAM while its runner (llama-server.exe) held 8.8 GB,
so the VRAM shown is what Windows measures, with Ollama's figure beside it. Reading the counters takes over a second,
so everything is read by a background thread every few seconds and the page gets the last reading.

It only reads. Nothing is started, stopped or loaded.
"""
import json
import os
import shutil
import subprocess
import threading
import time
import urllib.request

import world_monitor_perf as perf

SERVERS = ["xi_connect", "xi_world", "xi_search", "xi_profile", "xi_map"]
DEFAULT_URL = "http://127.0.0.1:11434"
CACHE_S = 4                 # the page asks every 5 s; the process list, the counters and nvidia-smi are read this often
MB = 1024 * 1024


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


def autostart_on():
    """True when Ollama's Windows Startup shortcut is there (Ollama then runs from login, not only with the game)."""
    if not perf.IS_WINDOWS:
        return False
    return os.path.isfile(os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs",
                                       "Startup", "Ollama.lnk"))


class Status:
    """The server's programs and the local AI, read at most every CACHE_S seconds."""

    def __init__(self, kit):
        self.kit = kit
        self.lock = threading.Lock()
        self.cache, self.cache_at = None, 0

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

    def _ai(self, processes):
        url = ollama_url(self.kit)
        out = {"url": url, "running": False, "version": None, "models": [], "processes": 0, "ram_mb": 0,
               "gpus": nvidia_smi(), "autostart": autostart_on()}
        pids = ollama_pids(processes)
        out["processes"] = len(pids)
        for pid in pids:
            times = perf.process_times(pid)
            if times:
                out["ram_mb"] += int(times[1])
        try:
            out["version"] = _get(url + "/api/version").get("version")
            out["running"] = True
            out["models"] = parse_ps(_get(url + "/api/ps"))
        except Exception:
            pass
        out["vram_mb"] = sum(m["vram_mb"] for m in out["models"])
        out["model_ram_mb"] = sum(m["ram_mb"] for m in out["models"])
        # what Ollama's processes really hold on the graphics card (None: not measurable here, use Ollama's figure)
        by_pid = gpu_memory_by_pid() if pids else None
        out["gpu_mb"] = round(sum(by_pid.get(pid, 0) for pid in pids) / MB) if by_pid is not None else None
        return out
