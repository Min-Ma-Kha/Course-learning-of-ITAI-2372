"""Pipeline: brief.json → Strategist → Director → Writer → Quality loop → plan.json.

Usage (from the project folder with .venv active):
  python -m video.pipeline demo/brief_demo.json
  python -m video.pipeline demo/brief_demo.json --out demo/my_plan.json
  python -m video.pipeline demo/brief_demo.json --render --preview

The pipeline saves a plan.json next to the brief (or at --out) and prints
the path. Add --render to also render the video immediately.
"""

import argparse
import json
import logging
import sys
import time
from pathlib import Path

from . import config
from . import claims as _claims
from . import critic as _critic
from . import cutdown as _cutdown
from . import eval as _eval
from . import rules as _rules
from . import stock as _stock
from . import vision as _vision
from .agents import LLMError, run_director, run_strategist, run_writer
from .brief import BriefError, load_brief
from .plan import PlanError, parse_plan

logger = logging.getLogger("video.pipeline")


def _build_plan_dict(brief, strategy, director_scenes, writer_out):
    """Merge Director and Writer outputs into a plan dict ready for parse_plan."""
    writer_by_id = {s["id"]: s for s in writer_out.get("scenes", [])}
    photos = brief.get("photos") or []
    clips  = brief.get("clips")  or []

    plan_scenes = []
    for ds in director_scenes:
        ws = writer_by_id.get(ds["id"], {})

        # Resolve photo
        visual = {}
        pnum = ds.get("photo_number")
        if pnum is not None:
            idx = max(0, min(int(pnum) - 1, len(photos) - 1)) if photos else -1
            if idx >= 0:
                visual["photo"] = photos[idx]

        # Resolve clip
        cidx = ds.get("clip_index")
        if cidx is not None and clips:
            clip_idx = max(0, min(int(cidx) - 1, len(clips) - 1))
            visual["clip"] = clips[clip_idx]
            label = ds.get("label", "AI-generated")
            if label:
                visual["label"] = label

        # Zoom
        style = ds.get("zoom_style", "normal")
        if style == "detail" or ds.get("type") == "detail":
            visual["zoom"] = [1.20, 1.40]
        elif style == "reverse":
            visual["zoom"] = [1.08, 1.0]
        else:
            visual["zoom"] = [1.0, 1.08]
        visual["focus"] = [0.5, 0.5]   # M5 vision tagging will refine these

        # Merge specs / steps: Writer takes priority over Director
        specs = ws.get("specs") or ds.get("specs") or []
        steps = ws.get("steps") or ds.get("steps") or []

        scene = {
            "id":          ds["id"],
            "type":        ds["type"],
            "purpose":     ds.get("purpose", ""),
            "fact_ids":    ds.get("fact_ids", []),
            "on_screen":   ws.get("on_screen", ""),
            "narration":   ws.get("narration", ""),
            "visual":      visual,
            "min_seconds": ds.get("duration_seconds", config.MIN_SCENE_SECONDS),
        }
        if specs:
            scene["specs"] = specs
        if steps:
            scene["steps"] = steps
        plan_scenes.append(scene)

    brand = brief.get("brand", {})
    music = brief.get("music") or {}
    voice = brief.get("voice") or {}

    plan = {
        "title":  f'{brief["product_name"]} – AI generated',
        "format": brief["format"],
        "brand": {
            "name":         brand.get("name", brief["product_name"]),
            "product_name": brief["product_name"],
            "logo":         brand.get("logo"),
            "primary":      brand.get("primary", "#1F2A24"),
            "accent":       brand.get("accent",  "#C8742C"),
            "text":         brand.get("text",    "#FFFFFF"),
        },
        "voice": {
            "name":  voice.get("name",  config.KOKORO_VOICE),
            "speed": voice.get("speed", config.KOKORO_SPEED),
        },
        "scenes": plan_scenes,
    }
    if music.get("file"):
        plan["music"] = {"file": music["file"], "volume": music.get("volume", 0.4)}
    return plan


def _claims_check(brief, strategy, director_scenes, writer_out, fact_texts, critique=None):
    """Run Writer + claims check, retrying once on flagged claims. Returns writer_out."""
    check = _check_all_text(brief, writer_out, fact_texts)
    if check["flags"]:
        logger.warning("Claims check flagged %d item(s): %s — asking Writer to revise.",
                       len(check["flags"]), [f["term"] for f in check["flags"]])
        writer_out = run_writer(brief, strategy, director_scenes,
                                flagged=check["flags"], critique=critique)
        final = _check_all_text(brief, writer_out, fact_texts)   # never trust the retry blindly
        check["remaining_flags"] = final["flags"]
        if final["flags"]:
            logger.warning("Claims still flagged after revision: %s — plan needs human review.",
                           [f["term"] for f in final["flags"]])
    else:
        check["remaining_flags"] = []
    return writer_out, check


def _check_all_text(brief, writer_out, fact_texts):
    """Truth gate over everything the viewer hears or reads: narration, on-screen text, specs, steps."""
    parts = []
    for s in writer_out.get("scenes", []):
        parts += [s.get("narration", ""), s.get("on_screen", "")]
        parts += [str(x) for x in (s.get("specs") or [])] + [str(x) for x in (s.get("steps") or [])]
    return _claims.check_narration(" ".join(p for p in parts if p), brief["product_name"], fact_texts)


def check_fact_ids(brief, plan_scenes):
    """Every fact_id must exist in the brief; every scene except hook/cta_end needs one."""
    known = {f["id"] for f in brief.get("facts", [])}
    issues = []
    for s in plan_scenes:
        ids = s.get("fact_ids") or []
        bad = [i for i in ids if i not in known]
        if bad:
            issues.append(f"Scene {s.get('id')}: unknown fact_ids {bad}.")
        if not ids and s.get("type") not in ("hook", "cta_end", "chapter_title"):
            issues.append(f"Scene {s.get('id')}: no fact_ids — every claim must come from a fact.")
    return issues


def run_pipeline(brief_path):
    """Full pipeline. Returns (Plan object, plan dict, metadata dict)."""
    brief_path = Path(brief_path)
    brief = load_brief(brief_path)
    brief_dir = brief_path.parent
    started = time.perf_counter()
    metadata = {}
    fact_texts = [f["text"] for f in brief["facts"]]

    logger.info("Strategist: analyzing brief for %s…", brief["product_name"])
    strategy = run_strategist(brief)
    metadata["strategy"] = strategy
    logger.info("Strategy: %s (%ds)",
                strategy.get("key_message", ""), strategy.get("recommended_seconds", 0))

    logger.info("Director: planning scenes…")
    director_out = run_director(brief, strategy)
    director_scenes = director_out.get("scenes", [])
    logger.info("Director: %d scenes planned.", len(director_scenes))

    logger.info("Writer: writing narration…")
    writer_out = run_writer(brief, strategy, director_scenes)
    writer_out, claims_check = _claims_check(brief, strategy, director_scenes,
                                             writer_out, fact_texts)
    metadata["claims_check"] = claims_check

    # Quality loop: rules check + Critic, up to CRITIC_MAX_ROUNDS total Critic calls
    critique_rounds = []
    for revision in range(config.CRITIC_MAX_ROUNDS):
        plan_dict = _build_plan_dict(brief, strategy, director_scenes, writer_out)
        rule_issues = _rules.check_rules(brief, plan_dict["scenes"])
        rule_issues += check_fact_ids(brief, plan_dict["scenes"])

        try:
            critique = _critic.run_critic(brief, strategy, plan_dict["scenes"])
        except LLMError as exc:
            logger.warning("Critic skipped (%s).", exc)
            critique = {"scores": {}, "average": 0.0, "passed": None, "skipped": True,
                        "issues": [], "fixes": []}

        round_result = {
            "round":        revision + 1,
            "rules_issues": rule_issues,
            "rules_passed": not rule_issues,
            **critique,
        }
        critique_rounds.append(round_result)
        logger.info("Quality round %d: rules=%s, critic_avg=%.2f, passed=%s",
                    revision + 1,
                    "ok" if not rule_issues else f"{len(rule_issues)} issues",
                    critique.get("average", 0.0),
                    round_result["rules_passed"] and critique["passed"])

        if critique.get("skipped"):
            break                       # no Critic: nothing to revise against; flagged for review below
        all_good = not rule_issues and critique["passed"]
        if all_good or revision + 1 >= config.CRITIC_MAX_ROUNDS:
            break

        # Revise: Director + Writer (with combined feedback)
        feedback = {
            "issues": rule_issues + critique.get("issues", []),
            "fixes":  critique.get("fixes", []),
        }
        logger.warning("Quality check round %d failed; asking Director+Writer to revise. "
                       "Issues: %s", revision + 1, feedback["issues"])
        director_out = run_director(brief, strategy, critique=feedback)
        director_scenes = director_out.get("scenes", [])
        writer_out = run_writer(brief, strategy, director_scenes, critique=feedback)
        writer_out, _ = _claims_check(brief, strategy, director_scenes,
                                      writer_out, fact_texts, critique=feedback)

    metadata["critique"] = {
        "rounds":       critique_rounds,
        "final_passed": bool(
            critique_rounds[-1]["rules_passed"] and critique_rounds[-1]["passed"] is True
            and not claims_check.get("remaining_flags")
        ) if critique_rounds else False,
        "critic_skipped": bool(critique_rounds and critique_rounds[-1].get("skipped")),
        "claims_remaining": claims_check.get("remaining_flags", []),
    }

    plan_dict = _build_plan_dict(brief, strategy, director_scenes, writer_out)

    # Asset enrichment (M5): vision-tag photos, fetch stock clips
    license_records = enrich_assets(plan_dict, brief_dir)
    metadata["stock_licenses"] = license_records

    # Cutdowns (M6): 15 s and 30 s social versions in 9:16
    metadata["cutdowns"] = {
        "15s": _cutdown.make_cutdown(plan_dict, 15, fmt="9:16"),
        "30s": _cutdown.make_cutdown(plan_dict, 30, fmt="9:16"),
    }
    logger.info("Cutdowns generated: 15s (%d scenes), 30s (%d scenes).",
                len(metadata["cutdowns"]["15s"]["scenes"]),
                len(metadata["cutdowns"]["30s"]["scenes"]))

    plan = parse_plan(plan_dict, brief_dir)
    metadata["seconds"] = round(time.perf_counter() - started, 1)
    logger.info("Pipeline done in %.1fs.", metadata["seconds"])
    return plan, plan_dict, metadata


def enrich_assets(plan_dict, brief_dir):
    """Vision-tag photos and fetch stock clips for lifestyle scenes lacking one.

    Modifies plan_dict["scenes"] in place.
    Returns a list of stock license record dicts (may be empty).
    """
    brief_dir = Path(brief_dir)
    license_records = []

    # 1. Vision-tag each unique photo to refine focus points
    seen_photos: dict = {}
    for scene in plan_dict.get("scenes", []):
        photo_rel = (scene.get("visual") or {}).get("photo")
        if not photo_rel:
            continue
        if photo_rel not in seen_photos:
            photo_path = brief_dir / photo_rel
            if not photo_path.exists():
                seen_photos[photo_rel] = None
                continue
            try:
                tag = _vision.tag_photo(photo_path)
                seen_photos[photo_rel] = tag
                logger.info("Vision: '%s' — focus %s — %s",
                            photo_rel, tag["focus"], tag["description"])
            except LLMError as exc:
                logger.warning("Vision tagging skipped for '%s': %s", photo_rel, exc)
                seen_photos[photo_rel] = None
        tag = seen_photos[photo_rel]
        if tag is not None:
            scene["visual"]["focus"] = tag["focus"]

    # 2. Stock search for lifestyle scenes without a clip
    for scene in plan_dict.get("scenes", []):
        if scene.get("type") != "lifestyle":
            continue
        if (scene.get("visual") or {}).get("clip"):
            continue   # already has a clip

        purpose = scene.get("purpose", "")
        product_name = plan_dict.get("brand", {}).get("product_name", "")
        # Strip the product name to get a generic B-roll query
        query = purpose.replace(product_name, "").strip() or "outdoor adventure"

        results = _stock.search_pexels(query, n=3)
        if not results:
            results = _stock.search_pixabay(query, n=3)
        if not results:
            logger.info("Stock: no results for '%s'; lifestyle scene has no clip.", query)
            continue

        best = results[0]
        clips_dir = brief_dir / "clips"
        dest_name = f"stock_{best['source']}_{best['id']}.mp4"
        dest = clips_dir / dest_name

        if not dest.exists():
            try:
                _stock.download_clip(best["download_url"], dest)
                logger.info("Stock: downloaded '%s' from %s.", dest.name, best["source"])
            except RuntimeError as exc:
                logger.warning("Stock: download failed: %s", exc)
                continue

        rel = str(dest.relative_to(brief_dir))
        if scene.get("visual") is None:
            scene["visual"] = {}
        scene["visual"]["clip"]  = rel
        scene["visual"]["label"] = best["source"].capitalize()

        rec = {
            "file":     rel,
            "source":   best["source"],
            "page_url": best["page_url"],
            "license":  best["license"],
            "query":    query,
        }
        license_records.append(rec)
        logger.info("Stock: assigned '%s' to scene %s.", dest.name, scene["id"])

    return license_records


def save_plan(plan_dict, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(plan_dict, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def save_cutdowns(cutdowns, base_path):
    """Save cutdown plan dicts next to base_path. Returns {label: Path}."""
    base_path = Path(base_path)
    saved = {}
    for label, plan_dict in cutdowns.items():
        path = base_path.parent / f"{base_path.stem}_{label}.json"
        save_plan(plan_dict, path)
        saved[label] = path
    return saved


def save_critique(critique_data, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(critique_data, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def main(argv=None):
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass
    ap = argparse.ArgumentParser(description="Generate a video plan from a brief using AI.")
    ap.add_argument("brief", help="path to brief.json")
    ap.add_argument("--out", help="output plan.json path (default: <brief-dir>/generated_plan.json)")
    ap.add_argument("--render", action="store_true", help="also render the video after generating")
    ap.add_argument("--preview", action="store_true", help="half size, 15 fps for --render")
    ap.add_argument("--voice", choices=["kokoro", "silent"], help="voice engine for --render")
    args = ap.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(message)s")

    try:
        plan, plan_dict, meta = run_pipeline(args.brief)
    except (BriefError, PlanError, LLMError) as exc:
        print(f"\nError: {exc}", file=sys.stderr)
        return 1

    brief_path = Path(args.brief)
    out_path = Path(args.out) if args.out else brief_path.parent / "generated_plan.json"
    save_plan(plan_dict, out_path)
    critique_path = out_path.parent / "critique.json"
    save_critique(meta.get("critique", {}), critique_path)
    cutdown_paths = save_cutdowns(meta.get("cutdowns", {}), out_path)
    eval_path = out_path.parent / "eval.json"
    save_critique(meta.get("stock_licenses", []), out_path.parent / "stock_licenses.json")
    render_report = None

    print(f"\nPlan saved → {out_path}  ({len(plan.scenes)} scenes, "
          f"{meta.get('strategy', {}).get('recommended_seconds', '?')}s target)")
    crit = meta.get("critique", {})
    print(f"Critique  → {critique_path}  "
          f"({'PASSED' if crit.get('final_passed') else 'needs review'})")
    for label, path in cutdown_paths.items():
        c = meta["cutdowns"][label]
        print(f"Cutdown ({label}) → {path}  ({len(c['scenes'])} scenes)")

    if args.render:
        from .render import RenderError, default_out, render
        from .voice import VoiceError
        video_out = default_out(out_path)
        try:
            render_report = render(plan, video_out, preview=args.preview, voice_engine=args.voice)
            print(f"Video → {video_out.parent}  ({render_report['total_seconds']}s)")
            render_report["sources"] = {"stock_clips": meta.get("stock_licenses", [])}
            (video_out.parent / "report.json").write_text(
                json.dumps(render_report, indent=2, ensure_ascii=False), encoding="utf-8")
        except (RenderError, VoiceError) as exc:
            print(f"\nRender error: {exc}", file=sys.stderr)
            return 1

    eval_rep = _eval.build_eval_report(meta, render_report)
    _eval.save_eval_report(eval_rep, eval_path)
    avg_after = eval_rep["avg_after"]
    print(f"Eval      → {eval_path}  "
          f"(avg score {avg_after:.1f}, {eval_rep['claims_caught']} claim(s) caught)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
