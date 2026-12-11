"""Milestone 6 tests: chapter_title + recap scene types, cutdown generator, pipeline.
No real API calls. Run from the project folder: python -m pytest -q
"""

import copy
import json
import sys
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from video.cutdown import SCENE_PRIORITY, make_cutdown
from video.llm import LLMError
from video.plan import Brand, Scene, Visual

DEMO_BRIEF = ROOT / "demo" / "brief_demo.json"

# ------------------------------------------------------------------ shared helpers

W, H = 320, 180   # small size for fast scene rendering tests

_BRAND = Brand(
    name="TrailRunner", product_name="TrailRunner Leather Boots",
    primary="#23302A", accent="#C8742C", text="#FFFFFF",
)

_STRATEGY = {
    "angle": "Built for the real trail",
    "key_message": "Boots that keep up with the trail.",
    "hook_idea": "Open on rocky terrain",
    "call_to_action": "Shop TrailRunner today",
    "platform": "YouTube",
    "recommended_seconds": 60,
}
_DIRECTOR_SCENES = [
    {"id": "s1", "type": "hook", "purpose": "Hook",
     "duration_seconds": 5, "photo_number": 1, "fact_ids": ["f1"],
     "zoom_style": "normal", "specs": [], "steps": []},
    {"id": "s2", "type": "feature_card", "purpose": "Feature",
     "duration_seconds": 7, "photo_number": 2, "fact_ids": ["f1"],
     "zoom_style": "normal", "specs": [], "steps": []},
    {"id": "s3", "type": "cta_end", "purpose": "CTA",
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
_CRITIQUE_PASS_JSON = json.dumps({
    "scores": {c: 4 for c in
               ["attention", "branding", "connection", "direction",
                "clarity", "pacing", "platform_fit"]},
    "issues": [], "fixes": [],
})


def _full_plan_dict(format="16:9"):
    """Minimal plan dict with hook + feature_card + chapter_title + recap + cta_end."""
    return {
        "title": "TrailRunner Leather Boots – AI generated",
        "format": format,
        "brand": {"name": "TrailRunner", "product_name": "TrailRunner Leather Boots"},
        "scenes": [
            {"id": "s1", "type": "hook",          "min_seconds": 5.0,
             "on_screen": "Built for the trail.", "narration": "TrailRunner Leather Boots.",
             "visual": {"photo": "photos/photo-1.jpg", "zoom": [1.0, 1.08], "focus": [0.5, 0.5]},
             "purpose": "Hook", "fact_ids": ["f1"]},
            {"id": "s2", "type": "chapter_title", "min_seconds": 4.0,
             "on_screen": "Chapter 1: Trail Performance", "narration": "",
             "visual": {"zoom": [1.0, 1.0], "focus": [0.5, 0.5]},
             "purpose": "Chapter break", "fact_ids": []},
            {"id": "s3", "type": "feature_card",  "min_seconds": 7.0,
             "on_screen": "Full-grain leather", "narration": "Full-grain leather upper.",
             "visual": {"photo": "photos/photo-2.jpg", "zoom": [1.0, 1.08], "focus": [0.5, 0.5]},
             "purpose": "Feature", "fact_ids": ["f1"]},
            {"id": "s4", "type": "recap",          "min_seconds": 6.0,
             "on_screen": "Key Takeaways",
             "narration": "",
             "visual": {"zoom": [1.0, 1.0], "focus": [0.5, 0.5]},
             "specs": ["Full-grain leather upper", "Lugged rubber sole"],
             "purpose": "Recap", "fact_ids": ["f1", "f2"]},
            {"id": "s5", "type": "cta_end",        "min_seconds": 5.0,
             "on_screen": "Shop TrailRunner today", "narration": "Find your pair today.",
             "visual": {"zoom": [1.0, 1.0], "focus": [0.5, 0.5]},
             "purpose": "CTA", "fact_ids": []},
        ],
    }


# ------------------------------------------------------------------ new scene types

def test_chapter_title_scene_renders():
    from video.scenes import ChapterTitleScene
    scene = Scene(id="c1", type="chapter_title", on_screen="Chapter 1: Trail Performance",
                  min_seconds=4.0)
    tpl = ChapterTitleScene(scene, _BRAND, (W, H), 4.0, [], preview=True)
    frame = tpl.frame(0.0)
    assert frame.shape == (H, W, 3)
    frame_mid = tpl.frame(2.0)
    assert frame_mid.shape == (H, W, 3)


def test_chapter_title_scene_no_text():
    """chapter_title renders even with empty on_screen (blank card)."""
    from video.scenes import ChapterTitleScene
    scene = Scene(id="c1", type="chapter_title", on_screen="", min_seconds=3.0)
    tpl = ChapterTitleScene(scene, _BRAND, (W, H), 3.0, [], preview=True)
    frame = tpl.frame(0.0)
    assert frame.shape == (H, W, 3)


def test_chapter_title_scene_tall():
    """chapter_title adapts to 9:16 (tall) format."""
    from video.scenes import ChapterTitleScene
    scene = Scene(id="c1", type="chapter_title", on_screen="Features",
                  min_seconds=4.0)
    W9, H9 = 180, 320
    tpl = ChapterTitleScene(scene, _BRAND, (W9, H9), 4.0, [], preview=True)
    frame = tpl.frame(1.0)
    assert frame.shape == (H9, W9, 3)


def test_recap_scene_renders_with_specs():
    from video.scenes import RecapScene
    scene = Scene(id="r1", type="recap", on_screen="Key Takeaways",
                  specs=["Full-grain leather upper", "Lugged rubber sole"],
                  min_seconds=6.0)
    tpl = RecapScene(scene, _BRAND, (W, H), 6.0, [], preview=True)
    frame = tpl.frame(0.0)
    assert frame.shape == (H, W, 3)
    frame_late = tpl.frame(5.5)
    assert frame_late.shape == (H, W, 3)


def test_recap_scene_default_header():
    """RecapScene shows 'Key Takeaways' when on_screen is empty."""
    from video.scenes import RecapScene
    scene = Scene(id="r1", type="recap", on_screen="",
                  specs=["Full-grain leather upper"],
                  min_seconds=5.0)
    tpl = RecapScene(scene, _BRAND, (W, H), 5.0, [], preview=True)
    # Should not crash and must have a title patch
    assert tpl.title is not None
    frame = tpl.frame(0.0)
    assert frame.shape == (H, W, 3)


def test_plan_accepts_chapter_title_and_recap():
    """parse_plan validates plans containing chapter_title and recap."""
    from video.plan import parse_plan
    plan_data = {
        "title": "Test", "format": "16:9",
        "brand": {"name": "T", "product_name": "T",
                  "primary": "#1F2A24", "accent": "#C8742C", "text": "#FFFFFF"},
        "voice": {"name": "af_heart", "speed": 1.0},
        "scenes": [
            {"id": "s1", "type": "hook",
             "visual": {"photo": str(ROOT / "demo/photos/photo-1.jpg"),
                        "focus": [0.5, 0.5], "zoom": [1.0, 1.08]},
             "on_screen": "Boot", "narration": "TrailRunner Boots.", "min_seconds": 5},
            {"id": "s2", "type": "chapter_title",
             "visual": {}, "on_screen": "Features", "narration": "", "min_seconds": 3},
            {"id": "s3", "type": "recap",
             "visual": {}, "on_screen": "Key Takeaways", "narration": "",
             "specs": ["Leather upper"], "min_seconds": 4},
            {"id": "s4", "type": "cta_end",
             "visual": {}, "on_screen": "Shop now", "narration": "", "min_seconds": 4},
        ],
    }
    plan = parse_plan(plan_data, ROOT / "demo")
    types = [s.type for s in plan.scenes]
    assert "chapter_title" in types
    assert "recap" in types


# ------------------------------------------------------------------ cutdown generator

def test_make_cutdown_keeps_hook_and_cta():
    plan = _full_plan_dict()
    result = make_cutdown(plan, 15, fmt="9:16")
    assert result["scenes"][0]["type"] == "hook"
    assert result["scenes"][-1]["type"] == "cta_end"


def test_make_cutdown_drops_chapter_title():
    plan = _full_plan_dict()
    result = make_cutdown(plan, 30, fmt="9:16")
    types = [s["type"] for s in result["scenes"]]
    assert "chapter_title" not in types


def test_make_cutdown_15s_total_duration():
    """15 s cutdown should fit within 15 s (hook + cta ≤ 10 s, no room for much middle)."""
    plan = _full_plan_dict()
    result = make_cutdown(plan, 15, fmt="9:16")
    total = sum(s["min_seconds"] for s in result["scenes"])
    assert total <= 15.5   # small floating-point slack


def test_make_cutdown_30s_includes_feature():
    """30 s cutdown should include at least one content scene beyond hook + cta."""
    plan = _full_plan_dict()
    result = make_cutdown(plan, 30, fmt="9:16")
    assert len(result["scenes"]) >= 3


def test_make_cutdown_changes_format():
    plan = _full_plan_dict(format="16:9")
    result = make_cutdown(plan, 15, fmt="9:16")
    assert result["format"] == "9:16"
    assert plan["format"] == "16:9"   # original unchanged


def test_make_cutdown_does_not_modify_original():
    plan = _full_plan_dict()
    original_title = plan["title"]
    original_scenes = len(plan["scenes"])
    make_cutdown(plan, 15, fmt="9:16")
    assert plan["title"] == original_title
    assert len(plan["scenes"]) == original_scenes


def test_make_cutdown_title_includes_duration():
    plan = _full_plan_dict()
    result = make_cutdown(plan, 15, fmt="9:16")
    assert "15s" in result["title"]


def test_make_cutdown_prioritises_feature_over_recap():
    """feature_card ranks higher than recap in the priority table."""
    assert SCENE_PRIORITY["feature_card"] > SCENE_PRIORITY["recap"]


def test_make_cutdown_empty_plan():
    plan = {"title": "Empty", "format": "16:9", "brand": {}, "scenes": []}
    result = make_cutdown(plan, 15, fmt="9:16")
    assert result["scenes"] == []
    assert result["format"] == "9:16"


def test_make_cutdown_preserves_scene_order():
    """Middle scenes appear in their original video order, not priority order."""
    plan = _full_plan_dict()
    result = make_cutdown(plan, 60, fmt="9:16")   # generous budget — take everything
    ids = [s["id"] for s in result["scenes"]]
    content_ids = [i for i in ids if i not in ("s1", "s5")]
    # s3 (feature_card) must come before s4 (recap)
    if "s3" in content_ids and "s4" in content_ids:
        assert content_ids.index("s3") < content_ids.index("s4")


# ------------------------------------------------------------------ pipeline integration

def test_pipeline_m6_generates_cutdowns():
    """run_pipeline puts 15s and 30s cutdowns in metadata."""
    from video.pipeline import run_pipeline

    llm_calls = [_STRATEGY_JSON, _DIRECTOR_JSON, _WRITER_JSON]
    with mock.patch("video.agents.generate_text", side_effect=llm_calls), \
         mock.patch("video.critic.generate_text_groq", return_value=_CRITIQUE_PASS_JSON), \
         mock.patch("video.vision.generate_text_vision", side_effect=LLMError("no key")):
        _, plan_dict, meta = run_pipeline(DEMO_BRIEF)

    assert "cutdowns" in meta
    for label in ("15s", "30s"):
        c = meta["cutdowns"][label]
        assert c["format"] == "9:16"
        assert c["scenes"][0]["type"] == "hook"
        assert c["scenes"][-1]["type"] == "cta_end"
        assert "cutdown" in c["title"].lower()


def test_pipeline_m6_saves_cutdown_plans(tmp_path):
    """save_cutdowns writes JSON files next to the main plan."""
    from video.pipeline import run_pipeline, save_cutdowns

    llm_calls = [_STRATEGY_JSON, _DIRECTOR_JSON, _WRITER_JSON]
    with mock.patch("video.agents.generate_text", side_effect=llm_calls), \
         mock.patch("video.critic.generate_text_groq", return_value=_CRITIQUE_PASS_JSON), \
         mock.patch("video.vision.generate_text_vision", side_effect=LLMError("no key")):
        _, _, meta = run_pipeline(DEMO_BRIEF)

    out = tmp_path / "plan.json"
    saved = save_cutdowns(meta["cutdowns"], out)

    assert (tmp_path / "plan_15s.json").is_file()
    assert (tmp_path / "plan_30s.json").is_file()

    # Files are valid JSON with the expected format
    data_15 = json.loads((tmp_path / "plan_15s.json").read_text(encoding="utf-8"))
    assert data_15["format"] == "9:16"
    data_30 = json.loads((tmp_path / "plan_30s.json").read_text(encoding="utf-8"))
    assert data_30["format"] == "9:16"
