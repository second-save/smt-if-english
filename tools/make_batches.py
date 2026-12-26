#!/usr/bin/env python3
"""
Split the untranslated script into batch CSVs for translation.

Each unique Japanese string appears once, at its first occurrence, in script order. Strings from
debug-only files, strings already translated in translations/*.csv, and strings that look like binary data
read as text are left out. A batch holds about SIZE strings and ends at a block boundary when it can,
so a scene stays together.

Usage: make_batches.py [SIZE]   writes translations/batches/<file>_<nn>.csv (jp_text, en_text, id)
"""
import csv
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from extract_script import BASE, is_junk  # noqa: E402
from insert_script import SCRIPT, SKIP_FILES  # noqa: E402


def translated():
    done = set()
    for path in glob.glob(os.path.join(BASE, "translations", "**", "*.csv"), recursive=True):
        done |= {r["jp_text"] for r in csv.DictReader(open(path, encoding="utf-8"))}  # blank = judged not text
    return done


def main():
    size = int(sys.argv[1]) if len(sys.argv) > 1 else 150
    done, seen, todo = translated(), set(), []
    for r in csv.DictReader(open(SCRIPT, encoding="utf-8")):
        t = r["jp_text"]
        if r["file"] in SKIP_FILES or t in seen or t in done or is_junk(t):
            continue
        seen.add(t)
        todo.append(r)
    out_dir = os.path.join(BASE, "translations", "batches")
    os.makedirs(out_dir, exist_ok=True)
    count, i = 0, 0
    while i < len(todo):
        f = todo[i]["file"]
        j = i
        while j < len(todo) and todo[j]["file"] == f and (j - i < size or todo[j]["block"] == todo[j - 1]["block"]) \
                and j - i < 2 * size:
            j += 1
        n = len(glob.glob(os.path.join(out_dir, "%s_*.csv" % f[:5])))
        path = os.path.join(out_dir, "%s_%02d.csv" % (f[:5], n))
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["jp_text", "en_text", "id"])
            w.writerows([r["jp_text"], "", r["id"]] for r in todo[i:j])
        count += 1
        i = j
    print("%d strings in %d batches -> %s" % (len(todo), count, out_dir))


if __name__ == "__main__":
    main()
