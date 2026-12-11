"""Milestone 8: evaluation metrics extracted from a pipeline run.

build_eval_report(meta, render_report=None)
  → structured dict with rubric scores before/after the Critic, claims caught,
    timings, and cost.

The "before" scores are from the first Critic round (before any revision).
The "after" scores are from the last round (what shipped).
delta = after − before per criterion.
"""

import json
from pathlib import Path

ABCD_CRITERIA = ["attention", "branding", "connection", "direction"]
ALL_CRITERIA  = ["attention", "branding", "connection", "direction",
                 "clarity", "pacing", "platform_fit"]


def rubric_avg(scores: dict) -> float:
    vals = [v for v in scores.values() if isinstance(v, (int, float))]
    return round(sum(vals) / len(vals), 2) if vals else 0.0


def build_eval_report(meta: dict, render_report: dict | None = None) -> dict:
    """Build an evaluation summary from pipeline metadata.

    Parameters
    ----------
    meta          : metadata dict returned by run_pipeline
    render_report : report dict returned by render (optional — adds render_seconds)

    Returns a dict with keys:
      rubric_before, rubric_after, rubric_delta,
      avg_before, avg_after,
      critic_rounds, final_passed,
      claims_caught,
      pipeline_seconds, render_seconds,
      cost_usd (always 0.0 — all free APIs)
    """
    rounds = (meta.get("critique") or {}).get("rounds", [])
    first_scores = dict(rounds[0].get("scores", {})) if rounds else {}
    last_scores  = dict(rounds[-1].get("scores", {})) if rounds else {}

    all_keys = list(dict.fromkeys(list(first_scores) + list(last_scores)))
    delta = {k: last_scores.get(k, 0) - first_scores.get(k, 0) for k in all_keys}

    claims_check  = meta.get("claims_check") or {}
    claims_caught = len(claims_check.get("flags", []))

    return {
        "rubric_before":    first_scores,
        "rubric_after":     last_scores,
        "rubric_delta":     delta,
        "avg_before":       rubric_avg(first_scores),
        "avg_after":        rubric_avg(last_scores),
        "critic_rounds":    len(rounds),
        "final_passed":     (meta.get("critique") or {}).get("final_passed", True),
        "claims_caught":    claims_caught,
        "pipeline_seconds": meta.get("seconds", 0.0),
        "render_seconds":   (render_report or {}).get("render_seconds", 0.0),
        "cost_usd":         0.0,
    }


def save_eval_report(eval_report: dict, path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(eval_report, indent=2, ensure_ascii=False), encoding="utf-8")
    return path
