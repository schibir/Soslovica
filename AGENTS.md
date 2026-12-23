# Soslovica — Project Notes

## What This Is

A small generator of word cards for a game/quiz. Words are sampled from a
Russian noun frequency dictionary, split into three sets (`green`, `yellow`,
`red`), and rendered as printable cut-out cards in PDF.

The project uses pure Python 3.10 with no third-party dependencies. PDFs are
assembled manually (PDF structure, with the Arial font embedded), and every PDF
is generated in the CMYK color space (`/DeviceCMYK` images, `k` / `K` color
operators), so no internet access or `pip install` is required.

## Files

| File | Purpose |
| --- | --- |
| `rus_nouns_freq_56k.txt` | Source dictionary: 56,403 Russian nouns, one word per line, sorted by frequency, UTF-8. Do not modify. |
| `generate_dict.py` | Randomly samples words from the dictionary and writes `build/green.txt`, `build/yellow.txt`, `build/red.txt`. |
| `generate_pdf.py` | Generates `build/green.pdf`, `build/yellow.pdf`, `build/red.pdf` — 96 card fronts per document on A3 landscape sheets using colored frame templates — plus full-page A4 background sheets `build/title.pdf` (from `title.jpeg`) and `build/route.pdf` (from `route.jpeg`). |
| `pdf_cmyk.py` | Pure-Python baseline JPEG decoder and RGB → CMYK conversion; builds `/DeviceCMYK` `FlateDecode` image XObjects (with cache in `build/.image_cache`), CMYK color operators (`k` / `K`) and `rgb_to_cmyk()`. |
| `green.jpeg`, `yellow.jpeg`, `red.jpeg` | Card-front frame/background templates (parchment with ornate borders) for the three card sets. |
| `generate_backs_pdf.py` | Generates `build/backs.pdf` — one A3 landscape sheet with 32 identical card backs from `Soslovica_back.jpeg`. |
| `Soslovica_back.jpeg` | Source image for the card back design (864 × 1152, baseline JPEG). |
| `fonts/monomachus-1.0-prerelease.ttf/Monomachus.ttf` | Active card-front word font — Monomachus (old-style display font with Cyrillic, all-caps look). |
| `fonts/monomachus-1.0-prerelease.ttf/OFL.txt` | SIL Open Font License for Monomachus. |
| `fonts/BriarCrown-Regular.ttf` | Previous card-front font, kept as an unused alternative. |
| `fonts/BriarCrown-LICENSE.txt` | License for the Briar Crown font (free for commercial use, PDF embedding allowed). |
| `build/green.txt`, `build/yellow.txt`, `build/red.txt` | Current word sets, 96 lines each, UTF-8. |
| `build/green.pdf`, `build/yellow.pdf`, `build/red.pdf` | Card fronts: 3 A3 landscape pages × 32 cards = 96 cards per document. |
| `build/backs.pdf` | Card backs: 1 A3 landscape page × 32 cards. |
| `title.jpeg` | Title/credits two-panel artwork (1152 × 864) — background for `build/title.pdf`. |
| `route.jpeg` | Game-board track artwork with circles 1–42 (864 × 1152) — background for `build/route.pdf`. |
| `build/title.pdf` | Title sheet: 1 A4 landscape page, `title.jpeg` edge to edge. |
| `build/route.pdf` | Game-board sheet: 1 A4 portrait page, `route.jpeg` edge to edge. |
| `rules.md` | Game rules in Markdown (UTF-8) — source text for the rules booklet. |
| `rules.jpeg` | Two-panel frame/background template for the rules booklet (1152 × 864 JPEG). |
| `generate_rules.py` | Generates the rules booklet PDFs from `rules.md` over `rules.jpeg`: `build/rules_page_1_6.pdf`, `build/rules_page_5_2.pdf`, `build/rules_page_3_4.pdf`. |
| `build/rules_page_1_6.pdf`, `build/rules_page_5_2.pdf`, `build/rules_page_3_4.pdf` | Rules booklet sheets: each A4 landscape sheet holds two rules pages (left \| right); 6 pages total, page numbers printed in the bottom corner. |
| `models/generate_sun_figure.py` | Blender Python generator for the low-poly sun game figure (also sets up studio cameras/lights and exports previews). |
| `models/sun_figure.blend` | Editable Blender scene: low-poly 12-ray sun figure, studio floor, lights, three-quarter and top cameras. |
| `models/sun_figure.stl` | Printable STL of the figure only (mm, watertight, 1736 triangles). |
| `models/sun_figure_preview.png`, `models/sun_figure_top.png` | Rendered three-quarter and top views of the figure. |
| `build/` | Output folder for all generated files (`*.txt` word sets, `*.pdf`). Created automatically by the scripts. Holds the internal `build/.image_cache/` (decoded CMYK images). |
| `.gitignore` | Ignores `*.pyc`, `/build`, and `*.blend1`. |

## Quick Workflow

```powershell
# 1. Rebuild word sets (random sampling)
python generate_dict.py

# 2. Rebuild front PDFs from the new words
python generate_pdf.py

# 3. Rebuild card backs if needed
python generate_backs_pdf.py

# 4. Rebuild the rules booklet after editing rules.md
python generate_rules.py

# 5. Rebuild the 3D sun figure (optional; requires Blender 5.3)
& "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" -b --factory-startup --python models/generate_sun_figure.py
```

Order matters: `generate_pdf.py` reads the already generated `build/*.txt`
files. Running it alone leaves the PDFs with the old words.
`generate_rules.py` reads `rules.md` and `rules.jpeg`; rebuild it whenever
`rules.md` changes. All generated files go to `build/` (created automatically);
source files (`*.jpeg`, `rules.md`, `rus_nouns_freq_56k.txt`, fonts) stay in
the project root. On the first run each unique JPEG is decoded and converted
to CMYK in pure Python (a few seconds per image) and cached in
`build/.image_cache/`, so later runs are fast.

## generate_dict.py

Constants at the top of the file:

```python
green_begin = 0
green_end = 1000
yellow_begin = 1000
yellow_end = 3000
red_begin = 3000
red_end = 10000
max_word_length = 10
```

Logic:

- the dictionary is read as UTF-8 (with a `cp1251` fallback);
- for each set, a slice of the original dictionary `[begin:end]` is taken —
  the bounds are indices in the source file, not counts of matching words;
- words longer than `max_word_length` (currently 10 characters) are filtered out;
- 96 words are randomly chosen from the remainder (`random.sample`);
- the result is written one word per line in UTF-8 to `build/<name>.txt`
  (the `build/` folder is created if missing).

Note: the ranges meet at their boundaries (`end` is exclusive), so words are
not duplicated across sets.

## generate_pdf.py — Card Fronts

### Layout

- A3 landscape: `1190.55 × 841.89` pt (PDF points, 1 pt = 1/72 inch).
- 8 × 4 grid, 32 cards per page, split into two 4-column halves.
- 3 pages per document, 96 cards total.
- Cards are inset from every sheet edge by `PAGE_MARGIN`, 3 mm by default
  (`PAGE_MARGIN_MM = 3.0`, `MM_TO_PT = 72.0 / 25.4`), leaving a white border
  for cutting.
- Between the two 4-column halves there is a white gap `HALF_GAP`, 3 mm by
  default (`HALF_GAP_MM = 3.0`).
- Between cards within each half there is a white gap `CARD_GAP`, 1 px = 0.75 pt
  by default. The gaps serve as cutting guides.
- Each card is filled with its set's JPEG template, clipped to the exact card
  bounds so it never bleeds into the white gap. The thick frame is part of the
  image; no extra border is drawn.

### Appearance Settings

```python
PAGE_WIDTH = 1190.55
PAGE_HEIGHT = 841.89
MM_TO_PT = 72.0 / 25.4
PAGE_MARGIN_MM = 3.0
PAGE_MARGIN = PAGE_MARGIN_MM * MM_TO_PT
HALF_GAP_MM = 3.0
HALF_GAP = HALF_GAP_MM * MM_TO_PT
COLS = 8
ROWS = 4
HALF_COLS = COLS // 2
CARDS_PER_PAGE = COLS * ROWS  # 32
PAGES_PER_DOC = 3
WORDS_PER_DOC = CARDS_PER_PAGE * PAGES_PER_DOC  # 96

GAP_PX = 1
PX_TO_PT = 0.75
CARD_GAP = GAP_PX * PX_TO_PT

TEXT_COLOR = rgb_to_cmyk((0.45, 0.06, 0.03))  # stored as CMYK
MAX_FONT_SIZE = 17.0              # maximum font size on a card, pt
TEXT_STROKE_RATIO = 0.02          # extra stroke weight as fraction of font size
TEXT_AREA_WIDTH_RATIO = 0.8       # safe text width as fraction of card width
TEXT_PADDING = 2.0                # extra inset inside the safe area, pt
```

The document list is defined in `DOCUMENTS` as `(words, template, pdf)`:
words are read from `build/`, templates from the root, PDFs are written to
`build/`.

```python
DOCUMENTS = [
    ("green.txt", "green.jpeg", "green.pdf"),
    ("yellow.txt", "yellow.jpeg", "yellow.pdf"),
    ("red.txt", "red.jpeg", "red.pdf"),
]
```

### Card Text

- Each word is centered on its card.
- The font size is chosen automatically: at most `MAX_FONT_SIZE` (17 pt) and no
  wider than `TEXT_AREA_WIDTH_RATIO` of the card width (80%) minus
  `TEXT_PADDING`. The safe width was chosen so long words stay inside the thick
  ornamental frame.
- The JPEG template is decoded and converted to CMYK, then embedded once per
  document as a `/DeviceCMYK` `FlateDecode` image XObject and reused for all 32
  cards on each of the 3 pages.
- Uses `fonts/monomachus-1.0-prerelease.ttf/Monomachus.ttf`, an old-style Cyrillic
  display font (SIL OFL) chosen by the project owner. The font is embedded in
  the PDF (Type0 / CIDFontType2 / Identity-H), so Cyrillic renders and prints
  correctly without installing fonts on another machine.
- Text is slightly emboldened with PDF text render mode 2 (fill + stroke).
  `TEXT_STROKE_RATIO` controls the extra weight; set it to 0 for pure fill.
- Each document uses the same embedded font, but glyphs and widths are collected
  from the words actually used.
- `fonts/BriarCrown-Regular.ttf` (converted from OTF to TTF with `otf2ttf`) is
  kept as an alternative but is no longer used by the script.

### Background Sheets (`title.pdf`, `route.pdf`)

`main()` also builds one-page full-bleed background sheets listed in
`BACKGROUNDS`:

```python
BACKGROUNDS = [
    ("title.jpeg", "title.pdf"),
    ("route.jpeg", "route.pdf"),
]
```

- `build_background_pdf(image_path, output_path)` embeds the image once as a
  `/DeviceCMYK` `FlateDecode` XObject and stretches it over the whole page.
- Background sheets stay A4 (not A3): page orientation follows the image, so
  landscape images (`title.jpeg`) get A4 landscape (841.89 × 595.28 pt) and
  portrait images (`route.jpeg`) get A4 portrait (595.28 × 841.89 pt).
- No font or text is embedded in these PDFs.

## generate_backs_pdf.py — Card Backs

Generates `build/backs.pdf`: one A3 landscape sheet, 8 × 4 grid (two 4-column
halves with a 3 mm gap between them), 32 identical card backs made from
`Soslovica_back.jpeg`. The layout matches `generate_pdf.py`; card backs have
`GAP_PX = 0` by default.

Main settings:

```python
PAGE_WIDTH   = 1190.55
PAGE_HEIGHT  = 841.89
IMAGE_FILE   = "Soslovica_back.jpeg"
OUTPUT_FILE  = "backs.pdf"
MM_TO_PT     = 72.0 / 25.4
PAGE_MARGIN_MM = 3.0
PAGE_MARGIN   = PAGE_MARGIN_MM * MM_TO_PT
HALF_GAP_MM  = 3.0
HALF_GAP     = HALF_GAP_MM * MM_TO_PT
COLS = 8
ROWS = 4
HALF_COLS = COLS // 2
GAP_PX       = 0
PX_TO_PT     = 0.75
CARD_GAP     = GAP_PX * PX_TO_PT

# "stretch" — fill the card completely (slight aspect distortion);
# "cover"   — fill the card, preserve aspect, crop the excess;
# "contain" — fit the whole image, preserve aspect, leave background at edges.
IMAGE_FIT     = "stretch"
CARD_BG_COLOR = rgb_to_cmyk((1.0, 1.0, 1.0))  # card background for "contain"
```

The image is decoded and converted to CMYK, embedded once into the PDF as a
`/DeviceCMYK` `FlateDecode` image XObject, and reused for all 32 cards. Each
card is clipped to its exact bounds so the image never bleeds into the white
cutting gaps.

## generate_rules.py — Rules Booklet

Builds three rules booklet PDFs from `rules.md` (Markdown) and `rules.jpeg`:
`build/rules_page_1_6.pdf` (pages 1 | 6), `build/rules_page_5_2.pdf`
(pages 5 | 2 — exactly this order), `build/rules_page_3_4.pdf`
(pages 3 | 4). Sheet pairs live in `SHEETS`:

```python
SHEETS = [
    (1, 6, "rules_page_1_6.pdf"),
    (5, 2, "rules_page_5_2.pdf"),
    (3, 4, "rules_page_3_4.pdf"),
]
```

- A4 landscape: `841.89 × 595.28` pt. Each sheet is folded in half, so each
  half (420.95 × 595.28 pt) is one rulebook page. The rules text is laid out
  into sequential pages first (`layout()`), then each output PDF places the
  requested page numbers on the left and right halves in the order given.
- Page numbers are drawn in the bottom corner of every half: by default
  `PAGE_NUMBER_CORNER = "outer"` (left half → bottom-left, right half →
  bottom-right); `"left"` / `"right"` force a fixed corner. Settings:
  `PAGE_NUMBER_SIZE = 9.0`, `PAGE_NUMBER_Y = 64.0` pt from the page bottom,
  `PAGE_NUMBER_RESERVE = 14.0` pt taken from the text area height so text never
  overlaps the number.
- If the text needs more pages than the highest page number in `SHEETS`, the
  script raises `ValueError`; missing pages are simply left textless.
- `rules.jpeg` (two ornate frames side by side) is drawn once per sheet as a
  `/DeviceCMYK` `FlateDecode` image XObject covering the whole page
  (`IMAGE_FIT = "stretch"`; `"cover"` / `"contain"` are also supported).
- Text is placed inside the frame of each half. Margins are fractions of the
  page size: `SIDE_MARGIN_RATIO = 0.13` from each side of a half,
  `TOP_MARGIN_RATIO = 0.10`, `BOTTOM_MARGIN_RATIO = 0.10`.
- Font: Monomachus (`fonts/monomachus-1.0-prerelease.ttf/Monomachus.ttf`),
  embedded the same way as in `generate_pdf.py`; `TrueTypeFont` and
  `FONT_PATH` are imported from `generate_pdf.py`, and the CMYK image/color
  helpers are imported from `pdf_cmyk.py` (so `generate_rules.py` needs both
  files next to it).
- Markdown support: `#` / `##` / `###` headings, paragraphs, `-` bullet lists,
  numbered lists (`N.` / `N)`), pipe tables, `>` quotes, inline `**bold**`,
  `*italic*` and `` `code` ``. There is no bold font face: bold text is drawn
  slightly thicker with render mode 2 (`BOLD_STROKE_RATIO = 0.055`), normal
  text uses `STROKE_RATIO = 0.015`.

Main settings: `H1_SIZE = 26`, `H2_SIZE = 15`, `H3_SIZE = 11.5`,
`BODY_SIZE = 10`, `TABLE_SIZE = 8.8`, `LINE_RATIO = 1.38` (tightened from 1.42
so the rules still fit in 6 pages with the page-number reserve),
`TEXT_COLOR = rgb_to_cmyk((0.8, 0.45, 0.25))` (headings, list markers, table
rules) and `BODY_TEXT_COLOR = rgb_to_cmyk((0.35, 0.05, 0.02))` (main rules
text, list items, tables, page numbers). Both constants hold CMYK tuples;
RGB values are converted once at import.

Layout details:

- text is word-wrapped to the width of the panel, no hyphenation;
- headings keep with the following block (a heading is moved to the next panel
  rather than left alone at the bottom; for a table the heading stays with the
  header row and the first data row);
- tables fill the panel width, columns are sized by content (long cells wrap),
  with rules under the header and at the bottom.

## 3D Figure — models/

The game figure is a low-poly sun puck generated in Blender 5.3. It is a short
12-lobed cylinder (top view reads as a sun) with rounded rays, a circular
central recess, and one small round recess on each ray:

- overall diameter across the rounded ray tips: 30 mm (29.62 mm after the
  0.28 mm edge chamfer);
- valley diameter: 21.6 mm;
- body height: 6.6 mm (about three 2.2 mm coin thicknesses); all recesses cut
  down from the top, so total height stays 6.6 mm;
- central recess: 14.4 mm diameter, 0.55 mm deep, flat floor tinted darker
  amber (`SunCenter`);
- ray recesses: 12 total, one per ray, 2.4 mm diameter, 0.32 mm deep,
  16-sided, centred 12.2 mm from the centre, with the same darker floor tint;
- ray silhouette is a smooth cosine wave sampled at 6 points per lobe, so the
  rays are rounded but still faceted and low-poly;
- flat-shaded facets, one-segment outer bevel, no subdivision; recesses are
  cut with an exact boolean after the outer chamfer;
- mesh: 870 vertices / 628 faces, watertight (0 non-manifold edges), 1736
  exported STL triangles, ~3.35 cm³.

Files:

| File | Purpose |
| --- | --- |
| `models/generate_sun_figure.py` | Rebuilds the scene, exports STL and renders both previews. |
| `models/sun_figure.blend` | Editable scene with the figure, studio floor/lights, `Camera_3Q` and `Camera_Top`. |
| `models/sun_figure.stl` | Figure-only printable mesh, units in mm. |
| `models/sun_figure_preview.png` | Three-quarter render (900 × 900). |
| `models/sun_figure_top.png` | Orthographic top render (900 × 900). |

Rebuild:

```powershell
blender -b --factory-startup --python models/generate_sun_figure.py
```

The script saves the `.blend` before rendering, so the scene survives an
interrupted preview render. Materials are display-only (`SunGold` body and
`SunCenter` recess floors); the recesses are real geometry and the STL keeps
all depressions regardless of materials.

## How PDF Generation Works

None of the PDF scripts uses third-party libraries:

- PDF objects are assembled manually (Catalog, Pages, Page, Contents, fonts,
  images);
- the content stream is compressed with `zlib` (`FlateDecode`);
- a valid `xref` table and `trailer` are written;
- `generate_pdf.py` additionally parses the TTF tables `cmap` (formats 4 and 12),
  `head`, `hhea`, and `hmtx` to obtain glyph IDs and character widths;
- text is output in Identity-H encoding as 4-digit hex glyph IDs;
- all PDFs are strictly CMYK: text, strokes, lines, and backgrounds use the
  `k` (fill) / `K` (stroke) operators, and no `rg` / `RG` / `g` / `G` color
  operators or `/DeviceRGB` / `/DeviceGray` color spaces are emitted;
- images are decoded from baseline JPEG by `pdf_cmyk.py` (pure-Python Huffman
  + IDCT decoder), converted RGB → CMYK by extracting black (`K = min(1-R,
  1-G, 1-B)`, then `C/M/Y` normalized into the remaining `1-K`), and embedded
  as `/DeviceCMYK` image XObjects with `/FlateDecode` (4 bytes per pixel);
  results are cached in `build/.image_cache/` keyed by SHA-1 of the source
  JPEG.

Because PDFs are built manually, no ReportLab, fpdf, etc. is needed at runtime.
Front generation needs Python 3 and the bundled TTF font; back generation needs
only Python 3 and the JPEG. First-time image decoding takes a few seconds per
unique image; the cache makes subsequent runs fast.

## Verification

- Quick word count check:

```powershell
python -c "print(len(open('build/green.txt', encoding='utf-8').read().split()))"
```

- PDFs can be opened in Adobe Acrobat/Edge. If needed, render the first page
  via WinRT `Windows.Data.Pdf` (used during development).
- Visual checks: cards reach the sheet edges, a white gap is visible between
  cards, words stay inside borders, the back image is not distorted or cropped
  unexpectedly, and Cyrillic renders correctly. For the rules PDFs
  (`build/rules_page_*.pdf`), check that each half's text stays inside its
  frame, no heading is stranded at the bottom of a panel, and the page number
  is visible in the bottom corner without overlapping text.

## Gotchas and Important Details

- **Windows locks open PDFs against overwrite.** If `build/green.pdf` is open in
  Acrobat, `generate_pdf.py` fails with `PermissionError`. Close the file and
  rerun the script.
- **Run `generate_dict.py` before `generate_pdf.py`.** Otherwise the PDFs are
  built from the old `build/*.txt` files.
- **All generated files live in `build/`** (`*.txt` word sets and `*.pdf`);
  source files stay in the root. Each script creates `build/` if it is missing.
- **Do not modify `rus_nouns_freq_56k.txt`.** It is the source data; word order
  determines the ranges.
- **Ranges are line-index based**, not word counts. After the length filter,
  each set still gets 96 matching words if enough are available.
- **A 1 px gap equals 0.75 pt**, not a physical printer pixel. At 300 dpi it is
  about 3 printer dots wide. That is enough for cutting; adjust `GAP_PX` /
  `PX_TO_PT` if needed.
- **Font replacement:** the card-front font must be TrueType (not CFF/OTF
  directly) and contain all required Cyrillic glyphs. `generate_pdf.py` parses
  `cmap`, `head`, `hhea`, and `hmtx`, and fails if a glyph is missing.
- **Font license:** Monomachus is distributed under the SIL Open Font License.
  Briar Crown is free for personal/commercial use and embedding in PDFs is
  allowed, but its font file may not be redistributed or published as a
  downloadable font.
- **All cards in a document share the same size**, but text is scaled
  individually to fit the word length.
- **Card backs are not tied to set colors** — they are identical for all cards,
  as requested.
- **Card-back aspect ratio:** `IMAGE_FIT` controls how the JPEG fills a card.
  `"stretch"` uses the whole image but slightly distorts it (image is 3:4, card
  is about 0.705:1); `"cover"` preserves proportions and crops the edges;
  `"contain"` preserves proportions and leaves background bars.
- **JPEG requirements:** source images must be baseline (SOF0/SOF1) JPEGs,
  RGB or grayscale; progressive JPEG is not supported by the pure-Python
  decoder in `pdf_cmyk.py`. Images of any size work without code changes.
  Colors are converted to CMYK with simple black extraction; the source files
  in the repo stay RGB JPEGs, while the PDFs contain only CMYK data.
- **CMYK verification:** after regeneration, decompress content streams and
  check for only `k`/`K` color operators and inspect image XObjects for
  `/ColorSpace /DeviceCMYK`, `/Filter /FlateDecode`, and no `/DeviceRGB` or
  `/DCTDecode` anywhere. Rendering with a PDF viewer should look the same as
  before the conversion.

## Current State

- Dictionaries and PDFs are rebuilt; each set has 96 words up to 10 characters
  long.
- `build/backs.pdf` contains 32 identical card backs on one A3 landscape sheet,
  generated from `Soslovica_back.jpeg`.
- Card front sheets are A3 landscape, 8 × 4 cards per page (two 4-column halves
  separated by a 3 mm cutting gap), 3 pages per document.
- Front PDFs use the Monomachus font with slight stroke emboldening
  (`TEXT_STROKE_RATIO = 0.02`) over `green.jpeg` / `yellow.jpeg` / `red.jpeg`
  frame templates; text is constrained to the 80% safe width inside the frame.
- Rules booklet PDFs are built from `rules.md`: 6 pages, paired into three A4
  landscape sheets over the two-panel `rules.jpeg` template:
  `rules_page_1_6.pdf` (1|6), `rules_page_5_2.pdf` (5|2),
  `rules_page_3_4.pdf` (3|4); each rules page has its number in the bottom
  corner.
- All generated files (`green/yellow/red.txt`, `green/yellow/red.pdf`,
  `backs.pdf`, `rules_page_*.pdf`, `title.pdf`, `route.pdf`) are stored in
  `build/` (ignored by git via `/build` in `.gitignore`).
- `build/title.pdf` (A4 landscape, `title.jpeg`) and `build/route.pdf` (A4
  portrait, `route.jpeg`) are generated by `generate_pdf.py`.
- All generated PDFs (`green/yellow/red.pdf`, `backs.pdf`, `rules_page_*.pdf`,
  `title.pdf`, `route.pdf`) are strictly CMYK: DeviceCMYK images and `k` / `K`
  color operators only.
- `models/` contains the low-poly sun game figure: editable `.blend`, printable
  `.stl`, generator script, and three-quarter/top renders.
- Git repository initialized; recent commits: `Generate backs`,
  `Changed colors`, `Max word in 10 etters`, `Add fon color`, `Generate pdf`.
