"""Brief loader and validator.

A brief.json describes the product, audience, and preferences. The pipeline
reads it once and passes the dict through Strategist → Director → Writer.
"""

import json
from pathlib import Path

from . import config


class BriefError(ValueError):
    """The brief cannot be used. The message says what to fix."""


def load_brief(path):
    """Load and validate a brief JSON file. Returns the brief dict."""
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise BriefError(f"Brief file not found: {path}")
    except json.JSONDecodeError as exc:
        raise BriefError(f"Brief is not valid JSON (line {exc.lineno}): {exc.msg}")
    return validate_brief(data, base_dir=path.parent)


def validate_brief(data, base_dir=Path(".")):
    """Check required fields and normalize optional ones. Returns a clean dict."""
    errors = []
    base_dir = Path(base_dir)

    product_name = (data.get("product_name") or "").strip()
    if not product_name:
        errors.append("product_name is required.")

    facts = data.get("facts") or []
    if not facts:
        errors.append("facts must be a non-empty list.")
    cleaned_facts = []
    for i, f in enumerate(facts):
        if isinstance(f, str):
            f = {"id": f"f{i + 1}", "text": f}
        fid = str(f.get("id") or f"f{i + 1}")
        text = (f.get("text") or "").strip()
        if not text:
            errors.append(f"Fact {fid} has no text.")
        else:
            cleaned_facts.append({"id": fid, "text": text})

    fmt = data.get("format", "16:9")
    if fmt not in config.FORMATS:
        errors.append(f'format must be one of {", ".join(config.FORMATS)} (got "{fmt}").')

    target = data.get("target_seconds", 60)
    try:
        target = float(target)
        if target <= 0:
            errors.append("target_seconds must be positive.")
    except (TypeError, ValueError):
        errors.append("target_seconds must be a number.")
        target = 60.0

    if errors:
        raise BriefError("Brief has problems:\n- " + "\n- ".join(errors))

    # Normalize brand
    brand = data.get("brand") or {}
    brand_name = (brand.get("name") or data.get("brand_name") or product_name).strip()

    # Photos and clips stay as relative path strings; parse_plan resolves them later
    photos = [str(p) for p in (data.get("photos") or [])]
    clips  = [str(c) for c in (data.get("clips") or [])]

    return {
        "product_name": product_name,
        "brand": {
            "name": brand_name,
            "primary": brand.get("primary", "#1F2A24"),
            "accent":  brand.get("accent",  "#C8742C"),
            "text":    brand.get("text",    "#FFFFFF"),
            "logo":    brand.get("logo"),
        },
        "facts":          cleaned_facts,
        "audience":       (data.get("audience") or "general shoppers").strip(),
        "tone":           (data.get("tone") or "neutral").strip(),
        "format":         fmt,
        "target_seconds": target,
        "photos":         photos,
        "clips":          clips,
        "music":          data.get("music") or {},
        "voice":          data.get("voice") or {},
    }
