"""
Multi-letter glyphs: frequent 2-4 character sequences of the English script get one code each,
drawn as a single glyph (build_font.compose) in a font slot the remaining Japanese no longer needs.
On screen nothing changes; in the files each sequence takes one code instead of several.
"""
from collections import Counter

from build_font import EN_CODES, MAX_WIDTH, compose

MAX_LEN = 4


def fits(s):
    return all(c in EN_CODES for c in s) and compose(s)[0] <= MAX_WIDTH


def pieces(s):
    """Greedy split of plain text into the longest pieces one glyph can hold."""
    out, i = [], 0
    while i < len(s):
        n = max(k for k in range(1, MAX_LEN + 1) if i + k <= len(s) and (k == 1 or fits(s[i:i + k])))
        out.append(s[i:i + n])
        i += n
    return out


def encode_run(s, table):
    """Fewest-codes split of plain text `s`; table = {sequence: code}. Returns the list of pieces."""
    best = [(0, None)] + [(10 ** 9, None)] * len(s)
    for i in range(1, len(s) + 1):
        for n in range(1, min(MAX_LEN, i) + 1):
            piece = s[i - n:i]
            if (n == 1 or piece in table) and best[i - n][0] + 1 < best[i][0]:
                best[i] = (best[i - n][0] + 1, n)
    out, i = [], len(s)
    while i:
        n = best[i][1]
        out.append(s[i - n:i])
        i -= n
    return out[::-1]


def choose(runs, slots):
    """runs: plain-text pieces of the script (with repeat counts as list entries).
    Returns {sequence: code} using at most len(slots) codes from `slots`."""
    counts = Counter()
    for r in runs:
        for n in range(2, MAX_LEN + 1):
            for i in range(len(r) - n + 1):
                counts[r[i:i + n]] += 1
    cands = sorted((s for s, c in counts.items() if c >= 2 and fits(s)),
                   key=lambda s: counts[s] * (len(s) - 1), reverse=True)
    picked = cands[:len(slots)]
    for _ in range(2):  # overlapping candidates steal each other's uses: keep what the encoder uses
        table = dict.fromkeys(picked)
        used = Counter(p for r in runs for p in encode_run(r, table) if len(p) > 1)
        kept = [s for s in picked if used[s] >= 2]
        rest = [s for s in cands if s not in table]
        picked = kept + rest[:len(slots) - len(kept)]
    table = dict.fromkeys(picked)
    used = Counter(p for r in runs for p in encode_run(r, table) if len(p) > 1)
    picked = sorted((s for s in picked if used[s] >= 2), key=lambda s: -used[s])
    return dict(zip(picked, slots))


if __name__ == "__main__":
    t = choose(["the theme then", "the other"] * 3, [0x109, 0x10A, 0x10B])
    assert t and all(fits(s) for s in t), t
    split = encode_run("the theme", t)
    assert "".join(split) == "the theme" and len(split) < 9, split
    assert "".join(pieces("Greed Town")) == "Greed Town" and all(len(p) == 1 or fits(p) for p in pieces("Greed Town"))
    print("mte OK", t, split)
