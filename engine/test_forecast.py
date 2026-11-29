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


def rows(*companies, order="forecast"):
    batch = dict(universe="Test", date="2026-11-27", companies=companies)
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


if __name__ == "__main__":
    unittest.main()
