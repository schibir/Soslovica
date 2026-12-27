import os
import struct
import zlib

from pdf_cmyk import (
    cmyk_image_object_body,
    cmyk_op,
    load_cmyk_image,
    rgb_to_cmyk,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BUILD_DIR = os.path.join(BASE_DIR, "build")
CACHE_DIR = os.path.join(BUILD_DIR, ".image_cache")
FONT_PATH = os.path.join(
    BASE_DIR, "fonts", "monomachus-1.0-prerelease.ttf", "Monomachus.ttf"
)
PAGE_WIDTH = 1190.55   # A3 горизонтальный, pt
PAGE_HEIGHT = 841.89
# Поля для резки: отступ от каждого края листа до сетки карт.
MM_TO_PT = 72.0 / 25.4
PAGE_MARGIN_MM = 7.0
PAGE_MARGIN = PAGE_MARGIN_MM * MM_TO_PT
# Зазор между двумя половинами листа (по 4 колонки карт в каждой), мм.
HALF_GAP_MM = 3.0
HALF_GAP = HALF_GAP_MM * MM_TO_PT
COLS = 8
ROWS = 4
HALF_COLS = COLS // 2
CARDS_PER_PAGE = COLS * ROWS  # 32
PAGES_PER_DOC = 3
WORDS_PER_DOC = CARDS_PER_PAGE * PAGES_PER_DOC  # 96

# Фоновые листы (title.pdf, route.pdf) остаются формата A4.
BACKGROUND_WIDTH = 595.28
BACKGROUND_HEIGHT = 841.89

# --- Настройки внешнего вида карт ---
# Зазор между картами (белый). 1 px = 0.75 pt (как в CSS/браузере).
GAP_PX = 1
PX_TO_PT = 0.75
CARD_GAP = GAP_PX * PX_TO_PT

# Цвет текста в CMYK (переведён из RGB (0.45, 0.06, 0.03)).
TEXT_COLOR = rgb_to_cmyk((0.45, 0.06, 0.03))
# Максимальный размер шрифта на карте, pt.
MAX_FONT_SIZE = 20.0
# Утолщение штрихов шрифта (доля от размера шрифта; 0 — без утолщения).
TEXT_STROKE_RATIO = 0.02
# Ширина безопасной зоны для текста как доля ширины карты.
# Рамка на картинках толстая, поэтому текст не должен доходить до краёв.
TEXT_AREA_WIDTH_RATIO = 0.8
# Дополнительный отступ внутри безопасной зоны, pt.
TEXT_PADDING = 2.0

# Пары: файл слов, картинка-шаблон карты, выходной PDF.
DOCUMENTS = [
    ("green.txt", "green.jpeg", "green.pdf"),
    ("yellow.txt", "yellow.jpeg", "yellow.pdf"),
    ("red.txt", "red.jpeg", "red.pdf"),
]

# Фоновые листы во всю страницу (без текста): картинка и выходной PDF.
# Ориентация A4 выбирается по картинке: альбомная для горизонтальной,
# портретная для вертикальной.
BACKGROUNDS = [
    ("title.jpeg", "title.pdf"),
    ("route.jpeg", "route.pdf"),
    ("Soslovica_back.jpeg", "title_box.pdf"),
]


class TrueTypeFont:
    def __init__(self, path):
        with open(path, "rb") as f:
            self.data = f.read()
        self.tables = {}
        num_tables = self._u16(4)
        for i in range(num_tables):
            off = 12 + i * 16
            tag = self.data[off:off + 4].decode("latin-1")
            table_off, table_len = struct.unpack_from(">II", self.data, off + 8)
            self.tables[tag] = (table_off, table_len)

        head_off = self.tables["head"][0]
        self.units_per_em = self._u16(head_off + 18)
        self.x_min, self.y_min, self.x_max, self.y_max = struct.unpack_from(
            ">hhhh", self.data, head_off + 36
        )
        self.index_to_loc_format = struct.unpack_from(">h", self.data, head_off + 50)[0]

        hhea_off = self.tables["hhea"][0]
        self.ascent, self.descent = struct.unpack_from(">hh", self.data, hhea_off + 4)
        self.num_h_metrics = self._u16(hhea_off + 34)

        self.cmap = self._parse_cmap()
        self._glyph_cache = {}
        hmtx_off = self.tables["hmtx"][0]
        self._advances = []
        for i in range(self.num_h_metrics):
            self._advances.append(self._u16(hmtx_off + i * 4))

    def _u16(self, off):
        return struct.unpack_from(">H", self.data, off)[0]

    def _parse_cmap(self):
        base = self.tables["cmap"][0]
        num_tables = self._u16(base + 2)
        best = None
        for i in range(num_tables):
            rec = base + 4 + i * 8
            platform_id, encoding_id, sub_off = struct.unpack_from(">HHI", self.data, rec)
            fmt = self._u16(base + sub_off)
            score = 0
            if platform_id == 3 and encoding_id == 10 and fmt == 12:
                score = 3
            elif platform_id == 3 and encoding_id == 1 and fmt == 4:
                score = 2
            elif platform_id == 0 and fmt in (4, 12):
                score = 1
            if score and (best is None or score > best[0]):
                best = (score, base + sub_off, fmt)
        if best is None:
            raise ValueError("No usable Unicode cmap found in font")

        _, off, fmt = best
        mapping = {}
        if fmt == 12:
            n_groups = struct.unpack_from(">I", self.data, off + 12)[0]
            for i in range(n_groups):
                start, end, start_gid = struct.unpack_from(">III", self.data, off + 16 + i * 12)
                for c in range(start, end + 1):
                    mapping[c] = start_gid + (c - start)
        else:  # format 4
            seg_count = self._u16(off + 6) // 2
            end_codes_off = off + 14
            start_codes_off = end_codes_off + 2 * seg_count + 2
            deltas_off = start_codes_off + 2 * seg_count
            range_offsets_off = deltas_off + 2 * seg_count
            for i in range(seg_count):
                end_code = self._u16(end_codes_off + 2 * i)
                start_code = self._u16(start_codes_off + 2 * i)
                delta = struct.unpack_from(">h", self.data, deltas_off + 2 * i)[0]
                range_offset = self._u16(range_offsets_off + 2 * i)
                if start_code == 0xFFFF:
                    continue
                for c in range(start_code, end_code + 1):
                    if range_offset == 0:
                        gid = (c + delta) & 0xFFFF
                    else:
                        addr = (
                            range_offsets_off
                            + 2 * i
                            + range_offset
                            + 2 * (c - start_code)
                        )
                        if addr + 2 > len(self.data):
                            continue
                        gid = self._u16(addr)
                        if gid != 0:
                            gid = (gid + delta) & 0xFFFF
                    if gid != 0:
                        mapping[c] = gid
        return mapping

    def glyph_id(self, ch):
        code = ord(ch)
        if code not in self._glyph_cache:
            gid = self.cmap.get(code, 0)
            if gid == 0:
                raise ValueError(f"Glyph not found for character {ch!r} (U+{code:04X})")
            self._glyph_cache[code] = gid
        return self._glyph_cache[code]

    def advance_width(self, gid):
        if gid < len(self._advances):
            return self._advances[gid]
        return self._advances[-1] if self._advances else self.units_per_em

    def width_units(self, gid):
        return self.advance_width(gid) * 1000.0 / self.units_per_em


def read_words(path, count):
    with open(path, "r", encoding="utf-8") as f:
        words = [line.strip() for line in f if line.strip()]
    if len(words) < count:
        raise ValueError(f"{path}: expected at least {count} words, found {len(words)}")
    return words[:count]


def build_pdf(words, font, image_path, output_path):
    """Build a PDF with 3 pages, each holding an 8x4 grid of cards on A3 landscape."""
    used_gids = set()
    word_gids = []
    for word in words:
        gids = [font.glyph_id(ch) for ch in word]
        used_gids.update(gids)
        word_gids.append(gids)

    bbox = [font.x_min, font.y_min, font.x_max, font.y_max]

    img_width, img_height, image_data = load_cmyk_image(image_path, CACHE_DIR)
    image_body = cmyk_image_object_body(img_width, img_height, image_data)

    # Object 1: Catalog, 2: Pages, 3: FontFile2, 4: FontDescriptor,
    # 5: CIDFont, 6: Type0 Font, 7: card image.
    objects = []

    def add_object(body):
        objects.append(body)
        return len(objects)

    catalog_id = add_object(b"")  # placeholder, filled later
    pages_id = add_object(b"")  # placeholder

    font_file = font.data
    compressed_font = zlib.compress(font_file, 9)
    font_file_body = (
        f"<< /Length {len(compressed_font)} /Length1 {len(font_file)} "
        f"/Filter /FlateDecode >>\nstream\n".encode("ascii")
        + compressed_font
        + b"\nendstream"
    )
    fontfile_id = add_object(font_file_body)

    ascent = round(font.ascent * 1000 / font.units_per_em)
    descent = round(font.descent * 1000 / font.units_per_em)

    descriptor_body = (
        f"<< /Type /FontDescriptor /FontName /ArialMT /Flags 32 "
        f"/FontBBox [{bbox[0]} {bbox[1]} {bbox[2]} {bbox[3]}] "
        f"/ItalicAngle 0 /Ascent {ascent} /Descent {descent} "
        f"/CapHeight {ascent} /StemV 80 /FontFile2 {fontfile_id} 0 R >>"
    ).encode("ascii")
    descriptor_id = add_object(descriptor_body)

    w_parts = []
    for gid in sorted(used_gids):
        w_parts.append(f"{gid} [{round(font.width_units(gid), 2)}]")
    w_array = " ".join(w_parts)

    cidfont_body = (
        f"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /ArialMT "
        f"/CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> "
        f"/FontDescriptor {descriptor_id} 0 R /CIDToGIDMap /Identity "
        f"/DW 1000 /W [{w_array}] >>"
    ).encode("ascii")
    cidfont_id = add_object(cidfont_body)

    type0_body = (
        f"<< /Type /Font /Subtype /Type0 /BaseFont /ArialMT "
        f"/Encoding /Identity-H /DescendantFonts [{cidfont_id} 0 R] >>"
    ).encode("ascii")
    type0_id = add_object(type0_body)

    image_id = add_object(image_body)

    # Карты заполняют две половины листа с полями PAGE_MARGIN; между картами
    # внутри половины — белый зазор CARD_GAP, между половинами — HALF_GAP.
    half_width = (PAGE_WIDTH - 2 * PAGE_MARGIN - HALF_GAP) / 2.0
    card_width = (
        half_width - CARD_GAP * (HALF_COLS - 1)
    ) / HALF_COLS
    card_height = (
        PAGE_HEIGHT - 2 * PAGE_MARGIN - CARD_GAP * (ROWS - 1)
    ) / ROWS
    max_font_size = MAX_FONT_SIZE
    vertical_center_factor = (font.ascent + font.descent) / 2.0 / font.units_per_em

    page_ids = []
    page_count = len(word_gids) // CARDS_PER_PAGE
    for page_index in range(page_count):
        start = page_index * CARDS_PER_PAGE
        page_words = word_gids[start:start + CARDS_PER_PAGE]

        commands = []
        # Белый фон листа в CMYK (зазоры между картами остаются белыми).
        commands.append("0 0 0 0 k")
        commands.append(f"0 0 {PAGE_WIDTH:.2f} {PAGE_HEIGHT:.2f} re f")

        for idx, gids in enumerate(page_words):
            row = idx // COLS
            col = idx % COLS
            half_index = col // HALF_COLS
            col_in_half = col % HALF_COLS
            half_left = PAGE_MARGIN + half_index * (half_width + HALF_GAP)
            card_left = half_left + col_in_half * (card_width + CARD_GAP)
            card_top = PAGE_HEIGHT - PAGE_MARGIN - row * (card_height + CARD_GAP)
            card_bottom = card_top - card_height
            center_x = card_left + card_width / 2.0
            center_y = card_bottom + card_height * 0.8

            # Картинка-шаблон карты, обрезанная строго по её границам.
            commands.append("q")
            commands.append(
                f"{card_left:.2f} {card_bottom:.2f} "
                f"{card_width:.2f} {card_height:.2f} re W n"
            )
            commands.append(
                f"{card_width:.2f} 0 0 {card_height:.2f} "
                f"{card_left:.2f} {card_bottom:.2f} cm /CardImage Do"
            )
            commands.append("Q")

            # Текст по центру безопасной зоны внутри рамки.
            text_units = sum(font.width_units(g) for g in gids)
            if text_units <= 0:
                continue
            available_width = card_width * TEXT_AREA_WIDTH_RATIO - 2 * TEXT_PADDING
            font_size = min(max_font_size, available_width * 1000.0 / text_units)
            text_width = text_units * font_size / 1000.0
            text_x = center_x - text_width / 2.0
            baseline_y = center_y - vertical_center_factor * font_size
            hex_text = "".join(f"{g:04X}" for g in gids)

            commands.append(cmyk_op("k", TEXT_COLOR))
            if TEXT_STROKE_RATIO > 0:
                stroke_width = font_size * TEXT_STROKE_RATIO
                commands.append(cmyk_op("K", TEXT_COLOR))
                commands.append(f"{stroke_width:.2f} w")
                text_mode = 2  # fill + stroke
            else:
                text_mode = 0  # fill only
            commands.append(
                f"BT /F1 {font_size:.2f} Tf {text_mode} Tr "
                f"{text_x:.2f} {baseline_y:.2f} Td "
                f"<{hex_text}> Tj ET"
            )

        content = "\n".join(commands).encode("ascii")
        compressed = zlib.compress(content, 9)
        content_body = (
            f"<< /Length {len(compressed)} /Filter /FlateDecode >>\nstream\n".encode("ascii")
            + compressed
            + b"\nendstream"
        )
        content_id = add_object(content_body)

        page_body = (
            f"<< /Type /Page /Parent {pages_id} 0 R "
            f"/MediaBox [0 0 {PAGE_WIDTH} {PAGE_HEIGHT}] "
            f"/Resources << /Font << /F1 {type0_id} 0 R >> "
            f"/XObject << /CardImage {image_id} 0 R >> >> "
            f"/Contents {content_id} 0 R >>"
        ).encode("ascii")
        page_id = add_object(page_body)
        page_ids.append(page_id)

    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[catalog_id - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii")
    objects[pages_id - 1] = (
        f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>"
    ).encode("ascii")

    # Serialize PDF with xref table.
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


def build_background_pdf(image_path, output_path):
    """Build a one-page PDF filled edge to edge with the given image."""
    img_width, img_height, image_data = load_cmyk_image(image_path, CACHE_DIR)
    image_body = cmyk_image_object_body(img_width, img_height, image_data)

    if img_width > img_height:
        page_width, page_height = max(BACKGROUND_WIDTH, BACKGROUND_HEIGHT), min(BACKGROUND_WIDTH, BACKGROUND_HEIGHT)
    else:
        page_width, page_height = min(BACKGROUND_WIDTH, BACKGROUND_HEIGHT), max(BACKGROUND_WIDTH, BACKGROUND_HEIGHT)

    commands = [
        "0 0 0 0 k",
        f"0 0 {page_width:.2f} {page_height:.2f} re f",
        "q",
        f"0 0 {page_width:.2f} {page_height:.2f} re W n",
        f"{page_width:.2f} 0 0 {page_height:.2f} 0 0 cm /BgImage Do",
        "Q",
    ]
    content = "\n".join(commands).encode("ascii")
    compressed = zlib.compress(content, 9)
    content_body = (
        f"<< /Length {len(compressed)} /Filter /FlateDecode >>\nstream\n".encode("ascii")
        + compressed
        + b"\nendstream"
    )

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            f"<< /Type /Page /Parent 2 0 R "
            f"/MediaBox [0 0 {page_width:.2f} {page_height:.2f}] "
            f"/Resources << /XObject << /BgImage 5 0 R >> >> "
            f"/Contents 4 0 R >>"
        ).encode("ascii"),
        content_body,
        image_body,
    ]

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
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_pos}\n%%EOF\n"
    ).encode("ascii")

    with open(output_path, "wb") as f:
        f.write(out)


def main():
    os.makedirs(BUILD_DIR, exist_ok=True)
    font = TrueTypeFont(FONT_PATH)
    for source_file, image_file, pdf_file in DOCUMENTS:
        words = read_words(os.path.join(BUILD_DIR, source_file), WORDS_PER_DOC)
        build_pdf(
            words,
            font,
            os.path.join(BASE_DIR, image_file),
            os.path.join(BUILD_DIR, pdf_file),
        )
        print(f"build/{pdf_file}: {len(words)} cards, {PAGES_PER_DOC} pages")
    for image_file, pdf_file in BACKGROUNDS:
        build_background_pdf(
            os.path.join(BASE_DIR, image_file),
            os.path.join(BUILD_DIR, pdf_file),
        )
        print(f"build/{pdf_file}: 1 page, background {image_file}")


if __name__ == "__main__":
    main()
