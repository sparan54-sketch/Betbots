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

from . import altlines, espn, espnprops, kalshiprops, props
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
MIN_CREDITS = 25   # Joey's alt props are part of his card rule: his prop reads run down to 25 credits (the others pause at 50)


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


def _rows(g, odds, lo, hi, source):
    """Every priced main-line prop side of one game's odds, as candidate rows."""
    lg, out = g["league"], []
    matchup = f"{g['away']['name']} @ {g['home']['name']}"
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
                    "book": q["book"], "source_name": source, "source_url": odds["url"],
                    "fetched_from": odds["url"], "read_at": odds["read_at"],
                    "books_checked": [b.replace(f"({props.SOURCE})", f"({source})") for b in q["books_checked"]],
                })
    return out


def candidates(games, taken=(), lo=-175, hi=1000, now=None, fetch=None, list_events=None, budget=CREDIT_BUDGET):
    """Every main-line player prop side priced today in Joey's range. Returns (candidates, problem note or None).
    Never raises."""
    now = now or datetime.now(timezone.utc)
    pool = sorted([g for g in games if g["league"] in MARKETS and g["event_id"] not in taken and not g.get("historical")
                   and espn.parse_time(g["start"]) > now + timedelta(minutes=10)], key=lambda g: g["start"])
    if not pool:
        return [], "no NBA, NFL or NHL games left to price player props on"
    live = fetch is None or fetch is event_odds
    fetch = fetch or event_odds
    out, spent, evs, read = [], 0, {}, 0
    if live:
        # NBA from ESPN first: DraftKings' props, free and keyless, read by the game's own ESPN id
        rest = []
        for g in pool:
            got = espnprops.event_odds(g["league"], g["event_id"]) if g["league"] in espnprops.LEAGUES else None
            if got:
                out += _rows(g, got, lo, hi, espnprops.SOURCE)
            else:
                rest.append(g)
        pool = rest
    why = None
    if list_events is None:
        if not altlines.api_key():
            why = "no ODDS_API_KEY, so there's no verified prop price"
        list_events = altlines.events
    left = altlines.CREDITS["left"]
    if left is not None and left < MIN_CREDITS:
        why = f"{props.PAUSED} ({left} left, {MIN_CREDITS} needed)"
    if why and live:
        # no Odds API read today: Kalshi's player contracts (free, public) are the backup for what ESPN didn't cover
        for g in pool:
            got = kalshiprops.event_odds(g)
            if got:
                out += _rows(g, got, lo, hi, kalshiprops.SOURCE)
        print(f"  Joey player props: Odds API off ({why}); {len(out)} prop side(s) in range from ESPN and Kalshi")
    if why:
        if not out:
            return [], why
        pool = []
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
        out += _rows(g, odds, lo, hi, SOURCE)
    left = altlines.CREDITS["left"]
    if live and pool and not any(r["source_name"] == SOURCE for r in out) and (left is None or left < MIN_CREDITS):
        for g in pool:            # the Odds API reads failed or ran dry: Kalshi's prices for the same games
            got = kalshiprops.event_odds(g)
            if got:
                out += _rows(g, got, lo, hi, kalshiprops.SOURCE)
    print(f"  Joey player props: read {read} game(s), about {spent} credit(s), {len(out)} prop side(s) in range"
          + (f"; {left} credits left" if left is not None else ""))
    if not out:
        return [], "no player prop was priced in his range today"
    return out, None


# ---- Taco Tuesday ----------------------------------------------------------------------------------------------
# Every Tuesday (by the card's ET date) one of Joey's picks is the Taco Tuesday special: his favorite player prop
# (highest chance to hit) on a Mexican or Spanish-speaking player. Eligibility comes from data, never from a name:
# the player's birthplace on his ESPN team roster is a Spanish-speaking country, or he is on TACO_PLAYERS below.
SPANISH_COUNTRIES = {
    "Mexico": "MEX", "Spain": "ESP", "Argentina": "ARG", "Bolivia": "BOL", "Chile": "CHI", "Colombia": "COL",
    "Costa Rica": "CRC", "Cuba": "CUB", "Dominican Republic": "DOM", "Ecuador": "ECU", "El Salvador": "ESA",
    "Equatorial Guinea": "GEQ", "Guatemala": "GUA", "Honduras": "HON", "Nicaragua": "NCA", "Panama": "PAN",
    "Paraguay": "PAR", "Peru": "PER", "Puerto Rico": "PUR", "Uruguay": "URU", "Venezuela": "VEN"}
_CODES = {code: name for name, code in SPANISH_COUNTRIES.items()} | {"CHL": "Chile", "CRI": "Costa Rica",
          "SLV": "El Salvador", "GNQ": "Equatorial Guinea", "GTM": "Guatemala", "HND": "Honduras", "NIC": "Nicaragua",
          "PRY": "Paraguay", "PRI": "Puerto Rico", "URY": "Uruguay"}
# US-born players whose Mexican or Spanish-speaking roots are on the public record (their birthplace alone won't
# show it). Add names here to widen the pool: "Full Name": "how they qualify".
TACO_PLAYERS = {"Jaime Jaquez Jr.": "Mexican-American"}
TACO_BUDGET = 6     # most credits the Taco Tuesday reads spend (on top of the prop of the day's)
_rosters = {}


def is_tuesday(label):
    return datetime.strptime(label, "%Y-%m-%d").weekday() == 1


def spanish_country(place):
    c = (place or {}).get("country") or ""
    return c if c in SPANISH_COUNTRIES else _CODES.get(c.upper())


def roster(league, team_id):
    """[(name, birthPlace)] for one team from ESPN (free). Cached per run; [] when it can't be read."""
    key = (league, team_id)
    if key not in _rosters:
        try:
            d = espn.get_json(f"{espn.BASE}/{espn.LEAGUES[league][1]}/teams/{team_id}/roster")
            ath = d.get("athletes") or []
            if ath and isinstance(ath[0], dict) and "items" in ath[0]:
                ath = [a for grp in ath for a in grp.get("items") or []]
            _rosters[key] = [(a.get("displayName") or a.get("fullName"), a.get("birthPlace") or {}) for a in ath]
        except Exception as e:
            print(f"  ! {league} roster {team_id} unreadable ({type(e).__name__})")
            _rosters[key] = []
    return _rosters[key]


def taco_players(game, roster_of=None):
    """{player: why he qualifies} on either team in this game."""
    roster_of = roster_of or roster
    out = {}
    for side in ("away", "home"):
        tid = (game.get(side) or {}).get("id")
        for name, place in (roster_of(game["league"], tid) if tid else []):
            country = spanish_country(place)
            if country:
                where = ", ".join(x for x in (place.get("city"), country) if x)
                out[name] = f"born in {where}"
            elif any(props.same_player(name, n) for n in TACO_PLAYERS):
                out[name] = next(v for n, v in TACO_PLAYERS.items() if props.same_player(name, n))
    return out


def _best(bot, st, rows):
    graded = sorted([p for p in st["picks"] if p["result"] in ("win", "loss", "push")], key=lambda p: p["start"])
    best = max(rows, key=lambda r: (r["prob"], r["ev"], r["fair"]))
    best = dict(best, forced=False, fallback=False)
    best["units"] = bot.stake(best, best["prob"], best["ev"], best["seg_mult"], graded)
    return best


def taco_special(bot, st, games, now, taken, cands=None, roster_of=None):
    """Joey's favorite prop on a Mexican or Spanish-speaking player today. Returns (pick or None, note)."""
    lo, hi = bot.odds_range
    eligible = {g["event_id"]: taco_players(g, roster_of) for g in games
                if g["league"] in MARKETS and g["event_id"] not in taken and not g.get("historical")}
    eligible = {k: v for k, v in eligible.items() if v}
    if not eligible:
        return None, "no Mexican or Spanish-speaking player is in an NBA, NFL or NHL game today"
    if cands is None:
        cands, note = candidates([g for g in games if g["event_id"] in eligible], taken, lo, hi, now,
                                 budget=TACO_BUDGET)
        if note and not cands:
            return None, note
    mine = []
    for c in cands:
        names = eligible.get(c["event_id"]) or {}
        who = next((n for n in names if props.same_player(n, c["player"])), None)
        if who and c["event_id"] not in taken:
            mine.append(dict(c, taco=True, taco_origin=names[who]))
    if not mine:
        return None, (f"no prop posted in his range for {', '.join(sorted({n for v in eligible.values() for n in v})[:6])}"
                      if eligible else "no eligible player")
    best = _best(bot, st, bot.evaluate(mine, st["brain"]))
    best["taco_pool"] = len(mine)
    print(f"  Taco Tuesday special: {best['pick']} {fmt(best['price'])} ({best['prob']:.1%} to hit; "
          f"{best['player']}, {best['taco_origin']})")
    return best, None


def apply(bot, st, card, games, now, cands=None, label=None, taco_cands=None, roster_of=None):
    """One pick a day is the prop he thinks is most likely to hit; on Tuesdays another is the Taco Tuesday special.
    Each replaces his lowest-ranked remaining game pick, so the card size never changes. Returns (card, note)."""
    if not card:
        return card, None
    notes = []
    taken0 = {p["event_id"] for p in st["picks"]}
    if label and is_tuesday(label):
        taken = taken0 | {r["event_id"] for r in card[:-1]}
        taco, why = taco_special(bot, st, games, now, taken, taco_cands, roster_of)
        if taco:
            print(f"    (in place of {card[-1]['pick']})")
            card = card[:-1] + [taco]
        else:
            print(f"  Taco Tuesday special skipped: {why}")
            notes.append(f"No Taco Tuesday special today: {why}.")
    special = [r for r in card if r.get("taco")]
    base = [r for r in card if not r.get("taco")]
    if not base:
        return card, " ".join(notes) or None
    keep = base[:-1]
    taken = taken0 | {r["event_id"] for r in keep + special}
    players = {r["player"] for r in special}
    lo, hi = bot.odds_range
    if cands is None:
        cands, note = candidates(games, taken, lo, hi, now)
    else:
        note = None
    cands = [c for c in cands if c["event_id"] not in taken and c["player"] not in players]
    st["_prop_cands"] = cands          # the alt prop trial picks from the same reads (no extra credits)
    if not cands:
        why = note or "no player prop was priced in his range today"
        print(f"  Joey prop of the day skipped: {why}")
        notes.append(f"No player prop today: {why}.")
        return card, " ".join(notes)
    rows = bot.evaluate(cands, st["brain"])
    best = dict(_best(bot, st, rows), prop_of_day=True, prop_pool=len(rows))
    print(f"  Joey prop of the day: {best['pick']} {fmt(best['price'])} ({best['prob']:.1%} to hit, "
          f"best of {len(rows)}), in place of {base[-1]['pick']}")
    return keep + [best] + special, " ".join(notes) or None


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
    off = espn.unsettled(summary)
    if off:
        return off
    pr = p["prop"]
    val, why = box_stat(summary, p["player"], pr.get("group"), pr["stat"])
    if val is None:
        return {"status": "void", "detail": f"{why} (void)"}
    diff = val - p["line"] if p["side"] == "over" else p["line"] - val
    return {"status": "final", "outcome": "win" if diff > 0 else "loss" if diff < 0 else "push",
            "detail": f"{p['player']}: {val:g} {pr['label']}"}


def result(p):
    summary = espn.summary(p["league"], p["event_id"])
    r = settle(p, summary)
    if p.get("alt_prop") and r["status"] == "final":     # the alt prop trial grades the main line alongside
        from .altprops import shadow
        r["shadow"] = settle(shadow(p), summary)
    return r
