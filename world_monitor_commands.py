"""World monitor, Commands page: every in-game "!" command of this server, read from the server folder.

Where the list comes from (nothing is changed, the files are only read):
  * <server>/scripts/commands/*.lua: the stock commands. Each file is one command named after the file, with a
    "-- func:" / "-- desc:" header and a cmdprops table (permission = the GM level it needs, parameters).
  * the Lua files of the modules that <server>/modules/init.txt loads: each xi.module.registerCommand('name', ...)
    is a command. A module command replaces a stock one of the same name. Files in folders init.txt does not list
    (modules/custom/disabled, ...) are not loaded by the server, so they are left out here too.
  * <server>/modules/custom/late/help_command.lua: the !help lines, used as usage lines and topics.
  * <kit>/world_monitor/commands_notes.json: hand-written notes (how to use it, what it does, an example, a warning)
    for the commands people use most, and the group each command is shown under.
  * a command file may describe its command itself, in a `<table>.menu = { group, what, how, effect, warn }` table:
    used where the notes file says nothing.
  * the GM level (and parameters) a loaded module gives a command after its file has loaded, such as the tier table in
    modules/phoenix/lua/commands/gm_command_tiers.lua: the game checks that level, not the one in the command's file.

DOM-free and tested by tests/test_world_monitor_commands.py.
"""
import json
import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor

import world_monitor_paths as paths

HERE = paths.HERE
NOTES_PATH = os.path.join(HERE, "world_monitor", "commands_notes.json")

MAX_LEVEL = 5
PARAM_KINDS = {"s": "word", "i": "number", "d": "decimal number", "b": "the rest of the line"}

_PERMISSION = re.compile(r"permission\s*=\s*(\d+)")
_PARAMETERS = re.compile(r"parameters\s*=\s*['\"]([a-z]*)['\"]")
_REQUIRE = re.compile(r"require\s*[(,]?\s*['\"](modules/[\w/]+)['\"]")
_TIERS = re.compile(r"\blocal\s+commandTiers\s*=\s*(?=\{)")
_SET_PROP = re.compile(r"^\s*xi\.commands\.(\w+)\.cmdprops\.(permission|parameters)\s*=\s*(\d+|'[a-z]*')", re.M)
_LUA_TOKEN = re.compile(r"""--[^\n]*|\s+|(?P<str>'(?:\\.|[^'\\\n])*'|"(?:\\.|[^"\\\n])*")|(?P<num>\d+)|(?P<name>[A-Za-z_][\w.]*)|(?P<mark>.)""")
_REGISTER = re.compile(r"registerCommand\s*[(,]\s*(?:(['\"])(\w+)\1|([\w.]+))\s*,\s*(\{|[\w.]+)?")


# ---------------------------------------------------------------- a table written out in a Lua file
def lua_table(text, at):
    """The Lua table that starts at text[at] ('{'), as a dict (items without a key get 1, 2, 3 ...). Text, whole
    numbers, names (kept as words) and tables inside it; None when it does not end."""
    tokens = ((m.lastgroup, m.group()) for m in _LUA_TOKEN.finditer(text, at) if m.lastgroup)
    back = []

    def take():
        return back.pop() if back else next(tokens)

    def value(kind, token):
        if kind == "str":
            return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), token[1:-1])
        if kind == "num":
            return int(token)
        return table() if token == "{" else token

    def table():
        out, count = {}, 0
        while True:
            kind, token = take()
            if token == "}":
                return out
            if token in (",", ";"):
                continue
            if token == "[":
                key = value(*take())
                take()                      # ]
                take()                      # =
                out[key] = value(*take())
                continue
            if kind == "name":
                after = take()
                if after[1] == "=":
                    out[token] = value(*take())
                    continue
                back.append(after)
            count += 1
            out[count] = value(kind, token)

    try:
        return table() if take()[1] == "{" else None
    except (StopIteration, TypeError, RecursionError):
        return None


def rows(table):
    """The items without a key of a lua_table() dict, in order."""
    return [table[k] for k in sorted(k for k in table if isinstance(k, int))] if isinstance(table, dict) else []


def menu_note(text, var):
    """(note, group) from `<var>.menu = {...}`, the command's own description of itself; (None, None) without one."""
    m = re.search(r"^\s*%s\.menu\s*=\s*(?=\{)" % re.escape(var), text, re.M)
    menu = lua_table(text, m.end()) if m else None
    if not menu or not isinstance(menu.get("what"), str):
        return None, None
    note = {k: menu[k] for k in ("what", "effect", "warn") if isinstance(menu.get(k), str)}
    how = [[r[1], r[2] if isinstance(r.get(2), str) else ""] for r in rows(menu.get("how"))
           if isinstance(r, dict) and isinstance(r.get(1), str)]
    if how:
        note["how"] = how
    group = menu.get("group")
    return note, group if isinstance(group, str) else None


def prop_changes(text):
    """[(command name, 'permission' | 'parameters', value)] a module file sets on commands after they load."""
    out = []
    m = _TIERS.search(text)
    if m and "cmdprops.permission" in text:
        for level, names in (lua_table(text, m.end()) or {}).items():
            if isinstance(level, int):
                out += [(n, "permission", level) for n in rows(names) if isinstance(n, str)]
    for name, prop, value in _SET_PROP.findall(text):
        out.append((name, prop, int(value) if prop == "permission" else value.strip("'")))
    return out


# ---------------------------------------------------------------- one file's header and props
def header_lines(text):
    """The comment block at the top of a Lua file, without the '--' marks and the ------ rules."""
    out = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            if out:
                out.append("")
            continue
        if not line.startswith("--"):
            break
        body = line[2:]
        if body.startswith("-") and set(body) <= {"-", " "}:
            continue
        if body.startswith("[[") or body.startswith("-@"):
            break
        out.append(body[1:] if body.startswith(" ") else body.lstrip())
    while out and out[-1] == "":
        out.pop()
    return out


def comment_above(lines, index):
    """The '--' lines just above line `index` (0-based), in order."""
    out = []
    i = index - 1
    while i >= 0 and lines[i].strip().startswith("--"):
        body = lines[i].strip()[2:]
        if not (body.startswith("-") and set(body) <= {"-", " "}) and not body.startswith("-@"):
            out.append(body[1:] if body.startswith(" ") else body.lstrip())
        i -= 1
    return list(reversed(out))


def split_header(lines, name):
    """(summary, details, usage) from header lines. Understands the stock 'func:' / 'desc:' style and free text."""
    summary, details, usage = "", [], []
    in_desc = False
    for line in lines:
        low = line.lower()
        if low.startswith("func:"):
            func = line[5:].strip()
            if func and (" " in func):
                usage.append("!" + func.lstrip("!"))
            in_desc = False
            continue
        if low.startswith("desc:"):
            summary = line[5:].strip()
            in_desc = True
            continue
        if low.startswith("note:"):
            details.append(line[5:].strip())
            continue
        if in_desc and line:
            details.append(line.strip())
            continue
        stripped = line.strip()
        if stripped.startswith("!" + name) and not summary and not details:
            usage.append(re.split(r"\s{2,}", stripped)[0])
        details.append(line)
    if not summary:
        for i, line in enumerate(details):
            if line.strip():
                summary = line.strip()
                details = details[i + 1:]
                break
    while details and not details[0].strip():
        details.pop(0)
    return summary, details, usage


def usage_lines(text, name):
    """The '!name ...' strings the command prints (its own help line), at most 4."""
    out = []
    pattern = re.compile(r"(['\"])(!%s(?:\s[^'\"\n]*)?)\1" % re.escape(name), re.IGNORECASE)
    for m in pattern.finditer(text):
        line = m.group(2).strip()
        if "%" in line or line[len(name) + 1:].startswith(":") or (line.lower() == "!" + name.lower() and out):
            continue
        if line not in out:
            out.append(line)
        if len(out) == 4:
            break
    return out


_PROSE = re.compile(r"(is|are|was|not|needs|has|have|the|you|your|did|does|can|will)", re.I)


def looks_like_usage(line):
    """'!zone <zone ID>' yes; '!gearup is not for hardcore characters.' no. Cuts a ' - meaning' or ': meaning' tail."""
    head = re.split(r"\s+-\s+|:\s", line.replace("\\n", " "), 1)[0].strip()
    if head.endswith("\\"):
        return None
    rest = head.split(None, 1)[1] if " " in head else ""
    if "XI" in rest or re.search(r"(19|20)\d\d", rest) or len(rest.split()) > (14 if "<" in rest else 8) or head.endswith("."):
        return None
    if not rest or any(ch in rest for ch in "<[(|{") or (len(rest.split()) <= 3 and not _PROSE.search(rest)):
        return head
    return None


def describe_params(params):
    """'si' -> ['word', 'number']"""
    return [PARAM_KINDS.get(p, p) for p in params or ""]


def parse_stock(text, name, source):
    """One scripts/commands/<name>.lua file."""
    perm = _PERMISSION.search(text)
    params = _PARAMETERS.search(text)
    summary, details, usage = split_header(header_lines(text), name)
    for line in usage_lines(text, name):
        if line not in usage:
            usage.append(line)
    return {
        "name": name,
        "level": int(perm.group(1)) if perm else MAX_LEVEL,
        "params": params.group(1) if params else "",
        "summary": summary,
        "details": details,
        "usage": usage,
        "source": source,
        "kind": "stock",
        "_xifo": "XI: Forever Offline" in text,
    }


def _props_for(text, var, at):
    """(permission, parameters) of the command table `var` registered at offset `at`."""
    if var and var != "{":
        short = var.split(".")[-1]
        m = re.search(r"%s\.cmdprops\s*=\s*\{([^}]*)\}" % re.escape(var), text)
        if not m:
            m = re.search(r"\b%s\s*=\s*\{.*?cmdprops\s*=\s*\{([^}]*)\}" % re.escape(short), text, re.S)
        if m:
            perm, params = _PERMISSION.search(m.group(1)), _PARAMETERS.search(m.group(1))
            if perm:
                return int(perm.group(1)), params.group(1) if params else ""
    else:
        body = text[at:at + 600]
        perm, params = _PERMISSION.search(body), _PARAMETERS.search(body)
        if perm:
            return int(perm.group(1)), params.group(1) if params else ""
    before = list(_PERMISSION.finditer(text, 0, at))
    perm = before[-1] if before else _PERMISSION.search(text, at)
    params_before = list(_PARAMETERS.finditer(text, 0, at))
    params = params_before[-1] if params_before else _PARAMETERS.search(text, at)
    if not perm:
        return MAX_LEVEL, ""
    return int(perm.group(1)), params.group(1) if params else ""


def parse_module(text, source):
    """Every command a module file registers."""
    out = []
    lines = text.splitlines()
    head = header_lines(text)
    for m in _REGISTER.finditer(text):
        name = m.group(2)
        if not name:
            # a name held in a variable (fpxport: M.config.commandName = 'port')
            key = m.group(3).split(".")[-1]
            found = re.search(r"\b%s\s*=\s*['\"](\w+)['\"]" % re.escape(key), text)
            if not found:
                continue
            name = found.group(1)
        level, params = _props_for(text, m.group(4), m.start())
        own = []
        var = m.group(4)
        if var and var != "{":
            short = var.split(".")[-1]
            for i, line in enumerate(lines):
                if re.match(r"\s*(local\s+)?%s\s*=" % re.escape(short), line):
                    own = comment_above(lines, i)
                    break
        summary, details, usage = split_header(own or head, name)
        if own:
            _, more, more_usage = split_header(head, name)
            usage += [u for u in more_usage if u not in usage]
        for line in usage_lines(text, name):
            if line not in usage:
                usage.append(line)
        cmd = {"name": name, "level": level, "params": params, "summary": summary, "details": details[:40],
               "usage": usage, "source": source, "kind": "module", "table": var if var and var != "{" else None}
        note, group = menu_note(text, cmd["table"]) if cmd["table"] else (None, None)
        if note:
            cmd["menu"] = note
            if group:
                cmd["menu_group"] = group
        out.append(cmd)
    return out


# ---------------------------------------------------------------- which module files the server loads
def loaded_module_files(server):
    """The .lua files modules/init.txt loads, in order (folders listed there are walked, tests left out)."""
    root = os.path.join(server, "modules")
    init = os.path.join(root, "init.txt")
    files = []
    try:
        with open(init, "r", encoding="utf-8-sig") as f:
            entries = [ln.split("#", 1)[0].strip() for ln in f]
    except OSError:
        return files
    for entry in entries:
        if not entry:
            continue
        path = os.path.normpath(os.path.join(root, entry.rstrip("/\\")))
        if os.path.isfile(path):
            if path.endswith(".lua"):
                files.append(path)
            continue
        if not os.path.isdir(path):
            continue
        for dirpath, dirnames, filenames in os.walk(path):
            dirnames[:] = sorted(d for d in dirnames if d not in ("tests", "test", "disabled"))
            files += [os.path.join(dirpath, n) for n in sorted(filenames) if n.endswith(".lua")]
    # files a loaded file requires (extras.lua: pcall(require, 'modules/custom/lua/extras') from crowds.lua)
    seen, ordered, i = set(), [], 0
    queue = list(files)
    while i < len(queue):
        f = queue[i]
        i += 1
        if f in seen:
            continue
        seen.add(f)
        ordered.append(f)
        try:
            with open(f, "r", encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError:
            continue
        for m in _REQUIRE.finditer(text):
            target = os.path.normpath(os.path.join(server, m.group(1) + ".lua"))
            if os.path.isfile(target) and target not in seen:
                queue.append(target)
    return ordered


# ---------------------------------------------------------------- the !help lines
def help_topics(text):
    """{command: {'topic': name, 'lines': [...]}} from help_command.lua's TOPICS table."""
    out = {}
    for block in re.finditer(r"\{\s*'(\w+)',\s*'[^']*',\s*\{(.*?)\}\s*(?:,\s*gmOnly\s*=\s*true\s*)?\}", text, re.S):
        topic = block.group(1)
        for line in re.findall(r"'((?:[^'\\]|\\.)*)'", block.group(2)):
            line = line.replace("\\'", "'")
            # "  |  " (two spaces) separates commands; " | " is a choice inside one ("on | off")
            for part in re.split(r"\s{2,}\|\s{2,}", line):
                m = re.match(r"!(\w+)", part.strip())
                if not m:
                    continue
                entry = out.setdefault(m.group(1), {"topic": topic, "lines": []})
                if part.strip() not in entry["lines"]:
                    entry["lines"].append(part.strip())
    return out


def load_notes(path=NOTES_PATH):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"levels": [], "groups": {}, "commands": {}}


def _read(path):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read()


# ---------------------------------------------------------------- where each command comes from
ORIGINS = ("lsb", "phoenix", "xifo", "mine")
XIFO_START_FALLBACK = "2026-11-14"   # the first "XI: Forever Offline" commit, if the history does not show one
BIG_COMMIT = 40                      # a commit that touches more command files than this is a clean-up, not a change


def _git(server, *args):
    # (2.17.5) CREATE_NO_WINDOW: the monitor runs under pythonw with no console, so each git (one per Commands page
    # look, five more after a new commit) flashed a console window of its own
    import subprocess
    run = subprocess.run(["git", "-C", server, *args], capture_output=True, text=True, encoding="utf-8",
                         errors="replace", timeout=30, env=dict(os.environ, GIT_OPTIONAL_LOCKS="0"),
                         creationflags=0x08000000 if os.name == "nt" else 0)
    if run.returncode != 0:
        raise RuntimeError(run.stderr.strip() or "git failed")
    return run.stdout


def parse_log(text):
    """'git log --name-only --format=@<email>|<date>|<subject>' -> [(email, date, subject, [paths])], newest first."""
    out, cur = [], None
    for line in text.splitlines():
        if line.startswith("@"):
            email, date, subject = (line[1:].split("|", 2) + ["", ""])[:3]
            cur = (email.lower(), date, subject, [])
            out.append(cur)
        elif line.strip() and cur is not None:
            cur[3].append(line.strip())
    return out


def author_classes(first_dates, phoenix_emails, me, xifo_start, also=()):
    """email -> 'mine' | 'xifo' | 'phoenix' | 'lsb'.
    also: other e-mail addresses of yours.
    XIFO's people are the ones whose first commit in the history comes on or after XIFO's first commit; Phoenix's are
    the people who made modules/phoenix; everyone else came with LandSandBoat."""
    out = {}
    for email, first in first_dates.items():
        if (me and email == me) or email in also:
            out[email] = "mine"
        elif first >= xifo_start:
            out[email] = "xifo"
        elif email in phoenix_emails:
            out[email] = "phoenix"
        else:
            out[email] = "lsb"
    return out


_HISTORY_CACHE = {}
_HISTORY_LOCK = threading.Lock()     # (2.10.7) one reading at a time: a second asker waits and takes the first one's


def git_history(server):
    """What git knows about the command files: who added each one and who changed it later. None without git.
    Kept until the server folder gets a new commit (reading it takes about half a second)."""
    if not os.path.exists(os.path.join(server, ".git")):
        return None
    with _HISTORY_LOCK:
        try:
            head = _git(server, "rev-parse", "HEAD").strip()
        except Exception:
            return None
        cached = _HISTORY_CACHE.get(server)
        if cached and cached[0] == head:
            return cached[1]
        history = _read_history(server)
        if history is not None:
            _HISTORY_CACHE[server] = (head, history)
        return history


def _read_history(server):
    # (2.10.7) the git commands run side by side: one after another they took 2.3 s, side by side about 0.6 s
    with ThreadPoolExecutor(max_workers=6) as pool:
        me_job = pool.submit(_git, server, "config", "user.email")
        name_job = pool.submit(_git, server, "config", "user.name")
        authors_job = pool.submit(_git, server, "log", "--format=%ae|%ad|%an", "--date=short")
        subjects_job = pool.submit(_git, server, "log", "--format=%ad|%s", "--date=short")
        phoenix_job = pool.submit(_git, server, "log", "--format=%ae", "--", "modules/phoenix*")
        commits_job = pool.submit(_git, server, "log", "--name-only", "--format=@%ae|%ad|%s", "--date=short",
                                  "--", "scripts/commands", "modules")
    try:
        me = me_job.result().strip().lower()
    except Exception:
        me = ""
    try:
        name = name_job.result().strip()
    except Exception:
        name = ""
    try:
        first_dates, also = {}, set()
        for line in authors_job.result().splitlines():
            email, date, author = (line.split("|", 2) + ["", ""])[:3]
            email = email.lower()
            if name and author == name:
                also.add(email)             # an older address of yours (a commit keeps the one it was made with)
            if date and (email not in first_dates or date < first_dates[email]):
                first_dates[email] = date
        starts = [ln for ln in subjects_job.result().splitlines()
                  if ln.partition("|")[2].startswith("XI: Forever Offline")]
        xifo_start = min(ln.partition("|")[0] for ln in starts) if starts else XIFO_START_FALLBACK
        phoenix_emails = {e.lower() for e in phoenix_job.result().split()}
        commits = parse_log(commits_job.result())
    except Exception:
        return None
    classes = author_classes(first_dates, phoenix_emails, me, xifo_start, also)
    added, changed = {}, {}
    for email, date, _subject, paths in commits:            # newest first: the last "added" seen is the oldest
        cls = classes.get(email, "lsb")
        lua = [p for p in paths if p.endswith(".lua")]
        for p in lua:
            added[p] = (cls, date)
        if len(lua) > BIG_COMMIT:
            continue
        for p in lua:
            changed.setdefault(p, []).append((cls, date))
    return {"added": added, "changed": changed, "xifo_start": xifo_start, "me": me}


def origin_by_folder(source, text_has_xifo):
    """Without git (a player's copy): the folder decides, and a stock file that names XI: Forever Offline is XIFO's."""
    if source.startswith("modules/phoenix"):
        return "phoenix"
    if source.startswith("modules/"):
        return "xifo"
    return "xifo" if text_has_xifo else "lsb"


def set_origin(cmd, history, overrides):
    """cmd['origin'] (lsb, phoenix, xifo, mine), how it was decided, when it was added, who changed it since."""
    source = cmd["source"]
    if history is not None:
        first = history["added"].get(source)
        if first is None:
            # in a git folder but in no commit: a file made on this PC and not committed yet
            cmd["origin"], cmd["origin_how"] = "mine", "new"
        else:
            cmd["origin"], cmd["origin_how"], cmd["added"] = first[0], "git", first[1]
            later = []
            for cls, _date in history["changed"].get(source, []):
                if cls != cmd["origin"] and cls in ("xifo", "mine") and cls not in later:
                    later.append(cls)
            if later:
                cmd["changed_by"] = sorted(later, key=ORIGINS.index)
    else:
        cmd["origin"], cmd["origin_how"] = origin_by_folder(source, cmd.pop("_xifo", False)), "folder"
    cmd.pop("_xifo", None)
    if cmd["name"] in overrides and overrides[cmd["name"]] in ORIGINS:
        cmd["origin"], cmd["origin_how"] = overrides[cmd["name"]], "note"


# ---------------------------------------------------------------- everything together
def read_commands(server, notes=None, history="git"):
    """Every command the server has, with its level, usage, description, notes and origin. Sorted by level, then name.
    history: "git" reads the server folder's git history; None means none (the folder decides); or a git_history() dict."""
    notes = notes if notes is not None else load_notes()
    if history == "git":
        history = git_history(server)
    rel = lambda p: os.path.relpath(p, server).replace("\\", "/")  # noqa: E731
    found, errors, changes = {}, [], []

    stock_dir = os.path.join(server, "scripts", "commands")
    try:
        names = sorted(n for n in os.listdir(stock_dir) if n.endswith(".lua"))
    except OSError:
        names = []
        errors.append("no scripts/commands folder in %s" % server)
    for n in names:
        path = os.path.join(stock_dir, n)
        try:
            found[n[:-4]] = parse_stock(_read(path), n[:-4], rel(path))
        except OSError as e:
            errors.append("%s: %s" % (rel(path), e))

    for path in loaded_module_files(server):
        try:
            text = _read(path)
        except OSError as e:
            errors.append("%s: %s" % (rel(path), e))
            continue
        changes += [(n, prop, value, rel(path)) for n, prop, value in prop_changes(text)]
        if "registerCommand" not in text:
            continue
        tables = {}
        for cmd in parse_module(text, rel(path)):
            first = tables.get(cmd["table"]) if cmd["table"] else None
            if first is not None:
                # one command table under two names (!th and !TH): one entry, the other name an alias
                first.setdefault("aliases", []).append(cmd["name"])
                found.pop(cmd["name"], None)
                continue
            if cmd["table"]:
                tables[cmd["table"]] = cmd
            if cmd["name"] in found:
                cmd["replaces"] = found[cmd["name"]]["source"]
            found[cmd["name"]] = cmd

    # a level set after the files loaded is the one the game checks
    for name, prop, value, source in changes:
        for cmd in found.values():
            if name == cmd["name"] or name in cmd.get("aliases", []):
                if prop == "parameters":
                    cmd["params"] = value
                else:
                    cmd["level"], cmd["level_by"] = value, source

    help_path = os.path.join(server, "modules", "custom", "late", "help_command.lua")
    try:
        topics = help_topics(_read(help_path))
    except OSError:
        topics = {}

    group_of = {}
    for group, members in (notes.get("groups") or {}).items():
        for member in members:
            group_of[member] = group
    hand = notes.get("commands") or {}

    out = []
    for name, cmd in list(found.items()):
        cmd.pop("table", None)
        lower = [a for a in cmd.get("aliases", []) if a == a.lower()]
        if name != name.lower() and lower:
            # show !th rather than !TH
            cmd["aliases"] = [a for a in cmd["aliases"] if a != lower[0]] + [name]
            name = cmd["name"] = lower[0]
        names = [name.lower()] + [a.lower() for a in cmd.get("aliases", [])]
        usage = []
        for u in cmd["usage"]:
            u = looks_like_usage(u)
            if u and u not in usage and any(u.lower() == "!" + n or u.lower().startswith("!" + n + " ") for n in names):
                usage.append(u)
        cmd["usage"] = usage
        info = topics.get(name)
        if info:
            cmd["topic"] = info["topic"]
            cmd["help"] = info["lines"]
        cmd["param_kinds"] = describe_params(cmd["params"])
        set_origin(cmd, history, notes.get("origins") or {})
        menu, menu_group = cmd.pop("menu", None), cmd.pop("menu_group", None)
        cmd["group"] = group_of.get(name) or menu_group or guess_group(cmd)
        note = hand.get(name) or menu
        if note:
            cmd["note"] = note
        cmd["level"] = max(0, min(MAX_LEVEL, cmd["level"]))
        out.append(cmd)
    out.sort(key=lambda c: (c["level"], c["name"].lower()))
    return {"commands": out, "levels": notes.get("levels") or [], "errors": errors,
            "origins_from": "git" if history is not None else "folder"}


_GUESS = [
    ("Look-ups (read only)", r"^(get|check|has)|^where$|^time$|^uptime$|^build$|^debuginfo$|^dynavars$"),
    ("Squad and party", r"squad|^sq|gambit|trust|^idle$|^actions$|^bard$|^gsq$|party|^date$"),
    ("Server and debug", r"^reload|^rebuild|^gc_|crash|^sleep$|debug|^exec$|^check|navmesh|packet|^test|^cs$|^ls$|"
                         r"^hotswap|^entity|getlocalvar|setlocalvar|^getmod$|^setmod$|^mobmod|watch|^logs?\b|^tracy"),
    ("Moderation and accounts", r"jail|pardon|promote|^gm|togglegm|^hide|^kick|^ban|account|^mute"),
    ("Items and gil", r"item|gil|^give|bag|^setbag|pearl|^tm(give|shop)?$|^extracasket|^deliverybox|^betagifts|"
                      r"^startergear|^gearup|cbdl|^addfish|bazaar|storage"),
    ("Travel and position", r"^zone|^goto|^pos|^speed|^return|^bring|^warp|home|^homepoints|mount|^choco|^port|"
                            r"^tele|^jump|^up$|^down$|^setpos|^mog"),
    ("Quests, missions and fame", r"quest|mission|fame|^skip|keyitem|^cb|^rse$|^completeall|title|^setrank|^nation|"
                                  r"mentor|^dollpeek"),
    ("Monsters and battle", r"mob|^spawn|^despawn|^npc|^th$|enmity|^stun|^hp$|^mp$|^tp$|^kill|^raise|battlefield|"
                            r"^dyna|^treants|^naga|^fafnir|claim|^instakill|^godmode|effect|^reset|^sandbox|^nm"),
    ("World, time and weather", r"time|weather|^bots|^crowd|^extras|^conquest|^campaign|^beseiged|^besieged|garrison|"
                                r"^moon|^vana|^season|^spin"),
    ("Your character", r"level|^job|^changejob|^changesjob|^cap|spell|skill|merit|^exp|^giveexp|^hardcore|^hcicons|"
                       r"^dropsub|^race|^look|^costume|^animation|^setmerits|^addall|^help|^resetsp|^set|^get|^add|^del"),
]


def guess_group(cmd):
    if cmd.get("topic") in ("squad", "gear", "fight", "camp", "chat"):
        return "Items and gil" if cmd["name"] in ("startergear", "gearup") else "Squad and party"
    if cmd.get("topic") == "bots":
        return "World, time and weather"
    for group, pattern in _GUESS:
        if re.search(pattern, cmd["name"], re.I):
            return group
    return "Other"
