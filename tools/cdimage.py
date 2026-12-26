#!/usr/bin/env python3
"""
Write files back into a MODE2/2352 BIN image (Mode 2 Form 1 sectors), recomputing EDC/ECC.

The original image is never modified: patch_files() copies it to a new path first.
Files are located through the ISO 9660 directory (iso_files) and patched in place (same size),
or written whole at a given LBA (relocated files; the caller updates FILEPOS.DAT).
Never locate files by content: several files share identical sectors.
Relocated data goes over existing empty Form 1 sectors (the ZZZ.BIN filler), so sector headers
are already valid.
"""
import os
import shutil

SECTOR = 2352
DATA = 2048


def _edc_table():
    t = []
    for i in range(256):
        e = i
        for _ in range(8):
            e = (e >> 1) ^ (0xD8018001 if e & 1 else 0)
        t.append(e)
    return t


EDC = _edc_table()
ECC_F = [0] * 256
ECC_B = [0] * 256
for _i in range(256):
    _j = (_i << 1) ^ (0x11D if _i & 0x80 else 0)
    ECC_F[_i] = _j
    ECC_B[_i ^ _j] = _i


def edc(data):
    e = 0
    for b in data:
        e = (e >> 8) ^ EDC[(e ^ b) & 0xFF]
    return e.to_bytes(4, "little")


def _ecc_pq(buf, major, minor, mmul, minc, out_off):
    size = major * minor
    for m in range(major):
        index = (m >> 1) * mmul + (m & 1)
        a = b = 0
        for _ in range(minor):
            t = buf[index]
            index += minc
            if index >= size:
                index -= size
            a ^= t
            b ^= t
            a = ECC_F[a]
        a = ECC_B[ECC_F[a] ^ b]
        buf[out_off + m] = a
        buf[out_off + m + major] = a ^ b


def fix_sector(sec):
    """Recompute EDC and ECC of a Mode 2 Form 1 sector (bytearray of 2352) in place."""
    sec[2072:2076] = edc(sec[16:2072])
    hdr = sec[12:16]
    sec[12:16] = b"\0\0\0\0"  # Mode 2: ECC is computed with the header zeroed
    region = sec[12:]
    _ecc_pq(region, 86, 24, 2, 86, 2076 - 12)   # P
    _ecc_pq(region, 52, 43, 86, 88, 2248 - 12)  # Q
    sec[12:] = region
    sec[12:16] = hdr


def iso_files(fh):
    """{path: (lba, size)} for every file in the image's ISO 9660 directory, e.g. '/D/F0018.BIN'."""
    def sector(lba):
        fh.seek(lba * SECTOR)
        return fh.read(SECTOR)[24:24 + DATA]

    out = {}

    def walk(lba, size, path):
        data = b"".join(sector(lba + k) for k in range((size + DATA - 1) // DATA))
        i = 0
        while i < len(data):
            n = data[i]
            if n == 0:
                i = (i // DATA + 1) * DATA
                continue
            r = data[i:i + n]
            ext, sz = int.from_bytes(r[2:6], "little"), int.from_bytes(r[10:14], "little")
            name = r[33:33 + r[32]]
            if name not in (b"\0", b"\1"):
                name = name.decode("ascii").split(";")[0]
                if r[25] & 2:
                    walk(ext, sz, path + name + "/")
                else:
                    out[path + name] = (ext, sz)
            i += n

    root = sector(16)[156:156 + 34]
    walk(int.from_bytes(root[2:6], "little"), int.from_bytes(root[10:14], "little"), "/")
    return out


def patch_files(src_bin, dst_bin, files, moved=()):
    """files: [(iso path, original bytes, new bytes)] patched in place; moved: [(lba, new bytes)]
    written at lba. Copies src_bin to dst_bin and writes the new data."""
    shutil.copyfile(src_bin, dst_bin)
    with open(dst_bin, "r+b") as fh:
        jobs = []
        pad = lambda b: b + b"\0" * (-len(b) % DATA)  # last sector is zero-padded on disc
        where = iso_files(fh)
        for path, old, new in files:
            assert len(new) == len(old), "file size must not change"
            lba, size = where[path]
            assert size == len(old), "%s: size on disc %d, expected %d" % (path, size, len(old))
            fh.seek(lba * SECTOR)
            assert fh.read(SECTOR)[24:24 + DATA] == pad(old[:DATA]), "%s: unexpected data on disc" % path
            jobs.append((lba, pad(old), pad(new)))
        jobs += [(lba, None, pad(new)) for lba, new in moved]
        for lba, old, new in jobs:
            for i in range(0, len(new), DATA):
                if old is not None and new[i:i + DATA] == old[i:i + DATA]:
                    continue
                fh.seek((lba + i // DATA) * SECTOR)
                sec = bytearray(fh.read(SECTOR))
                assert sec[18] & 0x20 == 0, "expected a Form 1 sector"
                sec[24:24 + DATA] = new[i:i + DATA]
                fix_sector(sec)
                fh.seek((lba + i // DATA) * SECTOR)
                fh.write(sec)


def selftest(bin_path, lba=3553, count=8):
    """Recomputing EDC/ECC on untouched sectors must reproduce them exactly."""
    with open(bin_path, "rb") as fh:
        for k in range(count):
            fh.seek((lba + k) * SECTOR)
            sec = bytearray(fh.read(SECTOR))
            orig = bytes(sec)
            fix_sector(sec)
            assert bytes(sec) == orig, "EDC/ECC mismatch at LBA %d" % (lba + k)


if __name__ == "__main__":
    import sys
    selftest(sys.argv[1])
    print("EDC/ECC self-test OK")
