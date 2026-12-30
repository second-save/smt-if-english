#!/usr/bin/env python3
"""
Put the English font (en_font.py) into the dialogue font (F0013) and set widths in SLPM_871.53.

The game renders proportionally: a glyph advances 1 + width[code] pixels (0 means 14) and its
sprite is cropped to that width. English letters, digits and punctuation replace the full-width
Latin glyphs; space, comma and hyphen use codes 0x562-0x564, which the original never uses.
The same glyphs go into the menu font (F0014, 12x12 cells) and the menu width table, so names and
menu text use the narrow letters too. Multi-letter glyphs ("th", "e ") can be passed as `mte` {code: text}: they are drawn from the same
letters with the same 1 px gap, so they look identical to the separate letters but take one code.

Glyph rows: '.' background, '#' bright, 'x' medium, 'o' dim (2bpp value 3, 2, 1, 0; F0013's palette is
grey 8, 16, 24 of 31 for 0, 1, 2). English ink is the brightest grey: value 0 is barely lighter than the box.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from en_font import glyphs  # noqa: E402
from extract_script import BASE, MAGIC, lz_decode, lz_encode  # noqa: E402
from rle_decode import find_blocks, rle_encode  # noqa: E402

FONT_FILE = os.path.join(BASE, "extracted", "D", "F0013.BIN")
EXE_FILE = os.path.join(BASE, "extracted", "SLPM_871.53")
WIDTH_TABLE = 0x800 + (0x800F2E80 - 0x80010000)  # file offset of the per-code width bytes
LAST_CODE = 0x566  # width table and font both end here
MAX_WIDTH = 12  # menus draw glyphs from 12 px cells (F0014), so nothing may be wider
MENU_FILE = os.path.join(BASE, "extracted", "D", "F0014.BIN")
MENU_WIDTHS = 0x800 + (0x800F2910 - 0x80010000)  # menu drawer FUN_80047688: hi nibble = left shift, lo + 1 = advance
SPACE_WIDTH = 3

EN_CODES = {" ": 0x562, ",": 0x563, "-": 0x564, ".": 0x003, ":": 0x005, "?": 0x006, "!": 0x007,
            "'": 0x010, '"': 0x011}
EN_CODES.update({chr(ord("0") + i): 0x2A + i for i in range(10)})
EN_CODES.update({chr(ord("A") + i): 0x34 + i for i in range(26)})
EN_CODES.update({chr(ord("a") + i): 0x4E + i for i in range(26)})

FONT = glyphs()
FONT[" "] = (SPACE_WIDTH, [""] * 12)
assert set(FONT) == set(EN_CODES), set(FONT) ^ set(EN_CODES)


def compose(text):
    """(width, rows) of `text` drawn as one glyph, letters 1 px apart as the renderer spaces them."""
    rows, width = [""] * 12, -1
    for ch in text:
        w, g = FONT[ch]
        rows = [r.ljust(width + 1, ".") + gr.ljust(w, ".") for r, gr in zip(rows, g)]
        width += 1 + w
    return width, rows


def glyph_bytes(rows):
    out = b""
    for row in rows:
        v = 0
        for x in range(16):
            px = row[x] if x < len(row) else "."
            v |= (3 - ".#xo".index(px)) << (2 * x)
        out += struct.pack("<I", v)
    return out


def all_glyphs(mte=None):
    """{code: (width, rows)} for everything English needs."""
    out = {EN_CODES[ch]: FONT[ch] for ch in FONT}
    for code, text in (mte or {}).items():
        out[code] = compose(text)
    assert all(c <= LAST_CODE and w <= MAX_WIDTH for c, (w, _) in out.items())
    return out


FONT_RAM = 0x801C4400  # F0013 entry 1 is loaded here (FUN_8004abe8): glyph c at FONT_RAM + 48 * c
SPARE_FIRST, SPARE_END = 0x400, 0x562  # these codes carry no English glyph; their bytes may hold other data


def build_font(mte=None, extra=b""):
    """F0013 with the English glyphs; `extra` is written over the glyphs of codes SPARE_FIRST..SPARE_END.
    Everything after the font entry (entry 2: a 32-byte palette) is kept. The result may be longer than
    the original file."""
    d = open(FONT_FILE, "rb").read()
    total, size = struct.unpack("<II", d[4:12])
    font = bytearray(lz_decode(d, 12, size)[0])
    for code, (_, rows) in all_glyphs(mte).items():
        assert not (extra and SPARE_FIRST <= code < SPARE_END), "glyph %x overlaps the spare area" % code
        font[code * 48:code * 48 + 48] = glyph_bytes(rows)
    assert len(extra) <= 48 * (SPARE_END - SPARE_FIRST), "extra data does not fit in the spare glyphs"
    font[48 * SPARE_FIRST:48 * SPARE_FIRST + len(extra)] = extra
    enc = lz_encode(bytes(font))
    blob = MAGIC + struct.pack("<II", 12 + len(enc), len(font)) + enc
    rest = d[(total + 3) & ~3:].rstrip(b"\0")  # entry 2 and anything after it
    new = blob + b"\0" * (-len(blob) % 4) + rest
    new += b"\0" * (max(len(d), len(new) + (-len(new) % 0x800)) - len(new))
    return d, new


def entries_end(d, p=0, stop=None):
    """End of the chained entries {u8 type, u8 method, u16, u32 size with header} from p (before stop), each
    4-aligned (the reader FUN_8002acb4 waits for the count its read pair gives, so none may be dropped)."""
    stop = len(d) if stop is None else stop
    while p < stop and d[p]:
        p += struct.unpack_from("<I", d, p + 4)[0]
        p += -p & 3
    return p


def pair_end(d, start, count):
    """Sector-rounded end for a read pair over `count` entries from `start`. The reader (FUN_8002946c) stops
    once it has them and resets without closing the CD read (FUN_80027e0c): if they end before the pair's
    last sector, the open read rejects every later sector below its position (FUN_800cd77c), and the next
    load of a lower file never finishes (the black screen after the seer, from F0073). A zero byte skips to
    the end of its sector (FUN_8002acb4); at a sector's start it would skip nothing, forever."""
    p = start
    for _ in range(count):
        while d[p] == 0:
            assert p & 0x7FF, "zero byte at a sector start: the reader would loop"
            p = (p | 0x7FF) + 1
        p += struct.unpack_from("<I", d, p + 4)[0]
        p += -p & 3
    return (p + 0x7FF) & ~0x7FF


def build_menu_font(mte=None):
    """Draw the English glyphs into the menu font F0014: one 4bpp image holding four 1-bit layers
    (CLUTs 0x7811-0x78d1 each show one bit) of 346 cells, 12x12, 21 per column; code c is cell
    c % 346 of layer c // 346."""
    d = open(MENU_FILE, "rb").read()
    (o, w, h, pix), = list(find_blocks(d))[:1]
    px = bytearray(b for v in pix for b in (v & 15, v >> 4))
    width = w * 4
    for code, (_, rows) in all_glyphs(mte).items():
        bit, cell = 1 << (code // 346), code % 346
        x0, y0 = cell // 21 * 12, cell % 21 * 12
        for y in range(12):
            for x in range(12):
                on = x < len(rows[y]) and rows[y][x] != "."
                i = (y0 + y) * width + x0 + x
                px[i] = px[i] | bit if on else px[i] & ~bit
    data = bytes(px[i] | px[i + 1] << 4 for i in range(0, len(px), 2))
    enc = rle_encode(data)
    blob = d[o:o + 4] + struct.pack("<IIHH", 16 + len(enc), 0, w, h) + enc
    # keep the entries after the image (the boot read pair expects all of them), 4-aligned like the reader
    old_end = struct.unpack_from("<I", d, o + 4)[0]
    old_end += -old_end & 3
    rest = d[old_end:entries_end(d, old_end)]
    blob += b"\0" * (-len(blob) & 3) + rest
    assert o == 0 and len(blob) <= len(d), "menu font grew past its file: %d > %d" % (len(blob), len(d))
    return d, blob + b"\0" * (len(d) - len(blob))


# The choice menu (FUN_80074cac) steps 0x1E0 bytes of sprites per option, but FUN_80075474 allocates
# 0x2D0 per option and frame. An option needs 2 * (20 * codes + 8) bytes (shadowed), so past 11 codes it
# overran the next option's linked sprites and hung the GPU chain (fortune-teller quiz). Double the
# allocation (n * 0x5A0 -> n * 0xB40: frame 2 starts at size / 2) and step 0x5A0: 35 codes fit, more
# than the 144 px column can show, so no option overflows.
CHOICE_STRIDE = [0x80074F38, 0x80074F78]  # addiu $s3, $s3, 0x1e0
CHOICE_ALLOC = 0x80075650  # sll $a1, $a1, 5 (n * 45 << 5)
CHOICE_MAX_CODES = 35
# Every dialogue message is copied, names expanded, into one heap block (S_WFONT.C, PTR 0x8010B4D8)
# allocated with 0x400 bytes; English needs more: allocate 0x800 (1023 codes).
MESSAGE_BUFFER_ALLOC = 0x80049580  # addiu $a0, $zero, 0x400
# Shift-JIS strings of the level-up screen (converted to glyph codes when drawn; full-width Latin letters
# are the English glyphs). Each replacement is no longer than the original and ends with the same NUL.
# That screen draws them in the large font, which has capitals only: lowercase came out as the macca sign.
SJIS_STRINGS = {0x800F862C: ("これでよろしいですか？", "ＣＯＮＦＩＲＭ？"), 0x800F8644: ("のこりポイント", "ＰＯＩＮＴＳ")}
PARTY_SUFFIX = 0x8002CEB0  # FUN_8002ce24: hero name + 達 ("and co.", code 0x3BB, now a letter pair) for [FF6F]
# The demon status screen (fusion result, COMP) draws the race into two 0xC0-byte slots (s1 + 0x624, one per
# frame) with a drop shadow: 2 * (20 * glyphs + 8) bytes, so 4 glyphs. A 5-glyph race ("Brute") wrote into
# what follows and hung the GPU chain after the fusion. Flag bit 0 drops the shadow: 9 glyphs fit.
RACE_SHADOW = 0x80078080  # ori $a3, $a3, 0x2ec


def build_exe(mte=None):
    d = open(EXE_FILE, "rb").read()
    new = bytearray(d)
    for a in CHOICE_STRIDE:
        at = 0x800 + a - 0x80010000
        assert d[at:at + 4] == bytes.fromhex("e0017326"), "unexpected code at %x" % a
        new[at:at + 2] = (0x5A0).to_bytes(2, "little")
    at = 0x800 + CHOICE_ALLOC - 0x80010000
    assert d[at:at + 4] == bytes.fromhex("40290500"), "unexpected code at %x" % CHOICE_ALLOC
    new[at:at + 4] = bytes.fromhex("80290500")  # sll $a1, $a1, 6
    at = 0x800 + MESSAGE_BUFFER_ALLOC - 0x80010000
    assert d[at:at + 4] == bytes.fromhex("00040424"), "unexpected code at %x" % MESSAGE_BUFFER_ALLOC
    new[at:at + 2] = (0x800).to_bytes(2, "little")
    at = 0x800 + PARTY_SUFFIX - 0x80010000
    assert d[at:at + 4] == bytes.fromhex("bb030524"), "unexpected code at %x" % PARTY_SUFFIX
    new[at:at + 4] = bytes.fromhex("ffff0534")  # ori $a1, $zero, 0xFFFF: the name alone
    at = 0x800 + RACE_SHADOW - 0x80010000
    assert d[at:at + 4] == bytes.fromhex("ec02e734"), "unexpected code at %x" % RACE_SHADOW
    new[at] = 0xED
    for a, (jp, en) in SJIS_STRINGS.items():
        at, old, text = 0x800 + a - 0x80010000, jp.encode("shift_jis"), en.encode("shift_jis")
        assert d[at:at + len(old) + 1] == old + b"\0" and len(text) <= len(old), "unexpected text at %x" % a
        new[at:at + len(old)] = text + b"\0" * (len(old) - len(text))
    for code, (width, _) in all_glyphs(mte).items():
        new[WIDTH_TABLE + code] = width
        new[MENU_WIDTHS + code] = width  # no left shift; advance width + 1, as in dialogue
    return d, bytes(new)


if __name__ == "__main__":
    assert compose("ab") == (11, [a.ljust(5, ".") + "." + b.ljust(5, ".") for a, b in zip(FONT["a"][1], FONT["b"][1])])
    old, new = build_font({0x109: "th"}, b"x" * 100)
    print("font OK: %d -> %d bytes used of %d" % (struct.unpack("<I", old[4:8])[0], struct.unpack("<I", new[4:8])[0], len(old)))
