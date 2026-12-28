"""Joey Chestnut Bot's alt spreads (from Dec 23, 2026).

His card is five picks: his two alt props (betbots/altprops.py, unchanged: +200 or better) and three alt spreads.
The three alt spreads come from his own ranking of the day's game plays (moneylines and spreads, best first): each is
moved to the SAFEST alternate spread for the same team that still pays +105 or better (the line with the most points,
or fewest points given, priced from +105 to +150). Totals aren't spreads, so they're passed over for the next play.

Prices come from ParlayAPI first (betbots/parlay.py, the free backup source), then The Odds API, event by event
(only "alternate_spreads", 1 credit a game on either), US books, the best price
at the chosen line (bet365 or Stake first when either has it). At most CREDIT_BUDGET reads a day. A play with no
qualifying alt spread is passed over for his next-ranked one; when fewer than three qualify, his regular best-ranked
picks fill the slots and his post says so. The play's own line rides along on the pick and is graded alongside at
the same stake (tracked, never counted); his brain learns from that original line, the one his model rated.
"""
import urllib.error
import urllib.parse
from datetime import datetime, timedelta, timezone

from . import altlines, parlay
from .odds import implied, in_range, odds_bucket

FROM = "2026-12-23"
KEY = "alt_spread"
SLOTS = 3
MIN_PRICE = 105
MAX_PRICE = 150
CREDIT_BUDGET = 6
READ_CAP = 25              # reads a day in all: ParlayAPI's are nearly free (1,000 a month), so only Odds API reads
                           # count against CREDIT_BUDGET. Its feed has no college alt spreads, so on a day of college
                           # plays the hunt has to look further down his list (Dec 28, 2026: 6 reads, 1 alt spread).
CREDIT_FLOOR = 10          # below this many credits left, no reads: his regular picks stand
GAME_MARKETS = ("ML", "SPREAD")


def event_odds(league, event_id):
    """Alt spreads for one event: {'url', 'read_at', 'bookmakers': [...]}. Costs 1 credit."""
    q = urllib.parse.urlencode({"regions": altlines.REGIONS, "markets": "alternate_spreads",
                                "oddsFormat": "american", "dateFormat": "iso"})
    url = f"{altlines.API}/sports/{altlines.SPORTS[league]}/events/{event_id}/odds?{q}"
    if url not in altlines._cache:
        d = altlines._get(url)
        altlines._cache[url] = {"url": url, "read_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                "bookmakers": d.get("bookmakers") or []}
    return altlines._cache[url]


def _odds_api_ok():
    left = altlines.CREDITS["left"]
    return bool(altlines.api_key()) and (left is None or left >= CREDIT_FLOOR)


def _lookup(r):
    """ParlayAPI first (the free backup source, saving The Odds API's credits for props), then The Odds API."""
    if parlay.key():
        try:
            ev = altlines.match_event(parlay.events(r["league"]), r)
            if ev:
                got = parlay.event_odds(r["league"], ev["id"])
                if got["bookmakers"]:
                    return got
        except (urllib.error.URLError, OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            print(f"  ParlayAPI read failed for {r['pick']} ({type(e).__name__}); trying The Odds API")
    if not _odds_api_ok():
        return None
    ev = altlines.match_event(altlines.events(r["league"]), r)
    return event_odds(r["league"], ev["id"]) if ev else None


def find_alt(pick, odds):
    """The safest alt spread for the pick's team priced +105..+150, or None.
    Each line is priced at its best book (bet365/Stake first when either qualifies). Among the qualifying lines the
    one with the most points (fewest given) wins: the likeliest to cash at plus money. A spread pick never comes
    back at its own line."""
    if pick.get("side") == "draw" or pick.get("market") not in GAME_MARKETS or not pick.get("team"):
        return None
    base = pick.get("line") if pick["market"] == "SPREAD" else None
    rows = {}
    for bm in (odds or {}).get("bookmakers") or []:
        for m in bm.get("markets") or []:
            if m.get("key") != "alternate_spreads":
                continue
            for o in m.get("outcomes") or []:
                pt, price = o.get("point"), o.get("price")
                if pt is None or price is None or not altlines.same_team(o.get("name"), pick["team"]):
                    continue
                if base is not None and float(pt) == float(base):
                    continue
                rows.setdefault(float(pt), []).append({"book": bm.get("title") or bm.get("key"), "price": int(price),
                                                       "last_update": m.get("last_update") or bm.get("last_update")})
    best = None
    for pt in sorted(rows, reverse=True):          # most points first
        ok = [r for r in rows[pt] if MIN_PRICE <= r["price"] <= MAX_PRICE and in_range(r["price"])]
        if ok:
            pref = [r for r in ok if altlines._preferred(r["book"])]
            top = max(pref or ok, key=lambda r: r["price"])
            best = {**top, "point": pt, "market": "SPREAD", "books_checked": sorted({r["book"] for r in rows[pt]})}
            break
    return best


def swap(row, alt, odds, why_original, segments):
    """The alt-spread version of a card row; the original line rides along for the tracker."""
    new = dict(row)
    new[KEY] = {"original": {**{k: row.get(k) for k in altlines.ORIGINAL}, "segments": segments},
                "why_original": why_original}
    url, src = odds["url"], odds.get("source") or altlines.SOURCE
    new.update(market="SPREAD", line=alt["point"], price=alt["price"], implied=round(implied(alt["price"]), 4),
               book=alt["book"], source_name=src, source_url=url, fetched_from=url,
               read_at=odds["read_at"], books_checked=[f"{b} ({src})" for b in alt["books_checked"]],
               open_line=None, open_price=None, bucket=odds_bucket(alt["price"]),
               pick=altlines.pick_text(row["team"], "SPREAD", row["side"], alt["point"]))
    return new


def _game(r):
    return r.get("market") not in ("PROP", "SHOTS", "H2H") and not r.get("taco") and not r.get("alt_prop") \
        and not r.get("prop_of_day")


def apply(bot, st, card, pool, now, label, lookup=None, budget=CREDIT_BUDGET, slots=SLOTS):
    """Turn the game-pick slots of Joey's card (three, beside his two alt props) into alt spreads at +105 or better,
    taken from `pool` (his ranked plays for the day, best first). Returns (card, note)."""
    slots_max = slots
    if not card or not label or label < FROM or slots_max <= 0:
        return card, None
    slots = [i for i, r in enumerate(card) if _game(r)]
    if not slots:
        return card, None
    keep = [r for i, r in enumerate(card) if i not in slots]
    want = min(slots_max, len(slots))

    def short(why):
        print(f"  Alt spreads: {why}")
        return card, f"No alt spreads today: {why}."

    if lookup is None:
        if not parlay.key() and not altlines.api_key():
            return short("no PARLAY_API_KEY or ODDS_API_KEY set")
        if not parlay.key() and not _odds_api_ok():
            return short(f"only {altlines.CREDITS['left']} Odds API credits left")
        lookup = _lookup
    used = {r["event_id"] for r in keep}
    seen, ranked = set(), []
    for r in list(pool or []) + [card[i] for i in slots]:
        k = (r["event_id"], r.get("market"), r.get("side"))
        if k not in seen:
            seen.add(k)
            ranked.append(r)
    from . import brain as B
    got, spent, reads, errors = [], 0, 0, []
    counted = lookup is _lookup          # the real sources: count only the Odds API credits they actually spend
    for r in ranked:
        if len(got) >= want:
            break
        if r.get("market") not in GAME_MARKETS or r.get("side") == "draw" or r["league"] not in altlines.SPORTS \
                or r["event_id"] in used or r.get("historical"):
            continue
        try:
            if datetime.fromisoformat(r["start"].replace("Z", "+00:00")) <= now + timedelta(minutes=10):
                continue
        except (KeyError, ValueError):
            continue
        if spent >= budget or reads >= READ_CAP:
            break
        used_before = altlines.CREDITS["used"]
        try:
            odds = lookup(r)
        except (urllib.error.URLError, OSError, ValueError, KeyError) as e:
            errors.append(f"{r['pick']}: {type(e).__name__}")
            odds = None
        reads += 1
        spent += (1 if altlines.CREDITS["used"] > used_before else 0) if counted else 1
        alt = find_alt(r, odds) if odds else None
        if alt:
            why = bot.reasoning(r, st["brain"], f"{bot.slug}{r['event_id']}{label}")
            got.append(swap(r, alt, odds, why, B.segment_keys(r)))
            used.add(r["event_id"])
            print(f"  Alt spread: {got[-1]['pick']} {alt['price']:+d} at {alt['book']} (from {r['pick']} {r['price']:+d})")
    if not got:
        return short("; ".join(errors) if errors else "no alt spread at +105 or better on his top plays")
    # every game slot stays filled: the ones that didn't become alt spreads keep his regular picks
    fill = [card[i] for i in slots if card[i]["event_id"] not in used][:len(slots) - len(got)]
    note = None if len(got) >= want else (f"Only {len(got)} alt spread{'s' if len(got) != 1 else ''} at +105 or "
                                          f"better today; the rest of his card is his regular picks.")
    return got + fill + keep, note


def shadow(p):
    """The original line of an alt spread, as a gradeable pick at the same stake."""
    o = p[KEY]["original"]
    return {**p, **{k: v for k, v in o.items() if k in ("market", "side", "line", "price", "pick")}}


STYLE = (" From Dec 23, 2026 his card is five picks: his two alt props at +200 or better, and three alt spreads, each "
         "the safest alternate spread on one of his top-ranked plays that still pays +105 or better.")


def style(st):
    return STYLE
