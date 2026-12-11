"""Scene templates. Each scene type knows how to draw itself at time t.

Layouts adapt to the format: wide (16:9) or tall (9:16, 4:5). Sizes are set
as fractions of the shorter side (`u`), so preview and final renders match.
To add a scene type: subclass BaseScene, implement setup() and draw(), add it
to TEMPLATES and to plan.SCENE_TYPES.
"""

import subprocess

import numpy as np
from PIL import Image

from . import draw
from .draw import Patch, appear, blend, hex_rgb


class BaseScene:
    def __init__(self, scene, brand, size, duration, captions, preview=False):
        self.scene, self.brand = scene, brand
        self.W, self.H = size
        self.u = min(self.W, self.H)
        self.tall = self.H > self.W
        self.very_tall = self.H / self.W > 1.5
        self.duration = duration
        self.quality = Image.BILINEAR if preview else Image.BICUBIC
        self.primary = hex_rgb(brand.primary)
        self.accent = hex_rgb(brand.accent)
        self.ink = hex_rgb(brand.text)
        self._captions = self._build_captions(captions)
        self.setup()
        self._corner = self._build_corner_label()

    def _build_corner_label(self):
        """Small corner tag (e.g. "AI-generated") for photo scenes; lifestyle draws its own."""
        label = getattr(self.scene.visual, "label", "")
        if not label or self.scene.type == "lifestyle":
            return None
        u = self.u
        txt = draw.text_patch(label, 0.030 * u, self.W * 0.35, color=(220, 220, 220), bold=False, shadow=False)
        boxed = draw.stack_on_box(txt, (0, 0, 0), 150, int(0.016 * u), int(0.009 * u), radius=int(0.012 * u))
        pad = int(0.025 * u)
        return Patch(boxed, self.W - boxed.shape[1] - pad, pad)

    # subclasses fill these in
    def setup(self):
        pass

    def draw(self, t):
        raise NotImplementedError

    # shared parts
    def progress(self, t):
        return draw.ease(t / max(self.duration, 1e-6))

    def photo_frame(self, photo, t):
        z0, z1 = self.scene.visual.zoom
        zoom = z0 + (z1 - z0) * self.progress(t)
        return photo.frame(zoom, self.scene.visual.focus, self.quality)

    def _build_captions(self, captions):
        size = 0.042 * self.u
        y_center = self.H * (0.79 if self.very_tall else 0.9)
        out = []
        for c in captions:
            text = draw.text_patch(c.text, size, self.W * 0.84, bold=True, align="center", shadow=False)
            boxed = draw.stack_on_box(text, (0, 0, 0), 150, int(0.022 * self.u), int(0.008 * self.u),
                                      radius=int(0.016 * self.u))
            h, w = boxed.shape[:2]
            out.append((c, Patch(boxed, int((self.W - w) / 2), int(y_center - h / 2))))
        return out

    def frame(self, t):
        img = self.draw(t)
        if getattr(self, "_corner", None) is not None:
            blend(img, self._corner, 1.0)
        for cap, patch in self._captions:
            if cap.start <= t < cap.end:
                fade = min(1.0, (t - cap.start) / 0.08, (cap.end - t) / 0.08)
                blend(img, patch, opacity=max(0.0, fade))
        return img


class HookScene(BaseScene):
    """Bold benefit line over the best product photo."""

    def setup(self):
        self.photo = draw.Photo(self.scene.visual.photo, self.W, self.H)
        on_top = getattr(self.scene.visual, "text_position", "bottom") == "top"
        scrim = draw.vertical_scrim(self.H, self.W, 0.30, 1.0, 0.78)
        self.scrim = np.ascontiguousarray(scrim[::-1] if on_top else scrim)
        size = (0.095 if self.tall else 0.085) * self.u
        max_w = self.W * (0.84 if self.tall else 0.62)
        txt = draw.text_patch(self.scene.on_screen, size, max_w, color=self.ink)
        if on_top:   # below the app bar of TikTok / Reels / Shorts
            self.text = Patch(txt, int(self.W * 0.07), int(self.H * (0.13 if self.very_tall else 0.10)))
        else:
            bottom = self.H * (0.71 if self.very_tall else 0.76)
            self.text = Patch(txt, int(self.W * 0.07), int(bottom - txt.shape[0]))
        self.rise = 0.03 * self.u

    def draw(self, t):
        img = self.photo_frame(self.photo, t)
        img *= 0.88                       # slight overall darken for contrast
        img *= (1 - self.scrim)
        a = appear(t, 0.25, 0.55)
        blend(img, self.text, a, dy=(1 - a) * self.rise)
        return img


class ProductHeroScene(BaseScene):
    """Product photo with a slow zoom and a name panel (lower third)."""

    def setup(self):
        self.photo = draw.Photo(self.scene.visual.photo, self.W, self.H)
        self.scrim = np.ascontiguousarray(draw.vertical_scrim(self.H, self.W, 0.45, 1.0, 0.45))
        max_w = self.W * (0.80 if self.tall else 0.50)
        name = draw.text_patch(self.brand.product_name, 0.058 * self.u, max_w, color=self.ink)
        parts = [name]
        if self.scene.on_screen:
            parts.append(draw.text_patch(self.scene.on_screen, 0.038 * self.u, max_w, color=self.ink,
                                         bold=False))
        w = max(p.shape[1] for p in parts)
        h = sum(p.shape[0] for p in parts)
        pad, bar = int(0.028 * self.u), max(3, int(0.008 * self.u))
        panel = draw.rounded_box(w + 2 * pad + bar, h + 2 * pad, self.primary, 215,
                                 radius=int(0.012 * self.u)).astype(np.float32)
        panel[:, :bar, :3] = self.accent
        y = pad
        for p in parts:
            a = p[..., 3:4].astype(np.float32) / 255
            region = panel[y:y + p.shape[0], bar + pad:bar + pad + p.shape[1]]
            region[..., :3] = region[..., :3] * (1 - a) + p[..., :3] * a
            y += p.shape[0]
        bottom = self.H * (0.66 if self.very_tall else 0.80)
        self.panel = Patch(panel.astype(np.uint8), int(self.W * 0.06), int(bottom - panel.shape[0]))
        self.slide = 0.05 * self.u

    def draw(self, t):
        img = self.photo_frame(self.photo, t)
        img *= (1 - self.scrim)
        a = appear(t, 0.35, 0.5)
        p = self.panel
        blend(img, Patch(p.rgba, int(p.x - (1 - a) * self.slide), p.y), a)
        return img


class FeatureCardScene(BaseScene):
    """One fact in large type on a brand-colored panel beside a product photo."""

    def setup(self):
        W, H, u = self.W, self.H, self.u
        if self.tall:
            self.photo_box = (0, 0, W, int(H * 0.54))
            self.panel_box = (0, int(H * 0.54), W, H - int(H * 0.54))
            text_w, text_x, text_y = W * 0.84, W * 0.08, H * 0.585
        else:
            split = int(W * 0.46)
            self.photo_box = (split, 0, W - split, H)
            self.panel_box = (0, 0, split, H)
            text_w, text_x, text_y = split - 2 * W * 0.06, W * 0.06, None
        bx, by, bw, bh = self.photo_box
        self.photo = draw.Photo(self.scene.visual.photo, bw, bh)
        txt = draw.text_patch(self.scene.on_screen, 0.075 * u, text_w, color=self.ink)
        if text_y is None:   # wide layout: center the fact in the panel, a little above middle
            text_y = H * 0.45 - txt.shape[0] / 2
        self.text = Patch(txt, int(text_x), int(text_y))
        self.bar_xy = (int(text_x + 0.01 * u), int(text_y - 0.035 * u))
        self.bar_w, self.bar_h = 0.09 * u, max(3, 0.012 * u)
        self.rise = 0.03 * u

    def draw(self, t):
        img = np.empty((self.H, self.W, 3), np.float32)
        px, py, pw, ph = self.panel_box
        img[py:py + ph, px:px + pw] = self.primary
        bx, by, bw, bh = self.photo_box
        img[by:by + bh, bx:bx + bw] = self.photo_frame(self.photo, t)
        g = appear(t, 0.2, 0.6)
        draw.fill_rect(img, self.bar_xy[0], self.bar_xy[1], self.bar_w * g, self.bar_h, self.accent)
        a = appear(t, 0.3, 0.55)
        blend(img, self.text, a, dy=(1 - a) * self.rise)
        return img


class CtaEndScene(BaseScene):
    """Brand colors, logo (or the name), and the call to action as a button."""

    def setup(self):
        W, H, u = self.W, self.H, self.u
        top = np.clip(np.array(self.primary, np.float32) + 18, 0, 255)
        bottom = np.clip(np.array(self.primary, np.float32) - 12, 0, 255)
        rows = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
        self.bg = np.ascontiguousarray(np.broadcast_to(top + (bottom - top) * rows, (H, W, 3)))
        parts = []
        if self.brand.logo:
            logo = Image.open(self.brand.logo).convert("RGBA")
            max_w, max_h = W * (0.5 if self.tall else 0.26), H * 0.22
            s = min(max_w / logo.width, max_h / logo.height)
            logo = logo.resize((max(1, int(logo.width * s)), max(1, int(logo.height * s))), Image.LANCZOS)
            parts.append(np.asarray(logo, dtype=np.uint8).copy())
            if self.brand.product_name:
                parts.append(draw.text_patch(self.brand.product_name, 0.045 * u, W * 0.8, color=self.ink,
                                             bold=False, align="center"))
        else:
            parts.append(draw.text_patch(self.brand.name, 0.11 * u, W * 0.8, color=self.ink, align="center"))
            if self.brand.product_name and self.brand.product_name != self.brand.name:
                parts.append(draw.text_patch(self.brand.product_name, 0.045 * u, W * 0.8, color=self.ink,
                                             bold=False, align="center"))
        center = H * 0.40
        total = sum(p.shape[0] for p in parts)
        y = center - total / 2
        self.mark = []
        for p in parts:
            self.mark.append(Patch(p, int((W - p.shape[1]) / 2), int(y)))
            y += p.shape[0]
        self.button = None
        if self.scene.on_screen:
            label = draw.text_patch(self.scene.on_screen, 0.05 * u, W * 0.8, color=self.ink, align="center",
                                    shadow=False)
            pill = draw.stack_on_box(label, self.accent, 255, int(0.04 * u), int(0.018 * u),
                                     radius=int(0.05 * u))
            by = max(y + 0.05 * u, H * (0.60 if self.tall else 0.63))
            self.button = Patch(pill, int((W - pill.shape[1]) / 2), int(by))
        self.rise = 0.025 * u

    def draw(self, t):
        img = self.bg.copy()
        a = appear(t, 0.15, 0.6)
        for p in self.mark:
            blend(img, p, a)
        if self.button:
            b = appear(t, 0.6, 0.5)
            blend(img, self.button, b, dy=(1 - b) * self.rise)
        return img


class SpecSheetScene(BaseScene):
    """Brand-colored card listing product specs one by one."""

    def setup(self):
        W, H, u = self.W, self.H, self.u
        # gradient background (same recipe as cta_end)
        top = np.clip(np.array(self.primary, np.float32) + 18, 0, 255)
        bot = np.clip(np.array(self.primary, np.float32) - 12, 0, 255)
        rows = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
        self.bg = np.ascontiguousarray(np.broadcast_to(top + (bot - top) * rows, (H, W, 3)))

        # title from on_screen
        title_size = (0.068 if self.tall else 0.060) * u
        max_w = W * (0.84 if self.tall else 0.70)
        self.title = None
        if self.scene.on_screen:
            self.title = Patch(
                draw.text_patch(self.scene.on_screen, title_size, max_w, color=self.ink, align="center"),
                0, int(H * (0.18 if self.very_tall else 0.20)),
            )
            # center horizontally
            self.title = Patch(self.title.rgba,
                               int((W - self.title.w) / 2), self.title.y)

        # accent bar under the title
        bar_y = int(H * (0.28 if self.very_tall else 0.30))
        self.bar_y, self.bar_h = bar_y, max(3, int(0.010 * u))
        self.bar_max_w = W * 0.20

        # build one patch per spec; they appear progressively
        spec_size = (0.052 if self.tall else 0.046) * u
        specs = self.scene.specs
        n = len(specs)
        # 16:9 wide: two columns when >4 specs; tall/vertical: always one column
        two_col = not self.tall and n > 4
        col_w = W * (0.40 if two_col else 0.65)
        col_x = W * (0.08 if two_col else 0.175)
        start_y = H * (0.30 if self.very_tall else 0.38)
        line_gap = spec_size * 1.65

        self._spec_patches = []
        row_gap = line_gap - spec_size          # space between rows
        col_y = {}                              # next free y per column (rows can wrap)
        for k, spec in enumerate(specs):
            text = draw.text_patch(f"• {spec}", spec_size, col_w, color=self.ink, bold=False)
            if two_col and k >= (n + 1) // 2:
                col, x = 1, int(W * 0.52)       # right column
            else:
                col, x = 0, int(col_x)
            y = int(col_y.get(col, start_y))
            col_y[col] = y + max(text.shape[0], spec_size) + row_gap
            self._spec_patches.append(Patch(text, x, y))
        self.rise = 0.025 * u

    def draw(self, t):
        img = self.bg.copy()
        # title
        if self.title:
            a = appear(t, 0.10, 0.40)
            blend(img, self.title, a)
        # accent bar grows in
        bar_w = self.bar_max_w * appear(t, 0.15, 0.45)
        draw.fill_rect(img, int((self.W - bar_w) / 2), self.bar_y, bar_w, self.bar_h, self.accent)
        # specs appear one by one across the scene duration
        n = len(self._spec_patches)
        for k, patch in enumerate(self._spec_patches):
            start = 0.30 + k * (0.60 / max(n, 1))
            a = appear(t, start, 0.35)
            blend(img, patch, a, dy=(1 - a) * self.rise)
        return img


class HowToStepsScene(BaseScene):
    """Brand-colored card showing numbered steps one by one."""

    def _number_badge(self, k, badge_size):
        """Accent-colored disc with the step number drawn on top."""
        r = int(badge_size / 2)
        disc = draw.rounded_box(badge_size, badge_size, self.accent, 255, radius=r).astype(np.float32)
        num = draw.text_patch(str(k + 1), badge_size * 0.52, badge_size, color=self.ink,
                              bold=True, align="center", shadow=False)
        # center the number on the disc
        ny = (badge_size - num.shape[0]) // 2
        nx = (badge_size - num.shape[1]) // 2
        a = num[..., 3:4].astype(np.float32) / 255
        region = disc[ny:ny + num.shape[0], nx:nx + num.shape[1]]
        region[..., :3] = region[..., :3] * (1 - a) + num[..., :3] * a
        disc[..., 3] = 255
        return disc.astype(np.uint8)

    def setup(self):
        W, H, u = self.W, self.H, self.u
        top = np.clip(np.array(self.primary, np.float32) + 18, 0, 255)
        bot = np.clip(np.array(self.primary, np.float32) - 12, 0, 255)
        rows = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
        self.bg = np.ascontiguousarray(np.broadcast_to(top + (bot - top) * rows, (H, W, 3)))

        title_size = (0.068 if self.tall else 0.060) * u
        max_w = W * (0.84 if self.tall else 0.70)
        self.title = None
        if self.scene.on_screen:
            txt = draw.text_patch(self.scene.on_screen, title_size, max_w, color=self.ink, align="center")
            self.title = Patch(txt, int((W - txt.shape[1]) / 2), int(H * (0.18 if self.very_tall else 0.20)))

        self.bar_y = int(H * (0.28 if self.very_tall else 0.30))
        self.bar_h = max(3, int(0.010 * u))
        self.bar_max_w = W * 0.20

        step_size  = (0.052 if self.tall else 0.046) * u
        badge_size = int(step_size * 1.55)
        steps = self.scene.steps
        n = len(steps)
        # badge left-edge, text left-edge, max text width
        badge_x    = int(W * (0.06 if self.tall else 0.11))
        text_x     = badge_x + badge_size + int(0.018 * u)
        max_text_w = W - text_x - W * 0.06
        start_y    = H * (0.30 if self.very_tall else 0.38)
        line_gap   = step_size * 2.1

        self._step_patches = []
        next_y = start_y
        for k, step in enumerate(steps):
            badge = self._number_badge(k, badge_size)
            text  = draw.text_patch(step, step_size, max_text_w, color=self.ink, bold=False)
            y = int(next_y)                     # rows grow with wrapped text
            next_y = y + max(text.shape[0], badge_size) + (line_gap - step_size)
            # vertically center badge on the text line
            badge_y = y + (text.shape[0] - badge_size) // 2
            self._step_patches.append((
                Patch(badge, badge_x, badge_y),
                Patch(text,  text_x,  y),
            ))
        self.rise = 0.025 * u

    def draw(self, t):
        img = self.bg.copy()
        if self.title:
            blend(img, self.title, appear(t, 0.10, 0.40))
        bar_w = self.bar_max_w * appear(t, 0.15, 0.45)
        draw.fill_rect(img, int((self.W - bar_w) / 2), self.bar_y, bar_w, self.bar_h, self.accent)
        n = len(self._step_patches)
        for k, (badge_p, text_p) in enumerate(self._step_patches):
            start = 0.30 + k * (0.60 / max(n, 1))
            a = appear(t, start, 0.35)
            dy = (1 - a) * self.rise
            blend(img, badge_p, a, dy=dy)
            blend(img, text_p,  a, dy=dy)
        return img


class LifestyleScene(BaseScene):
    """Video clip (from clips/) plays as the background; optional corner label."""

    def setup(self):
        W, H, u = self.W, self.H, self.u
        clip_path = self.scene.visual.clip

        # Decode all clip frames at the render size via ffmpeg pipe.
        # scale=W:H:force_original_aspect_ratio=increase,crop=W:H fills the frame
        # and crops any extra, so any clip aspect ratio works.
        cmd = [
            "ffmpeg", "-v", "error", "-i", str(clip_path),
            "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}",
            "-",
        ]
        result = subprocess.run(cmd, capture_output=True)
        if result.returncode != 0:
            msg = result.stderr.decode(errors="replace")[-400:]
            raise RuntimeError(f"Could not decode clip '{clip_path.name}': {msg}")
        raw = result.stdout
        frame_bytes = W * H * 3
        n = len(raw) // frame_bytes
        if n == 0:
            raise RuntimeError(f"Clip '{clip_path.name}' produced no frames at {W}x{H}.")
        self._frames = np.frombuffer(raw[: n * frame_bytes], dtype=np.uint8).reshape(n, H, W, 3).copy()
        self._n_frames = n

        # Estimate the clip's frames-per-second from the total byte count and scene duration.
        # We use the render duration as a proxy because the clip may be shorter or longer.
        # For looping, we track how many frames map to one second of wall-clock time.
        # Pull the native fps from ffprobe so looping plays at the right speed.
        probe = subprocess.run([
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=r_frame_rate",
            "-of", "csv=p=0", str(clip_path),
        ], capture_output=True, text=True)
        try:
            num, den = probe.stdout.strip().split("/")
            self._clip_fps = float(num) / float(den)
        except Exception:
            self._clip_fps = n / max(self.duration, 1e-6)

        # Optional corner label ("AI-generated" etc.)
        self._label = None
        if self.scene.visual.label:
            size = 0.030 * u
            txt = draw.text_patch(self.scene.visual.label, size, W * 0.35,
                                  color=(220, 220, 220), bold=False, shadow=False)
            boxed = draw.stack_on_box(txt, (0, 0, 0), 150, int(0.016 * u),
                                      int(0.009 * u), radius=int(0.012 * u))
            pad = int(0.025 * u)
            # bottom-right corner, above the caption strip
            label_y = int(H * (0.70 if self.very_tall else 0.84)) - boxed.shape[0]
            self._label = Patch(boxed, W - boxed.shape[1] - pad, label_y)

    def draw(self, t):
        idx = int(t * self._clip_fps) % self._n_frames
        img = self._frames[idx].astype(np.float32)
        if self._label:
            a = appear(t, 0.20, 0.40)
            blend(img, self._label, a)
        return img


class DetailScene(BaseScene):
    """Extreme close-up on a product feature; zoom is set tight by the Director."""

    def setup(self):
        self.photo = draw.Photo(self.scene.visual.photo, self.W, self.H)
        self.scrim = np.ascontiguousarray(draw.vertical_scrim(self.H, self.W, 0.45, 1.0, 0.65))
        self.label = None
        if self.scene.on_screen:
            size = (0.065 if self.tall else 0.058) * self.u
            max_w = self.W * (0.80 if self.tall else 0.55)
            txt = draw.text_patch(self.scene.on_screen, size, max_w, color=self.ink)
            boxed = draw.stack_on_box(txt, (0, 0, 0), 170, int(0.022 * self.u),
                                      int(0.012 * self.u), radius=int(0.014 * self.u))
            bottom = self.H * (0.73 if self.very_tall else 0.84)
            self.label = Patch(boxed, int(self.W * 0.05), int(bottom - boxed.shape[0]))
        self.rise = 0.025 * self.u

    def draw(self, t):
        img = self.photo_frame(self.photo, t)
        img *= (1 - self.scrim)
        if self.label:
            a = appear(t, 0.30, 0.50)
            blend(img, self.label, a, dy=(1 - a) * self.rise)
        return img


class ChapterTitleScene(BaseScene):
    """Full-screen brand title card for long-form chapter breaks."""

    def setup(self):
        W, H, u = self.W, self.H, self.u
        top = np.clip(np.array(self.primary, np.float32) + 18, 0, 255)
        bot = np.clip(np.array(self.primary, np.float32) - 12, 0, 255)
        rows = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
        self.bg = np.ascontiguousarray(np.broadcast_to(top + (bot - top) * rows, (H, W, 3)))

        # Accent bar centered at ~40 % height
        self.bar_y       = int(H * 0.40)
        self.bar_h       = max(3, int(0.012 * u))
        self.bar_max_w   = W * 0.22

        # Title
        title_size = (0.088 if self.tall else 0.078) * u
        max_w = W * (0.84 if self.tall else 0.72)
        self.title = None
        text = (self.scene.on_screen or "").strip()
        if text:
            txt = draw.text_patch(text, title_size, max_w, color=self.ink, align="center")
            self.title = Patch(txt, int((W - txt.shape[1]) / 2), int(H * 0.46))
        self.rise = 0.03 * u

    def draw(self, t):
        img = self.bg.copy()
        bar_w = self.bar_max_w * appear(t, 0.10, 0.45)
        draw.fill_rect(img, int((self.W - bar_w) / 2), self.bar_y,
                       bar_w, self.bar_h, self.accent)
        if self.title:
            a = appear(t, 0.25, 0.50)
            blend(img, self.title, a, dy=(1 - a) * self.rise)
        return img


class RecapScene(SpecSheetScene):
    """Key-takeaways card — same layout as spec_sheet; on_screen defaults to 'Key Takeaways'."""

    def setup(self):
        super().setup()
        # If no title was produced (on_screen was empty), inject a default header
        if self.title is None:
            W, H, u = self.W, self.H, self.u
            title_size = (0.068 if self.tall else 0.060) * u
            max_w = W * (0.84 if self.tall else 0.70)
            txt = draw.text_patch("Key Takeaways", title_size, max_w,
                                  color=self.ink, align="center")
            self.title = Patch(txt, int((W - txt.shape[1]) / 2),
                               int(H * (0.18 if self.very_tall else 0.20)))


TEMPLATES = {
    "hook":          HookScene,
    "product_hero":  ProductHeroScene,
    "feature_card":  FeatureCardScene,
    "cta_end":       CtaEndScene,
    "detail":        DetailScene,
    "spec_sheet":    SpecSheetScene,
    "how_to_steps":  HowToStepsScene,
    "lifestyle":     LifestyleScene,
    "chapter_title": ChapterTitleScene,
    "recap":         RecapScene,
}


def build(scene, brand, size, duration, captions, preview=False):
    return TEMPLATES[scene.type](scene, brand, size, duration, captions, preview=preview)
