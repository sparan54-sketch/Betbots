"""The Round Table argued for real (debate.claude_meeting), run against a stand-in client that never calls Claude."""
import json
import os
import sys
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace as NS

sys.path.insert(0, os.path.dirname(__file__))
from fake_claude import FakeClaude  # noqa: E402

from betbots import ceo, debate, engine  # noqa: E402

LABEL = "2026-12-27"
DATA = os.path.join(os.path.dirname(__file__), "..", "docs", "data")


def table():
    """The real Dec 27 table, as it stood that morning."""
    now = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)
    others = {b.slug: engine.load(b, DATA) for b in engine.BOTS.values()
              if not b.meta and not b.retired and getattr(b, "table", True) and LABEL >= getattr(b, "table_from", "")}
    ungraded = ("result", "pl", "graded_at", "final")    # graded since: put the cards back as they were that morning
    cards = {s: [{k: v for k, v in p.items() if k not in ungraded} for p in o["picks"] if p["date"] == LABEL]
             for s, o in others.items()}
    pool = ceo.table_pool(cards, now)
    voters = {s: (engine.BOTS[s], o["brain"]) for s, o in others.items()}
    return pool, voters


class SelfCutter(FakeClaude):
    """Every seat tries to vote off every pick in table order, its own included."""
    def create(self, **kw):
        r = super().create(**kw)
        props = kw["output_config"]["format"]["schema"]["properties"]
        if "cut" in props:
            d = json.loads(r.content[0].text)
            d["cut"] = list(props["cut"]["items"]["enum"])
            r.content[0].text = json.dumps(d)
        return r


class Debate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pool, cls.voters = table()

    def run_it(self, client):
        return debate.claude_meeting(self.pool, self.voters, client=client, log=lambda *_: None)

    def test_full_meeting_shape(self):
        fc = FakeClaude()
        out, m = self.run_it(fc)
        seats = len(self.voters)
        self.assertEqual(len(out), ceo.CARD)
        self.assertEqual(m["engine"], "claude")
        self.assertEqual(len(fc.calls), seats * (2 + m["rounds"]))     # opening, each vote round, closing
        self.assertLessEqual(m["rounds"], debate.VOTE_ROUNDS)
        cut = sum(len(c["out"]) for c in m["cuts"]) + len(m["chairman"])
        self.assertEqual(cut + len(out), m["pool"])                   # every pick is either cut or on the card
        names = {p["pick"] for p in self.pool}
        for p in out:
            self.assertIn(p["pick"], names)                           # nothing off the table gets on the card
            c = p["ceo"]
            self.assertEqual(c["agree"], sum(d["backs"] for d in c["debate"].values()))
            self.assertIn(ceo.stake(c), (1.0, 2.0, 3.0))
        for f in m["floor"]:
            self.assertTrue(f["line"])
            self.assertTrue(f.get("to") is None or f["to"] in self.voters)

    def test_every_call_shares_the_cached_sheet(self):
        fc = FakeClaude()
        self.run_it(fc)
        sheets = {kw["system"][0]["text"] for kw in fc.calls}
        self.assertEqual(len(sheets), 1)
        self.assertEqual(fc.calls[0]["system"][0]["cache_control"], {"type": "ephemeral"})
        self.assertEqual(fc.calls[0]["model"], debate.MODEL)
        self.assertEqual(fc.calls[0]["fallbacks"], "default")
        self.assertNotIn("HOUSE RULES", "".join(kw["system"][1]["text"] for kw in fc.calls))   # Monkey's prompt stays hidden

    def test_no_seat_votes_off_its_own_pick(self):
        out, m = self.run_it(SelfCutter())
        own = {p["pick"]: set(p["backers"]) for p in self.pool}
        for c in m["cuts"]:
            for o in c["out"]:
                self.assertFalse(set(o["by"]) & own[o["pick"]], o)

    def test_one_seat_down_still_meets(self):
        res = self.run_it(FakeClaude(fail=["Joey"]))
        self.assertIsNotNone(res)
        self.assertFalse([f for f in res[1]["floor"] if f["bot"] == "joey"])   # it said nothing, it voted by its model

    def test_half_the_table_down_falls_back(self):
        self.assertIsNone(self.run_it(FakeClaude(fail=["Joey", "Kok", "Chode", "Gunnin'"])))

    def test_refusals_never_stand_in_as_results(self):
        self.assertIsNone(self.run_it(FakeClaude(stop="refusal")))

    def test_no_client_no_meeting(self):
        old = os.environ.pop("ANTHROPIC_API_KEY", None)
        try:
            self.assertIsNone(debate.claude_meeting(self.pool, self.voters, log=lambda *_: None))
        finally:
            if old is not None:
                os.environ["ANTHROPIC_API_KEY"] = old

    def test_totals_say_which_game(self):
        p = {"pick": "Under 5.5", "market": "TOTAL", "matchup": "Dallas Stars @ Montreal Canadiens"}
        self.assertEqual(debate.label(p), "Dallas Stars @ Montreal Canadiens Under 5.5")
        self.assertEqual(debate.label({"pick": "Over 5.5 rebounds", "player": "Luguentz Dort"}),
                         "Luguentz Dort Over 5.5 rebounds")


if __name__ == "__main__":
    unittest.main()
