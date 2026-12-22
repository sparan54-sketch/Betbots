import re
from datetime import datetime, timezone
import unittest

from betbots import brain as B
from betbots import cartel, engine
from betbots.personas import BOTS

BOT = BOTS["cartel"]


def cand(i, league, market="ML", price=120, side="home", team=None, line=None, player=None, fair=0.5):
    from betbots.odds import implied, odds_bucket
    c = {"event_id": f"e{i}", "source": "espn", "league": league, "league_name": league, "start": "2026-12-22T01:00Z",
         "matchup": f"Away {i} @ Home {i}", "market": market, "side": side, "team": team or f"Home {i}",
         "pick": "x", "line": line, "open_line": None, "price": price, "open_price": None,
         "implied": round(implied(price), 4), "fair": fair, "raw_move": 0.0, "raw_rec": 0.0,
         "bucket": odds_bucket(price), "book": "bet365 NJ", "read_at": "2026-12-21T15:00:00+00:00",
         "source_url": "https://example.com/odds",
         "features": {"move": 0.0, "rec": 0.3, "dog": 1.0 if price > 0 else 0.0, "home": 1.0, "over": 0.0,
                      "long": 0.0, "sharp": 0.0}}
    if player:
        c.update(player=player, team=None, prop={"label": "rebounds", "stat": "REB", "group": None})
    return c


class CarteleTest(unittest.TestCase):
    def test_board_is_his_leagues_only_and_one_hockey_at_most(self):
        cands = [cand(i, lg, fair=0.5) for i, lg in enumerate(
            ["NFL", "LALIGA", "UCL", "NCAAW", "MLB", "NHL", "NHL", "NHL", "LIGAMX", "EPL", "NBA", "NCAAB", "NCAAF",
             "SERIEA"])]
        card = BOT.select(cands, B.new_brain(BOT.prior), [])
        leagues = [r["league"] for r in card]
        self.assertEqual(len(card), 5)
        self.assertTrue(set(leagues) <= set(cartel.LEAGUES))
        self.assertLessEqual(leagues.count("NHL"), 1)

    def test_soccer_then_nba_first(self):
        cands = [cand(1, "NCAAB"), cand(2, "EPL"), cand(3, "NBA"), cand(4, "NHL"), cand(5, "NCAAF"),
                 cand(6, "BUNDESLIGA")]
        card = BOT.select(cands, B.new_brain(BOT.prior), [])
        self.assertIn(card[0]["league"], ("EPL", "BUNDESLIGA"))
        self.assertEqual(card[1]["league"], "NBA")

    def test_loves_make_the_card_even_at_negative_ev(self):
        cands = [cand(i, "NCAAB", price=150, fair=0.5) for i in range(6)] + [cand(9, "NBA", price=-150, fair=0.5),
                                                                          cand(8, "SERIEA", price=-150, fair=0.5)]
        card = BOT.select(cands, B.new_brain(BOT.prior), [])
        self.assertEqual([r["league"] for r in card[:2]], ["SERIEA", "NBA"])
        self.assertEqual(len(card), 5)

    def test_ten_units_a_day(self):
        for stakes in ((1, 1, 1, 1, 1), (3, 2, 1, 1, 1), (3, 3, 3, 3, 3), (2, 1, 1)):
            out = cartel.ten_units([{"units": u} for u in stakes])
            self.assertEqual(sum(p["units"] for p in out), 10.0)
            self.assertTrue(all(p["units"] >= 0.5 and (p["units"] * 2).is_integer() for p in out))

    def test_spanish_picks(self):
        self.assertEqual(cartel.pick_es(cand(1, "NBA", team="Los Angeles Lakers")), "Los Angeles Lakers a ganar")
        self.assertEqual(cartel.pick_es(dict(cand(1, "NBA", "SPREAD", line=5.5, team="Lakers"))), "Lakers +5.5")
        self.assertEqual(cartel.pick_es(dict(cand(1, "EPL", "TOTAL", side="over", line=2.5))), "Más de 2.5 goles")
        self.assertEqual(cartel.pick_es(dict(cand(1, "EPL", side="draw"))), "Empate")
        self.assertEqual(cartel.pick_es(dict(cand(1, "NBA", "PROP", side="over", line=9.5, player="Josh Giddey"))),
                         "Josh Giddey: más de 9.5 rebotes")

    def test_no_english_in_his_writing(self):
        english = re.compile(r"\b(the|and|implied|no-vig|units?|my|to cash|per unit|fallback|record|play)\b", re.I)
        brain = B.new_brain(BOT.prior)
        for i, lg in enumerate(["EPL", "NBA", "NCAAB", "NHL", "LIGAMX", "NCAAF"] * 3):
            r = BOT.select([cand(i, lg)], brain, [])[0]
            text = BOT.reasoning(r, brain, f"t{i}")
            self.assertFalse(english.search(text), text)
        st = {"picks": [], "brain": brain}
        picks = [dict(r, units=2.0, reasoning="x") for r in BOT.select([cand(i, "NBA") for i in range(5)], brain, [])]
        post = engine.announcement(BOT, picks, st)
        self.assertIn("temporada", post)
        self.assertFalse(re.search(r"\b(season|for \d|Line read)\b", post), post)

    def test_other_bots_never_see_liga_mx(self):
        self.assertIn("LIGAMX", cartel.ONLY_HIS)
        self.assertTrue(getattr(BOT, "table", True))     # a seat at the CEO's round table

    def test_round_table_in_spanish_card_in_english(self):
        from betbots import ceo, roundtable as RT
        self.assertIn("cartel", RT.LINES)
        p = dict(cand(0, "NBA"), pick="Knicks a ganar", pick_en="Knicks ML", backers=None, result=None,
                 start="2099-01-01T00:00Z", fallback=False)
        pool = ceo.table_pool({"cartel": [p]}, datetime(2026, 12, 21, tzinfo=timezone.utc))
        self.assertEqual(pool[0]["pick"], "Knicks ML")
        line = RT.say("cartel", "pitch", "s", pick="Knicks a ganar", price="+100", pct="55%", who="Joey")
        self.assertFalse(re.search(r"\b(the|and|with|bet|pick)\b", line), line)


class SpanishLessonTest(unittest.TestCase):
    def test_lesson_after_grading_with_segments(self):
        """Regression: the Spanish lesson used a loop variable that later held a segment key (KeyError on Dec 21)."""
        import copy
        import json
        from pathlib import Path
        st = json.loads(Path(__file__).resolve().parent.parent.joinpath("docs/data/cartel.json").read_text())
        st = copy.deepcopy(st)
        ps = [p for p in st["picks"] if p.get("segments")][:3]
        self.assertTrue(ps)
        before = {"w": dict(st["brain"]["weights"]), "segs": {k: dict(v) for k, v in st["brain"]["segments"].items()}}
        for i, p in enumerate(ps):
            p.update(result="win" if i % 2 else "loss", pl=1.0 if i % 2 else -p["units"])
            B.learn(st["brain"], p)
        engine.reflect(BOT, st, ps, datetime(2026, 12, 22, 3, tzinfo=timezone.utc), before)
        text = st["brain"]["lessons"][-1]["text"]
        self.assertTrue(text.startswith(BOT.lesson_prefix), text)
