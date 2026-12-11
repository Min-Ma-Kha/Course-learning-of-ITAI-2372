# ShelfMic Video Agent

ITAI 2372 final project (Houston City College). ShelfMic writes product descriptions for a
target audience; this project extends it into a full **AI automation agent** that plans, writes,
checks, and renders a narrated marketing video — all from a single brief.

**Status:** all 8 milestones are built and the automated tests pass. The AI roles (Gemini, Groq),
photo tagging and stock search are tested with recorded fake responses; a full run needs free API
keys in `.env`. Plans the truth gate still flags, or that the Critic could not score, are marked
"needs review" instead of passing.

---

## What it does

1. You give it a `brief.json` with product facts, photos, audience and tone.
2. The **Strategist** (Gemini) picks an angle, hook idea, and length.
3. The **Director** (Gemini) plans the scenes from a fixed vocabulary (hook, feature card, CTA, etc.).
4. The **Writer** (Gemini) writes narration and on-screen text, sized to fit.
5. **Rule checks** verify timing, word budget, branding, and truth-gate facts.
6. The **Critic** (Groq / Llama 3.3) scores the plan 1–5 on the ABCD rubric. Director and
   Writer revise if needed (up to 2 rounds).
7. **Vision** (Gemini) tags each product photo for the best focus point.
8. **Stock B-roll** is searched on Pexels / Pixabay for lifestyle scenes.
9. **Kokoro** narrates every scene locally; audio length sets each scene's duration.
10. **ffmpeg** joins frames + audio, normalizes loudness, burns in captions.
11. **Cutdowns** (15 s and 30 s, 9:16) are generated for social media.
12. The **Flask UI** lets you review and edit the plan, approve a preview, and download
    the final MP4. Classmates can rate the video 1–5 on ABCD at `/rate`.

Everything runs on free tools. API cost: **$0**.

---

## Quick start

```powershell
# 1. Create the Python environment (Python 3.12, Windows on ARM)
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. Download the Kokoro voice model (~120 MB)
#    See models\README.md for the two files to download into models\

# 3. Copy .env.example to .env and add your free API keys
copy .env.example .env
# Then edit .env — only GEMINI_API_KEY is required; the rest are optional

# 4. Run the tests
python -m pytest -q

# 5. Start the web UI
python app.py
# Open http://127.0.0.1:5000  — click "Use Demo Brief"
```

---

## CLI usage

```powershell
# Generate a plan from a brief (no rendering)
python -m video.pipeline demo\brief_demo.json

# Generate + render immediately (preview size)
python -m video.pipeline demo\brief_demo.json --render --preview

# Render an existing plan
python -m video.render demo\plan_demo.json --preview
python -m video.render demo\plan_demo.json --stills-only
```

Output files land in `runs\<plan-stem>-<timestamp>\`:
- `video.mp4` — the finished video
- `stills.png` — one frame per scene (contact sheet)
- `narration.wav` — the voice track
- `report.json` — timings, scene list, file names
- `critique.json` — Critic scores and round-by-round feedback
- `eval.json` — before/after rubric scores, claims caught, timings, cost
- `plan_15s.json` / `plan_30s.json` — 9:16 social cutdowns

---

## Project layout

```
video/
  config.py         sizes, timing rules, fonts, voice settings
  plan.py           plan JSON loader and validator (SCENE_TYPES lives here)
  scenes.py         all scene templates (BaseScene subclasses)
  render.py         voice → timing → frames → ffmpeg
  captions.py       captions timed to the narration
  draw.py           text patches, photo slow-zoom, compositing helpers
  voice.py          KokoroVoice (local) and SilentVoice (tests)
  agents.py         Strategist, Director, Writer (Gemini)
  critic.py         Critic (Groq / Llama 3.3) — ABCD rubric scorer
  rules.py          rule checks: timing, word budget, branding, CTA
  claims.py         truth-gate: narration vs approved facts
  pipeline.py       full pipeline + CLI entry point
  brief.py          brief.json loader and validator
  llm.py            Gemini and Groq API wrappers
  vision.py         Gemini Vision photo tagger
  stock.py          Pexels + Pixabay search and download
  cutdown.py        15 s / 30 s social cutdown generator
  eval.py           evaluation metrics (before/after Critic, claims, timings)
app.py              Flask web UI (single-file, localhost)
templates/          Jinja2 HTML templates
static/app.css      UI styles
demo/               brief_demo.json, AI-generated demo photos (Nano Banana), logo
assets/             fonts (OFL), music bed
models/             Kokoro ONNX files (not in git; see models\README.md)
runs/               render output folders (not in git)
tests/              pytest test files (test_m1.py … test_m8.py)
```

---

## Scene types

| Type | Description |
|---|---|
| `hook` | Bold benefit line over the best product photo (first 5 seconds) |
| `product_hero` | Product photo with slow zoom and product name |
| `feature_card` | One fact in large type beside a product photo |
| `cta_end` | Brand colors, logo/name, and the call to action |
| `detail` | Extreme close-up on a product feature |
| `spec_sheet` | Brand-colored card listing specs one by one |
| `how_to_steps` | Brand-colored card with numbered steps |
| `lifestyle` | Video clip background with optional corner label |
| `chapter_title` | Full-screen title card between chapters (long videos) |
| `recap` | Key-takeaways card before the CTA |

---

## Marketability rubric (ABCD)

Based on Google's ABCDs of effective video ads. The Critic scores each criterion 1–5.
Pass = no score below 3 and average ≥ 4.

| Criterion | Passes when |
|---|---|
| Attention | Hook shows the product or main benefit in the first 5 seconds |
| Branding | Product name shown and spoken early, repeated at the end |
| Connection | Benefits tied to this audience's needs; tone fits the age group |
| Direction | Clear call to action, more direct toward the end |
| Clarity | One idea per scene; on-screen text readable at phone size |
| Pacing | Picture changes often enough; no scene drags |
| Platform fit | Right aspect ratio and length; captions on |

---

## Evaluation (M8)

After each pipeline run, `eval.json` records:

- **Rubric scores before the Critic** (round 1) vs **after** (final round) with per-criterion delta
- **Claims caught** by the truth-gate checker
- **Pipeline seconds** (AI planning) and **render seconds** (frames + ffmpeg)
- **Cost: $0** — Gemini free tier, Groq free tier, Kokoro (local), Pexels/Pixabay free tiers

The Flask UI shows the evaluation at `/report`. Classmates can rate the video 1–5 on
Attention, Branding, Connection, and Direction at `/rate`; aggregate results appear at `/ratings`.

---

## Free APIs used

| Service | Used for | Tier |
|---|---|---|
| [Google Gemini](https://ai.google.dev/) | Strategist, Director, Writer, Vision tagging | Free |
| [Groq](https://console.groq.com/) | Critic (Llama 3.3 70B) | Free |
| [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) | Local TTS voice | Apache 2.0 |
| [Pexels](https://www.pexels.com/api/) | Stock B-roll search | Free |
| [Pixabay](https://pixabay.com/api/docs/) | Stock B-roll fallback | Free |
| [ffmpeg](https://ffmpeg.org/) | Video encoding, audio mixing | GPL |

---

## Demo assets

The demo product, **TrailRunner Leather Boots**, is fictional. Its product photos in `demo/photos/`
were **generated manually by the author with Nano Banana 2 in the Gemini app** (not by this
pipeline), and each one is listed in `demo/photos/sources.json` with `"ai_generated": true`.
Scenes that use them show a small "AI-generated" tag. `clips/demo_trail.mp4` is a generated test
clip (labeled "Demo clip"), and `assets/music/placeholder.wav` is placeholder noise to be replaced
with a CC0 track.

## Credits

- Voice: [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) (Apache 2.0) via kokoro-onnx.
- Marketability rubric: Google's [ABCDs of effective video ads](https://www.thinkwithgoogle.com/marketing-strategies/video/video-ad-creative-abcd-framework/).
- Design reference: [claude-video-kit](https://github.com/edotheDev/claude-video-kit) (MIT).
- Fonts: system fonts (Segoe UI / Arial); Inter (OFL) is used if added to `assets/fonts/`.
