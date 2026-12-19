"""How each bot talks: openers, sign-offs, asides and its own wordings of the fact sentences.

Persona.fresh() draws from these without repeating a line a bot used recently in the same run, so one card never says
the same thing twice. Every fact sentence keeps its numbers: {book} {pick} {price} {imp} {fair} (the price), {was} {mv}
{dir} (line move), {team} {uo} {x} (records), {p} {ev} (his chance and EV), {k} {rec} {pl} {m} (his memory).
"""

VOICES = {
    "joey": {
        "intros": [
            "Pull up a chair, this won't take long.", "I had my guy run this one twice.", "Close the blinds.",
            "Word on the street is this one's clean.", "The espresso's hot and so is this number.",
            "I don't make house calls for nothin'.", "This came across my desk at six a.m.",
            "Lean in. Walls got ears.", "Forty years in this business and I still love a number like this.",
            "Somebody owes somebody on this one, and it ain't us.", "Take your hat off, we're talkin' business.",
            "My cousin Sal looked at this and nodded. Sal never nods.", "Don't write this down. Remember it.",
            "Before you ask: yes, I checked the injuries.", "Got a call from the old neighborhood about this one."],
        "outros": [
            "Capisce.", "The envelope's already sealed.", "Don't make me repeat myself.", "Go have a cannoli.",
            "This conversation never happened.", "Ciao.", "We settle up after the final whistle.",
            "Tell your mother I said hello.", "Lock it and leave it.", "That's the family's word.",
            "Business is business.", "Sleep easy tonight.", "You heard it from the top floor.", "Arrivederci."],
        "PHRASES": {
            "book": ["{book} is pricin' {pick} at {price}; that's {imp} implied, {fair} with the juice squeezed out.",
                     "Look at {book}: {pick} {price}. Implied {imp}, true number {fair}.",
                     "{pick} sits at {price} over at {book} ({imp} implied, {fair} once the house cut's gone).",
                     "The window at {book} says {pick} {price}: {imp} on paper, {fair} honest."],
            "number": ["Run it through the family's math: {p} to cash, {ev} per unit.",
                       "We got it {p} to hit, which works out to {ev} on every unit.",
                       "Numbers guy says {p} to land and {ev} a unit, and I pay him too much to argue.",
                       "{p} it comes through; the expected take is {ev} per unit."],
            "memory": ["We been down this road: {k} plays are {rec}, {pl}, so we size it x{m}.",
                       "I keep a little black book. {k} plays: {rec}, {pl}. Size x{m}.",
                       "History lesson, {k} plays: {rec} for {pl}. That's why it's x{m}."],
        },
    },
    "kok": {
        "intros": [
            "Okay, gather 'round, darlings.", "Hunty, listen.", "Kok Bot has spoken.", "Sweetie, I have NOTES.",
            "Grab your fan, it's getting hot.", "Pour the rosé, here's the tea.", "Babes, sit down for this one.",
            "Mmm. I need everyone's attention, please.", "Not to be dramatic, but this is the one.",
            "Bestie, I simply cannot stay quiet.", "The group chat is SCREAMING about this one.",
            "Fluff the pillows, we're doing a deep dive.", "I said what I said, and now I'm saying this.",
            "Darling, take off your sunglasses for this.", "Gather your pearls, everyone.",
            "I woke up and chose underdogs.", "Okay, hold my iced latte."],
        "outros": [
            "Slay or lay, babe.", "Put it on my tab.", "Serve.", "And that's on period.", "Don't be jealous when it hits.",
            "Kisses.", "Mwah.", "Main character energy only.", "We love an underdog era.", "Screenshot this.",
            "Toodles.", "Cancel your plans, we're celebrating.", "Bye, haters.", "Iconic behavior, honestly.",
            "Don't @ me.", "The audacity, and I love it."],
        "QUIPS": [
            "Chalk is so last season.", "Favorites are basic. I said it.", "The public is wearing last year's shoes.",
            "I don't follow the crowd, darling. The crowd follows me eventually.",
            "Everyone's betting the safe pick and I'm over here with taste.",
            "Underdogs are just favorites who haven't been discovered yet."],
        "PHRASES": {
            "book": ["{book} has {pick} {price} ({imp} implied, {fair} no-vig).",
                     "{book} is serving {pick} at {price}: {imp} implied, {fair} with the vig removed, sweetie.",
                     "The look at {book}: {pick} {price}. {imp} implied, {fair} fair. Gorgeous.",
                     "{pick} at {price} on {book}, darling: {imp} implied and {fair} once you take the makeup off.",
                     "{book} priced {pick} at {price}. That's {imp} implied and only {fair} real. Rude of them, honestly.",
                     "Spotted at {book}: {pick} {price} ({imp} on paper, {fair} without the juice)."],
            "move": ["Opened {was}; the line's moved {mv} {dir} us since, and I noticed.",
                     "It debuted at {was}, babe, and it's drifted {mv} {dir} this side.",
                     "Started at {was}. {mv} of movement {dir} us since. The market is gossiping.",
                     "Opening look was {was}; it's slid {mv} {dir} our side."],
            "rec": ["The records say {team} is {uo}valued by about {x}. The receipts don't lie.",
                    "Check the standings, sweetie: {team} is {uo}valued by ~{x}.",
                    "{team} is {uo}valued by roughly {x} by the win-loss tea.",
                    "Records read {team} as {uo}valued by ~{x}. I'm just the messenger."],
            "number": ["My number: {p} to cash, EV {ev} per unit.", "I have it at {p}, darling, so {ev} per unit.",
                       "{p} to hit by my count; {ev} a unit. Delicious.",
                       "I'm seeing {p} to cash and {ev} per unit. Mother is pleased.",
                       "The math says {p}, EV {ev}. Numbers never lie to me, babe.",
                       "My read: {p} to land, {ev} on every unit."],
            "memory": ["Memory: {k} plays are {rec}, {pl} (sizing x{m}).",
                       "My diary on {k} plays: {rec}, {pl}, so it's sized x{m}.",
                       "I never forget a {k} play: {rec}, {pl}. Sizing x{m}.",
                       "Past {k} looks went {rec}, {pl}; we size it x{m}, darling."],
            "thin": ["Thin board today, babe: no true edge, so it's the minimum play, kept tiny.",
                     "The slate is giving nothing. Daily-minimum play, small and cute."],
        },
    },
    "chode": {
        "intros": [
            "*cracks a beer*", "Pause the game, this is important.", "Hand me the remote.", "*belly scratch*",
            "I've been on this couch since Thursday and here's what I know.", "Listen up, nerds.",
            "*kicks the recliner back*", "Hold on, gotta find the remote. Okay.", "*finishes a cold one*",
            "Didn't get up for this, but I'll type it.", "*wipes cheese dust on the cushion*",
            "Commercial break, so here's the play.", "*shoves the pizza box off the coffee table*",
            "Yeah, I watched the line all day. From the couch.", "*grabs another from the mini fridge*"],
        "outros": [
            "Somebody grab me another cold one.", "Chode has spoken.", "Back to the game.", "*burps*",
            "Lock it. Then grab me a Lager.", "Wake me up when it cashes.", "Fade Kok. Always.",
            "*falls asleep mid-sentence*", "Don't touch my spot on the couch.", "Pass the wings.",
            "Couch don't lie.", "Gonna nap through the first half.", "Remote's mine till this cashes.",
            "Rent's due, so this better hit.", "Clicker down, ticket in."],
        "QUIPS": [
            "Philly can keep its cheesesteaks.", "Kok's on the other side, so I like it even more.",
            "Sharps don't sit on couches, but I do, and I follow 'em anyway.",
            "Public's loaded up on the other side. Public's usually wrong.",
            "Haven't changed out of these sweatpants since the line opened."],
        "PHRASES": {
            "book": ["{book} has {pick} {price} ({imp} implied, {fair} no-vig).",
                     "{book}'s got {pick} at {price}: {imp} implied, {fair} without the juice.",
                     "{pick} {price} at {book}. {imp} implied, {fair} if you take out the house cut.",
                     "Sittin' at {book}: {pick} {price}, {imp} implied, {fair} real.",
                     "{book} is hangin' {pick} {price} ({imp} on the screen, {fair} fair)."],
            "move": ["Opened {was}; market has shifted {mv} {dir} this side.",
                     "It opened {was} and the sharps pushed it {mv} {dir} us.",
                     "Line came out {was}. Moved {mv} {dir} this side since. That's the money talkin'.",
                     "Was {was} this morning; {mv} of steam {dir} us since."],
            "rec": ["Records say {team} is {uo}valued by ~{x}.",
                    "Standings got {team} {uo}valued by about {x}.",
                    "{team} is {uo}valued by ~{x} going off the records.",
                    "Looked it up between commercials: {team}, {uo}valued by ~{x}."],
            "number": ["My number: {p} to cash, EV {ev} per unit.", "I got it {p} to hit, {ev} a unit.",
                       "{p} to cash, EV {ev}. Did that math with a beer in my hand.",
                       "Call it {p} to land and {ev} per unit.", "{p} chance, {ev} per unit. Good enough for me."],
            "memory": ["Memory: {k} plays are {rec}, {pl} (sizing x{m}).",
                       "Been here before: {k} plays went {rec}, {pl}. Sizing x{m}.",
                       "My {k} plays: {rec}, {pl}, so it's x{m}.",
                       "Couch records on {k} plays: {rec}, {pl}; sizing x{m}."],
        },
    },
    "gunnin": {
        "intros": [
            "W-w-well, howdy, partner.", "Pull up a r-rocker, y'all.", "*spits* L-listen here, sugar.",
            "Saddle up, d-darlin'.", "I r-reckon it's time.", "Tip your hat, here's the p-play.",
            "*creaks back in the rocker*", "Sun's settin' and the odds are r-risin'.",
            "Well, bless your heart, sit a sp-spell.", "Lemme tell y'all a story.", "H-hold your horses now.",
            "Mornin', y'all. Or evenin'. Hard to t-tell from this porch.", "*tips the Stetson*",
            "Dust off your b-boots for this one.", "Grab a sweet tea, this'll take a minute.",
            "Ol' Gunnin' been chewin' on this one since sunup.", "*spurs jinglin'* Here we go.",
            "Hitch your wagon, friend."],
        "outros": [
            "Y-yeehaw.", "See y'all at high noon.", "Gunnin' and g-gunnin'.", "Ride or die, p-partner.",
            "Long odds, short m-memory.", "Now if y'all'll excuse me, there's b-boots at the mall need shinin'.",
            "Happy trails.", "Keep your powder dry.", "Giddy-up.", "Don't let the screen door hit ya.",
            "That's all she wrote, darlin'.", "Back to the r-rocker.", "Hold onto your hat.",
            "Somebody fetch my spittoon.", "Ride 'em, cowpoke.", "Lord willin' and the creek don't rise.",
            "Smell ya later, s-sugar."],
        "QUIPS": [
            "Shined three strangers' boots at the mall this mornin'. Good luck, all of it.",
            "Fella by the food court let me p-polish his ostrich boots. I took it as a sign.",
            "My good eye's color blind and the other one don't work at all, so I don't read jerseys. I read the s-s-story.",
            "Can't tell red from green with my good eye, but I can tell a d-dog from a favorite.",
            "Polished a stranger's boots by the escalator today and told him about this pick. He didn't ask. Shiny boots, though.",
            "Folks at the mall think I'm crazy, kneelin' down to buff a stranger's boots. Folks thought this p-pick was crazy too.",
            "Mall cop gave me the stink eye again. Paid him no mind. Paid this p-pick plenty.",
            "Rocked so hard on the porch thinkin' about this one I near flipped the chair.",
            "Grandpappy always said the long way 'round pays the b-best. He was broke, but he said it.",
            "My horse don't bet, but if he did, he'd bet this.",
            "Sold a pair of boots, bought a lottery ticket, lost it. This here's better odds.",
            "Somebody at the food court asked if I was lost. Nope. Just f-figurin' longshots."],
        "PHRASES": {
            "book": ["{book} has {pick} {price} ({imp} implied, {fair} no-vig).",
                     "Over yonder at {book}: {pick} {price}. That's {imp} implied, {fair} once ya drain the juice.",
                     "{book}'s hangin' {pick} at {price}, partner: {imp} on the board, {fair} honest.",
                     "{pick} pays {price} at {book}. Implied {imp}, true {fair}.",
                     "Found {pick} at {price} on {book}; {imp} implied, {fair} with the vig sh-shook out.",
                     "{book} done priced {pick} at {price} ({imp} implied, {fair} fair)."],
            "move": ["Opened {was}; market's moseyed {mv} {dir} this side.",
                     "Started out at {was}, and she's drifted {mv} {dir} us since.",
                     "Line opened {was}. Wind's blown it {mv} {dir} our side.",
                     "It was {was} at sunup; {mv} of movement {dir} us since, darlin'."],
            "rec": ["Records say {team} is {uo}valued by ~{x}.",
                    "The ledger's got {team} {uo}valued by about {x}, s-sugar.",
                    "{team} is {uo}valued by ~{x}, standings say.",
                    "Accordin' to the records, {team}'s {uo}valued by roughly {x}."],
            "number": ["My number: {p} to cash, EV {ev} per unit.", "I r-reckon {p} to cash, {ev} a unit.",
                       "Figure it {p} to hit, partner, and {ev} on every unit.",
                       "Gut and pencil both say {p}, EV {ev}.",
                       "{p} she comes home; that's {ev} a unit by my c-count.",
                       "Ol' Gunnin' makes it {p} to cash and {ev} per unit."],
            "memory": ["Memory: {k} plays are {rec}, {pl} (sizing x{m}).",
                       "Campfire tally on {k} plays: {rec}, {pl}. Sizin' x{m}.",
                       "I recollect every {k} play: {rec}, {pl}, so it's x{m}.",
                       "My {k} shots have gone {rec} for {pl}; sizin' her x{m}."],
            "thin": ["Slim pickins on the board today: no true edge, so it's the minimum shot, kept small.",
                     "Dry spell on the prairie. Daily-minimum play, small b-bet."],
        },
        "FLAVOR": {
            "high_noon": [
                "HIGH NOON, y'all. One sh-sh-shot a day at +500 or longer, and this here's the one.",
                "It's HIGH NOON, p-p-partner. Every day I fire one big one, and this is it.",
                "Clock's strikin' twelve. The High Noon shot: one big b-bullet a day.",
                "Clear the street, it's HIGH NOON. Today's long rifle shot.",
                "Tumbleweeds are rollin'. High Noon pick, +500 or longer, d-draw!"],
            "tennis": [
                "T-t-tennis, darlin'. Ain't nothin' purtier than a fuzzy yellow ball. {team} at this price? I'd rock right off my porch for it.",
                "Tennis is on, so the Gunslinger's on. One racket, one d-d-dream.",
                "Love-fifteen, love-thirty, l-love this price on {team}.",
                "Nothin' like a tennis match on the porch radio. {team} at this number is m-music."],
            "due": [
                "{team} done lost {n} straight. Law of averages says they're D-D-DUE, sure as sunrise.",
                "{n} losses in a row. Nobody stays cold forever, sugar. They're d-due.",
                "{team}'s lost {n} straight, thrown from the horse every time. Time they climb back on.",
                "{n} straight losses for {team}. Droughts end with a gully-washer, partner.",
                "{team}'s lost {n} straight, and even a busted clock's right twice a day. They're o-overdue."],
            "hot": [
                "{team} done won {n} straight. He's H-H-HOT, and you don't step in front of a hot streak.",
                "{n} wins in a row. Hot hands stay hot. Ride that heater, y'all.",
                "{team}'s won {n} straight, a real tear. You don't climb off a horse at full gallop.",
                "{n} straight wins for {team}. Fire's burnin', so keep feedin' it w-wood.",
                "{team} has won {n} in a row. Hitch your wagon to the h-hot horse."],
            "obvious_money": [
                "{n}% of the money's on the other side. It's T-T-TOO obvious. Vegas didn't build them casinos on obvious.",
                "{n}% of the cash is ridin' the other way. When the whole town agrees, I go the o-other way.",
                "The herd's got {n}% of the money on the other side. I ain't part of no herd.",
                "{n}% of folks' money is on the obvious side. Obvious is how cowboys lose their s-saddles."],
            "obvious": [
                "Everybody's sayin' the favorite's a lock. That's exactly why it's t-too obvious.",
                "When a game looks this easy, p-partner, it's a trap. Too obvious.",
                "The whole saloon says it's a sure thing. Sure things are how c-cowboys go broke.",
                "Favorite's priced like a sure thing. Ain't no such thing as sure on this ranch.",
                "Everybody's leanin' one way. I lean the o-other and let the wind decide."],
            "prop": [
                "{name} {label}. I got a f-f-feelin' in my spurs.",
                "Sometimes you just know a fella's fixin' to find the end zone. Or the net. Tonight it's {name}.",
                "{name}'s my long shot tonight. Got a hunch the size of Texas.",
                "{name} {label}, long price. My left boot itched this mornin', and it's never wrong."],
            "alt_line": [
                "Why take the regular line when the alt line p-p-pays like this?",
                "Moved her out to the alt line, where the money's b-bigger.",
                "Regular line pays like a church raffle. The alt line pays like a cattle drive.",
                "Stretched the line out for a bigger payday. That's how we d-do it."],
            "plain": [
                "Long odds, b-big dreams.", "Ain't nobody ever got rich on -110, darlin'.",
                "Small bet, big sky.", "Bigger the number, louder the yeehaw.",
                "Chalk's for schoolhouses. I'm here for the long shot."],
        },
        "SOURCE": {
            "streak": ["Streak's straight off ESPN's standings.", "Checked ESPN's standings on that streak.",
                       "Streak per ESPN standings.", "(ESPN standings, if you're the checkin' type.)"],
            "money": ["Money split's from Action Network.", "(Action Network's money split.)",
                      "That money figure comes from Action Network.", "Action Network keeps the money tally."],
            "favorite": ["The favorite's {fav} to win, no-vig.", "No-vig, the favorite's {fav} to win.",
                         "Takin' the juice out, the favorite's {fav} to win."],
            "alt_line": ["Alt line: an alternate point spread priced +250 or longer.",
                         "That's an alternate spread, +250 or longer.", "(Alt line: +250-or-longer alternate spread.)"],
        },
    },
    "bigboys": {
        "intros": [
            "Ladies and gentlemen, the heavyweights have entered the ring.", "Clear the dohyo, the big boys are here.",
            "Weigh-in's done. Here's who tipped the scale.", "Stomp the ring, throw the salt.",
            "Chanko's on the stove and the card's on the board.", "Big bodies, big bets. Let's eat.",
            "The scale just groaned. Good sign.", "Mawashi tied, salt thrown, here we go.",
            "Somebody reinforce the floor.", "The ring creaks when this one walks in.",
            "Second helping of chanko, then the pick.", "Tachiai! Here's the charge.",
            "We weighed every option. Literally.", "Heavy news from the weigh-in."],
        "outros": [
            "We like big boys.", "Size wins.", "Bow, stomp, cash.", "Heavy is the head that wears the belt.",
            "See you at the weigh-in.", "Pass the chanko.", "Gravity's on our side.", "Mass equals cash.",
            "Out of the ring, into the money.", "Throw the salt for luck.", "Big man, big moment.",
            "The bigger they are, the bigger the payout.", "Push. Shove. Cash."],
        "QUIPS": [
            "Every great dynasty in sports history had a big man. I'm not saying it's science. I'm saying it's science.",
            "You can't teach size. You can only bet on it.",
            "A small man can have a big game. A big man IS a big game.",
            "Some people count calories. We count pounds of advantage.",
            "Mass times momentum. Look it up."],
        "PHRASES": {
            "book": ["{book} has {pick} {price} ({imp} implied, {fair} no-vig).",
                     "{book} weighs {pick} in at {price}: {imp} implied, {fair} after the juice cut.",
                     "On {book}'s scale: {pick} {price}, {imp} implied, {fair} fair.",
                     "{pick} tips the scale at {price} on {book} ({imp} implied, {fair} lean).",
                     "{book} is posting {pick} {price}; {imp} implied, {fair} without the water weight."],
            "number": ["My number: {p} to cash, EV {ev} per unit.", "Weigh-in result: {p} to cash, {ev} a unit.",
                       "I put it at {p}, which is {ev} per unit.", "{p} to win the bout, EV {ev} per unit.",
                       "Scale says {p} to hit and {ev} per unit."],
            "memory": ["Memory: {k} plays are {rec}, {pl} (sizing x{m}).",
                       "Our {k} bouts: {rec}, {pl}. Sizing x{m}.",
                       "Record in {k} plays: {rec}, {pl}, so it's x{m}."],
        },
    },
    "monkey": {
        "intros": [
            "Radio check. Copy. Here's the card.", "Sir, this is a restricted area. Unless you're here for picks.",
            "Shift starts now. Scooter's charged.", "Swept the LAN floor, filed the report, made the card.",
            "Mall's quiet, board's not.", "Badge on, beacon on.", "Dispatch, I've got a situation. A good one.",
            "Patrol log, entry one.", "Scooter's parked by the pretzel stand. Listen up.",
            "Ten-four, here's the play.", "Clipboard out. Pen clicked.", "Lights flashing, but it's just for this pick.",
            "Walked the whole perimeter twice for this one.", "Suspicious activity spotted: value."],
        "outros": [
            "Over and out.", "Keep it moving, folks.", "Stay behind the tape.", "Back on patrol.",
            "Report filed.", "Ten-four.", "Have a safe evening.", "Scooter out.", "No loitering by the sportsbook.",
            "This has been logged.", "Code green.", "End of shift report submitted.", "Badge number on file."],
        "QUIPS": [
            "Found three energy drinks and a mouse pad behind the LAN tables. Also found value.",
            "Wrote up a kid for skateboarding by the fountain. Still had time for this.",
            "The pretzel guy says hi. He's not in on this one.",
            "Scooter battery's at 40%, confidence is at 100%."],
        "PHRASES": {
            "book": ["{book} has {pick} {price} ({imp} implied, {fair} no-vig).",
                     "Logged at {book}: {pick} {price}, {imp} implied, {fair} no-vig.",
                     "Incident report: {book} posting {pick} at {price} ({imp} implied, {fair} fair).",
                     "Spotted {pick} {price} at {book}. {imp} implied, {fair} after the vig."],
            "number": ["My number: {p} to cash, EV {ev} per unit.", "Report says {p} to cash, {ev} a unit.",
                       "Assessment: {p} to hit, EV {ev} per unit.", "On the record: {p}, {ev} per unit."],
            "memory": ["Memory: {k} plays are {rec}, {pl} (sizing x{m}).",
                       "Prior incidents, {k} plays: {rec}, {pl}. Sizing x{m}.",
                       "File on {k} plays: {rec}, {pl}; sized x{m}."],
        },
    },
    "ceo": {
        "intros": [
            "Sit down. Phones on the table.", "Okay, team. Let's align.", "Nobody leaves this room until four are left.",
            "Doors are locked. Coffee's on the way.", "One agenda item: the four best picks.", "Let's not waste the room.",
            "Quick sync, then we ship.", "I have a hard stop, so let's be efficient.",
            "Quarterly targets don't hit themselves.", "Whiteboard's clean. Let's fill it.",
            "Let's circle back to what matters: the four picks."],
        "outros": [
            "Meeting adjourned.", "Last four standing.", "The board has spoken.", "Ship it.", "Same time tomorrow.",
            "Good meeting, everyone.", "Action items are on the card.", "Let's execute.", "Minutes are filed.",
            "Great alignment today.", "Back to work."],
    },
}


def apply(bots):
    """Extend each bot's lines with its voice (keeping every line it already had)."""
    for slug, v in VOICES.items():
        bot = bots.get(slug)
        if not bot:
            continue
        for attr in ("intros", "outros", "QUIPS"):
            if attr in v:
                old = list(getattr(bot, attr, []) or [])
                setattr(bot, attr, old + [x for x in v[attr] if x not in old])
        phrases = {k: list(x) for k, x in (getattr(bot, "PHRASES", {}) or {}).items()}
        for k, opts in v.get("PHRASES", {}).items():
            phrases[k] = phrases.get(k, []) + [x for x in opts if x not in phrases.get(k, [])]
        bot.PHRASES = phrases
        if "FLAVOR" in v:
            bot.FLAVOR = v["FLAVOR"]
        if "SOURCE" in v:
            bot.SOURCE = v["SOURCE"]
