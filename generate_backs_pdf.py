import os
import zlib

from pdf_cmyk import (
    cmyk_image_object_body,
    cmyk_op,
    load_cmyk_image,
    rgb_to_cmyk,
)

# --- Размеры и сетка ---
PAGE_WIDTH = 1190.55   # A3 горизонтальный, пункты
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

# Зазор между картами (белый). 1 px = 0.75 pt (как в браузере/CSS).
GAP_PX = 0
PX_TO_PT = 0.75
CARD_GAP = GAP_PX * PX_TO_PT

# --- Рубашка ---
IMAGE_FILE = "Soslovica_back.jpeg"
OUTPUT_FILE = "backs.pdf"  # сохраняется в build/

# Как вписывать изображение в карту:
# "stretch" — заполнить карту целиком (возможны небольшие искажения пропорций);
# "cover"   — заполнить карту с сохранением пропорций, лишнее обрезается;
# "contain" — вписать целиком с сохранением пропорций, по краям останется фон.
IMAGE_FIT = "stretch"
CARD_BG_COLOR = rgb_to_cmyk((1.0, 1.0, 1.0))  # фон карты для режима "contain"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BUILD_DIR = os.path.join(BASE_DIR, "build")
CACHE_DIR = os.path.join(BUILD_DIR, ".image_cache")


def image_placement(left, bottom, card_width, card_height, img_width, img_height):
    """Return (x, y, draw_width, draw_height) for the selected fit mode."""
    if IMAGE_FIT == "stretch":
        return left, bottom, card_width, card_height

    if IMAGE_FIT == "cover":
        scale = max(card_width / img_width, card_height / img_height)
    elif IMAGE_FIT == "contain":
        scale = min(card_width / img_width, card_height / img_height)
    else:
        raise ValueError(f"Unknown IMAGE_FIT: {IMAGE_FIT!r}")

    draw_width = img_width * scale
    draw_height = img_height * scale
    x = left + (card_width - draw_width) / 2.0
    y = bottom + (card_height - draw_height) / 2.0
    return x, y, draw_width, draw_height


def build_pdf(output_path):
    image_path = os.path.join(BASE_DIR, IMAGE_FILE)
    img_width, img_height, image_data = load_cmyk_image(image_path, CACHE_DIR)
    image_body = cmyk_image_object_body(img_width, img_height, image_data)

    half_width = (PAGE_WIDTH - 2 * PAGE_MARGIN - HALF_GAP) / 2.0
    card_width = (
        half_width - CARD_GAP * (HALF_COLS - 1)
    ) / HALF_COLS
    card_height = (
        PAGE_HEIGHT - 2 * PAGE_MARGIN - CARD_GAP * (ROWS - 1)
    ) / ROWS

    commands = []
    # Белый фон листа в CMYK (зазоры между картами остаются белыми).
    commands.append("0 0 0 0 k")
    commands.append(f"0 0 {PAGE_WIDTH:.2f} {PAGE_HEIGHT:.2f} re f")

    for row in range(ROWS):
        for col in range(COLS):
            half_index = col // HALF_COLS
            col_in_half = col % HALF_COLS
            half_left = PAGE_MARGIN + half_index * (half_width + HALF_GAP)
            left = half_left + col_in_half * (card_width + CARD_GAP)
            top = PAGE_HEIGHT - PAGE_MARGIN - row * (card_height + CARD_GAP)
            bottom = top - card_height

            x, y, draw_width, draw_height = image_placement(
                left, bottom, card_width, card_height, img_width, img_height
            )

            commands.append("q")
            # Обрезаем всё строго по границам карты, чтобы не залезать в зазор.
            commands.append(
                f"{left:.2f} {bottom:.2f} {card_width:.2f} {card_height:.2f} re W n"
            )
            if IMAGE_FIT == "contain":
                commands.append(cmyk_op("k", CARD_BG_COLOR))
                commands.append(
                    f"{left:.2f} {bottom:.2f} {card_width:.2f} {card_height:.2f} re f"
                )
            commands.append(
                f"{draw_width:.2f} 0 0 {draw_height:.2f} {x:.2f} {y:.2f} cm "
                f"/BackImage Do"
            )
            commands.append("Q")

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
            f"/MediaBox [0 0 {PAGE_WIDTH} {PAGE_HEIGHT}] "
            f"/Resources << /XObject << /BackImage 5 0 R >> >> "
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
    output_path = os.path.join(BUILD_DIR, OUTPUT_FILE)
    build_pdf(output_path)
    print(f"build/{OUTPUT_FILE}: 1 page, {COLS * ROWS} card backs from {IMAGE_FILE}")


if __name__ == "__main__":
    main()
