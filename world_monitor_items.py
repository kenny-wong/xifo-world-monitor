"""World monitor: items as the game client shows them, for the NM card: the 32 x 32 icon, the in-game name and the
description text (stats, effects), read from the player's own FFXI client folder. Nothing is copied into this program.

Item DATs (found by file id, see world_monitor_maps.dat_path): each holds a run of item ids, one record per item. In this
client a record is 0x1400 bytes (older clients used 0xC00), and every byte is rotated right by 5 bits. In a record:
  +0x00 uint32 item id
  a string table (its place depends on the kind of item, found by its shape): uint32 count, then count x
        (uint32 offset from the table, uint32 type); type 0 = text at table + offset + 28, null-terminated.
        The texts are: name, (article), singular, plural, description.
  +0x280 uint32 icon size, +0x284 the icon: flag byte, 16-byte name, BITMAPINFOHEADER (32 x 32, 8 bit), a
        256-colour BGRA palette (alpha 0..128) and the pixels, rows bottom-up.
"""
import os
import struct
import threading

import world_monitor_maps as maps
import world_monitor_paths as paths

RECORD = 0x1400
OLD_RECORD = 0xC00
ICON_AT = 0x280
# file ids that hold items (general, usable, weapons, armour, puppet, currency and the later "2" files)
ITEM_FILES = [73, 74, 75, 76, 77, 91] + list(range(0xD970, 0xD980))
# (2.73.0) the Japanese item files (the same records, Japanese texts), for the quest guide's names
JA_FILES = [4, 5, 6, 7, 8, 9] + list(range(0xD8E0, 0xD970))
# FFXI's own element marks inside texts (0xEF followed by one of these)
ELEMENT_MARKS = {0x1F: "[Fire]", 0x20: "[Ice]", 0x21: "[Wind]", 0x22: "[Earth]", 0x23: "[Lightning]", 0x24: "[Water]",
                 0x25: "[Light]", 0x26: "[Dark]"}


JA_MARKS = dict(zip(ELEMENT_MARKS, ("【火】", "【氷】", "【風】", "【土】", "【雷】", "【水】", "【光】", "【闇】")))


UNROTATED = bytes(((b >> 5) | (b << 3)) & 0xFF for b in range(256))


def unrotate(data):
    """Undo the item DATs' byte rotation (each byte rotated right by 5 bits)."""
    return data.translate(UNROTATED)


def decode_text(raw, ja=False):
    """An item text: FFXI's element marks as words, the rest as Shift JIS (plain ASCII for the English client). ja: a
    Japanese text, where 0xEF can also be the second byte of a character."""
    marks = JA_MARKS if ja else ELEMENT_MARKS
    out, chunk, i = [], bytearray(), 0
    while i < len(raw):
        b = raw[i]
        if b == 0xEF and i + 1 < len(raw) and raw[i + 1] in ELEMENT_MARKS:
            out.append(chunk.decode("cp932", "replace"))
            chunk = bytearray()
            out.append(marks[raw[i + 1]])
            i += 2
            continue
        if ja and (0x81 <= b <= 0x9F or 0xE0 <= b <= 0xFC) and i + 1 < len(raw):
            chunk += raw[i:i + 2]
            i += 2
            continue
        chunk.append(b)
        i += 1
    out.append(chunk.decode("cp932", "replace"))
    return "".join(out).replace("\r", "")


def strings(record, ja=False):
    """The record's texts (type 0 entries of its string table), or [] when no table is found."""
    for at in range(0x08, 0x100, 4):
        count = struct.unpack_from("<I", record, at)[0]
        if not 1 <= count <= 10:
            continue
        texts, ok = [], True
        for k in range(count):
            off, kind = struct.unpack_from("<II", record, at + 4 + k * 8)
            if not 0 < off < ICON_AT or kind > 1:
                ok = False
                break
            if kind == 0:
                start = at + off + 28
                end = record.find(b"\x00", start, ICON_AT)
                texts.append(decode_text(record[start:end if end >= 0 else ICON_AT], ja))
        if ok and texts and texts[0]:
            return texts
    return []


def icon(record):
    """(w, h, rgba) of the record's icon, or None."""
    size = struct.unpack_from("<I", record, ICON_AT)[0]
    if not 40 < size < RECORD - ICON_AT:
        return None
    pic = record[ICON_AT + 4:ICON_AT + 4 + size]
    flag = pic[0]
    if flag not in (0x91, 0xB1, 0xA1):
        return None
    # (the same layout as a map picture with its flag at 0x30: a palette picture, or DXT for a few. (2.67.2) The flag
    # is kept: a 0x91 icon has no 4-byte kind before its palette, a 0xB1 map does)
    try:
        return maps.decode_map(bytes(0x30) + pic)
    except (ValueError, struct.error):
        return None


class Items:
    def __init__(self, game_dir, cache_dir=None, files=None):
        self.game = game_dir or ""
        self.item_files = files or ITEM_FILES
        self.ja = files is JA_FILES          # a Japanese record holds the name, then the description
        self.cache_dir = cache_dir or paths.store("items")
        self.lock = threading.Lock()
        self.files = None          # [(first id, count, record size, path)]
        self.texts = {}            # item id -> {"name", "desc"} or None
        self.icons = {}            # item id -> PNG bytes or None

    def _index(self):
        if self.files is not None:
            return self.files
        files = []
        for fid in self.item_files:
            path = maps.dat_path(self.game, fid)
            if not path:
                continue
            try:
                size = os.path.getsize(path)
                with open(path, "rb") as f:
                    head = f.read(RECORD * 2)
            except OSError:
                continue
            for rec in (RECORD, OLD_RECORD):
                if size % rec or len(head) < rec * 2:
                    continue
                first = struct.unpack_from("<I", unrotate(head[:4]))[0]
                second = struct.unpack_from("<I", unrotate(head[rec:rec + 4]))[0]
                if second == first + 1:
                    files.append((first, size // rec, rec, path))
                    break
        self.files = files
        return files

    def record(self, item_id):
        """The un-rotated record of an item, or None."""
        with self.lock:
            files = self._index()
        for first, count, rec, path in files:
            if first <= item_id < first + count:
                try:
                    with open(path, "rb") as f:
                        f.seek((item_id - first) * rec)
                        data = unrotate(f.read(rec))
                except OSError:
                    return None
                if struct.unpack_from("<I", data)[0] != item_id:
                    return None
                return data
        return None

    def text(self, item_id):
        """{"name", "desc"} as the client shows them, or None."""
        if item_id not in self.texts:
            data = self.record(item_id)
            texts = strings(data, self.ja) if data else []
            desc = texts[-1] if len(texts) >= (2 if self.ja else 4) else ""
            self.texts[item_id] = {"name": texts[0], "desc": desc} if texts else None
        return self.texts[item_id]

    def icon_png(self, item_id):
        """PNG bytes of the item's icon (kept in logs/world_monitor_items), or None."""
        if item_id in self.icons:
            return self.icons[item_id]
        cached = os.path.join(self.cache_dir, "%d.png" % item_id)
        data = None
        try:
            with open(cached, "rb") as f:
                data = f.read()
        except OSError:
            rec = self.record(item_id)
            pic = icon(rec) if rec else None
            if pic is not None:
                data = maps.png(*pic)
                try:
                    os.makedirs(self.cache_dir, exist_ok=True)
                    with open(cached + ".tmp", "wb") as f:
                        f.write(data)
                    os.replace(cached + ".tmp", cached)
                except OSError:
                    pass
        self.icons[item_id] = data
        return data
