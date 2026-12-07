"""ODDS SOURCE policy (see ODDS_POLICY.md). Every candidate must carry a verified, read-from-page price.

For each candidate side we gather quotes from the pages we actually read:
  - Action Network odds page (many named books: bet365, Stake, DraftKings, FanDuel, BetMGM, ...); for a
    game on a later ET date, the scoreboard data behind that page, asked for that date
  - ESPN odds (DraftKings)
  - Kalshi, for every league it lists: game winner, spread and total contracts at their tradable ask plus
    Kalshi's fee (see kalshi.py). It competes like any other book, and can be the board when no sportsbook has the game
Then:
  1. Prefer bet365 or Stake. Otherwise take the best price shown, and record which book it was.
  2. Record the source URL and the time the line was read.
  3. If the two sources disagree on the same book's line or price, we can't tell which is current
     (neither page shows a per-line timestamp), so the play is dropped.
  4. No verified price -> drop. Odds are never estimated.
  5. The -175..+1000 range is checked against the price actually recorded.
"""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from . import actionnet, espn, kalshi

ET = ZoneInfo("America/New_York")
from .odds import MAX_ODDS, MIN_ODDS, fmt, implied, in_range, no_vig

PREFERRED = ("bet365", "stake")
ESPN_PAGES = {"NFL": "nfl", "NCAAF": "college-football", "NBA": "nba", "WNBA": "wnba",
              "NCAAB": "mens-college-basketball", "NCAAW": "womens-college-basketball", "NHL": "nhl", "MLB": "mlb"}
CONFLICT_PROB = 0.03  # same book, same line, >3 pts of implied probability apart = disagreement


def espn_page(game):
    if game["source"] != "espn":
        return None
    slug = ESPN_PAGES.get(game["league"])
    if slug:
        return f"https://www.espn.com/{slug}/game/_/gameId/{game['event_id']}"
    return f"https://www.espn.com/soccer/match/_/gameId/{game['event_id']}"


def _preferred(book):
    b = book.lower()
    return any(b.startswith(p) for p in PREFERRED)


def _opposite(market, side):
    return {"home": "away", "away": "home", "over": "under", "under": "over"}.get(side)


def an_page(game):
    """The Action Network odds for this game's ET date (the live page for today, the dated board otherwise)."""
    day = espn.parse_time(game["start"]).astimezone(ET).strftime("%Y%m%d")
    today = datetime.now(timezone.utc).astimezone(ET).strftime("%Y%m%d")
    return actionnet.read_page(game["league"]) if day == today else actionnet.read_date(game["league"], day)


def public(game):
    """Action Network's public betting split for this game: {"ML|home": {"tickets": 71, "money": 72}, ...}."""
    if game.get("source") != "espn" or game.get("historical"):
        return {}, None
    page = an_page(game)
    g = actionnet.match(page, game, espn.parse_time) if page else None
    return (g.get("public") or {}) if g else {}, page


def sharp_score(pub, raw_move):
    """Sharp-money read for one side, -2..2: money % running ahead of ticket % (bigger bettors on it), plus
    reverse line movement (the line moved toward this side while most tickets were on the other)."""
    if not pub:
        return 0.0
    div = (pub["money"] - pub["tickets"]) / 100
    rlm = 0.15 if (pub["tickets"] < 45 and raw_move > 0.01) else -0.15 if (pub["tickets"] > 55 and raw_move < -0.01) else 0
    return round(max(-2.0, min(2.0, (div + rlm) * 5)), 3)


BOARD_BOOKS = ("dk", "draftkings", "bet365", "fanduel", "betmgm", "betrivers", "fanatics", "stake")


def board_from_actionnet(game):
    """ESPN lists the game but has no DraftKings line yet (common the night before). Build the board line from
    Action Network instead: one book's two-way prices (DraftKings first) and Action Network's opening line.
    Every pick on such a game is still priced and verified from the Action Network quotes in gather()."""
    page = an_page(game)
    g = actionnet.match(page, game, espn.parse_time) if page else None
    if not g:
        return False
    for pref in BOARD_BOOKS:
        mine = [q for q in g["quotes"] if q["book"].lower().startswith(pref)]
        if mine:
            break
    else:
        return False
    opens = {(q["market"], q["side"]): q for q in g.get("opens") or []}
    m = {}
    for q in mine:
        o = opens.get((q["market"], q["side"])) or {}
        m[(q["market"], q["side"])] = {"price": q["price"], "line": q["line"], "open_price": o.get("price"),
                                        "open_line": o.get("line")}
    if not m:
        return False
    game.update(markets=m, lines_from="Action Network", board_book=mine[0]["book"],
                fetched_from=page.get("fetched_from", page["url"]), read_at=page["read_at"])
    return True


def board_from_kalshi(game):
    """A game no sportsbook has priced (most often women's college basketball): take the board from Kalshi's main
    lines (exchange prices with the fee included, see kalshi.py), any league Kalshi lists."""
    if game.get("source") != "espn" or game.get("historical") or game.get("league") not in kalshi.LEAGUES:
        return False
    b = kalshi.board(game, espn.parse_time(game["start"]).astimezone(ET).date())
    if not b:
        return False
    game.update(markets=b["markets"], lines_from="Kalshi", board_book=kalshi.BOOK, kalshi_quotes=b["quotes"],
                fetched_from=b["fetched_from"], read_at=b["read_at"])
    return True


def kalshi_quotes(game):
    if "kalshi_quotes" not in game:
        game["kalshi_quotes"] = kalshi.quotes(game, espn.parse_time(game["start"]).astimezone(ET).date()) \
            if game.get("league") in kalshi.LEAGUES else []
    return game["kalshi_quotes"]


def gather(game):
    """All verified quotes for a game: list of dicts with book/market/side/price/line/source info."""
    if game.get("lines_from") == "Kalshi":       # no sportsbook has this game: Kalshi's tradable prices only
        return list(game.get("kalshi_quotes") or [])
    quotes = []
    for (market, side), q in (game.get("markets") or {}).items():
        if game["source"] == "espn" and not game.get("lines_from"):  # ESPN's own DraftKings line
            quotes.append({"book": "DraftKings", "market": market, "side": side, "price": q["price"],
                           "line": q["line"], "source_url": espn_page(game), "source_name": "ESPN",
                           "fetched_from": game.get("fetched_from"), "read_at": game.get("read_at")})
    if game["source"] == "espn" and not game.get("historical"):
        page = an_page(game)
        g = actionnet.match(page, game, espn.parse_time)
        if g:
            for q in g["quotes"]:
                quotes.append({**q, "source_url": page["url"], "source_name": "Action Network",
                               "fetched_from": page.get("fetched_from", page["url"]), "read_at": page["read_at"]})
        quotes += kalshi_quotes(game)            # Kalshi is one more book in the comparison
    return quotes


def _same_line(a, b):
    return (a is None and b is None) or (a is not None and b is not None and abs(float(a) - float(b)) < 1e-9)


def pick_text(c, line):
    if c["market"] == "TOTAL":
        return f"{'Over' if c['side'] == 'over' else 'Under'} {line:g}"
    if c["side"] == "draw":
        return "Draw"
    return f"{c['team']} ML" if c["market"] == "ML" else f"{c['team']} {line:+g}"


def verify(c, quotes, lo=MIN_ODDS, hi=MAX_ODDS):
    """Return (verified candidate, None) or (None, reason). lo..hi is the bot's odds range."""
    mine = [q for q in quotes if q["market"] == c["market"] and q["side"] == c["side"]
            and q.get("price") is not None and q.get("source_url") and q.get("read_at")]
    if not mine:
        return None, "no verified price"
    # 3. cross-source disagreement on the same book (DraftKings appears on both pages)
    espn_dk = [q for q in mine if q["source_name"] == "ESPN"]
    an_dk = [q for q in mine if q["source_name"] == "Action Network" and q["book"].lower().startswith(("dk", "draftkings"))]
    if espn_dk and an_dk:
        e = espn_dk[0]
        same = [q for q in an_dk if _same_line(q["line"], e["line"])]
        if not same and e["line"] is not None and all(abs(float(q["line"]) - float(e["line"])) >= 1 for q in an_dk):
            return None, "sources disagree on line"
        if same and all(abs(implied(q["price"]) - implied(e["price"])) > CONFLICT_PROB for q in same):
            return None, "sources disagree on price"
    # 1. book choice: bet365/Stake first (closest line to the board), else best price at the board line
    pref = [q for q in mine if _preferred(q["book"])]
    if c["line"] is not None and pref:
        pref = [q for q in pref if abs(float(q["line"]) - float(c["line"])) <= 1.0] if \
            all(q["line"] is not None for q in pref) else []
        at = [q for q in pref if _same_line(q["line"], c["line"])]
        pref = at or pref
    pool = pref or [q for q in mine if _same_line(q["line"], c["line"])]
    if not pool:
        return None, "no verified price at this line"
    best = max(pool, key=lambda q: (implied(q["price"]) * -1, _preferred(q["book"])))
    # fair probability from the same book's two-way market at the same line
    opp = [q for q in quotes if q["market"] == c["market"] and q["side"] == _opposite(c["market"], c["side"])
           and q["book"] == best["book"] and q["source_name"] == best["source_name"]
           and _same_line(q["line"], -best["line"] if (c["market"] == "SPREAD" and best["line"] is not None) else best["line"])]
    fair = c["fair"]
    if opp and c["side"] != "draw" and not (c["market"] == "ML" and any(
            q["side"] == "draw" for q in quotes if q["book"] == best["book"])):
        fair = no_vig([best["price"], opp[0]["price"]])[0]
    elif not _same_line(best["line"], c["line"]):
        return None, "no two-way price at the recorded line"
    # 5. range check on what we actually recorded
    if not in_range(best["price"], lo, hi):
        return None, f"recorded price outside {fmt(lo)}..{fmt(hi)}"
    v = dict(c)
    v.update(price=best["price"], line=best["line"], implied=round(implied(best["price"]), 4), fair=round(fair, 4),
             book=best["book"], source_name=best["source_name"], source_url=best["source_url"],
             fetched_from=best["fetched_from"], read_at=best["read_at"],
             pick=pick_text(c, best["line"]) if best["line"] is not None else c["pick"],
             books_checked=sorted({f"{q['book']} ({q['source_name']})" for q in mine}))
    return v, None
