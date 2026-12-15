import unittest

from betbots.personas import BOTS


def cand(i, league, score_ev=0.05):
    return {"event_id": f"{league}-{i}", "league": league, "market": "ML", "side": "home", "price": 200,
            "bucket": "short dog (+100 to +199)", "features": {"move": 0, "rec": 0.2, "dog": 1, "home": 1, "over": 0, "long": 0},
            "fair": 0.33 + score_ev, "implied": 0.33, "team": "T", "pick": "T ML", "line": None,
            "open_price": None, "open_line": None, "raw_move": 0, "raw_rec": 0}


def brain():
    from betbots import brain as B
    return B.new_brain(BOTS["kok"].prior)


class KokFocus(unittest.TestCase):
    def test_other_sports_only_fill_kok_to_seven(self):
        cands = [cand(i, "NCAAW") for i in range(3)] + [cand(i, "NHL") for i in range(2)] + \
                [cand(i, "NBA", 0.2) for i in range(6)]
        picks = BOTS["kok"].select(cands, brain(), [], paused=True)
        self.assertEqual([p["league"] for p in picks], ["NCAAW"] * 3 + ["NHL"] * 2 + ["NBA"] * 2)
        self.assertEqual([p["fallback"] for p in picks], [False] * 5 + [True] * 2)   # other sports come last

    def test_joey_never_bets_ncaaw(self):
        cands = [cand(i, "NCAAW", 0.2) for i in range(6)] + [cand(i, "NBA") for i in range(6)]
        picks = BOTS["joey"].select(cands, brain(), [])
        self.assertTrue(picks and all(p["league"] != "NCAAW" for p in picks))

    def test_joey_always_aims_for_seven(self):
        cands = [cand(i, lg, -0.05) for lg in ("NBA", "NHL", "NFL") for i in range(3)]    # no edges anywhere
        picks = BOTS["joey"].select(cands, brain(), [])
        self.assertEqual(len(picks), 7)
        self.assertTrue(all(sum(p["league"] == lg for p in picks) <= 3 for lg in ("NBA", "NHL", "NFL")))


if __name__ == "__main__":
    unittest.main()
