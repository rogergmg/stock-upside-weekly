# Operating routine

Published dashboard: https://rogergm.com/StockUpside

Three scheduled jobs keep the page current (all times Europe/Madrid). Stop and report if a required step fails; never publish a partial refresh over a valid snapshot.

## Setup (shared)

1. Work from a clean checkout of `origin/main` without discarding unfinished local research or user edits.
2. Reuse or create `.venv` and install dependencies:
   ```bash
   python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt
   ```
3. Read [RESEARCH.md](RESEARCH.md), `skill_docs/SKILL.md`, and the relevant files in `skill_docs/references/` (`valuation.md`, `analysts.md`) before editing research JSONs.

## 1. Daily close prices (Monday-Friday at 22:30)

1. Refresh closes, share counts, and aggregate targets:
   ```bash
   cd pipeline && ../.venv/bin/python -W ignore refresh.py
   ```
   Stop if failures exceed 10% of listings.
2. Validate and build:
   ```bash
   ../.venv/bin/python -W ignore validate.py && ../.venv/bin/python -W ignore build.py
   ```
3. If `data/` or `site/index.html` changed, commit `data/` and `site/index.html` (`Daily close price update <reference_session>`), push to `main`, and deploy to Cloudflare Pages.

## 2. Weekly analyst ratings (Friday at 23:30)

1. Run `universe.py` then `refresh.py` and confirm the latest completed US trading session (accounting for holidays and early closes). Stop if price refresh failures exceed 10% of listings.
2. Enumerate every distinct issuer with `status == "eligible"` (verified whole-company market cap strictly above US$50B). Do not use `rotate.py` here.
3. Check dated sources for new Buy/Hold/Sell ratings, initiations, reiterations, upgrades, downgrades, and price-target changes as of the reference close. Apply `analysts.md` rules for horizon, split basis, and listing currency, merge and deduplicate against existing history, and keep independent valuation fields intact.
4. Track a dated per-ticker checklist (`changed`, `checked`, or `incomplete`) across all eligible tickers. For newly eligible tickers without a valuation file, store sourced calls in `data/pending-analysts/<SYMBOL>.json` for Saturday's valuation run rather than inventing valuations. If any eligible ticker remains incomplete, keep checkpoints and stop without publishing a partial refresh.
5. Precheck every edited research file with `pipeline.snapshot.problems`, run `validate.py` (check `data/validation.json` even on exit code 0), then run `build.py` (which writes the weekly snapshot, `site/index.html`, and a shadow forecast log in `data/shadow/`).
6. Sync with `origin/main` if needed, stage the job's research/coverage records, `data/`, the new `data/shadow/` log, and `site/index.html`, commit, push to `main`, and deploy.

## 3. Weekly 12-month valuations (Saturday at 16:00)

1. Run `universe.py` then `refresh.py` and confirm the latest completed US trading session. Stop if price refresh failures exceed 10% of listings.
2. Confirm Friday's all-ticker analyst checklist for the same cutoff is complete on `origin/main`; defer publication if Friday's run failed or is still incomplete.
3. Pick the 50-stock batch (unvalued eligible issuers first, then the oldest `researched_at`):
   ```bash
   cd pipeline && ../.venv/bin/python -W ignore rotate.py -n 50
   ```
4. For each issuer in `data/batch.json`, build or refresh independent bear, base, and bull 12-month per-share targets (`0 < bear <= base <= bull`) in the US listing's currency from filings, earnings releases, and company guidance as of the cutoff (`skill_docs/references/valuation.md`). Merge into `research/<SYMBOL>.json`, preserving analyst ratings and importing any verified `data/pending-analysts/<SYMBOL>.json` record on first coverage. Complete all 50 reviews before publishing.
5. Precheck every edited research file with `pipeline.snapshot.problems`, run `validate.py` (inspect `data/validation.json`), and run `build.py`.
6. Sync with `origin/main` if needed, stage this job's research/coverage records, `data/`, the new `data/shadow/` log, and `site/index.html`, commit, push to `main`, and deploy.

## Precheck, build, and deploy

- **Single-file check** (from `pipeline/`):
  ```bash
  ../.venv/bin/python -c "import json,sys; sys.path.insert(0,'.'); from common import *; from snapshot import problems; a=read(latest(DATA/'aggregate')); row=[r for r in a['issuers'] if r['symbol']=='{SYMBOL}'][0]; print(problems(json.load(open('../research/{SYMBOL}.json')), row))"
  ```
- **Deploy:** rebuild the portfolio site with `STOCK_UPSIDE_HTML` pointing to `site/index.html`, deploy to the `rogergm` Cloudflare Pages project on `main`, and verify `https://rogergm.com/StockUpside/` serves the expected `reference_session` and `built_at` timestamp. The portfolio build imports only the JSON data block. When changing the dashboard template, review the changes and update the portfolio's local `site/apps/StockUpside.template.html` copy before deploying.
