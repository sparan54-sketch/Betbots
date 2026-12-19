"""Joey Chestnut Bot's alt-line trial (see ODDS_POLICY.md).

After Joey's card is made, his three highest-ranked picks that have a verified alt line at +200 or better are swapped
for that alt line: the first one from the original line that reaches +200 (the smallest move), same team or same
over/under side, same stake. The alt picks are what get posted and graded. The original line of every swapped pick is
kept on the pick and graded alongside it at the same stake (the "shadow"), never counted in Joey's record.

The trial runs, unchanged, until 20 alt picks are graded (win, loss or push; voids don't count). From then on, after
every grading run, if the original lines' running units are higher than the alt lines', the trial ends for good.

Alt prices come from The Odds API (the-odds-api.com), event by event ("alternate_spreads" and "alternate_totals" are
only offered per event), US sportsbooks only: bet365 and Stake aren't offered in its US regions, so the best price at
the alt line wins. The key is read from the ODDS_API_KEY environment variable and sent in the x-api-key header, so it
never appears in a URL, a log or the ledger. No key, no reachable API or no +200 alt line: the trial skips that day.
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from .odds import implied, in_range, odds_bucket

API = "https://api.the-odds-api.com/v4"
SPORTS = {"NFL": "americanfootball_nfl", "NCAAF": "americanfootball_ncaaf", "NBA": "basketball_nba",
          "NCAAB": "basketball_ncaab", "WNBA": "basketball_wnba", "NHL": "icehockey_nhl", "MLB": "baseball_mlb",
          "MLS": "soccer_usa_mls", "EPL": "soccer_epl", "LALIGA": "soccer_spain_la_liga",
          "SERIEA": "soccer_italy_serie_a", "BUNDESLIGA": "soccer_germany_bundesliga",
          "LIGUE1": "soccer_france_ligue_one", "UCL": "soccer_uefa_champs_league"}
MARKETS = "alternate_spreads,alternate_totals"
REGIONS = "us"
PREFERRED = ("bet365", "stake")
MIN_PRICE = 200
SWAPS = 3  # alt lines a day (2 until Dec 14, 2026)
TRIAL_SIZE = 20
SOURCE = "The Odds API"
_cache = {}


def api_key():
    return os.environ.get("ODDS_API_KEY", "").strip()


# Credits this run: `left` is what The Odds API reported on the last response, `used` adds up what each call cost.
CREDITS = {"left": None, "used": 0}


def _num(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def _get(url):
    req = urllib.request.Request(url, headers={"Accept": "application/json", "x-api-key": api_key(),
                                               "User-Agent": "betbots/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        left, last = _num(r.headers.get("x-requests-remaining")), _num(r.headers.get("x-requests-last"))
        data = json.load(r)
    if left is not None:
        CREDITS["left"] = left
    CREDITS["used"] += last or 0
    if left is not None:
        print(f"  The Odds API: {left} credits left ({CREDITS['used']} used this run)")
    return data


def events(league):
    """Upcoming events for one league (this list doesn't use any API credits)."""
    sport = SPORTS.get(league)
    if not sport:
        return []
    url = f"{API}/sports/{sport}/events?dateFormat=iso"
    if url not in _cache:
        _cache[url] = _get(url)
    return _cache[url]


def event_odds(league, event_id):
    """Alt spreads and totals for one event: {'url', 'read_at', 'bookmakers': [...]}. Costs 2 credits."""
    q = urllib.parse.urlencode({"regions": REGIONS, "markets": MARKETS, "oddsFormat": "american", "dateFormat": "iso"})
    url = f"{API}/sports/{SPORTS[league]}/events/{event_id}/odds?{q}"
    if url not in _cache:
        d = _get(url)
        _cache[url] = {"url": url, "read_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                       "bookmakers": d.get("bookmakers") or []}
    return _cache[url]


def _words(name):
    return {w for w in "".join(ch if ch.isalnum() else " " for ch in (name or "").lower()).split() if len(w) > 2}


def same_team(a, b):
    ta, tb = _words(a), _words(b)
    return bool(ta and tb) and (ta <= tb or tb <= ta or len(ta & tb) >= 2)


def match_event(evs, pick):
    """The Odds API event for a pick: same two teams, start within 20 minutes."""
    away, _, home = pick["matchup"].partition(" @ ")
    start = datetime.fromisoformat(pick["start"].replace("Z", "+00:00"))
    for e in evs:
        try:
            t = datetime.fromisoformat(e["commence_time"].replace("Z", "+00:00"))
        except (KeyError, ValueError):
            continue
        if abs((t - start).total_seconds()) <= 1200 and same_team(e.get("home_team"), home) \
                and same_team(e.get("away_team"), away):
            return e
    return None


def _preferred(book):
    return any(book.lower().startswith(p) for p in PREFERRED)


def find_alt(pick, odds):
    """The first alt line from the pick's line that reaches +200 or better, or None.
    Spreads (and moneylines, as an alt spread on the same team) move to a harder number for the same team;
    an over moves up, an under moves down. At that line: bet365/Stake if either has it at +200..+1000, otherwise
    the best price. Only prices actually on the page count."""
    if pick.get("side") == "draw" or pick["market"] not in ("ML", "SPREAD", "TOTAL"):
        return None
    if pick["price"] >= MIN_PRICE:
        return None                      # already at +200 or better: nothing to move
    total = pick["market"] == "TOTAL"
    key = "alternate_totals" if total else "alternate_spreads"
    base = pick["line"] if pick["market"] != "ML" else 0.0
    if base is None:
        return None
    rows = []
    for bm in odds.get("bookmakers") or []:
        for m in bm.get("markets") or []:
            if m.get("key") != key:
                continue
            for o in m.get("outcomes") or []:
                pt, price = o.get("point"), o.get("price")
                if pt is None or price is None:
                    continue
                if total:
                    if (o.get("name") or "").lower() != pick["side"]:
                        continue
                    harder = pt > base if pick["side"] == "over" else pt < base
                else:
                    if not same_team(o.get("name"), pick["team"]):
                        continue
                    harder = pt < base
                if harder:
                    rows.append({"book": bm.get("title") or bm.get("key"), "point": float(pt), "price": int(price),
                                 "last_update": m.get("last_update") or bm.get("last_update")})
    # walk away from the original line, closest first
    for pt in sorted({r["point"] for r in rows}, key=lambda p: abs(p - base)):
        ok = [r for r in rows if r["point"] == pt and r["price"] >= MIN_PRICE and in_range(r["price"])]
        if ok:
            pref = [r for r in ok if _preferred(r["book"])]
            best = max(pref or ok, key=lambda r: r["price"])
            return {**best, "books_checked": sorted({r["book"] for r in rows if r["point"] == pt}),
                    "market": "TOTAL" if total else "SPREAD"}
    return None


def pick_text(team, market, side, line):
    if market == "TOTAL":
        return f"{'Over' if side == 'over' else 'Under'} {line:g}"
    return f"{team} {line:+g}"


ORIGINAL = ("pick", "market", "side", "line", "price", "implied", "fair", "prob", "ev", "book", "source_name",
            "source_url", "fetched_from", "read_at", "books_checked", "open_line", "open_price", "bucket")


def swap(row, alt, odds, why_original, segments):
    """The alt-line version of a card row. The original line rides along on the pick for the shadow tracker."""
    new = dict(row)
    new["alt"] = {"original": {**{k: row.get(k) for k in ORIGINAL}, "segments": segments},
                  "why_original": why_original}
    url = odds["url"]
    new.update(market=alt["market"], line=alt["point"], price=alt["price"], implied=round(implied(alt["price"]), 4),
               book=alt["book"], source_name=SOURCE, source_url=url, fetched_from=url, read_at=odds["read_at"],
               books_checked=[f"{b} ({SOURCE})" for b in alt["books_checked"]], open_line=None, open_price=None,
               bucket=odds_bucket(alt["price"]),
               pick=pick_text(row["team"], alt["market"], row["side"], alt["point"]))
    return new


def trial(st):
    t = st.setdefault("alt_trial", {})
    t.setdefault("status", "active")
    t.setdefault("target", TRIAL_SIZE)
    t.setdefault("skipped", [])
    return t


def apply(bot, st, card, now, label, lookup=None):
    """Swap up to three of Joey's picks (best-ranked first) for their +200 alt line. Returns (card, note);
    the note is posted with his card when the day is skipped."""
    t = trial(st)
    if t["status"] != "active":
        return card, None
    t.setdefault("started", label)

    def skip(why):
        print(f"  Alt-line trial skipped for {label}: {why}")
        if not any(s["date"] == label for s in t["skipped"]):
            t["skipped"].append({"date": label, "why": why})
        return card, "No alt lines available today."

    if lookup is None:
        if not api_key():
            return skip("no ODDS_API_KEY set")
        lookup = _lookup
    out, swapped, errors = [], 0, []
    for r in card:
        if swapped < SWAPS and r.get("market") in ("ML", "SPREAD", "TOTAL") and r.get("side") != "draw" \
                and r["price"] < MIN_PRICE and r["league"] in SPORTS:
            try:
                odds = lookup(r)
            except (urllib.error.URLError, OSError, ValueError, KeyError) as e:
                errors.append(f"{r['pick']}: {e}")
                odds = None
            alt = find_alt(r, odds) if odds else None
            if alt:
                seed = f"{bot.slug}{r['event_id']}{label}"
                from . import brain as B
                r = swap(r, alt, odds, bot.reasoning(r, st["brain"], seed), B.segment_keys(r))
                swapped += 1
        out.append(r)
    if not swapped:
        return skip("; ".join(errors) if errors else "no +200 alt line on any of his picks")
    return out, None


def _lookup(r):
    ev = match_event(events(r["league"]), r)
    return event_odds(r["league"], ev["id"]) if ev else None


def shadow(p):
    """The original line of an alt pick, as a gradeable pick at the same stake."""
    o = p["alt"]["original"]
    return {**p, **{k: v for k, v in o.items() if k in ("market", "side", "line", "price", "pick")}}


def tracker(st, today=None, key="alt", start=None):
    """Recompute a trial's running totals from the ledger and apply the exit rule. Returns the trial state.
    key: where an alt pick keeps its original line ("alt" here, "alt_prop" for the alt prop trial)."""
    t = (start or trial)(st)
    rows = sorted([p for p in st["picks"] if p.get(key) and p["result"] in ("win", "loss", "push")],
                  key=lambda p: (p["start"], p["id"]))
    alt = {"w": 0, "l": 0, "p": 0, "units": 0.0}
    orig = {"w": 0, "l": 0, "p": 0, "units": 0.0}
    series = []
    for p in rows:
        o = p[key]["original"]
        for tot, res, pl in ((alt, p["result"], p["pl"]), (orig, o.get("result"), o.get("pl") or 0.0)):
            if res in ("win", "loss", "push"):
                tot[{"win": "w", "loss": "l", "push": "p"}[res]] += 1
                tot["units"] = round(tot["units"] + pl, 3)
        series.append({"id": p["id"], "date": p["date"], "alt": alt["units"], "original": orig["units"]})
    t.update(graded=len(rows), alt=alt, original=orig, series=series,
             pending=sum(1 for p in st["picks"] if p.get(key) and p["result"] is None))
    if t["status"] == "active" and len(rows) >= t["target"] and orig["units"] > alt["units"]:
        t.update(status="ended", ended_on=today,
                 ended_why=f"After {len(rows)} graded alt {'props' if key == 'alt_prop' else 'picks'} the original lines were ahead: "
                           f"{orig['units']:+.2f}u vs {alt['units']:+.2f}u.")
    return t


STYLE = (" Alt-line trial: each day his three best-ranked picks with a +200 alt line are moved to that alt line (same "
         "stake), and the original lines are tracked alongside until at least 20 have been graded.")


def style(st):
    t = st.get("alt_trial") or {}
    return STYLE if t.get("status", "active") == "active" else ""
