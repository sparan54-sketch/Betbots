"""ESPN public scoreboard/summary feed: schedules, DraftKings lines (open + current), final scores.

No API key needed. Odds come from the `odds` block on the scoreboard (upcoming games) or the
`pickcenter` block on the game summary (any game, including finished ones, used for backtests).
"""
import json
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from .odds import parse_american, parse_line

BASE = "https://site.api.espn.com/apis/site/v2/sports"
UA = "betbots/1.0 (+github actions)"

# key: (display name, ESPN path, family, extra query params)
LEAGUES = {
    "NFL": ("NFL", "football/nfl", "football", {}),
    "NCAAF": ("College Football", "football/college-football", "football", {"groups": "80"}),
    "NBA": ("NBA", "basketball/nba", "basketball", {}),
    "WNBA": ("WNBA", "basketball/wnba", "basketball", {}),
    "NCAAB": ("College Basketball", "basketball/mens-college-basketball", "cbb", {"groups": "50"}),
    "NCAAW": ("Women's College Basketball", "basketball/womens-college-basketball", "cbb", {"groups": "50"}),
    "NHL": ("NHL", "hockey/nhl", "hockey", {}),
    "MLB": ("MLB", "baseball/mlb", "baseball", {}),
    "EPL": ("Premier League", "soccer/eng.1", "soccer", {}),
    "LALIGA": ("La Liga", "soccer/esp.1", "soccer", {}),
    "SERIEA": ("Serie A", "soccer/ita.1", "soccer", {}),
    "BUNDESLIGA": ("Bundesliga", "soccer/ger.1", "soccer", {}),
    "LIGUE1": ("Ligue 1", "soccer/fra.1", "soccer", {}),
    "UCL": ("Champions League", "soccer/uefa.champions", "soccer", {}),
    "MLS": ("MLS", "soccer/usa.1", "soccer", {}),
    "LIGAMX": ("Liga MX", "soccer/mex.1", "soccer", {}),   # El Chapo de Whíte Gauncho Bot's only (see cartel.ONLY_HIS)
}

# Rough win-probability value of one point of line movement, per family (spread, total).
POINT_VALUE = {
    "football": (0.030, 0.015),
    "basketball": (0.028, 0.010),
    "cbb": (0.030, 0.010),
    "hockey": (0.12, 0.08),
    "baseball": (0.12, 0.07),
    "soccer": (0.15, 0.10),
}

_cache = {}


def get_json(url, retries=3):
    if url in _cache:
        return _cache[url]
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=25) as r:
                data = json.load(r)
                _cache[url] = data
                return data
        except Exception as e:  # network hiccup: back off and retry
            last = e
            time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"fetch failed {url}: {last}")


def scoreboard_url(league, date_str):
    _, path, _, extra = LEAGUES[league]
    q = {"dates": date_str, "limit": "500", **extra}
    return f"{BASE}/{path}/scoreboard?{urllib.parse.urlencode(q)}"


def scoreboard(league, date_str):
    return get_json(scoreboard_url(league, date_str))


def summary(league, event_id):
    _, path, _, _ = LEAGUES[league]
    return get_json(f"{BASE}/{path}/summary?event={event_id}")


def _record(comp, kind):
    for r in comp.get("records") or []:
        t = (r.get("type") or r.get("name") or "").lower()
        if t == kind or (kind == "total" and t in ("total", "overall", "ytd")):
            parts = [int(x) for x in str(r.get("summary", "")).split("-") if x.isdigit()]
            if len(parts) >= 2:
                return parts
    return None


def win_pct(parts, prior_games=20):
    """Shrunk win% (Bayesian, toward .500) from a W-L(-T/OTL) record list."""
    if not parts:
        return 0.5, 0
    w = parts[0]
    g = sum(parts)
    return (w + prior_games / 2) / (g + prior_games), g


def _side(o, side, when):
    blk = (o or {}).get(side) or {}
    return blk.get(when) or {}


def parse_odds(odds):
    """Normalize an ESPN odds/pickcenter object into markets with open + current prices."""
    if not odds:
        return None
    m = {}
    ml = odds.get("moneyline") or {}
    for side in ("home", "away", "draw"):
        cur = parse_american(_side(ml, side, "close").get("odds"))
        opn = parse_american(_side(ml, side, "open").get("odds"))
        if side == "draw" and cur is None:
            cur = parse_american((odds.get("drawOdds") or {}).get("moneyLine"))
        if cur is not None:
            m[("ML", side)] = {"price": cur, "open_price": opn, "line": None, "open_line": None}
    sp = odds.get("pointSpread") or {}
    for side in ("home", "away"):
        c, o = _side(sp, side, "close"), _side(sp, side, "open")
        cur, line = parse_american(c.get("odds")), parse_line(c.get("line"))
        if cur is not None and line is not None:
            m[("SPREAD", side)] = {"price": cur, "open_price": parse_american(o.get("odds")),
                                   "line": line, "open_line": parse_line(o.get("line"))}
    tot = odds.get("total") or {}
    for side in ("over", "under"):
        c, o = _side(tot, side, "close"), _side(tot, side, "open")
        cur, line = parse_american(c.get("odds")), parse_line(c.get("line"))
        if cur is not None and line is not None:
            m[("TOTAL", side)] = {"price": cur, "open_price": parse_american(o.get("odds")),
                                  "line": line, "open_line": parse_line(o.get("line"))}
    return m or None


def parse_event(league, ev, odds_obj=None):
    comp = ev["competitions"][0]
    teams = {c["homeAway"]: c for c in comp["competitors"]}
    if "home" not in teams or "away" not in teams:
        return None
    if odds_obj is None:
        odds_obj = (comp.get("odds") or [None])[0]
    st = ev["status"]["type"]

    soccer = LEAGUES[league][2] == "soccer"

    def rec(c, kind):  # normalize to W-L(-T/OTL); ESPN soccer records are W-D-L
        r = _record(c, kind)
        return [r[0], r[2], r[1]] if soccer and r and len(r) == 3 else r

    def team(c):
        t = c["team"]
        return {
            "id": t.get("id"),
            "name": t.get("displayName") or t.get("name"),
            "abbr": t.get("abbreviation", ""),
            "location": t.get("location", ""),        # school name without the mascot ("Kent State")
            "short": t.get("shortDisplayName", ""),
            "record": rec(c, "total"),
            "home_record": rec(c, "home"),
            "road_record": rec(c, "road"),
            "score": c.get("score"),
            "winner": c.get("winner"),
        }

    return {
        "source": "espn",
        "league": league,
        "league_name": LEAGUES[league][0],
        "family": LEAGUES[league][2],
        "event_id": str(ev["id"]),
        "start": ev["date"],
        "name": ev.get("name"),
        "state": st.get("state"),
        "status": st.get("name"),
        "completed": st.get("completed", False),
        "home": team(teams["home"]),
        "away": team(teams["away"]),
        "markets": parse_odds(odds_obj),
    }


def slate(date_strs, leagues=None, unpriced=False):
    """Upcoming games with lines for the given ESPN date strings (YYYYMMDD). With `unpriced`, games ESPN has
    no line for yet are kept too (markets None) so their line can be read from Action Network."""
    out, seen = [], set()
    for lg in leagues or LEAGUES:
        for d in date_strs:
            try:
                sb = scoreboard(lg, d)
            except RuntimeError as e:
                print(f"  ! {lg} {d}: {e}")
                continue
            read_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
            for ev in sb.get("events", []):
                g = parse_event(lg, ev)
                if g:
                    g.update(fetched_from=scoreboard_url(lg, d), read_at=read_at)
                if g and (g["markets"] or unpriced) and g["event_id"] not in seen:
                    seen.add(g["event_id"])
                    out.append(g)
    return out


def historical_slate(date_str, leagues=None, sleep=0.05):
    """Finished games for a past date with their closing lines (from summary pickcenter)."""
    out = []
    for lg in leagues or LEAGUES:
        try:
            sb = scoreboard(lg, date_str)
        except RuntimeError:
            continue
        for ev in sb.get("events", []):
            if not ev["status"]["type"].get("completed"):
                continue
            try:
                sm = summary(lg, ev["id"])
            except RuntimeError:
                continue
            pc = (sm.get("pickcenter") or [None])[0]
            g = parse_event(lg, ev, pc)
            if g and g["markets"]:
                _undo_result(g)
                g.update(historical=True, fetched_from=f"{BASE}/{LEAGUES[lg][1]}/summary?event={ev['id']}",
                         read_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
                out.append(g)
            time.sleep(sleep)
    return out


def _undo_result(g):
    """Finished-game records already include that game; remove it so a backtest can't peek."""
    h, a = int(float(g["home"]["score"] or 0)), int(float(g["away"]["score"] or 0))
    for side, venue in (("home", "home_record"), ("away", "road_record")):
        mine, opp = (h, a) if side == "home" else (a, h)
        idx = 0 if mine > opp else (1 if mine < opp else 2)
        for key in ("record", venue):
            r = g[side].get(key)
            if r and len(r) > idx and r[idx] > 0:
                r = list(r)
                r[idx] -= 1
                g[side][key] = r
            elif r and idx == 1 and len(r) > 2 and r[2] > 0:  # hockey OT loss column
                r = list(r)
                r[2] -= 1
                g[side][key] = r


# ESPN status words for a game that won't count. Every grader reads them from here, so a new one is added once.
NEVER_PLAYED = ("POSTPONED", "CANCELED", "CANCELLED")
CALLED_OFF = NEVER_PLAYED + ("SUSPENDED", "FORFEIT")


def unsettled(summary):
    """The void or pending result for a game that was called off or isn't over yet; None when it can be graded."""
    st = summary["header"]["competitions"][0]["status"]["type"]
    name = st.get("name", "")
    if any(k in name for k in CALLED_OFF):
        return {"status": "void", "detail": name}
    if not st.get("completed"):
        return {"status": "pending", "detail": name}
    return None


def result(league, event_id):
    """Final state for grading: {'status': final|void|pending, 'home': int, 'away': int}."""
    sm = summary(league, event_id)
    off = unsettled(sm)
    if off:
        return off
    comp = sm["header"]["competitions"][0]
    st = comp["status"]["type"]
    sc = {c["homeAway"]: int(float(c.get("score") or 0)) for c in comp["competitors"]}
    return {"status": "final", "home": sc["home"], "away": sc["away"], "detail": st.get("detail", "Final")}


def now_utc():
    return datetime.now(timezone.utc)


def parse_time(s):
    s = s.replace("Z", "+00:00")
    if len(s) == 22 and s[16] == "+":  # 2026-12-06T18:00+00:00
        s = s[:16] + ":00" + s[16:]
    return datetime.fromisoformat(s)
