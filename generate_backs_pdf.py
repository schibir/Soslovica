import zlib

# --- Размеры и сетка ---
PAGE_WIDTH = 595.28   # A4, пункты
PAGE_HEIGHT = 841.89
COLS = 5
ROWS = 5

# Зазор между картами (белый). 1 px = 0.75 pt (как в браузере/CSS).
GAP_PX = 1
PX_TO_PT = 0.75
CARD_GAP = GAP_PX * PX_TO_PT

# --- Параметры рубашки ---
# Цвета задаются в RGB, значения от 0 до 1.
CARD_BG_COLOR = (0.08, 0.18, 0.42)        # основной фон рубашки (тёмно-синий)
BORDER_COLOR = (0.02, 0.05, 0.12)         # цвет внешней рамки карты
PATTERN_COLOR = (0.28, 0.45, 0.72)        # цвет узора-сетки
ACCENT_COLOR = (0.85, 0.76, 0.46)         # цвет внутренней рамки и медальона (золотистый)

BORDER_WIDTH = 2.5                        # толщина внешней рамки карты, pt
FRAME_MARGIN = 6.0                        # отступ внутренней рамки от края карты, pt
FRAME_WIDTH = 1.2                         # толщина внутренней рамки, pt
PATTERN_STEP = 13.0                       # шаг диагональной сетки узора, pt
PATTERN_LINE_WIDTH = 0.6                  # толщина линий узора, pt
MEDALLION_RADIUS = 30.0                   # радиус большого ромба в центре, pt
MEDALLION_INNER_SCALE = 0.68              # размер второго ромба относительно большого
MEDALLION_CENTER_SCALE = 0.32             # размер центрального ромба относительно большого
MEDALLION_LINE_WIDTH = 1.4                # толщина контура медальона, pt

OUTPUT_FILE = "backs.pdf"


def rgb_op(op, color):
    return f"{color[0]:.3f} {color[1]:.3f} {color[2]:.3f} {op}"


def diamond_path(cx, cy, r):
    return (
        f"{cx:.2f} {cy + r:.2f} m "
        f"{cx + r:.2f} {cy:.2f} l "
        f"{cx:.2f} {cy - r:.2f} l "
        f"{cx - r:.2f} {cy:.2f} l h"
    )


def draw_card_back(commands, left, bottom, width, height):
    right = left + width
    top = bottom + height
    cx = left + width / 2.0
    cy = bottom + height / 2.0

    # Фон карты.
    commands.append(rgb_op("rg", CARD_BG_COLOR))
    commands.append(f"{left:.2f} {bottom:.2f} {width:.2f} {height:.2f} re f")

    # Внешняя рамка карты (внутри её границ).
    inset = BORDER_WIDTH / 2.0
    commands.append(rgb_op("RG", BORDER_COLOR))
    commands.append(f"{BORDER_WIDTH:.2f} w")
    commands.append(
        f"{left + inset:.2f} {bottom + inset:.2f} "
        f"{width - 2 * inset:.2f} {height - 2 * inset:.2f} re S"
    )

    # Область внутри внутренней рамки.
    inner_x = left + FRAME_MARGIN
    inner_y = bottom + FRAME_MARGIN
    inner_w = width - 2 * FRAME_MARGIN
    inner_h = height - 2 * FRAME_MARGIN

    # Внутренняя рамка.
    frame_inset = FRAME_WIDTH / 2.0
    commands.append(rgb_op("RG", ACCENT_COLOR))
    commands.append(f"{FRAME_WIDTH:.2f} w")
    commands.append(
        f"{inner_x + frame_inset:.2f} {inner_y + frame_inset:.2f} "
        f"{inner_w - 2 * frame_inset:.2f} {inner_h - 2 * frame_inset:.2f} re S"
    )

    # Узор и медальон обрезаются по внутренней области.
    commands.append("q")
    commands.append(
        f"{inner_x + FRAME_WIDTH:.2f} {inner_y + FRAME_WIDTH:.2f} "
        f"{inner_w - 2 * FRAME_WIDTH:.2f} {inner_h - 2 * FRAME_WIDTH:.2f} re W n"
    )

    # Диагональная сетка (ромбы), как на классической рубашке карт.
    commands.append(rgb_op("RG", PATTERN_COLOR))
    commands.append(f"{PATTERN_LINE_WIDTH:.2f} w")
    inner_x0 = inner_x + FRAME_WIDTH
    inner_y0 = inner_y + FRAME_WIDTH
    inner_x1 = inner_x + inner_w - FRAME_WIDTH
    inner_y1 = inner_y + inner_h - FRAME_WIDTH
    span = inner_h + inner_w
    offset = -inner_h
    while offset <= span:
        # Линии под +45 градусов.
        x0 = inner_x0 + offset
        commands.append(
            f"{x0:.2f} {inner_y0:.2f} m {x0 + inner_h:.2f} {inner_y1:.2f} l S"
        )
        # Линии под -45 градусов.
        commands.append(
            f"{x0:.2f} {inner_y1:.2f} m {x0 + inner_h:.2f} {inner_y0:.2f} l S"
        )
        offset += PATTERN_STEP

    # Центральный медальон: залитый фоном большой ромб, затем контуры и центр.
    r1 = MEDALLION_RADIUS
    commands.append(rgb_op("rg", CARD_BG_COLOR))
    commands.append(rgb_op("RG", ACCENT_COLOR))
    commands.append(f"{MEDALLION_LINE_WIDTH:.2f} w")
    commands.append(diamond_path(cx, cy, r1) + " B")

    commands.append(diamond_path(cx, cy, r1 * MEDALLION_INNER_SCALE) + " S")
    commands.append(rgb_op("rg", ACCENT_COLOR))
    commands.append(diamond_path(cx, cy, r1 * MEDALLION_CENTER_SCALE) + " f")

    commands.append("Q")


def build_pdf(output_path):
    card_width = (PAGE_WIDTH - CARD_GAP * (COLS - 1)) / COLS
    card_height = (PAGE_HEIGHT - CARD_GAP * (ROWS - 1)) / ROWS

    commands = []
    # Белый фон листа.
    commands.append("1 1 1 rg")
    commands.append(f"0 0 {PAGE_WIDTH:.2f} {PAGE_HEIGHT:.2f} re f")

    for row in range(ROWS):
        for col in range(COLS):
            left = col * (card_width + CARD_GAP)
            top = PAGE_HEIGHT - row * (card_height + CARD_GAP)
            bottom = top - card_height
            draw_card_back(commands, left, bottom, card_width, card_height)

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
            f"/Resources << >> /Contents 4 0 R >>"
        ).encode("ascii"),
        content_body,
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
    build_pdf(OUTPUT_FILE)
    print(f"{OUTPUT_FILE}: 1 page, {COLS * ROWS} card backs")


if __name__ == "__main__":
    main()
