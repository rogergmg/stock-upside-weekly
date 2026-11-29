"""Regression checks for the dashboard's ratings-adjusted forecast."""
import unittest

from rank import compare


def rating(name, bucket, day="2026-11-27", **fields):
    return dict({"analyst": name, "firm": name + " Brokerage", "field": "rating",
                 "value": bucket, "bucket": bucket, "issued_at": day,
                 "public_at": day + "T09:00:00-05:00", "source": "Fixture"}, **fields)


def company(symbol, events):
    return dict(symbol=symbol, issuer_id=symbol, close=100, currency="USD",
                market_cap_usd={"low": 60e9, "high": 61e9}, exchange_tz="America/New_York",
                as_of="2026-11-27T13:00:00-05:00", coverage="partial", events=events,
                valuation={"bear": 80, "base": 108, "bull": 136.5})


def rows(*companies, order="forecast", baseline=0):
    batch = dict(universe="Test", date="2026-11-27", companies=companies, rating_baseline=baseline)
    return compare(batch, order=order)["ranked"]


class ForecastTest(unittest.TestCase):
    def test_balanced_missing_and_unusable_ratings_preserve_base(self):
        cases = [
            [],
            [rating("Jane Doe", "Hold")],
            [rating("Jane Doe", "Buy"), rating("John Doe", "Sell")],
            [rating("Jane Doe", "Buy", public_at="2026-11-27T15:00:00-05:00"),
             rating("John Doe", "Sell", "2025-11-26"),
             rating("Ada Lane", "Buy", "2026-09-20"), rating("Ada Lane", None),
             rating("Broker", "Buy", firm="Broker"), rating("Broker analyst (unnamed)", "Sell"),
             rating("Kim Fox", "Buy", field="target", value=300, horizon_months=12)],
        ]
        for events, expected_count in zip(cases, (0, 1, 2, 0)):
            with self.subTest(events=events):
                f = rows(company("A", events))[0]["forecast"]
                self.assertEqual((f["target"], f["upside_pct"], f["adjustment_pp"]), (108, 8, 0))
                self.assertEqual(sum(f["counts"].values()), expected_count)

    def test_rank_uses_latest_personal_rating_and_scenario_gap(self):
        buy = company("B", [rating(name, "Buy") for name in ("Ada Lane", "Jane Doe", "Kim Fox", "Lee Park")])
        sell = company("A", [rating("Jan Lee", "Buy", "2026-10-13"), rating("Jan Lee", "Sell")])
        top, bottom = rows(sell, buy)
        self.assertEqual((top["symbol"], bottom["symbol"]), ("B", "A"))
        self.assertEqual(top["forecast"]["target"], 111.5625)
        self.assertAlmostEqual(bottom["forecast"]["target"], 106.6)
        self.assertEqual(bottom["forecast"]["counts"], {"Buy": 0, "Hold": 0, "Sell": 1})
        self.assertEqual(top["scenarios_pct"]["base"], bottom["scenarios_pct"]["base"])
        self.assertEqual(rows(sell, buy, order="base")[0]["symbol"], "A")

    def test_older_ratings_move_the_forecast_less(self):
        old, fresh = (company(day, [rating("Ada Lane", "Buy", day)])
                      for day in ("2026-08-29", "2026-11-27"))
        new_row, old_row = rows(old, fresh)
        self.assertEqual(new_row["symbol"], fresh["symbol"])
        self.assertAlmostEqual(old_row["forecast"]["target"], 108 + 28.5 * 0.25 * 0.5 / 4.5)

    def test_baseline_removes_the_universe_buy_tilt(self):
        buys = [rating(name, "Buy") for name in ("Ada Lane", "Jane Doe", "Kim Fox", "Lee Park")]
        typical, unrated = company("T", buys), company("U", [])
        mixed = company("M", [rating("Ada Lane", "Buy"), rating("Jan Lee", "Sell")])
        batch = dict(universe="Test", date="2026-11-27", companies=[typical, unrated, mixed])
        result = compare(batch, order="forecast")
        self.assertAlmostEqual(result["rating_baseline"], 4 / 6)
        by = {r["symbol"]: r["forecast"] for r in result["ranked"]}
        self.assertAlmostEqual(by["T"]["target"], 108 + 0.25 * (4 - 4 * 4 / 6) / 8 * 28.5)
        self.assertAlmostEqual(by["M"]["target"], 108 - 0.25 * (2 * 4 / 6) / 6 * 28)
        self.assertEqual((by["U"]["target"], by["U"]["net"], by["U"]["adjustment_pp"]), (108, None, 0))

    def test_ratings_at_the_baseline_rate_keep_the_base_at_any_coverage(self):
        for names in (["Ada Lane"], ["Ada Lane", "Jane Doe", "Kim Fox", "Lee Park"]):
            with self.subTest(n=len(names)):
                f = rows(company("A", [rating(n, "Buy") for n in names]), baseline=1)[0]["forecast"]
                self.assertEqual((f["target"], f["adjustment_pp"], f["relative_net"]), (108, 0, 0))

    def test_thin_all_buy_coverage_is_not_pushed_down(self):
        f = rows(company("A", [rating("Ada Lane", "Buy")]), baseline=0.69)[0]["forecast"]
        self.assertGreater(f["adjustment_pp"], 0)
        self.assertAlmostEqual(f["target"], 108 + 0.25 * 0.31 / 5 * 28.5)

    def test_adjustment_is_capped_at_five_percent_of_close(self):
        wide = dict(company("W", [rating(f"Ana{n} Smith", "Buy") for n in "ABCDEFGHIJKL"]),
                    valuation={"bear": 50, "base": 108, "bull": 300})
        f = rows(wide)[0]["forecast"]
        self.assertEqual((f["target"], f["adjustment_pp"], f["capped"]), (113, 5, True))
        cut = dict(company("S", [rating(f"Ana{n} Smith", "Sell") for n in "ABCDEFGHIJKL"]),
                   valuation={"bear": 20, "base": 108, "bull": 120})
        f = rows(cut)[0]["forecast"]
        self.assertEqual((f["target"], f["adjustment_pp"], f["capped"]), (103, -5, True))


if __name__ == "__main__":
    unittest.main()
