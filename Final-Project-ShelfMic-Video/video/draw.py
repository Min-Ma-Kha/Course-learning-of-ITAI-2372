"""Drawing helpers: fonts, text blocks, photos with a slow zoom, compositing.

Frames are numpy float32 arrays (height, width, 3) with values 0-255.
Text and boxes are drawn once per scene as small RGBA "patches" and then
blended onto every frame with an opacity, which keeps rendering fast.
"""

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

from . import config


# ---------------------------------------------------------------- colors, easing

def hex_rgb(value):
    v = value.lstrip("#")
    return tuple(int(v[i:i + 2], 16) for i in (0, 2, 4))


def ease(x):
    """Smooth start and stop for x in 0-1 (values outside are clamped)."""
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def appear(t, start, length=0.5):
    """0 before `start`, easing up to 1 over `length` seconds."""
    return ease((t - start) / length) if length > 0 else float(t >= start)


# ---------------------------------------------------------------- fonts and text

@lru_cache(maxsize=64)
def font(size, bold=True):
    size = max(8, int(size))
    candidates = config.FONT_CANDIDATES_BOLD if bold else config.FONT_CANDIDATES_REGULAR
    for path in candidates:
        if path.is_file():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default(size)


def wrap(text, fnt, max_width):
    """Break text into lines that fit max_width pixels."""
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if fnt.getlength(trial) <= max_width or not line:
            line = trial
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


@dataclass
class Patch:
    """An RGBA image placed at (x, y) on the frame."""
    rgba: np.ndarray
    x: int
    y: int

    @property
    def w(self):
        return self.rgba.shape[1]

    @property
    def h(self):
        return self.rgba.shape[0]


def text_patch(text, size, max_width, color=(255, 255, 255), bold=True, align="left",
               line_gap=0.18, shadow=True):
    """Draw wrapped text onto a transparent patch (position is set by the caller)."""
    size = max(8, int(size))
    fnt = font(size, bold)
    lines = wrap(text, fnt, max_width)
    ascent, descent = fnt.getmetrics()
    line_h = ascent + descent
    gap = int(size * line_gap)
    widths = [int(fnt.getlength(l)) for l in lines] or [0]
    pad = max(4, size // 12)
    w = max(widths) + pad * 2
    h = len(lines) * line_h + max(0, len(lines) - 1) * gap + pad * 2
    img = Image.new("RGBA", (max(1, w), max(1, h)), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for i, (line, lw) in enumerate(zip(lines, widths)):
        x = pad + {"left": 0, "center": (w - 2 * pad - lw) // 2, "right": w - 2 * pad - lw}[align]
        y = pad + i * (line_h + gap)
        if shadow:   # soft dark edge keeps light text readable on busy photos
            d.text((x + max(1, size // 28), y + max(1, size // 22)), line, font=fnt, fill=(0, 0, 0, 110))
        d.text((x, y), line, font=fnt, fill=(*color, 255))
    return np.asarray(img, dtype=np.uint8).copy()


def rounded_box(w, h, color, alpha=255, radius=None):
    radius = radius if radius is not None else h // 2
    img = Image.new("RGBA", (max(1, int(w)), max(1, int(h))), (0, 0, 0, 0))
    ImageDraw.Draw(img).rounded_rectangle([0, 0, img.width - 1, img.height - 1], radius=radius,
                                          fill=(*color, alpha))
    return np.asarray(img, dtype=np.uint8).copy()


def stack_on_box(content, box_color, box_alpha, pad_x, pad_y, radius):
    """Put a text patch on a rounded box (used for captions and buttons)."""
    h, w = content.shape[:2]
    box = rounded_box(w + 2 * pad_x, h + 2 * pad_y, box_color, box_alpha, radius).astype(np.float32)
    a = content[..., 3:4].astype(np.float32) / 255
    region = box[pad_y:pad_y + h, pad_x:pad_x + w]
    region[..., :3] = region[..., :3] * (1 - a) + content[..., :3] * a
    region[..., 3:4] = np.maximum(region[..., 3:4], content[..., 3:4])
    return box.astype(np.uint8)


# ---------------------------------------------------------------- compositing

def blend(frame, patch, opacity=1.0, dy=0):
    """Blend a Patch onto the frame in place, clipped to the frame edges."""
    if opacity <= 0.001:
        return
    H, W = frame.shape[:2]
    x0, y0 = patch.x, patch.y + int(dy)
    x1, y1 = x0 + patch.w, y0 + patch.h
    cx0, cy0, cx1, cy1 = max(0, x0), max(0, y0), min(W, x1), min(H, y1)
    if cx0 >= cx1 or cy0 >= cy1:
        return
    src = patch.rgba[cy0 - y0:cy1 - y0, cx0 - x0:cx1 - x0].astype(np.float32)
    a = (src[..., 3:4] / 255.0) * opacity
    dst = frame[cy0:cy1, cx0:cx1]
    dst += (src[..., :3] - dst) * a


def fill_rect(frame, x, y, w, h, color, opacity=1.0):
    H, W = frame.shape[:2]
    x0, y0, x1, y1 = max(0, int(x)), max(0, int(y)), min(W, int(x + w)), min(H, int(y + h))
    if x0 < x1 and y0 < y1 and opacity > 0:
        dst = frame[y0:y1, x0:x1]
        dst += (np.array(color, np.float32) - dst) * opacity


def vertical_scrim(h, w, start, end, max_alpha):
    """Alpha mask that grows from 0 at row `start` to max_alpha at row `end` (fractions of h)."""
    rows = np.linspace(0, 1, h, dtype=np.float32)
    a = np.clip((rows - start) / max(1e-6, end - start), 0, 1) * max_alpha
    return np.broadcast_to(a[:, None, None], (h, w, 1))


# ---------------------------------------------------------------- photos

class Photo:
    """A product photo, pre-shrunk once, drawn with a slow zoom toward a focus point."""

    def __init__(self, path, box_w, box_h, max_zoom=1.6):
        img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
        need = max(box_w / img.width, box_h / img.height) * max_zoom
        if need < 1:   # big phone photos: shrink once instead of every frame
            img = img.resize((max(1, int(img.width * need)), max(1, int(img.height * need))), Image.LANCZOS)
        self.img = img
        self.box_w, self.box_h = int(box_w), int(box_h)

    def frame(self, zoom, focus, quality=Image.BICUBIC):
        w0, h0 = self.img.size
        s = max(self.box_w / w0, self.box_h / h0)
        cw, ch = self.box_w / (s * zoom), self.box_h / (s * zoom)
        cx, cy = focus[0] * w0, focus[1] * h0
        x0 = min(max(cx - cw / 2, 0), w0 - cw)
        y0 = min(max(cy - ch / 2, 0), h0 - ch)
        out = self.img.resize((self.box_w, self.box_h), quality, box=(x0, y0, x0 + cw, y0 + ch))
        return np.array(out, dtype=np.float32)
