"""Joey's alt prop trial: the +200 rung, two a day for 10u, the main line graded alongside, the exit rule."""
import unittest
from unittest import mock

from betbots import altlines, altprops, joeyprops, engine
from betbots import brain as B
from betbots.personas import BOTS
from test_joey_prop import NOW, evs, game, odds

JOEY = BOTS["joey"]


def ladder(rungs):
    """rungs: (market, player, point, price) -> one book's alt ladder (overs only, like the real ones)."""
    mk = {}
    for market, player, pt, price in rungs:
        mk.setdefault(market + "_alternate", []).append({"name": "Over", "description": player, "point": pt,
                                                         "price": price})
    return {"url": "https://api.the-odds-api.com/alt", "read_at": "2026-12-15T14:00:00+00:00",
            "bookmakers": [{"title": "FanDuel", "markets": [{"key": k, "outcomes": v} for k, v in mk.items()]}]}


def card_pick(eid, name):
    return {"event_id": str(eid), "pick": name, "market": "SPREAD", "league": "NBA", "price": -110, "side": "home",
            "units": 1}


LADDERS = [("player_points", "Coin Flip", 24.5, 150), ("player_points", "Coin Flip", 26.5, 230),
           ("player_points", "Coin Flip", 28.5, 400), ("player_rebounds", "Glass Man", 12.5, 260),
           ("player_rebounds", "Glass Man", 13.5, 380)]


class Trial(unittest.TestCase):
    def setUp(self):
        games = [game(2, hour=20), game(3, hour=21)]
        board = {"oa2": odds([("player_points", "Coin Flip", 20.5, -110, -110)]),
                 "oa3": odds([("player_rebounds", "Glass Man", 9.5, -120, -105)])}
        self.cands, _ = joeyprops.candidates(games, now=NOW, list_events=evs, fetch=lambda lg, e: board[e])
        self.st = {"picks": [], "brain": B.new_brain(JOEY.prior)}
        self.card = [card_pick(10, "A -3"), card_pick(11, "B +4"), card_pick(12, "C -1"), card_pick(13, "D +2")]

    def test_first_rung_at_plus_200(self):
        row = next(c for c in self.cands if c["player"] == "Coin Flip" and c["side"] == "over")
        rung = altprops.find_rung(row, ladder(LADDERS))
        self.assertEqual((rung["point"], rung["price"]), (26.5, 230))       # not +150 (too short), not 28.5 (further)
        under = next(c for c in self.cands if c["player"] == "Coin Flip" and c["side"] == "under")
        self.assertIsNone(altprops.find_rung(under, ladder(LADDERS)))        # no under ladder posted

    def test_two_a_day_for_ten_units_in_place_of_his_two_worst_game_picks(self):
        reads = []
        out, note = altprops.apply(JOEY, self.st, self.card, self.cands, NOW, "2026-12-15",
                                   ladder=lambda lg, eid, mk: reads.append(mk) or ladder(LADDERS))
        self.assertIsNone(note)
        self.assertEqual(len(out), 4)                                        # card size unchanged
        self.assertEqual([p["pick"] for p in out[:2]], ["A -3", "B +4"])     # the two lowest-ranked game picks went
        alts = [p for p in out if p.get("alt_prop")]
        self.assertEqual(sorted(p["pick"] for p in alts),
                         ["Coin Flip Over 26.5 points", "Glass Man Over 12.5 rebounds"])
        self.assertEqual([p["units"] for p in alts], [5.0, 5.0])
        self.assertEqual(sum(p["units"] for p in alts), altprops.DAILY_RISK)
        cf = next(p for p in alts if p["player"] == "Coin Flip")
        self.assertEqual((cf["alt_prop"]["original"]["pick"], cf["alt_prop"]["original"]["line"]),
                         ("Coin Flip Over 20.5 points", 20.5))
        self.assertEqual(self.st["alt_prop_trial"]["started"], "2026-12-15")
        self.assertLess(cf["prob"], 0.40)                                 # rated at +230, not at the main line
        self.assertLess(cf["prob"], cf["alt_prop"]["original"]["prob"])
        self.assertEqual(sorted(p["alt_prop"]["rank"] for p in alts), [1, 2])   # his two favorites, in his order

    def test_one_rung_gets_all_ten_units_and_none_skips_the_day(self):
        only = [r for r in LADDERS if r[1] == "Glass Man"]
        out, _ = altprops.apply(JOEY, self.st, self.card, self.cands, NOW, "2026-12-15",
                                ladder=lambda lg, eid, mk: ladder(only))
        alts = [p for p in out if p.get("alt_prop")]
        self.assertEqual([(p["pick"], p["units"]) for p in alts], [("Glass Man Over 12.5 rebounds", 10.0)])
        self.assertEqual(len(out), 4)
        out, note = altprops.apply(JOEY, self.st, self.card, self.cands, NOW, "2026-12-16",
                                   ladder=lambda lg, eid, mk: ladder([]))
        self.assertEqual(out, self.card)
        self.assertIn("No alt props today", note)
        self.assertEqual(self.st["alt_prop_trial"]["skipped"][-1]["date"], "2026-12-16")

    def test_a_failed_event_lookup_never_sinks_the_card(self):
        for c in self.cands:
            c["source_url"] = "https://api.the-odds-api.com/no-event-id"     # so the event has to be looked up
        with mock.patch.object(altlines, "events", side_effect=OSError("odds service down")):
            out, note = altprops.apply(JOEY, self.st, self.card, self.cands, NOW, "2026-12-15",
                                       ladder=lambda lg, eid, mk: ladder(LADDERS))
        self.assertEqual(out, self.card)
        self.assertIn("No alt props today", note)

    def test_main_line_graded_alongside_and_exit_rule(self):
        out, _ = altprops.apply(JOEY, self.st, self.card, self.cands, NOW, "2026-12-15",
                                ladder=lambda lg, eid, mk: ladder(LADDERS))
        cf = next(p for p in out if p.get("player") == "Coin Flip")
        box = {"header": {"competitions": [{"status": {"type": {"name": "STATUS_FINAL", "completed": True}}}]},
               "boxscore": {"players": [{"statistics": [{"labels": ["PTS", "REB", "AST"], "athletes": [
                   {"athlete": {"displayName": "Coin Flip"}, "stats": ["23", "4", "5"]}]}]}]}}
        r = joeyprops.settle(cf, box)
        r["shadow"] = joeyprops.settle(altprops.shadow(cf), box)
        self.assertEqual((r["outcome"], r["shadow"]["outcome"]), ("loss", "win"))   # 23 pts: under 26.5, over 20.5
        p = dict(cf, id="x1", date="2026-12-15", result=None, pl=0.0)
        engine.settle_direct(p, r)
        sh = altprops.shadow(p)
        engine.settle_direct(sh, r["shadow"])
        p["alt_prop"]["original"].update(result=sh["result"], pl=sh["pl"])
        self.assertEqual(p["pl"], -5.0)
        self.assertAlmostEqual(p["alt_prop"]["original"]["pl"], 5 * 100 / 110, places=2)
        st = {"picks": [dict(p, id=f"x{i}") for i in range(20)], "brain": self.st["brain"]}
        t = altprops.tracker(st, "2026-12-20")
        self.assertEqual(t["graded"], 20)
        self.assertEqual(t["status"], "ended")                      # 20 graded and the main lines are ahead
        self.assertIn("graded alt props", t["ended_why"])


if __name__ == "__main__":
    unittest.main()


class SpreadCardTest(unittest.TestCase):
    def test_two_alt_props_stay_at_five_each(self):
        from betbots.altprops import spread_card, KEY
        card = [{"pick": "a", "units": 2.0}, {"pick": "b", "units": 1.0}, {"pick": "c", "units": 1.0},
                {"pick": "x", "units": 5.0, KEY: {}}, {"pick": "y", "units": 5.0, KEY: {}}]
        self.assertEqual(spread_card(card, "2026-12-21"), card)          # 14u: already over 10u

    def test_short_card_topped_up_to_ten(self):
        from betbots.altprops import spread_card, KEY
        one = [{"pick": c, "units": u} for c, u in zip("abcd", (1.0, 1.0, 1.0, 1.0))] + [{"pick": "x", "units": 5.0, KEY: {}}]
        out = spread_card(one, "2026-12-21")
        self.assertEqual(sum(p["units"] for p in out), 10.0)
        self.assertEqual(out[-1]["units"], 5.0)                          # the alt prop stays at 5u
        none = [{"pick": c, "units": u} for c, u in zip("abcde", (2.0, 2.0, 1.0, 1.0, 1.0))]
        out = spread_card(none, "2026-12-22")
        self.assertEqual(sum(p["units"] for p in out), 10.0)
        self.assertTrue(all((p["units"] * 2).is_integer() for p in out))
        self.assertGreater(out[0]["units"], out[4]["units"])            # his own sizing still shows

    def test_earlier_cards_untouched(self):
        from betbots.altprops import spread_card
        card = [{"pick": "a", "units": 2.0}, {"pick": "b", "units": 1.0}]
        self.assertEqual(spread_card(card, "2026-12-20"), card)


class AltUnitsTest(unittest.TestCase):
    def _st(self, results, orig=0.0):
        from betbots.altprops import KEY, TRIAL
        picks = [{KEY: {"original": {}}, "units": 5.0, "result": r, "pl": 10.0 if r == "win" else -5.0} for r in results]
        alt = sum(p["pl"] for p in picks)
        return {"picks": picks, TRIAL: {"alt": {"units": alt}, "original": {"units": orig}}}

    def test_holds_at_five_until_he_has_a_read(self):
        from betbots.altprops import alt_units
        self.assertEqual(alt_units(self._st(["loss"] * 4))[0], 5.0)

    def test_learning_moves_the_stake(self):
        from betbots.altprops import alt_units
        self.assertEqual(alt_units(self._st(["win", "win", "loss", "loss", "loss"]))[0], 5.0)    # +20% ROI
        self.assertEqual(alt_units(self._st(["win"] + ["loss"] * 5, orig=-99))[0], 2.0)          # -33% ROI
        self.assertEqual(alt_units(self._st(["win"] + ["loss"] * 5))[0], 1.0)                    # and main lines ahead
        self.assertEqual(alt_units(self._st(["loss"] * 6, orig=-99))[0], 1.0)
        self.assertEqual(alt_units(self._st(["win", "win", "loss", "loss", "loss"], orig=99))[0], 4.0)  # main lines ahead
