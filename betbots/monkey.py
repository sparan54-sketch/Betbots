"""Give Me Monkey Bot: the security guard who took over the condemned LAN Party (see personas.GiveMeMonkey).

His orders, in short:
  1. CS2 only when it's tier-1 quality (the big international events: IEM, BLAST, ESL Pro League, PGL, the Majors...).
  2. Soccer only in seven leagues: Premier League, La Liga, Ligue 1, MLS, Champions League, Serie A, Bundesliga.
     Every other league is out, and so is all international soccer (national teams).
  3. Nothing longer than +400 (his own ceiling, inside the house's -175 to +1000).
  4. Back-to-backs in the NBA and NHL: he tags every team playing the night after a game, tracks how those teams do
     (straight up and against the spread) and leans on what the trend says.
  5. The Score Sheet: he projects the score of every NFL, NBA, NHL and MLB game on the slate, and his Lock of the day
     is the side his projection has covering its line by the most.

Score projections: each team's points scored and allowed per game this season (ESPN standings), shrunk toward the
league average early in the season, combined multiplicatively (offense x opponent's defense / league average), plus
home edge, minus a fatigue penalty for a team on a back-to-back. Sports score on different scales, so "covering by
the most" is measured as a chance: his projected margin over the line, in each sport's typical final-margin spread
(SD below), gives the chance it covers; the Lock is the side where that chance beats the price's own no-vig chance by
the most. (A raw +1.5 hockey puck line would otherwise "cover" every coin-flip game by a goal and a half.)
"""
import math
import re
from datetime import timedelta

from . import espn

BIG4 = ("NFL", "NBA", "NHL", "MLB")
B2B_LEAGUES = ("NBA", "NHL")
MAX_PRICE = 400
SD = {"NFL": 13.5, "NBA": 12.0, "NHL": 2.4, "MLB": 4.3}          # spread of final margins
SD_TOTAL = {"NFL": 13.0, "NBA": 18.0, "NHL": 2.2, "MLB": 4.4}    # spread of final totals around the projection
HFA = {"NFL": 1.5, "NBA": 2.4, "NHL": 0.2, "MLB": 0.15}           # home edge in points / goals / runs
SHRINK = {"NFL": 4, "NBA": 10, "NHL": 12, "MLB": 25}             # games of league-average history each team starts with
B2B_PENALTY = {"NBA": 1.8, "NHL": 0.18}                          # margin lost by the team on the second night
STANDINGS = "https://site.api.espn.com/apis/v2/sports/{path}/standings"

SOCCER_LEAGUES = {"EPL", "LALIGA", "LIGUE1", "MLS", "UCL", "SERIEA", "BUNDESLIGA"}   # the only soccer he bets
INTL_WORDS = re.compile(r"world cup|qualif|nations league|friendl|euro 20|copa am|african cup|afcon|gold cup|"
                        r"international|fifa", re.I)
TIER1 = re.compile(r"\b(IEM|Intel Extreme Masters|BLAST|ESL Pro League|PGL|Major|Perfect World|StarLadder|FISSURE|"
                   r"Thunderpick World Championship|BetBoom Dacha|Esports World Cup)\b", re.I)
NOT_TIER1 = re.compile(r"challenger|qualif|conference|academy|division|regional|open cup|closed|league season \d+: "
                       r"(europe|north america|south america|asia)", re.I)


# ---- what he will and won't bet ------------------------------------------------------------------------------
def tier1_cs2(c):
    tour = (c.get("league_name") or "").replace("CS2 - ", "")
    return bool(TIER1.search(tour)) and not NOT_TIER1.search(tour)


def banned_soccer(c, family=None):
    """True for any soccer he may not bet: a league outside his seven, or a national-team competition."""
    lg = c.get("league") or ""
    if family == "soccer" or lg in SOCCER_LEAGUES:
        return lg not in SOCCER_LEAGUES or bool(INTL_WORDS.search(c.get("league_name") or ""))
    return False


def allowed(c, families):
    if c["price"] > MAX_PRICE:
        return False
    if c.get("league") == "CS2":
        return tier1_cs2(c)
    return not banned_soccer(c, families.get(c["event_id"]))


# ---- team strength from points for / against -------------------------------------------------------------------
_ratings = {}


def ratings(league, fetch=None):
    """{team_id: (scored per game, allowed per game, games)}, league average per team-game. Cached per run."""
    if league in _ratings:
        return _ratings[league]
    fetch = fetch or espn.get_json
    path = espn.LEAGUES[league][1]
    out, tot, gp_all = {}, 0.0, 0
    try:
        d = fetch(STANDINGS.format(path=path))
        ents = [e for c in d.get("children") or [] for e in c["standings"]["entries"]] or \
               (d.get("standings") or {}).get("entries", [])
        for e in ents:
            st = {s.get("name"): s.get("value") for s in e.get("stats", [])}
            gp = st.get("gamesPlayed") or sum(st.get(k) or 0 for k in ("wins", "losses", "ties", "otLosses"))
            if not gp or st.get("pointsFor") is None:
                continue
            out[str(e["team"]["id"])] = (st["pointsFor"] / gp, st["pointsAgainst"] / gp, int(gp))
            tot += st["pointsFor"]
            gp_all += gp
    except Exception as ex:   # no standings: no projections for this league today
        print(f"  Give Me Monkey: no {league} standings ({type(ex).__name__})")
    avg = tot / gp_all if gp_all else None
    _ratings[league] = (out, avg)
    return out, avg


def back_to_backs(games, fetch=None):
    """{event_id: {"home": bool, "away": bool}} for NBA and NHL games: True when that team also played the previous
    calendar day (Eastern time)."""
    fetch = fetch or espn.scoreboard
    played, out = {}, {}
    for g in games:
        if g["league"] not in B2B_LEAGUES:
            continue
        day = espn.parse_time(g["start"]).astimezone(espn_et()).date()
        prev = (day - timedelta(days=1)).strftime("%Y%m%d")
        key = (g["league"], prev)
        if key not in played:
            ids = set()
            try:
                for ev in fetch(g["league"], prev).get("events", []):
                    for c in ev["competitions"][0]["competitors"]:
                        ids.add(str(c["team"]["id"]))
            except Exception as ex:
                print(f"  Give Me Monkey: no {g['league']} scoreboard for {prev} ({type(ex).__name__})")
            played[key] = ids
        out[g["event_id"]] = {s: str(g[s]["id"]) in played[key] for s in ("home", "away")}
    return out


def espn_et():
    from zoneinfo import ZoneInfo
    return ZoneInfo("America/New_York")


def project(game, tired=None, fetch=None):
    """Projected final score {"home": x, "away": y}, or None without standings for both teams."""
    lg = game["league"]
    teams, avg = ratings(lg, fetch)
    h, a = teams.get(str(game["home"]["id"])), teams.get(str(game["away"]["id"]))
    if not (h and a and avg):
        return None
    k = SHRINK[lg]
    shrink = lambda x, gp: (x * gp + avg * k) / (gp + k)
    h_off, h_def, a_off, a_def = shrink(h[0], h[2]), shrink(h[1], h[2]), shrink(a[0], a[2]), shrink(a[1], a[2])
    home = h_off * a_def / avg + HFA[lg] / 2
    away = a_off * h_def / avg - HFA[lg] / 2
    pen = B2B_PENALTY.get(lg, 0.0)
    for side, tired_ in (tired or {}).items():
        if tired_:   # two thirds off his own score, a third onto the rested opponent's
            if side == "home":
                home, away = home - pen * 2 / 3, away + pen / 3
            else:
                away, home = away - pen * 2 / 3, home + pen / 3
    return {"home": round(home, 1), "away": round(away, 1)}


def _phi(z):
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def edge(c, proj):
    """(z, cover) for one candidate given the projected score: z is the projected edge in units of the sport's typical
    margin (or total); cover is the projected margin over the line in points (spreads and totals) or None."""
    lg = c["league"]
    if c["market"] == "TOTAL":
        diff = proj["home"] + proj["away"] - c["line"]
        cover = diff if c["side"] == "over" else -diff
        return cover / SD_TOTAL[lg], round(cover, 1)
    if c["side"] not in ("home", "away"):
        return 0.0, None
    me, opp = proj[c["side"]], proj["away" if c["side"] == "home" else "home"]
    if c["market"] == "SPREAD":
        cover = me - opp + c["line"]
        return cover / SD[lg], round(cover, 1)
    p_win = _phi((me - opp) / SD[lg])                       # moneyline: his win chance vs the market's
    return max(-1.0, min(1.0, (p_win - c["fair"]) * 3)), None


def annotate(cands, games, fetch_standings=None, fetch_board=None):
    """Tag each candidate with his projection and rest read; return (candidates, score sheet, b2b map).
    Features added: proj (projected edge, -1..1) and rest (+1 backing a rested team against a back-to-back team,
    -1 backing the back-to-back team, 0 otherwise)."""
    by_id = {g["event_id"]: g for g in games}
    tired = back_to_backs(games, fetch_board)
    sheet, projs = [], {}
    for g in games:
        if g["league"] not in BIG4:
            continue
        p = project(g, tired.get(g["event_id"]), fetch_standings)
        if not p:
            continue
        projs[g["event_id"]] = p
        mk = g.get("markets") or {}
        sp = mk.get(("SPREAD", "home")) or {}
        tot = mk.get(("TOTAL", "over")) or {}
        sheet.append({"event_id": g["event_id"], "league": g["league"], "start": g["start"],
                      "away": g["away"]["name"], "home": g["home"]["name"], "proj": p,
                      "home_line": sp.get("line"), "total": tot.get("line"),
                      "b2b": [g[s]["name"] for s, t in (tired.get(g["event_id"]) or {}).items() if t]})
    out = []
    for c in cands:
        c = dict(c, monkey=True, features=dict(c["features"]))
        g = by_id.get(c["event_id"])
        t = tired.get(c["event_id"]) or {}
        rest = 0.0
        if c["side"] in ("home", "away") and t:
            me, opp = t.get(c["side"]), t.get("away" if c["side"] == "home" else "home")
            rest = 1.0 if (opp and not me) else (-1.0 if (me and not opp) else 0.0)
        if t and any(t.values()) and g:
            c["b2b"] = {"tired": [g[s]["name"] for s, v in t.items() if v], "rest": rest}
        c["features"]["rest"] = rest
        p = projs.get(c["event_id"])
        if p:
            z, cover = edge(c, p)
            c["features"]["proj"] = round(max(-1.0, min(1.0, z)), 4)
            c["projection"] = {"home": p["home"], "away": p["away"], "z": round(z, 3), "cover": cover}
            if c["market"] == "SPREAD":   # chance his projection gives it to cover, and how far past the price that is
                pc = _phi(z)
                c["projection"].update(cover_prob=round(pc, 3), lock_edge=round(pc - c["fair"], 4))
        else:
            c["features"]["proj"] = 0.0
        out.append(c)
    for row in sheet:   # his best side in each game, for the Score Sheet
        mine = [c for c in out if c["event_id"] == row["event_id"] and c.get("projection") and
                c["market"] == "SPREAD"]
        if mine:
            best = max(mine, key=lambda c: c["projection"]["lock_edge"])
            row["best"] = {"pick": best["pick"], "price": best["price"], "cover": best["projection"]["cover"],
                           "z": best["projection"]["z"], "cover_prob": best["projection"]["cover_prob"],
                           "edge": best["projection"]["lock_edge"]}
    sheet.sort(key=lambda r: -(r.get("best") or {}).get("edge", -9))
    return out, sheet, tired


# ---- the back-to-back tracker ----------------------------------------------------------------------------------
def track_b2b(st, games, tired, label):
    """Log every NBA and NHL game on the slate with a team on the second night of a back-to-back."""
    log = st.setdefault("b2b", [])
    seen = {e["event_id"] for e in log}
    for g in games:
        t = tired.get(g["event_id"]) or {}
        if not any(t.values()) or g["event_id"] in seen:
            continue
        sp = (g.get("markets") or {})
        log.append({"date": label, "league": g["league"], "event_id": g["event_id"], "start": g["start"],
                    "matchup": f"{g['away']['name']} @ {g['home']['name']}",
                    "tired": [s for s in ("home", "away") if t.get(s)],
                    "teams": {s: g[s]["name"] for s in ("home", "away")},
                    "home_line": (sp.get(("SPREAD", "home")) or {}).get("line"), "result": None})
    st["b2b"] = log[-600:]


def settle_b2b(st, now, result=None):
    """Fill in finals for tracked back-to-back games. Returns how many settled."""
    result = result or espn.result
    n = 0
    for e in st.get("b2b", []):
        if e["result"] is not None or now < espn.parse_time(e["start"]) + timedelta(hours=3):
            continue
        try:
            r = result(e["league"], e["event_id"])
        except Exception:
            continue
        if r["status"] == "void" or (r["status"] != "final" and now > espn.parse_time(e["start"]) + timedelta(days=4)):
            e["result"] = "void"
        elif r["status"] == "final":
            e["result"] = {"home": r["home"], "away": r["away"]}
            n += 1
    return n


def b2b_trend(st, league=None):
    """How teams on the second night have done: straight up and against the spread (only games with one tired team)."""
    su = [0, 0]
    ats = [0, 0, 0]
    for e in st.get("b2b", []):
        if not isinstance(e.get("result"), dict) or len(e["tired"]) != 1 or (league and e["league"] != league):
            continue
        side = e["tired"][0]
        opp = "away" if side == "home" else "home"
        margin = e["result"][side] - e["result"][opp]
        su[0 if margin > 0 else 1] += 1
        if e.get("home_line") is not None:
            line = e["home_line"] if side == "home" else -e["home_line"]
            m = margin + line
            ats[0 if m > 0 else (1 if m < 0 else 2)] += 1
    return {"su": su, "ats": ats}
