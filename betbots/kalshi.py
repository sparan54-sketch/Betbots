"""Kalshi prices for game lines: women's college basketball, the WNBA and the European soccer leagues.

Kalshi (a CFTC-regulated exchange) lists winner, spread and total contracts on most games, days ahead. The bots treat
it as one more book (see ODDS_POLICY.md): its quotes go into the same comparison as the sportsbooks' (bet365/Stake
first, otherwise the best price at the board line), and for a game no sportsbook has priced yet (common in women's
college basketball) its main lines can be the whole board. Game lines only: no futures. Prices are read from
Kalshi's public market data (no account or key):

  - the price is what you'd actually pay: the YES (or NO) ask, plus Kalshi's taker fee (0.07 x P x (1 - P) per
    contract), converted to American odds
  - a side only counts if it's really tradable: at least MIN_SIZE contracts offered at that ask and a bid/ask gap
    of at most MAX_GAP; otherwise it's skipped, never estimated
  - every tradable strike is quoted, so a Kalshi price can be matched at the board's line; as the board itself, the
    main line is the strike closest to a coin flip
Games are matched to ESPN's by date and both team names; anything that doesn't match cleanly is left out.
Grading is unchanged: ESPN's final score settles the pick like any other.
"""
import json
import re
import unicodedata
import urllib.request
from datetime import datetime, timezone, date

API = "https://api.elections.kalshi.com/trade-api/v2/markets"
# league -> Kalshi series prefix; each has KX<prefix>GAME (winner), KX<prefix>SPREAD and KX<prefix>TOTAL.
# Not used for men's American sports (NFL, college football, NBA, men's college basketball, NHL, MLB, MLS):
# the sportsbooks cover those well.
LEAGUES = {"NCAAW": "NCAAWB", "WNBA": "WNBA", "EPL": "EPL", "LALIGA": "LALIGA", "SERIEA": "SERIEA",
           "BUNDESLIGA": "BUNDESLIGA", "LIGUE1": "LIGUE1", "UCL": "UCL"}
KINDS = {"ML": "GAME", "SPREAD": "SPREAD", "TOTAL": "TOTAL"}
FEE = 0.07
MIN_SIZE = 10
MAX_GAP = 0.08
BOOK = "Kalshi"
_cache = {}
MONTHS = {m: i for i, m in enumerate(("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"), 1)}


def series(league, market):
    p = LEAGUES.get(league)
    return f"KX{p}{KINDS[market]}" if p else None


def page_url(ticker):
    """The Kalshi page a person opens for this series."""
    return f"https://kalshi.com/markets/{ticker.lower()}"


def read(ticker):
    """All open markets of one series: {'url', 'fetched_from', 'read_at', 'markets': [...]}, or None."""
    if ticker in _cache:
        return _cache[ticker]
    url, out, cursor = f"{API}?series_ticker={ticker}&status=open&limit=1000", [], ""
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
        _cache[ticker] = None
        return None
    _cache[ticker] = {"url": page_url(ticker), "fetched_from": url, "read_at": read_at, "markets": out}
    return _cache[ticker]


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
    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    s = s.replace("&", " and ")
    s = re.sub(r"^la(?=\s|$)", "los angeles", s)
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
    t = re.match(r"(.+?) wins by (?:over|more than) ", m.get("yes_sub_title") or m.get("title") or "")
    return t.group(1) if t else ""


def is_draw(name):
    return norm(name) in ("tie", "draw")


ALIASES = {"ualbany": "albany"}
FILLER = {"university", "at", "of", "the"}


# ESPN's name -> Kalshi's, where they write a school differently (normalized)
SCHOOLS = {"se louisiana": "southeastern louisiana", "long island university": "liu",
           "se missouri state": "southeast missouri state"}


def _names(espn_team):
    names = {norm(espn_team.get(f)) for f in ("location", "short", "name") if espn_team.get(f)}
    return names | {SCHOOLS[n] for n in names if n in SCHOOLS}


def _same(kalshi_name, espn_team):
    """Exact, or a shared city told apart by the nickname's first letter: 'Los Angeles C' == the LA Clippers,
    'New York G' == the New York Giants."""
    k = norm(kalshi_name)
    if not k:
        return False
    if k in _names(espn_team):
        return True
    city, _, letter = k.rpartition(" ")
    loc, full = norm(espn_team.get("location")), norm(espn_team.get("name"))
    if len(letter) == 1 and city and city == loc and full.startswith(loc + " "):
        return full[len(loc) + 1:].startswith(letter)
    return False


def _close(kalshi_name, espn_team):
    """Looser: one name's words contain the other's ('Grambling St.' ~ 'Grambling', 'University at Albany' ~
    'UAlbany'). Only used when the other school in the game is an exact match."""
    def words(s):
        return {ALIASES.get(w, w) for w in s.split()} - FILLER
    if len(norm(kalshi_name).rpartition(" ")[2]) == 1:     # 'Los Angeles C': only the exact rule may match it
        return False
    k = words(norm(kalshi_name))
    return bool(k) and any(e and (k <= e or e <= k) for e in (words(n) for n in _names(espn_team)))


def find(game, et_day):
    """This game's Kalshi markets, by market: {'ML': [...], 'SPREAD': [...], 'TOTAL': [...]}, plus each team's
    Kalshi name. Matched on date (within a day, nearest first) and both team names."""
    if game.get("league") not in LEAGUES:
        return None
    books = {k: read(series(game["league"], k)) for k in KINDS}
    if not books["ML"]:
        return None
    by_key = {}
    for k, b in books.items():
        for m in (b or {}).get("markets", []):
            by_key.setdefault(event_key(m), {}).setdefault(k, []).append(m)
    found = []
    for key, mk in by_key.items():
        d = event_date(key)
        teams = [n for n in (_team_of(m, "ML") for m in mk.get("ML", [])) if not is_draw(n)]
        if not d or abs((d - et_day).days) > 1 or len(teams) != 2:
            continue
        home = [n for n in teams if _same(n, game["home"])]
        away = [n for n in teams if _same(n, game["away"])]
        if len(home) == 1 and not away:            # the other team only by the looser rule
            away = [n for n in teams if n != home[0] and _close(n, game["away"])]
        elif len(away) == 1 and not home:
            home = [n for n in teams if n != away[0] and _close(n, game["home"])]
        if len(home) == 1 and len(away) == 1 and home != away:
            found.append((abs((d - et_day).days), {"key": key, "markets": mk, "home": home[0], "away": away[0],
                                                    "books": books}))
    return min(found, key=lambda x: x[0])[1] if found else None


def quotes(game, et_day):
    """Every tradable Kalshi price for one game, as quotes like any book's (all strikes; each quote also carries
    'kalshi_p', the YES price before the fee, used to pick the main line). [] if Kalshi doesn't have the game."""
    f = find(game, et_day)
    if not f:
        return []
    mk, out = f["markets"], []

    def side_of(name):
        return "home" if norm(name) == norm(f["home"]) else "away" if norm(name) == norm(f["away"]) else None

    def add(market, side, ask, line, m, p_yes):
        price = american(ask)
        if price is None:
            return
        b = f["books"][market]
        out.append({"book": BOOK, "market": market, "side": side, "price": price, "line": line,
                    "source_url": b["url"], "source_name": "Kalshi", "fetched_from": b["fetched_from"],
                    "read_at": b["read_at"], "kalshi_ticker": m["ticker"], "kalshi_p": p_yes})

    # winner: each team's own "X wins" contract (and "Tie" for soccer), bought YES
    for m in mk.get("ML", []):
        name = _team_of(m, "ML")
        side = "draw" if is_draw(name) else side_of(name)
        y = buy(m, "yes")
        if side and y:
            add("ML", side, y[0], None, m, y[0])
    # spread: "X wins by over N" -> YES is X -N, NO is the other team +N; both sides must be tradable
    for m in mk.get("SPREAD", []):
        fav, n = side_of(_team_of(m, "SPREAD")), m.get("floor_strike")
        y, no = buy(m, "yes"), buy(m, "no")
        if fav and n is not None and y and no:
            add("SPREAD", fav, y[0], -float(n), m, y[0])
            add("SPREAD", "away" if fav == "home" else "home", no[0], float(n), m, y[0])
    # total: "Over N" -> YES over, NO under
    for m in mk.get("TOTAL", []):
        n, y, no = m.get("floor_strike"), buy(m, "yes"), buy(m, "no")
        if n is not None and y and no:
            add("TOTAL", "over", y[0], float(n), m, y[0])
            add("TOTAL", "under", no[0], float(n), m, y[0])
    return out


def board(game, et_day):
    """For a game no sportsbook has priced: Kalshi's main lines as ESPN-style markets, plus every Kalshi quote for
    the game (verify() picks the one at the board line), or None."""
    qs = quotes(game, et_day)
    markets = {}
    ml = [q for q in qs if q["market"] == "ML"]
    if {q["side"] for q in ml} >= {"home", "away"}:
        for q in ml:
            markets[("ML", q["side"])] = q
    for market, sides in (("SPREAD", ("home", "away")), ("TOTAL", ("over", "under"))):
        by_ticker = {}
        for q in qs:
            if q["market"] == market:
                by_ticker.setdefault(q["kalshi_ticker"], {})[q["side"]] = q
        pairs = [p for p in by_ticker.values() if set(p) == set(sides)]
        if pairs:
            main = min(pairs, key=lambda p: abs(next(iter(p.values()))["kalshi_p"] - 0.5))
            markets.update({(market, s): q for s, q in main.items()})
    if not markets:
        return None
    first = qs[0]
    return {"markets": {k: {"price": q["price"], "line": q["line"], "open_price": None, "open_line": None}
                        for k, q in markets.items()},
            "quotes": qs, "fetched_from": first["fetched_from"], "read_at": first["read_at"]}
