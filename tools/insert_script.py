#!/usr/bin/env python3
"""
Insert translated strings into SMT if... (PS1) script files and build a patched disc image.

Input CSV columns: jp_text, en_text. Each translation is written to every row of
extracted_text/script_jp.csv with that jp_text. en_text uses the same notation as jp_text:
"\\n" = line break (FF03), [SP] = 10 px space (FFFE), [WAIT], [PAGE], [FFxx] raw codes ([FF04] = hero's name).
Control codes, from the dialogue drawer FUN_800499d8 (and FUN_80047688 for menus):
  FF01 wait for button; FF02 next page; FF03 newline; FFFE 10 px space; FFFF/FF72/FF00 end;
  FF7C timed pause; FF92 timed pause that a button skips. A dialogue page shows 3 lines.
Placeholders, read from context only (expanded through a table, not by constants):
  FF04 hero; FF18 speaker; FF6F/FF70 actor; FF1B item; FF71 amount. Their width varies, so
  leave room on lines that hold them.
ASCII uses the English font (build_font.py); frequent letter sequences become multi-letter glyphs
(mte.py) in kanji slots that no untranslated line, and no text in the executable, still uses.

Text sub-blocks start with a u32 offset table (first entry = table size) followed by the strings,
each ending in FFFF. Strings there may change length: they are re-laid out and the table rewritten.
Elsewhere a string must keep its exact length.

Uncompressed text files (F0040, F0043, F0075, F0081, F0082, F0084) are chains of sections:
  u32 1 | u32 section size incl. this header | offset table (relative to +8) | strings
A section may grow into the zero padding after it, never further: how the game finds these
sections is unknown (no index in the executable or RAM; not via the load-request builders),
so sections keep their positions and files keep their size.

Files with an index in the executable (INDEX_LISTS), and the area script files F0018-F0038 (read
whole; one load record each in the executable), are re-laid out instead: every entry starts on
a sector boundary and edited blocks take as many sectors as they need. The index is a running list
of u32 (flags << 25 | byte offset), closed by the unflagged file size; the game reads entry i at
FILEPOS[file].lba + offset >> 11. A file that grows moves past the last FILEPOS file, into the
empty ZZZ.BIN filler, and its FILEPOS.DAT entry is updated.

Usage: insert_script.py TRANSLATIONS.csv OUT.bin
"""
import csv
import glob
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_font import (EN_CODES, FONT_RAM, SPARE_FIRST, WIDTH_TABLE, build_exe, build_font, pair_end,  # noqa: E402
                        build_menu_font)
from cdimage import patch_files  # noqa: E402
from extract_script import (BASE, DATA, is_junk, OVERLAY_TABLES, table_bytes, ENTRY_FILES, EXE_NAME, EXE_RAM, MAGIC, RAW, entries, exe_table, MAX_CODE, TBL, load_tbl, lz_decode, lz_encode,  # noqa: E402
                            raw_sections, string_table, text_runs)
from mte import choose, encode_run, pieces  # noqa: E402
from name_font import expansion_table, patch as patch_name_font  # noqa: E402
from build_images import (DISCLAIMER_PAIR, NAME_LAYOUT_RAM, NAME_PAIRS, build_disclaimer, build_name_entry, build_ui_sheet,
                          name_code_patches)  # noqa: E402
from movie_captions import CAPTIONS, build_movie  # noqa: E402

SRC_BIN = os.path.join(BASE, "Shin Megami Tensei If... (Japan) (v1.1)", "Shin Megami Tensei If... (Japan) (v1.1).bin")
SCRIPT = os.path.join(BASE, "extracted_text", "script_jp.csv")
NAMED = {"\n": 0xFF03, "[SP]": 0xFFFE, "[WAIT]": 0xFF01, "[PAGE]": 0xFF02}
BOX_PX = 211  # widest line in the original dialogue (advance per glyph = 1 + width)
TOKEN = re.compile(r"\[[0-9A-F]{4}\]|\[WAIT\]|\[PAGE\]|\[SP\]|\n")
KANJI_SLOTS = list(range(0x109, SPARE_FIRST))  # free kanji glyphs for multi-letter codes; the rest may hold tables
EXE_BASE = 0x80010000 - 0x800  # RAM address of SLPM_871.53 byte 0
# RAM address of each file's offset list (found via the load calls: file 0x10, 0x11, 0x4c, 0x4d)
INDEX_LISTS = {"F0016.BIN": 0x800F44F4, "F0017.BIN": 0x800F44E4, "F0076.BIN": 0x800FE308, "F0077.BIN": 0x800FE310}
# area script files F0018-F0038 are loaded whole by FUN_8004c5d0: file 0x12 + area, one record each
AREA_RECORDS, AREA_FIRST, AREA_LAST = 0x800F39D0, 0x12, 0x26
# Area entries are unpacked into a bump-allocated arena at 0x80179424 (FUN_8004c634); the code
# overlays start at 0x8018e410, so the arena holds at most 85996 bytes. F0025 uses 48052.
# F0077 (demon talk) requests unpack back to back from 0x801D5000 (FUN_800a52c8); the next fixed buffer
# is the CD-read buffer at 0x801E2800
FIXED_DEST_MAX = {"F0077.BIN": 0x801E2800 - 0x801D5000}
AREA_ARENA_MAX, AREA_ARENA_SAFE = 0x8018E410 - 0x80179424, 48052
FILEPOS = os.path.join(BASE, "extracted", "FILEPOS.DAT")
# loaded only by debug overlays (F0092 s_debug.c, F0086 d_ftest.c, F0089 d_talk.c); F0084's lines
# also live in F0076/F0077, which the game uses. Rows here are left in Japanese.
DEBUG_ONLY = {"F0040.BIN", "F0082.BIN", "F0084.BIN"}
SKIP_FILES = DEBUG_ONLY | {"F0098.BIN", "F0013.BIN"}  # F0098: loader not found, likely debug; F0013: font data
OVERLAY_BASE = 0x8018E410  # where code overlays are loaded
# Overlay string tables (extract_script.OVERLAY_TABLES): the lui/addiu pairs that reach each one, and the
# jal FUN_8002d08c that converts it at init (a0 = the table). A table that outgrows its place moves into
# the font's spare glyphs with its offsets already turned into pointers, and that call is removed.
OVERLAY_REFS = {"F0048.BIN": ([(0x8018E708, 0x8018E70C), (0x8018F290, 0x8018F298)], 0x8018F294),
                "F0049.BIN": ([(0x8018EA78, 0x8018EA80), (0x8018F1E4, 0x8018F1EC)], 0x8018F1E8),
                "F0061.BIN": ([(0x8018EAD4, 0x8018EAD8), (0x8018EC68, 0x8018EC6C)], 0x8018EC74),
                "F0088.BIN": ([(0x80190D74, 0x80190D80), (0x80190D94, 0x80190D98)], 0x80190D7C)}
JAL_D08C = struct.pack("<I", 0x0C000000 | (0x8002D08C & 0x3FFFFFF) >> 2)
# uncompressed text files read whole through an offset pair in an overlay: {file: (overlay, pair address)}.
# The battle overlay allocates the buffer from the section header, so the file may grow.
WHOLE_RAW = {"F0075.BIN": ("F0078.BIN", 0x8019BB5C)}
# ... or read through a load record {s16 offset, u16 sector, s16 sectors, s16 entries} in an overlay; the
# Cathedral overlay sizes its buffer from the section header (FUN_8018ec60 in F0048)
RECORD_RAW = {"F0043.BIN": ("F0048.BIN", 0x80197628)}
# These exe tables lie back to back up to a pointer array at 0x800f7d3c; FUN_8006a404 turns each one's
# offsets into pointers (lui/addiu pairs below), so the group is re-laid out as one pool.
EXE_POOL = {0x800F5378: (0x8006A408, 0x8006A414), 0x800F55CC: (0x8006A418, 0x8006A420),
            0x800F6558: (0x8006A424, 0x8006A42C), 0x800F72D8: (0x8006A430, 0x8006A438),
            0x800F793C: (0x8006A43C, 0x8006A444), 0x800F7CE4: (0x8006A448, 0x8006A450)}
# The area-name table is not next to the pool but is reached only through lui/addiu pairs (init
# FUN_800555d0, lookups FUN_80055614 / FUN_80055648), so it joins the pool at its end
EXE_POOL_EXTRA = {0x800F3EF0: [(0x800555D4, 0x800555E0), (0x80055628, 0x80055630), (0x8005575C, 0x80055760)]}
EXTRA_INIT_CALLS = [0x800555DC]  # jal FUN_8002d08c for the area names
# Unpooled tables that may grow into the zeros after them: the Charon scene copies 0x80 words (FUN_800a0360)
EXE_ROOM = {0x800FE100: 0x200}
EXE_POOL_PTRS = 0x800F7D3C  # six table pointers, in the order 55cc, 5378, 6558, 72d8, 793c, 7ce4


def set_address(exe, lui, lo, value, base=EXE_RAM):
    """Point the lui/addiu pair at RAM addresses lui, lo of `exe` (bytearray loaded at base) at `value`."""
    for a, imm in ((lui, (value + 0x8000) >> 16 & 0xFFFF), (lo, value & 0xFFFF)):
        exe[a - base:a - base + 2] = struct.pack("<H", imm)


def as_pointers(table, at):
    """What FUN_8002d08c does at init: the offset table of `table` (to be loaded at `at`) -> pointers."""
    n = struct.unpack("<I", table[:4])[0] // 4
    return struct.pack("<%dI" % n, *(at + o for o in struct.unpack("<%dI" % n, table[:4 * n]))) + table[4 * n:]


FONT_PAIR = 0x800F33E8  # read pair of F0013 (FUN_8004ab70): 2 entries, font then palette
TABLE_INIT_CALLS = [0x8006A410, 0x8006A41C, 0x8006A428, 0x8006A434, 0x8006A440, 0x8006A44C]  # jal FUN_8002d08c


def patch_exe_tables(exe_old, exe, edits):
    """Apply edits to the exe string tables. Unpooled tables keep their bytes. The pool is re-laid out in
    place when it fits; otherwise it moves into the font's spare glyphs (loaded at boot before the tables
    are set up, and reloaded with them) with its offsets already turned into pointers, and the init calls
    that would convert them are removed. Returns the bytes to put in the spare glyphs (or b"")."""
    for addr, tedits in edits.items():
        if addr in EXE_POOL or addr in EXE_POOL_EXTRA:
            continue
        old = exe_table(exe_old, addr)
        room = EXE_ROOM.get(addr, len(old))
        if room > len(old):
            assert not any(exe_old[addr - EXE_RAM + len(old):addr - EXE_RAM + room]), "%x: room not empty" % addr
        new = apply_edits(old, tedits)
        if len(new) > room:
            raise SystemExit("exe table %x: %d bytes, only %d fit" % (addr, len(new), room))
        exe[addr - EXE_RAM:addr - EXE_RAM + room] = new + b"\0" * (room - len(new))
    if not any(a in EXE_POOL or a in EXE_POOL_EXTRA for a in edits):
        return b""
    tables = []
    for addr in sorted(EXE_POOL) + sorted(EXE_POOL_EXTRA):
        old = exe_table(exe_old, addr)
        new = apply_edits(old, edits[addr]) if addr in edits else old
        tables.append((addr, new + b"\0" * (-len(new) % 4)))
    pool = min(EXE_POOL)
    moved = sum(len(t) for _, t in tables) > EXE_POOL_PTRS - pool
    at = FONT_RAM + 48 * SPARE_FIRST if moved else pool
    ptrs = EXE_POOL_PTRS - EXE_RAM
    old_ptrs = [struct.unpack_from("<I", exe_old, ptrs + 4 * i)[0] for i in range(6)]
    blob = bytearray()
    for addr, t in tables:
        if moved:
            t = as_pointers(t, at)
        for lui, lo in EXE_POOL_EXTRA.get(addr, [EXE_POOL.get(addr)]):
            set_address(exe, lui, lo, at)
        if addr in EXE_POOL:
            k = old_ptrs.index(addr)
            exe[ptrs + 4 * k:ptrs + 4 * k + 4] = struct.pack("<I", at)
        blob += t
        at += len(t)
    if not moved:
        exe[pool - EXE_RAM:EXE_POOL_PTRS - EXE_RAM] = blob + b"\0" * (EXE_POOL_PTRS - pool - len(blob))
        return b""
    for a in TABLE_INIT_CALLS + EXTRA_INIT_CALLS:
        assert exe[a - EXE_RAM:a - EXE_RAM + 4] == struct.pack("<I", 0x0C000000 | (0x8002D08C & 0x3FFFFFF) >> 2)
        exe[a - EXE_RAM:a - EXE_RAM + 4] = b"\0\0\0\0"  # nop
    print("exe table pool moved into the font: %d bytes" % len(blob))
    return bytes(blob)


# The location line (automap header, automap markers, save slots) is the area name, the floor ("B14F") and
# a suffix, joined without a bound by FUN_80055648. The automap (overlay F0087) gives the header 10 codes
# and a marker 9, the save screen 11 codes and 9 glyphs: a longer line overwrites what follows (the freeze
# on opening the automap in Gluttony World). So name + floor + suffix may take 9 codes for every area.
LOCATION_TABLE, LOCATION_NAMES, LOCATION_SUFFIXES, LOCATION_AREAS = 0x800F3EF0, 0x800F40A8, 0x800F40F4, 0x4B
LOCATION_MAX = 9
NO_FLOOR_AREAS = {3, 5, 0xC, 0x12, 0x13, 0x18, 0x1F, 0x2B, 0x30, 0x35, 0x46}  # these show the name alone
FLOOR_CODES = {11: 4, 13: 4, 14: 4}  # name row -> codes of its longest floor ("B14F"); the others take 3
# Code patches in overlays: (RAM address, original bytes, new bytes).
# F0087 (automap): the marker list sized each row's sprites from the "can't mark there" message
# (FUN_8004758c: 20 bytes a glyph + 8 = 388 for the Japanese); the shorter English left 3 glyphs a row
# and marking froze. li v0, 0x184 keeps the original size.
# F0048 (Cathedral): race names are drawn with a drop shadow (FUN_80047688 flag bit 0 clear: 2 * (20 * glyphs
# + 8) bytes) into slots of 0x90 bytes (demon list, result list) or 0xC0 (picked demons): 3 or 4 glyphs. A
# longer race ("Element", the result of Fairy x Fairy) ran into the next row and froze the fusion screen.
# Setting bit 0 drops the shadow: 6 and 9 glyphs fit, and races are capped at 5 codes.
OVERLAY_PATCHES = {"F0087.BIN": [(0x8018FB78, "631d010c", "84010224")],
                   "F0048.BIN": [(0x80194ABC, "e0020835", "e1020835"), (0x80195C1C, "e002e734", "e102e734"),
                                 (0x80194448, "e802e734", "e902e734")]}


def location_limits(script, enc):
    """Error messages for areas whose location line would exceed LOCATION_MAX codes."""
    exe = open(os.path.join(BASE, "extracted", EXE_NAME), "rb").read()
    offs = string_table(exe_table(exe, LOCATION_TABLE))
    rows = {int(r["offset"]): r for r in script if (r["file"], r["block"]) == (EXE_NAME, str(LOCATION_TABLE))}
    codes = lambda k: len(enc.get(rows[offs[k]]["id"], rows[offs[k]]["raw_hex"].split()))
    names, sufs = (exe[a - EXE_RAM:a - EXE_RAM + LOCATION_AREAS] for a in (LOCATION_NAMES, LOCATION_SUFFIXES))
    out = set()
    for area, (n, s) in enumerate(zip(names, sufs)):
        total = codes(n) if area in NO_FLOOR_AREAS else codes(n) + FLOOR_CODES.get(n, 3) + (codes(s) if s != 0xFF else 0)
        if total > LOCATION_MAX:
            out.add("location %r: %d codes with floor and suffix, at most %d fit"
                    % (rows[offs[n]]["jp_text"], total, LOCATION_MAX))
    return sorted(out)


# entry files are read at boot through an offset pair in the exe (FUN_8002ccc0); each entry gets its own heap block
ENTRY_PAIRS = {"F0094.BIN": 0x800EB7CC}
FREE_END = 108871  # end of ZZZ.BIN, the empty filler at the end of the disc


def plain_runs(text):
    return [r for r in TOKEN.split(text) if r]


# Dialogue windows give every glyph drawn its own sprite slot (no reuse for repeated glyphs), and a page's
# slots are freed only after the next page is drawn: past ~150 slots for two pages in a row, the window
# drops what it has drawn (text vanishes, or a page comes up empty) and soon after hangs with a garbage
# screen. Measured in DuckStation with pages of 73-100 glyphs. A page next to an unknown one (the first
# and last of a message) gets half.
GLYPH_POOL = 147


def is_dialogue(f):
    """Text shown through the glyph-cached dialogue windows: event scripts (F0016-F0038), demon talk
    (F0076/F0077), battle messages (F0075), the Cathedral's lines (F0043) and the staff credits (F0081)."""
    k = int(f[1:5]) if f[:1] == "F" and f[1:5].isdigit() else -1
    return 16 <= k <= 38 or k in (43, 75, 76, 77, 81)


MESSAGE_BUFFER = 0x800 // 2 - 1  # codes: messages are copied (placeholders expanded) into 0x800 bytes (build_font.py)
PLACEHOLDER_CODES = 12  # room a name inserted by a placeholder may take
# The equip/status screens (FUN_80079340, FUN_80086fbc) give each label of exe table 1 (0x800F5378) a
# 0xC0-byte sprite slot: shadowed glyphs cost 40 bytes each plus 16 for the page primitives, so 4 glyphs.
LABEL_TABLE = ("SLPM_871.53", "2148488056")
LABEL_GLYPHS = 4
PLACEHOLDERS = {0xFF04, 0xFF05, 0xFF7D, 0xFF18, 0xFF19, 0xFF7F, 0xFF1B, 0xFF7A, 0xFF57, 0xFF67, 0xFF78,
                0xFF68, 0xFF6F, 0xFF70, 0xFF71, 0xFF76, 0xFF77, 0xFF7B, 0xFF88}


NAME_GLYPHS = 8  # glyphs a placeholder's name usually draws (hero, partner, demon)


def page_glyphs(codes):
    """Sprite slots each page ([PAGE]-separated) of a dialogue message takes."""
    out = [0]
    for c in codes:
        if c == 0xFF02:
            out.append(0)
        else:
            out[-1] += 1 if c < 0xFF00 else NAME_GLYPHS if c in PLACEHOLDERS else 0
    return out


assert page_glyphs([0x34, 0xFF03, 0xFF04, 0xFF02, 0x35]) == [1 + NAME_GLYPHS, 1]


def runtime_limits(script, todo, enc, tight=None):
    """Limits of the game's text code (found with Ghidra), as error messages:
    - dialogue: two pages in a row must fit the window's sprite slots (GLYPH_POOL), and a
      message, placeholders expanded and each [WAIT] doubled, must fit the 0x400-byte copy buffer
      (FUN_8005a888 / FUN_80049300) unless the Japanese was already longer;
    - menus: FUN_80047688 writes one sprite per glyph into a buffer each caller sizes for the longest
      Japanese string of the table it draws from, so no string may have more codes than that."""
    out = []
    for r in todo:
        if is_dialogue(r["file"]):
            g = page_glyphs(enc[r["id"]])
            if max(g[0], g[-1]) > GLYPH_POOL // 2 or any(a + b > GLYPH_POOL for a, b in zip(g, g[1:])):
                out.append("row %s: pages of %s glyphs (names counted as %d); two pages in a row may hold %d, "
                           "the first and last page %d: add a [PAGE]" % (r["id"], g, NAME_GLYPHS, GLYPH_POOL, GLYPH_POOL // 2))
    longest = {}
    for r in script:
        key = (r["file"], r["block"])
        longest[key] = max(longest.get(key, 0), len(r["raw_hex"].split()))
    expanded = lambda codes: len(codes) + codes.count(0xFF01) + sum(PLACEHOLDER_CODES for c in codes if c in PLACEHOLDERS)
    for r in todo:
        new, old = enc[r["id"]], [int(h, 16) for h in r["raw_hex"].split()]
        if is_dialogue(r["file"]):
            if expanded(new) > max(MESSAGE_BUFFER, expanded(old)):
                out.append("row %s: %d codes with names, the message buffer holds %d" % (r["id"], expanded(new), MESSAGE_BUFFER))
        elif (r["file"], r["block"]) == LABEL_TABLE and \
                sum(c < 0xFF00 for c in new) > max(LABEL_GLYPHS, sum(c < 0xFF00 for c in old)):
            out.append("row %s: %d glyphs, an equip-screen label slot holds %d: %r"
                       % (r["id"], sum(c < 0xFF00 for c in new), LABEL_GLYPHS, r["jp_text"]))
        elif len(new) > longest[(r["file"], r["block"])]:
            if tight is not None:
                tight.add(r["id"])
            out.append("row %s (%s): %d codes, its table's slots hold %d: %r"
                       % (r["id"], r["file"], len(new), longest[(r["file"], r["block"])], r["jp_text"]))
    return out + location_limits(script, enc)


def encode_text(text, rev, table=None):
    """Codes for `text`; table = {letter sequence: code} for multi-letter glyphs."""
    codes, pos = [], 0
    for m in list(TOKEN.finditer(text)) + [None]:
        run = text[pos:m.start() if m else len(text)]
        for piece in encode_run(run, table or {}) if all(c in EN_CODES for c in run) else run:
            if piece in (table or {}):
                codes.append(table[piece])
            elif piece in EN_CODES:
                codes.append(EN_CODES[piece])
            elif piece in rev:
                codes.append(rev[piece])
            else:
                raise KeyError("no glyph for %r" % piece)
        if m:
            tok = m.group()
            codes.append(NAMED[tok] if tok in NAMED else int(tok[1:5], 16))
            pos = m.end()
    return codes


def free_slots(untranslated_rows, not_text=()):
    """Kanji slots that no untranslated text the game shows uses. Debug-only files, binary data read as
    text (is_junk) and rows a translator left blank as not being text (`not_text`) do not count."""
    used = {int(h, 16) for r in untranslated_rows
            if r["file"] not in SKIP_FILES and r["jp_text"] not in not_text and not is_junk(r["jp_text"])
            for h in r["raw_hex"].split()}
    return [c for c in KANJI_SLOTS if c not in used]


def relayout(data, offs, edits):
    """Rebuild a string-table sub-block with edited strings of any length. Some strings share bytes (a
    shorter one is the tail of a longer one): a group of overlapping strings with no edit is copied as
    it was; when any of them is edited, each member is written out on its own."""
    starts = sorted(set(offs))
    nxt = starts[1:] + [len(data)]

    def own_end(a):  # just past this string's FFFF
        w = struct.unpack("<%dH" % ((len(data) - a) // 2), data[a:a + (len(data) - a) // 2 * 2])
        return a + 2 * (w.index(0xFFFF) + 1) if 0xFFFF in w else len(data)

    groups, i = [], 0
    while i < len(starts):
        j, end = i + 1, own_end(starts[i])
        while j < len(starts) and starts[j] < end:
            end = max(end, own_end(starts[j]))
            j += 1
        groups.append((starts[i:j], max(end, starts[j - 1]), nxt[j - 1]))
        i = j
    new_at, body = {}, bytearray()
    for members, end, gap_end in groups:
        if not any(a in edits for a in members):
            for a in members:
                new_at[a] = len(offs) * 4 + len(body) + a - members[0]
            body += data[members[0]:gap_end]
            continue
        for a in members:
            new_at[a] = len(offs) * 4 + len(body)
            body += edits.get(a, data[a:own_end(a)])
        body += data[end:gap_end]
    return struct.pack("<%dI" % len(offs), *(new_at[o] for o in offs)) + bytes(body)


def _relayout_selftest():
    # "ABC" + FFFF with "BC" + FFFF as its tail; editing only the tail must leave "ABC" whole
    data = struct.pack("<2I", 8, 10) + struct.pack("<4H", 0x41, 0x42, 0x43, 0xFFFF)
    out = relayout(data, [8, 10], {10: struct.pack("<2H", 0x58, 0xFFFF)})
    a, b = struct.unpack("<2I", out[:8])
    assert out[a:a + 8] == data[8:16] and out[b:b + 4] == struct.pack("<2H", 0x58, 0xFFFF), out.hex()
    assert relayout(data, [8, 10], {}) == data


_relayout_selftest()


def apply_edits(data, edits):
    offs = string_table(data)
    if offs is not None:
        by_off = {}
        for off, old, new in edits:
            assert off in offs and data[off:off + len(old)] == old, "original text not found at +%x" % off
            by_off[off] = new + struct.pack("<H", 0xFFFF)
        return relayout(data, offs, by_off)
    data = bytearray(data)
    for off, old, new in edits:
        assert data[off:off + len(old)] == old, "original text not found at +%x" % off
        assert len(new) == len(old), "string at +%x is not in a string table: length must not change" % off
        data[off:off + len(new)] = new
    return bytes(data)


def rebuild_chain(d, start, edits):
    """Rebuild the entries of the chain at `start` that have edits (LZ ones are re-encoded, uncompressed
    ones stay uncompressed); copy the rest verbatim."""
    out, q = bytearray(), start
    while d[q:q + 4] in (MAGIC, RAW):
        total, size = struct.unpack("<II", d[q + 4:q + 12])
        nxt = (q + total + 3) & ~3
        if q not in edits:
            out += d[q:nxt]
        elif d[q:q + 4] == RAW:
            data = apply_edits(d[q + 8:q + total], edits[q])
            out += RAW + struct.pack("<I", 8 + len(data)) + data + b"\0" * (-len(data) % 4)
        else:
            data = apply_edits(lz_decode(d, q + 12, size)[0], edits[q])
            enc = lz_encode(data)
            sub = MAGIC + struct.pack("<II", 12 + len(enc), len(data)) + enc
            out += sub + b"\0" * (-len(sub) % 4)
        q = nxt
    return out, q


def rebuild_entries(d, edits):
    """Rebuild an ENTRY_FILES file: edited entries are re-laid out (and recompressed), the rest copied."""
    out = bytearray()
    for q, buf in entries(d):
        total = struct.unpack("<I", d[q + 4:q + 8])[0]
        if q not in edits:
            sub = d[q:q + total]
        elif d[q + 1] == 0:
            data = apply_edits(buf, edits[q])
            sub = d[q:q + 4] + struct.pack("<I", 8 + len(data)) + data
        else:
            data = apply_edits(buf, edits[q])
            enc = lz_encode(data)
            sub = d[q:q + 4] + struct.pack("<II", 12 + len(enc), len(data)) + enc
        if (len(out) & 0x7FF) > 0x800 - 12:  # the reader takes a header from one sector: never split it
            out += b"\0" * (-len(out) % 0x800)
        out += sub + b"\0" * (-len(sub) % 4)
    out += b"\0" * (-len(out) % 0x800)
    assert len(entries(out)) == len(entries(d))
    return bytes(out)


def rebuild_raw(d, edits, grow=False):
    """Re-lay out the sections of an uncompressed text file that hold edited strings.
    grow: the last section may extend the file (whole-file reads, see WHOLE_RAW)."""
    new, secs = bytearray(d), raw_sections(d)
    for i, (q, size) in enumerate(secs):
        mine = [(off - q - 8, old, nw) for off, old, nw in edits if q + 8 <= off < q + size]
        if not mine:
            continue
        body = apply_edits(d[q + 8:q + size], mine)
        limit = secs[i + 1][0] if i + 1 < len(secs) else len(d)
        room = next((k for k in range(q + size, limit) if d[k]), limit)  # stop at the next non-zero byte
        if grow and i == len(secs) - 1 and room == len(d) and q + 8 + len(body) > room:
            room = q + 8 + len(body) + (-(q + 8 + len(body)) % 0x800)
            new += b"\0" * (room - len(new))
        if q + 8 + len(body) > room:
            raise SystemExit("section at %x: %d bytes, only %d fit" % (q, 8 + len(body), room - q))
        new[q + 4:q + 8] = struct.pack("<I", 8 + len(body))
        new[q + 8:room] = body + b"\0" * (room - q - 8 - len(body))
    assert all(any(q + 8 <= e[0] < q + sz for q, sz in secs) for e in edits), \
        "an edited string lies outside every section"
    return bytes(new)


def read_index(exe, f):
    at = INDEX_LISTS[f] - EXE_BASE
    offs, i = [], at
    while True:
        v = struct.unpack("<I", exe[i:i + 4])[0]
        offs.append(v)
        i += 4
        if not v >> 25:
            return at, offs  # last value: unflagged file size


def decoded_size(buf):
    """Bytes the chain at the start of `buf` unpacks to, each piece rounded up to 4 (FUN_8004c634)."""
    q, n = 0, 0
    while buf[q:q + 4] in (MAGIC, RAW):
        total, size = struct.unpack("<II", buf[q + 4:q + 12])
        n, q = n + ((size if buf[q:q + 4] == MAGIC else total - 8) + 3 & ~3), (q + total + 3) & ~3
    return n


def relayout_entries(d, f, bounds, edits):
    """Rebuild the entries [bounds[i], bounds[i+1]) of `d` in order, each starting on a sector
    boundary; edited chains take as many sectors as they need. Returns (new data, new starts)."""
    # entries are unpacked into heap (F0016, s_flw.c) or the area arena: flag unusual growth
    limit = max(decoded_size(d[a:b]) for a, b in zip(bounds, bounds[1:]))
    out, starts = bytearray(), []
    for a, b in zip(bounds, bounds[1:]):
        mine = {q: e for q, e in edits.items() if a <= q < b}
        if mine:
            blob, end = rebuild_chain(d, a, mine)
            assert not any(d[end:b]), "%s: data after the chain at %x" % (f, a)
            if decoded_size(blob) > FIXED_DEST_MAX.get(f, 1 << 30):
                raise SystemExit("%s entry at %x unpacks to %d bytes; its buffer holds %d"
                                 % (f, a, decoded_size(blob), FIXED_DEST_MAX[f]))
            if decoded_size(blob) > limit:
                print("warning: %s entry at %x decodes to %d bytes, original max %d" % (f, a, decoded_size(blob), limit))
        else:
            blob = d[a:b]
        starts.append(len(out))
        out += blob + b"\0" * (-len(blob) % 0x800)
    assert sum(len(e) for q, e in edits.items() if not any(a <= q < b for a, b in zip(bounds, bounds[1:]))) == 0
    return bytes(out), starts


def relayout_indexed(d, f, edits, exe):
    """Indexed file: rebuild, then rewrite its offset list in `exe` (bytearray), keeping the flags."""
    at, index = read_index(exe, f)
    offs = [v & 0x1FFFFFF for v in index]
    assert offs[-1] == len(d), "%s: index does not end at the file size" % f
    out, starts = relayout_entries(d, f, offs, edits)
    new_index = [(v & ~0x1FFFFFF) | o for v, o in zip(index, starts)] + [len(out)]
    assert len(out) < 1 << 25
    exe[at:at + 4 * len(new_index)] = struct.pack("<%dI" % len(new_index), *new_index)
    return out


def arena_use(d):
    """Bytes an area file takes in the arena: every unpacked piece rounded up to 4 (FUN_8004c634)."""
    return sum(decoded_size(d[s:]) for s in range(0, len(d), 0x800) if d[s:s + 4] in (MAGIC, RAW))


def relayout_area(d, f, edits, exe):
    """Area script file (read whole, entries found in order while streaming): rebuild, then update
    the sector count in its load record {s16 offset, u16 sector, s16 sectors, s16 2 * entries}."""
    rec = AREA_RECORDS + 8 * (int(f[1:5]) - AREA_FIRST) - EXE_BASE
    off, sector, n_sec, twice = struct.unpack("<hHhh", exe[rec:rec + 8])
    assert (off, sector, n_sec) == (0, 0, len(d) // 0x800), "%s: unexpected load record" % f
    bounds = [s for s in range(0, len(d), 0x800) if d[s:s + 4] in (MAGIC, RAW)] + [len(d)]
    assert 2 * (len(bounds) - 1) == twice, "%s: %d entries, record says %d" % (f, len(bounds) - 1, twice // 2)
    out, _ = relayout_entries(d, f, bounds, edits)
    use = arena_use(out)
    if use > AREA_ARENA_MAX:
        raise SystemExit("%s unpacks to %d bytes; the area arena holds at most %d" % (f, use, AREA_ARENA_MAX))
    if use > AREA_ARENA_SAFE:
        print("warning: %s unpacks to %d bytes, more than any original area (%d)" % (f, use, AREA_ARENA_SAFE))
    exe[rec + 4:rec + 6] = struct.pack("<h", len(out) // 0x800)
    return out


# Partner names (F0094 entry 0) are copied into the save as codes, so their multi-letter glyphs keep the
# codes v1.1 gave them: a v1.1 save then shows the right name in any later build. v1.0 used other codes.
SAVED_NAMES = {"14060": [(0x1A5, "Re"), (0x223, "iko")], "14061": [(0x242, "Yu"), (0x187, "mi")],
               "14062": [(0x1C4, "Ch"), (0x135, "ar"), (0x28C, "lie")], "14063": [(0x1E2, "Aki"), (0x175, "ra")]}
PINNED = {seq: code for pairs in SAVED_NAMES.values() for code, seq in pairs}

OVERRIDES = "overrides.csv"  # jp_text, en_text, id: English for that one row only (e.g. a name in a narrow column)


def load_overrides(path):
    p = os.path.join(path, OVERRIDES) if os.path.isdir(path) else ""
    return {r["id"]: r["en_text"] for r in csv.DictReader(open(p, encoding="utf-8"))} if os.path.exists(p) else {}


def load_translations(path):
    """{jp_text: en_text} from a CSV, or from every CSV under a directory; empty en_text is skipped."""
    paths = sorted(glob.glob(os.path.join(path, "**", "*.csv"), recursive=True)) if os.path.isdir(path) else [path]
    paths = [p for p in paths if os.path.basename(p) != OVERRIDES]
    en, src = {}, {}
    for p in paths:
        for r in csv.DictReader(open(p, encoding="utf-8")):
            if not r.get("en_text"):
                continue
            if r["jp_text"] in en and en[r["jp_text"]] != r["en_text"]:
                raise SystemExit("%s and %s translate %r differently" % (src[r["jp_text"]], p, r["jp_text"][:30]))
            en[r["jp_text"]], src[r["jp_text"]] = r["en_text"], p
    return en


def main():
    tr_path, out_bin = sys.argv[1], sys.argv[2]
    rev = {c: k for k, c in load_tbl(TBL).items()}
    script = list(csv.DictReader(open(SCRIPT, encoding="utf-8")))
    en = load_translations(tr_path)
    missing = set(en) - {r["jp_text"] for r in script}
    if missing:
        raise SystemExit("not in the script: %r" % sorted(missing)[:3])
    todo = [r for r in script if r["jp_text"] in en and r["file"] not in DEBUG_ONLY]
    blank = set()  # rows translators left empty on purpose: binary data, not text
    if os.path.isdir(tr_path):
        for p in glob.glob(os.path.join(tr_path, "**", "*.csv"), recursive=True):
            blank |= {r["jp_text"] for r in csv.DictReader(open(p, encoding="utf-8")) if not r.get("en_text")}
    slots = free_slots([r for r in script if r["jp_text"] not in en], blank)
    assert set(PINNED.values()) <= set(slots), "a saved-name glyph slot is taken by untranslated text"
    slots = [c for c in slots if c not in PINNED.values()]
    over = load_overrides(tr_path)
    text = {r["id"]: over.get(r["id"], en[r["jp_text"]]) for r in todo}
    # Location names, and menu strings that would not fit their slots otherwise, get glyphs of their own, as
    # wide as a glyph may be, so that they take the fewest codes whatever the frequency table holds.
    own = lambda ids: {p for r in todo if r["id"] in ids for run in plain_runs(text[r["id"]])
                       if all(c in EN_CODES for c in run) for p in pieces(run) if len(p) > 1}
    forced = own({r["id"] for r in todo if (r["file"], r["block"]) == (EXE_NAME, str(LOCATION_TABLE))})
    runs = [p for r in todo for p in plain_runs(text[r["id"]])]
    while True:
        keep = len(forced)
        while True:  # set aside only as many slots as the frequency table leaves uncovered
            table = choose(runs, slots[keep:])
            missing = sorted(p for p in forced if p not in table)
            if len(missing) >= keep:
                break
            keep = len(missing)
        table.update(zip(missing, slots))
        table.update(PINNED)
        mte = {code: seq for seq, code in table.items()}
        tight = set()
        problems = runtime_limits(script, todo, {r["id"]: encode_text(text[r["id"]], rev, table) for r in todo}, tight)
        if own(tight) <= forced:
            break
        forced |= own(tight)
    if problems:
        raise SystemExit("%d string(s) break a limit of the game's text code:\n  " % len(problems) + "\n  ".join(problems))
    widths = build_exe(mte)[1][WIDTH_TABLE:]
    per_file, n_old, n_new = {}, 0, 0
    for r in todo:
        old = [int(h, 16) for h in r["raw_hex"].split()]
        new = encode_text(text[r["id"]], rev, table)
        assert r["id"] not in SAVED_NAMES or new == [c for c, _ in SAVED_NAMES[r["id"]]], "saved name %s" % r["id"]
        n_old += len(old)
        n_new += len(new)
        most = max(3, max(pg.count("\n") + 1 for pg in r["jp_text"].split("[PAGE]")))  # dialogue box: 3
        for page in text[r["id"]].split("[PAGE]"):
            if page.count("\n") >= most:
                print("warning: page has %d lines (box shows %d): %r" % (page.count("\n") + 1, most, page))
        for line in re.split(r"\n|\[PAGE\]", text[r["id"]]):
            px = sum(1 + (widths[c] or 14) for c in encode_text(line, rev) if c < 0xFF00)
            if px > BOX_PX:
                print("warning: line is %d px (box ~%d): %r" % (px, BOX_PX, line))
        per_file.setdefault(r["file"], {}).setdefault(int(r["block"]), []).append(
            (int(r["offset"]), struct.pack("<%dH" % len(old), *old), struct.pack("<%dH" % len(new), *new)))
    expected = {r["id"]: r["raw_hex"] for r in script}  # what each string must read back as (verify_build.py)
    for r in todo:
        expected[r["id"]] = " ".join("%04x" % c for c in encode_text(text[r["id"]], rev, table))
    os.makedirs(os.path.join(BASE, "build"), exist_ok=True)
    with open(os.path.splitext(out_bin)[0] + ".expected.csv", "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows([["id", "raw_hex"]] + sorted(expected.items(), key=lambda kv: int(kv[0])))
    print("%d rows; %d multi-letter glyphs (%d slots free); %d codes for %d Japanese codes (%.0f%%)"
          % (len(todo), len(table), len(slots), n_new, n_old, 100.0 * n_new / max(1, n_old)))
    exe_old, exe = build_exe(mte)
    exe = bytearray(exe)
    filepos = bytearray(open(FILEPOS, "rb").read())
    entries = [struct.unpack("<II", filepos[i:i + 8]) for i in range(0, len(filepos), 8)]
    free_lba = max(lba + (size + 0x7FF) // 0x800 for lba, size in entries)
    f73_old, f73_new, layout, f73_words = build_name_entry()
    f83_old, f83_new = build_disclaimer()
    files, moved, extra = [("/D/F0014.BIN",) + build_menu_font(mte), ("/D/F0083.BIN", f83_old, f83_new),
                           ("/D/F0073.BIN", f73_old, f73_new), ("/D/F0042.BIN",) + build_ui_sheet()] + [("/D/" + m,) + build_movie(m) for m in CAPTIONS], [], b""
    # read pairs must end in the sector of their last entry (pair_end): the redrawn images are smaller
    for at, old_words, new_words in ((NAME_PAIRS, [0x04000000, 0x04003800, 0x4800], f73_words),
                                     (DISCLAIMER_PAIR, [0x04000000, 0x2800], [0x04000000, pair_end(f83_new, 0, 2)])):
        n = len(old_words)
        assert list(struct.unpack_from("<%dI" % n, exe, at - EXE_BASE)) == old_words, "read pair at %x" % at
        struct.pack_into("<%dI" % n, exe, at - EXE_BASE, *new_words)
    at = NAME_LAYOUT_RAM - EXE_BASE
    assert exe[at:at + 2] == "あ".encode("shift_jis"), "name-entry layout not found"
    exe[at:at + len(layout)] = layout
    for addr, code in name_code_patches(exe, EXE_BASE):
        exe[addr - EXE_BASE:addr - EXE_BASE + 2] = struct.pack("<H", code)
    overlays = {}

    def place(f, d, new):
        """Write `new` over file f, or past the last file when it grew; keep FILEPOS.DAT in step."""
        nonlocal free_lba
        k = int(f[1:5])
        open(os.path.join(BASE, "build", f), "wb").write(new)
        if len(new) <= len(d):
            files.append(("/D/" + f, d, new + b"\0" * (len(d) - len(new))))
        else:
            if free_lba + (len(new) + 0x7FF) // 0x800 > FREE_END:
                raise SystemExit("no free disc space left for %s" % f)
            moved.append((free_lba, new))
            filepos[k * 8:k * 8 + 4] = struct.pack("<I", free_lba)
            free_lba += (len(new) + 0x7FF) // 0x800
        filepos[k * 8 + 4:k * 8 + 8] = struct.pack("<I", len(new))
        print(f, "%d -> %d bytes%s" % (len(d), len(new), " (moved)" if len(new) > len(d) else ""))

    os.makedirs(os.path.join(BASE, "build"), exist_ok=True)
    for f, edits in per_file.items():
        if f == EXE_NAME:
            extra = patch_exe_tables(exe_old, exe, edits)
            print(EXE_NAME, "tables patched:", ", ".join("%x" % a for a in edits))
            continue
        d = open(os.path.join(DATA, f), "rb").read()
        if f in ENTRY_FILES:
            new = rebuild_entries(d, edits)
            at = ENTRY_PAIRS[f] - EXE_BASE
            start, end = struct.unpack("<II", exe[at:at + 8])
            assert (start & 0x1FFFFFF, end) == (0, len(d)), "%s: unexpected read pair" % f
            exe[at + 4:at + 8] = struct.pack("<I", len(new))
            place(f, d, new)
            continue
        if f in OVERLAY_TABLES:
            q = OVERLAY_TABLES[f]
            o = bytearray(overlays.setdefault(f + "#new", overlays.setdefault(f, d)))
            old_t = table_bytes(d, q)
            new_t = apply_edits(old_t, edits.pop(q))
            assert not edits, "%s: text outside its string table" % f
            if len(new_t) <= len(old_t):
                o[q:q + len(old_t)] = new_t + b"\0" * (len(old_t) - len(new_t))
            elif f not in OVERLAY_REFS:  # F0051-F0053 read their strings at fixed addresses
                raise SystemExit("%s: string table is %d bytes, only %d fit" % (f, len(new_t), len(old_t)))
            else:  # into the font's spare glyphs, after whatever is there already
                at = FONT_RAM + 48 * SPARE_FIRST + len(extra)
                pairs, jal = OVERLAY_REFS[f]
                for lui, lo in pairs:
                    set_address(o, lui, lo, at, OVERLAY_BASE)
                assert o[jal - OVERLAY_BASE:jal - OVERLAY_BASE + 4] == JAL_D08C
                o[jal - OVERLAY_BASE:jal - OVERLAY_BASE + 4] = bytes(4)  # nop
                extra += as_pointers(new_t, at) + b"\0" * (-len(new_t) % 4)
                print("%s string table moved into the font: %d bytes" % (f, len(new_t)))
            overlays[f + "#new"] = bytes(o)
            continue
        if f in INDEX_LISTS or AREA_FIRST <= int(f[1:5]) <= AREA_LAST:
            if -1 in edits:
                raise SystemExit("%s: unexpected uncompressed text" % f)
            place(f, d, (relayout_indexed if f in INDEX_LISTS else relayout_area)(d, f, edits, exe))
            continue
        new = bytearray(rebuild_raw(d, edits.pop(-1), grow=f in WHOLE_RAW or f in RECORD_RAW) if -1 in edits else d)
        starts = {q - q % 0x800 for q in edits}
        for s_ in sorted(starts):
            chain_edits = {q: e for q, e in edits.items() if q - q % 0x800 == s_}
            blob, end = rebuild_chain(d, s_, chain_edits)
            # the chain may grow into the zero padding of its own last sector, never into the next one
            end = end + (-end % 0x800) if not any(d[end:end + (-end % 0x800)]) else end
            if len(blob) > end - s_:
                raise SystemExit("%s: rebuilt block at %x is %d bytes, only %d fit" % (f, s_, len(blob), end - s_))
            new[s_:s_ + len(blob)] = blob
            new[s_ + len(blob):end] = b"\0" * (end - s_ - len(blob))
        if (f in WHOLE_RAW or f in RECORD_RAW) and len(new) != len(d):
            ovl, ref = WHOLE_RAW.get(f) or RECORD_RAW[f]
            if ovl not in overlays:
                overlays[ovl] = open(os.path.join(DATA, ovl), "rb").read()
            o = bytearray(overlays.get(ovl + "#new", overlays[ovl]))
            at = ref - OVERLAY_BASE
            if f in WHOLE_RAW:
                start, end = struct.unpack("<II", o[at:at + 8])
                assert (start & 0x1FFFFFF, end) == (0, len(d)), "%s: unexpected pair in %s" % (f, ovl)
                o[at + 4:at + 8] = struct.pack("<I", len(new))
            else:
                off, sector, n_sec = struct.unpack("<hHh", o[at:at + 6])
                assert (off, sector, n_sec) == (0, 0, len(d) // 0x800), "%s: unexpected record in %s" % (f, ovl)
                o[at + 4:at + 6] = struct.pack("<h", len(new) // 0x800)
            overlays[ovl + "#new"] = bytes(o)
        place(f, d, bytes(new))
    for o, patches in OVERLAY_PATCHES.items():
        new = bytearray(overlays.get(o + "#new") or overlays.setdefault(o, open(os.path.join(DATA, o), "rb").read()))
        for addr, old, to in patches:
            at = addr - OVERLAY_BASE
            assert new[at:at + 4] == bytes.fromhex(old), "%s: unexpected code at %x" % (o, addr)
            new[at:at + 4] = bytes.fromhex(to)
        overlays[o + "#new"] = bytes(new)
    files += [("/D/" + o, overlays[o], overlays[o + "#new"]) for o in overlays if not o.endswith("#new")]
    exp_at = FONT_RAM + 48 * SPARE_FIRST + len(extra)  # see name_font.py
    extra += expansion_table(mte)
    patch_name_font(exe_old, exe, exp_at)
    font_old, font_new = build_font(mte, extra)
    at = FONT_PAIR - EXE_BASE
    start, end = struct.unpack("<II", exe[at:at + 8])
    assert (start & 0x1FFFFFF, end) == (0, len(font_old)), "F0013: unexpected read pair"
    exe[at + 4:at + 8] = struct.pack("<I", pair_end(font_new, 0, 2))  # see pair_end
    place("F0013.BIN", font_old, font_new)
    files += [("/SLPM_871.53", exe_old, bytes(exe)), ("/FILEPOS.DAT", open(FILEPOS, "rb").read(), bytes(filepos))]
    patch_files(SRC_BIN, out_bin, files, moved)
    cue = os.path.splitext(out_bin)[0] + ".cue"
    open(cue, "w").write('FILE "%s" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n' % os.path.basename(out_bin))
    print("wrote", out_bin, "and", cue)


if __name__ == "__main__":
    main()
