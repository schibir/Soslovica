# Soslovica

A print-component generator for **Soslovica**, a party association board game
for 3–6 players (a typical game takes about 25 minutes).

The project samples Russian nouns from a frequency dictionary and generates
three word-card decks (green, yellow, and red), card backs, a game board, a
title sheet, and a rules booklet. All PDFs are built in CMYK without any
third-party Python dependencies.

## Generated Files

Everything is written to `build/`, which is created automatically and ignored
by Git.

| File | Format | Contents |
| --- | --- | --- |
| `build/green.pdf`, `build/yellow.pdf`, `build/red.pdf` | A3 landscape | Card fronts: 3 pages × 32 cards = 96 cards per deck |
| `build/backs.pdf` | A3 landscape | Card backs: 1 page × 32 backs |
| `build/title.pdf` | A4 landscape | Title sheet based on `title.jpeg` |
| `build/route.pdf` | A4 portrait | Game board track based on `route.jpeg` |
| `build/rules_page_1_6.pdf` | A4 landscape | Booklet spread: pages 1 and 6 |
| `build/rules_page_5_2.pdf` | A4 landscape | Booklet spread: pages 5 and 2 |
| `build/rules_page_3_4.pdf` | A4 landscape | Booklet spread: pages 3 and 4 |
| `build/green.txt`, `build/yellow.txt`, `build/red.txt` | UTF-8 | Word lists for the three decks, 96 words each |

## Requirements

- Python 3.10 or newer. No third-party packages are required — only the Python
  standard library.
- Blender 5.3 for rebuilding the 3D figure (optional).

## Quick Start

Run these commands from the project root in PowerShell:

```powershell
# 1. Generate new word sets
python generate_dict.py

# 2. Build card fronts, the title sheet, and the game board
python generate_pdf.py

# 3. Build card backs
python generate_backs_pdf.py

# 4. Build the rules booklet
python generate_rules.py

# 5. Rebuild the 3D figure (optional)
& "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" -b --factory-startup --python models/generate_sun_figure.py
```

Important: `generate_pdf.py` reads the existing `build/*.txt` files, so run
`generate_dict.py` before `generate_pdf.py` whenever you want a new word set.
`generate_rules.py` reads `rules.md` and `rules.jpeg`; rerun it after editing
the rules.

On the first run, each unique JPEG is decoded and converted to CMYK in pure
Python, which takes a few seconds per image. Results are cached in
`build/.image_cache/`, so later builds are fast.

## Project Structure

```text
.
├── generate_dict.py          # sample words from the frequency dictionary
├── generate_pdf.py           # card fronts, title.pdf, route.pdf
├── generate_backs_pdf.py     # card backs
├── generate_rules.py         # rules booklet built from rules.md
├── pdf_cmyk.py               # JPEG decoder and CMYK helpers
├── rus_nouns_freq_56k.txt    # source dictionary (56,403 nouns)
├── rules.md                  # game rules in Markdown
├── green.jpeg, yellow.jpeg, red.jpeg   # card-front templates
├── Soslovica_back.jpeg       # card-back artwork
├── title.jpeg                # title-sheet artwork
├── route.jpeg                # game-board artwork
├── rules.jpeg                # rules-booklet frame/background
├── fonts/                    # fonts and their licenses
├── models/                   # 3D figure: script, .blend, .stl, previews
└── build/                    # all generated files (not tracked by Git)
```

## Scripts

### `generate_dict.py`

Randomly samples words from `rus_nouns_freq_56k.txt` for all three decks.
Ranges are line-index ranges in the source dictionary, not counts of matching
words:

```python
green_begin, green_end = 0, 500
yellow_begin, yellow_end = 1000, 2000
red_begin, red_end = 3000, 4000
max_word_length = 10
cards_per_deck = 96
```

Words longer than 10 characters are filtered out. From the remaining pool, 96
words are chosen at random, and one randomly selected word is replaced with
«сословица». The result is written to one file per deck, one word per line in
UTF-8.

### `generate_pdf.py` — Card Fronts

- Sheet size: A3 landscape, `1190.55 × 841.89 pt`.
- Grid: 8 columns × 4 rows, 32 cards per page.
- Each sheet is split into two 4-column halves. A 3 mm white gap between the
  halves provides a cutting guide, and every sheet edge has a 3 mm margin.
- Cards within each half are separated by a 0.75 pt (1 px) white gap.
- Each card is filled with its deck's JPEG template and clipped to the exact
  card bounds so the artwork never bleeds into the white gaps.
- The word is centered on the card. The font size is chosen automatically: at
  most 17 pt and no wider than 80% of the card width, keeping long words inside
  the decorative frame.
- The Monomachus font
  (`fonts/monomachus-1.0-prerelease.ttf/Monomachus.ttf`) is embedded in the
  PDF, so Cyrillic renders and prints correctly on any machine. Text is
  slightly emboldened using PDF fill-and-stroke rendering mode.
- The script also generates two one-page background PDFs: `title.pdf` (A4
  landscape) and `route.pdf` (A4 portrait). Page orientation follows the source
  image orientation.

### `generate_backs_pdf.py` — Card Backs

Creates `build/backs.pdf`: one A3 landscape sheet with an 8 × 4 grid (32
identical card backs) made from `Soslovica_back.jpeg`. The outer margins and
the 3 mm gap between the two halves match the card-front layout. Within each
half, the gap between backs is zero by default (`GAP_PX = 0`).

How the image fills each card is controlled by `IMAGE_FIT`:

- `"stretch"` — fill the card completely (slight aspect-ratio distortion);
- `"cover"` — fill the card, preserve proportions, and crop the excess;
- `"contain"` — fit the whole image, preserve proportions, and leave a
  background at the edges.

### `generate_rules.py` — Rules Booklet

Reads Markdown text from `rules.md` and the frame artwork from `rules.jpeg`,
lays the rules out into sequential pages, and builds three A4 landscape sheets,
each folded in half. Each output sheet places pages on the left and right
halves in the order defined by `SHEETS`: `1 | 6`, `5 | 2`, and `3 | 4`. Page
numbers are printed in the bottom outer corners.

Supported Markdown features: `#`–`###` headings, paragraphs, bulleted and
numbered lists, pipe tables, quotes, `**bold**`, `*italic*`, and `` `code` ``.
Text wraps by words, and headings are kept with the beginning of the following
block. If the rules do not fit into 6 pages, the script raises an error.

### `pdf_cmyk.py`

Shared module used by all PDF scripts:

- baseline JPEG decoder (SOF0/SOF1, RGB or grayscale);
- RGB → CMYK pixel conversion and packing into a `/DeviceCMYK` image XObject
  with `/FlateDecode`;
- decoded-image cache in `build/.image_cache/`;
- CMYK color operators (`k` / `K`) and `rgb_to_cmyk()`.

All PDFs are assembled manually: object structure, stream compression via
`zlib`, `xref` table, and `trailer`. Generated PDFs contain only CMYK colors
and CMYK images.

## 3D Figure

The `models/` folder contains a low-poly sun-shaped player figure:

| File | Purpose |
| --- | --- |
| `models/generate_sun_figure.py` | Blender script that builds the scene, exports the STL, and renders previews |
| `models/sun_figure.blend` | Editable scene with the figure, studio floor, lights, and cameras |
| `models/sun_figure.stl` | Printable figure-only mesh, units in millimeters |
| `models/sun_figure_preview.png` | Three-quarter render |
| `models/sun_figure_top.png` | Orthographic top render |

Figure dimensions: 30 mm across the ray tips, 6.6 mm tall, 12 rays, a circular
central recess, and one small recess on each ray. The mesh is watertight and
has 1,736 triangles.

## Printing and Cutting

- Print the card sheets on A3 landscape at **100% scale** ("Actual size", not
  "Fit to page").
- Each card-front sheet holds 32 cards; a 96-card deck needs 3 sheets. Each
  backs sheet also holds 32 cards, so print 3 copies of `backs.pdf` for a full
  deck — one per card-front sheet.
- The white outer margins, the 3 mm gap between sheet halves, and the gaps
  between cards serve as cutting guides.
- `title.pdf`, `route.pdf`, and the rules sheets are printed on A4.
- All colors in the generated PDFs are CMYK; the source JPEG files remain RGB.

## Notes and Limitations

- **Locked PDFs on Windows.** If a file in `build/` is open in a PDF viewer, the
  script cannot overwrite it and fails with `PermissionError`. Close the file
  and run the script again.
- **JPEG requirements.** Only baseline JPEG files (SOF0/SOF1) in RGB or
  grayscale are supported. Progressive JPEGs are not supported.
- **Source dictionary.** Do not modify `rus_nouns_freq_56k.txt`: its word order
  defines the sampling ranges for the decks.
- **Fonts.** Monomachus is distributed under the SIL Open Font License. Briar
  Crown is kept as an unused alternative; its font file must not be
  redistributed separately.
- **Offline generation.** The project requires no `pip install` and makes no
  network requests.
