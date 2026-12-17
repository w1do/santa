import io
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT.parent / "648c0e58-6337-4e53-885a-7e902799429c.png"
OUTPUT = ROOT / "public" / "bg"

UI_RECTS = [
    (50, 24, 252, 100),
    (422, 90, 640, 226),
    (664, 96, 1058, 389),
    (1436, 28, 1642, 96),
    (1146, 116, 1630, 472),
    (1146, 504, 1630, 766),
    (62, 621, 393, 686),
    (44, 767, 393, 897),
    (639, 682, 1078, 828),
    (1312, 810, 1635, 901),
]

DESKTOP_WIDTHS = [1672, 1280, 960]
MOBILE_CROP = (0, 0, 1180, 941)
MOBILE_WIDTH = 900
AVIF_QUALITIES = [52, 46, 40, 34, 28]
WEBP_QUALITIES = [80, 74, 68, 62, 56]


def clean_scene(source: Image.Image) -> Image.Image:
    scene = source.convert("RGB")
    blurred = scene.filter(ImageFilter.GaussianBlur(36))
    dimmed = ImageEnhance.Brightness(blurred).enhance(0.42)
    for x0, y0, x1, y1 in UI_RECTS:
        pad = 12
        box = (max(0, x0 - pad), max(0, y0 - pad), min(scene.width, x1 + pad), min(scene.height, y1 + pad))
        mask = Image.new("L", (box[2] - box[0], box[3] - box[1]), 0)
        draw = ImageDraw.Draw(mask)
        draw.rounded_rectangle((pad, pad, box[2] - box[0] - pad, box[3] - box[1] - pad), radius=26, fill=255)
        mask = mask.filter(ImageFilter.GaussianBlur(9))
        scene.paste(dimmed.crop(box), box[:2], mask)
    return scene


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


def build_desktop(scene: Image.Image) -> None:
    for width in DESKTOP_WIDTHS:
        resized = resize_to_width(scene, width)
        limit = 180 * 1024
        avif = encode_within(resized, "avif", AVIF_QUALITIES, limit)
        webp = encode_within(resized, "webp", WEBP_QUALITIES, limit)
        (OUTPUT / f"scene-{width}.avif").write_bytes(avif)
        (OUTPUT / f"scene-{width}.webp").write_bytes(webp)
        print(f"scene-{width}: avif {len(avif) // 1024} KB, webp {len(webp) // 1024} KB")


def build_mobile(scene: Image.Image) -> None:
    cropped = scene.crop(MOBILE_CROP)
    resized = resize_to_width(cropped, MOBILE_WIDTH)
    limit = 100 * 1024
    avif = encode_within(resized, "avif", AVIF_QUALITIES, limit)
    webp = encode_within(resized, "webp", WEBP_QUALITIES, limit)
    (OUTPUT / "scene-mobile.avif").write_bytes(avif)
    (OUTPUT / "scene-mobile.webp").write_bytes(webp)
    print(f"scene-mobile ({resized.width}x{resized.height}): avif {len(avif) // 1024} KB, webp {len(webp) // 1024} KB")


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    source = Image.open(SOURCE)
    scene = clean_scene(source)
    build_desktop(scene)
    build_mobile(scene)


if __name__ == "__main__":
    main()
