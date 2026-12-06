import unittest

from betbots.engine import grade_pick, summarize
from betbots.odds import in_range, no_vig, profit_per_unit, american_from_decimal


def P(market, side, price, line=None, league="NBA", units=2):
    return {"market": market, "side": side, "price": price, "line": line, "league": league, "units": units,
            "matchup": "Away @ Home"}


class Grading(unittest.TestCase):
    def g(self, p, home, away):
        grade_pick(p, home, away)
        return p["result"], p["pl"]

    def test_moneyline(self):
        self.assertEqual(self.g(P("ML", "home", -150), 100, 90), ("win", round(2 * 100 / 150, 3)))
        self.assertEqual(self.g(P("ML", "away", +250), 100, 90), ("loss", -2))
        self.assertEqual(self.g(P("ML", "away", +250), 90, 100), ("win", 5.0))

    def test_spread(self):
        self.assertEqual(self.g(P("SPREAD", "home", -110, -6.5), 100, 94)[0], "loss")
        self.assertEqual(self.g(P("SPREAD", "home", -110, -6.5), 101, 94)[0], "win")
        self.assertEqual(self.g(P("SPREAD", "away", -110, +3), 24, 21), ("push", 0.0))
        self.assertEqual(self.g(P("SPREAD", "away", -110, +3.5), 24, 21)[0], "win")

    def test_total(self):
        self.assertEqual(self.g(P("TOTAL", "over", -110, 220.5), 111, 110)[0], "win")
        self.assertEqual(self.g(P("TOTAL", "under", -110, 220.5), 111, 110)[0], "loss")
        self.assertEqual(self.g(P("TOTAL", "under", -110, 221), 111, 110)[0], "push")

    def test_soccer_three_way(self):
        self.assertEqual(self.g(P("ML", "home", +130, league="EPL"), 1, 1)[0], "loss")
        self.assertEqual(self.g(P("ML", "draw", +240, league="EPL"), 1, 1), ("win", 4.8))
        self.assertEqual(self.g(P("ML", "draw", +240, league="EPL"), 2, 1)[0], "loss")

    def test_rules(self):
        self.assertTrue(in_range(-175) and in_range(1000) and in_range(100))
        self.assertFalse(in_range(-176) or in_range(1001))
        self.assertAlmostEqual(sum(no_vig([-110, -110])), 1.0)
        self.assertAlmostEqual(profit_per_unit(-200), 0.5)
        self.assertEqual(american_from_decimal("2.50"), 150)
        self.assertEqual(american_from_decimal("1.50"), -200)

    def test_summary(self):
        ps = [dict(P("ML", "home", 100), result="win", pl=2.0), dict(P("ML", "home", 100), result="loss", pl=-2),
              dict(P("ML", "home", 100), result=None, pl=0.0)]
        s = summarize(ps)
        self.assertEqual((s["wins"], s["losses"], s["pending"], s["units"]), (1, 1, 1, 0.0))


if __name__ == "__main__":
    unittest.main()
