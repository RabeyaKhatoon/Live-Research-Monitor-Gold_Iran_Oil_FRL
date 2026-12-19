"""
estimate.py — Stage 4. The deterministic econometrics.

Adapted from the paper's reproduce_from_returns.py: the same mean-adjusted event study,
cluster-robust inference, and rolling Diebold-Yilmaz connectedness, repackaged as
functions that RETURN structured results (dicts) rather than printing them. These are the
numbers the dashboard shows and the reproduction test (safeguard #7) pins to the paper.

Inputs are returns panels (not raw prices):
  hourly : columns datetime_utc, market_open, <asset>_ret, iran_label, iran_score
  daily  : columns date, gold_ret, oil_ret, dxy_ret
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config


# --------------------------------------------------------------------------- helpers
def _abnormal_returns(hourly: pd.DataFrame, assets: list[str]) -> tuple[dict, dict]:
    """Abnormal return = log return minus its full-sample mean (mean-adjusted model)."""
    ar, absmean = {}, {}
    for a in assets:
        r = hourly[f"{a}_ret"]
        ar[a] = r - r.mean()
        absmean[a] = ar[a].abs().mean()
    return ar, absmean


def _window_car(s: pd.Series, t0: int, lo: int, hi: int) -> float:
    return s.iloc[max(t0 + lo, 0): t0 + hi + 1].sum(min_count=1)


def _window_absmean(s: pd.Series, t0: int, lo: int, hi: int) -> float:
    return s.iloc[max(t0 + lo, 0): t0 + hi + 1].abs().mean()


def _cluster_mean(y, cl):
    """Mean with cluster-robust SE and t-stat (clustered by event date)."""
    y = np.asarray(y, float)
    ok = ~np.isnan(y)
    y, cl = y[ok], np.asarray(cl)[ok]
    n = y.size
    if n == 0:
        return np.nan, np.nan, np.nan, 0
    m = y.mean()
    u = y - m
    g = np.unique(cl)
    G = len(g)
    meat = sum((u[cl == c].sum()) ** 2 for c in g)
    if G > 1 and n > 1:
        se = np.sqrt(G / (G - 1) * meat / n ** 2)
    elif n > 1:
        se = y.std(ddof=1) / np.sqrt(n)
    else:
        se = np.nan
    t = m / se if se and se > 0 else np.nan
    return m, se, t, n


def stars(t: float) -> str:
    a = abs(t) if t == t else 0.0
    return "***" if a >= 2.576 else "**" if a >= 1.96 else "*" if a >= 1.645 else ""


# --------------------------------------------------------------------------- event study
def event_study(hourly: pd.DataFrame, assets: list[str] | None = None) -> dict:
    """Panels A-D of Table 1, as a nested dict of {group/asset/window: {m, t, stars, n}}."""
    assets = assets or (config.ASSETS + (["usd"] if "usd_ret" in hourly.columns else []))
    ar, absmean = _abnormal_returns(hourly, assets)
    dates = pd.to_datetime(hourly["datetime_utc"], utc=True).dt.date.to_numpy()

    is_ev = hourly["iran_label"].notna() & (hourly["market_open"] == 1)
    rows = {"ALL": hourly.index[is_ev].tolist()}
    for g in ("NEGATIVE", "NEUTRAL", "POSITIVE"):
        rows[g] = hourly.index[is_ev & (hourly["iran_label"] == g)].tolist()

    def cell(values, idx):
        cl = np.array([dates[t] for t in idx])
        m, se, t, n = _cluster_mean(np.array(values) * 100, cl)
        return {"m": m, "se": se, "t": t, "stars": stars(t), "n": n}

    # Panel A — gold CAR by sentiment x window (and any asset, keyed by asset)
    panelA = {}
    for a in assets:
        panelA[a] = {}
        for g in ("ALL", "NEGATIVE", "NEUTRAL", "POSITIVE"):
            panelA[a][g] = {wn: cell([_window_car(ar[a], t0, lo, hi) for t0 in rows[g]], rows[g])
                            for wn, lo, hi in config.EVENT_WINDOWS}

    # Panel B — cross-asset headline-window CAR, escalation vs de-escalation
    _, lo, hi = config.HEADLINE_WINDOW
    panelB = {}
    for g in ("NEGATIVE", "POSITIVE"):
        panelB[g] = {a: cell([_window_car(ar[a], t0, lo, hi) for t0 in rows[g]], rows[g])
                     for a in assets}

    # Panel C — abnormal volatility ratio over headline window
    panelC = {}
    for g in ("ALL", "NEGATIVE", "NEUTRAL", "POSITIVE"):
        panelC[g] = {}
        cl = np.array([dates[t] for t in rows[g]])
        for a in assets:
            av = np.array([_window_absmean(ar[a], t0, lo, hi) for t0 in rows[g]]) / absmean[a]
            m, se, t, n = _cluster_mean(av, cl)
            tt = (m - 1) / se if se else np.nan
            panelC[g][a] = {"m": m, "t": tt, "stars": stars(tt), "n": n}

    # Panel D — robustness of headline CAR to declustering and dropping the war month
    mon = pd.to_datetime(hourly["datetime_utc"]).dt.strftime("%Y-%m").to_numpy()

    def declustered(ev):
        seen, out = set(), []
        for t in ev:
            if dates[t] not in seen:
                seen.add(dates[t]); out.append(t)
        return out

    panelD = {}
    for g, a in (("POSITIVE", "gold"), ("POSITIVE", "oil"), ("NEGATIVE", "gold")):
        if a not in assets:
            continue
        variants = {
            "all": rows[g],
            "declustered": declustered(rows[g]),
            "excl_jun25": [t for t in rows[g] if mon[t] != "2025-06"],
        }
        panelD[f"{g}_{a}"] = {k: cell([_window_car(ar[a], t0, lo, hi) for t0 in ev], ev)
                              for k, ev in variants.items()}

    return {"counts": {g: len(rows[g]) for g in rows},
            "A": panelA, "B": panelB, "C": panelC, "D": panelD}


# --------------------------------------------------------------------------- CAR paths
def car_paths(hourly: pd.DataFrame, assets: list[str] | None = None,
              taus: tuple[int, ...] = (-3, -2, -1, 0, 1, 2, 3)) -> dict:
    """Average cumulative abnormal return path by sentiment, for the event-study figure.

    For each event, abnormal returns at offsets `taus` around the post hour are cumulated,
    then averaged across events within each sentiment group. Mirrors the paper's
    fig_car_paths_gold.png (cumulated from the window start). Returns percentages.
    """
    assets = assets or ["gold", "oil"]
    ar, _ = _abnormal_returns(hourly, assets)
    is_ev = hourly["iran_label"].notna() & (hourly["market_open"] == 1)
    groups = {g: hourly.index[is_ev & (hourly["iran_label"] == g)].tolist()
              for g in ("NEGATIVE", "NEUTRAL", "POSITIVE")}
    n = len(hourly)
    out = {}
    for a in assets:
        s = ar[a].to_numpy()
        out[a] = {}
        for g, idx in groups.items():
            paths = []
            for t0 in idx:
                vals = [s[t0 + tau] if 0 <= t0 + tau < n else np.nan for tau in taus]
                paths.append(np.nancumsum(vals))
            if paths:
                mean_path = np.nanmean(np.vstack(paths), axis=0) * 100
                out[a][g] = {int(t): float(v) for t, v in zip(taus, mean_path)}
            else:
                out[a][g] = {int(t): float("nan") for t in taus}
    out["_taus"] = list(taus)
    return out


# --------------------------------------------------------------------------- connectedness
def _gfevd(coefs, sigma, H=config.CONN_HORIZON):
    p, N, _ = coefs.shape
    A = [np.eye(N)]
    for h in range(1, H):
        A.append(sum((coefs[i - 1] @ A[h - i] for i in range(1, p + 1) if h - i >= 0),
                     np.zeros((N, N))))
    th = np.zeros((N, N))
    for i in range(N):
        ei = np.zeros(N); ei[i] = 1
        den = sum(ei @ A[h] @ sigma @ A[h].T @ ei for h in range(H))
        for j in range(N):
            ej = np.zeros(N); ej[j] = 1
            th[i, j] = sum((ei @ A[h] @ sigma @ ej) ** 2 for h in range(H)) / sigma[j, j] / den
    return th / th.sum(axis=1, keepdims=True)


def _fit_var(Yw, p=config.CONN_VAR_LAG):
    T, N = Yw.shape
    X = np.hstack([np.ones((T - p, 1))] + [Yw[p - i:T - i] for i in range(1, p + 1)])
    B, *_ = np.linalg.lstsq(X, Yw[p:], rcond=None)
    resid = Yw[p:] - X @ B
    sigma = resid.T @ resid / max(T - p - (1 + N * p), 1)
    return np.stack([B[1 + (i - 1) * N: 1 + i * N].T for i in range(1, p + 1)]), sigma


def connectedness(daily: pd.DataFrame, names: list[str] | None = None) -> dict:
    """Rolling Diebold-Yilmaz. Returns the full series plus latest values and war/calm means."""
    names = names or config.ASSETS
    Rd = daily.copy()
    Rd["date"] = pd.to_datetime(Rd["date"])
    Rd = Rd.set_index("date")
    Y = Rd[[f"{n}_ret" for n in names]].to_numpy()
    didx = Rd.index
    W = config.CONN_WINDOW_DAYS
    recs = []
    for end in range(W, len(Y) + 1):
        coefs, sigma = _fit_var(Y[end - W:end])
        th = _gfevd(coefs, sigma)
        off = th - np.diag(np.diag(th))
        net = 100 * (off.sum(0) - off.sum(1)) / len(names)
        recs.append({"date": didx[end - 1], "win_start": didx[end - W],
                     "TCI": 100 * off.sum() / len(names),
                     "C_gold_oil": 100 * (th[0, 1] + th[1, 0]) / len(names),
                     "NET_gold": net[0], "NET_dxy": net[2] if len(names) > 2 else np.nan})
    if not recs:
        return {"series": pd.DataFrame(), "latest": {}, "war": {}, "calm": {}}
    con = pd.DataFrame(recs).set_index("date")
    wm = pd.Series(False, index=con.index)
    for s, e in config.WAR_WINDOWS:
        wm |= (con["win_start"] <= pd.Timestamp(e)) & (con.index >= pd.Timestamp(s))
    cols = ["TCI", "C_gold_oil", "NET_gold", "NET_dxy"]
    latest = con.iloc[-1]
    return {
        "series": con.reset_index(),
        "latest": {c: float(latest[c]) for c in cols},
        "latest_date": str(con.index[-1].date()),
        "war": {c: float(con.loc[wm, c].mean()) for c in cols},
        "calm": {c: float(con.loc[~wm, c].mean()) for c in cols},
        "gold_is_receiver": bool(latest["NET_gold"] < 0),
    }


# --------------------------------------------------------------------------- regime flag
def regime_flag(hourly: pd.DataFrame, connectedness_result: dict) -> dict:
    """A plain-language 'are we in a conflict regime now?' summary for the dashboard."""
    latest = connectedness_result.get("latest", {})
    calm = connectedness_result.get("calm", {})
    tci = latest.get("TCI", float("nan"))
    calm_tci = calm.get("TCI", float("nan"))
    elevated = tci == tci and calm_tci == calm_tci and tci > calm_tci * 1.3
    gold_receiver = connectedness_result.get("gold_is_receiver", False)
    if elevated and gold_receiver:
        state = "CONFLICT-LIKE"
        text = ("Total connectedness is elevated and gold is a net receiver of shocks, "
                "the configuration associated with the conflict periods in the paper.")
    elif elevated or gold_receiver:
        state = "MIXED"
        text = "The system displays some features of the conflict regime and not others."
    else:
        state = "CALM-LIKE"
        text = ("Total connectedness is close to its calm-period mean, and gold remains "
                "a net transmitter of shocks.")
    return {"state": state, "text": text, "tci": tci, "calm_tci": calm_tci,
            "gold_is_receiver": gold_receiver}
