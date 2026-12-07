"""bo3.gg public match API (api.bo3.gg/api/v1): the CS2 page's results source, used here for two jobs.

1. Marty's stats: each Duel match is matched to its bo3.gg match by team names and start time. The teams'
   bo3.gg world ranks and their last 10 finished series give a stats-based win probability, compared with
   Duel's no-vig price (the "team form" signal).
2. Grading: series score, map winners and per-map round scores settle every CS2 market Marty can bet.
   A forfeit (defwin) or cancelled match voids the pick, and so does a map that was never played.
"""
import json
import math
import re
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

API = "https://api.bo3.gg/api/v1"
SITE = "https://bo3.gg/matches"
FORM_N = 10
UNRANKED = 250
_STRIP = re.compile(r"\b(team|esports?|gaming|club|academy|cs|gg)\b")


def _get(path, **q):
    url = f"{API}/{path}" + (f"?{urllib.parse.urlencode(q)}" if q else "")
    req = urllib.request.Request(url, headers={"User-Agent": "betbots/1.0", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def _t(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def norm(name):
    s = re.sub(r"[^a-z0-9 ]", " ", (name or "").lower().replace("natus vincere", "navi"))
    s = _STRIP.sub(" ", s)
    return re.sub(r"\s+", "", s) or re.sub(r"[^a-z0-9]", "", (name or "").lower())


def same_team(a, b):
    a, b = norm(a), norm(b)
    return bool(a and b) and (a == b or (min(len(a), len(b)) >= 4 and (a in b or b in a)))


def matches_between(lo, hi, pages=6):
    """bo3.gg CS2 matches with start times in (lo, hi), teams included."""
    out = []
    for page in range(pages):
        x = _get("matches", **{"page[limit]": 100, "page[offset]": page * 100, "sort": "start_date",
                               "filter[matches.start_date][gt]": lo.strftime("%Y-%m-%dT%H:%M:%SZ"),
                               "filter[matches.start_date][lt]": hi.strftime("%Y-%m-%dT%H:%M:%SZ"),
                               "filter[matches.discipline_id][eq]": 1, "with": "teams"})
        out += x.get("results") or []
        if len(x.get("results") or []) < 100:
            break
    return out


def find(matches, c1, c2, start):
    """The bo3.gg match for Duel competitors c1 vs c2 near `start`. Returns (match, flipped) or (None, None).
    flipped is True when bo3.gg lists Duel's competitor 2 as its team1."""
    best = None
    for m in matches:
        t1, t2 = (m.get("team1") or {}).get("name"), (m.get("team2") or {}).get("name")
        gap = abs((_t(m["start_date"]) - start).total_seconds())
        if gap > 8 * 3600:
            continue
        if same_team(t1, c1) and same_team(t2, c2):
            cand = (gap, m, False)
        elif same_team(t1, c2) and same_team(t2, c1):
            cand = (gap, m, True)
        else:
            continue
        if best is None or cand[0] < best[0]:
            best = cand
    return (best[1], best[2]) if best else (None, None)


# ---------------------------------------------------------------- stats ("team form" signal)
def recent(team_id, before, cache):
    """A team's last FORM_N finished series before `before`: list of (won, maps_for, maps_against)."""
    key = (team_id, before.date().isoformat())
    if key in cache:
        return cache[key]
    rows = []
    for slot in ("team1_id", "team2_id"):
        x = _get("matches", **{"page[limit]": FORM_N, "sort": "-start_date", f"filter[matches.{slot}][eq]": team_id,
                               "filter[matches.status][in]": "finished", "filter[matches.discipline_id][eq]": 1,
                               "filter[matches.start_date][lt]": before.strftime("%Y-%m-%dT%H:%M:%SZ")})
        for m in x.get("results") or []:
            me, opp = (m["team1_score"], m["team2_score"]) if slot == "team1_id" else (m["team2_score"], m["team1_score"])
            rows.append((m["start_date"], m.get("winner_team_id") == team_id, me or 0, opp or 0))
    rows.sort(reverse=True)
    cache[key] = [r[1:] for r in rows[:FORM_N]]
    return cache[key]


def _log5(a, b):
    d = a * (1 - b) + b * (1 - a)
    return 0.5 if d == 0 else a * (1 - b) / d


def team_stats(team, before, cache):
    rows = recent(team["id"], before, cache) if team.get("id") else []
    w = sum(1 for r in rows if r[0])
    mf, ma = sum(r[1] for r in rows), sum(r[2] for r in rows)
    return {"name": team.get("name"), "rank": team.get("rank"), "n": len(rows), "w": w, "l": len(rows) - w,
            "maps": f"{mf}-{ma}", "form": (w + 2) / (len(rows) + 4),  # shrunk toward .500
            "map_form": (mf + 3) / (mf + ma + 6)}


def series_prob(s1, s2):
    """Stats-only chance competitor 1 wins the series: recent form (log5) blended with bo3.gg world rank."""
    parts = []
    if s1["n"] >= 3 and s2["n"] >= 3:
        parts.append(0.6 * _log5(s1["form"], s2["form"]) + 0.4 * _log5(s1["map_form"], s2["map_form"]))
    if s1["rank"] or s2["rank"]:  # a team bo3.gg doesn't rank is treated as roughly #250
        r1, r2 = s1["rank"] or UNRANKED, s2["rank"] or UNRANKED
        parts.append(1 / (1 + math.exp(-0.6 * (math.log(r2) - math.log(r1)))))
    return sum(parts) / len(parts) if parts else None


def map_from_series(ps, bo=3):
    """Per-map win chance implied by a series win chance (maps treated as independent)."""
    if bo == 1:
        return ps
    lo, hi = 0.0, 1.0
    for _ in range(40):
        p = (lo + hi) / 2
        s = p * p * (3 - 2 * p) if bo == 3 else p ** 3 * (10 - 15 * p + 6 * p * p)
        lo, hi = (p, hi) if s < ps else (lo, p)
    return (lo + hi) / 2


def annotate(cands, games, now, hours):
    """Attach bo3.gg ids, team stats and the form edge to each Duel candidate (in place). Returns notes."""
    try:
        pool = matches_between(now - timedelta(hours=8), now + timedelta(hours=hours + 8))
    except Exception as e:
        return f"bo3.gg unreachable ({e}); CS2 picks can't be graded, so none are offered"
    cache, by_event = {}, {}
    for g in games:
        m, flipped = find(pool, g["home"]["name"], g["away"]["name"], _t(g["start"]))
        if not m:
            by_event[g["event_id"]] = None
            continue
        t1, t2 = (m.get("team2"), m.get("team1")) if flipped else (m.get("team1"), m.get("team2"))
        try:
            s1, s2 = team_stats(t1 or {}, _t(g["start"]), cache), team_stats(t2 or {}, _t(g["start"]), cache)
        except Exception:
            s1 = s2 = None
        ps = series_prob(s1, s2) if s1 and s2 else None
        by_event[g["event_id"]] = {"slug": m["slug"], "flipped": flipped, "bo": m.get("bo_type") or 3,
                                   "stats": [s1, s2], "p_series": ps}
    for c in cands:
        info = by_event.get(c["event_id"])
        c["bo3"] = info and {k: info[k] for k in ("slug", "flipped", "bo")}
        c["stats"] = info and info["stats"]
        rec = 0.0
        if info and info["p_series"] is not None and c["side"] in ("home", "away"):
            p1 = info["p_series"] if c["market"] in ("ML", "MAPS", "RHCP") else map_from_series(info["p_series"], info["bo"])
            mine = p1 if c["side"] == "home" else 1 - p1
            scale = {"ML": 1.0, "MAP_ML": 1.0, "MAPS": 0.6, "MAP_RHCP": 0.5, "RHCP": 0.5}[c["market"]]
            rec = (mine - c["fair"]) * scale
        c["raw_rec"] = round(rec, 4)
        c["features"] = {"move": 0.0, "rec": max(-2.0, min(2.0, rec * 3)), "dog": 1.0 if c["price"] > 0 else 0.0,
                         "home": 0.0, "over": 1.0 if c["side"] == "over" else -1.0 if c["side"] == "under" else 0.0,
                         "long": 1.0 if c["price"] >= 300 else 0.0}
    return None


# ---------------------------------------------------------------- grading
def maps(m, flipped):
    """Per map, in play order: (winner is competitor 1 or 2 or None, c1 rounds, c2 rounds) from bo3.gg."""
    t1, t2 = m.get("team1_id"), m.get("team2_id")
    c1_id, c2_id = (t2, t1) if flipped else (t1, t2)
    out = []
    for g in sorted(m.get("games") or [], key=lambda g: g["number"]):
        if g.get("status") not in ("finished", None) and g.get("winner_clan_score") is None:
            continue
        wid = (g.get("winner_team_clan") or {}).get("team_id")
        win = 1 if wid == c1_id else 2 if wid == c2_id else None
        ws, ls = g.get("winner_clan_score"), g.get("loser_clan_score")
        r1 = r2 = None
        if win and ws is not None and ls is not None:
            r1, r2 = (ws, ls) if win == 1 else (ls, ws)
        out.append([win, r1, r2])
    # a map bo3.gg left blank can still be named from the series score when it's the only unknown
    s1, s2 = (m["team2_score"], m["team1_score"]) if flipped else (m["team1_score"], m["team2_score"])
    unknown = [x for x in out if x[0] is None]
    if len(unknown) == 1 and s1 is not None and s2 is not None:
        k1 = sum(1 for x in out if x[0] == 1)
        unknown[0][0] = 1 if k1 < s1 else 2
    return out, s1, s2


def outcome(diff):
    return "win" if diff > 0 else "loss" if diff < 0 else "push"


def settle(p, m):
    """Grade one Duel pick against a bo3.gg match payload. Returns a result dict for the engine."""
    st = m.get("status")
    if st in ("defwin", "canceled", "cancelled", "deleted"):
        return {"status": "void", "detail": f"bo3.gg: match {st} (forfeit/cancelled)"}
    if st != "finished":
        return {"status": "pending", "detail": st}
    flipped = (p.get("bo3") or {}).get("flipped", False)
    mp, s1, s2 = maps(m, flipped)
    c1, c2 = p["competitors"]
    detail = f"{c1} {s1}-{s2} {c2}"
    side, mk, line = p["side"], p["market"], p["line"]
    mine = (lambda a, b: a - b) if side == "home" else (lambda a, b: b - a)
    if mk == "ML":
        return {"status": "final", "outcome": outcome(mine(s1, s2)), "detail": detail}
    if mk == "MAPS":
        return {"status": "final", "outcome": outcome(mine(s1, s2) + line), "detail": detail}
    if mk == "RHCP":
        if any(r1 is None for _, r1, _ in mp) or not mp:
            return {"status": "pending", "detail": "waiting on bo3.gg round scores"}
        r1, r2 = sum(x[1] for x in mp), sum(x[2] for x in mp)
        return {"status": "final", "outcome": outcome(mine(r1, r2) + line), "detail": f"{detail}, rounds {r1}-{r2}"}
    n = p["mapnr"]
    if n > len(mp):
        return {"status": "void", "detail": f"{detail}; map {n} not played"}
    win, r1, r2 = mp[n - 1]
    if mk == "MAP_ML":
        if win is None:
            return {"status": "pending", "detail": "waiting on bo3.gg map result"}
        return {"status": "final", "outcome": "win" if win == (1 if side == "home" else 2) else "loss",
                "detail": f"{detail}; map {n} to {c1 if win == 1 else c2}"}
    if r1 is None:
        return {"status": "pending", "detail": "waiting on bo3.gg round scores"}
    md = f"{detail}; map {n} {r1}-{r2}"
    if mk == "MAP_RHCP":
        return {"status": "final", "outcome": outcome(mine(r1, r2) + line), "detail": md}
    if mk == "MAP_TOTAL":
        d = (r1 + r2) - line
        return {"status": "final", "outcome": outcome(d if side == "over" else -d), "detail": md}
    return {"status": "void", "detail": f"unknown market {mk}"}


def result(p):
    slug = (p.get("bo3") or {}).get("slug")
    if not slug:
        start = _t(p["start"])
        m, flipped = find(matches_between(start - timedelta(hours=8), start + timedelta(hours=8)),
                          p["competitors"][0], p["competitors"][1], start)
        if not m:
            return {"status": "pending", "detail": "match not found on bo3.gg"}
        p["bo3"] = {"slug": m["slug"], "flipped": flipped, "bo": m.get("bo_type") or 3}
        slug = m["slug"]
    m = _get(f"matches/{slug}", **{"with": "teams,games"})
    return settle(p, m)
