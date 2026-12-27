"""The Little Angry Bot: 5 picks, 1u each, crayon spelling, and only two reasons ever."""
import re
import unittest

from betbots import angry
from betbots.personas import BOTS

BOT = BOTS["angry"]


def cand(i, team, side="home", market="ML", player=None, line=None):
    return {"event_id": str(i), "source": "espn", "league": "NBA", "league_name": "NBA", "start": "2026-12-25T17:00Z",
            "matchup": f"A{i} @ {team}", "market": market, "side": side, "team": team, "player": player,
            "pick": f"{team} ML", "line": line, "open_line": None, "price": -110, "open_price": None, "implied": .52,
            "fair": .5, "raw_move": 0.0, "raw_rec": 0.0, "bucket": "fav", "book": "DraftKings",
            "features": {"move": 0, "rec": 0, "dog": 0, "home": 1, "over": 0, "long": 0}}


class Angry(unittest.TestCase):
    def test_five_picks_one_unit_each_in_crayon(self):
        teams = ["Boston Celtics", "Dallas Cowboys", "Denver Nuggets", "Los Angeles Lakers", "Miami Heat",
                 "Utah Jazz", "Orlando Magic"]
        picks = BOT.select([cand(i, t) for i, t in enumerate(teams)], {"weights": BOT.prior, "segments": {}}, [])
        self.assertEqual(len(picks), 5)
        self.assertEqual({p["units"] for p in picks}, {1.0})
        self.assertTrue(all(p["scribble"] and p["doodle"] for p in picks))
        self.assertEqual(BOT.table_from, "2026-12-27")    # a seat at the CEO's round table from Dec 27

    def test_only_two_reasons(self):
        self.assertEqual({BOT.reasoning({}, {}, str(i)) for i in range(200)}, {"Poopy head", "Roy Williams"})

    def test_crayon_keeps_the_numbers(self):
        for t in ("Minnesota Timberwolves -6.5", "Stephon Castle Over 6.5 rebounds", "Over 226.5"):
            s = angry.scribble(t, t)
            self.assertEqual(re.findall(r"\d+", s), re.findall(r"\d+", t))
            self.assertNotEqual(s, t)
            self.assertEqual(s, angry.scribble(t, t))     # the same every time it's drawn


    def test_table_seat_and_no_longshot_selling(self):
        from betbots import roundtable as RT
        self.assertIn("angry", RT.TEMPER)
        long = dict(cand(1, "Dallas Cowboys"), price=+1360, implied=.068, fair=.065)
        row = BOT.evaluate([long], {"weights": BOT.prior, "segments": {}})[0]
        self.assertLessEqual(row["prob"], .065 * 1.35 + 1e-9)   # he can want it, but he can't make it a good bet
        line = RT.say("angry", "pitch", "s", pick="x", price="+1360", pct="9%")
        self.assertTrue("Poopy head" in line or "Roy Williams" in line or "poopy head" in line or "WANT" in line or "favrit" in line)


if __name__ == "__main__":
    unittest.main()
