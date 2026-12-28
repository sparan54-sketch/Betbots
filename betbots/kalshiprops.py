"""Kalshi player props: the free backup when The Odds API can't be read (out of credits, or no key).

Kalshi (a CFTC-regulated exchange) lists player-stat contracts on NBA, NFL and NHL games, read from its public market
data (no account or key). Each contract is one step of a ladder: "Sam Hauser: 15+ points" is Over 14.5 when you buy
YES and Under 14.5 when you buy NO. They are handed to the bots in The Odds API's shape (one book, "Kalshi"), so every
prop reader prices them with its own rules: the main line is the step closest to a coin flip.

A side counts only if it's really tradable, as for Kalshi's game lines (kalshi.buy: at least kalshi.MIN_SIZE
contracts at the ask, a bid/ask gap of at most kalshi.MAX_GAP, the taker fee included in the price), and the contract
has traded at least MIN_VOLUME times, so a price nobody has dealt at is never used. Games are matched to ESPN's by
date and both team names, from the contract's own rules ("the Cleveland vs Boston Pro Basketball game"); anything
that doesn't match cleanly is left out. Grading is unchanged: ESPN's box score settles the pick.

Kalshi turns away clients that ask too fast, so each series is read once a run, PAUSE seconds apart, and a refusal
is retried a few times before the series is skipped.
"""
import json
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from . import espn, kalshi

ET = ZoneInfo("America/New_York")

SOURCE = "Kalshi"
MIN_VOLUME = 25        # contracts traded on a step before its price is used
PAUSE = 2.5            # seconds between two reads
# league -> [(Odds API market key, Kalshi series, two_way)]; two_way False = a Yes/No "anytime" market at 1+
SERIES = {
    "NBA": [("player_points", "KXNBAPTS", True), ("player_rebounds", "KXNBAREB", True),
            ("player_assists", "KXNBAAST", True)],
    "NFL": [("player_pass_yds", "KXNFLPASSYDS", True), ("player_reception_yds", "KXNFLRECYDS", True),
            ("player_anytime_td", "KXNFLANYTD", False)],
    "NHL": [("player_goal_scorer_anytime", "KXNHLGOAL", False)],
}
GAME = re.compile(r"in the (.+?) vs\.? (.+?) (?:Pro Basketball|Pro Football|Pro Hockey|NBA|NFL|NHL) game", re.I)
_cache, _last = {}, [0.0]


def _get(url):
    for attempt in range(4):
        wait = _last[0] + PAUSE - time.time()
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
        try:
            req = urllib.request.Request(url, headers={"Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == 3:
                raise
            time.sleep(PAUSE * (attempt + 2))


def read(ticker, get=_get):
    """Every open market of one Kalshi series, or None if it can't be read."""
    if ticker in _cache:
        return _cache[ticker]
    url, out, cursor = f"{kalshi.API}?series_ticker={ticker}&status=open&limit=1000", [], ""
    try:
        for _ in range(5):
            d = get(url + (f"&cursor={cursor}" if cursor else ""))
            out += d.get("markets") or []
            cursor = d.get("cursor")
            if not cursor:
                break
    except Exception as e:
        print(f"  ! Kalshi props {ticker}: {type(e).__name__}")
        _cache[ticker] = None
        return None
    _cache[ticker] = {"url": kalshi.page_url(ticker), "fetched_from": url, "markets": out,
                      "read_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    return _cache[ticker]


def _player(m):
    return (m.get("title") or "").split(":", 1)[0].strip()


def same_game(m, game):
    """True when a contract is for this ESPN game: same date (ET, within a day) and both teams named in its rules."""
    d = kalshi.event_date(kalshi.event_key(m)) if "-" in (m.get("event_ticker") or "") else None
    day = espn.parse_time(game["start"]).astimezone(ET).date()
    g = GAME.search(m.get("rules_primary") or "")
    if not d or abs((d - day).days) > 1 or not g:
        return False
    a, b = g.group(1), g.group(2)
    return (kalshi._same(a, game["away"]) and kalshi._same(b, game["home"])) or \
           (kalshi._same(a, game["home"]) and kalshi._same(b, game["away"]))


def event_odds(game, get=_get):
    """One game's Kalshi player props in The Odds API's shape: {'url', 'read_at', 'source', 'bookmakers': [Kalshi]},
    or None when Kalshi has none for it."""
    league = game.get("league")
    if league not in SERIES or game.get("source") != "espn" or game.get("historical"):
        return None
    markets, first = [], None
    for key, ticker, two_way in SERIES[league]:
        b = read(ticker, get)
        if not b:
            continue
        outs = []
        for m in b["markets"]:
            n = m.get("floor_strike")
            if n is None or kalshi._f(m, "volume_fp") < MIN_VOLUME or not _player(m) or not same_game(m, game):
                continue
            if not two_way and float(n) != 0.5:
                continue                     # anytime = the 1+ step only
            y, no = kalshi.buy(m, "yes"), kalshi.buy(m, "no")
            py, pn = (kalshi.american(y[0]) if y else None), (kalshi.american(no[0]) if no else None)
            names = ("Over", "Under") if two_way else ("Yes", "No")
            for name, price in zip(names, (py, pn)):
                if price is not None:
                    outs.append({"name": name, "description": _player(m), "point": float(n), "price": price})
        if outs:
            markets.append({"key": key, "outcomes": outs})
            first = first or b
    if not markets:
        return None
    return {"url": first["url"], "fetched_from": first["fetched_from"], "read_at": first["read_at"], "source": SOURCE,
            "bookmakers": [{"key": "kalshi", "title": kalshi.BOOK, "markets": markets}]}
