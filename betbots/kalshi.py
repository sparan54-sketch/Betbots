"""Kalshi prices for women's college basketball (NCAAW).

Most women's college games never get a sportsbook line, but Kalshi (a CFTC-regulated exchange) lists winner,
spread and total markets on nearly all of them, days ahead. The bots use Kalshi ONLY for an NCAAW game that no
sportsbook has priced (see ODDS_POLICY.md). Prices are read from Kalshi's public market data (no account or key):

  - the price is what you'd actually pay: the YES (or NO) ask, plus Kalshi's taker fee (0.07 x P x (1 - P) per
    contract), converted to American odds
  - a side only counts if it's really tradable: at least MIN_SIZE contracts offered at that ask and a bid/ask gap
    of at most MAX_GAP; otherwise it's skipped, never estimated
  - spread and total: the strike closest to a coin flip (the main line), both sides tradable
Games are matched to ESPN's by date and both school names; anything that doesn't match cleanly is left out.
Grading is unchanged: ESPN's final score settles the pick like any other.
"""
import json
import re
import urllib.request
from datetime import datetime, timezone, date

API = "https://api.elections.kalshi.com/trade-api/v2/markets"
SERIES = {"ML": "KXNCAAWBGAME", "SPREAD": "KXNCAAWBSPREAD", "TOTAL": "KXNCAAWBTOTAL"}
FEE = 0.07
MIN_SIZE = 10
MAX_GAP = 0.08
BOOK = "Kalshi"
_cache = {}
MONTHS = {m: i for i, m in enumerate(("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"), 1)}


def page_url(market):
    """The Kalshi page a person opens for this market's series."""
    return f"https://kalshi.com/markets/{SERIES[market].lower()}"


def read(market):
    """All open markets of one series: {'url', 'fetched_from', 'read_at', 'markets': [...]}, or None."""
    if market in _cache:
        return _cache[market]
    url, out, cursor = f"{API}?series_ticker={SERIES[market]}&status=open&limit=1000", [], ""
    try:
        for _ in range(10):
            req = urllib.request.Request(url + (f"&cursor={cursor}" if cursor else ""), headers={"Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                d = json.load(r)
            out += d.get("markets") or []
            cursor = d.get("cursor")
            if not cursor:
                break
        read_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    except Exception as e:
        print(f"  ! Kalshi {url}: {e}")
        _cache[market] = None
        return None
    _cache[market] = {"url": page_url(market), "fetched_from": url, "read_at": read_at, "markets": out}
    return _cache[market]


def cost(p):
    """What one contract really costs at ask p, fee included."""
    return p + FEE * p * (1 - p)


def american(p):
    c = cost(p)
    if c <= 0 or c >= 1:
        return None
    return round(100 * (1 - c) / c) if c < 0.5 else -round(100 * c / (1 - c))


def _f(m, k):
    try:
        return float(m.get(k) or 0)
    except (TypeError, ValueError):
        return 0.0


def buy(m, side):
    """(ask, size) to buy YES or NO on a market, or None if it isn't really tradable."""
    ya, yb = _f(m, "yes_ask_dollars"), _f(m, "yes_bid_dollars")
    if not (0 < yb <= ya < 1) or ya - yb > MAX_GAP:
        return None
    ask, size = (ya, _f(m, "yes_ask_size_fp")) if side == "yes" else (round(1 - yb, 4), _f(m, "yes_bid_size_fp"))
    if size < MIN_SIZE or not 0.02 <= ask <= 0.98:
        return None
    return ask, size


def norm(name):
    """School names as both sides write them: 'Kent St.' == 'Kent State', 'St. Mary's' == 'Saint Mary's'."""
    s = (name or "").lower().replace("&", " and ").replace("’", "'")
    s = re.sub(r"^st\.?\s", "saint ", s)
    s = re.sub(r"\bst\.?(?=\s|$)", "state", s)
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    return " ".join(s.split())


def event_key(m):
    """'KXNCAAWBSPREAD-26DEC07KENTMICH' -> '26DEC07KENTMICH' (shared by a game's winner/spread/total events)."""
    return m["event_ticker"].split("-", 1)[1]


def event_date(key):
    m = re.match(r"(\d\d)([A-Z]{3})(\d\d)", key)
    return date(2000 + int(m.group(1)), MONTHS[m.group(2)], int(m.group(3))) if m and m.group(2) in MONTHS else None


def _team_of(m, market):
    if market == "ML":
        return m.get("yes_sub_title") or ""
    t = m.get("title") or ""
    return t.split(" wins by over ")[0] if " wins by over " in t else ""


ALIASES = {"ualbany": "albany"}
FILLER = {"university", "at", "of", "the"}


def _names(espn_team):
    return {norm(espn_team.get(f)) for f in ("location", "short", "name") if espn_team.get(f)}


def _same(kalshi_name, espn_team):
    k = norm(kalshi_name)
    return bool(k) and k in _names(espn_team)


def _close(kalshi_name, espn_team):
    """Looser: one name's words contain the other's ('Grambling St.' ~ 'Grambling', 'University at Albany' ~
    'UAlbany'). Only used when the other school in the game is an exact match."""
    def words(s):
        return {ALIASES.get(w, w) for w in s.split()} - FILLER
    k = words(norm(kalshi_name))
    return bool(k) and any(e and (k <= e or e <= k) for e in (words(n) for n in _names(espn_team)))


def find(game, et_day):
    """This game's Kalshi markets, by market: {'ML': [...], 'SPREAD': [...], 'TOTAL': [...]}, plus which team is
    home. Matched on date (within a day) and both school names."""
    books = {k: read(k) for k in SERIES}
    if not books["ML"]:
        return None
    by_key = {}
    for k, b in books.items():
        for m in (b or {}).get("markets", []):
            by_key.setdefault(event_key(m), {}).setdefault(k, []).append(m)
    for key, mk in by_key.items():
        d = event_date(key)
        if not d or abs((d - et_day).days) > 1 or len(mk.get("ML", [])) != 2:
            continue
        names = [_team_of(m, "ML") for m in mk["ML"]]
        home = [n for n in names if _same(n, game["home"])]
        away = [n for n in names if _same(n, game["away"])]
        if len(home) == 1 and not away:            # the other school only by the looser rule
            away = [n for n in names if n != home[0] and _close(n, game["away"])]
        elif len(away) == 1 and not home:
            home = [n for n in names if n != away[0] and _close(n, game["home"])]
        if len(home) == 1 and len(away) == 1 and home != away:
            return {"key": key, "markets": mk, "home": home[0], "away": away[0], "books": books}
    return None


def board(game, et_day):
    """Kalshi's tradable prices for one game as ESPN-style markets plus the quotes behind them, or None."""
    f = find(game, et_day)
    if not f:
        return None
    mk, quotes, markets = f["markets"], [], {}

    def add(market, side, price, line, m, book):
        q = {"book": BOOK, "market": market, "side": side, "price": price, "line": line,
             "source_url": book["url"], "source_name": "Kalshi", "fetched_from": book["fetched_from"],
             "read_at": book["read_at"], "kalshi_ticker": m["ticker"]}
        quotes.append(q)
        markets[(market, side)] = {"price": price, "line": line, "open_price": None, "open_line": None}

    # winner: each school's own "X wins" contract, bought YES
    ml = {}
    for m in mk["ML"]:
        side = "home" if norm(_team_of(m, "ML")) == norm(f["home"]) else "away"
        b = buy(m, "yes")
        if b and american(b[0]) is not None:
            ml[side] = (american(b[0]), m)
    if len(ml) == 2:
        for side, (price, m) in ml.items():
            add("ML", side, price, None, m, f["books"]["ML"])
    # spread: "X wins by over N" -> YES is X -N, NO is the other school +N; main line = closest to a coin flip
    best = None
    for m in mk.get("SPREAD", []):
        fav, n = _team_of(m, "SPREAD"), m.get("floor_strike")
        y, no = buy(m, "yes"), buy(m, "no")
        if n is None or not y or not no or norm(fav) not in (norm(f["home"]), norm(f["away"])):
            continue
        if best is None or abs(y[0] - 0.5) < abs(best[1][0] - 0.5):
            best = (m, y, no, fav, float(n))
    if best:
        m, y, no, fav, n = best
        fav_side = "home" if norm(fav) == norm(f["home"]) else "away"
        dog_side = "away" if fav_side == "home" else "home"
        if american(y[0]) is not None and american(no[0]) is not None:
            add("SPREAD", fav_side, american(y[0]), -n, m, f["books"]["SPREAD"])
            add("SPREAD", dog_side, american(no[0]), n, m, f["books"]["SPREAD"])
    # total: "Over N" -> YES over, NO under; main line = closest to a coin flip
    best = None
    for m in mk.get("TOTAL", []):
        n, y, no = m.get("floor_strike"), buy(m, "yes"), buy(m, "no")
        if n is None or not y or not no:
            continue
        if best is None or abs(y[0] - 0.5) < abs(best[1][0] - 0.5):
            best = (m, y, no, float(n))
    if best:
        m, y, no, n = best
        if american(y[0]) is not None and american(no[0]) is not None:
            add("TOTAL", "over", american(y[0]), n, m, f["books"]["TOTAL"])
            add("TOTAL", "under", american(no[0]), n, m, f["books"]["TOTAL"])
    return {"markets": markets, "quotes": quotes, "url": f["books"]["ML"]["url"],
            "fetched_from": f["books"]["ML"]["fetched_from"], "read_at": f["books"]["ML"]["read_at"]} if markets else None
