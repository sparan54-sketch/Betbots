"""Odds math helpers. All prices are American odds (ints) unless named otherwise."""
import math

MIN_ODDS = -175
MAX_ODDS = 1000


def parse_american(s):
    """'+254' -> 254, '-110' -> -110, 'EVEN' -> 100, 'OFF'/None -> None."""
    if s is None:
        return None
    if isinstance(s, (int, float)):
        v = int(round(s))
        return v if abs(v) >= 100 else None
    s = str(s).strip().upper()
    if s in ("EVEN", "EV", "PK"):
        return 100
    try:
        v = int(round(float(s.replace("+", ""))))
    except ValueError:
        return None
    return v if abs(v) >= 100 else None


def parse_line(s):
    """'o53.5' -> 53.5, '+6.5' -> 6.5, 'PK' -> 0.0."""
    if s is None:
        return None
    s = str(s).strip().lower().lstrip("ou")
    if s in ("pk", "even", ""):
        return 0.0
    try:
        return float(s)
    except ValueError:
        return None


def decimal_from_american(a):
    return 1 + (a / 100 if a > 0 else 100 / -a)


def american_from_decimal(d):
    d = float(d)
    if d <= 1:
        return None
    return int(round((d - 1) * 100)) if d >= 2 else int(round(-100 / (d - 1)))


def implied(a):
    return 1 / decimal_from_american(a)


def profit_per_unit(a):
    """Profit on a 1u risk if the bet wins."""
    return decimal_from_american(a) - 1


def no_vig(prices):
    """Fair probabilities for a list of American prices covering every outcome."""
    if not prices or any(p is None for p in prices):
        return None
    raw = [implied(p) for p in prices]
    s = sum(raw)
    return [r / s for r in raw]


def in_range(a, lo=MIN_ODDS, hi=MAX_ODDS):
    """Is a recorded price inside a bot's range? Default -175..+1000; Kok Gobler Bot uses -250..+250 and Gunnin' and
    Gunnin' Bot +250..+2500."""
    return a is not None and lo <= a <= hi and not (-100 < a < 100)


def fmt(a):
    return f"+{a}" if a > 0 else str(a)


def logit(p):
    p = min(max(p, 1e-4), 1 - 1e-4)
    return math.log(p / (1 - p))


def sigmoid(x):
    return 1 / (1 + math.exp(-x))


def odds_bucket(a):
    if a < -175:
        return "heavy fav (-250 to -176)"
    if a <= -150:
        return "big fav (-175 to -150)"
    if a < 0:
        return "fav (-149 to -101)"
    if a < 200:
        return "short dog (+100 to +199)"
    if a < 400:
        return "dog (+200 to +399)"
    if a <= 1000:
        return "longshot (+400 to +1000)"
    return "moonshot (+1001 and up)"
