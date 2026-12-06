import unittest

from betbots.pricing import verify


def cand(market="ML", side="home", line=None, fair=0.5):
    return {"market": market, "side": side, "line": line, "fair": fair, "team": "Home Team",
            "pick": "Home Team ML", "price": -110}


def q(book, price, line=None, side="home", market="ML", src="Action Network"):
    return {"book": book, "market": market, "side": side, "price": price, "line": line,
            "source_url": "https://example/odds", "source_name": src, "fetched_from": "x", "read_at": "2026-12-06T12:00:00+00:00"}


class Policy(unittest.TestCase):
    def test_prefers_bet365_over_better_price(self):
        v, _ = verify(cand(), [q("FanDuel NJ", 120), q("bet365 NJ", 110), q("bet365 NJ", -130, side="away")])
        self.assertEqual((v["book"], v["price"]), ("bet365 NJ", 110))
        self.assertTrue(v["source_url"] and v["read_at"])

    def test_stake_counts_as_preferred(self):
        v, _ = verify(cand(), [q("FanDuel NJ", 120), q("Stake", 105)])
        self.assertEqual(v["book"], "Stake")

    def test_best_price_when_no_preferred_book(self):
        v, _ = verify(cand(), [q("FanDuel NJ", 120), q("BetMGM NJ", 125), q("DraftKings", 115, src="ESPN")])
        self.assertEqual((v["book"], v["price"]), ("BetMGM NJ", 125))

    def test_no_verified_price_drops(self):
        self.assertEqual(verify(cand(), []), (None, "no verified price"))
        unsourced = q("bet365 NJ", 110); unsourced["source_url"] = None
        self.assertEqual(verify(cand(), [unsourced])[1], "no verified price")

    def test_conflicting_sources_drop(self):
        quotes = [q("DraftKings", 110, src="ESPN"), q("DK NJ", 160)]
        self.assertEqual(verify(cand(), quotes)[1], "sources disagree on price")
        quotes = [q("DraftKings", -110, -3.5, market="SPREAD", src="ESPN"), q("DK NJ", -110, -6.5, market="SPREAD")]
        self.assertEqual(verify(cand("SPREAD", line=-3.5), quotes)[1], "sources disagree on line")

    def test_range_checked_on_recorded_price(self):
        self.assertEqual(verify(cand(), [q("bet365 NJ", -200)])[1], "recorded price outside -175..+1000")
        self.assertEqual(verify(cand(), [q("bet365 NJ", 1200)])[1], "recorded price outside -175..+1000")

    def test_spread_uses_preferred_line(self):
        quotes = [q("DraftKings", -110, -6.5, market="SPREAD", src="ESPN"), q("bet365 NJ", -105, -6.0, market="SPREAD"),
                  q("bet365 NJ", -115, 6.0, side="away", market="SPREAD")]
        v, _ = verify(cand("SPREAD", line=-6.5), quotes)
        self.assertEqual((v["book"], v["line"], v["pick"]), ("bet365 NJ", -6.0, "Home Team -6"))


if __name__ == "__main__":
    unittest.main()
