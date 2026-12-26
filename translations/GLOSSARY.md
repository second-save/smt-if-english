# SMT if... English translation: glossary and style guide

Translate directly from the Japanese. Do not copy any existing fan translation.

## Format rules (checked by `tools/check_translation.py`)

- Fill in `en_text`. Leave it empty for rows that are not real text: binary data misread as text, such as
  symbol soup like `ｘ、゛、゛．／`, alternating kanji and symbols, or long runs of one kana.
- Keep every control tag, in the same order and the same number of times:
  - `[WAIT]` waits for a button press.
  - `[PAGE]` starts a new box page.
  - `[FFxx]` codes are placeholders or effects. Copy them exactly.
- Line breaks are real newlines inside the CSV field.
- Each page, meaning the text between `[PAGE]`/`[WAIT]` tags, has **at most 3 lines**.
- Each line must fit in the box: about **211 px**, which is roughly 34–38 characters of mixed text.
  You may re-break lines freely, since English needs a different wrapping than the Japanese.
- `[SP]` is a small 10 px gap. In English use a normal space instead; dropping `[SP]` is fine.
- Characters the font has: `A–Z a–z 0–9`, space, and `. , : ? ! ' " -`. Japanese full-width
  glyphs also exist (`… ～ ／ （ ） ＞ ・ ★ ＄`) but are 14 px wide. There is no ♪. Use them sparingly; `...` is fine.
  There is **no** `; ( ) & %`. Write `"` for any quotation, never curly quotes.
- Speaker labels: `Name: text`. Keep the label at the start of the first line of the page, as in the Japanese.
- `＞` at the start of a line is narration or a prompt. Keep the `＞`.
- Placeholders. Their width varies, so leave room: a line that holds one should have about 8 fewer characters.

| Tag | Meaning |
|---|---|
| `[FF04]` | hero's name (player-entered, up to 8 characters) |
| `[FF05]` | the second player-named character |
| `[FF18]` / `[FF19]` | a demon's name, usually the speaker or target |
| `[FF6F]` / `[FF70]` | the acting character's name |
| `[FF77]` | the talking demon's own name (often after `[FF78]`, its race) |
| `[FF7D]` / `[FF7F]` | a party member's name |
| `[FF1B]` / `[FF7A]` | an item name |
| `[FF57]` | an item description |
| `[FF67]` / `[FF68]` / `[FF78]` | a race or category name |
| `[FF7B]` | a spell name |
| `[FF71]` / `[FF76]` / `[FF88]` | a number |
| `[FF7C]` | a short pause |
| `[FF92]` | a pause a button can skip |
| `[FF72]` | the end of a message; keep it last |

- Rows whose text lives in the executable (menus, help, save screens) have **no extra room**. Keep them
  as short as the Japanese, counted in characters. The checker reports these.

## Style

- Natural, modern English with a mid-90s game feel. Contractions are fine.
- Keep the tone of each speaker:
  - Students are casual.
  - Teachers are adult and polite.
  - The Demon Emperor is grandiose and cold.
  - Makai natives are matter-of-fact.
- Demons speaking in katakana, such as `イイ度胸ダ…`, are stilted or alien. Write them in short, slightly
  stiff English, not all caps.
- Jack Frost-type demons say "Hee-ho!" and call themselves "me" (オイラ), cheerfully.
- Keep jokes and puns playful; adapt them rather than translating word for word.
- Address forms: drop -kun/-san/-sensei suffixes. Teachers are "Mr./Ms. <surname>".

## Characters

| Japanese | English | Notes |
|---|---|---|
| 主人公 / [FF04] | (player name) | silent protagonist |
| ユミ / 白川由美 | Yumi / Yumi Shirakawa | partner, cheerful classmate |
| チャーリー | Charlie | partner, cool, plays it casual |
| レイコ | Reiko | partner, quiet, polite |
| アキラ | Akira | partner, tough, half-demon (bound to Amon) |
| 狭間偉出夫 / ハザマ / イデオ | Ideo Hazama / Hazama / Ideo | the antagonist |
| 魔神皇 | the Demon Emperor | Hazama's title; "Demon Emperor Hazama" |
| 魔神皇の声 | Demon Emperor's voice | speaker label |
| 大月先生 / 大月 | Mr. Otsuki / Otsuki | |
| 八幡先生 | Mr. Yahata | |
| 香山先生 | Ms. Kayama | |
| 校長 | Principal | |
| 校務員 | Janitor | |
| 風紀委員 | Hall monitor | |
| リュウイチ | Ryuichi | |
| アキコ | Akiko | |
| アリス | Alice | |
| 佐藤 | Sato | |
| ナゾの美女 | Mysterious Beauty | |
| ノヴァ | Nova | the cyber-seer in the intro |
| ヒーホーくん | Hee-ho | a Jack Frost that joins the sumo club |
| アモン | Amon | |
| オーカス | Orcus | |
| カロン | Charon | |
| トート | Thoth | |
| アストラル体 | Astral Body | |
| タペトの長老 | Elder of Tapet | |
| オヤジ | Old Man | speaker label; "pops" in speech |
| ダークおやじ | Dark Old Man | |
| 男子生徒 / 女子生徒 | Male student / Female student | speaker labels; also "Boy" / "Girl" if a line is tight |
| 魔界びと | Makai native | speaker label "Native:" if a line is tight |
| 声 | Voice | |
| 番人 | Gatekeeper | |
| 不良少年 | Delinquent | |

## Places

| Japanese | English |
|---|---|
| 軽子坂高校 | Karukozaka High School |
| 魔界 | the Makai |
| 傲慢界 / 飽食界 / 怠惰界 / 嫉妬界 / 貪欲界 / 憤怒界 | Pride World / Gluttony World / Sloth World / Envy World / Greed World / Wrath World |
| 〜界・街 / 〜界・カジノ | <World> Town / <World> Casino |
| ノモス / 第１ノモス / 天のノモス / 地のノモス | Nomos / Nomos 1 / Heaven Nomos / Earth Nomos |
| 封印の間 | Sealed Chamber |
| 精神世界 | inner world, as in "the Demon Emperor's inner world" |
| ジェセルの大門 / ネチェリの大門 | Djeser Gate / Netjeri Gate |
| 邪教の館 | Cathedral of Shadows |
| オーカス体内 | Inside Orcus |
| 学校 | school, the school |

## Terms

| Japanese | English |
|---|---|
| 悪魔 / アクマ | demon |
| 仲魔 / ナカマ | ally, allies; "demon ally" when needed. Menus: "Ally" |
| ガーディアン | Guardian |
| ＣＯＭＰ | COMP |
| マッカ | Macca |
| マグネタイト | Magnetite |
| 魔石 | Magic Stone |
| 手形 | pass |
| 交渉 / 会話 | talk |
| 合体 | fusion, fuse |
| レベル | level |
| 種族 | race |
| 相性 | affinity |
| 火炎 / 氷結 / 電撃 / 衝撃 | Fire / Ice / Elec / Force |
| 物理 / 銃 | Physical / Gun |
| 呪殺 / 破魔 | Curse / Expel |
| ＳＨＯＣＫ / ＦＲＥＥＺＥ etc. | SHOCK / FREEZE (keep the status names in caps) |
| ターミナル | terminal |
| セーブ / ロード | save / load |
| メモリーカード | memory card |

## Spells (standard SMT romanization)

| Japanese | English |
|---|---|
| アギ / アギラオ / アギダイン | Agi / Agilao / Agidyne |
| マハラギ / マハラギオン / マハラギダイン | Maragi / Maragion / Maragidyne |
| ブフ / ブフーラ / ブフダイン | Bufu / Bufula / Bufudyne |
| マハブフ / マハブフーラ | Mabufu / Mabufula |
| ジオ / ジオンガ / ジオダイン | Zio / Zionga / Ziodyne |
| マハジオ / マハジオンガ | Mazio / Mazionga |
| ザン / ザンマ / ザンダイン | Zan / Zanma / Zandyne |
| マハザン / マハザンマ | Mazan / Mazanma |
| ディア / ディアラマ / ディアラハン | Dia / Diarama / Diarahan |
| メディア / メディラマ / メディアラハン | Media / Mediarama / Mediarahan |
| パトラ / ペトラディ | Patra / Petradi |
| リカーム / サマリカーム | Recarm / Samarecarm |
| ハマ / ハマオン / マハンマ / マハンマオン | Hama / Hamaon / Mahama / Mahamaon |
| ムド / ムドオン / マハムド / マハムドオン | Mudo / Mudoon / Mamudo / Mamudoon |
| メギド / メギドラ / メギドラオン | Megido / Megidola / Megidolaon |
| タルカジャ / ラクカジャ / スクカジャ / マカカジャ | Tarukaja / Rakukaja / Sukukaja / Makakaja |
| タルンダ / ラクンダ / スクンダ | Tarunda / Rakunda / Sukunda |
| テトラカーン / マカラカーン | Tetrakarn / Makarakarn |
| トラフーリ / エストマ / リフトマ | Trafuri / Estoma / Liftoma |

## Demons

Use the standard English names from the mythology and Atlus localizations: Jack Frost, Pixie,
Cerberus, Michael, Gabriel, Raphael, Uriel, Ophanim, Archangel, Hathor, Amaterasu, and so on.
Race names such as 神霊, 大天使 and 天津神 follow the usual SMT race names: Godly, Herald, Amatsu, etc.

## Added during the full pass

| Japanese | English |
|---|---|
| 武器屋 / 防具屋 / よろず屋 / 鑑定屋 | Weaponsmith / Armorer / Shopkeep / Appraiser |
| ＭＡＧディーラー | MAG Dealer |
| 改造教師 (race) | Cyborg |
| 魔神皇 (race column only, translations/overrides.csv) | Emperor |
| 身代わりの玉 / 見晴らしの玉 / 封魔の鈴 | Proxy Orb / Vista Orb / Seal Bell |
| 中断セーブ | quick save |
| `[FF77]` / `[FF7D]` / `[FF7F]` | the talking demon's name / a party member's name |

Layout: `[WAIT]` does not break the line; a page is everything up to the next `[PAGE]` and holds as many
lines as the Japanese page (3 in dialogue, up to 5 in item help). Names must not be wider than the widest
Japanese name of their table (the build's menu widths).

## Movies (text burned into the picture; English in tools/movie_captions.py)

| Japanese | English |
|---|---|
| 宮本明 | Akira Miyamoto |
| 赤根沢玲子 | Reiko Akanezawa |
| 軽子坂高校校歌 | Karukozaka High School Song |
| あゝ 軽高 軽高 | Ah, Karuko High, Karuko High |
| もしも…… | What if... |
| もしも…… ではなく…… きっと…… | Not "What if..." ...but "Surely..." |

The opening and ending scrolls are replaced line for line; the school song (vertical columns over moving
clouds in F0103/F0104) is kept and subtitled at the bottom, one line per column.
