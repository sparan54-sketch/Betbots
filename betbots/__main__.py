"""CLI: python -m betbots {daily|picks|grade|backtest}"""
import argparse
from datetime import datetime

from . import engine


def main():
    ap = argparse.ArgumentParser(prog="betbots")
    ap.add_argument("command", choices=["daily", "picks", "grade", "backtest"])
    ap.add_argument("--data-dir", default=engine.DEFAULT_DATA)
    ap.add_argument("--hours", type=int, default=24, help="look-ahead window for picks")
    ap.add_argument("--dry-run", action="store_true", help="print picks without saving")
    ap.add_argument("--force", action="store_true", help="allow a second card on the same day")
    ap.add_argument("--start", help="backtest start YYYY-MM-DD")
    ap.add_argument("--end", help="backtest end YYYY-MM-DD")
    ap.add_argument("--leagues", help="comma list for backtest, e.g. NBA,NHL,NFL")
    a = ap.parse_args()
    if a.command in ("grade", "daily"):
        engine.cmd_grade(a.data_dir)
    if a.command in ("picks", "daily"):
        engine.cmd_picks(a.data_dir, a.hours, dry=a.dry_run, force=a.force)
    if a.command == "backtest":
        engine.cmd_backtest(a.data_dir, datetime.strptime(a.start, "%Y-%m-%d"),
                            datetime.strptime(a.end, "%Y-%m-%d"),
                            a.leagues.split(",") if a.leagues else None)


if __name__ == "__main__":
    main()
