"""World monitor: how hard the map server works for the bots (used by world_monitor.py).

Every 5 seconds while xi_map runs it records:
  * xi_map's CPU, as a share of ONE core (100 = one core full; the game loop runs mostly on one core),
  * its memory (working set),
  * how many bot players are online,
  * the overload warnings the map server writes to its log when its main loop falls behind
    ("... dropped this tick", "... pushed back by the OS").
Readings go to <kit>/logs/world_monitor_perf.csv (time, bots, cpu, mem_mb, warnings, warmup) and are kept for
KEEP_DAYS days. The first WARMUP_S seconds after xi_map starts are marked as warm-up: loading the world is not bot load.

Windows reads the process through the Win32 API (ctypes), Linux through /proc. No packages needed.
"""
import os
import re
import subprocess
import sys
import threading
import time
from collections import deque

EVERY_S = 5
WARMUP_S = 180
KEEP_DAYS = 7
BUCKET = 50                 # bots online per bar of the "CPU by bots online" chart
LIMIT_CPU = 95              # the estimated limit: where the average CPU would reach this
OVERLOAD = re.compile(r"dropped this tick|pushed back by the OS")
IS_WINDOWS = sys.platform == "win32"
NO_WINDOW = 0x08000000 if IS_WINDOWS else 0


# ---------------------------------------------------------------- the numbers (DOM-free, tested)
def parse_lines(lines):
    """CSV lines time,bots,cpu,mem_mb,warnings,warmup -> [dict]. A header and broken lines are skipped."""
    out = []
    for line in lines:
        parts = line.strip().split(",")
        if len(parts) < 6:
            continue
        try:
            out.append({"t": int(float(parts[0])), "bots": int(parts[1]), "cpu": float(parts[2]),
                        "mem": int(float(parts[3])), "warn": int(parts[4]), "warmup": parts[5].strip() == "1"})
        except ValueError:
            continue
    return out


def format_line(s):
    return "%d,%d,%.1f,%d,%d,%d\n" % (s["t"], s["bots"], s["cpu"], s["mem"], s["warn"], 1 if s["warmup"] else 0)


def buckets(samples, size=BUCKET):
    """CPU by bots online: one row per `size` bots, warm-up readings left out."""
    groups = {}
    for s in samples:
        if s["warmup"]:
            continue
        groups.setdefault(s["bots"] // size * size, []).append(s)
    out = []
    for lo in sorted(groups):
        g = groups[lo]
        cpus = sorted(x["cpu"] for x in g)
        out.append({
            "from": lo, "to": lo + size - 1, "n": len(g),
            "avg": round(sum(cpus) / len(cpus), 1),
            "p90": round(cpus[max(0, int(len(cpus) * 0.9) - 1)], 1),
            "max": round(cpus[-1], 1),
            "warn": sum(x["warn"] for x in g),
            "mem": round(sum(x["mem"] for x in g) / len(g)),
        })
    return out


def estimate_limit(rows, limit_cpu=LIMIT_CPU, min_rows=4, min_n=10):
    """Bots online where the average CPU would reach `limit_cpu`, from a straight line through the bars
    (each bar with at least `min_n` readings). None when there is too little to go on or CPU does not rise."""
    pts = [((r["from"] + r["to"]) / 2, r["avg"]) for r in rows if r["n"] >= min_n]
    if len(pts) < min_rows:
        return None
    n = len(pts)
    mx = sum(x for x, _ in pts) / n
    my = sum(y for _, y in pts) / n
    sxx = sum((x - mx) ** 2 for x, _ in pts)
    if sxx == 0:
        return None
    slope = sum((x - mx) * (y - my) for x, y in pts) / sxx
    if slope <= 0:
        return None
    base = my - slope * mx
    return {"bots": int(round((limit_cpu - base) / slope, -1)), "per100": round(slope * 100, 1),
            "base": round(base, 1), "cpu": limit_cpu, "highest_seen": max(r["to"] for r in rows) + 1}


def timeline(samples, since, points=240):
    """Readings since `since`, averaged into at most `points` steps (bots, cpu and mem averaged, warnings summed)."""
    recent = [s for s in samples if s["t"] >= since]
    if not recent:
        return []
    span = max(1, recent[-1]["t"] - recent[0]["t"])
    step = max(EVERY_S, span / points)
    out, cur, key = [], [], None
    for s in recent:
        k = int((s["t"] - recent[0]["t"]) // step)
        if key is not None and k != key:
            out.append(_average(cur))
            cur = []
        key = k
        cur.append(s)
    if cur:
        out.append(_average(cur))
    return out


def _average(group):
    n = len(group)
    return {"t": group[-1]["t"], "bots": round(sum(s["bots"] for s in group) / n),
            "cpu": round(sum(s["cpu"] for s in group) / n, 1), "mem": round(sum(s["mem"] for s in group) / n),
            "warn": sum(s["warn"] for s in group), "warmup": all(s["warmup"] for s in group)}


# ---------------------------------------------------------------- reading the process
def parse_tasklist(text):
    """`tasklist /FO CSV /NH` output -> [(image name in lower case, pid)]. Broken lines are skipped."""
    import csv
    out = []
    for row in csv.reader(text.splitlines()):
        if len(row) >= 2 and row[1].strip().isdigit():
            out.append((row[0].strip().lower(), int(row[1])))
    return out


def list_processes():
    """[(name, pid)] of every process on this PC (names in lower case: "xi_map.exe" on Windows, "xi_map" on Linux),
    or None when the list could not be read."""
    if IS_WINDOWS:
        try:
            out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, errors="replace",
                                 timeout=10, creationflags=NO_WINDOW)
        except (OSError, subprocess.SubprocessError):
            return None
        return parse_tasklist(out.stdout or "") if out.returncode == 0 else None
    out = []
    try:
        names = os.listdir("/proc")
    except OSError:
        return None
    for name in names:
        if name.isdigit():
            try:
                with open("/proc/%s/comm" % name) as f:
                    out.append((f.read().strip().lower(), int(name)))
            except OSError:
                continue
    return out


def find_map_pid():
    if IS_WINDOWS:
        try:
            out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq xi_map.exe", "/FO", "CSV", "/NH"],
                                 capture_output=True, text=True, timeout=10, creationflags=NO_WINDOW).stdout
        except (OSError, subprocess.SubprocessError):
            return None
        m = re.search(r'"xi_map\.exe","(\d+)"', out, re.I)
        return int(m.group(1)) if m else None
    for name in os.listdir("/proc"):
        if name.isdigit():
            try:
                with open("/proc/%s/comm" % name) as f:
                    if f.read().strip() in ("xi_map", "xi_map.exe"):
                        return int(name)
            except OSError:
                continue
    return None


def process_times(pid):
    """(cpu seconds used so far, working set in MB) of a process, or None."""
    if IS_WINDOWS:
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.windll.kernel32
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        # QUERY_LIMITED_INFORMATION only: enough for the times and the working set (VM_READ is refused when the
        # server runs with other rights, and is not needed)
        handle = k32.OpenProcess(0x1000, False, pid)
        k32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        ctypes.windll.psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
        if not handle:
            return None
        try:
            ft = [wintypes.FILETIME() for _ in range(4)]
            if not k32.GetProcessTimes(handle, *[ctypes.byref(x) for x in ft]):
                return None
            to_s = lambda f: ((f.dwHighDateTime << 32) | f.dwLowDateTime) / 1e7  # noqa: E731
            cpu = to_s(ft[2]) + to_s(ft[3])

            class Counters(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + \
                           [(n, ctypes.c_size_t) for n in ("PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                                                           "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
                                                           "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]
            c = Counters()
            c.cb = ctypes.sizeof(c)
            mem = 0
            if ctypes.windll.psapi.GetProcessMemoryInfo(handle, ctypes.byref(c), c.cb):
                mem = c.WorkingSetSize / (1024 * 1024)
            return cpu, mem
        finally:
            k32.CloseHandle(handle)
    try:
        with open("/proc/%d/stat" % pid) as f:
            fields = f.read().rsplit(")", 1)[1].split()
        cpu = (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")
        with open("/proc/%d/statm" % pid) as f:
            mem = int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") / (1024 * 1024)
        return cpu, mem
    except (OSError, ValueError, IndexError):
        return None


# ---------------------------------------------------------------- the sampler
class PerfSampler:
    def __init__(self, csv_path, server_log, count_bots):
        """count_bots(): bots online now (or None when unknown)."""
        self.csv_path = csv_path
        self.server_log = server_log
        self.count_bots = count_bots
        self.lock = threading.Lock()
        self.samples = deque()
        self.now = None
        self._pid = None
        self._pid_since = 0
        self._last = None
        self._log_pos = None
        self._load()

    def _load(self):
        cutoff = time.time() - KEEP_DAYS * 86400
        try:
            with open(self.csv_path, "r", encoding="utf-8") as f:
                kept = [s for s in parse_lines(f) if s["t"] >= cutoff]
        except OSError:
            kept = []
        self.samples.extend(kept)

    def _new_warnings(self):
        try:
            size = os.path.getsize(self.server_log)
        except OSError:
            return 0
        if self._log_pos is None or size < self._log_pos:      # first look, or a new log file
            self._log_pos = size
            return 0
        if size == self._log_pos:
            return 0
        with open(self.server_log, "rb") as f:
            f.seek(self._log_pos)
            text = f.read(size - self._log_pos).decode("utf-8", "replace")
        self._log_pos = size
        return len(OVERLOAD.findall(text))

    def step(self):
        pid = find_map_pid()
        now = time.time()
        if pid is None:
            self._pid, self._last, self.now = None, None, None
            return None
        if pid != self._pid:
            self._pid, self._pid_since, self._last = pid, now, None
        times = process_times(pid)
        if times is None:
            return None
        cpu_s, mem = times
        last, self._last = self._last, (now, cpu_s)
        warn = self._new_warnings()
        if last is None:
            return None
        cpu = max(0.0, 100 * (cpu_s - last[1]) / max(0.001, now - last[0]))
        try:
            bots = self.count_bots()
        except Exception:
            bots = None
        s = {"t": int(now), "bots": int(bots or 0), "cpu": round(cpu, 1), "mem": int(mem), "warn": warn,
             "warmup": now - self._pid_since < WARMUP_S}
        with self.lock:
            self.samples.append(s)
            cutoff = now - KEEP_DAYS * 86400
            while self.samples and self.samples[0]["t"] < cutoff:
                self.samples.popleft()
            self.now = dict(s, pid=pid, up=int(now - self._pid_since), known=bots is not None)
        try:
            os.makedirs(os.path.dirname(self.csv_path), exist_ok=True)
            with open(self.csv_path, "a", encoding="utf-8") as f:
                f.write(format_line(s))
        except OSError:
            pass
        return s

    def run_forever(self):
        while True:
            try:
                self.step()
            except Exception as e:      # keep measuring; say what went wrong once in a while
                print("[world monitor] performance reading failed: %s" % e, file=sys.stderr)
            time.sleep(EVERY_S)

    def start(self):
        threading.Thread(target=self.run_forever, daemon=True).start()

    def report(self, hours=2):
        with self.lock:
            samples = list(self.samples)
            now = dict(self.now) if self.now else None
        rows = buckets(samples)
        return {
            "now": now,
            "timeline": timeline(samples, time.time() - hours * 3600),
            "hours": hours,
            "buckets": rows,
            "limit": estimate_limit(rows),
            "samples": len(samples),
            "since": samples[0]["t"] if samples else None,
            "warnings": sum(s["warn"] for s in samples),
            "every": EVERY_S,
        }

    def rewrite(self):
        """Keeps the file to KEEP_DAYS days (called at start)."""
        with self.lock:
            lines = [format_line(s) for s in self.samples]
        try:
            with open(self.csv_path, "w", encoding="utf-8") as f:
                f.writelines(lines)
        except OSError:
            pass
