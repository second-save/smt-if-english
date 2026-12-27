# Status

Released: v1.4 (2026-12-27), v1.3 (2026-12-27), v1.2 (2026-12-26).

## Build setup (once per checkout)

- Link the original disc folder as `Shin Megami Tensei If... (Japan) (v1.1)/` (here a symlink to `~/develop/smt-if/`).
- Extract its files into `extracted/` (`SLPM_871.53`, `FILEPOS.DAT`, `D/`): `cdimage.iso_files` gives every file's LBA
  and size; read 2048 bytes of user data per sector.
- Then the README's three commands. A full build takes ~25 min (movies re-encode when `movie_captions.py` or
  `str_video.py` is newer than `build/*.captioned`).
- `tools/scan_missed.py [MIN_KANA]`: Japanese strings no extracted row covers (exit 1 if any). Clean at 3 and 2
  outside the debug overlay F0092 and junk; F0048/exe hits are glyph lists and the name-entry grid.
- `tools/ds_run.py OUT --cue CUE --frames N --every K`: headless DuckStation shots (memory cards non-persistent).

## v1.2 changes (since v1.1)

- Opening/ending scroll captions move at sub-pixel steps like the Japanese (were whole-pixel steps with
  round-half-even, so lines jumped 2 px then paused) — issue #1.
- Patch: `build/release/SMT if English v1.2.xdelta` (re-apply checked). Smoke: cold boot through the opening in headless DuckStation, no green frames.
- Two silent lines translated (Akiko / Ideo "……", rows 2206, 2208).

## v1.3 fixes from the v1.1 player reports (2026-12-27)

- Text vanishing / empty boxes / Dr. Demonish softlock: a dialogue window takes one sprite slot per glyph
  drawn and frees a page's slots only after the next page is drawn. Two pages past ~150 glyphs drop the
  text drawn so far, and a few such pages later the game hangs on a garbage screen. Measured with test
  pages put into Nova's first line (`ds_run.py`, route below). The old "147 *distinct* glyphs" limit was a
  misreading, so dialogue now uses the full multi-letter table (script down from 148% to 106% of the Japanese
  codes). `runtime_limits` checks pages: two in a row ≤ 147, first/last ≤ 73, names counted as 8.
- A mid-page `[WAIT]` already starts a new line (a `[WAIT]\n` leaves a blank line).
- Level-up screen: "ＰＯＩＮＴＳ" / "ＣＯＮＦＩＲＭ？" in capitals (that large font has no lowercase).
- Partner names: copied into the save as codes, and the multi-letter codes changed between builds. They
  are now pinned to v1.1's codes (`SAVED_NAMES`), so v1.1 saves are fine. v1.0 saves keep a garbled
  partner name (v1.0 used other codes).
- New-game route to Nova / name entry: first 20 lines of `work/route_newgame.txt`, then
  `200 - / 4 circle / 100 - / 4 down / 30 - / 4 circle / 600 -` and `4 circle / 150 -` ×10 (≈ frame 5100).

Still open (no save to reach them; need the reporter's memory card or a debug warp):
- Fusion crash when fusing an Element (e.g. Aquans): not reproduced. The race-name slots were fixed in v1.1, and
  F0048's result strings fit their 9-glyph rows. It may have been the dialogue overflow above.

v1.4: the UI sprite sheet F0042 (RLE image at 0x800, VRAM 640,256; found with a
PCSX-Redux VRAM dump from the Nova scene, since it is resident from boot) had three Japanese labels:
所持数 → "Owned" (shop), ガーディアン → "Guardian", ガーディアンPTS → "Guardian Pts" (`build_images.build_ui_sheet`).
The macca sign is a font glyph (F0012) and stays. The screens themselves are not checked in game (no save).

## Issues

- #3, #4 (mixed Japanese/English NPC lines): fixed in v1.1 (253 uncompressed string-table lines were never
  extracted, so their kanji codes were reused for English letter pairs). Re-checked for v1.2: `scan_missed.py`
  finds no other uncovered text; `verify_build.py` 0 mismatches. The remaining Japanese rows in the script are
  bytecode read as text (junk), debug-only files, and the two lines above.
- #1 dim text: fixed in v1.1 (English ink now grey 181, the Japanese glyphs' brightest level). Scroll: see v1.2.
- #2 green block on the opening (first boot, DuckStation): not reproduced in headless DuckStation (software and
  Metal renderers, read/seek speedup 0/2, interpreter, real BIOS boot, preload to RAM; v1.0 and v1.1). No CD
  reads happen during the movie. v1.0/v1.1 add ~1.5 s of black before the opening (three seeks to files moved to
  the end of the disc). Needs the reporter's DuckStation version/settings or a screenshot.
- Not confirmed from v1.1 notes: shop quantity counter, "cannot save to slot 1".
