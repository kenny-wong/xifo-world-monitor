"""Item details for the NM cards' drops, as the World monitor shows them: the client's own icon, name and description
(English and Japanese), the item's type (its auction house category), Rare / Ex, the level, jobs and slot of gear, the
stack, the shop price and what the item is used for (nm_data.json "uses": the NM it calls at a ???, quests, missions,
battlefields, trades).

The English texts and icons come through the World monitor's reader (world_monitor_items.Items); the Japanese ones
from the client's Japanese item files (file ids 4-9 and a later run around 0xD8F0), which use the same records with two
texts (name, description). item_basic.sql (the server's) gives the type, flags, stack and price.

Used by extract_points.py:
    info = ItemDetails(client_dir, server_dir, nm_items, nm_uses, icon_dir, cache_dir)
    info.row(key)  -> {"id", "c", "t", "w", "f", "st", "g", "lv", "j", "s", "de", "dj", "u", "ic"} (empty values left out)
Icons are written to icon_dir/<id>.png (32 x 32).
"""
import os
import re
import struct
from pathlib import Path

import world_monitor_items as wi  # noqa: E402  (the World monitor folder is on sys.path)
import world_monitor_maps as wm  # noqa: E402

# the Japanese client's item files (the reader keeps the ones whose records run in id order)
JA_FILES = [4, 5, 6, 7, 8, 9] + list(range(0xD8E0, 0xD970))
# FFXI's element marks (0xEF + one of these) in Japanese texts
JA_ELEMENTS = {0x1F: "【火】", 0x20: "【氷】", 0x21: "【風】", 0x22: "【土】", 0x23: "【雷】", 0x24: "【水】", 0x25: "【光】",
               0x26: "【闇】"}
# item_basic flags kept for the card: bit 1 Rare, 2 Ex, 4 not on the auction house, 8 shops won't buy it
FLAGS = {"FLAG_RARE": 1, "FLAG_EX": 2, "FLAG_NOAUCTION": 4, "FLAG_NOSALE": 8}


def decode_ja(raw):
    """A Japanese item text: Shift JIS walked character by character (0xEF can be a second byte there), with the
    element marks as 【火】 etc."""
    out, chunk, i = [], bytearray(), 0
    while i < len(raw):
        b = raw[i]
        if b == 0xEF and i + 1 < len(raw) and raw[i + 1] in JA_ELEMENTS:
            out.append(chunk.decode("cp932", "replace"))
            chunk = bytearray()
            out.append(JA_ELEMENTS[raw[i + 1]])
            i += 2
            continue
        if (0x81 <= b <= 0x9F or 0xE0 <= b <= 0xFC) and i + 1 < len(raw):
            chunk += raw[i:i + 2]
            i += 2
            continue
        chunk.append(b)
        i += 1
    out.append(chunk.decode("cp932", "replace"))
    return "".join(out).replace("\r", "").strip()


def ja_strings(record):
    """The texts of a Japanese record (the same string table as the English ones), decoded as Japanese."""
    for at in range(0x08, 0x100, 4):
        count = struct.unpack_from("<I", record, at)[0]
        if not 1 <= count <= 10:
            continue
        texts, ok = [], True
        for k in range(count):
            off, kind = struct.unpack_from("<II", record, at + 4 + k * 8)
            if not 0 < off < wi.ICON_AT or kind > 1:
                ok = False
                break
            if kind == 0:
                start = at + off + 28
                end = record.find(b"\x00", start, wi.ICON_AT)
                texts.append(decode_ja(record[start:end if end >= 0 else wi.ICON_AT]))
        if ok and texts and texts[0]:
            return texts
    return []


class JaItems(wi.Items):
    """The World monitor's reader on the Japanese item files."""

    def _index(self):
        if self.files is not None:
            return self.files
        saved = wi.ITEM_FILES
        wi.ITEM_FILES = JA_FILES
        try:
            self.files = None
            return super()._index()
        finally:
            wi.ITEM_FILES = saved

    def text(self, item_id):
        if item_id not in self.texts:
            data = self.record(item_id)
            texts = ja_strings(data) if data else []
            self.texts[item_id] = {"name": texts[0], "desc": texts[1] if len(texts) >= 2 else ""} if texts else None
        return self.texts[item_id]


def read_item_basic(server):
    """item_basic.sql -> {item id: (type, stack, flag bits, ah category, base sell)}."""
    path = Path(server) / "sql" / "item_basic.sql"
    text = path.read_text(encoding="utf-8", errors="replace")
    var = {m.group(1): int(m.group(2)) for m in re.finditer(r"^SET @(\w+)\s*=\s*(\d+);", text, re.M)}

    def value(expr):
        total = 0
        for part in expr.split("|"):
            part = part.strip()
            if part.startswith("@"):
                total |= var.get(part[1:], 0)
            elif part.isdigit():
                total |= int(part)
        return total

    def flag_bits(expr):
        names = {p.strip().lstrip("@") for p in expr.split("|")}
        num = sum(int(p) for p in expr.split("|") if p.strip().isdigit())
        return sum(bit for name, bit in FLAGS.items() if name in names or num & var.get(name, 0))

    out = {}
    row = re.compile(r"^INSERT INTO `item_basic` VALUES \((\d+),\d+,'(?:[^'\\]|\\.)*','(?:[^'\\]|\\.)*',"
                     r"'(?:[^'\\]|\\.)*',([^,]+),(\d+),([^,]+),([^,]+),(\d+)\);", re.M)
    for m in row.finditer(text):
        out[int(m.group(1))] = (value(m.group(2)), int(m.group(3)), flag_bits(m.group(4)), value(m.group(5)), int(m.group(6)))
    return out


def read_weapon_skills(server):
    """item_weapon.sql -> {item id: weapon skill} (1 hand-to-hand ... 12 staff, 25 archery, 26 marksmanship, 27 throwing,
    41 / 42 instruments, 45 handbell, 48 fishing); skill 0 (grips, some ammo) left out."""
    text = (Path(server) / "sql" / "item_weapon.sql").read_text(encoding="utf-8", errors="replace")
    row = re.compile(r"^INSERT INTO `item_weapon` VALUES \((\d+),'(?:[^'\\]|\\.)*',(\d+),", re.M)
    return {int(m.group(1)): int(m.group(2)) for m in row.finditer(text) if int(m.group(2))}


class ItemDetails:
    def __init__(self, client_dir, server_dir, nm_items, nm_uses, icon_dir, cache_dir):
        self.en = wi.Items(client_dir, cache_dir=str(Path(cache_dir) / "en"))
        self.ja = JaItems(client_dir, cache_dir=str(Path(cache_dir) / "ja"))
        self.basic = read_item_basic(server_dir)
        self.skills = read_weapon_skills(server_dir)
        self.nm_items = nm_items or {}
        self.uses = nm_uses or {}
        self.icon_dir = Path(icon_dir)
        self.icon_dir.mkdir(parents=True, exist_ok=True)
        self.icons = 0

    def names(self, key):
        """(English, Japanese) names from the client, else None for each."""
        row = self.nm_items.get(key)
        iid = row[0] if row else None
        en = self.en.text(iid) if iid else None
        ja = self.ja.text(iid) if iid else None
        return (en or {}).get("name"), (ja or {}).get("name") or (row[1] if row else None)

    def row(self, key):
        row = self.nm_items.get(key)
        if not row:
            return {"u": self.uses.get(key)} if self.uses.get(key) else {}
        iid, _ja, _kind, _rare, _ex, lvl, jobs, slot = row
        typ, stack, flags, ah, sell = self.basic.get(iid, (0, 1, 0, 0, 0))
        en = self.en.text(iid) or {}
        ja = self.ja.text(iid) or {}
        icon = self.icon_dir / f"{iid}.png"
        if not icon.exists():
            png = self.en.icon_png(iid)
            if png:
                icon.write_bytes(png)
                self.icons += 1
        out = {
            "id": iid, "c": ah if 0 < ah < 99 else None, "t": typ, "w": self.skills.get(iid), "f": flags, "st": stack if stack > 1 else None,
            "g": sell if sell and not flags & FLAGS["FLAG_NOSALE"] else None, "lv": lvl or None, "j": jobs or None,
            "s": slot or None, "de": (en.get("desc") or "").strip() or None, "dj": ja.get("desc") or None,
            "u": self.uses.get(key) or None, "ic": 1 if icon.exists() else None,
        }
        return {k: v for k, v in out.items() if v}


def available(client_dir):
    return bool(client_dir) and os.path.isdir(client_dir) and bool(wm.dat_path(client_dir, 73))
