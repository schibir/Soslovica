import os
import struct
import zlib

FONT_PATH = r"C:\Windows\Fonts\arial.ttf"
PAGE_WIDTH = 595.28
PAGE_HEIGHT = 841.89
MARGIN = 28.35  # 1 cm
COLS = 5
ROWS = 5
WORDS_PER_PAGE = COLS * ROWS  # 25
PAGES_PER_DOC = 5
WORDS_PER_DOC = WORDS_PER_PAGE * PAGES_PER_DOC  # 125

DOCUMENTS = [
    ("green.txt", "green.pdf"),
    ("yellow.txt", "yellow.pdf"),
    ("red.txt", "red.pdf"),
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


def pdf_escape_text(s):
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_pdf(words, font, output_path):
    """Build a PDF with 5 pages, each holding a 5x5 grid of words."""
    # Collect all glyph ids and widths used in the document.
    used_gids = set()
    word_gids = []
    for word in words:
        gids = [font.glyph_id(ch) for ch in word]
        used_gids.update(gids)
        word_gids.append(gids)

    bbox = [font.x_min, font.y_min, font.x_max, font.y_max]

    # Object 1: Catalog, 2: Pages, 3: Type0 Font, 4: CIDFont,
    # 5: FontDescriptor, 6: FontFile2.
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

    # Layout geometry.
    grid_width = PAGE_WIDTH - 2 * MARGIN
    grid_height = PAGE_HEIGHT - 2 * MARGIN
    tile_width = grid_width / COLS
    tile_height = grid_height / ROWS
    max_font_size = 18.0
    padding = 5.0
    vertical_center_factor = (font.ascent + font.descent) / 2.0 / font.units_per_em

    page_ids = []
    page_count = len(word_gids) // WORDS_PER_PAGE
    for page_index in range(page_count):
        start = page_index * WORDS_PER_PAGE
        page_words = word_gids[start:start + WORDS_PER_PAGE]

        commands = []
        commands.append("0 G 0.5 w")
        # Draw the 5x5 grid.
        for c in range(COLS + 1):
            x = MARGIN + c * tile_width
            commands.append(f"{x:.2f} {MARGIN:.2f} m {x:.2f} {PAGE_HEIGHT - MARGIN:.2f} l S")
        for r in range(ROWS + 1):
            y = MARGIN + r * tile_height
            commands.append(f"{MARGIN:.2f} {y:.2f} m {PAGE_WIDTH - MARGIN:.2f} {y:.2f} l S")

        commands.append("0 g")
        for idx, gids in enumerate(page_words):
            row = idx // COLS
            col = idx % COLS
            text_units = sum(font.width_units(g) for g in gids)
            if text_units <= 0:
                continue
            available_width = tile_width - 2 * padding
            font_size = min(max_font_size, available_width * 1000.0 / text_units)

            text_width = text_units * font_size / 1000.0
            tile_center_x = MARGIN + col * tile_width + tile_width / 2.0
            tile_top_y = PAGE_HEIGHT - MARGIN - row * tile_height
            tile_center_y = tile_top_y - tile_height / 2.0

            text_x = tile_center_x - text_width / 2.0
            baseline_y = tile_center_y - vertical_center_factor * font_size

            hex_text = "".join(f"{g:04X}" for g in gids)
            commands.append(
                f"BT /F1 {font_size:.2f} Tf {text_x:.2f} {baseline_y:.2f} Td "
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
            f"/Resources << /Font << /F1 {type0_id} 0 R >> >> "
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


def main():
    font = TrueTypeFont(FONT_PATH)
    for source_file, pdf_file in DOCUMENTS:
        words = read_words(source_file, WORDS_PER_DOC)
        build_pdf(words, font, pdf_file)
        print(f"{pdf_file}: {len(words)} words, {PAGES_PER_DOC} pages")


if __name__ == "__main__":
    main()
