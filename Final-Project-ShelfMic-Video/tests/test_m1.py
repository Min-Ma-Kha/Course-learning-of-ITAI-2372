"""Milestone 1 tests. Run from the project folder:  python -m pytest -q

They use the silent voice, so Kokoro is not needed. The render test is
skipped when ffmpeg is not installed.
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from video import captions, config  # noqa: E402
from video.plan import PlanError, load_plan, parse_plan  # noqa: E402
from video.render import frame_size, render, time_scenes  # noqa: E402
from video.voice import SilentVoice  # noqa: E402

DEMO = ROOT / "demo" / "plan_demo.json"


@pytest.fixture(scope="session", autouse=True)
def placeholders():
    if not (ROOT / "demo" / "photos" / "photo-1.jpg").is_file():
        subprocess.run([sys.executable, str(ROOT / "demo" / "make_placeholders.py")], check=True)


def demo_data():
    return json.loads(DEMO.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- plan checks

def test_demo_plan_loads():
    plan = load_plan(DEMO)
    assert plan.format == "16:9"
    assert [s.type for s in plan.scenes] == ["hook", "product_hero", "feature_card", "feature_card", "cta_end"]


def test_unknown_scene_type_is_refused():
    data = demo_data()
    data["scenes"][0]["type"] = "explosion"
    with pytest.raises(PlanError, match="unknown type"):
        parse_plan(data, DEMO.parent)


def test_photo_scene_without_photo_is_refused():
    data = demo_data()
    del data["scenes"][1]["visual"]
    with pytest.raises(PlanError, match="needs visual.photo"):
        parse_plan(data, DEMO.parent)


def test_missing_photo_file_is_reported():
    data = demo_data()
    data["scenes"][0]["visual"]["photo"] = "photos/does-not-exist.jpg"
    with pytest.raises(PlanError, match="photo not found"):
        parse_plan(data, DEMO.parent)


def test_bad_format_and_color_are_reported_together():
    data = demo_data()
    data["format"] = "square"
    data["brand"]["accent"] = "orange"
    with pytest.raises(PlanError) as err:
        parse_plan(data, DEMO.parent)
    assert "format must be one of" in str(err.value) and "hex color" in str(err.value)


# ---------------------------------------------------------------- captions

def test_captions_respect_word_limit_and_keep_every_word():
    text = "Loose dirt. Rocky climbs. Long miles. Your boots should keep up on every single trail you take."
    chunks = captions.chunk_words(text, max_words=6)
    assert all(len(c.split()) <= 6 for c in chunks)
    assert " ".join(chunks).split() == text.split()


def test_captions_cover_the_voice_in_order():
    caps = captions.time_captions("One two three four five six seven eight nine.", 0.35, 4.0)
    assert caps[0].start == pytest.approx(0.35)
    assert caps[-1].end == pytest.approx(4.35, abs=0.01)
    assert all(a.end == pytest.approx(b.start, abs=0.001) for a, b in zip(caps, caps[1:]))


# ---------------------------------------------------------------- timing

def test_scene_length_follows_narration():
    plan = load_plan(DEMO)
    timeline = time_scenes(plan, SilentVoice())
    for item in timeline:
        assert item["duration"] >= item["scene"].min_seconds
        if item["scene"].narration:
            expected = config.VOICE_LEAD_IN + item["voice_seconds"] + config.VOICE_TAIL
            assert item["duration"] == pytest.approx(max(expected, item["scene"].min_seconds))


def test_preview_size_is_even():
    for fmt in config.FORMATS:
        w, h = frame_size(fmt, preview=True)
        assert w % 2 == 0 and h % 2 == 0


# ---------------------------------------------------------------- render

def test_stills_only_writes_sheet_and_report(tmp_path):
    plan = load_plan(DEMO)
    report = render(plan, tmp_path / "video.mp4", preview=True, voice_engine="silent", stills_only=True)
    assert (tmp_path / "stills.png").is_file()
    assert (tmp_path / "report.json").is_file()
    assert len(report["scenes"]) == 5


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_preview_video_renders(tmp_path):
    plan = load_plan(DEMO)
    plan.scenes = plan.scenes[:2] + plan.scenes[-1:]   # keep the test quick
    report = render(plan, tmp_path / "video.mp4", preview=True, voice_engine="silent")
    out = tmp_path / "video.mp4"
    assert out.is_file() and out.stat().st_size > 10_000
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                            str(out)], capture_output=True, text=True)
    assert float(probe.stdout.strip()) == pytest.approx(report["total_seconds"], abs=0.25)
