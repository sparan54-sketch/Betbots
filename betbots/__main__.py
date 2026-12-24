"""CLI: python -m betbots {nightly|daily|picks|grade|early|backtest|ceo|check}

nightly = grade everything, then post the cards for --date (default tomorrow, ET): Joey and Kok first, then Chode,
then Marty and his call, then Israeli CEO Bot's table meeting once every bot has carded. The 11am ET scheduled run
passes today's date. `ceo` holds just the meeting for --date (default today, ET)."""
import argparse
from datetime import datetime, timedelta, timezone

from . import engine


def main():
    ap = argparse.ArgumentParser(prog="betbots")
    ap.add_argument("command", choices=["nightly", "daily", "picks", "grade", "backtest", "early", "ceo", "check"])
    ap.add_argument("--data-dir", default=engine.DEFAULT_DATA)
    ap.add_argument("--hours", type=int, default=24, help="look-ahead window for picks")
    ap.add_argument("--dry-run", action="store_true", help="print picks without saving")
    ap.add_argument("--force", action="store_true", help="allow a second card on the same day")
    ap.add_argument("--start", help="backtest start YYYY-MM-DD")
    ap.add_argument("--end", help="backtest end YYYY-MM-DD")
    ap.add_argument("--date", help="ET date YYYY-MM-DD to card: for `picks`/`daily` (default: next 24h) and "
                                    "`early`/`nightly` (default tomorrow)")
    ap.add_argument("--bots", help="comma list of bot slugs to card (picks/daily/nightly), e.g. gunnin; the rest "
                                    "are left alone and a bot that already carded that day still counts for equal cards")
    ap.add_argument("--leagues", help="comma list for backtest, e.g. NBA,NHL,NFL")
    a = ap.parse_args()
    tomorrow = (datetime.now(timezone.utc).astimezone(engine.ET) + timedelta(days=1)).date()
    given = datetime.strptime(a.date, "%Y-%m-%d").date() if a.date else None
    if a.command in ("grade", "daily", "nightly", "picks"):
        from . import parlay
        parlay.status()          # one free call: is the backup line source's key working?
    if a.command in ("grade", "daily", "nightly"):
        engine.cmd_grade(a.data_dir)
    only = set(a.bots.split(",")) if a.bots else None
    label = None
    if a.command in ("picks", "daily"):
        label = engine.cmd_picks(a.data_dir, a.hours, dry=a.dry_run, force=a.force, day=given, only=only)
    if a.command == "nightly":
        label = engine.cmd_picks(a.data_dir, dry=a.dry_run, force=a.force, day=given or tomorrow, only=only)
    if label and not a.dry_run:     # the table meets once every bot has posted for that date
        engine.cmd_ceo(a.data_dir, label)
    if a.command == "ceo":
        today = datetime.now(timezone.utc).astimezone(engine.ET).date()
        engine.cmd_ceo(a.data_dir, (given or today).strftime("%Y-%m-%d"), dry=a.dry_run, force=a.force)
    if label and not a.dry_run:     # every card against its rules, out loud
        engine.cmd_check(a.data_dir, label)
    if a.command == "check":
        today = datetime.now(timezone.utc).astimezone(engine.ET).date()
        raise SystemExit(1 if engine.cmd_check(a.data_dir, (given or today).strftime("%Y-%m-%d")) else 0)
    if a.command == "early":
        engine.cmd_early(a.data_dir, given or tomorrow, dry=a.dry_run)
    if a.command == "backtest":
        engine.cmd_backtest(a.data_dir, datetime.strptime(a.start, "%Y-%m-%d"),
                            datetime.strptime(a.end, "%Y-%m-%d"),
                            a.leagues.split(",") if a.leagues else None)


if __name__ == "__main__":
    main()
