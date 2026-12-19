# Live Research Monitor

This repository accompanies Khatoon (2026), "When gold fails as a safe haven: Oil, the
dollar, and market responses to Trump's Iran posts" (*Finance Research Letters*). It extends
the analysis in the paper to current data and publishes an automatically updating dashboard.
The published estimates remain fixed in the deposited replication package; this tool
re-estimates the same quantities on live data and reports whether the findings continue to
hold out of sample.

## What the tool monitors

The robust result in the paper concerns oil rather than gold. De-escalation posts are
followed by an oil cumulative abnormal return of approximately -1.25% over three hours, with
roughly twice the normal volatility, and the escalation and de-escalation responses are
significantly asymmetric. Gold does not display a separately identified response once oil and
the dollar are controlled for. We therefore treat the oil response as the primary object of
the monitor and report the gold and connectedness estimates alongside it as context.
Monitoring here means assessing, out of sample, whether the oil response estimated in the
paper continues to appear in new data. The tool does not forecast prices.

## Design

The tool follows two principles. First, the computation is deterministic. Every quantity on
the dashboard is produced by the code in `agent/`, and the optional language model is used
only to phrase the written summary, never to compute a result. Second, the published results
and the live extension are kept separate. The frozen estimates are those in the deposited
replication package; the live page re-estimates the same quantities on current data and
states where the two may differ.

## Method

The paper combines an hourly event study of the posts (cumulative abnormal returns from a
mean-adjusted model, with standard errors clustered by event date), a rolling Diebold and
Yilmaz (2012) connectedness analysis of gold, oil, and the dollar (a 60-day window, a
first-order VAR, and a generalized forecast-error variance decomposition), an event-level
regime regression, and a DCC-GARCH robustness check. The monitor re-estimates these on
current data. Full specifications are reported in the paper.

## Safeguards

The agent runs seven checks on every update and does not publish a new page when a blocking
check fails, so that the previous page remains in place rather than displaying an incorrect
result:

1. data freshness of prices and posts;
2. coverage of the price series over the estimation window;
3. a timezone spot-check against known events;
4. classifier drift in the sentiment scoring;
5. look-ahead and leakage in the event windows;
6. agreement between every number in the written summary and the underlying data;
7. reproduction of the paper's headline estimates from the frozen panels.

## Running the agent

```
pip install -r requirements.txt
python -m agent.run_agent            # fetch current data, validate, and rebuild the dashboard
python -m agent.run_agent --offline  # use the frozen panels only, without network access
python tests/test_reproduction.py    # reproduce the paper's headline estimates
```

The dashboard is written to `site/index.html`. On GitHub it is rebuilt on a schedule by the
workflow in `.github/workflows/` and published through GitHub Pages.

## Repository layout

```
agent/         the pipeline: ingest, classify, estimate, validate, nowcast, evaluate, render
data/frozen/   the deposited return panels, used to reproduce the paper
data/live/     panels rebuilt from current data
site/          the published dashboard
tests/         the reproduction test
.github/       the scheduled workflow
```

## Data

Prices are obtained from Yahoo Finance (`yfinance`) and the posts from the public Truth Social
archive (CNN mirror). The raw post archive is re-fetched on each run and is not stored in the
repository.

## Citation

Khatoon, R. (2026). When gold fails as a safe haven: Oil, the dollar, and market responses to
Trump's Iran posts. *Finance Research Letters*, 111220.
https://doi.org/10.1016/j.frl.2026.111220

The replication data and code are deposited at Mendeley Data, DOI
10.17632/xh7fk8c8yk.2.
