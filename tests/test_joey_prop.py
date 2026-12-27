import unittest
from datetime import datetime, timezone
from unittest import mock

from betbots import altlines, joeyprops
from betbots import brain as B
from betbots.personas import BOTS

JOEY = BOTS["joey"]
NOW = datetime(2026, 12, 15, 15, 0, tzinfo=timezone.utc)


def game(eid, league="NBA", hour=23):
    return {"event_id": str(eid), "source": "espn", "league": league, "league_name": league,
            "start": f"2026-12-15T{hour:02d}:00Z", "away": {"name": f"Away {eid}"}, "home": {"name": f"Home {eid}"}}


def odds(rows):
    """rows: (market, player, point, over, under) -> one book's Odds API event odds."""
    mk = {}
    for market, player, pt, over, under in rows:
        mk.setdefault(market, []).extend([{"name": "Over", "description": player, "point": pt, "price": over},
                                          {"name": "Under", "description": player, "point": pt, "price": under}])
    # the URL has a real read's shape, event id included: without it altprops looks the event up on the live service
    return {"url": "https://api.the-odds-api.com/v4/sports/s/events/oa1/odds", "read_at": "2026-12-15T14:00:00+00:00",
            "bookmakers": [{"title": "DraftKings", "markets": [{"key": k, "outcomes": v} for k, v in mk.items()]}]}


def evs(league):
    return [{"id": f"oa{i}", "home_team": f"Home {i}", "away_team": f"Away {i}", "commence_time": f"2026-12-15T{h:02d}:00:00Z"}
            for i, h in ((1, 23), (2, 20), (3, 21), (4, 22))]


def pick(eid, name):
    return {"event_id": str(eid), "pick": name, "market": "SPREAD", "league": "NBA", "price": -110}


class Board(unittest.TestCase):
    def test_soonest_games_first_within_the_credit_budget(self):
        games = [game(1, hour=23), game(2, hour=20), game(3, hour=21), game(4, "NHL", hour=22)]
        read = []

        def fetch(lg, eid):
            read.append(eid)
            return odds([("player_points", "Star Guard", 24.5, -120, -110)] if lg == "NBA" else
                        [("player_shots_on_goal", "Big Shooter", 2.5, -130, 100)])
        cands, note = joeyprops.candidates(games, now=NOW, fetch=fetch, list_events=evs)
        self.assertIsNone(note)
        self.assertEqual(read, ["oa2", "oa3"])   # two NBA games at 3 credits each fill the 6-credit budget
        self.assertTrue(all(c["market"] == "PROP" and c["prop"]["stat"] == "PTS" for c in cands))
        self.assertEqual(cands[0]["pick"], "Star Guard Over 24.5 points")

    def test_out_of_range_prices_and_no_games(self):
        games = [game(2, hour=20)]
        cands, _ = joeyprops.candidates(games, now=NOW, list_events=evs,
                                        fetch=lambda lg, e: odds([("player_points", "Big Fav", 9.5, -400, 290)]))
        self.assertEqual([c["side"] for c in cands], ["under"])   # -400 is past Joey's -175 floor
        self.assertEqual(joeyprops.candidates([game(9, "NCAAB")], now=NOW, list_events=evs)[0], [])

    def test_paused_when_credits_run_low(self):
        with mock.patch.dict(altlines.CREDITS, {"left": 20}):
            cands, note = joeyprops.candidates([game(2, hour=20)], now=NOW, list_events=evs,
                                               fetch=lambda lg, e: self.fail("no reads when credits are low"))
        self.assertEqual(cands, [])
        self.assertIn("props paused", note)


class Card(unittest.TestCase):
    def cands(self):
        games = [game(2, hour=20), game(3, hour=21)]
        board = {"oa2": odds([("player_points", "Coin Flip", 20.5, -110, -110), ("player_rebounds", "Glass Man", 9.5, -160, 125)]),
                 "oa3": odds([("player_assists", "Dimes", 6.5, -170, 130)])}
        return joeyprops.candidates(games, now=NOW, fetch=lambda lg, e: board[e], list_events=evs)[0]

    def st(self):
        return {"picks": [], "brain": B.new_brain(JOEY.prior)}

    def test_most_likely_prop_replaces_the_lowest_ranked_pick(self):
        card = [pick(10, "A -3"), pick(11, "B +2"), pick(12, "C -1")]
        out, note = joeyprops.apply(JOEY, self.st(), card, [], NOW, cands=self.cands())
        self.assertIsNone(note)
        self.assertEqual(len(out), 3)                        # equal cards: same size
        self.assertEqual([p["pick"] for p in out[:2]], ["A -3", "B +2"])
        self.assertEqual(out[2]["pick"], "Dimes Over 6.5 assists")   # highest chance to hit
        self.assertTrue(out[2]["prop_of_day"])
        self.assertGreaterEqual(out[2]["units"], 1)

    def test_skips_games_already_on_the_card_and_keeps_card_when_none(self):
        card = [pick(3, "Game 3 side"), pick(10, "B +2")]
        out, _ = joeyprops.apply(JOEY, self.st(), card, [], NOW, cands=self.cands())
        self.assertEqual(out[1]["player"], "Glass Man")      # game 3 is already on his card
        same, note = joeyprops.apply(JOEY, self.st(), card, [], NOW, cands=[])
        self.assertEqual(same, card)
        self.assertIn("No player prop today", note)

    def test_own_memory_and_no_weight_updates(self):
        c = JOEY.evaluate(self.cands(), B.new_brain(JOEY.prior))[0]
        self.assertEqual(B.segment_keys(c)[0], "Market: player props")
        br = B.new_brain(JOEY.prior)
        before = dict(br["weights"])
        p = dict(c, result="win", units=1.0, pl=0.9, segments=B.segment_keys(c))
        B.learn(br, p)
        self.assertEqual(br["weights"], before)


def summary(players, completed=True):
    return {"header": {"competitions": [{"status": {"type": {"name": "STATUS_FINAL", "completed": completed}}}]},
            "boxscore": {"players": [{"statistics": players}]}}


class Grading(unittest.TestCase):
    def nba(self, pts=27):
        return summary([{"labels": ["MIN", "PTS", "REB", "AST"], "athletes": [
            {"athlete": {"displayName": "Star Guard"}, "stats": ["36", str(pts), "5", "7"]},
            {"athlete": {"displayName": "Bench Guy"}, "stats": [], "didNotPlay": True}]}])

    def p(self, player="Star Guard", side="over", line=24.5, group=None, stat="PTS", label="points"):
        return {"player": player, "side": side, "line": line, "prop": {"group": group, "stat": stat, "label": label}}

    def test_nba_points(self):
        self.assertEqual(joeyprops.settle(self.p(), self.nba())["outcome"], "win")
        self.assertEqual(joeyprops.settle(self.p(side="under"), self.nba())["outcome"], "loss")
        self.assertEqual(joeyprops.settle(self.p(line=27), self.nba())["outcome"], "push")
        self.assertEqual(joeyprops.settle(self.p("Bench Guy"), self.nba())["status"], "void")
        self.assertEqual(joeyprops.settle(self.p(), summary([], completed=False))["status"], "pending")

    def test_nfl_yards_by_group(self):
        s = summary([{"name": "passing", "labels": ["C/ATT", "YDS"], "athletes": [{"athlete": {"displayName": "Q Back"}, "stats": ["20/30", "251"]}]},
                     {"name": "rushing", "labels": ["CAR", "YDS"], "athletes": [{"athlete": {"displayName": "R Back"}, "stats": ["14", "96"]}]}])
        rush = self.p("R Back", line=70.5, group="rushing", stat="YDS", label="rushing yards")
        self.assertEqual(joeyprops.settle(rush, s)["outcome"], "win")
        qb_rush = self.p("Q Back", line=9.5, group="rushing", stat="YDS", label="rushing yards")
        self.assertEqual(joeyprops.settle(qb_rush, s)["outcome"], "loss")    # played, no carries: 0 yards
        self.assertEqual(joeyprops.settle(self.p("Nobody", group="rushing", stat="YDS"), s)["status"], "void")


class EndToEnd(unittest.TestCase):
    def test_joeys_posted_card_ends_with_the_prop_and_cards_stay_equal(self):
        from betbots import engine
        from tests.test_equal_cards import row
        r = lambda i: dict(row(i), raw_move=0.0, raw_rec=0.0, team="B")
        ranked = {"joey": [r(10 + i) for i in range(6)], "kok": [r(100 + i) for i in range(5)]}
        states = {s: {"picks": [], "brain": B.new_brain(BOTS[s].prior)} for s in ranked}
        board = {"oa2": odds([("player_rebounds", "Glass Man", 9.5, -160, 125)])}
        cands = joeyprops.candidates([game(2, hour=20)], now=NOW, fetch=lambda lg, e: board[e], list_events=evs)[0]
        with mock.patch.object(engine, "choose", side_effect=lambda bot, st, g, *a: ranked[bot.slug]), \
                mock.patch.object(joeyprops, "candidates", return_value=(cands, None)), \
                mock.patch.object(altlines, "apply", side_effect=lambda bot, st, card, now, label: (card, None)):
            cards = engine.make_cards(states, [], NOW)
        self.assertEqual([len(cards[s]) for s in ("joey", "kok")], [5, 5])
        prop = cards["joey"][-1]
        self.assertEqual((prop["market"], prop["pick"]), ("PROP", "Glass Man Over 9.5 rebounds"))
        self.assertEqual(prop["prop"]["stat"], "REB")
        self.assertIn("player prop sides", prop["reasoning"])
        self.assertEqual(prop["segments"][0], "Market: player props")
        self.assertFalse(any(p["market"] == "PROP" for p in cards["kok"]))


class TacoTuesday(unittest.TestCase):
    ROSTERS = {"A2": [("Pau Ramos", {"city": "Madrid", "country": "Spain"}), ("Joe Smith", {"country": "USA"})],
               "H2": [("Jaime Jaquez Jr.", {"city": "Irvine", "state": "CA", "country": "USA"})],
               "A3": [("Lars Berg", {"country": "SWE"})], "H3": [("Luis Cruz", {"country": "MEX"})]}

    def roster_of(self, league, tid):
        return self.ROSTERS.get(tid, [])

    def games(self):
        out = []
        for i in (2, 3):
            g = game(i, hour=18 + i)
            g["away"]["id"], g["home"]["id"] = f"A{i}", f"H{i}"
            out.append(g)
        return out

    def cands(self):
        board = {"oa2": odds([("player_points", "Pau Ramos", 14.5, -125, -105), ("player_points", "Joe Smith", 20.5, -170, 130),
                              ("player_rebounds", "Jaime Jaquez Jr.", 5.5, -140, 110)]),
                 "oa3": odds([("player_assists", "Luis Cruz", 4.5, 125, -155)])}
        return joeyprops.candidates(self.games(), now=NOW, fetch=lambda lg, e: board[e], list_events=evs)[0]

    def test_who_qualifies_comes_from_birthplace_or_the_list(self):
        self.assertTrue(joeyprops.is_tuesday("2026-12-15"))
        self.assertFalse(joeyprops.is_tuesday("2026-12-14"))
        self.assertEqual(joeyprops.spanish_country({"country": "MEX"}), "Mexico")
        self.assertIsNone(joeyprops.spanish_country({"country": "USA"}))
        names = joeyprops.taco_players(self.games()[0], self.roster_of)
        self.assertEqual(names, {"Pau Ramos": "born in Madrid, Spain", "Jaime Jaquez Jr.": "Mexican-American"})

    def test_tuesday_card_has_the_taco_special_and_the_prop_of_the_day(self):
        st = {"picks": [], "brain": B.new_brain(JOEY.prior)}
        card = [pick(10, "A -3"), pick(11, "B +2"), pick(12, "C -1"), pick(13, "D +4")]
        c = self.cands()
        out, note = joeyprops.apply(JOEY, st, card, self.games(), NOW, cands=c, label="2026-12-15", taco_cands=c,
                                    roster_of=self.roster_of)
        self.assertIsNone(note)
        self.assertEqual(len(out), 4)
        self.assertEqual([p["pick"] for p in out[:2]], ["A -3", "B +2"])
        taco = out[-1]
        self.assertTrue(taco["taco"])
        self.assertEqual(taco["player"], "Luis Cruz")       # Under 4.5 assists -155: likeliest of the eligible props
        self.assertEqual(taco["taco_origin"], "born in Mexico")
        self.assertEqual(B.segment_keys(taco)[1], "Play: Taco Tuesday")
        self.assertTrue(out[2]["prop_of_day"])
        self.assertEqual(out[2]["player"], "Joe Smith")     # the overall favorite, from a different game

    def test_other_days_and_empty_tuesdays(self):
        st = {"picks": [], "brain": B.new_brain(JOEY.prior)}
        card = [pick(10, "A -3"), pick(11, "B +2")]
        out, _ = joeyprops.apply(JOEY, st, card, self.games(), NOW, cands=self.cands(), label="2026-12-16",
                                 roster_of=self.roster_of)
        self.assertFalse(any(p.get("taco") for p in out))
        out, note = joeyprops.apply(JOEY, st, card, self.games(), NOW, cands=self.cands(), label="2026-12-15",
                                    taco_cands=[], roster_of=lambda lg, t: [])
        self.assertIn("No Taco Tuesday special today", note)
        self.assertTrue(out[-1]["prop_of_day"])


if __name__ == "__main__":
    unittest.main()
