"""Render a scene plan to an MP4: voice -> timing -> captions -> frames -> ffmpeg.

Usage (from the project folder):
  python -m video.render demo/plan_demo.json --preview          fast half-size check
  python -m video.render demo/plan_demo.json                    full-size video
  python -m video.render demo/plan_demo.json --stills-only      contact sheet only
  python -m video.render demo/plan_demo.json --voice silent     no Kokoro needed

Every run writes into its own folder under runs/: video.mp4, narration.wav,
stills.png (one frame per scene) and report.json (timings and decisions).
"""

import argparse
import json
import logging
import shutil
import subprocess
import sys
import time
import wave
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from . import config, scenes
from .captions import time_captions
from .draw import font
from .plan import PlanError, load_plan
from .voice import VoiceError, make_voice

logger = logging.getLogger("video.render")


class RenderError(RuntimeError):
    pass


def even(n):
    n = int(round(n))
    return n if n % 2 == 0 else n + 1


def frame_size(fmt, preview):
    w, h = config.FORMATS[fmt]
    if preview:
        w, h = w * config.PREVIEW_SCALE, h * config.PREVIEW_SCALE
    return even(w), even(h)


def write_wav(path, samples, rate):
    pcm = (np.clip(samples, -1, 1) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(pcm.tobytes())


def time_scenes(plan, voice):
    """Speak every scene, then set each scene's length from its narration."""
    timeline = []
    for sc in plan.scenes:
        samples, rate = voice.speak(sc.narration)
        voice_sec = len(samples) / rate
        if sc.narration:
            duration = max(sc.min_seconds, config.VOICE_LEAD_IN + voice_sec + config.VOICE_TAIL)
        else:
            duration = sc.min_seconds
        caps = time_captions(sc.narration, config.VOICE_LEAD_IN, voice_sec)
        timeline.append({"scene": sc, "samples": samples, "rate": rate,
                         "voice_seconds": voice_sec, "duration": duration, "captions": caps})
    return timeline


def build_audio(timeline, rate):
    total = sum(item["duration"] for item in timeline)
    track = np.zeros(int(total * rate) + rate, dtype=np.float32)
    t = 0.0
    for item in timeline:
        start = int((t + config.VOICE_LEAD_IN) * rate)
        s = item["samples"]
        track[start:start + len(s)] += s
        t += item["duration"]
    return track[: int(total * rate)]


def load_music(path, duration, rate):
    """Decode any audio file to a mono float32 array of exactly `duration` seconds."""
    cmd = ["ffmpeg", "-v", "error", "-i", str(path),
           "-f", "f32le", "-ac", "1", "-ar", str(rate), "-"]
    result = subprocess.run(cmd, capture_output=True)
    if result.returncode != 0 or not result.stdout:
        raise RenderError(f"Could not load music '{Path(path).name}':\n"
                          f"{result.stderr.decode(errors='replace')[-400:]}")
    samples = np.frombuffer(result.stdout, dtype=np.float32).copy()
    need = int(duration * rate)
    if len(samples) < need:
        reps = int(np.ceil(need / max(len(samples), 1)))
        samples = np.tile(samples, reps)
    return samples[:need]


def build_duck_envelope(timeline, rate, n_samples, duck_db, fade_ms):
    """Float32 envelope: 1.0 normally, reduced during each scene's narration.

    Ramps of `fade_ms` ms smooth the transitions so the ducking is never abrupt.
    """
    duck_amp = 10 ** (duck_db / 20)
    fade_n = max(1, int(fade_ms / 1000 * rate))
    envelope = np.ones(n_samples, dtype=np.float32)
    t_offset = 0.0
    for item in timeline:
        if item["voice_seconds"] > 0:
            s = int((t_offset + config.VOICE_LEAD_IN) * rate)
            e = int((t_offset + config.VOICE_LEAD_IN + item["voice_seconds"]) * rate)
            s, e = max(0, s), min(n_samples, e)
            envelope[s:e] = duck_amp
            # ramp down into the duck region
            rs, re = max(0, s - fade_n), s
            if rs < re:
                envelope[rs:re] = np.linspace(1.0, duck_amp, re - rs, dtype=np.float32)
            # ramp up out of the duck region
            rs2, re2 = e, min(n_samples, e + fade_n)
            if rs2 < re2:
                envelope[rs2:re2] = np.linspace(duck_amp, 1.0, re2 - rs2, dtype=np.float32)
        t_offset += item["duration"]
    return envelope


def mix_music(narration, timeline, rate, music_file, music_volume):
    """Return narration + music bed ducked under the voice."""
    music = load_music(music_file, len(narration) / rate, rate)
    envelope = build_duck_envelope(timeline, rate, len(narration),
                                   config.MUSIC_DUCK_DB, config.MUSIC_FADE_MS)
    return narration + music * float(music_volume) * envelope


def fade_factor(index, count, t, duration):
    f = 1.0
    if index == 0:
        f = min(f, t / config.FADE_SECONDS)
    if index == count - 1:
        f = min(f, (duration - t) / config.FADE_SECONDS)
    return max(0.0, min(1.0, f))


def contact_sheet(templates, timeline, path, thumb_w=480):
    thumbs = []
    for tpl, item in zip(templates, timeline):
        t = item["duration"] * 0.6
        img = Image.fromarray(np.clip(tpl.frame(t), 0, 255).astype(np.uint8))
        img.thumbnail((thumb_w, thumb_w))
        thumbs.append((img, f'{item["scene"].id} {item["scene"].type}  {item["duration"]:.1f}s'))
    label_h = 28
    tw = max(i.width for i, _ in thumbs)
    th = max(i.height for i, _ in thumbs) + label_h
    cols = min(4, len(thumbs))
    rows = (len(thumbs) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw + (cols + 1) * 8, rows * th + (rows + 1) * 8), (24, 24, 24))
    d = ImageDraw.Draw(sheet)
    for k, (img, label) in enumerate(thumbs):
        x, y = 8 + (k % cols) * (tw + 8), 8 + (k // cols) * (th + 8)
        sheet.paste(img, (x, y))
        d.text((x + 4, y + img.height + 6), label, fill=(230, 230, 230), font=font(16, bold=False))
    sheet.save(path)


def render(plan, out_path, preview=False, voice_engine=None, stills_only=False):
    """Render `plan` to `out_path`. Returns the report dict (also saved as report.json)."""
    started = time.time()
    if not stills_only and not shutil.which("ffmpeg"):
        raise RenderError("ffmpeg was not found. Install it (winget install Gyan.FFmpeg), then open a new terminal.")
    out_path = Path(out_path)
    run_dir = out_path.parent
    run_dir.mkdir(parents=True, exist_ok=True)

    size = frame_size(plan.format, preview)
    fps = config.PREVIEW_FPS if preview else config.FPS

    voice = make_voice(voice_engine, plan.voice, plan.voice_speed)
    logger.info("Voice: %s. Speaking %d scenes...", voice.name, len(plan.scenes))
    timeline = time_scenes(plan, voice)
    rate = voice.sample_rate
    total = sum(item["duration"] for item in timeline)

    templates = [scenes.build(item["scene"], plan.brand, size, item["duration"], item["captions"], preview)
                 for item in timeline]
    contact_sheet(templates, timeline, run_dir / "stills.png")

    report = {
        "title": plan.title,
        "plan": str(plan.source) if plan.source else None,
        "format": plan.format,
        "size": list(size),
        "fps": fps,
        "preview": preview,
        "voice_engine": voice.name,
        "music": {"file": plan.music_file.name, "volume": plan.music_volume} if plan.music_file else None,
        "total_seconds": round(total, 2),
        "scenes": [{
            "id": item["scene"].id,
            "type": item["scene"].type,
            "duration": round(item["duration"], 2),
            "voice_seconds": round(item["voice_seconds"], 2),
            "captions": [{"text": c.text, "start": c.start, "end": c.end} for c in item["captions"]],
        } for item in timeline],
        "files": {"stills": "stills.png"},
    }

    if not stills_only:
        audio_path = run_dir / "narration.wav"
        narration_track = build_audio(timeline, rate)
        if plan.music_file:
            logger.info("Mixing music: %s (volume %.2f)", plan.music_file.name, plan.music_volume)
            final_track = mix_music(narration_track, timeline, rate, plan.music_file, plan.music_volume)
        else:
            final_track = narration_track
        write_wav(audio_path, final_track, rate)
        audio_filter = [] if voice.name == "silent" else [
            "-af", f"loudnorm=I={config.TARGET_LUFS}:TP={config.TRUE_PEAK}:LRA=11"]
        cmd = [
            "ffmpeg", "-y", "-v", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{size[0]}x{size[1]}", "-r", str(fps), "-i", "-",
            "-i", str(audio_path),
            "-map", "0:v", "-map", "1:a",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
            *audio_filter, "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            "-shortest", "-movflags", "+faststart", str(out_path),
        ]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            for idx, (tpl, item) in enumerate(zip(templates, timeline)):
                n = int(round(item["duration"] * fps))
                logger.info("Scene %s (%s): %d frames", item["scene"].id, item["scene"].type, n)
                for i in range(n):
                    t = i / fps
                    img = tpl.frame(t)
                    f = fade_factor(idx, len(timeline), t, item["duration"])
                    if f < 1:
                        img *= f
                    # crossfade to the next scene during the last CROSSFADE_SECONDS
                    if config.CROSSFADE_SECONDS > 0 and idx + 1 < len(templates):
                        remaining = item["duration"] - t
                        if remaining < config.CROSSFADE_SECONDS:
                            alpha = max(0.0, remaining / config.CROSSFADE_SECONDS)
                            next_t = config.CROSSFADE_SECONDS - remaining
                            next_img = templates[idx + 1].draw(next_t)
                            img = img * alpha + next_img * (1 - alpha)
                    proc.stdin.write(np.clip(img, 0, 255).astype(np.uint8).tobytes())
            proc.stdin.close()
        except BrokenPipeError:
            pass
        err = proc.stderr.read().decode(errors="replace")
        if proc.wait() != 0:
            raise RenderError(f"ffmpeg failed:\n{err.strip()[-1500:]}")
        report["files"].update({"video": out_path.name, "narration": audio_path.name})

    report["render_seconds"] = round(time.time() - started, 1)
    (run_dir / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def default_out(plan_path):
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return config.RUNS_DIR / f"{Path(plan_path).stem}-{stamp}" / "video.mp4"


def main(argv=None):
    try:
        from dotenv import load_dotenv   # optional: read settings from .env
        load_dotenv()
    except ImportError:
        pass
    ap = argparse.ArgumentParser(description="Render a ShelfMic scene plan to MP4.")
    ap.add_argument("plan", help="path to a plan JSON file")
    ap.add_argument("--out", help="output .mp4 path (default: runs/<plan>-<time>/video.mp4)")
    ap.add_argument("--preview", action="store_true", help="half size, 15 fps: fast check")
    ap.add_argument("--voice", choices=["kokoro", "silent"], help="voice engine (default from VOICE_ENGINE)")
    ap.add_argument("--stills-only", action="store_true", help="write stills.png and report.json, no video")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        plan = load_plan(a.plan)
        out = Path(a.out) if a.out else default_out(a.plan)
        report = render(plan, out, preview=a.preview, voice_engine=a.voice, stills_only=a.stills_only)
    except (PlanError, VoiceError, RenderError) as exc:
        print(f"\nError: {exc}", file=sys.stderr)
        return 1
    where = out.parent
    print(f"\nDone in {report['render_seconds']}s: {report['total_seconds']}s of video, "
          f"{len(report['scenes'])} scenes -> {where}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
