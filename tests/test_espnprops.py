"""ESPN's DraftKings props: over first, under second; milestones N+ are the alt ladder (Over N - 0.5)."""
import unittest
from unittest import mock

from betbots import altprops, espnprops, joeyprops, props

ATH = "http://sports.core.api.espn.com/v2/sports/basketball/leagues/nba/seasons/2027/athletes/1"


def item(t, price, total=None, target=None):
    return {"athlete": {"$ref": ATH + "?lang=en"}, "type": {"name": t},
            "odds": {"american": {"value": price}, "total": {"value": total} if total else {}},
            "current": {"target": {"value": target}} if target else {}}


ITEMS = [item("Total Points", "-104", "9.5"), item("Total Points", "-122", "9.5"),
         item("Points Milestones", "-104", target=10.0), item("Points Milestones", "+170", target=12.0),
         item("Points Milestones", "+382", target=15.0), item("First Basket", "+900")]
GET = lambda url: {"displayName": "Tobias Harris"} if "/athletes/" in url else {"items": ITEMS, "pageCount": 1}


class EspnProps(unittest.TestCase):
    def setUp(self):
        espnprops._cache.clear()
        espnprops._names.clear()

    def test_shape_matches_the_odds_api(self):
        o = espnprops.event_odds("NBA", "401", get=GET)
        q = props.quotes(o, "player_points")
        self.assertEqual(q, {"Tobias Harris": {"DraftKings": {9.5: {"over": -104, "under": -122}}}})
        self.assertEqual(o["source"], "ESPN (DraftKings)")
        self.assertIsNone(espnprops.event_odds("NHL", "401", get=GET))

    def test_milestones_are_the_alt_ladder(self):
        o = espnprops.event_odds("NBA", "401", get=GET)
        row = {"prop": {"market": "player_points"}, "side": "over", "line": 9.5, "player": "Tobias Harris"}
        rung = altprops.find_rung(row, o)
        self.assertEqual((rung["point"], rung["price"]), (14.5, 382))   # 15+ is the first rung at +200 or better

    def test_joey_reads_espn_first_and_spends_no_credits(self):
        g = {"event_id": "401", "source": "espn", "league": "NBA", "league_name": "NBA", "start": "2030-01-01T00:00Z",
             "away": {"name": "A"}, "home": {"name": "B"}}
        with mock.patch.object(espnprops, "event_odds", side_effect=lambda lg, e: espnprops.to_odds(ITEMS, "u", GET)), \
                mock.patch.object(joeyprops.altlines, "api_key", return_value=""):
            rows, note = joeyprops.candidates([g])
        self.assertIsNone(note)
        self.assertEqual({r["side"] for r in rows}, {"over", "under"})
        self.assertTrue(all(r["source_name"] == "ESPN (DraftKings)" for r in rows))
        self.assertEqual(altprops.odds_event(rows[0]), "espn:401")


if __name__ == "__main__":
    unittest.main()
