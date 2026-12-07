"""Ledger, grading, learning loop and announcements."""
import json
import os
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from . import brain as B
from . import cs2, espn, pricing
from .features import candidates
from .odds import fmt, profit_per_unit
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


def save(bot, st, data_dir, now):
    st["bot"] = {"slug": bot.slug, "name": bot.name, "nickname": bot.nickname,
                 "tagline": bot.tagline, "style": bot.style, "disclaimer": DISCLAIMER}
    st.pop("_drops", None)
    st.pop("_equalized", None)
    st["updated"] = now.isoformat()
    st["summary"] = summarize(st["picks"])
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
    if p["source"] == "oddsapiio":
        return cs2.result(p["event_id"])
    return espn.result(p["league"], p["event_id"])


def grade(bot, st, now, results=None):
    """Grade pending picks whose games should be over. Returns newly graded picks."""
    newly = []
    for p in st["picks"]:
        if p["result"] is not None:
            continue
        start = espn.parse_time(p["start"])
        if results is None and now < start + timedelta(hours=2):
            continue
        try:
            r = results[p["event_id"]] if results is not None else fetch_result(p)
        except Exception as e:
            print(f"  ! could not grade {p['pick']}: {e}")
            continue
        if r["status"] == "final":
            grade_pick(p, r["home"], r["away"])
        elif r["status"] == "void" or now > start + timedelta(days=4):
            p.update(result="void", pl=0.0, final=r.get("detail", "no result"))
        else:
            continue
        p["graded_at"] = now.isoformat()
        newly.append(p)
    before = {"w": dict(st["brain"]["weights"]),
              "segs": {k: dict(v) for k, v in st["brain"]["segments"].items()}}
    for p in sorted(newly, key=lambda x: x["start"]):
        B.learn(st["brain"], p)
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
    names = {"move": "line movement", "rec": "team records", "dog": "underdogs", "home": "home teams",
             "over": "overs", "long": "longshots"}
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
    B.add_lesson(br, date, f"{bot.lesson_prefix} " + " ".join(parts), items=items)
    B.snapshot_weights(br, date)


# ---------------------------------------------------------------- picking
def gather_slate(now, hours):
    local = now.astimezone(ET)
    dates = sorted({(local + timedelta(days=i)).strftime("%Y%m%d") for i in range(0, 1 + hours // 24 + 1)})
    games = espn.slate(dates)
    games += cs2.slate(now, hours)
    lo, hi = now + timedelta(minutes=10), now + timedelta(hours=hours)
    return [g for g in games if g["state"] == "pre" and lo <= espn.parse_time(g["start"]) <= hi]


def verified_candidates(games, taken):
    """Every candidate side, priced from a page we actually read. Returns (candidates, drop reasons)."""
    out, drops = [], {}
    for g in games:
        if g["event_id"] in taken:
            continue
        quotes = pricing.gather(g)
        for c in candidates(g):
            v, why = pricing.verify(c, quotes)
            if v:
                out.append(v)
            else:
                drops[why] = drops.get(why, 0) + 1
    return out, drops


def choose(bot, st, games):
    """A bot's ranked, verified selections (best first). Nothing is recorded yet."""
    taken = {p["event_id"] for p in st["picks"]}
    cands, drops = verified_candidates(games, taken)
    st["_drops"] = drops
    graded = sorted([p for p in st["picks"] if p["result"] in ("win", "loss", "push")], key=lambda p: p["start"])
    return bot.select(cands, st["brain"], graded)


def record(bot, st, chosen, now, label=None):
    label = label or now.astimezone(ET).strftime("%Y-%m-%d")
    picks = []
    for r in chosen:
        p = {k: r[k] for k in ("event_id", "source", "league", "league_name", "start", "matchup", "market", "side",
                               "team", "pick", "line", "open_line", "price", "open_price", "implied", "fair",
                               "prob", "ev", "units", "signal", "bucket", "features", "forced", "seg_mult",
                               "book", "source_name", "source_url", "fetched_from", "read_at", "books_checked")}
        p["fallback"] = bool(r.get("fallback"))
        p.update(id=f"{bot.slug}-{label}-{r['event_id']}-{r['market']}-{r['side']}", date=label,
                 made_at=now.isoformat(), result=None, pl=0.0,
                 segments=B.segment_keys(r),
                 reasoning=bot.reasoning(r, st["brain"], seed=f"{bot.slug}{r['event_id']}{label}"))
        picks.append(p)
    st["picks"].extend(picks)
    return picks


def make_cards(states, games, now, label=None):
    """RULE: both bots post the same number of picks. Each bot ranks its verified plays, then both
    cards are cut to the smaller count (never padded), keeping each bot's best-ranked plays."""
    chosen = {slug: choose(BOTS[slug], st, games) for slug, st in states.items()}
    n = min(len(c) for c in chosen.values()) if chosen else 0
    out = {}
    for slug, st in states.items():
        st["_equalized"] = len(chosen[slug]) > n
        out[slug] = record(BOTS[slug], st, chosen[slug][:n], now, label)
    return out


def announcement(bot, picks, st):
    s = summarize(st["picks"])
    head = (f"**{bot.name}** ({bot.nickname}) | season {s['wins']}-{s['losses']}-{s['pushes']}, "
            f"{s['units']:+.2f}u, ROI {s['roi']:+.1%}")
    lines = [head]
    for p in picks:
        t = espn.parse_time(p["start"]).astimezone(ET).strftime("%a %-I:%M%p ET")
        read = espn.parse_time(p["read_at"]).astimezone(ET).strftime("%-I:%M%p ET")
        tag = " [fallback]" if p.get("fallback") else ""
        lines.append(f"- **{p['pick']} {fmt(p['price'])}**{tag} ({p['book']}) for {p['units']:g}u | {p['league_name']}: "
                     f"{p['matchup']} ({t})\n  > {p['reasoning']}\n  > Line read {read} from {p['source_url']}")
    if bot.focus_leagues and picks:
        fb = sum(1 for p in picks if p.get("fallback"))
        lines.append(f"_{len(picks) - fb} {'/'.join(bot.focus_leagues)} play(s), {fb} fallback._")
    if len(picks) < bot.min_picks:
        if st.get("_equalized"):
            lines.append(f"_{len(picks)} play(s) today: the other bot only had {len(picks)} verified, and both bots "
                         f"post the same number of picks._")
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
    for bot in BOTS.values():
        st = load(bot, data_dir)
        n = grade(bot, st, now)
        print(f"{bot.name}: graded {len(n)}")
        save(bot, st, data_dir, now)


def cmd_picks(data_dir, hours=24, now=None, dry=False, force=False):
    now = now or datetime.now(timezone.utc)
    games = gather_slate(now, hours)
    print(f"Slate: {len(games)} games with lines in the next {hours}h "
          f"({', '.join(sorted({g['league'] for g in games}))})")
    today = now.astimezone(ET).strftime("%Y-%m-%d")
    states = {b.slug: load(b, data_dir) for b in BOTS.values()}
    if not force and any(p["date"] == today for st in states.values() for p in st["picks"]):
        print(f"Already carded today ({today}); use --force for a second card")
        return
    cards = make_cards(states, games, now)
    posts = {}
    for bot in BOTS.values():
        st, picks = states[bot.slug], cards[bot.slug]
        if len(picks) < bot.min_picks:
            print(f"  ! {bot.name} only {len(picks)} verified plays; drops: {st.get('_drops')}")
        posts[bot.slug] = announcement(bot, picks, st)
        print("\n" + posts[bot.slug] + "\n")
        if not dry:
            save(bot, st, data_dir, now)
    if not dry and posts:
        write_announcements(data_dir, now, posts)
        post_discord("\n\n".join(posts.values()))


def cmd_backtest(data_dir, start, end, leagues=None):
    """Replay past days: pick from that day's closing lines, grade on final scores, learn, repeat."""
    import shutil
    if os.path.isdir(data_dir):
        shutil.rmtree(data_dir)
    d = start
    states = {b.slug: load(b, data_dir) for b in BOTS.values()}
    while d <= end:
        ds = d.strftime("%Y%m%d")
        games = espn.historical_slate(ds, leagues)
        if games:
            first = min(espn.parse_time(g["start"]) for g in games)
            pick_time = first - timedelta(hours=1)
            results = {g["event_id"]: {"status": "final", "home": int(float(g["home"]["score"] or 0)),
                                       "away": int(float(g["away"]["score"] or 0))} for g in games}
            cards = make_cards(states, games, pick_time, label=d.strftime("%Y-%m-%d"))
            for bot in BOTS.values():
                st, made = states[bot.slug], cards[bot.slug]
                grade(bot, st, pick_time + timedelta(days=1), results=results)
                s = summarize(made)
                print(f"{d:%Y-%m-%d} {bot.name:15s} {len(made)} picks  {s['wins']}-{s['losses']}-{s['pushes']} "
                      f"{s['units']:+6.2f}u   season {summarize(st['picks'])['units']:+7.2f}u")
        else:
            print(f"{d:%Y-%m-%d} no games")
        d += timedelta(days=1)
    for bot in BOTS.values():
        save(bot, states[bot.slug], data_dir, datetime.now(timezone.utc))
