"""El Chapo de Whíte Gauncho Bot, the bot of the Cervesa de Mesa Cartele tab (from Dec 21, 2026). He only speaks Spanish.

His board:
  - Soccer first, and only the top league of six countries: Liga MX (Mexico), MLS (USA), Premier League (England),
    Ligue 1 (France), Bundesliga (Germany) and Serie A (Italy). No other soccer.
  - NBA next: spreads, moneylines and player props (points, rebounds, assists; priced on The Odds API like Joey's).
  - Also college football and men's college basketball; hockey (NHL) only now and then: never more than one a day,
    and only when it clearly beats the rest of his board.
  - Every other league is off his board.
  - Prices -150 to +400. Five picks a day and exactly 10u a day across them: each pick gets his own stake first
    (1u-3u by edge), then the card is scaled to 10u in half-unit pieces (0.5u minimum).
  - The general board rules hold: verified lines only, max 3 picks per league, one pick per game, equal cards,
    graded from ESPN, and his brain learns from every graded pick.
Everything he writes (his write-ups, his posts, his lessons, his tab) is in Spanish.
"""
SOCCER = ("LIGAMX", "MLS", "EPL", "LIGUE1", "BUNDESLIGA", "SERIEA")
LEAGUES = SOCCER + ("NBA", "NCAAF", "NCAAB", "NHL")
ONLY_HIS = {"LIGAMX"}            # leagues added for him alone: the other bots' boards don't change
DAILY_UNITS, STEP, FLOOR = 10.0, 0.5, 0.5
PROP_BUDGET = 6                  # most Odds API credits his NBA prop reads spend in a day
MAX_NHL = 1

LEAGUE_ES = {"LIGAMX": "Liga MX", "MLS": "MLS", "EPL": "Premier League", "LIGUE1": "Ligue 1",
             "BUNDESLIGA": "Bundesliga", "SERIEA": "Serie A", "NBA": "NBA",
             "NCAAF": "Fútbol americano universitario", "NCAAB": "Básquet universitario", "NHL": "NHL"}
STAT_ES = {"points": "puntos", "rebounds": "rebotes", "assists": "asistencias", "shots": "tiros a gol"}
MARKET_ES = {"ML": "a ganar", "SPREAD": "hándicap", "TOTAL": "total", "PROP": "prop de jugador"}
RESULT_ES = {"win": "ganada", "loss": "perdida", "push": "empate", "void": "anulada"}


def allowed(c):
    return c.get("league") in LEAGUES and (c.get("market") != "PROP" or c.get("league") == "NBA")


def pick_es(r):
    """The pick, in Spanish."""
    m, side, line = r.get("market"), r.get("side"), r.get("line")
    if m == "PROP":
        stat = STAT_ES.get((r.get("prop") or {}).get("label"), (r.get("prop") or {}).get("label", ""))
        return f"{r['player']}: {'más' if side == 'over' else 'menos'} de {line:g} {stat}"
    if m == "TOTAL":
        return f"{'Más' if side == 'over' else 'Menos'} de {line:g} goles" if r.get("league") in SOCCER else \
            f"{'Más' if side == 'over' else 'Menos'} de {line:g} puntos"
    if side == "draw":
        return "Empate"
    if m == "ML":
        return f"{r['team']} a ganar"
    return f"{r['team']} {line:+g}"


def ten_units(card, total=DAILY_UNITS):
    """Exactly `total` units across the card: his own stakes, scaled, in STEP pieces (never under FLOOR).
    Rounding leftovers go to the picks that lost the most to rounding, so the total is exact."""
    if not card:
        return card
    steps, floor = round(total / STEP), round(FLOOR / STEP)
    if floor * len(card) > steps:
        floor = 0
    w = [max(float(p.get("units") or 1.0), 0.01) for p in card]
    raw = [x / sum(w) * steps for x in w]
    got = [max(floor, int(r)) for r in raw]
    order = sorted(range(len(card)), key=lambda i: raw[i] - got[i], reverse=True)
    i = 0
    while sum(got) < steps:
        got[order[i % len(order)]] += 1
        i += 1
    while sum(got) > steps:
        j = max((k for k in range(len(got)) if got[k] > max(floor, 1)), key=lambda k: got[k] - raw[k])
        got[j] -= 1
    return [dict(p, units=g * STEP) for p, g in zip(card, got)]


def bucket_es(v):
    return ("favoritos" if "fav" in v else "perros cortos" if "short dog" in v else "perros" if v.startswith("dog")
            else "momios largos")


def segment_es(key):
    """A memory segment ("League: NBA", "Market: ML", "Odds: fav (...)", ...) in Spanish."""
    k, _, v = key.partition(": ")
    if k == "League":
        return f"apuestas de {LEAGUE_ES.get(v, v)}"
    if k == "Market":
        return "props de jugador" if v == "player props" else f"apuestas de {MARKET_ES[v]}" if v in MARKET_ES \
            else "este tipo de apuesta"
    if k == "Prop":
        lg, _, stat = v.partition(" ")
        return f"props de {STAT_ES.get(stat, stat)} en la {LEAGUE_ES.get(lg, lg)}"
    if k in ("Odds", "Prop odds"):
        return bucket_es(v)
    if k == "Signal":
        return {"steam (line moved our way)": "líneas que se movieron a favor",
                "fade (line moved against)": "líneas que se movieron en contra",
                "record edge": "ventaja por récord"}.get(v, "jugadas sin señal fuerte")
    return "este tipo de apuesta"


def lesson_es(g, names_moved, worst, best):
    """His lesson line after a grading, in Spanish."""
    w = sum(p["result"] == "win" for p in g)
    l = sum(p["result"] == "loss" for p in g)
    pl = sum(p["pl"] for p in g)
    parts = [f"Calificadas {len(g)}: {w}-{l}-{len(g) - w - l}, {pl:+.2f}u."]
    if names_moved:
        name, old, new = names_moved
        parts.append(f"Ahora confío {'más' if new > old else 'menos'} en {name} (peso {old:+.3f} -> {new:+.3f}).")
    if worst and worst[0] < -2:
        s = worst[2]
        parts.append(f"Zona fría: {segment_es(worst[1])} ({s['w']}-{s['l']}, {s['pl']:+.1f}u). Le bajo al tamaño.")
    if best and best[0] > 2:
        s = best[2]
        parts.append(f"Zona caliente: {segment_es(best[1])} ({s['w']}-{s['l']}, {s['pl']:+.1f}u). Le subo.")
    return " ".join(parts)


FEATURES_ES = {"move": "el movimiento de la línea", "rec": "los récords de los equipos", "dog": "los perros",
               "home": "los locales", "over": "los altas", "long": "los momios largos"}
