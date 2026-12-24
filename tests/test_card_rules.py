"""Card rules check (Dec 24, 2026): a card that lost a rule is called out loud, never posted as if it were fine.
Written after Joey's Dec 24 card went up with no alt props because The Odds API had dropped under 50 credits."""
import unittest
from unittest import mock

from betbots import altlines, altprops, engine, joeyprops
import test_altprops as TA
from test_altprops import JOEY, LADDERS, ladder


class _Setup:
    setUp = TA.Trial.setUp

D = "2026-12-24"


def pick(i, **kw):
    return dict({"event_id": str(i), "pick": f"P{i}", "date": D, "units": 1.0, "market": "SPREAD"}, **kw)


class CardBreaks(unittest.TestCase):
    def test_joeys_card_from_the_screenshot_is_caught(self):
        card = [pick(i, alt_spread={"original": {}}) for i in range(3)] + [pick(3), pick(4)]   # 3 alt spreads, 0 alt props
        self.assertEqual(engine.card_breaks("joey", card, D), ["0 alt props, the rule is 2 (+200 or longer)"])
        legal = card[:3] + [pick(3, alt_prop={"original": {}}), pick(4, alt_prop={"original": {}})]
        self.assertEqual(engine.card_breaks("joey", legal, D), [])

    def test_five_each_and_el_chapos_ten_units(self):
        self.assertEqual(engine.card_breaks("kok", [pick(i) for i in range(4)], D), ["4 picks, the rule is 5"])
        self.assertEqual(engine.card_breaks("ceo", [pick(i) for i in range(4)], D), [])
        self.assertEqual(engine.card_breaks("cartel", [pick(i, units=3.2) for i in range(5)], D), ["16.0u staked, the rule is 10u"])
        self.assertEqual(engine.card_breaks("cartel", [pick(i, units=2.0) for i in range(5)], D), [])


class JoeyCreditFloor(_Setup, unittest.TestCase):
    def test_alt_props_still_run_between_25_and_50_credits(self):
        live = mock.patch.object(altprops, "ladder_odds", side_effect=lambda lg, eid, mk: ladder(LADDERS))
        with live, mock.patch.object(altlines, "api_key", return_value="k"), mock.patch.dict(altlines.CREDITS, {"left": 40}):
            out, note = altprops.apply(JOEY, self.st, self.card, self.cands, engine.datetime.now(engine.timezone.utc),
                                       D)
        self.assertIsNone(note)
        self.assertEqual(sum(1 for p in out if p.get("alt_prop")), 2)
        self.setUp()
        with live, mock.patch.object(altlines, "api_key", return_value="k"), mock.patch.dict(altlines.CREDITS, {"left": 20}):
            _, note = altprops.apply(JOEY, self.st, self.card, self.cands, engine.datetime.now(engine.timezone.utc),
                                     D)
        self.assertIn("No alt props today", note)          # under Joey's own floor of 25, it still stops
        self.assertEqual(joeyprops.MIN_CREDITS, 25)


if __name__ == "__main__":
    unittest.main()
