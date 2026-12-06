"""Counter-Strike 2 match odds via odds-api.io (needs ODDS_API_IO_KEY; silently skipped without it).

Docs: https://docs.odds-api.io  - decimal odds, `ML` market, results in `scores` once status=settled.
Free keys are 100 req/hour, 500/day; this module uses ~1 request per 10 matches.
"""
import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from .odds import american_from_decimal

BASE = "https://api.odds-api.io/v3"


def enabled():
    return bool(os.environ.get("ODDS_API_IO_KEY"))


def _get(path, **q):
    q["apiKey"] = os.environ["ODDS_API_IO_KEY"]
    url = f"{BASE}{path}?{urllib.parse.urlencode(q)}"
    req = urllib.request.Request(url, headers={"User-Agent": "betbots/1.0", "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=25) as r:
        raw = r.read()
        if r.headers.get("Content-Encoding") == "gzip" or raw[:2] == b"\x1f\x8b":
            import gzip
            raw = gzip.decompress(raw)
        return json.loads(raw)


def _is_cs(ev):
    es = ev.get("esports") or {}
    slug = ((es.get("game") or {}).get("slug") or "") + " " + ((ev.get("league") or {}).get("slug") or "")
    return any(k in slug.lower() for k in ("counter", "cs2", "csgo", "cs-"))


def slate(now, hours):
    if not enabled():
        return []
    book = os.environ.get("ODDS_API_IO_BOOKMAKER", "Bet365")
    try:
        evs = _get("/events", sport="esports", status="pending",
                   **{"from": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                      "to": (now + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")})
    except Exception as e:
        print(f"  ! CS2 events: {e}")
        return []
    evs = [e for e in evs if _is_cs(e)][:40]
    games = []
    for i in range(0, len(evs), 10):
        ids = ",".join(str(e["id"]) for e in evs[i:i + 10])
        try:
            odds = _get("/odds/multi", eventIds=ids, bookmakers=book, markets="ML")
        except Exception as e:
            print(f"  ! CS2 odds: {e}")
            continue
        for o in odds if isinstance(odds, list) else [odds]:
            markets = {}
            for mk in (o.get("bookmakers") or {}).get(book, []):
                if str(mk.get("name", "")).upper() != "ML" or not mk.get("odds"):
                    continue
                row = mk["odds"][0]
                for side in ("home", "away"):
                    a = american_from_decimal(row.get(side) or 0)
                    if a is not None:
                        markets[("ML", side)] = {"price": a, "open_price": None, "line": None, "open_line": None}
            if len(markets) == 2:
                lg = (o.get("league") or {}).get("name", "CS2")
                games.append({
                    "source": "oddsapiio", "league": "CS2", "league_name": f"CS2 - {lg}", "family": "esports",
                    "event_id": str(o["id"]), "start": o["date"], "name": f"{o['away']} vs {o['home']}",
                    "state": "pre", "status": o.get("status"), "completed": False,
                    "home": {"name": o["home"], "abbr": "", "record": None, "home_record": None, "road_record": None},
                    "away": {"name": o["away"], "abbr": "", "record": None, "home_record": None, "road_record": None},
                    "markets": markets, "book": book,
                    "source_url": f"{BASE}/odds?eventId={o['id']}&bookmakers={book}",
                    "read_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                })
    return games


def result(event_id):
    ev = _get(f"/events/{event_id}")
    st = ev.get("status")
    if st == "cancelled":
        return {"status": "void", "detail": "cancelled"}
    if st != "settled":
        return {"status": "pending", "detail": st}
    sc = ev.get("scores") or {}
    if sc.get("home") is None:
        return {"status": "void", "detail": "settled without result"}
    return {"status": "final", "home": int(sc["home"]), "away": int(sc["away"]), "detail": "Final (maps)"}
