"""We Like Big Boys Bot's player props (see ODDS_POLICY.md).

He loves player props on the heaviest rostered player. Every day (five picks, one of each):
  * Heaviest player: one prop on the heaviest player in a game: in each NBA, NFL or NHL game he reads, the heaviest
    player on either team's ESPN roster who has a prop posted (a 300-pound lineman with no prop can't be bet, so the
    heaviest one the books priced). One a day, his favorite of those.
  * Lightest on a team: one prop on the lightest player on a team: of the players on one team with a prop posted in a
    game (at least two of them), the one who weighs least. One a day, his favorite of those.
  * Philly grad: one pick is a prop on a player who went to college at a Philadelphia university (Villanova, Temple,
    Penn, Saint Joseph's, La Salle or Drexel), from the college on his ESPN roster page. Penn State is not in Philly.
  * Russian hockey: one pick is a prop on a Russian-born NHL player (birthplace country on his ESPN roster page).
  * First basket: one pick is an NBA first-basket scorer (The Odds API `player_first_basket`, FanDuel and DraftKings
    post it), his favorite of the priced players: size counts. Graded on the game's first made field goal in ESPN's
    play-by-play (free throws don't count, as at the books).

Prices: The Odds API, event by event, US sportsbooks: the same reads as Joey's prop of the day (NBA points, rebounds,
assists; NFL passing, rushing, receiving yards) and Kok's NHL shots on goal, through the same functions, so a game
another bot already read in the same run costs nothing more. Reads go Philly-grad games first, then NHL games with a
Russian, then the rest, soonest first, and stop at CREDIT_BUDGET credits a day. Below props.MIN_CREDITS left, or with
no key, no props that day and his card is game lines only (see below).

If fewer props are priced than his card needs, he tops up with game lines (moneylines or spreads) on the "big side":
the team whose heaviest rostered player outweighs the other team's.

First basket prices are "Yes" only: one price per player, every starter listed. The fair chance is the player's
implied chance divided by the sum over every player that book lists (the book's margin taken out in proportion), never
more than the price's own implied chance. A board listing fewer than MIN_LISTED players isn't used (too incomplete to
spread the margin over). 1 credit per NBA game, soonest first, at most FB_BUDGET credits a day.

Grading: the player's stat from ESPN's box score, exactly as Joey's props (joeyprops.result). A player who doesn't
play voids the pick, as does a postponed or cancelled game. First basket: the scorer of the first made field goal in
ESPN's play-by-play; a player who doesn't play voids it.
"""
import urllib.parse
from datetime import datetime, timedelta, timezone

from . import kalshiprops, altlines, espn, joeyprops, props
from .odds import implied, odds_bucket

LEAGUES = ("NBA", "NFL", "NHL")
CREDIT_BUDGET = 8   # most credits his prop reads spend in a day (reads another bot already made this run are free)
MAX_READS = 10
# Philadelphia universities, as ESPN spells a player's college (lowercased). Penn State is not in Philadelphia.
PHILLY = {"villanova": "Villanova", "temple": "Temple", "penn": "Penn", "pennsylvania": "Penn",
          "saint joseph's": "Saint Joseph's", "st. joseph's": "Saint Joseph's", "saint josephs": "Saint Joseph's",
          "la salle": "La Salle", "drexel": "Drexel"}
RUSSIA = {"RUS", "Russia"}
# how heavy counts as heavy, per league: (pounds where "heavy" starts, pounds where it tops out at 1.0)
HEAVY = {"NBA": (235, 285), "NFL": (230, 330), "NHL": (205, 245)}
FB_MARKET = "player_first_basket"
FB_BUDGET = 3      # most NBA games read for first-basket prices a day (1 credit each)
MIN_LISTED = 8     # a first-basket board must list at least this many players to be used
_rosters = {}


# ---- rosters ---------------------------------------------------------------------------------------------------
def roster(league, team_id):
    """[{name, weight, college, country, city, pos}] for one team from ESPN (free). Cached per run; [] on failure."""
    key = (league, team_id)
    if key not in _rosters:
        try:
            d = espn.get_json(f"{espn.BASE}/{espn.LEAGUES[league][1]}/teams/{team_id}/roster")
            ath = d.get("athletes") or []
            if ath and isinstance(ath[0], dict) and "items" in ath[0]:
                ath = [a for grp in ath for a in grp.get("items") or []]
            _rosters[key] = [{"name": a.get("displayName") or a.get("fullName"), "weight": a.get("weight"),
                              "college": (a.get("college") or {}).get("name"),
                              "country": (a.get("birthPlace") or {}).get("country"),
                              "city": (a.get("birthPlace") or {}).get("city"),
                              "pos": (a.get("position") or {}).get("abbreviation")} for a in ath]
        except Exception as e:
            print(f"  ! {league} roster {team_id} unreadable ({type(e).__name__})")
            _rosters[key] = []
    return _rosters[key]


def players(game, roster_of=None):
    """Everyone on both teams' rosters in this game, tagged with the side they're on."""
    roster_of = roster_of or roster
    out = []
    for side in ("away", "home"):
        t = game.get(side) or {}
        if t.get("id"):
            out += [dict(p, side=side, team=t.get("name")) for p in roster_of(game["league"], t["id"]) if p.get("name")]
    return out


def philly_school(college):
    return PHILLY.get((college or "").strip().lower())


def is_russian(p, league):
    return league == "NHL" and (p.get("country") or "") in RUSSIA


def heavy(weight, league):
    lo, hi = HEAVY.get(league, (240, 300))
    return round(max(0.0, min(1.0, ((weight or 0) - lo) / (hi - lo))), 3)


def find(roster_rows, name):
    return next((p for p in roster_rows if props.same_player(p["name"], name)), None)


# ---- props -----------------------------------------------------------------------------------------------------
def _order(pool, roster_of):
    """Philly-grad games first (his daily must), then NHL games with a Russian, then the rest; soonest first in each."""
    def rank(g):
        ps = players(g, roster_of)
        if any(philly_school(p["college"]) for p in ps):
            return 0
        if any(is_russian(p, g["league"]) for p in ps):
            return 1
        return 2
    return sorted(pool, key=lambda g: (rank(g), g["start"]))


def candidates(games, now, taken=(), ok_time=None, lo=-175, hi=1000, budget=CREDIT_BUDGET, fetch=None,
               list_events=None, roster_of=None, _backup=None):
    """Every main-line prop side priced today on the players he cares about, each tagged with the player's weight,
    whether he's the heaviest priced player in his game or the lightest priced player on his team, his Philly school
    and his Russian birthplace.
    Returns (candidates, note or None). Never raises."""
    roster_of = roster_of or roster
    ok_time = ok_time or (lambda t: espn.parse_time(t) > now + timedelta(minutes=10))
    pool = [g for g in games if g["league"] in LEAGUES and g["event_id"] not in taken and not g.get("historical")
            and ok_time(g["start"])]
    if not pool:
        return [], "no NBA, NFL or NHL games left to price player props on"
    backup = _backup     # why The Odds API is off today; Kalshi's player contracts stand in for it
    if fetch is None and list_events is None:
        left = altlines.CREDITS["left"]
        if not altlines.api_key():
            backup = "no ODDS_API_KEY, so there's no verified prop price"
        elif left is not None and left < props.MIN_CREDITS:
            backup = f"{props.PAUSED} ({left} left, {props.MIN_CREDITS} needed)"
    fetch = fetch or joeyprops.event_odds
    if list_events is None:
        list_events = altlines.events
    left = altlines.CREDITS["left"]
    if not backup and left is not None and left < props.MIN_CREDITS:
        return [], f"{props.PAUSED} ({left} left, {props.MIN_CREDITS} needed)"
    live = fetch is joeyprops.event_odds
    out, spent, read, evs = [], 0, 0, {}
    for g in _order(pool, roster_of):
        lg = g["league"]
        matchup = f"{g['away']['name']} @ {g['home']['name']}"
        if backup:
            odds = kalshiprops.event_odds(g)
            if not odds:
                continue
        else:
            c = joeyprops.cost(lg, g["event_id"]) if live else len(joeyprops.MARKETS[lg])
            if read >= MAX_READS or spent + c > budget:
                continue
            used0 = altlines.CREDITS["used"]
            try:
                if lg not in evs:
                    evs[lg] = list_events(lg)
                e = altlines.match_event(evs[lg], {"matchup": matchup, "start": g["start"]})
                if not e:
                    continue
                odds = fetch(lg, e["id"])
            except Exception as ex:   # one bad read never sinks the card
                print(f"  Big Boys prop read failed for {g['event_id']} ({type(ex).__name__})")
                continue
            spent += (altlines.CREDITS["used"] - used0) if live else c
        read += 1
        ros = players(g, roster_of)
        rows = []
        for market, stat, label in joeyprops.MARKETS[lg]:
            for player, books in props.quotes(odds, market).items():
                who = find(ros, player)
                if not who or not who.get("weight"):
                    continue   # not on a roster we can weigh: he only bets players he can size up
                for q in props.price_player(player, books, lo, hi)[0]:
                    over = q["side"] == "over"
                    school = philly_school(who["college"])
                    russian = is_russian(who, lg)
                    rows.append({
                        "event_id": g["event_id"], "source": g["source"], "league": lg,
                        "league_name": g["league_name"], "start": g["start"], "matchup": matchup,
                        "market": "PROP", "side": q["side"], "team": None, "player": player,
                        "prop": {"market": market, "group": stat[0], "stat": stat[1], "label": label},
                        "pick": joeyprops.pick_text(player, q["side"], q["line"], label),
                        "line": q["line"], "open_line": None, "price": q["price"], "open_price": None,
                        "implied": round(implied(q["price"]), 4), "fair": q["fair"],
                        "raw_move": 0.0, "raw_rec": 0.0, "bucket": odds_bucket(q["price"]),
                        "features": {"move": 0.0, "rec": 0.0, "dog": 1.0 if q["price"] > 0 else 0.0, "home": 0.0,
                                     "over": 1.0 if over else -1.0, "long": 1.0 if q["price"] >= 300 else 0.0,
                                     "heavy": heavy(who["weight"], lg), "philly": 1.0 if school else 0.0,
                                     "russian": 1.0 if russian else 0.0},
                        "book": q["book"], "source_name": odds.get("source") or joeyprops.SOURCE,
                        "source_url": odds["url"], "fetched_from": odds.get("fetched_from") or odds["url"],
                        "read_at": odds["read_at"],
                        "books_checked": [x.replace(f"({props.SOURCE})", f"({odds.get('source') or props.SOURCE})")
                                          for x in q["books_checked"]],
                        "bigboy": True, "weight": who["weight"], "player_team": who["team"],
                        "school": school, "birthplace": (", ".join(x for x in (who.get("city"), "Russia") if x)
                                                         if russian else None),
                    })
        if rows:
            top = max(r["weight"] for r in rows)
            for r in rows:
                r["heaviest"] = r["weight"] == top
            for team in {r["player_team"] for r in rows}:   # lightest priced player on each team (two or more priced)
                mine = [r for r in rows if r["player_team"] == team]
                if len({r["player"] for r in mine}) >= 2:
                    low = min(r["weight"] for r in mine)
                    for r in mine:
                        r["lightest"] = r["weight"] == low and not r["heaviest"]
        out += rows
    left = altlines.CREDITS["left"]
    if live and not backup and not out and (left is None or left < props.MIN_CREDITS):
        return candidates(games, now, taken, ok_time, lo, hi, budget, roster_of=roster_of,
                          _backup="the Odds API reads failed")      # so Kalshi's prices stand in
    print(f"  Big Boys props: read {read} game(s), about {spent} credit(s), {len(out)} prop side(s) in range"
          + (f"; {left} credits left" if left is not None else ""))
    if not out:
        return [], "no player prop on a rostered player was priced in his range today"
    return out, None


# ---- first basket ----------------------------------------------------------------------------------------------
def fb_odds(event_id):
    """First-basket prices for one NBA event: {'url', 'read_at', 'bookmakers'}. 1 credit (none when nothing's posted)."""
    q = urllib.parse.urlencode({"regions": altlines.REGIONS, "markets": FB_MARKET, "oddsFormat": "american",
                                "dateFormat": "iso"})
    url = f"{altlines.API}/sports/{altlines.SPORTS['NBA']}/events/{event_id}/odds?{q}"
    if url not in altlines._cache:
        d = altlines._get(url)
        altlines._cache[url] = {"url": url, "read_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                "bookmakers": d.get("bookmakers") or []}
    return altlines._cache[url]


def fb_quotes(odds, lo, hi):
    """{player: best quote} from every book's first-basket board. Per book the fair chance is the player's implied
    chance over the sum of every listed player's (never above his own implied); bet365/Stake first when in range."""
    by = {}
    for b in odds.get("bookmakers") or []:
        for m in b.get("markets") or []:
            if m.get("key") != FB_MARKET:
                continue
            outs = [o for o in m.get("outcomes") or [] if o.get("price") is not None and (o.get("description") or o.get("name"))]
            if len(outs) < MIN_LISTED:
                continue
            total = sum(implied(o["price"]) for o in outs)
            for o in outs:
                player = o.get("description") or o.get("name")
                imp = implied(o["price"])
                by.setdefault(player, []).append({"price": o["price"], "book": b.get("title"),
                                                  "fair": round(min(imp, imp / total), 4), "listed": len(outs),
                                                  "total": round(total, 3)})
    out = {}
    for player, qs in by.items():
        ok = [q for q in qs if lo <= q["price"] <= hi]
        if not ok:
            continue
        pref = [q for q in ok if props._preferred(q["book"])]
        best = dict(max(pref or ok, key=lambda q: q["price"]))
        best["books_checked"] = [f"{q['book']} (The Odds API)" for q in qs]
        out[player] = best
    return out


def first_basket_candidates(games, now, taken=(), ok_time=None, lo=-175, hi=1000, budget=FB_BUDGET, fetch=None,
                            list_events=None, roster_of=None):
    """His first-basket options today: NBA games soonest first, players he can weigh on an ESPN roster.
    Returns (candidates, note or None). Never raises."""
    ok_time = ok_time or (lambda t: espn.parse_time(t) > now + timedelta(minutes=10))
    pool = sorted([g for g in games if g["league"] == "NBA" and g["event_id"] not in taken and not g.get("historical")
                   and ok_time(g["start"])], key=lambda g: g["start"])
    if not pool:
        return [], "no NBA games left today"
    fetch = fetch or fb_odds
    if list_events is None:
        if not altlines.api_key():
            return [], "no ODDS_API_KEY, so there's no verified first-basket price"
        list_events = altlines.events
    left = altlines.CREDITS["left"]
    if left is not None and left < props.MIN_CREDITS:
        return [], f"{props.PAUSED} ({left} left, {props.MIN_CREDITS} needed)"
    out, read, evs = [], 0, None
    for g in pool:
        if read >= budget:
            break
        try:
            evs = evs if evs is not None else list_events("NBA")
            matchup = f"{g['away']['name']} @ {g['home']['name']}"
            e = altlines.match_event(evs, {"matchup": matchup, "start": g["start"]})
            if not e:
                continue
            odds = fetch(e["id"])
        except Exception as ex:   # one bad read never sinks the card
            print(f"  first-basket read failed for {g['event_id']} ({type(ex).__name__})")
            continue
        read += 1
        ros = players(g, roster_of)
        for player, q in fb_quotes(odds, lo, hi).items():
            who = find(ros, player)
            if not who or not who.get("weight"):
                continue
            school, russian = philly_school(who["college"]), False
            out.append({
                "event_id": g["event_id"], "source": g["source"], "league": "NBA", "league_name": g["league_name"],
                "start": g["start"], "matchup": matchup, "market": "PROP", "side": "yes", "team": None,
                "player": player, "prop": {"market": FB_MARKET, "first_basket": True, "label": "first basket",
                                           "listed": q["listed"], "board_total": q["total"]},
                "pick": f"{player} first basket", "line": None, "open_line": None, "price": q["price"],
                "open_price": None, "implied": round(implied(q["price"]), 4), "fair": q["fair"],
                "raw_move": 0.0, "raw_rec": 0.0, "bucket": odds_bucket(q["price"]),
                "features": {"move": 0.0, "rec": 0.0, "dog": 1.0, "home": 0.0, "over": 0.0,
                             "long": 1.0 if q["price"] >= 300 else 0.0, "heavy": heavy(who["weight"], "NBA"),
                             "philly": 1.0 if school else 0.0, "russian": 0.0},
                "book": q["book"], "source_name": joeyprops.SOURCE, "source_url": odds["url"],
                "fetched_from": odds["url"], "read_at": odds["read_at"], "books_checked": q["books_checked"],
                "bigboy": True, "weight": who["weight"], "player_team": who["team"], "school": school,
                "birthplace": None, "first_basket": True,
            })
    print(f"  Big Boys first basket: read {read} NBA game(s), {len(out)} player(s) priced in range")
    if not out:
        return [], "no first-basket price on a rostered player in his range today"
    return out, None


def first_field_goal(summary):
    """(scorer's name, None) for the game's first made field goal in ESPN's play-by-play, or (None, why)."""
    names = {}
    for team in (summary.get("boxscore") or {}).get("players") or []:
        for grp in team.get("statistics") or []:
            for a in grp.get("athletes") or []:
                ath = a.get("athlete") or {}
                if ath.get("id"):
                    names[str(ath["id"])] = ath.get("displayName")
    for p in summary.get("plays") or []:
        kind = ((p.get("type") or {}).get("text") or "").lower()
        if not p.get("scoringPlay") or "free throw" in kind or (p.get("scoreValue") or 0) < 2:
            continue
        parts = p.get("participants") or []
        aid = str(((parts[0] if parts else {}).get("athlete") or {}).get("id") or "")
        name = names.get(aid)
        if not name:   # fall back on the play text: "<Name> makes ..."
            name = (p.get("text") or "").split(" makes ")[0] or None
        return (name, None) if name else (None, "first field goal has no scorer")
    return None, "no made field goal in the play-by-play"


def settle_first_basket(p, summary):
    off = espn.unsettled(summary)
    if off:
        return off
    played = False
    for team in (summary.get("boxscore") or {}).get("players") or []:
        for grp in team.get("statistics") or []:
            for a in grp.get("athletes") or []:
                if props.same_player((a.get("athlete") or {}).get("displayName"), p["player"]) and \
                        not a.get("didNotPlay") and a.get("stats"):
                    played = True
    if not played:
        return {"status": "void", "detail": f"{p['player']} did not play (void)"}
    scorer, why = first_field_goal(summary)
    if not scorer:
        return {"status": "void", "detail": f"{why} (void)"}
    won = props.same_player(scorer, p["player"])
    return {"status": "final", "outcome": "win" if won else "loss", "detail": f"First basket: {scorer}"}


def first_basket_result(p):
    return settle_first_basket(p, espn.summary("NBA", p["event_id"]))


# ---- the big side (his fallback) -------------------------------------------------------------------------------
def big_sides(cands, games, roster_of=None):
    """Game-line sides (ML or spread) on the team whose heaviest rostered player outweighs the other team's, NBA, NFL
    and NHL only. Each is tagged with both big boys. Never raises."""
    roster_of = roster_of or roster
    by_id = {g["event_id"]: g for g in games}
    out, heaviest = [], {}
    for c in cands:
        g = by_id.get(c["event_id"])
        if not g or g["league"] not in LEAGUES or c["market"] not in ("ML", "SPREAD") or not c.get("team"):
            continue
        if c["event_id"] not in heaviest:
            big = {}
            for side in ("away", "home"):
                ps = [p for p in players(g, roster_of) if p["side"] == side and p.get("weight")]
                big[side] = max(ps, key=lambda p: p["weight"]) if ps else None
            heaviest[c["event_id"]] = big
        big = heaviest[c["event_id"]]
        if not big.get("away") or not big.get("home") or big["away"]["weight"] == big["home"]["weight"]:
            continue
        side = "away" if big["away"]["weight"] > big["home"]["weight"] else "home"
        if not espn_same_team(c["team"], g[side]["name"]):
            continue
        mine, theirs = big[side], big["home" if side == "away" else "away"]
        f = dict(c["features"], heavy=heavy(mine["weight"], g["league"]), philly=0.0, russian=0.0)
        out.append(dict(c, features=f, bigboy=True, big_side={"player": mine["name"], "weight": mine["weight"],
                                                              "vs": theirs["name"], "vs_weight": theirs["weight"]}))
    return out


def espn_same_team(a, b):
    return altlines.same_team(a, b) or (a or "").lower() == (b or "").lower()


def eligible(games, now, taken=(), ok_time=None, roster_of=None):
    """{"philly": names, "russian": names} playing in today's NBA, NFL and NHL games (free ESPN rosters)."""
    ok_time = ok_time or (lambda t: espn.parse_time(t) > now + timedelta(minutes=10))
    out = {"philly": set(), "russian": set()}
    for g in games:
        if g["league"] not in LEAGUES or g["event_id"] in taken or g.get("historical") or not ok_time(g["start"]):
            continue
        for p in players(g, roster_of):
            if philly_school(p["college"]):
                out["philly"].add(p["name"])
            if is_russian(p, g["league"]):
                out["russian"].add(p["name"])
    return out


def special_notes(cands, who):
    """Why a daily special is missing, if it is: nobody eligible plays today, or nobody eligible had a prop priced."""
    notes = []
    for key, flag, what, where in (("philly", "school", "Philly-college grad", "NBA or NFL"),
                                   ("russian", "birthplace", "Russian hockey player", "NHL")):
        if any(c.get(flag) and not c.get("first_basket") for c in cands):
            continue
        names = sorted(who[key])
        if not names:
            notes.append(f"No {what} pick today: none plays in today's {where} games.")
        else:
            shown = ", ".join(names[:4]) + (" and others" if len(names) > 4 else "")
            notes.append(f"No {what} pick today: no prop on {shown} was priced in his range.")
    return notes


def extras(games, now, taken, ok_time, roster_of=None):
    """His props, his first-basket options, and why any daily special is missing. Returns (candidates, drops, note)."""
    cands, note = candidates(games, now, taken, ok_time, roster_of=roster_of)
    fb, fb_note = first_basket_candidates(games, now, taken, ok_time, roster_of=roster_of)
    notes = [f"No props today: {note}." if note and not cands else None,
             f"No first-basket pick today: {fb_note}." if fb_note else None]
    notes += special_notes(cands, eligible(games, now, taken, ok_time, roster_of))
    return cands + fb, {}, " ".join(n for n in notes if n)
