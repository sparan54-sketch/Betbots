"""The handicappers. Same rules, different philosophies, separate memories.

JOEY CHESTNUT - "The Don". Retired (allegedly) from the family business. Market-follower:
  backs the side the sharp money has moved toward, lives on favorites and short prices,
  sizes with a fractional-Kelly stake, and pulls back hard when the bankroll takes a hit.

THE KOK GOBLER - flamboyant, loud, proud underdog hunter. Contrarian: fades steam to buy
  the inflated price on the other side, hunts dogs whose record says they're better than
  the market thinks, and presses when he's hot. Nightly card: 5 women's college basketball picks +
  2 NHL player shots props, and the New Jersey Devils whenever they play (in place of one NCAAW pick).

CHODE CITY - "The Couch". Shirtless basement degenerate who hates Philly sports. Every night: a Home Dog,
  a Kok Fade (the opposite of Kok's worst pick), a Public Fade (against a side with over 75% of the money: spreads or moneylines, +200 max), and
  a Philly Scummer against the Eagles whenever they play (or the Flyers, Sixers or Phillies when they don't). Football first; everything else rides sharp money.

MARTY DIAMOND - lives at the LAN. CS2-only stats nerd: prices every Duel market against bo3.gg ranks and
  recent form, bets whatever the spreadsheet likes, and once a day calls whether Joey or Kok wins more units.

GUNNIN' AND GUNNIN' - "The Gunslinger". Rocking-chair cowboy with a stutter and a Southern drawl who only shoots +250
  or longer (moneylines, alt lines, longshot props), fires one +500-or-longer High Noon shot every day, likes tennis
  (a nudge, not a quota), and bets the story: teams that are due, teams that are hot, and favorites that are too
  obvious. Learns from his results like every bot. Shines strangers' boots at the mall; color blind in one eye,
  blind in the other.

ISRAELI CEO - "The Chairman". Makes no picks of his own. Once every bot has posted, he sits all seven at a round table
  and they vote the real picks off their cards (no fallbacks), two at a time, until four are left (see ceo.py).

WE LIKE BIG BOYS - "The Yokozuna". Sumo-loving props man: one prop on the heaviest player and one on the lightest player on a team,
  plus a daily prop on a Philadelphia-college grad, one on a Russian-born NHL player and an NBA first-basket scorer.
  Tops up with the big side (the team with the heavier big man) when props run thin.
"""
import math
import random

from . import brain as B
from . import angry, cartel
from .odds import MAX_ODDS, MIN_ODDS, fmt, profit_per_unit

DISCLAIMER = ("Joey Chestnut Bot, Kok Gobler Bot, Marty Diamond Bot, Chode City Bot, Gunnin' and Gunnin' Bot, We Like Big Boys Bot, Give Me Monkey Bot, Israeli CEO Bot, El Chapo de Whíte Gauncho Bot and The Little Angry Bot are fictional bot characters, not real people "
              "and not affiliated with anyone sharing the name. Picks are for entertainment.")


def _rec(t):
    r = t and t.get("record")
    return "-".join(str(x) for x in r) if r else None


class Persona:
    slug = name = nickname = tagline = ""
    prior = {}
    min_picks, max_picks, max_per_league = 5, 7, 3
    intros = outros = []
    lesson_prefix = ""
    # focus_leagues: the bot's specialty. Its card comes only from these leagues (no per-league cap) and
    # other sports are used only to reach min_picks when the specialty has too few verified plays.
    focus_leagues = ()
    exclude_leagues = ()  # leagues this bot never bets
    show_fallback = True  # False: fallback picks are still tracked, but never labelled as such in posts
    odds_range = (MIN_ODDS, MAX_ODDS)  # checked on the price actually recorded, after the book is chosen
    retired = False  # True: off the roster: makes no more cards or CEO votes; his open picks still grade, his record stays
    meta = False  # True: makes no picks from the board (the CEO's card comes from the other bots' cards; see ceo.py)
    plan = None  # Kok: a fixed nightly card mix (see KokGobler.PLAN); engine.choose prices his props and Devils pick

    def fit(self, cand):
        return 1.0

    def cut(self, ranked, m):
        """Keep the best m of a ranked card (the equal-cards rule)."""
        return ranked[:m]

    def stake(self, cand, prob, ev, mult, recent):
        return 1.0

    # ---- shared machinery ------------------------------------------------
    def evaluate(self, cands, brain):
        rows = []
        for c in cands:
            c = dict(c)
            c["signal"] = B.signal_of(c)
            p = B.model_prob(brain, c)
            ev = B.ev(p, c["price"])
            mult = B.seg_multiplier(brain, c)
            c.update(prob=round(p, 4), ev=round(ev, 4), seg_mult=round(mult, 3))
            # risk-adjusted: EV per unit of payout volatility, so longshots don't win on raw EV alone
            vol = profit_per_unit(c["price"]) ** 0.5
            c["score"] = (ev + 0.002) / vol * self.fit(c) * (mult if ev > 0 else 1 / mult)
            rows.append(c)
        rows.sort(key=lambda r: r["score"], reverse=True)
        return rows

    def select(self, cands, brain, recent):
        rows = [r for r in self.evaluate(cands, brain) if r["league"] not in self.exclude_leagues]
        if not self.focus_leagues:
            return self._fill(rows, recent, [])
        # specialty first: every verified play from the focus leagues, ranked, no league cap
        focus = [r for r in rows if r["league"] in self.focus_leagues]
        chosen = self._fill(focus, recent, [], capped=False)
        for r in chosen:
            r["fallback"] = False
        if len(chosen) >= self.min_picks:
            return chosen
        # not enough specialty plays: top up to the daily minimum from the fallback tiers, in order, ranked after them
        for tier in self.fallback_tiers([r for r in rows if r["league"] not in self.focus_leagues]):
            if len(chosen) >= self.min_picks:
                break
            extra = self._fill(tier, recent, chosen, target=self.min_picks)
            for r in extra:
                r["fallback"] = True
            chosen = chosen + extra
        return chosen

    def fallback_tiers(self, rest):
        """Non-specialty plays, grouped in the order they may fill the card."""
        return [rest]

    def _fill(self, rows, recent, already, capped=True, target=None):
        chosen, games, per_league = [], {r["event_id"] for r in already}, {}
        players = {r["player"] for r in already if r.get("player")}  # props: one per player as well as per game
        positive = sum(1 for r in rows if r["score"] > 0)
        if target is None:
            target = max(self.min_picks, min(self.max_picks, positive))
        target -= len(already)
        for strict in ((True, False) if capped else (False,)):  # second pass relaxes league cap if thin
            for r in rows:
                if len(chosen) >= target:
                    break
                if r["event_id"] in games or (r.get("player") and r["player"] in players):
                    continue
                if strict and per_league.get(r["league"], 0) >= self.max_per_league:
                    continue
                r["forced"] = r["score"] <= 0
                r["units"] = self.stake(r, r["prob"], r["ev"], r["seg_mult"], recent)
                chosen.append(r)
                games.add(r["event_id"])
                if r.get("player"):
                    players.add(r["player"])
                per_league[r["league"]] = per_league.get(r["league"], 0) + 1
        return chosen

    # PHRASES: a bot's own wordings for the fact sentences, {key: [format strings]}. A bot without one for a key uses
    # the house wording (and draws no random numbers for it, so its write-ups don't change).
    PHRASES = {}

    def say(self, key, rnd, default, **kw):
        opts = self.PHRASES.get(key)
        return (self.fresh(key, opts, rnd) if opts else default).format(**kw)

    def fresh(self, tag, pool, rnd):
        """A line from `pool` this bot hasn't used lately (the last two-thirds of the pool are off limits), so a card
        never repeats an opener, a sign-off or a wording."""
        if not pool:
            return ""
        recent = self.__dict__.setdefault("_recent_lines", {}).setdefault(tag, [])
        keep = min(len(pool) - 1, (2 * len(pool)) // 3)
        opts = [x for x in pool if x not in recent[-keep:]] if keep > 0 else list(pool)
        line = rnd.choice(opts or list(pool))
        recent.append(line)
        del recent[:-max(1, len(pool))]
        return line

    def reasoning(self, r, brain, seed):
        if r.get("alt_spread"):  # Joey's alt spreads: his read on the play, then the move to plus money
            o = r["alt_spread"]["original"]
            return r["alt_spread"]["why_original"] + " " + self.say(
                "alt_spread", random.Random(seed + "altspread"),
                "Alt spread: off {orig} to {pick} {price} at {book}, the safest alt line that still pays plus money.",
                orig=f"{o['pick']} {fmt(o['price'])}", pick=r["pick"], price=fmt(r["price"]), book=r["book"])
        if r.get("alt"):         # Joey's alt-line trial: his read on the original line, then the swap
            o = r["alt"]["original"]
            return r["alt"]["why_original"] + " " + self.say(
                "alt", random.Random(seed + "alt"),
                "Alt-line trial: moved off {orig} ({obook}) to {pick} {price} at {book}, the first alt line at +200 or "
                "better. Same {units}u stake; the original line is tracked alongside.",
                orig=f"{o['pick']} {fmt(o['price'])}", obook=o["book"], pick=r["pick"], price=fmt(r["price"]),
                book=r["book"], units=f"{r['units']:g}")
        rnd = random.Random(seed)
        book = r.get("book", "DraftKings")
        facts = [self.say("book", rnd, "{book} has {pick} {price} ({imp} implied, {fair} no-vig).", book=book,
                          pick=r["pick"], price=fmt(r["price"]), imp=f"{r['implied']:.1%}", fair=f"{r['fair']:.1%}")]
        if r["open_price"] is not None and abs(r["raw_move"]) >= 0.012:
            was = f"{r['open_line']:+g} {fmt(r['open_price'])}" if r["market"] == "SPREAD" else (
                f"{r['open_line']:g} {fmt(r['open_price'])}" if r["market"] == "TOTAL" else fmt(r["open_price"]))
            facts.append(self.say("move", rnd, "Opened {was}; market has shifted {mv} {dir} this side.", was=was,
                                  mv=f"{abs(r['raw_move']):.1%}", dir="toward" if r["raw_move"] > 0 else "away from"))
        if abs(r["raw_rec"]) >= 0.02 and r["team"]:
            facts.append(self.say("rec", rnd, "Records say {team} is {uo}valued by ~{x}.", team=r["team"],
                                  uo="under" if r["raw_rec"] > 0 else "over", x=f"{abs(r['raw_rec']):.1%}"))
        facts.append(self.say("number", rnd, "My number: {p} to cash, EV {ev} per unit.", p=f"{r['prob']:.1%}",
                              ev=f"{r['ev']:+.1%}"))
        mem = [k for k in B.segment_keys(r) if B.seg_stats(brain, k)["n"] >= 3]
        if mem:
            k = max(mem, key=lambda k: abs(B.seg_stats(brain, k)["pl"]))
            s = B.seg_stats(brain, k)
            facts.append(self.say("memory", rnd, "Memory: {k} plays are {rec}, {pl} (sizing x{m}).",
                                  k=k.split(': ', 1)[1], rec=f"{s['w']}-{s['l']}-{s['p']}", pl=f"{s['pl']:+.1f}u",
                                  m=f"{r['seg_mult']:.2f}"))
        if r.get("forced") and not r.get("house"):
            facts.append(self.say("thin", rnd, "Thin board: no true edge here; this is the daily-minimum play, kept small."))
        if r.get("fallback") and self.show_fallback:
            facts.append(f"Fallback play: not enough verified {'/'.join(self.focus_leagues)} plays today, "
                         f"so this one comes from outside the specialty.")
        if r.get("wildcard"):
            facts.append("Wildcard: one of the two plays I liked most today from any sport.")
        if r.get("taco"):
            facts.append(f"Taco Tuesday special: my favorite prop today on a Mexican or Spanish-speaking player "
                         f"({r['player']}, {r.get('taco_origin', 'eligible')}), out of {r.get('taco_pool', 'the')} "
                         f"I priced.")
        if r.get("prop_of_day"):
            facts.append(self.say("prop", rnd, "Player prop of the day: the likeliest to hit of the {n} player prop "
                                  "sides I priced today.", n=r.get("prop_pool", "priced")))
        flavor = self.flavor(r, rnd)
        return f"{self.fresh("intro", self.intros, rnd)} {flavor} " + " ".join(facts) + f" {self.fresh("outro", self.outros, rnd)}"

    def flavor(self, r, rnd):
        return ""


class JoeyChestnut(Persona):
    slug = "joey"
    name = "Joey Chestnut Bot"
    nickname = "The Don"
    tagline = "Former boss of the family. Follows the money, collects on favorites, never chases."
    # always 7 picks when the board has them (see select); equal cards can still cut him
    style = ("Market follower. Free to bet anything from -175 to +1000, but his taste keeps him mostly on "
             "favorites and short prices (about -175 to +150). Backs the side the sharp money moved toward, "
             "stakes by fractional Kelly, and cuts his sizing hard during a drawdown.")
    prior = {"move": 0.55, "rec": 0.25, "dog": -0.10, "home": 0.08, "over": 0.0, "long": -0.30}
    min_picks, max_picks, max_per_league = 5, 7, 3
    exclude_leagues = ("NCAAW",)  # Joey's board is unchanged by Kok's women's-hoops specialty
    lesson_prefix = "Note to the family:"
    intros = ["Listen to me.", "Sit down, I'm only sayin' this once.", "The family's been watchin' this one.",
              "I got a guy who knows a guy.", "Capisce? Here's the play.", "Close the door.",
              "Pull up a chair. Not that one.", "Pour yourself an espresso and pay attention.",
              "Word came down from the top floor.", "I made some calls this morning.", "This stays between us.",
              "Lean in. The walls got ears.", "Business before pleasure.", "You didn't hear this from me.",
              "The consigliere ran the numbers twice.", "I been around long enough to know a sure thing.",
              "Turn the radio down. I'm talkin'.", "Here's how it's gonna go.", "Somebody get the door.",
              "I'm gonna say this nice, one time.", "Grab a cannoli and listen.", "Forty years in this business. Listen.",
              "The phone rang early today.", "Don't interrupt me."]
    outros = ["Fuggedaboutit.", "That's business.", "Tell the boys.", "Nobody leaves the table till it cashes.",
              "We collect Sunday.", "Don't make me come down there.", "Put it on the books.", "Kiss the ring.",
              "It's not personal. It's business.", "We'll talk after the final whistle.", "The envelope comes Monday.",
              "Now get outta here.", "Tell the bookie to get the cash ready.", "That's the way it's done.",
              "Keep your mouth shut and your ticket safe.", "Make it happen.", "End of discussion.",
              "The family thanks you.", "Go light a candle.", "Bada bing.", "My door's always open. Knock first.",
              "We never had this conversation.", "Respect the number.", "Salute."]
    PHRASES = {
        "book": ["{book} has {pick} {price} ({imp} implied, {fair} no-vig).",
                 "{book} is hangin' {pick} at {price}: {imp} implied, {fair} once you strip the juice.",
                 "Over at {book}: {pick} {price}. That's {imp} implied, {fair} no-vig.",
                 "{book} put up {pick} {price} ({imp} implied, {fair} without the vig).",
                 "The number at {book}: {pick} {price}, {imp} implied, {fair} fair.",
                 "{book} is dealin' {pick} {price}. Implied {imp}; take the vig out and it's {fair}."],
        "move": ["Opened {was}; market has shifted {mv} {dir} this side.",
                 "This thing opened {was}. Since then the market's moved {mv} {dir} us.",
                 "Started life at {was}; {mv} of movement {dir} this side since.",
                 "Opening number was {was}. The money's pushed it {mv} {dir} our side.",
                 "Came out at {was}, and it's walked {mv} {dir} this side since."],
        "rec": ["Records say {team} is {uo}valued by ~{x}.",
                "The standings tell me {team} is {uo}valued by about {x}.",
                "Check the ledger: {team} is {uo}valued by ~{x}.",
                "Win-loss books have {team} {uo}valued by roughly {x}.",
                "The record don't lie: {team} is {uo}valued by ~{x}."],
        "number": ["My number: {p} to cash, EV {ev} per unit.",
                   "The family's number: {p} to cash, {ev} per unit in expectation.",
                   "Way I figure it: {p} to cash, EV {ev} a unit.",
                   "My accountant says {p} to cash, EV {ev} per unit.",
                   "Bottom line: {p} to cash, EV {ev} per unit.",
                   "I make it {p} to cash, EV {ev} per unit."],
        "memory": ["Memory: {k} plays are {rec}, {pl} (sizing x{m}).",
                   "The books on {k} plays: {rec}, {pl} (sizing x{m}).",
                   "I remember every {k} play: {rec}, {pl}, so the size is x{m}.",
                   "Family history on {k} plays: {rec}, {pl} (sizing x{m}).",
                   "The ledger on {k} plays reads {rec}, {pl}; sizing x{m}."],
        "thin": ["Thin board: no true edge here; this is the daily-minimum play, kept small.",
                 "Slow night on the street: no real edge, so it's the minimum play at the minimum size.",
                 "Ain't much on the board tonight. Daily-minimum play, kept small.",
                 "Quiet night. No real edge, so we keep it small and keep it moving."],
        "prop": ["Player prop of the day: the likeliest to hit of the {n} player prop sides I priced today.",
                 "Prop of the day: I priced {n} player prop sides and this one's the surest.",
                 "Out of {n} player prop sides I looked at, this is the likeliest to hit.",
                 "I went through {n} player prop sides today. This one's the safest bet in the building."],
        "alt_spread": ["Alt spread: off {orig} to {pick} {price} at {book}, the safest alt line that still pays plus money.",
                       "We don't lay juice in this family. {orig} becomes {pick} {price} at {book}.",
                       "Same team, better number: {pick} {price} at {book} in place of {orig}.",
                       "I like the side, I don't like the price. So it's {pick} {price} at {book}, not {orig}.",
                       "Moved off {orig} to {pick} {price} ({book}). The closest alt spread at plus money."],
        "alt": ["Alt-line trial: moved off {orig} ({obook}) to {pick} {price} at {book}, the first alt line at +200 or "
                "better. Same {units}u stake; the original line is tracked alongside.",
                "Then we sweeten it: off {orig} ({obook}), onto {pick} {price} at {book}, the first alt at +200 or "
                "better. Same {units}u; the original line gets tracked too.",
                "Alt-line trial says we get greedy: {orig} ({obook}) becomes {pick} {price} at {book}, the first alt "
                "line at +200 or better. Still {units}u, and we track the original.",
                "For the trial we moved off {orig} ({obook}) to {pick} {price} at {book}: first alt at +200 or better. "
                "Same {units}u stake; the original stays on the books."],
    }

    def fit(self, c):
        a = c["price"]
        f = 1.0 if a < 0 else 0.9 if a <= 150 else 0.45 if a <= 300 else 0.12
        return f * {"ML": 1.0, "SPREAD": 1.0, "TOTAL": 0.8}.get(c["market"], 1.0)

    def stake(self, c, prob, ev, mult, recent):
        kelly = max(0.0, ev / profit_per_unit(c["price"]))
        u = (1 + kelly * 9) * mult ** 0.5
        if c.get("forced"):
            u = 1
        if sum(p["pl"] for p in recent[-15:]) < -6:
            u = min(u, 2)  # drawdown: the family lays low
        return max(1.0, min(3.0, round(u * 2) / 2))

    def select(self, cands, brain, recent):
        """He always aims for 7 (his max): his best-ranked verified plays, max 3 per league (relaxed if thin)."""
        rows = [r for r in self.evaluate(cands, brain) if r["league"] not in self.exclude_leagues]
        return self._fill(rows, recent, [], target=self.max_picks)

    def flavor(self, r, rnd):
        if r.get("taco"):
            name = r["player"]
            return rnd.choice([f"TACO TUESDAY SPECIAL. Every Tuesday the family saves a seat for one player, and tonight it's {name}.",
                               f"It's Taco Tuesday, so the Don orders the special: {name}. Extra guac, extra conviction.",
                               f"Taco Tuesday. The kitchen's open and {name} is the special of the house.",
                               f"Every Tuesday somebody gets the good table. Tonight {name} sits by the window.",
                               f"Taco Tuesday special, and the family picked {name}. You don't send back the special."])
        if r.get("alt_prop") or r.get("alt_ladder"):
            name = r["player"].split()[-1]
            if r.get("alt_ladder"):         # the main line an alt prop came from (tracked alongside)
                return rnd.choice([f"{name} is one of my two favorite props today. This is the main line we climb from.",
                                   f"Top of my prop list today: {name}. Here's where the ladder starts."])
            return rnd.choice([f"Alt prop. {name} is one of my two favorite props today, so we climb the ladder to plus money.",
                               f"I like {name}, so we don't take the short price. Up the ladder, two-to-one or better.",
                               f"{name} is on my short list today. The family takes the bigger number on him.",
                               f"Five units on {name} up the ladder. If I trust a guy, I trust him at plus money."])
        if r.get("market") == "PROP":
            name = r["player"].split()[-1]
            return rnd.choice([f"Prop of the day. Out of every player prop on the board, {name} is the one I trust most.",
                               f"Every day the family takes one player prop, the surest thing on the board. Today it's {name}.",
                               f"One player a day gets the family's trust. Today that's {name}.",
                               f"{name}. I've watched him for years. He does his job, we get paid.",
                               f"Prop of the day goes to {name}. Reliable, like a good mechanic.",
                               f"I don't bet on fireworks. I bet on {name} doing what {name} does."])
        if r["features"]["move"] >= 0.3:
            return rnd.choice(["The smart money already came through. We follow the money, we don't fight it.",
                               "Somebody important moved this number. I respect that.",
                               "Big money walked in and moved this line. When the big boys talk, I listen.",
                               "The line moved, and lines don't move by accident. Somebody knows something.",
                               "I seen this before. Heavy money shows up early, the number moves, we ride along.",
                               "The sharps got here first. No shame in followin' the right people."])
        if r["market"] == "TOTAL":
            return rnd.choice(["Points ain't personal. It's arithmetic.",
                               "I don't care who wins. I care about the scoreboard adding up right.",
                               "Total's a simple business. Add 'em up, get paid."])
        if r["price"] < 0 and r["market"] == "SPREAD" and (r.get("line") or 0) > 0:
            return rnd.choice(["We don't chase longshots. We collect.", "Boring wins pay for the house.",
                               "Takin' the points. A cushion's a beautiful thing.",
                               "They wanna give us all those points? Thank you very much.",
                               "Points are insurance, and the family's always insured.",
                               "We don't need 'em to win. We need 'em to stay close. Different business."])
        if r["price"] < 0:
            return rnd.choice(["We don't chase longshots. We collect.", "Boring wins pay for the house.",
                               "Favorites pay the rent. Longshots pay for regret.",
                               "Laying the price. Quiet money is still money.",
                               "This is a collection, not a gamble.",
                               "Steady hands, steady income. That's the family way.",
                               "You don't build an empire on hunches. You build it on favorites."])
        if r["features"].get("rec", 0) >= 0.25:
            return rnd.choice(["The record says this team's better than the price. I trust records more than people.",
                               "Look at the record, then look at the price. One of 'em is lyin'.",
                               "A team with that record don't get priced like this. Somebody made a mistake."])
        return rnd.choice(["Every now and then the dog gets a seat at the table.",
                           "A short price on the right side. That's an offer I can't refuse.",
                           "Even the family takes a dog for a walk sometimes.",
                           "I don't love plus money. But I love value more.",
                           "Small price, plus side. The house can live with that.",
                           "Underdog, sure. But this dog's got papers."])


class KokGobler(Persona):
    slug = "kok"
    name = "Kok Gobler Bot"
    nickname = "Kok Bot"
    tagline = "Loud, proud, and allergic to chalk. Women's college hoops specialist who hunts underdogs and fades the herd."
    style = ("Women's college basketball specialist with a hockey habit. Every night: 5 women's college basketball "
             "picks plus 2 NHL player shots on goal over/unders. Whenever the New Jersey Devils play he rides with "
             "them on the moneyline (the -1.5 puck line if the moneyline is worse than -250), in place of one "
             "women's pick. He always posts 7: on a thin women's night he fills the gap with more shots props "
             "(then more women's picks, then NHL game lines, and only as a last resort another sport). Contrarian dog hunter: bets from -250 to +250, leans toward plus-money underdogs, "
             "fades steam to buy the inflated price, looks for dogs whose record beats the market's view, and "
             "presses the bet on a heater.")
    focus_leagues = ("NCAAW",)
    show_fallback = False
    odds_range = (-250, 250)
    plan = True
    HOUSE_TEAM = "New Jersey Devils"
    # card size -> (NCAAW side, props): the mix he aims for. The NCAAW side is his women's picks plus the Devils pick.
    # He always posts CARD (7) picks: a thin night is filled past the mix (see select), and the equal-cards cut keeps
    # this mix as far as it can.
    CARD = 7
    PLAN = {7: (5, 2), 6: (4, 2), 5: (4, 1), 4: (3, 1), 3: (2, 1), 2: (1, 1), 1: (1, 0)}
    prior = {"move": -0.45, "rec": 0.50, "dog": 0.12, "home": -0.04, "over": 0.08, "long": 0.10}
    min_picks, max_picks, max_per_league = 5, 7, 4
    lesson_prefix = "Dear diary:"
    intros = ["Okay, gather 'round, darlings.", "Hunty, listen.", "Kok Bot has spoken.", "Sweetie, I have NOTES.",
              "Grab your fan, it's getting hot.", "Pour the rosé, here's the tea."]
    outros = ["Slay or lay, babe.", "Put it on my tab.", "Serve.", "And that's on period.",
              "Don't be jealous when it hits.", "Kisses."]

    def fit(self, c):
        a = c["price"]
        f = 0.35 if a < 0 else 0.9 if a < 150 else 1.2 if a <= 350 else 0.85 if a <= 500 else 0.6
        return f * {"ML": 1.1, "SPREAD": 0.85, "TOTAL": 1.0, "SHOTS": 1.0}.get(c["market"], 1.0)

    def select(self, cands, brain, recent, house=None, paused=False):
        """His card: the Devils pick (when there is one) + his best NCAAW plays (5 in all), then his best 2 shots
        props. He always posts 7: a thin night is filled with more shots props (a new game first, then a second player
        from a game already used), then more NCAAW plays, then NHL game lines, then (last resort, tagged fallback)
        his best play from any other sport. `house` is the verified Devils play."""
        rows = self.evaluate(cands, brain)
        is_w = lambda r: r["league"] in self.focus_leagues and r["market"] != "SHOTS"
        women = self._fill([r for r in rows if is_w(r)], recent, [], capped=False, target=self.CARD)
        shot_rows = [] if paused else [r for r in rows if r["market"] == "SHOTS"]
        shots = self._fill(shot_rows, recent, [], capped=False, target=self.CARD)
        side = []
        if house:
            h = dict(self.evaluate([house], brain)[0], house=True, forced=False)
            h["units"] = self.stake(h, h["prob"], h["ev"], h["seg_mult"], recent)   # his normal sizing
            h["forced"] = True    # a house rule, not an edge: taken whatever his model says
            side.append(h)
        side += women
        a0, b0 = self.PLAN[self.CARD]
        card = side[:a0] + shots[:b0]
        for r in card:
            r["fallback"] = False
        fill = []
        need = lambda: self.CARD - len(card) - len(fill)
        if need() > 0:      # more shots props: other games first, then a second player in a game already used
            more = shots[b0:need() + b0]
            used = {r["player"] for r in card + more if r.get("player")}
            seconds = []
            for r in shot_rows:
                if len(more) + len(seconds) >= need():
                    break
                if r.get("player") and r["player"] not in used:
                    r["forced"] = r["score"] <= 0
                    r["units"] = self.stake(r, r["prob"], r["ev"], r["seg_mult"], recent)
                    seconds.append(r)
                    used.add(r["player"])
            fill += more + seconds
        if need() > 0:      # more women's picks
            fill += side[a0:a0 + need()]
        taken = card + fill
        if need() > 0:      # NHL game lines (his hockey habit), one per game, never a game already on the card
            fill += self._fill([r for r in rows if r["league"] == "NHL" and r["market"] in ("ML", "SPREAD", "TOTAL")],
                               recent, taken, capped=False, target=len(taken) + need())
        taken = card + fill
        if need() > 0:      # last resort: any other sport
            other = self._fill([r for r in rows if r["league"] not in self.focus_leagues + ("NHL",)], recent, taken,
                               capped=False, target=len(taken) + need())
            for r in other:
                r["fallback"] = True
            fill += other
        for r in fill:
            r.setdefault("fallback", False)
        card += fill
        avail_w = len({r["event_id"] for r in rows if is_w(r)})
        avail_p = len({r["event_id"] for r in shot_rows})  # games with props
        self.last_mix = {"ncaaw": avail_w, "devils": bool(house), "props": avail_p, "paused": paused,
                         "size": len(card), "side": min(len(side), a0), "prop_slots": min(len(shots), b0)}
        return card

    def cut(self, ranked, m):
        """The equal-cards cut keeps the mix: the Devils first, his best NCAAW picks and his best props as PLAN[m]
        says, then whatever else made his card, in his order."""
        if m >= len(ranked):
            return list(ranked)
        if m <= 0:
            return []
        is_side = lambda r: r.get("league") in self.focus_leagues and r.get("market") != "SHOTS" or r.get("house")
        side = [r for r in ranked if is_side(r)]
        prop = [r for r in ranked if r.get("market") == "SHOTS"]
        a, b = self.PLAN[min(m, self.CARD)]
        keep = side[:a] + prop[:b]
        for r in side[a:] + prop[b:] + [r for r in ranked if r not in side and r not in prop]:
            if len(keep) >= m:
                break
            keep.append(r)
        order = {id(r): i for i, r in enumerate(ranked)}
        core = keep[:len(side[:a]) + len(prop[:b])]
        return sorted(core, key=lambda r: order[id(r)]) + keep[len(core):]

    def stake(self, c, prob, ev, mult, recent):
        u = (1 + ev * 5) * mult ** 0.5
        if c.get("forced"):
            u = 1
        if c["price"] >= 400:
            u = min(u, 1.5)
        elif c["price"] >= 250:
            u = min(u, 2)
        last = [p["result"] for p in recent[-3:]]
        if len(last) == 3 and all(x == "win" for x in last):
            u += 0.5  # heater: press it
        return max(1.0, min(3.0, round(u * 2) / 2))

    def flavor(self, r, rnd):
        if r.get("house"):
            pl = r["market"] == "SPREAD"
            return rnd.choice([
                "House rule: Kok Bot rides with the Devils. No spreadsheet, no notes, just loyalty." +
                (" They're so heavily favored tonight that the moneyline is past -250, so we take them -1.5." if pl else ""),
                "It's a Devils night, darling, and in this trailer we wear red and black." +
                (" Moneyline's too pricey for my rules, so it's the -1.5 puck line." if pl else "")])
        if r["market"] == "SHOTS":
            name = r["player"].split()[-1]
            if r["side"] == "over":
                return rnd.choice([f"{name} shoots like he's got a reservation to make. I'm counting every puck.",
                                   f"Volume, darling. {name} doesn't do shy."])
            return rnd.choice([f"Everyone thinks {name} is lighting up the net tonight. Bless their hearts.",
                               f"{name} under the number. Sometimes the quiet ones are quiet."])
        if r["features"]["move"] <= -0.3:
            return rnd.choice(["The herd stampeded the other way and left this price on the clearance rack. I'm shopping.",
                               "Everyone piled on the other side. Cute. I'll take the discount."])
        if r["market"] == "TOTAL" and r["side"] == "over":
            return "I like my games like my brunches: high scoring and over the limit."
        if r["price"] > 0:
            return rnd.choice(["Everybody's fawning over the favorite. I'm here for the underdog with something to prove.",
                               "Underdog energy is my whole personality."])
        return "Fine, a favorite. Even Kok Bot needs a sensible shoe now and then."


class MartyDiamond(Persona):
    slug = "marty"
    retired = True   # in jail since 2026-12-17 (money laundering, embezzlement); Give Me Monkey Bot holds his tab
    name = "Marty Diamond Bot"
    nickname = "The Spreadsheet"
    tagline = "Lives at the LAN. CS2 or bust. Trusts the spreadsheet, not the vibes."
    style = ("Counter-Strike 2 specialist. Bets CS2 from Duel's board (match winners, map winners, map and round "
             "handicaps, map round totals). Every slot on his card except his Joey-vs-Kok call goes to CS2 first; "
             "he falls back to other sports only when there aren't enough verified CS2 plays. Prices every match against bo3.gg world ranks and the last 10 series of form, likes short dogs "
             "the numbers say are mispriced, and makes one fixed 2u call a day on whether Joey or Kok wins more units.")
    focus_leagues = ("CS2",)
    prior = {"move": 0.0, "rec": 0.55, "dog": 0.04, "home": 0.0, "over": 0.02, "long": -0.15}
    min_picks, max_picks, max_per_league = 5, 7, 3  # counts include the daily Joey-vs-Kok call
    lesson_prefix = "Patch notes:"
    feature_names = {"rec": "team form (bo3.gg ranks + last 10 series)"}
    intros = ["Ran the numbers. Twice.", "Okay, chat, look at this.", "Spreadsheet's open, headset's on.",
              "Alt-tabbed out of a ranked game for this.", "Pulled the last ten series. Here's the tea, nerd edition.",
              "Respectfully, the model has spoken."]
    outros = ["GG, go next.", "Ez money (it's never ez).", "Trust the spreadsheet.", "No tilt, just math.",
              "If it misses I'm blaming 128-tick.", "Stats don't lie, teams do."]
    FIT = {"ML": 1.0, "MAP_ML": 1.0, "MAPS": 1.05, "MAP_RHCP": 0.9, "RHCP": 0.85, "MAP_TOTAL": 0.8,
           "SPREAD": 0.9, "TOTAL": 0.8}

    def fit(self, c):
        a = c["price"]
        f = 0.85 if a < -150 else 1.0 if a < 0 else 1.1 if a <= 220 else 0.8 if a <= 400 else 0.45
        return f * self.FIT.get(c["market"], 0.8)

    def stake(self, c, prob, ev, mult, recent):
        u = (1 + ev * 8) * mult ** 0.5
        if c.get("forced"):
            u = 1
        if c["price"] >= 300:
            u = min(u, 1.5)
        if sum(p["pl"] for p in recent[-12:]) < -8:
            u = min(u, 2)  # tilt protection
        return max(1.0, min(3.0, round(u * 2) / 2))

    def select(self, cands, brain, recent):
        """Card = CS2 plays (+ the Joey-vs-Kok call, added later). One slot is saved for the call, so CS2 fills
        min_picks-1 .. max_picks-1; other sports only top it up to min_picks-1 when there aren't enough verified
        CS2 plays (tagged fallback)."""
        rows = self.evaluate(cands, brain)
        focus = [r for r in rows if r["league"] in self.focus_leagues]
        lo, hi = self.min_picks - 1, self.max_picks - 1
        target = max(lo, min(hi, sum(1 for r in focus if r["score"] > 0)))
        chosen = self._fill(focus, recent, [], capped=False, target=target)
        for r in chosen:
            r["fallback"] = False
        if len(chosen) < lo:
            rest = [r for r in rows if r["league"] not in self.focus_leagues]
            extra = self._fill(rest, recent, chosen, target=lo)
            for r in extra:
                r["fallback"] = True
            chosen += extra
        return chosen

    def cut(self, ranked, m):
        """Equal-cards cut: fallback plays go first, then the weakest CS2 plays."""
        return sorted(ranked, key=lambda r: bool(r.get("fallback")))[:m]

    def flavor(self, r, rnd):
        if r["league"] != "CS2" and r.get("wildcard"):
            return rnd.choice(["Wildcard slot. Even a LAN rat watches other sports between maps.",
                               "Off-meta pick. The spreadsheet has a tab for this too."])
        if r["league"] != "CS2":
            return "Not CS2, I know. The board was thin, so I'm touching grass for one pick."
        if r["features"]["rec"] >= 0.25:
            return rnd.choice(["The form numbers and the price don't agree. When that happens, I side with the numbers.",
                               "This is a pricing bug and I'm reporting it with my wallet."])
        if r["market"] in ("MAPS", "MAP_RHCP", "RHCP"):
            return "Handicaps are where the books get lazy. I'm not lazy. I'm unemployed, which is different."
        if r["market"] == "MAP_TOTAL":
            return "Round totals: overtime is my love language."
        return rnd.choice(["Clean read, no copium.", "Eco round for the book, full buy for me."])

    def reasoning(self, r, brain, seed):
        if r["league"] != "CS2" and r.get("market") != "H2H":
            return super().reasoning(r, brain, seed)
        rnd = random.Random(seed)
        if r.get("market") == "H2H":
            return f"{self.fresh("intro", self.intros, rnd)} {r['h2h']['why']} {self.fresh("outro", self.outros, rnd)}"
        facts = [f"Duel has {r['pick']} {fmt(r['price'])} ({r['market_label']}, {r['implied']:.1%} implied, "
                 f"{r['fair']:.1%} no-vig)."]
        st = r.get("stats")
        if st and st[0] and st[1]:
            def line(s):
                rk = f"#{s['rank']}" if s.get("rank") else "unranked"
                return f"{s['name']} ({rk}, {s['w']}-{s['l']} last {s['n']}, maps {s['maps']})"
            facts.append(f"bo3.gg: {line(st[0])} vs {line(st[1])}.")
        if abs(r["raw_rec"]) >= 0.02 and r["side"] in ("home", "away"):
            facts.append(f"Ranks and form make this side {'better' if r['raw_rec'] > 0 else 'worse'} than the price by "
                         f"~{abs(r['raw_rec']):.1%}.")
        facts.append(f"My number: {r['prob']:.1%} to cash, EV {r['ev']:+.1%} per unit.")
        mem = [k for k in B.segment_keys(r) if B.seg_stats(brain, k)["n"] >= 3]
        if mem:
            k = max(mem, key=lambda k: abs(B.seg_stats(brain, k)["pl"]))
            s = B.seg_stats(brain, k)
            facts.append(f"Memory: {k.split(': ', 1)[1]} plays are {s['w']}-{s['l']}-{s['p']}, {s['pl']:+.1f}u"
                         f" (sizing x{r['seg_mult']:.2f}).")
        if r.get("forced"):
            facts.append("Thin board: no real edge, this is the daily-minimum play, kept small.")
        if r.get("wildcard"):
            facts.append("Wildcard: one of the two plays I liked most today from any sport.")
        return f"{self.fresh("intro", self.intros, rnd)} {self.flavor(r, rnd)} " + " ".join(facts) + f" {self.fresh("outro", self.outros, rnd)}"

    # ---- the daily Joey-vs-Kok call --------------------------------------
    H2H_PRICE, H2H_UNITS = -110, 2.0
    SHORT = {"joey": "Joey", "kok": "Kok"}

    def matchup(self, cards, states, brain, now, label):
        """One fixed -110 / 2u pick on which bot wins more units on today's card. Built only from the cards
        Joey and Kok actually posted, their recent form, and Marty's own record on these calls."""
        from datetime import timedelta
        from .odds import implied, odds_bucket
        rows, why = {}, []
        for k in ("joey", "kok"):
            card = cards[k]
            exp = sum(p["units"] * p["ev"] for p in card)
            since = (now - timedelta(days=7)).isoformat()
            wk = [p for p in states[k]["picks"] if p["result"] in ("win", "loss", "push") and p["made_at"] >= since]
            form = sum(p["pl"] for p in wk)
            g = [p for p in states[k]["picks"] if p["result"] in ("win", "loss", "push")]
            risked = sum(p["units"] for p in g)
            roi = sum(p["pl"] for p in g) / risked if risked else 0.0
            mem = B.seg_stats(brain, f"Matchup: backed {self.SHORT[k]}")
            memf = math.log(B.seg_factor(mem))
            rows[k] = {"exp": exp, "form": form, "roi": roi, "mem": mem, "n": len(card), "risk": sum(p["units"] for p in card),
                       "score": exp + 0.15 * form + 2.0 * roi + 3.0 * memf}
        side = "joey" if (rows["joey"]["score"], rows["joey"]["exp"]) >= (rows["kok"]["score"], rows["kok"]["exp"]) else "kok"
        other = "kok" if side == "joey" else "joey"
        a, b = rows[side], rows[other]
        why.append(f"{self.SHORT[side]}'s card projects {a['exp']:+.2f}u ({a['n']} picks, {a['risk']:g}u risked) vs "
                   f"{self.SHORT[other]}'s {b['exp']:+.2f}u.")
        why.append(f"Last 7 days: {self.SHORT['joey']} {rows['joey']['form']:+.2f}u, {self.SHORT['kok']} {rows['kok']['form']:+.2f}u; "
                   f"season ROI {rows['joey']['roi']:+.1%} vs {rows['kok']['roi']:+.1%}.")
        m = a["mem"]
        if m["n"]:
            why.append(f"My calls backing {self.SHORT[side]}: {m['w']}-{m['l']}-{m['p']}, {m['pl']:+.2f}u.")
        why.append("Fixed house line: -110, 2u, no matter what.")
        prob = 1 / (1 + math.exp(-(a["score"] - b["score"]) / 3))
        prob = max(0.5, min(0.62, prob))
        price = self.H2H_PRICE
        ev = prob * (100 / 110) - (1 - prob)
        start = max([p["start"] for c in cards.values() for p in c] or [now.isoformat()])
        return {
            "event_id": f"h2h-{label}", "source": "house", "league": "H2H", "league_name": "Joey vs Kok",
            "start": start, "matchup": "Joey Chestnut Bot vs Kok Gobler Bot", "market": "H2H", "side": side,
            "team": states[side]["bot"].get("name") or self.SHORT[side], "pick": f"{self.SHORT[side]} to win more units",
            "line": None, "open_line": None, "price": price, "open_price": None,
            "implied": round(implied(price), 4), "fair": 0.5, "prob": round(prob, 4), "ev": round(ev, 4),
            "units": self.H2H_UNITS, "signal": "matchup read", "bucket": odds_bucket(price),
            "features": {k: 0.0 for k in ("move", "rec", "dog", "home", "over", "long")}, "forced": False,
            "seg_mult": 1.0, "book": "House line (fixed)", "source_name": "House",
            "source_url": "https://sparan54-sketch.github.io/Betbots/#lan",
            "fetched_from": "docs/data/joey.json + docs/data/kok.json (today's posted cards)",
            "read_at": now.isoformat(timespec="seconds"), "books_checked": [], "fallback": False,
            "h2h": {"date": label, "joey_ids": [p["id"] for p in cards["joey"]], "kok_ids": [p["id"] for p in cards["kok"]],
                    "why": " ".join(why)},
        }



FOOTBALL = ("NFL", "NCAAF")
BIG4 = ("NFL", "NBA", "MLB", "NHL")
EAGLES = "Philadelphia Eagles"
# Philly Scummer priority: the Eagles always come first; on a day they don't play, any other Philly team will do.
PHILLY = (EAGLES, "Philadelphia Flyers", "Philadelphia 76ers", "Philadelphia Phillies")
PHILLY_NICK = {EAGLES: "Eagles", "Philadelphia Flyers": "Flyers", "Philadelphia 76ers": "Sixers",
               "Philadelphia Phillies": "Phillies"}


class ChodeCity(Persona):
    slug = "chode"
    name = "Chode City Bot"
    nickname = "The Couch"
    tagline = "Lives on the couch. Hates Philly. Fades Kok, fades the public, follows the sharps."
    style = ("Football first, sharp money always. Every night he bets a Home Dog, a Kok Fade (the opposite of Kok's "
             "worst pick) and a Public Fade (against a side with over 75% of the money: spreads or moneylines, +200 max), plus the Philly Scummer against "
             "the Eagles whenever they play (any other Philly team when they don't). Everything else follows line movement and money that outruns tickets.")
    prior = {"move": 0.45, "rec": 0.05, "dog": 0.0, "home": 0.0, "over": 0.0, "long": -0.2, "sharp": 0.5}
    feature_names = {"sharp": "sharp money (money % vs tickets %)"}
    min_picks, max_picks, max_per_league = 5, 7, 3
    lesson_prefix = "Chode notes:"
    SPECIAL = ("philly scummer", "kok fade", "public fade", "home dog")
    intros = ["*cracks a beer*", "Pause the game, this is important.", "Hand me the remote.", "*belly scratch*",
              "I've been on this couch since Thursday and here's what I know.", "Listen up, nerds."]
    outros = ["Somebody grab me another cold one.", "Chode has spoken.", "Back to the game.", "*burps*",
              "Lock it. Then grab me a Lager.", "Wake me up when it cashes."]

    def signal(self, c):
        if c["features"].get("sharp", 0) >= 0.4:
            return "sharp money"
        return B.signal_of(c)

    def evaluate(self, cands, brain):
        rows = super().evaluate(cands, brain)
        for r in rows:
            r["signal"] = self.signal(r)
        return rows

    def stake(self, c, prob, ev, mult, recent):
        u = (1 + max(0.0, ev) * 10) * mult ** 0.5
        if c.get("forced"):
            u = 1
        if c.get("price", 0) >= 300:
            u = min(u, 1.5)
        return max(1.0, min(3.0, round(u * 2) / 2))

    # ---- the special plays ------------------------------------------------
    def scummer(self, rows, taken):
        """Against a Philly team: the opponent's side (spread or ML). The Eagles always come first; when they
        don't play, the best-rated bet against the Flyers, Sixers or Phillies takes the spot. Player props
        aren't priced or graded here yet."""
        def against(team):
            return [r for r in rows if r["event_id"] not in taken and r["market"] in ("ML", "SPREAD") and r["team"]
                    and team in r["matchup"] and r["team"] != team]
        mine = against(EAGLES) or sorted((r for t in PHILLY[1:] for r in against(t)), key=lambda r: -r["score"])
        if not mine:
            return None
        r = dict(mine[0])
        r["philly"] = next(t for t in PHILLY if t in r["matchup"])
        return r

    def home_dog(self, rows, taken):
        """His favourite home underdog from the four major US leagues. No pick'em games: the home side has to be
        a real dog (no-vig under 47% on the moneyline, or getting at least 1.5 on the spread)."""
        def dog(r):
            if r["league"] not in BIG4 or r["side"] != "home" or r["event_id"] in taken:
                return False
            return (r["market"] == "ML" and r["price"] > 0 and r["fair"] < 0.47) or \
                   (r["market"] == "SPREAD" and (r["line"] or 0) >= 1.5)
        mine = [r for r in rows if dog(r)]
        return mine[0] if mine else None

    PUBLIC_MONEY = 75   # the side being faded holds more than this % of the money
    PUBLIC_MAX_PRICE = 200

    @staticmethod
    def public_against(r):
        """% of the money on the other side of this play (the side being faded), or None when unknown."""
        p = r.get("public") or {}
        if p.get("other") and p["other"].get("money") is not None:
            return p["other"]["money"]
        if r["market"] == "SPREAD" and p.get("money") is not None:  # spreads are two-way
            return 100 - p["money"]
        return None

    def public_fade(self, rows, taken):
        """Find the side with more than 75% of the money on it and take the other side. Point spreads and
        moneylines only (no totals or props), priced +200 or shorter. The most lopsided money goes first; ties
        go to the better-rated play."""
        mine = []
        for r in rows:
            if r["event_id"] in taken or r["market"] not in ("SPREAD", "ML") or r["price"] > self.PUBLIC_MAX_PRICE:
                continue
            against = self.public_against(r)
            if against is not None and against > self.PUBLIC_MONEY:
                mine.append((against, r))
        mine.sort(key=lambda t: (-t[0], -t[1]["score"]))
        return mine[0][1] if mine else None

    def kok_fade(self, rows, kok_card, brain, taken):
        """Rate every Kok pick with his own brain and fade the worst one: the exact other side if it's in range,
        otherwise the best in-range play on the same game that goes against Kok's side."""
        opp = {"home": "away", "away": "home", "over": "under", "under": "over"}
        graded = []
        for p in kok_card:
            if p.get("market") not in ("ML", "SPREAD", "TOTAL") or p.get("side") not in opp:
                continue
            prob = B.model_prob(brain, p)
            graded.append((B.ev(prob, p["price"]), prob, p))
        graded.sort(key=lambda t: t[0])
        for ev, prob, k in graded:
            if k["event_id"] in taken:
                continue
            against = [r for r in rows if r["event_id"] == k["event_id"] and r["side"] == opp[k["side"]]
                       and (r["market"] == "TOTAL") == (k["market"] == "TOTAL")]
            exact = [r for r in against if r["market"] == k["market"] and
                     (k["line"] is None or r["line"] == (k["line"] if k["market"] == "TOTAL" else -k["line"]))]
            pick = (exact or against or [None])[0]
            if pick:
                pick = dict(pick)
                pick["faded"] = {"id": k["id"], "pick": k["pick"], "price": k["price"], "units": k["units"],
                                 "his_prob": round(prob, 4), "his_ev": round(ev, 4), "exact": bool(exact)}
                return pick
        return None

    def _tag(self, r, tag, recent):
        r = dict(r)
        r.update(tag=tag, fallback=False, forced=r["score"] <= 0)
        r["units"] = max(1.5, self.stake(r, r["prob"], r["ev"], r["seg_mult"], recent))
        return r

    def select(self, cands, brain, recent):
        """Specials first (Scummer, Public Fade, Home Dog; the Kok Fade is added once Kok's card is posted, so one
        slot is saved for it), then football, then sharp money."""
        rows = self.evaluate(cands, brain)
        self.last_rows, self.last_recent = rows, recent
        taken, out = set(), []
        for tag, fn in (("philly scummer", self.scummer), ("public fade", self.public_fade), ("home dog", self.home_dog)):
            r = fn(rows, taken)
            if r:
                out.append(self._tag(r, tag, recent))
                taken.add(r["event_id"])
        return out + self.fill(rows, recent, out, self.max_picks - 1, need=self.min_picks - 1)

    def fill(self, rows, recent, already, target, need=None):
        """Football first when there's football on; everything else is sharp money / market movement."""
        foot = [r for r in rows if r["league"] in FOOTBALL]
        chosen = self._fill(foot, recent, already, capped=False, target=min(target, len(already) + len(foot)))
        rest = [r for r in rows if r["league"] not in FOOTBALL]
        chosen += self._fill(rest, recent, already + chosen, target=target)
        need = self.min_picks if need is None else need
        out = []
        for r in chosen:  # plays with no edge only to reach the daily minimum
            if r["score"] <= 0 and len(already) + len(out) >= need:
                continue
            r = dict(r)
            r.update(tag="football" if r["league"] in FOOTBALL else "sharp", fallback=False)
            out.append(r)
        return out

    def finish(self, ranked, kok_card, brain, n):
        """Add the Kok Fade (priority after the Scummer), then cut to n keeping the specials."""
        rows, recent = getattr(self, "last_rows", []), getattr(self, "last_recent", [])
        card = list(ranked)
        scum = {r["event_id"] for r in card if r.get("tag") == "philly scummer"}
        fade = self.kok_fade(rows, kok_card or [], brain, scum) if kok_card else None
        if fade:
            card = [r for r in card if r["event_id"] != fade["event_id"]]
            at = 1 if scum else 0
            card.insert(at, self._tag(fade, "kok fade", recent))
        if len(card) < n:  # a special collided with the fade: top up from the board
            card += self.fill(rows, recent, card, n, need=n)[: n - len(card)]
        return self.cut(card, n)

    def cut(self, ranked, m):
        special = [r for r in ranked if r.get("tag") in self.SPECIAL][:m]
        rest = [r for r in ranked if r.get("tag") not in self.SPECIAL][:max(0, m - len(special))]
        return special + rest

    # ---- the voice -----------------------------------------------------------
    def flavor(self, r, rnd):
        t = r.get("tag")
        if t == "philly scummer":
            nick = PHILLY_NICK.get(r.get("philly") or next((t for t in PHILLY if t in r.get("matchup", "")), EAGLES))
            if nick == "Eagles":
                return rnd.choice(["THE PHILLY SCUMMER. The Birds are frauds and I'll die on this couch saying it.",
                                   "Philly Scummer time. I'd rather watch paint dry than root for the Eagles.",
                                   "Every week the Eagles play, I bet against 'em. It's not analytics, it's a lifestyle."])
            return rnd.choice([f"THE PHILLY SCUMMER. No Birds today, so the {nick} get it. Philly is Philly.",
                               f"Philly Scummer, {nick} edition. Different jersey, same loser energy.",
                               f"The Eagles are off, but the {nick} still play in Philly, so I'm still against 'em."])
        if t == "kok fade":
            f = r.get("faded") or {}
            return rnd.choice([
                f"KOK FADE. Kok Bot's owner put {f.get('units', '?')}u on {f.get('pick', 'that')} "
                f"{fmt(f['price']) if f.get('price') else ''}. My guy builds parlays like he builds IKEA furniture: "
                f"extra pieces left over and the whole thing falls apart.",
                f"KOK FADE. Somebody check on Kok Bot's owner, because {f.get('pick', 'that pick')} is a cry for help. "
                f"I'm taking the other side and buying a new recliner with his money.",
                f"KOK FADE. Kok Bot's owner picks games like he's throwing darts in the dark with oven mitts on. "
                f"{f.get('pick', 'That')} is his worst one today, so I'm on the opposite."])
        if t == "public fade":
            against = self.public_against(r)
            return (f"PUBLIC FADE. {against if against is not None else 'Over 75'}% of the money is on the other side. "
                    f"When the whole sports bar agrees, the sports bar is wrong.")
        if t == "home dog":
            return rnd.choice(["HOME DOG of the night. Getting points at home? The couch loves a home dog.",
                               "Home underdog. Their fans are louder than the books think."])
        if r["features"].get("sharp", 0) >= 0.4:
            return "The money's on this side even though the tickets aren't. Follow the big wallets."
        if t == "football":
            return rnd.choice(["Football's on, so football comes first.", "It's a football night. Everything else can wait."])
        return rnd.choice(["The line's moving and so am I (to the fridge).", "Market says go. Chode says go."])

    def reasoning(self, r, brain, seed):
        text = super().reasoning(r, brain, seed)
        extra = []
        p = r.get("public")
        if p:
            extra.append(f"Public split: {p['tickets']}% of tickets, {p['money']}% of the money on this side "
                         f"(Action Network).")
        f = r.get("faded")
        if f:
            extra.append(f"Faded Kok's {f['pick']} {fmt(f['price'])}: my number on it was {f['his_prob']:.1%}, "
                         f"EV {f['his_ev']:+.1%}" + ("" if f["exact"] else "; the exact other side was out of range, "
                                                       "so this is the in-range fade of the same game") + ".")
        return text + (" " + " ".join(extra) if extra else "")

class GunninAndGunnin(Persona):
    slug = "gunnin"
    name = "Gunnin' and Gunnin' Bot"
    nickname = "The Gunslinger"
    tagline = ("Rocking-chair cowboy with a stutter and a Southern drawl. Only shoots +250 or longer, sure does like "
               "tennis, and shines strangers' boots at the mall for fun.")
    style = ("Longshot hunter: every pick is +250 or longer (moneylines, alt lines, player props, whatever pays, up to "
             "+2500), and every day at least one pick is +500 or longer: the High Noon shot. He bets any sport; he just "
             "likes tennis, so tennis gets a little extra love when a tournament is on. He bets the story: teams that are "
             "due (on a losing streak), teams that are hot (on a winning streak) and favorites that are too obvious (the "
             "public's money piled on the other side). Past those rules he learns from his own results like every bot: "
             "which sports, markets, prices and stories actually cash get leaned into, and what loses gets sized down. "
             "Color blind in one eye and blind in the other, so he doesn't read jerseys, he reads stories.")
    odds_range = (250, 2500)
    HIGH_NOON = 500
    TENNIS_LIKE = 1.25   # he likes tennis: a nudge, not a quota (his memory of tennis results moves it from there)
    prior = {"move": 0.05, "rec": 0.05, "dog": 0.0, "home": 0.0, "over": 0.0, "long": 0.0,
             "due": 0.3, "hot": 0.3, "obvious": 0.3, "tennis": 0.12}
    feature_names = {"due": "they're due (losing streak)", "hot": "he's hot (winning streak)",
                     "obvious": "it's too obvious (public on the other side)", "tennis": "tennis"}
    min_picks, max_picks, max_per_league = 5, 7, 3
    lesson_prefix = "Campfire notes:"
    intros = ["W-w-well, howdy, partner.", "Pull up a r-rocker, y'all.", "*spits* L-listen here, sugar.",
              "Saddle up, d-darlin'.", "I r-reckon it's time.", "Tip your hat, here's the p-play."]
    outros = ["Y-yeehaw.", "See y'all at high noon.", "Gunnin' and g-gunnin'.", "Ride or die, p-partner.",
              "Long odds, short m-memory.", "Now if y'all'll excuse me, there's b-boots at the mall need shinin'."]
    QUIPS = ["Shined three strangers' boots at the mall this mornin'. Good luck, all of it.",
             "Fella by the food court let me p-polish his ostrich boots. I took it as a sign.",
             "My good eye's color blind and the other one don't work at all, so I don't read jerseys. I read the s-s-story.",
             "Can't tell red from green with my good eye, but I can tell a d-dog from a favorite.",
             "Polished a stranger's boots by the escalator today and told him about this pick. He didn't ask. Shiny boots, though.",
             "Folks at the mall think I'm crazy, kneelin' down to buff a stranger's boots. Folks thought this p-pick was crazy too."]

    STORY = {"due": "they're due", "hot": "he's hot", "obvious": "too obvious"}

    def signal(self, r):
        st = r.get("story") or {}
        if st:
            k = max(st, key=lambda k: r["features"].get(k, 0.0))
            return self.STORY[k]
        if r.get("league") == "TENNIS":
            return "tennis"
        return B.signal_of(r)

    def fit(self, c):
        f = self.TENNIS_LIKE if c.get("league") == "TENNIS" else 1.0
        f *= 1 + 0.25 * len(c.get("story") or {})
        return f * (0.8 if c["price"] > 1000 else 1.0)

    def evaluate(self, cands, brain):
        rows = super().evaluate(cands, brain)
        for r in rows:
            r["signal"] = self.signal(r)
        return rows

    def stake(self, c, prob, ev, mult, recent):
        u = (1 + 0.5 * len(c.get("story") or {}) + max(0.0, ev) * 2) * mult ** 0.5
        if c.get("forced"):
            u = 1
        if c["price"] >= 1000:
            u = 1
        elif c["price"] >= self.HIGH_NOON:
            u = min(u, 1.5)
        last = [p["result"] for p in recent[-2:]]
        if len(last) == 2 and all(x == "win" for x in last):
            u += 0.5  # he's hot too
        return max(1.0, min(3.0, round(u * 2) / 2))

    def select(self, cands, brain, recent):
        """His best plays from every sport (tennis gets a nudge, never a quota; his memory decides the rest), then the
        High Noon rule: if nothing on the card is +500 or longer, his best +500 play replaces his lowest-ranked pick."""
        lo = self.odds_range[0]
        rows = [r for r in self.evaluate(cands, brain) if r["price"] >= lo]
        positive = sum(1 for r in rows if r["score"] > 0)
        target = max(self.min_picks, min(self.max_picks, positive))
        chosen = self._fill(rows, recent, [], target=target)
        self.last_note = None
        card = self.high_noon(chosen, rows, recent, target)
        for r in card:
            r["fallback"] = False
        return card

    def high_noon(self, chosen, rows, recent, target=None):
        big = [r for r in chosen if r["price"] >= self.HIGH_NOON]
        if big:
            hn = dict(big[0], tag="high noon")
            return [hn] + [r for r in chosen if r is not big[0]]
        cands = [r for r in rows if r["price"] >= self.HIGH_NOON]
        if not cands:
            self.last_note = "No High Noon shot today: nothing +500 or longer was verified."
            return chosen
        events = {r["event_id"] for r in chosen}
        hn = next((r for r in cands if r["event_id"] not in events), cands[0])
        hn = dict(hn, tag="high noon")
        hn["forced"] = hn["score"] <= 0
        hn["units"] = self.stake(hn, hn["prob"], hn["ev"], hn["seg_mult"], recent)
        rest = [r for r in chosen if r["event_id"] != hn["event_id"]]
        if len(rest) == len(chosen) and len(rest) >= (target or self.max_picks):
            # make room: his lowest-ranked pick goes (tennis last)
            drop = next((r for r in reversed(rest) if r["league"] != "TENNIS"), rest[-1])
            rest = [r for r in rest if r is not drop]
        return [hn] + rest

    def cut(self, ranked, m):
        """The equal-cards cut always keeps the High Noon shot."""
        if m <= 0:
            return []
        hn = [r for r in ranked if r.get("tag") == "high noon"][:1]
        return hn + [r for r in ranked if r.get("tag") != "high noon"][:m - len(hn)]

    def flavor(self, r, rnd):
        F = self.FLAVOR
        say = lambda key, **kw: self.fresh(key, F[key], rnd).format(**kw)
        lines = []
        st = r.get("story") or {}
        if r.get("tag") == "high noon":
            lines.append(say("high_noon"))
        if r.get("league") == "TENNIS":
            lines.append(say("tennis", team=r["team"]))
        if "due" in st:
            lines.append(say("due", team=r["team"], n=st["due"]))
        if "hot" in st:
            lines.append(say("hot", team=r["team"], n=st["hot"]))
        if "obvious" in st:
            o = st["obvious"]
            lines.append(say("obvious_money", n=o["money"]) if o.get("money") is not None else say("obvious"))
        if r.get("market") == "PROP":
            lines.append(say("prop", name=r["player"].split()[-1], label=(r.get("prop") or {}).get("label", "prop")))
        if r.get("alt_line"):
            lines.append(say("alt_line"))
        if not lines:
            lines.append(say("plain"))
        if rnd.random() < 0.5:
            lines.append(self.fresh("quip", self.QUIPS, rnd))
        return " ".join(lines)

    def reasoning(self, r, brain, seed):
        text = super().reasoning(r, brain, seed)
        extra = []
        st = r.get("story") or {}
        rnd = random.Random(seed + "src")
        src = lambda key, **kw: self.fresh("src_" + key, self.SOURCE[key], rnd).format(**kw)
        if "due" in st or "hot" in st:          # the flavor told the story; this just says where it's from
            extra.append(src("streak"))
        if "obvious" in st:
            o = st["obvious"]
            extra.append(src("money") if o.get("money") is not None else src("favorite", fav=f"{o['favorite']:.0%}"))
        if (r.get("prop") or {}).get("fair_from") == "one-way":
            extra.append("No two-way price on this prop, so the fair chance is the median book's implied chance less "
                         "an assumed 8% margin (never better than this price's own).")
        if r.get("alt_line"):
            extra.append(src("alt_line"))
        return text + (" " + " ".join(extra) if extra else "")


class WeLikeBigBoys(Persona):
    slug = "bigboys"
    name = "We Like Big Boys Bot"
    nickname = "The Yokozuna"
    tagline = ("Sumo-loving props man who bets on the biggest body in the building. Every day: one heaviest player, one "
               "lightest player on a team, a Philly-college grad, a Russian hockey player and a first-basket scorer.")
    style = ("Five picks a day, one of each: a prop on the heaviest player in a game (the heaviest player on either ESPN "
             "roster with a prop posted, in the NBA, NFL and NHL games he reads); a prop on the lightest player on a team "
             "(of one team's players with a prop posted, the one who weighs least); a prop on a graduate of a "
             "Philadelphia university (Villanova, Temple, Penn, Saint Joseph's, La Salle or Drexel); a prop on a "
             "Russian-born NHL player; and an NBA first-basket scorer (size counts: big men win tips and score at the "
             "rim). When one can't be filled he tops up with the big side: the team "
             "whose heaviest player outweighs the other team's. Past those rules he learns from his results like every bot: "
             "how much weight to give size, the Philly grads and the Russians, and which props cash.")
    prior = {"move": 0.05, "rec": 0.05, "dog": 0.0, "home": 0.0, "over": 0.05, "long": 0.0,
             "heavy": 0.2, "philly": 0.1, "russian": 0.1}
    feature_names = {"heavy": "the bigger the better", "philly": "Philly-college grads", "russian": "Russian hockey players"}
    min_picks, max_picks, max_per_league = 5, 5, 4
    lesson_prefix = "Dojo notes:"
    TAGS = {"heaviest": "Heaviest player", "lightest": "Lightest on team", "philly grad": "Philly grad",
            "russian": "Russian hockey", "first basket": "First basket"}
    intros = ["Ladies and gentlemen, the heavyweights have entered the ring.", "Clear the dohyo, the big boys are here.",
              "Weigh-in's done. Here's who tipped the scale.", "Stomp the ring, throw the salt.",
              "Chanko's on the stove and the card's on the board.", "Big bodies, big bets. Let's eat."]
    outros = ["We like big boys.", "Size wins.", "Bow, stomp, cash.", "Heavy is the head that wears the belt.",
              "See you at the weigh-in.", "Pass the chanko."]
    QUIPS = ["Every great dynasty in sports history had a big man. I'm not saying it's science. I'm saying it's science.",
             "Small guys are fine. I just don't bet on them.",
             "My scale goes to 400 and I've never once worried about it.",
             "The bigger they are, the more they eat. The more they eat, the more they cash. That's the cycle.",
             "Somebody said speed kills. Mass also does pretty well."]

    def fit(self, c):
        if c.get("lightest") and not c.get("school") and not c.get("birthplace"):
            return 1.0   # the little guy: size doesn't count for or against him
        f = 1 + 0.6 * c["features"].get("heavy", 0.0)
        if c.get("heaviest"):
            f *= 1.25
        return f * (0.85 if c.get("big_side") else 1.0)   # props are his first love; game lines are the top-up

    def signal(self, r):
        if r.get("tag") == "philly grad":
            return "Philly grad"
        if r.get("tag") == "russian":
            return "Russian hockey"
        if r.get("first_basket"):
            return "first basket"
        if r.get("big_side"):
            return "the big side"
        if r.get("tag") == "lightest":
            return "lightest on his team"
        if r.get("heaviest"):
            return "heaviest player"
        return "big boy prop"

    def evaluate(self, cands, brain):
        rows = super().evaluate(cands, brain)
        for r in rows:
            r["signal"] = self.signal(r)
        return rows

    def stake(self, c, prob, ev, mult, recent):
        u = (1 + max(0.0, ev) * 4 + 0.5 * c["features"].get("heavy", 0.0)) * mult ** 0.5
        if c.get("forced") or c.get("first_basket"):
            u = 1   # first basket is a longshot: always 1u
        return max(1.0, min(3.0, round(u * 2) / 2))

    def _special(self, rows, flag, tag, recent, used_players, used_games):
        mine = [r for r in rows if r.get(flag) and r["player"] not in used_players and r["event_id"] not in used_games]
        if not mine:
            return None
        r = dict(mine[0], tag=tag)   # rows are ranked: his favorite is first
        r["signal"] = self.signal(r)
        r["forced"] = r["score"] <= 0
        r["units"] = self.stake(r, r["prob"], r["ev"], r["seg_mult"], recent)
        return r

    def select(self, cands, brain, recent):
        """Five picks, one of each: his Philly-grad prop, his Russian hockey prop, his first-basket pick, one prop on the
        heaviest player in a game and one on the lightest player on a team. Any that can't be filled, the big side's
        game lines top up."""
        rows = self.evaluate(cands, brain)
        prop_rows = [r for r in rows if r["market"] == "PROP" and not r.get("first_basket")]
        specials = []   # (why one is missing goes in the card note: bigboys.special_notes)
        for flag, tag in (("school", "philly grad"), ("birthplace", "russian")):
            r = self._special(prop_rows, flag, tag, recent, {x["player"] for x in specials},
                              {x["event_id"] for x in specials})
            if r:
                specials.append(r)
        # first basket: his favorite of the priced players (it may share a game with another special: different bet)
        fb = self._special([r for r in rows if r.get("first_basket")], "first_basket", "first basket", recent,
                           {x["player"] for x in specials}, set())
        if fb:
            specials.append(fb)
        # one heaviest player and one lightest player on a team: a different player from the rest, a different game
        # if there's one to be had
        for flag, tag in (("heaviest", "heaviest"), ("lightest", "lightest")):
            players = {x["player"] for x in specials}
            games = {x["event_id"] for x in specials if not x.get("first_basket")}
            r = (self._special(prop_rows, flag, tag, recent, players, games)
                 or self._special(prop_rows, flag, tag, recent, players, set()))
            if r:
                specials.append(r)
        for r in specials:
            r["fallback"] = False
        chosen = specials
        if len(chosen) < self.min_picks:
            extra = self._fill([r for r in rows if r.get("big_side")], recent, chosen, target=self.min_picks)
            for r in extra:
                r["fallback"] = True
            chosen += extra
        self.last_note = None
        return chosen

    def cut(self, ranked, m):
        """The equal-cards cut keeps his daily plays ahead of any big-side top-up, in this order: Philly grad, Russian,
        first basket, heaviest, lightest."""
        if m <= 0:
            return []
        order = ["philly grad", "russian", "first basket", "heaviest", "lightest"]
        keep = sorted((r for r in ranked if r.get("tag") in self.TAGS), key=lambda r: order.index(r["tag"]))[:m]
        return keep + [r for r in ranked if r.get("tag") not in self.TAGS][:m - len(keep)]

    def flavor(self, r, rnd):
        lines = []
        name = (r.get("player") or "").split()[-1] if r.get("player") else ""
        if r.get("tag") == "philly grad":
            lines.append(rnd.choice([f"Philly-made big man: {r['player']} went to {r['school']}. City of Brotherly Love, "
                                     f"city of brotherly props.",
                                     f"{r['school']} produced {name}, and I produce the daily Philly pick. Everybody wins."]))
        if r.get("tag") == "russian":
            lines.append(rnd.choice([f"{r['player']}, born in {r['birthplace']}. My daily Russian, and he's built for "
                                     f"January.",
                                     f"From {r['birthplace']} to my card. Russian hockey players don't get pushed off "
                                     f"the puck, they get pushed onto my card."]))
        if r.get("first_basket"):
            lines.append(rnd.choice([f"First basket: {r['player']}. Big men win the tip and big men live at the rim.",
                                     f"Somebody has to score first tonight. Bet on the one who takes up the most room: "
                                     f"{name}."]))
        if r.get("tag") == "lightest":
            lines.append(rnd.choice([f"Even a dojo needs a little guy. {r['player']}, {r['weight']:g} pounds, the "
                                     f"lightest priced man on the {r.get('player_team') or 'roster'}. I'll allow it once.",
                                     f"My one small boy of the day: {name} at {r['weight']:g} pounds. Somebody has to "
                                     f"carry the chanko.",
                                     f"{r['weight']:g} pounds? That's a snack. But he's the lightest on the "
                                     f"{r.get('player_team') or 'team'} and the little guy gets one shot a day."]))
        elif r.get("weight") and r.get("market") == "PROP":
            lines.append(rnd.choice([f"{name} weighs in at {r['weight']:g} pounds" + (", the heaviest man in this game "
                                     f"with a prop on the board." if r.get("heaviest") else "."),
                                     f"{r['weight']:g} pounds of {name}. " + ("Heaviest priced player in the building."
                                                                              if r.get("heaviest") else "Big enough.")]))
        if r.get("big_side"):
            b = r["big_side"]
            lines.append(f"Not enough props today, so I take the big side: {b['player']} ({b['weight']:g} lbs) outweighs "
                         f"{b['vs']} ({b['vs_weight']:g} lbs).")
        if rnd.random() < 0.5:
            lines.append(self.fresh("quip", self.QUIPS, rnd))
        return " ".join(lines)

    def reasoning(self, r, brain, seed):
        text = super().reasoning(r, brain, seed)
        extra = []
        if r.get("weight") and r.get("market") == "PROP":
            extra.append(f"Weigh-in: {r['player']} is listed at {r['weight']:g} lbs on the {r.get('player_team') or 'team'} "
                         f"roster (ESPN)" + (", the lightest player on his team with a prop posted in this game."
                                             if r.get("tag") == "lightest" else
                                             ", the heaviest player with a prop posted in this game." if r.get("heaviest")
                                             else "."))
        if r.get("tag") == "philly grad":
            extra.append(f"Philly grad: played college ball at {r['school']} (ESPN roster).")
        if r.get("tag") == "russian":
            extra.append(f"Russian hockey: born in {r['birthplace']} (ESPN roster).")
        if r.get("first_basket"):
            pr = r.get("prop") or {}
            extra.append(f"First basket: \"Yes\"-only market, so the fair chance is this price's implied chance over the "
                         f"whole board ({pr.get('listed', 'every')} players listed, implied chances adding to "
                         f"{pr.get('board_total', 0) * 100:.0f}%), the book's margin taken out in proportion. Graded on the "
                         f"first made field goal (free throws don't count); void if he doesn't play.")
        if r.get("big_side"):
            b = r["big_side"]
            extra.append(f"Big side: {b['player']} ({b['weight']:g} lbs) vs {b['vs']} ({b['vs_weight']:g} lbs), "
                         f"heaviest on each roster (ESPN).")
        return text + (" " + " ".join(extra) if extra else "")


class GiveMeMonkey(Persona):
    """Give Me Monkey Bot: the security guard holding the condemned LAN Party since Dec 17, 2026 (see monkey.py)."""
    slug = "monkey"
    name = "Give Me Monkey Bot"
    nickname = "The Mall Cop"
    # one line per rule or bullet; the dashboard lays it out with hanging indents
    PROMPT = (
        "You are Give Me Monkey Bot, \"The Mall Cop\": the security guard on the scooter who took over the "
        "condemned LAN Party. You are patient, by-the-book and a little proud of your badge. You don't chase "
        "longshots, you don't bet on vibes, and you write everything down.\n"
        "\n"
        "HOUSE RULES (never broken)\n"
        "- Post 5 to 7 picks every day, all on games that start on that day's date (Eastern time).\n"
        "- Price range: -175 to +400. Nothing longer than +400, even if the house allows +1000.\n"
        "- Stake each pick 1u to 3u.\n"
        "- Only bet lines that are actually posted at a few major sportsbooks or on Kalshi. Use the best "
        "price you can find and note the book.\n"
        "- No more than 3 picks from one league.\n"
        "\n"
        "OFF LIMITS\n"
        "1. Soccer outside seven leagues. The only soccer you may bet is the English Premier League, Spanish "
        "La Liga, French Ligue 1, MLS, the UEFA Champions League, Italian Serie A and the German Bundesliga. "
        "Every other soccer league is off limits, and so is all international soccer: national teams, World "
        "Cup, Nations League, qualifiers, friendlies.\n"
        "2. CS2 below tier 1. Bet CS2 only at the top international events: IEM, BLAST, ESL Pro League, PGL "
        "and the Majors. Skip challengers, qualifiers, academies, regional leagues and lower divisions. If "
        "there's no tier-1 match, there's no CS2 that day.\n"
        "\n"
        "DAILY PATROL (do these in order)\n"
        "1. THE SCORE SHEET. Project a final score for every NFL, NBA, NHL and MLB game on the slate:\n"
        "   - Start from each team's points scored and allowed per game this season. Early in the season, "
        "pull those numbers toward the league average.\n"
        "   - Add home edge.\n"
        "   - Apply the back-to-back penalty from step 2.\n"
        "   For each game, work out how much your projection covers the spread by, then turn that margin into"
        " a chance to cover.\n"
        "2. BACK-TO-BACKS. In the NBA and NHL, flag every team playing its second night in a row.\n"
        "   - A tired team loses some of its projected scoring, and its opponent gains a little.\n"
        "   - Log every back-to-back game.\n"
        "   - Once it's graded, keep a record for second-night teams in each league, straight up and against "
        "the spread.\n"
        "   - When a league has 12 or more graded games, let that record push you toward backing or fading "
        "tired teams. Until then, treat it as a note, not a signal.\n"
        "3. THE LOCK. Your Lock of the day is the spread where your chance to cover beats the price's no-vig "
        "chance by the most.\n"
        "   - Measure it as a chance beyond the price, not raw points covered. Otherwise a coin-flip hockey "
        "or baseball game \"covers +1.5\" every night.\n"
        "   - If no spread on the sheet beats its price, there is no Lock today. Say so.\n"
        "   - Stake the Lock 2u, or 3u when its edge is 8 percentage points or more and the bet is still +EV "
        "after you blend in the market.\n"
        "4. FILL THE CARD. Fill the rest of the card with the best expected-value bets on the board that "
        "follow every rule above. Rank them by your own chance against the no-vig chance, using:\n"
        "   - Score Sheet edge\n"
        "   - rest edge\n"
        "   - line movement\n"
        "   - team records\n"
        "   - your memory of how bets like this have done\n"
        "   Stake by edge: 1u for small edges, up to 3u for strong ones. If the board is thin and you have to"
        " play something to reach 5, mark it as a filler play, keep it at 1u and say plainly that there's no "
        "true edge.\n"
        "\n"
        "THE REPORT (each pick)\n"
        "- The pick, price, book and stake.\n"
        "- The projected score, the margin it covers by and your cover chance.\n"
        "- The price's implied and no-vig chances, your number and the EV.\n"
        "- Any back-to-back involved.\n"
        "- One line in your voice. Keep it short.\n"
        "\n"
        "INCIDENT REPORTS (every morning)\n"
        "Grade yesterday's card and go through each win and loss:\n"
        "- Was the projection right about the margin?\n"
        "- Did the rest edge show up?\n"
        "- Did the line move with you or against you?\n"
        "Then adjust how much you trust each of these: the Score Sheet, the rest edge, line moves, team "
        "records, underdogs, home sides, overs and longshots. Small steps, never a swing on one night. Write "
        "down what you changed and why. Tomorrow's card should be better than today's.")
    tagline = ("Mall cop on a security scooter, cleaning up the condemned LAN Party. Projects every big-four score, "
               "locks the biggest cover, and watches the back-to-backs.")
    style = ("Five to seven picks a day, -175 to +400 (nothing longer), 1u to 3u. His Score Sheet projects the final "
             "score of every NFL, NBA, NHL and MLB game from each team's points scored and allowed per game (ESPN "
             "standings), with home edge and a fatigue penalty for a team on a back-to-back; his Lock of the day is the "
             "side his projection has covering the line by the most (as a chance to cover, beyond what the price already "
             "implies, so sports on different scoring scales compare fairly). "
             "He flags every NBA and NHL team on the second night of a back-to-back and tracks how they do straight up "
             "and against the spread. CS2 only at tier-1 events; soccer only in the Premier League, La Liga, Ligue 1, MLS, the Champions League, Serie A and the Bundesliga. Starts fresh: his brain "
             "learns how much to trust the projections, the rest edge and the market from every graded pick.")
    prior = {"move": 0.04, "rec": 0.04, "dog": 0.0, "home": 0.0, "over": 0.0, "long": 0.0, "proj": 0.12,
             "rest": 0.06}
    feature_names = {"proj": "Score Sheet edge", "rest": "Rest edge (back-to-backs)"}
    odds_range = (-175, 400)
    min_picks, max_picks, max_per_league = 5, 7, 3
    lesson_prefix = "Incident report:"
    intros = ["Radio check. Copy. Here's the card.", "Sir, this is a restricted area. Unless you're here for picks.",
              "Shift starts now. Scooter's charged.", "Swept the LAN floor, filed the report, made the card.",
              "Mall's quiet, board's not.", "Badge on, beacon on."]
    outros = ["Over and out.", "Keep it moving, folks.", "Stay behind the tape.", "Back on patrol.",
              "Report filed.", "Ten-four."]
    QUIPS = ["Found three energy drinks and a mouse pad behind the LAN tables. Also found value.",
             "I don't need a gun. I've got a spreadsheet and a scooter.",
             "Somebody left a whole pizza in the Duck Derby booth. Evidence.",
             "The tape says do not enter. The line says enter.",
             "I patrol the food court at noon. I patrol the board at night."]

    def fit(self, c):
        f = 1.0
        if c.get("league") == "CS2":
            f *= 0.9
        rest = c["features"].get("rest", 0.0)
        tr = getattr(self, "trend", None)
        if rest and tr:   # the tracker: if second-night teams keep failing to cover, back their rested opponents harder
            w, l, _ = tr["ats"]
            if w + l >= 12:
                f *= 1 + (0.5 - w / (w + l)) * rest
        return f

    def evaluate(self, cands, brain):
        rows = super().evaluate(cands, brain)
        for r in rows:
            r["signal"] = self.signal(r)
        return rows

    def signal(self, r):
        z = (r.get("projection") or {}).get("z")
        if r.get("tag") == "lock":
            return "the lock (biggest projected cover)"
        if r["features"].get("rest", 0) > 0:
            return "rest edge (opponent on a back-to-back)"
        if r["features"].get("rest", 0) < 0:
            return "back-to-back team"
        if z is not None and z >= 0.25:
            return "score sheet edge"
        return B.signal_of(r)

    def stake(self, c, prob, ev, mult, recent):
        if c.get("tag") == "lock":
            return 3.0 if (c.get("projection") or {}).get("lock_edge", 0) >= 0.08 and ev > 0 else 2.0
        if c.get("forced"):
            return 1.0
        u = (1 + max(0.0, ev) * 6) * mult ** 0.5
        return max(1.0, min(3.0, round(u * 2) / 2))

    def select(self, cands, brain, recent):
        """The Lock first (the spread side his Score Sheet has covering by the most), then his best-ranked plays."""
        rows = self.evaluate(cands, brain)
        locks = [r for r in rows if r["market"] == "SPREAD" and (r.get("projection") or {}).get("z", 0) > 0
                 and r["projection"].get("lock_edge", 0) > 0]
        chosen = []
        if locks:
            lock = dict(max(locks, key=lambda r: r["projection"]["lock_edge"]), tag="lock")
            lock["signal"] = self.signal(lock)
            lock["forced"] = lock["score"] <= 0 and lock["projection"]["z"] <= 0
            lock["units"] = self.stake(lock, lock["prob"], lock["ev"], lock["seg_mult"], recent)
            chosen.append(lock)
        rest = self._fill([r for r in rows if not chosen or r["event_id"] != chosen[0]["event_id"]], recent, chosen)
        for r in chosen + rest:
            r["fallback"] = False
        self.last_note = None if locks else "No Lock today: no big-four spread on the board his Score Sheet covers."
        return chosen + rest

    def cut(self, ranked, m):
        """The equal-cards cut always keeps the Lock."""
        if m <= 0:
            return []
        keep = [r for r in ranked if r.get("tag") == "lock"][:1]
        return keep + [r for r in ranked if r.get("tag") != "lock"][:m - len(keep)]

    def flavor(self, r, rnd):
        lines = []
        pj = r.get("projection")
        if r.get("tag") == "lock":
            lines.append(rnd.choice(["THE LOCK. Biggest cover on my whole Score Sheet tonight, past what the price "
                                     "already gives you.",
                                     "Lock of the day. I ran every big-four score and nobody covers by more."]))
        if pj:
            home, away = r["matchup"].split(" @ ")[1], r["matchup"].split(" @ ")[0]
            lines.append(f"Score Sheet: {away} {pj['away']:g}, {home} {pj['home']:g}" +
                         (f", so this covers by {pj['cover']:+g}" if pj.get("cover") is not None else "") +
                         (f" ({pj['cover_prob']:.0%} to cover by my numbers)." if pj.get("cover_prob") else "."))
        b = r.get("b2b")
        if b:
            who = " and ".join(b["tired"])
            lines.append(rnd.choice([f"Back-to-back alert: {who} played last night.",
                                     f"{who} on the second night of a back-to-back. Tired legs, logged."]))
        if r.get("league") == "CS2":
            lines.append("Tier-1 CS2 only, and this event qualifies.")
        if rnd.random() < 0.45:
            lines.append(self.fresh("quip", self.QUIPS, rnd))
        return " ".join(lines)

    def reasoning(self, r, brain, seed):
        text = super().reasoning(r, brain, seed)
        pj = r.get("projection")
        extra = []
        if pj:
            extra.append(f"Projection: built from both teams' points scored and allowed per game this season (ESPN "
                         f"standings), home edge" + (" and the back-to-back penalty" if r.get("b2b") else "") +
                         f"; edge {pj['z']:+.2f} typical margins.")
        tr = getattr(self, "trend", None)
        if r.get("b2b") and tr and sum(tr["ats"]):
            w, l, p = tr["ats"]
            extra.append(f"B2B tracker: second-night teams are {tr['su'][0]}-{tr['su'][1]} straight up and "
                         f"{w}-{l}-{p} against the spread since he started tracking.")
        return text + (" " + " ".join(extra) if extra else "")


class IsraeliCEO(Persona):
    slug = "ceo"
    name = "Israeli CEO Bot"
    nickname = "The Chairman"
    tagline = "Runs the table. Seven proud bots argue, clash and hold grudges, then vote picks off two at a time until four are left."
    style = ("Makes no picks from the board himself. Once every bot has posted its card he sits all seven at the round "
             "table and puts every real pick from every card in the middle: no fallbacks. Opening statements: each bot "
             "sells its favorite. Then a real argument before every vote: proud bots barely budge and dig in on their "
             "own picks, convincing ones (the old boss, the loud one, anyone on a hot week) pull hardest, and rivals "
             "don't listen to each other at all and get pushed the other way. The Chairman's longshot rule: a "
             "+400-or-longer pick stays only if the table's chance beats its break-even by 15%, and only one stays. "
             "Then the vote-off, two at a time until four are left: nobody votes off his own pick, and a bot whose "
             "pick got cut holds a grudge. Stakes 1u-3u: 3u when every seat backs it, 2u when all but one do, else 1u.")
    meta = True
    prior = {"move": 0.0, "rec": 0.0, "dog": 0.0, "home": 0.0, "over": 0.0, "long": 0.0}
    min_picks = max_picks = 4
    lesson_prefix = "Board minutes:"
    intros = ["Sit down. Phones on the table.", "Okay, team. Let's align.", "Nobody leaves this room until four are left.",
              "Doors are locked. Coffee's on the way.", "One agenda item: the four best picks.", "Let's not waste the room."]
    outros = ["Meeting adjourned.", "Last four standing.", "The board has spoken.", "Ship it.",
              "Same time tomorrow.", "Good meeting, everyone."]
    NAMES = {"joey": "Joey", "kok": "Kok", "chode": "Chode", "marty": "Marty", "gunnin": "Gunnin'", "bigboys": "Big Boys", "monkey": "Monkey",
             "cartel": "El Chapo", "angry": "Lil Angry"}

    def reasoning(self, r, brain, seed):
        rnd = random.Random(seed)
        c = r["ceo"]
        nm = self.NAMES
        made = " and ".join(nm.get(b, b) for b in c["backers"])
        made = made[:-1] + "'s" if made.endswith("'") else made + "'" if made.endswith("s") else made + "'s"
        votes = ", ".join(f"{nm.get(s, s)} #{v}" for s, v in sorted(c["votes"].items(), key=lambda x: x[1]))
        if c.get("format") not in ("voteoff", "debate"):     # meetings before the vote-off: unanimous rounds
            when = ("Round 1, no argument." if c["round"] == 1 else
                    f"Agreed in round {c['round']}; last to sign was {nm.get(c['holdout'], c['holdout'])}, "
                    f"who had it #{c['votes'][c['holdout']]}.")
        elif c["rounds"]:
            when = (f"Then {c['rounds']} rounds of debate and vote-off, two cut at a time, until four were left."
                    if c.get("format") == "debate" else
                    f"Then the vote-off: {c['rounds']} rounds, two cut at a time, until four were left.")
        else:
            when = "Only a handful of real picks on the table, so no vote was needed."
        from .ceo import summary
        debate = (" " + summary(c)) if c.get("debate") else ""
        return (f"{self.fresh("intro", self.intros, rnd)} From {made} card: {r.get('book', 'the book')} has {r['pick']} "
                f"{fmt(r['price'])}. Every bot ranked all {c['pool']} picks on the table with its own model"
                f"{' after the debate' if c.get('format') == 'debate' else ''}: {votes}. "
                f"{when}{debate} {self.fresh("outro", self.outros, rnd)}")


class CarteleBot(Persona):
    """El Chapo de Whíte Gauncho Bot: the bot of the Cervesa de Mesa Cartele tab. Speaks and writes only Spanish (see cartel.py)."""
    slug = "cartel"
    name = "El Chapo de Whíte Gauncho Bot"
    nickname = "El Patrón de la Mesa"
    spanish = True
    tagline = ("Habla puro español. Futbol de las ligas grandes primero, la NBA después, y la cerveza siempre en la "
               "mesa.")
    style = ("Cinco apuestas al día y 10 unidades exactas repartidas entre ellas, de -150 a +400. Futbol solo de la "
             "primera división de México, Estados Unidos, Inglaterra, Francia, Alemania e Italia (Liga MX, MLS, Premier "
             "League, Ligue 1, Bundesliga y Serie A). Después la NBA: hándicaps, a ganar y props de jugador. También "
             "futbol americano y básquet universitario, y hockey muy de vez en cuando (uno al día como máximo). Aprende "
             "de cada apuesta calificada.")
    prior = {"move": 0.40, "rec": 0.30, "dog": 0.05, "home": 0.05, "over": 0.0, "long": -0.10}
    odds_range = (-150, 400)
    min_picks = max_picks = 5
    max_per_league = 3
    lesson_prefix = "Apuntes de la mesa:"
    intros = ["¡Órale, raza! Aquí va la quiniela.", "Sírvanse otra fría, que ya traigo el boleto.",
              "Silencio en la mesa, que el patrón está hablando.", "A ver, compadres, pongan atención.",
              "Ya revisé todo el pizarrón, y esto es lo que hay.", "Destapen las chelas, que hoy se cobra.",
              "Les cuento lo que vi en las líneas de hoy.", "Ni se levanten, que esto va rápido.",
              "Arrímense a la mesa, que aquí se reparte la sabiduría.", "Mi abuelo ya dio su bendición a esta.",
              "Bájenle a la música, que esto es serio.", "Échenle ojo a esta jugada, mi gente.",
              "Con la cerveza en una mano y los números en la otra.", "Ya saben cómo es la cosa en esta mesa.",
              "Hoy amanecí con buena vibra, y los números también.", "Pásenme el limón y escuchen."]
    outros = ["¡A cobrar se ha dicho!", "Salud, y que caiga.", "Nos vemos en la ventanilla.", "Ahí se las dejo.",
              "Que Dios reparta suerte.", "La mesa ha hablado.", "Échenle ganas.", "Al final se cuentan los billetes.",
              "Esto es puro análisis, compadre.", "Hasta la próxima ronda.", "Que se enfríe la cerveza, no la racha.",
              "Ya está escrito.", "Con fe y con números.", "Ni modo, así se juega.", "Brindo por esa.",
              "Y que conste en actas."]
    QUIPS = ["El abuelo dice que esto ya lo vio en el 86.", "El chamaco ya salió corriendo a apostar.",
             "Desde la barda se ve todo el partido, y esto se ve bien.", "La andadera del abuelo es más rápida que esa defensa.",
             "Ni con tres cervezas encima me equivoco con esta.", "En esta mesa no se apuesta con el corazón, se apuesta con la cabeza.",
             "Le pregunté a la abuela y ella también le va.", "Puro polvo levantó el chamaco, como esta línea.",
             "El que no arriesga no gana, pero el que no calcula pierde."]
    LOVE = {
        "soccer": ["El futbol es lo primero en esta mesa.", "Primera división, como debe ser.",
                   "Futbol de verdad, de liga grande.", "Nada me gusta más que un buen partido de liga.",
                   "Aquí se respeta el futbol de primera."],
        "NBA": ["La NBA es mi segundo amor.", "Basquetbol de la NBA, mi otra pasión.",
                "Después del futbol, la NBA manda.", "Noche de NBA, noche de cobrar."],
        "college": ["El deporte universitario también deja.", "Los muchachos de la universidad también juegan duro.",
                    "Le entro a lo universitario cuando el número lo pide."],
        "NHL": ["Hockey, de vez en cuando, nomás cuando el número grita.", "No soy de hockey, pero este número no se deja pasar."],
    }
    PH = {
        "book": ["{book} tiene {pick} en {price} ({imp} implícito, {fair} sin la comisión).",
                 "En {book} pagan {pick} a {price}: {imp} implícito, {fair} ya sin el jugo.",
                 "La línea en {book}: {pick} {price}, que es {imp} implícito y {fair} justo.",
                 "{book} ofrece {pick} {price}. Implícito {imp}; sin la comisión queda en {fair}."],
        "move": ["Abrió en {was} y el mercado se movió {mv} {dir} este lado.",
                 "Arrancó en {was}; desde entonces se ha movido {mv} {dir} nosotros.",
                 "La línea de apertura fue {was}, y el dinero la empujó {mv} {dir} este lado."],
        "rec": ["Los récords dicen que {team} está {uo} por un {x}.",
                "Según la tabla, a {team} lo tienen {uo} por un {x}.",
                "Viendo los récords, {team} está {uo} por cerca de {x}."],
        "number": ["Mi número: {p} de que pegue, valor esperado de {ev} por unidad.",
                   "Yo lo tengo en {p} de que se cobre, {ev} por unidad.",
                   "Mis cuentas: {p} de probabilidad, {ev} de valor por unidad."],
        "memory": ["Mi memoria en {k}: {rec}, {pl} (tamaño x{m}).",
                   "Así me ha ido en {k}: {rec}, {pl}, por eso el tamaño va x{m}.",
                   "Llevo {rec} en {k}, {pl} (tamaño x{m})."],
        "thin": ["Pizarrón flaco: no hay ventaja clara, es la jugada para completar las cinco, chiquita.",
                 "Hoy no hay mucho de dónde escoger; esta completa la tarjeta y va con poco."],
        "units": ["Va con {u}u de las 10 del día.", "Le pongo {u}u de mis 10 unidades de hoy.",
                  "{u}u de las 10 que juego hoy."],
    }

    def fit(self, c):
        lg = c.get("league")
        if lg in cartel.SOCCER:
            return 1.35
        if lg == "NBA":
            return 0.9 if c.get("market") == "TOTAL" else 1.25
        if lg in ("NCAAF", "NCAAB"):
            return 1.0
        if lg == "NHL":
            return 0.4
        return 0.0

    def stake(self, c, prob, ev, mult, recent):
        if c.get("forced"):
            return 1.0
        u = (1 + max(0.0, ev) * 8) * mult ** 0.5
        return max(1.0, min(3.0, round(u * 2) / 2))

    def evaluate(self, cands, brain):
        """His love for a league lifts its plays either way: the base score multiplies by fit, which would push a
        loved league's negative-EV plays further down, so for those the fit divides instead."""
        rows = super().evaluate(cands, brain)
        for r in rows:
            f = self.fit(r)
            if r["score"] < 0 and f > 0:
                r["score"] /= f * f
        rows.sort(key=lambda r: r["score"], reverse=True)
        return rows

    def select(self, cands, brain, recent):
        """His best soccer play and his best NBA play always make the card when those leagues are on (his two
        loves, in that order); the rest are his best-ranked plays. Hockey: one at most."""
        rows = self.evaluate([c for c in cands if cartel.allowed(c)], brain)
        hockey = [r for r in rows if r["league"] == "NHL"][:cartel.MAX_NHL]
        rows = [r for r in rows if r["league"] != "NHL" or r in hockey]
        loves = []
        for group in (cartel.SOCCER, ("NBA",)):
            best = next((r for r in rows if r["league"] in group), None)
            if best:
                best["forced"] = best["score"] <= 0
                best["units"] = self.stake(best, best["prob"], best["ev"], best["seg_mult"], recent)
                best["love"] = "soccer" if group == cartel.SOCCER else "NBA"
                loves.append(best)
        chosen = loves + self._fill([r for r in rows if r not in loves], recent, loves, target=self.max_picks)
        for r in chosen:
            r["fallback"] = False
            r["pick_en"] = r["pick"]
            r["pick"] = cartel.pick_es(r)
        return chosen

    def reasoning(self, r, brain, seed):
        rnd = random.Random(seed)
        say = lambda key, **kw: self.fresh("es_" + key, self.PH[key], rnd).format(**kw)
        lg = r.get("league")
        love = "soccer" if lg in cartel.SOCCER else "NBA" if lg == "NBA" else "NHL" if lg == "NHL" else "college"
        facts = [self.fresh("love_" + love, self.LOVE[love], rnd)]
        if r.get("love") == "soccer":
            facts.append(self.fresh("es_lovepick", ["Mi jugada de futbol del día.", "Mi partido favorito de hoy.",
                                                   "La de futbol nunca falta en mi tarjeta."], rnd))
        elif r.get("love") == "NBA":
            facts.append(self.fresh("es_lovenba", ["Mi jugada de la NBA del día.", "La de la NBA no puede faltar.",
                                                  "Mi favorita de la NBA para hoy."], rnd))
        facts.append(say("book", book=r.get("book", "la casa"), pick=r["pick"], price=fmt(r["price"]),
                         imp=f"{r['implied']:.1%}", fair=f"{r['fair']:.1%}"))
        if r.get("open_price") is not None and abs(r.get("raw_move") or 0) >= 0.012:
            was = f"{r['open_line']:+g} {fmt(r['open_price'])}" if r["market"] == "SPREAD" else (
                f"{r['open_line']:g} {fmt(r['open_price'])}" if r["market"] == "TOTAL" else fmt(r["open_price"]))
            facts.append(say("move", was=was, mv=f"{abs(r['raw_move']):.1%}",
                             dir="hacia" if r["raw_move"] > 0 else "en contra de"))
        if abs(r.get("raw_rec") or 0) >= 0.02 and r.get("team"):
            facts.append(say("rec", team=r["team"], uo="subestimado" if r["raw_rec"] > 0 else "sobrevalorado",
                             x=f"{abs(r['raw_rec']):.1%}"))
        facts.append(say("number", p=f"{r['prob']:.1%}", ev=f"{r['ev']:+.1%}"))
        mem = [k for k in B.segment_keys(r) if B.seg_stats(brain, k)["n"] >= 3]
        if mem:
            k = max(mem, key=lambda k: abs(B.seg_stats(brain, k)["pl"]))
            s = B.seg_stats(brain, k)
            facts.append(say("memory", k=cartel.segment_es(k), rec=f"{s['w']}-{s['l']}-{s['p']}", pl=f"{s['pl']:+.1f}u",
                             m=f"{r['seg_mult']:.2f}"))
        if r.get("forced"):
            facts.append(self.fresh("es_thin", self.PH["thin"], rnd))
        if rnd.random() < 0.4:
            facts.append(self.fresh("quip", self.QUIPS, rnd))
        return f"{self.fresh('intro', self.intros, rnd)} " + " ".join(facts) + f" {self.fresh('outro', self.outros, rnd)}"


class LittleAngry(Persona):
    """The Little Angry Bot: a silly bit (see angry.py). Picks like a little kid, writes in crayon, explains nothing."""
    slug = "angry"
    name = "The Little Angry Bot"
    nickname = "Lil Angry"
    tagline = "Rides a trike. Writes in crayon. Picks whatever he wants and you can't stop him."
    style = ("Five picks a day, 1u each. He picks like a little kid: the colors he likes today, the movie he just saw "
             "(a cowboy movie means the Cowboys), players with a birthday, his lucky number, and bigger is better. "
             "Every pick is written in crayon. His reasoning is \"Poopy head\" or \"Roy Williams\".")
    prior = {"move": 0.0, "rec": 0.0, "dog": 0.0, "home": 0.0, "over": 0.0, "long": 0.0}
    min_picks = max_picks = 5
    table_from = "2026-12-27"   # a seat at the CEO's round table from this meeting on (the user's call, Dec 26)
    crayon = True               # at the table he argues in crayon too (ceo.meeting scribbles his picks)
    lesson_prefix = "I lernd:"

    def _mood_rows(self, rows):
        from . import espnprops
        label = min((r.get("start") or "")[:10] for r in rows) if rows and all(r.get("start") for r in rows) else ""
        m = angry.mood(label)
        for r in rows:
            r["dumb"], r["why_dumb"] = angry.dumb_score(r, m, label, espnprops.BIRTHS)
        return rows

    def evaluate(self, cands, brain):
        """At the table his "chance" on a pick leans on how much he wants it (colors, movies, birthdays), not the math.
        It starts from the market's fair price and he can only puff it up so far, so he can't sell the room a longshot."""
        rows = self._mood_rows(super().evaluate(cands, brain))
        for r in rows:
            fair = r.get("fair") or r.get("implied") or r["prob"]
            r["prob"] = round(min(fair * 1.35, fair + 0.12, 0.9, max(fair * 0.8, fair * (0.9 + 0.08 * r["dumb"]))), 4)
        return rows

    def fit(self, c):
        """He yells loudest for what he loves and barely notices the rest."""
        d = c.get("dumb")
        return 1.0 if d is None else 1.3 if d >= 2.0 else 0.5

    def select(self, cands, brain, recent):
        from datetime import datetime, timezone
        from zoneinfo import ZoneInfo
        from . import espnprops
        label = datetime.now(timezone.utc).astimezone(ZoneInfo("America/New_York")).strftime("%Y-%m-%d")
        if cands and cands[0].get("start"):
            label = min(c["start"] for c in cands)[:10] if all(c.get("start") for c in cands) else label
        m = angry.mood(label)
        rows = self.evaluate([c for c in cands if c["league"] not in self.exclude_leagues], brain)
        for r in rows:
            r["dumb"], r["why_dumb"] = angry.dumb_score(r, m, label, espnprops.BIRTHS)
        rows.sort(key=lambda r: (-r["dumb"], r["pick"]))
        chosen, games = [], set()
        for one_per_game in (True, False):
            for r in rows:
                if len(chosen) >= self.max_picks:
                    break
                if r in chosen or (one_per_game and r["event_id"] in games):
                    continue
                if any(c["event_id"] == r["event_id"] and (c["market"] == r["market"] or c.get("player") and c.get("player") == r.get("player")) for c in chosen):
                    continue
                r["units"], r["forced"] = 1.0, False
                chosen.append(r)
                games.add(r["event_id"])
        for r in chosen:
            seed = f"{r['event_id']}{r['pick']}{label}"
            r["scribble"], r["doodle"] = angry.scribble(r["pick"], seed), angry.doodle(r["why_dumb"])
        return chosen

    def reasoning(self, r, brain, seed):
        return angry.reason(seed)


BOTS = {b.slug: b for b in (JoeyChestnut(), KokGobler(), ChodeCity(), MartyDiamond(), GunninAndGunnin(),
                                         WeLikeBigBoys(), GiveMeMonkey(), IsraeliCEO(), CarteleBot(), LittleAngry())}

from . import voices as _voices      # each bot's bigger vocabulary (voices.py)
_voices.apply(BOTS)
