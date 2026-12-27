"""Joey Chestnut Bot's alt prop trial (from Dec 19, 2026; it follows the alt-line trial, which ended Dec 17).

Every day his two best-ranked player prop overs (his own model's ranking of the main-line props priced that day; the
books' alt ladders only run up, overs only) that have an alt line at +200 or better are moved up the alt ladder: the first rung from the main line that reaches +200 (the
smallest move), same player, same stat, same side. They replace his two lowest-ranked game picks, so his card size
doesn't change. Through Dec 20, 2026 the two alt props split DAILY_RISK units between them (5u each, or all 10u on one).
From CARD_RISK_FROM (Dec 21, 2026) Joey sizes each alt prop himself from his alt prop record (alt_units: 5u until he
has a read, then 1-5u by how they've done), and his WHOLE card risks at least DAILY_RISK (10u) a day, no matter what:
when the card comes up short, spread_card scales his other picks up to make 10u. No +200 rung on any of his props (or no key, or no credits): the day is skipped.

The main line of every alt prop rides along on the pick (`alt_prop.original`) and is graded alongside it at the same
stake, never counted in his record. Same exit rule as the alt-line trial: after TRIAL_SIZE graded alt props, the first
time the original lines' running units are ahead, the trial ends for good.

Alt ladders come from The Odds API's "_alternate" player prop markets, event by event (1 credit per market read), so
only the stat of each candidate is read and reading stops at CREDIT_BUDGET credits a day.
"""
import re
import urllib.parse
from datetime import datetime, timezone

from . import altlines, espnprops, joeyprops, props
from .odds import implied, in_range, odds_bucket

MIN_PRICE = 200
MAX_PRICE = 1000
PICKS = 2
DAILY_RISK = 10.0
CARD_RISK_FROM = "2026-12-21"   # from this card on: alt props a flat ALT_UNITS each, and his card never under DAILY_RISK
ALT_UNITS = 5.0                 # the most he puts on one alt prop
LEARN_AFTER = 5                 # graded alt props before his record moves his stake off ALT_UNITS
STEP = 0.5
TRIAL_SIZE = 20
CREDIT_BUDGET = 6
KEY, TRIAL = "alt_prop", "alt_prop_trial"
SOURCE = "The Odds API"


def alt_market(market):
    return market + "_alternate"


def ladder_odds(league, event_id, market):
    """One player prop's alt ladder for one event. Costs 1 credit (nothing when cached this run). An "espn:" id reads
    ESPN's DraftKings milestones instead: free."""
    if str(event_id).startswith("espn:"):
        return espnprops.event_odds(league, str(event_id)[5:])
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
    if (row.get("source_name") or "").startswith("ESPN"):
        return "espn:" + str(row["event_id"])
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
               source_name=odds.get("source") or SOURCE, source_url=url, fetched_from=url, read_at=odds["read_at"],
               books_checked=[f"{b} ({odds.get('source') or SOURCE})" for b in rung["books_checked"]], bucket=odds_bucket(rung["price"]),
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
        left = altlines.CREDITS["left"]
        odds_ok = bool(altlines.api_key()) and (left is None or left >= joeyprops.MIN_CREDITS)
        if not odds_ok:          # ESPN's ladders are free: only props read from ESPN can still climb
            cands = [c for c in cands or [] if (c.get("source_name") or "").startswith("ESPN")]
            if not cands:
                return skip("no ODDS_API_KEY set" if not altlines.api_key() else f"{props.PAUSED} ({left} left)")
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
        try:
            k = (r["league"], odds_event(r), r["prop"]["market"])
        except Exception as e:          # looking the event up can fail too, and that never sinks the card either
            print(f"  Alt prop event lookup failed for {r['pick']} ({type(e).__name__})")
            continue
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
        units, why = alt_units(st)  # from then on Joey sizes alt props from his own alt prop record (up to 5u)
        for p in picks:
            p["units"] = units
            p[KEY]["stake_why"] = why
    out = list(card)
    for i in sorted(game[-len(picks):], reverse=True):
        print(f"    (alt prop in place of {out[i]['pick']})")
        del out[i]
    for p in picks:
        print(f"  Alt prop: {p['pick']} {p['price']:+d} {p['units']:g}u (from {p[KEY]['original']['pick']} "
              f"{p[KEY]['original']['price']:+d})")
    return out + picks, None


def alt_units(st):
    """Joey's stake on each alt prop, his own call from what his alt props have done (from CARD_RISK_FROM on).
    Until LEARN_AFTER have been graded he keeps them at ALT_UNITS (5u). After that the stake follows their ROI
    (units won per unit risked): +10% or better 5u, break-even or better 4u, down to -25% 3u, down to -50% 2u,
    worse 1u; and 1u less (never under 1u) while the main lines he moved off are doing better than the alts.
    Returns (units, why)."""
    done = [p for p in st.get("picks", []) if p.get(KEY) and p.get("result") in ("win", "loss")]
    t = st.get(TRIAL) or {}
    if len(done) < LEARN_AFTER:
        return ALT_UNITS, f"{len(done)} of {LEARN_AFTER} alt props graded: holding at {ALT_UNITS:g}u until he has a read"
    risked = sum(p["units"] for p in done)
    roi = sum(p["pl"] for p in done) / risked if risked else 0.0
    u = 5.0 if roi >= 0.10 else 4.0 if roi >= 0 else 3.0 if roi >= -0.25 else 2.0 if roi >= -0.5 else 1.0
    behind = (t.get("original") or {}).get("units", 0) > (t.get("alt") or {}).get("units", 0)
    if behind:
        u = max(1.0, u - 1)
    why = f"alt props {roi * 100:+.0f}% ROI over {len(done)} graded" + ("; main lines doing better" if behind else "")
    return min(u, ALT_UNITS), f"{why}: {min(u, ALT_UNITS):g}u each"


def spread_card(card, label, total=DAILY_RISK):
    """From CARD_RISK_FROM on, Joey risks at least `total` units a day across his whole card. Alt props stay at
    ALT_UNITS each; when the card adds up to less than `total` (one alt prop or none that day), his other picks are
    scaled up, keeping his own sizing between them, in STEP-unit pieces, until the card is exactly `total`.
    A card already at or over `total` (two alt props) is left as he staked it."""
    if not card or not label or label < CARD_RISK_FROM:
        return card
    units = [float(p.get("units") or 0) for p in card]
    if sum(units) >= total - 1e-9:
        return card
    grow = [i for i, p in enumerate(card) if KEY not in p] or list(range(len(card)))
    fixed = sum(u for i, u in enumerate(units) if i not in grow)
    steps = round((total - fixed) / STEP)
    w = [max(units[i], STEP) for i in grow]
    raw = [x / sum(w) * steps for x in w]
    got = [max(round(units[i] / STEP), int(r)) for i, r in zip(grow, raw)]   # never below his own stake
    order = sorted(range(len(grow)), key=lambda k: raw[k] - got[k], reverse=True)
    k = 0
    while sum(got) < steps:
        got[order[k % len(order)]] += 1
        k += 1
    out = [dict(p) for p in card]
    for i, g in zip(grow, got):
        out[i]["units"] = g * STEP
    return out


def shadow(p):
    """The main line of an alt prop, as a gradeable pick at the same stake."""
    o = p[KEY]["original"]
    return {**p, **{k: v for k, v in o.items() if k in ("market", "side", "line", "price", "pick")}}


def tracker(st, today=None):
    return altlines.tracker(st, today, key=KEY, start=trial)


STYLE = (" Alt prop trial: each day his two best-ranked player prop overs are moved up the alt ladder to the first +200 "
         "rung, up to 5u each by his own read of how they've done (his whole card risks at least 10u a day), and the main lines are tracked alongside until at least 20 have been graded.")


def style(st):
    return STYLE if (st.get(TRIAL) or {}).get("status", "active") == "active" else ""
