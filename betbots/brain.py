"""Each bot's memory: learned feature weights + per-segment track record + written lessons.

Learning has two layers:
1. Feature weights (online logistic regression). Every graded pick nudges the weights toward
   the signals that actually won, with a pull back toward the bot's personality prior so it
   doesn't forget who it is after one bad night.
2. Segment memory. Results are bucketed by league, market, odds range and signal. Segments that
   bleed units get sized down and picked less; segments that print get leaned into.
"""
import math

from .features import FEATURES
from .odds import decimal_from_american, logit, sigmoid

LR = 0.06
L2 = 0.02
SEG_PRIOR_RISK = 12.0  # units of "imaginary flat history" each segment starts with


def new_brain(prior):
    return {
        "prior": dict(prior),
        "weights": dict(prior),
        "segments": {},
        "lessons": [],
        "graded": 0,
        "weight_history": [],
    }


MAX_SHIFT = 0.30  # most a bot may disagree with the market, in log-odds (~7% near a coin flip)


def model_prob(brain, cand):
    """Market's no-vig probability, nudged by the bot's learned opinion (bounded: the market is smart)."""
    # each bot weighs only the signals in its own brain (older picks may lack newer signals: they count as 0)
    shift = sum(w * cand["features"].get(k, 0.0) for k, w in brain["weights"].items())
    return sigmoid(logit(cand["fair"]) + MAX_SHIFT * math.tanh(shift / MAX_SHIFT))


def ev(prob, price):
    return prob * (decimal_from_american(price) - 1) - (1 - prob)


def signal_of(cand):
    f = cand["features"]
    if f["move"] >= 0.3:
        return "steam (line moved our way)"
    if f["move"] <= -0.3:
        return "fade (line moved against)"
    if f["rec"] >= 0.25:
        return "form edge (bo3.gg)" if cand.get("league") == "CS2" else "record edge"
    return "no strong signal"


PLAY_TAGS = {"philly scummer": "Philly Scummer", "kok fade": "Kok Fade", "public fade": "Public Fade",
             "home dog": "Home Dog", "high noon": "High Noon (+500 or longer)"}
BIG_PLAYS = {"philly grad": "Philly grad", "russian": "Russian hockey", "first basket": "First basket",
             "heaviest": "Heaviest player", "lightest": "Lightest on team"}


def segment_keys(cand):
    if cand.get("market") == "H2H":  # Marty's daily Joey-vs-Kok call is its own category
        who = {"joey": "Joey", "kok": "Kok"}.get(cand.get("side"), cand.get("side"))
        return ["Market: Joey vs Kok", f"Matchup: backed {who}"]
    if cand.get("bigboy"):  # We Like Big Boys Bot: memory by play (Philly grad, Russian, heaviest player, big side)
        play = BIG_PLAYS.get(cand.get("tag")) or ("Big side" if cand.get("big_side") else
                                                  "Heaviest player" if cand.get("heaviest") else "Big boy prop")
        if cand.get("market") != "PROP":
            return [f"Play: {play}", f"League: {cand['league']}", f"Market: {cand['market']}", f"Odds: {cand['bucket']}"]
        return [f"Play: {play}", f"Prop: {cand['league']} {(cand.get('prop') or {}).get('label', 'prop')}",
                f"Prop side: {'Over' if cand['side'] == 'over' else 'Under'}", f"Prop odds: {cand['bucket']}"]
    if cand.get("monkey"):  # Give Me Monkey Bot: memory by sport, market, price, the Lock and rest (back-to-backs)
        r = (cand.get("b2b") or {}).get("rest", 0)
        rest = ("backed rested team vs a back-to-back" if r > 0 else "backed the back-to-back team" if r < 0 else
                "back-to-back game" if cand.get("b2b") else "no back-to-back")
        keys = [f"League: {cand['league']}", f"Market: {cand['market']}", f"Odds: {cand['bucket']}", f"Rest: {rest}"]
        return (["Play: The Lock"] if cand.get("tag") == "lock" else []) + keys
    if cand.get("tag") in PLAY_TAGS:  # Chode City Bot's special plays get their own memory
        return [f"Play: {PLAY_TAGS[cand['tag']]}", f"League: {cand['league']}", f"Market: {cand['market']}",
                f"Odds: {cand['bucket']}"]
    if cand.get("market") == "SHOTS":  # Kok's NHL shots props: their own memory, apart from NCAAW
        return ["Market: NHL player shots", f"NHL shots: {'Over' if cand['side'] == 'over' else 'Under'}",
                f"NHL shots odds: {cand['bucket']}"]
    if cand.get("market") == "PROP" and cand.get("taco"):  # Joey's Taco Tuesday special
        return ["Market: player props", "Play: Taco Tuesday", f"Prop odds: {cand['bucket']}"]
    if cand.get("market") == "PROP":  # Joey's player prop of the day: its own memory
        return ["Market: player props", f"Prop: {cand['league']} {(cand.get('prop') or {}).get('label', 'prop')}",
                f"Prop odds: {cand['bucket']}"]
    if cand.get("league") == "CS2":
        return [
            "League: CS2",
            f"Market: {cand.get('market_label') or cand['market']}",
            f"Odds: {cand['bucket']}",
            f"Signal: {cand.get('signal') or signal_of(cand)}",
        ]
    return [
        f"League: {cand['league']}",
        f"Market: {cand['market']}",
        f"Odds: {cand['bucket']}",
        f"Signal: {cand.get('signal') or signal_of(cand)}",
    ]


def seg_stats(brain, key):
    return brain["segments"].get(key) or {"n": 0, "w": 0, "l": 0, "p": 0, "risked": 0.0, "pl": 0.0}


def seg_factor(s):
    """Sizing/ranking multiplier one segment contributes (shrunk ROI, capped)."""
    roi = s["pl"] / (s["risked"] + SEG_PRIOR_RISK)
    return math.exp(max(-0.5, min(0.35, roi * 1.6)))


def seg_multiplier(brain, cand):
    """Product of shrunk-ROI multipliers over the candidate's segments (0.35 .. 1.6)."""
    m = 1.0
    for k in segment_keys(cand):
        s = seg_stats(brain, k)
        roi = s["pl"] / (s["risked"] + SEG_PRIOR_RISK)
        m *= math.exp(max(-0.5, min(0.35, roi * 1.6)))
    return max(0.35, min(1.6, m))


def best_and_worst(brain, min_n=4):
    rows = []
    for k, s in brain["segments"].items():
        if s["n"] >= min_n:
            rows.append((s["pl"], k, s))
    rows.sort()
    return rows[-1] if rows else None, rows[0] if rows else None


def learn(brain, pick):
    """Update memory from one graded pick. Returns nothing; mutates brain."""
    res = pick["result"]
    if res not in ("win", "loss", "push"):
        return
    for k in pick["segments"]:
        s = brain["segments"].setdefault(k, {"n": 0, "w": 0, "l": 0, "p": 0, "risked": 0.0, "pl": 0.0})
        s["n"] += 1
        s[{"win": "w", "loss": "l", "push": "p"}[res]] += 1
        s["risked"] = round(s["risked"] + pick["units"], 3)
        s["pl"] = round(s["pl"] + pick["pl"], 3)
    if res == "push" or pick.get("market") in ("H2H", "SHOTS") or (pick.get("market") == "PROP" and not pick.get("bigboy")):
        # the matchup call carries no betting features, and Kok's NHL shots props learn only in their own
        # memory segments, so they never move the weights he uses for women's college basketball (Joey's player
        # prop of the day likewise learns only in its own segments). We Like Big Boys Bot is a props bot, so his props
        # do train his weights: how much size, the Philly grads and the Russians are worth to him.
        return
    y = 1.0 if res == "win" else 0.0
    p = model_prob(brain, pick)
    for k in list(brain["weights"]):
        x = pick["features"].get(k, 0.0)
        grad = (y - p) * x - L2 * (brain["weights"][k] - brain["prior"][k])
        brain["weights"][k] = round(brain["weights"][k] + LR * grad, 5)
    brain["graded"] += 1


def add_lesson(brain, date, text, keep=60, items=None):
    entry = {"date": date, "text": text}
    if items:
        entry["items"] = items
    brain["lessons"].insert(0, entry)
    del brain["lessons"][keep:]


def snapshot_weights(brain, date, keep=400):
    h = brain["weight_history"]
    if h and h[-1]["date"] == date:
        h[-1]["w"] = dict(brain["weights"])
    else:
        h.append({"date": date, "w": dict(brain["weights"])})
    del h[:-keep]
