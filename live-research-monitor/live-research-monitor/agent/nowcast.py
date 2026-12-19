"""
nowcast.py — Stage 5. The forward-looking statement for recent posts.

For each recent directional post, the agent records the OIL move the PUBLISHED paper's
estimate implies over the [0,+3] window. This is not a re-fit prediction; it is the
paper's frozen relationship, applied to new events, so the track record (evaluate.py) can
answer: does the paper's oil result still hold out-of-sample?

Oil is the target by design — it is the paper's robust result. Gold's expected move is
shown too, but flagged as 'suggestive' per the paper.
"""
from __future__ import annotations

import pandas as pd

from . import config


def latest_nowcasts(hourly: pd.DataFrame, k: int = 6) -> list[dict]:
    """The k most recent directional (POSITIVE/NEGATIVE) event hours, with expected moves."""
    if "iran_label" not in hourly.columns:
        return []
    ev = hourly[(hourly["market_open"] == 1) & hourly["iran_label"].isin(["POSITIVE", "NEGATIVE"])]
    ev = ev.sort_values("datetime_utc").tail(k)
    out = []
    for _, r in ev.iterrows():
        label = r["iran_label"]
        out.append({
            "post_time_utc": str(r["datetime_utc"]),
            "label": label,
            "direction": "de-escalation" if label == "POSITIVE" else "escalation",
            "expected_oil_car_pct": config.PAPER_OIL_CAR[label],
            "expected_gold_car_pct": config.PAPER_GOLD_CAR[label],
            "horizon_hours": config.NOWCAST_HORIZON_HOURS,
            "statement": (
                f"{'De-escalation' if label == 'POSITIVE' else 'Escalation'} post: the paper's "
                f"estimate implies oil ≈ {config.PAPER_OIL_CAR[label]:+.2f}% over the next "
                f"{config.NOWCAST_HORIZON_HOURS}h (gold ≈ {config.PAPER_GOLD_CAR[label]:+.2f}%, "
                f"suggestive)."
            ),
        })
    return out
