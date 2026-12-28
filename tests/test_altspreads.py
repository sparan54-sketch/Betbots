"""Joey's alt spreads (from Dec 24, 2026): three a day at the safest +105 or better alt spread, beside his alt props."""
import unittest
from datetime import datetime, timezone

from betbots import altspreads, engine
from betbots import brain as B
from betbots.personas import BOTS
from test_alt import odds, row

JOEY = BOTS["joey"]
NOW = datetime(2026, 12, 7, 16, 0, tzinfo=timezone.utc)
HEAT = [("Miami Heat", -4.5, -102), ("Miami Heat", -5.5, 108), ("Miami Heat", -6.5, 125), ("Miami Heat", -8.5, 190),
        ("Indiana Pacers", 2.5, 110), ("Miami Heat", -3.5, 112)]


def r(i, **kw):
    x = row(i, **kw)
    x["event_id"] = str(i)
    return x


class FindAlt(unittest.TestCase):
    def test_safest_line_at_plus_105(self):
        a = altspreads.find_alt(r(1), odds(HEAT))
        # -4.5 -102 is short of +105; -3.5 is his own line; -5.5 +108 is the most points still at plus money
        self.assertEqual((a["point"], a["price"], a["market"]), (-5.5, 108, "SPREAD"))

    def test_moneyline_dog_takes_points(self):
        a = altspreads.find_alt(r(2, market="ML", team="Indiana Pacers", side="away", price=144, line=None),
                                odds([("Indiana Pacers", 3.5, -105), ("Indiana Pacers", 1.5, 115),
                                      ("Indiana Pacers", -1.5, 160)]))
        self.assertEqual((a["point"], a["price"]), (1.5, 115))        # -1.5 +160 is over the +150 cap

    def test_no_totals_no_qualifier(self):
        self.assertIsNone(altspreads.find_alt(r(3, market="TOTAL", side="over", line=220.5), odds(HEAT)))
        self.assertIsNone(altspreads.find_alt(r(4), odds([("Miami Heat", -4.5, -102), ("Miami Heat", -12.5, 300)])))


class Apply(unittest.TestCase):
    def setUp(self):
        self.st = {"picks": [], "brain": B.new_brain(JOEY.prior)}
        self.prop = dict(r(90), market="PROP", alt_prop={"original": {}}, pick="Coin Flip Over 26.5 points", units=5.0)
        self.prop2 = dict(r(91), market="PROP", alt_prop={"original": {}}, pick="Glass Man Over 12.5 rebounds", units=5.0)

    def test_three_alt_spreads_beside_the_two_alt_props(self):
        pool = [r(1), r(2, market="TOTAL", side="over", line=220.5), r(3), r(4), r(5)]
        card = [r(1), r(3), r(4), self.prop, self.prop2]
        book = {"1": odds(HEAT), "3": odds([]), "4": odds(HEAT), "5": odds(HEAT)}
        reads = []
        out, note = altspreads.apply(JOEY, self.st, card, pool, NOW, "2026-12-24",
                                     lookup=lambda x: reads.append(x["event_id"]) or book[x["event_id"]])
        self.assertIsNone(note)
        self.assertEqual(reads, ["1", "3", "4", "5"])                  # the total is never read; event 3 had nothing
        spreads = [p for p in out if p.get("alt_spread")]
        self.assertEqual([p["event_id"] for p in spreads], ["1", "4", "5"])
        self.assertTrue(all(p["price"] >= 105 and p["pick"] == "Miami Heat -5.5" for p in spreads))
        self.assertEqual(spreads[0]["alt_spread"]["original"]["pick"], "Miami Heat -3.5")
        self.assertEqual(len(out), 5)
        self.assertEqual(sum(1 for p in out if p.get("alt_prop")), 2)  # the alt props are untouched
        self.assertIn("Miami Heat -5.5 +108", engine.BOTS["joey"].reasoning(spreads[0], self.st["brain"], "s"))

    def test_short_day_keeps_regular_picks_and_says_so(self):
        card = [r(1), r(3), r(4), self.prop, self.prop2]
        book = {"1": odds(HEAT), "3": odds([]), "4": odds([])}
        out, note = altspreads.apply(JOEY, self.st, card, list(card[:3]), NOW, "2026-12-24", lookup=lambda x: book[x["event_id"]])
        self.assertEqual([bool(p.get("alt_spread")) for p in out[:3]], [True, False, False])
        self.assertEqual(len(out), 5)
        self.assertIn("Only 1 alt spread", note)

    def test_free_reads_dont_use_up_the_budget(self):
        """Dec 28, 2026: his top plays were college games, which ParlayAPI has no alt spreads for. Those empty free
        reads used up the 6-read budget and he got 1 alt spread of 3. Only Odds API credits count now."""
        from unittest import mock
        college = [dict(r(i), league="NCAAB", league_name="College Basketball") for i in range(1, 8)]
        nba = [r(i) for i in range(8, 11)]
        card = [college[0], college[1], college[2], self.prop, self.prop2]
        reads = []
        def free(x):            # ParlayAPI: nothing for college, alt spreads for the NBA, and no Odds API credit spent
            reads.append(x["event_id"])
            return None if x["league"] == "NCAAB" else odds(HEAT)
        with mock.patch.object(altspreads, "_lookup", free), mock.patch.object(altspreads.parlay, "key", lambda: "k"):
            out, note = altspreads.apply(JOEY, self.st, card, college + nba, NOW, "2026-12-28")
        self.assertIsNone(note)
        self.assertEqual([p["event_id"] for p in out if p.get("alt_spread")], ["8", "9", "10"])
        self.assertEqual(len(reads), 10)
        self.assertEqual(len(out), 5)

    def test_not_before_dec_23(self):
        card = [r(1), self.prop]
        self.assertEqual(altspreads.apply(JOEY, self.st, card, card, NOW, "2026-12-22", lookup=lambda x: odds(HEAT)),
                         (card, None))

    def test_original_line_graded_alongside(self):
        out, _ = altspreads.apply(JOEY, self.st, [r(1)], [r(1)], NOW, "2026-12-24", lookup=lambda x: odds(HEAT))
        p = dict(out[0], id="x", result=None, pl=0.0, units=2.0)
        sh = altspreads.shadow(p)
        engine.grade_pick(p, 110, 105)         # Heat by 5: -5.5 loses
        engine.grade_pick(sh, 110, 105)        # -3.5 wins
        self.assertEqual((p["result"], sh["result"], sh["pick"]), ("loss", "win", "Miami Heat -3.5"))



class Sources(unittest.TestCase):
    """ParlayAPI first; any failure falls back to The Odds API."""
    def setUp(self):
        from unittest import mock
        from betbots import parlay, altlines
        self.mock, self.parlay, self.altlines = mock, parlay, altlines
        ev = [{"id": "p1", "home_team": "Miami Heat", "away_team": "Indiana Pacers", "commence_time": "2026-12-08T00:00:00Z"}]
        self.patches = [mock.patch.dict("os.environ", {"PARLAY_API_KEY": "k", "ODDS_API_KEY": "k"}),
                        mock.patch.object(parlay, "events", return_value=ev),
                        mock.patch.object(altlines, "events", return_value=[dict(ev[0], id="o1")])]
        for p in self.patches:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in self.patches])

    def test_parlay_first(self):
        got = dict(odds(HEAT), source="ParlayAPI")
        with self.mock.patch.object(self.parlay, "event_odds", return_value=got) as pe, \
                self.mock.patch.object(altspreads, "event_odds") as oe:
            self.assertIs(altspreads._lookup(r(1)), got)
            pe.assert_called_once_with("NBA", "p1")
            oe.assert_not_called()
        out, _ = altspreads.apply(JOEY, {"picks": [], "brain": B.new_brain(JOEY.prior)}, [r(1)], [r(1)], NOW,
                                  "2026-12-24", lookup=lambda x: got)
        self.assertEqual(out[0]["source_name"], "ParlayAPI")

    def test_falls_back_to_the_odds_api(self):
        import urllib.error
        bad = urllib.error.HTTPError("u", 403, "OUT_OF_USAGE_CREDITS", {}, None)
        with self.mock.patch.object(self.parlay, "event_odds", side_effect=bad), \
                self.mock.patch.object(altspreads, "event_odds", return_value=odds(HEAT)) as oe:
            self.assertEqual(altspreads._lookup(r(1))["bookmakers"], odds(HEAT)["bookmakers"])
            oe.assert_called_once_with("NBA", "o1")

    def test_parlay_answer_shapes(self):
        from unittest import mock
        self.patches[1].stop()
        self.patches.pop(1)
        self.parlay._cache.clear()
        with mock.patch.object(self.parlay, "_get", return_value={"data": [{"id": "x", "home": "A", "away": "B",
                                                                             "start_time": "2026-12-08T00:00:00Z"}]}):
            self.assertEqual(self.parlay.events("NBA")[0]["home_team"], "A")
        with mock.patch.object(self.parlay, "_get", return_value=[{"bookmakers": [{"title": "Bk"}]}]):
            self.assertEqual(self.parlay.event_odds("NBA", "x")["bookmakers"], [{"title": "Bk"}])


if __name__ == "__main__":
    unittest.main()
