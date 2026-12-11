# Setup, step by step (Windows, PowerShell)

Follow these in order. Each step ends with a check so you know it worked.

## 1. Put the project in your Documents folder

Unzip `Final-ShelfMic-Video.zip` into `C:\Users\uniqu\Documents\`, next to your other
course projects:

```
Documents\
  Module-06-ShelfMic\Module-06-ShelfMic\
  Final-ShelfMic-Video\      <- this project
```

Open PowerShell in `Final-ShelfMic-Video`.

## 2. Check ffmpeg (renders the video)

ffmpeg 8.1 is already installed on your laptop. Check it:

```powershell
ffmpeg -version
```

**Check:** the first line starts with `ffmpeg version`. If not: `winget install Gyan.FFmpeg`,
then open a new PowerShell.

## 3. Create the Python environment

Use Python 3.12 (`py -3.12`). Your laptop is Windows on ARM; every package this project
needs has a native ARM64 build, and your current Python 3.12 also works.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If PowerShell blocks the activate script, run this once, then activate again:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

**Check:** your prompt starts with `(.venv)`.

## 4. Download the voice model (free, runs on your laptop)

```powershell
Invoke-WebRequest https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.int8.onnx -OutFile models\kokoro-v1.0.int8.onnx
Invoke-WebRequest https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin -OutFile models\voices-v1.0.bin
```

**Check:** `dir models` shows both files (about 92 MB and 28 MB).

## 5. Run the tests

```powershell
python -m pytest -q
```

**Check:** `181 passed`.

## 6. Run the web UI (all milestones done)

```powershell
python app.py
```

Open `http://127.0.0.1:5000` in your browser. Click **Use Demo Brief** to generate a full
video plan from the demo product brief. After the AI pipeline finishes you can:

- Review and edit every scene's text on the **Plan** page
- Click **Render Preview** to get a fast half-size preview with voice
- Approve the preview to start the **Final** full-size render
- Download the MP4 and cutdowns
- View the **Evaluation Report** at `/report` (rubric scores, claims, timings, cost)
- Share the rating link `/rate` with classmates

## 7. Render from the CLI (without the UI)

```powershell
# Generate a plan from the demo brief
python -m video.pipeline demo\brief_demo.json

# Generate + render at preview size
python -m video.pipeline demo\brief_demo.json --render --preview

# Render an existing hand-written plan
python -m video.render demo\plan_demo.json --preview
```

## 8. Save your work to GitHub

```powershell
git add .
git commit -m "Final project: ShelfMic Video milestone 1"
git push
```

`.gitignore` keeps the model files, `.env`, `runs\` and videos out of git.

## Troubleshooting

| Problem | Fix |
|---|---|
| `ffmpeg was not found` | Open a new PowerShell after installing, or restart the computer |
| `Kokoro model file not found` | Repeat step 4; the files must be in `models\` |
| `pip` can't install `onnxruntime` (some Windows on ARM laptops) | Render with `--voice silent` for now and ask Claude Code to help pick a voice setup that works on your machine |
| Text looks plain | Put an OFL font such as Inter (`Inter-Bold.ttf`, `Inter-Regular.ttf`) in `assets\fonts\` |
| Render is slow | Use `--preview` while working; render full size only at the end |
