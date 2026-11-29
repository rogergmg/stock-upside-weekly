"""Checks for the shadow-only target-revision term."""
import unittest

from revision import revision_term


def target(name, value, day, horizon=12, firm=None, **fields):
    return dict({"analyst": name, "firm": firm or name + " Brokerage", "field": "target", "value": value,
                 "issued_at": day, "public_at": day + "T09:00:00-05:00", "horizon_months": horizon,
                 "source": "Fixture"}, **fields)


def company(events, researched_at="2026-11-02"):
    return dict(symbol="A", issuer_id="A", close=100, currency="USD", exchange_tz="America/New_York",
                as_of="2026-11-27T16:00:00-05:00", market_cap_usd={"low": 60e9, "high": 61e9},
                coverage="partial", events=events, valuation={"bear": 80, "base": 108, "bull": 136.5},
                researched_at=researched_at)


RAISES = [target("Ada Lane", 100, "2026-10-01"), target("Ada Lane", 110, "2026-11-20"),
          target("Jane Doe", 120, "2026-10-05"), target("Jane Doe", 126, "2026-11-21"),
          target("Kim Fox", 90, "2026-10-07")]


class RevisionTest(unittest.TestCase):
    def test_median_of_matched_revisions_moves_the_base(self):
        term = revision_term(company(RAISES), "2026-11-27")
        self.assertTrue(term["applies"])
        self.assertEqual(sorted(m["revision_pct"] for m in term["matched"]), [0.0, 5.000000000000004, 10.000000000000009])
        self.assertAlmostEqual(term["median_revision_pct"], 5)
        self.assertAlmostEqual(term["target"], 108 * 1.0125)

    def test_no_window_and_thin_matches_keep_base(self):
        for case, reason in ((company(RAISES, "2026-11-28"), "no window"),
                             (company(RAISES[:4]), "fewer than 3")):
            term = revision_term(case, "2026-11-27")
            self.assertFalse(term["applies"])
            self.assertTrue(term["reason"].startswith(reason))
            self.assertEqual((term["target"], term["adjustment_pp"]), (108, 0))

    def test_unknown_horizon_matches_only_its_own_basis(self):
        events = [dict(e, horizon_months=None) for e in RAISES]
        self.assertTrue(revision_term(company(events), "2026-11-27")["applies"])
        self.assertFalse(revision_term(company(events), "2026-11-27", strict=True)["applies"])
        mixed = events[:1] + [target("Ada Lane", 110, "2026-11-20")] + events[2:]
        self.assertEqual(len(revision_term(company(mixed), "2026-11-27")["matched"]), 2)

    def test_firm_change_expiry_and_new_coverage_are_not_matched(self):
        events = [target("Ada Lane", 100, "2026-10-01"), target("Ada Lane", 150, "2026-11-20", firm="New Firm"),
                  target("Old Call", 100, "2025-11-01"), target("Old Call", 130, "2026-11-20"),
                  target("New Analyst", 140, "2026-11-20")]
        term = revision_term(company(events), "2026-11-27")
        self.assertEqual(term["matched"], [])

    def test_winsorised_and_capped(self):
        events = [target(n, 100, "2026-10-01") for n in ("Ada Lane", "Jane Doe", "Kim Fox")]
        events += [target(n, 300, "2026-11-20") for n in ("Ada Lane", "Jane Doe", "Kim Fox")]
        term = revision_term(company(events), "2026-11-27", k=1.0)
        self.assertEqual(term["median_revision_pct"], 30.0)
        self.assertEqual((term["target"], term["adjustment_pp"], term["capped"]), (113, 5, True))


if __name__ == "__main__":
    unittest.main()
