"""Milestone 4 tests: rule checks, Critic agent, and quality loop.
No real API calls — generate_text and generate_text_groq are always replaced
by fakes. Run from the project folder: python -m pytest -q
"""

import json
import sys
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from video.agents import run_director, run_writer
from video.brief import validate_brief
from video.critic import LLMError, run_critic
from video.rules import check_rules

DEMO_BRIEF = ROOT / "demo" / "brief_demo.json"

# ------------------------------------------------------------------ shared fixtures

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

# Plan scenes as they appear after _build_plan_dict (merge of director + writer)
_PLAN_SCENES = [
    {"id": "s1", "type": "hook", "min_seconds": 5,
     "on_screen": "Built for the trail.",
     "narration": "Loose dirt. Rocky climbs. TrailRunner Leather Boots."},
    {"id": "s2", "type": "feature_card", "min_seconds": 7,
     "on_screen": "Full-grain leather",
     "narration": "A full-grain leather upper stands up to whatever the trail throws at you."},
    {"id": "s3", "type": "cta_end", "min_seconds": 5,
     "on_screen": "Shop TrailRunner today",
     "narration": "Find your pair today."},
]

_STRATEGY_JSON  = json.dumps(_STRATEGY)
_DIRECTOR_JSON  = json.dumps({"scenes": _DIRECTOR_SCENES})
_WRITER_JSON    = json.dumps({"scenes": _WRITER_SCENES})

_CRITIQUE_PASS = {
    "scores": {
        "attention": 4, "branding": 4, "connection": 4, "direction": 4,
        "clarity": 4, "pacing": 4, "platform_fit": 4,
    },
    "issues": [],
    "fixes": [],
}
_CRITIQUE_FAIL = {
    "scores": {
        "attention": 4, "branding": 2, "connection": 4, "direction": 4,
        "clarity": 4, "pacing": 4, "platform_fit": 4,
    },
    "issues": ["Branding is weak: product name only appears at the end."],
    "fixes": ["Mention the product name in the hook narration."],
}
_CRITIQUE_PASS_JSON = json.dumps(_CRITIQUE_PASS)
_CRITIQUE_FAIL_JSON = json.dumps(_CRITIQUE_FAIL)


def _brief():
    return validate_brief({
        "product_name": "TrailRunner Leather Boots",
        "facts": [
            {"id": "f1", "text": "Full-grain leather upper"},
            {"id": "f2", "text": "Lugged rubber sole"},
        ],
        "format": "16:9",
        "target_seconds": 30,
        "photos": ["photo-1.jpg", "photo-2.jpg"],
        "clips": [],
    })


# ------------------------------------------------------------------ rules

def test_rules_clean_plan_passes():
    issues = check_rules(_brief(), _PLAN_SCENES)
    assert issues == []


def test_rules_missing_hook_flagged():
    scenes = [
        {"id": "s1", "type": "product_hero", "min_seconds": 5,
         "on_screen": "TrailRunner", "narration": "TrailRunner Leather Boots."},
        {"id": "s2", "type": "cta_end", "min_seconds": 5, "on_screen": "", "narration": ""},
    ]
    issues = check_rules(_brief(), scenes)
    assert any("hook" in i for i in issues)


def test_rules_missing_cta_end_flagged():
    scenes = [
        {"id": "s1", "type": "hook", "min_seconds": 5,
         "on_screen": "TrailRunner", "narration": "TrailRunner Leather Boots."},
        {"id": "s2", "type": "feature_card", "min_seconds": 7,
         "on_screen": "Leather", "narration": "Full-grain leather upper."},
    ]
    issues = check_rules(_brief(), scenes)
    assert any("cta_end" in i for i in issues)


def test_rules_brand_not_in_first_5s_flagged():
    scenes = [
        {"id": "s1", "type": "hook", "min_seconds": 6,
         "on_screen": "Adventure awaits", "narration": "Rocky terrain ahead."},
        {"id": "s2", "type": "cta_end", "min_seconds": 5,
         "on_screen": "Shop now", "narration": "TrailRunner Leather Boots."},
    ]
    issues = check_rules(_brief(), scenes)
    assert any("brand" in i.lower() or "product name" in i.lower() for i in issues)


def test_rules_brand_in_on_screen_passes():
    """Brand name in on_screen text counts, not just narration."""
    scenes = [
        {"id": "s1", "type": "hook", "min_seconds": 5,
         "on_screen": "TrailRunner Leather Boots", "narration": ""},
        {"id": "s2", "type": "cta_end", "min_seconds": 5, "on_screen": "", "narration": ""},
    ]
    issues = check_rules(_brief(), scenes)
    assert not any("brand" in i.lower() or "5 seconds" in i for i in issues)


def test_rules_narration_over_budget_flagged():
    long_narration = " ".join(["word"] * 50)   # 50 words in a 5 s scene (budget ≈ 13.75)
    scenes = [
        {"id": "s1", "type": "hook", "min_seconds": 5,
         "on_screen": "TrailRunner", "narration": f"TrailRunner Boots. {long_narration}"},
        {"id": "s2", "type": "cta_end", "min_seconds": 5, "on_screen": "", "narration": ""},
    ]
    issues = check_rules(_brief(), scenes)
    assert any("s1" in i and "words" in i for i in issues)


def test_rules_on_screen_over_6_words_flagged():
    scenes = [
        {"id": "s1", "type": "hook", "min_seconds": 5,
         "on_screen": "TrailRunner Leather Boots are great for hiking",
         "narration": "TrailRunner Leather Boots."},
        {"id": "s2", "type": "cta_end", "min_seconds": 5, "on_screen": "", "narration": ""},
    ]
    issues = check_rules(_brief(), scenes)
    assert any("s1" in i and "on_screen" in i for i in issues)


def test_rules_empty_scenes_flagged():
    issues = check_rules(_brief(), [])
    assert any("no scenes" in i.lower() for i in issues)


# ------------------------------------------------------------------ agents with critique

def test_run_director_with_critique():
    """Critique feedback is included in the Director user prompt."""
    critique = {"issues": ["Branding is weak"], "fixes": ["Add product name in hook"]}
    captured = {}

    def fake_generate(system, user, **kwargs):
        captured["user"] = user
        return _DIRECTOR_JSON

    with mock.patch("video.agents.generate_text", side_effect=fake_generate):
        run_director(_brief(), _STRATEGY, critique=critique)
    assert "Branding is weak" in captured["user"]
    assert "Add product name in hook" in captured["user"]


def test_run_writer_with_critique():
    """Critique feedback is included in the Writer user prompt."""
    critique = {"issues": ["Pacing is slow"], "fixes": ["Shorten hook to 3 s"]}
    captured = {}

    def fake_generate(system, user, **kwargs):
        captured["user"] = user
        return _WRITER_JSON

    with mock.patch("video.agents.generate_text", side_effect=fake_generate):
        run_writer(_brief(), _STRATEGY, _DIRECTOR_SCENES, critique=critique)
    assert "Pacing is slow" in captured["user"]


def test_run_writer_critique_and_flagged_both_appear():
    """Both claims-flag note and critique note appear when both are set."""
    flags = [{"term": "waterproof", "type": "Unverified claim"}]
    critique = {"issues": ["Branding weak"], "fixes": ["Fix it"]}
    captured = {}

    def fake_generate(system, user, **kwargs):
        captured["user"] = user
        return _WRITER_JSON

    with mock.patch("video.agents.generate_text", side_effect=fake_generate):
        run_writer(_brief(), _STRATEGY, _DIRECTOR_SCENES, flagged=flags, critique=critique)
    assert "waterproof" in captured["user"]
    assert "Branding weak" in captured["user"]


# ------------------------------------------------------------------ critic agent

def test_run_critic_passes():
    with mock.patch("video.critic.generate_text_groq", return_value=_CRITIQUE_PASS_JSON):
        result = run_critic(_brief(), _STRATEGY, _PLAN_SCENES)
    assert result["passed"] is True
    assert result["scores"]["branding"] == 4
    assert result["average"] == 4.0


def test_run_critic_fails_low_score():
    with mock.patch("video.critic.generate_text_groq", return_value=_CRITIQUE_FAIL_JSON):
        result = run_critic(_brief(), _STRATEGY, _PLAN_SCENES)
    assert result["passed"] is False
    assert result["scores"]["branding"] == 2
    assert len(result["issues"]) >= 1


def test_run_critic_strips_fences():
    fenced = f"```json\n{_CRITIQUE_PASS_JSON}\n```"
    with mock.patch("video.critic.generate_text_groq", return_value=fenced):
        result = run_critic(_brief(), _STRATEGY, _PLAN_SCENES)
    assert result["passed"] is True


def test_run_critic_retries_on_bad_json():
    with mock.patch("video.critic.generate_text_groq",
                    side_effect=["not json", _CRITIQUE_PASS_JSON]) as fake:
        result = run_critic(_brief(), _STRATEGY, _PLAN_SCENES)
    assert result["passed"] is True
    assert fake.call_count == 2


def test_run_critic_raises_after_two_bad_responses():
    with mock.patch("video.critic.generate_text_groq", side_effect=["bad", "also bad"]):
        with pytest.raises(LLMError):
            run_critic(_brief(), _STRATEGY, _PLAN_SCENES)


def test_run_critic_clamps_scores():
    """Scores outside 1–5 are clamped."""
    out_of_range = json.dumps({
        "scores": {
            "attention": 10, "branding": 0, "connection": 4, "direction": 4,
            "clarity": 4, "pacing": 4, "platform_fit": 4,
        },
        "issues": [], "fixes": [],
    })
    with mock.patch("video.critic.generate_text_groq", return_value=out_of_range):
        result = run_critic(_brief(), _STRATEGY, _PLAN_SCENES)
    assert result["scores"]["attention"] == 5
    assert result["scores"]["branding"] == 1


# ------------------------------------------------------------------ pipeline quality loop

def test_pipeline_m4_passes_first_round():
    """Critic passes on first attempt — no revision round."""
    from video.pipeline import run_pipeline

    llm_calls = [_STRATEGY_JSON, _DIRECTOR_JSON, _WRITER_JSON]
    with mock.patch("video.agents.generate_text", side_effect=llm_calls) as fake_llm, \
         mock.patch("video.critic.generate_text_groq",
                    return_value=_CRITIQUE_PASS_JSON) as fake_groq:
        plan, _, meta = run_pipeline(DEMO_BRIEF)

    assert fake_llm.call_count == 3
    assert fake_groq.call_count == 1
    assert meta["critique"]["final_passed"] is True
    assert len(meta["critique"]["rounds"]) == 1
    assert meta["critique"]["rounds"][0]["round"] == 1


def test_pipeline_m4_revises_on_critic_fail():
    """Critic fails round 1 → Director+Writer revise → Critic passes round 2."""
    from video.pipeline import run_pipeline

    # S, D, W (initial), D (revised), W (revised)
    llm_calls = [_STRATEGY_JSON, _DIRECTOR_JSON, _WRITER_JSON,
                 _DIRECTOR_JSON, _WRITER_JSON]
    groq_calls = [_CRITIQUE_FAIL_JSON, _CRITIQUE_PASS_JSON]

    with mock.patch("video.agents.generate_text", side_effect=llm_calls) as fake_llm, \
         mock.patch("video.critic.generate_text_groq",
                    side_effect=groq_calls) as fake_groq:
        plan, _, meta = run_pipeline(DEMO_BRIEF)

    assert fake_llm.call_count == 5
    assert fake_groq.call_count == 2
    assert meta["critique"]["final_passed"] is True
    assert len(meta["critique"]["rounds"]) == 2
    assert meta["critique"]["rounds"][0]["passed"] is False
    assert meta["critique"]["rounds"][1]["passed"] is True


def test_pipeline_m4_max_two_rounds():
    """Both rounds fail — pipeline returns without crashing, final_passed is False."""
    from video.pipeline import run_pipeline

    llm_calls = [_STRATEGY_JSON, _DIRECTOR_JSON, _WRITER_JSON,
                 _DIRECTOR_JSON, _WRITER_JSON]
    groq_calls = [_CRITIQUE_FAIL_JSON, _CRITIQUE_FAIL_JSON]

    with mock.patch("video.agents.generate_text", side_effect=llm_calls) as fake_llm, \
         mock.patch("video.critic.generate_text_groq",
                    side_effect=groq_calls) as fake_groq:
        plan, _, meta = run_pipeline(DEMO_BRIEF)

    assert fake_llm.call_count == 5
    assert fake_groq.call_count == 2
    assert meta["critique"]["final_passed"] is False
    assert len(meta["critique"]["rounds"]) == 2


def test_pipeline_m4_critique_carries_issues():
    """Issues from round 1 are passed as critique to the revised Director."""
    from video.pipeline import run_pipeline

    groq_calls = [_CRITIQUE_FAIL_JSON, _CRITIQUE_PASS_JSON]
    captured = []

    def spy_director(brief, strategy, critique=None):
        captured.append(critique)
        return {"scenes": _DIRECTOR_SCENES}

    with mock.patch("video.pipeline.run_strategist", return_value=_STRATEGY), \
         mock.patch("video.pipeline.run_director", side_effect=spy_director), \
         mock.patch("video.pipeline.run_writer", return_value={"scenes": _WRITER_SCENES}), \
         mock.patch("video.critic.generate_text_groq", side_effect=groq_calls):
        run_pipeline(DEMO_BRIEF)

    # First call: no critique; second call: critique with issues from round 1
    assert captured[0] is None
    assert captured[1] is not None
    assert any("Branding" in issue for issue in captured[1].get("issues", []))


def test_pipeline_m4_groq_key_missing_skips_critic():
    """When GROQ_API_KEY is absent, the Critic is skipped and pipeline succeeds."""
    from video.pipeline import run_pipeline
    import video.llm as _llm

    llm_calls = [_STRATEGY_JSON, _DIRECTOR_JSON, _WRITER_JSON]

    # generate_text_groq raises LLMError when no key — simulate that
    with mock.patch("video.agents.generate_text", side_effect=llm_calls), \
         mock.patch("video.critic.generate_text_groq",
                    side_effect=__import__("video.llm", fromlist=["LLMError"]).LLMError(
                        "No Groq API key found.")):
        plan, _, meta = run_pipeline(DEMO_BRIEF)

    assert plan is not None
    # Critic was skipped — the plan still builds, but it is NOT marked as passed
    assert meta["critique"]["critic_skipped"] is True
    assert meta["critique"]["final_passed"] is False


def test_pipeline_m4_saves_critique_json(tmp_path):
    """save_critique writes valid JSON that can be loaded back."""
    from video.pipeline import run_pipeline, save_critique

    llm_calls = [_STRATEGY_JSON, _DIRECTOR_JSON, _WRITER_JSON]
    with mock.patch("video.agents.generate_text", side_effect=llm_calls), \
         mock.patch("video.critic.generate_text_groq",
                    return_value=_CRITIQUE_PASS_JSON):
        _, _, meta = run_pipeline(DEMO_BRIEF)

    out = tmp_path / "critique.json"
    save_critique(meta["critique"], out)
    assert out.is_file()

    data = json.loads(out.read_text(encoding="utf-8"))
    assert "rounds" in data
    assert "final_passed" in data
    assert data["final_passed"] is True
    assert data["rounds"][0]["round"] == 1
