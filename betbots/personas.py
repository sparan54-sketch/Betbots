"""The two handicappers. Same data, different philosophies, separate memories.

JOEY CHESTNUT - "The Don". Retired (allegedly) from the family business. Market-follower:
  backs the side the sharp money has moved toward, lives on favorites and short prices,
  sizes with a fractional-Kelly stake, and pulls back hard when the bankroll takes a hit.

THE KOK GOBLER - flamboyant, loud, proud underdog hunter. Contrarian: fades steam to buy
  the inflated price on the other side, hunts dogs whose record says they're better than
  the market thinks, and presses when he's hot.
"""
import random

from . import brain as B
from .odds import fmt, profit_per_unit

DISCLAIMER = ("Joey Chestnut Bot and Kok Gobler Bot are fictional bot characters, not real people "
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

    def fit(self, cand):
        return 1.0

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
        # not enough specialty plays: top up to the daily minimum from other sports, ranked after them
        rest = [r for r in rows if r["league"] not in self.focus_leagues]
        extra = self._fill(rest, recent, chosen, target=self.min_picks)
        for r in extra:
            r["fallback"] = True
        return chosen + extra

    def _fill(self, rows, recent, already, capped=True, target=None):
        chosen, games, per_league = [], {r["event_id"] for r in already}, {}
        positive = sum(1 for r in rows if r["score"] > 0)
        if target is None:
            target = max(self.min_picks, min(self.max_picks, positive))
        target -= len(already)
        for strict in ((True, False) if capped else (False,)):  # second pass relaxes league cap if thin
            for r in rows:
                if len(chosen) >= target:
                    break
                if r["event_id"] in games:
                    continue
                if strict and per_league.get(r["league"], 0) >= self.max_per_league:
                    continue
                r["forced"] = r["score"] <= 0
                r["units"] = self.stake(r, r["prob"], r["ev"], r["seg_mult"], recent)
                chosen.append(r)
                games.add(r["event_id"])
                per_league[r["league"]] = per_league.get(r["league"], 0) + 1
        return chosen

    def reasoning(self, r, brain, seed):
        rnd = random.Random(seed)
        book = r.get("book", "DraftKings")
        facts = [f"{book} has {r['pick']} {fmt(r['price'])} ({r['implied']:.1%} implied, {r['fair']:.1%} no-vig)."]
        if r["open_price"] is not None and abs(r["raw_move"]) >= 0.012:
            was = f"{r['open_line']:+g} {fmt(r['open_price'])}" if r["market"] == "SPREAD" else (
                f"{r['open_line']:g} {fmt(r['open_price'])}" if r["market"] == "TOTAL" else fmt(r["open_price"]))
            facts.append(f"Opened {was}; market has shifted {abs(r['raw_move']):.1%} "
                         f"{'toward' if r['raw_move'] > 0 else 'away from'} this side.")
        if abs(r["raw_rec"]) >= 0.02 and r["team"]:
            facts.append(f"Records say {r['team']} is {'under' if r['raw_rec'] > 0 else 'over'}valued by "
                         f"~{abs(r['raw_rec']):.1%}.")
        facts.append(f"My number: {r['prob']:.1%} to cash, EV {r['ev']:+.1%} per unit.")
        mem = [k for k in B.segment_keys(r) if B.seg_stats(brain, k)["n"] >= 3]
        if mem:
            k = max(mem, key=lambda k: abs(B.seg_stats(brain, k)["pl"]))
            s = B.seg_stats(brain, k)
            facts.append(f"Memory: {k.split(': ', 1)[1]} plays are {s['w']}-{s['l']}-{s['p']}, {s['pl']:+.1f}u"
                         f" (sizing x{r['seg_mult']:.2f}).")
        if r.get("forced"):
            facts.append("Thin board: no true edge here; this is the daily-minimum play, kept small.")
        if r.get("fallback"):
            facts.append(f"Fallback play: not enough verified {'/'.join(self.focus_leagues)} plays today, "
                         f"so this one comes from outside the specialty.")
        flavor = self.flavor(r, rnd)
        return f"{rnd.choice(self.intros)} {flavor} " + " ".join(facts) + f" {rnd.choice(self.outros)}"

    def flavor(self, r, rnd):
        return ""


class JoeyChestnut(Persona):
    slug = "joey"
    name = "Joey Chestnut Bot"
    nickname = "The Don"
    tagline = "Former boss of the family. Follows the money, collects on favorites, never chases."
    style = ("Market follower. Free to bet anything from -175 to +1000, but his taste keeps him mostly on "
             "favorites and short prices (about -175 to +150). Backs the side the sharp money moved toward, "
             "stakes by fractional Kelly, and cuts his sizing hard during a drawdown.")
    prior = {"move": 0.55, "rec": 0.25, "dog": -0.10, "home": 0.08, "over": 0.0, "long": -0.30}
    min_picks, max_picks, max_per_league = 5, 7, 3
    exclude_leagues = ("NCAAW",)  # Joey's board is unchanged by Kok's women's-hoops specialty
    lesson_prefix = "Note to the family:"
    intros = ["Listen to me.", "Sit down, I'm only sayin' this once.", "The family's been watchin' this one.",
              "I got a guy who knows a guy.", "Capisce? Here's the play.", "Close the door."]
    outros = ["Fuggedaboutit.", "That's business.", "Tell the boys.", "Nobody leaves the table till it cashes.",
              "We collect Sunday.", "Don't make me come down there."]

    def fit(self, c):
        a = c["price"]
        f = 1.0 if a < 0 else 0.9 if a <= 150 else 0.45 if a <= 300 else 0.12
        return f * {"ML": 1.0, "SPREAD": 1.0, "TOTAL": 0.8}[c["market"]]

    def stake(self, c, prob, ev, mult, recent):
        kelly = max(0.0, ev / profit_per_unit(c["price"]))
        u = (1 + kelly * 9) * mult ** 0.5
        if c.get("forced"):
            u = 1
        if sum(p["pl"] for p in recent[-15:]) < -6:
            u = min(u, 2)  # drawdown: the family lays low
        return max(1.0, min(3.0, round(u * 2) / 2))

    def flavor(self, r, rnd):
        if r["features"]["move"] >= 0.3:
            return rnd.choice(["The smart money already came through. We follow the money, we don't fight it.",
                               "Somebody important moved this number. I respect that."])
        if r["price"] < 0:
            return rnd.choice(["We don't chase longshots. We collect.", "Boring wins pay for the house."])
        return rnd.choice(["Every now and then the dog gets a seat at the table.",
                           "A short price on the right side. That's an offer I can't refuse."])


class KokGobler(Persona):
    slug = "kok"
    name = "Kok Gobler Bot"
    nickname = "Mother"
    tagline = "Loud, proud, and allergic to chalk. Women's college hoops specialist who hunts underdogs and fades the herd."
    style = ("Women's college basketball specialist. Bets only NCAAW, and falls back to other sports only when "
             "there aren't 5 verified NCAAW plays that day. Contrarian dog hunter: free to bet anything from "
             "-175 to +1000, usually lands on +150 to +350 underdogs, fades steam to buy the inflated price, "
             "looks for dogs whose record beats the market's view, and presses the bet on a heater.")
    focus_leagues = ("NCAAW",)
    prior = {"move": -0.45, "rec": 0.50, "dog": 0.12, "home": -0.04, "over": 0.08, "long": 0.10}
    min_picks, max_picks, max_per_league = 5, 7, 4
    lesson_prefix = "Dear diary:"
    intros = ["Okay, gather 'round, darlings.", "Hunty, listen.", "Mother has spoken.", "Sweetie, I have NOTES.",
              "Grab your fan, it's getting hot.", "Pour the rosé, here's the tea."]
    outros = ["Slay or lay, babe.", "Put it on my tab.", "Serve.", "And that's on period.",
              "Don't be jealous when it hits.", "Kisses."]

    def fit(self, c):
        a = c["price"]
        f = 0.35 if a < 0 else 0.9 if a < 150 else 1.2 if a <= 350 else 0.85 if a <= 500 else 0.6
        return f * {"ML": 1.1, "SPREAD": 0.85, "TOTAL": 1.0}[c["market"]]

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
        if r["features"]["move"] <= -0.3:
            return rnd.choice(["The herd stampeded the other way and left this price on the clearance rack. I'm shopping.",
                               "Everyone piled on the other side. Cute. I'll take the discount."])
        if r["market"] == "TOTAL" and r["side"] == "over":
            return "I like my games like my brunches: high scoring and over the limit."
        if r["price"] > 0:
            return rnd.choice(["Everybody's fawning over the favorite. I'm here for the underdog with something to prove.",
                               "Underdog energy is my whole personality."])
        return "Fine, a favorite. Even Mother needs a sensible shoe now and then."


BOTS = {b.slug: b for b in (JoeyChestnut(), KokGobler())}
