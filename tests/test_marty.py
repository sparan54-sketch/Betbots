import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from betbots import bo3, duel, engine
from betbots import brain as B
from betbots.odds import american_from_decimal
from betbots.personas import BOTS
from tests.test_equal_cards import row

NOW = datetime(2026, 12, 7, 15, 0, tzinfo=timezone.utc)


def board(markets, state=None, when=NOW + timedelta(hours=5)):
    return {
        "sports": {"109": {"name": "Counter-Strike", "slug": "counter-strike"}},
        "categories": {"c1": {"name": "Counter-Strike 2", "slug": "counter-strike-2"}},
        "tournaments": {"t1": {"name": "PGL Major Singapore 2026", "slug": "pgl-major-singapore-2026"}},
        "events": {"777": {"desc": {"scheduled": int(when.timestamp()), "type": "match", "slug": "g2-esports-ninjas-in-pyjamas",
                                    "sport": "109", "category": "c1", "tournament": "t1",
                                    "competitors": [{"name": "G2 Esports"}, {"name": "Ninjas in Pyjamas"}]},
                           "markets": markets, "state": state or {"status": 0, "match_status": 0}}},
    }


class DuelFeed(unittest.TestCase):
    def test_decimal_to_american(self):
        self.assertEqual(american_from_decimal(2.5), 150)
        self.assertEqual(american_from_decimal(1.91), -110)
        self.assertEqual(american_from_decimal(1.5), -200)
        self.assertEqual(american_from_decimal(11.0), 1000)
        self.assertIsNone(american_from_decimal(1.0))

    def parse(self, markets, **kw):
        games, problem = duel.slate(NOW, 24, board(markets, **kw), ["https://feed/1"], "2026-12-07T15:00:00+00:00")
        self.assertIsNone(problem)
        if not games:
            return games, [], {}
        c, d = duel.candidates(games[0])
        return games, c, d

    def test_parses_markets_prices_and_links(self):
        games, c, d = self.parse({"186": {"": {"4": {"k": "1.8"}, "5": {"k": "2.05"}}},
                                  "327": {"hcp=-1.5": {"1714": {"k": "3.1"}, "1715": {"k": "1.33"}}},
                                  "332": {"mapnr=2|total=21.5": {"12": {"k": "1.95"}, "13": {"k": "1.85"}}}})
        g = games[0]
        self.assertEqual(g["source_url"], "https://duel.com/sports?bt-path=%2Fcounter-strike%2Fcounter-strike-2%2F"
                         "pgl-major-singapore-2026%2Fg2-esports-ninjas-in-pyjamas-777")
        by = {(x["market"], x["side"]): x for x in c}
        self.assertEqual(by[("ML", "home")]["price"], -125)
        self.assertEqual(by[("ML", "home")]["pick"], "G2 Esports ML")
        self.assertEqual(by[("ML", "away")]["price"], 105)
        self.assertEqual(by[("MAPS", "home")]["pick"], "G2 Esports -1.5 maps")
        self.assertEqual(by[("MAPS", "home")]["price"], 210)
        self.assertEqual(by[("MAP_TOTAL", "over")]["pick"], "Map 2 Over 21.5 rounds")
        self.assertNotIn(("MAPS", "away"), by)  # 1.33 = -303, outside -175..+1000
        self.assertEqual(d, {"recorded price outside -175..+1000": 1})
        x = by[("ML", "home")]
        self.assertEqual((x["book"], x["fetched_from"], x["read_at"]), ("Duel", "https://feed/1", "2026-12-07T15:00:00+00:00"))
        self.assertAlmostEqual(by[("ML", "home")]["fair"] + by[("ML", "away")]["fair"], 1.0, places=3)

    def test_drops_missing_zero_and_suspended(self):
        _, c, d = self.parse({"186": {"": {"4": {"k": "0"}, "5": {"k": "2.05"}}},
                              "330": {"mapnr=1": {"4": {"k": "1.9"}}}})
        self.assertEqual(c, [])
        self.assertEqual(d, {"Duel price missing, suspended or zero": 1, "Duel market missing a side": 1})
        games, c, _ = self.parse({"186": {"": {"4": {"k": "1.8"}, "5": {"k": "2.05"}}}}, state={"status": 1, "match_status": 0})
        self.assertEqual(games, [])

    def test_skips_props_outrights_and_unreachable_feed(self):
        _, c, _ = self.parse({"150001": {"": {"1": {"k": "3"}}}, "2000000": {"": {"4": {"k": "2"}, "5": {"k": "2"}}}})
        self.assertEqual(c, [])
        with mock.patch.object(duel, "read_feed", side_effect=OSError("timed out")):
            games, problem = duel.slate(NOW, 24)
        self.assertEqual(games, [])
        self.assertIn("Duel feed unreachable", problem)


def cs(i, score_ev=0.05):
    return {"event_id": f"duel-{i}", "league": "CS2", "market": "ML", "market_label": "Match winner", "side": "home",
            "price": 150, "bucket": "short dog (+100 to +199)",
            "features": {"move": 0, "rec": 0.3, "dog": 1, "home": 0, "over": 0, "long": 0},
            "fair": 0.4 + score_ev, "implied": 0.4, "team": "T", "pick": "T ML", "line": None,
            "open_price": None, "open_line": None, "raw_move": 0, "raw_rec": 0.05}


def nba(i):
    c = cs(i)
    c.update(event_id=f"nba-{i}", league="NBA", market="ML")
    return c


class MartySelection(unittest.TestCase):
    def brain(self):
        return B.new_brain(BOTS["marty"].prior)

    def test_cs2_core_plus_two_wildcards(self):
        picks = BOTS["marty"].select([cs(i) for i in range(8)] + [nba(i) for i in range(6)], self.brain(), [])
        core = [p for p in picks if not p.get("wildcard")]
        wild = [p for p in picks if p.get("wildcard")]
        self.assertEqual(len(wild), 2)                      # two favourite plays from any sport
        self.assertTrue(2 <= len(core) <= 4)               # slots saved for 2 wildcards + the call
        self.assertTrue(all(p["league"] == "CS2" and not p["fallback"] for p in core))
        self.assertFalse(any(p["fallback"] for p in wild))
        self.assertEqual(len({p["event_id"] for p in picks}), len(picks))

    def test_fallback_tops_up_core_and_is_tagged(self):
        picks = BOTS["marty"].select([cs(0)] + [nba(i) for i in range(6)], self.brain(), [])
        self.assertEqual(len(picks), 4)
        self.assertEqual([(p["league"], p["fallback"], bool(p.get("wildcard"))) for p in picks[:2]],
                         [("CS2", False, False), ("NBA", True, False)])
        self.assertTrue(all(p.get("wildcard") for p in picks[2:]))

    def test_wildcards_can_be_any_sport(self):
        picks = BOTS["marty"].select([cs(i) for i in range(2)] + [nba(i) for i in range(6)], self.brain(), [])
        self.assertEqual([p["league"] for p in picks if p.get("wildcard")], ["NBA", "NBA"])

    def test_equal_cards_cut_keeps_wildcards(self):
        ranked = [{"event_id": i, "wildcard": i >= 4} for i in range(6)]
        kept = BOTS["marty"].cut(ranked, 4)
        self.assertEqual([r["event_id"] for r in kept], [0, 1, 4, 5])
        self.assertEqual([r["event_id"] for r in BOTS["joey"].cut(ranked, 4)], [0, 1, 2, 3])

    def test_segments_and_signal(self):
        c = cs(1)
        c["signal"] = B.signal_of(c)
        self.assertEqual(c["signal"], "form edge (bo3.gg)")
        self.assertEqual(B.segment_keys(c)[:2], ["League: CS2", "Market: Match winner"])


def bo3_match(status="finished", s1=2, s2=1, games=None):
    return {"status": status, "team1_id": 10, "team2_id": 20, "team1_score": s1, "team2_score": s2,
            "games": games if games is not None else [
                {"number": 1, "status": "finished", "winner_clan_score": 13, "loser_clan_score": 9, "winner_team_clan": {"team_id": 10}},
                {"number": 2, "status": "finished", "winner_clan_score": 16, "loser_clan_score": 14, "winner_team_clan": {"team_id": 20}},
                {"number": 3, "status": "finished", "winner_clan_score": 13, "loser_clan_score": 4, "winner_team_clan": {"team_id": 10}}]}


def pick(market, side, line=None, mapnr=None, flipped=False):
    return {"market": market, "side": side, "line": line, "mapnr": mapnr, "competitors": ["G2", "NIP"],
            "bo3": {"slug": "x", "flipped": flipped, "bo": 3}}


class Cs2Grading(unittest.TestCase):
    def out(self, p, m=None):
        return bo3.settle(p, m or bo3_match())

    def test_series_markets(self):
        self.assertEqual(self.out(pick("ML", "home"))["outcome"], "win")
        self.assertEqual(self.out(pick("ML", "away"))["outcome"], "loss")
        self.assertEqual(self.out(pick("MAPS", "home", -1.5))["outcome"], "loss")   # won 2-1, not by 2
        self.assertEqual(self.out(pick("MAPS", "away", 1.5))["outcome"], "win")
        self.assertEqual(self.out(pick("RHCP", "home", -5.5))["outcome"], "win")    # rounds 42-27
        self.assertEqual(self.out(pick("RHCP", "away", 15.5))["outcome"], "win")

    def test_map_markets(self):
        self.assertEqual(self.out(pick("MAP_ML", "away", mapnr=2))["outcome"], "win")
        self.assertEqual(self.out(pick("MAP_RHCP", "home", 3.5, mapnr=1))["outcome"], "win")   # 13-9
        self.assertEqual(self.out(pick("MAP_TOTAL", "over", 29.5, mapnr=2))["outcome"], "win")  # 30 rounds (OT)
        self.assertEqual(self.out(pick("MAP_TOTAL", "under", 22.5, mapnr=1))["outcome"], "win")   # 22 rounds
        self.assertEqual(self.out(pick("MAP_TOTAL", "over", 22.5, mapnr=1))["outcome"], "loss")

    def test_flipped_team_order(self):
        # bo3.gg lists Duel's competitor 2 first: team1 (id 10) is NIP, so G2 lost 1-2
        r = self.out(pick("ML", "home", flipped=True))
        self.assertEqual(r["outcome"], "loss")
        self.assertIn("G2 1-2 NIP", r["detail"])

    def test_voids_and_waits(self):
        two_nil = bo3_match(s1=2, s2=0, games=bo3_match()["games"][:1] + [
            {"number": 2, "status": "finished", "winner_clan_score": 13, "loser_clan_score": 5, "winner_team_clan": {"team_id": 10}}])
        self.assertEqual(self.out(pick("MAP_ML", "home", mapnr=3), two_nil)["status"], "void")
        self.assertEqual(self.out(pick("ML", "home"), bo3_match(status="defwin"))["status"], "void")
        self.assertEqual(self.out(pick("ML", "home"), bo3_match(status="canceled"))["status"], "void")
        self.assertEqual(self.out(pick("ML", "home"), bo3_match(status="current"))["status"], "pending")
        blank = bo3_match(games=bo3_match()["games"][:2] + [{"number": 3, "status": "finished", "winner_clan_score": None,
                                                             "loser_clan_score": None, "winner_team_clan": None}])
        self.assertEqual(self.out(pick("MAP_ML", "home", mapnr=3), blank)["outcome"], "win")  # named from the 2-1 series
        self.assertEqual(self.out(pick("MAP_TOTAL", "over", 20.5, mapnr=3), blank)["status"], "pending")

    def test_engine_applies_bo3_result(self):
        p = {"id": "m1", "source": "duel", "start": "2026-12-06T12:00:00Z", "result": None, "units": 2, "price": 150,
             "pick": "G2 ML", "event_id": "duel-1", "fair": 0.4,
             "features": {k: 0.0 for k in ("move", "rec", "dog", "home", "over", "long")}, "segments": ["League: CS2"]}
        st = {"picks": [p], "brain": B.new_brain(BOTS["marty"].prior)}
        with mock.patch.object(engine.bo3, "result", return_value={"status": "final", "outcome": "win", "detail": "G2 2-1 NIP"}):
            engine.grade(BOTS["marty"], st, NOW)
        self.assertEqual((p["result"], p["pl"], p["final"]), ("win", 3.0, "G2 2-1 NIP"))


def card_row(slug, i, pl=None, res=None):
    r = row(i)
    r.update(id=f"{slug}-{i}", result=res, pl=pl if pl is not None else 0.0, made_at=NOW.isoformat(), date="2026-12-07")
    return r


class Matchup(unittest.TestCase):
    def states(self):
        return {s: {"picks": [], "brain": B.new_brain(BOTS[s].prior), "bot": {"name": BOTS[s].name}} for s in ("joey", "kok", "marty")}

    def make(self, sizes):
        ranked = {"joey": [row(i) for i in range(sizes[0])], "kok": [row(100 + i) for i in range(sizes[1])],
                  "marty": [row(200 + i) for i in range(sizes[2])]}
        states = self.states()
        with mock.patch.object(engine, "choose", side_effect=lambda bot, st, g, *a: ranked[bot.slug]), \
                mock.patch.object(engine.BOTS["joey"], "reasoning", return_value="r"), \
                mock.patch.object(engine.BOTS["kok"], "reasoning", return_value="r"), \
                mock.patch.object(type(engine.BOTS["marty"]).__mro__[1], "reasoning", return_value="r"):
            return engine.make_cards(states, [], NOW), states

    def test_three_way_equal_cards_count_includes_the_call(self):
        cards, st = self.make((7, 6, 3))   # Marty: 3 regular + the call = 4, the smallest
        self.assertEqual([len(cards[s]) for s in ("joey", "kok", "marty")], [4, 4, 4])
        self.assertTrue(st["joey"]["_equalized"] and st["kok"]["_equalized"])
        cards, _ = self.make((5, 6, 6))    # Joey has 5, so Marty posts 4 regular + the call
        self.assertEqual([len(cards[s]) for s in ("joey", "kok", "marty")], [5, 5, 5])
        self.assertEqual(sum(p["market"] == "H2H" for p in cards["marty"]), 1)

    def test_early_card_gets_only_the_call_and_caps_the_others(self):
        ranked = {"joey": [row(i) for i in range(7)], "kok": [row(100 + i) for i in range(6)]}
        states = self.states()
        posted = [card_row("marty", 200 + i) for i in range(4)]
        states["marty"]["picks"] = list(posted)
        with mock.patch.object(engine, "choose", side_effect=lambda bot, st, g, *a: ranked[bot.slug]), \
                mock.patch.object(engine.BOTS["joey"], "reasoning", return_value="r"), \
                mock.patch.object(engine.BOTS["kok"], "reasoning", return_value="r"):
            cards = engine.make_cards(states, [], NOW, posted=posted)
        self.assertEqual([len(cards["joey"]), len(cards["kok"])], [5, 5])
        self.assertEqual([p["market"] for p in cards["marty"]], ["H2H"])
        self.assertEqual(len(states["marty"]["picks"]), 5)

    def test_big_early_card_withdraws_weakest_unstarted_cs2_to_make_the_call(self):
        ranked = {"joey": [row(i) for i in range(5)], "kok": [row(100 + i) for i in range(6)]}
        states = self.states()
        posted = [card_row("marty", 200 + i) for i in range(6)]
        later = (NOW + timedelta(hours=5)).isoformat()
        for i, p in enumerate(posted):
            p.update(start=later, ev=0.10 - i * 0.01, wildcard=i >= 4)
        posted[0]["start"] = (NOW - timedelta(hours=1)).isoformat()   # already started: never withdrawn
        posted[0]["ev"] = -1
        states["marty"]["picks"] = list(posted)
        with mock.patch.object(engine, "choose", side_effect=lambda bot, st, g, *a: ranked[bot.slug]), \
                mock.patch.object(engine.BOTS["joey"], "reasoning", return_value="r"), \
                mock.patch.object(engine.BOTS["kok"], "reasoning", return_value="r"):
            cards = engine.make_cards(states, [], NOW, posted=posted)
        self.assertEqual([p["market"] for p in cards["marty"]], ["H2H"])
        gone = [p["id"] for p in posted if p.get("withdrawn")]
        self.assertEqual(gone, ["marty-202", "marty-203"])        # weakest unstarted CS2, wildcards kept
        self.assertTrue(all(p["result"] == "void" and p["pl"] == 0 for p in posted if p.get("withdrawn")))
        self.assertEqual(sum(1 for p in states["marty"]["picks"] if not p.get("withdrawn")), 5)  # = Joey's 5

    def test_call_is_fixed_and_built_from_posted_cards(self):
        cards, _ = self.make((5, 5, 6))
        call = cards["marty"][-1]
        self.assertEqual((call["market"], call["price"], call["units"], call["book"]), ("H2H", -110, 2.0, "House line (fixed)"))
        self.assertEqual(call["h2h"]["joey_ids"], [p["id"] for p in cards["joey"]])
        self.assertEqual(call["h2h"]["kok_ids"], [p["id"] for p in cards["kok"]])
        self.assertIn(call["side"], ("joey", "kok"))
        self.assertEqual(call["segments"], ["Market: Joey vs Kok", f"Matchup: backed {call['side'].title()}"])

    def call(self, side):
        return {"id": "marty-h2h", "source": "house", "market": "H2H", "side": side, "price": -110, "units": 2.0,
                "pick": "x", "start": NOW.isoformat(), "result": None, "pl": 0.0, "event_id": "h2h-2026-12-07",
                "features": {k: 0 for k in ("move", "rec", "dog", "home", "over", "long")},
                "segments": ["Market: Joey vs Kok", f"Matchup: backed {side.title()}"],
                "h2h": {"date": "2026-12-07", "joey_ids": ["joey-1", "joey-2"], "kok_ids": ["kok-1", "kok-2"]}}

    def settle(self, side, joey, kok):
        others = {"joey": {"picks": [card_row("joey", i + 1, pl, res) for i, (res, pl) in enumerate(joey)]},
                  "kok": {"picks": [card_row("kok", i + 1, pl, res) for i, (res, pl) in enumerate(kok)]}}
        p = self.call(side)
        st = {"picks": [p], "brain": B.new_brain(BOTS["marty"].prior)}
        engine.grade(BOTS["marty"], st, NOW + timedelta(hours=1), others=others)
        return p

    def test_matchup_grading(self):
        p = self.settle("joey", [("win", 2.0), ("loss", -1.0)], [("loss", -2.0), ("win", 1.5)])
        self.assertEqual((p["result"], p["pl"]), ("win", 1.818))
        self.assertEqual(p["final"], "Joey +1.00u, Kok -0.50u")
        self.assertEqual(self.settle("kok", [("win", 2.0), ("loss", -1.0)], [("loss", -2.0), ("win", 1.5)])["result"], "loss")
        self.assertEqual(self.settle("joey", [("win", 1.0), ("push", 0.0)], [("win", 1.0), ("void", 0.0)])["result"], "push")
        self.assertEqual(self.settle("joey", [("void", 0.0), ("void", 0.0)], [("void", 0.0), ("void", 0.0)])["result"], "push")

    def test_matchup_waits_for_every_pick(self):
        p = self.settle("joey", [("win", 2.0), (None, 0.0)], [("loss", -2.0), ("win", 1.5)])
        self.assertIsNone(p["result"])

    def test_matchup_teaches_segments_not_weights(self):
        p = self.settle("joey", [("win", 2.0), ("loss", -1.0)], [("loss", -2.0), ("win", 1.5)])
        br = B.new_brain(BOTS["marty"].prior)
        B.learn(br, p)
        self.assertEqual(br["weights"], BOTS["marty"].prior)
        self.assertEqual(br["segments"]["Matchup: backed Joey"]["w"], 1)


if __name__ == "__main__":
    unittest.main()
