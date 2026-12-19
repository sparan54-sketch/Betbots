import unittest

from betbots import engine


def pick(date, result="win", pl=1.0):
    return {"date": date, "result": result, "pl": pl, "units": 1}


class RecordReset(unittest.TestCase):
    def test_record_counts_from_the_reset_once_the_first_card_is_out(self):
        old = [pick("2026-12-17", "loss", -1.0), pick("2026-12-18", "loss", -2.0)]
        self.assertEqual(engine.record_picks("joey", old), old)          # no post-reset card yet: old record stands
        new = old + [pick("2026-12-19")]
        self.assertEqual(engine.record_picks("joey", new), new[-1:])     # first card out: only it counts
        s = engine.summarize(engine.record_picks("joey", new))
        self.assertEqual((s["wins"], s["losses"], s["units"]), (1, 0, 1.0))
        self.assertEqual(len(new), 3)                                    # nothing is deleted

    def test_gunnin_ceo_and_marty_keep_their_records(self):
        ps = [pick("2026-12-17", "loss", -1.0), pick("2026-12-19")]
        self.assertEqual(engine.record_picks("gunnin", ps), ps)
        self.assertEqual(engine.record_picks("ceo", ps), ps)
        self.assertEqual(engine.record_picks("marty", ps), ps)

    def test_save_marks_the_reset_but_keeps_picks_and_brain(self):
        import os, tempfile, json
        from datetime import datetime, timezone
        from betbots import personas
        bot = personas.BOTS["chode"]
        st = {"bot": {}, "picks": [pick("2026-12-17", "loss", -1.0), pick("2026-12-19")], "brain": {"weights": {"x": 0.3}}}
        with tempfile.TemporaryDirectory() as d:
            engine.save(bot, st, d, datetime(2026, 12, 19, 17, tzinfo=timezone.utc))
            out = json.load(open(os.path.join(d, "chode.json")))
        self.assertEqual(out["record_start"], "2026-12-19")
        self.assertEqual(len(out["picks"]), 2)
        self.assertEqual(out["brain"], {"weights": {"x": 0.3}})
        self.assertEqual((out["summary"]["wins"], out["summary"]["losses"]), (1, 0))


if __name__ == "__main__":
    unittest.main()
