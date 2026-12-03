"""Makes the World monitor's icons from art/icon-source.png: world_monitor/icon-<size>.png (the page's tab icon and
header logo) and world_monitor/icon.ico (the desktop shortcut, tools/make_desktop_shortcut.py).

    python tools/make_icon.py

The source is a square picture of a rounded tile on a plain background. Each size is the picture scaled down
(high-quality bicubic) and cut to the tile's rounded shape with a smooth edge, so the corners are transparent. The
.ico holds PNG images at 16 to 256 px. Windows only: it draws with Windows' own System.Drawing through PowerShell (no
Python packages needed).
"""
import os
import struct
import subprocess
import sys

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # this project
SOURCE = os.path.join(ROOT_DIR, "art", "icon-source.png")
PAGE_DIR = os.path.join(ROOT_DIR, "world_monitor")
ICO = os.path.join(PAGE_DIR, "icon.ico")
PNG_SIZES = (16, 32, 48, 64, 128, 180, 256)      # the page uses 16 / 32 (tab), 64 (header), 180 (phones); README 128
ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)
RADIUS = 0.215                                   # the tile's corner radius, as a share of its width (measured)
INSET = 0.006                                    # cut a hair inside the tile, so no background shows at the edge

SCRIPT = r"""
param([string]$Source, [string]$Out, [int]$Size, [double]$Radius, [double]$Inset)
Add-Type -AssemblyName System.Drawing
$src = [System.Drawing.Image]::FromFile($Source)
$tmp = New-Object System.Drawing.Bitmap $Size, $Size
$g = [System.Drawing.Graphics]::FromImage($tmp)
$g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
$g.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
$g.DrawImage($src, 0, 0, $Size, $Size)
$g.Dispose()
$bmp = New-Object System.Drawing.Bitmap $Size, $Size, ([System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
$g.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
$g.Clear([System.Drawing.Color]::Transparent)
$i = $Size * $Inset
$w = $Size - 2 * $i
$d = 2 * $Size * $Radius
$p = New-Object System.Drawing.Drawing2D.GraphicsPath
$p.AddArc($i, $i, $d, $d, 180, 90)
$p.AddArc($i + $w - $d, $i, $d, $d, 270, 90)
$p.AddArc($i + $w - $d, $i + $w - $d, $d, $d, 0, 90)
$p.AddArc($i, $i + $w - $d, $d, $d, 90, 90)
$p.CloseFigure()
$brush = New-Object System.Drawing.TextureBrush $tmp
$g.FillPath($brush, $p)
$g.Dispose()
$bmp.Save($Out, [System.Drawing.Imaging.ImageFormat]::Png)
$bmp.Dispose(); $tmp.Dispose(); $src.Dispose()
"""


def render(size, out, source=SOURCE):
    """Draws one size to out (a PNG) through PowerShell."""
    script = os.path.join(os.path.dirname(out), "_make_icon.ps1")
    with open(script, "w", encoding="utf-8") as f:
        f.write(SCRIPT)
    try:
        res = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script, "-Source", source,
                              "-Out", out, "-Size", str(size), "-Radius", str(RADIUS), "-Inset", str(INSET)],
                             capture_output=True, text=True)
    finally:
        os.remove(script)
    if res.returncode != 0 or not os.path.isfile(out):
        raise RuntimeError("drawing %d px failed: %s" % (size, (res.stderr or res.stdout).strip()))


def ico(pngs):
    """An .ico file holding PNG images: pngs is [(size, png bytes)]."""
    out = struct.pack("<HHH", 0, 1, len(pngs))
    offset = 6 + 16 * len(pngs)
    for size, data in pngs:
        dim = 0 if size >= 256 else size
        out += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    return out + b"".join(data for _, data in pngs)


def main():
    if os.name != "nt":
        print("tools/make_icon.py draws with Windows' System.Drawing: run it on Windows.")
        return 1
    made = {}
    for size in sorted(set(PNG_SIZES) | set(ICO_SIZES)):
        out = os.path.join(PAGE_DIR, "icon-%d.png" % size)
        render(size, out)
        with open(out, "rb") as f:
            made[size] = f.read()
        if size not in PNG_SIZES:
            os.remove(out)                      # (only in the .ico)
    with open(ICO, "wb") as f:
        f.write(ico([(s, made[s]) for s in ICO_SIZES]))
    print("wrote %s and icon-<size>.png at %s" % (ICO, ", ".join(map(str, PNG_SIZES))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
