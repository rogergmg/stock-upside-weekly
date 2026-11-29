#!/usr/bin/env python3
"""Rank a researched universe by forecast, independent base case or analyst targets."""
import argparse
import json
import math
import re
from collections import Counter
from datetime import date
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from consensus import amount, analyze, timestamp


FORECAST_METHOD = "named-ratings-v2"
MAX_SCENARIO_SHIFT = 0.25
NEUTRAL_WEIGHT = 4
# Largest move away from the base case, as a share of the close.
MAX_ADJUSTMENT = Decimal("0.05")
# Historical files sometimes identify only a brokerage or a research desk.
UNNAMED = re.compile(r"\b(analyst|research|team|desk|unnamed|not named|unknown|undisclosed|anonymous|unattributed)\b", re.I)


def rating_votes(result):
    """Age weights of active, dated personal ratings by bucket, and their counts."""
    votes = {"Buy": [], "Hold": [], "Sell": []}
    for row in result["ratings"]["contributors"]:
        name = row["analyst"].strip()
        if name.casefold() == row["firm"].strip().casefold() or UNNAMED.search(name):
            continue
        votes[row["bucket"]].append(2 ** (-row["age_days"] / result["half_life_days"]))
    weights = {bucket: math.fsum(group) for bucket, group in votes.items()}
    return weights, {bucket: len(group) for bucket, group in votes.items()}


def rating_baseline(all_weights):
    """Pooled (Buy - Sell) / total weight across the screen's rated stocks.

    Sell-side coverage leans Buy, so a stock moves only when its own ratings are more or less positive
    than this pooled rate."""
    spread = math.fsum(w["Buy"] - w["Sell"] for w in all_weights)
    total = math.fsum(math.fsum(w.values()) for w in all_weights)
    return spread / total if total else 0.0


def rating_forecast(targets, close, weights, counts, baseline):
    """Move the independent base toward one scenario by the stock's ratings relative to the baseline.

    The extra NEUTRAL_WEIGHT shrinks the difference from the baseline, so thin coverage moves less
    without being pulled toward the bear case."""
    bear, base, bull = targets
    total = math.fsum(weights.values())
    net = (weights["Buy"] - weights["Sell"]) / (NEUTRAL_WEIGHT + total) if total else None
    relative = (weights["Buy"] - weights["Sell"] - baseline * total) / (NEUTRAL_WEIGHT + total) if total else 0.0
    shift = Decimal(str(MAX_SCENARIO_SHIFT * abs(relative)))
    target = base + shift * ((bull if relative > 0 else bear) - base)
    limit = MAX_ADJUSTMENT * close
    capped = min(max(target, base - limit), base + limit)
    return dict(target=float(capped), upside_pct=float(100 * (capped - close) / close),
                adjustment_pp=float(100 * (capped - base) / close), counts=counts,
                net=net, relative_net=relative if total else None, capped=capped != target)


def compare(batch, order="base", limit=None, minimum_base=None):
    if not batch["universe"].strip():
        raise ValueError("name the market, watchlist or researched subset")
    report_day = date.fromisoformat(batch["date"])
    counts = Counter(dict(checked=0, eligible=0, excluded=0, unverified=0, valued=0,
                          with_named_targets=0, matched=0))
    rows, omitted, seen = [], [], set()
    rated, pending = [], []
    for case in batch["companies"]:
        issuer = case["issuer_id"].strip()
        if not issuer or issuer in seen:
            raise ValueError("select one listing per issuer and give it a unique issuer_id")
        seen.add(issuer)
        result = analyze(case)
        state = result["eligibility"]
        counts["checked"] += 1
        counts[state] += 1
        symbol = result["symbol"]
        close_day = timestamp(result["as_of"]).astimezone(ZoneInfo(case["exchange_tz"])).date()
        if close_day > report_day:
            raise ValueError(f"future close relative to screen date: {symbol}")
        if state != "eligible":
            omitted.append(dict(symbol=symbol, reason=state))
            continue
        if result["horizon_months"] != batch.get("horizon_months", 12):
            raise ValueError("rank comparable valuation horizons")
        targets = result["targets"]
        analyst = targets["upside_pct"]
        counts["with_named_targets"] += int(analyst is not None)
        valuation = case.get("valuation")
        scenarios = {}
        base_exact = None
        close = amount(case["close"], "close")
        if valuation is not None:
            targets_by_case = [amount(valuation[k], k) for k in ("bear", "base", "bull")]
            if targets_by_case != sorted(targets_by_case):
                raise ValueError(f"inspect reversed scenario targets for {symbol}")
            for k, target in zip(("bear", "base", "bull"), targets_by_case):
                scenarios[k] = float(100 * (target - close) / close)
            base_exact = 100 * (targets_by_case[1] - close) / close
            weights, rating_counts = rating_votes(result)
            if any(rating_counts.values()):
                rated.append(weights)
            pending.append((targets_by_case, close, weights, rating_counts))
            counts["valued"] += 1
        base = scenarios.get("base")
        if order in ("forecast", "base") and base is None:
            reason = "independent valuation unavailable"
        elif order == "analyst" and analyst is None:
            reason = "named-analyst targets unavailable"
        elif minimum_base is not None and (base_exact is None or base_exact < Decimal(str(minimum_base))):
            reason = "base return filter not met or unavailable"
        else:
            reason = None
        if reason:
            omitted.append(dict(symbol=symbol, reason=reason))
            continue
        total_base = None
        if base is not None and case.get("dividend_per_share") is not None:
            dividends = float(amount(case["dividend_per_share"], "expected dividends"))
            total_base = base + 100 * dividends / result["close"]
        rows.append(dict(symbol=symbol, issuer_id=issuer, close=result["close"], close_date=str(close_day),
                         currency=result["currency"], market_cap_usd=result["market_cap_usd"],
                         forecast=pending[-1] if valuation is not None else None, scenarios_pct=scenarios, base_total_return_pct=total_base,
                         analyst_upside_pct=analyst, target_count=targets["count"], coverage=result["coverage"],
                         analyst_minus_base_pp=analyst-base if base is not None and analyst is not None else None))
    baseline = batch.get("rating_baseline")
    baseline = rating_baseline(rated) if baseline is None else float(baseline)
    for row in rows:
        if row["forecast"] is not None:
            row["forecast"] = rating_forecast(*row["forecast"], baseline)
    metric = {"forecast": lambda r: r["forecast"]["upside_pct"],
              "base": lambda r: r["scenarios_pct"]["base"],
              "analyst": lambda r: r["analyst_upside_pct"]}[order]
    rows.sort(key=lambda r: (-metric(r), r["symbol"]))
    counts["matched"] = len(rows)
    return dict(universe=batch["universe"], date=batch["date"], order=order, counts=counts,
                rating_baseline=baseline, ranked=rows[:limit], omitted=omitted)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("universe", type=Path)
    parser.add_argument("--order", choices=["forecast", "base", "analyst"], default="base")
    parser.add_argument("--min-base-pct", type=Decimal)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be positive")
    try:
        data = json.loads(args.universe.read_text(), parse_float=str)
        print(json.dumps(compare(data, args.order, args.limit, args.min_base_pct), indent=2, allow_nan=False))
    except (ValueError, TypeError, KeyError, OSError, OverflowError) as exc:
        parser.exit(2, f"Cannot rank universe: {exc}\n")
