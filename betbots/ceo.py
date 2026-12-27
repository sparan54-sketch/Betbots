"""Israeli CEO Bot: the daily table meeting, a debate and a vote-off.

Since Dec 28, 2026 the meeting is argued for real by Claude agents (debate.claude_meeting). This module is the
simulated meeting it falls back to when that can't run: the bots' numbers are averaged and the lines are stock lines.

Once every other bot has posted its card for a date, the CEO puts every real pick from every card on the table (the pool:
the picks that haven't started, without Marty's Joey-vs-Kok call, one entry per bet when two bots made the same one;
an alt-line pick is rated on its own line's price, see table_fair). No fallbacks: a pick its own bot flagged as a
filler (`forced`: the thin-board daily-minimum plays and the house-rule picks its model doesn't like; `fallback`: a
pick from outside the bot's lane) never reaches the table. If fewer than four real picks are left, his card is shorter.

1. Opening statements: each bot gives its own chance for every pick (its model and its memory: Persona.evaluate).
2. The debate, before every vote: each bot hears the table and revises (Friedkin-Johnsen opinion dynamics with
   personalities, see roundtable.py). It keeps a share of its opening view set by its pride (more on a pick it posted
   itself, more again once one of its picks has been voted off) and takes the rest from the bots it listens to,
   weighted by their clout (Joey and Kok carry the room; a hot week makes a bot louder) and their lane (Persona.fit
   >= 1.15 doubles it, <= 0.6 halves it). Rivals don't listen to each other: a rival's view is left out, and pushes the
   bot the other way. A bot "backs" a pick when its current chance beats the price's break-even. The minutes record
   every mind changed and who changed it, and `floor`: what each bot said (pitches, clashes, conversions, spite,
   digging in, sulking, grudge votes).
3. The Chairman's longshot rule, after the first debate: a pick at +400 or longer stays only if the table's average
   chance beats its break-even by at least 15% (a +1400 needs about 7.7%, not 6.7%), and only the best such longshot
   stays. Small edges on huge prices are mostly noise, and every bot's model leans a little toward the underdog.
4. The vote-off: every round each bot votes to cut the two picks it would risk least on, by its current chance
   (Kelly stake: the share of a bankroll its edge justifies, which doesn't blow up small edges on long prices the way
   EV % does). Pride: a bot never votes off its own pick while it has anything else to cut. Grudges: once a bot's pick
   is voted off it blames one of the bots that cut it (a rival first, else the one that rated it lowest), and that
   bot's picks look a little worse to it (GRUDGE). The two with the most votes go
   (ties: the one with the lower table Kelly), debate, vote again, until four are left. The last round cuts one if
   only one has to go. Then the doors stay locked: the table keeps arguing over the last four until nobody's view
   moves any more (up to LOCKED_IN sessions), and the stakes come from where they ended up.
Every vote is explained (explain): the bot's opening chance and where the debate left it vs the price, its EV, the
signal in its memory that moved it most, whether the bet suits its style and its record on bets like it. Stances, at the
end of the debate: pushed for it (backs it, in its top 3), on board (backs it), hesitant (doesn't back it) or opposed
(its model says the bet loses more than 10% per unit).

Stakes (1u-3u) follow the agreement on each survivor: 3u when every bot backs it, 2u when all but one do, else 1u.
The picks are graded exactly like the originals.
"""
from datetime import timedelta

from . import brain as B
from . import espn
from . import angry, cartel
from . import roundtable as RT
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
                if p.get("pick_en"):     # El Chapo's card is in Spanish; the table's minutes and the CEO's card are not
                    pool[k]["pick"] = pool[k].pop("pick_en")
    return list(pool.values())


def is_fallback(p):
    """A filler its own bot put on the card without an edge: never on the CEO's table."""
    return bool(p.get("forced") or p.get("fallback"))


def table_fair(p):
    """The no-vig chance the table rates a pick on. Joey's alt-line picks carry the ORIGINAL line's fair chance (his
    trial grades both lines), which would rate a harder line like the easier one. The alt line's own other side isn't
    on the pick, so its fair chance is its own implied chance with the original line's margin taken out."""
    o = (p.get("alt") or p.get("alt_prop") or p.get("alt_spread") or {}).get("original")
    if not o or not o.get("implied") or not o.get("fair"):
        return p["fair"]
    return round(min(0.99, p["implied"] * o["fair"] / o["implied"]), 4)


FEATURE = {"move": "the line movement", "rec": "the records", "dog": "the underdog price", "home": "home court/ice",
           "over": "the over", "long": "the long price", "sharp": "the sharp money", "heavy": "the big man",
           "philly": "the Philly grad", "russian": "the Russian", "due": "the \"they're due\" story",
           "hot": "the \"he's hot\" story", "obvious": "the \"too obvious\" story", "tennis": "the tennis"}
NAMES = {"joey": "Joey", "kok": "Kok", "chode": "Chode", "marty": "Marty", "gunnin": "Gunnin'", "bigboys": "Big Boys", "monkey": "Monkey", "cartel": "El Chapo", "angry": "Lil Angry"}


LONGSHOT = 400          # +400 or longer: the Chairman's longshot rule applies
LONGSHOT_EDGE = 1.15    # the table's chance must beat break-even by 15%
OWN_PRIDE = 0.15        # a bot is prouder about a pick it posted itself
WOUNDED = 0.10          # ...and touchier once one of its picks has been voted off
BACKLASH = 0.30         # how hard a rival's view pushes a bot the other way (times the rivalry's heat)
LOCKED_IN = 25          # most closing sessions before the Chairman calls it
GRUDGE = 0.015          # Kelly a pick loses in the eyes of a bot whose own pick its poster helped cut
LANE_IN = 1.03          # a bot rates a bet in its own lane a little higher than its model alone...
LANE_OUT = 0.96         # ...and one far outside its lane a little lower: a real difference of taste at the table
FEATURE_ES = {"move": "el movimiento de la línea", "rec": "los récords", "dog": "el precio de perro",
              "home": "la localía", "over": "el over", "long": "el precio largo", "sharp": "el dinero profesional",
              "heavy": "el grandote"}


def b_of(price):
    return price / 100 if price > 0 else 100 / -price


def breakeven(price):
    return 1 / (1 + b_of(price))


def kelly(p, price):
    """Share of a bankroll a chance of p justifies at this price (negative: the bot would bet against it)."""
    b = b_of(price)
    return (p * (b + 1) - 1) / b


def reasons(bot, brain, row, prob, person=1, es=False):
    """The real reasons a bot's own model and record give for and against a pick, as short phrases:
    (for, against). person=3 says them about the bot ("his" record); es: in Spanish (El Chapo)."""
    pro, con = [], []
    contrib = {k: w * row["features"].get(k, 0.0) for k, w in brain["weights"].items()}
    for k in sorted(contrib, key=lambda x: -abs(contrib[x])):
        if abs(contrib[k]) < 0.02:
            break
        if es:
            if k in FEATURE_ES:
                (pro if contrib[k] > 0 else con).append(f"{FEATURE_ES[k]} está {'a su favor' if contrib[k] > 0 else 'en contra'}")
        else:
            (pro if contrib[k] > 0 else con).append(f"it's got {FEATURE.get(k, k)} {'going for it' if contrib[k] > 0 else 'against it'}")
    my = ("mi" if person == 1 else "su") if es else ("my" if person == 1 else "his")
    fit = bot.fit(row)
    if fit >= 1.15:
        pro.append(f"está en {my} terreno" if es else f"it's right in {my} wheelhouse")
    elif fit <= 0.6:
        con.append(f"no es {my} tipo de apuesta" if es else f"it's not {my} kind of bet")
    if not es:
        segs = [(key, B.seg_stats(brain, key)) for key in B.segment_keys(row)]
        segs = [(key, st) for key, st in segs if st["n"] >= 3 and abs(st["pl"]) >= 1]
        for key, st in sorted(segs, key=lambda x: -abs(x[1]["pl"]))[:2]:
            (pro if st["pl"] > 0 else con).append(f"{my} {key.split(': ', 1)[-1]} bets are {st['w']}-{st['l']}, {st['pl']:+.1f}u")
    ev = prob * (b_of(row["price"]) + 1) - 1
    evs = f"el valor esperado es {ev:+.1%}" if es else f"that's {ev:+.1%} EV"
    (pro if ev > 0 else con).append(evs)
    return pro, con


def stance(rank, ev, backs=None):
    """Where a bot stood when the debate ended."""
    if backs is None:                   # meetings before the debate: by rank alone
        backs = rank <= 8
    if backs:
        return "pushed for it" if rank <= 3 else "on board"
    return "opposed" if ev < -0.10 else "hesitant"


def explain(bot, brain, row, rank, size, opening=None):
    """One bot's view of one pick, with the reasons its own model gives and what the debate did to it."""
    imp = row.get("implied") or 0.0
    p = row["prob"]
    if opening is not None and abs(opening - p) >= 0.0005:
        why = [f"opened at {opening:.1%}, {'came up' if p > opening else 'came down'} to {p:.1%} after hearing the "
               f"table vs the market's {imp:.1%}, EV {row['ev']:+.1%}"]
    else:
        why = [f"{p:.1%} to hit vs the market's {imp:.1%}, EV {row['ev']:+.1%}"]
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
    backs = p > breakeven(row["price"])
    return {"rank": rank, "of": size, "stance": stance(rank, row["ev"], backs), "prob": p, "ev": row["ev"],
            "opening": opening if opening is not None else p, "backs": backs, "why": "; ".join(why)}


def meeting(pool, voters, n=CARD, per_round=2, form=None, seed=""):
    """voters: {slug: (persona, brain)}; form: {slug: units over the last week} (louder when hot). Opening statements,
    then rounds of debate and vote-off (see the module docstring) until `n` are left. Returns (survivors with their
    votes, minutes dict). The minutes carry `floor`: what was said, in order."""
    if not pool or not voters:
        return [], {"format": "debate", "rounds": 0, "pool": len(pool), "voters": list(voters), "favorites": {},
                    "cuts": [], "chairman": [], "changed": [], "floor": []}
    form = form or {}
    by_key = {id_(p): p for p in pool}
    keys = list(by_key)
    price = {k: by_key[k]["price"] for k in keys}
    own = {k: set(by_key[k].get("backers") or []) for k in keys}
    clout = {s: RT.temper(s)["clout"] * RT.form_mult(form.get(s, 0.0)) for s in voters}
    rows, weight, opening = {}, {}, {}
    for slug, (bot, brain) in voters.items():
        rows[slug] = {id_(r): r for r in bot.evaluate(pool, brain)}
        opening[slug], weight[slug] = {}, {}
        for k in keys:
            f = bot.fit(rows[slug][k])
            shade = LANE_IN if f >= 1.15 else LANE_OUT if f <= 0.6 else 1.0     # taste: its own lane looks better
            opening[slug][k] = round(min(0.99, rows[slug][k]["prob"] * shade), 4)
            weight[slug][k] = (2.0 if f >= 1.15 else 0.5 if f <= 0.6 else 1.0) * clout[slug]
    view = {s: dict(opening[s]) for s in voters}
    wounded, grudges = set(), {s: set() for s in voters}
    floor, swayed, last_flip = [], {s: 0 for s in voters}, {}
    nm = lambda s: NAMES.get(s, s)

    def talk(rnd, s, kind, k=None, to=None):
        kw = {"who": nm(to) if to else ""}
        if k is not None:
            kw.update(pick=by_key[k]["pick"], price=fmt(price[k]), pct=f"{view[s][k]:.1%}")
            if getattr(voters[s][0], "crayon", False):      # Lil Angry argues in crayon
                kw["pick"] = angry.scribble(by_key[k]["pick"], by_key[k]["pick"])
            if getattr(voters[s][0], "spanish", False):     # El Chapo argues in Spanish
                try:
                    kw["pick"] = cartel.pick_es(by_key[k])
                except (KeyError, TypeError, ValueError):
                    pass
        line = RT.say(s, kind, seed, **kw)
        if k is not None and kind in ("pitch", "clash", "retort", "convinced", "dropped", "dig"):
            line += receipt(s, kind, k, to, kw)
        floor.append({"round": rnd, "bot": s, "to": to, "kind": kind, "pick": kw.get("pick"), "line": line})

    def reason_of(s, k, backs, person=1, es=False):
        pro, con = reasons(voters[s][0], voters[s][1], rows[s][k], view[s][k], person, es)
        return (pro if backs else con or pro)[0]

    def receipt(s, kind, k, to, kw):
        """The numbers and the real reason behind the line: its own chance, the break-even, the other bot's chance."""
        es = bool(getattr(voters[s][0], "spanish", False))
        be = breakeven(price[k])
        others = [o for o in voters if o != s]
        r = {"pick": kw.get("pick"), "who": kw.get("who"), "mine": f"{view[s][k]:.1%}", "be": f"{be:.1%}",
             "table": f"{sum(view[o][k] for o in others) / max(1, len(others)):.1%}",
             "reason": reason_of(s, k, view[s][k] > be, 1, es)}
        if to:
            r["their"] = f"{view[to][k]:.1%}"
            r["why"] = reason_of(to, k, kind == "convinced" if kind in ("convinced", "dropped") else view[to][k] > be, 3, es)
        txt = RT.receipt(s, kind, **r)
        return f" {txt}" if txt else ""

    def pride(s, k):
        return min(0.9, RT.temper(s)["pride"] + (OWN_PRIDE if s in own[k] else 0) + (WOUNDED if s in wounded else 0))

    def debate(alive, rnd):
        nonlocal view
        new = {s: dict(view[s]) for s in voters}
        for s in voters:
            friends = [o for o in voters if o != s and not RT.heat(s, o)]
            rivals = [o for o in voters if o != s and RT.heat(s, o)]
            for k in alive:
                pr = pride(s, k)
                w = sum(weight[o][k] for o in friends)
                table = sum(weight[o][k] * view[o][k] for o in friends) / w if w else view[s][k]
                pull = {o: (1 - pr) * weight[o][k] / w * (view[o][k] - view[s][k]) for o in friends} if w else {}
                push = {r: RT.heat(s, r) * BACKLASH * (view[s][k] - view[r][k]) for r in rivals}
                new[s][k] = min(0.99, max(0.01, pr * opening[s][k] + (1 - pr) * table + sum(push.values())))
                be = breakeven(price[k])
                if (view[s][k] > be) != (new[s][k] > be):
                    up = new[s][k] > be
                    cand = {**{o: d for o, d in pull.items()}, **{r: d for r, d in push.items()}}
                    by = max(cand, key=lambda o: cand[o] if up else -cand[o]) if cand else None
                    if by is None or (cand[by] > 0) != up:
                        continue                # moved by its own opening view, nobody to credit
                    spite = by in rivals
                    last_flip[(s, k)] = (by, "spite" if spite else "convinced")
                    if not spite:
                        swayed[by] += 1
                    new_view = view
                    view = new                  # quote the new number
                    talk(rnd, s, ("spite_in" if up else "spite_out") if spite else ("convinced" if up else "dropped"), k, by)
                    view = new_view
        view = new

    k_of = lambda s, k: kelly(view[s][k], price[k])
    table_kelly = lambda k: sum(k_of(s, k) for s in voters) / len(voters)
    favorites = {s: by_key[max(keys, key=lambda k: kelly(opening[s][k], price[k]))]["pick"] for s in voters}

    alive = list(keys)
    floor.append({"round": 0, "bot": "ceo", "kind": "open", "line": RT.chair("open", seed, n=len(keys))})
    pitched, fought = {}, set()
    for s in voters:                    # opening pitches: each bot sells its favorite
        pitched[s] = max(keys, key=lambda k: (kelly(opening[s][k], price[k]), k))
        talk(0, s, "pitch", pitched[s])
    for pair in RT.RIVALS:              # rivals go at each other over the pick they disagree on most
        a, b = sorted(pair)
        if a not in voters or b not in voters:
            continue
        split = [k for k in keys if (opening[a][k] > breakeven(price[k])) != (opening[b][k] > breakeven(price[k]))]
        if not split:
            continue
        k = max(split, key=lambda k: (abs(kelly(opening[a][k], price[k]) - kelly(opening[b][k], price[k])), k))
        fan, hater = (a, b) if opening[a][k] > breakeven(price[k]) else (b, a)
        talk(0, hater, "clash", k, fan)
        talk(0, fan, "retort", k, hater)
        fought.add((frozenset((a, b)), k))
    for s in voters:                    # every pitch gets challenged by the bot that likes it least, and answered
        k = pitched[s]
        doubters = [o for o in voters if o != s and opening[o][k] <= breakeven(price[k])
                    and (frozenset((o, s)), k) not in fought]
        if not doubters:
            continue
        o = min(doubters, key=lambda o: (kelly(opening[o][k], price[k]), o))
        talk(0, o, "clash", k, s)
        talk(0, s, "retort", k, o)
        fought.add((frozenset((o, s)), k))
    debate(alive, 1)
    dug = set()
    for s in voters:                    # pride: a bot standing by its own pick against the room
        mine = [k for k in alive if s in own[k] and view[s][k] > breakeven(price[k])
                and sum(view[o][k] for o in voters if o != s) / max(1, len(voters) - 1) < breakeven(price[k])]
        if mine:
            k = max(mine, key=lambda k: (k_of(s, k), k))
            dug.add(s)
            talk(1, s, "dig", k)
    # the Chairman's longshot rule
    chairman = []
    longs = [k for k in alive if price[k] >= LONGSHOT]
    if len(alive) > n and longs:
        avg = {k: sum(view[s][k] for s in voters) / len(voters) for k in longs}
        ok = [k for k in longs if avg[k] >= LONGSHOT_EDGE * breakeven(price[k])]
        keep = max(ok, key=table_kelly) if ok else None
        for k in sorted(longs, key=lambda k: -table_kelly(k)):
            if k == keep or len(alive) <= n:
                continue
            need = LONGSHOT_EDGE * breakeven(price[k])
            why = (f"the table has it at {avg[k]:.1%}; a {fmt(price[k])} needs {need:.1%} to stay" if k not in ok else
                   f"one longshot per card, and {by_key[keep]['pick']} has the stronger case")
            chairman.append({"pick": by_key[k]["pick"], "price": price[k], "backers": by_key[k]["backers"], "why": why})
            floor.append({"round": 1, "bot": "ceo", "kind": "longshot", "pick": by_key[k]["pick"],
                          "line": RT.chair("longshot", seed, pick=by_key[k]["pick"], price=fmt(price[k]), why=why)})
            alive.remove(k)

    against = {k: [] for k in keys}          # [(round, voter)] every vote to cut it
    cuts, out_at = [], {}
    rnd = 0
    while len(alive) > n:
        rnd += 1
        if rnd > 1:
            debate(alive, rnd)
        tally = {k: [] for k in alive}
        for s in voters:
            # pride: never votes off its own pick while it has anything else to cut; grudges: the picks of a bot
            # that cut one of its own look a little worse
            sore = lambda k: GRUDGE if grudges[s] & own[k] else 0.0
            fair = sorted(alive, key=lambda k: (s in own[k], k_of(s, k), k))[:per_round]
            mine = sorted(alive, key=lambda k: (s in own[k], k_of(s, k) - sore(k), k))[:per_round]
            for k in mine:
                tally[k].append(s)
                against[k].append((rnd, s))
                if k not in fair:
                    talk(rnd, s, "grudge", k, next(g for g in sorted(grudges[s]) if g in own[k]))
        gone = sorted(alive, key=lambda k: (-len(tally[k]), table_kelly(k), k))[:min(per_round, len(alive) - n)]
        cuts.append({"round": rnd, "left": len(alive), "out": [{"pick": by_key[k]["pick"], "price": price[k],
                                                                 "backers": by_key[k]["backers"], "votes": len(tally[k]),
                                                                 "by": tally[k]} for k in gone]})
        for k in gone:
            out_at[k] = (rnd, tally[k])
            for p in sorted(own[k] & set(voters)):
                cutters = [v for v in tally[k] if v != p]
                if not cutters:
                    continue
                blame = max(cutters, key=lambda v: (RT.heat(p, v), -k_of(v, k), v))   # a rival first, else the harshest
                wounded.add(p)
                grudges[p].add(blame)
                talk(rnd, p, "sulk", k, blame)
        alive = [k for k in alive if k not in gone]
    if rnd:                             # doors stay locked: they argue over the last four until nobody moves
        for _ in range(LOCKED_IN):
            before = {s: dict(view[s]) for s in voters}
            debate(alive, rnd + 1)
            if all(abs(view[s][k] - before[s][k]) < 0.0005 for s in voters for k in alive):
                break
    top = max(voters, key=lambda s: (swayed[s], clout[s]))
    floor.append({"round": rnd + 1, "bot": "ceo", "kind": "close", "line":
                  RT.chair("close", seed, who=nm(top), k=f"{swayed[top]} mind{'s' if swayed[top] != 1 else ''} changed")
                  if swayed[top] else RT.chair("quiet", seed)})

    def final_row(s, k):
        r = dict(rows[s][k], prob=round(view[s][k], 4))
        r["ev"] = round(view[s][k] * (b_of(price[k]) + 1) - 1, 4)
        return r

    ranks = {s: {k: i + 1 for i, k in enumerate(sorted(keys, key=lambda k: (-k_of(s, k), k)))} for s in voters}
    changed = []
    for s in voters:
        for k in keys:
            was, now = opening[s][k] > breakeven(price[k]), view[s][k] > breakeven(price[k])
            if was != now and (k in alive or k in out_at):
                by, how = last_flip.get((s, k), (None, None))
                changed.append({"bot": s, "pick": by_key[k]["pick"], "from": round(opening[s][k], 4),
                                "to": round(view[s][k], 4), "now": "backs it" if now else "dropped it",
                                "by": by, "how": how})
    out = []
    for k in sorted(alive, key=lambda k: -table_kelly(k)):
        p = by_key[k]
        debate_ = {}
        for s in voters:
            d = explain(voters[s][0], voters[s][1], final_row(s, k), ranks[s][k], len(pool), opening[s][k])
            by, how = last_flip.get((s, k), (None, None))
            if by and (opening[s][k] > breakeven(price[k])) != d["backs"]:
                d["why"] += f"; {'turned against ' + nm(by) if how == 'spite' else 'talked around by ' + nm(by)}"
            if s in own[k]:
                d["why"] += "; it's his own pick"
            debate_[s] = d
        cut_votes = {s: sum(1 for _, v in against[k] if v == s) for s in voters}
        out.append(dict(p, ceo={"format": "debate", "rounds": rnd, "votes": {s: ranks[s][k] for s in voters},
                                "backers": p["backers"], "pool": len(pool), "total": sum(ranks[s][k] for s in voters),
                                "agree": sum(d["backs"] for d in debate_.values()), "seats": len(voters),
                                "table_kelly": round(table_kelly(k), 4), "debate": debate_,
                                "cut_votes": {s: c for s, c in cut_votes.items() if c},
                                "cut_log": [[r, v] for r, v in against[k]]}))
    pitches = []
    for s in voters:
        for k in sorted(keys, key=lambda k: -kelly(opening[s][k], price[k]))[:3]:
            x = {"bot": s, "pick": by_key[k]["pick"], "price": price[k], "rank": ranks[s][k], "made_it": k in alive}
            if k in out_at:
                rd, by = out_at[k]
                worst = min(by, key=lambda o: k_of(o, k))
                x.update(cut_round=rd, cut_by=by, cut_worst=worst, cut_worst_rank=ranks[worst][k],
                         cut_why=explain(voters[worst][0], voters[worst][1], final_row(worst, k), ranks[worst][k],
                                         len(pool), opening[worst][k])["why"])
            elif k not in alive:
                x.update(cut_round=0, cut_by=["chairman"], cut_worst="chairman", cut_worst_rank=0,
                         cut_why=next(c["why"] for c in chairman if c["pick"] == by_key[k]["pick"]))
            pitches.append(x)
    return out, {"format": "debate", "rounds": rnd, "pool": len(pool), "voters": list(voters), "favorites": favorites,
                 "cuts": cuts, "chairman": chairman, "changed": changed, "pitches": pitches, "floor": floor,
                 "clout": {s: round(clout[s], 2) for s in voters}, "swayed": {s: c for s, c in swayed.items() if c},
                 "grudges": {s: sorted(g) for s, g in grudges.items() if g}}


def summary(c):
    """One line on where the table stood: who pushed, who hesitated, who opposed, and who tried to vote it off."""
    by = {}
    for s, d in c["debate"].items():
        by.setdefault(d["stance"], []).append(NAMES.get(s, s))
    bits = [f"{st.capitalize()}: {', '.join(by[st])}." for st in ("pushed for it", "on board", "hesitant", "opposed") if st in by]
    if "agree" in c:
        bits.insert(0, f"After the debate {c['agree']} of {c['seats']} back it.")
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
    """3u when every bot backs it after the debate, 2u when all but one do, otherwise 1u."""
    if "agree" in c:
        return 3.0 if c["agree"] >= c["seats"] else 2.0 if c["agree"] >= c["seats"] - 1 else 1.0
    q = max(c["votes"].values()) / c["pool"]          # meetings before the debate
    return 3.0 if q <= 0.25 else 2.0 if q <= 0.5 else 1.0
