"""Generate assets/icon.png and assets/icon.ico for MeetIQ."""
from pathlib import Path
from PIL import Image, ImageDraw

ASSETS = Path(__file__).resolve().parent.parent / "assets"
ASSETS.mkdir(exist_ok=True)

RED = (220, 38, 38, 255)
WHITE = (255, 255, 255, 255)
TRANSPARENT = (0, 0, 0, 0)


def draw_icon(size: int) -> Image.Image:
    img = Image.new("RGBA", (size, size), TRANSPARENT)
    d = ImageDraw.Draw(img)

    pad = max(2, size // 16)
    d.ellipse([pad, pad, size - pad - 1, size - pad - 1], fill=RED)

    lw = max(1, size // 20)
    cx = size // 2

    # Microphone capsule: ellipse (top dome) + filled rectangle (body)
    mw = size // 7
    cap_top = size * 22 // 100
    cap_mid = size * 42 // 100
    cap_bot = size * 56 // 100
    d.ellipse([cx - mw, cap_top, cx + mw, cap_mid], fill=WHITE)
    d.rectangle([cx - mw, cap_mid - 2, cx + mw, cap_bot], fill=WHITE)

    # Pickup arc
    arc_r = mw + size // 10
    arc_top = cap_top + size // 12
    arc_bot = cap_bot + size // 8
    d.arc([cx - arc_r, arc_top, cx + arc_r, arc_bot], start=0, end=180, fill=WHITE, width=lw)

    # Vertical stand + horizontal base
    stand_top = arc_bot - size // 30
    stand_bot = stand_top + size // 7
    d.line([cx, stand_top, cx, stand_bot], fill=WHITE, width=lw)
    base_w = size // 4
    d.line([cx - base_w // 2, stand_bot, cx + base_w // 2, stand_bot], fill=WHITE, width=lw)

    return img


sizes = [16, 24, 32, 48, 64, 128, 256]
icons = [draw_icon(s) for s in sizes]

icons[-1].save(ASSETS / "icon.png")
print(f"Saved {ASSETS / 'icon.png'}")

icons[0].save(
    ASSETS / "icon.ico",
    format="ICO",
    sizes=[(s, s) for s in sizes],
    append_images=icons[1:],
)
print(f"Saved {ASSETS / 'icon.ico'}")
