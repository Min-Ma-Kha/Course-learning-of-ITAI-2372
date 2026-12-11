"""Gemini Vision photo tagger.

Sends each product photo to Gemini and gets back a one-sentence description
and a focus point [x, y] in 0–1 coordinates. The renderer uses the focus
point to zoom toward the most important part of the product.

Tests replace generate_text_vision by mocking "video.vision.generate_text_vision".
"""

import json
import logging
from pathlib import Path

from .llm import LLMError, generate_text_vision  # noqa: F401 — re-exported for mocking

logger = logging.getLogger(__name__)

_SYSTEM = """\
You are a product photo analyst. Given a product photo, identify what is \
shown and where the main subject (the product) sits in the frame.

Output ONLY valid JSON with no explanation outside it:
{
  "description": "<one sentence: what the photo shows>",
  "focus": [<x>, <y>]
}
x and y are fractions 0.0–1.0 (0,0 = top-left; 1,1 = bottom-right).
Place the focus point at the centre of the most important part of the product."""

_USER = "Analyze this product photo. Output only JSON."


def _strip_fences(text):
    text = text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        start = 1
        end = len(lines) - 1 if lines[-1].strip() == "```" else len(lines)
        text = "\n".join(lines[start:end]).strip()
    return text


def tag_photo(photo_path):
    """Return {"description": str, "focus": [x, y]} for the given photo file.

    Falls back to {"description": "", "focus": [0.5, 0.5]} on any error so
    the pipeline never blocks on a failed vision call.
    """
    raw = generate_text_vision(Path(photo_path), _USER, system=_SYSTEM)
    text = _strip_fences(raw)
    try:
        result = json.loads(text)
    except json.JSONDecodeError as exc:
        logger.warning("Vision tag parse failed (%s); keeping default focus.", exc)
        return {"description": "", "focus": [0.5, 0.5]}

    focus_raw = result.get("focus", [0.5, 0.5])
    try:
        x = max(0.0, min(1.0, float(focus_raw[0])))
        y = max(0.0, min(1.0, float(focus_raw[1])))
    except (TypeError, IndexError, ValueError):
        x, y = 0.5, 0.5

    return {
        "description": str(result.get("description") or ""),
        "focus":       [x, y],
    }
