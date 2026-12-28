# Odds source policy (all six bots)

Joey Chestnut Bot, Kok Gobler Bot, Marty Diamond Bot, Chode City Bot, Gunnin' and Gunnin' Bot and We Like Big Boys Bot follow these rules on every pick. The rules are written as
given, and the notes under each one explain how the code enforces it.

## 1. ODDS SOURCE (mandatory)

- **Get lines by searching and reading public odds pages, for example ESPN odds, Covers, Action
  Network, Oddsshark, VegasInsider, and the league or sport's own odds pages. For Counter-Strike,
  use esports odds pages such as HLTV or Oddspedia.**
  - Each run reads two sources directly:
    - the **Action Network** odds page for the league (e.g. `actionnetwork.com/nba/odds`), which
      lists bet365, Stake, DraftKings, FanDuel, BetMGM, Caesars and more;
    - **ESPN** odds (DraftKings).
  - Covers, Oddsshark and VegasInsider are listed as acceptable sources but aren't read yet; the
    two sources above already give a named book and a cross-check.
  - **Counter-Strike 2 (Marty Diamond Bot only):** HLTV and Oddspedia refuse automated readers
    (HTTP 403), so CS2 lines come from **Duel** (duel.com), the same book the CS2 page at
    sparan54-sketch.github.io/cs2 reads. Duel's sportsbook is run by Betby, and its prematch board
    is a public JSON feed:
    - `s2.cprx.online/api/v4/prematch/brand/2482975601191952386/en/0` lists the live version
      chunks. Each chunk is fetched, and events with sport `109` (Counter-Strike) are kept.
    - Market names come from `s2.cprx.online/api/v3/descriptions/brand/2482975601191952386/markets/en`.
    - Prices are decimal and are converted to American. The book is recorded as `Duel`.
    - `source_url` is the Duel match page a person can open
      (`duel.com/sports?bt-path=/counter-strike/<category>/<tournament>/<match>-<id>`).
      `fetched_from` is the feed chunk the bot read, and `read_at` is the read time.
    - Markets Marty may bet: match winner (186), map handicap (327), single-map winner (330), map
      round handicap (331), map total rounds (332) and rounds handicap (1000317). Outrights and
      futures are skipped. Player props are skipped too, because bo3.gg's public data has no
      per-player stats to grade them with.
    - Duel is the only CS2 source, so there is no second page to cross-check. A suspended match
      or a missing or zero price is dropped.
    - Every CS2 pick must match a bo3.gg match (by team names and start time) so it can be graded
      from bo3.gg's series, map and round scores. A play with no bo3.gg match is dropped. A forfeit
      or cancelled match voids the pick, and so does a map that wasn't played.
    - If the Duel feed can't be reached, the run log says so and Marty fills his card with
      fallback picks from the sources above.
    - Joey and Kok don't bet CS2.
  - **Kalshi** (prediction exchange) is used like any other book for **women's college basketball,
    the WNBA and the European soccer leagues** (Premier League, La Liga, Serie A, Bundesliga, Ligue 1,
    Champions League). It is **never used for men's American sports** (NFL, college football, NBA,
    men's college basketball, NHL, MLB, MLS): the sportsbooks cover those. The bots read Kalshi's public market data
    (`api.elections.kalshi.com/trade-api/v2/markets?series_ticker=KX<league>GAME|SPREAD|TOTAL`).
    - Game lines only: winner, spread and total contracts for that game. No futures.
    - Its quotes go into the same comparison as the sportsbooks': bet365 or Stake first, otherwise the
      best price at the board line. Kalshi wins a pick only when it pays the most.
    - For a game no sportsbook has priced yet (common in women's college basketball), Kalshi's main
      lines become the board: for spread and total, the line priced closest to 50/50.
    - A Kalshi game must match the ESPN game by date (within a day) and both team names. Two teams
      from the same city are told apart by Kalshi's letter (e.g. "Los Angeles C" vs "Los Angeles L").
    - Price = the ask to buy that side (YES ask, or NO ask = 1 - YES bid) plus Kalshi's trading fee
      (0.07 x P x (1 - P) per contract), converted to American odds. The fee is in the price, so it
      can't flatter the number.
    - A side is only taken when at least 10 contracts are on offer at that price and the bid/ask gap
      is 8 cents or less. Otherwise it's dropped as not really tradable.
    - The book is recorded as `Kalshi`, with the market page as `source_url`, the API call as
      `fetched_from`, the read time as `read_at` and the contract ticker. The card shows a green
      **Kalshi** tag on the pick.
    - Graded from ESPN's final score like any other pick.
    - Kalshi's prices shown on Action Network are not used (no fee, no size); Kalshi is read directly.
    - Whether Kalshi's sports contracts are available depends on where you are; check before betting one.
  - **Kalshi player props** are the backup when The Odds API can't be read (out of credits, no key, or its reads
    fail). NBA points, rebounds and assists; NFL passing and receiving yards and anytime touchdowns; NHL anytime
    goals (`KXNBAPTS`, `KXNBAREB`, `KXNBAAST`, `KXNFLPASSYDS`, `KXNFLRECYDS`, `KXNFLANYTD`, `KXNHLGOAL`; see
    `betbots/kalshiprops.py`). Joey's and El Chapo's prop board, the Big Boys board (and the Philly-grad pick
    that reads it) and Gunnin's anytime props use it. Kok's shots on goal and the first-basket pick have no Kalshi
    market, so they still pause.
    - Each contract is one ladder step: "Player: 15+ points" bought YES is Over 14.5, bought NO is Under 14.5.
      The main line is the step closest to a coin flip, as for every prop.
    - Same price and tradability rules as above, and the step must have traded at least 25 contracts.
    - Matched to the ESPN game by date and both team names from the contract's own rules text.
    - Graded from ESPN's box score like every other prop.

- **No futures or outrights.** Every pick is on a single game (or match) on that day's card, so it
  settles the same day or the next. Season-long, award and tournament-winner markets are never bet,
  from any book or exchange.

- **For every pick, open the page and read the line and odds from it. Do not rely on a search
  snippet or on memory.**
  - Prices come only from the page fetched in that run. Nothing is cached between runs and nothing
    is estimated.

- **Where a page shows several books, prefer bet365 or Stake. Otherwise use the best price shown
  and record which book it was.**
  - `pricing.verify()` takes bet365 (any state) or Stake when either posts the market. Otherwise
    it takes the best price at the posted line.
  - The book is saved on the pick and shown in the announcement and on the dashboard.

- **In the ledger, record the source URL and the time you read the line.**
  - Every pick stores:
    - `source_url`: the odds page a person can open;
    - `fetched_from`: the exact URL the bot read;
    - `read_at`: the UTC time of the read;
    - `books_checked`: every book the bot saw for that market.

- **If two sources disagree on the line or price, use the one that shows a named book and a
  visible timestamp. If you can't resolve it, drop the play.**
  - DraftKings appears on both pages. If the two pages differ on DraftKings' line by a point or
    more, or on its price by more than 3 points of implied probability, the play is dropped.
    Neither page shows a per-line timestamp, so the conflict can't be resolved.

- **If you cannot find a verified price for a play, drop it. Never estimate odds.**
  - A play with no quote that has a source URL and a read time is dropped (`no verified price`).

- **Re-check the bot's odds range against the price you actually recorded.**
  - Joey Chestnut Bot, Marty Diamond Bot and Chode City Bot: **-175 to +1000**.
  - Kok Gobler Bot: **-250 to +250** (his only). Stakes stay 1u-3u.
  - The range check runs on the final recorded price after the book is chosen, not on the
    screening line. If the preferred book's price is outside the range, the play is dropped.

- **If you can't find enough verified plays to make 5, make fewer and say why. Do not pad with
  unverified picks.**
  - The bot posts only verified plays. If there are fewer than 5, the announcement says so and
    lists how many plays were dropped and why.

## Lines for a future date

The daily run (11am ET) cards the current ET date. Action Network's odds page only shows the current day,
so when a card is made for a later date (`--date`) the bots read the same scoreboard data that page is built from, asked for that date
(`api.actionnetwork.com/web/v2/scoreboard/<league>?date=YYYYMMDD`), for DraftKings, FanDuel, BetMGM,
BetRivers, Fanatics, bet365 and Stake. The source URL recorded is the league's odds page; the URL actually
read is recorded too. If ESPN has the game but no DraftKings line yet, the board line (and the opening
line, for line movement) is taken from Action Network, and the pick is still priced and verified from the
Action Network quotes under the rules above.

## Kok's nightly card: NCAAW, NHL shots props and the Devils

- **Card:** 5 women's college basketball (NCAAW) picks + 2 NHL player shots on goal over/unders ("Player Total
  Shots O/U") every night. Props are a fixed part of the card, not a fallback. Kok never bets any other sport.
- **Devils rule:** when the New Jersey Devils play, the best verified sportsbook price on the Devils takes one NCAAW
  slot: moneyline when it's -250..+250; the -1.5 puck line, at its verified price, when the moneyline is worse
  than -250; no Devils bet when the moneyline is above +250 (the slot goes back to NCAAW and his post says so).
  NHL isn't on Kalshi. The pick is marked `forced` (a rule, not an edge) and staked 1u-3u by his normal sizing.
- **Always 7 (from Dec 15, 2026):** a thin night is filled in order: more shots props (new games first, then a
  second player from a game already priced), more NCAAW, NHL game lines (one per game, not a game already on the
  card), then his best verified play from another sport (tagged `fallback`). Every fill pick is a verified price in
  his -250..+250 range. Under 7 only when nothing else is verified. The equal-cards cut keeps the mix: 6 = 4+2,
  5 = 4+1, 4 = 3+1, 3 = 2+1, 2 = 1+1, 1 = 1+0.
- **Credits:** games are priced soonest first; pricing stops once props are on the board for 4 games, or after 6
  calls (1 credit each). Credits used and left are logged each run. Below 50 credits left, props pause for the
  night ("props paused: out of Odds API credits") and the card fills without them.
- **Source:** The Odds API (`api.the-odds-api.com/v4/sports/icehockey_nhl/events/<id>/odds`, market
  `player_shots_on_goal`, region `us`), read game by game in that run (1 credit per game). The key is read from
  `ODDS_API_KEY` (a GitHub Actions secret for the daily run) and sent in the `x-api-key` header, so it never appears
  in a URL, log or ledger. Each game must match the ESPN game by both team names and start time.
- **Which line and book:** per player, the line most books post with both an over and an under. bet365 or Stake
  if either posts it (neither is in The Odds API's US region today), otherwise the best price at that line. The
  book, the API URL read (`source_url` and `fetched_from`), the read time and every book seen are recorded. The fair
  probability is that book's own over/under at that line with the vig removed. Never estimated.
- **Range:** Kok's -250..+250, checked on the recorded price.
- **One prop per player and one per game; two different players a night.**
- **Grading:** the player's shots on goal from ESPN's NHL box score for that game (the skater column `S`; ESPN's
  `SOG` column isn't filled in). Over/under against the line; a whole-number line can push. If the player doesn't
  play (not in the box score, or marked did-not-play), or the game is postponed or cancelled, the pick is void.
- **If there's no verified price source** (no key, API down, no props posted) **or no gradeable box score**, no
  props are added that night and the card fills from the rest of the order above. The run log says why.
- **Memory:** props learn only in their own segments (`Market: NHL player shots`, `NHL shots: Over/Under`,
  `NHL shots odds: <bucket>`); they don't move the signal weights Kok uses for NCAAW.

## Joey's player prop of the day

- **Card:** from Dec 15, 2026, one of Joey's picks each day is a player prop: the one he believes is most likely to
  hit. After the equal-cards cut, his lowest-ranked pick is replaced by the prop with his highest model probability
  to cash (ties: higher EV). Same card size, so equal cards hold. Never from a game already on his card or already bet.
- **Markets:** NBA `player_points`, `player_rebounds`, `player_assists`; NFL `player_pass_yds`, `player_rush_yds`,
  `player_reception_yds`; NHL `player_shots_on_goal` (the same read as Kok's props).
- **Price source:** The Odds API, event by event, region `us`, key from `ODDS_API_KEY` in the `x-api-key` header.
  Per player, the main line is the point most books post with both sides; bet365 or Stake when either posts it,
  otherwise the best price at that line. Fair probability is that book's over/under at that line with the vig
  removed. The price recorded must be inside Joey's -175..+1000 range.
- **Credits:** 1 credit per market per game read (an empty read costs nothing). Soonest games first, stopping at 6
  credits a day. An NHL game Kok's props already read costs nothing more. Below 50 credits left, no reads.
- **No verified price** (no key, API down, props not posted yet, nothing in range): no prop that day, his card stays
  as it was, and the post says why.
- **Grading:** the player's stat from ESPN's box score (NBA `PTS`/`REB`/`AST`; NFL passing/rushing/receiving `YDS`;
  NHL `S`). Not in the box score or did-not-play: void. In the NFL, a player who played but has no line in that stat
  group (no carries, no catches) counts as 0. Postponed or cancelled: void.
- **Memory:** props learn only in their own segments (`Market: player props`, `Prop: <league> <stat>`,
  `Prop odds: <bucket>`); they don't move Joey's signal weights. The alt-line trial only swaps game lines.

## Joey's Taco Tuesday special

- **Card:** every Tuesday (the card's ET date), from Dec 15, 2026, one more of Joey's picks is the Taco Tuesday
  special: the player prop he thinks is most likely to hit among Mexican or Spanish-speaking players. It replaces his
  lowest-ranked game pick, before the prop of the day takes the next one; the card size never changes.
- **Who qualifies:** the player's birthplace on his ESPN team roster is a Spanish-speaking country (Mexico, Spain,
  Argentina, Bolivia, Chile, Colombia, Costa Rica, Cuba, Dominican Republic, Ecuador, El Salvador, Equatorial Guinea,
  Guatemala, Honduras, Nicaragua, Panama, Paraguay, Peru, Puerto Rico, Uruguay, Venezuela), or he's listed in
  `TACO_PLAYERS` (US-born players with publicly documented Mexican or Spanish-speaking roots). Never inferred from
  a name.
- **Prices, markets, grading, credits:** as for the prop of the day (same markets, same main-line rule, same box-score
  grading), but only games with a qualifying player are read, up to 6 more credits. Below 50 credits left, no reads.
- **None available:** no special that Tuesday; the card keeps its game pick and the post says why.
- **Memory:** its own segment, `Play: Taco Tuesday`; it doesn't move his signal weights.

## Joey's alt-line trial

- Each day, after Joey's card is made, his three highest-ranked picks that have a verified alt line at **+200 or
  better** are moved to that alt line (two a day until Dec 14, 2026). If a top pick has none, the next one is
  tried; if fewer qualify, only those are moved.
- **Which alt line:** the first one from the original line that reaches +200 (the smallest move). Spreads move to
  a harder number for the same team; a moneyline becomes an alt spread on the same team; an over moves up and an
  under moves down. A pick already at +200 or longer isn't moved.
- **Source:** The Odds API (`api.the-odds-api.com/v4/sports/<sport>/events/<id>/odds`, markets
  `alternate_spreads` and `alternate_totals`, US books: DraftKings, FanDuel, BetMGM, Caesars, BetRivers and
  others). bet365 and Stake aren't offered there for the US, so the best price at that alt line is taken. One
  call per game on Joey's card that is checked (2 credits each). The key is sent in a request header and never
  appears in a URL, log or ledger.
- Every other rule applies: real price read that run, book, source URL, read time, -175..+1000 range (so +200 to
  +1000). An alt line without a verified price counts as unavailable, never estimated. Never Kalshi for men's
  American sports.
- **Same stake**, and the card keeps its size, so equal cards still hold. Joey's record and units use the alt
  picks; Chode's and Marty's reads use his card as posted.
- **Skip rule:** no +200 alt line on any of his picks (or no key, or the API can't be reached): he posts his
  normal card with "No alt lines available today.", and the day doesn't count toward the trial.
- **Shadow tracker:** the original line of every alt pick is stored on the pick and graded from the same final
  score at the same stake. It's tracked only. Joey's brain learns from the original line (the one his model
  rated).
- **Exit rule:** no changes until 20 alt picks are graded (win, loss or push; voids don't count). From then on,
  after every grading run, if the original lines' running units are higher than the alt lines', the trial ends
  for good and Joey stops making alt picks. The state is kept in `docs/data/joey.json` under `alt_trial`.

## Chode City Bot's special plays

- Every special play is a normal verified bet under these rules: real price, recorded book, source URL and
  read time, -175..+1000, one bet per game.
- The Kok Fade only fades Kok's game lines (moneyline, spread, total, the Devils pick included); his NHL shots props are skipped.
- **Kok Fade:** the opposite side of Kok's worst pick, at its own verified price. If that exact side is out of
  range, the fade is the best in-range play on the same game that goes against Kok's side, and the write-up
  says so.
- **Public Fade / sharp money:** public betting splits (% of tickets, % of money per side) come from Action
  Network's scoreboard data for that date; the split, the page and the read time are recorded with the pick. The Public Fade only fades a side holding more than 75% of the money (the other side's own split;
  for a spread, 100 minus this side's money), and only on a spread or moneyline priced +200 or shorter.
- **Philly Scummer:** spread or moneyline against the Eagles, or against the Flyers, Sixers or Phillies on a day the Eagles don't play. Player props are not used until a prop price
  can be verified and the result graded from a box score.
- **Home Dog:** a home underdog in the NFL, NBA, MLB or NHL, priced like any other pick. No pick'em games.

## Gunnin' and Gunnin' Bot's longshots

- **Range: +250 to +2500**, checked on the price actually recorded. At least one pick a day is +500 or longer
  (the High Noon shot). If none is verified, the card posts without one and says so.
- **Board picks** (moneylines, spreads, totals) are read and verified exactly like every other bot's.
- **Tennis match winners** (he likes tennis, so it's read first and gets a small ranking nudge, never a quota):
  The Odds API, every tennis tournament it has open (`h2h`, US books, 1 credit per
  tournament). Book choice: bet365/Stake if in range, otherwise the best price. Fair chance from the same book's
  two-way price. Graded from ESPN's ATP/WTA scoreboard (the winner flag). A walkover or a cancelled match voids
  the pick; a retirement is graded as ESPN records the winner.
- **Alt lines:** alternate point spreads from The Odds API (1 credit per game), read on the games with the longest
  win or losing streak. Fair chance from the same book's other side of that line. Graded like any spread.
- **Longshot props:** NHL anytime goal scorer and NFL anytime touchdown (1 credit per game). These markets are
  usually "Yes" only: with no "No" at the same book, the fair chance is the median book's implied chance less an
  assumed 8% margin, never better than the chosen price's own implied chance (so one book's outlier price can't
  create an edge), and the write-up says so. Graded from ESPN's box score: goals (NHL); rushing, receiving,
  return and defensive touchdowns (NFL; passing touchdowns don't count). A player not in the box score voids it.
- **Credits:** at most 6 a day, tennis first, then alt lines, then props. Below 50 left, or with no key, he plays
  the free board only.
- **The stories** (due, hot, too obvious) come from ESPN standings streaks and Action Network's public splits. They
  move his number, never the price.

## We Like Big Boys Bot's props

- **Range: -175 to +1000**, checked on the price actually recorded, like the other bots.
- **Prop prices:** The Odds API, event by event, US books: NBA `player_points`, `player_rebounds`, `player_assists`; NFL
  `player_pass_yds`, `player_rush_yds`, `player_reception_yds`; NHL `player_shots_on_goal`. These are the same reads as
  Joey's prop of the day and Kok's shots props, made through the same code, so the line, book choice (bet365/Stake if
  posted, otherwise the best price at the line most books post) and no-vig fair chance work exactly as theirs.
- **Who he bets:** only players he can find and weigh on an ESPN team roster. "Heaviest" is the heaviest player in
  that game with a prop priced. A Philly grad is a player whose ESPN college is Villanova, Temple, Penn, Saint
  Joseph's, La Salle or Drexel. A Russian is an NHL player whose ESPN birthplace country is Russia. Roster facts move
  his number (his learned weights), never the price.
- **Read order and credits:** Philly-grad games first, then NHL games with a Russian, then the rest, soonest first; at
  most 8 credits a day for props, plus up to 3 for first basket (a game already read this run by another bot is free). Below 50 credits left, or with no key,
  no props.
- **First basket:** The Odds API `player_first_basket` (US books; FanDuel and DraftKings post it), 1 credit per NBA
  game, soonest first, at most 3 games a day. The market is "Yes" only, one price per player with every starter
  listed, so the fair chance is the player's implied chance divided by the sum over every player that book lists (the
  margin taken out in proportion), never above the price's own implied chance. A board listing fewer than 8 players
  isn't used. Book choice: bet365/Stake if in range, otherwise the best price. Always 1u. Graded from ESPN's
  play-by-play: the scorer of the game's first made field goal (free throws don't count). A player who doesn't play
  voids it.
- **The big side (top-up):** moneylines and spreads from the free board, read and verified exactly like every other
  bot's, on the team whose heaviest rostered player outweighs the other team's (ESPN rosters).
- **Grading:** the player's stat from ESPN's box score, as for Joey's props. A player who doesn't play voids it; a
  postponed or cancelled game voids it.

## 1a. The one exception: Marty's Joey-vs-Kok call

- Each day Marty makes one pick on which bot, Joey or Kok, wins more units on that day's card.
  It is a **fixed house line: always -110 and 2u**. It is not a sportsbook price, and it is
  labelled that way everywhere it appears.
- It is made only after Joey's and Kok's cards are posted, and graded only after every pick on
  both cards has settled. More units wins. Equal units, including both cards fully voided, is a push.

## 2. Equal cards

- **All six bots post the same number of picks.**
  - Each bot ranks its own verified plays (up to 7), and then every card is cut to the smallest
    count. Each bot keeps its best-ranked plays.
  - Marty's count includes his Joey-vs-Kok call. Every other slot goes to CS2 first; other sports
    (fallback) only fill slots when there aren't enough verified CS2 plays. When cards are cut to match,
    his fallback plays go first, then his weakest CS2 plays.
  - CS2 lines go up a day ahead, so Marty may post his card for a date early, at the floor of
    4 plays. When Joey and Kok card that day, their cards are cut to his count plus the call, and
    the call is added to his card.
  - Marty always makes his call once Joey and Kok have carded. If his early card is already too big for
    that, he withdraws his weakest CS2 picks that haven't started (voided, no units, shown as withdrawn)
    until the cards can be equal. Games already started are never withdrawn.
  - A card is never padded to match the other bot.
  - If that leaves fewer than 5, both announcements say why.
