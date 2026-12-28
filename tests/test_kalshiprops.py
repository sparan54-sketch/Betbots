"""Kalshi player props, the free backup when The Odds API is out of credits (Dec 28, 2026: Joe asked why the bots
had no props when Kalshi lists them). Saved market shapes only: these tests never read Kalshi live."""
import unittest
from unittest import mock

from betbots import altlines, bigboys, gunnin, joeyprops, kalshiprops, props

CLEBOS = "the Cleveland vs Boston Pro Basketball game originally scheduled for Dec 28, 2026"


def mk(series, event, title, strike, ya, yb, vol=100, size=50, game=CLEBOS):
    return {"ticker": f"{series}-{event}-X{strike}", "event_ticker": f"{series}-{event}", "title": title,
            "floor_strike": strike, "yes_ask_dollars": f"{ya:.4f}", "yes_bid_dollars": f"{yb:.4f}",
            "yes_ask_size_fp": str(size), "yes_bid_size_fp": str(size), "volume_fp": f"{vol:.2f}",
            "rules_primary": f"If the player records it in {game}, then the market resolves to Yes."}


PTS = [mk("KXNBAPTS", "26DEC28CLEBOS", "Donovan Mitchell: 25+ points", 24.5, 0.52, 0.49),
       mk("KXNBAPTS", "26DEC28CLEBOS", "Donovan Mitchell: 30+ points", 29.5, 0.30, 0.27),
       mk("KXNBAPTS", "26DEC28CLEBOS", "Jaylen Brown: 20+ points", 19.5, 0.60, 0.57, vol=3),       # barely traded
       mk("KXNBAPTS", "26DEC28CLEBOS", "Jayson Tatum: 25+ points", 24.5, 0.50, 0.30),              # 20c gap
       mk("KXNBAPTS", "26DEC28MINDEN", "Nikola Jokic: 30+ points", 29.5, 0.55, 0.52,
          game="the Minnesota vs Denver Pro Basketball game originally scheduled for Dec 28, 2026")]
GOALS = [mk("KXNHLGOAL", "26DEC28PHIPIT", "Travis Konecny: 1+ goals", 0.5, 0.25, 0.22,
            game="the Philadelphia vs Pittsburgh NHL game originally scheduled for Dec 28, 2026"),
         mk("KXNHLGOAL", "26DEC28PHIPIT", "Travis Konecny: 2+ goals", 1.5, 0.08, 0.06,
            game="the Philadelphia vs Pittsburgh NHL game originally scheduled for Dec 28, 2026")]
SERIES = {"KXNBAPTS": PTS, "KXNHLGOAL": GOALS}


def get(url):
    s = url.split("series_ticker=")[1].split("&")[0]
    return {"markets": SERIES.get(s, []), "cursor": ""}


def team(loc, nick, tid):
    return {"name": f"{loc} {nick}", "location": loc, "short": nick, "id": tid}


NBA = {"event_id": "401", "source": "espn", "league": "NBA", "league_name": "NBA", "start": "2026-12-29T00:30Z",
       "away": team("Cleveland", "Cavaliers", "A"), "home": team("Boston", "Celtics", "H")}
NHL = {"event_id": "402", "source": "espn", "league": "NHL", "league_name": "NHL", "start": "2026-12-29T00:00Z",
       "away": team("Philadelphia", "Flyers", "P"), "home": team("Pittsburgh", "Penguins", "Q")}
NOW = joeyprops.datetime(2026, 12, 28, 19, 0, tzinfo=joeyprops.timezone.utc)


class Reader(unittest.TestCase):
    def setUp(self):
        kalshiprops._cache.clear()
        self.addCleanup(kalshiprops._cache.clear)

    def test_a_ladder_step_is_an_over_and_an_under(self):
        o = kalshiprops.event_odds(NBA, get)
        self.assertEqual(o["source"], "Kalshi")
        outs = o["bookmakers"][0]["markets"][0]["outcomes"]
        names = {x["description"] for x in outs}
        self.assertEqual(names, {"Donovan Mitchell"})      # not the thin one, not the wide one, not Denver's game
        over = [x for x in outs if x["name"] == "Over" and x["point"] == 24.5][0]
        self.assertEqual(over["price"], -116)              # 52c ask plus Kalshi's fee: 53.7c
        q = props.quotes(o, "player_points")["Donovan Mitchell"]
        main = props.price_player("Donovan Mitchell", q)[0]
        self.assertEqual({p["line"] for p in main}, {24.5})   # the step closest to a coin flip is the main line

    def test_anytime_is_the_one_plus_step_only(self):
        o = kalshiprops.event_odds(NHL, get)
        outs = o["bookmakers"][0]["markets"][0]["outcomes"]
        self.assertEqual({(x["name"], x["point"]) for x in outs}, {("Yes", 0.5), ("No", 0.5)})

    def test_another_days_game_is_left_out(self):
        later = dict(NBA, start="2027-01-05T00:30Z")
        self.assertIsNone(kalshiprops.event_odds(later, get))


class Backup(unittest.TestCase):
    """With The Odds API off, the prop readers take Kalshi's prices instead of skipping props."""
    def setUp(self):
        kalshiprops._cache.clear()
        self.addCleanup(kalshiprops._cache.clear)
        real = kalshiprops.event_odds
        p = mock.patch.object(kalshiprops, "event_odds", side_effect=lambda g: real(g, get))   # saved markets only
        p.start()
        self.addCleanup(p.stop)
        for m in (mock.patch.object(altlines, "api_key", return_value="k"),
                  mock.patch.dict(altlines.CREDITS, {"left": 0, "used": 0}),
                  mock.patch.object(joeyprops.espnprops, "event_odds", return_value=None)):
            m.start()
            self.addCleanup(m.stop)

    def test_joey_and_el_chapo_board(self):
        rows, note = joeyprops.candidates([NBA], now=NOW)
        self.assertIsNone(note)
        self.assertTrue(rows)
        self.assertEqual({r["source_name"] for r in rows}, {"Kalshi"})
        self.assertTrue(all("(Kalshi)" in b for r in rows for b in r["books_checked"]))

    def test_odds_api_reads_that_fail_fall_back_too(self):
        def down(lg):
            raise OSError("401 out of credits")
        with mock.patch.dict(altlines.CREDITS, {"left": None}):    # credits not known yet when the reads fail
            rows, note = joeyprops.candidates([NBA], now=NOW, list_events=down)
        self.assertIsNone(note)
        self.assertEqual({r["source_name"] for r in rows}, {"Kalshi"})

    def test_gunnin_anytime_goal(self):
        rows, _, note = gunnin.extras([NHL], NOW)
        self.assertEqual({r["pick"] for r in rows}, {"Travis Konecny anytime goal"})
        self.assertEqual(rows[0]["source_name"], "Kalshi")
        self.assertIn("from Kalshi instead", note)

    def test_big_boys_board(self):
        ros = {"A": [{"name": "Donovan Mitchell", "weight": 215, "college": "Louisville", "country": "USA",
                      "city": None, "pos": None}]}
        rows, note = bigboys.candidates([NBA], NOW, roster_of=lambda lg, tid: ros.get(tid, []))
        self.assertIsNone(note)
        self.assertEqual({r["player"] for r in rows}, {"Donovan Mitchell"})
        self.assertEqual(rows[0]["source_name"], "Kalshi")


if __name__ == "__main__":
    unittest.main()
