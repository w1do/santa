import io
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT.parent / "648c0e58-6337-4e53-885a-7e902799429c.png"
OUTPUT = ROOT / "public" / "bg"

PAGE_COLOR = (14, 9, 7)
PATCH_COLOR = (17, 11, 8)
BORDER = 220

RECTS = [
    ((44, 18, 258, 106), 4),
    ((422, 90, 640, 226), 3),
    ((664, 96, 1058, 389), 4),
    ((1436, 28, 1642, 96), 3),
    ((1146, 116, 1630, 472), 4),
    ((1146, 504, 1630, 766), 4),
    ((62, 621, 393, 686), 4),
    ((44, 767, 393, 897), 4),
    ((639, 646, 1078, 840), 3),
    ((1312, 810, 1635, 901), 4),
]
CARD_RADIUS = 26

DESKTOP_WIDTHS = [1672, 1280, 960]
MOBILE_CROP = (0, 0, 1180, 941)
MOBILE_WIDTH = 900
AVIF_QUALITIES = [52, 46, 40, 34, 28]
WEBP_QUALITIES = [80, 74, 68, 62, 56]


def pad_edge(image: Image.Image, border: int) -> Image.Image:
    pixels = np.pad(np.asarray(image), ((border, border), (border, border), (0, 0)), mode="edge")
    return Image.fromarray(pixels)


def blackout_rects(image: Image.Image, rects, fill: Image.Image | None = None) -> Image.Image:
    padded = pad_edge(image, BORDER)
    padded_fill = pad_edge(fill, BORDER) if fill is not None else None
    for (x0, y0, x1, y1), feather in rects:
        grow = feather * 3
        box = (x0 + BORDER - grow, y0 + BORDER - grow, x1 + BORDER + grow, y1 + BORDER + grow)
        mask = Image.new("L", (box[2] - box[0], box[3] - box[1]), 0)
        draw = ImageDraw.Draw(mask)
        draw.rounded_rectangle((grow, grow, box[2] - box[0] - grow, box[3] - box[1] - grow), radius=CARD_RADIUS, fill=255)
        mask = mask.filter(ImageFilter.GaussianBlur(feather))
        if padded_fill is None:
            patch = Image.new("RGB", (box[2] - box[0], box[3] - box[1]), PATCH_COLOR)
        else:
            patch = padded_fill.crop(box)
        padded.paste(patch, box[:2], mask)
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
    top_band = 96
    top_veil_end = int(height * 0.52)
    fade_start = int(height * 0.72)
    fade_end = int(height * 0.88)
    left_veil_start = int(height * 0.58)
    left_veil_end = int(height * 0.68)
    for y in range(height):
        top = max(0.0, 1 - y / top_band) * 0.55
        top_right = max(0.0, 1 - y / top_veil_end) * 0.85
        bottom = smoothstep((y - fade_start) / (fade_end - fade_start)) * 0.98
        left_vertical = smoothstep((y - left_veil_start) / (left_veil_end - left_veil_start)) * 0.92
        for x in range(width):
            right_factor = smoothstep((x - width * 0.24) / (width * 0.14))
            left_factor = max(0.0, 1 - max(0.0, x - width * 0.34) / (width * 0.1))
            edge_factor = max(0.0, 1 - x / (width * 0.05)) * 0.3 + max(0.0, 1 - (width - x) / (width * 0.05)) * 0.3
            value = max(top, top_right * right_factor, bottom, left_vertical * left_factor, edge_factor * min(1.0, y / (height * 0.25)))
            pixels[x, y] = int(min(1.0, value) * 255)
    return mask


def build_desktop(source: Image.Image) -> None:
    scene = blackout_rects(source.convert("RGB"), RECTS)
    for width in DESKTOP_WIDTHS:
        resized = resize_to_width(scene, width)
        limit = 180 * 1024
        avif = encode_within(resized, "avif", AVIF_QUALITIES, limit)
        webp = encode_within(resized, "webp", WEBP_QUALITIES, limit)
        (OUTPUT / f"scene-{width}.avif").write_bytes(avif)
        (OUTPUT / f"scene-{width}.webp").write_bytes(webp)
        print(f"scene-{width}: avif {len(avif) // 1024} KB, webp {len(webp) // 1024} KB")


def build_mobile(source: Image.Image) -> None:
    base = source.convert("RGB")
    fill = ImageEnhance.Brightness(base.filter(ImageFilter.GaussianBlur(140))).enhance(0.6)
    scene = blackout_rects(base, RECTS, fill)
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
