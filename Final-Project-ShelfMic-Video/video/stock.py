"""Stock footage: Pexels and Pixabay search, download, and license record.

Both APIs are free. Keys go in .env:
  PEXELS_API_KEY   — https://www.pexels.com/api/
  PIXABAY_API_KEY  — https://pixabay.com/api/docs/

Pixabay requires that search results attribute the source and that responses
are cached for 24 hours. This module uses a module-level dict as a
process-lifetime cache (each pipeline run is one process).
"""

import json
import logging
import os
import time
from pathlib import Path

import requests

logger = logging.getLogger(__name__)

PEXELS_SEARCH_URL  = "https://api.pexels.com/videos/search"
PIXABAY_SEARCH_URL = "https://pixabay.com/api/videos/"
DOWNLOAD_TIMEOUT   = 60   # seconds

# Process-level Pixabay cache: {query: {"ts": float, "results": [...]}}
_pixabay_cache: dict = {}
PIXABAY_CACHE_TTL = 86400   # 24 hours (Pixabay requirement)


def search_pexels(query, n=3, orientation="landscape"):
    """Search Pexels for video clips. Returns a list of result dicts or []."""
    key = os.getenv("PEXELS_API_KEY")
    if not key:
        logger.debug("PEXELS_API_KEY not set; skipping Pexels search.")
        return []
    headers = {"Authorization": key}
    params  = {"query": query, "per_page": n, "orientation": orientation}
    try:
        resp = requests.get(PEXELS_SEARCH_URL, headers=headers, params=params, timeout=15)
    except requests.RequestException as exc:
        logger.warning("Pexels search failed: %s", exc)
        return []
    if resp.status_code != 200:
        logger.warning("Pexels returned HTTP %s for '%s'.", resp.status_code, query)
        return []

    results = []
    for video in (resp.json().get("videos") or []):
        # Prefer HD, then SD; sort descending by width
        files = sorted(
            [f for f in video.get("video_files", [])
             if f.get("quality") in ("hd", "sd") and f.get("link")],
            key=lambda f: f.get("width", 0),
            reverse=True,
        )
        if not files:
            continue
        best = files[0]
        results.append({
            "id":           str(video["id"]),
            "source":       "pexels",
            "page_url":     video.get("url", ""),
            "download_url": best["link"],
            "width":        best.get("width", 0),
            "height":       best.get("height", 0),
            "duration":     video.get("duration", 0),
            "license":      "Pexels License — free for commercial use; resale prohibited",
        })
    return results


def search_pixabay(query, n=3):
    """Search Pixabay for video clips. Results are cached for 24 hours."""
    key = os.getenv("PIXABAY_API_KEY")
    if not key:
        logger.debug("PIXABAY_API_KEY not set; skipping Pixabay search.")
        return []

    # Check process cache (Pixabay requires 24 h caching)
    entry = _pixabay_cache.get(query)
    if entry and (time.time() - entry["ts"]) < PIXABAY_CACHE_TTL:
        logger.debug("Pixabay: using cached results for '%s'.", query)
        return entry["results"][:n]

    params = {
        "key": key, "q": query,
        "per_page": min(n, 20), "video_type": "film", "orientation": "horizontal",
    }
    try:
        resp = requests.get(PIXABAY_SEARCH_URL, params=params, timeout=15)
    except requests.RequestException as exc:
        logger.warning("Pixabay search failed: %s", exc)
        return []
    if resp.status_code != 200:
        logger.warning("Pixabay returned HTTP %s for '%s'.", resp.status_code, query)
        return []

    results = []
    for hit in (resp.json().get("hits") or []):
        videos = hit.get("videos") or {}
        clip = videos.get("medium") or videos.get("small") or {}
        if not clip.get("url"):
            continue
        results.append({
            "id":           str(hit["id"]),
            "source":       "pixabay",
            "page_url":     hit.get("pageURL", ""),
            "download_url": clip["url"],
            "width":        clip.get("width", 0),
            "height":       clip.get("height", 0),
            "duration":     hit.get("duration", 0),
            "license":      "Pixabay License — free for commercial use",
        })

    _pixabay_cache[query] = {"ts": time.time(), "results": results}
    return results[:n]


def download_clip(download_url, dest_path):
    """Stream-download a video clip to dest_path. Returns dest_path."""
    dest_path = Path(dest_path)
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        resp = requests.get(download_url, stream=True, timeout=DOWNLOAD_TIMEOUT)
        resp.raise_for_status()
    except requests.RequestException as exc:
        raise RuntimeError(
            f"Could not download clip from {download_url}: {exc}"
        ) from exc
    with open(dest_path, "wb") as fh:
        for chunk in resp.iter_content(chunk_size=65536):
            if chunk:
                fh.write(chunk)
    return dest_path


def record_license(record, sources_path):
    """Append a license record dict to a JSON-array file at sources_path."""
    sources_path = Path(sources_path)
    sources_path.parent.mkdir(parents=True, exist_ok=True)
    if sources_path.exists():
        try:
            existing = json.loads(sources_path.read_text(encoding="utf-8"))
            if not isinstance(existing, list):
                existing = []
        except (json.JSONDecodeError, OSError):
            existing = []
    else:
        existing = []
    existing.append(record)
    sources_path.write_text(
        json.dumps(existing, indent=2, ensure_ascii=False), encoding="utf-8"
    )
