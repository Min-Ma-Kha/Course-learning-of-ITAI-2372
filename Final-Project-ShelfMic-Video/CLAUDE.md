# ShelfMic Video Agent — project brief for Claude Code

Read this first in every session. It is the plan, the rules, and the current state.

## What this is

ITAI 2372 final project (Houston City College). One-person project. It must be an
**AI automation agent**: it plans, acts, checks its own work, fixes problems, and reports.

ShelfMic (Module 06, `C:\Users\uniqu\Documents\Module-06-ShelfMic\Module-06-ShelfMic`) already writes product descriptions from a
product's facts, target audience and tone, and has a claim checker (`claims.py`) and
audience rules (`generator.decide()`). This project adds a **video feature**: from the
same brief, AI designs the scenes, writes the narration and on-screen text, checks that the
video is marketable and truthful, and renders a narrated MP4.

- Main output: a 3–10 minute product video (explainer style, 16:9).
- From the same plan: 15 s and 30 s cutdowns in 9:16 for social.
- Everything must run on free tools (decided: free plan for now).

## The user's machine

Windows 11 on ARM (Snapdragon X Elite, 12 cores, 16 GB RAM, Qualcomm Adreno graphics,
**no NVIDIA GPU**). Shell: PowerShell. ffmpeg 8.1 full build is installed. The project venv
uses Python 3.12. Consequences:
- No local AI video generation (Wan, LTX and similar need NVIDIA CUDA). Do not try to install them.
- Free AI video clips are made by hand on free web tiers (for example Kling's daily credits,
  image-to-video from the seller's real photos) and dropped into `clips/`. The pipeline uses
  them as `lifestyle` scenes labeled "AI-generated". A paid AI-clip provider may be added
  later only behind a plug-in with a spending cap, and only when the user asks.
- Keep rendering CPU-friendly: numpy + Pillow + ffmpeg, preview renders while iterating.

## Hard rules

1. **Free tools only.** Gemini API free tier, Groq free tier, Kokoro (local), Pexels API,
   Pixabay API, ffmpeg, Python libraries. Never add a paid API, a paid model or a paid
   service without asking the user first.
2. **Truth gate.** Every claim in narration or on-screen text must come from the approved
   facts (each line carries `fact_ids`). Never invent reviews, ratings, prices, awards,
   certifications or comparisons with named competitors. `claims.py` is the checker.
3. **Fixed scene vocabulary.** The AI may only choose scene types that `video/scenes.py`
   can draw (`video/plan.py: SCENE_TYPES`). New types are added in code first.
4. **Never post or upload** anything anywhere. Output is files the user downloads.
5. **Secrets stay in `.env`** (git-ignored). Never print or log API keys.
6. **Licenses:** Pexels and Pixabay footage must not show other brands' logos or trademarks;
   record the source of every stock clip, AI clip and music track in the run's `report.json`.
   Pixabay asks that search results shown to users say where they came from, that requests
   are cached for 24 hours, and that there are no mass automated downloads. Fonts must be OFL
   or similar. Code reused from `edotheDev/claude-video-kit` (MIT) keeps its license file.
7. **The user is learning.** Explain what you change and why in plain words, keep changes
   small, and run the tests after each change. Windows + PowerShell is the user's shell:
   use `pathlib`, no bash-only commands in instructions.

## The pipeline (target design)

1. **Brief** (ShelfMic): product facts, description, audience segment, age group, tone.
2. **Strategist** (Gemini): angle, key message, hook idea, call to action, platform, length.
   If the facts are too few for the requested length, recommend a shorter video. No padding.
3. **Director** (Gemini): scene plan from the fixed scene types, with purpose, duration and
   visual source for each scene.
4. **Writer** (Gemini): narration + on-screen text per scene, sized to fit
   (narration words ≈ seconds × about 2.5 words/second).
5. **Rule checks** (code): truth gate, timing fit, reading speed, brand shown and said in the
   first 5 s, call to action at the end, every asset available.
6. **Critic** (Groq, a different model family): scores the plan on the rubric below and
   lists fixes. Director and Writer revise, at most 2 rounds.
7. **Assets:** Gemini vision tags each seller photo (what it shows, where the product sits:
   `focus` point). Pexels B-roll by generic search terms. Generated cards.
8. **Voice:** Kokoro narrates each scene; real audio length sets the scene length.
9. **Render:** scene clips → joined → captions burned in → music bed under the voice.
   Preview first (half size, 15 fps).
10. **QA:** measured checks (decode, durations, loudness, flashes) + the Critic looks at the
    stills contact sheet (text readable, product visible, no blank frames).
11. **Human approval** of the preview → final render + cutdowns → `report.json`.

## Marketability rubric (Critic, milestone 4)

Based on Google's ABCD framework for effective video ads (Attention, Branding,
Connection, Direction). Score 1–5 each; pass = no score below 3 and average ≥ 4.

| Criterion | Passes when |
|---|---|
| Attention | The hook shows the product or its main benefit in the first 5 seconds |
| Branding | Product name shown and spoken early, and again at the end |
| Connection | Benefits tied to this audience's needs; tone and words fit the age group |
| Direction | A clear call to action, more direct toward the end |
| Clarity | One idea per scene; on-screen text readable at phone size |
| Pacing | The picture changes often enough; no scene drags |
| Platform fit | Right aspect ratio and length; captions on |

The truth gate is not scored: any invented claim fails the plan.

## Current state

**Milestone 1 is done** (renderer from a hand-written plan).

```
video/
  config.py     sizes, timing rules, fonts, voice settings (env overrides)
  plan.py       plan JSON loader + validation (SCENE_TYPES lives here)
  voice.py      KokoroVoice (local, free) and SilentVoice (tests)
  captions.py   caption chunks timed to the narration
  draw.py       fonts, text patches, photo slow-zoom, compositing helpers
  scenes.py     scene templates: hook, product_hero, feature_card, cta_end
  render.py     voice -> timing -> frames -> ffmpeg; stills.png + report.json; CLI
demo/           plan_demo.json (16:9), plan_demo_vertical.json (9:16), placeholder photos
tests/test_m1.py
models/         Kokoro model files (not in git; see models/README.md)
runs/           output folders (not in git)
```

Commands (PowerShell, from this folder, with `.venv` active):

```powershell
python -m pytest -q                                              # 11 tests
python -m video.render demo\plan_demo.json --stills-only         # one frame per scene
python -m video.render demo\plan_demo.json --preview             # half size, fast
python -m video.render demo\plan_demo.json                       # full size
python -m video.render demo\plan_demo.json --voice silent        # without Kokoro
```

Known: with narration only, a QA "tail" check reports silence in the gaps between
scenes. The music bed in milestone 2 fixes this.

## Plan JSON (contract between the AI roles and the renderer)

```json
{
  "title": "...", "format": "16:9 | 9:16 | 4:5",
  "brand": {"name": "...", "product_name": "...", "logo": "logo.png",
            "primary": "#23302A", "accent": "#C8742C", "text": "#FFFFFF"},
  "voice": {"name": "af_heart", "speed": 1.0},
  "scenes": [
    {"id": "s1", "type": "hook",
     "visual": {"photo": "photos/photo-1.jpg", "focus": [0.5, 0.55], "zoom": [1.0, 1.08]},
     "on_screen": "Built for the trail.",
     "narration": "Loose dirt. Rocky climbs. Long miles. Your boots should keep up.",
     "min_seconds": 2.5}
  ]
}
```

Paths are relative to the plan file. From milestone 3, each scene also carries
`purpose` and `fact_ids`.

## Milestones (build in order; each must work before the next)

- **M1 Renderer** — done.
- **M2 More scenes + sound:** scene types `detail` (crop on a feature via `focus` + stronger
  zoom), `lifestyle` (video clip input: a local file from `clips/`, later also Pexels/Pixabay
  downloads; plan field `visual.clip` + optional `visual.label` such as "AI-generated" shown
  small in a corner), `spec_sheet` (facts typed in one by one), `how_to_steps` (numbered
  steps). Music bed from a local file in `assets/music/` (license noted in
  `assets/music/sources.json`), ducked under the voice; short crossfades between scenes; all
  three formats tested. Done when: tests pass, a demo plan uses all 8 types, and QA checks
  pass including "tail".
- **M3 AI roles:** `brief.json` from ShelfMic → Strategist → Director → Writer → `plan.json`
  (Gemini free tier, JSON output, validated, one retry on bad JSON). Copy ShelfMic's
  `llm.py`, `claims.py`, `generator.py` into this project and reuse them. Tests use a fake LLM.
- **M4 Quality loop:** rule checks + Critic (Groq) + up to 2 revision rounds; scores saved in
  `critique.json`.
- **M5 Assets:** Gemini vision tags photos (what they show + focus point); Pexels and Pixabay
  B-roll search, download and license record; AI clips from `clips/` matched to scenes.
- **M6 Long form:** chapters for 3–10 minute videos, recap, cutdowns (15 s, 30 s, 9:16).
- **M7 Flask UI:** brief → plan review (user can edit scenes) → preview → approve → final.
- **M8 Evaluation + docs:** rubric scores before/after the Critic, claims caught, classmates
  rate videos 1–5 on ABCD, render times, cost ($0); README, screenshots, demo video.

## Code conventions

- Python 3.11+. numpy + Pillow + ffmpeg (subprocess). No OpenCV, no Node.
- Frames are float32 numpy arrays (H, W, 3), 0–255. Draw text and boxes once per scene as
  RGBA patches; blend per frame (see `draw.py`).
- New scene type = subclass `scenes.BaseScene` (`setup()` + `draw(t)`), register it in
  `scenes.TEMPLATES` and `plan.SCENE_TYPES`, add a demo scene and a test.
- Errors the user may see are clear sentences (`PlanError`, `VoiceError`, `RenderError`).
- Tests never call real APIs or need Kokoro: use `SilentVoice` and a fake LLM.
- Check visual changes with `--stills-only` (fast) before a full render.
