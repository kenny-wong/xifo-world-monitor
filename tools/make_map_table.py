"""Makes world_monitor/map_table.json: the FFXI client's own map table (each area's maps, their pictures, scale and
offset), for the World monitor's NMs tab. Windows only, needs the game client:

    python tools/make_map_table.py [<FFXI client folder>]

FFXiMain.dll is packed on disk. Loading it in a 32-bit PowerShell unpacks it; its memory image is copied to a temporary
file and read here. The table is found with the same code signature the Minimap plugin uses (the uint32 0x1C bytes
after the match is its address). 14-byte entries, ending where byte +5 (the scale) is 0:
    +0 int16 zone, +2 int8 map index, +3 uint8 order, +4 uint8 category (low nibble), +5 int8 scale (abs),
    +8 int16 picture index, +0xA int16 offX, +0xC int16 offY
Only these numbers are written. The pictures stay in the client (world_monitor_maps.py reads them on the player's PC).
"""
import json
import os
import re
import struct
import subprocess
import sys
import tempfile

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # this project
OUT = os.path.join(ROOT_DIR, "world_monitor", "map_table.json")
sys.path.insert(0, ROOT_DIR)
import world_monitor_paths as paths  # noqa: E402  (the kit's config.json: ffxi_client_dir)
POWERSHELL32 = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "SysWOW64", "WindowsPowerShell", "v1.0",
                            "powershell.exe")
SIGNATURE = "8A0D????????5333C05684C95774??8A5424188B7424148B7C2410B9"

DUMP = r"""
param([string]$Game, [string]$Out)
Add-Type @"
using System;
using System.Runtime.InteropServices;
public static class K {
  [DllImport("kernel32", CharSet=CharSet.Unicode, SetLastError=true)] public static extern IntPtr LoadLibraryW(string p);
  [DllImport("kernel32", CharSet=CharSet.Unicode, SetLastError=true)] public static extern bool SetDllDirectoryW(string p);
}
"@
[K]::SetDllDirectoryW($Game) | Out-Null
Set-Location $Game
$h = [K]::LoadLibraryW((Join-Path $Game 'FFXiMain.dll'))
if ($h -eq [IntPtr]::Zero) { Write-Error 'LoadLibrary failed'; exit 1 }
$base = $h.ToInt64()
$pe = [Runtime.InteropServices.Marshal]::ReadInt32([IntPtr]($base + 0x3C))
$size = [Runtime.InteropServices.Marshal]::ReadInt32([IntPtr]($base + $pe + 0x50))
$img = New-Object byte[] $size
[Runtime.InteropServices.Marshal]::Copy([IntPtr]$base, $img, 0, $size)
[IO.File]::WriteAllBytes($Out, $img)
"$base"
"""


def signature_regex(sig):
    return re.compile(b"".join(b"." if sig[i:i + 2] == "??" else re.escape(bytes([int(sig[i:i + 2], 16)]))
                               for i in range(0, len(sig), 2)), re.S)


def read_table(img, base):
    """[[zone, map, order, category, scale, picture, offX, offY]] from the unpacked image."""
    matches = [m.start() for m in signature_regex(SIGNATURE).finditer(img)]
    if len(matches) != 1:
        raise RuntimeError("the map table signature matched %d times (expected once)" % len(matches))
    off = struct.unpack_from("<I", img, matches[0] + 0x1C)[0] - base
    rows = []
    while 0 <= off < len(img) - 14:
        zone, idx, order, cat, scale = struct.unpack_from("<hbBBb", img, off)
        if scale == 0:
            break
        pic, off_x, off_y = struct.unpack_from("<hhh", img, off + 8)
        rows.append([zone, idx, order, cat & 15, abs(scale), pic, off_x, off_y])
        off += 14
    return rows


def main(argv):
    game = argv[1] if len(argv) > 1 else None
    if not game:
        with open(paths.kit_file("config.json"), encoding="utf-8-sig") as f:
            game = json.load(f).get("ffxi_client_dir")
    tmp = tempfile.mkdtemp(prefix="xifo-maptable-")
    script, image = os.path.join(tmp, "dump.ps1"), os.path.join(tmp, "ffximain.img")
    with open(script, "w", encoding="utf-8") as f:
        f.write(DUMP)
    out = subprocess.run([POWERSHELL32, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script, "-Game", game,
                          "-Out", image], capture_output=True, text=True, timeout=120)
    if out.returncode != 0:
        print(out.stderr or out.stdout)
        return 1
    base = int(out.stdout.strip().splitlines()[-1])
    with open(image, "rb") as f:
        rows = read_table(f.read(), base)
    os.remove(image)
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write('{"note": "Made by tools/make_map_table.py from the FFXI client\'s map table. Do not edit.",\n'
                ' "columns": ["zone", "map", "order", "category", "scale", "picture", "offX", "offY"],\n "maps": [\n')
        f.write(",\n".join(json.dumps(r) for r in rows))
        f.write("\n]}\n")
    print("%d maps of %d areas -> %s" % (len(rows), len({r[0] for r in rows}), OUT))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
