"""Israeli CEO Bot: the daily table meeting.

Once every other bot has posted its card for a date, the CEO puts every pick from every card on the table (the pool:
the picks that haven't started, without Marty's Joey-vs-Kok call, one entry per bet when two bots made the same one;
an alt-line pick is rated on its own line's price, see table_fair).
Each bot ranks the whole pool with its own model and its own memory (Persona.evaluate with that bot's brain).

Nobody leaves until all of them agree on four picks. Round 1, each bot will sign off only on its own top pick; every
round each bot concedes one more place down its list (round k: its top k). A pick is agreed once it is inside every
bot's list. The meeting ends in the first round with at least four agreed picks; if more than four clear in that round,
the ones the table likes best overall (lowest total of ranks) are taken. Every pick on the CEO's card is unanimous.

Every vote is explained (explain): the bot's own chance vs the market's, its EV, the signal in its memory that moved it
most, whether the bet suits its style (Persona.fit) and its record on bets like it. Each vote gets a stance: pushed
for it (its top 3), on board (top 8), hesitant (further down) or opposed (further down, and its model says the bet
loses more than 10% per unit). The
minutes keep each bot's top 3 pitches and, for those that never got six signatures, who blocked them.

Stakes (1u-3u) follow how quickly the table agreed: 3u when every bot had it in its top quarter of the pool, 2u in
the top half, otherwise 1u. The picks are graded exactly like the originals.
"""
from datetime import timedelta

from . import brain as B
from . import espn
from .odds import fmt

CARD = 4


def same_bet(p):
    return (p["event_id"], p["market"], p["side"], p.get("line"), p.get("player"), p.get("pick"))


def table_pool(cards, now):
    """Every live pick on the posted cards: no Joey-vs-Kok call, nothing that has started, one entry per bet.
    `cards` is {slug: [picks]}. Returns rows with `backers` (the bots that made it)."""
    soon = now + timedelta(minutes=10)
    pool = {}
    for slug, picks in cards.items():
        for p in picks:
            if p["market"] == "H2H" or p.get("withdrawn") or p.get("result") is not None:
                continue
            if espn.parse_time(p["start"]) < soon:
                continue
            k = same_bet(p)
            if k in pool:
                pool[k]["backers"].append(slug)
            else:
                pool[k] = dict(p, backers=[slug], fair=table_fair(p))
    return list(pool.values())


def table_fair(p):
    """The no-vig chance the table rates a pick on. Joey's alt-line picks carry the ORIGINAL line's fair chance (his
    trial grades both lines), which would rate a harder line like the easier one. The alt line's own other side isn't
    on the pick, so its fair chance is its own implied chance with the original line's margin taken out."""
    o = (p.get("alt") or {}).get("original")
    if not o or not o.get("implied") or not o.get("fair"):
        return p["fair"]
    return round(min(0.99, p["implied"] * o["fair"] / o["implied"]), 4)


FEATURE = {"move": "the line movement", "rec": "the records", "dog": "the underdog price", "home": "home court/ice",
           "over": "the over", "long": "the long price", "sharp": "the sharp money", "heavy": "the big man",
           "philly": "the Philly grad", "russian": "the Russian", "due": "the \"they're due\" story",
           "hot": "the \"he's hot\" story", "obvious": "the \"too obvious\" story", "tennis": "the tennis"}
NAMES = {"joey": "Joey", "kok": "Kok", "chode": "Chode", "marty": "Marty", "gunnin": "Gunnin'", "bigboys": "Big Boys"}


def stance(rank, ev):
    """Where a bot stood before the table wore it down: its top 3 it pushed for, its top 8 it was on board with,
    further down it was hesitant, and opposed when it also thinks the bet loses more than 10% per unit."""
    if rank <= 3:
        return "pushed for it"
    if rank <= 8:
        return "on board"
    return "opposed" if ev < -0.10 else "hesitant"


def explain(bot, brain, row, rank, size):
    """One bot's vote on one pick, with the reasons its own model gives."""
    imp = row.get("implied") or 0.0
    why = [f"{row['prob']:.1%} to hit vs the market's {imp:.1%}, EV {row['ev']:+.1%}"]
    contrib = {k: w * row["features"].get(k, 0.0) for k, w in brain["weights"].items()}
    k = max(contrib, key=lambda x: abs(contrib[x]), default=None)
    if k and abs(contrib[k]) >= 0.02:
        why.append(f"{'likes' if contrib[k] > 0 else 'marks it down for'} {FEATURE.get(k, k)}")
    fit = bot.fit(row)
    if fit <= 0.6:
        why.append("not his kind of bet")
    elif fit >= 1.15:
        why.append("right in his wheelhouse")
    segs = [(key, B.seg_stats(brain, key)) for key in B.segment_keys(row)]
    segs = [(key, st) for key, st in segs if st["n"] >= 3]
    if segs and row["seg_mult"] < 0.85:
        key, st = min(segs, key=lambda x: x[1]["pl"])
        why.append(f"his {key.split(': ', 1)[-1]} bets are {st['w']}-{st['l']}, {st['pl']:+.1f}u")
    elif segs and row["seg_mult"] > 1.15:
        key, st = max(segs, key=lambda x: x[1]["pl"])
        why.append(f"his {key.split(': ', 1)[-1]} bets are {st['w']}-{st['l']}, {st['pl']:+.1f}u")
    if row["price"] >= 400 and rank > 3:
        why.append("too swingy for his sizing math")
    return {"rank": rank, "of": size, "stance": stance(rank, row["ev"]), "prob": row["prob"], "ev": row["ev"],
            "why": "; ".join(why)}


def meeting(pool, voters, n=CARD):
    """voters: {slug: (persona, brain)}. Returns (agreed picks with their votes, minutes dict)."""
    if not pool or not voters:
        return [], {"rounds": 0, "pool": len(pool), "voters": list(voters), "favorites": {}}
    ranks, rows, order = {}, {}, {}
    favorites = {}
    for slug, (bot, brain) in voters.items():
        ranked = bot.evaluate(pool, brain)
        ranks[slug] = {id_(r): i + 1 for i, r in enumerate(ranked)}
        rows[slug] = {id_(r): r for r in ranked}
        order[slug] = ranked
        favorites[slug] = ranked[0]["pick"]
    want = min(n, len(pool))
    agreed_at = {}
    k = 0
    while len(agreed_at) < want:
        k += 1
        for p in pool:
            key = id_(p)
            if key not in agreed_at and all(ranks[s][key] <= k for s in voters):
                agreed_at[key] = k
    total = lambda p: sum(ranks[s][id_(p)] for s in voters)
    chosen = sorted((p for p in pool if id_(p) in agreed_at), key=lambda p: (agreed_at[id_(p)], total(p)))[:want]
    taken = {id_(p) for p in chosen}
    out = []
    for p in chosen:
        key = id_(p)
        votes = {s: ranks[s][key] for s in voters}
        last = max(votes, key=votes.get)
        debate = {s: explain(voters[s][0], voters[s][1], rows[s][key], votes[s], len(pool)) for s in voters}
        out.append(dict(p, ceo={"round": agreed_at[key], "votes": votes, "holdout": last, "backers": p["backers"],
                                "pool": len(pool), "total": total(p), "debate": debate}))
    pitches = []
    for s in voters:
        for r in order[s][:3]:
            key = id_(r)
            blocker = max(voters, key=lambda o: ranks[o][key])
            pitches.append({"bot": s, "pick": r["pick"], "price": r["price"], "rank": ranks[s][key], "made_it": key in taken,
                            "blocked_by": None if key in taken else blocker,
                            "blocker_rank": None if key in taken else ranks[blocker][key],
                            "blocker_why": None if key in taken else explain(voters[blocker][0], voters[blocker][1],
                                                                              rows[blocker][key], ranks[blocker][key],
                                                                              len(pool))["why"]})
    return out, {"rounds": k, "pool": len(pool), "voters": list(voters), "favorites": favorites, "pitches": pitches}


def summary(c):
    """One line on where the table stood: who pushed, who hesitated, who opposed, and why the holdout came around."""
    by = {}
    for s, d in c["debate"].items():
        by.setdefault(d["stance"], []).append(NAMES.get(s, s))
    bits = [f"{st.capitalize()}: {', '.join(by[st])}." for st in ("pushed for it", "on board", "hesitant", "opposed") if st in by]
    h = c["debate"][c["holdout"]]
    if c["round"] > 3:
        bits.append(f"Last to sign: {NAMES.get(c['holdout'], c['holdout'])} (#{h['rank']}: {h['why']}). Everything "
                    f"he liked more was blocked by someone else, so he came around in round {c['round']}.")
    return " ".join(bits)


def id_(p):
    return "|".join(str(x) for x in same_bet(p))


def stake(c):
    q = max(c["votes"].values()) / c["pool"]
    return 3.0 if q <= 0.25 else 2.0 if q <= 0.5 else 1.0
