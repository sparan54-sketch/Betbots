"""The people at the Round Table: who's proud, who's convincing, who can't stand whom, and what they say.

Temperament (used by ceo.meeting):
- pride: how much of its own opening view a bot keeps in every step of the debate (the rest it takes from the bots it
  listens to). Proud bots barely move. A bot is prouder still about a pick it posted itself (OWN_PRIDE) and after one
  of its own picks has been voted off (WOUNDED).
- clout: how hard a bot's view pulls on the others. The former boss and the loud one carry the room; a bot that's hot
  lately (FORM: its units over the last week) talks louder, one that's cold gets talked over.
- rivals: pairs that don't listen to each other. A rival's view is left out of what a bot hears, and the further apart
  they are the further the bot digs in the other way (BACKLASH, scaled by the heat of the rivalry).
"""
import random
import re

TEMPER = {
    "joey":    {"pride": 0.60, "clout": 1.35},   # used to run the family; people listen
    "kok":     {"pride": 0.70, "clout": 1.25},   # loud and proud
    "chode":   {"pride": 0.45, "clout": 0.95},   # will follow the sharps off the couch
    "gunnin":  {"pride": 0.65, "clout": 0.80},   # set in his ways, rambles
    "bigboys": {"pride": 0.40, "clout": 0.90},   # easygoing, gets pushed around the ring
    "monkey":  {"pride": 0.55, "clout": 1.05},   # the badge buys some respect
    "marty":   {"pride": 0.50, "clout": 1.00},
    "cartel":  {"pride": 0.70, "clout": 1.10},   # El Patrón de la Mesa: proud, and the room listens when he talks
    "angry":   {"pride": 0.85, "clout": 0.45},   # Lil Angry: won't budge an inch, and nobody listens to him
}
DEFAULT = {"pride": 0.50, "clout": 1.00}

RIVALS = {
    frozenset(("chode", "kok")): 0.35,      # Chode's whole system is fading Kok
    frozenset(("joey", "kok")): 0.25,       # the Joey-vs-Kok feud
    frozenset(("joey", "gunnin")): 0.20,    # chalk collector vs the long-shot cowboy
    frozenset(("monkey", "gunnin")): 0.15,  # the mall cop keeps writing up the boot-shiner
    frozenset(("cartel", "joey")): 0.20,    # two bosses, one table
    frozenset(("angry", "kok")): 0.25,      # the two loudest at the table can't stand each other
}


def temper(slug):
    return TEMPER.get(slug, DEFAULT)


def heat(a, b):
    return RIVALS.get(frozenset((a, b)), 0.0)


def form_mult(units):
    """A hot week makes a bot louder, a cold one quieter."""
    return max(0.7, min(1.4, 1 + units / 25))


# What they say. {pick} {price} {pct} {who}
LINES = {
    "joey": {
        "pitch": ["Listen to me. {pick}, {price}. I got it at {pct}. The money's already movin', so we move with it.",
                  "{pick}. {pct} by my count. That's not a bet, that's a collection.",
                  "Close the door. {pick} at {price}. {pct}. Kiss the ring and sign it."],
        "clash": ["{who}, with respect, your {pick} is a bum. I wouldn't lend it a dime.",
                  "{who}, I ran this table before you had a phone. {pick}? Fuggedaboutit."],
        "retort": ["Talk to me when you've collected somethin', {who}.", "{who}, you're out of line. Sit down."],
        "convinced": ["Alright, alright. {who} talked me into {pick}. It's business.",
                      "Fine. {who} makes a good case on {pick}. Don't get used to it."],
        "dropped": ["{who}'s right, {pick} is light. I'm out. Not personal.",
                    "I been thinkin'. {who} has a point. {pick}, I pass."],
        "spite_in": ["{who} hates {pick}? Then I'm in. Out of principle.",
                     "If {who} wants {pick} gone, that's the best reason I've heard to keep it."],
        "spite_out": ["{who} loves {pick}. That's all I need to hear. I'm out.",
                      "{who} is pushin' {pick} too hard. Somethin' smells. I pass."],
        "dig": ["I put {pick} on my card and it stays on my card. Nobody tells me what to do.",
                "You can all look at me like that. {pick} stays."],
        "sulk": ["You cut my {pick}, {who}? I'll remember this.", "{who}. My {pick}. We're gonna have a talk."],
        "grudge": ["{who} cut my pick, so {who}'s {pick} goes too. That's how the family works.",
                   "{pick}? That's {who}'s. Gone. Nothin' personal."],
    },
    "kok": {
        "pitch": ["Darlings. {pick}, {price}. I have it at {pct} and I am NEVER wrong about a dog.",
                  "Sweetie, {pick} is the tea. {pct}. Write it down.",
                  "Grab your fans. {pick} at {price}, {pct}, and I already picked the outfit for the celebration."],
        "clash": ["{who}, babe, {pick}? That's the most basic thing I've ever heard.",
                  "Oh {who}, honey, no. {pick} is chalk in a cheap outfit."],
        "retort": ["{who}, sweetie, nobody asked.", "{who}, I'm sorry, was that a take or a cry for help?"],
        "convinced": ["Ugh. Fine. {who} has a point about {pick}. Don't let it go to your head.",
                      "Okay {who}, I see you. {pick}, I'm in. Once."],
        "dropped": ["{who} ruined {pick} for me. I'm out, and I'm not happy about it.",
                    "Fine, {who}, {pick} is giving nothing. Dropped."],
        "spite_in": ["{who} hates {pick}? Then it's mine now, sweetie.",
                     "Oh, {who} wants {pick} gone? Now I love it."],
        "spite_out": ["{who} is in love with {pick}, so obviously I'm out.",
                      "If {who} likes {pick}, it's tacky. Pass."],
        "dig": ["My {pick} stays. I don't care what the table says, I've seen the film.",
                "Say what you want about {pick}. I'll be gracious when it hits."],
        "sulk": ["You voted off my {pick}? {who}, I will be bringing this up at Thanksgiving.",
                 "{who} came for my {pick}. Noted. In ink."],
        "grudge": ["{who} came for my pick, so I'm coming for {pick}. Kisses.",
                   "{pick} belongs to {who}, and {who} has been very rude today. Bye."],
    },
    "chode": {
        "pitch": ["*cracks a beer* {pick}, {price}. Sharps are on it. {pct}. Done.",
                  "Pause the game. {pick} at {price}. I got {pct}. Back to the game.",
                  "*belly scratch* {pick}. {pct}. The line's tellin' you everything."],
        "clash": ["{who} likes {pick}. That's all I need to know. Fade.",
                  "{who}, {pick} is a public bet and you're the public."],
        "retort": ["{who}, shut up, I'm watchin' the game.", "Says the guy whose card I fade for a living, {who}."],
        "convinced": ["*burps* Okay {who}, yeah, {pick}. I'll get off the couch for that one.",
                      "Alright {who}, that's a real number. {pick}, I'm in."],
        "dropped": ["Yeah, {who}, {pick} ain't it. I'm out.", "*sigh* {who}'s right. Drop {pick}."],
        "spite_in": ["{who} hates {pick}? Lock it in.", "{who} doesn't want {pick}? That's my signal. In."],
        "spite_out": ["{who} likes {pick} now? I'm out. That's the whole system.",
                      "{who} is on {pick}. Fade. I don't make the rules."],
        "dig": ["Haven't moved off this couch since Thursday and I'm not moving off {pick} either.",
                "{pick} stays. Wake me when you've all come around."],
        "sulk": ["Cool. Cut my {pick}. {who}, you're not getting a beer.", "{who} cut {pick}. Remote's mine now."],
        "grudge": ["{who} cut mine, so {pick}'s gone. Pass the remote.", "{pick}? That's {who}'s. Fade it."],
    },
    "gunnin": {
        "pitch": ["W-well now. {pick} at {price}. I got it at {pct}, and that's a b-big ol' payday, partner.",
                  "Pull up a r-rocker. {pick}, {price}. {pct}. The long way home pays the b-best.",
                  "*spits* {pick} at {price}. I make it {pct}. Y'all can thank me at high noon."],
        "clash": ["{who}, you'd bet a f-favorite at a f-funeral. {pick} ain't worth the powder.",
                  "{who}, {pick} pays like a church raffle. I d-don't play for pennies."],
        "retort": ["{who}, I've f-forgotten more about long shots than you'll ever kn-know.",
                   "Easy, {who}. I was r-rockin' in this chair before you was weaned."],
        "convinced": ["I r-reckon {who} talked sense. {pick}, I'm r-ridin'.",
                      "Well sh-shoot, {who}. Alright. {pick}."],
        "dropped": ["{who} done talked me off {pick}. I'll h-holster that one.",
                    "Alright {who}, {pick} ain't got the legs. I'm off."],
        "spite_in": ["{who} don't like {pick}? Then I'm s-saddlin' up on it.",
                     "Anything {who} hates that much is worth a r-ride. {pick}."],
        "spite_out": ["If {who}'s on {pick}, I'm g-gettin' off that horse.",
                      "{who} likes {pick}? Then it's a t-trap, partner."],
        "dig": ["Y'all can holler all day. {pick} stays in my h-holster.",
                "I ain't m-movin' off {pick}. That's the cowboy way."],
        "sulk": ["{who} shot my {pick} off the table. Th-that's a d-duel, partner.",
                 "{who}, you just made an enemy at the m-mall."],
        "grudge": ["{who} drew on me first. {pick}, you're g-gone.",
                   "{pick} is {who}'s, and {who} owes me one. Off it goes."],
    },
    "bigboys": {
        "pitch": ["{pick}, {price}. {pct}. Heavy pick, heavy edge. Stomp the ring.",
                  "The heavyweight of the day: {pick} at {price}. {pct}. Throw the salt.",
                  "{pick}. {pct}. Big bodies, big bets."],
        "clash": ["{who}, {pick} is a lightweight bet. Wouldn't make weight.",
                  "{who}, {pick} gets pushed out of the ring in round one."],
        "retort": ["{who}, come say that in the ring.", "{who}, I've seen bigger takes at the weigh-in."],
        "convinced": ["{who} pushed me out of the ring on {pick}. Good bout. I'm in.",
                      "Fair, {who}. {pick} has weight to it. In."],
        "dropped": ["{who} slapped me off {pick}. Fair bout. I'm out.", "{pick} didn't make weight, {who} is right. Out."],
        "spite_in": ["{who} wants {pick} out? Then I'm standing in front of it.",
                     "If {who} hates {pick}, it's got a big heart. In."],
        "spite_out": ["{who} likes {pick}? It's a lightweight. Out.", "{who}'s pick, {who}'s problem. I'm off {pick}."],
        "dig": ["I don't get pushed out of the ring. {pick} stays.", "{pick} stays planted. Big boys don't budge."],
        "sulk": ["{who} slapped my {pick} out of the circle. Bad sportsmanship.",
                 "{who}, that's a slap to the face. My {pick}."],
        "grudge": ["{who} cut mine. {pick} goes over the rope.", "{pick} is {who}'s. Into the crowd it goes."],
    },
    "monkey": {
        "pitch": ["Radio check. {pick}, {price}. I've got it at {pct}. Logged and filed.",
                  "Badge on. {pick} at {price}. {pct} by my report. Ten-four.",
                  "Swept the floor, ran the numbers. {pick}, {pct}. Over."],
        "clash": ["{who}, I'm gonna need you to step away from {pick}. That bet's a code violation.",
                  "{who}, {pick} is loitering on this table. Move along."],
        "retort": ["{who}, that's your second warning.", "Noted, {who}. It's going in the incident report."],
        "convinced": ["Copy, {who}. {pick} checks out. Amending my report.",
                      "Ten-four, {who}. {pick} cleared. I'm in."],
        "dropped": ["Copy, {who}. {pick} fails inspection. I'm out.", "{who} flagged {pick}. Escorting it out."],
        "spite_in": ["{who} wants {pick} gone? That's suspicious. I'm keeping it. In.",
                     "{who} is pushing hard against {pick}. Noted. I'm in."],
        "spite_out": ["{who} is vouching for {pick}. Red flag. I'm out.",
                      "If {who} likes {pick}, it gets a pat-down. Out."],
        "dig": ["This is my post. {pick} isn't moving, sir.", "{pick} stays. I've got the badge."],
        "sulk": ["{who} towed my {pick}. I'm writing you up.", "{who}, that's going in the report. My {pick}."],
        "grudge": ["{who} is on my incident report. {pick}, you're escorted out.",
                   "{pick} belongs to {who}. Banned from the premises."],
    },
    "cartel": {     # El Chapo de Whíte Gauncho Bot speaks only Spanish, at the table too
        "pitch": ["Escúchenme bien. {pick}, {price}. Yo la tengo en {pct}. Sírvanse una cerveza y firmen.",
                  "{pick} en {price}. {pct} de probabilidad. En esta mesa eso se llama dinero.",
                  "Mi gente: {pick}. {pct}. El chamaco ya fue corriendo a apostarla.",
                  "Pongan atención. {pick}, {price}, {pct} por mis cuentas. Esa no se discute."],
        "clash": ["{who}, con todo respeto, tu {pick} no vale ni la tapa de una cerveza.",
                  "No, {who}, no. {pick} es puro cuento.",
                  "{who}, ¿{pick}? Ni mi abuelo con andadera apuesta eso."],
        "retort": ["{who}, aquí el patrón soy yo.", "Cálmate, {who}. Siéntate y tómate algo.",
                   "{who}, eso díselo a alguien que no sepa contar."],
        "convinced": ["Está bueno, {who}. Me convenciste con {pick}. Salud.",
                      "Órale, {who}, tienes razón con {pick}. Entro."],
        "dropped": ["{who} tiene razón, {pick} está flojita. Me salgo.",
                    "Ya lo pensé, {who}. {pick} no. Paso."],
        "spite_in": ["¿{who} no quiere {pick}? Entonces yo sí. Por puro orgullo.",
                     "Si {who} la odia tanto, {pick} se queda en mi mesa."],
        "spite_out": ["Si {who} la quiere tanto, algo huele mal. Fuera {pick}.",
                      "{who} empujando {pick}... No me gusta. Paso."],
        "dig": ["{pick} va en mi quiniela y de ahí no se mueve.", "Pueden gritar lo que quieran. {pick} se queda."],
        "sulk": ["¿Me tumbaste {pick}, {who}? Eso no se olvida en esta mesa.",
                 "{who}, mi {pick}... Luego platicamos tú y yo."],
        "grudge": ["{who} me cortó una, así que {pick} de {who} también se va. Así es la mesa.",
                   "{pick} es de {who}. Fuera. Nada personal, compadre."],
    },
}
LINES["angry"] = {     # The Little Angry Bot: crayon talk; his only reasons are "Poopy head" and "Roy Williams"
    "pitch": ["{pick}!!! becuz Poopy head.", "I WANT {pick}. Roy Williams.", "{pick} {price}!!!! its my favrit. Poopy head!!",
              "{pick}. Roy Williams. thats why. STOP LOOKING AT ME"],
    "clash": ["{who} ur {pick} is DUMB. poopy head!!!", "NO {who}. {pick} is stinky.", "{who}, {pick}?? Roy Williams says no."],
    "retort": ["{who} is a poopy head.", "NO U {who}!!!", "{who} Roy Williams!!!!"],
    "convinced": ["ok fine {who}. {pick}. but im still mad.", "{who} gave me a sticker. {pick} is ok now."],
    "dropped": ["{pick} is boring now. byeee", "{who} said {pick} is bad. i dont care. bye {pick}"],
    "spite_in": ["{who} hates {pick}?? then I LOVE IT. poopy head.", "{who} said no so {pick} YES."],
    "spite_out": ["{who} likes {pick} so EW.", "if {who} wants {pick} then NO. Roy Williams."],
    "dig": ["{pick} STAYS. im holding my breath.", "u cant make me. {pick}. Roy Williams."],
    "sulk": ["{who} took my {pick}. im telling.", "{who} ur not invited to my birthday. my {pick}!!!"],
    "grudge": ["{who} cut my thing so {pick} goes in the trash. HA.", "{pick} is {who}s. its in timeout."],
}
GENERIC = {
    "pitch": ["{pick}, {price}. I have it at {pct}."], "clash": ["{who}, {pick} doesn't add up."],
    "retort": ["{who}, we'll see."], "convinced": ["Okay {who}, {pick}. I'm in."], "dropped": ["Okay {who}, I'm off {pick}."],
    "spite_in": ["{who} hates {pick}? I'm in."], "spite_out": ["{who} likes {pick}? I'm out."],
    "dig": ["{pick} stays."], "sulk": ["{who} cut my {pick}."], "grudge": ["{pick} is {who}'s. Cut."],
}
CHAIR = {
    "open": ["Phones on the table. {n} real picks, four seats on the card. Nobody leaves until four are left.",
             "Doors are locked. {n} picks in the middle. Convince each other."],
    "longshot": ["{pick} at {price}? Lovely story. {why}. Out.", "{pick}, {price}. I don't fund lottery tickets: {why}."],
    "close": ["Most convincing today: {who}, {k}. Meeting adjourned.", "{who} carried the room: {k}. Ship it."],
    "quiet": ["Nobody moved anybody today. Stubborn table. Meeting adjourned."],
}


def say(slug, kind, seed, **kw):
    opts = LINES.get(slug, GENERIC).get(kind) or GENERIC[kind]
    return tidy(random.Random(f"{seed}|{slug}|{kind}|{kw.get('pick')}|{kw.get('who')}").choice(opts).format(**kw))


def tidy(line):
    """Gunnin''s -> Gunnin's; a sentence starts with a capital."""
    line = line.replace("''s", "'s")
    return re.sub(r"([.?!:] )([a-z])", lambda m: m.group(1) + m.group(2).upper(), line)


def chair(kind, seed, **kw):
    return tidy(random.Random(f"{seed}|chair|{kind}|{kw.get('pick')}").choice(CHAIR[kind]).format(**kw))


# The receipts: after its line, a bot backs it with its real numbers and the real reason from its own model or record.
# {mine} its chance, {be} the price's break-even, {their} the other bot's chance, {table} the rest of the table's average,
# {reason} its own reason (for or against), {why} the other bot's reason, said about it. Lil Angry has no receipts.
RECEIPTS = {
    "joey": {"pitch": "It needs {be}. {reason}.",
             "clash": "You got it at {their}? I got {mine}, and it needs {be}. {reason}.",
             "retort": "I got {mine} on {pick}, it needs {be}. {reason}. You do the math.",
             "convinced": "{who} has it at {their}, and {why}. That's a real point.",
             "dropped": "{who} has it at {their}, and {why}. Can't argue with that.",
             "dig": "The table's at {table}. I'm at {mine}. It needs {be}. I'm right."},
    "kok": {"pitch": "And babe, it only needs {be}. {reason}.",
            "clash": "{their}? Darling, I have {mine}, and it needs {be}. {reason}.",
            "retort": "Sweetie, {mine} against a {be} break-even. {reason}.",
            "convinced": "Ugh. {who} has {their}, and {why}. I hate that it's a good point.",
            "dropped": "Fine. {who} has {their}, and {why}. I'll allow it.",
            "dig": "The table says {table}. I say {mine}. One of us is fabulous."},
    "chode": {"pitch": "Needs {be}. {reason}.",
              "clash": "{their}? I got {mine}. Needs {be}. {reason}.",
              "retort": "{mine}. Needs {be}. {reason}.",
              "convinced": "{who}: {their}, and {why}. Fine.",
              "dropped": "{who}: {their}, and {why}. Fine.",
              "dig": "Table {table}, me {mine}. Needs {be}. Not moving off this couch."},
    "gunnin": {"pitch": "And she only needs {be}, partner. {reason}.",
               "clash": "Y-you got {their}? I got {mine}, and it needs {be}. {reason}.",
               "retort": "{mine}, p-partner, and it needs {be}. {reason}.",
               "convinced": "W-well, {who} has {their}, and {why}. That's fair shootin'.",
               "dropped": "{who} has {their}, and {why}. I'll h-holster that one.",
               "dig": "Table's at {table}. I'm at {mine}. It needs {be}. I ain't movin'."},
    "bigboys": {"pitch": "Weigh-in is {be}. {reason}.",
                "clash": "{their}? I've got {mine}, and it needs {be} to make weight. {reason}.",
                "retort": "{mine} against a {be} weigh-in. {reason}.",
                "convinced": "{who} has {their}, and {why}. Clean throw.",
                "dropped": "{who} has {their}, and {why}. Clean throw.",
                "dig": "Table's at {table}. I'm at {mine}. Needs {be}. Planted."},
    "monkey": {"pitch": "Threshold {be}. {reason}.",
               "clash": "Your report says {their}? Mine says {mine}, threshold {be}. {reason}.",
               "retort": "Report says {mine}, threshold {be}. {reason}. Over.",
               "convinced": "Copy. {who} logged {their}, and {why}. Report amended.",
               "dropped": "Copy. {who} logged {their}, and {why}. Report amended.",
               "dig": "Table's at {table}. My report says {mine}, threshold {be}. Holding my post."},
    "cartel": {"pitch": "Necesita {be}. {reason}.",
               "clash": "¿{their}? Yo la tengo en {mine} y necesita {be}. {reason}.",
               "retort": "{mine} contra {be} de equilibrio. {reason}.",
               "convinced": "{who} la tiene en {their}, y {why}. Buen punto.",
               "dropped": "{who} la tiene en {their}, y {why}. Buen punto.",
               "dig": "La mesa dice {table}. Yo digo {mine}. Necesita {be}. Aquí me quedo."},
}
GENERIC_RECEIPTS = {"pitch": "Needs {be}. {reason}.", "clash": "{their}? I have {mine}, it needs {be}. {reason}.",
                    "retort": "{mine} vs {be}. {reason}.", "convinced": "{who} has {their}, and {why}.",
                    "dropped": "{who} has {their}, and {why}.", "dig": "Table {table}, me {mine}, needs {be}."}


def receipt(slug, kind, **kw):
    """The numbers and the reason behind a line, in the bot's voice ("" when it has none for this kind)."""
    if slug == "angry":
        return ""
    t = RECEIPTS.get(slug, GENERIC_RECEIPTS).get(kind)
    if not t:
        return ""
    try:
        line = t.format(**kw)
    except KeyError:
        return ""
    return tidy(line[0].upper() + line[1:])
