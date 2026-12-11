"""Milestone 8 tests: evaluation module + Flask rating/report routes.
No real API calls. Run from the project folder: python -m pytest -q
"""

import json
import sys
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import app as _app_module
from video.eval import build_eval_report, rubric_avg, save_eval_report

DEMO_BRIEF = ROOT / "demo" / "brief_demo.json"

# ── Shared fixtures ──────────────────────────────────────────────────────────

_ONE_ROUND_META = {
    "seconds": 12.5,
    "claims_check": {"flags": [{"term": "waterproof"}]},
    "critique": {
        "final_passed": True,
        "rounds": [
            {"round": 1, "scores": {
                "attention": 4, "branding": 3, "connection": 4,
                "direction": 3, "clarity": 4, "pacing": 3, "platform_fit": 4,
            }, "passed": True, "issues": []},
        ],
    },
}

_TWO_ROUND_META = {
    "seconds": 18.3,
    "claims_check": {"flags": []},
    "critique": {
        "final_passed": True,
        "rounds": [
            {"round": 1, "scores": {
                "attention": 3, "branding": 2, "connection": 3,
                "direction": 3, "clarity": 3, "pacing": 3, "platform_fit": 3,
            }, "passed": False, "issues": ["Branding too low"]},
            {"round": 2, "scores": {
                "attention": 4, "branding": 4, "connection": 4,
                "direction": 4, "clarity": 4, "pacing": 4, "platform_fit": 4,
            }, "passed": True, "issues": []},
        ],
    },
}

_RENDER_REPORT = {"render_seconds": 7.2}

# ── eval.rubric_avg ──────────────────────────────────────────────────────────

def test_rubric_avg_normal():
    assert rubric_avg({"a": 4, "b": 3, "c": 5}) == 4.0

def test_rubric_avg_empty():
    assert rubric_avg({}) == 0.0

def test_rubric_avg_one():
    assert rubric_avg({"x": 5}) == 5.0


# ── build_eval_report ────────────────────────────────────────────────────────

def test_eval_empty_meta():
    rep = build_eval_report({})
    assert rep["rubric_before"] == {}
    assert rep["rubric_after"]  == {}
    assert rep["rubric_delta"]  == {}
    assert rep["avg_before"]    == 0.0
    assert rep["avg_after"]     == 0.0
    assert rep["critic_rounds"] == 0
    assert rep["claims_caught"] == 0
    assert rep["cost_usd"]      == 0.0


def test_eval_one_round():
    rep = build_eval_report(_ONE_ROUND_META)
    assert rep["critic_rounds"]    == 1
    assert rep["rubric_before"]    == rep["rubric_after"]
    assert rep["avg_before"]       == rep["avg_after"]
    assert all(v == 0 for v in rep["rubric_delta"].values())
    assert rep["claims_caught"]    == 1
    assert rep["pipeline_seconds"] == 12.5
    assert rep["final_passed"]     is True


def test_eval_two_rounds_shows_improvement():
    rep = build_eval_report(_TWO_ROUND_META)
    assert rep["critic_rounds"] == 2
    assert rep["avg_after"]  > rep["avg_before"]
    # branding went from 2 to 4 → delta +2
    assert rep["rubric_delta"]["branding"] == 2
    assert rep["claims_caught"] == 0


def test_eval_includes_render_seconds():
    rep = build_eval_report(_ONE_ROUND_META, _RENDER_REPORT)
    assert rep["render_seconds"] == 7.2


def test_eval_render_seconds_zero_without_report():
    rep = build_eval_report(_ONE_ROUND_META)
    assert rep["render_seconds"] == 0.0


def test_eval_cost_always_zero():
    rep = build_eval_report(_TWO_ROUND_META, _RENDER_REPORT)
    assert rep["cost_usd"] == 0.0


def test_eval_all_keys_present():
    rep = build_eval_report(_TWO_ROUND_META)
    for key in ("rubric_before", "rubric_after", "rubric_delta",
                "avg_before", "avg_after", "critic_rounds", "final_passed",
                "claims_caught", "pipeline_seconds", "render_seconds", "cost_usd"):
        assert key in rep, f"missing key: {key}"


# ── save_eval_report ─────────────────────────────────────────────────────────

def test_save_eval_report(tmp_path):
    rep = build_eval_report(_ONE_ROUND_META)
    path = save_eval_report(rep, tmp_path / "eval.json")
    assert path.is_file()
    loaded = json.loads(path.read_text(encoding="utf-8"))
    assert loaded["cost_usd"] == 0.0
    assert loaded["claims_caught"] == 1


# ── Flask fixtures ───────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def reset_state():
    _app_module._state.clear()
    _app_module._job.update(
        {"status": "idle", "message": "", "error": "", "redirect": ""})
    yield


@pytest.fixture
def client():
    _app_module.app.config["TESTING"] = True
    with _app_module.app.test_client() as c:
        yield c


# ── /report route ────────────────────────────────────────────────────────────

def test_report_redirects_when_no_state(client):
    r = client.get("/report")
    assert r.status_code == 302


def test_report_200_with_meta(client):
    _app_module._state["meta"] = _ONE_ROUND_META
    r = client.get("/report")
    assert r.status_code == 200
    assert b"Evaluation" in r.data or b"evaluation" in r.data.lower()


def test_report_shows_claims_caught(client):
    _app_module._state["meta"] = _ONE_ROUND_META
    r = client.get("/report")
    assert b"1" in r.data   # 1 claim flagged


def test_report_shows_zero_cost(client):
    _app_module._state["meta"] = _ONE_ROUND_META
    r = client.get("/report")
    assert b"$0" in r.data or b"0.0" in r.data


# ── /rate route ──────────────────────────────────────────────────────────────

def test_rate_200(client):
    r = client.get("/rate")
    assert r.status_code == 200
    assert b"attention" in r.data.lower()


def test_rate_has_abcd_criteria(client):
    r = client.get("/rate")
    for criterion in (b"attention", b"branding", b"connection", b"direction"):
        assert criterion in r.data.lower()


# ── /rate/submit route ───────────────────────────────────────────────────────

def test_rate_submit_no_run_dir_redirects(client):
    r = client.post("/rate/submit", data={
        "rater": "Alex", "attention": "4", "branding": "5",
        "connection": "4", "direction": "5",
    })
    assert r.status_code == 302


def test_rate_submit_saves_rating(client, tmp_path):
    runs_dir = ROOT / "runs"
    run_subdir = runs_dir / "_test_rating_run"
    run_subdir.mkdir(parents=True, exist_ok=True)
    _app_module._state["run_dir"] = "_test_rating_run"

    try:
        r = client.post("/rate/submit", data={
            "rater": "Jordan",
            "attention": "5", "branding": "4",
            "connection": "4", "direction": "5",
            "comments": "Great video!",
        })
        assert r.status_code == 302
        assert "/ratings" in r.headers["Location"]

        ratings_path = run_subdir / "ratings.json"
        assert ratings_path.is_file()
        ratings = json.loads(ratings_path.read_text(encoding="utf-8"))
        assert len(ratings) == 1
        assert ratings[0]["rater"] == "Jordan"
        assert ratings[0]["scores"]["attention"] == 5
        assert ratings[0]["comments"] == "Great video!"
    finally:
        import shutil
        shutil.rmtree(run_subdir, ignore_errors=True)


def test_rate_submit_anonymous_fallback(client, tmp_path):
    runs_dir = ROOT / "runs"
    run_subdir = runs_dir / "_test_anon_run"
    run_subdir.mkdir(parents=True, exist_ok=True)
    _app_module._state["run_dir"] = "_test_anon_run"

    try:
        client.post("/rate/submit", data={
            "rater": "",   # empty → "anonymous"
            "attention": "3", "branding": "3",
            "connection": "3", "direction": "3",
        })
        ratings_path = run_subdir / "ratings.json"
        ratings = json.loads(ratings_path.read_text(encoding="utf-8"))
        assert ratings[0]["rater"] == "anonymous"
    finally:
        import shutil
        shutil.rmtree(run_subdir, ignore_errors=True)


def test_rate_submit_clamps_scores(client):
    runs_dir = ROOT / "runs"
    run_subdir = runs_dir / "_test_clamp_run"
    run_subdir.mkdir(parents=True, exist_ok=True)
    _app_module._state["run_dir"] = "_test_clamp_run"

    try:
        client.post("/rate/submit", data={
            "attention": "99", "branding": "-5",
            "connection": "3", "direction": "3",
        })
        ratings_path = run_subdir / "ratings.json"
        ratings = json.loads(ratings_path.read_text(encoding="utf-8"))
        assert ratings[0]["scores"]["attention"] == 5
        assert ratings[0]["scores"]["branding"]  == 1
    finally:
        import shutil
        shutil.rmtree(run_subdir, ignore_errors=True)


# ── /ratings route ───────────────────────────────────────────────────────────

def test_ratings_200_no_ratings(client):
    r = client.get("/ratings")
    assert r.status_code == 200


def test_ratings_shows_no_ratings_message(client):
    r = client.get("/ratings")
    assert b"No ratings" in r.data or b"no ratings" in r.data.lower() or b"first" in r.data.lower()


def test_ratings_shows_aggregate(client, tmp_path):
    runs_dir = ROOT / "runs"
    run_subdir = runs_dir / "_test_agg_run"
    run_subdir.mkdir(parents=True, exist_ok=True)
    _app_module._state["run_dir"] = "_test_agg_run"

    ratings_data = [
        {"rater": "A", "scores": {"attention": 4, "branding": 4, "connection": 4, "direction": 4}, "avg": 4.0, "comments": ""},
        {"rater": "B", "scores": {"attention": 2, "branding": 2, "connection": 2, "direction": 2}, "avg": 2.0, "comments": ""},
    ]
    (run_subdir / "ratings.json").write_text(
        json.dumps(ratings_data, ensure_ascii=False), encoding="utf-8")

    try:
        r = client.get("/ratings")
        assert r.status_code == 200
        assert b"3.0" in r.data   # avg of (4+2)/2 = 3.0
    finally:
        import shutil
        shutil.rmtree(run_subdir, ignore_errors=True)


# ── pipeline CLI saves eval.json ─────────────────────────────────────────────

def test_pipeline_main_saves_eval_json(tmp_path):
    """pipeline main() writes eval.json next to the plan."""
    from video.llm import LLMError

    _STRATEGY_JSON = json.dumps({
        "angle": "Built for the real trail", "key_message": "Boots.",
        "hook_idea": "Rocky terrain", "call_to_action": "Shop today",
        "platform": "YouTube", "recommended_seconds": 60,
    })
    _DIRECTOR_JSON = json.dumps({"scenes": [
        {"id": "s1", "type": "hook", "purpose": "Hook", "duration_seconds": 5,
         "photo_number": 1, "fact_ids": [], "zoom_style": "normal", "specs": [], "steps": []},
        {"id": "s2", "type": "cta_end", "purpose": "CTA", "duration_seconds": 5,
         "photo_number": None, "fact_ids": [], "zoom_style": "normal", "specs": [], "steps": []},
    ]})
    _WRITER_JSON = json.dumps({"scenes": [
        {"id": "s1", "on_screen": "Built for the trail.", "narration": "TrailRunner Boots."},
        {"id": "s2", "on_screen": "Shop TrailRunner today", "narration": "Find your pair."},
    ]})
    _CRITIQUE_JSON = json.dumps({
        "scores": {c: 4 for c in
                   ["attention","branding","connection","direction",
                    "clarity","pacing","platform_fit"]},
        "issues": [], "fixes": [],
    })

    out_plan = tmp_path / "plan.json"
    with mock.patch("video.agents.generate_text",
                    side_effect=[_STRATEGY_JSON, _DIRECTOR_JSON, _WRITER_JSON]), \
         mock.patch("video.critic.generate_text_groq", return_value=_CRITIQUE_JSON), \
         mock.patch("video.vision.generate_text_vision", side_effect=LLMError("no key")):
        from video.pipeline import main
        rc = main(["--out", str(out_plan), str(DEMO_BRIEF)])

    assert rc == 0
    eval_path = tmp_path / "eval.json"
    assert eval_path.is_file(), "eval.json not saved by pipeline main()"
    data = json.loads(eval_path.read_text(encoding="utf-8"))
    assert data["cost_usd"] == 0.0
    assert "avg_after" in data
