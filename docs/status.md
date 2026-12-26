# Status

Released: v1.1 (2026-12-26). Next: **v1.2, built locally, not published** (`build/SMT if (full).bin`).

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
