import io
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT.parent / "648c0e58-6337-4e53-885a-7e902799429c.png"
OUTPUT = ROOT / "public" / "bg"

PAGE_COLOR = (14, 9, 7)
PATCH_COLOR = (17, 11, 8)
BORDER = 220

DESKTOP_RECTS = [
    ((50, 24, 252, 100), 58, 26),
    ((422, 90, 640, 226), 34, 14),
    ((664, 96, 1058, 389), 26, 10),
    ((1436, 28, 1642, 96), 26, 10),
    ((1146, 116, 1630, 472), 26, 10),
    ((1146, 504, 1630, 766), 26, 10),
    ((62, 621, 393, 686), 36, 15),
    ((44, 767, 393, 897), 36, 15),
    ((639, 646, 1078, 840), 30, 12),
    ((1312, 810, 1635, 901), 30, 12),
]

MOBILE_FEATHER = 32
MOBILE_PAD = 2 * MOBILE_FEATHER + 8
MOBILE_RECTS = [
    ((50, 24, 252, 100), MOBILE_PAD, MOBILE_FEATHER),
    ((422, 90, 640, 226), MOBILE_PAD, MOBILE_FEATHER),
    ((664, 96, 1058, 389), MOBILE_PAD, MOBILE_FEATHER),
    ((1436, 28, 1642, 96), MOBILE_PAD, MOBILE_FEATHER),
    ((1146, 116, 1630, 472), MOBILE_PAD, MOBILE_FEATHER),
    ((1146, 504, 1630, 766), MOBILE_PAD, MOBILE_FEATHER),
    ((62, 621, 393, 686), MOBILE_PAD, MOBILE_FEATHER),
    ((44, 767, 393, 897), MOBILE_PAD, MOBILE_FEATHER),
    ((639, 646, 1078, 840), MOBILE_PAD, MOBILE_FEATHER),
    ((1312, 810, 1635, 901), MOBILE_PAD, MOBILE_FEATHER),
]

DESKTOP_WIDTHS = [1672, 1280, 960]
MOBILE_CROP = (0, 0, 1180, 941)
MOBILE_WIDTH = 900
AVIF_QUALITIES = [52, 46, 40, 34, 28]
WEBP_QUALITIES = [80, 74, 68, 62, 56]


def pad_edge(image: Image.Image, border: int) -> Image.Image:
    pixels = np.pad(np.asarray(image), ((border, border), (border, border), (0, 0)), mode="edge")
    return Image.fromarray(pixels)


def patch_mask(width: int, height: int, feather: int) -> Image.Image:
    mask = Image.new("L", (width, height), 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle((feather, feather, width - feather, height - feather), radius=feather + 8, fill=255)
    return mask.filter(ImageFilter.GaussianBlur(feather))


def blackout_rects(image: Image.Image, rects) -> Image.Image:
    padded = pad_edge(image, BORDER)
    fill = Image.new("RGB", padded.size, PATCH_COLOR)
    for (x0, y0, x1, y1), pad, feather in rects:
        box = (x0 + BORDER - pad, y0 + BORDER - pad, x1 + BORDER + pad, y1 + BORDER + pad)
        mask = patch_mask(box[2] - box[0], box[3] - box[1], feather)
        padded.paste(fill.crop((0, 0, box[2] - box[0], box[3] - box[1])), box[:2], mask)
    pixels = np.asarray(padded)
    return Image.fromarray(pixels[BORDER : BORDER + image.height, BORDER : BORDER + image.width])


def encode(image: Image.Image, fmt: str, quality: int) -> bytes:
    buffer = io.BytesIO()
    if fmt == "avif":
        image.save(buffer, format="AVIF", quality=quality, speed=5)
    else:
        image.save(buffer, format="WEBP", quality=quality, method=6)
    return buffer.getvalue()


def encode_within(image: Image.Image, fmt: str, qualities: list[int], limit: int) -> bytes:
    data = b""
    for quality in qualities:
        data = encode(image, fmt, quality)
        if len(data) <= limit:
            break
    return data


def resize_to_width(image: Image.Image, width: int) -> Image.Image:
    height = round(image.height * width / image.width)
    return image.resize((width, height), Image.LANCZOS)


def smoothstep(value: float) -> float:
    clamped = min(1.0, max(0.0, value))
    return clamped * clamped * (3 - 2 * clamped)


def build_mask(width: int, height: int) -> Image.Image:
    mask = Image.new("L", (width, height), 0)
    pixels = mask.load()
    top_band = 110
    fade_start = int(height * 0.44)
    fade_end = int(height * 0.72)
    center_x, center_y = width * 0.73, height * 0.26
    radius_x, radius_y = width * 0.3, height * 0.31
    for y in range(height):
        bottom = smoothstep((y - fade_start) / (fade_end - fade_start)) * 255
        top = max(0.0, 1 - y / top_band) * 0.7 * 255
        for x in range(width):
            dx = (x - center_x) / radius_x
            dy = (y - center_y) / radius_y
            distance = math.sqrt(dx * dx + dy * dy)
            ellipse = (1 - distance * distance) ** 1.5 * 0.95 * 255 if distance < 1 else 0
            pixels[x, y] = int(max(bottom, top, ellipse))
    return mask


def build_desktop(source: Image.Image) -> None:
    scene = blackout_rects(source.convert("RGB"), DESKTOP_RECTS)
    for width in DESKTOP_WIDTHS:
        resized = resize_to_width(scene, width)
        limit = 180 * 1024
        avif = encode_within(resized, "avif", AVIF_QUALITIES, limit)
        webp = encode_within(resized, "webp", WEBP_QUALITIES, limit)
        (OUTPUT / f"scene-{width}.avif").write_bytes(avif)
        (OUTPUT / f"scene-{width}.webp").write_bytes(webp)
        print(f"scene-{width}: avif {len(avif) // 1024} KB, webp {len(webp) // 1024} KB")


def build_mobile(source: Image.Image) -> None:
    scene = blackout_rects(source.convert("RGB"), MOBILE_RECTS)
    cropped = scene.crop(MOBILE_CROP)
    resized = resize_to_width(cropped, MOBILE_WIDTH)
    mask = build_mask(resized.width, resized.height)
    dark = Image.new("RGB", resized.size, PAGE_COLOR)
    composed = Image.composite(dark, resized, mask)
    limit = 100 * 1024
    avif = encode_within(composed, "avif", AVIF_QUALITIES, limit)
    webp = encode_within(composed, "webp", WEBP_QUALITIES, limit)
    (OUTPUT / "scene-mobile.avif").write_bytes(avif)
    (OUTPUT / "scene-mobile.webp").write_bytes(webp)
    print(f"scene-mobile ({composed.width}x{composed.height}): avif {len(avif) // 1024} KB, webp {len(webp) // 1024} KB")


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    source = Image.open(SOURCE)
    build_desktop(source)
    build_mobile(source)


if __name__ == "__main__":
    main()
