"""Voiceover. Kokoro runs on your own computer: free, no API key, no limits.

Two engines share one interface, speak(text) -> (samples, sample_rate):
  kokoro  real narration from the Kokoro model (needs the model files in models/)
  silent  no sound; duration estimated from the word count. Lets you test the
          rest of the pipeline before Kokoro is installed.
"""

import logging
import os

import numpy as np

from . import config

logger = logging.getLogger(__name__)
logging.getLogger("phonemizer").setLevel(logging.ERROR)   # hides harmless "words count mismatch" notes


class VoiceError(RuntimeError):
    """The voice engine could not start or speak. The message says why."""


class SilentVoice:
    name = "silent"
    sample_rate = config.VOICE_SAMPLE_RATE

    def speak(self, text):
        words = len(text.split())
        seconds = words / config.SILENT_WORDS_PER_SECOND if words else 0.0
        return np.zeros(int(seconds * self.sample_rate), dtype=np.float32), self.sample_rate


class KokoroVoice:
    name = "kokoro"

    def __init__(self, voice=config.KOKORO_VOICE, speed=config.KOKORO_SPEED,
                 model_path=config.KOKORO_MODEL, voices_path=config.KOKORO_VOICES):
        try:
            from kokoro_onnx import Kokoro
        except ImportError:
            raise VoiceError("kokoro-onnx is not installed. Run: pip install kokoro-onnx soundfile")
        for p in (model_path, voices_path):
            if not os.path.isfile(p):
                raise VoiceError(
                    f"Kokoro model file not found: {p}\n"
                    "Download kokoro-v1.0.int8.onnx and voices-v1.0.bin into the models/ folder (see SETUP.md)."
                )
        self._tts = Kokoro(model_path, voices_path)
        voices = set(self._tts.get_voices())
        if voice not in voices:
            raise VoiceError(f'Unknown Kokoro voice "{voice}". Try af_heart, af_bella, am_adam or am_michael.')
        self.voice, self.speed = voice, speed
        self.sample_rate = config.VOICE_SAMPLE_RATE

    def speak(self, text):
        if not text.strip():
            return np.zeros(0, dtype=np.float32), self.sample_rate
        samples, rate = self._tts.create(text, voice=self.voice, speed=self.speed, lang="en-us")
        samples = np.asarray(samples, dtype=np.float32)
        if rate != self.sample_rate:   # keep one sample rate across the whole track
            n = int(len(samples) * self.sample_rate / rate)
            samples = np.interp(np.linspace(0, len(samples) - 1, n), np.arange(len(samples)), samples).astype(np.float32)
        return samples, self.sample_rate


def make_voice(engine=None, voice=config.KOKORO_VOICE, speed=config.KOKORO_SPEED):
    engine = (engine or config.VOICE_ENGINE).lower()
    if engine == "silent":
        return SilentVoice()
    if engine == "kokoro":
        return KokoroVoice(voice=voice, speed=speed)
    raise VoiceError(f'Unknown voice engine "{engine}". Use "kokoro" or "silent".')
