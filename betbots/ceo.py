"""Israeli CEO Bot: the daily table meeting.

Once every other bot has posted its card for a date, the CEO puts every real pick from every card on the table (the pool:
the picks that haven't started, without Marty's Joey-vs-Kok call, one entry per bet when two bots made the same one;
an alt-line pick is rated on its own line's price, see table_fair). No fallbacks: a pick its own bot flagged as a
filler (`forced`: the thin-board daily-minimum plays and the house-rule picks its model doesn't like; `fallback`: a
pick from outside the bot's lane) never reaches the table. If fewer than four real picks are left, his card is shorter.
Each bot ranks the whole pool with its own model and its own memory (Persona.evaluate with that bot's brain).

The vote-off: every round each bot votes to cut the two picks it likes least of those still on the table. The two with
the most votes go (ties: the one the whole table ranks lower, by total of ranks), and the rounds go on until four are
left. The last round cuts one if only one has to go.

Every vote is explained (explain): the bot's own chance vs the market's, its EV, the signal in its memory that moved it
most, whether the bet suits its style (Persona.fit) and its record on bets like it. Each vote gets a stance: pushed
for it (its top 3), on board (top 8), hesitant (further down) or opposed (further down, and its model says the bet
loses more than 10% per unit). The minutes keep every round's cuts and each bot's top 3 pitches with when they were
voted off and by whom.

Stakes (1u-3u) follow how much the table liked the survivors: 3u when every bot had it in its top quarter of the
pool, 2u in the top half, otherwise 1u. The picks are graded exactly like the originals.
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
            if p["market"] == "H2H" or p.get("withdrawn") or p.get("result") is not None or is_fallback(p):
                continue
            if espn.parse_time(p["start"]) < soon:
                continue
            k = same_bet(p)
            if k in pool:
                pool[k]["backers"].append(slug)
            else:
                pool[k] = dict(p, backers=[slug], fair=table_fair(p))
    return list(pool.values())


def is_fallback(p):
    """A filler its own bot put on the card without an edge: never on the CEO's table."""
    return bool(p.get("forced") or p.get("fallback"))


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
NAMES = {"joey": "Joey", "kok": "Kok", "chode": "Chode", "marty": "Marty", "gunnin": "Gunnin'", "bigboys": "Big Boys", "monkey": "Monkey"}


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


def meeting(pool, voters, n=CARD, per_round=2):
    """voters: {slug: (persona, brain)}. The vote-off: each round every bot votes to cut its two least favourite picks
    still on the table; the two with the most votes go, until `n` are left. Returns (survivors with their votes,
    minutes dict)."""
    if not pool or not voters:
        return [], {"format": "voteoff", "rounds": 0, "pool": len(pool), "voters": list(voters), "favorites": {}, "cuts": []}
    ranks, rows, order, favorites = {}, {}, {}, {}
    for slug, (bot, brain) in voters.items():
        ranked = bot.evaluate(pool, brain)
        ranks[slug] = {id_(r): i + 1 for i, r in enumerate(ranked)}
        rows[slug] = {id_(r): r for r in ranked}
        order[slug] = ranked
        favorites[slug] = ranked[0]["pick"]
    by_key = {id_(p): p for p in pool}
    total = lambda key: sum(ranks[s][key] for s in voters)
    alive = list(by_key)
    against = {key: [] for key in by_key}          # [(round, voter)] every vote to cut it
    cuts, out_at = [], {}
    rnd = 0
    while len(alive) > n:
        rnd += 1
        tally = {key: [] for key in alive}
        for s in voters:
            for key in sorted(alive, key=lambda k: ranks[s][k])[-per_round:]:
                tally[key].append(s)
                against[key].append((rnd, s))
        gone = sorted(alive, key=lambda k: (-len(tally[k]), -total(k), k))[:min(per_round, len(alive) - n)]
        cuts.append({"round": rnd, "left": len(alive), "out": [{"pick": by_key[k]["pick"], "price": by_key[k]["price"],
                                                                 "backers": by_key[k]["backers"], "votes": len(tally[k]),
                                                                 "by": tally[k]} for k in gone]})
        for k in gone:
            out_at[k] = (rnd, tally[k])
        alive = [k for k in alive if k not in gone]
    out = []
    for key in sorted(alive, key=total):
        p = by_key[key]
        votes = {s: ranks[s][key] for s in voters}
        debate = {s: explain(voters[s][0], voters[s][1], rows[s][key], votes[s], len(pool)) for s in voters}
        cut_votes = {s: sum(1 for _, v in against[key] if v == s) for s in voters}
        out.append(dict(p, ceo={"format": "voteoff", "rounds": rnd, "votes": votes, "backers": p["backers"],
                                "pool": len(pool), "total": total(key), "debate": debate,
                                "cut_votes": {s: c for s, c in cut_votes.items() if c},
                                "cut_log": [[r, v] for r, v in against[key]]}))
    pitches = []
    for s in voters:
        for r in order[s][:3]:
            key = id_(r)
            x = {"bot": s, "pick": r["pick"], "price": r["price"], "rank": ranks[s][key], "made_it": key not in out_at}
            if key in out_at:
                rd, by = out_at[key]
                worst = max(by, key=lambda o: ranks[o][key])
                x.update(cut_round=rd, cut_by=by, cut_worst=worst, cut_worst_rank=ranks[worst][key],
                         cut_why=explain(voters[worst][0], voters[worst][1], rows[worst][key], ranks[worst][key],
                                         len(pool))["why"])
            pitches.append(x)
    return out, {"format": "voteoff", "rounds": rnd, "pool": len(pool), "voters": list(voters), "favorites": favorites,
                 "cuts": cuts, "pitches": pitches}


def summary(c):
    """One line on where the table stood: who pushed, who hesitated, who opposed, and who tried to vote it off."""
    by = {}
    for s, d in c["debate"].items():
        by.setdefault(d["stance"], []).append(NAMES.get(s, s))
    bits = [f"{st.capitalize()}: {', '.join(by[st])}." for st in ("pushed for it", "on board", "hesitant", "opposed") if st in by]
    if not c.get("rounds"):
        bits.append("Not enough real picks on the table for a vote: it went straight on the card.")
        return " ".join(bits)
    log = {}
    for r, s in c.get("cut_log", []):
        log.setdefault(s, []).append(r)
    if not log:
        bits.append(f"Nobody voted to cut it in any of the {c['rounds']} rounds.")
    else:
        who = "; ".join(f"{NAMES.get(s, s)} (round{'s' if len(rs) > 1 else ''} {', '.join(map(str, rs))})"
                        for s, rs in sorted(log.items(), key=lambda x: x[1][0]))
        bits.append(f"Votes to cut it: {who}. Never enough to knock it off in {c['rounds']} rounds.")
    return " ".join(bits)


def id_(p):
    return "|".join(str(x) for x in same_bet(p))


def stake(c):
    q = max(c["votes"].values()) / c["pool"]
    return 3.0 if q <= 0.25 else 2.0 if q <= 0.5 else 1.0
