"""Captions: split narration into short chunks and time them to the voice.

Most social video is watched with the sound off, so captions are burned into
the picture. Milestone 1 times each chunk by its share of the characters in
the narration, which is close enough for short lines. A later milestone can
swap in word timings from Whisper without changing the renderer.
"""

import re
from dataclasses import dataclass

from . import config


@dataclass
class Caption:
    text: str
    start: float   # seconds from the start of the scene
    end: float


def chunk_words(text, max_words=config.CAPTION_MAX_WORDS):
    """Split text into caption chunks, breaking at sentence ends first."""
    chunks = []
    for sentence in re.split(r"(?<=[.!?])\s+", text.strip()):
        words = sentence.split()
        while words:
            take = len(words) if len(words) <= max_words else max_words
            # avoid leaving a single orphan word for the next chunk
            if len(words) - take == 1 and take > 2:
                take -= 1
            chunks.append(" ".join(words[:take]))
            words = words[take:]
    return [c for c in chunks if c]


def time_captions(text, voice_start, voice_seconds, max_words=config.CAPTION_MAX_WORDS):
    """Return captions spread across [voice_start, voice_start + voice_seconds]."""
    chunks = chunk_words(text, max_words)
    if not chunks or voice_seconds <= 0:
        return []
    weights = [len(c) + 4 for c in chunks]   # +4: short chunks still need reading time
    total = sum(weights)
    captions, t = [], voice_start
    for chunk, w in zip(chunks, weights):
        length = voice_seconds * w / total
        captions.append(Caption(chunk, round(t, 3), round(t + length, 3)))
        t += length
    return captions
