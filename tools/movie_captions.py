#!/usr/bin/env python3
"""
English captions for the movies whose Japanese text is part of the picture (see str_video.py).

F0099 (opening) and the endings F0101-F0104: lines scroll up at 0.5 px per frame through a window (rows 164..213) over a still shot.
Line k's top in frame n is c_k - n / 2 (c_k measured from the Japanese). For each frame with text: rows of
the window are taken from a frame without text where the shot has not moved yet; where it has (the camera
moves near the end), the Japanese strokes inside each line's box are masked and filled from around them. Then the English
lines are drawn in the same places, and the frame is encoded again at its original quantizer scale.

Needs ffmpeg (to decode the original frames).

Usage: movie_captions.py MOVIE OUT_DIR [FRAME...]   preview frames as PNG
"""
import os
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from str_video import encode_frame, frame_bytes, frames_of, from_raw, put_frame, to_raw  # noqa: E402

TTF = "/System/Library/Fonts/Supplemental/Arial.ttf"

CAPTIONS = {
    "F0099.BIN": dict(
        window=(164, 214), speed=0.5, plate=60, frames=(56, 588),  # STR frame numbers: the first line enters at 62; gone by 588
        # (c, x of the English, right edge of the Japanese line, English)
        lines=[(244.0, 20, 183, "...Peaceful, ordinary days..."),
               (260.5, 20, 184, "...Dull days, one after another..."),
               (277.0, 20, 300, "...and the season of youth flows by..."),
               (306.5, 16, 109, "But what if..."),
               (323.5, 16, 206, "all of that were shattered?"),
               (353.0, 16, 109, "What if..."),
               (369.5, 16, 170, "your school were hurled"),
               (385.5, 56, 207, "into another world?"),
               (416.0, 16, 141, "...This is..."),
               (431.5, 16, 221, "the tale of some young people who"),
               (448.0, 16, 304, "suddenly strayed into the Makai...")]),
}


# The endings: the same kind of scroll, over a still sepia shot (plate: the median of that segment, which the
# moving text never covers for long). F0103 and F0104 open with the school song, written in columns that
# appear one character at a time over drifting clouds; those are kept and subtitled at the bottom instead.
SONG = ["Karukozaka High School Song",
        "I. Gazing far off at sacred Mount Fuji,",
        "by the clear waters of the Kanda River,",
        "young people of steadfast will",
        "gather in the school they raised!",
        "Ah, Karuko High, Karuko High,",
        "Karukozaka High School!"]


def song(starts, end=746):
    """Subtitles for the school song: one entry from each start (when its column begins to appear)."""
    return [(a, b, text) for a, b, text in zip(starts, starts[1:] + [end], SONG)]


CAPTIONS.update({
    "F0101.BIN": dict(
        window=(97, 148), speed=0.5, still=(171, 1541), frames=(171, 1541),
        lines=[(241.5, 19, 214, "The Demon Emperor, Ideo Hazama,"),
               (259.5, 19, 111, "has fallen..."),
               (290.5, 19, 245, "He who was once Akira Miyamoto"),
               (307.0, 19, 247, "chose to remain in the Makai."),
               (339.5, 19, 91, "In the end..."),
               (356.0, 19, 214, "the school, along with many people,"),
               (373.5, 19, 220, "remained lost without a trace."),
               (404.5, 20, 226, "Officially, it was declared"),
               (422.5, 19, 129, "an accident caused by a gas explosion."),
               (440.8, 19, 176, "The baffling circumstances"),
               (458.5, 22, 255, "stirred people up for a while,"),
               (476.0, 19, 229, "but were soon forgotten..."),
               (506.5, 19, 241, "Did those left behind in the Makai"),
               (524.5, 19, 138, "become, like Akira,"),
               (541.5, 19, 276, "true dwellers of the Makai?"),
               (572.5, 19, 301, "Or did they fall beneath an alien sky,"),
               (590.0, 19, 285, "their bodies left to rot in vain...?"),
               (621.5, 19, 297, "And was the Demon Emperor Hazama"),
               (641.0, 18, 200, "truly defeated...?"),
               (672.5, 20, 109, "What if..."),
               (689.5, 19, 246, "separate worlds touched each other,"),
               (707.5, 19, 248, "the Demon Emperor appeared in this world,"),
               (725.0, 19, 285, "and everyday life fell apart, its peace lost?"),
               (756.0, 19, 165, "For those who carried"),
               (773.5, 19, 206, "such a dark foreboding in their hearts,"),
               (791.0, 19, 191, "a world like the one before"),
               (809.0, 19, 183, "was now beyond all hope."),
               (840.5, 20, 111, "What if...")]),
    "F0102.BIN": dict(
        window=(97, 148), speed=0.5, still=(171, 1246), frames=(171, 1246),
        lines=[(241.0, 18, 90, "In the end..."),
               (257.0, 18, 231, "the school, along with many people,"),
               (274.0, 18, 218, "remained lost without a trace."),
               (304.5, 18, 243, "Officially, it was declared"),
               (322.0, 18, 127, "an accident caused by a gas explosion."),
               (339.0, 18, 214, "The baffling circumstances"),
               (356.5, 21, 253, "stirred people up for a while,"),
               (373.5, 18, 228, "but were soon forgotten..."),
               (404.0, 18, 298, "A few of the students did come back..."),
               (434.5, 18, 296, "One of them told the truth,"),
               (452.0, 18, 245, "but only a handful of tabloids"),
               (469.0, 18, 225, "ever ran it, as a curiosity."),
               (499.5, 18, 295, "But was the Demon Emperor Hazama"),
               (516.5, 17, 199, "truly defeated...?"),
               (547.5, 18, 107, "What if..."),
               (564.5, 18, 244, "separate worlds touched each other,"),
               (581.5, 18, 246, "the Demon Emperor appeared in this world,"),
               (599.0, 18, 302, "and everyday life fell apart, its peace lost..."),
               (629.5, 18, 163, "Carrying that dark foreboding"),
               (646.5, 18, 170, "in their hearts, the two of them"),
               (664.0, 18, 296, "let the days of their youth flow on."),
               (694.5, 19, 107, "What if...")]),
    "F0103.BIN": dict(
        window=(95, 150), speed=0.5, still=(761, 1746), frames=(761, 1746),
        subs=song([30, 136, 280, 412, 469, 532, 619]),
        lines=[(528.5, 16, 211, "The Demon Emperor, Ideo Hazama,"),
               (546.5, 16, 108, "has fallen..."),
               (577.5, 16, 185, "The school returned to normal."),
               (608.5, 17, 121, "Thanks to the two of them,"),
               (625.5, 16, 291, "Hazama's twisted ambitions were thwarted"),
               (643.5, 16, 278, "and peaceful everyday life was restored."),
               (674.5, 16, 265, "No one knows what the two of them did..."),
               (705.5, 16, 303, "Besides Hazama, a number of students"),
               (723.0, 16, 215, "never came back..."),
               (754.0, 16, 224, "They were listed as missing,"),
               (771.5, 16, 170, "and the strange disappearances"),
               (789.0, 19, 290, "stirred people up for a while,"),
               (806.5, 16, 226, "but were soon forgotten..."),
               (837.8, 17, 101, "And then..."),
               (854.5, 16, 295, "the days grew duller than ever before,"),
               (872.5, 16, 223, "and everyone gave themselves over"),
               (890.0, 16, 141, "to the flow of their youth."),
               (907.5, 17, 222, "In this world of their own,"),
               (925.0, 16, 181, "lost, troubled, and still"),
               (942.0, 16, 192, "they move forward...")]),
    "F0104.BIN": dict(
        window=(97, 147), speed=0.5, still=(761, 2121), frames=(761, 2121),
        subs=song([30, 136, 283, 424, 490, 565, 619]),
        lines=[(534.5, 30, 290, "Ideo Hazama and Reiko Akanezawa"),
               (553.0, 30, 119, "vanished..."),
               (584.2, 30, 198, "The school returned to normal."),
               (617.5, 30, 268, "Of the students who never came back,"),
               (635.5, 30, 238, "several were listed as missing."),
               (653.0, 30, 193, "They stirred people up for a while,"),
               (670.5, 30, 240, "but were soon forgotten..."),
               (704.0, 30, 273, "Peaceful everyday life was restored."),
               (735.5, 29, 98, "But..."),
               (752.5, 30, 271, "once Ideo Hazama and Reiko Akanezawa"),
               (771.0, 29, 217, "had both vanished,"),
               (788.0, 29, 233, "for those who were left behind,"),
               (806.0, 29, 253, "the everyday life they once knew"),
               (823.5, 30, 269, "would never return..."),  # measured by hand: too close to its neighbours
               (854.5, 29, 204, "As enemies, and as allies,"),
               (871.0, 29, 250, "they had fought countless demons."),
               (889.0, 29, 248, "Those demons truly exist."),
               (920.5, 29, 189, "Those who have come to know"),
               (938.0, 29, 154, "a world apart from our own"),
               (956.0, 29, 213, "and the beings who dwell there..."),
               (973.5, 29, 236, "can they, from now on,"),
               (991.5, 29, 160, "stay wholly apart"),
               (1009.0, 29, 172, "from those demons?"),
               (1040.5, 29, 271, "When separate worlds touch,"),
               (1058.0, 29, 277, "everyday life breaks and peace is lost."),
               (1076.0, 29, 246, "That day will come, sooner or later."),
               (1107.0, 29, 118, 'Not "What if..."'),
               (1123.5, 30, 249, '...but "Surely..."')]),
})


def decode_frames(raw):
    """All frames of a movie (raw 2352-byte sectors) as RGB arrays, via ffmpeg, in frame order."""
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "m.str")
        open(src, "wb").write(raw)
        subprocess.run(["ffmpeg", "-v", "error", "-f", "psxstr", "-i", src, os.path.join(tmp, "%05d.png")], check=True)
        names = sorted(f for f in os.listdir(tmp) if f.endswith(".png"))
        return [np.asarray(Image.open(os.path.join(tmp, f)).convert("RGB")) for f in names]


def fill(img, mask):
    """Fill the masked pixels of img (h x w x 3 float) by interpolating along each row from unmasked pixels."""
    img = img.copy()
    xs = np.arange(mask.shape[1])
    for y in np.where(mask.any(1))[0]:
        known = ~mask[y]
        for ch in range(img.shape[2]):
            img[y, mask[y], ch] = np.interp(xs[mask[y]], xs[known], img[y, known, ch])
    return img


def text_layer(spec, n, size, alphas):
    """(ink, outline) alpha maps of the English lines in frame n; alphas[k] is line k's opacity."""
    h, w = size
    font = ImageFont.truetype(TTF, 13)
    ink, rim = np.zeros((h, w), np.float32), np.zeros((h, w), np.float32)
    for (c, x, _, text), alpha in zip(spec["lines"], alphas):
        if alpha <= 0:
            continue
        # sub-pixel position, as the Japanese scrolls: blend the line drawn at the two nearest rows (rounding
        # to whole rows moved the text in uneven 1 px jumps)
        y = c - spec["speed"] * n - 1
        y0 = int(np.floor(y))
        im = Image.new("L", (w, h), 0)
        ImageDraw.Draw(im).text((x, y0), text, font=font, fill=255)
        a = np.asarray(im, dtype=np.float32) / 255
        a = ((1 - (y - y0)) * a + (y - y0) * np.vstack([np.zeros((1, w), np.float32), a[:-1]])) * alpha
        ink = np.maximum(ink, a)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                rim = np.maximum(rim, np.roll(a, (dy, dx), (0, 1)))
    return ink, rim


def line_box(spec, k, n):
    """Rows and columns of Japanese line k in frame n (rows may run off the frame)."""
    c, x, x_end, _ = spec["lines"][k]
    top = int(round(c - spec["speed"] * n))
    return top - 2, top + 16, max(x - 3, 0), x_end + 4


def make_plate(spec, frames):
    """The shot without text: a given frame, or the median of a still segment."""
    if "plate" in spec:
        return frames[spec["plate"] - 1].astype(np.float32)
    a, b = spec["still"]
    return np.median(np.stack([frames[n - 1] for n in range(a, b, 6)]), 0).astype(np.float32)


def reference_masks(spec, frames, plate):
    """For each Japanese line, (stroke mask, contrast) taken from a still frame where it is fully visible."""
    out = []
    for k, (c, *_rest) in enumerate(spec["lines"]):
        n = int(round((c - spec["window"][1] + 24) / spec["speed"]))  # line top 24 px above the window's bottom
        a, b, x0, x1 = line_box(spec, k, n)
        layer = (frames[n - 1].astype(np.float32) - plate)[a:b, x0:x1].mean(2)
        mask = np.abs(layer) > 40
        out.append((mask, float(np.abs(layer[mask]).mean())))
    return out


def draw_subs(spec, n, f):
    """Bottom subtitles active in frame n (each fades in and out over 6 frames), drawn into f."""
    font = ImageFont.truetype(TTF, 13)
    for a, b, text in spec.get("subs", []):
        alpha = min(1.0, (n - a) / 6, (b - n) / 6)
        if alpha <= 0:
            continue
        im = Image.new("L", (f.shape[1], f.shape[0]), 0)
        d = ImageDraw.Draw(im)
        w = d.textlength(text, font=font)  # one line, below the song's lowest column (row 218)
        d.text(((f.shape[1] - w) / 2, f.shape[0] - 19), text, font=font, fill=255)
        ink = np.asarray(im, dtype=np.float32) / 255 * alpha
        rim = np.zeros_like(ink)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                rim = np.maximum(rim, np.roll(ink, (dy, dx), (0, 1)))
        f[:] = f * (1 - rim[..., None] * 0.75)
        f[:] = f * (1 - ink[..., None]) + 225 * ink[..., None]


def caption_frame(spec, frames, n, refs, plate):
    """Frame n (STR frame number, from 1) with the Japanese removed and the English drawn."""
    f = frames[n - 1].astype(np.float32)
    if not spec["frames"][0] <= n < spec["frames"][1]:  # only subtitles here
        draw_subs(spec, n, f)
        return np.clip(f + 0.5, 0, 255).astype(np.uint8)
    y0, y1 = spec["window"]
    below = slice(y1 + 2, y1 + 22)  # rows that never hold text: does the shot still match the plate?
    if np.median(np.abs(f[below] - plate[below]).mean(2)) < 2:
        f[y0 - 2:y1 + 2] = plate[y0 - 2:y1 + 2]
        alphas = []
        for k in range(len(spec["lines"])):
            a, b, _, _ = line_box(spec, k, n)
            alphas.append(1.0 if b > y0 and a < y1 else 0.0)  # text_layer's drawing is clipped below
    else:  # the camera moves while the text fades: find each line by its own stroke shape, inpaint those
        # strokes, and give the English line the same opacity
        g = f.mean(2)
        mask = np.zeros(g.shape, bool)
        alphas = []
        for k, (ref, contrast) in enumerate(refs):
            a, b, x0, x1 = line_box(spec, k, n)
            if a < 1 or b > y1 + 2 or b <= y0:  # lines that left the window's top stay gone
                alphas.append(0.0)
                continue
            box = g[a:b, x0:x1]
            vis = abs(float(box[ref].mean() - np.median(box[~ref]))) / contrast
            alphas.append(min(1.0, vis) if vis > 0.2 else 0.0)
            if vis > 0.2:
                mask[a:b, x0:x1] |= ref
        grown = mask.copy()
        for ddy in (-1, 0, 1):
            for ddx in (-1, 0, 1):
                grown |= np.roll(mask, (ddy, ddx), (0, 1))
        f = fill(f, grown)
    ink, rim = text_layer(spec, n, f.shape[:2], alphas)
    clip = np.zeros(ink.shape, np.float32)
    clip[y0:y1] = 1  # the original window's bottom edge; for moving frames the box tests above decide
    if alphas and np.median(np.abs(f[below] - plate[below]).mean(2)) >= 2:
        clip[:y1] = 1
    ink, rim = ink * clip, rim * clip
    f = f * (1 - rim[..., None] * 0.75)  # dark rim
    f = f * (1 - ink[..., None]) + 225 * ink[..., None]
    draw_subs(spec, n, f)
    return np.clip(f + 0.5, 0, 255).astype(np.uint8)


def caption_movie(name, raw):
    """{frame number: new frame bytes} for every frame of movie `name` with captions."""
    spec = CAPTIONS[name]
    frames = decode_frames(raw)
    plate = make_plate(spec, frames)
    refs = reference_masks(spec, frames, plate)
    sectors = frames_of(raw)
    todo = set(range(*spec["frames"])) | {n for a, b, _ in spec.get("subs", []) for n in range(a, b)}
    out = {}
    for n in sorted(todo):  # STR frame numbers (from 1); frames[] is from 0
        old = frame_bytes(raw, sectors[n])
        q = int.from_bytes(old[4:6], "little")
        img = caption_frame(spec, frames, n, refs, plate)
        data = encode_frame(img, q)
        while len(data) > len(sectors[n]) * 2016:
            q += 1
            data = encode_frame(img, q)
        out[n] = data
    return out


def build_movie(name):
    """(original file, file with English captions), from the extracted file; cached in build/ because the
    encode takes minutes."""
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    src = os.path.join(base, "extracted", "D", name)
    cache = os.path.join(base, "build", name + ".captioned")
    old = open(src, "rb").read()
    here = os.path.dirname(os.path.abspath(__file__))
    newest = max(os.path.getmtime(os.path.join(here, f)) for f in ("movie_captions.py", "str_video.py"))
    if os.path.exists(cache) and os.path.getmtime(cache) > newest:
        return old, open(cache, "rb").read()
    raw = to_raw(old)
    sectors = frames_of(raw)
    for n, data in caption_movie(name, raw).items():
        put_frame(raw, sectors[n], data)
    new = from_raw(raw)
    assert len(new) == len(old)
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    open(cache, "wb").write(new)
    return old, new


if __name__ == "__main__":
    raw = open(sys.argv[1], "rb").read()
    name = os.path.basename(sys.argv[1]).split(".")[0] + ".BIN"
    frames = decode_frames(raw)
    plate = make_plate(CAPTIONS[name], frames)
    refs = reference_masks(CAPTIONS[name], frames, plate)
    for n in map(int, sys.argv[3:]):
        Image.fromarray(caption_frame(CAPTIONS[name], frames, n, refs, plate)).save(os.path.join(sys.argv[2], "cap_%04d.png" % n))
