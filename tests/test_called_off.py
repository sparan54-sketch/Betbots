"""One rule decides when a game was called off or isn't over (espn.unsettled). Every grader has to follow it."""
import unittest
from unittest import mock

from betbots import bigboys, espn, gunnin, joeyprops, props

VOID = ["STATUS_POSTPONED", "STATUS_CANCELED", "STATUS_CANCELLED", "STATUS_SUSPENDED", "STATUS_FORFEIT"]
PENDING = ["STATUS_SCHEDULED", "STATUS_IN_PROGRESS", "STATUS_HALFTIME", "STATUS_DELAYED", "STATUS_RAIN_DELAY", ""]


def summary(name, completed):
    return {"header": {"competitions": [{
        "status": {"type": {"name": name, "completed": completed}},
        "competitors": [{"homeAway": "home", "score": "3"}, {"homeAway": "away", "score": "1"}]}]},
        "boxscore": {"players": []}}


def pick(league):
    return {"player": "Test Player", "side": "over", "line": 1.5, "league": league,
            "prop": {"group": "rushing", "stat": "YDS", "label": "rush yards"}}


def game_result(s):
    with mock.patch.object(espn, "summary", return_value=s):
        return espn.result("NBA", "1")


GRADERS = {
    "game lines": game_result,
    "shots props": lambda s: props.settle(pick("NHL"), s),
    "joey props": lambda s: joeyprops.settle(pick("NFL"), s),
    "first basket": lambda s: bigboys.settle_first_basket(pick("NBA"), s),
    "anytime NFL": lambda s: gunnin.settle_anytime(pick("NFL"), s),
    "anytime NHL": lambda s: gunnin.settle_anytime(pick("NHL"), s),
}


class CalledOff(unittest.TestCase):
    def test_a_called_off_game_voids_in_every_grader(self):
        for who, grade in GRADERS.items():
            for name in VOID:
                for completed in (True, False):
                    with self.subTest(who=who, name=name, completed=completed):
                        self.assertEqual(grade(summary(name, completed)), {"status": "void", "detail": name})

    def test_an_unfinished_game_stays_pending_in_every_grader(self):
        for who, grade in GRADERS.items():
            for name in PENDING:
                with self.subTest(who=who, name=name):
                    self.assertEqual(grade(summary(name, False)), {"status": "pending", "detail": name})

    def test_a_finished_game_goes_on_to_be_graded(self):
        self.assertEqual(game_result(summary("STATUS_FINAL", True))["status"], "final")
        for who, grade in GRADERS.items():
            with self.subTest(who=who):
                self.assertNotEqual(grade(summary("STATUS_FINAL", True))["detail"], "STATUS_FINAL")

    def test_tennis_waits_on_a_suspended_match(self):
        """A suspended tennis match often resumes, so it stays pending. Postponed and cancelled ones void."""
        p = {"team": "A One"}

        def grade(name):
            return gunnin.settle_tennis(p, {"status": {"type": {"name": name, "completed": False}}, "competitors": [
                {"athlete": {"displayName": "A One"}}, {"athlete": {"displayName": "B Two"}}]}, "A One", "B Two")["status"]
        self.assertEqual([grade(n) for n in VOID], ["void", "void", "void", "pending", "pending"])


if __name__ == "__main__":
    unittest.main()
