"""The scene plan: the contract between the AI roles and the renderer.

A plan is a JSON file. In milestone 1 you write it by hand; from milestone 3
the Director and Writer produce it. The renderer only draws scene types it
knows, so the AI can never ask for a scene that cannot be drawn.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path

from . import config

SCENE_TYPES = {
    "hook":           "Bold benefit line over the best product photo (first 5 seconds)",
    "product_hero":   "Product photo with a slow zoom and the product name",
    "feature_card":   "One fact in large type beside a product photo",
    "cta_end":        "Brand colors, logo or name, and the call to action",
    "detail":         "Extreme close-up on a product feature via strong zoom toward the focus point",
    "spec_sheet":     "Brand-colored card listing product specs one by one",
    "how_to_steps":   "Brand-colored card showing numbered steps one by one",
    "lifestyle":      "Video clip (from clips/) as background, with an optional corner label",
    "chapter_title":  "Full-screen brand title card marking a new chapter (long videos only)",
    "recap":          "Brand-colored key-takeaways card — list main benefits once, before cta_end",
}
PHOTO_REQUIRED = {"hook", "product_hero", "feature_card", "detail"}
CLIP_REQUIRED  = {"lifestyle"}


class PlanError(ValueError):
    """The plan cannot be rendered. The message says what to fix."""


@dataclass
class Visual:
    photo: Path | None = None
    clip:  Path | None = None               # lifestyle: path to a video file in clips/
    label: str = ""                         # lifestyle: corner text e.g. "AI-generated"
    focus: tuple[float, float] = (0.5, 0.5)
    zoom:  tuple[float, float] = (1.0, 1.06)
    text_position: str = "bottom"           # hook: "top" or "bottom"


@dataclass
class Scene:
    id: str
    type: str
    narration: str = ""
    on_screen: str = ""
    visual: Visual = field(default_factory=Visual)
    min_seconds: float = config.MIN_SCENE_SECONDS
    specs: list = field(default_factory=list)   # spec_sheet: list of "Key: value" strings
    steps: list = field(default_factory=list)   # how_to_steps: list of step strings
    purpose: str = ""                           # M3: why this scene exists
    fact_ids: list = field(default_factory=list)  # M3: fact IDs from the brief used here


@dataclass
class Brand:
    name: str
    product_name: str
    logo: Path | None = None
    primary: str = "#1F2A24"     # background color for cards
    accent: str = "#C8742C"      # bars and highlights
    text: str = "#FFFFFF"


@dataclass
class Plan:
    title: str
    format: str
    brand: Brand
    scenes: list[Scene]
    voice: str = config.KOKORO_VOICE
    voice_speed: float = config.KOKORO_SPEED
    source: Path | None = None
    music_file: Path | None = None   # optional music bed (assets/music/)
    music_volume: float = 0.5        # 0.0–1.0, mixed under the narration


def _hex_ok(value):
    v = value.lstrip("#")
    return len(v) == 6 and all(c in "0123456789abcdefABCDEF" for c in v)


def _pair(value, name, scene_id):
    try:
        a, b = (float(x) for x in value)
    except (TypeError, ValueError):
        raise PlanError(f"Scene {scene_id}: {name} must be two numbers, like [0.5, 0.5].")
    return a, b


def parse_plan(data, base_dir=Path(".")):
    """Turn plan JSON (already loaded as a dict) into a checked Plan object."""
    errors = []
    base_dir = Path(base_dir)

    fmt = data.get("format", "16:9")
    if fmt not in config.FORMATS:
        errors.append(f'format must be one of {", ".join(config.FORMATS)} (got "{fmt}").')

    b = data.get("brand") or {}
    if not b.get("product_name"):
        errors.append("brand.product_name is required.")
    for key in ("primary", "accent", "text"):
        if key in b and not _hex_ok(str(b[key])):
            errors.append(f'brand.{key} must be a hex color like "#C8742C".')
    logo = None
    if b.get("logo"):
        logo = (base_dir / b["logo"]).resolve()
        if not logo.is_file():
            errors.append(f"Logo file not found: {logo}")
    brand = Brand(
        name=b.get("name") or b.get("product_name", ""),
        product_name=b.get("product_name", ""),
        logo=logo,
        primary=b.get("primary", Brand.primary),
        accent=b.get("accent", Brand.accent),
        text=b.get("text", Brand.text),
    )

    raw_scenes = data.get("scenes") or []
    if not raw_scenes:
        errors.append("The plan has no scenes.")
    scenes, seen = [], set()
    for i, s in enumerate(raw_scenes, start=1):
        sid = str(s.get("id") or f"s{i}")
        if sid in seen:
            errors.append(f"Scene id {sid} is used twice.")
        seen.add(sid)
        stype = s.get("type")
        if stype not in SCENE_TYPES:
            errors.append(f'Scene {sid}: unknown type "{stype}". Use one of: {", ".join(SCENE_TYPES)}.')
            continue
        v = s.get("visual") or {}
        photo = None
        if v.get("photo"):
            photo = (base_dir / v["photo"]).resolve()
            if not photo.is_file():
                errors.append(f"Scene {sid}: photo not found: {photo}")
        elif stype in PHOTO_REQUIRED:
            errors.append(f'Scene {sid}: a "{stype}" scene needs visual.photo.')
        clip = None
        if v.get("clip"):
            clip = (base_dir / v["clip"]).resolve()
            if not clip.is_file():
                errors.append(f"Scene {sid}: clip not found: {clip}")
        elif stype in CLIP_REQUIRED:
            errors.append(f'Scene {sid}: a "{stype}" scene needs visual.clip.')
        try:
            focus = _pair(v.get("focus", (0.5, 0.5)), "focus", sid)
            zoom = _pair(v.get("zoom", (1.0, 1.06)), "zoom", sid)
            text_position = v.get("text_position", "bottom")
            if text_position not in ("top", "bottom"):
                errors.append(f'Scene {sid}: text_position must be "top" or "bottom".')
        except PlanError as exc:
            errors.append(str(exc))
            continue
        if not all(0 <= c <= 1 for c in focus):
            errors.append(f"Scene {sid}: focus values must be between 0 and 1.")
        if not all(1.0 <= z <= 1.6 for z in zoom):
            errors.append(f"Scene {sid}: zoom values must be between 1.0 and 1.6.")
        if not (s.get("narration") or "").strip() and not (s.get("on_screen") or "").strip():
            errors.append(f"Scene {sid}: give it narration, on-screen text, or both.")
        specs = [str(x) for x in (s.get("specs") or [])]
        if stype == "spec_sheet" and not specs:
            errors.append(f'Scene {sid}: a "spec_sheet" scene needs at least one item in specs.')
        steps = [str(x) for x in (s.get("steps") or [])]
        if stype == "how_to_steps" and not steps:
            errors.append(f'Scene {sid}: a "how_to_steps" scene needs at least one item in steps.')
        scenes.append(Scene(
            id=sid,
            type=stype,
            narration=(s.get("narration") or "").strip(),
            on_screen=(s.get("on_screen") or "").strip(),
            visual=Visual(photo=photo, clip=clip, label=v.get("label", ""), focus=focus, zoom=zoom,
                          text_position=text_position),
            min_seconds=float(s.get("min_seconds", config.MIN_SCENE_SECONDS)),
            specs=specs,
            steps=steps,
            purpose=(s.get("purpose") or "").strip(),
            fact_ids=[str(x) for x in (s.get("fact_ids") or [])],
        ))

    if errors:
        raise PlanError("The plan has problems:\n- " + "\n- ".join(errors))

    voice = data.get("voice") or {}
    music = data.get("music") or {}
    music_file = None
    if music.get("file"):
        music_file = (base_dir / music["file"]).resolve()
        if not music_file.is_file():
            raise PlanError(f"Music file not found: {music_file}")
    return Plan(
        title=data.get("title", brand.product_name),
        format=fmt,
        brand=brand,
        scenes=scenes,
        voice=voice.get("name", config.KOKORO_VOICE),
        voice_speed=float(voice.get("speed", config.KOKORO_SPEED)),
        music_file=music_file,
        music_volume=float(music.get("volume", 0.5)),
    )


def load_plan(path):
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise PlanError(f"Plan file not found: {path}")
    except json.JSONDecodeError as exc:
        raise PlanError(f"The plan is not valid JSON (line {exc.lineno}): {exc.msg}")
    plan = parse_plan(data, base_dir=path.parent)
    plan.source = path.resolve()
    return plan
