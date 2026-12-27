#!/usr/bin/env python3
"""Read a game file out of a built disc, following FILEPOS.DAT (files that grew are moved past the end).
  disc_file.py BIN F0094 [OUT]   (or import read_file)"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cdimage import DATA, SECTOR, iso_files  # noqa: E402


def read_sectors(fh, lba, size):
    out = bytearray()
    for k in range((size + DATA - 1) // DATA):
        fh.seek((lba + k) * SECTOR)
        out += fh.read(SECTOR)[24:24 + DATA]
    return bytes(out[:size])


def read_file(bin_path, name):
    """name: 'F0094' / 'F0094.BIN' (through FILEPOS.DAT) or an ISO path like '/SLPM_871.53'."""
    with open(bin_path, "rb") as fh:
        where = iso_files(fh)
        if name.startswith("/"):
            return read_sectors(fh, *where[name])
        fp = read_sectors(fh, *where["/FILEPOS.DAT"])
        k = int(name[1:5])
        lba, size = struct.unpack_from("<II", fp, 8 * k)
        return read_sectors(fh, lba, size)


if __name__ == "__main__":
    d = read_file(sys.argv[1], sys.argv[2])
    if len(sys.argv) > 3:
        open(sys.argv[3], "wb").write(d)
    print(len(d), "bytes")
