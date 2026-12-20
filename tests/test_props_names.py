import unittest

from betbots.props import same_player


class NameMatchTest(unittest.TestCase):
    def test_suffixes(self):
        self.assertTrue(same_player("Anthony Richardson", "Anthony Richardson Sr."))
        self.assertTrue(same_player("Marvin Harrison Jr.", "Marvin Harrison"))
        self.assertTrue(same_player("Kenneth Walker III", "Kenneth Walker"))
        self.assertFalse(same_player("Michael Pittman Jr.", "Michael Pittman Sr."))

    def test_existing_rules(self):
        self.assertTrue(same_player("Alex Ovechkin", "Alexander Ovechkin"))
        self.assertFalse(same_player("Josh Allen", "Josh Jacobs"))
