#!/usr/bin/env python3
"""
Check a translation CSV (jp_text, en_text) without building a disc.

For every row with an en_text it reports:
  - jp_text not found in extracted_text/script_jp.csv
  - characters the English font cannot draw
  - control tags ([WAIT], [PAGE], [FFxx]) that differ from the Japanese, in count or order
  - lines wider than the dialogue box (BOX_PX) and pages with more than 3 lines
  - rows in the executable's fixed tables (locations, bomb messages, a few scenes): no longer than the
    Japanese. The menu/help/save tables share a pool about 1.5x the Japanese size.

Usage: check_translation.py FILE.csv|DIR [...]   exit status 1 if any problem was found
"""
import csv
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_font import EN_CODES, WIDTH_TABLE, build_exe  # noqa: E402
from extract_script import EXE_NAME, TBL, load_tbl  # noqa: E402
from insert_script import BOX_PX, EXE_POOL, EXE_POOL_EXTRA, EXE_ROOM, SCRIPT, encode_text  # noqa: E402

TAG = re.compile(r"\[(?:WAIT|PAGE|SP|[0-9A-F]{4})\]")


def tags(text):
    return [t for t in TAG.findall(text) if t not in ("[SP]",)]


def check(path, script, rev, widths):
    problems = 0
    where, fixed = {}, set()  # fixed: strings in exe tables that cannot grow
    for r in script:
        where.setdefault(r["jp_text"], set()).add(r["file"])
        if r["file"] == EXE_NAME and int(r["block"]) not in {**EXE_POOL, **EXE_POOL_EXTRA, **EXE_ROOM}:
            # (tables with room are checked by the build, which knows their whole size)
            fixed.add(r["jp_text"])
    for n, row in enumerate(csv.DictReader(open(path, encoding="utf-8")), 2):
        jp, en = row["jp_text"], row.get("en_text", "")
        if not en:
            continue
        msgs = []
        if jp not in where:
            msgs.append("Japanese text not in the script")
        bad = sorted({c for c in TAG.sub("", en).replace("\n", "") if c not in EN_CODES and c not in rev})
        if bad:
            msgs.append("cannot draw %r" % "".join(bad))
        if tags(jp) != tags(en):
            msgs.append("tags differ: jp %s / en %s" % (" ".join(tags(jp)), " ".join(tags(en))))
        if not bad:
            # [WAIT] only pauses (the drawer keeps its x and y), so lines run on across it to the next [PAGE]
            most = max(3, max(pg.count("\n") + 1 for pg in jp.split("[PAGE]")))  # help boxes take up to 5
            for page in en.split("[PAGE]"):
                if page.count("\n") >= most:
                    msgs.append("page has %d lines (max %d): %r" % (page.count("\n") + 1, most, page[:40]))
            for line in re.split(r"\n|\[PAGE\]", en):
                px = sum(1 + (widths[c] or 14) for c in encode_text(line, rev) if c < 0xFF00)
                if px > BOX_PX:
                    msgs.append("line %d px (max %d): %r" % (px, BOX_PX, line))
            if jp in fixed and len(encode_text(en, rev)) > len(encode_text(jp, rev)):
                msgs.append("text lives in the executable: keep it within %d codes" % len(encode_text(jp, rev)))
        for m in msgs:
            print("%s:%d: %s" % (path, n, m))
        problems += len(msgs)
    return problems


def main():
    rev = {c: k for k, c in load_tbl(TBL).items()}
    script = list(csv.DictReader(open(SCRIPT, encoding="utf-8")))
    widths = build_exe()[1][WIDTH_TABLE:]
    paths = [q for a in sys.argv[1:] for q in (sorted(glob.glob(os.path.join(a, "**", "*.csv"), recursive=True))
                                                 if os.path.isdir(a) else [a])]
    total = sum(check(p, script, rev, widths) for p in paths)
    print("%d problem(s)" % total)
    sys.exit(1 if total else 0)


if __name__ == "__main__":
    main()
