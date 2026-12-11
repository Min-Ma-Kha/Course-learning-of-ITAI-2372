"""Cutdown generator: produce a shorter social-media plan from a full plan dict.

make_cutdown(plan_dict, target_seconds, fmt="9:16")
  → new plan dict trimmed to fit within target_seconds in the given format.

The hook (first scene) and cta_end (last scene) are always kept.
Middle scenes are ranked by SCENE_PRIORITY and added until the time budget
runs out. chapter_title scenes are always dropped (they are structural only).
The original plan dict is never modified.

Typical use:
  cutdown_15 = make_cutdown(plan_dict, 15, fmt="9:16")
  cutdown_30 = make_cutdown(plan_dict, 30, fmt="9:16")
"""

import copy

# Higher score → higher priority for inclusion in a cutdown
SCENE_PRIORITY = {
    "hook":           10,   # always first (special-cased)
    "cta_end":        10,   # always last  (special-cased)
    "product_hero":    5,
    "feature_card":    4,
    "detail":          3,
    "spec_sheet":      2,
    "how_to_steps":    2,
    "recap":           1,
    "lifestyle":       1,
    "chapter_title":   0,   # structural only — never in a cutdown
}

# Each anchor (hook + cta) gets at most this many seconds
_MAX_ANCHOR_SECS = 5.0


def make_cutdown(plan_dict, target_seconds, fmt="9:16"):
    """Return a new plan dict for a social-media cutdown.

    Parameters
    ----------
    plan_dict      : full plan dict as produced by _build_plan_dict
    target_seconds : desired total duration (e.g. 15 or 30)
    fmt            : output format string — "9:16", "16:9", or "4:5"
    """
    scenes = plan_dict.get("scenes", [])
    if not scenes:
        result = copy.deepcopy(plan_dict)
        result["format"] = fmt
        return result

    hook = scenes[0]  if scenes[0]["type"] == "hook"     else None
    cta  = scenes[-1] if scenes[-1]["type"] == "cta_end"  else None

    start_idx = 1            if hook else 0
    end_idx   = len(scenes) - 1 if cta  else len(scenes)
    middle = [s for s in scenes[start_idx:end_idx]
              if s["type"] != "chapter_title"]

    # Allocate time budgets
    anchor_secs   = min(_MAX_ANCHOR_SECS, target_seconds / 3.0)
    n_anchors     = (1 if hook else 0) + (1 if cta else 0)
    middle_budget = max(0.0, target_seconds - anchor_secs * n_anchors)

    # Rank by priority then greedily fill the middle budget
    ranked = sorted(middle, key=lambda s: SCENE_PRIORITY.get(s["type"], 0), reverse=True)
    selected: list[tuple] = []
    used = 0.0
    for s in ranked:
        remaining = middle_budget - used
        if remaining <= 0:
            break
        allot = min(s.get("min_seconds", _MAX_ANCHOR_SECS), remaining)
        if allot <= 0:
            continue
        selected.append((s, round(allot, 1)))
        used += allot
        if used >= middle_budget:
            break

    # Restore original scene order
    id_order = {s["id"]: i for i, s in enumerate(scenes)}
    selected.sort(key=lambda pair: id_order.get(pair[0]["id"], 999))

    # Build the new scene list
    new_scenes: list[dict] = []
    if hook:
        s = copy.deepcopy(hook)
        s["min_seconds"] = anchor_secs
        new_scenes.append(s)
    for orig, dur in selected:
        s = copy.deepcopy(orig)
        s["min_seconds"] = dur
        new_scenes.append(s)
    if cta:
        s = copy.deepcopy(cta)
        s["min_seconds"] = anchor_secs
        new_scenes.append(s)

    result = copy.deepcopy(plan_dict)
    result["format"] = fmt
    result["scenes"] = new_scenes
    result["title"]  = plan_dict.get("title", "") + f" — {int(target_seconds)}s cutdown"
    return result
