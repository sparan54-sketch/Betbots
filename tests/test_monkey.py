import unittest
from datetime import datetime, timezone

from betbots import brain as B
from betbots import monkey
from betbots.personas import BOTS

M = BOTS["monkey"]
NOW = datetime(2026, 12, 18, 15, 0, tzinfo=timezone.utc)


def standings(rows):
    """ESPN standings shape: rows of (team id, points for, points against, games)."""
    return {"children": [{"standings": {"entries": [
        {"team": {"id": t}, "stats": [{"name": "pointsFor", "value": pf}, {"name": "pointsAgainst", "value": pa},
                                      {"name": "gamesPlayed", "value": gp}]} for t, pf, pa, gp in rows]}}]}


NBA = standings([("1", 120 * 30, 105 * 30, 30), ("2", 105 * 30, 120 * 30, 30), ("3", 112 * 30, 112 * 30, 30),
                 ("4", 113 * 30, 113 * 30, 30)])


def game(eid, league, home, away, spread=None, total=None, start="2026-12-19T00:00Z"):
    mk = {}
    if spread is not None:
        mk[("SPREAD", "home")] = {"price": -110, "line": spread}
        mk[("SPREAD", "away")] = {"price": -110, "line": -spread}
    if total is not None:
        mk[("TOTAL", "over")] = {"price": -110, "line": total}
    return {"event_id": eid, "league": league, "league_name": league, "family": "basketball", "start": start,
            "home": {"id": home, "name": f"Team {home}"}, "away": {"id": away, "name": f"Team {away}"}, "markets": mk}


def cand(g, market, side, line, price=-110, fair=0.5):
    team = g[side]["name"] if side in ("home", "away") else None
    return {"event_id": g["event_id"], "source": "espn", "league": g["league"], "league_name": g["league_name"],
            "start": g["start"], "matchup": f"{g['away']['name']} @ {g['home']['name']}", "market": market,
            "side": side, "team": team, "pick": f"{team or side} {line:+g}", "line": line, "open_line": None,
            "price": price, "open_price": None, "implied": 0.52, "fair": fair, "raw_move": 0.0, "raw_rec": 0.0,
            "bucket": "b", "features": {"move": 0.0, "rec": 0.0, "dog": 0.0, "home": 0.0, "over": 0.0, "long": 0.0},
            "book": "DraftKings", "source_name": "x", "source_url": "u", "fetched_from": "u", "read_at": "t",
            "books_checked": []}


def board(played_yesterday):
    return lambda lg, d: {"events": [{"competitions": [{"competitors": [{"team": {"id": t}} for t in played_yesterday]}]}]}


class Orders(unittest.TestCase):
    def test_cs2_tier_one_only(self):
        self.assertTrue(monkey.tier1_cs2({"league_name": "CS2 - IEM Katowice 2027"}))
        self.assertTrue(monkey.tier1_cs2({"league_name": "CS2 - BLAST Premier World Final"}))
        self.assertFalse(monkey.tier1_cs2({"league_name": "CS2 - ESL Challenger League Season 52: Europe"}))
        self.assertFalse(monkey.tier1_cs2({"league_name": "CS2 - European Pro League Series 11"}))
        self.assertFalse(monkey.tier1_cs2({"league_name": "CS2 - IEM Katowice 2027 Closed Qualifier"}))

    def test_soccer_only_in_his_seven_leagues_and_nothing_past_400(self):
        fam = {"1": "soccer", "2": "soccer", "3": "basketball"}
        self.assertTrue(monkey.allowed({"event_id": "1", "league": "EPL", "league_name": "Premier League", "price": 150}, fam))
        self.assertFalse(monkey.allowed({"event_id": "2", "league": "WCQ", "league_name": "World Cup Qualifying", "price": 150}, fam))
        for lg in ("EPL", "LALIGA", "LIGUE1", "MLS", "UCL", "SERIEA", "BUNDESLIGA"):
            self.assertTrue(monkey.allowed({"event_id": "1", "league": lg, "league_name": lg, "price": 120}, fam), lg)
        self.assertFalse(monkey.allowed({"event_id": "1", "league": "EREDIVISIE", "league_name": "Eredivisie", "price": 120}, fam))
        self.assertFalse(monkey.allowed({"event_id": "1", "league": "UCL", "league_name": "UEFA Nations League", "price": 120}, fam))
        self.assertFalse(monkey.allowed({"event_id": "3", "league": "NBA", "league_name": "NBA", "price": 410}, fam))
        self.assertEqual(M.odds_range, (-175, 400))


class ScoreSheet(unittest.TestCase):
    def setUp(self):
        monkey._ratings.clear()

    def test_projection_and_the_lock(self):
        g1 = game("g1", "NBA", "1", "2", spread=-6.5, total=225.5)     # strong home team, line too short
        g2 = game("g2", "NBA", "3", "4", spread=-1.5)
        cands = [cand(g1, "SPREAD", "home", -6.5), cand(g1, "SPREAD", "away", 6.5),
                 cand(g2, "SPREAD", "home", -1.5), cand(g2, "SPREAD", "away", 1.5)]
        out, sheet, tired = monkey.annotate(cands, [g1, g2], fetch_standings=lambda u: NBA, fetch_board=board([]))
        p = next(c for c in out if c["event_id"] == "g1" and c["side"] == "home")["projection"]
        self.assertGreater(p["home"] - p["away"], 6.5)                 # projects a bigger win than the line
        self.assertGreater(p["cover"], 0)
        self.assertEqual(sheet[0]["event_id"], "g1")
        self.assertEqual(sheet[0]["best"]["pick"], "Team 1 -6.5")
        card = M.select(out, B.new_brain(M.prior), [])
        self.assertEqual(card[0]["tag"], "lock")
        self.assertEqual(card[0]["pick"], "Team 1 -6.5")
        self.assertIn(card[0]["units"], (2.0, 3.0))
        self.assertEqual(B.segment_keys(card[0])[0], "Play: The Lock")
        why = M.reasoning(card[0], B.new_brain(M.prior), "s")
        self.assertIn("Score Sheet: Team 2", why)
        cut = M.cut(list(reversed(card)), 1)
        self.assertEqual(cut[0]["tag"], "lock")

    def test_back_to_back_rest_edge_and_tracker(self):
        g = game("g3", "NBA", "3", "4", spread=-1.5)
        cands = [cand(g, "SPREAD", "home", -1.5), cand(g, "SPREAD", "away", 1.5)]
        out, sheet, tired = monkey.annotate(cands, [g], fetch_standings=lambda u: NBA, fetch_board=board(["4"]))
        self.assertEqual(tired["g3"], {"home": False, "away": True})
        home = next(c for c in out if c["side"] == "home")
        away = next(c for c in out if c["side"] == "away")
        self.assertEqual((home["features"]["rest"], away["features"]["rest"]), (1.0, -1.0))
        self.assertEqual(sheet[0]["b2b"], ["Team 4"])
        self.assertIn("Rest: backed rested team vs a back-to-back", B.segment_keys(home))
        st = {}
        monkey.track_b2b(st, [g], tired, "2026-12-18")
        monkey.settle_b2b(st, NOW.replace(day=20), result=lambda lg, e: {"status": "final", "home": 110, "away": 100})
        self.assertEqual(monkey.b2b_trend(st), {"su": [0, 1], "ats": [0, 1, 0]})   # tired road team lost by 10, +1.5


if __name__ == "__main__":
    unittest.main()
