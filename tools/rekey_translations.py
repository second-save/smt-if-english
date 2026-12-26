#!/usr/bin/env python3
"""
After a fix to smt_if_ps1.tbl changes how some Japanese decodes, carry every translation over to the new
jp_text. Rows are matched by id between the old and the new script CSV (ids do not change when only
the table changes).

Usage: rekey_translations.py OLD_script_jp.csv   (run after re-extracting; rewrites translations/**/*.csv)
"""
import csv
import glob
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from extract_script import BASE  # noqa: E402
from insert_script import SCRIPT  # noqa: E402


def main():
    old = {r["id"]: r for r in csv.DictReader(open(sys.argv[1], encoding="utf-8"))}
    new = {r["id"]: r for r in csv.DictReader(open(SCRIPT, encoding="utf-8"))}
    assert old.keys() == new.keys() and all(old[i]["raw_hex"] == new[i]["raw_hex"] for i in old), \
        "the script's rows changed, not just their decoding"
    remap = {old[i]["jp_text"]: new[i]["jp_text"] for i in old}
    for path in glob.glob(os.path.join(BASE, "translations", "**", "*.csv"), recursive=True):
        rows = list(csv.DictReader(open(path, encoding="utf-8")))
        if not rows:
            continue
        changed = sum(remap.get(r["jp_text"], r["jp_text"]) != r["jp_text"] for r in rows)
        if not changed:
            continue
        for r in rows:
            r["jp_text"] = remap.get(r["jp_text"], r["jp_text"])
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        print("%s: %d rows re-keyed" % (os.path.relpath(path, BASE), changed))


if __name__ == "__main__":
    main()
