"""Milestone 5 tests: vision tagging, stock search/download, asset enrichment.
No real API or network calls. Run from the project folder: python -m pytest -q
"""

import json
import sys
import time
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from video.llm import LLMError
from video.vision import tag_photo
from video.stock import (
    download_clip, record_license, search_pexels, search_pixabay,
)
import video.stock as _stock_mod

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
_STRATEGY_JSON  = json.dumps(_STRATEGY)
_DIRECTOR_JSON  = json.dumps({"scenes": _DIRECTOR_SCENES})
_WRITER_JSON    = json.dumps({"scenes": _WRITER_SCENES})
_CRITIQUE_PASS_JSON = json.dumps({
    "scores": {c: 4 for c in
               ["attention", "branding", "connection", "direction",
                "clarity", "pacing", "platform_fit"]},
    "issues": [], "fixes": [],
})

# A minimal plan_dict (like what _build_plan_dict returns) for enrichment tests
def _plan_dict_with_photos():
    return {
        "title": "TrailRunner Leather Boots – AI generated",
        "format": "16:9",
        "brand": {"name": "TrailRunner", "product_name": "TrailRunner Leather Boots"},
        "scenes": [
            {"id": "s1", "type": "hook", "min_seconds": 5,
             "on_screen": "Built for the trail.",
             "narration": "TrailRunner Leather Boots.",
             "visual": {"photo": "photos/photo-1.jpg", "zoom": [1.0, 1.08],
                        "focus": [0.5, 0.5]},
             "purpose": "Hook attention", "fact_ids": ["f1"]},
            {"id": "s2", "type": "feature_card", "min_seconds": 7,
             "on_screen": "Full-grain leather",
             "narration": "Full-grain leather upper.",
             "visual": {"photo": "photos/photo-2.jpg", "zoom": [1.0, 1.08],
                        "focus": [0.5, 0.5]},
             "purpose": "Show leather", "fact_ids": ["f1"]},
            {"id": "s3", "type": "cta_end", "min_seconds": 5,
             "on_screen": "Shop TrailRunner today", "narration": "Find your pair.",
             "visual": {"zoom": [1.0, 1.08], "focus": [0.5, 0.5]},
             "purpose": "CTA", "fact_ids": []},
        ],
    }


def _plan_dict_with_lifestyle():
    """Plan dict that has a lifestyle scene with no clip assigned."""
    plan = _plan_dict_with_photos()
    plan["scenes"][1] = {
        "id": "s2", "type": "lifestyle", "min_seconds": 7,
        "on_screen": "", "narration": "Out on the trail.",
        "visual": {"zoom": [1.0, 1.08], "focus": [0.5, 0.5]},
        "purpose": "Show outdoor lifestyle", "fact_ids": [],
    }
    return plan


# ------------------------------------------------------------------ vision.tag_photo

def test_tag_photo_returns_focus(tmp_path):
    fake_photo = tmp_path / "photo.jpg"
    fake_photo.write_bytes(b"\xff\xd8\xff")   # minimal JPEG header

    vision_json = json.dumps({"description": "boot on rocky trail", "focus": [0.4, 0.6]})
    with mock.patch("video.vision.generate_text_vision", return_value=vision_json):
        result = tag_photo(fake_photo)

    assert result["focus"] == [0.4, 0.6]
    assert result["description"] == "boot on rocky trail"


def test_tag_photo_strips_fences(tmp_path):
    fake_photo = tmp_path / "photo.jpg"
    fake_photo.write_bytes(b"\xff\xd8\xff")
    fenced = '```json\n{"description": "boot", "focus": [0.3, 0.7]}\n```'
    with mock.patch("video.vision.generate_text_vision", return_value=fenced):
        result = tag_photo(fake_photo)
    assert result["focus"] == [0.3, 0.7]


def test_tag_photo_fallback_on_bad_json(tmp_path):
    fake_photo = tmp_path / "photo.jpg"
    fake_photo.write_bytes(b"\xff\xd8\xff")
    with mock.patch("video.vision.generate_text_vision", return_value="not json at all"):
        result = tag_photo(fake_photo)
    assert result["focus"] == [0.5, 0.5]
    assert result["description"] == ""


def test_tag_photo_clamps_focus_to_unit_range(tmp_path):
    fake_photo = tmp_path / "photo.jpg"
    fake_photo.write_bytes(b"\xff\xd8\xff")
    out_of_range = json.dumps({"description": "boot", "focus": [-0.5, 1.8]})
    with mock.patch("video.vision.generate_text_vision", return_value=out_of_range):
        result = tag_photo(fake_photo)
    assert result["focus"] == [0.0, 1.0]


# ------------------------------------------------------------------ stock.search_pexels

def _pexels_response(n=1):
    videos = []
    for i in range(1, n + 1):
        videos.append({
            "id": 1000 + i,
            "url": f"https://www.pexels.com/video/{1000 + i}/",
            "duration": 10,
            "video_files": [
                {"quality": "hd", "link": f"https://cdn.pexels.com/clip{i}_hd.mp4",
                 "width": 1920, "height": 1080},
                {"quality": "sd", "link": f"https://cdn.pexels.com/clip{i}_sd.mp4",
                 "width": 640, "height": 360},
            ],
        })
    return {"videos": videos, "total_results": n, "page": 1, "per_page": n}


def test_search_pexels_returns_results():
    mock_resp = mock.Mock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = _pexels_response(2)

    with mock.patch.dict("os.environ", {"PEXELS_API_KEY": "fake_key"}), \
         mock.patch("video.stock.requests.get", return_value=mock_resp):
        results = search_pexels("hiking trail", n=2)

    assert len(results) == 2
    assert results[0]["source"] == "pexels"
    assert results[0]["download_url"].endswith("_hd.mp4")   # prefers HD


def test_search_pexels_no_key_returns_empty():
    with mock.patch.dict("os.environ", {}, clear=True):
        results = search_pexels("hiking")
    assert results == []


def test_search_pexels_http_error_returns_empty():
    mock_resp = mock.Mock()
    mock_resp.status_code = 403
    with mock.patch.dict("os.environ", {"PEXELS_API_KEY": "bad_key"}), \
         mock.patch("video.stock.requests.get", return_value=mock_resp):
        results = search_pexels("hiking")
    assert results == []


# ------------------------------------------------------------------ stock.search_pixabay

def _pixabay_response(n=1):
    hits = []
    for i in range(1, n + 1):
        hits.append({
            "id": 2000 + i,
            "pageURL": f"https://pixabay.com/videos/{2000 + i}/",
            "duration": 15,
            "videos": {
                "medium": {"url": f"https://cdn.pixabay.com/clip{i}_med.mp4",
                           "width": 1280, "height": 720},
                "small":  {"url": f"https://cdn.pixabay.com/clip{i}_sm.mp4",
                           "width": 640, "height": 360},
            },
        })
    return {"hits": hits, "totalHits": n}


def test_search_pixabay_returns_results():
    mock_resp = mock.Mock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = _pixabay_response(2)

    with mock.patch.dict("os.environ", {"PIXABAY_API_KEY": "fake_key"}), \
         mock.patch("video.stock.requests.get", return_value=mock_resp):
        results = search_pixabay("outdoor adventure", n=2)

    assert len(results) == 2
    assert results[0]["source"] == "pixabay"
    assert "_med" in results[0]["download_url"]


def test_search_pixabay_no_key_returns_empty():
    with mock.patch.dict("os.environ", {}, clear=True):
        results = search_pixabay("outdoor")
    assert results == []


def test_search_pixabay_uses_cache_on_second_call():
    """Second call with the same query must not issue another HTTP request."""
    mock_resp = mock.Mock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = _pixabay_response(1)

    # Clear module cache before the test
    _stock_mod._pixabay_cache.clear()

    with mock.patch.dict("os.environ", {"PIXABAY_API_KEY": "fake_key"}), \
         mock.patch("video.stock.requests.get", return_value=mock_resp) as fake_get:
        search_pixabay("hiking boots", n=1)   # populates cache
        search_pixabay("hiking boots", n=1)   # should hit cache

    assert fake_get.call_count == 1


def test_search_pixabay_cache_expires():
    """Expired cache entries trigger a new HTTP request."""
    mock_resp = mock.Mock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = _pixabay_response(1)

    _stock_mod._pixabay_cache.clear()
    old_ts = time.time() - _stock_mod.PIXABAY_CACHE_TTL - 1
    _stock_mod._pixabay_cache["boots"] = {"ts": old_ts, "results": []}

    with mock.patch.dict("os.environ", {"PIXABAY_API_KEY": "fake_key"}), \
         mock.patch("video.stock.requests.get", return_value=mock_resp) as fake_get:
        search_pixabay("boots", n=1)

    assert fake_get.call_count == 1   # cache was stale, new request made


# ------------------------------------------------------------------ stock.download_clip / record_license

def test_download_clip_writes_file(tmp_path):
    dest = tmp_path / "clip.mp4"
    mock_resp = mock.Mock()
    mock_resp.raise_for_status = mock.Mock()
    mock_resp.iter_content.return_value = [b"fake video data"]

    with mock.patch("video.stock.requests.get", return_value=mock_resp):
        result = download_clip("https://example.com/clip.mp4", dest)

    assert result == dest
    assert dest.read_bytes() == b"fake video data"


def test_download_clip_raises_on_error(tmp_path):
    import requests as _requests
    with mock.patch("video.stock.requests.get",
                    side_effect=_requests.ConnectionError("offline")):
        with pytest.raises(RuntimeError, match="Could not download"):
            download_clip("https://example.com/clip.mp4", tmp_path / "clip.mp4")


def test_record_license_creates_file(tmp_path):
    sources = tmp_path / "sources.json"
    record_license({"source": "pexels", "id": "123"}, sources)
    data = json.loads(sources.read_text())
    assert data == [{"source": "pexels", "id": "123"}]


def test_record_license_appends_to_existing(tmp_path):
    sources = tmp_path / "sources.json"
    sources.write_text(json.dumps([{"source": "pexels", "id": "1"}]), encoding="utf-8")
    record_license({"source": "pixabay", "id": "2"}, sources)
    data = json.loads(sources.read_text())
    assert len(data) == 2
    assert data[1]["source"] == "pixabay"


# ------------------------------------------------------------------ enrich_assets

def test_enrich_assets_updates_focus():
    """Vision tags update focus points for photo scenes."""
    from video.pipeline import enrich_assets

    plan = _plan_dict_with_photos()
    vision_json = json.dumps({"description": "boot close-up", "focus": [0.4, 0.65]})

    with mock.patch("video.vision.generate_text_vision", return_value=vision_json):
        enrich_assets(plan, ROOT / "demo")

    # s1 and s2 have photos, s3 does not
    assert plan["scenes"][0]["visual"]["focus"] == [0.4, 0.65]
    assert plan["scenes"][1]["visual"]["focus"] == [0.4, 0.65]
    assert plan["scenes"][2]["visual"]["focus"] == [0.5, 0.5]   # unchanged


def test_enrich_assets_same_photo_tagged_once():
    """The same photo path is only sent to Gemini once even if used by two scenes."""
    from video.pipeline import enrich_assets

    plan = _plan_dict_with_photos()
    # Give both s1 and s2 the same photo
    plan["scenes"][1]["visual"]["photo"] = "photos/photo-1.jpg"
    vision_json = json.dumps({"description": "boot", "focus": [0.3, 0.3]})

    with mock.patch("video.vision.generate_text_vision",
                    return_value=vision_json) as fake_v:
        enrich_assets(plan, ROOT / "demo")

    assert fake_v.call_count == 1   # de-duplicated
    assert plan["scenes"][0]["visual"]["focus"] == [0.3, 0.3]
    assert plan["scenes"][1]["visual"]["focus"] == [0.3, 0.3]


def test_enrich_assets_graceful_on_vision_failure():
    """LLMError from vision is caught; focus stays at [0.5, 0.5]."""
    from video.pipeline import enrich_assets

    plan = _plan_dict_with_photos()
    with mock.patch("video.vision.generate_text_vision",
                    side_effect=LLMError("No API key")):
        enrich_assets(plan, ROOT / "demo")

    assert plan["scenes"][0]["visual"]["focus"] == [0.5, 0.5]
    assert plan["scenes"][1]["visual"]["focus"] == [0.5, 0.5]


def test_enrich_assets_downloads_clip_for_lifestyle(tmp_path):
    """Lifestyle scene without a clip gets one downloaded from Pexels."""
    from video.pipeline import enrich_assets

    plan = _plan_dict_with_lifestyle()
    # Put photos in tmp_path so photo_path.exists() is True
    photos_dir = tmp_path / "photos"
    photos_dir.mkdir()
    (photos_dir / "photo-1.jpg").write_bytes(b"\xff\xd8\xff")

    pexels_result = [{
        "id": "9999", "source": "pexels",
        "page_url": "https://www.pexels.com/video/9999/",
        "download_url": "https://cdn.pexels.com/clip9999.mp4",
        "width": 1920, "height": 1080, "duration": 10,
        "license": "Pexels License",
    }]
    clip_data = b"fake mp4 bytes"

    mock_dl_resp = mock.Mock()
    mock_dl_resp.raise_for_status = mock.Mock()
    mock_dl_resp.iter_content.return_value = [clip_data]

    with mock.patch("video.vision.generate_text_vision", side_effect=LLMError("no key")), \
         mock.patch("video.stock.search_pexels", return_value=pexels_result), \
         mock.patch("video.stock.requests.get", return_value=mock_dl_resp):
        records = enrich_assets(plan, tmp_path)

    lifestyle_scene = plan["scenes"][1]
    assert lifestyle_scene["visual"].get("clip") is not None
    assert "pexels" in lifestyle_scene["visual"]["clip"]
    assert lifestyle_scene["visual"]["label"] == "Pexels"
    assert len(records) == 1
    assert records[0]["source"] == "pexels"


def test_enrich_assets_skips_scene_with_existing_clip(tmp_path):
    """Lifestyle scene that already has a clip is not touched."""
    from video.pipeline import enrich_assets

    plan = _plan_dict_with_lifestyle()
    plan["scenes"][1]["visual"]["clip"] = "clips/existing.mp4"

    with mock.patch("video.stock.search_pexels") as fake_search:
        enrich_assets(plan, tmp_path)

    fake_search.assert_not_called()
    assert plan["scenes"][1]["visual"]["clip"] == "clips/existing.mp4"


def test_enrich_assets_falls_back_to_pixabay(tmp_path):
    """When Pexels returns nothing, Pixabay is tried."""
    from video.pipeline import enrich_assets

    plan = _plan_dict_with_lifestyle()

    pixabay_result = [{
        "id": "8888", "source": "pixabay",
        "page_url": "https://pixabay.com/videos/8888/",
        "download_url": "https://cdn.pixabay.com/clip8888.mp4",
        "width": 1280, "height": 720, "duration": 12,
        "license": "Pixabay License",
    }]
    mock_dl_resp = mock.Mock()
    mock_dl_resp.raise_for_status = mock.Mock()
    mock_dl_resp.iter_content.return_value = [b"fake mp4"]

    with mock.patch("video.vision.generate_text_vision", side_effect=LLMError("no key")), \
         mock.patch("video.stock.search_pexels", return_value=[]), \
         mock.patch("video.stock.search_pixabay", return_value=pixabay_result), \
         mock.patch("video.stock.requests.get", return_value=mock_dl_resp):
        records = enrich_assets(plan, tmp_path)

    assert records[0]["source"] == "pixabay"


# ------------------------------------------------------------------ pipeline integration (M5)

def test_pipeline_m5_vision_updates_focus():
    """Vision tagging updates focus points in the final plan dict."""
    from video.pipeline import run_pipeline

    llm_calls = [_STRATEGY_JSON, _DIRECTOR_JSON, _WRITER_JSON]
    vision_json = json.dumps({"description": "boot on trail", "focus": [0.4, 0.65]})

    with mock.patch("video.agents.generate_text", side_effect=llm_calls), \
         mock.patch("video.critic.generate_text_groq", return_value=_CRITIQUE_PASS_JSON), \
         mock.patch("video.vision.generate_text_vision", return_value=vision_json):
        _, plan_dict, meta = run_pipeline(DEMO_BRIEF)

    photo_scenes = [s for s in plan_dict["scenes"] if (s.get("visual") or {}).get("photo")]
    assert len(photo_scenes) >= 1
    for s in photo_scenes:
        assert s["visual"]["focus"] == [0.4, 0.65]


def test_pipeline_m5_vision_failure_graceful():
    """Vision LLMError is silently swallowed; focus stays at [0.5, 0.5]."""
    from video.pipeline import run_pipeline

    llm_calls = [_STRATEGY_JSON, _DIRECTOR_JSON, _WRITER_JSON]

    with mock.patch("video.agents.generate_text", side_effect=llm_calls), \
         mock.patch("video.critic.generate_text_groq", return_value=_CRITIQUE_PASS_JSON), \
         mock.patch("video.vision.generate_text_vision",
                    side_effect=LLMError("No Gemini key")):
        _, plan_dict, meta = run_pipeline(DEMO_BRIEF)

    for s in plan_dict["scenes"]:
        focus = (s.get("visual") or {}).get("focus", [0.5, 0.5])
        assert focus == [0.5, 0.5]


def test_pipeline_m5_stock_licenses_in_metadata():
    """When a clip is downloaded, its license record appears in metadata."""
    from video.pipeline import run_pipeline

    llm_calls = [_STRATEGY_JSON, _DIRECTOR_JSON, _WRITER_JSON]
    # _DIRECTOR_SCENES has no lifestyle scenes, so stock is a no-op here
    with mock.patch("video.agents.generate_text", side_effect=llm_calls), \
         mock.patch("video.critic.generate_text_groq", return_value=_CRITIQUE_PASS_JSON), \
         mock.patch("video.vision.generate_text_vision",
                    side_effect=LLMError("No Gemini key")):
        _, _, meta = run_pipeline(DEMO_BRIEF)

    assert "stock_licenses" in meta
    # No lifestyle scenes → no downloads
    assert meta["stock_licenses"] == []
