"""
run_agent.py — the orchestrator. Runs stages 1-8 in order.

  python -m agent.run_agent              # live: fetch fresh data and publish
  python -m agent.run_agent --offline    # reuse frozen panels (no network) — for testing
  python -m agent.run_agent --start 2025-01-01 --end 2026-07-09 --cache ts_archive.json

Exit code 0 on a clean (or warn-only) run, 1 if a blocking safeguard failed. On a blocking
failure the agent does NOT overwrite index.html — the previous page stays live — but it
always writes site/status.json so the failure is visible and the heartbeat can see it.
"""
from __future__ import annotations

import argparse
import json
import sys
import traceback
import warnings
from datetime import datetime, timezone

warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", category=FutureWarning)

from . import config, estimate, evaluate, figures, ingest, nowcast, render, validate


def _write_status_only(status: dict) -> None:
    config.SITE.mkdir(parents=True, exist_ok=True)
    config.STATUS_JSON.write_text(json.dumps(status, indent=2, default=str), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run the Live Research Monitor agent.")
    ap.add_argument("--offline", action="store_true", help="reuse frozen panels, no network")
    ap.add_argument("--start", default="2025-01-01")
    ap.add_argument("--end", default=None)
    ap.add_argument("--cache", default=None, help="path to cache/reuse the raw archive JSON")
    args = ap.parse_args(argv)

    started = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    status = {"updated": started, "offline": args.offline, "checks": [], "ok": False, "error": None}

    try:
        # ---- Stage 1: INGEST --------------------------------------------------------
        print("[1/8] ingest")
        summary = ingest.run_ingest(start=args.start, end=args.end,
                                    offline=args.offline, cache_path=args.cache)
        status["ingest"] = summary

        import pandas as pd
        hourly = pd.read_csv(config.DATA_LIVE / "hourly_returns_panel.csv", parse_dates=["datetime_utc"])
        daily = pd.read_csv(config.DATA_LIVE / "daily_returns_panel.csv", parse_dates=["date"])
        scored = pd.read_csv(config.DATA_LIVE / "iran_posts_scored.csv")

        # ---- Stage 2 + guard 7: VALIDATE -------------------------------------------
        print("[2/8] validate (7 safeguards)")
        status["checks"] = validate.run_data_checks(hourly, daily, scored, offline=args.offline)
        for c in status["checks"]:
            flag = "ok " if c["passed"] else ("FAIL" if c["severity"] == "fail" else "warn")
            print(f"       [{flag}] guard{c['guard']} {c['name']}: {c['detail']}")

        if validate.any_blocking_failure(status["checks"]):
            status["error"] = "blocking safeguard failed — page not updated"
            _write_status_only(status)
            print("BLOCKED:", status["error"])
            return 1

        # ---- Stages 3-4 already done inside ingest (classify + merge) --------------
        # ---- Stage 4: ESTIMATE ------------------------------------------------------
        print("[4/8] estimate (event study + connectedness + CAR paths)")
        es = estimate.event_study(hourly)
        con = estimate.connectedness(daily)
        reg = estimate.regime_flag(hourly, con)
        paths = estimate.car_paths(hourly)

        # Live versions of the paper's two figures.
        fig_conn = figures.make_connectedness_fig(con, config.SITE / "fig_connectedness.png")
        fig_car = figures.make_car_path_fig(paths, config.SITE / "fig_car_paths.png")

        # ---- Stage 5: NOWCAST -------------------------------------------------------
        print("[5/8] nowcast")
        ncs = nowcast.latest_nowcasts(hourly)
        recent = evaluate.recent_events(hourly, scored, k=8)

        # ---- Stage 6: EVALUATE ------------------------------------------------------
        print("[6/8] evaluate (track record)")
        tr = evaluate.build_track_record(hourly)
        label_mix = scored["label"].value_counts().to_dict() if not scored.empty else {}

        # ---- Stage 7: RENDER --------------------------------------------------------
        print("[7/8] render dashboard")
        status["ok"] = True
        results = {"status": status, "event_study": es, "connectedness": con,
                   "regime": reg, "nowcasts": ncs, "recent_events": recent,
                   "track_record": tr, "label_mix": label_mix,
                   "fig_connectedness": fig_conn, "fig_car": fig_car,
                   "newest_post": summary.get("newest_post_utc", "n/a")}
        render.build_dashboard(results)

        # ---- Stage 8: PUBLISH (handled by CI committing site/) ----------------------
        print("[8/8] done — site/index.html + site/status.json written")
        print(f"       regime={reg['state']} TCI={con['latest'].get('TCI'):.1f} "
              f"track_record_n={tr['n']} hit_rate={tr['hit_rate']}")
        return 0

    except Exception as exc:  # noqa: BLE001 — a crash must still leave a visible status
        status["error"] = f"{type(exc).__name__}: {exc}"
        status["traceback"] = traceback.format_exc()
        _write_status_only(status)
        print("ERROR:", status["error"], file=sys.stderr)
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
