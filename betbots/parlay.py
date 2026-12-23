"""ParlayAPI (parlay-api.com): the free backup line source, 1,000 credits a month on the free plan.

Joey's alt spreads read here first (1 credit a game: markets x regions, like The Odds API), which saves The Odds API's
credits for the player props and alt prop ladders only it serves. The events list is free. The key comes from the
PARLAY_API_KEY environment variable and is sent in the X-API-Key header, never in a URL or a log.
Any failure (no key, no matching game, out of credits, a bad answer) falls back to The Odds API.
"""
import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from . import altlines

API = "https://parlay-api.com/v1"
SOURCE = "ParlayAPI"
CREDITS = {"left": None, "used": 0}
_cache = {}


def key():
    return os.environ.get("PARLAY_API_KEY", "").strip()


def _num(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def _get(url):
    req = urllib.request.Request(url, headers={"Accept": "application/json", "X-API-Key": key(),
                                               "User-Agent": "betbots/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        left, last = _num(r.headers.get("x-requests-remaining")), _num(r.headers.get("x-requests-last"))
        data = json.load(r)
    if left is not None:
        CREDITS["left"] = left
    CREDITS["used"] += last or 0
    if left is not None and last:
        print(f"  ParlayAPI: {left} credits left ({CREDITS['used']} used this run)")
    return data


def _rows(d, *names):
    """The list inside an answer: the answer itself, or its first list-valued field among `names`."""
    if isinstance(d, list):
        return d
    for n in names:
        if isinstance((d or {}).get(n), list):
            return d[n]
    return []


def events(league):
    """Upcoming events for one league, in The Odds API's field names (free: no credits)."""
    sport = altlines.SPORTS.get(league)
    if not sport:
        return []
    url = f"{API}/sports/{sport}/events?dateFormat=iso"
    if url not in _cache:
        out = []
        for e in _rows(_get(url), "data", "events"):
            out.append({"id": e.get("id") or e.get("event_id"),
                        "home_team": e.get("home_team") or e.get("home"),
                        "away_team": e.get("away_team") or e.get("away"),
                        "commence_time": e.get("commence_time") or e.get("start_time")})
        _cache[url] = [e for e in out if e["id"] and e["commence_time"]]
    return _cache[url]


def event_odds(league, event_id, markets="alternate_spreads"):
    """One event's odds: {'url', 'read_at', 'source', 'bookmakers': [...]} like altlines.event_odds."""
    q = urllib.parse.urlencode({"regions": "us", "markets": markets, "oddsFormat": "american", "dateFormat": "iso"})
    url = f"{API}/sports/{altlines.SPORTS[league]}/events/{urllib.parse.quote(str(event_id))}/odds?{q}"
    if url not in _cache:
        d = _get(url)
        if isinstance(d, dict) and not d.get("bookmakers"):
            inner = _rows(d, "data", "odds", "events")
            d = inner[0] if inner and isinstance(inner[0], dict) else d
        elif isinstance(d, list):
            d = d[0] if d else {}
        _cache[url] = {"url": url, "read_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                       "source": SOURCE, "bookmakers": (d or {}).get("bookmakers") or []}
    return _cache[url]


def status():
    """One free call to show whether the key works; prints a line, never raises. Returns True when it works."""
    if not key():
        print("ParlayAPI: no PARLAY_API_KEY set (backup line source off)")
        return False
    try:
        n = len(events("NBA"))
        left = CREDITS["left"]
        print(f"ParlayAPI: key works ({n} NBA games listed" + (f", {left} credits left)" if left is not None else ")"))
        return True
    except Exception as e:             # a bad key is a 401 here
        print(f"ParlayAPI: not working ({type(e).__name__}: {getattr(e, 'code', '') or e})")
        return False
