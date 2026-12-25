"""NBA player props and alt prop ladders from ESPN's public odds API (DraftKings' lines), free and keyless.

ESPN posts each game's DraftKings props at
  sports.core.api.espn.com/v2/sports/basketball/leagues/nba/events/{id}/competitions/{id}/odds/100/propBets
(provider 100 = DraftKings). Each main line ("Total Points" and so on) comes as two entries at the same line, the
over first and the under second (checked against the milestone ladder: "10+ points" is priced the same as Over 9.5).
The "Milestones" ladders (10+, 12+, 15+ points...) are the alt prop ladders: N+ is an Over at N - 0.5.

event_odds() returns The Odds API's shape (bookmakers > markets > outcomes with name Over/Under, description =
player, point, price), so props.quotes, price_player and altprops.find_rung read it unchanged. The ESPN event id is
the bots' own game id, so no event matching is needed and no Odds API credit is spent. Any failure returns None and
the bots fall back to The Odds API.
"""
import json
import urllib.request
from datetime import datetime, timezone

LEAGUES = {"NBA": ("basketball", "nba")}
PROVIDER = "100"
BOOK = "DraftKings"
SOURCE = "ESPN (DraftKings)"
CORE = "https://sports.core.api.espn.com/v2/sports"
# ESPN prop type -> Odds API market key; the ladder of each is the same key + "_alternate"
MAIN = {"Total Points": "player_points", "Total Rebounds": "player_rebounds", "Total Assists": "player_assists",
        "Total 3-Point Field Goals": "player_threes"}
LADDER = {"Points Milestones": "player_points", "Rebounds Milestones": "player_rebounds",
          "Assists Milestones": "player_assists", "3-Point Field Goals Milestones": "player_threes"}
_cache, _names = {}, {}
BIRTHS = {}     # player name -> "YYYY-MM-DD", read along with the name (The Little Angry Bot picks by birthdays)


def _get(url):
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "betbots/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def _ref(x, key):
    return ((x.get(key) or {}).get("$ref") or "").split("?")[0]


def _name(ref, get):
    if ref not in _names:
        try:
            j = get(ref)
            _names[ref] = j.get("displayName")
            if j.get("displayName") and j.get("dateOfBirth"):
                BIRTHS[j["displayName"]] = str(j["dateOfBirth"])[:10]
        except Exception:
            _names[ref] = None
    return _names[ref]


def _price(x):
    try:
        v = int(str(((x.get("odds") or {}).get("american") or {}).get("value")).replace("+", ""))
    except (TypeError, ValueError):
        return None
    return v if not -100 < v < 100 else None


def to_odds(items, url, get=_get):
    """ESPN propBets items -> {'url', 'read_at', 'source', 'bookmakers': [one DraftKings book]}."""
    mk = {}
    mains = {}
    for x in items:
        t = (x.get("type") or {}).get("name")
        ath = _ref(x, "athlete")
        if not ath or (t not in MAIN and t not in LADDER):
            continue
        price = _price(x)
        if price is None:
            continue
        if t in MAIN:
            try:
                line = float(((x.get("odds") or {}).get("total") or {}).get("value"))
            except (TypeError, ValueError):
                continue
            mains.setdefault((MAIN[t], ath, line), []).append(price)
        else:
            try:
                n = float(((x.get("current") or {}).get("target") or {}).get("value"))
            except (TypeError, ValueError):
                continue
            player = _name(ath, get)
            if player:
                mk.setdefault(LADDER[t] + "_alternate", []).append(
                    {"name": "Over", "description": player, "point": n - 0.5, "price": price})
    for (market, ath, line), prices in mains.items():
        player = _name(ath, get)
        if not player or len(prices) != 2:
            continue                       # a one-sided or doubled line can't be split into over and under
        mk.setdefault(market, []).extend([{"name": "Over", "description": player, "point": line, "price": prices[0]},
                                          {"name": "Under", "description": player, "point": line, "price": prices[1]}])
    books = [{"key": "draftkings", "title": BOOK, "markets": [{"key": k, "outcomes": v} for k, v in mk.items()]}] if mk else []
    return {"url": url, "read_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "source": SOURCE,
            "bookmakers": books}


def event_odds(league, event_id, get=_get):
    """One game's DraftKings props and ladders from ESPN, in The Odds API's shape. None when ESPN has none."""
    if league not in LEAGUES:
        return None
    sport, lg = LEAGUES[league]
    url = f"{CORE}/{sport}/leagues/{lg}/events/{event_id}/competitions/{event_id}/odds/{PROVIDER}/propBets"
    if url not in _cache:
        items, page, pages = [], 1, 1
        try:
            while page <= pages and page <= 5:
                d = get(f"{url}?limit=1000&page={page}")
                items += d.get("items") or []
                pages = d.get("pageCount") or 1
                page += 1
            _cache[url] = to_odds(items, url, get)
        except Exception as e:             # 404 = nothing posted yet
            print(f"  ESPN props: none for {league} game {event_id} ({type(e).__name__})")
            _cache[url] = None
    got = _cache[url]
    return got if got and got["bookmakers"] else None
