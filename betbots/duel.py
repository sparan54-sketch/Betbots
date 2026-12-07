"""Counter-Strike 2 lines from Duel (duel.com), the same book the CS2 page at sparan54-sketch.github.io/cs2 uses.

Duel's sportsbook is run by Betby and its prematch board is a public JSON feed on s2.cprx.online:
  1. api/v4/prematch/brand/<brand>/en/0         -> the list of version chunks currently live
  2. api/v4/prematch/brand/<brand>/en/<version> -> each chunk: sports, categories, tournaments, events
  3. api/v3/descriptions/brand/<brand>/markets/en -> market and outcome names
Counter-Strike is sport "109". Prices are decimal and are converted to American here.

Each verified CS2 candidate records book "Duel", the Duel match page a person can open (source_url), the feed
chunk the bot actually read (fetched_from) and the UTC read time (read_at). Suspended events, missing or zero
prices and anything outside -175..+1000 are dropped. Only markets bo3.gg data can grade are offered.
"""
import json
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from .odds import american_from_decimal, implied, in_range, no_vig, odds_bucket

BRAND = "2482975601191952386"
FEED = f"https://s2.cprx.online/api/v4/prematch/brand/{BRAND}/en"
DESCRIPTIONS = f"https://s2.cprx.online/api/v3/descriptions/brand/{BRAND}/markets/en"
SPORT_CS = "109"
SITE = "https://duel.com/sports"

# Betby market id -> (our market code, label). Outcome ids: 4/5 = competitor 1/2 to win, 1714/1715 = competitor
# 1 (+hcp) / competitor 2 (-hcp), 12/13 = over/under. Player props, outrights and futures are not offered: bo3.gg
# has no per-player stats to grade props with, and futures don't settle inside a daily card.
MARKETS = {
    "186": ("ML", "Match winner"),
    "327": ("MAPS", "Map handicap"),
    "330": ("MAP_ML", "Map winner"),
    "331": ("MAP_RHCP", "Map round handicap"),
    "332": ("MAP_TOTAL", "Map total rounds"),
    "1000317": ("RHCP", "Rounds handicap"),
}
OUTCOME_SIDE = {"4": "home", "5": "away", "1714": "home", "1715": "away", "12": "over", "13": "under"}
ORDINAL = {1: "Map 1", 2: "Map 2", 3: "Map 3", 4: "Map 4", 5: "Map 5"}


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "betbots/1.0", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def read_feed():
    """Every chunk of Duel's prematch board, merged. Returns (board, list of chunk URLs read, read time)."""
    root = _get(f"{FEED}/0")
    board = {"sports": {}, "categories": {}, "tournaments": {}, "events": {}}
    urls = []
    for v in (root.get("top_events_versions") or []) + (root.get("rest_events_versions") or []):
        url = f"{FEED}/{v}"
        chunk = _get(url)
        urls.append(url)
        for k in board:
            board[k].update(chunk.get(k) or {})
    return board, urls, datetime.now(timezone.utc).isoformat(timespec="seconds")


def match_url(board, eid):
    """The Duel page for one match (the same path Duel's own site redirects to)."""
    d = board["events"][eid]["desc"]
    cat = (board["categories"].get(d["category"]) or {}).get("slug", "counter-strike-2")
    tour = (board["tournaments"].get(d["tournament"]) or {}).get("slug", "")
    path = f"/counter-strike/{cat}/{tour}/{d['slug']}-{eid}"
    return f"{SITE}?bt-path={urllib.parse.quote(path, safe='')}"


def _spec(s):
    out = {}
    for part in filter(None, s.split("|")):
        k, _, v = part.partition("=")
        out[k] = v
    return out


def slate(now, hours, board=None, urls=None, read_at=None):
    """CS2 matches starting in the window, each with every gradeable Duel market. Returns (games, problem)."""
    if board is None:
        try:
            board, urls, read_at = read_feed()
        except Exception as e:
            return [], f"Duel feed unreachable ({e})"
    lo, hi = now + timedelta(minutes=10), now + timedelta(hours=hours)
    fetched_from = ", ".join(urls or []) or f"{FEED}/0"
    games = []
    for eid, ev in board["events"].items():
        d = ev.get("desc") or {}
        if d.get("sport") != SPORT_CS or d.get("type") != "match" or len(d.get("competitors") or []) != 2:
            continue
        start = datetime.fromtimestamp(d["scheduled"], timezone.utc)
        if not lo <= start <= hi:
            continue
        state = ev.get("state") or {}
        if state.get("status", 0) != 0 or state.get("match_status", 0) != 0:
            continue  # suspended, or already live
        c1, c2 = d["competitors"]
        tour = (board["tournaments"].get(d["tournament"]) or {}).get("name", "Counter-Strike 2")
        games.append({
            "source": "duel", "league": "CS2", "league_name": f"CS2 - {tour}", "family": "esports",
            "event_id": f"duel-{eid}", "duel_id": eid, "start": start.isoformat().replace("+00:00", "Z"),
            "state": "pre", "home": {"name": c1["name"]}, "away": {"name": c2["name"]},
            "tournament": tour, "raw_markets": ev.get("markets") or {},
            "source_url": match_url(board, eid), "fetched_from": fetched_from, "read_at": read_at,
        })
    return games, None


def _price(o):
    try:
        k = float((o or {}).get("k") or 0)
    except (TypeError, ValueError):
        return None
    return american_from_decimal(k) if k > 1 else None


def candidates(game):
    """Every verified side on a Duel match, priced from the feed. Returns (candidates, drop reasons)."""
    out, drops = [], {}

    def drop(why):
        drops[why] = drops.get(why, 0) + 1

    c1, c2 = game["home"]["name"], game["away"]["name"]
    for mid, specs in game["raw_markets"].items():
        if mid not in MARKETS:
            continue
        market, label = MARKETS[mid]
        for spec, outcomes in specs.items():
            sp = _spec(spec)
            sides = {}
            for oid, o in outcomes.items():
                side = OUTCOME_SIDE.get(oid)
                if side is None:
                    continue
                sides[side] = _price(o)
            if len(sides) != 2:
                drop("Duel market missing a side")
                continue
            if any(v is None for v in sides.values()):
                drop("Duel price missing, suspended or zero")
                continue
            fair = dict(zip(sides, no_vig(list(sides.values()))))
            mapnr = int(sp["mapnr"]) if "mapnr" in sp else None
            hcp = float(sp["hcp"]) if "hcp" in sp else None
            total = float(sp["total"]) if "total" in sp else None
            where = f"{ORDINAL.get(mapnr, f'Map {mapnr}')} " if mapnr else ""
            for side, price in sides.items():
                if not in_range(price):
                    drop("recorded price outside -175..+1000")
                    continue
                team = c1 if side == "home" else c2 if side == "away" else None
                if market in ("ML", "MAP_ML"):
                    line = None
                    pick = f"{team} ML" if market == "ML" else f"{team} to win {where.strip()}"
                elif market in ("MAPS", "MAP_RHCP", "RHCP"):
                    line = hcp if side == "home" else -hcp
                    unit = "maps" if market == "MAPS" else "rounds"
                    pick = f"{team} {line:+g} {unit}" + (f" ({where.strip()})" if where else "")
                else:  # MAP_TOTAL
                    line = total
                    pick = f"{where.strip()} {'Over' if side == 'over' else 'Under'} {total:g} rounds"
                out.append({
                    "event_id": game["event_id"], "source": "duel", "league": "CS2",
                    "league_name": game["league_name"], "start": game["start"],
                    "matchup": f"{c1} vs {c2}", "market": market, "market_label": label, "market_id": mid,
                    "spec": spec, "mapnr": mapnr, "side": side, "team": team, "pick": pick,
                    "line": line, "open_line": None, "price": price, "open_price": None,
                    "implied": round(implied(price), 4), "fair": round(fair[side], 4),
                    "raw_move": 0.0, "raw_rec": 0.0, "bucket": odds_bucket(price),
                    "book": "Duel", "source_name": "Duel", "source_url": game["source_url"],
                    "fetched_from": game["fetched_from"], "read_at": game["read_at"],
                    "books_checked": ["Duel (Duel feed)"], "duel_id": game["duel_id"],
                    "competitors": [c1, c2],
                })
    return out, drops
