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
    "LIGUE1": "soccer", "UCL": "soccer", "MLS": "soccer", "LIGAMX": "soccer",
}
# Skipped here: consensus/opening lines (not a book), and exchange prices shown without their fee or size.
# Kalshi is read directly from Kalshi instead (fee included, size checked; see kalshi.py).
NOT_BOOKS = ("consensus", "open", "polymarket", "kalshi", "novig", "prophetx", "sporttrade")
_cache = {}
# For a future date the odds page can't be asked for that day, so we read the same scoreboard data the page is
# built from (Action Network's v2 scoreboard, by ET date) for these books. Names are Action Network's own.
API = "https://api.actionnetwork.com/web/v2/scoreboard"
BOOKS = {"15": "Consensus", "30": "Open", "68": "DK NJ", "69": "FanDuel NJ", "71": "BetRivers NJ",
         "75": "BetMGM NJ", "79": "bet365 NJ", "2988": "Fanatics NJ", "4455": "Stake"}


def page_url(league):
    slug = PAGES.get(league)
    return f"https://www.actionnetwork.com/{slug}/odds" if slug else None


def read_date(league, day):
    """Odds for one ET date (YYYYMMDD) from the scoreboard data behind the odds page. Same shape as read_page;
    'url' is the odds page a person opens (pick the date there), 'fetched_from' is what the bot read."""
    page = page_url(league)
    if not page:
        return None
    api = f"{API}/{PAGES[league]}?period=game&bookIds={','.join(BOOKS)}&date={day}"
    if api in _cache:
        return _cache[api]
    try:
        req = urllib.request.Request(api, headers={"User-Agent": UA, "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.load(r)
        read_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    except Exception as e:
        print(f"  ! Action Network {api}: {e}")
        _cache[api] = None
        return None
    out = {"url": page, "fetched_from": api, "read_at": read_at, "games": _games(data, BOOKS)}
    _cache[api] = out
    return out


def _games(scoreboard, books):
    games = []
    for g in (scoreboard or {}).get("games", []):
        teams = {t["id"]: t for t in g.get("teams", [])}
        home, away = teams.get(g.get("home_team_id")), teams.get(g.get("away_team_id"))
        if not home or not away:
            continue
        quotes, opens, public = [], [], {}
        for book_id, mk in (g.get("markets") or {}).items():
            for mtype, market in (("moneyline", "ML"), ("spread", "SPREAD"), ("total", "TOTAL")):
                for o in (mk.get("event") or {}).get(mtype) or []:  # public betting: % of tickets and of money
                    bi = o.get("bet_info") or {}
                    t, m = (bi.get("tickets") or {}).get("percent"), (bi.get("money") or {}).get("percent")
                    if t is not None and m is not None and (t or m) and f"{market}|{o.get('side')}" not in public:
                        public[f"{market}|{o.get('side')}"] = {"tickets": t, "money": m}
            book = books.get(str(book_id), str(book_id))
            is_open = book.lower().startswith("open")
            if any(book.lower().startswith(x) for x in NOT_BOOKS) and not is_open:
                continue
            for mtype, market in (("moneyline", "ML"), ("spread", "SPREAD"), ("total", "TOTAL")):
                for o in (mk.get("event") or {}).get(mtype) or []:
                    if o.get("is_live") or o.get("odds") is None:
                        continue
                    (opens if is_open else quotes).append({"book": book, "market": market, "side": o.get("side"),
                                                           "price": int(o["odds"]), "line": o.get("value")})
        games.append({"status": g.get("status"), "start": g.get("start_time"),
                      "home": home.get("full_name"), "away": away.get("full_name"), "quotes": quotes,
                      "opens": opens, "public": public})
    return games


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
    games = _games(pp.get("scoreboardResponse"), books)
    out = {"url": url, "fetched_from": url, "read_at": read_at, "games": games}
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
