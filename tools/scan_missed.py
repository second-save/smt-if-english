#!/usr/bin/env python3
"""
Find Japanese strings the extractor never saw (the cause of v1.0's mixed Japanese/English lines: an
unextracted line keeps kanji codes that insert_script.py reuses for English letter pairs).

Scans every data file (raw bytes, every LZ/raw chain entry, F0094's entries) and the executable, at
both byte parities, for runs of text codes holding at least MIN_KANA kana, and prints those that no
row of extracted_text/script_jp.csv covers. Debug-only files are listed apart.

Usage: scan_missed.py [MIN_KANA]   (default 2); exit 1 if any non-debug run is found
"""
import csv
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from extract_script import (BASE, DATA, ENTRY_FILES, EXE_NAME, EXE_RAM, OVERLAY_TABLES, RAW, TBL, decode, entries,  # noqa: E402
                            load_tbl, sector_chains, text_runs)
from insert_script import SKIP_FILES, SCRIPT  # noqa: E402

T = load_tbl(TBL)
KANA = {k for k, c in T.items() if "\u3041" <= c <= "\u30fa"}


def runs(buf, min_kana):
    """Text-like runs: FFFF-terminated, with min_kana kana in a row (binary data rarely has either)."""
    for par in (0, 1):
        for off, run in text_runs(buf[par:], 1):
            end = off + par + 2 * len(run)
            if buf[end:end + 2] != b"\xff\xff":
                continue
            best = cur = 0
            for c in run:
                cur = cur + 1 if c in KANA else 0
                best = max(best, cur)
            if best >= min_kana:
                yield off + par, run


def main():
    min_kana = int(sys.argv[1]) if len(sys.argv) > 1 else 2
    cover = {}  # (file, unit) -> set of covered byte offsets
    def mark(f, unit, start, n):
        cover.setdefault((f, unit), set()).update(range(start, start + 2 * n + 2))
    script = list(csv.DictReader(open(SCRIPT, encoding="utf-8")))
    raw_entry = {}
    for r in script:
        f, b, o, n = r["file"], int(r["block"]), int(r["offset"]), len(r["raw_hex"].split())
        if f == EXE_NAME:
            mark(f, "file", b - EXE_RAM + o, n)
        elif b == -1 or OVERLAY_TABLES.get(f) == b:
            mark(f, "file", (0 if b == -1 else b) + o, n)
        else:
            mark(f, b, o, n)
            raw_entry.setdefault(f, set()).add((b, o, n))
    out, debug = [], []
    names = sorted(os.listdir(DATA)) + [EXE_NAME]
    for f in names:
        d = open(os.path.join(DATA, f) if f != EXE_NAME else os.path.join(BASE, "extracted", f), "rb").read()
        if len(d) > 8 << 20:
            continue
        for b, o, n in raw_entry.get(f, ()):  # rows in uncompressed entries also sit in the raw file
            if d[b:b + 4] == RAW or (f in ENTRY_FILES and d[b + 1:b + 2] == b"\0"):
                mark(f, "file", b + 8 + o, n)
        units = [("file", d)]
        if f != EXE_NAME:
            units += [(q, buf) for subs in sector_chains(d).values() for q, buf in subs if d[q:q + 4] != RAW]
            if f in ENTRY_FILES:
                units += [(q, buf) for q, buf in entries(d) if d[q + 1:q + 2] != b"\0"]
        for q, _ in units[1:]:  # compressed bytes in the raw file are not text
            mark(f, "file", q, struct.unpack_from("<I", d, q + 4)[0] // 2)
        for unit, buf in units:
            cov = cover.get((f, unit), set())
            for off, run in runs(buf, min_kana):
                if not any(x in cov for x in range(off, off + 2 * len(run), 2)):
                    (debug if f in SKIP_FILES else out).append((f, unit, off, decode(run, T)))
    for f, unit, off, text in out:
        print("%s %s +%x: %r" % (f, unit, off, text[:80]))
    print("%d uncovered runs (%d more in debug-only/skipped files)" % (len(out), len(debug)))
    sys.exit(1 if out else 0)


if __name__ == "__main__":
    main()
