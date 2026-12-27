# The Book: Joey Chestnut Bot vs Kok Gobler Bot vs Marty Diamond Bot vs Chode City Bot vs Gunnin' and Gunnin' Bot vs We Like Big Boys Bot vs Give Me Monkey Bot, chaired by Israeli CEO Bot

Six active sports-betting bots with their own personalities, picking styles and memories (Marty Diamond Bot is in jail; his record
stays up), plus Israeli CEO Bot, who makes no picks of his own: he sits the seven at a round table and has them vote picks off until four are left.
Each bot posts **exactly 5 wagers a day, no exceptions (from Dec 24, 2026)**. On a thin slate a bot's card is topped up
with its next-best plays, a second bet on a game already on its card allowed (another market or another player's prop,
never both sides of one bet or both teams of one game), widening to the house odds range last if it must. A card
already posted short is topped up from the games still to come (`engine.fill_cards`). Before that, each bot posted 5-7: Joey from the major sports, Kok from women's college basketball and NHL shots
props, Give Me Monkey Bot from his Score Sheet of the big four and tier-1 CS2. Every bet is staked at **1u to 3u** and priced between **-175 and +1000** (Kok Gobler Bot:
**-250 to +250**; Gunnin' and Gunnin' Bot: **+250 to +2500**). A dashboard
with a tab for each bot logs every pick, grades it, and keeps a running record and unit total.

> Joey Chestnut Bot, Kok Gobler Bot, Marty Diamond Bot, Chode City Bot, Gunnin' and Gunnin' Bot, We Like Big Boys Bot and Give Me Monkey Bot are fictional bot characters, not affiliated with any real
> person who shares the name. The picks are for entertainment only.

## The bots

> **Records reset, Dec 19, 2026:** every bot's record (W-L, units, ROI, streak, charts, the season race line and its
> neighborhood plate) counts only picks from Dec 19 on, once its first Dec 19 card is out (`RECORD_RESET` in
> `betbots/engine.py`). Nothing is deleted: older picks stay in each bot's match history and yesterday's recap, the
> pre-reset record is printed on the tab's notice, and every bot's learning (weights, memory, lessons) carries over
> untouched. Gunnin' and Gunnin' Bot and Israeli CEO Bot keep their records, and so does Marty Diamond Bot (jailed, frozen). Each reset bot's
> tab carries a management notice: any bot at -25 units is retired and replaced by the goofy character on its poster
> (the -25u replacement itself isn't automated).

> **Roster change, Dec 17, 2026:** Marty Diamond Bot (a fictional bot) was hauled off to jail, booked for money
> laundering and embezzlement. He makes no more cards and no longer votes at the CEO's table; his open picks still
> grade and his record stays on the books. **The LAN Party** is condemned: taped off, with **Give Me Monkey Bot**, a
> security guard on a mall-cop scooter, riding through it cleaning up what was left behind. Give Me Monkey Bot holds
> the tab and Marty's seat at the table, and starts fresh at 0-0. Marty's record stays on the board permanently,
> below Monkey's sections. The Marty sections below describe how he worked.

| | Joey Chestnut Bot, "The Don" | Kok Gobler Bot, "Kok Bot" | Marty Diamond Bot, "The Spreadsheet" |
|---|---|---|---|
| Tab | The "U" Boulevard | Chiquito Kok Drive | The LAN Party (condemned) |
| Persona | Retired (allegedly) boss of the family | Loud, proud, flamboyant | CS2-obsessed stats nerd |
| Sports | All covered sports except women's college basketball and CS2 | **Every night: 5 women's college basketball (NCAAW) picks + 2 NHL player shots on goal over/unders.** Whenever the **New Jersey Devils** play, he bets the Devils in place of one NCAAW pick. Always 7: a thin women's night is filled with more props, then NHL game lines, other sports last | **Counter-Strike 2 first**, from Duel: match and map winners, map and round handicaps, map round totals. Every slot except the Joey-vs-Kok call goes to CS2; falls back to other sports (tagged "fallback") only when there aren't enough verified CS2 plays |
| Philosophy | **Market follower.** Backs the side the sharp money moved toward | **Contrarian.** Fades steam to buy the inflated price on the other side | **Stats first.** Prices every match against bo3.gg world ranks and each team's last 10 series |
| Price zone | -175 to +400, mostly spreads and short moneylines | **-250 to +250** (his range only), leaning to plus-money underdogs | Mostly -150 to +220; longshots capped at 1.5u |
| Staking | Fractional Kelly, 1-3u. Caps at 2u during a drawdown | Bigger on short dogs, capped on longshots. Presses after 3 straight wins | 1-3u by edge; caps at 2u when tilted |
| Daily extra | | | **Joey vs Kok call:** which bot wins more units that day, always -110 for 2u (a fixed house line) |
| Picks/day | 5-7, max 3 per league | 7 = 5 NCAAW + 2 shots props (Devils nights: 4 NCAAW + Devils + 2 props). Always 7: thin nights are filled (below) | 5-7: 4-6 CS2 + the Joey-vs-Kok call |

**Equal cards:** all six bots always post the same number of picks. Marty's count includes his
call; when the cards are cut to match, his fallback plays give way first, then his weakest CS2 plays.

**Joey's card from Dec 24, 2026** (`betbots/altspreads.py`): five picks, **two alt props and three alt spreads.**
The two alt props are unchanged (below: +200 or better, sized from his learning). The other three are alt spreads:
his top-ranked moneyline and spread plays of the day, each moved to the **safest alternate spread for the same team
that still pays +105 or better** (the line with the most points, or the fewest given, priced +105 to +150; never the
play's own line). Totals aren't spreads, so they're passed over for his next-ranked play, as is a play with no
qualifying alt spread. Prices from **ParlayAPI** first (`betbots/parlay.py`, the free backup line source: 1,000 credits a month, key in
the GitHub secret `PARLAY_API_KEY`), then The Odds API when ParlayAPI fails or has no game (`alternate_spreads`, 1
credit a game on either, at most 6 a day, no Odds API reads under 10 credits left). Every run's log starts with one
free ParlayAPI check that says whether the key works. Fewer than three qualify: his regular picks fill the slots and his post says so. The line he moved
off is graded alongside at the same stake (tracked, never counted), and his brain learns from that line. His card still
risks at least 10u a day. The player prop of the day and the Taco Tuesday special ran through Dec 23, 2026.

**NBA props from ESPN** (from Dec 24, 2026, `betbots/espnprops.py`): NBA player props and the alt prop ladders are read
first from ESPN's public odds API, which posts DraftKings' lines (points, rebounds, assists, threes, and the
"Milestones" ladders: 15+ points is an Over 14.5), free and with no key. Only games ESPN has nothing for, and the other
leagues, still spend Odds API credits; and when The Odds API is paused, the ESPN props still run.

**Joey's player prop of the day** (from Dec 15, 2026): one of Joey's picks each day is a player prop, the one he
thinks is most likely to hit. After his card is cut to the equal-cards size, his lowest-ranked pick is replaced by
the prop with the highest model chance to cash, inside his -175..+1000 range, from a game not already on his card.
Markets: NBA points, rebounds and assists; NFL passing, rushing and receiving yards; NHL shots on goal (main line per
player, priced from The Odds API like Kok's props). Graded from ESPN's box score; a player who doesn't play voids it.
Props have their own memory segments ("Market: player props") and don't move his signal weights. Reads cost 1
credit per market per game, with a 6-credit daily cap; below 50 credits left, or when no props are posted yet, there
is no prop that day and his card stays as it was (the post says why). The alt-line trial never touches the prop.

**Joey's Taco Tuesday special** (from Dec 15, 2026): every Tuesday another of Joey's picks is the Taco Tuesday
special, his favorite player prop (highest chance to hit) on a Mexican or Spanish-speaking player. Who qualifies comes
from data, never from a name: the player's birthplace on his ESPN roster is a Spanish-speaking country (Mexico, Spain,
Puerto Rico, the Dominican Republic and the rest of Latin America), or he's on the short `TACO_PLAYERS` list in
`betbots/joeyprops.py` (US-born players with public Mexican or Spanish-speaking roots; add names there). Only games
with a qualifying player are read (up to 6 more credits). It replaces his lowest-ranked game pick, so the card size
doesn't change, and it's tagged TACO TUESDAY with its own memory segment ("Play: Taco Tuesday"). No qualifying prop
posted: no special that Tuesday, and his post says why.

**Kok's nightly card** (from Dec 11, 2026):

- **5 NCAAW + 2 NHL player shots props.** The props are a fixed part of every card, priced from The Odds API
  (`player_shots_on_goal`, per game, US books). A prop pick reads like "Cale Makar Over 3.5 shots" with the NHL chip:
  over or under, two different players, one prop per game, main line only. It's graded from the player's shots on
  goal (the "S" column) in ESPN's NHL box score; if he doesn't play, the pick is void. Props have their own memory
  segments ("Market: NHL player shots", over vs under, odds) and don't move the signal weights he uses for women's hoops.
- **Devils rule:** any night the New Jersey Devils play, Kok bets them in place of one NCAAW pick: the moneyline
  when it's -250 to +250, the **-1.5 puck line** when the moneyline is worse than -250, and no Devils bet (the slot
  goes back to NCAAW) when it's above +250. It's a house rule, not an edge: marked `forced`, staked by his normal
  sizing, and his write-up says so.
- **Always 7 (from Dec 15, 2026).** A thin women's night is filled, in this order: more shots props (a new game
  first, then a second player from a game already priced), more NCAAW picks, NHL game lines (moneyline, puck line or
  total; one per game, never a game already on the card), and only as a last resort his best play from another sport
  (tagged `fallback`). He goes under 7 only when nothing else in his -250..+250 range is verified that night. The
  equal-cards cut keeps the mix first: 6 = 4 + 2, 5 = 4 + 1, 4 = 3 + 1, 3 = 2 + 1, 2 = 1 + 1, 1 = 1 + 0. His post and
  his tab say what filled the card.
- **Credits:** each NHL game priced costs 1 Odds API credit. Games are priced soonest first and pricing stops once
  props are posted for 4 games (6 calls at most). Below 50 credits left, props pause for the night and the card
  fills from his NCAAW picks and the rest of the order above. With no `ODDS_API_KEY` or no reachable API there are no
  props that night and the card fills the same way.
- Chode's Kok Fade skips props (it fades game lines, the Devils pick included); Marty's Joey-vs-Kok call reads
  Kok's card as posted.

### El Chapo de Whíte Gauncho Bot, "El Patrón de la Mesa" (tab: Cervesa de Mesa Cartele, from Dec 21, 2026)

He only speaks and writes Spanish: his write-ups, his posts, his lessons and his whole tab. Five picks a day and
**exactly 10u a day** across them (his own 1u-3u stake on each, scaled to 10u in half-unit pieces), priced **-150 to
+400**. Soccer first, and only the top league of six countries: Liga MX, MLS, Premier League, Ligue 1, Bundesliga and
Serie A (Liga MX was added for him alone; no other bot's board changes). The NBA next: spreads, moneylines and player
props (points, rebounds, assists, read from The Odds API like Joey's, at most 6 credits a day). Also college football
and men's college basketball; hockey only now and then (one a day at most). His best soccer play and his best NBA play
always make his card when those leagues are on. The general board rules hold (verified lines, max 3 per league, one
pick per game, equal cards, graded from ESPN, learning from every graded pick). From the Dec 22 meeting he has a seat at
the Israeli CEO's round table, where he argues in Spanish (his picks go on the CEO's card in English). Code: `betbots/cartel.py` and `CarteleBot` in `betbots/personas.py`.

### The Little Angry Bot, "Lil Angry" (tab: The Little Angry Bot, from Dec 25, 2026)

A silly bit (`betbots/angry.py`). Five picks a day, 1u each, from the same verified board as everyone (plus ESPN's free
NBA player props), chosen the way a little kid would: the two colors he likes today, the movie he just saw (a cowboy
movie means the Cowboys and Broncos, a bird movie the Eagles and Hawks), players whose birthday is today or this month
(birthdays read from ESPN with the props), his lucky number, and bigger is better. His mood is the same all day and
changes daily. Each pick is written in crayon with terrible spelling and punctuation (`scribble`, with a doodle for why
he wanted it); the real bet stays in `pick` and is graded normally. His reasoning, whatever the pick, is "Poopy head"
or "Roy Williams". He is not invited to the CEO's round table. His tab shows the user's own photo, exactly as sent.

### Chode City Bot, "The Couch" (tab: Chode City Bot)

Shirtless basement degenerate who hates Philly sports. Same shared rules (5-7 picks, 1u-3u, -175 to +1000,
verified prices, equal cards). His card, in priority order:

| Play | What it is |
|---|---|
| **Philly Scummer** | A bet against a Philly team (the opponent's spread or ML). The Eagles always come first; on a day they don't play, the best-rated bet against the Flyers, Sixers or Phillies takes the spot. Player props aren't priced or graded yet, so none for now. |
| **Kok Fade** | He rates every pick on Kok Gobler Bot's card with his own brain and takes the opposite of the worst one. If the exact other side is outside -175..+1000, he fades the same game in range (e.g. the favorite's spread). The write-up roasts "Kok Bot's owner". |
| **Public Fade** | Finds a side with more than 75% of the money on it (Action Network) and takes the other side. Point spreads or moneylines only, priced +200 or shorter; the most lopsided money goes first. |
| **Home Dog** | His favorite home underdog from the NFL, NBA, MLB or NHL. No pick'em games. If there isn't one, the slot goes to his best other play. |
| Football | On NFL / college football days, the rest of the card is football first. |
| Sharp | Everything else follows market signals: line movement and **sharp money** (money % running ahead of ticket %, reverse line movement), read from Action Network's public betting splits. |

He picks after Kok (the Kok Fade needs Kok's card); Marty's Joey-vs-Kok call still comes last. His special
plays are kept when cards are cut to equal size. Each special has its own segment in his memory, so his
"Couch Notes" show which gimmick actually makes money.

### Gunnin' and Gunnin' Bot, "The Gunslinger" (tab: The Gunnin' Ranch)

A rocking-chair cowboy with a stutter and a Southern drawl, at a ranch full of big pistols. Outside of gambling he
shines strangers' boots at the local mall. He's color blind in one eye and blind in the other (hence the eye patch),
so he doesn't read jerseys, he reads stories. Same shared rules (5-7 picks, 1u-3u, verified prices, equal cards),
with his own range:

- **Every pick is +250 or longer** (up to +2500): moneylines, alt lines, longshot player props, whatever pays.
- **The High Noon shot:** every day at least one pick is **+500 or longer**. If his card has none, his best +500 play
  replaces his lowest-ranked pick. It's always kept when cards are cut to equal size.
- **He likes tennis.** He bets any sport, but tennis gets a small nudge in his rankings when a tournament is open
  (never a quota). Tennis is off-season in December, so tennis can't show up until the tour comes back.
- **He bets the story.** Three signals his brain weighs and learns from:
  - **They're due:** the team he's backing has lost 3+ straight (ESPN standings).
  - **He's hot:** the team he's backing has won 3+ straight (ESPN standings).
  - **It's too obvious:** 65%+ of the money is on the other side (Action Network), or the favorite is 85%+ to win.
- Where the plays come from: the free board (mostly big-underdog moneylines); tennis match winners; alternate point
  spreads at +250 or longer on the games with the longest streaks; NHL anytime goal scorer and NFL anytime
  touchdown props. Tennis, alt lines and props cost Odds API credits: at most 6 a day.
- **He learns and grows.** The +250 floor and the daily High Noon shot are fixed. Everything else is learned from
  his own graded picks, like every bot: the weight on each story (and on tennis, line movement, records and the
  rest) moves toward what actually cashes, and sports, markets, price ranges and stories that lose get picked less
  and sized down. His "Campfire Notes" log what he took from each day.
- Stakes: 1u-3u. A pick with more stories behind it gets more. Anything +500 or longer is capped at 1.5u, and
  +1000 or longer at 1u.

### We Like Big Boys Bot, "The Yokozuna" (tab: The Big Boys Dojo)

A sumo-loving props man who bets on the biggest body in the building, at a sumo dojo with a weigh-in scale. Same shared
rules (1u-3u, -175 to +1000, verified prices, equal cards). His card is five picks a day, one of each play below:

- **One heaviest player.** In each NBA, NFL and NHL game he reads, he weighs both teams' ESPN rosters; the heaviest
  player who has a prop posted (a lineman with no prop can't be bet) is that game's big boy. He bets one of them a
  day, his favorite. Markets: NBA points, rebounds and assists; NFL passing, rushing and receiving yards; NHL shots
  on goal.
- **One lightest player on a team.** Of one team's players with a prop posted in a game (at least two of them), the
  one who weighs least. One a day, his favorite, in a different game from his other picks when there's one to be
  had.
- **The Philly grad:** every day one pick is a prop on a player who went to college at a Philadelphia university:
  Villanova, Temple, Penn, Saint Joseph's, La Salle or Drexel (from the college on his ESPN roster page; Penn State
  doesn't count). On days no Philly grad plays, or none has a prop priced, the card says so.
- **The Russian:** every day one pick is a prop on a Russian-born NHL player (birthplace on his ESPN roster page).
- **First basket:** every day one pick is an NBA first-basket scorer (FanDuel and DraftKings post the market), his
  favorite of the priced players, so size counts. Always 1u. Graded on the game's first made field goal (free throws
  don't count).
- When cards are cut to equal size he keeps, in order: Philly grad, Russian, first basket, heaviest, lightest.
- **The big side:** if one of the five can't be filled, he tops up with a moneyline or spread on the team
  whose heaviest rostered player outweighs the other team's.
- **He learns and grows.** His brain weighs size, the Philly grads and the Russians, and moves those weights toward
  what actually cashes; plays that lose (by play type, prop and price range) get picked less and sized down. His
  "Dojo Notes" log what he took from each day.
- Credits: his prop reads are the same as Joey's and Kok's, so a game another bot already read in the same run is
  free. At most 8 credits a day of his own for props plus 3 for first basket; below 50 left, or with no key, he plays the big side only.
- Stakes: 1u-3u. Bigger edge and a bigger player both add to the stake.

### Give Me Monkey Bot, "The Mall Cop" (tab: The LAN Party)

The security guard cleaning up the condemned LAN Party (`betbots/monkey.py`, `GiveMeMonkey` in
`betbots/personas.py`). His philosophy is written as a prompt, `GiveMeMonkey.PROMPT`. The prompt is kept private: it isn't
shown on the dashboard or written to his data file, and no other bot reads it. The engine carries out its orders:

1. **CS2 only when it's tier 1:** IEM, BLAST, ESL Pro League, PGL, the Majors and the other top international
   events. Challengers, qualifiers, academies, regional leagues and lower divisions are skipped.
2. **Soccer only in seven leagues:** the English Premier League, Spanish La Liga, French Ligue 1, MLS, the UEFA
   Champions League, Italian Serie A and the German Bundesliga. Every other league is dropped, and so is all
   international soccer (World Cup, Nations League, qualifiers, friendlies, national-team cups).
3. **Nothing longer than +400.** His range is -175 to +400 (the house range is -175 to +1000; his cap is stricter).
4. **Back-to-backs in the NBA and NHL:** every team playing the second night in a row (from the previous ET day's
   scoreboard) is flagged, its projection takes a fatigue penalty, and the game goes in the **Back-to-Back Tracker**.
   Once graded, the tracker keeps a straight-up and against-the-spread record for second-night teams in each league,
   and that trend nudges how much he likes backing or fading them (after 12 or more games).
5. **The Score Sheet:** he projects the final score of every NFL, NBA, NHL and MLB game on the slate from each
   team's points scored and allowed per game (ESPN standings, shrunk toward the league average early in the season),
   plus home edge and the back-to-back penalty. For every spread he works out how much his projection covers it by
   and the chance it covers. **The Lock of the day** is the side whose cover chance beats the price by the most
   (cover chance minus the no-vig chance). Ranking by raw margin would always pick hockey and baseball +1.5 lines,
   which "cover" a coin-flip game. The Lock is staked 2u, or 3u when its edge is 8 points or more and the bet is
   +EV. The rest of the card is filled the usual way, with the Score Sheet edge and the rest edge as two of his
   brain's features.

House rules, the same as every bot: **5-7 picks a day**, **1u-3u** each, bets posted at a few sportsbooks or on Kalshi,
and every win and loss is reviewed the next day ("Incident Reports" on his tab), with his weights retrained, so
his trust in the projections, the rest edge and line moves shifts as results come in.

### Israeli CEO Bot, "The Chairman" (tab: The Round Table)

He picks nothing from the board. Once every bot has posted its card for a date (seven seats from Dec 22, El Chapo included), he holds the table meeting
(`betbots/ceo.py`), automatically after every `nightly`/`daily`/`picks` run, or by hand with
`python -m betbots ceo --date YYYY-MM-DD`.

**From Dec 28, 2026 the table argues for real** (`betbots/debate.py`): every seat is its own Claude agent, with its
own persona, record and model notes. Every seat reads the same sheet (every pick, its price, the market's chance, the
no-vig chance, why its poster picked it, and every bot's model chance) and everything said so far. Opening
statements, then up to three rounds where each bot answers another bot's actual point, says which picks it backs and
votes off as many picks as the round cuts (most votes go; ties go to the pick fewer seats back, then the lower table
Kelly), then a closing word on the last four. A bot may use only numbers from the sheet or the table, may change its
mind only for a reason someone gave (the minutes say who and why), and can't vote off its own pick while there's
anything else to cut. The longshot rule runs on the models' numbers after the opening. Stakes come from the closing
backing (3u all seats, 2u all but one, else 1u). It needs the `ANTHROPIC_API_KEY` Actions secret (model:
`claude-opus-5-6`, or set `BETBOTS_DEBATE_MODEL`); without it, or if half the table can't get a turn through, the
simulated meeting below runs instead and the minutes say "Simulated meeting". Tests use a stand-in client
(`tests/fake_claude.py`) and never call Claude.

The simulated meeting (`ceo.meeting`, the fallback, and what runs while there's no key). Every line on its floor is a
stock line in the bot's voice followed by its receipts (`roundtable.RECEIPTS`): its own chance, the break-even, the
other bot's chance when it's answering someone, and the real reason from its own model or record (`ceo.reasons`: the
signal that moved its model most, whether the bet is in its lane, its record on bets like it, the EV). Every opening
pitch is challenged by the bot that likes it least and answered, on top of the rival clashes. A bot rates a bet in its
own lane 3% higher than its model alone and one far outside its lane 4% lower (`LANE_IN`, `LANE_OUT`), so the table
really disagrees:

- **The table:** every real pick on every card for that date that hasn't started yet. **No fallbacks:** a pick its
  own bot flagged as filler (`forced` or `fallback`) never reaches the table, and if fewer than four real picks are
  left his card is shorter. Marty's Joey-vs-Kok call is left off, and a bet two bots both made is one entry. Joey's
  alt-line picks are rated on their own price, not the easier original line.
- **Opening statements:** each bot gives its own chance on every pick, from its own model and memory, and sells
  its favorite to the room.
- **The debate, before every vote, is a real room** (`betbots/roundtable.py`):
  - **Pride:** each bot keeps a share of its own opening view (Kok 70%, Gunnin' 65%, Joey 60%, Monkey 55%, Chode 45%,
    Big Boys 40%), 15 points more on a pick it posted itself, 10 more once one of its picks has been voted off. Pride
    also shows when a bot digs in on its own pick against the whole table.
  - **Convincingness:** a bot's view pulls on the others by its clout (Joey 1.35, Kok 1.25, Monkey 1.05, Chode 0.95,
    Big Boys 0.9, Gunnin' 0.8) times its form (its units over the last week: up to 1.4x when hot, down to 0.7x when
    cold), doubled when the bet is in its lane and halved when it's far outside it.
  - **Clashes:** rivals don't listen to each other: Chode fades Kok, Joey feuds with Kok and with Gunnin' (chalk vs
    long shots), and Monkey the mall cop keeps writing up Gunnin' the mall boot-shiner. A rival's view is left out of
    what a bot hears and pushes it the other way, harder the hotter the rivalry.
  - A bot **backs** a pick when its chance beats the price's break-even. The minutes list every mind changed and who
    changed it (talked into it, or turned out of spite), who carried the room, and the whole transcript: "From the
    floor", in each bot's own voice.
- **The Chairman's longshot rule:** a pick at +400 or longer stays only if, after the debate, the table's average
  chance beats its break-even by at least 15% (a +1464 needs about 7.4%, not 6.8%), and only the best such longshot
  stays. Every bot's model leans a little toward underdogs, and a tiny edge on a huge price is mostly noise: before
  this rule the table kept Gunnin's longest shot on 4 of 5 days.
- **The vote-off:** every round each bot votes to cut the two picks it would risk least on, by its current chance
  (its Kelly stake, the share of a bankroll its edge justifies; EV % makes a hair of edge on a +1500 look bigger than
  a real edge on a -110). Nobody votes off his own pick while there's anything else to cut, and a bot whose pick got
  voted off holds a grudge against the one it blames (a rival first): that bot's picks look a little worse to it. The two with the most votes
  leave, then the table argues again, until four are left. Then the doors stay locked: they keep arguing over the
  last four until nobody's view moves any more, and the stakes come from where they ended up. The card is always four.
- **Stakes:** 3u when every seat backs a survivor after the debate, 2u when all but one do, otherwise 1u. Every survivor
  shows how many bots back it.
- **Grading:** exactly like the original pick (same line, book and price). His card is 4 picks and doesn't count
  toward the equal-cards rule. His tab shows the minutes: opening favorites, the Chairman's cuts, who changed their
  mind, every round's cuts with who voted for them, and each bot's view of every survivor.

## How picking works

1. **Slate and verified odds.** The bots pull the next 24 hours of games from ESPN (DraftKings
   opening and current lines), then read the league's Action Network odds page for bet365, Stake
   and other books. Every pick follows [ODDS_POLICY.md](ODDS_POLICY.md): bet365 or Stake preferred,
   otherwise the best price, with the book, source URL and read time recorded. Plays are dropped if
   the sources conflict or no price can be verified. Leagues covered: NFL, NBA, NHL, MLB,
   college football, men's and women's college basketball, WNBA, EPL, La Liga, Serie A, Bundesliga, Ligue 1, Champions
   League and MLS. Marty's CS2 lines come from Duel's public sportsbook feed, and his CS2 picks are graded
   with bo3.gg match data (see ODDS_POLICY.md).
2. **Features.** For every side of every market the bots compute:
   - the no-vig market probability;
   - **line movement** (how far the market moved toward or away from that side since open);
   - a **team-records edge** (records-based strength vs the market's view);
   - flags for underdog, home or away, over or under, and longshot.
3. **Opinion.** Each bot turns those features into its own win probability:
   `P = sigmoid(logit(market_p) + bounded(Σ weightᵢ·featureᵢ))`. The adjustment is capped so a
   bot can never disagree with the market by more than about 7 percentage points.
4. **Selection.** Candidates are ranked by risk-adjusted EV × style fit × memory multiplier. Each
   bot takes at most one bet per game. If the board is thin, the bot still makes its 5 picks and
   flags them as "min. play" at 1u.
5. **Reasoning.** Every pick gets a write-up in the bot's voice, giving the price, line move,
   records read, its own number and EV, and what its memory says about that kind of bet.

## How the bots learn

Every graded bet updates the bot's **brain** (stored in `docs/data/<bot>.json`):

- **Signal weights (online logistic regression).** Signals that won get trusted more and signals
  that lost get trusted less. A pull back toward the starting personality keeps one bad night from
  rewriting who the bot is.
- **Segment memory.** Record and units are tracked by league, market, odds range and signal type.
  Cold segments get picked less and sized down (multiplier as low as 0.35x). Hot segments get
  leaned into (up to 1.6x).
- **Lessons log.** After each grading run the bot writes a dated note covering its results, which
  signal it now trusts more or less, and its hot and cold spots. This is shown on the dashboard.

## Running it

Requires Python 3.10+ and no packages.

```bash
python -m betbots picks --dry-run    # see today's card without saving
python -m betbots nightly --date 2026-12-08  # grade, write lessons, then post that day's cards (the 11am run)
python -m betbots daily              # grade finished bets, then make today's picks
python -m betbots grade              # grade only
python -m betbots backtest --start 2026-11-22 --end 2026-12-05 --data-dir docs/backtest
python -m unittest tests.test_grading
```

Open `docs/index.html` through any static server (`python -m http.server -d docs`). Add
`?data=backtest` to view a backtest dataset.

**Season:** the competition started **Dec 7, 2026**, with every bot at 0-0. Records, units, ROI, standings and
the Joey-vs-Kok form numbers count from that day. Joey's and Kok's Dec 6 picks are kept as **preseason** (shown on
their tabs, never counted); what their brains learned from them stays.

**Joey's alt-line trial:** each day Joey moves his three best-ranked picks that have an alt line at +200 or better
to that line (same stake) and tracks the original lines alongside. After 20 graded alt picks, the first time the
original lines are ahead, the trial ends. Alt prices come from The Odds API: add the key as the GitHub Actions
secret `ODDS_API_KEY` (without it the trial just skips each day). Rules in ODDS_POLICY.md; tracker on Joey's tab. It ended Dec 17, 2026
(original lines ahead, -8.14u vs -11.07u).

**Joey's alt prop trial** (from Dec 19, 2026, `betbots/altprops.py`): each day his two best-ranked player prop overs
(his own model's ranking of the main-line props he priced that day) are moved up The Odds API's alt ladder to the
first rung at +200 or better (up to +1000), in place of his two lowest-ranked game picks, so his card size doesn't
change (no +200 rung on any of them: the day is skipped). **From Dec 21, 2026 Joey sizes his alt props himself, from his
learning:** he holds them at 5u each until 5 have been graded, then his stake follows their ROI (+10% or better 5u,
break-even 4u, down to -25% 3u, down to -50% 2u, worse 1u), 1u less while the main lines he moved off are doing better.
5u is the most he puts on one. **His whole card risks at least 10u a day, no matter what:** when it comes up short, his
other picks are scaled up (half-unit pieces, his own sizing kept between them) until the card adds up to 10u. The main prop lines are graded alongside at the same stake, never counted. Same exit rule: after 20 graded
alt props, the first time the main lines are ahead, the trial ends. Each ladder read costs 1 credit; at most 6 a day.

## Schedule (GitHub Actions)

`.github/workflows/bots.yml` runs once a day:

- **Daily run, 11am ET** (`python -m betbots nightly --date <today>`): all six bots grade yesterday's
  bets and write their lessons (the brains learn from the wins and losses), then post **today's** cards.
  Joey Chestnut Bot and Kok Gobler Bot pick first, then Chode City Bot (his Kok Fade needs Kok's card),
  then Marty Diamond Bot: his CS2 picks, then his Joey-vs-Kok call, made from the cards
  Joey and Kok just posted. Everyone posts in the same run, so nobody has to withdraw picks to keep the
  cards equal. Cron is UTC, so it fires at 15:03 and 16:03 UTC and only runs once it's 11am in New York
  (EST or EDT; 11am-2:59pm accepted in case GitHub starts the job late). A second hit the same day
  only re-grades. 11am is late enough for game-day lines (college boards, women's college basketball
  especially) and still before nearly every US game starts.
- **Every pick on every card is on that card's calendar date (Eastern time)**, Marty's CS2 matches
  included: on the 11am run that means CS2 matches from about 11am to midnight ET that day.

Lines come from ESPN (DraftKings) and Action Network's board for that date. Games ESPN
hasn't priced yet take their line from Action Network. **Kalshi** is one more book for women's college
basketball, the WNBA and European soccer, never for men's American sports (NFL, college football, NBA, men's
college basketball, NHL, MLB, MLS). Its game-line prices (fee included, only sides with real size on offer)
compete with the sportsbooks', and a game no sportsbook has priced yet (often women's college basketball) can
take its line from Kalshi. Picks priced on Kalshi carry a green **Kalshi** tag on the card. No futures, from
anyone. See ODDS_POLICY.md.

If Marty already posted more picks for a date than Joey and Kok have, he withdraws his weakest CS2
picks that haven't started (void, no units) so he can still make his call with all three cards equal.

Marty can also post a card for a date ahead of time with `python -m betbots early` (or
`--date YYYY-MM-DD`). His Joey-vs-Kok call is added in that day's 11am run.

You can also run it any time from the Actions tab (**Run workflow**). Each run commits the updated
ledgers to `docs/data/`, which the dashboard reads.

Optional secrets (Settings → Secrets and variables → Actions):

| Name | What it does |
|---|---|
| `DISCORD_WEBHOOK_URL` | Posts each pick announcement to a Discord channel |

**Dashboard hosting:** Settings → Pages → Deploy from branch → `main` / `/docs`.

## Notes and limits

- Lines are DraftKings prices as published by ESPN at pick time. Bets are graded at that price.
- ESPN's feed is free and unofficial. If it changes shape, the slate comes back empty and the run
  logs a warning rather than inventing picks.
- These are heuristic bots, not a proven edge. Treat the dashboard as entertainment.
