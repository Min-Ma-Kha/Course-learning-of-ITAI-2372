"""Milestone 7 tests: Flask UI routes, state transitions, file serving.
No real API calls, no rendering. Run from the project folder: python -m pytest -q
"""

import json
import sys
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import app as _app_module
from video.llm import LLMError

DEMO_BRIEF = ROOT / "demo" / "brief_demo.json"

_STRATEGY_JSON = json.dumps({
    "angle": "Built for the real trail",
    "key_message": "Boots that keep up.",
    "hook_idea": "Open on rocky terrain",
    "call_to_action": "Shop TrailRunner today",
    "platform": "YouTube",
    "recommended_seconds": 60,
})
_DIRECTOR_JSON = json.dumps({"scenes": [
    {"id": "s1", "type": "hook", "purpose": "Hook", "duration_seconds": 5,
     "photo_number": 1, "fact_ids": [], "zoom_style": "normal", "specs": [], "steps": []},
    {"id": "s2", "type": "cta_end", "purpose": "CTA", "duration_seconds": 5,
     "photo_number": None, "fact_ids": [], "zoom_style": "normal", "specs": [], "steps": []},
]})
_WRITER_JSON = json.dumps({"scenes": [
    {"id": "s1", "on_screen": "Built for the trail.", "narration": "TrailRunner Leather Boots."},
    {"id": "s2", "on_screen": "Shop TrailRunner today", "narration": "Find your pair today."},
]})
_CRITIQUE_PASS_JSON = json.dumps({
    "scores": {c: 4 for c in
               ["attention", "branding", "connection", "direction",
                "clarity", "pacing", "platform_fit"]},
    "issues": [], "fixes": [],
})

_PLAN_DICT = {
    "title": "TrailRunner Leather Boots – AI generated",
    "format": "16:9",
    "brand": {"name": "TrailRunner", "product_name": "TrailRunner Leather Boots",
              "primary": "#23302A", "accent": "#C8742C", "text": "#FFFFFF"},
    "voice": {"name": "af_heart", "speed": 1.0},
    "scenes": [
        {"id": "s1", "type": "hook", "on_screen": "Built for the trail.",
         "narration": "TrailRunner Leather Boots.",
         "visual": {"photo": "photos/photo-1.jpg", "zoom": [1.0, 1.08], "focus": [0.5, 0.5]},
         "purpose": "Hook", "fact_ids": [], "min_seconds": 5.0},
        {"id": "s2", "type": "cta_end", "on_screen": "Shop TrailRunner today",
         "narration": "Find your pair today.",
         "visual": {"zoom": [1.0, 1.0], "focus": [0.5, 0.5]},
         "purpose": "CTA", "fact_ids": [], "min_seconds": 5.0},
    ],
}

_REPORT = {
    "title": "TrailRunner Leather Boots – AI generated",
    "format": "16:9",
    "size": [1920, 1080],
    "fps": 15,
    "preview": True,
    "voice_engine": "silent",
    "music": None,
    "total_seconds": 10.0,
    "render_seconds": 2.5,
    "scenes": [
        {"id": "s1", "type": "hook", "duration": 5.0, "voice_seconds": 1.0, "captions": []},
        {"id": "s2", "type": "cta_end", "duration": 5.0, "voice_seconds": 0.8, "captions": []},
    ],
    "files": {"stills": "stills.png", "video": "preview.mp4", "narration": "narration.wav"},
}


@pytest.fixture(autouse=True)
def reset_state():
    """Reset module-level state before each test."""
    _app_module._state.clear()
    _app_module._job.update(
        {"status": "idle", "message": "", "error": "", "redirect": ""})
    yield


@pytest.fixture
def client():
    _app_module.app.config["TESTING"] = True
    with _app_module.app.test_client() as c:
        yield c


# ------------------------------------------------------------------ index

def test_index_200(client):
    r = client.get("/")
    assert r.status_code == 200
    assert b"brief" in r.data.lower()


def test_index_has_form(client):
    r = client.get("/")
    assert b"generate" in r.data.lower()
    assert b"brief_path" in r.data


# ------------------------------------------------------------------ generate

def test_generate_bad_path_returns_400(client):
    r = client.post("/generate", data={"brief_path": "/no/such/file.json"})
    assert r.status_code == 400


def test_generate_empty_path_returns_400(client):
    r = client.post("/generate", data={"brief_path": ""})
    assert r.status_code == 400


def test_generate_demo_starts_job_and_redirects(client):
    with mock.patch("threading.Thread") as mock_thread:
        mock_thread.return_value.start.return_value = None
        r = client.post("/generate", data={"brief_path": "demo"})
    assert r.status_code == 302
    assert "/generating" in r.headers["Location"]
    assert _app_module._job["status"] == "running"


def test_generate_sets_running_status(client):
    with mock.patch("threading.Thread"):
        client.post("/generate", data={"brief_path": "demo"})
    assert _app_module._job["status"] == "running"


# ------------------------------------------------------------------ generating

def test_generating_200(client):
    r = client.get("/generating")
    assert r.status_code == 200
    assert b"poll" in r.data or b"status" in r.data.lower()


# ------------------------------------------------------------------ status

def test_status_idle(client):
    r = client.get("/status")
    assert r.status_code == 200
    data = r.get_json()
    assert data["status"] == "idle"


def test_status_running(client):
    _app_module._job["status"] = "running"
    _app_module._job["message"] = "Working on it…"
    r = client.get("/status")
    data = r.get_json()
    assert data["status"] == "running"
    assert "Working" in data["message"]


def test_status_error(client):
    _app_module._job["status"] = "error"
    _app_module._job["error"] = "Something went wrong."
    r = client.get("/status")
    data = r.get_json()
    assert data["status"] == "error"
    assert "wrong" in data["error"]


def test_status_done_has_redirect(client):
    _app_module._job["status"] = "done"
    _app_module._job["redirect"] = "/plan"
    r = client.get("/status")
    data = r.get_json()
    assert data["status"] == "done"
    assert data["redirect"] == "/plan"


# ------------------------------------------------------------------ plan review

def test_plan_redirects_to_index_when_no_state(client):
    r = client.get("/plan")
    assert r.status_code == 302


def test_plan_200_with_state(client):
    _app_module._state["plan_dict"] = _PLAN_DICT
    _app_module._state["meta"] = {}
    r = client.get("/plan")
    assert r.status_code == 200
    assert b"hook" in r.data
    assert b"cta_end" in r.data


def test_plan_shows_scene_text(client):
    _app_module._state["plan_dict"] = _PLAN_DICT
    _app_module._state["meta"] = {}
    r = client.get("/plan")
    assert b"Built for the trail" in r.data


def test_plan_save_updates_state(client):
    _app_module._state["plan_dict"] = dict(_PLAN_DICT)
    new_plan = dict(_PLAN_DICT)
    new_plan["title"] = "Updated Title"
    r = client.post("/plan/save",
                    data=json.dumps(new_plan),
                    content_type="application/json")
    assert r.status_code == 200
    assert r.get_json()["ok"] is True
    assert _app_module._state["plan_dict"]["title"] == "Updated Title"


def test_plan_save_no_state_returns_400(client):
    r = client.post("/plan/save",
                    data=json.dumps({"title": "x"}),
                    content_type="application/json")
    assert r.status_code == 400


def test_plan_save_no_body_returns_400(client):
    _app_module._state["plan_dict"] = dict(_PLAN_DICT)
    r = client.post("/plan/save", content_type="application/json", data="")
    assert r.status_code == 400


# ------------------------------------------------------------------ preview

def test_plan_preview_redirects_to_index_when_no_state(client):
    r = client.post("/plan/preview")
    assert r.status_code == 302


def test_plan_preview_starts_render_job(client):
    _app_module._state["plan_dict"] = _PLAN_DICT
    _app_module._state["brief_path"] = str(DEMO_BRIEF)
    with mock.patch("threading.Thread") as mock_thread:
        mock_thread.return_value.start.return_value = None
        r = client.post("/plan/preview")
    assert r.status_code == 302
    assert "/preview" in r.headers["Location"]
    assert _app_module._job["status"] == "running"


def test_preview_200(client):
    r = client.get("/preview")
    assert r.status_code == 200


def test_preview_shows_spinner_while_rendering(client):
    r = client.get("/preview")
    assert b"spinner" in r.data or b"poll" in r.data


def test_preview_shows_stills_when_run_dir_set(client):
    _app_module._state["run_dir"] = "test-run"
    _app_module._state["report"] = _REPORT
    r = client.get("/preview")
    assert r.status_code == 200
    assert b"stills.png" in r.data


def test_preview_shows_video_tag_when_done(client):
    _app_module._state["run_dir"] = "test-run"
    _app_module._state["report"] = _REPORT
    r = client.get("/preview")
    assert b"video" in r.data
    assert b"preview.mp4" in r.data


# ------------------------------------------------------------------ approve + final

def test_plan_approve_redirects_to_index_when_no_state(client):
    r = client.post("/plan/approve")
    assert r.status_code == 302


def test_plan_approve_starts_final_render(client):
    _app_module._state["plan_dict"] = _PLAN_DICT
    _app_module._state["brief_path"] = str(DEMO_BRIEF)
    with mock.patch("threading.Thread") as mock_thread:
        mock_thread.return_value.start.return_value = None
        r = client.post("/plan/approve")
    assert r.status_code == 302
    assert "/final" in r.headers["Location"]
    assert _app_module._job["status"] == "running"


def test_final_200(client):
    r = client.get("/final")
    assert r.status_code == 200


def test_final_shows_spinner_while_rendering(client):
    r = client.get("/final")
    assert b"spinner" in r.data or b"poll" in r.data


def test_final_shows_video_when_done(client):
    _app_module._state["run_dir"] = "test-run"
    _app_module._state["report"] = dict(_REPORT, files={"video": "video.mp4", "stills": "stills.png"})
    r = client.get("/final")
    assert r.status_code == 200
    assert b"video.mp4" in r.data


def test_final_shows_duration(client):
    _app_module._state["run_dir"] = "test-run"
    _app_module._state["report"] = dict(_REPORT, files={"video": "video.mp4", "stills": "stills.png"})
    r = client.get("/final")
    assert b"10.0" in r.data


# ------------------------------------------------------------------ file serving

def test_serve_run_file_404(client):
    r = client.get("/runs/nonexistent-folder/file.mp4")
    assert r.status_code == 404


def test_serve_run_file_ok(client, tmp_path):
    runs_dir = ROOT / "runs"
    runs_dir.mkdir(exist_ok=True)
    test_file = runs_dir / "_m7_test_serve.txt"
    test_file.write_text("hello shelfmic", encoding="utf-8")
    try:
        r = client.get("/runs/_m7_test_serve.txt")
        assert r.status_code == 200
        assert b"hello" in r.data
    finally:
        try:
            test_file.unlink()
        except (PermissionError, FileNotFoundError):
            pass  # Windows may hold a brief lock after send_from_directory


# ------------------------------------------------------------------ pipeline job integration

def test_run_pipeline_job_populates_state():
    """_run_pipeline_job writes plan_dict and sets status=done."""
    with mock.patch("video.agents.generate_text",
                    side_effect=[_STRATEGY_JSON, _DIRECTOR_JSON, _WRITER_JSON]), \
         mock.patch("video.critic.generate_text_groq",
                    return_value=_CRITIQUE_PASS_JSON), \
         mock.patch("video.vision.generate_text_vision",
                    side_effect=LLMError("no key")):
        _app_module._run_pipeline_job(str(DEMO_BRIEF))

    assert _app_module._job["status"] == "done"
    assert "plan_dict" in _app_module._state
    assert _app_module._state["plan_dict"]["scenes"][0]["type"] == "hook"
    assert "meta" in _app_module._state


def test_run_pipeline_job_error_on_bad_brief():
    """_run_pipeline_job sets status=error when the brief is missing."""
    _app_module._run_pipeline_job("/no/such/brief.json")
    assert _app_module._job["status"] == "error"
    assert _app_module._job["error"]
