import unittest
from datetime import datetime, timezone
from unittest import mock

from betbots import engine, gunnin, kalshiprops
from betbots import brain as B
from betbots.personas import BOTS

NOW = datetime(2026, 12, 7, 15, 0, tzinfo=timezone.utc)
GUN = BOTS["gunnin"]


def cand(eid, price=300, league="NBA", side="away", team=None, fair=None, market="ML", story=None, public=None,
         line=None, start="2026-12-07T23:00Z"):
    team = team or f"Team {eid}"
    fair = fair if fair is not None else round(1 / (1 + price / 100) * 0.95, 4)
    c = {"event_id": str(eid), "source": "espn", "league": league, "league_name": league, "start": start,
         "matchup": f"{team} @ Other {eid}", "market": market, "side": side, "team": team,
         "pick": f"{team} ML", "line": line, "open_line": line, "price": price, "open_price": price,
         "implied": 0.25, "fair": fair, "raw_move": 0.0, "raw_rec": 0.0, "bucket": "x",
         "features": {"move": 0.0, "rec": 0.0, "dog": 1.0, "home": -1.0, "over": 0.0, "long": 1.0, "sharp": 0.0},
         "book": "bet365", "source_name": "ESPN", "source_url": "u", "fetched_from": "u",
         "read_at": "2026-12-07T12:00:00+00:00", "books_checked": []}
    if public:
        c["public"] = {"tickets": 100 - public, "money": 100 - public, "other": {"tickets": public, "money": public}}
    return gunnin.narrate(c, lambda lg: story or {})


def brain():
    return B.new_brain(GUN.prior)


class Stories(unittest.TestCase):
    def test_streaks_parse(self):
        self.assertEqual([gunnin.parse_streak(s) for s in ("W4", "L3", "-", "", None)], [4, -3, 0, 0, 0])

    def test_due_hot_obvious(self):
        due = cand(1, team="Cold Team", story={"Cold Team": -5})
        self.assertEqual((due["story"], due["features"]["due"]), ({"due": 5}, 1.0))
        hot = cand(2, team="Hot Team", story={"Hot Team": 3})
        self.assertEqual(hot["story"], {"hot": 3})
        self.assertAlmostEqual(hot["features"]["hot"], 0.333)
        short = cand(3, team="Meh", story={"Meh": 2})          # two in a row isn't a streak
        self.assertEqual(short["story"], {})
        ob = cand(4, public=80)
        self.assertEqual(ob["story"]["obvious"], {"money": 80})
        lock = cand(5, price=800, fair=0.11)                     # no splits, but the favorite looks like a lock
        self.assertEqual(lock["story"]["obvious"], {"favorite": 0.89})
        self.assertEqual(cand(7, price=500, fair=0.16)["story"], {})
        self.assertEqual(cand(6, public=60)["story"], {})

    def test_stories_raise_his_number(self):
        plain, due = cand(1), cand(2, team="Cold", story={"Cold": -5})
        rows = {r["event_id"]: r for r in GUN.evaluate([plain, due], brain())}
        self.assertGreater(rows["2"]["prob"], rows["1"]["prob"])
        self.assertEqual(rows["2"]["signal"], "they're due")


class Card(unittest.TestCase):
    def test_range_and_high_noon_rule(self):
        cs = [cand(i, price=260 + i) for i in range(1, 9)] + [cand(20, price=700)]
        card = GUN.select(cs, brain(), [])
        self.assertTrue(all(r["price"] >= 250 for r in card))
        self.assertEqual(card[0]["tag"], "high noon")
        self.assertGreaterEqual(card[0]["price"], 500)
        self.assertEqual(sum(r.get("tag") == "high noon" for r in card), 1)
        self.assertEqual(len({r["event_id"] for r in card}), len(card))

    def test_high_noon_replaces_lowest_when_card_is_full(self):
        cs = [cand(i, price=260, team=f"T{i}", story={f"T{i}": -5}) for i in range(1, 9)] + [cand(20, price=900)]
        card = GUN.select(cs, brain(), [])
        self.assertLessEqual(len(card), GUN.max_picks)
        self.assertEqual(card[0]["event_id"], "20")

    def test_no_big_price_leaves_a_note(self):
        card = GUN.select([cand(i, price=300) for i in range(1, 7)], brain(), [])
        self.assertFalse(any(r.get("tag") for r in card))
        self.assertIn("No High Noon", GUN.last_note)

    def test_tennis_is_a_preference_not_a_quota(self):
        def tennis(i, price=300):
            t = dict(cand(f"tennis-{i}", price=price, league="TENNIS"), source="tennis")
            return gunnin.narrate(t, lambda lg: {})
        # same price, no stories: he'd rather have the tennis match
        rows = {r["event_id"]: r for r in GUN.evaluate([cand(1, price=300), tennis(1)], brain())}
        self.assertGreater(rows["tennis-1"]["score"], rows["1"]["score"])
        # but better plays elsewhere win the card: no tennis slots are reserved
        cs = [cand(i, price=300, league=("NBA", "NHL", "NFL")[i % 3], team=f"T{i}", story={f"T{i}": -5}, public=80)
              for i in range(1, 9)] + \
             [tennis(i) for i in range(3)] + [cand(20, price=800)]
        card = GUN.select(cs, brain(), [])
        self.assertEqual(sum(r["league"] == "TENNIS" for r in card), 0)
        self.assertEqual(card[0]["tag"], "high noon")

    def test_learns_from_results(self):
        br = brain()
        r = GUN.select([cand(1, price=400, team="Cold", story={"Cold": -5})], br, [])[0]
        before = br["weights"]["due"]
        B.learn(br, dict(r, result="loss", pl=-1.0, segments=B.segment_keys(r)))
        self.assertLess(br["weights"]["due"], before)       # a losing "due" bet cools him on "due"
        self.assertEqual(br["segments"]["Signal: they're due"]["l"], 1)

    def test_voice(self):
        text = " ".join(GUN.reasoning(dict(r, units=1), brain(), f"s{i}") for i, r in
                        enumerate(GUN.evaluate([cand(i, price=300) for i in range(12)], brain())))
        self.assertRegex(text, r"\b([A-Za-z])-\1")          # the stutter
        self.assertIn("y'all", text)

    def test_cut_keeps_high_noon(self):
        cs = [cand(i, price=300 + i) for i in range(1, 7)] + [cand(20, price=1200)]
        card = GUN.select(cs, brain(), [])
        cut = GUN.cut(card, 3)
        self.assertEqual(len(cut), 3)
        self.assertEqual(cut[0]["tag"], "high noon")
        self.assertEqual(GUN.cut(card, 0), [])

    def test_stakes(self):
        self.assertEqual(GUN.stake({"price": 1500}, 0.1, 0.5, 1.0, []), 1.0)
        self.assertLessEqual(GUN.stake({"price": 600, "story": {"due": 5, "obvious": {}}}, 0.2, 0.3, 1.0, []), 1.5)
        u = GUN.stake({"price": 300, "story": {"due": 5, "obvious": {}}}, 0.3, 0.2, 1.0, [])
        self.assertTrue(1.0 <= u <= 3.0)

    def test_reasoning_tells_the_story(self):
        r = GUN.select([cand(1, price=600, team="Cold", story={"Cold": -4}, public=72)], brain(), [])[0]
        text = GUN.reasoning(r, brain(), "x")
        self.assertRegex(text, r"lost 4 straight|4 (straight )?losses")      # however he says it, the streak is there
        self.assertRegex(text, r"72% of (the|folks') (money|cash)")
        self.assertRegex(text, r"(?i)high noon")
        self.assertIn("ESPN", text)                                           # and where the story comes from


GAME = {"event_id": "g1", "source": "espn", "league": "NHL", "league_name": "NHL", "start": "2026-12-07T23:00Z",
        "away": {"name": "Utah Mammoth"}, "home": {"name": "Colorado Avalanche"},
        "markets": {("SPREAD", "home"): {"line": -1.5}, ("SPREAD", "away"): {"line": 1.5}}}


class Reads(unittest.TestCase):
    def test_tennis_sides(self):
        read = {"url": "u", "read_at": "t", "data": [{
            "id": "e1", "commence_time": "2026-12-07T23:00:00Z", "home_team": "Big Fav", "away_team": "Long Dog",
            "bookmakers": [{"title": "DraftKings", "markets": [{"key": "h2h", "outcomes": [
                {"name": "Big Fav", "price": -450}, {"name": "Long Dog", "price": 340}]}]},
                {"title": "FanDuel", "markets": [{"key": "h2h", "outcomes": [
                    {"name": "Big Fav", "price": -500}, {"name": "Long Dog", "price": 360}]}]}]}]}
        out = gunnin.tennis_candidates({"key": "tennis_wta_x", "title": "WTA X"}, read, lambda t: True)
        self.assertEqual(len(out), 1)
        r = out[0]
        self.assertEqual((r["team"], r["price"], r["book"], r["tour"], r["source"]), ("Long Dog", 360, "FanDuel", "wta", "tennis"))
        self.assertEqual(r["competitors"], ["Long Dog", "Big Fav"])
        self.assertLess(r["fair"], 1 / 4.6)

    def test_alt_spreads(self):
        read = {"url": "u", "read_at": "t", "data": {"bookmakers": [{"title": "DraftKings", "markets": [
            {"key": "alternate_spreads", "outcomes": [
                {"name": "Colorado Avalanche", "point": -2.5, "price": 240}, {"name": "Utah Mammoth", "point": 2.5, "price": -320},
                {"name": "Colorado Avalanche", "point": -3.5, "price": 450}, {"name": "Utah Mammoth", "point": 3.5, "price": -700},
                {"name": "Utah Mammoth", "point": -1.5, "price": 520}, {"name": "Colorado Avalanche", "point": 1.5, "price": -900}]}]}]}}
        out = gunnin.alt_candidates(GAME, read)
        picks = {r["pick"]: r["price"] for r in out}
        self.assertEqual(picks, {"Colorado Avalanche -3.5": 450, "Utah Mammoth -1.5": 520})
        self.assertTrue(all(r["alt_line"] and r["market"] == "SPREAD" for r in out))

    def test_anytime_props_one_way(self):
        read = {"url": "u", "read_at": "t", "data": {"bookmakers": [
            {"title": "DraftKings", "markets": [{"key": "player_goal_scorer_anytime", "outcomes": [
                {"name": "Yes", "description": "Logan Cooley", "price": 390},
                {"name": "Yes", "description": "Star Guy", "price": 120}]}]},
            {"title": "FanDuel", "markets": [{"key": "player_goal_scorer_anytime", "outcomes": [
                {"name": "Yes", "description": "Logan Cooley", "price": 430}]}]}]}}
        out = gunnin.prop_candidates(GAME, read)
        self.assertEqual(len(out), 1)
        r = out[0]
        self.assertEqual((r["pick"], r["price"], r["book"], r["line"]), ("Logan Cooley anytime goal", 430, "FanDuel", 0.5))
        self.assertEqual(r["prop"]["fair_from"], "one-way")
        self.assertAlmostEqual(r["fair"], round((1 / 4.9 + 1 / 5.3) / 2 * 0.92, 4))
        # an outlier long price can't rate better than its own implied chance
        read["data"]["bookmakers"][1]["markets"][0]["outcomes"][0]["price"] = 1500
        r = gunnin.prop_candidates(GAME, read)[0]
        self.assertEqual(r["price"], 1500)
        self.assertLessEqual(r["fair"], round(1 / 16, 4))

    def test_extras_budget_and_order(self):
        class Api:
            calls = []

            def tennis_sports(self):
                return [{"key": "tennis_atp_a", "title": "ATP A"}]

            def tennis_odds(self, key):
                self.calls.append(("tennis", key))
                return {"url": "u", "read_at": "t", "data": []}

            def events(self, lg):
                return [{"id": f"x{i}", "commence_time": "2026-12-07T23:00:00Z", "home_team": "Colorado Avalanche",
                         "away_team": "Utah Mammoth"} for i in range(1)]

            def event_odds(self, lg, eid, market):
                self.calls.append((lg, market))
                return {"url": "u", "read_at": "t", "data": {"bookmakers": []}}
        api = Api()
        games = [dict(GAME, event_id=f"g{i}") for i in range(6)]
        with mock.patch.object(gunnin, "streaks", return_value={}):
            out, drops, note = gunnin.extras(games, NOW, ok_time=lambda t: True, budget=4, api=api)
        self.assertEqual(len(api.calls), 4)
        self.assertEqual(api.calls[0], ("tennis", "tennis_atp_a"))
        self.assertEqual([c[1] for c in api.calls[1:3]], ["alternate_spreads"] * 2)
        self.assertEqual(api.calls[3][1], "player_goal_scorer_anytime")

    def test_no_key_means_free_board_only(self):
        with mock.patch.dict("os.environ", {"ODDS_API_KEY": ""}), \
                mock.patch.object(kalshiprops, "event_odds", return_value=None):   # and Kalshi has none either
            out, _, note = gunnin.extras([GAME], NOW)
        self.assertEqual(out, [])
        self.assertIn("no ODDS_API_KEY", note)


def summary(groups, done=True):
    return {"header": {"competitions": [{"status": {"type": {"name": "STATUS_FINAL" if done else "STATUS_IN_PROGRESS",
                                                              "completed": done}}}]},
            "boxscore": {"players": [{"statistics": groups}]}}


class Grading(unittest.TestCase):
    def test_nhl_anytime_goal(self):
        p = {"league": "NHL", "player": "Logan Cooley", "line": 0.5, "prop": {"stat": "G", "anytime": True}}
        grp = lambda g: [{"name": "forwards", "labels": ["BS", "G", "A"], "athletes": [
            {"athlete": {"displayName": "Logan Cooley"}, "stats": ["1", str(g), "0"]}]}]
        self.assertEqual(gunnin.settle_anytime(p, summary(grp(1)))["outcome"], "win")
        self.assertEqual(gunnin.settle_anytime(p, summary(grp(0)))["outcome"], "loss")
        self.assertEqual(gunnin.settle_anytime(dict(p, player="Nobody"), summary(grp(2)))["status"], "void")
        self.assertEqual(gunnin.settle_anytime(p, summary(grp(1), done=False))["status"], "pending")

    def test_nfl_anytime_td_counts_everything_but_passing(self):
        p = {"league": "NFL", "player": "Joe Back", "line": 0.5, "prop": {"stat": "TD", "anytime": True}}
        groups = [{"name": "passing", "labels": ["C/ATT", "YDS", "TD"], "athletes": [
                      {"athlete": {"displayName": "Joe Back"}, "stats": ["1/1", "20", "1"]}]},
                  {"name": "rushing", "labels": ["CAR", "YDS", "TD"], "athletes": [
                      {"athlete": {"displayName": "Joe Back"}, "stats": ["10", "40", "0"]}]}]
        self.assertEqual(gunnin.settle_anytime(p, summary(groups))["outcome"], "loss")
        groups.append({"name": "kickReturns", "labels": ["NO", "YDS", "TD"], "athletes": [
            {"athlete": {"displayName": "Joe Back"}, "stats": ["2", "99", "1"]}]})
        self.assertEqual(gunnin.settle_anytime(p, summary(groups))["outcome"], "win")

    def test_tennis(self):
        p = {"team": "Moise Kouame", "competitors": ["Pierluigi Basile", "Moise Kouame"]}
        comp = {"status": {"type": {"name": "STATUS_FINAL", "completed": True}},
                "competitors": [{"athlete": {"displayName": "Pierluigi Basile"}, "winner": False},
                                {"athlete": {"displayName": "Moise Kouame"}, "winner": True}]}
        self.assertEqual(gunnin.settle_tennis(p, comp, *p["competitors"])["outcome"], "win")
        self.assertEqual(gunnin.settle_tennis(dict(p, team="Pierluigi Basile"), comp, *p["competitors"])["outcome"], "loss")
        self.assertIsNone(gunnin.settle_tennis(p, comp, "Someone", "Else"))
        wo = dict(comp, notes=[{"text": "Basile w/o"}])
        self.assertEqual(gunnin.settle_tennis(p, wo, *p["competitors"])["status"], "void")

    def test_dispatch(self):
        with mock.patch.object(gunnin, "tennis_result", return_value="T"), \
                mock.patch.object(gunnin, "anytime_result", return_value="A"):
            self.assertEqual(engine.fetch_result({"source": "tennis"}), "T")
            self.assertEqual(engine.fetch_result({"source": "espn", "market": "PROP", "prop": {"anytime": True}}), "A")


class EqualCards(unittest.TestCase):
    def test_gunnin_is_held_to_the_posted_count_and_keeps_high_noon(self):
        st = {"bot": {}, "picks": [], "brain": brain()}
        cs = [cand(i, price=300 + i) for i in range(1, 8)] + [cand(30, price=900)]
        posted = {"joey": [{"id": f"j{i}"} for i in range(4)]}
        with mock.patch.object(engine, "verified_candidates", return_value=(cs, {})), \
                mock.patch.object(gunnin, "streaks", return_value={}):
            cards = engine.make_cards({"gunnin": st}, [], NOW, existing=posted)
        card = cards["gunnin"]
        self.assertEqual(len(card), 5)          # 5 each (from Dec 24, 2026): no longer held to a shorter posted card
        self.assertEqual(card[0]["tag"], "high noon")
        self.assertTrue(all(p["price"] >= 250 for p in card))
        self.assertTrue(card[0]["segments"][0].startswith("Play: High Noon"))
        self.assertIn("story", card[0])


if __name__ == "__main__":
    unittest.main()
