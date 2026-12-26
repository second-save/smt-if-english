#!/usr/bin/env python3
"""
The party list, shops and a few name screens draw names with a large, capitals-only font. FUN_8004ae8c
turns each code into one Shift-JIS character for it, through a table that covers only codes below 0x109:
everything else, so every multi-letter glyph and the narrow space, comma and hyphen, came out as "・".

patch() replaces FUN_8004ae8c with a version that expands codes 0x109..0x564 through a table of up to
4 plain codes each (kept in the font's spare glyphs, see insert_script.py), stops after 31 characters
(the largest caller buffer is 64 bytes), and maps lowercase to capitals, which the font lacks.
"""
import struct

from build_font import EN_CODES

CONVERTER, CONVERTER_SIZE = 0x8004AE8C, 0xEC  # up to FUN_8004af78
SJIS_TABLE = 0x800F3764  # code -> 2 Shift-JIS bytes, codes 0..0x108; code 4 is "・"
FIRST, END = 0x109, 0x565
MAX_CHARS = 31
SPACE, DOT = 0xFE, 4  # in the expansion table: a large-font space, and "・" for codes with no letters
STANDARD = {EN_CODES[" "]: SPACE, EN_CODES[","]: 0x001, EN_CODES["-"]: 0x015}  # → space, 、 and −


def expansion_table(mte):
    """4 bytes per code FIRST..END-1: the plain codes it stands for, 0-padded. mte = {code: letters}."""
    out = bytearray()
    for code in range(FIRST, END):
        if code in mte:
            parts = [STANDARD.get(EN_CODES[ch], EN_CODES[ch]) for ch in mte[code]]
        else:
            parts = [STANDARD.get(code, DOT)]
        assert 0 < len(parts) <= 4 and all(0 < p < FIRST or p == SPACE for p in parts), (hex(code), parts)
        out += bytes(parts + [0] * (4 - len(parts)))
    return bytes(out)


R = dict(zero=0, v0=2, a0=4, a1=5, t0=8, t1=9, t2=10, t3=11, t4=12, t6=14, t7=15, t8=24, ra=31)


def assemble(prog, base):
    labels, pc = {}, base
    for ins in prog:
        if ins[0] == "label":
            labels[ins[1]] = pc
        else:
            pc += 4
    out, pc = [], base
    for ins in prog:
        if ins[0] == "label":
            continue
        op, a = ins[0], ins[1:]
        i = lambda o, rs, rt, imm: (o << 26) | (R[rs] << 21) | (R[rt] << 16) | (imm & 0xFFFF)
        br = lambda o, rs, rt, lab: i(o, rs, rt, (labels[lab] - pc - 4) >> 2)
        w = {"addiu": lambda: i(9, a[1], a[0], a[2]), "ori": lambda: i(0xD, a[1], a[0], a[2]),
             "sltiu": lambda: i(0xB, a[1], a[0], a[2]), "lui": lambda: i(0xF, "zero", a[0], a[1]),
             "lhu": lambda: i(0x25, a[2], a[0], a[1]), "lbu": lambda: i(0x24, a[2], a[0], a[1]),
             "sb": lambda: i(0x28, a[2], a[0], a[1]),
             "beq": lambda: br(4, a[0], a[1], a[2]), "bne": lambda: br(5, a[0], a[1], a[2]),
             "b": lambda: br(4, "zero", "zero", a[0]),
             "addu": lambda: (R[a[1]] << 21) | (R[a[2]] << 16) | (R[a[0]] << 11) | 0x21,
             "sll": lambda: (R[a[1]] << 16) | (R[a[0]] << 11) | (a[2] << 6),
             "srl": lambda: (R[a[1]] << 16) | (R[a[0]] << 11) | (a[2] << 6) | 2,
             "jr": lambda: (R[a[0]] << 21) | 8, "nop": lambda: 0}[op]()
        out.append(w)
        pc += 4
    return struct.pack("<%dI" % len(out), *out)


def converter(exp_at):
    hi, lo = (exp_at + 0x8000) >> 16, exp_at & 0xFFFF
    L = lambda n: ("label", n)
    prog = [
        ("addu", "v0", "zero", "zero"),
        ("lui", "t2", SJIS_TABLE >> 16), ("ori", "t2", "t2", SJIS_TABLE & 0xFFFF),
        ("lui", "t8", hi), ("addiu", "t8", "t8", lo),
        L("loop"),
        ("lhu", "t0", 0, "a0"), ("addiu", "a0", "a0", 2),
        ("ori", "t1", "zero", 0xFFFF), ("beq", "t0", "t1", "done"),
        ("addu", "t4", "zero", "zero"),                      # no more letters after this one
        ("sltiu", "t1", "t0", FIRST), ("bne", "t1", "zero", "emit"),
        ("addu", "t6", "t0", "zero"),                        # a plain code: itself
        ("srl", "t1", "t0", 8), ("sltiu", "t1", "t1", 0xFF), ("beq", "t1", "zero", "ffcode"),
        ("sltiu", "t1", "t0", END), ("beq", "t1", "zero", "emit"),
        ("ori", "t6", "zero", DOT),                          # beyond the table: "・"
        ("addiu", "t3", "t0", -FIRST), ("sll", "t3", "t3", 2),
        ("addu", "t3", "t3", "t8"), ("lbu", "t6", 0, "t3"), ("addiu", "t3", "t3", 1),
        ("b", "emit"), ("ori", "t4", "zero", 3),
        L("ffcode"),                                         # control codes: only FFFE shows (a space)
        ("ori", "t1", "zero", 0xFFFE), ("bne", "t0", "t1", "loop"), ("nop",),
        ("ori", "t6", "zero", SPACE),
        L("emit"),
        ("ori", "t1", "zero", SPACE), ("bne", "t6", "t1", "fromtable"), ("sll", "t7", "t6", 1),
        ("ori", "t1", "zero", 0x7E), ("sb", "t1", 0, "a1"), ("b", "put2"), ("sb", "t1", 1, "a1"),
        L("fromtable"),
        ("addu", "t7", "t7", "t2"), ("lbu", "t1", 0, "t7"), ("lbu", "t7", 1, "t7"),
        ("sb", "t1", 0, "a1"), ("sb", "t7", 1, "a1"),
        L("put2"),
        ("addiu", "a1", "a1", 2), ("addiu", "v0", "v0", 1),
        ("sltiu", "t1", "v0", MAX_CHARS), ("beq", "t1", "zero", "done"),
        ("nop",),
        ("beq", "t4", "zero", "loop"), ("addiu", "t4", "t4", -1),
        ("lbu", "t6", 0, "t3"), ("addiu", "t3", "t3", 1),
        ("bne", "t6", "zero", "emit"), ("nop",),
        ("b", "loop"), ("nop",),
        L("done"),
        ("jr", "ra"), ("sb", "zero", 0, "a1"),
    ]
    code = assemble(prog, CONVERTER)
    assert len(code) <= CONVERTER_SIZE, "converter is %d bytes, room for %d" % (len(code), CONVERTER_SIZE)
    return code + bytes(CONVERTER_SIZE - len(code))


def patch(d, new, exp_at, base=0x80010000 - 0x800):
    """d: original executable, new: its bytearray copy to patch."""
    at = CONVERTER - base
    assert d[at:at + 4] == bytes.fromhex("d8ffbd27"), "unexpected code at %x" % CONVERTER  # addiu sp, sp, -0x28
    new[at:at + CONVERTER_SIZE] = converter(exp_at)
    t = SJIS_TABLE - base
    lower, upper = t + 2 * EN_CODES["a"], t + 2 * EN_CODES["A"]
    assert d[lower:lower + 2] == "ａ".encode("shift_jis") and d[upper:upper + 2] == "Ａ".encode("shift_jis")
    new[lower:lower + 52] = d[upper:upper + 52]
