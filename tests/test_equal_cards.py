import unittest
from datetime import datetime, timezone
from unittest import mock

from betbots import engine


def row(i):
    return {"event_id": str(i), "source": "espn", "league": "NBA", "league_name": "NBA", "start": "2026-12-06T23:00Z",
            "matchup": "A @ B", "market": "ML", "side": "home", "team": "B", "pick": "B ML", "line": None,
            "open_line": None, "price": 150, "open_price": 150, "implied": 0.4, "fair": 0.4, "prob": 0.45,
            "ev": 0.1, "units": 2, "signal": "record edge", "bucket": "short dog (+100 to +199)",
            "features": {"move": 0, "rec": 0, "dog": 1, "home": 1, "over": 0, "long": 0}, "forced": False,
            "seg_mult": 1, "book": "bet365 NJ", "source_name": "Action Network", "source_url": "u",
            "fetched_from": "u", "read_at": "2026-12-06T15:00:00+00:00", "books_checked": []}


class EqualCards(unittest.TestCase):
    def test_every_card_is_five_best_first(self):
        """RULE (Dec 24, 2026): exactly 5 each. A long list is cut to its best 5; a short one is topped up from the
        slate (here there's no slate, so Kok stays at the 4 he has)."""
        ranked = {"joey": [row(i) for i in range(7)], "kok": [row(100 + i) for i in range(4)]}
        states = {s: {"picks": [], "brain": {}} for s in ("joey", "kok")}
        with mock.patch.object(engine, "choose", side_effect=lambda bot, st, g, *a: ranked[bot.slug]), \
                mock.patch.object(engine.BOTS["joey"], "reasoning", return_value="r"), \
                mock.patch.object(engine.BOTS["kok"], "reasoning", return_value="r"):
            cards = engine.make_cards(states, [], datetime.now(timezone.utc))
        self.assertEqual(len(cards["joey"]), 5)
        self.assertEqual(len(cards["kok"]), 4)
        self.assertEqual([p["event_id"] for p in cards["joey"]], ["0", "1", "2", "3", "4"])
        self.assertTrue(states["joey"]["_equalized"])

    def test_clash_rules(self):
        a = dict(row(1), market="SPREAD", team="A", side="home")
        self.assertTrue(engine.clash(a, dict(a, team="B", side="away")))           # both teams of one game
        self.assertFalse(engine.clash(a, dict(a, market="ML")))                    # same team, another market
        self.assertTrue(engine.clash(a, dict(a, market="ML", team="B")))           # the other team's moneyline
        self.assertFalse(engine.clash(a, dict(a, market="TOTAL", team=None)))      # a side and its total
        t = dict(a, market="TOTAL", team=None, side="over")
        self.assertTrue(engine.clash(t, dict(t, side="under")))                    # both sides of a total
        p = dict(a, market="PROP", player="X")
        self.assertTrue(engine.clash(p, dict(p, side="under")))
        self.assertFalse(engine.clash(p, dict(p, player="Y")))
        self.assertFalse(engine.clash(a, dict(a, event_id="other", team="B")))


if __name__ == "__main__":
    unittest.main()
