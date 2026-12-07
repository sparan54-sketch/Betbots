"""Kok Gobler Bot: -250..+250 range, NCAAW -> NHL shots props -> other sports, prop pricing and grading."""
import os
import unittest
from datetime import datetime, timezone
from unittest import mock

from betbots import brain as B
from betbots import engine, pricing, props
from betbots.odds import in_range, odds_bucket
from betbots.personas import BOTS
from tests.test_chode import cand
from tests.test_pricing import cand as pcand, q

NOW = datetime(2026, 12, 8, 16, 0, tzinfo=timezone.utc)
KOK = BOTS["kok"]


def outcome(side, player, point, price):
    return {"name": side, "description": player, "point": point, "price": price}


def book(title, *outs):
    return {"key": title.lower(), "title": title, "markets": [{"key": "player_shots_on_goal", "outcomes": list(outs)}]}


def odds(*books, eid="ev1"):
    return {"url": f"https://api.the-odds-api.com/v4/sports/icehockey_nhl/events/{eid}/odds?regions=us",
            "read_at": "2026-12-08T15:00:00+00:00", "bookmakers": list(books)}


def nhl_game(i, away="Colorado Avalanche", home="Dallas Stars"):
    return {"event_id": f"nhl{i}", "source": "espn", "league": "NHL", "league_name": "NHL",
            "start": "2026-12-09T01:00Z", "away": {"name": away}, "home": {"name": home}}


def api_event(i, away="Colorado Avalanche", home="Dallas Stars"):
    return {"id": f"ev{i}", "commence_time": "2026-12-09T01:00:00Z", "away_team": away, "home_team": home}


def shots_row(i, player, side="over", price=-115, fair=0.5):
    return dict(cand(f"nhl{i}", "NHL", price=price, fair=fair), market="SHOTS", side=side, team=None, player=player,
                pick=props.pick_text(player, side, 2.5), line=2.5, open_line=None, open_price=None,
                features={"move": 0.0, "rec": 0.0, "dog": 0.0, "home": 0.0, "over": 1.0 if side == "over" else -1.0,
                          "long": 0.0, "sharp": 0.0}, source_name="The Odds API")


# ------------------------------------------------------------------ 1. odds range
class KokRange(unittest.TestCase):
    def test_ranges_per_bot(self):
        self.assertEqual(KOK.odds_range, (-250, 250))
        for s in ("joey", "marty", "chode"):
            self.assertEqual(BOTS[s].odds_range, (-175, 1000), s)

    def test_in_range_bounds(self):
        self.assertTrue(in_range(-250, -250, 250) and in_range(250, -250, 250))
        self.assertFalse(in_range(-251, -250, 250) or in_range(251, -250, 250) or in_range(-99, -250, 250))
        self.assertTrue(in_range(-175) and in_range(1000))      # the default is unchanged
        self.assertFalse(in_range(-176) or in_range(1001))
        self.assertEqual(odds_bucket(-220), "heavy fav (-250 to -176)")
        self.assertEqual(odds_bucket(-160), "big fav (-175 to -150)")

    def test_verify_uses_the_recorded_price_and_the_bot_range(self):
        kok = KOK.odds_range
        v, _ = pricing.verify(pcand(), [q("bet365 NJ", -220)], *kok)
        self.assertEqual(v["price"], -220)                                   # Kok can lay -220
        self.assertEqual(pricing.verify(pcand(), [q("bet365 NJ", -220)])[1], "recorded price outside -175..+1000")
        self.assertEqual(pricing.verify(pcand(), [q("bet365 NJ", 300)], *kok)[1], "recorded price outside -250..+250")
        self.assertIsNotNone(pricing.verify(pcand(), [q("bet365 NJ", 300)])[0])  # Joey, Marty, Chode still can
        # bet365 is chosen first, then range-checked: an out-of-range bet365 price drops the play for Kok
        self.assertEqual(pricing.verify(pcand(), [q("bet365 NJ", 260), q("FanDuel NJ", 240)], *kok)[1],
                         "recorded price outside -250..+250")

    def test_choose_passes_each_bot_its_range(self):
        seen = {}

        def vc(games, taken, lo, hi):
            return [], {}
        for s in ("joey", "kok", "marty", "chode"):
            with mock.patch.object(engine, "verified_candidates", side_effect=vc) as m, \
                    mock.patch.object(props, "candidates", return_value=([], {}, None)):
                engine.choose(BOTS[s], {"picks": [], "brain": B.new_brain(BOTS[s].prior)}, [])
            seen[s] = m.call_args[0][2:]
        self.assertEqual(seen, {"joey": (-175, 1000), "kok": (-250, 250), "marty": (-175, 1000),
                                "chode": (-175, 1000)})

    def test_feature_screen_uses_the_range(self):
        from betbots.features import candidates
        mk = {("ML", "home"): {"price": -220, "open_price": -220, "line": None, "open_line": None},
              ("ML", "away"): {"price": 180, "open_price": 180, "line": None, "open_line": None}}
        g = dict(nhl_game(1), family="hockey", markets=mk, away={"name": "A", "record": None},
                 home={"name": "B", "record": None})
        self.assertEqual({c["price"] for c in candidates(g)}, {180})
        self.assertEqual({c["price"] for c in candidates(g, *KOK.odds_range)}, {-220, 180})


# ------------------------------------------------------------------ 2. fallback order
class FallbackOrder(unittest.TestCase):
    def brain(self):
        return B.new_brain(KOK.prior)

    def test_ncaaw_then_shots_then_other(self):
        cands = [cand(f"w{i}", "NCAAW", price=150, fair=0.42) for i in range(2)] + \
                [shots_row(i, f"Skater {i}") for i in range(2)] + \
                [cand(f"n{i}", "NBA", price=150, fair=0.6) for i in range(6)]   # NBA scores best, still ranks last
        picks = KOK.select(cands, self.brain(), [])
        self.assertEqual([p["league"] for p in picks], ["NCAAW", "NCAAW", "NHL", "NHL", "NBA"])
        self.assertEqual([p["market"] for p in picks][2:4], ["SHOTS", "SHOTS"])
        self.assertEqual([p["fallback"] for p in picks], [False, False, True, True, True])

    def test_shots_fill_before_any_other_sport(self):
        cands = [cand(f"w{i}", "NCAAW", price=150, fair=0.42) for i in range(3)] + \
                [shots_row(i, f"Skater {i}") for i in range(4)] + [cand(f"n{i}", "NBA", fair=0.6) for i in range(6)]
        picks = KOK.select(cands, self.brain(), [])
        self.assertEqual([p["market"] for p in picks], ["ML"] * 3 + ["SHOTS"] * 2)

    def test_no_fallback_when_ncaaw_has_five(self):
        cands = [cand(f"w{i}", "NCAAW", price=150, fair=0.42) for i in range(5)] + \
                [shots_row(i, f"Skater {i}", fair=0.7) for i in range(4)]
        picks = KOK.select(cands, self.brain(), [])
        self.assertTrue(picks and all(p["league"] == "NCAAW" for p in picks))

    def test_one_prop_per_game(self):
        cands = [shots_row(1, "Cale Makar"), shots_row(1, "Nathan MacKinnon"), shots_row(1, "Cale Makar", "under"),
                 shots_row(2, "Jason Robertson")]
        picks = KOK.select(cands, self.brain(), [])
        shots = [p for p in picks if p["market"] == "SHOTS"]
        self.assertEqual(len(shots), 2)
        self.assertEqual(len({p["event_id"] for p in shots}), 2)

    def test_props_priced_only_when_ncaaw_is_short(self):
        nc = [dict(cand(f"w{i}", "NCAAW"), event_id=f"w{i}") for i in range(5)]
        st = {"picks": [], "brain": self.brain()}
        with mock.patch.object(engine, "verified_candidates", return_value=(nc, {})), \
                mock.patch.object(props, "candidates", return_value=([], {}, None)) as m:
            engine.choose(KOK, st, [])
            self.assertFalse(m.called)                                   # 5 NCAAW plays: no prop calls at all
        with mock.patch.object(engine, "verified_candidates", return_value=(nc[:4], {})), \
                mock.patch.object(props, "candidates", return_value=([], {}, None)) as m:
            engine.choose(KOK, st, [])
            self.assertEqual(m.call_args[0][2:], (-250, 250))
        with mock.patch.object(engine, "verified_candidates", return_value=([], {})), \
                mock.patch.object(props, "candidates", return_value=([], {}, None)) as m:
            engine.choose(BOTS["joey"], {"picks": [], "brain": B.new_brain(BOTS["joey"].prior)}, [])
            self.assertFalse(m.called)                                   # props are Kok's only

    def test_kok_reasoning_and_post_never_say_fallback(self):
        r = dict(KOK.evaluate([shots_row(1, "Cale Makar")], self.brain())[0], fallback=True, units=1)
        r["reasoning"] = KOK.reasoning(r, self.brain(), "s")
        self.assertNotIn("allback", r["reasoning"])
        self.assertIn("Cale Makar Over 2.5 shots", r["reasoning"])
        self.assertNotIn("allback", engine.announcement(KOK, [r], {"picks": []}))
        self.assertEqual(B.segment_keys(r)[0], "Market: NHL player shots")


# ------------------------------------------------------------------ 3. prop pricing
class PropPricing(unittest.TestCase):
    def board(self):
        return odds(
            book("DraftKings", outcome("Over", "Cale Makar", 3.5, -120), outcome("Under", "Cale Makar", 3.5, -105),
                 outcome("Over", "Jason Robertson", 2.5, 110), outcome("Under", "Jason Robertson", 2.5, -140)),
            book("FanDuel", outcome("Over", "Cale Makar", 3.5, -110), outcome("Under", "Cale Makar", 3.5, -115),
                 outcome("Over", "Jason Robertson", 2.5, 105), outcome("Under", "Jason Robertson", 2.5, -135)),
            book("BetMGM", outcome("Over", "Cale Makar", 2.5, -300), outcome("Under", "Cale Makar", 2.5, 230)))

    def test_main_line_best_price_and_same_book_fair(self):
        priced, _ = props.price_player("Cale Makar", props.quotes(self.board())["Cale Makar"])
        over = next(p for p in priced if p["side"] == "over")
        self.assertEqual((over["line"], over["price"], over["book"]), (3.5, -110, "FanDuel"))  # 3.5: most books
        self.assertAlmostEqual(over["fair"], 0.4948, places=3)               # FanDuel's own -110/-115, no vig
        under = next(p for p in priced if p["side"] == "under")
        self.assertEqual((under["price"], under["book"]), (-105, "DraftKings"))

    def test_bet365_or_stake_first_when_posted(self):
        b = self.board()
        b["bookmakers"].append(book("bet365", outcome("Over", "Cale Makar", 3.5, -125),
                                    outcome("Under", "Cale Makar", 3.5, -105)))
        priced, _ = props.price_player("Cale Makar", props.quotes(b)["Cale Makar"])
        self.assertEqual({p["book"] for p in priced}, {"bet365"})

    def test_one_sided_or_out_of_range_props_are_dropped(self):
        b = odds(book("DraftKings", outcome("Over", "Solo Guy", 1.5, -110)),
                 book("FanDuel", outcome("Over", "Long Shot", 4.5, 320), outcome("Under", "Long Shot", 4.5, -450)))
        qs = props.quotes(b)
        self.assertEqual(props.price_player("Solo Guy", qs["Solo Guy"]), ([], {"no two-way price on the prop": 1}))
        priced, drops = props.price_player("Long Shot", qs["Long Shot"], -250, 250)
        self.assertEqual(priced, [])
        self.assertEqual(drops, {"prop price outside -250..+250": 1})

    def test_candidates_record_source_url_read_time_and_book(self):
        with mock.patch.dict(os.environ, {"ODDS_API_KEY": "test"}):
            cands, drops, note = props.candidates([nhl_game(1), nhl_game(2, "Boston Bruins", "Ottawa Senators")],
                                                  set(), -250, 250, fetch=lambda eid: self.board(),
                                                  list_events=lambda: [api_event(1)])
        self.assertIsNone(note)
        self.assertEqual(drops, {"NHL game not on The Odds API": 1})
        self.assertEqual({c["event_id"] for c in cands}, {"nhl1"})
        c = next(c for c in cands if c["player"] == "Cale Makar" and c["side"] == "over")
        self.assertEqual(c["pick"], "Cale Makar Over 3.5 shots")
        self.assertEqual((c["market"], c["league"], c["book"], c["source_name"]), ("SHOTS", "NHL", "FanDuel", "The Odds API"))
        self.assertTrue(c["source_url"] and c["read_at"] and c["fetched_from"].startswith("https://api.the-odds-api.com"))
        self.assertNotIn("apiKey", c["fetched_from"])                    # the key is a header, never in the URL
        self.assertTrue(all(-250 <= x["price"] <= 250 for x in cands))

    def test_no_key_or_dead_api_means_no_props(self):
        with mock.patch.dict(os.environ, {"ODDS_API_KEY": ""}):
            cands, _, note = props.candidates([nhl_game(1)])
        self.assertEqual(cands, [])
        self.assertIn("no ODDS_API_KEY", note)

        def boom():
            raise OSError("down")
        cands, _, note = props.candidates([nhl_game(1)], list_events=boom)
        self.assertEqual(cands, [])
        self.assertIn("couldn't be read", note)


# ------------------------------------------------------------------ 4. prop grading
def summary(state="STATUS_FINAL", completed=True, skaters=(), dnp=()):
    athletes = [{"athlete": {"displayName": n}, "stats": ["0", "1", str(s), "0"]} for n, s in skaters]
    athletes += [{"athlete": {"displayName": n}, "stats": [], "didNotPlay": True} for n in dnp]
    return {"header": {"competitions": [{"status": {"type": {"name": state, "completed": completed,
                                                             "detail": "Final"}}}]},
            "boxscore": {"players": [{"statistics": [
                {"labels": ["G", "A", "S", "SOG"], "athletes": athletes},
                {"labels": ["GA", "SA", "SV"], "athletes": [{"athlete": {"displayName": "Goalie Guy"},
                                                            "stats": ["2", "30", "28"]}]}]}]}}


class PropGrading(unittest.TestCase):
    def pick(self, side="over", line=2.5, player="Cale Makar"):
        return {"player": player, "side": side, "line": line, "event_id": "nhl1", "market": "SHOTS"}

    def test_over_under_push_from_the_box_score(self):
        sm = summary(skaters=[("Cale Makar", 4), ("Jason Robertson", 2), ("Mikko Rantanen", 3)])
        self.assertEqual(props.settle(self.pick(), sm)["outcome"], "win")
        self.assertEqual(props.settle(self.pick("under"), sm)["outcome"], "loss")
        self.assertEqual(props.settle(self.pick(player="Jason Robertson"), sm)["outcome"], "loss")
        self.assertEqual(props.settle(self.pick(line=3.0, player="Mikko Rantanen"), sm)["outcome"], "push")
        self.assertEqual(props.settle(self.pick(), sm)["detail"], "Cale Makar: 4 shots on goal")

    def test_player_who_doesnt_play_is_void(self):
        sm = summary(skaters=[("Jason Robertson", 2)], dnp=["Cale Makar"])
        r = props.settle(self.pick(), sm)
        self.assertEqual(r["status"], "void")
        self.assertIn("did not play", r["detail"])
        self.assertEqual(props.settle(self.pick(player="Not Dressed"), sm)["status"], "void")   # not in the box

    def test_pending_and_postponed(self):
        self.assertEqual(props.settle(self.pick(), summary("STATUS_IN_PROGRESS", False))["status"], "pending")
        self.assertEqual(props.settle(self.pick(), summary("STATUS_POSTPONED", False))["status"], "void")

    def test_names_match_through_accents_and_short_first_names(self):
        sm = summary(skaters=[("Tim Stützle", 5), ("Alexander Ovechkin", 1)])
        self.assertEqual(props.settle(self.pick(player="Tim Stutzle"), sm)["outcome"], "win")
        self.assertEqual(props.settle(self.pick(player="Alex Ovechkin"), sm)["outcome"], "loss")

    def test_engine_grades_props_and_keeps_them_out_of_ncaaw_weights(self):
        kok_brain = B.new_brain(KOK.prior)
        p = dict(shots_row(1, "Cale Makar"), id="k1", units=2, price=-110, result=None, pl=0.0,
                 start="2026-12-07T01:00Z", segments=B.segment_keys(dict(shots_row(1, "Cale Makar"), bucket="fav")))
        dnp = dict(p, id="k2", player="Not Dressed", event_id="nhl2")
        st = {"picks": [p, dnp], "brain": kok_brain}
        weights = dict(kok_brain["weights"])
        with mock.patch.object(engine.espn, "summary", return_value=summary(skaters=[("Cale Makar", 5)])):
            engine.grade(KOK, st, NOW)
        self.assertEqual((p["result"], p["pl"]), ("win", 1.818))
        self.assertEqual((dnp["result"], dnp["pl"]), ("void", 0.0))
        self.assertEqual(kok_brain["weights"], weights)                  # NCAAW weights untouched
        self.assertEqual(kok_brain["segments"]["Market: NHL player shots"]["w"], 1)
        self.assertNotIn("League: NCAAW", kok_brain["segments"])


# ------------------------------------------------------------------ 5. equal cards, four bots
class FourBotCards(unittest.TestCase):
    def test_equal_cards_with_kok_props(self):
        nba = [cand(f"n{i}", "NBA", price=120, fair=0.5, matchup=f"Away {i} @ Home {i}") for i in range(8)]
        ncaaw = [cand(f"w{i}", "NCAAW", price=150, fair=0.42) for i in range(2)]
        teams = [("Colorado Avalanche", "Dallas Stars"), ("Boston Bruins", "Ottawa Senators"),
                 ("Seattle Kraken", "Vegas Golden Knights")]
        games = [nhl_game(i, a, h) for i, (a, h) in enumerate(teams)]
        events = [api_event(i, a, h) for i, (a, h) in enumerate(teams)]
        names = {"ev0": "Cale Makar", "ev1": "Jason Robertson", "ev2": "Brady Tkachuk"}

        def board(eid):
            n = names[eid]
            return odds(book("DraftKings", outcome("Over", n, 3.5, -115), outcome("Under", n, 3.5, -105)),
                        book("FanDuel", outcome("Over", n, 3.5, -110), outcome("Under", n, 3.5, -110)), eid=eid)

        def vc(games, taken, lo, hi):
            return ([dict(c) for c in (ncaaw + nba if (lo, hi) == (-250, 250) else nba)], {})
        real = props.candidates
        states = {s: {"picks": [], "brain": B.new_brain(BOTS[s].prior), "bot": {"name": BOTS[s].name}}
                  for s in ("joey", "kok", "chode", "marty")}
        with mock.patch.object(engine, "verified_candidates", side_effect=vc), \
                mock.patch.object(props, "candidates", side_effect=lambda g, t, lo, hi: real(
                    g, t, lo, hi, fetch=board, list_events=lambda: events)), \
                mock.patch.dict(os.environ, {"ODDS_API_KEY": ""}):
            cards = engine.make_cards(states, games, NOW)
        self.assertEqual({s: len(c) for s, c in cards.items()}, {"joey": 5, "kok": 5, "chode": 5, "marty": 5})
        kok = cards["kok"]
        self.assertEqual([p["league"] for p in kok], ["NCAAW", "NCAAW", "NHL", "NHL", "NHL"])
        self.assertTrue(all(p["market"] == "SHOTS" and p["fallback"] and p["pick"].startswith(p["player"] + " ")
                            and p["pick"].endswith(" 3.5 shots") for p in kok[2:]))
        self.assertEqual({p["player"] for p in kok[2:]}, set(names.values()))
        self.assertIn("Market: NHL player shots", kok[2]["segments"])
        self.assertEqual(sum(p["market"] == "H2H" for p in cards["marty"]), 1)
        self.assertNotIn("allback", engine.announcement(KOK, kok, states["kok"]))


if __name__ == "__main__":
    unittest.main()
