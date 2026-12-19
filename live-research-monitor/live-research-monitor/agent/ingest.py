"""
ingest.py — Stage 1. Fetch fresh data and build the returns panels.

Prices come from Yahoo Finance (yfinance); posts from the CNN-mirrored Truth Social
archive. This mirrors the paper's data_pipeline.py but stops at the DERIVED returns
panels that estimate.py consumes, and writes them to data/live/.

Everything here can fail on the network; ingest never silently invents data — it raises,
and run_agent turns that into a visible failed run. Offline mode (reuse frozen panels) is
provided so the dashboard can be built/tested without hitting the network.
"""
from __future__ import annotations

import html
import json
import re
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

from . import classify, config


# --------------------------------------------------------------------------- prices
def _fetch_hourly(symbol: str, start: datetime, end: datetime) -> pd.DataFrame:
    import yfinance as yf
    frames, cursor = [], start
    while cursor < end:
        win_end = min(cursor + timedelta(days=config.PRICE_CHUNK_DAYS), end)
        df = yf.download(symbol, start=cursor.strftime("%Y-%m-%d"),
                         end=win_end.strftime("%Y-%m-%d"), interval=config.PRICE_INTERVAL,
                         auto_adjust=False, progress=False)
        if df is not None and not df.empty:
            frames.append(df)
        cursor = win_end
    if not frames:
        return pd.DataFrame()
    out = pd.concat(frames)
    if isinstance(out.columns, pd.MultiIndex):
        out.columns = out.columns.get_level_values(0)
    out = out[~out.index.duplicated(keep="first")].sort_index()
    idx = pd.to_datetime(out.index)
    idx = idx.tz_localize("UTC") if idx.tz is None else idx.tz_convert("UTC")
    out.index = idx
    out.index.name = "datetime_utc"
    return out


def fetch_prices(start: datetime, end: datetime) -> dict[str, pd.DataFrame]:
    frames = {}
    for name, symbol in config.PRICE_TICKERS.items():
        df = _fetch_hourly(symbol, start, end)
        if df.empty:
            print(f"  [warn] no data for {name} ({symbol})")
            continue
        close = df[["Close"]].rename(columns={"Close": f"{name}_close"})
        frames[name] = close
    return frames


def fetch_vix(start: datetime, end: datetime) -> pd.Series:
    import yfinance as yf
    df = yf.download(config.VIX_TICKER, start=start.strftime("%Y-%m-%d"),
                     end=end.strftime("%Y-%m-%d"), interval="1d",
                     auto_adjust=False, progress=False)
    if df is None or df.empty:
        return pd.Series(dtype=float, name="vix_close")
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    s = df["Close"].copy()
    s.index = pd.to_datetime(s.index).tz_localize("UTC") if pd.to_datetime(s.index).tz is None \
        else pd.to_datetime(s.index).tz_convert("UTC")
    s.name = "vix_close"
    return s


# --------------------------------------------------------------------------- posts
_TAG_RE = re.compile(r"<[^>]+>")


def _strip_html(raw: str) -> str:
    if not raw:
        return ""
    return re.sub(r"\s+", " ", html.unescape(_TAG_RE.sub(" ", raw))).strip()


def load_archive(cache_path: str | None = None) -> list[dict]:
    import requests
    if cache_path:
        from pathlib import Path
        p = Path(cache_path)
        if p.exists():
            print(f"  loading cached archive: {cache_path}")
            return json.loads(p.read_text(encoding="utf-8"))
    last_err = None
    for url in (config.ARCHIVE_URL, config.ARCHIVE_MIRROR):
        try:
            print(f"  downloading archive: {url}")
            resp = requests.get(url, timeout=120)
            resp.raise_for_status()
            data = resp.json()
            if cache_path:
                from pathlib import Path
                Path(cache_path).write_text(json.dumps(data), encoding="utf-8")
            return data
        except Exception as exc:  # noqa: BLE001 — try the mirror before giving up
            last_err = exc
            print(f"  [warn] {url} failed: {exc}")
    raise RuntimeError(f"Could not fetch the Truth Social archive from any mirror: {last_err}")


def collect_iran_posts(start: datetime, end: datetime, cache_path: str | None = None) -> pd.DataFrame:
    posts = load_archive(cache_path)
    # Post timestamps are UTC-aware; make the window bounds UTC-aware too.
    if start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    if end.tzinfo is None:
        end = end.replace(tzinfo=timezone.utc)
    end_incl = end.replace(hour=23, minute=59, second=59)
    rows = []
    for p in posts:
        created = p.get("created_at")
        if not created:
            continue
        ts = datetime.fromisoformat(created.replace("Z", "+00:00")).astimezone(timezone.utc)
        if not (start <= ts <= end_incl):
            continue
        text = _strip_html(p.get("content", ""))
        low = text.lower()
        matched = [k for k in config.IRAN_KEYWORDS if k in low]
        if not matched:
            continue
        rows.append({
            "post_id": p.get("id"),
            "created_at_utc": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "hour_bucket_utc": ts.strftime("%Y-%m-%d %H:00:00"),
            "date_utc": ts.strftime("%Y-%m-%d"),
            "matched_keywords": ", ".join(matched),
            "text": text,
            "url": p.get("url", ""),
        })
    if not rows:
        return pd.DataFrame(columns=["post_id", "created_at_utc", "hour_bucket_utc",
                                     "date_utc", "matched_keywords", "text", "url"])
    return pd.DataFrame(rows).sort_values("created_at_utc").reset_index(drop=True)


def score_posts(posts: pd.DataFrame) -> pd.DataFrame:
    scored = []
    for _, r in posts.iterrows():
        net, pos, neg = classify.score_text(r.get("text", "") or "")
        scored.append({
            "post_id": r["post_id"], "date_utc": r["date_utc"],
            "created_at_utc": r["created_at_utc"], "hour_bucket_utc": r["hour_bucket_utc"],
            "score": net, "label": classify.classify(net),
            "n_pos": len(pos), "n_neg": len(neg),
            "text": (r.get("text", "") or "")[:280], "url": r.get("url", ""),
        })
    return pd.DataFrame(scored) if scored else pd.DataFrame(
        columns=["post_id", "date_utc", "created_at_utc", "hour_bucket_utc",
                 "score", "label", "n_pos", "n_neg", "text", "url"])


# --------------------------------------------------------------------------- panel build
def build_returns_panels(prices: dict[str, pd.DataFrame], vix: pd.Series,
                         scored: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """From close prices + scored posts, derive the hourly and daily RETURNS panels."""
    if "gold" not in prices or "oil" not in prices:
        raise RuntimeError("Missing gold/oil price data — cannot build the panel.")

    bars = prices["gold"].join(prices["oil"], how="outer")
    for name in ("dxy", "spx", "usd"):
        if name in prices:
            bars = bars.join(prices[name], how="outer")
    bars = bars.sort_index()
    bars["market_open"] = 1  # any hour with at least one price

    # Hourly log returns, kept on open bars only (paper's definition).
    hourly = pd.DataFrame(index=bars.index)
    hourly["market_open"] = bars["market_open"]
    for name in ("gold", "oil", "dxy", "spx", "usd"):
        col = f"{name}_close"
        if col in bars.columns:
            r = np.log(bars[col]).diff()
            hourly[f"{name}_ret"] = r.where(bars["market_open"] == 1)

    hourly = hourly.reset_index().rename(columns={"index": "datetime_utc"})
    if "datetime_utc" not in hourly.columns:
        hourly = hourly.rename(columns={hourly.columns[0]: "datetime_utc"})
    hourly["datetime_utc"] = pd.to_datetime(hourly["datetime_utc"], utc=True)

    # Aggregate scored sentiment to the UTC hour and left-join.
    if not scored.empty:
        s = scored.copy()
        s["datetime_utc"] = pd.to_datetime(s["hour_bucket_utc"], utc=True)
        agg = s.groupby("datetime_utc").agg(
            iran_score=("score", "sum"),
            post_count=("score", "size"),
            iran_n_positive=("label", lambda x: int((x == "POSITIVE").sum())),
            iran_n_negative=("label", lambda x: int((x == "NEGATIVE").sum())),
            iran_n_neutral=("label", lambda x: int((x == "NEUTRAL").sum())),
        ).reset_index()
        agg["iran_score"] = agg["iran_score"].round(2)
        agg["iran_label"] = agg["iran_score"].apply(classify.classify)
        hourly = hourly.merge(agg, on="datetime_utc", how="left")
    for c in ("iran_score", "iran_label", "post_count",
              "iran_n_positive", "iran_n_negative", "iran_n_neutral"):
        if c not in hourly.columns:
            hourly[c] = np.nan
    hourly["post_count"] = hourly["post_count"].fillna(0).astype(int)
    hourly["has_post"] = (hourly["post_count"] > 0).astype(int)

    # Attach daily VIX by calendar date (for the stress indicator).
    if not vix.empty:
        vdf = vix.reset_index()
        vdf.columns = ["datetime_utc", "vix_close"]
        vdf["date"] = pd.to_datetime(vdf["datetime_utc"], utc=True).dt.date
        hourly["date"] = hourly["datetime_utc"].dt.date
        hourly = hourly.merge(vdf[["date", "vix_close"]], on="date", how="left").drop(columns="date")

    # Daily returns panel (last close per calendar day -> log diff) for connectedness.
    daily_close = bars.copy()
    daily_close["date"] = daily_close.index.date
    dgrp = daily_close.groupby("date").last()
    daily = pd.DataFrame(index=dgrp.index)
    for name in ("gold", "oil", "dxy", "spx"):
        col = f"{name}_close"
        if col in dgrp.columns:
            daily[f"{name}_ret"] = np.log(dgrp[col]).diff()
    daily = daily.reset_index().rename(columns={"index": "date"})
    daily = daily.dropna(subset=[c for c in ["gold_ret", "oil_ret", "dxy_ret"] if c in daily.columns])
    return hourly, daily


# --------------------------------------------------------------------------- top-level
def run_ingest(start: str = "2025-01-01", end: str | None = None,
               offline: bool = False, cache_path: str | None = None) -> dict:
    """Fetch (or load frozen), build panels, write to data/live, return a small summary."""
    if offline:
        print("  [offline] reusing frozen returns panels")
        hourly = pd.read_csv(config.DATA_FROZEN / "hourly_returns_panel.csv",
                             parse_dates=["datetime_utc"])
        daily = pd.read_csv(config.DATA_FROZEN / "daily_returns_panel.csv", parse_dates=["date"])
        scored = pd.read_csv(config.DATA_FROZEN / "iran_posts_scored.csv")
    else:
        start_dt = datetime.strptime(start, "%Y-%m-%d")
        end_dt = datetime.now(timezone.utc).replace(tzinfo=None) if end is None \
            else datetime.strptime(end, "%Y-%m-%d")
        print("  fetching prices ...")
        prices = fetch_prices(start_dt, end_dt)
        print("  fetching VIX ...")
        vix = fetch_vix(start_dt, end_dt)
        print("  fetching posts ...")
        posts = collect_iran_posts(start_dt, end_dt, cache_path)
        scored = score_posts(posts)
        print(f"  scored {len(scored)} posts")
        hourly, daily = build_returns_panels(prices, vix, scored)

    hourly.to_csv(config.DATA_LIVE / "hourly_returns_panel.csv", index=False)
    daily.to_csv(config.DATA_LIVE / "daily_returns_panel.csv", index=False)
    scored.to_csv(config.DATA_LIVE / "iran_posts_scored.csv", index=False)

    newest_post = None
    if not scored.empty and "created_at_utc" in scored.columns:
        newest_post = str(pd.to_datetime(scored["created_at_utc"], utc=True,
                                         errors="coerce").max())
    return {
        "offline": offline,
        "hourly_rows": int(len(hourly)),
        "daily_rows": int(len(daily)),
        "n_posts": int(len(scored)),
        "newest_post_utc": newest_post,
        "label_counts": scored["label"].value_counts().to_dict() if not scored.empty else {},
    }
