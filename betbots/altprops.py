"""Joey Chestnut Bot's alt prop trial (from Dec 19, 2026; it follows the alt-line trial, which ended Dec 17).

Every day his two best-ranked player prop overs (his own model's ranking of the main-line props priced that day; the
books' alt ladders only run up, overs only) that have an alt line at +200 or better are moved up the alt ladder: the first rung from the main line that reaches +200 (the
smallest move), same player, same stat, same side. They replace his two lowest-ranked game picks, so his card size
doesn't change. Through Dec 20, 2026 the two alt props split DAILY_RISK units between them (5u each, or all 10u on one).
From CARD_RISK_FROM (Dec 21, 2026) DAILY_RISK is his WHOLE card's total every day, no matter what: each pick, alt props
included, gets his own stake first and spread_card scales the card to exactly 10u. No +200 rung on any of his props (or no key, or no credits): the day is skipped.

The main line of every alt prop rides along on the pick (`alt_prop.original`) and is graded alongside it at the same
stake, never counted in his record. Same exit rule as the alt-line trial: after TRIAL_SIZE graded alt props, the first
time the original lines' running units are ahead, the trial ends for good.

Alt ladders come from The Odds API's "_alternate" player prop markets, event by event (1 credit per market read), so
only the stat of each candidate is read and reading stops at CREDIT_BUDGET credits a day.
"""
import re
import urllib.parse
from datetime import datetime, timezone

from . import altlines, props
from .odds import implied, in_range, odds_bucket

MIN_PRICE = 200
MAX_PRICE = 1000
PICKS = 2
DAILY_RISK = 10.0
CARD_RISK_FROM = "2026-12-21"   # from this card on, DAILY_RISK is his whole card's total, not just the alt props'
STEP, FLOOR = 0.5, 0.5
TRIAL_SIZE = 20
CREDIT_BUDGET = 6
KEY, TRIAL = "alt_prop", "alt_prop_trial"
SOURCE = "The Odds API"


def alt_market(market):
    return market + "_alternate"


def ladder_odds(league, event_id, market):
    """One player prop's alt ladder for one event. Costs 1 credit (nothing when cached this run)."""
    q = urllib.parse.urlencode({"regions": altlines.REGIONS, "markets": alt_market(market), "oddsFormat": "american",
                                "dateFormat": "iso"})
    url = f"{altlines.API}/sports/{altlines.SPORTS[league]}/events/{event_id}/odds?{q}"
    if url not in altlines._cache:
        d = altlines._get(url)
        altlines._cache[url] = {"url": url, "read_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                "bookmakers": d.get("bookmakers") or []}
    return altlines._cache[url]


def odds_event(row):
    """The Odds API's own event id for a prop row: it's in the URL its main line was read from (ESPN's id isn't)."""
    m = re.search(r"/events/([^/?]+)/odds", row.get("source_url") or "")
    if m:
        return m.group(1)
    e = altlines.match_event(altlines.events(row["league"]), row)
    return e["id"] if e else row["event_id"]


def find_rung(row, odds):
    """The first rung up the alt ladder from the main line at +200..+1000, or None. An over moves up, an under down.
    At that line bet365/Stake if either has it, otherwise the best price."""
    key, over = alt_market(row["prop"]["market"]), row["side"] == "over"
    rungs = []
    for bm in odds.get("bookmakers") or []:
        for m in bm.get("markets") or []:
            if m.get("key") != key:
                continue
            for o in m.get("outcomes") or []:
                pt, price = o.get("point"), o.get("price")
                if pt is None or price is None or (o.get("name") or "").lower() != row["side"] \
                        or not props.same_player(o.get("description"), row["player"]):
                    continue
                if (pt > row["line"]) if over else (pt < row["line"]):
                    rungs.append({"book": bm.get("title") or bm.get("key"), "point": float(pt), "price": int(price)})
    for pt in sorted({r["point"] for r in rungs}, key=lambda p: abs(p - row["line"])):
        ok = [r for r in rungs if r["point"] == pt and MIN_PRICE <= r["price"] <= MAX_PRICE and in_range(r["price"])]
        if ok:
            best = max([r for r in ok if altlines._preferred(r["book"])] or ok, key=lambda r: r["price"])
            return {**best, "books_checked": sorted({r["book"] for r in rungs if r["point"] == pt})}
    return None


ORIGINAL = ("pick", "market", "side", "line", "price", "implied", "fair", "prob", "ev", "book", "source_name",
            "source_url", "fetched_from", "read_at", "books_checked", "bucket")


def move(row, rung, odds, why_original, segments, units, brain=None):
    """The alt prop version of a main-line prop row; the main line rides along for the shadow tracker.
    The rung is rated at its own price: its implied chance with the main line's margin taken out (books post alt
    ladders one-sided), then his model's nudge on top, so the chance and EV he quotes are for the alt line."""
    from . import brain as B
    from .joeyprops import pick_text
    new = dict(row, forced=False, fallback=False, prop_of_day=False)
    new.pop("alt_ladder", None)
    fair = round(min(0.99, implied(rung["price"]) * row["fair"] / row["implied"]), 4) if row.get("implied") else \
        round(implied(rung["price"]), 4)
    prob = B.model_prob(brain, {"fair": fair, "features": row["features"]}) if brain else fair
    new.update(fair=fair, prob=round(prob, 4), ev=round(B.ev(prob, rung["price"]), 4))
    new[KEY] = {"original": {**{k: row.get(k) for k in ORIGINAL}, "segments": segments}, "why_original": why_original,
                "rank": row.get("over_rank")}
    url = odds["url"]
    new.update(line=rung["point"], price=rung["price"], implied=round(implied(rung["price"]), 4), book=rung["book"],
               source_name=SOURCE, source_url=url, fetched_from=url, read_at=odds["read_at"],
               books_checked=[f"{b} ({SOURCE})" for b in rung["books_checked"]], bucket=odds_bucket(rung["price"]),
               pick=pick_text(row["player"], row["side"], rung["point"], row["prop"]["label"]), units=units)
    return new


def trial(st):
    t = st.setdefault(TRIAL, {})
    t.setdefault("status", "active")
    t.setdefault("target", TRIAL_SIZE)
    t.setdefault("skipped", [])
    return t


def apply(bot, st, card, cands, now, label, ladder=None, budget=CREDIT_BUDGET):
    """Move Joey's two best-ranked props up to their +200 rung, in place of his two lowest-ranked game picks.
    `cands`: the main-line props priced today (joeyprops.candidates). Returns (card, note)."""
    t = trial(st)
    if t["status"] != "active" or not card:
        return card, None
    t.setdefault("started", label)

    def skip(why):
        print(f"  Alt prop trial skipped for {label}: {why}")
        if not any(s["date"] == label for s in t["skipped"]):
            t["skipped"].append({"date": label, "why": why})
        return card, f"No alt props today: {why}."

    game = [i for i, r in enumerate(card) if r.get("market") not in ("PROP", "SHOTS") and not r.get("taco")]
    if not game:
        return skip("no game picks on his card to swap out")
    if ladder is None:
        if not altlines.api_key():
            return skip("no ODDS_API_KEY set")
        left = altlines.CREDITS["left"]
        if left is not None and left < props.MIN_CREDITS:
            return skip(f"{props.PAUSED} ({left} left)")
        ladder = ladder_odds
    on_card = {r.get("player") for r in card if r.get("player")}
    cands = [c for c in cands or [] if c["player"] not in on_card and c["league"] in altlines.SPORTS]
    if not cands:
        return skip("no player props priced today")
    from . import brain as B
    # alt ladders run up from the main line (books post overs only), so the trial takes his best-ranked overs
    rows = sorted([r for r in bot.evaluate(cands, st["brain"]) if r["side"] == "over"],
                  key=lambda r: (-r["score"], -r["prob"], r["pick"]))
    chosen, players, spent, got = [], set(), 0, {}
    for r in rows:
        if len(chosen) >= PICKS:
            break
        if r["player"] in players:
            continue
        k = (r["league"], odds_event(r), r["prop"]["market"])
        if k not in got:
            if spent >= budget:
                break                   # strictly in his order: never skip ahead to a cheaper, lower-ranked prop
            used0 = altlines.CREDITS["used"]
            try:
                got[k] = ladder(*k)
            except Exception as e:      # one bad read never sinks the card
                print(f"  Alt prop read failed for {r['pick']} ({type(e).__name__})")
                got[k] = None
            spent += (altlines.CREDITS["used"] - used0) if ladder is ladder_odds else 1
        odds = got[k]
        rung = find_rung(r, odds) if odds else None
        if rung:
            chosen.append((r, rung, odds))
            players.add(r["player"])
            r["over_rank"] = rows.index(r) + 1
    if not chosen:
        return skip("no +200 alt rung on any of his top props")
    each = round(DAILY_RISK / len(chosen), 2)
    picks = [move(r, rung, odds, bot.reasoning(dict(r, alt_ladder=True), st["brain"], f"{bot.slug}{r['event_id']}{label}alt"),
                  B.segment_keys(r), each, st["brain"]) for r, rung, odds in chosen]
    if label and label >= CARD_RISK_FROM:
        # from then on the 10u covers his whole card (spread_card), so an alt prop starts at his own stake for it
        graded = sorted([p for p in st["picks"] if p["result"] in ("win", "loss", "push")], key=lambda p: p["start"])
        for p in picks:
            p["units"] = bot.stake(p, p["prob"], p["ev"], p.get("seg_mult", 1.0), graded)
    out = list(card)
    for i in sorted(game[-len(picks):], reverse=True):
        print(f"    (alt prop in place of {out[i]['pick']})")
        del out[i]
    for p in picks:
        print(f"  Alt prop: {p['pick']} {p['price']:+d} {p['units']:g}u (from {p[KEY]['original']['pick']} "
              f"{p[KEY]['original']['price']:+d})")
    return out + picks, None


def spread_card(card, label, total=DAILY_RISK):
    """From CARD_RISK_FROM on, Joey risks exactly `total` units a day across his whole card: every pick keeps his own
    sizing relative to the others, scaled so the card adds up to `total`, in STEP-unit pieces (never under FLOOR).
    Rounding leftovers go to the picks that lost the most to rounding, so the total is always exact."""
    if not card or not label or label < CARD_RISK_FROM:
        return card
    steps, floor = round(total / STEP), round(FLOOR / STEP)
    if floor * len(card) > steps:
        floor = 0
    weights = [max(float(p.get("units") or 1.0), 0.01) for p in card]
    raw = [w / sum(weights) * steps for w in weights]
    got = [max(floor, int(r)) for r in raw]
    order = sorted(range(len(card)), key=lambda i: raw[i] - got[i], reverse=True)
    i = 0
    while sum(got) < steps:
        got[order[i % len(order)]] += 1
        i += 1
    while sum(got) > steps:      # floors pushed it over: take back from the biggest stakes
        j = max((k for k in range(len(got)) if got[k] > max(floor, 1)), key=lambda k: got[k] - raw[k])
        got[j] -= 1
    return [dict(p, units=g * STEP) for p, g in zip(card, got)]


def shadow(p):
    """The main line of an alt prop, as a gradeable pick at the same stake."""
    o = p[KEY]["original"]
    return {**p, **{k: v for k, v in o.items() if k in ("market", "side", "line", "price", "pick")}}


def tracker(st, today=None):
    return altlines.tracker(st, today, key=KEY, start=trial)


STYLE = (" Alt prop trial: each day his two best-ranked player prop overs are moved up the alt ladder to the first +200 "
         "rung (his whole card risks 10u a day, spread by his own sizing), and the main lines are tracked alongside until at least 20 have been graded.")


def style(st):
    return STYLE if (st.get(TRIAL) or {}).get("status", "active") == "active" else ""
