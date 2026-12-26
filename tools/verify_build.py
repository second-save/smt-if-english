#!/usr/bin/env python3
"""
Read a built disc image back the way the game finds its data and check every string.

Each data file is read from the LBA and size its FILEPOS.DAT entry gives (FILEPOS.DAT and the executable
from the ISO directory, which they never leave), then the extractor's own logic walks it. Every string,
in order, must equal what insert_script.py meant to write (<image>.expected.csv): the English codes for
translated rows, the original codes for all others.

Usage: verify_build.py "build/SMT if (full).bin"
"""
import csv
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cdimage import DATA as SECTOR_DATA, SECTOR, iso_files  # noqa: E402
from build_font import FONT_RAM, entries_end, pair_end  # noqa: E402
from build_images import DISCLAIMER_PAIR, NAME_PAIRS  # noqa: E402
from extract_script import DATA, EXE_NAME, TBL, exe_table, extract, load_tbl, sector_chains, table_bytes  # noqa: E402
from insert_script import AREA_FIRST, AREA_LAST, EXE_BASE, FONT_PAIR, INDEX_LISTS, EXE_POOL, EXE_POOL_EXTRA, OVERLAY_BASE, OVERLAY_REFS, SCRIPT  # noqa: E402


HEADER = 12  # entry header: type, method, flags, total size, decoded size


def chain(d):
    """Type and method of each entry the game's reader (FUN_8002acb4) would see: a zero byte skips to the next
    sector, entries are 4-aligned. None if d is not a chain of entries."""
    p, out = 0, []
    while p < len(d):
        if d[p] == 0:
            p = (p | 0x7FF) + 1
            continue
        size = struct.unpack_from("<I", d, p + 4)[0] if p + 8 <= len(d) else 0
        if d[p] not in (1, 2, 3) or size < 8 or (p & 0x7FF) > 0x800 - HEADER:
            return None  # the reader takes the header from the current sector buffer: it must not straddle
        out.append(d[p:p + 2])
        p += size + (-(p + size) & 3)
    return out


def entry_spans(d):
    """Start of each chained entry, as the reader walks them."""
    p, out = 0, []
    while p < len(d) and (d[p] or p & 0x7FF):
        if d[p] == 0:
            p = (p | 0x7FF) + 1
            continue
        out.append(p)
        p = entries_end(d, p, p + 1)
    return out


READ_PAIRS = [("F0013.BIN", FONT_PAIR, 2), ("F0073.BIN", NAME_PAIRS, 3), ("F0083.BIN", DISCLAIMER_PAIR, 2)]


def main():
    image = sys.argv[1]
    want = {r["id"]: r["raw_hex"] for r in csv.DictReader(open(os.path.splitext(image)[0] + ".expected.csv"))}
    script = list(csv.DictReader(open(SCRIPT, encoding="utf-8")))
    with open(image, "rb") as fh:
        def read(lba, size):
            out = bytearray()
            for k in range((size + SECTOR_DATA - 1) // SECTOR_DATA):
                fh.seek((lba + k) * SECTOR)
                out += fh.read(SECTOR)[24:24 + SECTOR_DATA]
            return bytes(out[:size])

        where = iso_files(fh)
        filepos = read(*where["/FILEPOS.DAT"])
        exe = read(*where["/" + EXE_NAME])

        def read_data(f):
            k = int(f[1:5])
            return read(*struct.unpack("<II", filepos[k * 8:k * 8 + 8]))

        # every changed file must keep the original's entries: read pairs fix their count, and a missing
        # one makes the reader wait forever (the boot hung on F0014 that way)
        chains, chain_bad = 0, 0
        for f in sorted(os.listdir(DATA)):
            old = open(os.path.join(DATA, f), "rb").read()
            if not f.endswith(".BIN") or len(old) > 8 << 20 or chain(old) is None:
                continue
            new = read_data(f)
            if new != old and chain(new) != chain(old):
                print("%s: entries %s, the original has %s" % (f, len(chain(new) or []), len(chain(old))))
                chain_bad += 1
            chains += 1
        # a read pair must end in the sector of its last entry, or the CD read stays open (see pair_end)
        lists = [(f, struct.unpack_from("<%dI" % n, exe, at - EXE_BASE)) for f, at, n in READ_PAIRS]
        for f in INDEX_LISTS:  # running lists closed by the unflagged file size
            words, i = [], INDEX_LISTS[f] - EXE_BASE
            while not words or words[-1] >> 25:
                words.append(struct.unpack_from("<I", exe, i)[0])
                i += 4
            lists.append((f, words))
        for k in range(AREA_FIRST, AREA_LAST + 1):  # read whole: all entries up to the file's last sector
            f = "F%04d.BIN" % k
            d = read_data(f)
            lists.append((f, [len(entry_spans(d)) << 25, len(d)]))
        for f, words in lists:
            at = INDEX_LISTS.get(f, 0)
            for w0, w1 in zip(words, words[1:]):
                try:
                    ok = pair_end(read_data(f), w0 & 0x1FFFFFF, w0 >> 25) == (w1 + 0x7FF) & 0x1FFF800
                except AssertionError:
                    ok = False
                if not ok:
                    print("%s: read pair %08x..%08x at %x does not end with its entries" % (f, w0, w1, at))
                    chain_bad += 1

        font = [b for subs in sector_chains(read_data("F0013.BIN")).values() for _, b in subs][0]

        def font_table(at):  # a table moved into the font: its offsets were turned into pointers
            t = font[at - FONT_RAM:]
            n = struct.unpack("<I", t[:4])[0] - at  # first pointer -> table size
            offs = [p - at for p in struct.unpack("<%dI" % (n // 4), t[:n])]
            return table_bytes(struct.pack("<%dI" % len(offs), *offs) + t[n:], 0)

        def pair(buf, base, lui, lo):
            return (struct.unpack_from("<H", buf, lui - base)[0] << 16) + struct.unpack_from("<h", buf, lo - base)[0]

        def exe_table_at(addr):  # pooled tables: follow the lui/addiu pair their boot init uses
            if addr in EXE_POOL or addr in EXE_POOL_EXTRA:
                addr = pair(exe, EXE_BASE, *(EXE_POOL[addr] if addr in EXE_POOL else EXE_POOL_EXTRA[addr][0]))
            return font_table(addr) if addr >= FONT_RAM else exe_table(exe, addr)

        def overlay_table(f, q):  # follow the overlay's own lui/addiu pair
            o = read_data(f)
            if f not in OVERLAY_REFS:  # never moves
                return table_bytes(o, q)
            at = pair(o, OVERLAY_BASE, *OVERLAY_REFS[f][0][0])
            return table_bytes(o, q) if at == OVERLAY_BASE + q else font_table(at)

        got = extract(sorted(os.listdir(DATA)), read_data, exe, load_tbl(TBL), exe_table_at, overlay_table)
    bad = 0
    by_file = {}
    for r in script:
        by_file.setdefault(r["file"], []).append(r)
    for f, rows in by_file.items():
        if f == "F0013.BIN":  # the font: its "strings" are glyph pixels, rebuilt on purpose
            continue
        new = [g for g in got if g[1] == f]
        if len(new) != len(rows):
            print("%s: %d strings on disc, %d expected" % (f, len(new), len(rows)))
            bad += 1
            continue
        for r, g in zip(rows, new):
            if g[5] != want[r["id"]]:
                bad += 1
                if bad <= 10:
                    print("%s row %s: disc %s... expected %s..." % (f, r["id"], g[5][:40], want[r["id"]][:40]))
    bad += chain_bad
    print("%d strings and %d entry chains checked, %d mismatch(es)" % (len(script), chains, bad))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
