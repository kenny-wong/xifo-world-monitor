"""Puts a "World monitor" icon on the Windows desktop: it starts the monitor (or finds it running) and opens its page.

    python tools/make_desktop_shortcut.py [--name "World monitor"] [--kit <kit folder>] [--remove]

The shortcut runs start_world_monitor.pyw with pythonw.exe (the Python running this, without a console window),
in this folder, with world_monitor/icon.ico. Running this again replaces it, for example after the project folder
or Python moved. The desktop is Windows' own (OneDrive's Desktop when that is where yours is).
"""
import argparse
import glob
import hashlib
import importlib.util
import os
import shutil
import subprocess
import sys

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # this project

NAME = "World monitor"
ICON = os.path.join(ROOT_DIR, "world_monitor", "icon.ico")
SCRIPT = os.path.join(ROOT_DIR, "start_world_monitor.pyw")
DESCRIPTION = "XI: Forever Offline World monitor: start it and open its page"
ICON_DIR = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "XIFO World Monitor")

PS_MAKE = r"""
$desktop = [Environment]::GetFolderPath('Desktop')
$path = Join-Path $desktop ($env:WM_NAME + '.lnk')
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut($path)
$link.TargetPath = $env:WM_TARGET
$link.Arguments = $env:WM_ARGS
$link.WorkingDirectory = $env:WM_DIR
$link.IconLocation = $env:WM_ICON + ',0'
$link.Description = $env:WM_DESC
$link.Save()
Write-Output $path
"""

PS_REMOVE = r"""
$path = Join-Path ([Environment]::GetFolderPath('Desktop')) ($env:WM_NAME + '.lnk')
if (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path; Write-Output $path }
"""


def start_script():
    spec = importlib.util.spec_from_file_location("start_world_monitor", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def shortcut_fields(name=NAME, kit=None, exe=None):
    """What the shortcut holds (its target, arguments, folder, icon), as the PowerShell below is given them."""
    target = start_script().python_for(exe or sys.executable)
    args = '"%s"' % SCRIPT + (' --kit "%s"' % kit if kit else "")
    return {"WM_NAME": name, "WM_TARGET": target, "WM_ARGS": args, "WM_DIR": ROOT_DIR, "WM_ICON": ICON,
            "WM_DESC": DESCRIPTION}


def icon_copy(icon=ICON, folder=ICON_DIR):
    """The shortcut's icon file: a copy of icon.ico named after its contents (icon-<fingerprint>.ico). Explorer keeps
    the picture it once showed for a file name, so a changed icon under the same name stays old on the desktop; a new
    name is read afresh. Older copies are removed."""
    with open(icon, "rb") as f:
        data = f.read()
    path = os.path.join(folder, "icon-%s.ico" % hashlib.sha256(data).hexdigest()[:12])
    os.makedirs(folder, exist_ok=True)
    for old in glob.glob(os.path.join(folder, "icon-*.ico")):
        if os.path.normcase(old) != os.path.normcase(path):
            try:
                os.remove(old)
            except OSError:
                pass
    if not os.path.isfile(path):
        shutil.copyfile(icon, path)
    return path


def refresh_icons():
    """Asks Explorer to read the desktop's icons again (SHChangeNotify, SHCNE_ASSOCCHANGED)."""
    try:
        import ctypes
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0x0000, None, None)
    except Exception:
        pass


def run_powershell(script, fields, run=subprocess.run):
    """Runs the script with the fields as environment variables (no quoting of paths inside the script)."""
    res = run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script], capture_output=True,
              text=True, env=dict(os.environ, **fields))
    if res.returncode != 0:
        raise RuntimeError((res.stderr or res.stdout or "PowerShell failed").strip())
    return (res.stdout or "").strip()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--name", default=NAME)
    ap.add_argument("--kit", help="the kit folder to give the monitor (it finds it by itself when left out)")
    ap.add_argument("--remove", action="store_true", help="take the icon off the desktop")
    args = ap.parse_args(argv)
    if os.name != "nt":
        print("Desktop shortcuts are made on Windows only.")
        return 1
    if args.remove:
        path = run_powershell(PS_REMOVE, {"WM_NAME": args.name})
        print("removed %s" % path if path else "no %s.lnk on the desktop" % args.name)
        return 0
    if not os.path.isfile(ICON):
        print("world_monitor/icon.ico is missing: python tools/make_icon.py")
        return 1
    fields = shortcut_fields(args.name, os.path.abspath(args.kit) if args.kit else None)
    fields["WM_ICON"] = icon_copy()
    path = run_powershell(PS_MAKE, fields)
    refresh_icons()
    print("made %s\n  runs: %s %s\n  icon: %s" % (path, fields["WM_TARGET"], fields["WM_ARGS"], fields["WM_ICON"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
