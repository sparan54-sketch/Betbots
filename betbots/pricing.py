"""ODDS SOURCE policy (see ODDS_POLICY.md). Every candidate must carry a verified, read-from-page price.

For each candidate side we gather quotes from the pages we actually read:
  - Action Network odds page (many named books: bet365, Stake, DraftKings, FanDuel, BetMGM, ...)
  - ESPN odds (DraftKings)
Then:
  1. Prefer bet365 or Stake. Otherwise take the best price shown, and record which book it was.
  2. Record the source URL and the time the line was read.
  3. If the two sources disagree on the same book's line or price, we can't tell which is current
     (neither page shows a per-line timestamp), so the play is dropped.
  4. No verified price -> drop. Odds are never estimated.
  5. The -175..+1000 range is checked against the price actually recorded.
"""
from . import actionnet, espn
from .odds import implied, in_range, no_vig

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


def gather(game):
    """All verified quotes for a game: list of dicts with book/market/side/price/line/source info."""
    quotes = []
    for (market, side), q in (game.get("markets") or {}).items():
        if game["source"] == "espn":
            quotes.append({"book": "DraftKings", "market": market, "side": side, "price": q["price"],
                           "line": q["line"], "source_url": espn_page(game), "source_name": "ESPN",
                           "fetched_from": game.get("fetched_from"), "read_at": game.get("read_at")})
        else:  # CS2 via odds-api.io
            quotes.append({"book": game.get("book", "bookmaker"), "market": market, "side": side,
                           "price": q["price"], "line": q["line"], "source_url": game.get("source_url"),
                           "source_name": "odds-api.io", "fetched_from": game.get("source_url"),
                           "read_at": game.get("read_at")})
    if game["source"] == "espn" and not game.get("historical"):
        page = actionnet.read_page(game["league"])
        g = actionnet.match(page, game, espn.parse_time)
        if g:
            for q in g["quotes"]:
                quotes.append({**q, "source_url": page["url"], "source_name": "Action Network",
                               "fetched_from": page["url"], "read_at": page["read_at"]})
    return quotes


def _same_line(a, b):
    return (a is None and b is None) or (a is not None and b is not None and abs(float(a) - float(b)) < 1e-9)


def pick_text(c, line):
    if c["market"] == "TOTAL":
        return f"{'Over' if c['side'] == 'over' else 'Under'} {line:g}"
    if c["side"] == "draw":
        return "Draw"
    return f"{c['team']} ML" if c["market"] == "ML" else f"{c['team']} {line:+g}"


def verify(c, quotes):
    """Return (verified candidate, None) or (None, reason)."""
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
    if not in_range(best["price"]):
        return None, "recorded price outside -175..+1000"
    v = dict(c)
    v.update(price=best["price"], line=best["line"], implied=round(implied(best["price"]), 4), fair=round(fair, 4),
             book=best["book"], source_name=best["source_name"], source_url=best["source_url"],
             fetched_from=best["fetched_from"], read_at=best["read_at"],
             pick=pick_text(c, best["line"]) if best["line"] is not None else c["pick"],
             books_checked=sorted({f"{q['book']} ({q['source_name']})" for q in mine}))
    return v, None
