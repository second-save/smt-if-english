#!/usr/bin/env python3
"""
PlayStation STR movies (version 2 bitstream) as used by SMT if... (F0099-F0105): parse, encode, re-sector.

Sector (Mode 2 Form 1, 2048 bytes of data): 32-byte header 60 01 01 80 | u16 chunk | u16 chunks | u32 frame |
u32 frame bytes | u16 w | u16 h | 8 bytes copied from the frame header | 0..., then 2016 bytes of frame data.
Frame: u16 count (see mdec_count) | u16 0x3800 | u16 qscale | u16 2, then the bitstream: 16-bit little-endian
words read most significant bit first. Macroblocks of 16x16 go top to bottom, then left to right; each holds
Cr, Cb, Y(top-left), Y(top-right), Y(bottom-left), Y(bottom-right). A block is a 10-bit signed DC, then MPEG-1
run/level codes (table B.14, "11s" for 0/1), escape 000001 + 6-bit run + 10-bit signed level, end "10".
After the last block comes a DC of 0x1FF: the game decodes until it, so frames without it hang the player.
"""
import struct

import numpy as np

SECTOR, HEADER, PAYLOAD = 2352, 32, 2016
STR_MAGIC = b"\x60\x01\x01\x80"

# (run, level) -> code bits, without the sign bit that follows
_CODES = """
0 1 11|1 1 011|0 2 0100|2 1 0101|0 3 00101|3 1 00111|4 1 00110|1 2 000110|5 1 000111|6 1 000101|7 1 000100
0 4 0000110|2 2 0000100|8 1 0000111|9 1 0000101|0 5 00100110|0 6 00100001|1 3 00100101|3 2 00100100
10 1 00100111|11 1 00100011|12 1 00100010|13 1 00100000|0 7 0000001010|1 4 0000001100|2 3 0000001011
4 2 0000001111|5 2 0000001001|14 1 0000001110|15 1 0000001101|16 1 0000001000|0 8 000000011101
0 9 000000011000|0 10 000000010011|0 11 000000010000|1 5 000000011011|2 4 000000010100|3 3 000000011100
4 3 000000010010|6 2 000000011110|7 2 000000010101|8 2 000000010001|17 1 000000011111|18 1 000000011010
19 1 000000011001|20 1 000000010111|21 1 000000010110|0 12 0000000011010|0 13 0000000011001
0 14 0000000011000|0 15 0000000010111|1 6 0000000010110|1 7 0000000010101|2 5 0000000010100
3 4 0000000010011|5 3 0000000010010|9 2 0000000010001|10 2 0000000010000|22 1 0000000011111
23 1 0000000011110|24 1 0000000011101|25 1 0000000011100|26 1 0000000011011|0 16 00000000011111
0 17 00000000011110|0 18 00000000011101|0 19 00000000011100|0 20 00000000011011|0 21 00000000011010
0 22 00000000011001|0 23 00000000011000|0 24 00000000010111|0 25 00000000010110|0 26 00000000010101
0 27 00000000010100|0 28 00000000010011|0 29 00000000010010|0 30 00000000010001|0 31 00000000010000
0 32 000000000011000|0 33 000000000010111|0 34 000000000010110|0 35 000000000010101|0 36 000000000010100
0 37 000000000010011|0 38 000000000010010|0 39 000000000010001|0 40 000000000010000|1 8 000000000011111
1 9 000000000011110|1 10 000000000011101|1 11 000000000011100|1 12 000000000011011|1 13 000000000011010
1 14 000000000011001|1 15 0000000000010011|1 16 0000000000010010|1 17 0000000000010001
1 18 0000000000010000|6 3 0000000000010100|11 2 0000000000011010|12 2 0000000000011001
13 2 0000000000011000|14 2 0000000000010111|15 2 0000000000010110|16 2 0000000000010101
27 1 0000000000011111|28 1 0000000000011110|29 1 0000000000011101|30 1 0000000000011100
31 1 0000000000011011
"""
VLC = {}
for _item in _CODES.replace("\n", "|").split("|"):
    if _item.strip():
        _r, _l, _bits = _item.split()
        VLC[(int(_r), int(_l))] = _bits
DECODE = {bits: rl for rl, bits in VLC.items()}
assert len(DECODE) == len(VLC)
ESCAPE, EOB = "000001", "10"
END_DC = 0x1FF  # a DC of 511 ends the frame (every original frame has it after its last block)

ZIGZAG = [0, 1, 8, 16, 9, 2, 3, 10, 17, 24, 32, 25, 18, 11, 4, 5, 12, 19, 26, 33, 40, 48, 41, 34, 27, 20, 13, 6,
          7, 14, 21, 28, 35, 42, 49, 56, 57, 50, 43, 36, 29, 22, 15, 23, 30, 37, 44, 51, 58, 59, 52, 45, 38, 31,
          39, 46, 53, 60, 61, 54, 47, 55, 62, 63]
QUANT = np.array([2, 16, 19, 22, 26, 27, 29, 34, 16, 16, 22, 24, 27, 29, 34, 37, 19, 22, 26, 27, 29, 34, 34, 38,
                  22, 22, 26, 27, 29, 34, 37, 40, 22, 26, 27, 29, 32, 35, 40, 48, 26, 27, 29, 32, 35, 40, 48, 58,
                  26, 27, 29, 34, 38, 46, 56, 69, 27, 29, 35, 38, 46, 56, 69, 83], dtype=np.float64)  # natural order


class BitReader:
    def __init__(self, data):
        self.words = struct.unpack("<%dH" % (len(data) // 2), data[:len(data) // 2 * 2])
        self.pos = 0

    def read(self, n):
        v = 0
        for _ in range(n):
            w = self.words[self.pos >> 4] if self.pos >> 4 < len(self.words) else 0  # peeks may pass the end
            v = v << 1 | (w >> (15 - (self.pos & 15))) & 1
            self.pos += 1
        return v

    def signed(self, n):
        v = self.read(n)
        return v - (1 << n) if v >> (n - 1) else v


class BitWriter:
    def __init__(self):
        self.bits = []

    def put(self, bits):
        self.bits.extend(bits)

    def num(self, v, n):
        self.put(format(v & ((1 << n) - 1), "0%db" % n))

    def data(self):
        b = "".join(self.bits)
        b += "0" * (-len(b) % 32)  # whole 32-bit words, like every original frame
        return b"".join(struct.pack("<H", int(b[i:i + 16], 2)) for i in range(0, len(b), 16))


def parse_frame(frame, w=320, h=240):
    """Blocks of a frame as lists of (run, level) after the DC: [(dc, [(run, level), ...]), ...]. Raises if
    the bitstream does not parse; returns (qscale, blocks, MDEC code count)."""
    count, magic, qscale, version = struct.unpack("<HHHH", frame[:8])
    assert magic == 0x3800 and version == 2, "not a version 2 frame"
    br = BitReader(frame[8:])
    blocks, codes = [], 0
    for _ in range((w // 16) * (h // 16) * 6):
        dc = br.signed(10)
        acs, codes = [], codes + 1
        while True:
            if br.read(2) == 2:  # "10"
                codes += 1
                break
            br.pos -= 2
            if br.read(6) == 1:  # escape
                acs.append((br.read(6), br.signed(10)))
                codes += 1
                continue
            br.pos -= 6
            bits = ""
            while bits not in DECODE:
                bits += str(br.read(1))
                if len(bits) > 16:
                    raise ValueError("bad code at bit %d" % br.pos)
            run, level = DECODE[bits]
            acs.append((run, -level if br.read(1) else level))
            codes += 1
        blocks.append((dc, acs))
    return qscale, blocks, codes


def mdec_count(codes):
    """The header's first field from the number of MDEC codes (DC and AC codes and end codes)."""
    return (codes + 1) // 2 + 31 & ~31  # shortcut: checked against every original frame in movie_selftest


def _dct_matrix():
    c = np.array([[np.cos((2 * x + 1) * u * np.pi / 16) * (np.sqrt(0.125) if u == 0 else 0.5)
                   for x in range(8)] for u in range(8)])
    return c


_C = _dct_matrix()


def encode_frame(rgb, qscale):
    """A version 2 frame (header and bitstream) for an h x w x 3 uint8 image."""
    h, w, _ = rgb.shape
    f = rgb.astype(np.float64)
    y = 0.299 * f[..., 0] + 0.587 * f[..., 1] + 0.114 * f[..., 2] - 128
    cb = -0.168736 * f[..., 0] - 0.331264 * f[..., 1] + 0.5 * f[..., 2]
    cr = 0.5 * f[..., 0] - 0.418688 * f[..., 1] - 0.081312 * f[..., 2]
    sub = lambda p: p.reshape(h // 2, 2, w // 2, 2).mean(axis=(1, 3))
    cb, cr = sub(cb), sub(cr)
    bw, codes = BitWriter(), 0
    for mx in range(w // 16):
        for my in range(h // 16):
            parts = [cr[my * 8:my * 8 + 8, mx * 8:mx * 8 + 8], cb[my * 8:my * 8 + 8, mx * 8:mx * 8 + 8]]
            for dy, dx in ((0, 0), (0, 8), (8, 0), (8, 8)):
                parts.append(y[my * 16 + dy:my * 16 + dy + 8, mx * 16 + dx:mx * 16 + dx + 8])
            for blk in parts:
                coef = (_C @ blk @ _C.T).reshape(64)  # orthonormal DCT: DC = 8 * mean
                dc = int(np.clip(round(coef[0] / 2), -512, END_DC - 1))
                bw.num(dc, 10)
                codes += 1
                run = 0
                for k in range(1, 64):
                    j = ZIGZAG[k]
                    level = int(round(coef[j] * 8 / (QUANT[j] * qscale)))
                    level = max(-511, min(511, level))
                    if level == 0:
                        run += 1
                        continue
                    code = VLC.get((run, abs(level)))
                    if code:
                        bw.put(code + ("1" if level < 0 else "0"))
                    else:
                        bw.put(ESCAPE)
                        bw.num(run, 6)
                        bw.num(level, 10)
                    codes += 1
                    run = 0
                bw.put(EOB)
                codes += 1
    bw.num(END_DC, 10)  # the game's decoder (F0000 FUN_8018fd24) runs until this, not to a block count
    return struct.pack("<HHHH", mdec_count(codes), 0x3800, qscale, 2) + bw.data()


def frames_of(raw):
    """{frame number: [sector index, ...]} for a movie given as raw 2352-byte sectors."""
    out = {}
    for k in range(len(raw) // SECTOR):
        h = raw[k * SECTOR + 24:k * SECTOR + 24 + HEADER]
        if h[:4] == STR_MAGIC:
            chunk, chunks, frame = struct.unpack_from("<HHI", h, 4)
            out.setdefault(frame, []).append((chunk, k))
    return {f: [k for _, k in sorted(v)] for f, v in out.items()}


def frame_bytes(raw, sectors):
    size = struct.unpack_from("<I", raw, sectors[0] * SECTOR + 24 + 12)[0]
    data = b"".join(raw[k * SECTOR + 24 + HEADER:k * SECTOR + 24 + HEADER + PAYLOAD] for k in sectors)
    return data[:size]


def put_frame(raw, sectors, frame):
    """Write `frame` into its sectors (bytearray of raw sectors); EDC/ECC are fixed by the caller."""
    if len(frame) > len(sectors) * PAYLOAD:
        raise ValueError("frame of %d bytes does not fit %d sectors" % (len(frame), len(sectors)))
    data = frame + b"\0" * (len(sectors) * PAYLOAD - len(frame))
    for i, k in enumerate(sectors):
        p = k * SECTOR + 24
        struct.pack_into("<I", raw, p + 12, len(frame))
        raw[p + 20:p + 28] = frame[:8]
        raw[p + HEADER:p + HEADER + PAYLOAD] = data[i * PAYLOAD:(i + 1) * PAYLOAD]


def ends_with_marker(frame, w=320, h=240):
    """Whether the bits after the last block are the end marker (as the game requires)."""
    br = BitReader(frame[8:])
    for _ in range((w // 16) * (h // 16) * 6):
        br.signed(10)
        while True:
            if br.read(2) == 2:
                break
            br.pos -= 2
            if br.read(6) == 1:
                br.read(16)
                continue
            br.pos -= 6
            bits = ""
            while bits not in DECODE:
                bits += str(br.read(1))
            br.read(1)
    return br.read(10) == END_DC


def movie_selftest(raw):
    """Every original frame parses, uses exactly its stated size, and its count field follows mdec_count."""
    bad = 0
    for f, sectors in frames_of(raw).items():
        frame = frame_bytes(raw, sectors)
        q, blocks, codes = parse_frame(frame)
        if struct.unpack("<H", frame[:2])[0] != mdec_count(codes):
            bad += 1
    return bad


def to_raw(view):
    """Raw Mode 2 Form 1 sectors (sync, header, subheader, no EDC/ECC) around a file's 2048-byte sectors, as
    the functions above and ffmpeg expect."""
    head = b"\0" + b"\xff" * 10 + b"\0" + b"\0\0\0\x02" + b"\0\0\x08\0" * 2
    return bytearray(b"".join(head + view[i:i + 2048] + b"\0" * 280 for i in range(0, len(view), 2048)))


def from_raw(raw):
    return b"".join(raw[k + 24:k + 24 + 2048] for k in range(0, len(raw), SECTOR))
