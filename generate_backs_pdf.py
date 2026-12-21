import os
import struct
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

# --- Рубашка ---
IMAGE_FILE = "Soslovica_back.jpeg"
OUTPUT_FILE = "backs.pdf"  # сохраняется в build/

# Как вписывать изображение в карту:
# "stretch" — заполнить карту целиком (возможны небольшие искажения пропорций);
# "cover"   — заполнить карту с сохранением пропорций, лишнее обрезается;
# "contain" — вписать целиком с сохранением пропорций, по краям останется фон.
IMAGE_FIT = "stretch"
CARD_BG_COLOR = (1.0, 1.0, 1.0)  # фон карты для режима "contain"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BUILD_DIR = os.path.join(BASE_DIR, "build")


def read_jpeg_info(path):
    """Return (width, height, components) from a JPEG file."""
    with open(path, "rb") as f:
        data = f.read()

    i = 2
    sof_markers = {
        0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6,
        0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF,
    }
    while i < len(data) - 1:
        if data[i] != 0xFF:
            i += 1
            continue
        while i < len(data) and data[i] == 0xFF:
            i += 1
        if i >= len(data):
            break
        marker = data[i]
        i += 1

        if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
            continue
        if i + 2 > len(data):
            break
        segment_length = struct.unpack_from(">H", data, i)[0]

        if marker in sof_markers:
            if i + 8 > len(data):
                break
            height, width = struct.unpack_from(">HH", data, i + 3)
            components = data[i + 7]
            return width, height, components

        if marker == 0xDA:  # start of scan; no SOF found before it
            break
        i += segment_length

    raise ValueError(f"Cannot read JPEG dimensions from {path}")


def rgb_op(op, color):
    return f"{color[0]:.3f} {color[1]:.3f} {color[2]:.3f} {op}"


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
    with open(image_path, "rb") as f:
        jpeg_data = f.read()

    img_width, img_height, components = read_jpeg_info(image_path)
    if components == 1:
        color_space = "/DeviceGray"
        decode = ""
    elif components == 3:
        color_space = "/DeviceRGB"
        decode = ""
    elif components == 4:
        color_space = "/DeviceCMYK"
        decode = " /Decode [1 0 1 0 1 0 1 0]"
    else:
        raise ValueError(f"Unsupported JPEG component count: {components}")

    card_width = (PAGE_WIDTH - CARD_GAP * (COLS - 1)) / COLS
    card_height = (PAGE_HEIGHT - CARD_GAP * (ROWS - 1)) / ROWS

    commands = []
    # Белый фон листа (зазоры между картами остаются белыми).
    commands.append("1 1 1 rg")
    commands.append(f"0 0 {PAGE_WIDTH:.2f} {PAGE_HEIGHT:.2f} re f")

    for row in range(ROWS):
        for col in range(COLS):
            left = col * (card_width + CARD_GAP)
            top = PAGE_HEIGHT - row * (card_height + CARD_GAP)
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
                commands.append(rgb_op("rg", CARD_BG_COLOR))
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

    image_body = (
        f"<< /Type /XObject /Subtype /Image "
        f"/Width {img_width} /Height {img_height} "
        f"/ColorSpace {color_space} /BitsPerComponent 8 "
        f"/Filter /DCTDecode{decode} /Length {len(jpeg_data)} >>\nstream\n"
    ).encode("ascii") + jpeg_data + b"\nendstream"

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
