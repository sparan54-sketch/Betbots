"""Action Network public odds pages (e.g. https://www.actionnetwork.com/nba/odds).

Each page embeds the odds it displays (one block per sportsbook: bet365, Stake, DraftKings,
FanDuel, BetMGM, ...). We read that page directly, never a search snippet, and stamp every
quote with the page URL and the time we read it.
"""
import json
import re
import urllib.request
from datetime import datetime, timezone

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131 Safari/537.36")
PAGES = {
    "NFL": "nfl", "NCAAF": "ncaaf", "NBA": "nba", "WNBA": "wnba", "NCAAB": "ncaab", "NCAAW": "ncaaw",
    "NHL": "nhl", "MLB": "mlb",
    "EPL": "soccer", "LALIGA": "soccer", "SERIEA": "soccer", "BUNDESLIGA": "soccer",
    "LIGUE1": "soccer", "UCL": "soccer", "MLS": "soccer",
}
# Not sportsbooks you can bet at a posted price: consensus/opening lines, prediction markets.
NOT_BOOKS = ("consensus", "open", "polymarket", "kalshi", "novig", "prophetx", "sporttrade")
_cache = {}


def page_url(league):
    slug = PAGES.get(league)
    return f"https://www.actionnetwork.com/{slug}/odds" if slug else None


def read_page(league):
    """Fetch + parse one odds page. Returns {'url', 'read_at', 'games': [...]} or None."""
    url = page_url(league)
    if not url:
        return None
    if url in _cache:
        return _cache[url]
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html"})
        with urllib.request.urlopen(req, timeout=30) as r:
            html = r.read().decode("utf-8", "replace")
        read_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
        pp = json.loads(m.group(1))["props"]["pageProps"]
    except Exception as e:
        print(f"  ! Action Network {url}: {e}")
        _cache[url] = None
        return None
    books = {str(k): (v.get("display_name") or str(k)) for k, v in (pp.get("allBooks") or {}).items()}
    games = []
    for g in (pp.get("scoreboardResponse") or {}).get("games", []):
        teams = {t["id"]: t for t in g.get("teams", [])}
        home, away = teams.get(g.get("home_team_id")), teams.get(g.get("away_team_id"))
        if not home or not away:
            continue
        quotes = []
        for book_id, mk in (g.get("markets") or {}).items():
            book = books.get(str(book_id), str(book_id))
            if any(book.lower().startswith(x) for x in NOT_BOOKS):
                continue
            for mtype, market in (("moneyline", "ML"), ("spread", "SPREAD"), ("total", "TOTAL")):
                for o in (mk.get("event") or {}).get(mtype) or []:
                    if o.get("is_live") or o.get("odds") is None:
                        continue
                    quotes.append({"book": book, "market": market, "side": o.get("side"),
                                   "price": int(o["odds"]), "line": o.get("value")})
        games.append({"status": g.get("status"), "start": g.get("start_time"),
                      "home": home.get("full_name"), "away": away.get("full_name"), "quotes": quotes})
    out = {"url": url, "read_at": read_at, "games": games}
    _cache[url] = out
    return out


def _tokens(name):
    return {w for w in re.sub(r"[^a-z0-9 ]", " ", (name or "").lower()).split() if len(w) > 2}


def _same_team(a, b):
    ta, tb = _tokens(a), _tokens(b)
    return bool(ta and tb) and (ta <= tb or tb <= ta or len(ta & tb) >= 2 or
                                (a or "").split()[-1:] == (b or "").split()[-1:])


def match(page, game, parse_time):
    """Find the page's game for an ESPN game (same teams, kickoff within 20 minutes)."""
    if not page:
        return None
    t = parse_time(game["start"])
    for g in page["games"]:
        if g["status"] not in ("scheduled", None):
            continue
        try:
            if abs((parse_time(g["start"].replace(".000Z", "Z")) - t).total_seconds()) > 1200:
                continue
        except Exception:
            continue
        if _same_team(g["home"], game["home"]["name"]) and _same_team(g["away"], game["away"]["name"]):
            return g
    return None
