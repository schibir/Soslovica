"""Генерация буклета с правилами.

Лист A4 горизонтальный, складывается пополам: каждая половина — отдельная
страница буклета. На каждый лист накладывается фон rules.jpeg (две рамки),
текст правил из rules.md раскладывается по страницам, после чего страницы
попарно собираются в отдельные PDF согласно SHEETS; в нижнем углу каждой
страницы печатается её номер.
"""

import os
import re
import zlib

from generate_pdf import TrueTypeFont, read_jpeg_info, rgb_op, FONT_PATH

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BUILD_DIR = os.path.join(BASE_DIR, "build")
RULES_FILE = os.path.join(BASE_DIR, "rules.md")
IMAGE_FILE = os.path.join(BASE_DIR, "rules.jpeg")

# Листы буклета: (левая половина, правая половина, имя PDF). Номера страниц
# начинаются с 1, порядок в паре сохраняется как указан.
SHEETS = [
    (1, 6, "rules_page_1_6.pdf"),
    (5, 2, "rules_page_5_2.pdf"),
    (3, 4, "rules_page_3_4.pdf"),
]

# Номер страницы в нижнем углу половины: "outer" — внешний угол (слева внизу
# у левой половины, справа внизу у правой), "left"/"right" — фиксированный.
PAGE_NUMBER_CORNER = "outer"
PAGE_NUMBER_SIZE = 9.0
PAGE_NUMBER_Y = 64.0         # базовая линия номера от нижнего края листа, pt
PAGE_NUMBER_RESERVE = 14.0   # место под номер, отнимается у текстовой области

# --- Размеры листа и половин ---
PAGE_WIDTH = 841.89   # A4 горизонтальный, pt
PAGE_HEIGHT = 595.28
PANEL_WIDTH = PAGE_WIDTH / 2.0

# Поля внутри каждой половины (доли от ширины/высоты листа).
# Рамка на rules.jpeg занимает примерно 11-12% по бокам и 9-10% сверху/снизу.
SIDE_MARGIN_RATIO = 0.13
TOP_MARGIN_RATIO = 0.10
BOTTOM_MARGIN_RATIO = 0.10

# --- Оформление текста ---
TEXT_COLOR = (0.8, 0.45, 0.25)       # заголовки, маркеры списков, линии таблиц
BODY_TEXT_COLOR = (0.35, 0.05, 0.02)  # основной текст правил (чуть светлее)
STROKE_RATIO = 0.015        # лёгкое утолщение обычного текста
BOLD_STROKE_RATIO = 0.055   # утолщение для **жирного** (в шрифте нет жирного начертания)

# --- Кегли и интерлиньяж ---
H1_SIZE = 26.0
H2_SIZE = 15.0
H3_SIZE = 11.5
BODY_SIZE = 10.0
QUOTE_SIZE = 9.5
TABLE_SIZE = 8.8
LINE_RATIO = 1.38

BODY_LEADING = BODY_SIZE * LINE_RATIO
TABLE_CELL_PADDING = 4.0
TABLE_ROW_PADDING = 3.5

# Как вписывать rules.jpeg в лист: "stretch" — на весь лист (небольшое
# искажение пропорций), "cover" — с сохранением пропорций и обрезкой,
# "contain" — целиком с полями.
IMAGE_FIT = "stretch"
PAGE_BG_COLOR = (0.996, 0.953, 0.851)

# --- Разбор markdown ---


def is_separator_row(cells):
    return all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c) and any(cells)


def split_table_row(line):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def parse_blocks(text):
    """Разбирает rules.md на блоки: h1-h3, p, ul, ol, table, quote."""
    blocks = []
    lines = text.splitlines()
    n = len(lines)
    i = 0

    def is_block_start(s):
        return (
            not s
            or s.startswith("|")
            or s.startswith(">")
            or re.match(r"^#{1,6}\s", s)
            or re.match(r"^[-*]\s+", s)
            or re.match(r"^\d+[.)]\s+", s)
        )

    while i < n:
        line = lines[i].strip()
        if not line:
            i += 1
            continue

        if line.startswith("|"):
            rows = []
            while i < n and lines[i].strip().startswith("|"):
                cells = split_table_row(lines[i])
                if not is_separator_row(cells):
                    rows.append(cells)
                i += 1
            if rows:
                blocks.append(("table", rows))
            continue

        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            level = min(len(m.group(1)), 3)
            blocks.append((f"h{level}", m.group(2).strip()))
            i += 1
            continue

        if re.match(r"^[-*]\s+", line):
            items = []
            while i < n:
                cm = re.match(r"^[-*]\s+(.*)$", lines[i].strip())
                if not cm:
                    break
                parts = [cm.group(1)]
                i += 1
                while (
                    i < n
                    and lines[i].strip()
                    and re.match(r"^\s+\S", lines[i])
                    and not is_block_start(lines[i].strip())
                ):
                    parts.append(lines[i].strip())
                    i += 1
                items.append(" ".join(parts))
            blocks.append(("ul", items))
            continue

        m = re.match(r"^(\d+)[.)]\s+(.*)$", line)
        if m:
            items = []
            while i < n:
                cm = re.match(r"^(\d+)[.)]\s+(.*)$", lines[i].strip())
                if not cm:
                    break
                parts = [cm.group(2)]
                i += 1
                while (
                    i < n
                    and lines[i].strip()
                    and re.match(r"^\s+\S", lines[i])
                    and not is_block_start(lines[i].strip())
                ):
                    parts.append(lines[i].strip())
                    i += 1
                items.append((cm.group(1), " ".join(parts)))
            blocks.append(("ol", items))
            continue

        if line.startswith(">"):
            parts = []
            while i < n and lines[i].strip().startswith(">"):
                part = lines[i].strip().lstrip(">").strip()
                if part:
                    parts.append(part)
                i += 1
            blocks.append(("quote", " ".join(parts)))
            continue

        parts = [line]
        i += 1
        while i < n and not is_block_start(lines[i].strip()):
            parts.append(lines[i].strip())
            i += 1
        blocks.append(("p", " ".join(parts)))

    return blocks


def inline_runs(text):
    """Разбивает строку на фрагменты (текст, жирный) по markdown-разметке."""
    runs = []
    pos = 0
    pattern = re.compile(r"\*\*(.+?)\*\*|`([^`]+)`|\*([^*]+)\*")
    for m in pattern.finditer(text):
        if m.start() > pos:
            runs.append((text[pos:m.start()], False))
        if m.group(1) is not None:
            runs.append((m.group(1), True))
        elif m.group(2) is not None:
            runs.append((m.group(2), False))
        else:
            runs.append((m.group(3), False))
        pos = m.end()
    if pos < len(text):
        runs.append((text[pos:], False))
    return runs


def words_with_style(runs):
    """Превращает фрагменты в список слов (слово, жирный)."""
    words = []
    for text, bold in runs:
        for part in re.split(r"\s+", text):
            if part:
                words.append((part, bold))
    return words


# --- Измерение и переносы ---


def measure_text(text, font, size):
    units = sum(font.width_units(font.glyph_id(ch)) for ch in text)
    return units * size / 1000.0


def line_width(words, font, size):
    if not words:
        return 0.0
    sw = measure_text(" ", font, size)
    return sum(measure_text(w, font, size) for w, _ in words) + sw * (len(words) - 1)


def wrap_words(words, font, size, max_width):
    """Жадный перенос списка слов по ширине max_width."""
    if not words:
        return []
    sw = measure_text(" ", font, size)
    lines = []
    cur = []
    cur_w = 0.0
    for word, bold in words:
        ww = measure_text(word, font, size)
        add = ww if not cur else sw + ww
        if cur and cur_w + add > max_width:
            lines.append(cur)
            cur = [(word, bold)]
            cur_w = ww
        else:
            cur.append((word, bold))
            cur_w += add
    if cur:
        lines.append(cur)
    return lines


# --- Элементы раскладки ---


class SpacerOp:
    def __init__(self, height):
        self.height = height


class LineOp:
    def __init__(self, words, size, leading, x=0.0, marker=None, marker_x=0.0,
                 color=None):
        self.words = words
        self.size = size
        self.leading = leading
        self.x = x
        self.marker = marker
        self.marker_x = marker_x
        self.color = color if color is not None else TEXT_COLOR
        self.height = leading
        self.keep_with = 0.0
        self.heading_group = None


class TableOp:
    def __init__(self, rows, widths, size, leading, cell_padding, row_padding):
        self.rows = rows            # [строка][столбец] = список строк (слов)
        self.widths = widths
        self.size = size
        self.leading = leading
        self.cell_padding = cell_padding
        self.row_padding = row_padding
        self.color = BODY_TEXT_COLOR
        self.row_heights = []
        for row in rows:
            n_lines = max((len(cell) for cell in row), default=1)
            self.row_heights.append(n_lines * leading + 2 * row_padding)
        self.height = sum(self.row_heights) + 1.0

    def iter_text(self):
        for row in self.rows:
            for cell in row:
                for ln in cell:
                    for word, _ in ln:
                        yield word


def build_table(rows, font, area_width):
    size = TABLE_SIZE
    leading = size * 1.32
    ncols = max(len(r) for r in rows)
    rows = [r + [""] * (ncols - len(r)) for r in rows]

    cell_words = [
        [words_with_style(inline_runs(cell)) for cell in row] for row in rows
    ]

    def words_width(words):
        if not words:
            return 0.0
        return line_width(words, font, size)

    natural = [0.0] * ncols
    mins = [0.0] * ncols
    for row in cell_words:
        for ci, words in enumerate(row):
            natural[ci] = max(natural[ci], words_width(words))
            for word, _ in words:
                mins[ci] = max(mins[ci], measure_text(word, font, size))
    mins = [m + 2 * TABLE_CELL_PADDING for m in mins]
    natural = [max(n, m) + 2 * TABLE_CELL_PADDING for n, m in zip(natural, mins)]

    if sum(natural) <= area_width:
        k = area_width / sum(natural)
        widths = [w * k for w in natural]
    else:
        extra = max(0.0, area_width - sum(mins))
        weights = [max(0.0, natural[i] - mins[i]) for i in range(ncols)]
        wsum = sum(weights) or 1.0
        widths = [mins[i] + extra * weights[i] / wsum for i in range(ncols)]
        k = area_width / sum(widths)
        widths = [w * k for w in widths]

    table_rows = []
    for row in cell_words:
        out_row = []
        for ci, words in enumerate(row):
            out_row.append(wrap_words(words, font, size, widths[ci] - 2 * TABLE_CELL_PADDING))
        table_rows.append(out_row)

    return TableOp(table_rows, widths, size, leading, TABLE_CELL_PADDING, TABLE_ROW_PADDING)


def build_ops(blocks, font, area_width, area_height):
    """Строит плоский список элементов раскладки с отступами."""
    ops = []

    def add_spacer(h):
        if h <= 0:
            return
        if ops and isinstance(ops[-1], SpacerOp):
            ops[-1].height = max(ops[-1].height, h)
        else:
            ops.append(SpacerOp(h))

    heading_groups = []

    def add_heading(text, size, leading):
        words = words_with_style(inline_runs(text))
        lines = wrap_words(words, font, size, area_width)
        first = len(ops)
        for ln in lines:
            ops.append(LineOp(ln, size, leading))
        heading_groups.append((first, len(ops) - 1, leading))

    for kind, payload in blocks:
        if kind == "h1":
            add_spacer(4.0)
            size = H1_SIZE
            words = words_with_style(inline_runs(payload))
            lines = wrap_words(words, font, size, area_width)
            for ln in lines:
                w = line_width(ln, font, size)
                ops.append(LineOp(ln, size, size * 1.25, x=(area_width - w) / 2.0))
            heading_groups.append((len(ops) - len(lines), len(ops) - 1, size * 1.25))
            add_spacer(14.0)
        elif kind == "h2":
            add_spacer(12.0)
            add_heading(payload, H2_SIZE, H2_SIZE * 1.25)
            add_spacer(5.0)
        elif kind == "h3":
            add_spacer(8.0)
            add_heading(payload, H3_SIZE, H3_SIZE * 1.3)
            add_spacer(2.0)
        elif kind == "p":
            words = words_with_style(inline_runs(payload))
            for ln in wrap_words(words, font, BODY_SIZE, area_width):
                ops.append(LineOp(ln, BODY_SIZE, BODY_LEADING, color=BODY_TEXT_COLOR))
            add_spacer(5.0)
        elif kind == "quote":
            indent = 12.0
            words = words_with_style(inline_runs(payload))
            for ln in wrap_words(words, font, QUOTE_SIZE, area_width - indent):
                ops.append(LineOp(ln, QUOTE_SIZE, QUOTE_SIZE * LINE_RATIO, x=indent,
                                  color=BODY_TEXT_COLOR))
            add_spacer(5.0)
        elif kind == "ul":
            indent = 13.0
            for item in payload:
                words = words_with_style(inline_runs(item))
                lines = wrap_words(words, font, BODY_SIZE, area_width - indent)
                for idx, ln in enumerate(lines):
                    if idx == 0:
                        ops.append(
                            LineOp(ln, BODY_SIZE, BODY_LEADING, x=indent,
                                   marker="•", marker_x=7.0, color=BODY_TEXT_COLOR)
                        )
                    else:
                        ops.append(LineOp(ln, BODY_SIZE, BODY_LEADING, x=indent,
                                          color=BODY_TEXT_COLOR))
                add_spacer(1.5)
            add_spacer(3.5)
        elif kind == "ol":
            indent = 16.0
            for number, item in payload:
                words = words_with_style(inline_runs(item))
                lines = wrap_words(words, font, BODY_SIZE, area_width - indent)
                marker = f"{number}."
                for idx, ln in enumerate(lines):
                    if idx == 0:
                        ops.append(
                            LineOp(ln, BODY_SIZE, BODY_LEADING, x=indent,
                                   marker=marker, marker_x=indent - 4.0,
                                   color=BODY_TEXT_COLOR)
                        )
                    else:
                        ops.append(LineOp(ln, BODY_SIZE, BODY_LEADING, x=indent,
                                          color=BODY_TEXT_COLOR))
                add_spacer(1.5)
            add_spacer(3.5)
        elif kind == "table":
            add_spacer(2.0)
            ops.append(build_table(payload, font, area_width))
            add_spacer(7.0)

    # Заголовок не должен оставаться внизу страницы без начала следующего
    # блока: переносим его целиком вместе с нужной частью следующего блока.
    max_keep = area_height * 0.4
    for first, last, leading in heading_groups:
        nxt = None
        for j in range(last + 1, len(ops)):
            if not isinstance(ops[j], SpacerOp):
                nxt = ops[j]
                break
        if nxt is None:
            continue
        if isinstance(nxt, TableOp):
            keep = nxt.row_heights[0]
            if len(nxt.row_heights) > 1:
                keep += nxt.row_heights[1]
        else:
            keep = 2 * nxt.height
        keep = min(keep, max_keep)
        ops[first].keep_with = (last - first) * leading + keep

    return ops


def paginate(ops, area_height):
    """Раскладывает элементы по половинам листа. Возвращает список половин."""
    panels = []
    current = []
    y = 0.0
    for op in ops:
        h = op.height
        if isinstance(op, SpacerOp):
            if not current:
                continue
            current.append((op, y))
            y += h
            continue
        need = h + getattr(op, "keep_with", 0.0)
        if current and y + need > area_height:
            if isinstance(current[-1][0], SpacerOp):
                current.pop()
            panels.append(current)
            current = []
            y = 0.0
        current.append((op, y))
        y += h
    if current:
        panels.append(current)
    return panels


# --- Отрисовка ---


VERTICAL_CENTER = None  # вычисляется по шрифту


def text_cmds(font, x, baseline, size, text, bold, color):
    hex_text = "".join(f"{font.glyph_id(ch):04X}" for ch in text)
    stroke = size * (BOLD_STROKE_RATIO if bold else STROKE_RATIO)
    cmds = [rgb_op("rg", color), rgb_op("RG", color), f"{stroke:.3f} w"]
    cmds.append(
        f"BT /F1 {size:.2f} Tf 2 Tr {x:.2f} {baseline:.2f} Td <{hex_text}> Tj ET"
    )
    return cmds


def draw_line(cmds, op, x0, y_top, font):
    baseline = y_top - op.leading / 2.0 - VERTICAL_CENTER * op.size
    if op.marker:
        mw = measure_text(op.marker, font, op.size)
        cmds.extend(text_cmds(font, x0 + op.marker_x - mw, baseline, op.size,
                              op.marker, False, TEXT_COLOR))
    x = x0 + op.x
    space_w = measure_text(" ", font, op.size)
    for idx, (word, bold) in enumerate(op.words):
        if idx:
            x += space_w
        cmds.extend(text_cmds(font, x, baseline, op.size, word, bold, op.color))
        x += measure_text(word, font, op.size)


def draw_table(cmds, op, x0, y_top, font, x_right):
    y = y_top
    for r_idx, row in enumerate(op.rows):
        row_h = op.row_heights[r_idx]
        cx = x0
        for c_idx, cell in enumerate(row):
            cell_w = op.widths[c_idx]
            n_lines = len(cell)
            block_h = n_lines * op.leading
            line_y = y - op.row_padding - (row_h - 2 * op.row_padding - block_h) / 2.0
            for ln in cell:
                baseline = line_y - op.leading / 2.0 - VERTICAL_CENTER * op.size
                tx = cx + op.cell_padding
                space_w = measure_text(" ", font, op.size)
                for w_idx, (word, bold) in enumerate(ln):
                    if w_idx:
                        tx += space_w
                    cmds.extend(text_cmds(font, tx, baseline, op.size, word, bold, op.color))
                    tx += measure_text(word, font, op.size)
                line_y -= op.leading
            cx += cell_w
        y -= row_h
        if r_idx == 0 or r_idx == len(op.rows) - 1:
            ln_y = y - 0.5
            cmds.append(rgb_op("RG", TEXT_COLOR))
            cmds.append("0.6 w")
            cmds.append(f"{x0:.2f} {ln_y:.2f} m {x_right:.2f} {ln_y:.2f} l S")


def draw_panel(cmds, panel, panel_left, font):
    x0 = panel_left + PAGE_WIDTH * SIDE_MARGIN_RATIO / 2.0
    x1 = panel_left + PANEL_WIDTH - PAGE_WIDTH * SIDE_MARGIN_RATIO / 2.0
    y_top = PAGE_HEIGHT - PAGE_HEIGHT * TOP_MARGIN_RATIO
    for op, y in panel:
        if isinstance(op, SpacerOp):
            continue
        op_top = y_top - y
        if isinstance(op, LineOp):
            draw_line(cmds, op, x0, op_top, font)
        elif isinstance(op, TableOp):
            draw_table(cmds, op, x0, op_top, font, x1)


def collect_gids(panels, sheets):
    gids = set()
    for number in sorted({n for left, right, _ in sheets for n in (left, right)}):
        for ch in str(number):
            gids.add(FONT.glyph_id(ch))
        idx = number - 1
        if idx >= len(panels):
            continue
        for op, _ in panels[idx]:
            if isinstance(op, LineOp):
                texts = [w for w, _ in op.words]
                if op.marker:
                    texts.append(op.marker)
                for text in texts:
                    for ch in text:
                        gids.add(FONT.glyph_id(ch))
            elif isinstance(op, TableOp):
                for text in op.iter_text():
                    for ch in text:
                        gids.add(FONT.glyph_id(ch))
    return gids


def draw_page_number(cmds, number, panel_left, side, font):
    text = str(number)
    size = PAGE_NUMBER_SIZE
    width = measure_text(text, font, size)
    x0 = panel_left + PAGE_WIDTH * SIDE_MARGIN_RATIO / 2.0
    x1 = panel_left + PANEL_WIDTH - PAGE_WIDTH * SIDE_MARGIN_RATIO / 2.0
    if PAGE_NUMBER_CORNER == "left":
        x = x0
    elif PAGE_NUMBER_CORNER == "right":
        x = x1 - width
    elif PAGE_NUMBER_CORNER == "outer":
        x = x0 if side == 0 else x1 - width
    else:
        raise ValueError(f"Unknown PAGE_NUMBER_CORNER: {PAGE_NUMBER_CORNER!r}")
    cmds.extend(text_cmds(font, x, PAGE_NUMBER_Y, size, text, False, BODY_TEXT_COLOR))


FONT = None


def image_placement(img_width, img_height):
    if IMAGE_FIT == "stretch":
        return 0.0, 0.0, PAGE_WIDTH, PAGE_HEIGHT
    if IMAGE_FIT == "cover":
        scale = max(PAGE_WIDTH / img_width, PAGE_HEIGHT / img_height)
    elif IMAGE_FIT == "contain":
        scale = min(PAGE_WIDTH / img_width, PAGE_HEIGHT / img_height)
    else:
        raise ValueError(f"Unknown IMAGE_FIT: {IMAGE_FIT!r}")
    dw = img_width * scale
    dh = img_height * scale
    return (PAGE_WIDTH - dw) / 2.0, (PAGE_HEIGHT - dh) / 2.0, dw, dh


def layout(font, blocks):
    """Раскладывает правила по страницам (половинам листа)."""
    global VERTICAL_CENTER, FONT
    FONT = font
    VERTICAL_CENTER = (font.ascent + font.descent) / 2.0 / font.units_per_em

    area_width = PANEL_WIDTH - PAGE_WIDTH * SIDE_MARGIN_RATIO
    area_height = (
        PAGE_HEIGHT * (1.0 - TOP_MARGIN_RATIO - BOTTOM_MARGIN_RATIO)
        - PAGE_NUMBER_RESERVE
    )

    ops = build_ops(blocks, font, area_width, area_height)
    return paginate(ops, area_height)


def build_document(font, panels, sheets, output_path):
    """Собирает PDF из листов sheets: (левая страница, правая страница)."""
    global FONT
    FONT = font
    used_gids = collect_gids(panels, sheets)

    with open(IMAGE_FILE, "rb") as f:
        jpeg_data = f.read()
    img_width, img_height, components = read_jpeg_info(IMAGE_FILE)
    if components == 1:
        image_color_space, image_decode = "/DeviceGray", ""
    elif components == 3:
        image_color_space, image_decode = "/DeviceRGB", ""
    elif components == 4:
        image_color_space, image_decode = "/DeviceCMYK", " /Decode [1 0 1 0 1 0 1 0]"
    else:
        raise ValueError(f"Unsupported JPEG component count: {components}")

    objects = []

    def add_object(body):
        objects.append(body)
        return len(objects)

    catalog_id = add_object(b"")
    pages_id = add_object(b"")

    compressed_font = zlib.compress(font.data, 9)
    fontfile_id = add_object(
        f"<< /Length {len(compressed_font)} /Length1 {len(font.data)} "
        f"/Filter /FlateDecode >>\nstream\n".encode("ascii")
        + compressed_font
        + b"\nendstream"
    )

    ascent = round(font.ascent * 1000 / font.units_per_em)
    descent = round(font.descent * 1000 / font.units_per_em)
    bbox = [font.x_min, font.y_min, font.x_max, font.y_max]
    descriptor_id = add_object(
        (
            f"<< /Type /FontDescriptor /FontName /ArialMT /Flags 32 "
            f"/FontBBox [{bbox[0]} {bbox[1]} {bbox[2]} {bbox[3]}] "
            f"/ItalicAngle 0 /Ascent {ascent} /Descent {descent} "
            f"/CapHeight {ascent} /StemV 80 /FontFile2 {fontfile_id} 0 R >>"
        ).encode("ascii")
    )

    w_array = " ".join(
        f"{gid} [{round(font.width_units(gid), 2)}]" for gid in sorted(used_gids)
    )
    cidfont_id = add_object(
        (
            f"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /ArialMT "
            f"/CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> "
            f"/FontDescriptor {descriptor_id} 0 R /CIDToGIDMap /Identity "
            f"/DW 1000 /W [{w_array}] >>"
        ).encode("ascii")
    )
    type0_id = add_object(
        (
            f"<< /Type /Font /Subtype /Type0 /BaseFont /ArialMT "
            f"/Encoding /Identity-H /DescendantFonts [{cidfont_id} 0 R] >>"
        ).encode("ascii")
    )

    image_id = add_object(
        (
            f"<< /Type /XObject /Subtype /Image "
            f"/Width {img_width} /Height {img_height} "
            f"/ColorSpace {image_color_space} /BitsPerComponent 8 "
            f"/Filter /DCTDecode{image_decode} /Length {len(jpeg_data)} >>\nstream\n"
        ).encode("ascii")
        + jpeg_data
        + b"\nendstream"
    )

    img_x, img_y, img_w, img_h = image_placement(img_width, img_height)

    page_ids = []
    for left_no, right_no, _ in sheets:
        commands = []
        commands.append("q")
        commands.append(f"0 0 {PAGE_WIDTH:.2f} {PAGE_HEIGHT:.2f} re W n")
        if IMAGE_FIT == "contain":
            commands.append(rgb_op("rg", PAGE_BG_COLOR))
            commands.append(f"0 0 {PAGE_WIDTH:.2f} {PAGE_HEIGHT:.2f} re f")
        commands.append(
            f"{img_w:.2f} 0 0 {img_h:.2f} {img_x:.2f} {img_y:.2f} cm /RulesImage Do"
        )
        commands.append("Q")

        for side, page_no in enumerate((left_no, right_no)):
            panel_left = side * PANEL_WIDTH
            if page_no - 1 < len(panels):
                draw_panel(commands, panels[page_no - 1], panel_left, font)
            draw_page_number(commands, page_no, panel_left, side, font)

        content = "\n".join(commands).encode("ascii")
        compressed = zlib.compress(content, 9)
        content_id = add_object(
            f"<< /Length {len(compressed)} /Filter /FlateDecode >>\nstream\n".encode("ascii")
            + compressed
            + b"\nendstream"
        )
        page_id = add_object(
            (
                f"<< /Type /Page /Parent {pages_id} 0 R "
                f"/MediaBox [0 0 {PAGE_WIDTH} {PAGE_HEIGHT}] "
                f"/Resources << /Font << /F1 {type0_id} 0 R >> "
                f"/XObject << /RulesImage {image_id} 0 R >> >> "
                f"/Contents {content_id} 0 R >>"
            ).encode("ascii")
        )
        page_ids.append(page_id)

    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[catalog_id - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii")
    objects[pages_id - 1] = (
        f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>"
    ).encode("ascii")

    out = bytearray()
    out += b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"
    offsets = [0]
    for i, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode("ascii")
        out += body
        out += b"\nendobj\n"

    xref_pos = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode("ascii")
    out += b"0000000000 65535 f \n"
    for off in offsets[1:]:
        out += f"{off:010d} 00000 n \n".encode("ascii")

    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
        f"startxref\n{xref_pos}\n%%EOF\n"
    ).encode("ascii")

    with open(output_path, "wb") as f:
        f.write(out)

    return len(sheets)


def main():
    os.makedirs(BUILD_DIR, exist_ok=True)
    font = TrueTypeFont(FONT_PATH)
    with open(RULES_FILE, "r", encoding="utf-8") as f:
        blocks = parse_blocks(f.read())
    panels = layout(font, blocks)
    pages_needed = max(max(left, right) for left, right, _ in SHEETS)
    if len(panels) > pages_needed:
        raise ValueError(
            f"Правила не помещаются в {pages_needed} страниц: получилось "
            f"{len(panels)}. Обновите SHEETS или настройки кегля/полей."
        )
    for left_no, right_no, filename in SHEETS:
        output_path = os.path.join(BUILD_DIR, filename)
        build_document(font, panels, [(left_no, right_no, filename)], output_path)
        print(f"build/{filename}: страницы {left_no} | {right_no}")
    print(f"Страниц правил: {len(panels)}")


if __name__ == "__main__":
    main()
