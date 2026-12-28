"""Kok Gobler Bot's nightly card: 5 women's college basketball + 2 NHL shots props, the Devils rule, filling a
thin night to 7, equal cards with the other three bots, Chode's Kok Fade, and the low-credit pause."""
import os
import unittest
from unittest import mock

from betbots import altlines, engine, props
from betbots import brain as B
from betbots.personas import BOTS
from tests.test_chode import cand
from tests.test_kok_props import NOW, api_event, book, nhl_game, odds, outcome, shots_row

KOK, CHODE = BOTS["kok"], BOTS["chode"]
DEV = "New Jersey Devils"
DEV_MATCHUP = f"Detroit Red Wings @ {DEV}"


def women(n, fair=0.45):
    return [cand(f"w{i}", "NCAAW", price=150, fair=fair, matchup=f"Away W{i} @ Home W{i}") for i in range(n)]


def shots(n):
    return [shots_row(i, f"Skater {i}", fair=0.55) for i in range(n)]


def devils(ml=-150, pl=130):
    """The Devils' verified plays for one game: moneyline and -1.5 puck line."""
    return [cand("nhldev", "NHL", "ML", "home", price=ml, fair=0.55, team=DEV, matchup=DEV_MATCHUP),
            cand("nhldev", "NHL", "SPREAD", "home", price=pl, fair=0.45, team=DEV, line=-1.5, matchup=DEV_MATCHUP),
            cand("nhldev", "NHL", "ML", "away", price=130, fair=0.45, team="Detroit Red Wings", matchup=DEV_MATCHUP)]


def devils_game():
    return nhl_game("dev", "Detroit Red Wings", DEV)


def state(slug):
    return {"picks": [], "brain": B.new_brain(BOTS[slug].prior), "bot": {"name": BOTS[slug].name}}


def fake_vc(ncaaw, dev=(), other=()):
    """verified_candidates stand-in: the Devils game alone (the rule reads it with no range limit), else the board."""
    def vc(games, taken, lo, hi):
        if lo < -1000:
            return [dict(c) for c in dev], {}
        return [dict(c) for c in list(ncaaw) + list(other)], {}
    return vc


def kok_choose(ncaaw, prop_rows, games=(), dev=(), note=None, other=()):
    st = state("kok")
    with mock.patch.object(engine, "verified_candidates", side_effect=fake_vc(ncaaw, dev, other)), \
            mock.patch.object(props, "candidates", return_value=([dict(r) for r in prop_rows], {}, note)):
        card = engine.choose(KOK, st, list(games))
    return card, st


_offline = mock.patch("betbots.kalshiprops.event_odds", return_value=None)   # these cards never read Kalshi live


def setUpModule():
    _offline.start()


def tearDownModule():
    _offline.stop()


class FullNight(unittest.TestCase):
    def test_five_ncaaw_plus_two_props(self):
        card, st = kok_choose(women(8), shots(4))
        self.assertEqual([p["market"] for p in card], ["ML"] * 5 + ["SHOTS"] * 2)
        self.assertEqual(sum(p["league"] == "NCAAW" for p in card), 5)
        props_ = [p for p in card if p["market"] == "SHOTS"]
        self.assertEqual(len({p["player"] for p in props_}), 2)          # two different players
        self.assertFalse(any(p["fallback"] for p in card))
        self.assertEqual(st["_mix"]["size"], 7)

    def test_props_priced_every_night_with_his_range(self):
        with mock.patch.object(engine, "verified_candidates", side_effect=fake_vc(women(8))), \
                mock.patch.object(props, "candidates", return_value=([], {}, None)) as m:
            engine.choose(KOK, state("kok"), [])
        self.assertEqual(m.call_args[0][2:], (-250, 250))                 # even with 8 NCAAW plays
        with mock.patch.object(engine, "verified_candidates", return_value=([], {})), \
                mock.patch.object(props, "candidates", return_value=([], {}, None)) as m:
            engine.choose(BOTS["joey"], state("joey"), [])
        self.assertFalse(m.called)                                        # props are Kok's only

    def test_other_sports_only_as_a_last_resort(self):
        nba = [cand(f"n{i}", "NBA", price=150, fair=0.7) for i in range(6)]
        card, _ = kok_choose(women(8), shots(4), other=nba)
        self.assertEqual({p["league"] for p in card}, {"NCAAW", "NHL"})      # a full night: none
        card, _ = kok_choose(women(1), [shots_row(0, "Skater 0", fair=0.55)], other=nba)
        self.assertEqual([p["league"] for p in card], ["NCAAW", "NHL"] + ["NBA"] * 5)
        self.assertEqual([p["fallback"] for p in card], [False] * 2 + [True] * 5)


class DevilsRule(unittest.TestCase):
    def test_moneyline_in_range_replaces_one_ncaaw_pick(self):
        card, st = kok_choose(women(8), shots(4), games=[devils_game()], dev=devils(ml=-150))
        self.assertEqual(len(card), 7)
        dev = [p for p in card if p.get("house")]
        self.assertEqual(len(dev), 1)
        self.assertEqual((dev[0]["market"], dev[0]["team"], dev[0]["price"]), ("ML", DEV, -150))
        self.assertTrue(dev[0]["forced"])
        self.assertEqual(sum(p["league"] == "NCAAW" for p in card), 4)
        self.assertEqual(sum(p["market"] == "SHOTS" for p in card), 2)
        self.assertIsNone(st["_mix"]["house_note"])

    def test_devils_taken_even_when_his_model_hates_it(self):
        card, _ = kok_choose(women(8), shots(4), games=[devils_game()],
                             dev=[dict(devils(ml=-240)[0], fair=0.30)])        # big negative EV
        dev = next(p for p in card if p.get("house"))
        self.assertLess(dev["ev"], 0)
        self.assertGreaterEqual(dev["units"], 1)

    def test_moneyline_past_minus_250_takes_the_puck_line(self):
        card, _ = kok_choose(women(8), shots(4), games=[devils_game()], dev=devils(ml=-280, pl=110))
        dev = next(p for p in card if p.get("house"))
        self.assertEqual((dev["market"], dev["line"], dev["price"]), ("SPREAD", -1.5, 110))
        self.assertEqual(sum(p["league"] == "NCAAW" for p in card), 4)

    def test_moneyline_above_plus_250_means_no_devils_bet(self):
        card, st = kok_choose(women(8), shots(4), games=[devils_game()], dev=devils(ml=260))
        self.assertFalse(any(p.get("house") for p in card))
        self.assertEqual(sum(p["league"] == "NCAAW" for p in card), 5)     # slot goes back to NCAAW
        self.assertIn("+260", st["_mix"]["house_note"])

    def test_no_devils_game_no_devils_pick(self):
        card, st = kok_choose(women(8), shots(4), games=[nhl_game(1)], dev=devils())
        self.assertFalse(any(p.get("house") for p in card))
        self.assertIsNone(st["_mix"]["house_note"])

    def test_write_up_explains_the_house_rule(self):
        cards, states = run_four(women(8), shots(4), games=[devils_game()], dev=devils(ml=-150))
        dev = next(p for p in cards["kok"] if p.get("house"))
        self.assertIn("Devils", dev["reasoning"])
        self.assertNotIn("Thin board", dev["reasoning"])
        cards, states = run_four(women(8), shots(4), games=[devils_game()], dev=devils(ml=-300, pl=105))
        dev = next(p for p in cards["kok"] if p.get("house"))
        self.assertIn("-1.5", dev["reasoning"])


class AlwaysSeven(unittest.TestCase):
    def test_thin_ncaaw_night_fills_with_more_props(self):
        card, st = kok_choose(women(3), shots(4))
        self.assertEqual([p["market"] for p in card], ["ML"] * 3 + ["SHOTS"] * 4)     # 7 = 3 + 4
        self.assertFalse(any(p["fallback"] for p in card))
        self.assertIn("so the card is filled to 7 with 2 more shots props",
                      engine.card_notes(st["_mix"], card, False)[0])

    def test_second_player_from_a_game_already_used(self):
        rows = [shots_row(0, "Skater A", fair=0.55), dict(shots_row(0, "Skater B", fair=0.5)),
                shots_row(1, "Skater C", fair=0.55)]
        card, _ = kok_choose(women(3), rows)
        self.assertEqual(len(card), 6)                                            # 3 + every player priced
        self.assertEqual(len({p["player"] for p in card if p.get("player")}), 3)

    def test_few_props_means_more_ncaaw(self):
        card, _ = kok_choose(women(8), shots(1))
        self.assertEqual([p["league"] for p in card], ["NCAAW"] * 5 + ["NHL"] + ["NCAAW"])

    def test_then_nhl_game_lines(self):
        lines = [cand(f"nhlg{i}", "NHL", "ML", price=130, fair=0.45, matchup=f"Away H{i} @ Home H{i}") for i in range(4)]
        nba = [cand(f"n{i}", "NBA", price=150, fair=0.7) for i in range(6)]
        card, st = kok_choose(women(2), shots(2), other=lines + nba)
        self.assertEqual(len(card), 7)
        self.assertEqual(sum(p["league"] == "NHL" and p["market"] == "ML" for p in card), 3)
        self.assertFalse(any(p["league"] == "NBA" for p in card))
        self.assertIn("3 NHL game lines", engine.card_notes(st["_mix"], card, False)[0])

    def test_nothing_else_anywhere_is_a_short_card(self):
        card, st = kok_choose(women(2), shots(1))
        self.assertEqual(len(card), 3)
        self.assertTrue(any(n.startswith("Short card:") for n in engine.card_notes(st["_mix"], card, False)))

    def test_cut_keeps_the_mix_and_the_devils(self):
        card, _ = kok_choose(women(8), shots(4), games=[devils_game()], dev=devils(ml=-150))
        for m, (a, b) in ((6, (4, 2)), (5, (4, 1)), (4, (3, 1)), (3, (2, 1)), (2, (1, 1)), (1, (1, 0))):
            cut = KOK.cut(card, m)
            self.assertEqual((sum(p["market"] != "SHOTS" for p in cut), sum(p["market"] == "SHOTS" for p in cut)),
                             (a, b), m)
            self.assertTrue(cut[0].get("house"), m)                          # the Devils are kept first

    def test_cut_of_a_filled_card_keeps_the_mix_first(self):
        card, _ = kok_choose(women(3), shots(4))
        cut = KOK.cut(card, 5)
        self.assertEqual([p["market"] for p in cut], ["ML"] * 3 + ["SHOTS"] * 2)


def run_four(ncaaw, prop_rows, games=(), dev=(), note=None, nba_n=8):
    nba = [cand(f"n{i}", "NBA", price=120, fair=0.5, matchup=f"Away {i} @ Home {i}") for i in range(nba_n)]

    def vc(gs, taken, lo, hi):
        if lo < -1000:
            return [dict(c) for c in dev], {}
        return [dict(c) for c in (list(ncaaw) + nba if (lo, hi) == (-250, 250) else nba)], {}
    states = {s: state(s) for s in ("joey", "kok", "chode", "marty")}
    with mock.patch.object(engine, "verified_candidates", side_effect=vc), \
            mock.patch.object(props, "candidates", return_value=([dict(r) for r in prop_rows], {}, note)), \
            mock.patch.dict(os.environ, {"ODDS_API_KEY": ""}):
        cards = engine.make_cards(states, list(games), NOW)
    return cards, states


class EqualCards(unittest.TestCase):
    def test_full_kok_card_and_everyone_matches(self):
        cards, states = run_four(women(8), shots(4))
        n = len(cards["kok"])
        self.assertEqual({s: len(c) for s, c in cards.items()}, {s: n for s in cards})
        self.assertEqual(sum(p["market"] == "SHOTS" for p in cards["kok"]), KOK.PLAN[n][1])
        self.assertEqual(sum(p["market"] == "H2H" for p in cards["marty"]), 1)

    def test_thin_kok_night_no_longer_shortens_every_card(self):
        cards, states = run_four(women(2), shots(3), nba_n=12)
        n = len(cards["joey"])
        self.assertEqual({s: len(c) for s, c in cards.items()}, {s: n for s in cards})
        self.assertGreater(n, 3)                                     # Kok no longer caps the night at 3
        self.assertEqual([p["league"] for p in cards["kok"]][:3], ["NCAAW"] * 2 + ["NHL"])

    def test_kok_cut_by_a_shorter_bot_keeps_the_mix(self):
        cards, states = run_four(women(8), shots(4), nba_n=5)      # Joey only has 5
        self.assertEqual(len(cards["joey"]), 5)
        self.assertEqual([p["market"] for p in cards["kok"]], ["ML"] * 4 + ["SHOTS"])
        self.assertEqual(states["kok"]["card_notes"]["2026-12-08"], [])  # not his shortfall: no short-card note

    def test_marty_call_reads_props_and_devils(self):
        cards, _ = run_four(women(8), shots(4), games=[devils_game()], dev=devils(ml=-150))
        call = next(p for p in cards["marty"] if p["market"] == "H2H")
        self.assertEqual(set(call["h2h"]["kok_ids"]), {p["id"] for p in cards["kok"]})
        self.assertTrue(any(p.get("house") for p in cards["kok"]))


class ChodeKokFade(unittest.TestCase):
    def test_fade_skips_props_and_still_fades(self):
        kok_card = [dict(shots_row(1, "Cale Makar", fair=0.2), id="k-prop", units=1, prob=0.2, ev=-0.5),
                    dict(cand("w1", "NCAAW", price=150, fair=0.45), id="k-w1", units=1)]
        rows = CHODE.evaluate([cand("w1", "NCAAW", side="away", price=-170, fair=0.55, team="Away W1"),
                               cand("nhl1", "NHL", side="under", market="TOTAL", line=2.5, price=-110)],
                              B.new_brain(CHODE.prior))
        fade = CHODE.kok_fade(rows, kok_card, B.new_brain(CHODE.prior), set())
        self.assertIsNotNone(fade)
        self.assertEqual(fade["event_id"], "w1")
        self.assertEqual(fade["faded"]["id"], "k-w1")

    def test_four_bot_run_with_only_props_fadeable(self):
        cards, _ = run_four([], shots(4))                     # no women's games: props, then NBA fill
        self.assertEqual({s: len(c) for s, c in cards.items()}, {s: len(cards["joey"]) for s in cards})
        self.assertGreater(len(cards["kok"]), 0)
        self.assertTrue(all(p["market"] == "SHOTS" or p["league"] == "NBA" for p in cards["kok"]))


class CreditPause(unittest.TestCase):
    def setUp(self):
        self.saved = dict(altlines.CREDITS)

    def tearDown(self):
        altlines.CREDITS.clear()
        altlines.CREDITS.update(self.saved)

    def test_low_credits_mean_no_prop_calls(self):
        altlines.CREDITS.update(left=40, used=0)
        fetch = mock.Mock()
        pc, pd, note = props.candidates([nhl_game(1)], fetch=fetch, list_events=lambda: [api_event(1)])
        self.assertEqual(pc, [])
        self.assertFalse(fetch.called)
        self.assertTrue(props.paused(note))
        self.assertIn("40 left", note)

    def test_paused_card_has_no_props(self):
        card, st = kok_choose(women(8), [], note=f"{props.PAUSED} (40 left, 50 needed).")
        self.assertEqual([p["league"] for p in card], ["NCAAW"] * 7)
        notes = engine.card_notes(st["_mix"], card, False)
        self.assertTrue(any(n.startswith(props.PAUSED) for n in notes))
        card, st = kok_choose(women(3), [], note=f"{props.PAUSED} (40 left, 50 needed).")
        self.assertEqual(len(card), 3)

    def test_pricing_stops_once_there_is_enough_choice(self):
        altlines.CREDITS.update(left=400, used=0)
        teams = [(f"Away Club {c}", f"Home Club {c}") for c in "ABCDEFGH"]
        games = [dict(nhl_game(i, a, h), start=f"2026-12-09T0{i}:00Z") for i, (a, h) in enumerate(teams)]
        evs = [dict(api_event(i, a, h), commence_time=f"2026-12-09T0{i}:00:00Z") for i, (a, h) in enumerate(teams)]
        calls = []

        def fetch(eid):
            calls.append(eid)
            n = f"Player {eid}"
            return odds(book("DraftKings", outcome("Over", n, 2.5, -110), outcome("Under", n, 2.5, -110)), eid=eid)
        pc, _, _ = props.candidates(games, fetch=fetch, list_events=lambda: evs)
        self.assertEqual(calls, ["ev0", "ev1", "ev2", "ev3"])          # soonest first, stops at 4 games with props
        self.assertEqual(len({c["event_id"] for c in pc}), 4)

        def empty(eid):
            calls.append(eid)
            return odds(eid=eid)
        calls.clear()
        props.candidates(games, fetch=empty, list_events=lambda: evs)
        self.assertEqual(len(calls), props.MAX_GAMES)                    # never more than 6 credits a night


if __name__ == "__main__":
    unittest.main()
