# Shin Megami Tensei if... — English Translation (PlayStation)

An English translation patch for the PlayStation release of *Shin Megami Tensei if...* (Japan, v1.1).
Every line of the script is translated from the original Japanese.

![Opening](docs/opening.gif)

| | |
|---|---|
| ![](docs/screenshots/01_opening.png) | ![](docs/screenshots/03_seer.png) |
| ![](docs/screenshots/04_quiz.png) | ![](docs/screenshots/05_majinnou.png) |
| ![](docs/screenshots/07_yumi.png) | ![](docs/screenshots/08_party.png) |

## What's translated

- All dialogue, menus, item, demon and spell names, battle messages, shops, help text and credits
- A variable-width English font for dialogue and menus; capitals in the large name font
- The boot disclaimer and the name-entry screen (A–Z, a–z, 0–9)
- The opening movie and the four ending movies (captions re-encoded into the video); the school song is subtitled

## How to apply

You need your own copy of the game as a single-track BIN/CUE:

| | |
|---|---|
| File | `Shin Megami Tensei If... (Japan) (v1.1).bin` |
| Size | 256,417,392 bytes |
| MD5 | `c63b16854ac2e75486025f5897ebff2e` |
| SHA-1 | `95b2b5dcdf9aaab682d3dde65d6f2699828b8f52` |

1. Download `SMT if English v1.1.xdelta` from the [releases](../../releases).
2. Apply it with [xdelta UI](https://www.romhacking.net/utilities/598/), [Delta Patcher](https://github.com/marco-calautti/DeltaPatcher), or on the command line:
   ```
   xdelta3 -d -s "Shin Megami Tensei If... (Japan) (v1.1).bin" "SMT if English v1.1.xdelta" "SMT if (English).bin"
   ```
3. Copy the original `.cue`, rename it to match the new `.bin`, and edit the `FILE` line inside it to the new file name.

Tested in DuckStation.

## Known limitations

- The title logo (真・女神転生 if...) is kept as the game's brand.
- The school song in two endings keeps its Japanese on screen, with English subtitles.
- Debug-only menus are not translated.

## Tools

`tools/` holds the Python scripts that build the patch: text extraction (`extract_script.py`), the English
font (`en_font.py`, `build_font.py`), insertion and disc rebuild (`insert_script.py`, `cdimage.py`), movie
captions (`movie_captions.py`, `str_video.py`) and checks (`check_translation.py`, `verify_build.py`).
`smt_if_ps1.tbl` is the game's character table.

They expect the original disc in `Shin Megami Tensei If... (Japan) (v1.1)/` and its files extracted to
`extracted/`. The translation files are not in this repository, because they are keyed by the original
Japanese lines; the scripts are published as a reference for how the game stores its text and how the
patch is made.

## Disclaimer

This is an unofficial fan translation. *Shin Megami Tensei if...* is © ATLUS. This repository and the patch contain no game data; you need your own copy of the game.
