#!/usr/bin/env python3
"""
Extract all Japanese text from SMT if... (PS1) into one CSV.

Script files (F0013, F0016-F0038, F0076, F0077): every 0x800-aligned block is a chain of
4-byte-aligned sub-blocks, each:
  u32 magic 0x0201 | u32 total size incl. header | u32 decoded size | LZ data  (empty: total=8)
  LZ: c < 0x80 -> copy next c+1 bytes
      c >= 0x80 -> copy (c - 0x80 + 3) bytes from (next byte + 1) bytes back in the output
Other text files (F0040, F0043, F0075, F0081, F0082, F0084) hold uncompressed u16 strings.
Text = u16 LE codes (see smt_if_ps1.tbl), 0xFFxx are control codes.

Usage: extract_script.py [OUT.csv]   (default extracted_text/script_jp.csv)
Columns: id, file, block, offset, jp_text, raw_hex
  block = file offset of the LZ sub-block (or -1 for uncompressed files), offset = byte offset in its decoded data.
"""
import csv
import re
import os
import struct
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "extracted", "D")
TBL = os.path.join(BASE, "smt_if_ps1.tbl")
RAW_TEXT_FILES = ["F0040.BIN", "F0043.BIN", "F0075.BIN", "F0081.BIN", "F0082.BIN", "F0084.BIN"]
MAX_CODE = 0x562
CONTROL_NAMES = {0xFFFE: "[SP]", 0xFF03: "\n", 0xFF01: "[WAIT]", 0xFF02: "[PAGE]"}
END = 0xFFFF  # string terminator


def lz_decode(d, p, need):
    out = bytearray()
    while len(out) < need:
        c = d[p]
        p += 1
        if c < 0x80:
            out += d[p:p + c + 1]
            p += c + 1
        else:
            n, dist = c - 0x80 + 3, d[p] + 1
            p += 1
            if dist > len(out):
                raise ValueError("back-reference before start")
            for _ in range(n):
                out.append(out[-dist])
    return bytes(out[:need]), p


def lz_encode(data):
    """Greedy encoder for the format above (window 256, match 3..130)."""
    out, lit, i, n = bytearray(), bytearray(), 0, len(data)

    def flush():
        nonlocal lit
        while lit:
            out.append(len(lit[:128]) - 1)
            out.extend(lit[:128])
            lit = lit[128:]

    while i < n:
        best, bd = 0, 0
        for dist in range(1, min(256, i) + 1):
            m = 0
            while m < 130 and i + m < n and data[i + m] == data[i + m - dist]:
                m += 1
            if m > best:
                best, bd = m, dist
        if best >= 3:
            flush()
            out += bytes([0x80 + best - 3, bd - 1])
            i += best
        else:
            lit.append(data[i])
            i += 1
    flush()
    return bytes(out)


MAGIC = b"\x01\x02\x00\x00"
RAW = b"\x01\x00\x00\x00"  # uncompressed entry


def sector_chains(d):
    """{sector offset: [(entry offset, bytes), ...]} for every 0x800-aligned chain: its LZ entries, decoded,
    and its uncompressed entries (01 00 00 00 | u32 total | data) that hold a string table. A scene is a
    script entry then a string-table entry; either one is stored uncompressed when LZ would not shrink it."""
    chains, done = {}, 0
    for b in range(0, len(d) - 12, 0x800):
        if b < done:  # inside the previous chain: an entry that happens to start on a sector boundary
            continue
        q, subs = b, []
        while d[q:q + 4] in (MAGIC, RAW):
            total, size = struct.unpack("<II", d[q + 4:q + 12])
            if d[q:q + 4] == RAW:
                if not 8 <= total <= len(d) - q:
                    break
                if string_table(d[q + 8:q + total]):
                    subs.append((q, d[q + 8:q + total]))
            elif size:
                out, p = lz_decode(d, q + 12, size)
                assert p == q + total, "sub-block at %x does not end where its header says" % q
                subs.append((q, out))
            q = done = (q + total + 3) & ~3
        if subs:
            chains[b] = subs
    return chains


# files streamed as numbered entries: 01 <02 = LZ, 00 = raw> <index> 00 | u32 total | (u32 decoded size) | data
# String tables inside code overlays (loaded at 0x8018E410; each converts its table at init with
# FUN_8002d08c): Cathedral (F0048), shops (F0049), F0061 menu, memory card (F0088), the casino's coin
# and prize counters (F0051, F0052) and the save-data check (F0053). Rows come last.
OVERLAY_TABLES = {"F0048.BIN": 0x9220, "F0049.BIN": 0x798C, "F0061.BIN": 0x2D88, "F0088.BIN": 0x42B4,
                  "F0051.BIN": 0xE00, "F0052.BIN": 0x7F8, "F0053.BIN": 0x668}
ENTRY_FILES = {"F0094.BIN"}  # name tables: party, demons, items, item help, spells, spell help, races


def entries(d):
    """(offset, decoded bytes) of each entry of an ENTRY_FILES file."""
    q, out = 0, []
    while q + 12 <= len(d) and d[q] in (0, 1):
        if d[q] == 0:  # the game's reader skips to the next sector
            q = (q | 0x7FF) + 1
            continue
        total, size = struct.unpack("<II", d[q + 4:q + 12])
        out.append((q, d[q + 8:q + total] if d[q + 1] == 0 else lz_decode(d, q + 12, size)[0]))
        q = (q + total + 3) & ~3
    return out


# string tables inside the executable (RAM addresses); each is referenced by a few lui/addiu pairs and
# must stay within its own bytes: there is no free RAM to move them to
EXE_NAME, EXE_RAM = "SLPM_871.53", 0x80010000 - 0x800  # RAM address of file byte 0
EXE_TABLES = [0x800F3EF0, 0x800F4224, 0x800F5378, 0x800F55CC, 0x800F6558, 0x800F72D8, 0x800F793C,
              0x800F7CE4, 0x800FE010, 0x800FE100, 0x800FEA68]


def exe_table(exe, addr):
    """Bytes of the exe string table at RAM `addr`, up to the end of its last string, plus the
    zero padding after it (the room it may use)."""
    return table_bytes(exe, addr - EXE_RAM)


def table_bytes(exe, p):
    """The same for a string table at byte offset p of a buffer (the exe or a code overlay)."""
    offs = string_table(exe[p:p + 0x8000])
    end = p + max(offs)
    while exe[end:end + 2] != b"\xff\xff":
        end += 2
    end += 2
    while end < len(exe) and exe[end] == 0 and end % 4:
        end += 1
    return exe[p:end]


ODD = set("゛゜★○▼◇＠£＿◆※♂♀＃＄％＆＊＋＝＜〒→←↑↓∴∵■□△▽◎●☆") | {chr(c) for c in range(ord("ａ"), ord("ｚ") + 1)}


def is_junk(text):
    """Binary data decoded as text: symbol soup, stray voicing marks, or kanji/symbol alternation."""
    body = re.sub(r"\[[A-Z0-9]+\]", "", text)
    if not body.strip() or "゛" in body or "゜" in body:
        return True
    if re.search(r"(.)(?:[^\n]\1){3,}", body) and not re.search(r"[ぁ-ん]{2}", body):
        return True
    odd = sum(c in ODD for c in body)
    return odd >= 2 and odd / len(body) >= 0.12


def lz_blocks(d):
    """Yield (entry offset, decoded bytes) for every text-bearing entry (see sector_chains)."""
    for subs in sector_chains(d).values():
        yield from subs


def load_tbl(path):
    t = {}
    for line in open(path, encoding="utf-8"):
        if "=" in line and not line.startswith("#"):
            k, c = line.rstrip("\n").split("=", 1)
            t[int(k, 16)] = c
    return t


def is_char(w):
    return w < MAX_CODE


def text_runs(buf, min_chars=2):
    """Strings: runs of characters and 0xFFxx control codes, split at the 0xFFFF terminator,
    keeping those with >= min_chars kana/kanji. Yields (byte offset, codes without terminator)."""
    n = len(buf) // 2
    w = struct.unpack("<%dH" % n, buf[:n * 2])
    i = 0
    while i < n:
        if not is_char(w[i]) or w[i] == 0:
            i += 1
            continue
        j = i
        while j < n and w[j] != END and (is_char(w[j]) and w[j] != 0 or w[j] >= 0xFF00):
            j += 1
        run = w[i:j]
        if sum(1 for x in run if 0x5C <= x < MAX_CODE) >= min_chars:
            yield i * 2, run
        i = j + 1


def all_runs(buf):
    """Script bytecode is byte-oriented, so strings may start at odd offsets: scan both parities and,
    where runs overlap, keep the one with more kana/kanji."""
    cands = [(off, run) for off, run in text_runs(buf)] + [(off + 1, run) for off, run in text_runs(buf[1:])]
    score = lambda r: sum(1 for x in r[1] if 0x5C <= x < MAX_CODE)
    kept = []
    for off, run in sorted(cands, key=score, reverse=True):
        end = off + 2 * len(run)
        if all(end <= o or off >= o + 2 * len(r) for o, r in kept):
            kept.append((off, run))
    return sorted(kept)


def string_table(data):
    """Offsets of a string-table unit (u32 offset table whose first entry is the table size,
    then FFFF-terminated strings), or None if `data` is not one."""
    if len(data) < 8:
        return None
    first = struct.unpack("<I", data[:4])[0]
    if first % 4 or not 4 <= first <= len(data):
        return None
    offs = list(struct.unpack("<%dI" % (first // 4), data[:first]))
    return offs if offs == sorted(offs) and offs[-1] <= len(data) else None


def table_strings(data, offs):
    """(offset, codes) for each distinct non-empty string of a string table."""
    for o in sorted(set(offs)):
        n = (len(data) - o) // 2
        w = struct.unpack("<%dH" % n, data[o:o + n * 2])
        run = w[:w.index(END)] if END in w else w
        if run:
            yield o, run


def raw_sections(d):
    """(start, size) of each section of an uncompressed text file:
    u32 1 | u32 size incl. this header | string table. Junk between sections is skipped."""
    q, out = 0, []
    while q + 12 <= len(d):
        size = struct.unpack("<I", d[q + 4:q + 8])[0]
        if d[q:q + 4] == b"\1\0\0\0" and 12 <= size <= len(d) - q and string_table(d[q + 8:q + size]):
            out.append((q, size))
            q = (q + size + 3) & ~3
        else:
            q += 4
    return out


def decode(run, t):
    return "".join(CONTROL_NAMES.get(c, "[%04X]" % c) if c >= 0xFF00 else t.get(c, "[%04X]" % c) for c in run)


def _selftest():
    # literal "ab" (ctrl 0x01), then copy 3 bytes from 2 back (ctrl 0x80, dist byte 0x01) -> "ababa"
    out, p = lz_decode(bytes([0x01, 0x61, 0x62, 0x80, 0x01]), 0, 5)
    assert out == b"ababa" and p == 5, out
    sample = b"\x05\x04\x4d\x04" * 40 + bytes(range(200))
    assert lz_decode(lz_encode(sample), 0, len(sample))[0] == sample


def extract(names, read, exe, t, exe_table_at=None, overlay_table=None):
    """Every string as [id, file, block, offset, text, raw_hex]; read(name) gives a data file's bytes,
    exe_table_at(addr) the bytes of the exe table first found at addr (a patched exe may move them),
    overlay_table(f, q) the bytes of the string table first found at offset q of overlay f."""
    rows = []
    for f in names:
        d = read(f)
        if f in RAW_TEXT_FILES:  # block -1; offsets are file offsets
            units = [(-1, q + 8, d[q + 8:q + size]) for q, size in raw_sections(d)]
        elif f in ENTRY_FILES:  # block = entry offset; offsets are into the decoded entry
            units = [(q, 0, buf) for q, buf in entries(d)]
        else:
            units = [(b, 0, buf) for b, buf in lz_blocks(d)]
        for block, base, buf in units:
            offs = string_table(buf)
            for off, run in (table_strings(buf, offs) if offs else all_runs(buf)):
                rows.append([len(rows), f, block, base + off, decode(run, t), " ".join("%04x" % c for c in run)])
    for addr in EXE_TABLES:
        buf = exe_table_at(addr) if exe_table_at else exe_table(exe, addr)
        for off, run in table_strings(buf, string_table(buf)):
            rows.append([len(rows), EXE_NAME, addr, off, decode(run, t), " ".join("%04x" % c for c in run)])
    for f, q in OVERLAY_TABLES.items():  # block = the table's file offset
        buf = overlay_table(f, q) if overlay_table else table_bytes(read(f), q)
        for off, run in table_strings(buf, string_table(buf)):
            rows.append([len(rows), f, q, off, decode(run, t), " ".join("%04x" % c for c in run)])
    return rows


def main():
    _selftest()
    out_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(BASE, "extracted_text", "script_jp.csv")
    exe = open(os.path.join(BASE, "extracted", EXE_NAME), "rb").read()
    rows = extract(sorted(os.listdir(DATA)), lambda f: open(os.path.join(DATA, f), "rb").read(), exe, load_tbl(TBL))
    with open(out_path, "w", newline="", encoding="utf-8") as fh:
        wr = csv.writer(fh)
        wr.writerow(["id", "file", "block", "offset", "jp_text", "raw_hex"])
        wr.writerows(rows)
    print(len(rows), "strings ->", out_path)


if __name__ == "__main__":
    main()
