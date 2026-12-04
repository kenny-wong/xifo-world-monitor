"""(2.17.5) No flashing console windows: the World monitor runs under pythonw (no console), so on Windows every console
program it starts (git, tasklist, typeperf, nvidia-smi, powershell...) opens a terminal window of its own for a moment
unless it is started with CREATE_NO_WINDOW. This reads the program files and checks that every subprocess call in
them passes creationflags (the tools/ scripts are run by hand from a console and are not checked).

No game server, database or kit needed.

    python tests/test_world_monitor_no_window.py
"""
import ast
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))

passed = failed = 0


def check(ok, what):
    global passed, failed
    if ok:
        passed += 1
        print("  ok   %s" % what)
    else:
        failed += 1
        print("  FAIL %s" % what)


def unhidden_calls(path):
    """subprocess.run / Popen / check_output / call calls in a file that do not pass creationflags, as line numbers.
    A call that only runs off Windows (inside `if os.name != "nt":`) is left alone."""
    with open(path, "r", encoding="utf-8") as f:
        tree = ast.parse(f.read())
    posix_only = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.If) and "os.name != \"nt\"" in ast.unparse(node.test).replace("'", "\""):
            for inner in node.body:
                posix_only.update(id(n) for n in ast.walk(inner))
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or id(node) in posix_only:
            continue
        func = node.func
        if not (isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id == "subprocess"
                and func.attr in ("run", "Popen", "check_output", "call", "check_call")):
            continue
        if not any(k.arg in ("creationflags", None) for k in node.keywords):
            found.append(node.lineno)
    return found


print("== every console program the monitor starts is hidden (creationflags)")
names = sorted(n for n in os.listdir(ROOT) if n.startswith("world_monitor") and n.endswith(".py"))
check(len(names) > 5, "the program files are found (%d)" % len(names))
for name in names:
    lines = unhidden_calls(os.path.join(ROOT, name))
    check(not lines, "%s%s" % (name, (": no creationflags at line %s" % ", ".join(map(str, lines))) if lines else ""))

print()
print("%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
