#!/usr/bin/env python3
"""
Decode the RLE-compressed 4bpp images used by SMT if... (PS1).

Block format (little-endian), found at the start of F0005-F0014 and inside
F0015/F0072/F0074/F0080/...:
  u32 magic 0x00000102 | u32 size (incl. 16-byte header) | u32 0 | u16 w (halfwords) | u16 h
  data: c >= 0x80 -> repeat next byte (c - 0x80 + 3) times
        c <  0x80 -> copy next (c + 1) bytes
Decoded output is w*h*2 bytes of 4bpp pixels (pixel width = w*4).

Usage: rle_decode.py OUT_DIR FILE...   writes <file>_<offset>_<W>x<H>.png per block
Font sheets: F0012 (kana/latin, 21 glyphs per row from y=130), F0014 (kanji, 17 per row).
"""
import os
import struct
import sys

from PIL import Image

MAGIC = b"\x02\x01\x00\x00"


def rle(d, p, need):
    out = bytearray()
    while len(out) < need:
        c = d[p]
        p += 1
        if c >= 0x80:
            out += bytes([d[p]]) * (c - 0x80 + 3)
            p += 1
        else:
            out += d[p:p + c + 1]
            p += c + 1
    return bytes(out), p


def rle_encode(data):
    """Inverse of rle(): runs of 3..130 equal bytes become one repeat token, the rest literal tokens."""
    out, i, lit = bytearray(), 0, bytearray()

    def flush():
        for k in range(0, len(lit), 128):
            out.append(len(lit[k:k + 128]) - 1)
            out.extend(lit[k:k + 128])
        lit.clear()
    while i < len(data):
        n = 1
        while i + n < len(data) and data[i + n] == data[i] and n < 130:
            n += 1
        if n >= 3:
            flush()
            out += bytes([0x80 + n - 3, data[i]])
            i += n
        else:
            lit.append(data[i])
            i += 1
    flush()
    return bytes(out)


def find_blocks(d):
    """Yield (offset, w, h, pixels) for every block that decodes to exactly its stated size."""
    i = d.find(MAGIC)
    while i != -1:
        size = struct.unpack("<I", d[i + 4:i + 8])[0]
        w, h = struct.unpack("<HH", d[i + 12:i + 16])
        if 0 < w <= 512 and 0 < h <= 512 and 16 < size <= len(d) - i:
            try:
                out, p = rle(d, i + 16, w * h * 2)
                if p - i == size and len(out) == w * h * 2:  # exact fit rejects false magic hits
                    yield i, w, h, out
            except IndexError:
                pass
        i = d.find(MAGIC, i + 1)


def to_png(w, h, pix, path):
    im = Image.new("L", (w * 4, h))
    px = im.load()
    for n, b in enumerate(pix):
        y, x = divmod(n * 2, w * 4)
        px[x, y] = (b & 15) * 17
        px[x + 1, y] = (b >> 4) * 17
    im.save(path)


def _selftest():
    sample = bytes([1, 2, 3, 0, 0, 0, 0, 5] + [7] * 200 + list(range(140)))
    assert rle(rle_encode(sample), 0, len(sample))[0] == sample
    # 3 literal bytes (ctrl 0x02), then 0x00 repeated 3 times (ctrl 0x80) -> 6 bytes = w 3 halfwords x h 1
    data = MAGIC + struct.pack("<IIHH", 16 + 6, 0, 3, 1) + bytes([0x02, 1, 2, 3, 0x80, 0])
    assert list(find_blocks(data)) == [(0, 3, 1, bytes([1, 2, 3, 0, 0, 0]))]


if __name__ == "__main__":
    _selftest()
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    out_dir = sys.argv[1]
    os.makedirs(out_dir, exist_ok=True)
    for f in sys.argv[2:]:
        d = open(f, "rb").read()
        for off, w, h, pix in find_blocks(d):
            to_png(w, h, pix, os.path.join(out_dir, f"{os.path.basename(f)}_{off:06x}_{w * 4}x{h}.png"))
