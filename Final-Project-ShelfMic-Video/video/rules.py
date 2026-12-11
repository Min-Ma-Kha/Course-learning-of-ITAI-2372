"""Code-based rule checks for the plan. No LLM needed.

Checks are fast and deterministic. The pipeline runs them before the Critic
so rule violations are fed back to the Director and Writer alongside Critic
scores.
"""

from . import config

WORDS_PER_SECOND        = 2.5
WORDS_PER_SECOND_SLACK  = 1.1   # 10 % over-budget is still accepted
ON_SCREEN_MAX_WORDS     = 6
BRAND_WINDOW_SECONDS    = 5.0   # brand must appear within this many seconds


def check_rules(brief, plan_scenes):
    """Return a list of rule-violation strings (empty list = all pass)."""
    issues = []

    if not plan_scenes:
        issues.append("Plan has no scenes.")
        return issues

    product_name = brief["product_name"].lower()
    brand_name   = brief.get("brand", {}).get("name", product_name).lower()

    # 1. First scene must be hook
    if plan_scenes[0]["type"] != "hook":
        issues.append(
            f"First scene must be type 'hook' (got '{plan_scenes[0]['type']}')."
        )

    # 2. Last scene must be cta_end
    if plan_scenes[-1]["type"] != "cta_end":
        issues.append(
            f"Last scene must be type 'cta_end' (got '{plan_scenes[-1]['type']}')."
        )

    # 3. Brand or product name within the first BRAND_WINDOW_SECONDS seconds
    cum = 0.0
    brand_found = False
    for scene in plan_scenes:
        combined = (
            (scene.get("narration") or "") + " " + (scene.get("on_screen") or "")
        ).lower()
        if product_name in combined or brand_name in combined:
            brand_found = True
            break
        cum += scene.get("min_seconds", config.MIN_SCENE_SECONDS)
        if cum >= BRAND_WINDOW_SECONDS:
            break
    if not brand_found:
        issues.append(
            f"Brand or product name must appear in narration or on-screen text "
            f"within the first {BRAND_WINDOW_SECONDS:.0f} seconds."
        )

    # 4. Narration word count vs scene duration
    for scene in plan_scenes:
        narration = (scene.get("narration") or "").strip()
        if not narration:
            continue
        dur = scene.get("min_seconds", config.MIN_SCENE_SECONDS)
        words = len(narration.split())
        budget = dur * WORDS_PER_SECOND * WORDS_PER_SECOND_SLACK
        if words > budget:
            issues.append(
                f"Scene {scene['id']}: narration has {words} words but the "
                f"{dur}s duration allows ~{int(dur * WORDS_PER_SECOND)} "
                "(reduce narration or increase min_seconds)."
            )

    # 5. On-screen text word limit
    for scene in plan_scenes:
        on_screen = (scene.get("on_screen") or "").strip()
        if not on_screen:
            continue
        words = len(on_screen.split())
        if words > ON_SCREEN_MAX_WORDS:
            issues.append(
                f"Scene {scene['id']}: on_screen has {words} words "
                f"(max {ON_SCREEN_MAX_WORDS})."
            )

    return issues
