"""World monitor: is the server running, and the local AI (Ollama) - is it running, which models it holds in memory and
how much RAM and VRAM they take (used by world_monitor.py).

Server: the five programs (xi_connect, xi_world, xi_search, xi_profile, xi_map) from this PC's process list.
Ollama: its own API (/api/version, /api/ps: each loaded model's size and how much of it sits in VRAM), the memory of
its processes (the server and one runner per loaded model), and the graphics card's memory from nvidia-smi when it
is there (NVIDIA cards; other cards show the models' share only).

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
CACHE_S = 4                 # the page asks every 5 s; the process list and nvidia-smi are read at most this often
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
    """The pids of Ollama's processes: the tray app, the server and its model runners."""
    return [pid for name, pid in (processes or []) if name.startswith("ollama")]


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

    def read(self):
        with self.lock:
            if self.cache is not None and time.time() - self.cache_at < CACHE_S:
                return self.cache
            processes = perf.list_processes()
            self.cache = {"server": server_status(processes), "ai": self._ai(processes)}
            self.cache_at = time.time()
            return self.cache

    def server(self):
        return self.read()["server"]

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
        return out
