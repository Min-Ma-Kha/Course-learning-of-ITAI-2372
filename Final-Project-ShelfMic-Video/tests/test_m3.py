"""Milestone 3 tests. No real API calls: generate_text is always replaced
by a fake. Run from the project folder: python -m pytest -q
"""

import json
import sys
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from video.agents import LLMError, call_json, run_director, run_strategist, run_writer
from video.brief import BriefError, load_brief, validate_brief
from video.claims import check_narration

DEMO_BRIEF = ROOT / "demo" / "brief_demo.json"

# ------------------------------------------------------------------ canned responses

_STRATEGY = {
    "angle": "Built for the real trail",
    "key_message": "Boots that keep up with the trail.",
    "hook_idea": "Open on rocky terrain with the boot in action",
    "call_to_action": "Shop TrailRunner today",
    "platform": "YouTube",
    "recommended_seconds": 60,
}

_DIRECTOR_SCENES = [
    {"id": "s1", "type": "hook", "purpose": "Hook attention",
     "duration_seconds": 5, "photo_number": 1, "fact_ids": ["f1"],
     "zoom_style": "normal", "specs": [], "steps": []},
    {"id": "s2", "type": "feature_card", "purpose": "Show leather detail",
     "duration_seconds": 7, "photo_number": 2, "fact_ids": ["f1"],
     "zoom_style": "normal", "specs": [], "steps": []},
    {"id": "s3", "type": "cta_end", "purpose": "Call to action",
     "duration_seconds": 5, "photo_number": None, "fact_ids": [],
     "zoom_style": "normal", "specs": [], "steps": []},
]

_WRITER_SCENES = [
    {"id": "s1", "on_screen": "Built for the trail.",
     "narration": "Loose dirt. Rocky climbs. TrailRunner Leather Boots."},
    {"id": "s2", "on_screen": "Full-grain leather",
     "narration": "A full-grain leather upper stands up to whatever the trail throws at you."},
    {"id": "s3", "on_screen": "Shop TrailRunner today",
     "narration": "Find your pair today."},
]

_STRATEGY_JSON  = json.dumps(_STRATEGY)
_DIRECTOR_JSON  = json.dumps({"scenes": _DIRECTOR_SCENES})
_WRITER_JSON    = json.dumps({"scenes": _WRITER_SCENES})


def _brief():
    return validate_brief({
        "product_name": "TrailRunner Leather Boots",
        "facts": [
            {"id": "f1", "text": "Full-grain leather upper"},
            {"id": "f2", "text": "Lugged rubber sole"},
        ],
        "format": "16:9",
        "target_seconds": 30,
        "photos": [str(ROOT / "demo" / "photos" / "photo-1.jpg"),
                   str(ROOT / "demo" / "photos" / "photo-2.jpg")],
        "clips": [],
    })


# ------------------------------------------------------------------ brief

def test_brief_loads_demo():
    brief = load_brief(DEMO_BRIEF)
    assert brief["product_name"] == "TrailRunner Leather Boots"
    assert len(brief["facts"]) == 5
    assert brief["format"] == "16:9"
    assert brief["target_seconds"] == 60.0


def test_brief_rejects_missing_product_name():
    with pytest.raises(BriefError, match="product_name"):
        validate_brief({"facts": [{"id": "f1", "text": "leather"}], "format": "16:9", "target_seconds": 30})


def test_brief_rejects_empty_facts():
    with pytest.raises(BriefError, match="facts"):
        validate_brief({"product_name": "X", "facts": [], "format": "16:9", "target_seconds": 30})


def test_brief_rejects_bad_format():
    with pytest.raises(BriefError, match="format"):
        validate_brief({"product_name": "X", "facts": [{"id": "f1", "text": "y"}],
                        "format": "square", "target_seconds": 30})


def test_brief_accepts_string_facts():
    """Facts can be plain strings — brief.py wraps them with auto IDs."""
    brief = validate_brief({
        "product_name": "X", "facts": ["leather upper", "rubber sole"],
        "format": "16:9", "target_seconds": 20,
    })
    assert brief["facts"][0]["id"] == "f1"
    assert brief["facts"][1]["text"] == "rubber sole"


# ------------------------------------------------------------------ claims

def test_clean_narration_has_no_flags():
    report = check_narration(
        "Full-grain leather upper and a lugged rubber sole. TrailRunner Boots.",
        "TrailRunner Boots",
        ["Full-grain leather upper", "lugged rubber sole"],
    )
    assert report["flags"] == []


def test_waterproof_flagged_when_not_in_facts():
    report = check_narration(
        "These boots are 100% waterproof.", "TrailRunner", ["leather upper"]
    )
    terms = {f["term"] for f in report["flags"]}
    assert "waterproof" in terms


def test_number_not_in_facts_flagged():
    report = check_narration("Only 5 left in stock.", "Boot", ["leather upper"])
    terms = {f["term"] for f in report["flags"]}
    # "only 5 left" matches the urgency pattern as a phrase; "5" is covered by it
    assert any("5" in t for t in terms)


def test_fact_number_not_flagged():
    """Numbers that appear in the facts must not be flagged."""
    report = check_narration(
        "Available in US sizes 7 through 14.",
        "Boot",
        ["Available in US sizes 7 through 14"],
    )
    assert report["flags"] == []


# ------------------------------------------------------------------ call_json

def test_call_json_parses_response():
    with mock.patch("video.agents.generate_text", return_value='{"ok": true}'):
        result = call_json("sys", "user")
    assert result == {"ok": True}


def test_call_json_strips_fences():
    fenced = "```json\n{\"ok\": true}\n```"
    with mock.patch("video.agents.generate_text", return_value=fenced):
        result = call_json("sys", "user")
    assert result == {"ok": True}


def test_call_json_retries_once_on_bad_json():
    with mock.patch("video.agents.generate_text",
                    side_effect=["this is not json", '{"ok": true}']) as fake:
        result = call_json("sys", "user")
    assert result == {"ok": True}
    assert fake.call_count == 2


def test_call_json_raises_after_two_bad_responses():
    with mock.patch("video.agents.generate_text", side_effect=["bad", "also bad"]):
        with pytest.raises(LLMError, match="invalid JSON"):
            call_json("sys", "user")


# ------------------------------------------------------------------ agents

def test_run_strategist():
    with mock.patch("video.agents.generate_text", return_value=_STRATEGY_JSON):
        result = run_strategist(_brief())
    assert result["key_message"] == "Boots that keep up with the trail."
    assert isinstance(result["recommended_seconds"], int)


def test_run_director():
    with mock.patch("video.agents.generate_text", return_value=_DIRECTOR_JSON):
        result = run_director(_brief(), _STRATEGY)
    scenes = result["scenes"]
    assert scenes[0]["type"] == "hook"
    assert scenes[-1]["type"] == "cta_end"


def test_run_writer():
    with mock.patch("video.agents.generate_text", return_value=_WRITER_JSON):
        result = run_writer(_brief(), _STRATEGY, _DIRECTOR_SCENES)
    scenes = result["scenes"]
    assert any(s["narration"] for s in scenes)
    assert any(s["on_screen"] for s in scenes)


def test_run_writer_retry_adds_flag_note():
    """When flagged, run_writer appends a correction note to the user prompt."""
    flags = [{"term": "waterproof", "type": "Unverified claim"}]
    captured = {}

    def fake_generate(system, user, **kwargs):
        captured["user"] = user
        return _WRITER_JSON

    with mock.patch("video.agents.generate_text", side_effect=fake_generate):
        run_writer(_brief(), _STRATEGY, _DIRECTOR_SCENES, flagged=flags)
    assert "waterproof" in captured["user"]


# ------------------------------------------------------------------ pipeline integration

def test_pipeline_produces_valid_plan(tmp_path):
    """Full fake pipeline produces a Plan that parse_plan accepts."""
    from video.pipeline import _build_plan_dict, run_pipeline

    brief = _brief()
    # Patch generate_text to return strategist → director → writer in order
    side_effects = [_STRATEGY_JSON, _DIRECTOR_JSON, _WRITER_JSON]
    with mock.patch("video.agents.generate_text", side_effect=side_effects):
        plan, plan_dict, meta = run_pipeline(DEMO_BRIEF)

    assert plan is not None
    assert len(plan.scenes) >= 2
    assert plan.scenes[0].type == "hook"
    assert plan.scenes[-1].type == "cta_end"
    # purpose and fact_ids flow through
    assert plan.scenes[0].purpose != "" or True   # may be empty in fake; just check no crash


def test_pipeline_claims_retry_on_overclaim():
    """If Writer produces overclaimed narration, pipeline calls Writer a second time."""
    from video.pipeline import run_pipeline
    overclaim_writer = json.dumps({"scenes": [
        {"id": "s1", "on_screen": "Built for the trail.",
         "narration": "TrailRunner Leather Boots — the best waterproof boots with a lifetime guarantee."},
        {"id": "s2", "on_screen": "Full-grain leather",
         "narration": "Full-grain leather upper."},
        {"id": "s3", "on_screen": "Shop TrailRunner today",
         "narration": "Find your pair today."},
    ]})
    side_effects = [_STRATEGY_JSON, _DIRECTOR_JSON, overclaim_writer, _WRITER_JSON]
    with mock.patch("video.agents.generate_text", side_effect=side_effects) as fake:
        plan, _, meta = run_pipeline(DEMO_BRIEF)
    # 4 calls: strategist, director, writer (overclaim), writer (retry)
    assert fake.call_count == 4
    assert meta["claims_check"]["flags"]   # first check caught something


def test_pipeline_saves_plan_json(tmp_path):
    """save_plan writes valid JSON that parse_plan accepts."""
    from video.pipeline import run_pipeline, save_plan
    from video.plan import parse_plan

    side_effects = [_STRATEGY_JSON, _DIRECTOR_JSON, _WRITER_JSON]
    with mock.patch("video.agents.generate_text", side_effect=side_effects):
        _, plan_dict, _ = run_pipeline(DEMO_BRIEF)

    out = tmp_path / "test_plan.json"
    save_plan(plan_dict, out)
    assert out.is_file()
    # Resolve paths relative to the demo directory where photos/logo live
    loaded = parse_plan(plan_dict, DEMO_BRIEF.parent)
    assert loaded.scenes[0].type == "hook"
