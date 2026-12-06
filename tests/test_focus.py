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
    def test_all_ncaaw_when_five_or_more(self):
        cands = [cand(i, "NCAAW") for i in range(6)] + [cand(i, "NBA", 0.2) for i in range(6)]
        picks = BOTS["kok"].select(cands, brain(), [])
        self.assertGreaterEqual(len(picks), 5)
        self.assertTrue(all(p["league"] == "NCAAW" and not p["fallback"] for p in picks))

    def test_fallback_tops_up_to_five_and_ranks_after(self):
        cands = [cand(i, "NCAAW") for i in range(3)] + [cand(i, "NBA", 0.2) for i in range(6)]
        picks = BOTS["kok"].select(cands, brain(), [])
        self.assertEqual(len(picks), 5)
        self.assertEqual([p["league"] for p in picks], ["NCAAW"] * 3 + ["NBA"] * 2)
        self.assertEqual([p["fallback"] for p in picks], [False] * 3 + [True] * 2)

    def test_joey_never_bets_ncaaw(self):
        cands = [cand(i, "NCAAW", 0.2) for i in range(6)] + [cand(i, "NBA") for i in range(6)]
        picks = BOTS["joey"].select(cands, brain(), [])
        self.assertTrue(picks and all(p["league"] != "NCAAW" for p in picks))


if __name__ == "__main__":
    unittest.main()
