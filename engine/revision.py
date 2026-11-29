#!/usr/bin/env python3
"""Shadow-only target-revision term: how named analysts moved their targets since our valuation.

Not used by the published ranking. pipeline/shadow.py logs it every build so it can be scored later.
"""
import statistics
from datetime import date, datetime, time
from decimal import Decimal
from zoneinfo import ZoneInfo

from consensus import amount, anniversary, event_rows, timestamp

K = 0.25                    # share of the median revision applied to the base target
MIN_ANALYSTS = 3            # matched analysts needed before the term applies
WINSOR_PCT = 30.0           # individual revisions are clipped to +/- this before the median
MAX_ADJUSTMENT = Decimal("0.05")  # largest move from the base, as a share of the close


def end_of_day(day, zone):
    return datetime.combine(date.fromisoformat(day), time(23, 59, 59), zone)


def target_book(case, cutoff, strict):
    """Each analyst's latest unexpired, non-withdrawn target public by the cutoff.

    strict=True keeps only documented 12-month targets; otherwise the horizon is kept as a label
    so a revision compares one firm's targets on the same basis."""
    zone = ZoneInfo(case["exchange_tz"])
    today = cutoff.astimezone(zone).date()
    book = {}
    for (analyst, field), entries in event_rows(case, cutoff, zone).items():
        if field != "target":
            continue
        issued, row = entries[-1]
        horizon = row.get("horizon_months")
        if row["value"] is None or (strict and horizon != 12):
            continue
        expiry = anniversary(issued.astimezone(zone).date(), horizon or 12)
        if row.get("expires_on"):
            expiry = date.fromisoformat(row["expires_on"])
        if today >= expiry:
            continue
        book[analyst] = dict(analyst=analyst, firm=row["firm"].strip(), value=float(row["value"]),
                             horizon_months=horizon, issued_at=row["issued_at"], source=row["source"])
    return book


def revision_term(case, reference_day, strict=False, k=K, min_analysts=MIN_ANALYSTS):
    """Compare target books at our research date and at the reference close.

    case needs the weekly engine-input fields plus valuation and researched_at."""
    zone = ZoneInfo(case["exchange_tz"])
    close = amount(case["close"], "close")
    base = amount(case["valuation"]["base"], "base")
    out = dict(strict_horizon=strict, k=k, min_analysts=min_analysts, matched=[], median_revision_pct=None,
               applies=False, target=float(base), adjustment_pp=0.0, capped=False)
    researched = (case.get("researched_at") or "")[:10]
    if not researched:
        return dict(out, reason="no research date")
    if researched >= reference_day:
        return dict(out, reason="no window: valued at or after this close")
    then = target_book(case, end_of_day(researched, zone), strict)
    now = target_book(case, timestamp(case["as_of"]), strict)
    for analyst, new in sorted(now.items()):
        old = then.get(analyst)
        if not old or old["firm"].casefold() != new["firm"].casefold():
            continue
        if old["horizon_months"] != new["horizon_months"] or old["value"] <= 0:
            continue
        raw = 100 * (new["value"] / old["value"] - 1)
        out["matched"].append(dict(analyst=analyst, firm=new["firm"], horizon_months=new["horizon_months"],
                                   at_valuation=old["value"], at_close=new["value"], issued_at=new["issued_at"],
                                   revision_pct=raw, used_pct=max(-WINSOR_PCT, min(WINSOR_PCT, raw))))
    out["book_at_valuation"] = len(then)
    if len(out["matched"]) < min_analysts:
        return dict(out, reason=f"fewer than {min_analysts} matched analysts")
    median = statistics.median(m["used_pct"] for m in out["matched"])
    target = base * (1 + Decimal(str(k * median / 100)))
    limit = MAX_ADJUSTMENT * close
    capped = min(max(target, base - limit), base + limit)
    return dict(out, reason=None, applies=True, median_revision_pct=median, target=float(capped),
                adjustment_pp=float(100 * (capped - base) / close), capped=capped != target)
