"""The Round Table, argued for real: every seat is its own Claude agent.

ceo.meeting is a numbers simulation: the bots' chances get averaged toward each other and the lines on the floor are
picked from templates. This is the real debate the user asked for on Dec 27, 2026. Each seat is a separate Claude call
with its own persona, its own record and its own model's reasons. Every seat reads the same sheet: every pick on the
table, its price, the market's chance, the no-vig chance, why its poster picked it, and every seat's model chance.
It reads everything said so far, answers a specific bot's actual point, says which picks it backs and votes picks off.
A seat changes its mind only for a reason someone gave, and it has to say whose.

How a meeting runs (claude_meeting):
0. Opening statements: every seat pitches the pick it wants most and says which picks it backs.
   The Chairman's longshot rule then runs on the models' numbers, exactly as in ceo.meeting.
1. Rounds of debate and vote (up to VOTE_ROUNDS, fewer for a small table). Every seat hears the whole floor, answers
   someone, updates what it backs and votes off as many picks as the round cuts. Most votes go. Ties go to the pick
   fewer seats back, then to the lower table Kelly on the models' numbers. A seat can't vote off its own pick while
   anything else is left to cut. The cuts are spread over the rounds until four are left.
2. Closing: every seat gives its last word on the four that survived, and whether it backs each one.
Stakes come from the closing backing, as before: 3u when every seat backs a pick, 2u when all but one do, else 1u.

Honesty rules for the seats: only numbers and facts on the sheet or said at the table, no outside stats, injuries or
news; every pick is named by its table id, so nothing off the table can get on the card. Anything that comes back
broken (no API key, an error, a refusal, bad JSON) never stands in as a result: one seat's bad turn makes it vote by
its model numbers for that round and say nothing, and if half the table can't talk, the whole meeting falls back to
ceo.meeting and the minutes say so (engine "sim").

Settings: ANTHROPIC_API_KEY (a GitHub Actions secret), BETBOTS_DEBATE_MODEL (default claude-opus-5-6).
"""
import json
import math
import os
from concurrent.futures import ThreadPoolExecutor

from . import ceo
from . import roundtable as RT
from .odds import fmt

MODEL = "claude-opus-5-6"
EFFORT = "medium"
MAX_TOKENS = 8000
VOTE_ROUNDS = 3
SPEECH_WORDS = 70
TIMEOUT = 180            # seconds per call; the SDK retries timeouts and rate limits
NAMES = ceo.NAMES

VOICE = {   # how each seat talks; the persona's own tagline and style come with it
    "joey": "an old-school mob boss who used to run the family. Calm, threatening, 'listen to me', 'fuggedaboutit'.",
    "kok": "loud, proud and campy. Calls everyone darling, sweetie, babe. Hunts underdogs and hates chalk.",
    "chode": "a couch-bound sharp-money guy, beer in hand, few words. Fades Kok on principle and hates Philly.",
    "gunnin": "a rocking-chair cowboy with a stutter (w-well, p-partner) and a Southern drawl. Loves a big payout.",
    "bigboys": "a sumo superfan who bets on the biggest body in the building. Talks in ring and weight-class terms.",
    "monkey": "a by-the-book mall cop on a security scooter. Radio talk, 'logged and filed', writes everyone up.",
    "cartel": ("El Patrón de la Mesa. He speaks ONLY Spanish, every word of every speech, never English. Proud, calm, "
               "a cold beer always on the table."),
    "angry": ("a tiny furious kid on a trike who writes in crayon: short, mostly capitals, terrible spelling and "
              "punctuation (becuz, favrit, stinky). Whenever he gives a reason it is only \"Poopy head\" or "
              "\"Roy Williams\", never a real one. He won't budge and he can't stand Kok."),
}

RULES = """You are one seat at the Round Table, the daily meeting where eight betting bots argue over every pick on their cards and vote picks off until four are left. Those four go on the Chairman's card, staked by how many seats back them at the end. Your record rides on the table doing well, so fight for what you believe and against what you think loses.

How to argue:
- Use only facts and numbers that are on the sheet below or that someone said at this table. Never make up stats, injuries, news, trends or records. If the sheet doesn't say it, don't claim it.
- Name picks by their table id and name, like "P4 Browns +3.5".
- When you answer someone, deal with the point they actually made (quote or restate it) and say why it's right or wrong. Don't just insult them.
- You may change your mind only for a reason someone gave at the table. If you do, say who changed it and why.
- Stay in character. Trash talk is aimed at the other bots' takes, never at real people, and never about race, religion, nationality, gender, sexuality or disability. No slurs.
- Keep every speech under {words} words.

How to read the sheet: price is American odds; "mkt" is the chance the price implies; "fair" is the no-vig chance; "be" is the break-even chance at that price. Each seat's column is its own model's chance that the pick wins (a seat backs a pick when its chance beats "be"). "posted by" is who put it on their card, and "why" is what its poster said."""


def available():
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def client_or_none():
    if not available():
        return None
    try:
        import anthropic
    except ImportError:
        return None
    return anthropic.Anthropic(timeout=TIMEOUT, max_retries=4)


def pct(x):
    return f"{x * 100:.1f}%"


def label(p):
    """A pick's name with enough to know which game it is: "Over 5.5" alone could be any total on the board."""
    pick = p["pick"]
    if p.get("player") and p["player"] not in pick:
        return f"{p['player']} {pick}"
    if p.get("market") == "TOTAL" or pick.startswith(("Over", "Under")) and not p.get("player"):
        return f"{p.get('matchup', '')} {pick}".strip()
    return pick


def sheet(ids, by_key, opening, seats):
    """The table sheet every seat reads: one block per pick, with every seat's model chance."""
    out = []
    for i in ids:
        p = by_key[i]
        be = ceo.breakeven(p["price"])
        chances = ", ".join(f"{NAMES.get(s, s)} {pct(opening[s][i])}" for s in seats)
        why = " ".join(str(p.get("reasoning") or "").split())[:260]
        out.append(f"{i} {label(p)} ({fmt(p['price'])}) | {p.get('league_name', '')}: {p.get('matchup', '')} | "
                   f"mkt {pct(p.get('implied') or 0)}, fair {pct(p.get('fair') or 0)}, be {pct(be)} | posted by "
                   f"{', '.join(NAMES.get(b, b) for b in p.get('backers') or [])}\n  seats: {chances}"
                   + (f"\n  why: {why}" if why else ""))
    return "\n".join(out)


def persona(slug, bot, notes, record, form):
    t = RT.temper(slug)
    stubborn = ("very stubborn: you almost never change your mind" if t["pride"] >= 0.7 else
                "proud: it takes a real argument to move you" if t["pride"] >= 0.55 else
                "open-minded: a good argument can move you")
    clout = ("the room listens when you talk" if t["clout"] >= 1.1 else
             "people tend to talk over you" if t["clout"] < 0.85 else "you hold your own")
    rivals = [NAMES.get(o, o) for o in sorted(RT.TEMPER) if o != slug and RT.heat(slug, o)]
    lines = [f"Your seat: {NAMES.get(slug, slug)} ({bot.name}, \"{bot.nickname}\").",
             f"Who you are: {bot.tagline}", f"How you bet: {bot.style}",
             f"How you talk: {VOICE.get(slug, 'plainly')}",
             f"At this table you are {stubborn}, and {clout}."]
    if rivals:
        lines.append(f"You can't stand {', '.join(rivals)}: you don't take their word for anything.")
    if record:
        lines.append(f"Your record: {record}. Last 7 days: {form:+.2f}u.")
    if notes:
        lines.append("What your own model says about the picks it likes most (true, from your betting history):\n"
                     + "\n".join(notes))
    return "\n".join(lines)


def schema(ids, seats, kind):
    pick = {"type": "string", "enum": list(ids)}
    props = {"speech": {"type": "string"},
             "backs": {"type": "array", "items": pick}}
    req = ["speech", "backs"]
    if kind == "open":
        props["favorite"] = pick
        req.append("favorite")
    else:
        props["reply_to"] = {"type": "string", "enum": [s for s in seats] + ["table"]}
        props["changed"] = {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["pick", "now", "by", "why"],
            "properties": {"pick": pick, "now": {"type": "string", "enum": ["back", "fade"]},
                           "by": {"type": "string", "enum": [s for s in seats] + ["none"]},
                           "why": {"type": "string"}}}}
        req += ["reply_to", "changed"]
    if kind == "vote":
        props["cut"] = {"type": "array", "items": pick}
        req.append("cut")
    if kind == "close":
        props["notes"] = {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["pick", "note"],
            "properties": {"pick": pick, "note": {"type": "string"}}}}
        req.append("notes")
    return {"type": "object", "additionalProperties": False, "required": req, "properties": props}


class Table:
    """One meeting's Claude calls. `client` is an anthropic.Anthropic (or a stand-in with the same messages API)."""

    def __init__(self, client, model=None):
        self.client = client
        self.model = model or os.environ.get("BETBOTS_DEBATE_MODEL") or MODEL
        self.usage = {"calls": 0, "failed": 0, "input": 0, "output": 0, "cache_read": 0, "cache_write": 0}

    def ask(self, shared, mine, prompt, fmt_schema):
        """One seat's turn. Returns the parsed JSON, or None if nothing usable came back."""
        for _ in range(2):
            try:
                r = self.client.beta.messages.create(
                    model=self.model, max_tokens=MAX_TOKENS,
                    betas=["server-side-fallback-2026-07-01"], fallbacks="default",
                    output_config={"effort": EFFORT, "format": {"type": "json_schema", "schema": fmt_schema}},
                    system=[{"type": "text", "text": shared, "cache_control": {"type": "ephemeral"}},
                            {"type": "text", "text": mine}],
                    messages=[{"role": "user", "content": prompt}])
            except Exception as e:      # the SDK already retried what retrying helps; anything left is a lost turn
                print(f"  debate: call failed: {type(e).__name__}: {str(e)[:200]}")
                if type(e).__name__ in ("AuthenticationError", "PermissionDeniedError", "NotFoundError"):
                    raise
                break
            self.usage["calls"] += 1
            u = getattr(r, "usage", None)
            if u is not None:
                self.usage["input"] += getattr(u, "input_tokens", 0) or 0
                self.usage["output"] += getattr(u, "output_tokens", 0) or 0
                self.usage["cache_read"] += getattr(u, "cache_read_input_tokens", 0) or 0
                self.usage["cache_write"] += getattr(u, "cache_creation_input_tokens", 0) or 0
            if r.stop_reason != "end_turn":     # refusal, schema_enforcement_failed, max_tokens: discard, try once more
                print(f"  debate: unusable turn ({r.stop_reason})")
                continue
            text = next((b.text for b in reversed(r.content) if b.type == "text"), "")
            try:
                return json.loads(text)
            except (ValueError, TypeError):
                print("  debate: turn wasn't valid JSON")
                continue
        self.usage["failed"] += 1
        return None


def claude_meeting(pool, voters, n=ceo.CARD, form=None, records=None, client=None, model=None, log=print):
    """The real debate. Same return shape as ceo.meeting: (survivors with their `ceo` votes, minutes), with
    minutes["engine"] = "claude". Returns None when the table couldn't talk (no client, a bad key, or half the seats
    failing in a round): the caller then holds ceo.meeting instead."""
    client = client or client_or_none()
    if client is None or len(pool) <= n or not voters:
        return None
    form, records = form or {}, records or {}
    seats = list(voters)
    table = Table(client, model)
    by_key = {}
    for i, p in enumerate(sorted(pool, key=lambda p: (p.get("start") or "", p["pick"]))):
        by_key[f"P{i + 1}"] = p
    ids = list(by_key)
    tid = {ceo.id_(p): i for i, p in by_key.items()}
    price = {i: by_key[i]["price"] for i in ids}
    own = {i: set(by_key[i].get("backers") or []) for i in ids}
    rows, opening = {}, {}
    for s, (bot, brain) in voters.items():
        rows[s] = {tid[ceo.id_(r)]: r for r in bot.evaluate(pool, brain)}
        opening[s] = {i: rows[s][i]["prob"] for i in ids}
    k_of = lambda s, i: ceo.kelly(opening[s][i], price[i])
    table_kelly = lambda i: sum(k_of(s, i) for s in seats) / len(seats)
    ranks = {s: {i: r + 1 for r, i in enumerate(sorted(ids, key=lambda i: (-k_of(s, i), i)))} for s in seats}
    why = {s: {i: ceo.explain(voters[s][0], voters[s][1], rows[s][i], ranks[s][i], len(pool))["why"] for i in ids}
           for s in seats}
    shared = RULES.format(words=SPEECH_WORDS) + "\n\nTHE SHEET\n" + sheet(ids, by_key, opening, seats)
    mine = {}
    for s in seats:
        top = sorted(ids, key=lambda i: ranks[s][i])[:6]
        posted = [i for i in ids if s in own[i] and i not in top]
        notes = [f"- {i} {label(by_key[i])}: {why[s][i]}" for i in top + posted]
        mine[s] = persona(s, voters[s][0], notes, records.get(s), form.get(s, 0.0))

    floor, cuts, chairman, changed = [], [], [], []
    backs = {s: set() for s in seats}
    against = {i: [] for i in ids}
    out_at = {}
    nm = lambda s: NAMES.get(s, s)

    def heard():
        lines = []
        for f in floor:
            who = "The Chairman" if f["bot"] == "ceo" else nm(f["bot"])
            to = f" (to {nm(f['to'])})" if f.get("to") else ""
            lines.append(f"[{'Opening' if f['round'] == 0 else 'Round ' + str(f['round'])}] {who}{to}: {f['line']}")
        return "\n".join(lines) or "(nobody has spoken yet)"

    def standing(alive):
        return "\n".join(f"{i} {label(by_key[i])} ({fmt(price[i])}): backed by "
                         + (", ".join(nm(s) for s in seats if i in backs[s]) or "nobody") for i in alive)

    def prompt_for(rnd, kind, alive, k=0):
        base = (f"Picks still on the table:\n{standing(alive)}\n\nWhat's been said so far:\n{heard()}\n\n")
        ask = {
            "open": (f"Opening statements. Pitch the one pick you want on the card most (it can be anyone's), with "
                     f"your real reason. In backs, list every pick you'd bet right now."),
            "vote": (f"Round {rnd}. {len(alive)} picks left and {k} get voted off this round. Answer the bot whose "
                     f"point matters most to you (reply_to) and make your case. In backs, list every pick you'd bet "
                     f"now. In cut, vote off exactly {k} picks: the ones you think lose. You can't vote off a pick you "
                     f"posted yourself while there are others to cut. In changed, list every pick you switched on "
                     f"since your last turn, who moved you and why (empty if none)."),
            "close": (f"Closing. These {len(alive)} picks made the card. Give your last word to the table (reply_to "
                      f"someone if you want). In backs, list the ones you'd put your own money on. In notes, one "
                      f"short sentence on each of them. In changed, any pick you switched on since your last turn."),
        }[kind]
        return base + ask

    def run(rnd, kind, alive, k=0):
        """Every seat speaks once, in parallel (the first alone, so the shared sheet is cached for the rest)."""
        sch = schema(alive, seats, kind)
        prompt = prompt_for(rnd, kind, alive, k)
        res = {}

        def one(s):
            extra = " Tu discurso, todo en español." if s == "cartel" else ""
            return s, table.ask(shared, mine[s], prompt + extra, sch)

        first = one(seats[0])
        res[first[0]] = first[1]
        with ThreadPoolExecutor(max_workers=min(8, len(seats))) as ex:
            for s, r in ex.map(one, seats[1:]):
                res[s] = r
        bad = [s for s in seats if res[s] is None]
        if bad:
            log(f"  debate: {', '.join(nm(s) for s in bad)} couldn't talk in {kind} {rnd}")
        if len(bad) * 2 >= len(seats):
            raise RuntimeError(f"half the table couldn't talk in {kind} {rnd}")
        return res

    def speak(rnd, s, r, kind):
        to = r.get("reply_to")
        to = to if to in seats and to != s else None
        pick = r.get("favorite") if kind == "pitch" else None
        floor.append({"round": rnd, "bot": s, "to": to, "kind": kind,
                      "pick": by_key[pick]["pick"] if pick in by_key else None,
                      "line": " ".join(str(r.get("speech") or "").split())})

    def take_backs(rnd, s, r, alive):
        new = {i for i in (r.get("backs") or []) if i in alive}
        flips = {i: ("back" if i in new else "fade") for i in alive if (i in new) != (i in backs[s])}
        if rnd > 0:
            said = {c.get("pick"): c for c in (r.get("changed") or []) if isinstance(c, dict)}
            for i, now in flips.items():
                c = said.get(i) or {}
                by = c.get("by") if c.get("by") in seats and c.get("by") != s else None
                reason = " ".join(str(c.get("why") or "").split())
                changed.append({"bot": s, "pick": by_key[i]["pick"], "round": rnd,
                                "now": "backs it" if now == "back" else "dropped it", "by": by,
                                "how": "convinced" if by else None, "why": reason})
                if reason:
                    floor.append({"round": rnd, "bot": s, "to": by, "kind": "convinced" if now == "back" else "dropped",
                                  "pick": by_key[i]["pick"], "line": reason})
        backs[s] = new

    try:
        alive = list(ids)
        floor.append({"round": 0, "bot": "ceo", "kind": "open", "line":
                      f"Phones on the table. {len(ids)} real picks, {n} seats on the card. Make your case with what's "
                      f"on the sheet, answer each other, and nobody leaves until {n} are left."})
        log(f"  debate: opening statements ({len(seats)} seats, {len(ids)} picks, {table.model})")
        res = run(0, "open", alive)
        favorites = {}
        for s in seats:
            r = res[s]
            if r is None:
                fav = max(alive, key=lambda i: (k_of(s, i), i))
                backs[s] = {i for i in alive if opening[s][i] > ceo.breakeven(price[i])}
            else:
                fav = r.get("favorite") if r.get("favorite") in alive else max(alive, key=lambda i: (k_of(s, i), i))
                r["favorite"] = fav
                speak(0, s, r, "pitch")
                take_backs(0, s, r, alive)
            favorites[s] = by_key[fav]["pick"]

        # the Chairman's longshot rule, on the models' numbers (as in ceo.meeting)
        longs = [i for i in alive if price[i] >= ceo.LONGSHOT]
        if len(alive) > n and longs:
            avg = {i: sum(opening[s][i] for s in seats) / len(seats) for i in longs}
            ok = [i for i in longs if avg[i] >= ceo.LONGSHOT_EDGE * ceo.breakeven(price[i])]
            keep = max(ok, key=table_kelly) if ok else None
            for i in sorted(longs, key=lambda i: -table_kelly(i)):
                if i == keep or len(alive) <= n:
                    continue
                need = ceo.LONGSHOT_EDGE * ceo.breakeven(price[i])
                w = (f"the table's models have it at {avg[i]:.1%}; a {fmt(price[i])} needs {need:.1%} to stay"
                     if i not in ok else f"one longshot per card, and {by_key[keep]['pick']} has the stronger case")
                chairman.append({"pick": by_key[i]["pick"], "price": price[i], "backers": by_key[i]["backers"], "why": w})
                floor.append({"round": 0, "bot": "ceo", "kind": "longshot", "pick": by_key[i]["pick"],
                              "line": f"{i} {label(by_key[i])} at {fmt(price[i])}: {w}. Off the table."})
                alive.remove(i)

        rounds = min(VOTE_ROUNDS, max(0, len(alive) - n))
        rnd = 0
        while len(alive) > n:
            rnd += 1
            left = max(1, rounds - rnd + 1)
            k = min(len(alive) - n, math.ceil((len(alive) - n) / left))
            log(f"  debate: round {rnd}, {len(alive)} left, {k} to cut")
            res = run(rnd, "vote", alive, k)
            tally = {i: [] for i in alive}
            for s in seats:
                r = res[s]
                if r is None:       # a seat that couldn't talk votes by its model: its k lowest Kelly, never its own
                    vote = sorted(alive, key=lambda i: (s in own[i], k_of(s, i), i))[:k]
                else:
                    speak(rnd, s, r, "reply")
                    take_backs(rnd, s, r, alive)
                    vote = []
                    for i in r.get("cut") or []:
                        if i in alive and i not in vote:
                            vote.append(i)
                    mine_ = [i for i in vote if s in own[i]]
                    others = [i for i in alive if s not in own[i]]
                    if mine_ and len(others) >= k:      # pride: its own picks come out of its ballot first
                        vote = [i for i in vote if s not in own[i]]
                    vote = vote[:k]
                for i in vote:
                    tally[i].append(s)
                    against[i].append((rnd, s))
            support = {i: sum(i in backs[s] for s in seats) for i in alive}
            gone = sorted(alive, key=lambda i: (-len(tally[i]), support[i], table_kelly(i), i))[:k]
            cuts.append({"round": rnd, "left": len(alive), "out": [
                {"pick": by_key[i]["pick"], "price": price[i], "backers": by_key[i]["backers"],
                 "votes": len(tally[i]), "by": tally[i]} for i in gone]})
            floor.append({"round": rnd, "bot": "ceo", "kind": "cut", "line": "Voted off: " + "; ".join(
                f"{i} {label(by_key[i])} ({len(tally[i])} vote{'s' if len(tally[i]) != 1 else ''})" for i in gone) + "."})
            for i in gone:
                out_at[i] = (rnd, tally[i])
            alive = [i for i in alive if i not in gone]

        log(f"  debate: closing on {len(alive)}")
        res = run(rnd + 1, "close", alive)
        notes = {s: {} for s in seats}
        for s in seats:
            r = res[s]
            if r is None:
                continue
            speak(rnd + 1, s, r, "closing")
            take_backs(rnd + 1, s, r, alive)
            for x in r.get("notes") or []:
                if isinstance(x, dict) and x.get("pick") in alive:
                    notes[s][x["pick"]] = " ".join(str(x.get("note") or "").split())
    except RuntimeError as e:
        log(f"  debate: {e}; holding the simulated meeting instead")
        return None
    except Exception as e:      # a bad key or model id: the whole table is down
        log(f"  debate: {type(e).__name__}: {str(e)[:200]}; holding the simulated meeting instead")
        return None

    swayed = {}
    for c in changed:
        if c["by"]:
            swayed[c["by"]] = swayed.get(c["by"], 0) + 1
    if swayed:
        top = max(swayed, key=lambda s: (swayed[s], s))
        floor.append({"round": rnd + 1, "bot": "ceo", "kind": "close", "line":
                      f"Most convincing today: {nm(top)}, {swayed[top]} mind{'s' if swayed[top] != 1 else ''} changed. "
                      f"Meeting adjourned."})
    else:
        floor.append({"round": rnd + 1, "bot": "ceo", "kind": "quiet", "line":
                      "Nobody talked anybody into anything today. Stubborn table. Meeting adjourned."})

    out = []
    for i in sorted(alive, key=lambda i: (-sum(i in backs[s] for s in seats), -table_kelly(i))):
        p = by_key[i]
        deb = {}
        for s in seats:
            d = ceo.explain(voters[s][0], voters[s][1], rows[s][i], ranks[s][i], len(pool))
            d["backs"] = i in backs[s]
            d["stance"] = ("pushed for it" if favorites[s] == p["pick"] and d["backs"] else
                           "on board" if d["backs"] else "opposed" if d["ev"] < -0.10 else "hesitant")
            if notes[s].get(i):
                d["said"] = notes[s][i]
            if s in own[i]:
                d["why"] += "; it's his own pick"
            deb[s] = d
        cut_votes = {s: sum(1 for _, v in against[i] if v == s) for s in seats}
        out.append(dict(p, ceo={"format": "debate", "engine": "claude", "rounds": rnd,
                                "votes": {s: ranks[s][i] for s in seats}, "backers": p["backers"], "pool": len(pool),
                                "total": sum(ranks[s][i] for s in seats), "agree": sum(d["backs"] for d in deb.values()),
                                "seats": len(seats), "table_kelly": round(table_kelly(i), 4), "debate": deb,
                                "cut_votes": {s: c for s, c in cut_votes.items() if c},
                                "cut_log": [[r, v] for r, v in against[i]]}))
    pitches = []
    for s in seats:
        for i in sorted(ids, key=lambda i: ranks[s][i])[:3]:
            x = {"bot": s, "pick": by_key[i]["pick"], "price": price[i], "rank": ranks[s][i], "made_it": i in alive}
            if i in out_at:
                rd, by = out_at[i]
                x.update(cut_round=rd, cut_by=by)
                if by:
                    worst = min(by, key=lambda o: k_of(o, i))
                    x.update(cut_worst=worst, cut_worst_rank=ranks[worst][i], cut_why=why[worst][i])
                else:
                    x.update(cut_worst="table", cut_worst_rank=0, cut_why="the fewest seats backed it")
            elif i not in alive:
                x.update(cut_round=0, cut_by=["chairman"], cut_worst="chairman", cut_worst_rank=0,
                         cut_why=next(c["why"] for c in chairman if c["pick"] == by_key[i]["pick"]))
            pitches.append(x)
    u = table.usage
    log(f"  debate: {u['calls']} calls, {u['failed']} lost turns, {u['input']} in + {u['cache_read']} cached + "
        f"{u['cache_write']} cache-write, {u['output']} out")
    return out, {"format": "debate", "engine": "claude", "model": table.model, "rounds": rnd, "pool": len(pool),
                 "voters": seats, "favorites": favorites, "cuts": cuts, "chairman": chairman, "changed": changed,
                 "pitches": pitches, "floor": floor, "swayed": swayed, "grudges": {}, "usage": u}
