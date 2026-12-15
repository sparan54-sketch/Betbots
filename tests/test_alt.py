import unittest
from datetime import datetime, timezone
from unittest import mock

from betbots import altlines, engine
from betbots.odds import profit_per_unit


def row(i, market="SPREAD", side="home", line=-3.5, price=-110, team="Miami Heat"):
    return {"event_id": str(i), "source": "espn", "league": "NBA", "league_name": "NBA",
            "start": "2026-12-08T00:00Z", "matchup": "Indiana Pacers @ Miami Heat", "market": market, "side": side,
            "team": team if market != "TOTAL" else None,
            "pick": f"{team} {line:+g}" if market == "SPREAD" else f"{team} ML" if market == "ML" else f"Over {line:g}",
            "line": line, "open_line": None, "price": price, "open_price": None, "implied": 0.52, "fair": 0.5,
            "prob": 0.55, "ev": 0.05, "units": 2.0, "signal": "record edge", "bucket": "fav (-149 to -101)",
            "features": {"move": 0, "rec": 0.1, "dog": 0, "home": 1, "over": 0, "long": 0}, "forced": False,
            "seg_mult": 1, "book": "DraftKings", "source_name": "ESPN", "source_url": "u", "fetched_from": "u",
            "read_at": "2026-12-07T16:00:00+00:00", "books_checked": [], "score": 1 - i * 0.1,
            "raw_rec": 0.0, "raw_move": 0.0}


def odds(spreads=(), totals=()):
    mk = []
    if spreads:
        mk.append({"key": "alternate_spreads", "outcomes": [{"name": n, "point": p, "price": c} for n, p, c in spreads]})
    if totals:
        mk.append({"key": "alternate_totals", "outcomes": [{"name": n, "point": p, "price": c} for n, p, c in totals]})
    return {"url": "https://api.the-odds-api.com/v4/x", "read_at": "2026-12-08T16:00:00+00:00",
            "bookmakers": [{"key": "fanduel", "title": "FanDuel", "markets": mk}]}


HEAT = [("Miami Heat", -5.5, 150), ("Miami Heat", -7.5, 190), ("Miami Heat", -8.5, 205), ("Miami Heat", -9.5, 240),
        ("Indiana Pacers", -6.5, 210), ("Miami Heat", -2.5, -130)]


class FindAlt(unittest.TestCase):
    def test_first_alt_line_at_plus_200(self):
        a = altlines.find_alt(row(1), odds(HEAT))
        self.assertEqual((a["point"], a["price"], a["market"]), (-8.5, 205, "SPREAD"))

    def test_moneyline_becomes_an_alt_spread_on_the_same_team(self):
        a = altlines.find_alt(row(1, market="ML", line=None, price=-180), odds(HEAT))
        self.assertEqual((a["point"], a["price"], a["market"]), (-8.5, 205, "SPREAD"))

    def test_totals_move_on_the_same_side(self):
        tots = [("Over", 236.5, 120), ("Over", 241.5, 210), ("Over", 244.5, 260), ("Under", 225.5, 215)]
        a = altlines.find_alt(row(1, market="TOTAL", side="over", line=235.5), odds(totals=tots))
        self.assertEqual((a["point"], a["price"], a["market"]), (241.5, 210, "TOTAL"))
        a = altlines.find_alt(row(1, market="TOTAL", side="under", line=235.5), odds(totals=tots))
        self.assertEqual(a["point"], 225.5)

    def test_out_of_range_and_already_long_prices(self):
        self.assertIsNone(altlines.find_alt(row(1), odds([("Miami Heat", -20.5, 1200)])))   # over +1000
        self.assertIsNone(altlines.find_alt(row(1, price=210), odds(HEAT)))                  # already +200


class Apply(unittest.TestCase):
    def apply(self, card, table, st=None):
        st = st or {"picks": [], "brain": engine.B.new_brain(engine.BOTS["joey"].prior)}
        look = lambda r: table.get(r["event_id"])
        with mock.patch.object(engine.BOTS["joey"], "reasoning", return_value="read"):
            out, note = altlines.apply(engine.BOTS["joey"], st, card, datetime.now(timezone.utc), "2026-12-08", look)
        return out, note, st

    def test_three_best_ranked_with_an_alt_line_and_skips(self):
        card = [row(i) for i in range(5)]
        out, note, st = self.apply(card, {"1": odds(HEAT), "2": odds(HEAT), "3": odds(HEAT)})   # pick 0 has none
        self.assertIsNone(note)
        self.assertEqual([bool(p.get("alt")) for p in out], [False, True, True, True, False])
        self.assertEqual(len(out), 5)                                     # card size unchanged
        p = out[1]
        self.assertEqual((p["pick"], p["price"], p["units"], p["book"]), ("Miami Heat -8.5", 205, 2.0, "FanDuel"))
        self.assertEqual(p["alt"]["original"]["pick"], "Miami Heat -3.5")
        self.assertNotIn("apiKey", p["source_url"])

    def test_never_more_than_three_a_day(self):
        card = [row(i) for i in range(7)]
        out, note, st = self.apply(card, {str(i): odds(HEAT) for i in range(7)})
        self.assertEqual([bool(p.get("alt")) for p in out], [True, True, True, False, False, False, False])
        out, note, st = self.apply([row(i) for i in range(5)], {"4": odds(HEAT)})   # only one qualifies
        self.assertEqual(sum(bool(p.get("alt")) for p in out), 1)

    def test_skip_rule(self):
        card = [row(i) for i in range(5)]
        out, note, st = self.apply(card, {})
        self.assertEqual(out, card)
        self.assertEqual(note, "No alt lines available today.")
        self.assertEqual(st["alt_trial"]["skipped"][0]["date"], "2026-12-08")

    def test_no_key_skips(self):
        st = {"picks": [], "brain": {}}
        with mock.patch.dict("os.environ", {"ODDS_API_KEY": ""}):
            out, note = altlines.apply(engine.BOTS["joey"], st, [row(0)], datetime.now(timezone.utc), "2026-12-08")
        self.assertEqual(note, "No alt lines available today.")
        self.assertIn("ODDS_API_KEY", st["alt_trial"]["skipped"][0]["why"])

    def test_equal_cards_still_hold(self):
        ranked = {"joey": [row(i) for i in range(7)], "kok": [row(100 + i) for i in range(5)]}
        states = {s: {"picks": [], "brain": engine.B.new_brain(engine.BOTS[s].prior)} for s in ("joey", "kok")}
        with mock.patch.object(engine, "choose", side_effect=lambda bot, st, g, *a: ranked[bot.slug]), \
                mock.patch.object(altlines, "_lookup", return_value=odds(HEAT)), \
                mock.patch.dict("os.environ", {"ODDS_API_KEY": "test"}), \
                mock.patch.object(engine.BOTS["kok"], "reasoning", return_value="r"):
            cards = engine.make_cards(states, [], datetime.now(timezone.utc), label="2026-12-08")
        self.assertEqual((len(cards["joey"]), len(cards["kok"])), (5, 5))
        self.assertEqual(sum(1 for p in cards["joey"] if p.get("alt")), 3)
        why = cards["joey"][0]["reasoning"]                   # Joey words it his way; the facts are always there
        self.assertIn("Miami Heat -3.5 -110 (DraftKings)", why)
        self.assertIn("Miami Heat -8.5 +205", why)
        self.assertIn("+200 or better", why)


def graded_alt(i, alt_res, orig_res, units=2.0, alt_price=205, orig_price=-110):
    pl = lambda r, pr: round(units * profit_per_unit(pr), 3) if r == "win" else -units if r == "loss" else 0.0
    return {"id": f"joey-{i}", "date": "2026-12-08", "start": f"2026-12-08T{i % 24:02d}:00Z", "units": units,
            "result": alt_res, "pl": pl(alt_res, alt_price),
            "alt": {"original": {"result": orig_res, "pl": pl(orig_res, orig_price), "segments": []}}}


class Tracker(unittest.TestCase):
    def test_shadow_graded_at_the_same_stake(self):
        r = row(1)
        out, _, _ = Apply().apply([r], {"1": odds(HEAT)})
        p = dict(out[0], id="x", date="2026-12-08", result=None, pl=0.0)
        st = {"picks": [p], "brain": engine.B.new_brain(engine.BOTS["joey"].prior)}
        res = {"1": {"status": "final", "home": 110, "away": 104}}          # Heat by 6
        engine.grade(engine.BOTS["joey"], st, datetime.now(timezone.utc), results=res)
        self.assertEqual(p["result"], "loss")                               # -8.5 loses
        self.assertEqual(p["pl"], -2.0)
        self.assertEqual(p["alt"]["original"]["result"], "win")            # -3.5 wins, same 2u
        self.assertAlmostEqual(p["alt"]["original"]["pl"], round(2.0 * profit_per_unit(-110), 3))

    def test_voids_dont_count(self):
        st = {"picks": [graded_alt(i, "win", "win") for i in range(3)] + [graded_alt(9, "void", "void")]}
        t = altlines.tracker(st, "2026-12-09")
        self.assertEqual(t["graded"], 3)

    def test_no_exit_before_20(self):
        st = {"picks": [graded_alt(i, "loss", "win") for i in range(19)]}
        self.assertEqual(altlines.tracker(st, "2026-12-20")["status"], "active")

    def test_exit_at_20_when_original_ahead(self):
        st = {"picks": [graded_alt(i, "loss", "win") for i in range(20)]}
        t = altlines.tracker(st, "2026-12-20")
        self.assertEqual((t["status"], t["ended_on"]), ("ended", "2026-12-20"))
        self.assertEqual(altlines.style(st), "")
        out, note = altlines.apply(engine.BOTS["joey"], st, [row(0)], datetime.now(timezone.utc), "2026-12-21",
                                   lambda r: odds(HEAT))
        self.assertFalse(out[0].get("alt"))                                 # no more swaps once ended

    def test_alt_ahead_keeps_going_then_exits_later(self):
        picks = [graded_alt(i, "win", "loss") for i in range(20)]
        st = {"picks": picks}
        self.assertEqual(altlines.tracker(st, "2026-12-20")["status"], "active")
        picks += [graded_alt(100 + i, "loss", "win", units=3.0) for i in range(30)]
        t = altlines.tracker(st, "2026-12-26")
        self.assertEqual(t["status"], "ended")
        self.assertGreater(t["original"]["units"], t["alt"]["units"])


if __name__ == "__main__":
    unittest.main()
