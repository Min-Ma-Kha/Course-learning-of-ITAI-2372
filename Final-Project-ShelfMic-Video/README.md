# ShelfMic Video Agent

**Final project for ITAI 2372 (Artificial Intelligence Applications) at Houston City College.**
One-person project. The assignment was to build an **AI automation agent**. This project extends
**ShelfMic** (my Module 06 app, which writes product descriptions for a target audience) into an
agent that plans, writes, checks and renders a narrated **marketing video** for a product, using
only free tools.

**Preview video:** [`demo/preview/trailrunner-demo-16x9.mp4`](demo/preview/trailrunner-demo-16x9.mp4)
(open the link, then use **View raw** or the download button if GitHub doesn't play it in the page).

---

## What the agent does

1. You give it a `brief.json`: product name, approved facts, photos, audience, tone and format.
2. **Strategist** (Gemini) picks the angle, the hook and the length.
3. **Director** (Gemini) plans scenes from a fixed set of scene types.
4. **Writer** (Gemini) writes the narration and on-screen text.
5. **Truth gate** checks every line people hear or read (narration, on-screen text, spec lists,
   steps) against the approved facts. Each scene must point to the facts it uses (`fact_ids`).
6. **Rule checks** (timing, word budget, branding, call to action) and a **Critic** (Groq,
   Llama 3.3) score the plan on a marketing rubric (Google's ABCD: Attention, Branding,
   Connection, Direction, plus Clarity, Pacing, Platform fit). Weak plans are revised.
   Plans still flagged, or not scored, are marked **needs review** instead of passing.
7. **Vision** (Gemini) picks the focus point of each photo. **Pexels / Pixabay** supply free stock
   clips for lifestyle scenes (license recorded).
8. **Kokoro** speaks the narration on your own computer; the voice length sets each scene's length.
9. **ffmpeg** renders the video with captions, slow photo zooms, music ducked under the voice and
   normalized loudness, in 16:9, 9:16 or 4:5, plus 15 s and 30 s social cutdowns.
10. A **web app** (Flask) lets a person review and edit the plan, watch a preview, approve it and
    download the final video. A human always approves before the final render.

Scene types: `hook`, `product_hero`, `feature_card`, `detail`, `lifestyle`, `spec_sheet`,
`how_to_steps`, `cta_end`, plus `chapter_title` and `recap` for long videos.

---

## Can anyone run it?

**Yes.** It runs on Windows, macOS or Linux, and everything it uses is free.

- **Without any API key** you can run the tests and render the demo videos (the plans are
  already written). The voice runs offline.
- **To let the AI write a new plan** from a brief, you need your own **free Gemini API key**.
  A free **Groq** key turns on the Critic. Pexels and Pixabay keys are optional.
- No GPU is needed.

---

## Step-by-step setup

The commands are for **Windows PowerShell**. On macOS or Linux use the line marked *(mac/Linux)*.

### 1. Install the tools

- **Python 3.11 or newer** (3.12 recommended): <https://www.python.org/downloads/>
  On Windows, tick **"Add python.exe to PATH"** in the installer.
- **ffmpeg** (must be on PATH):
  - Windows: `winget install Gyan.FFmpeg`, then open a **new** PowerShell window
  - macOS: `brew install ffmpeg`  ·  Ubuntu/Debian: `sudo apt install ffmpeg`
- **Git**: <https://git-scm.com/downloads>

Check them:

```powershell
python --version
ffmpeg -version
git --version
```

### 2. Download the project

This project lives in a folder of my course repository:

```powershell
git clone https://github.com/Min-Ma-Kha/Course-learning-of-ITAI-2372.git
cd Course-learning-of-ITAI-2372\Final-Project-ShelfMic-Video
```

### 3. Create a virtual environment and install the packages

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

*(mac/Linux)* `python3 -m venv .venv` then `source .venv/bin/activate`, then the same `pip` line.

If PowerShell refuses to run `Activate.ps1`, run
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, then try again.

### 4. Download the voice model (about 115 MB, free, Apache 2.0)

```powershell
mkdir models
curl.exe -L -o models\kokoro-v1.0.int8.onnx https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.int8.onnx
curl.exe -L -o models\voices-v1.0.bin https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin
```

*(mac/Linux)* same URLs with `curl -L -o models/...`.
You can skip this step and add `--voice silent` to any render command (the video then has no voice).

### 5. Run the tests

```powershell
python -m pytest -q
```

All tests should pass. They use fake AI answers, so no API key is needed.

### 6. Render the demo videos (no API key needed)

```powershell
python -m video.render demo\plan_demo_m2.json              # 16:9, all 8 scene types
python -m video.render demo\plan_demo_m2_vertical.json     # 9:16 for phones
python -m video.render demo\plan_demo.json --preview       # short demo, half size, faster
python -m video.render demo\plan_demo.json --stills-only   # one frame per scene, very fast
```

Each run makes a folder `runs\<plan-name>-<date-time>\` with `video.mp4`, `stills.png`
(one frame per scene), `narration.wav` and `report.json`.

### 7. Add your free API keys (only for AI planning)

```powershell
copy .env.example .env
notepad .env
```

Fill in what you have and save:

| Setting | Where to get it (free) | Needed? |
|---|---|---|
| `GEMINI_API_KEY` | Google AI Studio: <https://aistudio.google.com/apikey> | Yes, for AI planning |
| `GROQ_API_KEY` | <https://console.groq.com/keys> | Optional (turns on the Critic) |
| `PEXELS_API_KEY` | <https://www.pexels.com/api/> | Optional (stock clips) |
| `PIXABAY_API_KEY` | <https://pixabay.com/api/docs/> | Optional (stock clips) |

`.env` is ignored by git. **Never commit it or share your keys.** Note: on Gemini's free tier,
Google may use prompts to improve its products, so don't put private data in a brief.

### 8. Let the agent make a video from a brief

```powershell
python -m video.pipeline demo\brief_demo.json --render --preview
```

This writes `generated_plan.json`, `critique.json` (Critic scores), `eval.json` (scores before
and after revision, claims caught, timings, cost) and the 15 s / 30 s cutdown plans next to the
brief, then renders the video into `runs\`.

### 9. Use the web app

```powershell
pip install flask        # already included in requirements.txt
python app.py
```

Open <http://127.0.0.1:5000>, click **Use Demo Brief**, review or edit the plan, render a preview,
then approve the final video. Classmates can rate the video 1–5 at `/rate`; results are at
`/ratings`. The app only listens on your own computer.

### Make a video for your own product

Copy `demo\brief_demo.json` to a new folder, put your product photos next to it, list **only
true facts** about your product, and run step 8 on your brief.

---

## Project layout

```
video/        the agent: config, plan validation, scenes, render, voice, captions,
              agents (Strategist/Director/Writer), critic, rules, claims (truth gate),
              pipeline, brief, llm, vision, stock, cutdown, eval
app.py        Flask web app;  templates/ and static/ hold its pages and styles
demo/         demo brief and plans, AI-generated demo photos, logo, preview video
clips/        video clips for lifestyle scenes
assets/music/ music bed and its license list (sources.json)
models/       Kokoro voice files (downloaded in step 4, not in git)
runs/         render output (not in git)
tests/        automated tests, one file per milestone
```

---

## Demo assets and honesty notes

- The demo product, **TrailRunner Leather Boots**, is **fictional**.
- Its photos in `demo/photos/` were **generated manually by me with Nano Banana 2 in the Gemini
  app** (not by this pipeline). Each one is listed in `demo/photos/sources.json` with
  `"ai_generated": true`, and scenes that use them show a small **"AI-generated"** tag.
- `clips/demo_trail.mp4` is a generated test clip (labeled "Demo clip"), and
  `assets/music/placeholder.wav` is placeholder noise; both should be replaced with real
  footage and a CC0 music track.
- The AI roles have been tested with recorded fake answers. A live run needs your own keys (step 7).
- Known limit: the 30-second cutdown can run a few seconds long, because each scene stretches to
  fit its narration.

## Credits

- Voice: [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) (Apache 2.0) via kokoro-onnx.
- AI: Google Gemini API (free tier), Groq (free tier). Stock footage: Pexels, Pixabay (free).
- Rendering: [ffmpeg](https://ffmpeg.org/), NumPy, Pillow. Web app: Flask.
- Rubric: Google's [ABCDs of effective video ads](https://www.thinkwithgoogle.com/marketing-strategies/video/video-ad-creative-abcd-framework/).
- Design reference: [claude-video-kit](https://github.com/edotheDev/claude-video-kit) (MIT).
- Built with help from Claude (Anthropic) as a coding assistant.
