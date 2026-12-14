"""Joey Chestnut Bot's player prop of the day (see ODDS_POLICY.md).

Every day one of Joey's picks is a player prop: the one he believes is most likely to hit. After his card is cut to
the equal-cards size, his lowest-ranked pick is replaced by the prop with the highest model probability to cash,
from the player props priced that day, inside his -175..+1000 range. Same card size, so the equal-cards rule holds.

Markets (one main line per player: the point most books post, as for Kok's shots props):
  NBA  points, rebounds, assists          (ESPN box score PTS, REB, AST)
  NFL  passing, rushing, receiving yards  (ESPN box score passing/rushing/receiving YDS)
  NHL  shots on goal                      (ESPN box score S; the same read as Kok's props, so a game Kok's props
                                           already read costs nothing more)

Prices: The Odds API, event by event, US sportsbooks, read with the same key and rules as Kok's props (props.py).
A read costs 1 credit per market (nothing when no props are posted yet), so the soonest games are read first and
reading stops at CREDIT_BUDGET credits a day. Below MIN_CREDITS left, or with no key, no prop that day: Joey's card stays as it was and the note says why.

Grading: the player's stat from ESPN's box score. A player who doesn't appear in the box score (or is marked
did-not-play) voids the pick, as does a postponed or cancelled game. In the NFL a player who played but has no line in
that stat group (a quarterback with no carries) counts as 0.
"""
import urllib.parse
from datetime import datetime, timedelta, timezone

from . import altlines, espn, props
from .odds import fmt, implied, odds_bucket

SOURCE = "The Odds API"
# league -> [(Odds API market, ESPN stat (group, label), label)]
MARKETS = {
    "NBA": [("player_points", (None, "PTS"), "points"), ("player_rebounds", (None, "REB"), "rebounds"),
            ("player_assists", (None, "AST"), "assists")],
    "NFL": [("player_pass_yds", ("passing", "YDS"), "passing yards"),
            ("player_rush_yds", ("rushing", "YDS"), "rushing yards"),
            ("player_reception_yds", ("receiving", "YDS"), "receiving yards")],
    "NHL": [(props.MARKET, (None, "S"), "shots")],
}
CREDIT_BUDGET = 6   # most credits Joey's prop reads spend in a day
MAX_READS = 8       # most games read in a day (reads with nothing posted cost no credits)
MIN_CREDITS = props.MIN_CREDITS


def event_odds(league, event_id):
    """Joey's prop markets for one event. NHL reuses Kok's shots read (same URL, so a cached read is free)."""
    if league == "NHL":
        return props.event_odds(event_id)
    q = urllib.parse.urlencode({"regions": altlines.REGIONS, "markets": ",".join(m for m, _, _ in MARKETS[league]),
                                "oddsFormat": "american", "dateFormat": "iso"})
    url = f"{altlines.API}/sports/{altlines.SPORTS[league]}/events/{event_id}/odds?{q}"
    if url not in altlines._cache:
        d = altlines._get(url)
        altlines._cache[url] = {"url": url, "read_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                "bookmakers": d.get("bookmakers") or []}
    return altlines._cache[url]


def cost(league, event_id):
    """Credits a read would cost now (0 when it's already cached this run)."""
    if league == "NHL":
        q = urllib.parse.urlencode({"regions": altlines.REGIONS, "markets": props.MARKET, "oddsFormat": "american",
                                    "dateFormat": "iso"})
        url = f"{altlines.API}/sports/{altlines.SPORTS['NHL']}/events/{event_id}/odds?{q}"
        return 0 if url in altlines._cache else 1
    return len(MARKETS[league])


def pick_text(player, side, line, label):
    return f"{player} {'Over' if side == 'over' else 'Under'} {line:g} {label}"


def candidates(games, taken=(), lo=-175, hi=1000, now=None, fetch=None, list_events=None, budget=CREDIT_BUDGET):
    """Every main-line player prop side priced today in Joey's range. Returns (candidates, problem note or None).
    Never raises."""
    now = now or datetime.now(timezone.utc)
    pool = sorted([g for g in games if g["league"] in MARKETS and g["event_id"] not in taken and not g.get("historical")
                   and espn.parse_time(g["start"]) > now + timedelta(minutes=10)], key=lambda g: g["start"])
    if not pool:
        return [], "no NBA, NFL or NHL games left to price player props on"
    fetch = fetch or event_odds
    if list_events is None:
        if not altlines.api_key():
            return [], "no ODDS_API_KEY, so there's no verified prop price"
        list_events = altlines.events
    left = altlines.CREDITS["left"]
    if left is not None and left < MIN_CREDITS:
        return [], f"{props.PAUSED} ({left} left, {MIN_CREDITS} needed)"
    out, spent, evs, read = [], 0, {}, 0
    live = fetch is event_odds
    for g in pool:
        lg = g["league"]
        c = cost(lg, g["event_id"]) if live else len(MARKETS[lg])
        if spent + c > budget or read >= MAX_READS:
            continue
        used0 = altlines.CREDITS["used"]
        try:
            if lg not in evs:
                evs[lg] = list_events(lg)
            matchup = f"{g['away']['name']} @ {g['home']['name']}"
            e = altlines.match_event(evs[lg], {"matchup": matchup, "start": g["start"]})
            if not e:
                continue
            odds = fetch(lg, e["id"])
        except Exception as ex:  # one bad read never sinks the card
            print(f"  Joey prop read failed for {g['event_id']} ({type(ex).__name__})")
            continue
        spent += (altlines.CREDITS["used"] - used0) if live else c   # an empty read (nothing posted) is free
        read += 1
        for market, stat, label in MARKETS[lg]:
            for player, books in props.quotes(odds, market).items():
                priced, _ = props.price_player(player, books, lo, hi)
                for q in priced:
                    over = q["side"] == "over"
                    out.append({
                        "event_id": g["event_id"], "source": g["source"], "league": lg,
                        "league_name": g["league_name"], "start": g["start"], "matchup": matchup,
                        "market": "PROP", "side": q["side"], "team": None, "player": player,
                        "prop": {"market": market, "group": stat[0], "stat": stat[1], "label": label},
                        "pick": pick_text(player, q["side"], q["line"], label),
                        "line": q["line"], "open_line": None, "price": q["price"], "open_price": None,
                        "implied": round(implied(q["price"]), 4), "fair": q["fair"],
                        "raw_move": 0.0, "raw_rec": 0.0, "bucket": odds_bucket(q["price"]),
                        "features": {"move": 0.0, "rec": 0.0, "dog": 1.0 if q["price"] > 0 else 0.0, "home": 0.0,
                                     "over": 1.0 if over else -1.0, "long": 1.0 if q["price"] >= 300 else 0.0},
                        "book": q["book"], "source_name": SOURCE, "source_url": odds["url"],
                        "fetched_from": odds["url"], "read_at": odds["read_at"], "books_checked": q["books_checked"],
                    })
    left = altlines.CREDITS["left"]
    print(f"  Joey player props: read {read} game(s), about {spent} credit(s), {len(out)} prop side(s) in range"
          + (f"; {left} credits left" if left is not None else ""))
    if not out:
        return [], "no player prop was priced in his range today"
    return out, None


def apply(bot, st, card, games, now, cands=None):
    """Replace Joey's lowest-ranked pick with the prop he thinks is most likely to hit. Returns (card, note)."""
    if not card:
        return card, None
    keep = card[:-1]
    taken = {p["event_id"] for p in st["picks"]} | {r["event_id"] for r in keep}
    lo, hi = bot.odds_range
    if cands is None:
        cands, note = candidates(games, taken, lo, hi, now)
    else:
        cands, note = [c for c in cands if c["event_id"] not in taken], None
    if not cands:
        why = note or "no player prop was priced in his range today"
        print(f"  Joey prop of the day skipped: {why}")
        return card, f"No player prop today: {why}."
    rows = bot.evaluate(cands, st["brain"])
    best = max(rows, key=lambda r: (r["prob"], r["ev"], r["fair"]))
    graded = sorted([p for p in st["picks"] if p["result"] in ("win", "loss", "push")], key=lambda p: p["start"])
    best = dict(best, forced=False, fallback=False, prop_of_day=True, prop_pool=len(rows))
    best["units"] = bot.stake(best, best["prob"], best["ev"], best["seg_mult"], graded)
    print(f"  Joey prop of the day: {best['pick']} {fmt(best['price'])} ({best['prob']:.1%} to hit, "
          f"best of {len(rows)}), in place of {card[-1]['pick']}")
    return keep + [best], None


# ---- grading ---------------------------------------------------------------------------------------------------
def box_stat(summary, player, group, stat):
    """(value, None) for a player's stat in an ESPN box score, or (None, why) when he didn't play."""
    seen = False
    for team in (summary.get("boxscore") or {}).get("players") or []:
        for grp in team.get("statistics") or []:
            labels = grp.get("labels") or []
            for a in grp.get("athletes") or []:
                if not props.same_player((a.get("athlete") or {}).get("displayName"), player):
                    continue
                stats = a.get("stats") or []
                if a.get("didNotPlay") or not stats:
                    continue
                seen = True
                if (group is None or grp.get("name") == group) and stat in labels and len(stats) > labels.index(stat):
                    try:
                        return float(stats[labels.index(stat)]), None
                    except ValueError:
                        return None, f"{player}: no {stat} in the box score"
    if seen and group is not None:   # NFL: he played, but not in that stat group (no carries, no catches)
        return 0.0, None
    return None, f"{player} did not play"


def settle(p, summary):
    comp = summary["header"]["competitions"][0]
    st = comp["status"]["type"]
    name = st.get("name", "")
    if any(k in name for k in ("POSTPONED", "CANCELED", "CANCELLED", "SUSPENDED", "FORFEIT")):
        return {"status": "void", "detail": name}
    if not st.get("completed"):
        return {"status": "pending", "detail": name}
    pr = p["prop"]
    val, why = box_stat(summary, p["player"], pr.get("group"), pr["stat"])
    if val is None:
        return {"status": "void", "detail": f"{why} (void)"}
    diff = val - p["line"] if p["side"] == "over" else p["line"] - val
    return {"status": "final", "outcome": "win" if diff > 0 else "loss" if diff < 0 else "push",
            "detail": f"{p['player']}: {val:g} {pr['label']}"}


def result(p):
    return settle(p, espn.summary(p["league"], p["event_id"]))
