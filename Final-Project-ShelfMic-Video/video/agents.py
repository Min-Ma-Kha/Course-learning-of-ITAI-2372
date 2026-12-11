"""AI roles: Strategist, Director, Writer.

Each role calls the LLM once (via video.llm.generate_text), strips Markdown
fences, and parses the JSON response. One retry is attempted if the JSON is
malformed — mirroring the ShelfMic retry pattern.

Tests replace generate_text with a fake via unittest.mock.patch on
"video.agents.generate_text".
"""

import json
import logging

from .llm import LLMError, generate_text  # noqa: F401 — re-exported so tests can patch here
from .plan import SCENE_TYPES

logger = logging.getLogger(__name__)

# ------------------------------------------------------------------ utilities

def _strip_fences(text):
    """Remove ```json … ``` or ``` … ``` code fences the model sometimes adds."""
    text = text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        # Drop the opening fence line and the closing ``` line if present
        start = 1
        end = len(lines) - 1 if lines[-1].strip() == "```" else len(lines)
        text = "\n".join(lines[start:end]).strip()
    return text


def call_json(system, user, temperature=0.4, max_output_tokens=4096):
    """Call the LLM and return parsed JSON. Retries once on bad JSON."""
    for attempt in range(2):
        raw = generate_text(system, user, temperature=temperature,
                            max_output_tokens=max_output_tokens)
        text = _strip_fences(raw)
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            if attempt == 0:
                logger.warning("JSON parse failed (%s); retrying with correction note.", exc)
                user = (user + f"\n\nYour previous response was not valid JSON (error: {exc}). "
                        "Return only valid JSON, no explanation, no markdown.")
                continue
            raise LLMError(
                f"The model returned invalid JSON after two attempts: {exc}"
            ) from exc


# ------------------------------------------------------------------ Strategist

_STRATEGIST_SYSTEM = """\
You are a video marketing strategist. Given a product brief, output a JSON \
strategy for a short product video.

Rules:
- Use ONLY the provided facts. Do not invent specifications, test results, \
ratings, prices, awards, or certifications.
- If the facts are too sparse for the requested length, reduce recommended_seconds.
- Output ONLY valid JSON with exactly these fields, no explanation:

{
  "angle": "<one sentence: the creative approach>",
  "key_message": "<one sentence: the core takeaway>",
  "hook_idea": "<one sentence: how to open in the first 5 seconds>",
  "call_to_action": "<short phrase for the end screen>",
  "platform": "<YouTube|Instagram|TikTok>",
  "recommended_seconds": <integer>
}"""


def run_strategist(brief):
    """Return a strategy dict for the given brief."""
    facts_lines = "\n".join(f"- {f['text']}" for f in brief["facts"])
    user = (
        f"Product: {brief['product_name']}\n"
        f"Target audience: {brief['audience']}\n"
        f"Tone: {brief['tone']}\n"
        f"Format: {brief['format']}\n"
        f"Requested length: {int(brief['target_seconds'])} seconds\n\n"
        f"Approved facts:\n{facts_lines}\n\n"
        "Output the JSON strategy now."
    )
    result = call_json(_STRATEGIST_SYSTEM, user)
    # Clamp recommended_seconds to a sensible range
    result["recommended_seconds"] = int(
        max(15, min(result.get("recommended_seconds", brief["target_seconds"]), 600))
    )
    return result


# ------------------------------------------------------------------ Director

def _director_system(brief):
    types_text = "\n".join(f"  {k}: {v}" for k, v in SCENE_TYPES.items())
    n_photos = len(brief.get("photos") or [])
    n_clips  = len(brief.get("clips") or [])
    return (
        "You are a video director for a short product advertisement. "
        "Output a JSON scene plan.\n\n"
        f"Available scene types:\n{types_text}\n\n"
        "Rules:\n"
        "- Always start with 'hook' and end with 'cta_end'.\n"
        f"- {n_photos} photo(s) available. Set photo_number (1-based) for scenes that need a photo "
        "(hook, product_hero, feature_card, detail). Set null otherwise.\n"
        f"- {n_clips} clip(s) available for 'lifestyle' scenes. "
        + ("Do NOT use lifestyle (no clips).\n" if n_clips == 0 else "Set clip_index (1-based) for lifestyle scenes.\n")
        + "- For 'spec_sheet' scenes add a 'specs' list of 'Key: value' strings from the facts.\n"
        "- For 'how_to_steps' scenes add a 'steps' list of action strings.\n"
        "- Total duration ≤ recommended_seconds × 1.15.\n"
        "- One idea per scene; link each scene to fact_ids.\n"
        "- zoom_style: 'normal' (1.0→1.08) | 'reverse' (1.08→1.0) | 'detail' (1.20→1.40, detail type only).\n"
        "- Output ONLY valid JSON:\n"
        '{\n  "scenes": [\n'
        '    {"id":"s1","type":"<type>","purpose":"<why>","duration_seconds":<n>,'
        '"photo_number":<int|null>,"fact_ids":["f1"],'
        '"zoom_style":"normal","specs":[...],"steps":[...]}\n'
        "  ]\n}"
    )


def run_director(brief, strategy, critique=None):
    """Return a scene plan dict for the given brief and strategy."""
    facts_lines = "\n".join(f"  {f['id']}: {f['text']}" for f in brief["facts"])
    photos_lines = "\n".join(
        f"  {i+1}. {p}" for i, p in enumerate(brief.get("photos") or [])
    ) or "  (none)"
    clips_lines = "\n".join(
        f"  {i+1}. {c}" for i, c in enumerate(brief.get("clips") or [])
    ) or "  (none)"

    user = (
        f"Strategy:\n"
        f"  Angle: {strategy['angle']}\n"
        f"  Key message: {strategy['key_message']}\n"
        f"  Hook idea: {strategy['hook_idea']}\n"
        f"  Call to action: {strategy['call_to_action']}\n"
        f"  Recommended length: {strategy['recommended_seconds']} seconds\n\n"
        f"Product: {brief['product_name']}\n"
        f"Facts:\n{facts_lines}\n\n"
        f"Available photos:\n{photos_lines}\n\n"
        f"Available clips:\n{clips_lines}\n\n"
        "Design the scene plan. Output only JSON."
    )
    if critique:
        issue_lines = "\n".join(f"  - {i}" for i in critique.get("issues", []))
        fix_lines   = "\n".join(f"  - {f}" for f in critique.get("fixes", []))
        user += (
            f"\n\nQuality check feedback from previous version:\n"
            f"Issues:\n{issue_lines}\n"
            f"Suggested fixes:\n{fix_lines}\n"
            "Revise the scene plan to address these issues."
        )
    result = call_json(_director_system(brief), user)
    if "scenes" not in result:
        raise LLMError("Director response has no 'scenes' list.")
    return result


# ------------------------------------------------------------------ Writer

_WRITER_SYSTEM = """\
You are a scriptwriter for a short product video. Write narration and \
on-screen text for each scene.

Rules:
- Narration words ≈ duration_seconds × 2.5. Do not exceed this budget.
- on_screen: short phrase shown on screen, max 6 words, or "" if not needed.
- Use ONLY the facts linked to each scene's fact_ids. Do not invent claims, \
prices, reviews, ratings, certifications, or comparisons.
- Brand or product name must appear in narration within the first 10 seconds.
- For 'cta_end' scenes, narration can be a single short sentence or empty; \
the on_screen text carries the CTA.
- For 'spec_sheet' scenes: include a 'specs' list of 'Key: value' strings.
- For 'how_to_steps' scenes: include a 'steps' list of step strings.
- Output ONLY valid JSON:

{
  "scenes": [
    {"id": "s1", "on_screen": "...", "narration": "...", "specs": [...], "steps": [...]}
  ]
}
(Include 'specs' or 'steps' only for the relevant scene types.)"""


def run_writer(brief, strategy, director_scenes, flagged=None, critique=None):
    """Return writer output dict containing narration and on_screen for each scene."""
    facts_lines = "\n".join(f"  {f['id']}: {f['text']}" for f in brief["facts"])
    brand_name = brief.get("brand", {}).get("name", brief["product_name"])
    scenes_json = json.dumps(director_scenes, indent=2)

    user = (
        f"Product: {brief['product_name']}\n"
        f"Brand: {brand_name}\n"
        f"Audience: {brief['audience']}\n"
        f"Tone: {brief['tone']}\n"
        f"Key message: {strategy['key_message']}\n"
        f"Call to action: {strategy['call_to_action']}\n\n"
        f"Approved facts (use ONLY these):\n{facts_lines}\n\n"
        f"Scene plan:\n{scenes_json}\n\n"
        "Write narration and on_screen text. Output only JSON."
    )
    if flagged:
        flag_lines = "\n".join(f'  - "{f["term"]}" ({f["type"]})' for f in flagged)
        user += (
            f"\n\nYour previous draft was flagged for these unsupported claims:\n{flag_lines}\n"
            "Rewrite the narration using only the approved facts."
        )
    if critique:
        issue_lines = "\n".join(f"  - {i}" for i in critique.get("issues", []))
        fix_lines   = "\n".join(f"  - {f}" for f in critique.get("fixes", []))
        user += (
            f"\n\nQuality check feedback from previous version:\n"
            f"Issues:\n{issue_lines}\n"
            f"Suggested fixes:\n{fix_lines}\n"
            "Revise the narration and on-screen text to address these issues."
        )
    return call_json(_WRITER_SYSTEM, user)
