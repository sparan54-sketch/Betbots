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
    def test_both_bots_cut_to_smaller_count_keeping_best(self):
        ranked = {"joey": [row(i) for i in range(7)], "kok": [row(100 + i) for i in range(4)]}
        states = {s: {"picks": [], "brain": {}} for s in ("joey", "kok")}
        with mock.patch.object(engine, "choose", side_effect=lambda bot, st, g, *a: ranked[bot.slug]), \
                mock.patch.object(engine.BOTS["joey"], "reasoning", return_value="r"), \
                mock.patch.object(engine.BOTS["kok"], "reasoning", return_value="r"):
            cards = engine.make_cards(states, [], datetime.now(timezone.utc))
        self.assertEqual(len(cards["joey"]), 4)
        self.assertEqual(len(cards["kok"]), 4)
        self.assertEqual([p["event_id"] for p in cards["joey"]], ["0", "1", "2", "3"])
        self.assertTrue(states["joey"]["_equalized"])


if __name__ == "__main__":
    unittest.main()
