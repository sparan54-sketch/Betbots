"""Ledger, grading, learning loop and announcements."""
import json
import os
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from . import brain as B
from . import altlines, altprops, bigboys, bo3, cartel, ceo, duel, espn, gunnin, joeyprops, monkey, pricing, props
from . import altspreads, debate
from .features import candidates
from .odds import MAX_ODDS, MIN_ODDS, fmt, profit_per_unit
from .personas import BOTS, DISCLAIMER

ET = ZoneInfo("America/New_York")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA = os.path.join(ROOT, "docs", "data")


# ---------------------------------------------------------------- storage
def load(bot, data_dir):
    path = os.path.join(data_dir, f"{bot.slug}.json")
    if os.path.exists(path):
        with open(path) as f:
            st = json.load(f)
        for k, v in bot.prior.items():  # new features added later start at their prior
            st["brain"]["prior"].setdefault(k, v)
            st["brain"]["weights"].setdefault(k, v)
        return st
    return {"bot": {}, "picks": [], "brain": B.new_brain(bot.prior)}


# Day one of the competition: every bot's record counts from here. Picks made before it are kept in "preseason"
# (shown, never counted in records, units, standings or the Joey-vs-Kok form numbers).
SEASON_START = "2026-12-07"

# Records reset (announced Dec 18): from Dec 19, every bot's record (W-L, units, ROI) counts only picks dated on or
# after this day. Nothing is deleted: every pick stays in the ledger and match history, and the brain (weights,
# memory, lessons) is untouched. Gunnin' and Israeli CEO Bot keep their records, and Marty's frozen jail-time record stays as it was.
RECORD_RESET = "2026-12-19"
RESET_KEEPS_RECORD = {"gunnin", "marty", "ceo"}


def record_picks(slug, picks):
    """The picks that count toward a bot's record: since the reset once its first post-reset card is out."""
    if slug in RESET_KEEPS_RECORD or not any(p["date"] >= RECORD_RESET for p in picks):
        return picks
    return [p for p in picks if p["date"] >= RECORD_RESET]


def save(bot, st, data_dir, now):
    if bot.slug == "joey":   # alt-line trial: running totals and the exit rule, recomputed from the ledger
        altlines.tracker(st, now.astimezone(ET).strftime("%Y-%m-%d"))
        altprops.tracker(st, now.astimezone(ET).strftime("%Y-%m-%d"))
    st["bot"] = {"slug": bot.slug, "name": bot.name, "nickname": bot.nickname, "tagline": bot.tagline,
                 "style": bot.style + (altlines.style(st) + altprops.style(st) + altspreads.style(st) if bot.slug == "joey" else ""), "disclaimer": DISCLAIMER}
    # a bot's PROMPT stays private: it drives the bot's picks but is never written to the public data
    if bot.slug == "monkey":
        st["b2b_trend"] = {lg: monkey.b2b_trend(st, lg) for lg in monkey.B2B_LEAGUES}
    st.pop("_drops", None)
    st.pop("_equalized", None)
    st.pop("_mix", None)
    st.pop("_cs2_note", None)
    st.pop("_early", None)
    st.pop("_scores", None)
    st.pop("_tired", None)
    for k in ("_withdrawn", "_no_call", "_card_total", "_alt_note", "_props_note", "_prop_note", "_gun_note", "_prop_cands", "_pool"):
        st.pop(k, None)
    st["updated"] = now.isoformat()
    st["season_start"] = SEASON_START
    if bot.slug not in RESET_KEEPS_RECORD:
        st["record_start"] = RECORD_RESET
    else:
        st.pop("record_start", None)
    st["summary"] = summarize(record_picks(bot.slug, st["picks"]))
    os.makedirs(data_dir, exist_ok=True)
    with open(os.path.join(data_dir, f"{bot.slug}.json"), "w") as f:
        json.dump(st, f, indent=1)


def summarize(picks):
    g = [p for p in picks if p["result"] in ("win", "loss", "push")]
    w = sum(p["result"] == "win" for p in g)
    l = sum(p["result"] == "loss" for p in g)
    risked = sum(p["units"] for p in g)
    pl = round(sum(p["pl"] for p in g), 2)
    return {"wins": w, "losses": l, "pushes": len(g) - w - l,
            "voids": sum(p["result"] == "void" for p in picks),
            "pending": sum(p["result"] is None for p in picks),
            "units": pl, "risked": round(risked, 2),
            "roi": round(pl / risked, 4) if risked else 0.0,
            "win_pct": round(w / (w + l), 4) if w + l else 0.0}


# ---------------------------------------------------------------- grading
def grade_pick(p, home, away):
    side = p["side"]
    if p["market"] == "TOTAL":
        diff = (home + away) - p["line"]
        diff = diff if side == "over" else -diff
    elif side == "draw":
        diff = 1 if home == away else -1
    else:
        mine, opp = (home, away) if side == "home" else (away, home)
        diff = mine - opp + (p["line"] if p["market"] == "SPREAD" else 0)
        if p["market"] == "ML" and mine == opp and p["league"] in espn.LEAGUES and \
                espn.LEAGUES[p["league"]][2] == "soccer":
            diff = -1  # 3-way moneyline: a draw loses a team bet
    res = "win" if diff > 0 else "loss" if diff < 0 else "push"
    p["result"] = res
    p["pl"] = round(p["units"] * profit_per_unit(p["price"]), 3) if res == "win" else (
        -p["units"] if res == "loss" else 0.0)
    p["final"] = f"{p['matchup'].split(' @ ')[0]} {away}, {p['matchup'].split(' @ ')[1]} {home}"


def fetch_result(p):
    if p["source"] == "duel":
        return bo3.result(p)
    if p["source"] == "tennis":      # Gunnin's tennis match winners: ESPN's ATP/WTA scoreboards
        return gunnin.tennis_result(p)
    if p.get("market") == "PROP" and (p.get("prop") or {}).get("anytime"):   # Gunnin's anytime goal / TD props
        return gunnin.anytime_result(p)
    if (p.get("prop") or {}).get("first_basket"):   # Big Boys' first basket: ESPN play-by-play
        return bigboys.first_basket_result(p)
    if p.get("market") == "SHOTS":   # Kok's NHL shots props: the player's shots on goal from ESPN's box score
        return props.result(p)
    if p.get("market") == "PROP":    # Joey's player prop of the day: the player's stat from ESPN's box score
        return joeyprops.result(p)
    return espn.result(p["league"], p["event_id"])


def h2h_result(p, others):
    """Marty's Joey-vs-Kok call: settles only once every pick on both bots' cards for that day has settled.
    More units wins; equal units (including both cards fully voided) is a push."""
    h = p["h2h"]
    tot = {}
    for k in ("joey", "kok"):
        ids = set(h[f"{k}_ids"])
        mine = [x for x in (others.get(k) or {}).get("picks", []) if x["id"] in ids]
        if len(mine) < len(ids):
            return {"status": "void", "detail": f"{k} card missing from the ledger"}
        if any(x["result"] is None for x in mine):
            return {"status": "pending", "detail": f"waiting on {k}'s card"}
        tot[k] = round(sum(x["pl"] for x in mine if x["result"] != "void"), 2)
    d = tot["joey"] - tot["kok"]
    d = d if p["side"] == "joey" else -d
    return {"status": "final", "outcome": "win" if d > 0.004 else "loss" if d < -0.004 else "push",
            "detail": f"Joey {tot['joey']:+.2f}u, Kok {tot['kok']:+.2f}u"}


def settle_direct(p, r):
    """Apply a result that already says win/loss/push (CS2 from bo3.gg, the matchup call)."""
    res = r["outcome"]
    p["result"] = res
    p["pl"] = round(p["units"] * profit_per_unit(p["price"]), 3) if res == "win" else (
        -p["units"] if res == "loss" else 0.0)
    p["final"] = r.get("detail", "")


def grade(bot, st, now, results=None, others=None):
    """Grade pending picks whose games should be over. Returns newly graded picks.
    `others` holds the other bots' ledgers, needed to settle Marty's Joey-vs-Kok call."""
    newly = []
    for p in st["picks"]:
        if p["result"] is not None:
            continue
        start = espn.parse_time(p["start"])
        house = p.get("source") == "house"
        if house and others is None:
            continue
        if not house and results is None and now < start + timedelta(hours=2):
            continue
        try:
            if house:
                r = h2h_result(p, others)
            else:
                r = results[p["event_id"]] if results is not None else fetch_result(p)
        except Exception as e:
            print(f"  ! could not grade {p['pick']}: {e}")
            continue
        if r["status"] == "final" and "outcome" in r:
            settle_direct(p, r)
            if p.get("alt_prop") and r.get("shadow"):   # alt prop trial: the main line, same stake (tracked only)
                sh = altprops.shadow(p)
                if r["shadow"].get("outcome"):
                    settle_direct(sh, r["shadow"])
                else:
                    sh.update(result="void", pl=0.0)
                p["alt_prop"]["original"].update(result=sh["result"], pl=sh["pl"])
        elif r["status"] == "final":
            grade_pick(p, r["home"], r["away"])
            if p.get("alt"):     # alt-line trial: grade the original line too, same stake (tracked, never counted)
                sh = altlines.shadow(p)
                grade_pick(sh, r["home"], r["away"])
                p["alt"]["original"].update(result=sh["result"], pl=sh["pl"])
            if p.get("alt_spread"):     # Joey's alt spreads: the line he moved off, same stake (tracked only)
                sh = altspreads.shadow(p)
                grade_pick(sh, r["home"], r["away"])
                p["alt_spread"]["original"].update(result=sh["result"], pl=sh["pl"])
        elif r["status"] == "void" or now > start + timedelta(days=6 if house else 4):
            p.update(result="void", pl=0.0, final=r.get("detail", "no result"))
            for k in ("alt", "alt_prop", "alt_spread"):
                if p.get(k):
                    p[k]["original"].update(result="void", pl=0.0)
        else:
            continue
        p["graded_at"] = now.isoformat()
        newly.append(p)
    before = {"w": dict(st["brain"]["weights"]),
              "segs": {k: dict(v) for k, v in st["brain"]["segments"].items()}}
    for p in sorted(newly, key=lambda x: x["start"]):
        # an alt pick teaches the brain from its original line: that's the line Joey's model actually rated
        k = "alt" if p.get("alt") else "alt_prop" if p.get("alt_prop") else "alt_spread" if p.get("alt_spread") else None
        sh = altlines.shadow(p) if k == "alt" else altprops.shadow(p) if k == "alt_prop" else \
            altspreads.shadow(p) if k else None
        B.learn(st["brain"], {**sh, "result": p[k]["original"].get("result"), "pl": p[k]["original"].get("pl") or 0.0,
                              "segments": p[k]["original"]["segments"]} if k else p)
    if newly:
        reflect(bot, st, newly, now, before)
    return newly


def reflect(bot, st, newly, now, before=None):
    """Write the bot's takeaways from the latest results into its lesson log: a one-line summary plus a
    structured list of every adjustment (results, each signal weight that moved, sizing changes, hot/cold
    spots) that the dashboard turns into explained bullet points."""
    br = st["brain"]
    date = now.astimezone(ET).strftime("%Y-%m-%d")
    g = [p for p in newly if p["result"] != "void"]
    w = sum(p["result"] == "win" for p in g)
    l = sum(p["result"] == "loss" for p in g)
    pl = sum(p["pl"] for p in g)
    parts = [f"Graded {len(g)}: {w}-{l}-{len(g) - w - l}, {pl:+.2f}u."]
    prev = br["weight_history"][-1]["w"] if br["weight_history"] else br["prior"]
    k = max(br["weights"], key=lambda k: abs(br["weights"][k] - prev.get(k, 0)))
    d = br["weights"][k] - prev.get(k, 0)
    # El Chapo's Spanish lesson: taken here, before the loops below reuse the name k
    moved_es = (cartel.FEATURES_ES.get(k, k), prev.get(k, 0), br["weights"][k]) if abs(d) > 0.004 else None
    names = {"move": "line movement", "rec": "team records", "dog": "underdogs", "home": "home teams",
             "over": "overs", "long": "longshots"}
    names.update(getattr(bot, "feature_names", {}))
    if abs(d) > 0.004:
        parts.append(f"Trusting {names[k]} {'more' if d > 0 else 'less'} now "
                     f"(weight {prev.get(k, 0):+.3f} -> {br['weights'][k]:+.3f}).")
    best, worst = B.best_and_worst(br)
    if worst and worst[0] < -2:
        s = worst[2]
        parts.append(f"Cold spot: {worst[1]} ({s['w']}-{s['l']}, {s['pl']:+.1f}u). Sizing it down.")
    if best and best[0] > 2:
        s = best[2]
        parts.append(f"Hot spot: {best[1]} ({s['w']}-{s['l']}, {s['pl']:+.1f}u). Leaning in.")
    items = [{"kind": "results", "n": len(g), "w": w, "l": l, "p": len(g) - w - l, "pl": round(pl, 2),
              "picks": [{"pick": p["pick"], "price": p["price"], "units": p["units"], "result": p["result"],
                         "pl": round(p["pl"], 2), "final": p.get("final", "")} for p in g]}]
    if before:
        moved = sorted(((k, before["w"].get(k, 0), br["weights"][k]) for k in br["weights"]),
                       key=lambda t: -abs(t[2] - t[1]))
        for k, old, new in moved:
            if abs(new - old) < 0.002:
                continue
            carrying = [p for p in g if abs(p["features"].get(k, 0)) > 1e-9]
            items.append({"kind": "weight", "feature": k, "name": names[k], "old": round(old, 4), "new": round(new, 4),
                          "n": len(carrying), "w": sum(p["result"] == "win" for p in carrying),
                          "l": sum(p["result"] == "loss" for p in carrying)})
        touched = {k for p in g for k in p.get("segments", [])}
        segs = []
        for k in touched:
            s0 = before["segs"].get(k) or {"n": 0, "w": 0, "l": 0, "p": 0, "risked": 0.0, "pl": 0.0}
            s1 = B.seg_stats(br, k)
            f0, f1 = B.seg_factor(s0), B.seg_factor(s1)
            if abs(f1 - f0) >= 0.02:
                segs.append((abs(f1 - f0), {"kind": "segment", "key": k, "w": s1["w"], "l": s1["l"], "p": s1["p"],
                                            "pl": round(s1["pl"], 2), "before": round(f0, 3), "after": round(f1, 3)}))
        items += [it for _, it in sorted(segs, key=lambda t: -t[0])[:5]]
    if worst and worst[0] < -2:
        s = worst[2]
        items.append({"kind": "cold", "key": worst[1], "w": s["w"], "l": s["l"], "pl": round(s["pl"], 2)})
    if best and best[0] > 2:
        s = best[2]
        items.append({"kind": "hot", "key": best[1], "w": s["w"], "l": s["l"], "pl": round(s["pl"], 2)})
    if getattr(bot, "spanish", False):
        parts = [cartel.lesson_es(g, moved_es, worst, best)]
    B.add_lesson(br, date, f"{bot.lesson_prefix} " + " ".join(parts), items=items)
    B.snapshot_weights(br, date)


# ---------------------------------------------------------------- picking
def gather_slate(now, hours):
    local = now.astimezone(ET)
    dates = sorted({(local + timedelta(days=i)).strftime("%Y%m%d") for i in range(0, 1 + hours // 24 + 1)})
    games = espn.slate(dates, unpriced=True)
    lo, hi = now + timedelta(minutes=10), now + timedelta(hours=hours)
    games = [g for g in games if g["state"] == "pre" and lo <= espn.parse_time(g["start"]) <= hi]
    # games ESPN hasn't priced yet get their line from Action Network, or are left out
    # a game no sportsbook has priced (mostly women's college basketball) can take its board from Kalshi
    return [g for g in games if g["markets"] or pricing.board_from_actionnet(g) or pricing.board_from_kalshi(g)]


OPPOSITE = {"home": "away", "away": "home", "over": "under", "under": "over"}


def verified_candidates(games, taken, lo=MIN_ODDS, hi=MAX_ODDS):
    """Every candidate side, priced from a page we actually read, inside the bot's odds range lo..hi.
    Returns (candidates, drop reasons)."""
    out, drops = [], {}
    for g in games:
        if g["event_id"] in taken:
            continue
        quotes = pricing.gather(g)
        pub, page = pricing.public(g)
        for c in candidates(g, lo, hi):
            v, why = pricing.verify(c, quotes, lo, hi)
            if v:
                p = pub.get(f"{v['market']}|{v['side']}")
                if p:
                    v["public"] = {**p, "source_url": page["url"], "read_at": page["read_at"]}
                    o = pub.get(f"{v['market']}|{OPPOSITE.get(v['side'])}")
                    if o:  # the other side's split, for the Public Fade (soccer moneylines also have a draw)
                        v["public"]["other"] = {"tickets": o["tickets"], "money": o["money"]}
                v["features"] = {**v["features"], "sharp": pricing.sharp_score(p, v.get("raw_move", 0.0))}
                out.append(v)
            else:
                drops[why] = drops.get(why, 0) + 1
    return out, drops


def cs2_candidates(now, hours):
    """Marty's CS2 board: every gradeable Duel market in the window, with bo3.gg stats attached.
    Returns (candidates, drop reasons, problem note or None). Never raises: a dead feed means fallback."""
    games, problem = duel.slate(now, hours)
    if problem:
        return [], {}, problem
    cands, drops = [], {}
    for g in games:
        c, d = duel.candidates(g)
        cands += c
        for k, v in d.items():
            drops[k] = drops.get(k, 0) + v
    note = bo3.annotate(cands, games, now, hours) if cands else None
    if note:
        return [], drops, note
    keep = [c for c in cands if c.get("bo3")]
    if len(keep) < len(cands):
        drops["no bo3.gg match to grade it"] = drops.get("no bo3.gg match to grade it", 0) + len(cands) - len(keep)
    return keep, drops, None


def house_pick(bot, games, taken):
    """Kok's Devils rule: (verified Devils play or None, note for his write-up or None). Moneyline when it's inside his
    range; the -1.5 puck line when the moneyline is worse than his floor; nothing when it's above his ceiling.
    The Devils' prices are read with no range limit first, so the rule can see a -280 moneyline."""
    team = bot.HOUSE_TEAM
    g = next((g for g in games if g["league"] == "NHL" and g["event_id"] not in taken and not g.get("historical")
              and team in (g["away"]["name"], g["home"]["name"])), None)
    if not g:
        return None, None
    mine = [c for c in verified_candidates([g], taken, -100000, 100000)[0] if c.get("team") == team]
    ml = next((c for c in mine if c["market"] == "ML"), None)
    lo, hi = bot.odds_range
    if not ml:
        return None, "The Devils play tonight, but there's no verified Devils moneyline, so no Devils bet."
    if lo <= ml["price"] <= hi:
        return ml, None
    if ml["price"] < lo:
        pl = next((c for c in mine if c["market"] == "SPREAD" and c["line"] == -1.5), None)
        if pl:
            return pl, None
        return None, (f"Devils moneyline is {fmt(ml['price'])}, past {fmt(lo)}, and there's no verified Devils -1.5 "
                      f"puck line, so no Devils bet tonight.")
    return None, (f"The Devils are {fmt(ml['price'])} tonight, above Kok's {fmt(hi)} ceiling, so no Devils bet; that "
                  f"slot goes back to women's college basketball.")


def choose(bot, st, games, extra=None):
    """A bot's ranked, verified selections (best first). Nothing is recorded yet.
    `extra` is a list of already-verified candidates (Marty's CS2 board) and their drop reasons."""
    taken = {p["event_id"] for p in st["picks"]}
    lo, hi = bot.odds_range
    if bot.slug != "cartel":    # leagues added for El Chapo de Whíte Gauncho Bot alone never reach the other bots
        games = [g for g in games if g["league"] not in cartel.ONLY_HIS]
    cands, drops = verified_candidates(games, taken, lo, hi)
    st.pop("_props_note", None)
    if bot.slug == "cartel" and not any(g.get("historical") for g in games):
        # his NBA player props: the same Odds API reads as Joey's (a game either of them read this run is free)
        nba = [g for g in games if g["league"] == "NBA"]
        pc, note = joeyprops.candidates(nba, taken, lo, hi, budget=cartel.PROP_BUDGET) if nba else ([], None)
        cands += pc
        if note:
            print(f"  El Chapo de Whíte Gauncho Bot props: {note}")
    if bot.slug == "angry" and not any(g.get("historical") for g in games):
        # The Little Angry Bot likes birthday boys: NBA player props from ESPN (free), read with each player's birthday
        from . import espnprops
        for g in games:
            if g["league"] in espnprops.LEAGUES and g["event_id"] not in taken:
                got = espnprops.event_odds(g["league"], g["event_id"])
                if got:
                    cands += joeyprops._rows(g, got, lo, hi, espnprops.SOURCE)
    if bot.plan:
        # Kok: women's college basketball + NHL shots props every night, plus the Devils when they play. The rest of
        # the board stays in reach only to fill a thin night up to 7 (see KokGobler.select).
        house, house_note = house_pick(bot, games, taken)
        pc, pd, note = props.candidates(games, taken, lo, hi)
        cands += pc
        for k, v in pd.items():
            drops[f"NHL shots: {k}"] = drops.get(f"NHL shots: {k}", 0) + v
        if note:
            st["_props_note"] = note
            print(f"  {note}")
        st["_drops"] = drops
        graded = sorted([p for p in st["picks"] if p["result"] in ("win", "loss", "push")], key=lambda p: p["start"])
        st["_pool"] = cands
        card = bot.select(cands, st["brain"], graded, house=house, paused=props.paused(note))
        st["_mix"] = dict(bot.last_mix, house_note=house_note, props_note=note)
        return card
    if bot.slug == "gunnin" and not any(g.get("historical") for g in games):
        cands = [gunnin.narrate(c) for c in cands]   # his stories: due, hot, too obvious
    if bot.slug == "bigboys":
        # props first (read now, after Kok, so NHL games Kok already read cost nothing more); his only game lines
        # are the big side's, kept for topping up a thin props board
        cands = [] if any(g.get("historical") for g in games) else bigboys.big_sides(cands, games)
        extra = extra() if callable(extra) else extra
    if extra:
        ec, ed = extra[0], extra[1]
        if bot.slug == "gunnin":
            ec = [gunnin.narrate(c) for c in ec]
        if len(extra) > 2 and extra[2]:
            st["_gun_note"] = extra[2]
        cands += [c for c in ec if c["event_id"] not in taken]
        tag = "CS2" if bot.slug in ("marty", "monkey") else "Extras"
        for k, v in ed.items():
            drops[f"{tag}: {k}"] = drops.get(f"{tag}: {k}", 0) + v
    if bot.slug == "monkey" and not any(g.get("historical") for g in games):
        # his orders: tier-1 CS2 only, soccer only in his seven leagues, nothing past +400; then the Score Sheet and the
        # back-to-back read on everything that's left
        fam = {g["event_id"]: g.get("family") for g in games}
        kept = [c for c in cands if monkey.allowed(c, fam)]
        if len(kept) < len(cands):
            drops["his orders (tier-1 CS2 only, soccer only in his seven leagues, +400 max)"] = len(cands) - len(kept)
        cands, st["_scores"], st["_tired"] = monkey.annotate(kept, games)
        bot.trend = monkey.b2b_trend(st)
    st["_drops"] = drops
    graded = sorted([p for p in st["picks"] if p["result"] in ("win", "loss", "push")], key=lambda p: p["start"])
    st["_pool"] = cands
    card = bot.select(cands, st["brain"], graded)
    if getattr(bot, "last_note", None):
        st["_gun_note"] = " ".join(x for x in (st.get("_gun_note"), bot.last_note) if x)
    return card


def record(bot, st, chosen, now, label=None):
    label = label or now.astimezone(ET).strftime("%Y-%m-%d")
    picks = []
    for r in chosen:
        p = {k: r[k] for k in ("event_id", "source", "league", "league_name", "start", "matchup", "market", "side",
                               "team", "pick", "line", "open_line", "price", "open_price", "implied", "fair",
                               "prob", "ev", "units", "signal", "bucket", "features", "forced", "seg_mult",
                               "book", "source_name", "source_url", "fetched_from", "read_at", "books_checked")}
        p["fallback"] = bool(r.get("fallback"))
        p["wildcard"] = bool(r.get("wildcard"))
        for k in ("pick_en", "love", "market_label", "market_id", "spec", "mapnr", "duel_id", "competitors", "bo3", "stats", "h2h",
                  "tag", "public", "faded", "alt", "alt_prop", "alt_spread", "top_up", "player", "house", "prop", "prop_of_day", "prop_pool", "taco", "taco_origin", "taco_pool",
                  "story", "alt_line", "tour", "bigboy", "weight", "player_team", "school", "birthplace", "heaviest",
                  "lightest", "big_side", "projection", "b2b", "scribble", "doodle"):
            if r.get(k) is not None:
                p[k] = r[k]
        alt = ("-alt-" + "".join(ch for ch in r["player"].lower() if ch.isalnum())) if r.get("alt_prop") else ""
        p.update(id=f"{bot.slug}-{label}-{r['event_id']}-{r['market']}-{r['side']}{alt}", date=label,
                 made_at=now.isoformat(), result=None, pl=0.0,
                 segments=B.segment_keys(r),
                 reasoning=bot.reasoning(r, st["brain"], seed=f"{bot.slug}{r['event_id']}{label}"))
        picks.append(p)
    st["picks"].extend(picks)
    return picks


CARD_SIZE = 5   # RULE (from Dec 24, 2026): every bot posts exactly 5 picks a day, no exceptions
SIDES = ("ML", "SPREAD")


def clash(a, b):
    """Two picks that can't both be on one card: the same bet, both sides of one bet, the two teams of one game,
    or two bets on one player. Different bets on one game (a side and its total, two players' props) are fine."""
    if a["event_id"] != b["event_id"]:
        return False
    if a.get("player") or b.get("player"):
        return bool(a.get("player")) and a.get("player") == b.get("player")
    if a["market"] in SIDES and b["market"] in SIDES:
        return a["market"] == b["market"] or a.get("team") != b.get("team")
    return a["market"] == b["market"]


def top_up(bot, st, games, have, k, now):
    """Up to k more picks for a thin card, best-ranked first: the bot's next plays, now allowing another bet on a
    game already on the card (never one that clashes), from its own board, then any verified price on the slate."""
    if k <= 0:
        return []
    soon = now + timedelta(minutes=10)
    live = [g for g in games if not g.get("historical") and espn.parse_time(g["start"]) > soon
            and (bot.slug == "cartel" or g["league"] not in cartel.ONLY_HIS)]
    graded = sorted([p for p in st["picks"] if p["result"] in ("win", "loss", "push")], key=lambda p: p["start"])
    lo, hi = bot.odds_range
    got = []
    stages = [lambda: list(st.get("_pool") or []) + verified_candidates(live, set(), lo, hi)[0],
              lambda: verified_candidates(live, set())[0]]          # last: the house range
    for stage in stages:
        if len(got) >= k:
            break
        pool = [c for c in stage() if espn.parse_time(c["start"]) > soon]
        for r in bot.evaluate(pool, st["brain"]):
            if len(got) >= k:
                break
            if r["league"] in getattr(bot, "exclude_leagues", ()) or any(clash(r, x) for x in list(have) + got):
                continue
            r["forced"] = r["score"] <= 0
            r["units"] = bot.stake(r, r["prob"], r["ev"], r["seg_mult"], graded)
            r["top_up"] = True
            got.append(r)
    if len(got) < k:
        print(f"  ! {bot.name}: only {len(have) + len(got)} picks possible on this slate")
    return got


def make_cards(states, games, now, label=None, cs2=None, posted=None, existing=None, extras=None):
    """RULE: every bot posts CARD_SIZE picks. Each bot ranks its verified plays, a long card is cut to its best
    CARD_SIZE and a short one is topped up from the slate. One bot's short card never shrinks another's.
    Marty's count includes his daily Joey-vs-Kok call, so his regular plays fill n-1 slots and the call is
    made last, from the cards Joey and Kok actually posted.
    `posted` is Marty's card for this date if he already posted it early (CS2 lines go up a day ahead): those
    picks stand as they are and only the Joey-vs-Kok call is added.
    Chode City Bot picks after Kok (his Kok Fade needs Kok's card). `existing` holds the cards bots already posted
    for this date: a bot joining later is held to their count."""
    existing = existing or {}
    label = label or now.astimezone(ET).strftime("%Y-%m-%d")
    extras = dict(extras or {})
    if cs2 is not None:
        extras["marty"] = cs2
    chosen = {slug: (list(posted) if (slug == "marty" and posted) else choose(BOTS[slug], st, games, extras.get(slug)))
              for slug, st in states.items()}
    h2h = "marty" in states and "joey" in states and "kok" in states
    kok_coming = "kok" in states or bool(existing.get("kok"))
    for slug, st in states.items():       # exactly CARD_SIZE each: a thin board is topped up, never cut short
        if slug == "marty" and posted:
            continue
        need = CARD_SIZE - (1 if (h2h and slug == "marty") or (slug == "chode" and kok_coming) else 0)
        if len(chosen[slug]) < need:
            chosen[slug] = list(chosen[slug]) + top_up(BOTS[slug], st, games, chosen[slug], need - len(chosen[slug]), now)
    n = CARD_SIZE
    out = {}
    for slug, st in states.items():
        if (slug == "marty" and h2h) or slug == "chode":
            continue
        st["_equalized"] = len(chosen[slug]) > n
        card = BOTS[slug].cut(chosen[slug], n)
        if slug == "joey" and card and not any(g.get("historical") for g in games):
            # through Dec 23, 2026: his player prop of the day, the Taco Tuesday special, then the alt props
            if label >= altspreads.FROM:
                # from Dec 24, 2026: two alt props (+200 or better) and three alt spreads (+105 or better)
                lo, hi = BOTS[slug].odds_range
                cands, pnote = joeyprops.candidates(games, {p["event_id"] for p in st["picks"]}, lo, hi, now)
                card, alt_note = altprops.apply(BOTS[slug], st, card, cands, now, label)
                st["_prop_note"] = alt_note or (f"No alt props today: {pnote}." if pnote and not cands else None)
                card, st["_alt_note"] = altspreads.apply(BOTS[slug], st, card, chosen[slug], now, label)
            else:
                card, st["_prop_note"] = joeyprops.apply(BOTS[slug], st, card, games, now, label=label)
                # the alt prop trial: his two best-ranked props moved up to a +200 rung, 10u a day between them
                card, alt_note = altprops.apply(BOTS[slug], st, card, st.pop("_prop_cands", None), now, label)
                st["_prop_note"] = " ".join(x for x in (st["_prop_note"], alt_note) if x) or None
                card, st["_alt_note"] = altlines.apply(BOTS[slug], st, card, now, label)
            card = altprops.spread_card(card, label)   # 10u a day across his whole card (from Dec 21, 2026)
        if slug == "cartel":
            card = cartel.ten_units(card)       # exactly 10u a day across his card
        out[slug] = record(BOTS[slug], st, card, now, label)
        if slug == "monkey":   # his Score Sheet for the day, and every back-to-back game on the slate for the tracker
            st.setdefault("scoresheets", {})[label] = st.pop("_scores", None) or []
            st["scoresheets"] = dict(sorted(st["scoresheets"].items())[-14:])
            monkey.track_b2b(st, games, st.pop("_tired", None) or {}, label)
        if slug in ("bigboys", "monkey") and st.get("_gun_note"):   # why a daily special is missing, kept for the tab
            st.setdefault("card_notes", {})[label] = [st["_gun_note"]]
            st["card_notes"] = dict(sorted(st["card_notes"].items())[-30:])
        if st.get("_mix") is not None:
            notes = card_notes(st["_mix"], out[slug], st["_equalized"])
            st["_mix"]["notes"] = notes
            st.setdefault("card_notes", {})[label] = notes
            st["card_notes"] = dict(sorted(st["card_notes"].items())[-30:])
    if "chode" in states:
        st, bot = states["chode"], BOTS["chode"]
        kok_card = out.get("kok") or existing.get("kok") or []
        card = bot.finish(chosen["chode"], kok_card, st["brain"], n)
        st["_equalized"] = len(chosen["chode"]) + (1 if kok_card else 0) > n
        out["chode"] = record(bot, st, card, now, label)
    if h2h:
        st, bot = states["marty"], BOTS["marty"]
        wants_call = n >= 1 and out["joey"] and out["kok"]
        if posted:
            # His picks are already public. He always makes his call once Joey and Kok have carded; if his early
            # card leaves no room for it, he withdraws his weakest CS2 plays that haven't started (voided, never
            # graded) so all three cards stay equal. Wildcards and started games are never withdrawn.
            live = [p for p in posted if not p.get("withdrawn")]
            need = len(live) - (n - 1)
            if wants_call and need > 0:
                spare = sorted([p for p in live if not p.get("wildcard") and p["market"] != "H2H"
                                and espn.parse_time(p["start"]) > now + timedelta(minutes=10)],
                               key=lambda p: (p.get("ev") or 0, p.get("units") or 0))
                if len(spare) >= need:
                    for p in spare[:need]:
                        p.update(result="void", pl=0.0, withdrawn=True,
                                 final="Withdrawn before start so all three cards stay equal")
                    st["_withdrawn"] = spare[:need]
                    live = [p for p in live if not p.get("withdrawn")]
            wants_call = wants_call and n == len(live) + 1
            if not wants_call:
                st["_no_call"] = (f"No Joey-vs-Kok call today: Joey and Kok have {n} pick(s) and Marty's posted "
                                  f"card can't be cut to make room, so cards stay as equal as they can.")
                print(f"  ! {st['_no_call']}")
            call = [bot.matchup(out, states, st["brain"], now, label)] if wants_call else []
            out["marty"] = record(bot, st, call, now, label)
            st["_card_total"] = len(live) + len(call)
            return out
        regular = bot.cut(chosen["marty"], max(0, n - 1))
        st["_equalized"] = len(chosen["marty"]) > max(0, n - 1)
        call = [bot.matchup(out, states, st["brain"], now, label)] if wants_call else []
        out["marty"] = record(bot, st, regular + call, now, label)
    return out


def card_notes(mix, card, equalized):
    """Why Kok's card looks the way it does tonight: shown under his card on the dashboard and in his post."""
    notes = []
    if mix.get("house_note"):
        notes.append(mix["house_note"])
    if mix.get("paused"):
        notes.append(f"{mix['props_note']} No shots props tonight.")
    if equalized:
        return notes
    women = f"{mix['ncaaw']} women's college basketball play{'s' if mix['ncaaw'] != 1 else ''}"
    avail = women + (" plus the Devils" if mix.get("devils") else "")
    if not mix.get("paused"):
        avail += f" and NHL shots props from {mix['props']} game{'s' if mix['props'] != 1 else ''}"
    side = [p for p in card if p["league"] == "NCAAW" or p.get("house")]
    shots = [p for p in card if p["market"] == "SHOTS"]
    nhl = [p for p in card if p["league"] == "NHL" and p["market"] != "SHOTS" and not p.get("house")]
    other = [p for p in card if p["league"] not in ("NCAAW", "NHL")]
    extra = [f"{len(side) - 5} more women's pick{'s' if len(side) - 5 != 1 else ''}"] if len(side) > 5 else []
    extra += [f"{len(shots) - 2} more shots prop{'s' if len(shots) - 2 != 1 else ''}"] if len(shots) > 2 else []
    extra += [f"{len(nhl)} NHL game line{'s' if len(nhl) != 1 else ''}"] if nhl else []
    extra += [f"{len(other)} pick{'s' if len(other) != 1 else ''} from other sports"] if other else []
    if extra:
        notes.append(f"Thin night: {avail}, so the card is filled to 7 with " +
                     (", ".join(extra[:-1]) + " and " + extra[-1] if len(extra) > 1 else extra[0]) + ".")
    if len(card) < 7:
        notes.append(f"Short card: {avail}, and nothing else verified in his range, so {len(card)} "
                     f"pick{'s' if len(card) != 1 else ''}.")
    return notes


def announcement_es(bot, picks, st):
    """El Chapo de Whíte Gauncho Bot's post: all in Spanish."""
    s = summarize(record_picks(bot.slug, st["picks"]))
    days = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
    lines = [f"**{bot.name}** ({bot.nickname}) | temporada {s['wins']}-{s['losses']}-{s['pushes']}, "
             f"{s['units']:+.2f}u, rendimiento {s['roi']:+.1%}"]
    for p in picks:
        t = espn.parse_time(p["start"]).astimezone(ET)
        read = espn.parse_time(p["read_at"]).astimezone(ET).strftime("%H:%M")
        lines.append(f"- **{p['pick']} {fmt(p['price'])}** ({p['book']}) por {p['units']:g}u | "
                     f"{cartel.LEAGUE_ES.get(p['league'], p['league_name'])}: {p['matchup'].replace(' @ ', ' en ')} "
                     f"({days[t.weekday()]} {t.strftime('%H:%M')} hora del Este)\n  > {p['reasoning']}\n"
                     f"  > Línea leída a las {read} en {p['source_url']}")
    total = sum(p["units"] for p in picks)
    lines.append(f"_{len(picks)} apuestas, {total:g}u en total hoy._")
    if len(picks) < bot.min_picks:
        lines.append(f"_Solo {len(picks)} jugadas verificadas hoy; no relleno con líneas sin verificar._")
    return "\n".join(lines)


def announcement(bot, picks, st):
    if getattr(bot, "spanish", False):
        return announcement_es(bot, picks, st)
    s = summarize(record_picks(bot.slug, st["picks"]))
    head = (f"**{bot.name}** ({bot.nickname}) | season {s['wins']}-{s['losses']}-{s['pushes']}, "
            f"{s['units']:+.2f}u, ROI {s['roi']:+.1%}")
    lines = [head]
    for p in picks:
        t = espn.parse_time(p["start"]).astimezone(ET).strftime("%a %-I:%M%p ET")
        read = espn.parse_time(p["read_at"]).astimezone(ET).strftime("%-I:%M%p ET")
        tag = " [fallback]" if p.get("fallback") and bot.show_fallback else " [wildcard]" if p.get("wildcard") else \
            " [fixed house line]" if p.get("market") == "H2H" else f" [{p['tag']}]" if p.get("tag") else \
            (f" [alt +200, from {p['alt']['original']['pick']} {fmt(p['alt']['original']['price'])}]" if p.get("alt") else
             f" [alt prop +200, from {p['alt_prop']['original']['pick']} {fmt(p['alt_prop']['original']['price'])}]"
             if p.get("alt_prop") else
             f" [alt spread +105, from {p['alt_spread']['original']['pick']} {fmt(p['alt_spread']['original']['price'])}]"
             if p.get("alt_spread") else
             " [alt line]" if p.get("alt_line") else "")
        lines.append(f"- **{p['pick']} {fmt(p['price'])}**{tag} ({p['book']}) for {p['units']:g}u | {p['league_name']}: "
                     f"{p['matchup']} ({t})\n  > {p['reasoning']}\n  > Line read {read} from {p['source_url']}")
    if bot.focus_leagues and bot.show_fallback and picks and "_card_total" not in st:
        fb = sum(1 for p in picks if p.get("fallback"))
        hh = sum(1 for p in picks if p.get("market") == "H2H")
        wc = sum(1 for p in picks if p.get("wildcard"))
        lines.append(f"_{len(picks) - fb - hh - wc} {'/'.join(bot.focus_leagues)} play(s), {fb} fallback"
                     + (f", {wc} wildcard" if wc else "") + (f", {hh} Joey-vs-Kok call" if hh else "") + "._")
        if st.get("_cs2_note"):
            lines.append(f"_{st['_cs2_note']}_")
    if st.get("_prop_note"):
        lines.append(f"_{st['_prop_note']}_")
    if st.get("_alt_note"):
        lines.append(f"_{st['_alt_note']}_")
    if st.get("_gun_note"):
        lines.append(f"_{st['_gun_note']}_")
    kok_notes = (st.get("_mix") or {}).get("notes")
    for note in kok_notes or []:
        lines.append(f"_{note}_")
    for p in st.get("_withdrawn") or []:
        lines.append(f"- ~~{p['pick']} {fmt(p['price'])}~~ withdrawn before start (void, no units) so all three "
                     f"cards stay equal.")
    if st.get("_no_call"):
        lines.append(f"_{st['_no_call']}_")
    if "_card_total" in st:
        lines.append(f"_Marty's card for the day: {st['_card_total']} picks, matching Joey and Kok._"
                     if not st.get("_no_call") else f"_Marty's card for the day: {st['_card_total']} picks._")
        return "\n".join(lines)
    if st.get("_early"):
        lines.append("_Posted early: the Joey-vs-Kok call (fixed -110, 2u) joins this card once Joey's and Kok's "
                     "cards are up. Every bot posts the same number of picks._")
        return "\n".join(lines)
    if len(picks) < bot.min_picks:
        if kok_notes and not st.get("_equalized"):
            return "\n".join(lines)
        if st.get("_equalized"):
            lines.append(f"_{len(picks)} play(s) today: another bot only had {len(picks)} verified, and every bot "
                         f"posts the same number of picks._")
            return "\n".join(lines)
        drops = st.get("_drops") or {}
        why = ", ".join(f"{n} {r}" for r, n in sorted(drops.items(), key=lambda x: -x[1])) or "no games with posted lines"
        lines.append(f"_Only {len(picks)} verified play(s) today, under the 5-pick minimum. Not padding with "
                     f"unverified picks. Plays dropped: {why}._")
    return "\n".join(lines)


def post_discord(text):
    url = os.environ.get("DISCORD_WEBHOOK_URL")
    if not url:
        return
    for chunk in [text[i:i + 1900] for i in range(0, len(text), 1900)]:
        req = urllib.request.Request(url, data=json.dumps({"content": chunk}).encode(),
                                     headers={"Content-Type": "application/json", "User-Agent": "betbots/1.0"})
        try:
            urllib.request.urlopen(req, timeout=20).read()
        except Exception as e:
            print(f"  ! discord post failed: {e}")


def write_announcements(data_dir, now, posts):
    path = os.path.join(data_dir, "announcements.json")
    hist = json.load(open(path)) if os.path.exists(path) else []
    hist.insert(0, {"at": now.isoformat(), "posts": posts})
    with open(path, "w") as f:
        json.dump(hist[:60], f, indent=1)
    summ = os.environ.get("GITHUB_STEP_SUMMARY")
    if summ:
        with open(summ, "a") as f:
            f.write("\n\n".join(posts.values()) + "\n")


# ---------------------------------------------------------------- commands
def cmd_grade(data_dir, now=None):
    now = now or datetime.now(timezone.utc)
    states = {b.slug: load(b, data_dir) for b in BOTS.values()}
    for bot in BOTS.values():  # Joey and Kok first, so Marty's matchup call sees their latest results
        st = states[bot.slug]
        n = grade(bot, st, now, others=states)
        print(f"{bot.name}: graded {len(n)}")
        if bot.slug == "monkey":
            print(f"  back-to-back tracker: {monkey.settle_b2b(st, now)} game(s) settled")
        save(bot, st, data_dir, now)


def day_window(day, now):
    """(hours to look ahead, start-time filter) for one ET calendar date."""
    lo = datetime(day.year, day.month, day.day, tzinfo=ET).astimezone(timezone.utc)
    hi = lo + timedelta(days=1)
    hours = max(1, int((hi - now).total_seconds() // 3600) + 1)
    return hours, (lambda t: max(lo, now) <= espn.parse_time(t) < hi)


def cmd_picks(data_dir, hours=24, now=None, dry=False, force=False, day=None, only=None):
    """Make the day's cards. With `day` (an ET date) the cards are for that date's games only, so the nightly
    run can post tomorrow's cards. Joey and Kok pick first; Marty's Joey-vs-Kok call is made from their cards."""
    now = now or datetime.now(timezone.utc)
    within = None
    if day:
        hours, within = day_window(day, now)
    games = gather_slate(now, hours)
    if within:
        games = [g for g in games if within(g["start"])]
    print(f"Slate: {len(games)} games with lines " + (f"on {day}" if day else f"in the next {hours}h")
          + f" ({', '.join(sorted({g['league'] for g in games}))})")
    today = day.strftime("%Y-%m-%d") if day else now.astimezone(ET).strftime("%Y-%m-%d")
    states = {b.slug: load(b, data_dir) for b in BOTS.values() if not b.meta and not b.retired}
    done = {s for s, st in states.items() if any(p["date"] == today for p in st["picks"])}
    early = [p for p in states.get("marty", {}).get("picks", []) if p["date"] == today]
    needs_call = bool(early) and not any(p["market"] == "H2H" for p in early)
    if force:
        done, needs_call, early = set(), False, []
    short = {s for s in done if s != "marty" and (not only or s in only)
             and 0 < len([p for p in states[s]["picks"] if p["date"] == today and not p.get("withdrawn")]) < CARD_SIZE}
    if short:                # RULE: 5 picks each. A card already posted short is topped up from what's left today
        print(f"Topping up to {CARD_SIZE}: {', '.join(sorted(short))}")
        fill = {s: states[s] for s in short}
        _publish(fill, fill_cards(fill, games, now, today), data_dir, now, dry)
    active = {s: st for s, st in states.items() if s not in done or (s == "marty" and needs_call and
                                                                    not {"joey", "kok"} & done)}
    if only:   # card just these bots; everyone else is left as is (their posted cards still set the equal-cards count)
        active = {s: st for s, st in active.items() if s in only}
    if not active or set(active) == {"marty"} and needs_call:
        print(f"Already carded today ({today}); use --force for a second card")
        return today
    cs2 = None
    extras = {}
    if "monkey" in active:   # Give Me Monkey Bot: the same CS2 board, tier-1 events only
        cc, cd, note = cs2_candidates(now, hours)
        soon = now + timedelta(minutes=10)
        cc = [c for c in cc if espn.parse_time(c["start"]) >= soon and (not within or within(c["start"]))
              and monkey.tier1_cs2(c)]
        print(f"CS2 for Give Me Monkey Bot: {len(cc)} tier-1 side(s)" + (f"; {note}" if note else ""))
        extras["monkey"] = (cc, {})
    if "marty" in active and not needs_call:
        # Marty's CS2 matches are on the card's ET calendar date, like every other pick on every card
        cc, cd, note = cs2_candidates(now, hours)
        soon = now + timedelta(minutes=10)
        cc = [c for c in cc if espn.parse_time(c["start"]) >= soon and (not within or within(c["start"]))]
        print(f"CS2 (Duel): {len(cc)} verified, gradeable sides"
              + (f"; {note}" if note else "") + (f"; dropped {cd}" if cd else ""))
        if note:
            states["marty"]["_cs2_note"] = f"CS2 board unavailable: {note}. Using fallback picks."
        cs2 = (cc, cd)
    if "gunnin" in active:
        # Gunnin's tennis, alt lines and longshot props: on the card's ET calendar date, like everything else
        taken = {p["event_id"] for p in states["gunnin"]["picks"]}
        soon = now + timedelta(minutes=10)
        ok = (lambda t: espn.parse_time(t) >= soon and within(t)) if within else \
            (lambda t: soon <= espn.parse_time(t) <= now + timedelta(hours=hours))
        extras["gunnin"] = gunnin.extras([g for g in games if g["league"] not in cartel.ONLY_HIS], now, taken, ok)
    if "bigboys" in active:
        # read when his turn comes in make_cards (after Kok's NHL reads, which he can reuse for free)
        taken = {p["event_id"] for p in states["bigboys"]["picks"]}
        soon = now + timedelta(minutes=10)
        ok = (lambda t: espn.parse_time(t) >= soon and within(t)) if within else \
            (lambda t: soon <= espn.parse_time(t) <= now + timedelta(hours=hours))
        extras["bigboys"] = lambda: bigboys.extras(games, now, taken, ok)
    existing = {s: [p for p in st["picks"] if p["date"] == today] for s, st in states.items() if s not in active}
    cards = make_cards(active, games, now, label=today, cs2=cs2, posted=early if needs_call else None,
                       existing={s: c for s, c in existing.items() if c}, extras=extras)
    _publish(active, cards, data_dir, now, dry)
    return today


def cmd_ceo(data_dir, label, now=None, dry=False, force=False):
    """Israeli CEO Bot's table meeting for one card date, once every other bot has posted (see ceo.py)."""
    now = now or datetime.now(timezone.utc)
    bot = BOTS["ceo"]
    st = load(bot, data_dir)
    mine = [p for p in st["picks"] if p["date"] == label]
    if mine and not force:
        print(f"Israeli CEO Bot: the table already met for {label}")
        return
    if mine:     # --force: hold the meeting again, only while none of that day's picks has been graded
        if any(p["result"] is not None for p in mine):
            print(f"Israeli CEO Bot: {label} already has graded picks; not re-holding the meeting")
            return
        st["picks"] = [p for p in st["picks"] if p["date"] != label]
    others = {b.slug: load(b, data_dir) for b in BOTS.values()
              if not b.meta and not b.retired and getattr(b, "table", True) and label >= getattr(b, "table_from", "")}
    cards = {s: [p for p in o["picks"] if p["date"] == label] for s, o in others.items()}
    missing = [BOTS[s].name for s, c in cards.items() if not c]
    if missing:
        print(f"Israeli CEO Bot: no meeting for {label} yet; waiting on {', '.join(missing)}")
        return
    pool = ceo.table_pool(cards, now)
    week = (datetime.strptime(label, "%Y-%m-%d") - timedelta(days=7)).strftime("%Y-%m-%d")
    form = {s: round(sum(p.get("pl") or 0.0 for p in o["picks"] if p.get("result") and week <= p["date"] < label), 2)
            for s, o in others.items()}
    voters = {s: (BOTS[s], o["brain"]) for s, o in others.items()}
    records = {}
    for s, o in others.items():
        g = [p for p in o["picks"] if p.get("result") in ("win", "loss", "push") and p["date"] < label]
        w, l = sum(p["result"] == "win" for p in g), sum(p["result"] == "loss" for p in g)
        records[s] = f"{w}-{l}, {sum(p.get('pl') or 0.0 for p in g):+.2f}u all time"
    held = debate.claude_meeting(pool, voters, form=form, records=records) if debate.available() else None
    if held is None:
        if debate.available():
            print("Israeli CEO Bot: the Claude debate couldn't run; holding the simulated meeting")
        agreed, minutes = ceo.meeting(pool, voters, form=form, seed=f"ceo{label}")
        minutes["engine"] = "sim"
    else:
        agreed, minutes = held
    minutes["form"] = form
    benched = sum(1 for c in cards.values() for p in c if p["market"] != "H2H" and ceo.is_fallback(p))
    if not agreed:
        print(f"Israeli CEO Bot: no real picks on the table for {label} (every pick has started or is a fallback)")
        return
    skip = {"id", "result", "pl", "final", "graded_at", "made_at", "reasoning", "units", "backers", "date", "ceo"}
    picks = []
    for i, r in enumerate(agreed):
        p = {k: v for k, v in r.items() if k not in skip}
        p.update(id=f"ceo-{label}-{i + 1}-{r['event_id']}-{r['market']}-{r['side']}", date=label, made_at=now.isoformat(),
                 result=None, pl=0.0, units=ceo.stake(r["ceo"]), ceo=r["ceo"], fallback=False, wildcard=False)
        p["reasoning"] = bot.reasoning(p, st["brain"], seed=f"ceo{r['event_id']}{label}")
        picks.append(p)
    st["picks"].extend(picks)
    minutes["benched"] = benched
    minutes["agreed"] = [{"pick": p["pick"], "cut_votes": sum(p["ceo"]["cut_votes"].values())} for p in picks]
    st.setdefault("meetings", {})[label] = minutes
    st["meetings"] = dict(sorted(st["meetings"].items())[-30:])
    post = announcement(bot, picks, st)
    fav = "; ".join(f"{bot.NAMES.get(s, s)}: {f}" for s, f in minutes["favorites"].items())
    rounds = " ".join(f"R{c['round']}: " + ", ".join(f"{o['pick']} ({o['votes']})" for o in c["out"]) + "."
                      for c in minutes["cuts"])
    chair = minutes.get("chairman") or []
    chair = (f" Chairman's longshot rule sent off: " + "; ".join(f"{c['pick']} {fmt(c['price'])}" for c in chair) + "."
             if chair else "")
    moved = minutes.get("changed") or []
    moved = f" {len(moved)} mind{'s' if len(moved) != 1 else ''} changed in the debate." if moved else ""
    agree = "; ".join(f"{p['pick']} {p['ceo']['agree']}/{p['ceo']['seats']}" for p in picks if "agree" in p["ceo"])
    floor = minutes.get("floor") or []
    heated = [f for f in floor if f["kind"] in ("clash", "spite_in", "spite_out", "sulk", "grudge", "reply")][:3]
    floor_txt = "".join(f"\n> **{bot.NAMES.get(f['bot'], f['bot'])}:** {f['line']}" for f in heated)
    close = next((f["line"] for f in reversed(floor) if f["kind"] in ("close", "quiet")), "")
    post += (f"\n_The table: {minutes['pool']} real picks from {len(minutes['voters'])} bots ({benched} fallback "
             f"pick{'s' if benched != 1 else ''} kept off). Favorites: {fav}.{chair}{moved} "
             + (f"Debated, then voted off two at a time: {rounds} Last {len(picks)} standing"
                f"{f' (backing after the debate: {agree})' if agree else ''}._" if minutes["rounds"]
                else f"No vote needed: only {len(picks)} real pick{'s' if len(picks) != 1 else ''}._"))
    if floor_txt:
        post += f"\n__From the floor:__{floor_txt}" + (f"\n> **The Chairman:** {close}" if close else "")
    print("\n" + post + "\n")
    if not dry:
        save(bot, st, data_dir, now)
        write_announcements(data_dir, now, {"ceo": post})
        post_discord(post)


def fill_cards(states, games, now, label):
    """Bring every card already posted for `label` up to CARD_SIZE picks (the posted picks stand as they are)."""
    out = {}
    for slug, st in states.items():
        bot = BOTS[slug]
        today = [p for p in st["picks"] if p["date"] == label and not p.get("withdrawn")]
        k = CARD_SIZE - len(today)
        if not today or k <= 0:
            continue
        ranked = [r for r in choose(bot, st, games) if not any(clash(r, x) for x in today)]
        card = []
        for r in ranked:
            if len(card) < k and not any(clash(r, x) for x in card):
                card.append(r)
        card += top_up(bot, st, games, today + card, k - len(card), now)
        if slug == "joey":
            card, st["_alt_note"] = altspreads.apply(bot, st, card, ranked, now, label,
                                                     slots=altspreads.SLOTS - sum(1 for p in today if p.get("alt_spread")))
            card += top_up(bot, st, games, today + card, k - len(card), now)
            card = joey_top_up_units(today, card, label)
        print(f"  {bot.name}: +{len(card)} to reach {len(today) + len(card)}")
        out[slug] = record(bot, st, card, now, label)
    return out


def joey_top_up_units(posted, card, label):
    """Joey risks at least 10u a day. A top-up leaves his posted picks as staked and grows only the new ones, in
    half-unit steps, until the day adds up to 10u (Dec 28, 2026: Campbell's 1.5u went out, Giants came in at 1u)."""
    if not card or label < altprops.CARD_RISK_FROM:
        return card
    steps = round((altprops.DAILY_RISK - sum(float(p.get("units") or 0) for p in posted + card)) / altprops.STEP)
    out = [dict(p) for p in card]
    for i in range(max(steps, 0)):
        p = out[i % len(out)]
        p["units"] = round(float(p.get("units") or 0) + altprops.STEP, 2)
    return out


def card_breaks(slug, picks, label):
    """Every way a bot's posted card for `label` breaks its card rules: the count (5 each from Dec 24, 2026; the CEO
    holds 4), Joey's 2 alt props + 3 alt spreads, El Chapo's 10u. Empty = the card is legal. Printed after every
    publish and by `python -m betbots check`, so a card that quietly lost a rule never goes out as if it were fine."""
    bot, out = BOTS[slug], []
    picks = [p for p in picks if not p.get("withdrawn")]   # a pick pulled before its game is off the card
    if bot.retired or slug == "marty" or not picks:
        return out
    want = 4 if slug == "ceo" else CARD_SIZE
    if label >= "2026-12-24" and len(picks) != want:
        out.append(f"{len(picks)} picks, the rule is {want}")
    if slug == "joey" and label >= altspreads.FROM:
        n_prop = sum(1 for p in picks if p.get(altprops.KEY))
        n_spread = sum(1 for p in picks if p.get(altspreads.KEY))
        if n_prop != 2:
            out.append(f"{n_prop} alt props, the rule is 2 (+200 or longer)")
        if n_spread != altspreads.SLOTS:
            out.append(f"{n_spread} alt spreads, the rule is {altspreads.SLOTS}")
        u = round(sum(float(p.get("units") or 0) for p in picks), 2)
        if u < altprops.DAILY_RISK:
            out.append(f"{u}u staked, the rule is at least {altprops.DAILY_RISK:g}u")
    if slug == "cartel":
        u = round(sum(p.get("units") or 0 for p in picks), 2)
        if u != 10:
            out.append(f"{u}u staked, the rule is 10u")
    return out


def cmd_check(data_dir, label):
    """Check every bot's card for `label` against its rules. Returns the breaks as {bot name: [why, ...]}."""
    bad = {}
    for slug, bot in BOTS.items():
        picks = [p for p in load(bot, data_dir)["picks"] if p["date"] == label]
        why = card_breaks(slug, picks, label)
        if why:
            bad[bot.name] = why
    for name, why in bad.items():
        print(f"  !! CARD RULE BREAK, {name} ({label}): " + "; ".join(why))
    if not bad:
        print(f"Card rules check {label}: every card is legal")
    return bad


def _publish(active, cards, data_dir, now, dry):
    posts = {}
    for slug, st in active.items():
        bot, picks = BOTS[slug], cards[slug]
        if len(picks) < bot.min_picks and not st.get("_early") and "_card_total" not in st and not (slug == "marty" and any(p["market"] == "H2H" for p in picks)):
            print(f"  ! {bot.name} only {len(picks)} verified plays; drops: {st.get('_drops')}")
        posts[slug] = announcement(bot, picks, st)
        print("\n" + posts[slug] + "\n")
        label = picks[0]["date"] if picks else None
        mine = [p for p in st["picks"] if p["date"] == label] if label else []
        for why in card_breaks(slug, mine, label) if label else []:
            print(f"  !! CARD RULE BREAK, {bot.name} ({label}): {why}")
        if not dry:
            save(bot, st, data_dir, now)
    if not dry and posts:
        write_announcements(data_dir, now, posts)
        post_discord("\n\n".join(posts.values()))


def cmd_early(data_dir, day, now=None, dry=False):
    """Marty posts his CS2 card for a future ET date before Joey and Kok card that day. He posts the floor
    (min_picks - 1 regular plays) so the cards can still be equal; his Joey-vs-Kok call is added in that
    day's regular run, once their cards are up."""
    now = now or datetime.now(timezone.utc)
    bot = BOTS["marty"]
    if bot.retired:
        print("Marty Diamond Bot is retired; no early CS2 card")
        return
    st = load(bot, data_dir)
    label = day.strftime("%Y-%m-%d")
    existing = [p for p in st["picks"] if p["date"] == label]
    if existing:
        print(f"Marty already has a card for {label}")
        return
    hours, within = day_window(day, now)
    games = [g for g in gather_slate(now, hours) if within(g["start"])]
    cc, cd, note = cs2_candidates(now, hours)
    cc = [c for c in cc if within(c["start"])]
    print(f"{label}: CS2 (Duel) {len(cc)} verified, gradeable sides; other sports {len(games)} games"
          + (f"; {note}" if note else ""))
    if note:
        st["_cs2_note"] = f"CS2 board unavailable: {note}. Using fallback picks."
    ranked = choose(bot, st, games, (cc, cd))
    picks = record(bot, st, bot.cut(ranked, bot.min_picks - 1), now, label)
    st["_early"] = True
    _publish({"marty": st}, {"marty": picks}, data_dir, now, dry)


def cmd_backtest(data_dir, start, end, leagues=None):
    """Replay past days: pick from that day's closing lines, grade on final scores, learn, repeat."""
    import shutil
    if os.path.isdir(data_dir):
        shutil.rmtree(data_dir)
    d = start
    states = {b.slug: load(b, data_dir) for b in BOTS.values() if not b.meta and not b.retired}
    while d <= end:
        ds = d.strftime("%Y%m%d")
        games = espn.historical_slate(ds, leagues)
        if games:
            first = min(espn.parse_time(g["start"]) for g in games)
            pick_time = first - timedelta(hours=1)
            results = {g["event_id"]: {"status": "final", "home": int(float(g["home"]["score"] or 0)),
                                       "away": int(float(g["away"]["score"] or 0))} for g in games}
            cards = make_cards(states, games, pick_time, label=d.strftime("%Y-%m-%d"))
            for bot in (b for b in BOTS.values() if not b.meta and not b.retired):
                st, made = states[bot.slug], cards[bot.slug]
                grade(bot, st, pick_time + timedelta(days=1), results=results, others=states)
                s = summarize(made)
                print(f"{d:%Y-%m-%d} {bot.name:15s} {len(made)} picks  {s['wins']}-{s['losses']}-{s['pushes']} "
                      f"{s['units']:+6.2f}u   season {summarize(st['picks'])['units']:+7.2f}u")
        else:
            print(f"{d:%Y-%m-%d} no games")
        d += timedelta(days=1)
    for bot in (b for b in BOTS.values() if not b.meta and not b.retired):
        save(bot, states[bot.slug], data_dir, datetime.now(timezone.utc))
