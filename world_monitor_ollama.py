"""World monitor: what the local AI (Ollama) did while you played, request by request (used by world_monitor.py).

Read from Ollama's own log, which has for every answer:
  * the request line: "[GIN] 2026/12/01 - 23:04:54 | 200 | 12.18s | 127.0.0.1 | POST "/api/chat"" (time, result,
    how long the helper waited),
  * the model runner's timings just before it: how many prompt tokens it read and how fast ("prompt eval time"), how
    many it wrote and how fast ("eval time"), and the prompt's whole size ("new prompt, ... task.n_tokens"), so the
    tokens it could reuse from the last prompt show as well,
  * "forcing full prompt re-processing": the whole prompt had to be read again (no reuse at all),
  * "llama-server started in 7.78 seconds" + "template selection ... model=...": the model was loaded (that wait is
    part of the request that needed it),
  * "Error: listen tcp 127.0.0.1:11434: bind": a second Ollama tried to start while one was running.
The log is logs/ollama.log in the kit when the launcher started Ollama, else Ollama's own server.log (Windows:
%LOCALAPPDATA%\\Ollama; macOS/Linux app: ~/.ollama/logs); whichever was written last.

Who asked comes from the helpers' own logs (logs/squad-chat.log, logs/crowd-chat-ai.log with the bot players' lines,
and logs/ai-hood.log when that tester switch is on): a helper line that ends within a couple of seconds of the request
and took about as long is the one.

It only reads.
"""
import os
import re
import threading
import time
from datetime import datetime, timedelta

READ_MOST = 6_000_000           # only the end of a long log is read
MAX_ROWS = 300                  # requests sent to the page at most (newest)
ANSWER_PATHS = ("/api/chat", "/api/generate", "/api/embed", "/api/embeddings")

GIN = re.compile(r'^\[GIN\] (\d{4})/(\d\d)/(\d\d) - (\d\d):(\d\d):(\d\d) \|\s*(\d+) \|\s*([^|]+?)\s*\|\s*[^|]*\|\s*(\w+)\s+"([^"]+)"')
NEW_PROMPT = re.compile(r"new prompt, .*task\.n_tokens = (\d+)")
PROMPT_EVAL = re.compile(r"\bprompt eval time =\s*([\d.]+) ms /\s*(\d+) tokens")
EVAL = re.compile(r"(?<!prompt )\beval time =\s*([\d.]+) ms /\s*(\d+) tokens")
PER_SECOND = re.compile(r"([\d.]+) tokens per second")   # the runner's own speed figure, used when it is there
LOADED = re.compile(r'llama-server started in ([\d.]+) seconds')
MODEL = re.compile(r'msg="template selection" model=(\S+)')
LEVEL = re.compile(r'^time=(\S+) level=(WARN|ERROR) source=\S+ msg="([^"]*)"')
DURATION = re.compile(r"([\d.]+)(h|ms|m|s|µs|us|ns)")
UNITS = {"h": 3600, "m": 60, "s": 1, "ms": 1e-3, "µs": 1e-6, "us": 1e-6, "ns": 1e-9}


# ---------------------------------------------------------------- the numbers (DOM-free, tested)
def seconds_of(text):
    """A Go duration as Ollama prints it ("12.18s", "850ms", "1m2.5s", "0s", "38.2µs") -> seconds."""
    return round(sum(float(n) * UNITS[u] for n, u in DURATION.findall(text or "")), 3)


def short_model(name):
    """registry.ollama.ai/library/gemma4:12b -> gemma4:12b"""
    return (name or "").rsplit("/", 1)[-1]


def parse_server_log(text):
    """Ollama's log -> {"requests": [...oldest first], "dupes": [times a second Ollama tried to start], "problems":
    [(time, level, msg)]}. A request: t (when it ended), status, seconds, path, model, prompt (whole prompt tokens),
    read (prompt tokens actually read), read_tps, wrote, write_tps, reprocessed, load_s."""
    requests, dupes, problems = [], [], []
    pending = {}
    model = None
    last_t = None
    for line in text.splitlines():
        if line.startswith("[GIN]"):
            m = GIN.match(line)
            if not m:
                continue
            y, mo, d, hh, mm, ss = (int(x) for x in m.group(1, 2, 3, 4, 5, 6))
            last_t = datetime(y, mo, d, hh, mm, ss).timestamp()        # Ollama writes these in local time
            method, path = m.group(9), m.group(10)
            if method == "POST" and path in ANSWER_PATHS:
                row = {"t": int(last_t), "status": int(m.group(7)), "seconds": seconds_of(m.group(8)), "path": path,
                       "model": short_model(pending.get("model") or model)}
                for key in ("prompt", "read", "read_tps", "wrote", "write_tps", "reprocessed", "load_s"):
                    row[key] = pending.get(key)
                row["reprocessed"] = bool(row["reprocessed"])
                requests.append(row)
                pending = {}
            continue
        if line.startswith("Error: listen tcp"):
            dupes.append(last_t)
            continue
        m = NEW_PROMPT.search(line)
        if m:
            pending["prompt"] = int(m.group(1))
            continue
        m = PROMPT_EVAL.search(line)
        if m:
            ms, n = float(m.group(1)), int(m.group(2))
            own = PER_SECOND.search(line)
            pending["read"] = n
            pending["read_tps"] = round(float(own.group(1))) if own else (round(n / (ms / 1000)) if ms > 0 else None)
            continue
        m = EVAL.search(line)
        if m:
            ms, n = float(m.group(1)), int(m.group(2))
            own = PER_SECOND.search(line)
            pending["wrote"] = n
            pending["write_tps"] = round(float(own.group(1)), 1) if own else (round(n / (ms / 1000), 1) if ms > 0 else None)
            continue
        if "forcing full prompt re-processing" in line:
            pending["reprocessed"] = True
            continue
        m = LOADED.search(line)
        if m:
            pending["load_s"] = float(m.group(1))          # (the line comes twice per load: kept once)
            continue
        m = MODEL.search(line)
        if m:
            model = m.group(1)
            pending["model"] = model
            continue
        m = LEVEL.match(line)
        if m:
            try:                                     # "2026-12-01T23:04:52.653Z" (UTC; the fraction is dropped)
                t = datetime.fromisoformat(re.sub(r"\.\d+", "", m.group(1)).replace("Z", "+00:00")).timestamp()
            except ValueError:
                t = last_t
            problems.append((int(t) if t else None, m.group(2), m.group(3)))
    return {"requests": requests, "dupes": dupes, "problems": problems}


HELPER_LINE = re.compile(r"^(\d\d):(\d\d):(\d\d) (?:\[bots chat\] )?ollama (?:([^:\d][^:]*): )?([\d.]+)s")


def parse_helper_log(text, source, day_end):
    """A helper's log ("21:09:20 ollama 16.3s, 271 chars", "21:03:14 ollama ls: 18.5s",
    "21:05:00 [bots chat] ollama reply: 1.2s") -> [(t, source, seconds)]. The lines carry no date: they are taken to
    be on the day of day_end (the file's last change), a day earlier when that would put them after it."""
    out = []
    end = datetime.fromtimestamp(day_end)
    for line in text.splitlines():
        m = HELPER_LINE.match(line)
        if not m:
            continue
        when = end.replace(hour=int(m.group(1)), minute=int(m.group(2)), second=int(m.group(3)), microsecond=0)
        if when.timestamp() > day_end + 60:
            when -= timedelta(days=1)
        name = source
        if "[bots chat]" in line:
            name = "bot players"
        elif m.group(4):
            name = "%s (%s)" % (source, m.group(4).strip())
        out.append((int(when.timestamp()), name, float(m.group(5))))
    return out


HOOD_LINE = re.compile(r"^===== (\d\d):(\d\d):(\d\d)  (.+?)  \|  model .+?  \|  ([\d.]+)s =====$")


def parse_hood(text, day_end):
    """logs/ai-hood.log headers ("===== 21:05:00  bot players  |  model gemma4:12b  |  1.2s =====") -> [(t, source, s)]."""
    out = []
    end = datetime.fromtimestamp(day_end)
    for line in text.splitlines():
        m = HOOD_LINE.match(line)
        if m:
            when = end.replace(hour=int(m.group(1)), minute=int(m.group(2)), second=int(m.group(3)), microsecond=0)
            if when.timestamp() > day_end + 60:
                when -= timedelta(days=1)
            out.append((int(when.timestamp()), m.group(4), float(m.group(5))))
    return out


def attribute(requests, helpers, slack_t=3, slack_s=2.0):
    """Puts "who" on each request: the helper line that ended within slack_t seconds of it and took about as long
    (each helper line is used once). Unmatched: None."""
    free = sorted(helpers)
    used = [False] * len(free)
    for r in requests:
        best, best_score = None, None
        for i, (t, source, secs) in enumerate(free):
            if used[i] or abs(t - r["t"]) > slack_t or abs(secs - r["seconds"]) > max(slack_s, r["seconds"] * 0.15):
                continue
            score = abs(t - r["t"]) + abs(secs - r["seconds"])
            if best_score is None or score < best_score:
                best, best_score = i, score
        if best is not None:
            used[best] = True
            r["who"] = free[best][1]
        else:
            r.setdefault("who", None)
    return requests


def _median(values):
    v = sorted(values)
    if not v:
        return None
    mid = len(v) // 2
    return v[mid] if len(v) % 2 else round((v[mid - 1] + v[mid]) / 2, 2)


def _grouped(problems, since):
    """Ollama's warnings and errors since `since`, one line per message with how often and when last."""
    out = {}
    for t, level, msg in problems:
        if t is None or t < since:
            continue
        g = out.setdefault(msg, {"msg": msg, "level": level, "n": 0, "last": t})
        g["n"] += 1
        g["last"] = max(g["last"], t)
    return sorted(out.values(), key=lambda g: -g["last"])[:10]


def summarize(requests, dupes, problems, since):
    """The requests since `since`: totals, waits, speeds, loads, full re-reads, errors, and one line per helper."""
    rows = [r for r in requests if r["t"] >= since]
    waits = [r["seconds"] for r in rows]
    by = {}
    for r in rows:
        b = by.setdefault(r.get("who") or "other / unknown", {"n": 0, "seconds": 0.0, "max": 0.0})
        b["n"] += 1
        b["seconds"] += r["seconds"]
        b["max"] = max(b["max"], r["seconds"])
    sources = sorted(({"who": k, "n": v["n"], "avg": round(v["seconds"] / v["n"], 2), "max": round(v["max"], 2),
                       "busy": round(v["seconds"], 1)} for k, v in by.items()), key=lambda x: -x["busy"])
    loads = [r["load_s"] for r in rows if r.get("load_s")]
    read_tps = [r["read_tps"] for r in rows if r.get("read_tps") and (r.get("read") or 0) >= 64]
    write_tps = [r["write_tps"] for r in rows if r.get("write_tps") and (r.get("wrote") or 0) >= 4]
    reuse = [1 - r["read"] / r["prompt"] for r in rows if r.get("prompt") and r.get("read") is not None]
    return {
        "count": len(rows),
        "median_s": _median(waits),
        "max_s": max(waits) if waits else None,
        "busy_s": round(sum(waits), 1),
        "read_tps": _median(read_tps),
        "write_tps": _median(write_tps),
        "prompt_median": _median([r["prompt"] for r in rows if r.get("prompt")]),
        "reuse_pct": round(100 * sum(reuse) / len(reuse)) if reuse else None,
        "loads": len(loads),
        "load_s": round(sum(loads) / len(loads), 1) if loads else None,
        "reprocessed": sum(1 for r in rows if r.get("reprocessed")),
        "errors": sum(1 for r in rows if r["status"] >= 400),
        "dupes": sum(1 for t in dupes if t is not None and t >= since),
        "problems": _grouped(problems, since),
        "sources": sources,
    }


# ---------------------------------------------------------------- reading the files
def log_candidates(kit):
    home = os.path.expanduser("~")
    return [os.path.join(kit, "logs", "ollama.log"),
            os.path.join(os.environ.get("LOCALAPPDATA", ""), "Ollama", "server.log"),
            os.path.join(home, ".ollama", "logs", "server.log")]


def pick_log(kit):
    """The Ollama log written last, or None."""
    best = None
    for path in log_candidates(kit):
        try:
            mtime = os.path.getmtime(path)
        except OSError:
            continue
        if os.path.getsize(path) and (best is None or mtime > best[1]):
            best = (path, mtime)
    return best[0] if best else None


def read_tail(path, most=READ_MOST):
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            f.seek(max(0, size - most))
            data = f.read()
    except OSError:
        return ""
    text = data.decode("utf-8", errors="replace")
    if size > most:                      # drop the cut first line
        text = text.split("\n", 1)[-1]
    return text


class Activity:
    """Ollama's log and the helpers' logs, parsed again only when one of them changed."""

    def __init__(self, kit):
        self.kit = kit
        self.lock = threading.Lock()
        self.key, self.parsed = None, None

    def _files(self):
        logs = os.path.join(self.kit, "logs")
        return {"squad chat": os.path.join(logs, "squad-chat.log"), "town crowd lines": os.path.join(logs, "crowd-chat-ai.log"),
                "hood": os.path.join(logs, "ai-hood.log")}

    def _load(self):
        path = pick_log(self.kit)
        files = self._files()
        stamp = []
        for p in [path] + list(files.values()):
            try:
                stamp.append((p, os.path.getsize(p), os.path.getmtime(p)))
            except (OSError, TypeError):
                stamp.append((p, None, None))
        key = tuple(stamp)
        with self.lock:
            if key == self.key:
                return self.parsed
        parsed = parse_server_log(read_tail(path)) if path else {"requests": [], "dupes": [], "problems": []}
        helpers = []
        for source, p in files.items():
            try:
                mtime = os.path.getmtime(p)
            except OSError:
                continue
            text = read_tail(p, 2_000_000)
            helpers += parse_hood(text, mtime) if source == "hood" else parse_helper_log(text, source, mtime)
        attribute(parsed["requests"], helpers)
        parsed["log"] = path
        with self.lock:
            self.key, self.parsed = key, parsed
        return parsed

    def report(self, hours=2):
        parsed = self._load()
        since = time.time() - hours * 3600
        rows = [r for r in parsed["requests"] if r["t"] >= since]
        return {"log": parsed["log"], "hours": hours,
                "summary": summarize(parsed["requests"], parsed["dupes"], parsed["problems"], since),
                "requests": list(reversed(rows[-MAX_ROWS:])), "shown": min(len(rows), MAX_ROWS), "total": len(rows)}
