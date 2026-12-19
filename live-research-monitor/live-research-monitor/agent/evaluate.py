"""
evaluate.py — Stage 6. The track-record log (your credibility, the Tier-2 hook).

For every directional post with enough following open bars, compute the REALISED oil
abnormal CAR over [0,+3] and compare it to the paper-implied expectation. Walk-forward by
construction: realised uses only bars at/after the event that already exist. The resulting
logs/track_record.csv is the honest public evidence that the paper's oil result does (or
does not) keep holding, and is exactly the data a future Tier-2 model would train on.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config


def _oil_abnormal(hourly: pd.DataFrame) -> pd.Series:
    r = hourly["oil_ret"]
    return r - r.mean()


def recent_events(hourly: pd.DataFrame, scored: pd.DataFrame, k: int = 8) -> list[dict]:
    """Most recent directional events with post text AND the realised oil move — so each
    row of the dashboard table is distinct and informative (not a repeated constant)."""
    if "oil_ret" not in hourly.columns or "iran_label" not in hourly.columns:
        return []
    h = hourly.reset_index(drop=True)
    ar = _oil_abnormal(h)
    _, lo, hi = config.HEADLINE_WINDOW
    # Map an hour -> first post text in that hour.
    text_by_hour = {}
    if not scored.empty and "hour_bucket_utc" in scored.columns:
        for _, r in scored.iterrows():
            hb = str(pd.to_datetime(r["hour_bucket_utc"], utc=True))
            text_by_hour.setdefault(hb, str(r.get("text", ""))[:120])
    ev = h.index[(h["market_open"] == 1) & h["iran_label"].isin(["POSITIVE", "NEGATIVE"])].tolist()
    out = []
    for t0 in ev[-k:][::-1]:
        realised = ar.iloc[max(t0 + lo, 0): t0 + hi + 1].sum(min_count=1) * 100 \
            if t0 + hi < len(h) else float("nan")
        label = h.at[t0, "iran_label"]
        key = str(pd.to_datetime(h.at[t0, "datetime_utc"], utc=True))
        out.append({
            "post_time_utc": str(h.at[t0, "datetime_utc"]),
            "label": label,
            "direction": "de-escalation" if label == "POSITIVE" else "escalation",
            "text": text_by_hour.get(key, ""),
            "expected_oil_car_pct": config.PAPER_OIL_CAR[label],
            "realised_oil_car_pct": None if pd.isna(realised) else round(realised, 2),
        })
    return out


def build_track_record(hourly: pd.DataFrame) -> dict:
    """Rebuild logs/track_record.csv from the panel and return summary statistics."""
    if "oil_ret" not in hourly.columns or "iran_label" not in hourly.columns:
        return {"n": 0, "rows": pd.DataFrame(), "hit_rate": None, "mae": None}
    h = hourly.reset_index(drop=True)
    ar = _oil_abnormal(h)
    _, lo, hi = config.HEADLINE_WINDOW
    open_idx = h.index[h["market_open"] == 1].tolist()
    ev = h.index[(h["market_open"] == 1) & h["iran_label"].isin(["POSITIVE", "NEGATIVE"])].tolist()

    rows = []
    for t0 in ev:
        # need hi following open bars to have realised the window
        if t0 + hi >= len(h):
            continue
        realised = ar.iloc[max(t0 + lo, 0): t0 + hi + 1].sum(min_count=1) * 100
        if pd.isna(realised):
            continue
        label = h.at[t0, "iran_label"]
        expected = config.PAPER_OIL_CAR[label]
        rows.append({
            "post_time_utc": str(h.at[t0, "datetime_utc"]),
            "label": label,
            "expected_oil_car_pct": expected,
            "realised_oil_car_pct": round(realised, 3),
            "error_pct": round(realised - expected, 3),
            "direction_hit": int(np.sign(realised) == np.sign(expected) and expected != 0),
        })
    tr = pd.DataFrame(rows)
    tr.to_csv(config.TRACK_RECORD, index=False)

    if tr.empty:
        return {"n": 0, "rows": tr, "hit_rate": None, "mae": None, "corr": None}
    directional = tr[tr["expected_oil_car_pct"] != 0]
    hit_rate = float(directional["direction_hit"].mean()) if len(directional) else None
    mae = float(tr["error_pct"].abs().mean())
    corr = None
    if len(tr) >= 3 and tr["realised_oil_car_pct"].std() > 0:
        corr = float(np.corrcoef(tr["expected_oil_car_pct"], tr["realised_oil_car_pct"])[0, 1])
    return {"n": int(len(tr)), "rows": tr, "hit_rate": hit_rate, "mae": mae, "corr": corr}
