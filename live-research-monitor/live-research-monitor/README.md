# Live Research Monitor — an AI agent for the "When Gold Fails as a Safe Haven" paper

**A plain-language guide for someone new to AI agents and to GitHub.**

This document describes *everything*: what we are building, why it is built around **oil**
(not gold), how it works on the surface and behind the scenes, where it lives on the
internet, how you watch over it, how you change it, and — most importantly — the ways it
can quietly go wrong and the safeguards that catch each one.

Nothing here assumes you have built software before. Where a technical word appears for the
first time it is explained, and there is a glossary at the end.

> **Status: BUILT (Tier 1).** The agent code is in `agent/`, it reproduces the paper's
> numbers exactly, and it runs both offline (frozen data) and live (real Yahoo + CNN
> fetch). It is not yet pushed to GitHub / Pages — that is the remaining step (§13).
>
> **Run it yourself:**
> ```powershell
> cd "H:\My Drive\Claude_GoldPrice\AI agent for live results"
> pip install -r requirements.txt
> python -m agent.run_agent --offline        # build the dashboard from frozen data (no network)
> python -m agent.run_agent                   # live: fetch fresh data and rebuild
> python tests/test_reproduction.py           # safeguard #7 + classifier smoke test
> ```
> The dashboard is written to `site/index.html`; open it in a browser.

---

## 0. The one-paragraph summary

We will build a small program that wakes up on a timer (say, once an hour), fetches the
newest Trump Iran-related posts and the newest gold/oil/dollar prices, runs the *exact same
analysis as your round-2 paper* on the fresh data, and publishes an auto-updating web page
showing the current state of the world: which posts just landed, how oil reacted, whether
the market is in a "conflict" regime, and whether the paper's main finding — **oil, not
gold, carries the geopolitical premium** — still holds on data collected *after* the paper
was written. A human-readable summary paragraph is written by an AI language model, but
**every number on the page is computed by ordinary, auditable code**, not by the AI. The
whole thing runs for free on GitHub and needs no server of your own.

---

## 1. Why oil, and why this is honest

Your paper (round-2 revision, `gold_iran_frl.tex`) is an *explanatory* paper, not a
forecasting one. Its central, robust results are:

- **Oil responds** to classified Trump Iran posts. De-escalation posts ("ceasefire",
  "make a deal") are followed by oil falling about **−1.25% over three hours**
  (*t* = −2.59), and this survives declustering (−1.47%) and dropping the June-2025 war
  month (−1.45%). Oil shows **~1.7–2.1× its normal volatility** around these posts, and the
  escalation-vs-de-escalation **asymmetry is statistically significant for oil**
  (difference −1.04, wild-cluster *p* = 0.04).
- **Gold does not.** Conditional on the concurrent oil and dollar moves, gold's
  event-window return "bears no separate relation to the posts." The gold appreciation on
  de-escalation is explicitly called "suggestive rather than conclusive" and does not
  survive a Bonferroni correction.

So a monitor built around **oil** is built on the part of your paper that is actually solid.
A monitor that tried to "predict gold from Trump posts" would mostly reproduce a null
result and would misrepresent your own findings. **This is the single most important design
choice, and it is why the tool leads with oil.**

What the tool therefore "forecasts" in this first version is modest and defensible:

> *When a new de-escalation (or escalation) post lands, the paper's estimated oil response
> implies an expected move. The tool records that expectation and later compares it against
> what oil actually did.* Over time this becomes an honest, public answer to the question
> "**does the paper's oil result still hold out-of-sample?**"

That is a genuine contribution and the opposite of cherry-picking. It is not a trading
signal (see §12).

---

## 2. What is an "AI agent" here? (de-mystifying the word)

The word "agent" sounds mysterious. In practice, **our agent is a script that runs on a
timer and performs a fixed sequence of steps.** Most of those steps are ordinary data work
you already do by hand. Two of the steps use an AI language model (an "LLM" — think of the
model behind a chat assistant), and they use it for *narrow, supervised* jobs only:

1. **Cross-checking sentiment** — when a new post arrives, the LLM independently judges
   whether it reads as escalation or de-escalation, as a second opinion on your keyword
   dictionary. It never overrides the dictionary; it just flags disagreements for you.
2. **Writing the weekly brief** — the LLM turns the computed numbers into a readable
   paragraph of English.

**Everything quantitative — the returns, the event-study CARs, the connectedness index, the
regime flag — is produced by deterministic code** (the same `analysis.py` /
`revision/*.py` logic as the paper). The golden rule of the whole design:

> ### 🔑 Code computes. The AI only narrates.

This is what keeps a chatty model from ever asserting a result your data does not support.
If you remember one sentence from this document, remember that one.

"Tier 1" (what we are building now) = **monitor + narrate**. A later "Tier 2" would add a
true predictive model and a formal forecast track-record; the hooks for that are built in
from the start (see §8, the track-record log), but the predictive model itself is a separate
project.

---

## 3. The surface: what a visitor sees

A single web page (a "dashboard") with these parts, top to bottom:

1. **Status strip** — one line, e.g.
   `Last updated 2026-12-09 14:00 UTC · data fresh (newest post 3h old) · all 7 checks passed`.
   This line is also *your* early-warning system (see §9).
2. **Current regime panel** — the live rolling Diebold–Yilmaz connectedness number, whether
   gold is currently a net *transmitter* or *receiver* of shocks, and the gold–equity
   correlation. This is your Figure 1, kept up to date.
3. **Recent posts** — the last several Trump Iran posts, each with its escalation /
   de-escalation / neutral label and the oil move that followed.
4. **Oil reaction + track record** — for each recent de-escalation/escalation post: the
   *expected* oil move (from the paper's estimates) versus the *realised* move, plus a
   running chart of how well the paper's relationship is holding up on new data.
5. **Plain-English brief** — a short paragraph summarising the period, written by the LLM
   from the computed numbers.

---

## 4. Behind the scenes: the loop

The agent is a script that, each time the timer fires, walks these eight stages. The middle
stages reuse scripts you already have (shown in brackets):

```
   [timer fires — e.g. every hour, via GitHub Actions]
            │
   1. INGEST    → fetch new Trump posts (CNN JSON) + fresh hourly prices (Yahoo/yfinance)
                  [collect_trump_iran_posts.py, collect_intraday.py, data_pipeline.py]
   2. VALIDATE  → is the data fresh? complete? correctly time-aligned?   ← the guardrail layer (§7)
   3. CLASSIFY  → run your signed keyword dictionary; LLM gives a second opinion; log any disagreement
                  [score_iran_posts.py]
   4. ESTIMATE  → re-run the event study, rolling connectedness, DCC on the updated window
                  [analysis.py, revision/revision_eventstudy.py, revision_connectedness.py, revision_dcc_test.py]
   5. NOWCAST   → from the paper's estimates, record the expected oil move for each new post
   6. EVALUATE  → once the real price fills in a few hours later, score the earlier expectation → append to track-record log
   7. RENDER    → regenerate the plots + ask the LLM to write the brief (numbers inserted by code, not the model)
   8. PUBLISH   → write the new web page and push it live
            │
   [back to sleep until the next fire]
```

Stages 1, 2, 7 and 8 are new glue code. Stages 3, 4 and 5 are mostly your existing analysis,
re-pointed at the fresh data window.

---

## 5. Where it lives: GitHub, explained for a layman

You asked: GitHub? a personal webpage? something else? The honest answer is that a live tool
is **several free layers that each do one job.** Here is the whole picture, then each piece.

| Layer | What it is, in plain words | Its job here |
|---|---|---|
| **GitHub repository ("repo")** | A folder of files stored on GitHub's website, with a full history of every change. | Holds the code and this guide. The thing you cite, like your Mendeley package. |
| **GitHub Actions** | A free robot that GitHub runs *for* you on a schedule. | **This is the "agent" engine** — it wakes up on the timer and runs the script. |
| **GitHub Pages** | Free website hosting built into GitHub. | Serves the public dashboard page. |
| **Zenodo / Mendeley** | Archives that mint a permanent DOI for a frozen snapshot. | Pins citable, unchanging results (you already use Mendeley). |
| **Your Bristol staff page** | Your existing university profile. | Simply *links out* to the Pages URL so people can find it. |

### What actually happens, in one sentence
> **GitHub Actions wakes up on the timer, runs your script, writes new plots and a new web
> page, and GitHub Pages publishes that page at a fixed URL — all on GitHub's computers, for
> free, with nothing running on your own laptop.**

### A tiny GitHub vocabulary (you will meet these words)
- **Repository / repo** — the project folder on GitHub.
- **Commit** — a saved change, with a message describing it. Like "track changes" that
  never forgets.
- **Push** — upload your commits from your laptop to GitHub.
- **Workflow (a `.yml` file)** — the instructions that tell GitHub Actions *what* to run and
  *when* (e.g. "every hour, run `run_agent.py`").
- **Secret** — a password or API key stored safely in the repo's settings so it is used by
  the robot but never shown in the public code.

### Why not a server of your own?
You *could* run this on a rented server, or make it an interactive app on **Streamlit
Community Cloud** or **Hugging Face Spaces** (nice if you later want sliders and controls).
But for a first version, GitHub Actions + Pages means **no server to rent, patch, or
babysit, and no monthly bill.** That is the lowest-maintenance credible setup, so it is
where we start.

### 🧱 The non-negotiable separation: frozen vs. live
Build this in from day one:

- **Frozen side** — the exact numbers, tables and figures in your published paper. These
  live in the Mendeley/Zenodo snapshot and **never change.**
- **Live side** — the monitor. It is *allowed* to move, and *allowed* to break.

Keeping them separate means a glitch in the live tool can **never** cast doubt on, or
silently alter, the results in your article. The live page should say in plain text: *"The
published results are frozen at [DOI]. This page extends them to live data and may differ."*

---

## 6. Where the AI sits (and the trust boundary)

To repeat the golden rule because it is the heart of the design:

- The **dictionary classifier** and all the **econometrics** are deterministic code. Given
  the same data they always produce the same numbers, and anyone can re-run them.
- The **LLM** is used only to (a) give a second opinion on a post's direction and (b) write
  the English brief.
- **Numbers in the brief are inserted by code from the data file** — the LLM is handed a
  template with the figures already filled in and asked only to phrase it. A check confirms
  every number in the published prose matches the data file (§7, guard 6).

If the LLM were ever unavailable, the dashboard would still show every number correctly; it
would just lack the written paragraph. That is the right dependency direction.

---

## 7. How it can go wrong *without you noticing* — and the safeguard for each

This is the most important section. Financial pipelines rarely crash loudly. They fail by
**producing a plausible-looking number from bad input.** Each item below is a case where the
agent "succeeds" (no error) but is quietly wrong, followed by the guard that catches it.
All seven guards run in **Stage 2 (VALIDATE)** or **Stage 6 (EVALUATE)** and their
pass/fail status is shown on the dashboard's status strip.

1. **Stale data served as fresh.**
   Your Truth Social source already lost its upstream updater (the GitHub Action was
   disabled 2026-10-26); you rely on the CNN mirror
   (`https://ix.cnn.io/data/truth-social/truth_archive.json`). If that mirror stops, the
   file still exists, so the agent happily runs on old posts and reports "all calm."
   **Guard:** a *freshness check* that fails loudly if the newest post is older than a set
   threshold during a known-active period; the dashboard always shows a "data age" field.

2. **Silent price gaps / the rolling window.**
   Yahoo Finance (via `yfinance`) sometimes returns partial bars or missing values, and
   hourly history only reaches back ~730 days — so the *oldest* hours silently drop off the
   edge over time.
   **Guard:** a *coverage check* comparing expected vs. actual bar counts for the window;
   the frozen historical window is pinned in a stored file, separate from the live window,
   so history cannot silently shrink.

3. **Timezone drift.** *(Your biggest latent bug.)*
   Posts are timestamped in **UTC**; prices in **US/Eastern**. A library update or a
   daylight-saving edge could misalign the join and shift *every* event by an hour, with no
   error message.
   **Guard:** an assertion on the merge, plus an automatic spot-check against your known
   events (23 Jun 2025 ceasefire, 6 Mar 2026 "unconditional surrender", 17 Apr 2026 Strait
   of Hormuz). If those do not land on the correct hour, the run stops and does not publish.

4. **Classifier drift.**
   Trump's phrasing evolves. New expressions that are not in your keyword dictionary get
   scored **neutral** — so a real event silently becomes "nothing happened."
   **Guard:** log the share of posts matching *zero* keywords and alert if it climbs above
   its historical norm; the LLM second opinion (§6) flags posts the dictionary appears to
   have missed, for you to review.

5. **Look-ahead leakage.**
   Accidentally using information that was not available at the moment of the nowcast makes
   the track record look brilliant and real performance collapse.
   **Guard:** strict "as-of" timestamps on every input, a walk-forward-only rule (never use
   a future bar to score a past expectation), and the live track-record log (§8) as the
   ultimate referee — it cannot be gamed after the fact.

6. **AI narrative drift / hallucination.**
   The written brief asserts something the numbers do not support.
   **Guard:** the LLM never generates figures; numbers are inserted programmatically, and a
   post-render check confirms every number appearing in the brief exactly matches the data
   file before the page is allowed to publish.

7. **Dependency breakage / result drift.**
   `yfinance` breaks periodically when Yahoo changes its endpoints, and a package upgrade can
   subtly change the DCC-GARCH or VAR output.
   **Guard:** pinned dependency versions (a locked `requirements.txt`), plus a *reproduction
   test*: before publishing, the agent re-runs the analysis on a small frozen sample and
   must reproduce your known published numbers to within tolerance. If it cannot, it refuses
   to publish and emails you.

**The theme:** the real engineering is not the forecast — it is the **validation layer
(Stage 2)** and the **track-record log (Stage 6/§8)**. That is where the care goes.

---

## 8. The track-record log (your credibility, and the Tier-2 hook)

Every time a directional post lands, the agent appends one row to a permanent log:

| post time | label | expected oil move | horizon | realised oil move | error |
|---|---|---|---|---|---|

This log does three things: it is the honest public evidence that the paper's oil result
does (or does not) keep holding; it is a *second-order monitor* — if the relationship
quietly breaks down, the error column shows it even when nothing "errors"; and it is the
exact data a future **Tier 2** predictive model would be trained and scored on. You get the
credibility now and the on-ramp to a prediction paper later, for free.

---

## 9. How you monitor it, day to day

You do **not** need to watch it constantly. The design pushes problems *to* you:

- **The status strip** on the dashboard is your "dashboard for the dashboard": last run
  time, data age, and "N of 7 checks passed." Glance at it when you visit.
- **GitHub Actions emails you automatically** whenever a scheduled run *fails*. You do not
  poll anything.
- **A heartbeat / dead-man's-switch:** if a run does not happen *at all* (not just fails),
  a separate free service pings you — because silent *absence* is sneakier than a loud
  crash.
- **The track-record log** quietly flags if forecast quality degrades over time.

A reasonable routine: open the page once a week, read the brief, check the status strip is
green, skim the track-record chart. That is it.

---

## 10. How you update it

Because the code lives in a GitHub repo:

1. Edit a file (on your laptop, or even in GitHub's web editor).
2. **Commit** the change with a short message ("widen freshness threshold to 5 days").
3. **Push** it to GitHub.
4. The next scheduled run uses the new code automatically.

Big methodology changes should be made deliberately and, if they affect published numbers,
go to the **frozen** side (a new Mendeley/Zenodo snapshot) — never silently into the live
tool.

---

## 11. Proposed repository layout

When we build it, the repo (this folder, pushed to GitHub) would look roughly like:

```
AI agent for live results/
├─ README.md                  ← this guide (GitHub shows it as the repo's front page)
├─ requirements.txt           ← pinned package versions (guard 7)
├─ .github/workflows/
│   └─ run-agent.yml          ← the schedule + instructions for GitHub Actions
├─ agent/
│   ├─ ingest.py              ← Stage 1: fetch posts + prices
│   ├─ validate.py            ← Stage 2: the 7 safeguards
│   ├─ classify.py            ← Stage 3: dictionary + LLM second opinion
│   ├─ estimate.py            ← Stage 4: event study / connectedness / DCC
│   ├─ nowcast.py             ← Stage 5: expected oil move
│   ├─ evaluate.py            ← Stage 6: track-record log
│   ├─ render.py              ← Stage 7: plots + LLM brief (numbers inserted by code)
│   └─ run_agent.py           ← runs stages 1–8 in order
├─ data/
│   ├─ frozen/                ← pinned historical window (never overwritten)
│   └─ live/                  ← the rolling fresh window
├─ logs/
│   └─ track_record.csv       ← §8
├─ tests/
│   └─ test_reproduction.py   ← guard 7: reproduce known paper numbers
└─ site/                      ← the generated dashboard (served by GitHub Pages)
    └─ index.html
```

Your existing analysis scripts (`analysis.py`, `data_pipeline.py`, the `revision/` scripts)
would be adapted into `agent/estimate.py` rather than rewritten from scratch.

---

## 12. What this is **not** (read before publishing anything)

- **Not investment advice and not a trading signal.** It is a research monitor. Label it
  plainly as such on the page, consistent with the paper's own refusal to draw portfolio
  conclusions.
- **Not a replacement for the paper.** The published results stay frozen at the Mendeley
  DOI; the live page extends them and may differ.
- **Not maintenance-free forever.** A public tool is a small ongoing commitment. The
  safeguards mean it will *tell you* when it needs attention rather than failing silently,
  but data sources (CNN mirror, Yahoo) can and do change.
- **Not a general law.** Your shock is one conflict and one poster; external validity to
  other episodes is explicitly an open question in the paper.

A sensible timeline: **build and test it privately, ship it publicly at or after acceptance**
— you do not want a flaky URL in a referee's hands.

---

## 13. The setup roadmap (from zero to a live page)

A layman-friendly order of operations for when you give the go-ahead to build:

1. **Create a free GitHub account** (if you do not have one).
2. **Create a repository** and upload this folder to it.
3. **Adapt your existing scripts** into the `agent/` modules above (the bulk of the work,
   but mostly re-pointing code you already have at fresh data).
4. **Write the validation layer** (`validate.py`) — the seven guards. *Spend the care here.*
5. **Write the render + publish steps** and a first static dashboard page.
6. **Add the GitHub Actions workflow** (`run-agent.yml`) with the schedule.
7. **Turn on GitHub Pages** to serve the `site/` folder.
8. **Store the LLM API key as a repository Secret.**
9. **Add the heartbeat alert** and confirm the failure emails reach you.
10. **Run it privately for a few weeks**, watch the track record and the status strip, then
    link it from your Bristol page when you are confident.

---

## 14. Glossary

- **Agent** — here, a script that runs on a timer and performs a fixed sequence of steps,
  two of which consult an AI language model for narrow jobs.
- **LLM (large language model)** — the kind of AI behind a chat assistant; used here only to
  cross-check sentiment and write the brief.
- **Repository (repo)** — a project folder stored on GitHub with full change history.
- **Commit / push** — save a change with a message / upload saved changes to GitHub.
- **GitHub Actions** — GitHub's free scheduled-robot service; our agent's engine.
- **GitHub Pages** — GitHub's free website hosting; serves our dashboard.
- **Workflow (`.yml`)** — the file telling Actions what to run and when.
- **Secret** — a password/key stored safely in repo settings, never shown in public code.
- **CAR (cumulative abnormal return)** — the paper's event-study measure of how far an asset
  moved around a post, net of its normal drift.
- **Connectedness (Diebold–Yilmaz)** — the paper's measure of how much the assets move as one
  system; rises during the conflict.
- **DCC-GARCH** — the paper's model of time-varying correlation between assets.
- **Nowcast** — an estimate of what is happening *now* (vs. a forecast of the future).
- **Walk-forward** — only ever using information available at the time, never a future value
  to judge a past expectation.
- **Heartbeat / dead-man's-switch** — an alert that fires if the agent goes silent.
- **DOI** — a permanent identifier for a frozen, citable snapshot (your Mendeley archive).

---

*Built around the round-2 revision `gold_iran_frl.tex` ("When Gold Fails as a Safe Haven").
Published in Finance Research Letters (DOI 10.1016/j.frl.2026.111220); frozen data deposit: Mendeley Data, DOI 10.17632/xh7fk8c8yk.2.*
