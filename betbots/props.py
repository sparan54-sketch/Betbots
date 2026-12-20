"""Kok Gobler Bot's NHL player shots-on-goal props (see ODDS_POLICY.md).

Kok's nightly card is 5 women's college basketball picks + 2 NHL player shots on goal over/unders ("Player Total
Shots O/U"). The props are a fixed part of every card, not a fallback (see personas.KokGobler).

Prices: The Odds API (the-odds-api.com), market `player_shots_on_goal`, read event by event (player props are only
offered per event), US sportsbooks. One call per NHL game checked, 1 credit each. The key comes from the
ODDS_API_KEY environment variable and is sent in the x-api-key header, so it never appears in a URL, a log or the
ledger. Per player, the line is the one most books post; bet365 or Stake is taken when either posts it (neither is in
The Odds API's US regions today), otherwise the best price at that line. The fair probability is the same book's
over/under at that line with the vig removed. The range check runs on the price actually recorded.

Credits: games are priced soonest first, and pricing stops once props are on the board from ENOUGH_GAMES different
games (or after MAX_GAMES calls), so a night costs at most MAX_GAMES credits. Below MIN_CREDITS left, props are
paused for the night (no calls at all) and Kok fills his card without them.

Grading: the player's shots on goal ("S") from ESPN's NHL box score for that game. A player who doesn't play (not
in the box score, or marked did-not-play) voids the pick; a postponed or cancelled game voids it too.
"""
import unicodedata
import urllib.parse
from datetime import datetime, timezone

from . import altlines, espn
from .odds import MAX_ODDS, MIN_ODDS, fmt, implied, in_range, no_vig, odds_bucket

MARKET = "player_shots_on_goal"
LEAGUE = "NHL"
SOURCE = "The Odds API"
MAX_GAMES = 6      # most NHL games priced in one night (1 credit each)
ENOUGH_GAMES = 4   # stop once props are priced from this many different games: plenty to choose 2 from
MIN_CREDITS = 50   # below this, props are paused for the night
PAUSED = "props paused: out of Odds API credits"


def paused(note):
    return bool(note) and note.startswith(PAUSED)


def event_odds(event_id):
    """Shots-on-goal props for one NHL event: {'url', 'read_at', 'bookmakers': [...]}. Costs 1 credit."""
    q = urllib.parse.urlencode({"regions": altlines.REGIONS, "markets": MARKET, "oddsFormat": "american",
                                "dateFormat": "iso"})
    url = f"{altlines.API}/sports/{altlines.SPORTS[LEAGUE]}/events/{event_id}/odds?{q}"
    if url not in altlines._cache:
        d = altlines._get(url)
        altlines._cache[url] = {"url": url, "read_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                "bookmakers": d.get("bookmakers") or []}
    return altlines._cache[url]


def norm_name(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return " ".join("".join(ch if ch.isalnum() else " " for ch in s).split())


SUFFIXES = {"jr", "sr", "ii", "iii", "iv", "v"}


def bare_name(s):
    """norm_name without a generational suffix: ESPN writes "Anthony Richardson Sr.", the books "Anthony Richardson"."""
    parts = norm_name(s).split()
    while len(parts) > 2 and parts[-1] in SUFFIXES:
        parts.pop()
    return " ".join(parts)


def same_player(a, b):
    sa, sb = norm_name(a).split()[-1:], norm_name(b).split()[-1:]
    if sa and sb and sa[0] in SUFFIXES and sb[0] in SUFFIXES and sa != sb:
        return False            # "Jr." and "Sr." are two different players
    a, b = bare_name(a), bare_name(b)
    if not a or not b:
        return False
    if a == b:
        return True
    pa, pb = a.split(), b.split()
    # "Alex Ovechkin" vs "Alexander Ovechkin": same last name, first names start the same way
    return len(pa) >= 2 and len(pb) >= 2 and pa[-1] == pb[-1] and (pa[0].startswith(pb[0]) or pb[0].startswith(pa[0]))


def quotes(odds, market=MARKET):
    """{player: {book: {point: {'over': price, 'under': price}}}} for one prop market from one event's odds."""
    out = {}
    for bm in odds.get("bookmakers") or []:
        book = bm.get("title") or bm.get("key") or ""
        for m in bm.get("markets") or []:
            if m.get("key") != market:
                continue
            for o in m.get("outcomes") or []:
                side, player, pt, price = (o.get("name") or "").lower(), o.get("description"), o.get("point"), o.get("price")
                if side not in ("over", "under") or not player or pt is None or price is None:
                    continue
                price = int(round(price))
                if -100 < price < 100:
                    continue
                out.setdefault(player, {}).setdefault(book, {}).setdefault(float(pt), {})[side] = price
    return out


def _preferred(book):
    return altlines._preferred(book)


def price_player(player, books, lo=MIN_ODDS, hi=MAX_ODDS):
    """Both sides of one player's main line, priced under ODDS_POLICY.md. Returns (list of priced sides, drop reasons).
    Main line = the point the most books post with both an over and an under (ties: closest to a 50/50 split)."""
    two_way = {}
    for book, pts in books.items():
        for pt, s in pts.items():
            if "over" in s and "under" in s:
                two_way.setdefault(pt, []).append(book)
    if not two_way:
        return [], {"no two-way price on the prop": 1}

    def balance(pt):
        fair = [no_vig([books[b][pt]["over"], books[b][pt]["under"]])[0] for b in two_way[pt]]
        return abs(sum(fair) / len(fair) - 0.5)
    pt = min(two_way, key=lambda p: (-len(two_way[p]), balance(p), p))
    out, drops = [], {}
    for side in ("over", "under"):
        pool = [b for b in two_way[pt] if _preferred(b)] or two_way[pt]
        book = max(pool, key=lambda b: (-implied(books[b][pt][side]), b))
        price = books[book][pt][side]
        if not in_range(price, lo, hi):
            drops[f"prop price outside {fmt(lo)}..{fmt(hi)}"] = 1
            continue
        other = "under" if side == "over" else "over"
        fair = no_vig([price, books[book][pt][other]])[0]
        out.append({"side": side, "line": pt, "price": price, "book": book, "fair": round(fair, 4),
                    "books_checked": sorted(f"{b} ({SOURCE})" for b in books if pt in books[b] and side in books[b][pt])})
    return out, drops


def pick_text(player, side, line):
    return f"{player} {'Over' if side == 'over' else 'Under'} {line:g} shots"


def candidates(games, taken=(), lo=MIN_ODDS, hi=MAX_ODDS, fetch=None, list_events=None):
    """Kok's NHL shots-prop board for that day's NHL games. Returns (candidates, drop reasons, problem note or None).
    Never raises: no key or no reachable API means no props that night (his card fills without; see KokGobler)."""
    nhl = sorted([g for g in games if g["league"] == LEAGUE and g["event_id"] not in taken and not g.get("historical")],
                 key=lambda g: g["start"])
    if not nhl:
        return [], {}, "No NHL games on the slate for shots props."
    fetch = fetch or event_odds
    if list_events is None:
        if not altlines.api_key():
            return [], {}, "NHL shots props skipped: no ODDS_API_KEY, so there's no verified prop price."
        list_events = lambda: altlines.events(LEAGUE)
    try:
        evs = list_events()
    except Exception as e:
        return [], {}, f"NHL shots props skipped: The Odds API couldn't be read ({type(e).__name__})."
    left = altlines.CREDITS["left"]
    if left is not None and left < MIN_CREDITS:
        return [], {}, f"{PAUSED} ({left} left, {MIN_CREDITS} needed)."
    out, drops, calls, with_props, used0 = [], {}, 0, set(), altlines.CREDITS["used"]

    def drop(k, n=1):
        drops[k] = drops.get(k, 0) + n
    for g in nhl:
        if len(with_props) >= ENOUGH_GAMES or calls >= MAX_GAMES:
            break
        matchup = f"{g['away']['name']} @ {g['home']['name']}"
        e = altlines.match_event(evs, {"matchup": matchup, "start": g["start"]})
        if not e:
            drop("NHL game not on The Odds API")
            continue
        calls += 1
        try:
            odds = fetch(e["id"])
        except Exception as ex:
            drop(f"prop read failed ({type(ex).__name__})")
            continue
        board = quotes(odds)
        if not board:
            drop("no shots props posted")
            continue
        for player, books in board.items():
            priced, d = price_player(player, books, lo, hi)
            for k, v in d.items():
                drop(k, v)
            for q in priced:
                over = q["side"] == "over"
                f = {"move": 0.0, "rec": 0.0, "dog": 1.0 if q["price"] > 0 else 0.0, "home": 0.0,
                     "over": 1.0 if over else -1.0, "long": 1.0 if q["price"] >= 300 else 0.0, "sharp": 0.0}
                out.append({
                    "event_id": g["event_id"], "source": g["source"], "league": LEAGUE,
                    "league_name": g["league_name"], "start": g["start"], "matchup": matchup,
                    "market": "SHOTS", "side": q["side"], "team": None, "player": player,
                    "pick": pick_text(player, q["side"], q["line"]),
                    "line": q["line"], "open_line": None, "price": q["price"], "open_price": None,
                    "implied": round(implied(q["price"]), 4), "fair": q["fair"],
                    "raw_move": 0.0, "raw_rec": 0.0, "bucket": odds_bucket(q["price"]), "features": f,
                    "book": q["book"], "source_name": SOURCE, "source_url": odds["url"],
                    "fetched_from": odds["url"], "read_at": odds["read_at"], "books_checked": q["books_checked"],
                })
                with_props.add(g["event_id"])
    left = altlines.CREDITS["left"]
    print(f"  NHL shots props: read {calls} of {len(nhl)} NHL game(s), {altlines.CREDITS['used'] - used0} credit(s) "
          f"charged, props from {len(with_props)} game(s)" + (f"; {left} credits left" if left is not None else ""))
    return out, drops, None


def box_shots(summary, player):
    """(shots on goal, None) for a player in an ESPN NHL box score, or (None, why) if he didn't play.
    ESPN's skater column "S" is shots on goal (its "SOG" column is not filled in)."""
    for team in (summary.get("boxscore") or {}).get("players") or []:
        for grp in team.get("statistics") or []:
            labels = grp.get("labels") or []
            if "S" not in labels:
                continue
            i = labels.index("S")
            for a in grp.get("athletes") or []:
                if not same_player((a.get("athlete") or {}).get("displayName"), player):
                    continue
                stats = a.get("stats") or []
                if a.get("didNotPlay") or len(stats) <= i:
                    return None, f"{player} did not play"
                try:
                    return int(float(stats[i])), None
                except ValueError:
                    return None, f"{player} did not play"
    return None, f"{player} did not play"


def settle(p, summary):
    """Grade a shots prop from an ESPN NHL summary: {'status': final|void|pending, 'outcome'?, 'detail'}."""
    comp = summary["header"]["competitions"][0]
    st = comp["status"]["type"]
    name = st.get("name", "")
    if any(k in name for k in ("POSTPONED", "CANCELED", "CANCELLED", "SUSPENDED", "FORFEIT")):
        return {"status": "void", "detail": name}
    if not st.get("completed"):
        return {"status": "pending", "detail": name}
    shots, why = box_shots(summary, p["player"])
    if shots is None:
        return {"status": "void", "detail": f"{why} (void)"}
    diff = shots - p["line"] if p["side"] == "over" else p["line"] - shots
    return {"status": "final", "outcome": "win" if diff > 0 else "loss" if diff < 0 else "push",
            "detail": f"{p['player']}: {shots} shots on goal"}


def result(p):
    return settle(p, espn.summary(LEAGUE, p["event_id"]))
