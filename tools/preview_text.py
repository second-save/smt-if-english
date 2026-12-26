#!/usr/bin/env python3
"""
Render text the way the game's dialogue box does (glyphs from F0013, widths from the table in
SLPM_871.53, advance = 1 + width), to check how English lines fit.

Usage: preview_text.py OUT.png "text" [more lines...]   (ASCII is mapped like insert_script.py)
Uses the patched font and widths from build_font.py (narrow space, comma, hyphen).
"""
import os
import struct
import sys

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from extract_script import TBL, load_tbl, lz_decode  # noqa: E402
from build_font import WIDTH_TABLE, build_exe, build_font  # noqa: E402
from insert_script import encode_text  # noqa: E402



def render(lines, font, widths, scale=3):
    rev = {c: k for k, c in load_tbl(TBL).items()}
    rows = [[c for c in encode_text(t, rev) if c < 0xFF00] for t in lines]
    W = max(sum(1 + (widths[c] or 14) for c in r) for r in rows) + 4
    im = Image.new("L", (W, 14 * len(rows)), 60)
    px = im.load()
    for ln, row in enumerate(rows):
        x = 2
        for c in row:
            gw = widths[c] or 14  # the game draws the glyph sprite only this wide
            for y, r in enumerate(struct.unpack("<12I", font[c * 48:c * 48 + 48])):
                for gx in range(gw):
                    v = (r >> (2 * gx)) & 3
                    if v != 3 and x + gx < W:  # 3 = background
                        px[x + gx, ln * 14 + 1 + y] = 255 - v * 70
            x += 1 + (widths[c] or 14)
    return im.resize((im.width * scale, im.height * scale), Image.NEAREST)


if __name__ == "__main__":
    blob = build_font()[1]
    font = lz_decode(blob, 12, struct.unpack("<I", blob[8:12])[0])[0]
    widths = build_exe()[1][WIDTH_TABLE:WIDTH_TABLE + 0x570]
    render(sys.argv[2:], font, widths).save(sys.argv[1])
