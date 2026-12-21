"""Перевод изображений и цветов в CMYK без сторонних библиотек.

Все исходные картинки проекта — обычные RGB JPEG. Чтобы PDF собирались в
цветовом пространстве DeviceCMYK, здесь реализованы:

- декодер baseline JPEG (SOF0/SOF1, Хаффман, IDCT, YCbCr/RGB);
- перевод пикселей RGB -> CMYK (простая формула с вычитанием чёрного);
- упаковка CMYK-пикселей в zlib-поток для PDF-объекта /DeviceCMYK
  с фильтром /FlateDecode (с кэшем в build/.image_cache);
- хелперы для цветовых операторов PDF (k / K) и перевода RGB-констант
  оформления в CMYK.
"""

import hashlib
import math
import os
import struct
import zlib

ZIGZAG = (
    0, 1, 8, 16, 9, 2, 3, 10,
    17, 24, 32, 25, 18, 11, 4, 5,
    12, 19, 26, 33, 40, 48, 41, 34,
    27, 20, 13, 6, 7, 14, 21, 28,
    35, 42, 49, 56, 57, 50, 43, 36,
    29, 22, 15, 23, 30, 37, 44, 51,
    58, 59, 52, 45, 38, 31, 39, 46,
    53, 60, 61, 54, 47, 55, 62, 63,
)

# Матрица 1D IDCT: M[x][u] = 0.5 * c(u) * cos((2x+1)*u*pi/16)
_IDCT_M = tuple(
    tuple(
        0.5 * (1.0 / math.sqrt(2.0) if u == 0 else 1.0)
        * math.cos((2 * x + 1) * u * math.pi / 16.0)
        for u in range(8)
    )
    for x in range(8)
)


class _BitReader:
    __slots__ = ("data", "pos", "buf", "cnt")

    def __init__(self, data):
        self.data = data
        self.pos = 0
        self.buf = 0
        self.cnt = 0

    def bit(self):
        if self.cnt == 0:
            if self.pos >= len(self.data):
                return 0
            self.buf = self.data[self.pos]
            self.pos += 1
            self.cnt = 8
        self.cnt -= 1
        return (self.buf >> self.cnt) & 1

    def bits(self, count):
        value = 0
        for _ in range(count):
            value = (value << 1) | self.bit()
        return value

    def receive_extend(self, size):
        if size == 0:
            return 0
        value = self.bits(size)
        if value < (1 << (size - 1)):
            value -= (1 << size) - 1
        return value


def _decode_huffman(reader, table):
    code = 0
    for length in range(1, 17):
        code = (code << 1) | reader.bit()
        value = table.get((length, code))
        if value is not None:
            return value
    raise ValueError("Invalid JPEG Huffman code")


def _decode_block(reader, comp, qt, dc_table, ac_table):
    """Декодирует один 8x8 блок в массив коэффициентов (естественный порядок)."""
    coef = [0.0] * 64
    size = _decode_huffman(reader, dc_table)
    comp["pred"] += reader.receive_extend(size)
    coef[0] = comp["pred"] * qt[0]
    k = 1
    while k < 64:
        rs = _decode_huffman(reader, ac_table)
        run = rs >> 4
        size = rs & 15
        if size == 0:
            if run == 15:
                k += 16
                continue
            break
        k += run
        if k >= 64:
            break
        coef[ZIGZAG[k]] = reader.receive_extend(size) * qt[k]
        k += 1
    return coef


def _idct_put(coef, plane, stride, ox, oy):
    """Обратное ДКП 8x8 и запись пикселей (со смещением +128) в плоскость."""
    m = _IDCT_M
    rows = []
    for v in range(8):
        base = v * 8
        r = coef[base:base + 8]
        if not any(r):
            continue
        r0, r1, r2, r3, r4, r5, r6, r7 = r
        t = []
        for x in range(8):
            mx = m[x]
            t.append(
                mx[0] * r0 + mx[1] * r1 + mx[2] * r2 + mx[3] * r3
                + mx[4] * r4 + mx[5] * r5 + mx[6] * r6 + mx[7] * r7
            )
        rows.append((v, t))

    if not rows:
        for y in range(8):
            base = (oy + y) * stride + ox
            plane[base:base + 8] = b"\x80" * 8
        return

    for y in range(8):
        my = m[y]
        acc0 = acc1 = acc2 = acc3 = acc4 = acc5 = acc6 = acc7 = 0.0
        for v, t in rows:
            c = my[v]
            acc0 += c * t[0]
            acc1 += c * t[1]
            acc2 += c * t[2]
            acc3 += c * t[3]
            acc4 += c * t[4]
            acc5 += c * t[5]
            acc6 += c * t[6]
            acc7 += c * t[7]
        base = (oy + y) * stride + ox
        for x, acc in enumerate(
            (acc0, acc1, acc2, acc3, acc4, acc5, acc6, acc7)
        ):
            val = int(acc + 128.5)
            if val < 0:
                val = 0
            elif val > 255:
                val = 255
            plane[base + x] = val


def _split_scan(data, start):
    """Делит энтропийный поток скана на сегменты по RST-маркерам."""
    segments = []
    cur = bytearray()
    i = start
    n = len(data)
    while i < n:
        b = data[i]
        if b != 0xFF:
            cur.append(b)
            i += 1
            continue
        j = i + 1
        while j < n and data[j] == 0xFF:
            j += 1
        if j >= n:
            break
        marker = data[j]
        if marker == 0x00:
            cur.append(0xFF)
            i = j + 1
            continue
        if 0xD0 <= marker <= 0xD7:
            segments.append(bytes(cur))
            cur = bytearray()
            i = j + 1
            continue
        break
    segments.append(bytes(cur))
    return segments


class _Jpeg:
    def __init__(self, data):
        self.data = data
        self.quant = {}
        self.huffman = {}
        self.restart_interval = 0
        self.components = []
        self.width = 0
        self.height = 0
        self.adobe_transform = None
        self._parse()

    def _u16(self, off):
        return struct.unpack_from(">H", self.data, off)[0]

    def _parse(self):
        data = self.data
        i = 2
        n = len(data)
        while i < n:
            if data[i] != 0xFF:
                i += 1
                continue
            while i < n and data[i] == 0xFF:
                i += 1
            if i >= n:
                break
            marker = data[i]
            i += 1
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                continue
            if marker == 0xD9:
                break
            seg_len = self._u16(i)
            if seg_len < 2:
                raise ValueError("Corrupt JPEG segment")
            off = i + 2
            seg_end = i + seg_len
            if marker == 0xDB:
                self._parse_dqt(off, seg_end)
            elif marker == 0xC4:
                self._parse_dht(off, seg_end)
            elif marker == 0xDD:
                self.restart_interval = self._u16(off)
            elif marker in (0xC0, 0xC1):
                self._parse_sof(off)
            elif marker == 0xEE:
                if data[off:off + 5] == b"Adobe" and off + 12 <= seg_end:
                    self.adobe_transform = data[off + 11]
            elif marker == 0xDA:
                self._parse_sos(off)
                self._decode_scan(seg_end)
                break
            i = seg_end

        if not self.width or not self.height or not self.components:
            raise ValueError("Unsupported JPEG: no baseline frame found")

    def _parse_dqt(self, off, end):
        while off < end:
            pq = self.data[off] >> 4
            tq = self.data[off] & 15
            off += 1
            if pq == 0:
                vals = list(self.data[off:off + 64])
                off += 64
            else:
                vals = [self._u16(off + 2 * k) for k in range(64)]
                off += 128
            qt = [0] * 64
            for k in range(64):
                qt[ZIGZAG[k]] = vals[k]
            self.quant[tq] = qt

    def _parse_dht(self, off, end):
        data = self.data
        while off < end:
            tc = data[off] >> 4
            th = data[off] & 15
            off += 1
            counts = data[off:off + 16]
            off += 16
            table = {}
            code = 0
            for length in range(1, 17):
                for _ in range(counts[length - 1]):
                    table[(length, code)] = data[off]
                    off += 1
                    code += 1
                code <<= 1
            self.huffman[(tc, th)] = table

    def _parse_sof(self, off):
        data = self.data
        height, width = struct.unpack_from(">HH", data, off + 1)
        ncomp = data[off + 5]
        off += 6
        comps = []
        for _ in range(ncomp):
            cid = data[off]
            sampling = data[off + 1]
            tq = data[off + 2]
            off += 3
            comps.append({
                "id": cid,
                "h": sampling >> 4,
                "v": sampling & 15,
                "tq": tq,
                "td": 0,
                "ta": 0,
            })
        self.width = width
        self.height = height
        self.components = comps

    def _parse_sos(self, off):
        data = self.data
        ncomp = data[off]
        off += 1
        by_id = {c["id"]: c for c in self.components}
        for _ in range(ncomp):
            cid = data[off]
            tables = data[off + 1]
            off += 2
            comp = by_id[cid]
            comp["td"] = tables >> 4
            comp["ta"] = tables & 15

    def _decode_scan(self, scan_start):
        comps = self.components
        hmax = max(c["h"] for c in comps)
        vmax = max(c["v"] for c in comps)
        mcus_x = (self.width + 8 * hmax - 1) // (8 * hmax)
        mcus_y = (self.height + 8 * vmax - 1) // (8 * vmax)
        for c in comps:
            c["bw"] = mcus_x * c["h"]
            c["bh"] = mcus_y * c["v"]
            c["stride"] = c["bw"] * 8
            c["plane"] = bytearray(c["stride"] * c["bh"] * 8)

        segments = _split_scan(self.data, scan_start)
        mcus_total = mcus_x * mcus_y
        ri = self.restart_interval
        mcu_index = 0
        for seg in segments:
            if mcu_index >= mcus_total:
                break
            reader = _BitReader(seg)
            for c in comps:
                c["pred"] = 0
            end_mcu = min(mcus_total, mcu_index + ri) if ri else mcus_total
            while mcu_index < end_mcu:
                my, mx = divmod(mcu_index, mcus_x)
                for c in comps:
                    qt = self.quant[c["tq"]]
                    dc_table = self.huffman[(0, c["td"])]
                    ac_table = self.huffman[(1, c["ta"])]
                    for bv in range(c["v"]):
                        for bh in range(c["h"]):
                            bx = mx * c["h"] + bh
                            by = my * c["v"] + bv
                            coef = _decode_block(reader, c, qt, dc_table, ac_table)
                            _idct_put(coef, c["plane"], c["stride"], bx * 8, by * 8)
                mcu_index += 1
        self.hmax = hmax
        self.vmax = vmax

    def to_cmyk(self):
        """Возвращает (width, height, bytes) — пиксели CMYK по 4 байта."""
        w, h = self.width, self.height
        comps = self.components
        ncomp = len(comps)
        if ncomp not in (1, 3):
            raise ValueError(f"Unsupported JPEG component count: {ncomp}")

        hmax = self.hmax
        vmax = self.vmax
        for c in comps:
            c["xs"] = [(x * c["h"]) // hmax for x in range(w)]

        out = bytearray(w * h * 4)
        pos = 0

        if ncomp == 1:
            c = comps[0]
            plane = c["plane"]
            stride = c["stride"]
            xs = c["xs"]
            for y in range(h):
                row = plane[((y * c["v"]) // vmax) * stride:][:stride]
                for x in range(w):
                    v = row[xs[x]]
                    if v == 255:
                        out[pos] = out[pos + 1] = out[pos + 2] = 0
                        out[pos + 3] = 255
                    else:
                        out[pos] = out[pos + 1] = out[pos + 2] = 0
                        out[pos + 3] = 255 - v
                    pos += 4
            return w, h, bytes(out)

        c0, c1, c2 = comps
        p0, p1, p2 = c0["plane"], c1["plane"], c2["plane"]
        s0, s1, s2 = c0["stride"], c1["stride"], c2["stride"]
        x0, x1, x2 = c0["xs"], c1["xs"], c2["xs"]
        v0, v1, v2 = c0["v"], c1["v"], c2["v"]
        rgb_direct = self.adobe_transform == 0

        for y in range(h):
            off0 = ((y * v0) // vmax) * s0
            off1 = ((y * v1) // vmax) * s1
            off2 = ((y * v2) // vmax) * s2
            for x in range(w):
                if rgb_direct:
                    r = p0[off0 + x0[x]]
                    g = p1[off1 + x1[x]]
                    b = p2[off2 + x2[x]]
                else:
                    yy = p0[off0 + x0[x]]
                    cb = p1[off1 + x1[x]] - 128
                    cr = p2[off2 + x2[x]] - 128
                    r = yy + 1.402 * cr
                    g = yy - 0.344136 * cb - 0.714136 * cr
                    b = yy + 1.772 * cb
                    if r < 0.0:
                        r = 0
                    elif r > 255.0:
                        r = 255
                    if g < 0.0:
                        g = 0
                    elif g > 255.0:
                        g = 255
                    if b < 0.0:
                        b = 0
                    elif b > 255.0:
                        b = 255
                    r = int(r)
                    g = int(g)
                    b = int(b)

                ci = 255 - r
                mi = 255 - g
                yi = 255 - b
                ki = ci
                if mi < ki:
                    ki = mi
                if yi < ki:
                    ki = yi
                if ki >= 255:
                    out[pos] = 0
                    out[pos + 1] = 0
                    out[pos + 2] = 0
                    out[pos + 3] = 255
                else:
                    den = 255 - ki
                    out[pos] = (ci - ki) * 255 // den
                    out[pos + 1] = (mi - ki) * 255 // den
                    out[pos + 2] = (yi - ki) * 255 // den
                    out[pos + 3] = ki
                pos += 4
        return w, h, bytes(out)


def decode_cmyk_jpeg(path):
    """Декодирует baseline JPEG и возвращает (width, height, raw_cmyk_bytes)."""
    with open(path, "rb") as f:
        data = f.read()
    return _Jpeg(data).to_cmyk()


def load_cmyk_image(path, cache_dir=None):
    """Возвращает (width, height, compressed_data) для PDF.

    compressed_data — zlib-поток сырых CMYK-пикселей (4 байта на пиксель);
    при заданном cache_dir результат кэшируется в cache_dir по SHA-1 файла.
    """
    with open(path, "rb") as f:
        data = f.read()

    cache_path = None
    if cache_dir:
        key = hashlib.sha1(data).hexdigest()
        cache_path = os.path.join(cache_dir, key + ".cmyk.z")
        if os.path.exists(cache_path):
            try:
                with open(cache_path, "rb") as cf:
                    blob = cf.read()
                width, height = struct.unpack_from(">II", blob, 0)
                return width, height, blob[8:]
            except (OSError, struct.error):
                pass

    width, height, raw = _Jpeg(data).to_cmyk()
    compressed = zlib.compress(raw, 9)
    if cache_path:
        os.makedirs(cache_dir, exist_ok=True)
        tmp_path = cache_path + ".tmp"
        with open(tmp_path, "wb") as cf:
            cf.write(struct.pack(">II", width, height))
            cf.write(compressed)
        os.replace(tmp_path, cache_path)
    return width, height, compressed


def rgb_to_cmyk(color):
    """Переводит цвет RGB (0..1) в CMYK (0..1) вычитанием чёрного."""
    r, g, b = color
    ci, mi, yi = 1.0 - r, 1.0 - g, 1.0 - b
    ki = min(ci, mi, yi)
    if ki >= 1.0:
        return 0.0, 0.0, 0.0, 1.0
    den = 1.0 - ki
    return (
        (ci - ki) / den,
        (mi - ki) / den,
        (yi - ki) / den,
        ki,
    )


def cmyk_op(op, color):
    """PDF-оператор цвета CMYK: k (fill) или K (stroke)."""
    return (
        f"{color[0]:.3f} {color[1]:.3f} {color[2]:.3f} {color[3]:.3f} {op}"
    )


def cmyk_image_object_body(width, height, compressed):
    """Тело PDF-объекта изображения DeviceCMYK с фильтром FlateDecode."""
    return (
        f"<< /Type /XObject /Subtype /Image "
        f"/Width {width} /Height {height} "
        f"/ColorSpace /DeviceCMYK /BitsPerComponent 8 "
        f"/Filter /FlateDecode /Length {len(compressed)} >>\nstream\n"
    ).encode("ascii") + compressed + b"\nendstream"
