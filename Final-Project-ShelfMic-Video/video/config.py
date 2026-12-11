"""Settings shared by every module: frame sizes, fonts, voice defaults, paths.

Values can be overridden with environment variables (or a .env file loaded by
the caller), so nothing secret or machine-specific lives in the code.
"""

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = PROJECT_ROOT / "models"
RUNS_DIR = PROJECT_ROOT / "runs"
FONTS_DIR = PROJECT_ROOT / "assets" / "fonts"

# Output formats: name -> (width, height). Preview renders at half size.
FORMATS = {
    "16:9": (1920, 1080),   # YouTube, website
    "9:16": (1080, 1920),   # Reels, TikTok, Shorts
    "4:5": (1080, 1350),    # Instagram feed
}
FPS = 30
PREVIEW_FPS = 15
PREVIEW_SCALE = 0.5

# Timing rules for a scene (seconds).
VOICE_LEAD_IN = 0.35       # silence before the narration starts in each scene
VOICE_TAIL = 0.55          # breathing room after the narration ends
MIN_SCENE_SECONDS = 2.5
FADE_SECONDS = 0.4         # fade from black at the start, to black at the end

# Captions.
CAPTION_MAX_WORDS = 6
SILENT_WORDS_PER_SECOND = 2.6   # about 156 words a minute, used when there is no voice

# Voice (Kokoro, runs locally and free). Paths are relative to the project.
VOICE_ENGINE = os.getenv("VOICE_ENGINE", "kokoro").strip().lower()   # kokoro | silent
KOKORO_MODEL = os.getenv("KOKORO_MODEL", str(MODELS_DIR / "kokoro-v1.0.int8.onnx"))
KOKORO_VOICES = os.getenv("KOKORO_VOICES", str(MODELS_DIR / "voices-v1.0.bin"))
KOKORO_VOICE = os.getenv("KOKORO_VOICE", "af_heart")
KOKORO_SPEED = float(os.getenv("KOKORO_SPEED", "1.0"))
VOICE_SAMPLE_RATE = 24000

# Loudness target for the finished mix (EBU R128 style, common for web video).
TARGET_LUFS = -16
TRUE_PEAK = -1.5

# Fonts: the first file that exists wins. Put an OFL font (for example Inter)
# in assets/fonts/ to get consistent results on every machine.
FONT_CANDIDATES_BOLD = [
    FONTS_DIR / "Inter-Bold.ttf",
    FONTS_DIR / "Inter_24pt-Bold.ttf",
    FONTS_DIR / "bold.ttf",
    Path("C:/Windows/Fonts/segoeuib.ttf"),
    Path("C:/Windows/Fonts/arialbd.ttf"),
    Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
]
FONT_CANDIDATES_REGULAR = [
    FONTS_DIR / "Inter-Regular.ttf",
    FONTS_DIR / "Inter_24pt-Regular.ttf",
    FONTS_DIR / "regular.ttf",
    Path("C:/Windows/Fonts/segoeui.ttf"),
    Path("C:/Windows/Fonts/arial.ttf"),
    Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
]

# Milestone 2: music bed and crossfades
MUSIC_DUCK_DB     = -14    # how far to pull music under the voice (dB)
MUSIC_FADE_MS     = 250    # ms to ramp in/out of the duck
CROSSFADE_SECONDS = 0.25   # visual dissolve between adjacent scenes

# Milestone 4: Critic + quality loop
CRITIC_MAX_ROUNDS     = 2    # total Critic calls (initial + 1 revision round)
CRITIC_PASS_MIN_SCORE = 3    # no individual criterion score below this
CRITIC_PASS_AVG_SCORE = 4.0  # average across all criteria must reach this
