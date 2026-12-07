"""Turn a game's markets into candidate bets with the features both bots reason over."""
import math

from .espn import POINT_VALUE, win_pct
from .odds import MAX_ODDS, MIN_ODDS, implied, in_range, no_vig, odds_bucket

FEATURES = ["move", "rec", "dog", "home", "over", "long"]
# "sharp" (money % vs ticket %, reverse line movement) is filled in from Action Network's public betting data
# after pricing; only bots whose prior includes it (Chode City Bot) weigh it.
GROUPS = {"ML": ["home", "away", "draw"], "SPREAD": ["home", "away"], "TOTAL": ["over", "under"]}


def _clamp(x, lo, hi):
    return max(lo, min(hi, x))


def _log5(pa, pb):
    d = pa * (1 - pb) + pb * (1 - pa)
    return 0.5 if d == 0 else pa * (1 - pb) / d


def record_prob(game, side):
    """Team-strength win probability from records (shrunk), with venue blend + home edge."""
    me, opp = game[side], game["away" if side == "home" else "home"]
    pa, ga = win_pct(me.get("record"))
    pb, gb = win_pct(opp.get("record"))
    if ga < 3 or gb < 3:
        return None
    va, _ = win_pct(me.get("home_record" if side == "home" else "road_record"), 6)
    vb, _ = win_pct(opp.get("road_record" if side == "home" else "home_record"), 6)
    pa, pb = 0.7 * pa + 0.3 * va, 0.7 * pb + 0.3 * vb
    p = _log5(pa, pb)
    lg = math.log(p / (1 - p)) + (0.12 if side == "home" else -0.12)
    return 1 / (1 + math.exp(-lg))


def candidates(game, lo=MIN_ODDS, hi=MAX_ODDS):
    mk = game.get("markets") or {}
    fam = game["family"]
    pv_spread, pv_total = POINT_VALUE.get(fam, (0.03, 0.01))
    ml_sides = [s for s in GROUPS["ML"] if ("ML", s) in mk]
    ml_fair = dict(zip(ml_sides, no_vig([mk[("ML", s)]["price"] for s in ml_sides]) or [])) if len(ml_sides) >= 2 else {}
    out = []
    for market, sides in GROUPS.items():
        present = [s for s in sides if (market, s) in mk]
        if len(present) < 2 or (market == "ML" and "draw" in sides and fam == "soccer" and "draw" not in present):
            continue
        fair = no_vig([mk[(market, s)]["price"] for s in present])
        opens = [mk[(market, s)]["open_price"] for s in present]
        open_fair = no_vig(opens) if all(o is not None for o in opens) else None
        for i, side in enumerate(present):
            q = mk[(market, side)]
            price = q["price"]
            if not in_range(price, lo, hi):
                continue
            # line movement, expressed as win-probability shift toward this side
            move = 0.0
            if market in ("SPREAD", "TOTAL") and q["open_line"] is not None and q["line"] != q["open_line"]:
                if market == "SPREAD":
                    move = (q["open_line"] - q["line"]) * pv_spread
                else:
                    move = (q["line"] - q["open_line"]) * pv_total * (1 if side == "over" else -1)
            elif open_fair:
                move = fair[i] - open_fair[i]
            # record-based edge vs the market's view of the same team
            rec = 0.0
            if side in ("home", "away") and ml_fair:
                pr = record_prob(game, side)
                if pr is not None:
                    two_way = ml_fair[side] / (ml_fair.get("home", 0) + ml_fair.get("away", 0))
                    rec = (pr - two_way) * (1.0 if market == "ML" else 0.6) * (0.7 if fam == "soccer" else 1.0)
            if market == "TOTAL":
                pick = f"{'Over' if side == 'over' else 'Under'} {q['line']:g}"
                team = None
            elif side == "draw":
                pick, team = "Draw", None
            else:
                team = game[side]["name"]
                pick = f"{team} ML" if market == "ML" else f"{team} {q['line']:+g}"
            f = {
                "move": _clamp(move * 10, -2, 2),
                "rec": _clamp(rec * 5, -2, 2),
                "dog": 1.0 if price > 0 else 0.0,
                "home": 1.0 if (side == "home" and market != "TOTAL") else (-1.0 if side == "away" else 0.0),
                "over": 1.0 if side == "over" else (-1.0 if side == "under" else 0.0),
                "long": 1.0 if price >= 300 else 0.0,
                "sharp": 0.0,
            }
            out.append({
                "event_id": game["event_id"], "source": game["source"], "league": game["league"],
                "league_name": game["league_name"], "start": game["start"],
                "matchup": f"{game['away']['name']} @ {game['home']['name']}",
                "market": market, "side": side, "team": team, "pick": pick,
                "line": q["line"], "open_line": q["open_line"],
                "price": price, "open_price": q["open_price"],
                "implied": round(implied(price), 4), "fair": round(fair[i], 4),
                "raw_move": round(move, 4), "raw_rec": round(rec, 4),
                "bucket": odds_bucket(price), "features": f,
            })
    return out
