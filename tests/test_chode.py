import unittest
from datetime import datetime, timezone
from unittest import mock

from betbots import engine, pricing
from betbots import brain as B
from betbots.personas import BOTS

NOW = datetime(2026, 12, 7, 15, 0, tzinfo=timezone.utc)
CHODE = BOTS["chode"]


def cand(eid, league="NBA", market="ML", side="home", price=-110, fair=0.5, team=None, line=None,
         matchup="Away Team @ Home Team", move=0.0, sharp=0.0, public=None):
    team = team if team is not None else ({"home": "Home Team", "away": "Away Team"}.get(side))
    pick = f"{team} ML" if market == "ML" else f"{team} {line:+g}" if market == "SPREAD" else \
        f"{'Over' if side == 'over' else 'Under'} {line:g}"
    c = {"event_id": str(eid), "source": "espn", "league": league, "league_name": league, "start": "2026-12-07T23:00Z",
         "matchup": matchup, "market": market, "side": side, "team": team if market != "TOTAL" else None, "pick": pick,
         "line": line, "open_line": line, "price": price, "open_price": price, "implied": 0.5, "fair": fair,
         "raw_move": move, "raw_rec": 0.0, "bucket": "x",
         "features": {"move": move * 10, "rec": 0.0, "dog": 1.0 if price > 0 else 0.0,
                      "home": 1.0 if side == "home" else -1.0 if side == "away" else 0.0,
                      "over": 1.0 if side == "over" else -1.0 if side == "under" else 0.0,
                      "long": 1.0 if price >= 300 else 0.0, "sharp": sharp},
         "book": "bet365 NJ", "source_name": "Action Network", "source_url": "u", "fetched_from": "u",
         "read_at": "2026-12-07T12:00:00+00:00", "books_checked": []}
    if public:
        c["public"] = {"tickets": public[0], "money": public[1]}
        if len(public) > 2:
            c["public"]["other"] = {"tickets": 100 - public[0], "money": public[2]}
    return c


def brain():
    return B.new_brain(CHODE.prior)


def rows(cands):
    return CHODE.evaluate(cands, brain())


class Specials(unittest.TestCase):
    def test_scummer_only_on_eagles_games_and_always_against_them(self):
        eagles = "Philadelphia Eagles @ Dallas Cowboys"
        rs = rows([cand(1, "NFL", side="away", team="Philadelphia Eagles", matchup=eagles, price=-120, fair=0.55),
                   cand(1, "NFL", side="home", team="Dallas Cowboys", matchup=eagles, price=100, fair=0.45),
                   cand(2, "NFL", side="home")])
        r = CHODE.scummer(rs, set())
        self.assertEqual((r["event_id"], r["team"]), ("1", "Dallas Cowboys"))
        self.assertIsNone(CHODE.scummer(rows([cand(2, "NFL"), cand(3, "NBA")]), set()))

    def test_scummer_eagles_first_then_any_other_philly_team(self):
        eagles, sixers = "Philadelphia Eagles @ Dallas Cowboys", "Boston Celtics @ Philadelphia 76ers"
        flyers = "Philadelphia Flyers @ New York Rangers"
        both = rows([cand(1, "NFL", side="home", team="Dallas Cowboys", matchup=eagles, price=100, fair=0.45),
                     cand(2, "NBA", side="away", team="Boston Celtics", matchup=sixers, price=-150, fair=0.62)])
        self.assertEqual(CHODE.scummer(both, set())["event_id"], "1")            # the Birds always win the spot
        r = CHODE.scummer(rows([cand(2, "NBA", side="away", team="Boston Celtics", matchup=sixers, price=-150, fair=0.62),
                                cand(2, "NBA", side="home", team="Philadelphia 76ers", matchup=sixers, price=130, fair=0.4),
                                cand(3, "NHL", side="home", team="New York Rangers", matchup=flyers, price=-120, fair=0.56)]), set())
        self.assertIn((r["event_id"], r["philly"]), (("2", "Philadelphia 76ers"), ("3", "Philadelphia Flyers")))
        self.assertNotIn("Philadelphia", r["team"])                               # always against Philly

    def test_home_dog_is_a_real_home_underdog_from_the_big_four(self):
        rs = rows([cand(1, "NBA", side="home", price=105, fair=0.49),          # pick'em: not a dog
                   cand(2, "NCAAB", side="home", price=180, fair=0.35),        # not a big-four league
                   cand(3, "NHL", side="away", price=160, fair=0.38),          # road dog
                   cand(4, "NHL", market="SPREAD", side="home", price=-110, line=1.5),
                   cand(5, "NBA", side="home", price=170, fair=0.36)])
        self.assertIn(CHODE.home_dog(rs, set())["event_id"], ("4", "5"))
        self.assertIsNone(CHODE.home_dog(rows([cand(1, "NBA", side="home", price=105, fair=0.49)]), set()))

    def test_public_fade_needs_over_75_percent_of_the_money_on_the_other_side(self):
        rs = rows([cand(1, public=(35, 30, 70)), cand(2, public=(20, 18, 82)), cand(3, public=(10, 9, 91)), cand(4)])
        self.assertEqual(CHODE.public_fade(rs, set())["event_id"], "3")   # most lopsided money first
        self.assertIsNone(CHODE.public_fade(rows([cand(1, public=(10, 25, 75))]), set()))  # 75% isn't over 75
        self.assertIsNone(CHODE.public_fade(rows([cand(1, public=(5, 30, 70))]), set()))   # tickets don't count

    def test_public_fade_is_spreads_or_moneylines_up_to_plus_200(self):
        total = cand(1, market="TOTAL", side="under", line=2.5, price=110, public=(8, 7, 93))
        long_ml = cand(2, price=250, public=(8, 7, 93))
        self.assertIsNone(CHODE.public_fade(rows([total, long_ml]), set()))
        ok_ml = cand(3, price=200, public=(15, 12, 88))
        spread = cand(4, market="SPREAD", line=6.5, price=-110, public=(20, 20))   # two-way: 80% on the other side
        rs = rows([total, long_ml, ok_ml, spread])
        self.assertEqual(CHODE.public_fade(rs, set())["event_id"], "3")
        self.assertEqual(CHODE.public_fade(rs, {"3"})["event_id"], "4")
        self.assertIsNone(CHODE.public_fade(rows([cand(5, price=150, public=(20, 20))]), set()))  # ML needs the other side's split

    def test_kok_fade_takes_the_exact_opposite_of_his_worst_pick(self):
        kok = [dict(cand(1, side="away", price=150, fair=0.40), id="kok-1", units=1),
               dict(cand(2, side="away", price=400, fair=0.15, move=-0.05), id="kok-2", units=1)]
        rs = rows([cand(1, side="home", price=-170, fair=0.60), cand(2, side="home", price=-160, fair=0.6),
                   cand(2, market="SPREAD", side="home", price=-110, line=-7.5)])
        f = CHODE.kok_fade(rs, kok, brain(), set())
        self.assertEqual(f["faded"]["id"], "kok-2")         # the +400 with the line moving away is his worst
        self.assertEqual((f["event_id"], f["side"]), ("2", "home"))
        self.assertTrue(f["faded"]["exact"])

    def test_kok_fade_out_of_range_uses_the_same_game_in_range(self):
        kok = [dict(cand(1, side="away", price=300, fair=0.24), id="kok-1", units=1)]
        rs = rows([cand(1, market="SPREAD", side="home", price=-110, line=-7.5)])   # home ML would be -400
        f = CHODE.kok_fade(rs, kok, brain(), set())
        self.assertEqual((f["market"], f["side"]), ("SPREAD", "home"))
        self.assertFalse(f["faded"]["exact"])

    def test_sharp_score(self):
        self.assertGreater(pricing.sharp_score({"tickets": 30, "money": 60}, 0.02), 1.5)   # money + reverse move
        self.assertLess(pricing.sharp_score({"tickets": 80, "money": 60}, -0.02), 0)
        self.assertEqual(pricing.sharp_score(None, 0.0), 0.0)


class Card(unittest.TestCase):
    def test_football_first_then_sharp(self):
        rs = [cand(i, "NBA", side="home", price=-105, fair=0.52, move=0.03, sharp=1) for i in range(6)] + \
             [cand(10 + i, "NFL", side="home", price=-105, fair=0.51, move=0.01) for i in range(2)]
        picks = CHODE.select(rs, brain(), [])
        regular = [p for p in picks if p["tag"] in ("football", "sharp")]
        self.assertEqual([p["league"] for p in regular[:2]], ["NFL", "NFL"])
        self.assertTrue(all(p["tag"] == "sharp" for p in regular[2:]))

    def test_cut_keeps_specials(self):
        ranked = [{"event_id": i, "tag": t} for i, t in enumerate(["home dog", "sharp", "sharp", "public fade", "football"])]
        self.assertEqual([r["event_id"] for r in CHODE.cut(ranked, 3)], [0, 3, 1])

    def test_four_way_equal_cards_with_kok_fade(self):
        from tests.test_equal_cards import row
        ranked = {"joey": [row(i) for i in range(6)], "kok": [row(100 + i) for i in range(5)],
                  "chode": [dict(row(300 + i), tag="sharp") for i in range(6)]}
        states = {s: {"picks": [], "brain": B.new_brain(BOTS[s].prior)} for s in ("joey", "kok", "chode")}
        fade = dict(row(100), event_id="100", tag=None, side="away", score=1.0)
        with mock.patch.object(engine, "choose", side_effect=lambda bot, st, g, *a: ranked[bot.slug]), \
                mock.patch.object(CHODE, "kok_fade", return_value=fade), \
                mock.patch.object(type(CHODE).__mro__[1], "reasoning", return_value="r"), \
                mock.patch.object(type(CHODE), "reasoning", return_value="r"):
            cards = engine.make_cards(states, [], NOW)
        self.assertEqual([len(cards[s]) for s in ("joey", "kok", "chode")], [5, 5, 5])
        self.assertEqual(cards["chode"][0]["tag"], "kok fade")
        self.assertIn("Play: Kok Fade", cards["chode"][0]["segments"])

    def test_late_joiner_matches_cards_already_posted(self):
        from tests.test_equal_cards import row
        states = {"chode": {"picks": [], "brain": brain()}}
        posted = {"joey": [row(i) for i in range(4)], "kok": [dict(row(100 + i), id=f"k{i}") for i in range(4)]}
        with mock.patch.object(engine, "choose", return_value=[dict(row(300 + i), tag="sharp") for i in range(7)]), \
                mock.patch.object(CHODE, "kok_fade", return_value=None), \
                mock.patch.object(type(CHODE), "reasoning", return_value="r"):
            cards = engine.make_cards(states, [], NOW, existing=posted)
        self.assertEqual(len(cards["chode"]), 5)   # 5 each, whatever the others posted

    def test_other_bots_ignore_the_sharp_signal(self):
        c = cand(1, sharp=2.0)
        joey = B.new_brain(BOTS["joey"].prior)
        self.assertAlmostEqual(B.model_prob(joey, c), B.model_prob(joey, dict(c, features={**c["features"], "sharp": 0})))
        self.assertGreater(B.model_prob(brain(), c), B.model_prob(brain(), dict(c, features={**c["features"], "sharp": 0})))


class KokPosts(unittest.TestCase):
    def test_kok_never_labels_fallback_picks_but_marty_still_does(self):
        kok, marty = BOTS["kok"], BOTS["marty"]
        r = dict(rows([cand(1, "NHL")])[0], fallback=True)
        p = dict(r, units=1, reasoning=kok.reasoning(r, B.new_brain(kok.prior), "s"))
        self.assertNotIn("allback", p["reasoning"])
        post = engine.announcement(kok, [p], {"picks": []})
        self.assertNotIn("allback", post)
        self.assertIn("[fallback]", engine.announcement(marty, [p], {"picks": []}))
        self.assertTrue(p["fallback"])          # still tracked in the data


if __name__ == "__main__":
    unittest.main()
