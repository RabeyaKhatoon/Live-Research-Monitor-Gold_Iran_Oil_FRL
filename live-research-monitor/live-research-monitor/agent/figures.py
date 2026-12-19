"""
figures.py — live versions of the paper's two figures, regenerated each run.

  make_connectedness_fig : the paper's Figure (rolling Diebold-Yilmaz TCI + gold-oil
                           linkage over time, with the conflict windows shaded).
  make_car_path_fig      : the paper's fig_car_paths (average cumulative abnormal return
                           around posts, by sentiment) for gold AND oil.

Matplotlib with the non-interactive Agg backend so it runs headless on GitHub Actions.
Saved as PNG into site/ and embedded by render.py.
"""
from __future__ import annotations

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from . import config  # noqa: E402

_C = {"POSITIVE": "#0a7d2c", "NEGATIVE": "#b00020", "NEUTRAL": "#888888"}


def make_connectedness_fig(con: dict, path) -> str | None:
    series = con.get("series")
    if series is None or series.empty:
        return None
    s = series.copy()
    s["date"] = pd.to_datetime(s["date"])
    fig, ax = plt.subplots(figsize=(7.2, 3.2), dpi=130)
    ax.plot(s["date"], s["TCI"], color="#1a1a1a", lw=1.6, label="Total connectedness (TCI)")
    ax.plot(s["date"], s["C_gold_oil"], color="#c47f00", lw=1.4, label="Gold–oil connectedness")
    for i, (a, b) in enumerate(config.WAR_WINDOWS):
        ax.axvspan(pd.Timestamp(a), pd.Timestamp(b), color="#d0d7e5", alpha=0.6,
                   label="Conflict window" if i == 0 else None)
    ax.set_ylabel("% of forecast-error variance")
    ax.set_title("Rolling gold–oil–dollar connectedness (live)", fontsize=11)
    ax.legend(fontsize=8, frameon=False, loc="upper left")
    ax.grid(True, color="#eee")
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return str(path)


def make_car_path_fig(paths: dict, path) -> str | None:
    taus = paths.get("_taus")
    if not taus:
        return None
    assets = [a for a in ("gold", "oil") if a in paths]
    fig, axes = plt.subplots(1, len(assets), figsize=(7.2, 3.2), dpi=130, sharey=False)
    if len(assets) == 1:
        axes = [axes]
    for ax, a in zip(axes, assets):
        for g in ("NEGATIVE", "NEUTRAL", "POSITIVE"):
            d = paths[a].get(g, {})
            ys = [d.get(t, float("nan")) for t in taus]
            lbl = {"NEGATIVE": "escalation", "POSITIVE": "de-escalation", "NEUTRAL": "neutral"}[g]
            ax.plot(taus, ys, marker="o", ms=3, color=_C[g], lw=1.5, label=lbl)
        ax.axvline(0, color="#999", ls=":", lw=1)
        ax.axhline(0, color="#ddd", lw=1)
        ax.set_title(f"{a.capitalize()} CAR around posts", fontsize=11)
        ax.set_xlabel("hours from post (τ)")
        ax.grid(True, color="#f0f0f0")
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
    axes[0].set_ylabel("cumulative abnormal return (%)")
    axes[-1].legend(fontsize=8, frameon=False, loc="best")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return str(path)
