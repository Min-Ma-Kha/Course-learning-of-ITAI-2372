"""Create stand-in product photos and a logo so the demo runs before you have real ones.

  python demo/make_placeholders.py

Replace demo/photos/photo-1.jpg ... photo-3.jpg and demo/logo.png with your own
files (same names) to see your product in the demo video.
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent


def _font(size):
    for p in ("C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        if Path(p).is_file():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size)


def photo(path, top, bottom, label, boot_at):
    w, h = 1800, 1200
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    for y in range(h):   # vertical gradient background
        t = y / h
        d.line([(0, y), (w, y)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    x, y = boot_at
    # a simple boot shape: shaft, foot and sole
    d.rounded_rectangle([x, y, x + 260, y + 420], 40, fill=(96, 62, 36))
    d.rounded_rectangle([x, y + 300, x + 520, y + 470], 60, fill=(104, 68, 40))
    d.rectangle([x - 10, y + 450, x + 540, y + 510], fill=(28, 24, 20))
    for i in range(6):   # laces
        d.line([(x + 60, y + 60 + i * 50), (x + 200, y + 60 + i * 50)], fill=(210, 190, 150), width=8)
    d.text((40, h - 70), label, font=_font(36), fill=(255, 255, 255))
    img.save(path, quality=92)


def logo(path):
    fnt = _font(140)
    left, top, right, bottom = fnt.getbbox("TRAILRUNNER")
    img = Image.new("RGBA", (right - left + 40, bottom - top + 40), (0, 0, 0, 0))
    ImageDraw.Draw(img).text((20 - left, 20 - top), "TRAILRUNNER", font=fnt, fill=(255, 255, 255, 255))
    img.save(path)


def main():
    out = HERE / "photos"
    out.mkdir(exist_ok=True)
    photo(out / "photo-1.jpg", (120, 140, 150), (190, 160, 120), "Placeholder photo 1: replace with your product", (640, 380))
    photo(out / "photo-2.jpg", (60, 70, 60), (150, 140, 110), "Placeholder photo 2: replace with your product", (560, 420))
    photo(out / "photo-3.jpg", (40, 50, 60), (120, 130, 140), "Placeholder photo 3: replace with your product", (700, 340))
    logo(HERE / "logo.png")
    print(f"Wrote placeholder photos to {out} and a logo to {HERE / 'logo.png'}")


if __name__ == "__main__":
    main()
