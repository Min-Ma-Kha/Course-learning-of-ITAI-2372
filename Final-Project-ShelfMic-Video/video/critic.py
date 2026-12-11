"""Critic agent: scores the video plan on the ABCD marketability rubric.

Uses Groq (a different model family from the Director/Writer) so the quality
check is an independent cross-model opinion, not just the same model reviewing
its own output.

Tests replace generate_text_groq by mocking "video.critic.generate_text_groq".
"""

import json
import logging

from . import config
from .llm import LLMError, generate_text_groq  # noqa: F401 — re-exported for mocking

logger = logging.getLogger(__name__)

CRITERIA = [
    "attention", "branding", "connection", "direction",
    "clarity", "pacing", "platform_fit",
]

_CRITIC_SYSTEM = """\
You are a video marketing critic. Evaluate a short product video plan against \
the ABCD framework (Attention, Branding, Connection, Direction) plus Clarity, \
Pacing, and Platform Fit.

Scoring guide:
  attention    — hook shows the product or its main benefit in the first 5 s
  branding     — product name shown and spoken early, and again at the end
  connection   — benefits tied to this audience's needs; tone fits the age group
  direction    — clear call to action, more direct toward the end
  clarity      — one idea per scene; on-screen text readable at phone size
  pacing       — picture changes often enough; no scene drags
  platform_fit — right aspect ratio and length for the stated platform

Score each criterion 1 (poor) to 5 (excellent).
A plan PASSES when NO score is below 3 AND the average is at least 4.0.

Output ONLY valid JSON with no explanation outside it:
{
  "scores": {
    "attention": <1-5>,
    "branding": <1-5>,
    "connection": <1-5>,
    "direction": <1-5>,
    "clarity": <1-5>,
    "pacing": <1-5>,
    "platform_fit": <1-5>
  },
  "issues": ["<specific problem>", ...],
  "fixes":  ["<specific fix>", ...]
}"""


def _strip_fences(text):
    text = text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        start = 1
        end = len(lines) - 1 if lines[-1].strip() == "```" else len(lines)
        text = "\n".join(lines[start:end]).strip()
    return text


def _build_user(brief, strategy, plan_scenes):
    facts_lines = "\n".join(f"  {f['id']}: {f['text']}" for f in brief["facts"])
    scenes_lines = "\n".join(
        f"  [{s['type']}] {s.get('min_seconds', 0)}s — "
        f"on_screen: \"{s.get('on_screen', '')}\" — "
        f"narration: \"{s.get('narration', '')}\""
        for s in plan_scenes
    )
    return (
        f"Product: {brief['product_name']}\n"
        f"Audience: {brief.get('audience', '')}\n"
        f"Tone: {brief.get('tone', '')}\n"
        f"Format: {brief.get('format', '16:9')}\n"
        f"Target length: {brief.get('target_seconds', 60)}s\n\n"
        f"Strategy:\n"
        f"  Angle: {strategy.get('angle', '')}\n"
        f"  Key message: {strategy.get('key_message', '')}\n"
        f"  Platform: {strategy.get('platform', '')}\n"
        f"  Recommended length: {strategy.get('recommended_seconds', 0)}s\n\n"
        f"Approved facts:\n{facts_lines}\n\n"
        f"Scene plan:\n{scenes_lines}\n\n"
        "Score the plan. Output only JSON."
    )


def run_critic(brief, strategy, plan_scenes):
    """Score the plan. Returns a dict: scores, average, passed, issues, fixes."""
    user = _build_user(brief, strategy, plan_scenes)

    for attempt in range(2):
        raw = generate_text_groq(_CRITIC_SYSTEM, user, temperature=0.3,
                                 max_output_tokens=1024)
        text = _strip_fences(raw)
        try:
            result = json.loads(text)
            break
        except json.JSONDecodeError as exc:
            if attempt == 0:
                logger.warning("Critic JSON parse failed (%s); retrying.", exc)
                user = (user + f"\n\nYour previous response was not valid JSON "
                        f"(error: {exc}). Return only valid JSON, no explanation.")
                continue
            raise LLMError(
                f"Critic returned invalid JSON after two attempts: {exc}"
            ) from exc

    # Clamp and fill scores (default 3 if missing — barely passing)
    raw_scores = result.get("scores") or {}
    scores = {
        c: max(1, min(5, int(raw_scores.get(c, config.CRITIC_PASS_MIN_SCORE))))
        for c in CRITERIA
    }
    avg = sum(scores.values()) / len(scores)
    passed = (
        all(v >= config.CRITIC_PASS_MIN_SCORE for v in scores.values())
        and avg >= config.CRITIC_PASS_AVG_SCORE
    )

    return {
        "scores":  scores,
        "average": round(avg, 2),
        "passed":  passed,
        "issues":  result.get("issues") or [],
        "fixes":   result.get("fixes")  or [],
    }
