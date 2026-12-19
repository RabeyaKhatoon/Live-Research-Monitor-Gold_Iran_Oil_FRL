"""
config.py — all the knobs in one place.

Everything the agent needs to know: where files live, what to fetch, the event-study
windows, the conflict windows, the nowcast coefficients taken from the published paper,
and the thresholds the safeguards use. Editing behaviour should mostly mean editing here.
"""
from __future__ import annotations

from pathlib import Path

# --------------------------------------------------------------------------- paths
# The repository root is the folder that contains the `agent/` package.
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DATA_FROZEN = DATA / "frozen"        # pinned historical window — never overwritten at runtime
DATA_LIVE = DATA / "live"            # the rolling fresh window — rewritten each run
LOGS = ROOT / "logs"
SITE = ROOT / "site"                 # generated dashboard served by GitHub Pages
TRACK_RECORD = LOGS / "track_record.csv"
STATUS_JSON = SITE / "status.json"   # machine-readable run status (also powers the status strip)

for _d in (DATA, DATA_FROZEN, DATA_LIVE, LOGS, SITE):
    _d.mkdir(parents=True, exist_ok=True)

# --------------------------------------------------------------------------- data sources
# Yahoo Finance tickers (via yfinance). Mirrors data_pipeline.py in the paper's package.
PRICE_TICKERS = {
    "gold": "GC=F",       # COMEX gold front-month futures
    "oil": "CL=F",        # NYMEX WTI crude front-month futures
    "dxy": "DX-Y.NYB",    # ICE US dollar index spot (price only)
    "spx": "ES=F",        # E-mini S&P 500 futures (risky asset for the safe-haven test)
    "usd": "UUP",         # Invesco US dollar ETF (volume-bearing dollar proxy; optional)
}
VIX_TICKER = "^VIX"                   # daily market-stress indicator
PRICE_INTERVAL = "1h"
PRICE_CHUNK_DAYS = 60                 # Yahoo's 1h endpoint serves ~60 days per request

# Truth Social archive (CNN mirror). NOTE: the upstream GitHub Action was disabled
# 2026-10-26; this mirror is the live source and is exactly what safeguard #1 watches.
ARCHIVE_URL = "https://ix.cnn.io/data/truth-social/truth_archive.json"
ARCHIVE_MIRROR = "https://stilesdata.com/trump-truth-social-archive/truth_archive.json"

# Iran-related keyword filter (identical to the paper's data_pipeline.py).
IRAN_KEYWORDS = [
    "iran", "iranian", "tehran", "khamenei", "ayatollah",
    "fordow", "fordo", "natanz", "isfahan", "irgc",
    "hormuz", "mullah", "persian gulf", "midnight hammer", "nuclear",
]

# --------------------------------------------------------------------------- analysis
ASSETS = ["gold", "oil", "dxy"]       # the three-asset connectedness system
# Event-study windows: (label, lo, hi) as open-bar offsets around the post hour.
EVENT_WINDOWS = [("[0]", 0, 0), ("[0,+1]", 0, 1), ("[0,+3]", 0, 3),
                 ("[-1,+1]", -1, 1), ("[-3,+3]", -3, 3), ("[-3,-1]", -3, -1)]
HEADLINE_WINDOW = ("[0,+3]", 0, 3)    # the window the dashboard leads with
CONN_WINDOW_DAYS = 60                 # rolling Diebold-Yilmaz window
CONN_VAR_LAG = 1
CONN_HORIZON = 12

# Conflict ("war") windows used to split war vs calm (from the paper).
WAR_WINDOWS = [("2025-06-12", "2025-06-25"), ("2026-03-01", "2026-04-30")]

# --------------------------------------------------------------------------- nowcast
# Expected OIL response (CAR %, headline [0,+3] window) implied by the PUBLISHED paper.
# These are frozen reference values; the agent records them and later compares against
# what oil actually did (see nowcast.py / evaluate.py). They are NOT re-fit live.
PAPER_OIL_CAR = {"POSITIVE": -1.245, "NEGATIVE": -0.210, "NEUTRAL": 0.0}
PAPER_GOLD_CAR = {"POSITIVE": +0.184, "NEGATIVE": +0.073, "NEUTRAL": -0.141}
NOWCAST_HORIZON_HOURS = 3             # the [0,+3] window the nowcast scores against

# --------------------------------------------------------------------------- safeguards
# Thresholds the VALIDATE stage uses. Tune here; each maps to a numbered guard in README.
FRESHNESS_MAX_POST_AGE_DAYS = 10      # guard 1: newest post older than this during active periods -> fail
MIN_EXPECTED_HOURLY_BARS = 0.80       # guard 2: fraction of expected open bars that must be present
ZERO_KEYWORD_SHARE_ALERT = 0.85       # guard 4: if > this share of recent posts match 0 keywords -> alert
REPRODUCTION_TOL = 0.02               # guard 7: abs tolerance (in %) when reproducing paper CARs
# Known events for the timezone spot-check (guard 3): (utc_date, expected_label).
KNOWN_EVENTS = [
    ("2025-06-23", "POSITIVE"),   # 'complete and total ceasefire'
    ("2026-03-06", "NEGATIVE"),   # 'unconditional surrender' demand
    ("2026-04-17", "POSITIVE"),   # Strait of Hormuz reopening
]

# --------------------------------------------------------------------------- misc
MENDELEY_DOI = "10.17632/xh7fk8c8yk.2"        # data deposit, version matching the accepted paper
ARTICLE_DOI = "10.1016/j.frl.2026.111220"     # Finance Research Letters, accepted 7 Dec 2026
PAPER_TITLE = ("When gold fails as a safe haven: Oil, the dollar, and market responses "
               "to Trump's Iran posts")
# Full citation for the published article (shown on the dashboard alongside the DOI).
PAPER_CITATION = (
    "Khatoon, R. (2026). When gold fails as a safe haven: Oil, the dollar, and market "
    "responses to Trump's Iran posts. Finance Research Letters, 111220. "
    f"https://doi.org/{ARTICLE_DOI}"
)
LLM_ENABLED_ENV = "ANTHROPIC_API_KEY"  # if unset, render.py falls back to a templated brief
