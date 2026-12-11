"""Milestone 2 tests. Each scene type is added in a separate step; tests for
later types are added as those types are built.
Run from the project folder: python -m pytest -q
"""

import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from video import scenes as scene_module
from video.captions import time_captions
from video.plan import Brand, PlanError, Scene, Visual, parse_plan
from video.voice import SilentVoice

DEMO = ROOT / "demo" / "plan_demo.json"
PHOTO = ROOT / "demo" / "photos" / "photo-1.jpg"


@pytest.fixture(scope="session", autouse=True)
def placeholders():
    if not PHOTO.is_file():
        subprocess.run([sys.executable, str(ROOT / "demo" / "make_placeholders.py")], check=True)


def _brand():
    return Brand(name="Test Brand", product_name="Test Product")


def _build_scene(scene_obj, size=(960, 540), duration=4.0):
    """Build a scene template using SilentVoice timing."""
    voice = SilentVoice()
    samples, rate = voice.speak(scene_obj.narration)
    voice_sec = len(samples) / rate
    caps = time_captions(scene_obj.narration, 0.35, voice_sec)
    return scene_module.build(scene_obj, _brand(), size, duration, caps)


# ---------------------------------------------------------------- detail

def test_detail_in_scene_types():
    from video.plan import SCENE_TYPES
    assert "detail" in SCENE_TYPES


def test_detail_requires_photo():
    import json
    data = json.loads(DEMO.read_text(encoding="utf-8"))
    data["scenes"] = [{
        "id": "d1", "type": "detail",
        "on_screen": "Close up", "narration": "Look at the detail.",
    }]
    with pytest.raises(PlanError, match="needs visual.photo"):
        parse_plan(data, DEMO.parent)


def test_detail_scene_renders():
    scene = Scene(
        id="d1", type="detail",
        visual=Visual(photo=PHOTO, focus=(0.55, 0.60), zoom=(1.20, 1.40)),
        on_screen="Full-grain leather",
        narration="A tight look at the full-grain leather upper.",
    )
    tpl = _build_scene(scene, size=(960, 540))
    for t in (0.0, 1.0, 2.5):
        frame = tpl.frame(t)
        assert frame.shape == (540, 960, 3)
        assert frame.dtype == np.float32


def test_detail_no_text_renders():
    """detail with no on_screen text should still render cleanly."""
    scene = Scene(
        id="d2", type="detail",
        visual=Visual(photo=PHOTO, focus=(0.5, 0.5), zoom=(1.25, 1.45)),
        on_screen="",
        narration="The texture speaks for itself.",
    )
    tpl = _build_scene(scene, size=(960, 540))
    assert tpl.frame(1.0).shape == (540, 960, 3)


def test_detail_scene_vertical():
    """detail in 9:16 (tall) format."""
    scene = Scene(
        id="d3", type="detail",
        visual=Visual(photo=PHOTO, focus=(0.5, 0.5), zoom=(1.20, 1.40)),
        on_screen="Hand-stitched",
        narration="Every stitch by hand.",
    )
    tpl = _build_scene(scene, size=(540, 960))
    assert tpl.frame(1.0).shape == (960, 540, 3)


# ---------------------------------------------------------------- spec_sheet

def test_spec_sheet_in_scene_types():
    from video.plan import SCENE_TYPES
    assert "spec_sheet" in SCENE_TYPES


def test_spec_sheet_requires_specs():
    import json
    data = json.loads(DEMO.read_text(encoding="utf-8"))
    data["scenes"] = [{
        "id": "sp1", "type": "spec_sheet",
        "on_screen": "By the numbers", "narration": "Here are the specs.",
        "specs": [],
    }]
    with pytest.raises(PlanError, match="spec_sheet"):
        parse_plan(data, DEMO.parent)


def test_spec_sheet_scene_renders():
    scene = Scene(
        id="sp1", type="spec_sheet",
        on_screen="By the numbers",
        narration="Light enough for the trail, tough enough to last.",
        specs=["Weight: 1.2 kg", "Upper: Full-grain leather", "Sole: Lugged rubber"],
    )
    tpl = _build_scene(scene, size=(960, 540))
    for t in (0.0, 1.5, 3.5):
        frame = tpl.frame(t)
        assert frame.shape == (540, 960, 3)
        assert frame.dtype == np.float32


def test_spec_sheet_specs_appear_progressively():
    """Pixel brightness should increase as more specs appear across the scene."""
    scene = Scene(
        id="sp2", type="spec_sheet",
        on_screen="Specs",
        narration="Three specs.",
        specs=["Spec A", "Spec B", "Spec C"],
    )
    tpl = _build_scene(scene, size=(960, 540), duration=5.0)
    early = tpl.frame(0.1).mean()
    late = tpl.frame(4.5).mean()
    assert late > early   # more bright text visible later


def test_spec_sheet_vertical():
    """spec_sheet in 9:16 (tall) format."""
    scene = Scene(
        id="sp3", type="spec_sheet",
        on_screen="Specs",
        narration="The numbers.",
        specs=["Weight: 1.2 kg", "Sole: Rubber"],
    )
    tpl = _build_scene(scene, size=(540, 960))
    assert tpl.frame(1.0).shape == (960, 540, 3)


# ---------------------------------------------------------------- how_to_steps

def test_how_to_steps_in_scene_types():
    from video.plan import SCENE_TYPES
    assert "how_to_steps" in SCENE_TYPES


def test_how_to_steps_requires_steps():
    import json
    data = json.loads(DEMO.read_text(encoding="utf-8"))
    data["scenes"] = [{
        "id": "h1", "type": "how_to_steps",
        "on_screen": "How to", "narration": "Follow these steps.",
        "steps": [],
    }]
    with pytest.raises(PlanError, match="how_to_steps"):
        parse_plan(data, DEMO.parent)


def test_how_to_steps_scene_renders():
    scene = Scene(
        id="h1", type="how_to_steps",
        on_screen="How to care for your boots",
        narration="Three easy steps to keep your boots in great shape.",
        steps=["Clean with a soft brush", "Apply leather conditioner", "Store away from heat"],
    )
    tpl = _build_scene(scene, size=(960, 540))
    for t in (0.0, 1.5, 3.5):
        frame = tpl.frame(t)
        assert frame.shape == (540, 960, 3)
        assert frame.dtype == np.float32


def test_how_to_steps_appear_progressively():
    """Pixel brightness should increase as more steps appear."""
    scene = Scene(
        id="h2", type="how_to_steps",
        on_screen="Steps",
        narration="One two three.",
        steps=["Step one", "Step two", "Step three"],
    )
    tpl = _build_scene(scene, size=(960, 540), duration=5.0)
    early = tpl.frame(0.1).mean()
    late  = tpl.frame(4.5).mean()
    assert late > early


def test_how_to_steps_vertical():
    """how_to_steps in 9:16 (tall) format."""
    scene = Scene(
        id="h3", type="how_to_steps",
        on_screen="Steps",
        narration="Follow along.",
        steps=["Step one", "Step two"],
    )
    tpl = _build_scene(scene, size=(540, 960))
    assert tpl.frame(1.0).shape == (960, 540, 3)


# ---------------------------------------------------------------- lifestyle

@pytest.fixture(scope="session")
def synthetic_clip(tmp_path_factory):
    """3-second blue clip at 160x90, 15 fps, encoded with libx264."""
    path = tmp_path_factory.mktemp("clips") / "test_clip.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-f", "lavfi", "-i", "color=c=blue:s=160x90:r=15:d=3",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
        str(path),
    ], check=True)
    return path


def test_lifestyle_in_scene_types():
    from video.plan import SCENE_TYPES
    assert "lifestyle" in SCENE_TYPES


def test_lifestyle_requires_clip():
    import json
    data = json.loads(DEMO.read_text(encoding="utf-8"))
    data["scenes"] = [{
        "id": "lf1", "type": "lifestyle",
        "on_screen": "", "narration": "Real trail action.",
    }]
    with pytest.raises(PlanError, match="needs visual.clip"):
        parse_plan(data, DEMO.parent)


def test_lifestyle_scene_renders(synthetic_clip):
    scene = Scene(
        id="lf1", type="lifestyle",
        visual=Visual(clip=synthetic_clip, label="AI-generated"),
        on_screen="",
        narration="Real trail footage.",
    )
    tpl = _build_scene(scene, size=(320, 180))
    frame = tpl.frame(0.5)
    assert frame.shape == (180, 320, 3)
    assert frame.dtype == np.float32


def test_lifestyle_loops_short_clip(synthetic_clip):
    """When t > clip duration the scene should loop without error."""
    scene = Scene(
        id="lf2", type="lifestyle",
        visual=Visual(clip=synthetic_clip),
        on_screen="",
        narration="Longer narration than the clip so it must loop.",
    )
    tpl = _build_scene(scene, size=(320, 180), duration=10.0)
    # clip is 3 s, scene is 10 s — frame at t=7 should work fine
    frame = tpl.frame(7.0)
    assert frame.shape == (180, 320, 3)


def test_lifestyle_scene_vertical(synthetic_clip):
    """lifestyle in 9:16 format."""
    scene = Scene(
        id="lf3", type="lifestyle",
        visual=Visual(clip=synthetic_clip, label="AI-generated"),
        on_screen="",
        narration="Vertical clip test.",
    )
    tpl = _build_scene(scene, size=(180, 320))
    assert tpl.frame(1.0).shape == (320, 180, 3)


# ---------------------------------------------------------------- music bed

@pytest.fixture(scope="session")
def silent_music_wav(tmp_path_factory):
    """10-second silent WAV as a stand-in for a real music track."""
    path = tmp_path_factory.mktemp("music") / "silence.wav"
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono:d=10",
        str(path),
    ], check=True)
    return path


def test_duck_envelope_shape_and_range():
    from video.render import build_duck_envelope
    from video import config
    rate = 24000
    # one 3-second scene with 1.5 s of narration in the middle
    timeline = [{"voice_seconds": 1.5, "duration": 3.0}]
    n = int(3.0 * rate)
    env = build_duck_envelope(timeline, rate, n, config.MUSIC_DUCK_DB, config.MUSIC_FADE_MS)
    duck_amp = 10 ** (config.MUSIC_DUCK_DB / 20)
    assert env.shape == (n,)
    assert env.dtype == np.float32
    # the middle of the narration region should be at duck_amp
    mid = int((config.VOICE_LEAD_IN + 0.75) * rate)
    assert env[mid] == pytest.approx(duck_amp, abs=0.01)
    # well before the narration should be at 1.0
    early = int(0.05 * rate)
    assert env[early] == pytest.approx(1.0, abs=0.01)


def test_duck_envelope_no_narration():
    """A scene with no narration should leave the envelope at 1.0 throughout."""
    from video.render import build_duck_envelope
    from video import config
    rate = 24000
    timeline = [{"voice_seconds": 0, "duration": 3.0}]
    n = int(3.0 * rate)
    env = build_duck_envelope(timeline, rate, n, config.MUSIC_DUCK_DB, config.MUSIC_FADE_MS)
    assert np.allclose(env, 1.0)


def test_music_loads_and_loops(silent_music_wav):
    """load_music returns an array of the requested duration, looping if needed."""
    from video.render import load_music
    rate = 24000
    # request 25 s from a 10-s file — it should loop
    samples = load_music(silent_music_wav, 25.0, rate)
    assert samples.shape == (int(25.0 * rate),)
    assert samples.dtype == np.float32


def test_music_mixed_into_render(silent_music_wav, tmp_path):
    """Full stills-only render with a music bed completes and notes music in report."""
    import json as _json
    from video.plan import load_plan, parse_plan
    from video.render import render

    data = _json.loads((ROOT / "demo" / "plan_demo.json").read_text(encoding="utf-8"))
    plan = parse_plan(data, (ROOT / "demo"))
    plan.music_file = silent_music_wav
    plan.music_volume = 0.4
    report = render(plan, tmp_path / "video.mp4", preview=True, voice_engine="silent", stills_only=True)
    assert report["music"] is not None
    assert report["music"]["volume"] == pytest.approx(0.4)


# ---------------------------------------------------------------- crossfades

@pytest.mark.skipif(not __import__("shutil").which("ffmpeg"), reason="ffmpeg not installed")
def test_crossfade_no_error(tmp_path):
    """Preview render of a 2-scene plan with crossfades completes without error."""
    import json as _json
    from video.plan import parse_plan
    from video.render import render

    data = _json.loads((ROOT / "demo" / "plan_demo.json").read_text(encoding="utf-8"))
    plan = parse_plan(data, ROOT / "demo")
    plan.scenes = plan.scenes[:2]   # hook + product_hero only, keep it fast
    report = render(plan, tmp_path / "video.mp4", preview=True, voice_engine="silent")
    assert (tmp_path / "video.mp4").is_file()
    assert len(report["scenes"]) == 2


# ---------------------------------------------------------------- M2 integration

def test_m2_plan_loads_all_8_types():
    import json as _json
    from video.plan import parse_plan
    DEMO_M2 = ROOT / "demo" / "plan_demo_m2.json"
    data = _json.loads(DEMO_M2.read_text(encoding="utf-8"))
    plan = parse_plan(data, DEMO_M2.parent)
    types = [s.type for s in plan.scenes]
    for expected in ("hook", "product_hero", "detail", "feature_card",
                     "lifestyle", "spec_sheet", "how_to_steps", "cta_end"):
        assert expected in types, f"Missing scene type: {expected}"
    assert plan.music_file is not None


def test_m2_stills_only_all_8_types(tmp_path):
    """Stills-only render of the M2 demo plan produces 8 scene stills."""
    from video.plan import load_plan
    from video.render import render
    DEMO_M2 = ROOT / "demo" / "plan_demo_m2.json"
    plan = load_plan(DEMO_M2)
    report = render(plan, tmp_path / "video.mp4", preview=True, voice_engine="silent", stills_only=True)
    assert len(report["scenes"]) >= 8   # all 8 types; the demo uses one type twice
    assert (tmp_path / "stills.png").is_file()
