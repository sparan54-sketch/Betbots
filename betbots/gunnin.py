"""Gunnin' and Gunnin' Bot's board (see ODDS_POLICY.md).

Every pick is +250 or longer (up to +2500), and every card has at least one pick at +500 or longer: the High Noon
shot. His plays come from four places:

  1. The free board: moneylines, spreads and totals priced +250 or longer (mostly big-underdog moneylines), read and
     verified exactly like every other bot's.
  2. Tennis, which he likes: match winners from every tennis tournament The Odds API has open (1 credit per
     tournament), read first. Graded from ESPN's ATP/WTA scoreboards. Tennis gets a small ranking nudge on his card,
     never a quota: he bets whatever sport looks best.
  3. Alt lines: alternate point spreads at +250 or longer (1 credit per game), read on the games with the loudest
     story (the longest win or losing streak). Graded like any spread.
  4. Longshot player props: NHL anytime goal scorer and NFL anytime touchdown (1 credit per game). These are one-way
     ("Yes" only) markets: with no "No" price at the same book, the fair chance is the median book's implied chance
     less an assumed 8% margin, and never better than the chosen price's own implied chance. Graded from ESPN's box score (goals; rushing, receiving, return and defensive
     touchdowns). A player who isn't in the box score voids the pick.

The stories he bets (features his brain weighs and learns from):
  due      the team he's backing is on a losing streak of 3+ (ESPN standings)
  hot      the team he's backing is on a winning streak of 3+ (ESPN standings)
  obvious  65%+ of the money is on the other side (Action Network), or the favorite looks like a lock (no-vig 85%+)

Credits: at most CREDIT_BUDGET a day, tennis first, then alt lines, then props, soonest games first. Below MIN_CREDITS
left, or with no ODDS_API_KEY, he plays the free board only and the note says why. The key is sent in a header only.
"""
import urllib.parse
from datetime import datetime, timedelta, timezone

from . import altlines, espn, joeyprops, props, kalshiprops
from .odds import implied, in_range, no_vig, odds_bucket

LO, HI = 250, 2500
HIGH_NOON = 500          # one pick a day at +500 or longer
SOURCE = "The Odds API"
CREDIT_BUDGET = 6        # most Odds API credits his reads spend in a day
TENNIS_MAX = 3           # tournaments read in a day (1 credit each)
ALT_READS = 2            # games read for alt spreads (1 credit each)
MIN_CREDITS = props.MIN_CREDITS
ONE_WAY_MARGIN = 0.08    # assumed book margin on Yes-only props

STREAK_LEAGUES = ("NBA", "NHL", "NFL", "WNBA", "MLB")   # ESPN standings carry a streak for these
STANDINGS = "https://site.api.espn.com/apis/v2/sports/{path}/standings"
_streaks = {}


# ---- the stories -----------------------------------------------------------------------------------------------
def parse_streak(s):
    """'W4' -> 4, 'L3' -> -3, anything else -> 0."""
    s = (s or "").strip().upper()
    if len(s) >= 2 and s[0] in "WL" and s[1:].isdigit():
        return int(s[1:]) * (1 if s[0] == "W" else -1)
    return 0


def streaks(league):
    """{team display name: streak} from ESPN's standings (+ wins, - losses). Empty when unavailable."""
    if league not in _streaks:
        out = {}
        if league in STREAK_LEAGUES:
            try:
                d = espn.get_json(STANDINGS.format(path=espn.LEAGUES[league][1]))
                stack = [d]
                while stack:
                    n = stack.pop()
                    for e in (n.get("standings") or {}).get("entries") or []:
                        st = {x.get("name"): x.get("displayValue") for x in e.get("stats") or []}
                        name = (e.get("team") or {}).get("displayName")
                        if name:
                            out[name] = parse_streak(st.get("streak"))
                    stack += n.get("children") or []
            except Exception as ex:  # no standings, no streak stories: never sinks the card
                print(f"  Gunnin' streaks unavailable for {league} ({type(ex).__name__})")
        _streaks[league] = out
    return _streaks[league]


def _scale(n):
    return round(max(0.0, min(1.0, (n - 2) / 3)), 3)   # 3 straight -> .33, 4 -> .67, 5+ -> 1


def other_money(c):
    p = c.get("public") or {}
    if (p.get("other") or {}).get("money") is not None:
        return p["other"]["money"]
    if c.get("market") == "SPREAD" and p.get("money") is not None:
        return 100 - p["money"]
    return None


def narrate(c, streak_of=None):
    """The candidate with his story features (due, hot, obvious) and a `story` dict saying why."""
    streak_of = streak_of or streaks
    f = {**c["features"], "due": 0.0, "hot": 0.0, "obvious": 0.0, "tennis": 1.0 if c.get("league") == "TENNIS" else 0.0}
    story = {}
    if c.get("market") in ("ML", "SPREAD") and c.get("team") and c.get("league") in STREAK_LEAGUES:
        n = streak_of(c["league"]).get(c["team"])
        if n is not None and n <= -3:
            f["due"], story["due"] = _scale(-n), -n
        elif n is not None and n >= 3:
            f["hot"], story["hot"] = _scale(n), n
    m = other_money(c) if c.get("market") in ("ML", "SPREAD") else None
    if m is not None and m >= 65:
        f["obvious"], story["obvious"] = round(min(1.0, (m - 55) / 30), 3), {"money": m}
    elif c.get("market") == "ML" and c.get("side") != "draw" and c.get("fair") is not None and c["fair"] <= 0.15:
        f["obvious"], story["obvious"] = 0.35, {"favorite": round(1 - c["fair"], 3)}
    return {**c, "features": f, "story": story}


# ---- Odds API reads (shared credit counter with Joey's and Kok's reads) ------------------------------------------
def _read(url):
    if url not in altlines._cache:
        d = altlines._get(url)
        altlines._cache[url] = {"url": url, "read_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                "data": d}
    return altlines._cache[url]


def tennis_sports():
    """Tennis tournaments The Odds API has open right now (this list costs no credits)."""
    d = altlines._get(f"{altlines.API}/sports")
    return [s for s in d if s.get("group") == "Tennis" and s.get("active")]


def tennis_odds(key):
    q = urllib.parse.urlencode({"regions": altlines.REGIONS, "markets": "h2h", "oddsFormat": "american",
                                "dateFormat": "iso"})
    return _read(f"{altlines.API}/sports/{key}/odds?{q}")


def event_odds(league, event_id, market):
    q = urllib.parse.urlencode({"regions": altlines.REGIONS, "markets": market, "oddsFormat": "american",
                                "dateFormat": "iso"})
    return _read(f"{altlines.API}/sports/{altlines.SPORTS[league]}/events/{event_id}/odds?{q}")


def _books(bookmakers, market):
    for bm in bookmakers or []:
        for m in bm.get("markets") or []:
            if m.get("key") == market:
                yield bm.get("title") or bm.get("key") or "", m.get("outcomes") or []


def _pick_book(prices, lo, hi):
    """(book, price): bet365/Stake if either is in range, else the best price in range. None if none is."""
    ok = {b: p for b, p in prices.items() if in_range(p, lo, hi)}
    if not ok:
        return None
    pref = {b: p for b, p in ok.items() if altlines._preferred(b)}
    pool = pref or ok
    b = max(pool, key=lambda b: (pool[b], b))
    return b, pool[b]


def _base(**kw):
    """A candidate row with every field the ledger records."""
    row = {"open_line": None, "open_price": None, "raw_move": 0.0, "raw_rec": 0.0, "source_name": SOURCE}
    row.update(kw)
    row["implied"] = round(implied(row["price"]), 4)
    row["bucket"] = odds_bucket(row["price"])
    row["fetched_from"] = row["source_url"]
    return row


def _features(price, side="", tennis=False):
    return {"move": 0.0, "rec": 0.0, "dog": 1.0 if price > 0 else 0.0,
            "home": 1.0 if side == "home" else -1.0 if side == "away" else 0.0,
            "over": 1.0 if side == "over" else 0.0, "long": 1.0 if price >= 300 else 0.0, "sharp": 0.0,
            "tennis": 1.0 if tennis else 0.0}


# ---- tennis -------------------------------------------------------------------------------------------------------
def tennis_candidates(sport, read, ok_time, lo=LO, hi=HI):
    """Match-winner sides in range from one tournament's read. sport is The Odds API's sports entry."""
    out, tour = [], "wta" if "_wta_" in sport["key"] else "atp"
    for e in read["data"] or []:
        try:
            if not ok_time(e["commence_time"]):
                continue
        except (KeyError, ValueError):
            continue
        p1, p2 = e.get("home_team"), e.get("away_team")
        prices = {p1: {}, p2: {}}
        pair = {}
        for book, outs in _books(e.get("bookmakers"), "h2h"):
            got = {o.get("name"): int(round(o["price"])) for o in outs if o.get("price") is not None}
            if p1 in got and p2 in got:
                pair[book] = got
                for name in (p1, p2):
                    prices[name][book] = got[name]
        for side, me, opp in (("home", p1, p2), ("away", p2, p1)):
            pick = _pick_book(prices[me], lo, hi)
            if not pick:
                continue
            book, price = pick
            fair = no_vig([price, pair[book][opp]])[0]
            out.append(_base(
                event_id=f"tennis-{e['id']}", source="tennis", league="TENNIS", tour=tour,
                league_name=sport.get("title") or "Tennis", start=e["commence_time"],
                matchup=f"{p2} vs {p1}", market="ML", side=side, team=me, pick=f"{me} ML", line=None,
                price=price, fair=round(fair, 4), competitors=[p2, p1], features=_features(price, tennis=True),
                book=book, source_url=read["url"], read_at=read["read_at"],
                books_checked=sorted(f"{b} ({SOURCE})" for b in prices[me])))
    return out


def tennis_result(p):
    """Grade a tennis match winner from ESPN's scoreboard. Walkovers, retirements before a ball and cancellations
    void; a match not found yet stays pending."""
    start = espn.parse_time(p["start"])
    a, b = p["competitors"]
    for tour in (p.get("tour") or "atp", "wta" if p.get("tour") != "wta" else "atp"):
        for d in sorted({(start + timedelta(days=k)).strftime("%Y%m%d") for k in (-1, 0, 1)}):
            sb = espn.get_json(f"{espn.BASE}/tennis/{tour}/scoreboard?dates={d}")
            for ev in sb.get("events") or []:
                for grp in ev.get("groupings") or []:
                    for c in grp.get("competitions") or []:
                        r = settle_tennis(p, c, a, b)
                        if r:
                            return r
    return {"status": "pending", "detail": "match not on ESPN's scoreboard yet"}


def settle_tennis(p, comp, a, b):
    names = [(x.get("athlete") or {}).get("displayName") for x in comp.get("competitors") or []]
    if not (any(props.same_player(n, a) for n in names) and any(props.same_player(n, b) for n in names)):
        return None
    st = (comp.get("status") or {}).get("type") or {}
    name = st.get("name", "")
    text = " ".join([st.get("detail") or "", st.get("description") or ""] +
                    [n.get("text") or "" for n in comp.get("notes") or []]).lower()
    # Not CALLED_OFF: a suspended tennis match often resumes, so it stays pending.
    if any(k in name for k in espn.NEVER_PLAYED) or "walkover" in text or "w/o" in text:
        return {"status": "void", "detail": name or "walkover"}
    if not st.get("completed"):
        return {"status": "pending", "detail": name}
    win = next(((x.get("athlete") or {}).get("displayName") for x in comp["competitors"] if x.get("winner")), None)
    if not win:
        return {"status": "pending", "detail": "no winner marked yet"}
    return {"status": "final", "outcome": "win" if props.same_player(win, p["team"]) else "loss",
            "detail": f"{win} won"}


# ---- alt spreads --------------------------------------------------------------------------------------------------
def alt_candidates(game, read, lo=LO, hi=HI, per_team=3):
    """Alternate spreads at +250..+2500 for both teams, from one read. For each team, the alt lines closest to the
    main line that reach +250 (up to per_team of them). Fair chance from the same book's other side of that line."""
    rows = {}
    for book, outs in _books(read["data"].get("bookmakers"), "alternate_spreads"):
        for o in outs:
            if o.get("point") is None or o.get("price") is None:
                continue
            rows.setdefault(book, []).append((o.get("name"), float(o["point"]), int(round(o["price"]))))
    out, mk = [], game.get("markets") or {}
    for side in ("home", "away"):
        team = game[side]["name"]
        main = (mk.get(("SPREAD", side)) or {}).get("line")
        by_pt = {}
        for book, outs in rows.items():
            for name, pt, price in outs:
                if altlines.same_team(name, team):
                    by_pt.setdefault(pt, {})[book] = price
        pts = sorted((pt for pt in by_pt if main is None or pt != main),
                     key=lambda pt: abs(pt - (main if main is not None else 0.0)))
        for pt in pts:
            pick = _pick_book(by_pt[pt], lo, hi)
            if not pick:
                continue
            book, price = pick
            opp = next((pr for name, q, pr in rows[book] if not altlines.same_team(name, team) and q == -pt), None)
            if opp is None:
                continue
            fair = no_vig([price, opp])[0]
            out.append(_base(
                event_id=game["event_id"], source=game["source"], league=game["league"],
                league_name=game["league_name"], start=game["start"],
                matchup=f"{game['away']['name']} @ {game['home']['name']}", market="SPREAD", side=side, team=team,
                pick=f"{team} {pt:+g}", line=pt, price=price, fair=round(fair, 4), alt_line=True,
                features=_features(price, side), book=book, source_url=read["url"], read_at=read["read_at"],
                books_checked=sorted(f"{b} ({SOURCE})" for b in by_pt[pt])))
            if sum(1 for r in out if r["team"] == team) >= per_team:
                break
    return out


# ---- longshot props ---------------------------------------------------------------------------------------------
# league -> (Odds API market, label, ESPN stat)
PROP_MARKETS = {"NHL": ("player_goal_scorer_anytime", "anytime goal", "G"),
                "NFL": ("player_anytime_td", "anytime touchdown", "TD")}


def prop_candidates(game, read, lo=LO, hi=HI):
    league = game["league"]
    market, label, stat = PROP_MARKETS[league]
    yes, no = {}, {}
    for book, outs in _books(read["data"].get("bookmakers"), market):
        for o in outs:
            name, player, price = (o.get("name") or "").lower(), o.get("description"), o.get("price")
            if not player or price is None or name not in ("yes", "no", "over"):
                continue
            price = int(round(price))
            if -100 < price < 100:
                continue
            (no if name == "no" else yes).setdefault(player, {})[book] = price
    out = []
    for player, books in yes.items():
        pick = _pick_book(books, lo, hi)
        if not pick:
            continue
        book, price = pick
        if book in no.get(player, {}):
            fair, how = no_vig([price, no[player][book]])[0], "two-way"
        else:
            # consensus (median book) less an assumed margin, and never better than the price's own implied chance:
            # one book's outlier price can't manufacture an edge on a Yes-only market
            imps = sorted(implied(p) for p in books.values())
            med = imps[len(imps) // 2] if len(imps) % 2 else (imps[len(imps) // 2 - 1] + imps[len(imps) // 2]) / 2
            fair, how = min(med * (1 - ONE_WAY_MARGIN), implied(price)), "one-way"
        out.append(_base(
            event_id=game["event_id"], source=game["source"], league=league, league_name=game["league_name"],
            start=game["start"], matchup=f"{game['away']['name']} @ {game['home']['name']}", market="PROP",
            side="over", team=None, player=player, line=0.5,
            prop={"market": market, "group": None, "stat": stat, "label": label, "anytime": True, "fair_from": how},
            pick=f"{player} {label}", price=price, fair=round(fair, 4), features=_features(price),
            book=book, source_url=read["url"], read_at=read["read_at"],
            books_checked=sorted(f"{b} ({SOURCE})" for b in books)))
    return out


def kalshi_props(games, taken, ok_time, lo=LO, hi=HI):
    """His anytime goal and touchdown props from Kalshi's player contracts, for a day The Odds API can't be read."""
    out = []
    for g in sorted([g for g in games if g["league"] in PROP_MARKETS and g["event_id"] not in taken
                     and not g.get("historical") and ok_time(g["start"])], key=lambda g: g["start"]):
        odds = kalshiprops.event_odds(g)
        if not odds:
            continue
        for r in prop_candidates(g, {"data": odds, "url": odds["url"], "read_at": odds["read_at"]}, lo, hi):
            r["source_name"] = kalshiprops.SOURCE
            r["fetched_from"] = odds["fetched_from"]
            r["books_checked"] = [x.replace(f"({SOURCE})", f"({kalshiprops.SOURCE})") for x in r["books_checked"]]
            out.append(r)
    return out


def box_tds(summary, player):
    """(touchdowns scored, None) for an NFL player: rushing, receiving, returns and defense (not passing)."""
    seen, tds = False, 0.0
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
                if grp.get("name") != "passing" and "TD" in labels and len(stats) > labels.index("TD"):
                    try:
                        tds += float(stats[labels.index("TD")])
                    except ValueError:
                        pass
    return (tds, None) if seen else (None, f"{player} did not play")


def settle_anytime(p, summary):
    off = espn.unsettled(summary)
    if off:
        return off
    if p["league"] == "NFL":
        val, why = box_tds(summary, p["player"])
    else:
        val, why = joeyprops.box_stat(summary, p["player"], None, p["prop"]["stat"])
    if val is None:
        return {"status": "void", "detail": f"{why} (void)"}
    unit = "touchdown" if p["league"] == "NFL" else "goal"
    return {"status": "final", "outcome": "win" if val >= 1 else "loss",
            "detail": f"{p['player']}: {val:g} {unit}{'' if val == 1 else 's'}"}


def anytime_result(p):
    return settle_anytime(p, espn.summary(p["league"], p["event_id"]))


# ---- the day's reads --------------------------------------------------------------------------------------------
def extras(games, now, taken=(), ok_time=None, lo=LO, hi=HI, budget=CREDIT_BUDGET, api=None):
    """Tennis, alt lines and longshot props for the day, inside his range. Returns (candidates, drops, note or None).
    `api` swaps the reads for tests: an object with tennis_sports(), tennis_odds(key), events(league),
    event_odds(league, id, market). Never raises."""
    ok_time = ok_time or (lambda t: espn.parse_time(t) > now + timedelta(minutes=10))
    live = api is None
    if live:
        why = None
        if not altlines.api_key():
            why = "No tennis, alt lines or props today: no ODDS_API_KEY, so there's no verified price"
        elif altlines.CREDITS["left"] is not None and altlines.CREDITS["left"] < MIN_CREDITS:
            why = f"No tennis or alt lines today: out of Odds API credits ({altlines.CREDITS['left']} left)"
        if why:
            got = kalshi_props(games, taken, ok_time, lo, hi)
            print(f"  Gunnin' extras: Odds API off; {len(got)} anytime prop side(s) in range from Kalshi")
            return got, {}, why + (". His anytime props come from Kalshi instead." if got else ".")
        api = _LiveApi()
    out, drops, notes, spent = [], {}, [], 0

    def charge(fn, *a):
        nonlocal spent
        used0 = altlines.CREDITS["used"]
        r = fn(*a)
        spent += (altlines.CREDITS["used"] - used0) if live else 1
        return r

    # 1. tennis, his favorite
    try:
        sports = api.tennis_sports()
    except Exception as ex:
        print(f"  Gunnin' tennis list unavailable ({type(ex).__name__})")
        sports = []
    if not sports:
        notes.append("No tennis on the board today (no tournament open), so no tennis picks")
    for s in sports[:TENNIS_MAX]:
        if spent + 1 > budget:
            break
        try:
            out += tennis_candidates(s, charge(api.tennis_odds, s["key"]), ok_time, lo, hi)
        except Exception as ex:
            print(f"  Gunnin' tennis read failed for {s.get('key')} ({type(ex).__name__})")
    pool = sorted([g for g in games if g["event_id"] not in taken and not g.get("historical")
                   and ok_time(g["start"])], key=lambda g: g["start"])
    evs = {}

    def event_for(g):
        lg = g["league"]
        if lg not in evs:
            evs[lg] = api.events(lg)
        return altlines.match_event(evs[lg], {"matchup": f"{g['away']['name']} @ {g['home']['name']}",
                                              "start": g["start"]})

    # 2. alt spreads on the games with the loudest story (longest streak on either side)
    def loud(g):
        s = streaks(g["league"]) if g["league"] in STREAK_LEAGUES else {}
        return -max(abs(s.get(g["home"]["name"], 0)), abs(s.get(g["away"]["name"], 0)))
    alt_pool = sorted([g for g in pool if g["league"] in altlines.SPORTS and ("SPREAD", "home") in (g.get("markets") or {})],
                      key=lambda g: (loud(g), g["start"]))
    for g in alt_pool[:ALT_READS]:
        if spent + 1 > budget:
            break
        try:
            e = event_for(g)
            if e:
                out += alt_candidates(g, charge(api.event_odds, g["league"], e["id"], "alternate_spreads"), lo, hi)
        except Exception as ex:
            print(f"  Gunnin' alt read failed for {g['event_id']} ({type(ex).__name__})")
    # 3. longshot props with what's left
    for g in [g for g in pool if g["league"] in PROP_MARKETS]:
        if spent + 1 > budget:
            break
        try:
            e = event_for(g)
            if e:
                out += prop_candidates(g, charge(api.event_odds, g["league"], e["id"], PROP_MARKETS[g["league"]][0]),
                                       lo, hi)
        except Exception as ex:
            print(f"  Gunnin' prop read failed for {g['event_id']} ({type(ex).__name__})")
    left = altlines.CREDITS["left"]
    if live and not any(r["market"] == "PROP" for r in out) and (left is None or left < MIN_CREDITS):
        out += kalshi_props(games, taken, ok_time, lo, hi)     # the Odds API reads failed or ran dry: Kalshi's instead
    out = [r for r in out if r["event_id"] not in taken]
    kinds = {"tennis": sum(r["league"] == "TENNIS" for r in out), "alt": sum(bool(r.get("alt_line")) for r in out),
             "props": sum(r["market"] == "PROP" for r in out)}
    print(f"  Gunnin' extras: {kinds['tennis']} tennis, {kinds['alt']} alt-line and {kinds['props']} prop side(s) in "
          f"range, about {spent} credit(s)")
    return out, drops, (". ".join(notes) + ".") if notes else None


class _LiveApi:
    tennis_sports = staticmethod(tennis_sports)
    tennis_odds = staticmethod(tennis_odds)
    events = staticmethod(altlines.events)
    event_odds = staticmethod(event_odds)
