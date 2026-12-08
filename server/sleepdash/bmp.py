"""2-bit BMP writer.

CrossPoint maps a palette of 0/85/170/255 straight onto the panel's four grey
levels without dithering (lib/GfxRenderer/Bitmap.cpp), so the sleep image is
written as a 2 bpp palette BMP: 480x800 is about 96 KB.
"""

import struct

from PIL import Image

LEVELS = (0, 85, 170, 255)
# Quantisation table: any 8-bit grey to the nearest native level.
_LUT = [min(range(4), key=lambda i: abs(LEVELS[i] - v)) for v in range(256)]


def quantize(img: Image.Image) -> Image.Image:
    """Snap an L-mode image to the four native levels (keeps mode L)."""
    return img.point([LEVELS[_LUT[v]] for v in range(256)])


def encode_2bpp(img: Image.Image) -> bytes:
    """Encode an L-mode image as a bottom-up 2 bpp BMP with a 4-entry grey palette."""
    if img.mode != "L":
        img = img.convert("L")
    w, h = img.size
    row_bytes = (w * 2 + 31) // 32 * 4
    # Palette index (0..3) per pixel; pad each row to a multiple of 4 pixels with white.
    pw = (w + 3) // 4 * 4
    if pw != w:
        padded = Image.new("L", (pw, h), 255)
        padded.paste(img, (0, 0))
        img = padded
    idx = img.point(_LUT).tobytes()
    data = bytearray(row_bytes * h)
    packed_w = pw // 4
    for y in range(h):
        row = idx[y * pw:(y + 1) * pw]
        packed = bytes(
            (a << 6) | (b << 4) | (c << 2) | d
            for a, b, c, d in zip(row[0::4], row[1::4], row[2::4], row[3::4])
        )
        out = (h - 1 - y) * row_bytes
        data[out:out + packed_w] = packed
    palette = b"".join(bytes((v, v, v, 0)) for v in LEVELS)
    header_size = 14 + 40 + len(palette)
    file_size = header_size + len(data)
    file_header = struct.pack("<2sIHHI", b"BM", file_size, 0, 0, header_size)
    info_header = struct.pack("<IiiHHIIiiII", 40, w, h, 1, 2, 0, len(data), 2835, 2835, 4, 4)
    return file_header + info_header + palette + bytes(data)
