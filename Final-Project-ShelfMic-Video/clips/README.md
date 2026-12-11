# clips/ — video clips for lifestyle scenes

Put short MP4 clips here (3–8 seconds each). Milestone 2 adds the `lifestyle` scene type that
plays them; the plan points to a clip with `"visual": {"clip": "clips/name.mp4"}`.

Free AI clips: make them by hand on a free web tier (for example Kling's daily credits),
using image-to-video from your real product photos so the product looks right. Name them
clearly (for example `ai-boots-trail.mp4`) and note each one in `clips/sources.json`:

```json
[{"file": "ai-boots-trail.mp4", "source": "Kling free plan, image-to-video from photo-1.jpg",
  "ai_generated": true, "date": "2026-12-12", "notes": "watermark bottom right"}]
```

AI clips are shown with a small "AI-generated" label. Free-plan clips may carry a watermark
and usage limits: check the tool's terms before using them outside class.
