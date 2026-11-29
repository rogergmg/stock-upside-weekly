# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
Roger, for his own investing. He opens the page once a week, after the Saturday refresh, to catch up on the US large-cap universe. It is a private, single-reader tool, not a team or client product.

## Product Purpose
Stock Upside estimates the 12-month price upside of every US-listed stock with a whole-company market cap above US$50B, using the `stock-upside-analysis` skill's method. Each weekly visit should show **what changed this week**:
- names newly researched;
- moves in forecast upside;
- rating and target changes by named analysts;
- names that crossed the $50B line.

The visit succeeds when Roger can see those changes quickly and open the reasoning behind any number.

## Positioning
The page shows two estimates of upside.
- **Our 12-month forecast.** We start with the filing-based base case. Recent Buy, Hold and Sell ratings from named analysts move the forecast toward the bull or bear case when they are more or less positive than the week's typical rating mix. The move is capped at 5% of the close. Each stock shows the base and the ratings adjustment.
- **Street consensus (a reference):** the provider's aggregate analyst target, shown as published, quietly and after ours.

Named-analyst targets are weighted by recency with a 90-day half-life, and only calls with a documented 12-month horizon count. Every number traces to a dated source.

## Operating Context
- **Update schedule** (Europe/Madrid times; full steps in `Weekly automation instructions.md`):
  - After each US trading day, a price job refreshes closes and rebuilds the page.
  - Friday at 23:30, the analyst job checks every eligible ticker for new ratings and target changes. New tickers without a valuation get their calls stored in `data/pending-analysts/` until Saturday.
  - Saturday at 16:00, the valuation job runs `rotate.py -n 50` and redoes bear, base and bull targets for 50 companies, unvalued ones first and then the oldest research. With about 300 eligible names, each valuation is refreshed roughly every six weeks.
  - Both weekly jobs validate, build, push to `main` and deploy the page to https://rogergm.com/StockUpside.
- **Data:** universe from the Nasdaq screener; closes, shares and aggregate targets from Yahoo Finance via yfinance; deep research files in `research/`.
- **Page build:** `pipeline/build.py` inlines the week's snapshot into `site/template.html` to produce `site/index.html`.
- **Read on:** desktop and phone.

## Capabilities and Constraints
Binding rules:
- **Scope:** US-listed issuers whose verified market cap is strictly above $50B. That is a stricter filter than the skill's $20B floor. Each issuer gets one row; extra share classes fold into it. Names whose cap interval straddles $50B are shown as unverified, never guessed.
- **Rankings:** one list of every eligible issuer, ranked by default by unrounded forecast 12-month price return. Provider aggregate upside sits in its own labelled column and can be sorted on its own. The two are never combined into one number or one unlabelled sort, and the rank column always shows the forecast rank. Negative returns stay visible, and unresearched names stay listed as pending.
- **Refresh:** prices daily, analyst calls for all names every Friday, valuations for 50 names every Saturday. There is one information cutoff per run (the reference session), and research dates are shown.
- **Disclaimer:** the page always says it is research output, not investment advice.
- **Sources:** source links sit next to the numbers they support.

Known gaps:
- **Week-over-week view.** `pipeline/changes.py` compares each snapshot with the previous one in `data/weekly/`. The page shows a "This week" panel beside the list: forecast moves across editions using the same method, named-analyst calls, Street target changes, $50B crossings and research added. On a first snapshot, only analyst calls and research are shown.
- **Thin named-analyst coverage.** Few calls have a documented 12-month horizon, so the analyst-weighted column is mostly empty.

## Evidence on Hand
- Weekly snapshots are in `data/weekly/<date>.json`; research files are in `research/*.json`.
- There are no testimonials, users or performance track record, and future work must not invent them.
- The skill's own two-case backtest is a calculator check, not evidence of accuracy.

## Product Principles
- Opportunities first, then change. The first screen ranks the best opportunities now; what moved since last week sits beside the full list.
- Show the basis of every number: label every figure with where it came from (our model, named analysts, or the provider aggregate).
- Show negatives, gaps and stale research plainly rather than hiding them.
- Every number links to its scenario maths, analyst timeline and dated sources.
- Desktop first: a scannable table on desktop, still comfortable on a phone.

## Brand Commitments
- **Look:** the category standard for research dashboards, executed at the craft level of Linear and Stripe Dashboard. Roger chose this on 2026-11-23 over more expressive directions.
- **Never trading-app hype:** no neon, no casino energy, no loud green and red fills. It should feel calm and trustworthy.
- **Our view leads:** our estimate, the closing price and our 12-month target carry the design; Wall St. is a muted reference.
- **Dated prices:** prices are described by their close date ("at the Nov 20 close"), never as "now" or "today".
- **Better, not barer:** when the page needs to be easier to read, improve hierarchy and disclosure rather than deleting content.
