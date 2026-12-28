import unittest
from datetime import datetime, timezone
from unittest import mock

from betbots import altlines, bigboys, engine, kalshiprops
from betbots import brain as B
from betbots.personas import BOTS
from tests.test_joey_prop import odds

BIG = BOTS["bigboys"]
NOW = datetime(2026, 12, 15, 15, 0, tzinfo=timezone.utc)


def P(name, weight, college=None, country="USA", city=None):
    return {"name": name, "weight": weight, "college": college, "country": country, "city": city, "pos": None}


ROSTERS = {
    # game 2 (NBA): a 290-lb center, a Villanova guard, a Penn State forward (not Philly)
    "A2": [P("Huge Center", 290, "Kansas"), P("Nova Guard", 205, "Villanova")],
    "H2": [P("Lion Forward", 240, "Penn State"), P("Small Guard", 180, "Duke")],
    # game 3 (NHL): a Russian winger and a heavier Canadian defenseman
    "A3": [P("Ivan Sniper", 200, country="RUS", city="Moscow")],
    "H3": [P("Big Dman", 232, country="CAN")],
    # game 4 (NBA): nobody from Philly, nobody Russian
    "A4": [P("Plain Big", 260, "UCLA")], "H4": [P("Plain Small", 190, "Duke")],
}


def roster_of(league, tid):
    return ROSTERS.get(tid, [])


def game(i, league, hour):
    return {"event_id": str(i), "source": "espn", "league": league, "league_name": league,
            "start": f"2026-12-15T{hour:02d}:00Z", "away": {"name": f"Away {i}", "id": f"A{i}"},
            "home": {"name": f"Home {i}", "id": f"H{i}"}}


GAMES = [game(2, "NBA", 23), game(3, "NHL", 20), game(4, "NBA", 21)]


def evs(league):
    return [{"id": f"oa{g['event_id']}", "home_team": g["home"]["name"], "away_team": g["away"]["name"],
             "commence_time": g["start"].replace("Z", ":00Z")} for g in GAMES]
BOARD = {
    "oa2": odds([("player_rebounds", "Huge Center", 11.5, -120, -110), ("player_points", "Nova Guard", 12.5, -115, -115),
                 ("player_points", "Lion Forward", 15.5, -110, -120), ("player_points", "Not Rostered", 9.5, -110, -110)]),
    "oa3": odds([("player_shots_on_goal", "Ivan Sniper", 2.5, -130, 100),
                 ("player_shots_on_goal", "Big Dman", 1.5, -125, -105)]),
    "oa4": odds([("player_points", "Plain Big", 16.5, -110, -110)]),
}


def cands(games=GAMES, board=BOARD):
    with mock.patch.object(altlines, "api_key", return_value="k"):
        return bigboys.candidates(games, NOW, fetch=lambda lg, e: board[e], list_events=evs, roster_of=roster_of)


def st():
    return {"picks": [], "brain": B.new_brain(BIG.prior)}


class Rosters(unittest.TestCase):
    def test_philly_schools_and_russians(self):
        self.assertEqual([bigboys.philly_school(c) for c in ("Villanova", "Temple", "Pennsylvania", "Saint Joseph's",
                                                             "La Salle", "Drexel", "Penn State", None)],
                         ["Villanova", "Temple", "Penn", "Saint Joseph's", "La Salle", "Drexel", None, None])
        self.assertTrue(bigboys.is_russian({"country": "RUS"}, "NHL"))
        self.assertFalse(bigboys.is_russian({"country": "RUS"}, "NBA"))   # his Russian pick is hockey only

    def test_heavy_scale(self):
        self.assertEqual(bigboys.heavy(285, "NBA"), 1.0)
        self.assertEqual(bigboys.heavy(200, "NBA"), 0.0)
        self.assertEqual(bigboys.heavy(225, "NHL"), 0.5)


class Reads(unittest.TestCase):
    def test_tags_weights_heaviest_and_read_order(self):
        read = []
        rows, note = cands()
        self.assertIsNone(note)
        by = {(r["player"], r["side"]): r for r in rows}
        self.assertNotIn(("Not Rostered", "over"), by)             # he only bets players he can weigh
        self.assertTrue(by[("Huge Center", "over")]["heaviest"])
        self.assertFalse(by[("Nova Guard", "over")]["heaviest"])
        self.assertEqual(by[("Nova Guard", "over")]["school"], "Villanova")
        self.assertIsNone(by[("Lion Forward", "over")]["school"])  # Penn State isn't in Philly
        self.assertEqual(by[("Ivan Sniper", "over")]["birthplace"], "Moscow, Russia")
        self.assertTrue(by[("Big Dman", "over")]["heaviest"])
        self.assertEqual(by[("Huge Center", "over")]["features"]["heavy"], 1.0)

        def fetch(lg, e):
            read.append(e)
            return BOARD[e]
        with mock.patch.object(altlines, "api_key", return_value="k"):
            bigboys.candidates(GAMES, NOW, fetch=fetch, list_events=evs, roster_of=roster_of, budget=4)
        self.assertEqual(read, ["oa2", "oa3"])   # Philly game first, then the Russian's NHL game; 3+1 credits

    def test_no_key_and_low_credits(self):
        with mock.patch.object(altlines, "api_key", return_value=None), \
                mock.patch.object(kalshiprops, "event_odds", return_value=None):   # Kalshi has nothing either
            self.assertEqual(bigboys.candidates(GAMES, NOW, roster_of=roster_of)[0], [])
        with mock.patch.dict(altlines.CREDITS, {"left": 10}), mock.patch.object(altlines, "api_key", return_value="k"):
            rows, note = bigboys.candidates(GAMES, NOW, list_events=evs, roster_of=roster_of,
                                            fetch=lambda lg, e: self.fail("no reads when credits are low"))
        self.assertIn("props paused", note)


def fb_board(rows, n_fill=8, title="FanDuel"):
    """rows: (player, price) -> one book's first-basket board, padded to a full starting ten."""
    outs = [{"name": "Yes", "description": pl, "price": pr} for pl, pr in rows]
    outs += [{"name": "Yes", "description": f"Starter {i}", "price": 900} for i in range(n_fill)]
    return {"url": "https://api.the-odds-api.com/fb", "read_at": "2026-12-15T14:00:00+00:00",
            "bookmakers": [{"title": title, "markets": [{"key": bigboys.FB_MARKET, "outcomes": outs}]}]}


def fb_cands():
    boards = {"oa2": fb_board([("Huge Center", 340), ("Nova Guard", 800)]), "oa4": fb_board([("Plain Big", 500)])}
    with mock.patch.object(altlines, "api_key", return_value="k"):
        return bigboys.first_basket_candidates(GAMES, NOW, fetch=lambda e: boards[e], list_events=evs,
                                               roster_of=roster_of)


def pbp(plays, box=(("1", "Huge Center"), ("2", "Nova Guard"))):
    return {"header": {"competitions": [{"status": {"type": {"name": "STATUS_FINAL", "completed": True}}}]},
            "boxscore": {"players": [{"statistics": [{"athletes": [{"athlete": {"id": i, "displayName": n}, "stats": ["10"]}
                                                                    for i, n in box]}]}]},
            "plays": plays}


class FirstBasket(unittest.TestCase):
    def test_fair_chance_spreads_the_margin_over_the_board(self):
        q = bigboys.fb_quotes(fb_board([("Huge Center", 340)]), -175, 1000)
        total = 1 / 4.4 + 8 * (1 / 10)
        self.assertAlmostEqual(q["Huge Center"]["fair"], round((1 / 4.4) / total, 4))
        self.assertLess(q["Huge Center"]["fair"], 1 / 4.4)
        self.assertEqual(q["Huge Center"]["listed"], 9)
        self.assertEqual(bigboys.fb_quotes(fb_board([("Huge Center", 340)], n_fill=3), -175, 1000), {})  # too few listed
        self.assertNotIn("Huge Center", bigboys.fb_quotes(fb_board([("Huge Center", 1400)]), -175, 1000))  # past +1000

    def test_candidates_only_on_players_he_can_weigh(self):
        rows, note = fb_cands()
        self.assertIsNone(note)
        self.assertEqual(sorted(r["player"] for r in rows), ["Huge Center", "Nova Guard", "Plain Big"])
        r = next(r for r in rows if r["player"] == "Huge Center")
        self.assertEqual((r["pick"], r["market"], r["prop"]["first_basket"]), ("Huge Center first basket", "PROP", True))
        self.assertEqual(r["features"]["heavy"], 1.0)

    def test_graded_on_the_first_made_field_goal(self):
        ft = {"scoringPlay": True, "scoreValue": 1, "type": {"text": "Free Throw - 1 of 2"}, "participants": [{"athlete": {"id": "2"}}]}
        jump = {"text": "Mitchell vs Center (gains possession)", "scoringPlay": False, "type": {"text": "Jumpball"}}
        dunk = {"text": "Huge Center makes dunk", "scoringPlay": True, "scoreValue": 2, "type": {"text": "Dunk Shot"},
                "participants": [{"athlete": {"id": "1"}}]}
        p = {"player": "Huge Center"}
        self.assertEqual(bigboys.settle_first_basket(p, pbp([jump, ft, dunk]))["outcome"], "win")   # free throws don't count
        self.assertEqual(bigboys.settle_first_basket({"player": "Nova Guard"}, pbp([dunk]))["outcome"], "loss")
        self.assertEqual(bigboys.settle_first_basket({"player": "Bench Guy"}, pbp([dunk]))["status"], "void")
        from betbots import engine as E
        with mock.patch.object(bigboys, "first_basket_result", return_value={"status": "x"}) as fr:
            E.fetch_result({"market": "PROP", "prop": {"first_basket": True}, "source": "espn"})
        fr.assert_called_once()


class Card(unittest.TestCase):
    def test_philly_and_russian_first_then_one_heaviest(self):
        card = BIG.select(cands()[0], st()["brain"], [])
        tags = [r.get("tag") for r in card]
        self.assertEqual(tags[:2], ["philly grad", "russian"])
        self.assertEqual(card[0]["player"], "Nova Guard")
        self.assertEqual(card[1]["player"], "Ivan Sniper")
        rest = card[2:]
        self.assertNotIn("first basket", tags)   # none priced in this board
        self.assertEqual([r["player"] for r in rest], ["Plain Big"])   # one heaviest; games 2 and 3 carry a special
        self.assertEqual(rest[0]["tag"], "heaviest")   # and no lightest: Nova Guard, his team's lightest, is taken
        self.assertTrue(all(1 <= r["units"] <= 3 for r in card))
        self.assertIsNone(BIG.last_note)

    def test_one_heaviest_and_one_lightest_on_a_team(self):
        ROSTERS["A4"].append(P("Tiny Guard", 175, "Arizona"))
        ROSTERS["A4"].append(P("Mid Wing", 215, "Oregon"))
        board = dict(BOARD, oa4=odds([("player_points", "Plain Big", 16.5, -110, -110),
                                      ("player_points", "Tiny Guard", 8.5, -110, -110),
                                      ("player_assists", "Mid Wing", 3.5, -110, -110),
                                      ("player_points", "Plain Small", 10.5, -110, -110)]))
        try:
            rows, _ = cands(board=board)
        finally:
            del ROSTERS["A4"][1:]
        light = {r["player"] for r in rows if r.get("lightest")}
        self.assertEqual(light, {"Nova Guard", "Tiny Guard"})   # Plain Small is alone on his team: not tagged
        card = BIG.select(rows, st()["brain"], [])
        self.assertEqual([r["tag"] for r in card], ["philly grad", "russian", "heaviest", "lightest"])
        self.assertEqual(len([r for r in card if r.get("heaviest") and r["tag"] != "philly grad"]), 1)
        lt = card[3]
        self.assertEqual((lt["player"], lt["signal"]), ("Tiny Guard", "lightest on his team"))
        self.assertEqual(B.segment_keys(lt)[0], "Play: Lightest on team")
        self.assertIn("the lightest player on his team with a prop posted", BIG.reasoning(lt, st()["brain"], "s"))
        self.assertEqual(BIG.cut(list(reversed(card)), 3)[-1]["tag"], "heaviest")

    def test_missing_specials_are_noted(self):
        rows, _ = cands(games=[GAMES[2]])
        card = BIG.select(rows, st()["brain"], [])
        self.assertEqual([r["player"] for r in card], ["Plain Big"])
        who = bigboys.eligible([GAMES[2]], NOW, roster_of=roster_of)
        self.assertEqual(bigboys.special_notes(rows, who),
                         ["No Philly-college grad pick today: none plays in today's NBA or NFL games.",
                          "No Russian hockey player pick today: none plays in today's NHL games."])
        who = bigboys.eligible(GAMES, NOW, roster_of=roster_of)
        self.assertEqual(who, {"philly": {"Nova Guard"}, "russian": {"Ivan Sniper"}})
        self.assertEqual(bigboys.special_notes(rows, who)[0],
                         "No Philly-college grad pick today: no prop on Nova Guard was priced in his range.")
        self.assertEqual(bigboys.special_notes(cands()[0], who), [])

    def test_big_side_tops_up_a_thin_board(self):
        line = lambda eid, team, side: {"event_id": eid, "source": "espn", "league": "NBA", "league_name": "NBA",
                                        "start": "2026-12-15T23:00Z", "matchup": "m", "market": "ML", "side": side,
                                        "team": team, "pick": f"{team} ML", "line": None, "open_line": None,
                                        "price": 120, "open_price": 120, "implied": 0.45, "fair": 0.44,
                                        "raw_move": 0.0, "raw_rec": 0.0, "bucket": "b",
                                        "features": {"move": 0, "rec": 0, "dog": 1, "home": 0, "over": 0, "long": 0},
                                        "book": "b", "source_name": "ESPN", "source_url": "u", "fetched_from": "u",
                                        "read_at": "t", "books_checked": []}
        sides = bigboys.big_sides([line("4", "Away 4", "away"), line("4", "Home 4", "home")], GAMES, roster_of)
        self.assertEqual([s["team"] for s in sides], ["Away 4"])         # Plain Big (260) outweighs Plain Small
        self.assertEqual(sides[0]["big_side"]["weight"], 260)
        card = BIG.select(sides, st()["brain"], [])
        self.assertTrue(card and card[0]["fallback"] and card[0]["signal"] == "the big side")

    def test_first_basket_is_a_daily_special(self):
        card = BIG.select(cands()[0] + fb_cands()[0], st()["brain"], [])
        fb = [r for r in card if r.get("tag") == "first basket"]
        self.assertEqual(len(fb), 1)
        self.assertNotEqual(fb[0]["player"], "Nova Guard")      # already his Philly-grad pick
        self.assertEqual(fb[0]["units"], 1.0)
        self.assertEqual(B.segment_keys(fb[0])[0], "Play: First basket")
        self.assertIn("first made field goal", BIG.reasoning(fb[0], st()["brain"], "s"))
        cut = BIG.cut(list(reversed(card)), 3)
        self.assertEqual({r["tag"] for r in cut}, {"philly grad", "russian", "first basket"})
        self.assertEqual(bigboys.special_notes(fb_cands()[0], {"philly": {"Nova Guard"}, "russian": set()})[0],
                         "No Philly-college grad pick today: no prop on Nova Guard was priced in his range.")

    def test_cut_keeps_the_specials(self):
        card = BIG.select(cands()[0], st()["brain"], [])
        cut = BIG.cut(list(reversed(card)), 2)
        self.assertEqual({r["tag"] for r in cut}, {"philly grad", "russian"})

    def test_voice_and_reasoning(self):
        card = BIG.select(cands()[0], st()["brain"], [])
        why = BIG.reasoning(card[0], st()["brain"], "s")
        self.assertIn("Philly grad: played college ball at Villanova", why)
        self.assertIn("205 lbs", why)
        why = BIG.reasoning(card[1], st()["brain"], "s")
        self.assertIn("born in Moscow, Russia", why)


class Memory(unittest.TestCase):
    def test_own_segments_and_props_train_his_weights(self):
        r = BIG.select(cands()[0], st()["brain"], [])[0]
        self.assertEqual(B.segment_keys(r)[0], "Play: Philly grad")
        br = B.new_brain(BIG.prior)
        before = dict(br["weights"])
        B.learn(br, dict(r, result="loss", units=1.0, pl=-1.0, segments=B.segment_keys(r)))
        self.assertLess(br["weights"]["philly"], before["philly"])
        joey = B.new_brain(BOTS["joey"].prior)          # Joey's props still never move his weights
        jb = dict(joey["weights"])
        B.learn(joey, dict(r, bigboy=False, result="loss", units=1.0, pl=-1.0, segments=["x"]))
        self.assertEqual(joey["weights"], jb)


class EqualCards(unittest.TestCase):
    def cards(self, size):
        from tests.test_equal_cards import row
        r = lambda i: dict(row(i), raw_move=0.0, raw_rec=0.0, team="B")
        mine = BIG.select(cands()[0], st()["brain"], [])
        ranked = {"kok": [r(100 + i) for i in range(2)], "bigboys": mine}
        states = {s: {"picks": [], "brain": B.new_brain(BOTS[s].prior)} for s in ranked}
        with mock.patch.object(engine, "choose", side_effect=lambda bot, st, g, *a: ranked[bot.slug]), \
                mock.patch.object(engine, "CARD_SIZE", size):
            return mine, engine.make_cards(states, [], NOW)

    def test_a_shorter_card_elsewhere_never_shrinks_his(self):
        """RULE (Dec 24, 2026): five each. Before that, every card was cut down to the shortest one."""
        self.assertEqual(engine.CARD_SIZE, 5)
        mine, cards = self.cards(5)
        self.assertEqual(len(cards["kok"]), 2)
        self.assertEqual(len(mine), 3)                      # all this small board has for him
        self.assertEqual(len(cards["bigboys"]), 3)

    def test_a_cut_keeps_his_daily_specials(self):
        _, cards = self.cards(2)
        self.assertEqual({p["tag"] for p in cards["bigboys"]}, {"philly grad", "russian"})
        self.assertEqual(len(cards["bigboys"]), 2)
        p = cards["bigboys"][0]
        self.assertTrue(p["bigboy"] and p["weight"] and p["segments"][0].startswith("Play: "))


if __name__ == "__main__":
    unittest.main()
