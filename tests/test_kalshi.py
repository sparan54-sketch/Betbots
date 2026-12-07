import unittest
from datetime import date
from unittest import mock

from betbots import kalshi, pricing

BOOK = {"url": "https://kalshi.com/markets/x", "fetched_from": "https://api.example/markets", "read_at": "2026-12-07T15:00:00+00:00"}


def mk(ticker, title, yes_sub, ya, yb, size=50, strike=None):
    m = {"ticker": ticker, "event_ticker": ticker.rsplit("-", 1)[0], "title": title, "yes_sub_title": yes_sub,
         "yes_ask_dollars": f"{ya:.4f}", "yes_bid_dollars": f"{yb:.4f}", "yes_ask_size_fp": str(size),
         "yes_bid_size_fp": str(size)}
    if strike is not None:
        m["floor_strike"] = strike
    return m


GAME = {"ML": [mk("KXNCAAWBGAME-26DEC07KENTMICH-KENT", "Kent St. wins", "Kent St.", 0.30, 0.27),
               mk("KXNCAAWBGAME-26DEC07KENTMICH-MICH", "Michigan wins", "Michigan", 0.72, 0.69)],
        "SPREAD": [mk("KXNCAAWBSPREAD-26DEC07KENTMICH-MICH7", "Michigan wins by over 6.5 points", "", 0.52, 0.48, strike=6.5),
                   mk("KXNCAAWBSPREAD-26DEC07KENTMICH-MICH12", "Michigan wins by over 11.5 points", "", 0.35, 0.31, strike=11.5)],
        "TOTAL": [mk("KXNCAAWBTOTAL-26DEC07KENTMICH-150", "Full Game: Over 149.5 points scored", "", 0.49, 0.45, strike=149.5)]}
ESPN = {"league": "NCAAW", "source": "espn", "start": "2026-12-08T00:00Z",
        "home": {"name": "Michigan Wolverines", "location": "Michigan", "short": "Michigan"},
        "away": {"name": "Kent State Golden Flashes", "location": "Kent State", "short": "Kent State"}}


WNBA = {"ML": [mk("KXWNBAGAME-26DEC07LACLAL-LAC", "Los Angeles C wins", "Los Angeles C", 0.45, 0.42),
              mk("KXWNBAGAME-26DEC07LACLAL-LAL", "Los Angeles L wins", "Los Angeles L", 0.57, 0.54)],
       "SPREAD": [], "TOTAL": []}
EPL = {"ML": [mk("KXEPLGAME-26DEC07CFCAVL-CFC", "Chelsea wins", "Chelsea", 0.50, 0.47),
              mk("KXEPLGAME-26DEC07CFCAVL-AVL", "Aston Villa wins", "Aston Villa", 0.28, 0.25),
              mk("KXEPLGAME-26DEC07CFCAVL-TIE", "Tie is the result", "Tie", 0.26, 0.22)],
       "SPREAD": [mk("KXEPLSPREAD-26DEC07CFCAVL-CFC2", "Chelsea wins by more than 1.5 goals?",
                     "Chelsea wins by more than 1.5 goals", 0.25, 0.22, strike=1.5)],
       "TOTAL": []}
BY = {"NCAAWB": GAME, "WNBA": WNBA, "EPL": EPL, "NBA": WNBA}


def fake_read(ticker):
    for prefix, book in BY.items():
        for market, kind in kalshi.KINDS.items():
            if ticker == f"KX{prefix}{kind}":
                return {**BOOK, "markets": book[market]}
    return None


class Prices(unittest.TestCase):
    def test_fee_is_in_the_price(self):
        self.assertAlmostEqual(kalshi.cost(0.5), 0.5175)
        self.assertEqual(kalshi.american(0.5), -107)          # 50c + fee is worse than even money
        self.assertEqual(kalshi.american(0.30), 218)          # 30c + 1.47c fee

    def test_only_really_tradable_sides(self):
        self.assertIsNotNone(kalshi.buy(mk("T-1", "", "", 0.40, 0.37), "yes"))
        self.assertIsNone(kalshi.buy(mk("T-1", "", "", 0.40, 0.37, size=3), "yes"))     # too few contracts
        self.assertIsNone(kalshi.buy(mk("T-1", "", "", 0.40, 0.20), "yes"))             # bid/ask gap too wide
        self.assertEqual(kalshi.buy(mk("T-1", "", "", 0.40, 0.37), "no")[0], 0.63)     # NO = 1 - YES bid

    def test_school_names(self):
        self.assertEqual(kalshi.norm("Kent St."), kalshi.norm("Kent State"))
        self.assertEqual(kalshi.norm("St. Mary's"), kalshi.norm("Saint Mary's"))
        self.assertNotEqual(kalshi.norm("Michigan"), kalshi.norm("Michigan St."))
        self.assertTrue(kalshi._close("Grambling St.", {"location": "Grambling"}))
        self.assertTrue(kalshi._close("University at Albany", {"location": "UAlbany"}))


class Board(unittest.TestCase):
    def setUp(self):
        kalshi._cache.clear()

    def test_board_matches_the_game_and_uses_main_lines(self):
        with mock.patch.object(kalshi, "read", side_effect=fake_read):
            b = kalshi.board(ESPN, date(2026, 12, 7))
        m = b["markets"]
        self.assertEqual(m[("ML", "home")]["price"], kalshi.american(0.72))
        self.assertEqual(m[("ML", "away")]["price"], kalshi.american(0.30))
        self.assertEqual((m[("SPREAD", "home")]["line"], m[("SPREAD", "away")]["line"]), (-6.5, 6.5))   # closest to 50/50
        self.assertEqual(m[("SPREAD", "away")]["price"], kalshi.american(0.52))                           # NO = 1 - 0.48
        self.assertEqual(m[("TOTAL", "over")]["line"], 149.5)
        self.assertTrue(all(q["book"] == "Kalshi" and q["source_name"] == "Kalshi" for q in b["quotes"]))

    def test_no_match_no_board(self):
        other = {**ESPN, "home": {"name": "Purdue Boilermakers", "location": "Purdue", "short": "Purdue"}}
        with mock.patch.object(kalshi, "read", side_effect=fake_read):
            self.assertIsNone(kalshi.board(other, date(2026, 12, 7)))

    def test_same_city_teams_by_nickname_letter(self):
        game = {"league": "WNBA", "source": "espn", "start": "2026-12-08T03:30Z",
                "home": {"name": "Los Angeles Lakers", "location": "Los Angeles", "short": "Lakers"},
                "away": {"name": "LA Clippers", "location": "LA", "short": "Clippers"}}
        with mock.patch.object(kalshi, "read", side_effect=fake_read):
            q = {x["side"]: x["price"] for x in kalshi.quotes(game, date(2026, 12, 7)) if x["market"] == "ML"}
            self.assertEqual(q, {"home": kalshi.american(0.57), "away": kalshi.american(0.45)})
            # never for men's American sports, even when Kalshi lists the game
            for league in ("NFL", "NCAAF", "NBA", "NCAAB", "NHL", "MLB", "MLS"):
                self.assertEqual(kalshi.quotes({**game, "league": league}, date(2026, 12, 7)), [])
                self.assertFalse(pricing.board_from_kalshi({**game, "league": league}))

    def test_soccer_draw_and_more_than_spreads(self):
        game = {"league": "EPL", "source": "espn", "start": "2026-12-07T17:30Z",
                "home": {"name": "Chelsea", "location": "Chelsea", "short": "Chelsea"},
                "away": {"name": "Aston Villa", "location": "Aston Villa", "short": "Aston Villa"}}
        with mock.patch.object(kalshi, "read", side_effect=fake_read):
            qs = kalshi.quotes(game, date(2026, 12, 7))
        self.assertIn(("ML", "draw"), {(q["market"], q["side"]) for q in qs})
        self.assertIn(("SPREAD", "home", -1.5), {(q["market"], q["side"], q["line"]) for q in qs})
        self.assertIn(("SPREAD", "away", 1.5), {(q["market"], q["side"], q["line"]) for q in qs})

    def test_kalshi_competes_with_sportsbooks(self):
        game = {**ESPN, "event_id": "1", "markets": {("ML", "away"): {"price": 200, "line": None},
                                                     ("ML", "home"): {"price": -250, "line": None}}}
        with mock.patch.object(kalshi, "read", side_effect=fake_read), \
                mock.patch.object(pricing, "an_page", return_value=None):
            quotes = pricing.gather(game)
        self.assertEqual({q["book"] for q in quotes}, {"DraftKings", "Kalshi"})
        c = {"market": "ML", "side": "away", "line": None, "fair": 0.3, "team": "Kent State Golden Flashes",
             "pick": "Kent State Golden Flashes ML"}
        v, _ = pricing.verify(c, quotes)
        self.assertEqual(v["book"], "Kalshi")                   # +218 beats DraftKings' +200
        quotes.append({"book": "bet365 NJ", "market": "ML", "side": "away", "price": 190, "line": None,
                       "source_url": "u", "source_name": "Action Network", "fetched_from": "u", "read_at": "t"})
        v, _ = pricing.verify(c, quotes)
        self.assertEqual(v["book"], "bet365 NJ")                # bet365/Stake still come first

    def test_board_when_no_sportsbook_and_verified_like_any_book(self):
        with mock.patch.object(kalshi, "read", side_effect=fake_read):
            self.assertFalse(pricing.board_from_kalshi({**ESPN, "league": "CS2"}))
            g = dict(ESPN)
            self.assertTrue(pricing.board_from_kalshi(g))
        self.assertEqual(g["lines_from"], "Kalshi")
        quotes = pricing.gather(g)
        c = {"market": "ML", "side": "away", "line": None, "fair": 0.3, "team": "Kent State Golden Flashes",
             "pick": "Kent State Golden Flashes ML"}
        v, why = pricing.verify(c, quotes)
        self.assertIsNone(why)
        self.assertEqual((v["book"], v["price"]), ("Kalshi", kalshi.american(0.30)))
        self.assertLess(v["fair"], 0.32)


if __name__ == "__main__":
    unittest.main()
