"""Israeli CEO Bot: the table pool, the unanimous meeting, stakes, and the run step."""
import tempfile
import unittest
from datetime import datetime, timezone
from unittest import mock

from betbots import ceo, engine
from betbots import brain as B
from betbots.personas import BOTS, Persona

NOW = datetime(2026, 12, 15, 17, 0, tzinfo=timezone.utc)
LATER = "2026-12-16T00:00Z"


def pick(eid, pick_, price=150, fair=0.45, start=LATER, market="ML", **kw):
    return dict({"id": f"x-{eid}", "event_id": eid, "market": market, "side": "home", "line": None, "pick": pick_,
                 "price": price, "fair": fair, "implied": 0.4, "start": start, "league": "NBA", "league_name": "NBA",
                 "matchup": "A @ B", "bucket": "x", "features": {"move": 0, "rec": 0, "dog": 1, "home": 1, "over": 0,
                                                                 "long": 0}, "raw_move": 0, "raw_rec": 0,
                 "open_price": price, "open_line": None, "team": "B", "result": None, "date": "2026-12-15",
                 "units": 1, "pl": 0.0, "book": "DraftKings", "source": "espn", "read_at": "2026-12-15T05:00Z",
                 "source_url": "https://www.espn.com/nba/game"}, **kw)


class Ranker(Persona):
    """A voter whose ranking is fixed by `order` (pick names, best first)."""
    def __init__(self, order):
        self.order = order

    def evaluate(self, cands, brain):
        rows = sorted((dict(c) for c in cands), key=lambda c: self.order.index(c["pick"]))
        for i, r in enumerate(rows):
            r.update(prob=0.5, ev=0.05 - 0.02 * i, seg_mult=1.0, score=-i)
        return rows


class Pool(unittest.TestCase):
    def test_skips_calls_started_and_merges_duplicates(self):
        cards = {"joey": [pick("1", "A ML"), pick("2", "Started ML", start="2026-12-15T16:00Z")],
                 "kok": [pick("1", "A ML"), dict(pick("h", "Joey to win more units"), market="H2H")],
                 "chode": [pick("3", "C ML", result="win")]}
        pool = ceo.table_pool(cards, NOW)
        self.assertEqual([p["pick"] for p in pool], ["A ML"])
        self.assertEqual(pool[0]["backers"], ["joey", "kok"])


    def test_alt_line_rated_on_its_own_price(self):
        alt = pick("9", "Bulls +4.5", price=210, fair=0.4957, implied=0.3226,
                   alt={"original": {"pick": "Bulls +12.5", "price": -108, "implied": 0.5192, "fair": 0.4957}})
        pool = ceo.table_pool({"joey": [alt]}, NOW)
        self.assertAlmostEqual(pool[0]["fair"], 0.3226 * 0.4957 / 0.5192, places=3)   # not the +12.5 line's 49.6%


class Meeting(unittest.TestCase):
    def test_four_unanimous_picks_and_the_rounds(self):
        names = list("ABCDEFG")
        pool = [dict(pick(n, n), backers=["joey"]) for n in names]
        br = B.new_brain({"move": 0.0})
        voters = {"joey": (Ranker(list("ABCDEFG")), br), "kok": (Ranker(list("GFEDCBA")), br),
                  "chode": (Ranker(list("DABCEFG")), br)}
        agreed, mins = ceo.meeting(pool, voters)
        self.assertEqual(len(agreed), 4)
        for p in agreed:                                   # every pick is inside every bot's list at that round
            self.assertTrue(all(v <= p["ceo"]["round"] for v in p["ceo"]["votes"].values()))
        self.assertEqual(mins["rounds"], max(p["ceo"]["round"] for p in agreed))
        self.assertEqual(agreed[0]["pick"], "D")             # first to clear: D is in everyone's top 4
        self.assertEqual(agreed[0]["ceo"]["round"], 4)
        d = agreed[0]["ceo"]["debate"]                       # every vote explained, with a stance
        self.assertEqual(set(d), {"joey", "kok", "chode"})
        self.assertEqual(d["chode"]["stance"], "pushed for it")       # D is Chode's #1
        self.assertEqual(d["joey"]["stance"], "on board")             # Joey's #4
        self.assertEqual(ceo.stance(12, -0.2), "opposed")
        self.assertEqual(ceo.stance(12, -0.05), "hesitant")
        self.assertIn("to hit vs the market's", d["joey"]["why"])
        blocked = [x for x in mins["pitches"] if not x["made_it"]]
        self.assertTrue(blocked and all(x["blocked_by"] for x in blocked))

    def test_small_pool_and_empty(self):
        pool = [dict(pick(n, n), backers=["joey"]) for n in "AB"]
        br = B.new_brain({"move": 0.0})
        agreed, _ = ceo.meeting(pool, {"joey": (Ranker(["A", "B"]), br), "kok": (Ranker(["B", "A"]), br)})
        self.assertEqual(sorted(p["pick"] for p in agreed), ["A", "B"])
        self.assertEqual(ceo.meeting([], {}), ([], {"rounds": 0, "pool": 0, "voters": [], "favorites": {}}))

    def test_stakes(self):
        self.assertEqual(ceo.stake({"votes": {"a": 2, "b": 5}, "pool": 20}), 3.0)
        self.assertEqual(ceo.stake({"votes": {"a": 2, "b": 10}, "pool": 20}), 2.0)
        self.assertEqual(ceo.stake({"votes": {"a": 2, "b": 19}, "pool": 20}), 1.0)


class RunStep(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.states = {s: {"picks": [], "brain": B.new_brain(b.prior)} for s, b in BOTS.items()}

    def save_all(self):
        for s, b in BOTS.items():
            engine.save(b, self.states[s], self.dir, NOW)

    def test_waits_for_every_bot(self):
        self.states["joey"]["picks"] = [pick("1", "A ML")]
        self.save_all()
        engine.cmd_ceo(self.dir, "2026-12-15", now=NOW)
        self.assertEqual(engine.load(BOTS["ceo"], self.dir)["picks"], [])

    def test_meets_once_everyone_posted(self):
        for i, s in enumerate(b for b in BOTS if b != "ceo"):
            self.states[s]["picks"] = [dict(pick(f"{s}{j}", f"{s} pick {j}", fair=0.4 + 0.02 * j), id=f"{s}-{j}")
                                       for j in range(3)]
        self.save_all()
        with mock.patch.object(engine, "post_discord"):
            engine.cmd_ceo(self.dir, "2026-12-15", now=NOW)
            engine.cmd_ceo(self.dir, "2026-12-15", now=NOW)        # once a day
        st = engine.load(BOTS["ceo"], self.dir)
        self.assertEqual(len(st["picks"]), 4)
        for p in st["picks"]:
            self.assertEqual(len(p["ceo"]["votes"]), 6)
            self.assertIn(p["units"], (1.0, 2.0, 3.0))
            self.assertTrue(p["id"].startswith("ceo-2026-12-15-"))
            self.assertIn("6 of 6 signed", p["reasoning"])
        self.assertIn("2026-12-15", st["meetings"])

    def test_never_cards_from_the_board(self):
        self.assertTrue(BOTS["ceo"].meta)
        self.assertFalse(any(b.meta for s, b in BOTS.items() if s != "ceo"))


if __name__ == "__main__":
    unittest.main()
