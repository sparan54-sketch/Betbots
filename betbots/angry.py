"""The Little Angry Bot: a silly bit. Five picks a day, 1u each, chosen like a little kid would: the colors he likes
today, the movie he just saw (a cowboy movie means Cowboys and Broncos), players whose birthday is today or this
month, his lucky number, and bigger is better. His brain still grades and learns like every bot's, but he ignores it.

Every pick is written in crayon with terrible spelling and punctuation (`scribble`); the real bet stays in `pick`, so
grading never guesses. His reasoning, whatever the pick, is only ever "Poopy head" or "Roy Williams"."""
import random
import re

REASONS = ("Poopy head", "Roy Williams")
CARD = 5

COLORS = ("red", "blue", "green", "orange", "purple", "yellow", "black", "silver")
# mascot word -> its colors, as a kid would name them
TEAM_COLORS = {
    "Hawks": "red", "Celtics": "green", "Nets": "black", "Hornets": "purple", "Bulls": "red", "Cavaliers": "red",
    "Mavericks": "blue", "Nuggets": "yellow", "Pistons": "blue", "Warriors": "yellow", "Rockets": "red",
    "Pacers": "yellow", "Clippers": "blue", "Lakers": "purple", "Grizzlies": "blue", "Heat": "red", "Bucks": "green",
    "Timberwolves": "green", "Pelicans": "blue", "Knicks": "orange", "Thunder": "orange", "Magic": "blue",
    "76ers": "red", "Suns": "orange", "Trail Blazers": "red", "Kings": "purple", "Spurs": "silver", "Raptors": "red",
    "Jazz": "purple", "Wizards": "red",
    "Cardinals": "red", "Falcons": "red", "Ravens": "purple", "Bills": "blue", "Panthers": "blue", "Bears": "orange",
    "Bengals": "orange", "Browns": "orange", "Cowboys": "silver", "Broncos": "orange", "Lions": "blue",
    "Packers": "green", "Texans": "red", "Colts": "blue", "Jaguars": "black", "Chiefs": "red", "Raiders": "black",
    "Chargers": "yellow", "Rams": "yellow", "Dolphins": "orange", "Vikings": "purple", "Patriots": "silver",
    "Saints": "yellow", "Giants": "blue", "Jets": "green", "Eagles": "green", "Steelers": "yellow", "49ers": "red",
    "Seahawks": "green", "Buccaneers": "red", "Titans": "blue", "Commanders": "red",
    "Bruins": "yellow", "Sabres": "blue", "Red Wings": "red", "Blackhawks": "red", "Blue Jackets": "blue",
    "Ducks": "orange", "Flyers": "orange", "Penguins": "yellow", "Sharks": "blue", "Stars": "green",
    "Maple Leafs": "blue", "Golden Knights": "yellow", "Devils": "red", "Canadiens": "red", "Avalanche": "purple",
    "Wild": "green", "Predators": "yellow", "Oilers": "orange", "Flames": "red", "Canucks": "blue", "Kraken": "blue",
}
MOVIES = {
    "a cowboy movie": ("Cowboys", "Cowboy", "Rangers", "Broncos", "Mustangs", "Texans", "Wranglers", "Outlaws"),
    "a giant movie": ("Giants", "Titans", "Mammoth", "Colossus", "Big"),
    "a pirate movie": ("Buccaneers", "Pirates", "Raiders", "Corsairs"),
    "a dinosaur movie": ("Raptors", "Predators"),
    "a space movie": ("Rockets", "Jets", "Astros", "Suns", "Stars", "Comets", "Sun Devils", "Lightning"),
    "a bear movie": ("Bears", "Grizzlies", "Bruins", "Bearcats", "Bearkats"),
    "a bird movie": ("Eagles", "Hawks", "Falcons", "Cardinals", "Ravens", "Seahawks", "Pelicans", "Ducks", "Penguins",
                     "Owls", "Blue Jays", "Orioles", "Ospreys"),
    "a puppy movie": ("Huskies", "Bulldogs", "Terriers", "Wolves", "Timberwolves", "Coyotes", "Wolfpack", "Salukis"),
    "a shark movie": ("Sharks", "Dolphins", "Marlins", "Kraken"),
}
DOODLE = {"color": "🖍️", "movie": {"a cowboy movie": "🤠", "a giant movie": "🦶", "a pirate movie": "🏴‍☠️",
                                    "a dinosaur movie": "🦖", "a space movie": "🚀", "a bear movie": "🐻",
                                    "a bird movie": "🐦", "a puppy movie": "🐶", "a shark movie": "🦈"},
          "birthday": "🎂", "lucky": "🍀", "big": "💪", "whatever": "💩"}


def mood(label):
    """What he's into today: two colors, the movie he just watched, his lucky number. Same all day."""
    rnd = random.Random("angry-mood" + label)
    return {"colors": rnd.sample(COLORS, 2), "movie": rnd.choice(sorted(MOVIES)), "lucky": rnd.choice("1234567789"),
            "big": rnd.random() < 0.5}


def _team_word(team):
    t = team or ""
    return next((w for w in sorted(TEAM_COLORS, key=len, reverse=True) if t.endswith(w)), None)


def dumb_score(c, m, label, births=None):
    """How much he wants a pick, and what made him want it (his doodle)."""
    births = births or {}
    rnd = random.Random("angry" + label + str(c.get("event_id")) + str(c.get("pick")))
    score, why = rnd.random() * 0.8, "whatever"       # mostly he just likes it
    team = c.get("team") or ""
    word = _team_word(team)
    color = TEAM_COLORS.get(word) if word else next((x for x in COLORS if x in team.lower()), None)
    if color in m["colors"]:
        score, why = score + 2.0, "color"
    if any(w in team for w in MOVIES[m["movie"]]):
        score, why = score + 2.5, "movie:" + m["movie"]
    b = births.get(c.get("player") or "")
    if b:
        if b[5:] == label[5:]:
            score, why = score + 4.0, "birthday"
        elif b[5:7] == label[5:7]:
            score, why = score + 2.2, "birthday"
    if m["lucky"] in f"{c.get('line') or ''}{c.get('price')}":
        score += 0.9
        why = "lucky" if why == "whatever" else why
    if m["big"] and c.get("side") == "over":
        score += 0.7
        why = "big" if why == "whatever" else why
    return score, why


def doodle(why):
    if why.startswith("movie:"):
        return DOODLE["movie"].get(why[6:], "🎬")
    return DOODLE.get(why, "💩")


SWAPS = [("Philadelphia", "filly"), ("Los Angeles", "los anjelis"), ("San Antonio", "san antonyo"),
         ("Minnesota", "minasota"), ("Oklahoma City", "oklahomo citty"), ("Golden State", "goldin stait"),
         ("New York", "noo york"), ("Denver", "denvur"), ("Boston", "bostin"), ("Chicago", "shicago"),
         ("anytime touchdown", "tuchdown"), ("touchdown", "tuchdown"), ("rebounds", "reebowns"), ("points", "poynts"),
         ("assists", "asists"), ("threes", "3 pointurs"), ("passing yards", "throwy yards"),
         ("rushing yards", "runny yards"), ("receiving yards", "katchy yards"), (" ML", " 2 win"),
         ("Over", "ovur"), ("Under", "undur"), ("tion", "shun"), ("ph", "f"), ("ck", "k"), ("ers", "urz"),
         ("ies", "eez"), ("ea", "ee"), ("ou", "ow"), ("y ", "ie "), ("qu", "kw")]


def scribble(text, seed):
    """The pick in crayon: misspelled, wobbly caps, bad punctuation. The numbers stay put so it's still the bet."""
    rnd = random.Random("crayon" + seed)
    s = text
    for a, b in SWAPS:
        if a in s and rnd.random() < 0.85:
            s = s.replace(a, b)
    words = []
    for w in s.split(" "):
        if re.search(r"\d", w):
            words.append(w.replace(".", "," if rnd.random() < 0.4 else "."))
            continue
        if len(w) > 4 and rnd.random() < 0.35:       # a doubled letter dropped, or two letters swapped
            m = re.search(r"(\w)\1", w)
            if m:
                w = w[:m.start()] + w[m.start() + 1:]
            else:
                i = rnd.randrange(1, len(w) - 2)
                w = w[:i] + w[i + 1] + w[i] + w[i + 2:]
        w = w.lower()
        if rnd.random() < 0.18:
            w = w.upper()
        elif rnd.random() < 0.2:
            w = w.capitalize()
        words.append(w)
    s = " ".join(words)
    s = s.replace(" ,", ",")
    if rnd.random() < 0.4:
        i = s.find(" ", rnd.randrange(max(1, len(s) // 2)))
        if i > 0:
            s = s[:i] + rnd.choice([",", ",,", "."]) + s[i:]
    return s + rnd.choice(["!!!", "!!1", "!?!", "??", "!!!!!", ".", " !!", "!!.", ""])


def reason(seed):
    return random.Random("why" + seed).choice(REASONS)
