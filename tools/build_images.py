#!/usr/bin/env python3
"""
Replace text drawn as pictures.

F0083: the fiction disclaimer shown at boot, one RLE block (rle_decode.py) of a 320x240 8bpp image whose
pixels are grey levels 1..31 (31 = white background). The English is drawn with a system font in the same
levels and packed again; the file keeps its size.

F0073 block 0 + the exe table at RAM 0x80024814: the name-entry grid, 13 x 16 cells of 12 x 12 px (pixel 1 =
ink, 2 = shadow) and the Shift-JIS character of each cell. Pressing a cell copies its character into the
name (t_name.c, FUN_800954e4); row 15, columns 10-12 are the END button. The English grid has Latin letters,
digits and a few marks, drawn with the font the build gives the dialogue.

Usage: build_images.py OUT_DIR   (previews of the new pictures)
"""
import os
import struct
import sys

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_font import FONT, compose, entries_end, pair_end  # noqa: E402
from extract_script import DATA  # noqa: E402
from rle_decode import MAGIC, find_blocks, rle, rle_encode  # noqa: E402

TTF = "/System/Library/Fonts/Supplemental/Arial.ttf"
DISCLAIMER = ["This game is a work of fiction.",
              "Any resemblance to real people",
              "or organizations is coincidental."]


def disclaimer_pixels(w, h):
    """w x h bytes, levels 1..31, the English centred where the Japanese lines were (y ~ 95..155)."""
    ink = Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(ink)
    font = ImageFont.truetype(TTF, 15)
    for k, line in enumerate(DISCLAIMER):
        x0, y0, x1, y1 = draw.textbbox((0, 0), line, font=font)
        draw.text(((w - (x1 - x0)) // 2 - x0, 88 + 25 * k), line, font=font, fill=255)
    return bytes(31 - (v * 30 + 127) // 255 for v in ink.tobytes())


def after_first(d, stop=None):
    """The entries that follow a file's first entry (before stop): palettes the boot reader also waits for."""
    end = struct.unpack_from("<I", d, 4)[0]
    end += -end & 3
    return d[end:entries_end(d, end, stop)]


def build_disclaimer():
    """(original F0083, new F0083)."""
    d = open(os.path.join(DATA, "F0083.BIN"), "rb").read()
    (off, w, h, pix), = find_blocks(d)
    assert off == 0 and len(pix) == w * 2 * h, "F0083: unexpected layout"
    new_pix = disclaimer_pixels(w * 2, h)
    body = rle_encode(new_pix)
    assert rle(body, 0, len(new_pix))[0] == new_pix
    block = MAGIC + struct.pack("<II", 16 + len(body), 0) + struct.pack("<HH", w, h) + body
    block += b"\0" * (-len(block) & 3) + after_first(d)  # its palette
    if len(block) > len(d):
        raise SystemExit("F0083: new image is %d bytes, the file holds %d" % (len(block), len(d)))
    return d, block + b"\0" * (len(d) - len(block))


# F0042: the UI sprite sheet (a CLUT entry, then at 0x800 an RLE image whose header holds its VRAM place
# 640,256 instead of 0: 64 x 256 halfwords, 4bpp). Three labels on it are Japanese: (text, ink x, cap-top y,
# area x0, y0, x1, y1). Ink is 15; the area's Japanese ink (15, and the 9/12 edges in the bar) becomes its
# background (0, or 6 in the Guardian points bar), so the frames around stay.
UI_SHEET_AT, UI_NEXT = 0x800, 0x4800  # the next entry (sector-aligned) stays where it is
UI_LABELS = [("Owned", 176, 35, 174, 33, 208, 47),               # 所持数: shop, how many you have
             ("Guardian", 178, 59, 174, 56, 239, 70),            # ガーディアン
             ("Guardian Pts", 132, 219, 131, 219, 194, 227)]     # ガーディアンPTS: level-up bar


def build_ui_sheet():
    """(original F0042, new F0042)."""
    d = open(os.path.join(DATA, "F0042.BIN"), "rb").read()
    q = UI_SHEET_AT
    assert d[q:q + 4] == b"\x02\x01\x01\x00", "F0042: unexpected layout"
    size, x, y, w, h = struct.unpack_from("<I4H", d, q + 4)
    assert (x, y, w, h) == (640, 256, 64, 256)
    pix, end = rle(d, q + 16, w * h * 2)
    assert end == q + size and not any(d[end:UI_NEXT])
    W = w * 4
    px = bytearray((b >> s) & 15 for b in pix for s in (0, 4))
    for text, tx, ty, x0, y0, x1, y1 in UI_LABELS:
        bg = px[(y1 - 1) * W + x1 - 1]  # the area's bottom-right pixel is background
        for yy in range(y0, y1):
            for xx in range(x0, x1):
                if px[yy * W + xx] in (15, 9, 12):
                    px[yy * W + xx] = bg
        width, rows = compose(text)
        assert tx + width <= x1, text
        for r, line in enumerate(rows):
            for c, dot in enumerate(line):
                if dot not in ". ":
                    assert y0 <= ty + r - 2 < y1, text  # font rows 2-9 are the capitals
                    px[(ty + r - 2) * W + tx + c] = 15
    new_pix = bytes(px[i] | px[i + 1] << 4 for i in range(0, len(px), 2))
    body = rle_encode(new_pix)
    block = d[q:q + 4] + struct.pack("<I4H", 16 + len(body), x, y, w, h) + body
    if q + len(block) > UI_NEXT:
        raise SystemExit("F0042: new sheet is %d bytes, %d fit" % (len(block), UI_NEXT - q))
    return d, d[:q] + block + bytes(UI_NEXT - q - len(block)) + d[UI_NEXT:]


NAME_LAYOUT_RAM = 0x80024814
NAME_PAIRS = 0x800F8E34  # F0073 read pairs, running list of 3 words (FUN_800293ec: count in bits 25+)
DISCLAIMER_PAIR = 0x800FEC40  # F0083 read pair: 2 entries
NAME_GRID = ["ABCDEFGHIJKLM", "NOPQRSTUVWXYZ", "", "abcdefghijklm", "nopqrstuvwxyz", "",
             "0123456789-'.", "!?"] + [""] * 8  # row 15, columns 10-12: END (left blank, as in the original)
FULLWIDTH = {"-": "−", "'": "’", ".": "．", "!": "！", "?": "？", " ": "＿"}  # blank cells: a space
# The name is turned into codes by FUN_8004adf8, which looks each Shift-JIS character up in a dense table per
# lead byte (pointer, first trail) at 0x800F3744. Lowercase has placeholders (0x1C) there, and the hyphen and
# space map to the wide Japanese glyphs: point them at the English codes.
REVERSE_TABLES = 0x800F3744


def sjis(ch):
    if ch == "\0":  # END cells keep the original full-width space
        return "　".encode("shift_jis")
    full = FULLWIDTH.get(ch) or chr(ord(ch) + 0xFEE0)
    return full.encode("shift_jis")


def name_code_patches(exe, exe_ram):
    """[(RAM address, u16 code)] for the reverse table entries of the grid's characters."""
    from build_font import EN_CODES
    out = []
    for ch in set("".join(NAME_GRID)) | {" "}:
        lead, trail = sjis(ch)
        ptr, first = struct.unpack_from("<IH", exe, REVERSE_TABLES + 8 * (lead & 3) - exe_ram)
        assert lead in (0x81, 0x82) and first <= trail, "%r: no table entry" % ch
        at = ptr + 2 * (trail - first)
        old = struct.unpack_from("<H", exe, at - exe_ram)[0]
        if old != EN_CODES[ch]:
            assert old == 0x1C or ch in "- ", "%r: entry %x is in use" % (ch, old)
            out.append((at, EN_CODES[ch]))
    return out


def build_name_entry():
    """(original F0073, new F0073, new layout table bytes, new NAME_PAIRS words)."""
    d = open(os.path.join(DATA, "F0073.BIN"), "rb").read()
    blocks = list(find_blocks(d))
    off, w, h, pix = blocks[0]
    assert off == 0 and (w * 4, h) == (156, 208) and blocks[1][0] == 0x3800, "F0073: unexpected layout"
    px = bytearray((b >> s) & 15 for b in pix for s in (0, 4))
    W = w * 4
    for y in range(192):  # clear the 16 grid rows; the bottom strip (cursor shapes, -END-) stays
        px[y * W:(y + 1) * W] = bytes(W)
    for r, row in enumerate(NAME_GRID):
        for c, ch in enumerate(row):
            gw, rows = FONT[ch]
            x0, y0 = c * 12 + (12 - gw) // 2, r * 12
            for y, line in enumerate(rows):
                for x, dot in enumerate(line):
                    if dot != "." and dot != " ":
                        px[(y0 + y) * W + x0 + x] = 1
                        for sx, sy in ((1, 0), (0, 1), (1, 1)):  # shadow below and right, as the original
                            q = (y0 + y + sy) * W + x0 + x + sx
                            if y + sy < 12 and px[q] == 0:
                                px[q] = 2
    new_pix = bytes(px[i] | px[i + 1] << 4 for i in range(0, len(px), 2))
    body = rle_encode(new_pix)
    block = MAGIC + struct.pack("<II", 16 + len(body), 0) + struct.pack("<HH", w, h) + body
    block += b"\0" * (-len(block) & 3) + after_first(d, 0x3800)  # its palette
    if len(block) > 0x3800:
        raise SystemExit("F0073: new grid is %d bytes, %d fit before the next block" % (len(block), 0x3800))
    # the reader takes 0..0x3800 and 0x3800..0x4800 (running pair list NAME_PAIRS, 2 entries each): move the
    # second half up so each read ends in the sector its last entry does (see pair_end)
    half = block + bytes(-len(block) & 0x7FF)
    tail = d[0x3800:entries_end(d, 0x3800)]
    new = half + tail
    new += bytes(len(d) - len(new))
    words = [0x04000000, 0x04000000 | len(half), pair_end(new, len(half), 2)]
    assert pair_end(new, 0, 2) == len(half)
    layout = b"".join(sjis(ch) for r, row in enumerate(NAME_GRID) for ch in
                      (row.ljust(13) if r != 15 else row.ljust(10) + "\0\0\0"))
    assert len(layout) == 13 * 16 * 2
    return d, new, layout, words


if __name__ == "__main__":
    old, new = build_ui_sheet()
    sz, x, y, w, h = struct.unpack_from("<I4H", new, UI_SHEET_AT + 4)
    pix = rle(new, UI_SHEET_AT + 16, w * h * 2)[0]
    px = bytes(v * 17 for b in pix for v in (b & 15, b >> 4))
    Image.frombytes("L", (w * 4, h), px).resize((w * 12, h * 3), Image.NEAREST).save(os.path.join(sys.argv[1], "F0042.png"))
    print("F0042: %d -> %d bytes" % (struct.unpack_from("<I", old, UI_SHEET_AT + 4)[0], sz))
    old, new = build_disclaimer()
    (_, w, h, pix), = find_blocks(new)
    Image.frombytes("L", (w * 2, h), bytes(b * 8 for b in pix)).save(os.path.join(sys.argv[1], "F0083.png"))
    print("F0083: %d bytes used of %d" % (len(new.rstrip(b"\0")), len(new)))
    old, new, layout, words = build_name_entry()
    _, w, h, pix = next(find_blocks(new))
    px = bytes(min(255, v * 80) for b in pix for v in (b & 15, b >> 4))
    Image.frombytes("L", (w * 4, h), px).resize((w * 12, h * 3), Image.NEAREST).save(os.path.join(sys.argv[1], "F0073.png"))
    print("F0073 grid: %d bytes" % struct.unpack("<I", new[4:8])[0])
