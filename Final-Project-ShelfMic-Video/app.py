"""Milestone 7 Flask UI: brief → plan review → preview → approve → final.

Usage (from the project folder with .venv active):
  python app.py                    starts on http://127.0.0.1:5000
"""

import json
import threading
from datetime import datetime
from pathlib import Path

from flask import (Flask, abort, jsonify, redirect, render_template,
                   request, send_from_directory, url_for)

ROOT = Path(__file__).resolve().parent
RUNS_DIR = ROOT / "runs"

app = Flask(__name__, template_folder="templates", static_folder="static")
app.secret_key = "shelfmic-dev-local"

# Single-user module-level state (fine for a local classroom tool)
_state: dict = {}
_job: dict = {"status": "idle", "message": "", "error": "", "redirect": ""}


def _reset_job(message: str = "") -> None:
    _job.update({"status": "running", "message": message, "error": "", "redirect": ""})


# ─── Background jobs ────────────────────────────────────────────────────────

def _run_pipeline_job(brief_path: str) -> None:
    try:
        from video.pipeline import run_pipeline
        _, plan_dict, meta = run_pipeline(brief_path)
        _state["plan_dict"] = plan_dict
        _state["meta"] = meta
        _state["brief_path"] = brief_path
        _job.update({"status": "done", "message": "Pipeline complete.",
                     "error": "", "redirect": "/plan"})
    except Exception as exc:
        _job.update({"status": "error", "message": "", "error": str(exc), "redirect": ""})


def _run_preview_job() -> None:
    try:
        from video.pipeline import save_plan
        from video.plan import parse_plan
        from video.render import render

        brief_path = Path(_state["brief_path"])
        plan_dict = _state["plan_dict"]
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        run_dir = RUNS_DIR / f"ui-preview-{stamp}"
        run_dir.mkdir(parents=True, exist_ok=True)
        plan_path = run_dir / "plan.json"
        save_plan(plan_dict, plan_path)
        plan = parse_plan(plan_dict, brief_path.parent)
        plan.source = plan_path
        video_out = run_dir / "preview.mp4"
        report = render(plan, video_out, preview=True)
        _state["run_dir"] = run_dir.relative_to(RUNS_DIR).as_posix()
        _state["report"] = report
        _job.update({"status": "done", "message": "Preview ready.",
                     "error": "", "redirect": "/preview"})
    except Exception as exc:
        _job.update({"status": "error", "message": "", "error": str(exc), "redirect": ""})


def _run_final_job() -> None:
    try:
        from video.pipeline import save_plan
        from video.plan import parse_plan
        from video.render import render

        brief_path = Path(_state["brief_path"])
        plan_dict = _state["plan_dict"]
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        run_dir = RUNS_DIR / f"ui-final-{stamp}"
        run_dir.mkdir(parents=True, exist_ok=True)
        plan_path = run_dir / "plan.json"
        save_plan(plan_dict, plan_path)
        plan = parse_plan(plan_dict, brief_path.parent)
        plan.source = plan_path
        video_out = run_dir / "video.mp4"
        report = render(plan, video_out, preview=False)
        from video.eval import build_eval_report, save_eval_report
        eval_rep = build_eval_report(_state.get("meta", {}), report)
        save_eval_report(eval_rep, run_dir / "eval.json")
        _state["run_dir"] = run_dir.relative_to(RUNS_DIR).as_posix()
        _state["report"] = report
        _state["eval"]   = eval_rep
        _job.update({"status": "done", "message": "Final render complete.",
                     "error": "", "redirect": "/final"})
    except Exception as exc:
        _job.update({"status": "error", "message": "", "error": str(exc), "redirect": ""})


# ─── Routes ─────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/generate", methods=["POST"])
def generate():
    brief_src = request.form.get("brief_path", "").strip()
    if brief_src == "demo":
        brief_path = ROOT / "demo" / "brief_demo.json"
    else:
        p = Path(brief_src)
        brief_path = p if p.is_absolute() else ROOT / p
    if not brief_path.is_file():
        return render_template("index.html",
                               error=f"Brief not found: {brief_path}"), 400
    _reset_job("Starting pipeline…")
    t = threading.Thread(target=_run_pipeline_job,
                         args=(str(brief_path),), daemon=True)
    t.start()
    return redirect(url_for("generating"))


@app.route("/generating")
def generating():
    return render_template("generating.html")


@app.route("/status")
def status():
    return jsonify(dict(_job))


@app.route("/plan")
def plan_review():
    if "plan_dict" not in _state:
        return redirect(url_for("index"))
    return render_template("plan.html",
                            plan=_state["plan_dict"],
                            meta=_state.get("meta", {}))


@app.route("/plan/save", methods=["POST"])
def plan_save():
    if "plan_dict" not in _state:
        return jsonify({"ok": False, "error": "No plan in memory."}), 400
    data = request.get_json(silent=True)
    if not data:
        return jsonify({"ok": False, "error": "No JSON body."}), 400
    _state["plan_dict"] = data
    return jsonify({"ok": True})


@app.route("/plan/preview", methods=["POST"])
def plan_preview():
    if "plan_dict" not in _state:
        return redirect(url_for("index"))
    _reset_job("Rendering preview…")
    t = threading.Thread(target=_run_preview_job, daemon=True)
    t.start()
    return redirect(url_for("preview"))


@app.route("/preview")
def preview():
    return render_template("preview.html",
                            run_dir=_state.get("run_dir"),
                            report=_state.get("report"))


@app.route("/plan/approve", methods=["POST"])
def plan_approve():
    if "plan_dict" not in _state:
        return redirect(url_for("index"))
    _reset_job("Rendering final video…")
    t = threading.Thread(target=_run_final_job, daemon=True)
    t.start()
    return redirect(url_for("final"))


@app.route("/final")
def final():
    return render_template("final.html",
                            run_dir=_state.get("run_dir"),
                            report=_state.get("report"))


@app.route("/runs/<path:filename>")
def serve_run_file(filename):
    full = RUNS_DIR / filename
    if not full.is_file():
        abort(404)
    return send_from_directory(RUNS_DIR, filename)


# ─── M8: Evaluation report + classmate ratings ──────────────────────────────

@app.route("/report")
def report_view():
    if "meta" not in _state:
        return redirect(url_for("index"))
    from video.eval import build_eval_report
    eval_rep = _state.get("eval") or build_eval_report(
        _state["meta"], _state.get("report"))
    return render_template("report.html",
                            eval=eval_rep,
                            run_dir=_state.get("run_dir"))


@app.route("/rate")
def rate():
    return render_template("rate.html",
                            run_dir=_state.get("run_dir"),
                            report=_state.get("report"))


@app.route("/rate/submit", methods=["POST"])
def rate_submit():
    if not _state.get("run_dir"):
        return redirect(url_for("index"))

    rater = request.form.get("rater", "").strip() or "anonymous"
    scores = {}
    for criterion in ("attention", "branding", "connection", "direction"):
        try:
            scores[criterion] = max(1, min(5, int(request.form.get(criterion, 3))))
        except (ValueError, TypeError):
            scores[criterion] = 3
    comments = request.form.get("comments", "").strip()

    rating = {
        "rater":    rater,
        "scores":   scores,
        "avg":      round(sum(scores.values()) / len(scores), 2),
        "comments": comments,
    }

    run_path = RUNS_DIR / _state["run_dir"]
    ratings_path = run_path / "ratings.json"
    all_ratings = []
    if ratings_path.exists():
        try:
            all_ratings = json.loads(ratings_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            all_ratings = []
    all_ratings.append(rating)
    ratings_path.write_text(
        json.dumps(all_ratings, indent=2, ensure_ascii=False), encoding="utf-8")

    return redirect(url_for("ratings"))


@app.route("/ratings")
def ratings():
    run_dir_rel = _state.get("run_dir")
    all_ratings = []
    if run_dir_rel:
        ratings_path = RUNS_DIR / run_dir_rel / "ratings.json"
        if ratings_path.exists():
            try:
                all_ratings = json.loads(ratings_path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                all_ratings = []

    avg_scores = {}
    for criterion in ("attention", "branding", "connection", "direction"):
        vals = [r["scores"].get(criterion, 0)
                for r in all_ratings if r.get("scores")]
        avg_scores[criterion] = round(sum(vals) / len(vals), 2) if vals else 0.0

    return render_template("ratings.html",
                            ratings=all_ratings,
                            run_dir=run_dir_rel,
                            avg_scores=avg_scores)


if __name__ == "__main__":
    import logging
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    import os
    app.run(debug=os.getenv("FLASK_DEBUG") == "1", host="127.0.0.1", port=5000)
