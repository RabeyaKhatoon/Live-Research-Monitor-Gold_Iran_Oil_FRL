"""
validate.py — Stage 2 (and the reproduction part of Stage 7). The seven safeguards.

Each guard returns a Check. A Check with severity 'fail' that does not pass stops the run
from PUBLISHING (run_agent keeps the previous page live and records the failure). A 'warn'
is surfaced on the dashboard but does not block. The numbering matches README section 7.

Financial pipelines rarely crash — they emit a plausible number from bad input. These
checks exist to turn that silent failure into a visible one.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from . import config, estimate


@dataclass
class Check:
    guard: int
    name: str
    passed: bool
    severity: str   # 'fail' or 'warn'
    detail: str

    def dict(self):
        return asdict(self)


def _now_utc() -> pd.Timestamp:
    return pd.Timestamp(datetime.now(timezone.utc))


# --------------------------------------------------------------------------- guards 1-6
def guard1_freshness(hourly: pd.DataFrame, scored: pd.DataFrame, offline: bool = False) -> list[Check]:
    checks = []
    # 1a — price freshness: the newest priced bar should be recent on trading days.
    # Offline mode is an explicit historical-snapshot test, so staleness is only a warning.
    sev = "warn" if offline else "fail"
    ok_bars = hourly.loc[hourly.get("gold_ret").notna(), "datetime_utc"] \
        if "gold_ret" in hourly.columns else pd.Series(dtype="datetime64[ns, UTC]")
    if len(ok_bars):
        age_days = (_now_utc() - pd.to_datetime(ok_bars, utc=True).max()).total_seconds() / 86400
        checks.append(Check(1, "price-freshness", age_days <= 4.0, sev,
                            f"newest priced bar is {age_days:.1f} days old"
                            + (" (offline snapshot)" if offline else "")))
    else:
        checks.append(Check(1, "price-freshness", False, sev, "no priced bars at all"))
    # 1b — post freshness: CNN mirror may go stale (it has no upstream updater since 2026-10-26).
    if not scored.empty and "created_at_utc" in scored.columns:
        newest = pd.to_datetime(scored["created_at_utc"], utc=True, errors="coerce").max()
        age = (_now_utc() - newest).total_seconds() / 86400
        checks.append(Check(1, "post-freshness", age <= config.FRESHNESS_MAX_POST_AGE_DAYS,
                            "warn", f"newest Iran post is {age:.1f} days old "
                            f"(threshold {config.FRESHNESS_MAX_POST_AGE_DAYS}d - may be calm, or mirror stale)"))
    else:
        checks.append(Check(1, "post-freshness", False, "warn", "no scored posts available"))
    return checks


def guard2_coverage(hourly: pd.DataFrame) -> list[Check]:
    n = len(hourly)
    if n == 0 or "gold_ret" not in hourly.columns:
        return [Check(2, "coverage", False, "fail", "empty hourly panel")]
    share = hourly["gold_ret"].notna().mean()
    passed = (n >= 1000) and (share >= config.MIN_EXPECTED_HOURLY_BARS * 0.5)
    return [Check(2, "coverage", passed, "fail",
                 f"{n} hourly rows, {share:.0%} with gold returns")]


def guard3_timezone_spotcheck(scored: pd.DataFrame) -> list[Check]:
    """Known events must land on the right date AND direction — catches a TZ/join shift."""
    if scored.empty:
        return [Check(3, "timezone-spotcheck", True, "warn", "no posts to spot-check")]
    s = scored.copy()
    s["date_utc"] = pd.to_datetime(s.get("date_utc"), errors="coerce").dt.date.astype(str)
    data_dates = set(s["date_utc"])
    misses = []
    tested = 0
    for date, expected in config.KNOWN_EVENTS:
        if date not in data_dates:
            continue  # event date outside current window — skip, don't fail
        tested += 1
        labels = set(s.loc[s["date_utc"] == date, "label"])
        if expected not in labels:
            misses.append(f"{date}: expected {expected}, found {sorted(labels) or 'none'}")
    if tested == 0:
        return [Check(3, "timezone-spotcheck", True, "warn",
                     "no known events in the current window")]
    return [Check(3, "timezone-spotcheck", not misses, "fail",
                 "all known events align" if not misses else "; ".join(misses))]


def guard4_classifier_drift(scored: pd.DataFrame, lookback_days: int = 60) -> list[Check]:
    if scored.empty or "created_at_utc" not in scored.columns:
        return [Check(4, "classifier-drift", True, "warn", "no posts to check")]
    s = scored.copy()
    s["ts"] = pd.to_datetime(s["created_at_utc"], utc=True, errors="coerce")
    recent = s[s["ts"] >= _now_utc() - pd.Timedelta(days=lookback_days)]
    if len(recent) < 5:
        return [Check(4, "classifier-drift", True, "warn",
                     f"only {len(recent)} posts in last {lookback_days}d — not enough to judge")]
    zero = ((recent.get("n_pos", 0) + recent.get("n_neg", 0)) == 0).mean()
    return [Check(4, "classifier-drift", zero <= config.ZERO_KEYWORD_SHARE_ALERT, "warn",
                 f"{zero:.0%} of recent posts match zero keywords "
                 f"(alert above {config.ZERO_KEYWORD_SHARE_ALERT:.0%})")]


def guard5_lookahead(hourly: pd.DataFrame) -> list[Check]:
    """No row may be timestamped in the future, and timestamps must be sorted."""
    if hourly.empty:
        return [Check(5, "lookahead", False, "fail", "empty panel")]
    ts = pd.to_datetime(hourly["datetime_utc"], utc=True, errors="coerce")
    future = (ts > _now_utc() + pd.Timedelta(hours=1)).sum()
    sorted_ok = ts.is_monotonic_increasing
    passed = (future == 0) and sorted_ok
    return [Check(5, "lookahead", passed, "fail",
                 f"{future} future-dated rows; sorted={sorted_ok}")]


def check_brief_numbers(brief: str, facts: dict) -> Check:
    """Guard 6 — every headline number the brief should contain must match the data file."""
    missing = []
    for key, val in facts.items():
        if f"{val}" not in brief:
            missing.append(f"{key}={val}")
    return Check(6, "narrative-numbers", not missing, "fail",
                "all headline numbers present in brief"
                if not missing else f"brief missing/mismatched: {missing}")


# --------------------------------------------------------------------------- guard 7
def guard7_reproduction() -> list[Check]:
    """Re-run the econometrics on the FROZEN panel; must reproduce the published numbers."""
    try:
        h = pd.read_csv(config.DATA_FROZEN / "hourly_returns_panel.csv",
                        parse_dates=["datetime_utc"])
        d = pd.read_csv(config.DATA_FROZEN / "daily_returns_panel.csv", parse_dates=["date"])
    except FileNotFoundError:
        return [Check(7, "reproduction", False, "fail", "frozen panels missing")]
    es = estimate.event_study(h)
    con = estimate.connectedness(d)
    tol = config.REPRODUCTION_TOL
    targets = {
        "oil POSITIVE CAR[0,+3] = -1.245": (es["B"]["POSITIVE"]["oil"]["m"], -1.245, tol),
        "gold POSITIVE [0] = +0.243": (es["A"]["gold"]["POSITIVE"]["[0]"]["m"], 0.243, tol),
        "TCI war = 28.74": (con["war"]["TCI"], 28.74, 0.1),
        "TCI calm = 17.82": (con["calm"]["TCI"], 17.82, 0.1),
    }
    fails = [f"{k}: got {got:.3f}" for k, (got, want, t) in targets.items()
             if not (abs(got - want) <= t)]
    return [Check(7, "reproduction", not fails, "fail",
                 "frozen results reproduce the paper" if not fails else "; ".join(fails))]


# --------------------------------------------------------------------------- orchestration
def run_data_checks(hourly: pd.DataFrame, daily: pd.DataFrame, scored: pd.DataFrame,
                    offline: bool = False) -> list[dict]:
    checks: list[Check] = []
    checks += guard1_freshness(hourly, scored, offline=offline)
    checks += guard2_coverage(hourly)
    checks += guard3_timezone_spotcheck(scored)
    checks += guard4_classifier_drift(scored)
    checks += guard5_lookahead(hourly)
    checks += guard7_reproduction()
    return [c.dict() for c in checks]


def any_blocking_failure(checks: list[dict]) -> bool:
    return any((not c["passed"]) and c["severity"] == "fail" for c in checks)
