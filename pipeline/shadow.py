#!/usr/bin/env python3
"""Freeze candidate forecasts beside the published one so they can be scored when outcomes arrive.

build.py calls write_log() after every build. Each build gets its own file in data/shadow/, named by
reference session and build time, so a log is never overwritten. Nothing here changes the ranking.
Run directly to log the latest weekly input without rebuilding the page.
"""
import hashlib
import json
import subprocess
from datetime import date
from decimal import Decimal

from common import DATA, ROOT, write  # sets engine path
import rank
import revision

STALENESS_DAYS = 90
ENGINE_FILES = ("engine/consensus.py", "engine/rank.py", "engine/revision.py", "pipeline/snapshot.py")


def git_head():
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                              check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def hashes():
    return {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in ENGINE_FILES}


def v1_target(case, net):
    """The previous published formula (named-ratings-v1): no baseline, no cap."""
    bear, base, bull = (Decimal(str(case["valuation"][k])) for k in ("bear", "base", "bull"))
    if net is None:
        return float(base)
    shift = Decimal(str(rank.MAX_SCENARIO_SHIFT * abs(net)))
    return float(base + shift * ((bull if net > 0 else bear) - base))


def stock_record(case, published, reference_day):
    close = float(case["close"])
    v = case["valuation"]
    f = published["forecast"]
    valued_on = case.get("valued_on")
    age = (date.fromisoformat(reference_day) - date.fromisoformat(valued_on)).days if valued_on else None
    ramp = min(1.0, max(0, age) / STALENESS_DAYS) if age is not None else 0.0
    base = float(v["base"])
    stale_target = base + ramp * (f["target"] - base)
    same_basis = revision.revision_term(case, reference_day)
    strict = revision.revision_term(case, reference_day, strict=True)

    def up(t):
        return 100 * (t / close - 1)

    return dict(
        symbol=case["symbol"], issuer_id=case["issuer_id"], currency=case["currency"], close=close,
        as_of=case["as_of"], researched_at=case.get("researched_at"), valued_on=valued_on, valuation_age_days=age,
        scenarios={k: float(v[k]) for k in ("bear", "base", "bull")},
        ratings=dict(counts=f["counts"], net=f["net"], relative_net=f["relative_net"]),
        forecasts={
            "base": dict(target=base, upside_pct=up(base)),
            "published": dict(method=rank.FORECAST_METHOD, target=f["target"], upside_pct=f["upside_pct"],
                              capped=f["capped"]),
            "ratings_v1": dict(target=v1_target(case, f["net"]), upside_pct=up(v1_target(case, f["net"]))),
            "published_staleness_ramp": dict(target=stale_target, upside_pct=up(stale_target), ramp=ramp),
            "revision_same_basis": dict(same_basis, upside_pct=up(same_basis["target"])),
            "revision_strict_12m": dict(strict, upside_pct=up(strict["target"])),
        })


def build_log(batch, ranked, built_at):
    reference_day = batch["date"]
    published = {r["issuer_id"]: r for r in ranked["ranked"]}
    stocks, problems = [], []
    for case in batch["companies"]:
        row = published.get(case["issuer_id"])
        if not row or not case.get("valuation") or row["forecast"] is None:
            continue
        try:
            stocks.append(stock_record(case, row, reference_day))
        except (ValueError, KeyError, TypeError) as exc:
            problems.append(dict(symbol=case["symbol"], error=str(exc)))
    applies = sum(s["forecasts"]["revision_same_basis"]["applies"] for s in stocks)
    return dict(
        reference_session=reference_day, built_at=built_at, git_head_before_commit=git_head(), engine_sha256=hashes(),
        purpose="Shadow forecasts for later scoring. The published ranking uses forecasts.published only.",
        parameters=dict(published=dict(method=rank.FORECAST_METHOD, max_scenario_shift=rank.MAX_SCENARIO_SHIFT,
                                       neutral_weight=rank.NEUTRAL_WEIGHT, max_adjustment=float(rank.MAX_ADJUSTMENT),
                                       rating_baseline=ranked["rating_baseline"]),
                        staleness_days=STALENESS_DAYS,
                        revision=dict(k=revision.K, min_analysts=revision.MIN_ANALYSTS,
                                      winsor_pct=revision.WINSOR_PCT, max_adjustment=float(revision.MAX_ADJUSTMENT))),
        summary=dict(stocks=len(stocks), revision_applies=applies,
                     revision_strict_applies=sum(s["forecasts"]["revision_strict_12m"]["applies"] for s in stocks),
                     errors=len(problems)),
        errors=problems, stocks=stocks)


def write_log(batch, ranked, built_at):
    log = build_log(batch, ranked, built_at)
    stamp = built_at.replace(":", "").replace("-", "")[:15]
    path = DATA / "shadow" / f"{batch['date']}_{stamp}Z.json"
    if path.exists():
        raise SystemExit(f"shadow log already exists: {path}")
    write(path, log)
    return path


def main():
    from datetime import datetime, timezone
    source = sorted((DATA / "weekly").glob("*.input.json"))[-1]
    batch = json.loads(source.read_text(), parse_float=str)
    ranked = rank.compare(batch, order="forecast")
    path = write_log(batch, ranked, datetime.now(timezone.utc).isoformat())
    print(f"shadow forecasts from {source.name} -> {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
