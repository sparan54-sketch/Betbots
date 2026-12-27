"""Israeli CEO Bot: the table pool (no fallbacks), the vote-off meeting, stakes, and the run step."""
import re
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
        for i, r in enumerate(rows):       # +150 breaks even at 40%: its top picks it backs, the bottom ones it doesn't
            p = 0.5 - 0.03 * i
            r.update(prob=p, ev=round(p * 2.5 - 1, 4), seg_mult=1.0, score=-i)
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
    def test_vote_off_two_at_a_time_until_four(self):
        names = list("ABCDEFGH")
        pool = [dict(pick(n, n), backers=["joey"]) for n in names]
        br = B.new_brain({"move": 0.0})
        voters = {"joey": (Ranker(list("ABCDEFGH")), br), "kok": (Ranker(list("HGFEDCBA")), br),
                  "chode": (Ranker(list("DABCEFGH")), br)}
        agreed, mins = ceo.meeting(pool, voters)
        self.assertEqual(len(agreed), 4)
        self.assertEqual(mins["rounds"], 2)                       # 8 -> 6 -> 4
        self.assertEqual([len(c["out"]) for c in mins["cuts"]], [2, 2])
        # round 1: joey cuts G,H; kok cuts A,B; chode cuts G,H -> G and H go (2 votes each)
        self.assertEqual(sorted(o["pick"] for o in mins["cuts"][0]["out"]), ["G", "H"])
        self.assertTrue(all(o["votes"] == 2 for o in mins["cuts"][0]["out"]))
        # round 2: joey cuts E,F; kok cuts A,B; chode cuts E,F -> E and F go
        self.assertEqual(sorted(o["pick"] for o in mins["cuts"][1]["out"]), ["E", "F"])
        self.assertEqual(sorted(p["pick"] for p in agreed), list("ABCD"))
        a = next(p for p in agreed if p["pick"] == "A")["ceo"]
        self.assertEqual(a["cut_votes"], {"kok": 2})               # kok voted to cut A in both rounds
        self.assertIn("Votes to cut it: Kok (rounds 1, 2)", ceo.summary(a))
        d = next(p for p in agreed if p["pick"] == "D")["ceo"]["debate"]
        self.assertEqual(set(d), {"joey", "kok", "chode"})
        self.assertEqual(d["chode"]["stance"], "pushed for it")       # D is Chode's #1
        self.assertIn(d["joey"]["stance"], ("pushed for it", "on board"))   # Joey backs it after the debate
        self.assertEqual(ceo.stance(12, -0.2), "opposed")
        self.assertEqual(ceo.stance(12, -0.05), "hesitant")
        self.assertIn("vs the market's", d["joey"]["why"])
        cut = [x for x in mins["pitches"] if not x["made_it"]]       # kok's top 3 (H, G, F) were all voted off
        self.assertEqual(sorted(x["pick"] for x in cut), ["F", "G", "H"])
        self.assertTrue(all(x["cut_by"] and x["cut_round"] and x["cut_why"] for x in cut))

    def test_the_debate_changes_minds(self):
        names = list("ABCDEFGH")
        pool = [dict(pick(n, n), backers=["joey"]) for n in names]
        br = B.new_brain({"move": 0.0})
        # plain seats (no temperament, no rivalries): each keeps half its own view, takes half from the table
        voters = {"a": (Ranker(list("ABCDEFGH")), br), "b": (Ranker(list("HGFEDCBA")), br),
                  "c": (Ranker(list("DABCEFGH")), br)}
        agreed, mins = ceo.meeting(pool, voters)
        self.assertEqual(mins["format"], "debate")
        # b opened against D (38% at +150, break-even 40%) and came around once it heard a and c
        moved = next(c for c in mins["changed"] if c["bot"] == "b" and c["pick"] == "D")
        self.assertEqual((moved["from"], moved["to"], moved["now"], moved["how"]), (0.38, 0.41, "backs it", "convinced"))
        self.assertIn(moved["by"], ("a", "c"))
        self.assertTrue(any(c["bot"] == "b" and c["pick"] == "H" and c["now"] == "dropped it" for c in mins["changed"]))
        d = next(p for p in agreed if p["pick"] == "D")["ceo"]
        self.assertEqual((d["agree"], d["seats"]), (3, 3))
        self.assertIn("opened at 38.0%, came up to 41.0% after hearing the table", d["debate"]["b"]["why"])
        self.assertIn("talked around by", d["debate"]["b"]["why"])
        self.assertIn("After the debate 3 of 3 back it.", ceo.summary(d))
        self.assertTrue(any(f["kind"] == "convinced" and f["bot"] == "b" for f in mins["floor"]))

    def test_rivals_push_each_other_apart(self):
        pool = [dict(pick(n, n), backers=["x"]) for n in "ABCDEF"]
        br = B.new_brain({"move": 0.0})
        def kok_view(fan):
            voters = {"kok": (Ranker(list("FEDCBA")), br), fan: (Ranker(list("ABCDEF")), br), "a": (Ranker(list("ABCDEF")), br)}
            agreed, mins = ceo.meeting(pool, voters, n=6)       # nothing cut: just the closing debate
            return next(p for p in agreed if p["pick"] == "A")["ceo"]["debate"]["kok"]["prob"], mins
        friendly, _ = kok_view("bigboys")
        rival, mins = kok_view("chode")         # Chode fades Kok: Kok won't hear him and digs in the other way
        self.assertLess(rival, friendly)
        clash = [f for f in mins["floor"] if f["kind"] in ("clash", "retort")]
        self.assertTrue(any({f["bot"], f["to"]} == {"kok", "chode"} for f in clash))     # the rivals go at it
        pitched = {f["pick"] for f in mins["floor"] if f["kind"] == "pitch"}
        self.assertTrue(all(f["pick"] in pitched for f in clash if f["kind"] == "clash"))   # fights are over pitches

    def test_lines_carry_real_numbers(self):
        """Every pitch and clash quotes the break-even, and every clash quotes the other bot's number back at it."""
        pool = [dict(pick(n, n), backers=["x"]) for n in "ABCDEF"]
        br = B.new_brain({"move": 0.0})
        voters = {"joey": (Ranker(list("ABCDEF")), br), "kok": (Ranker(list("FEDCBA")), br),
                  "monkey": (Ranker(list("ABCDEF")), br)}
        _, mins = ceo.meeting(pool, voters, n=4, seed="t")
        for f in mins["floor"]:
            if f["kind"] in ("pitch", "clash"):
                self.assertRegex(f["line"], r"\d+\.\d%")
            if f["kind"] == "clash":
                self.assertGreaterEqual(len(re.findall(r"\d+\.\d%", f["line"])), 3, f["line"])   # theirs, mine, break-even

    def test_pride_and_grudges(self):
        names = list("ABCDEFGH")
        pool = [dict(pick(n, n), backers=["gunnin" if n == "H" else "a"]) for n in names]
        br = B.new_brain({"move": 0.0})
        voters = {"gunnin": (Ranker(list("ABCDEFGH")), br), "a": (Ranker(list("ABCDEFGH")), br),
                  "b": (Ranker(list("ABCDEFGH")), br)}
        agreed, mins = ceo.meeting(pool, voters, seed="t")
        r1 = mins["cuts"][0]
        self.assertNotIn("gunnin", next(o for o in r1["out"] if o["pick"] == "H")["by"])   # never cuts his own pick
        self.assertIn("H", [o["pick"] for o in r1["out"]])
        self.assertEqual(len(mins["grudges"]["gunnin"]), 1)          # blames one bot, not the whole table
        self.assertTrue(any(f["kind"] == "sulk" and f["bot"] == "gunnin" for f in mins["floor"]))
        kinds = [f["kind"] for f in mins["floor"]]
        self.assertEqual(kinds[0], "open")
        self.assertEqual(kinds[-1], "close")
        self.assertEqual(sum(k == "pitch" for k in kinds), 3)

    def test_chairman_longshot_rule(self):
        # +1400 breaks even at 6.7%: a table at 7.0% is a hair over, not the 15% margin (7.7%) the Chairman wants
        thin = dict(pick("L1", "Thin longshot", price=1400, fair=0.065, implied=0.0667), backers=["gunnin"])
        real = dict(pick("L2", "Real longshot", price=500, fair=0.16, implied=0.1667), backers=["gunnin"])
        also = dict(pick("L3", "Second real longshot", price=450, fair=0.17, implied=0.1818), backers=["gunnin"])
        rest = [dict(pick(n, n), backers=["joey"]) for n in "ABCD"]

        class Fixed(Persona):
            def evaluate(self, cands, brain):
                ch = {"Thin longshot": 0.07, "Real longshot": 0.25, "Second real longshot": 0.25}
                out = []
                for c in cands:
                    r = dict(c, prob=ch.get(c["pick"], 0.45), seg_mult=1.0, score=0)
                    r["ev"] = round(r["prob"] * (ceo.b_of(r["price"]) + 1) - 1, 4)
                    out.append(r)
                return out
        br = B.new_brain({"move": 0.0})
        agreed, mins = ceo.meeting([thin, real, also] + rest, {"a": (Fixed(), br), "b": (Fixed(), br)})
        sent = {c["pick"]: c["why"] for c in mins["chairman"]}
        self.assertIn("needs 7.7% to stay", sent["Thin longshot"])
        self.assertIn("one longshot per card", sent["Second real longshot"])
        self.assertNotIn("Real longshot", sent)
        self.assertEqual(sum(p["price"] >= 400 for p in agreed), 1)
        self.assertEqual(len(agreed), 4)

    def test_odd_pool_last_round_cuts_one(self):
        pool = [dict(pick(n, n), backers=["joey"]) for n in "ABCDE"]
        br = B.new_brain({"move": 0.0})
        agreed, mins = ceo.meeting(pool, {"joey": (Ranker(list("ABCDE")), br), "kok": (Ranker(list("ABCDE")), br)})
        self.assertEqual([p["pick"] for p in agreed], list("ABCD"))
        self.assertEqual(len(mins["cuts"]), 1)
        self.assertEqual([o["pick"] for o in mins["cuts"][0]["out"]], ["E"])

    def test_no_fallbacks_on_the_table(self):
        cards = {"joey": [pick("1", "A ML"), pick("2", "Filler ML", forced=True)],
                 "kok": [pick("3", "Outside lane ML", fallback=True)]}
        self.assertEqual([p["pick"] for p in ceo.table_pool(cards, NOW)], ["A ML"])

    def test_small_pool_and_empty(self):
        pool = [dict(pick(n, n), backers=["joey"]) for n in "AB"]
        br = B.new_brain({"move": 0.0})
        agreed, mins = ceo.meeting(pool, {"joey": (Ranker(["A", "B"]), br), "kok": (Ranker(["B", "A"]), br)})
        self.assertEqual(sorted(p["pick"] for p in agreed), ["A", "B"])
        self.assertEqual(mins["rounds"], 0)
        self.assertIn("straight on the card", ceo.summary(agreed[0]["ceo"]))
        self.assertEqual(ceo.meeting([], {})[0], [])

    def test_stakes_follow_agreement(self):
        self.assertEqual(ceo.stake({"agree": 6, "seats": 6, "votes": {}}), 3.0)
        self.assertEqual(ceo.stake({"agree": 5, "seats": 6, "votes": {}}), 2.0)
        self.assertEqual(ceo.stake({"agree": 3, "seats": 6, "votes": {}}), 1.0)
        self.assertAlmostEqual(ceo.kelly(0.5, 100), 0.0)
        self.assertGreater(ceo.kelly(0.07, 1400), 0)          # a hair over break-even...
        self.assertLess(ceo.kelly(0.07, 1400), ceo.kelly(0.55, -110))   # ...is a much smaller bet than a real edge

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
            self.assertEqual(len(p["ceo"]["votes"]), 7)               # Marty's seat went to Give Me Monkey Bot; El Chapo sits too
            self.assertNotIn("marty", p["ceo"]["votes"])
            self.assertIn("monkey", p["ceo"]["votes"])
            self.assertIn(p["units"], (1.0, 2.0, 3.0))
            self.assertTrue(p["id"].startswith("ceo-2026-12-15-"))
            self.assertIn("vote-off", p["reasoning"])
        self.assertIn("2026-12-15", st["meetings"])

    def test_retired_bot_skips_the_meeting_and_the_wait(self):
        self.assertTrue(BOTS["marty"].retired)
        for s in (b for b in BOTS if b not in ("ceo", "marty")):
            self.states[s]["picks"] = [dict(pick(f"{s}{j}", f"{s} pick {j}", fair=0.4 + 0.02 * j), id=f"{s}-{j}")
                                       for j in range(3)]
        self.save_all()                                                   # Marty posted nothing: no waiting on him
        with mock.patch.object(engine, "post_discord"):
            engine.cmd_ceo(self.dir, "2026-12-15", now=NOW)
        self.assertEqual(len(engine.load(BOTS["ceo"], self.dir)["picks"]), 4)

    def test_never_cards_from_the_board(self):
        self.assertTrue(BOTS["ceo"].meta)
        self.assertFalse(any(b.meta for s, b in BOTS.items() if s != "ceo"))


if __name__ == "__main__":
    unittest.main()
