"""Israeli CEO Bot: the daily table meeting.

Once every other bot has posted its card for a date, the CEO puts every pick from every card on the table (the pool:
the picks that haven't started, without Marty's Joey-vs-Kok call, one entry per bet when two bots made the same one).
Each bot ranks the whole pool with its own model and its own memory (Persona.evaluate with that bot's brain).

Nobody leaves until all of them agree on four picks. Round 1, each bot will sign off only on its own top pick; every
round each bot concedes one more place down its list (round k: its top k). A pick is agreed once it is inside every
bot's list. The meeting ends in the first round with at least four agreed picks; if more than four clear in that round,
the ones the table likes best overall (lowest total of ranks) are taken. Every pick on the CEO's card is unanimous.

Stakes (1u-3u) follow how quickly the table agreed: 3u when every bot had it in its top quarter of the pool, 2u in
the top half, otherwise 1u. The picks are graded exactly like the originals.
"""
from datetime import timedelta

from . import espn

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
                pool[k] = dict(p, backers=[slug])
    return list(pool.values())


def meeting(pool, voters, n=CARD):
    """voters: {slug: (persona, brain)}. Returns (agreed picks with their votes, minutes dict)."""
    if not pool or not voters:
        return [], {"rounds": 0, "pool": len(pool), "voters": list(voters), "favorites": {}}
    ranks = {}
    favorites = {}
    for slug, (bot, brain) in voters.items():
        rows = bot.evaluate(pool, brain)
        ranks[slug] = {id_(r): i + 1 for i, r in enumerate(rows)}
        favorites[slug] = rows[0]["pick"]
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
    out = []
    for p in chosen:
        key = id_(p)
        votes = {s: ranks[s][key] for s in voters}
        last = max(votes, key=votes.get)
        out.append(dict(p, ceo={"round": agreed_at[key], "votes": votes, "holdout": last, "backers": p["backers"],
                                "pool": len(pool), "total": total(p)}))
    return out, {"rounds": k, "pool": len(pool), "voters": list(voters), "favorites": favorites}


def id_(p):
    return "|".join(str(x) for x in same_bet(p))


def stake(c):
    q = max(c["votes"].values()) / c["pool"]
    return 3.0 if q <= 0.25 else 2.0 if q <= 0.5 else 1.0
