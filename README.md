# The Book: Joey Chestnut Bot vs Kok Gobler Bot

Two independent sports-betting bots with their own personalities, picking styles and memories.
Each bot posts **at least 5 wagers a day** from the major sports (plus Counter-Strike 2 when a key
is added). Every bet is staked at **1u to 3u** and priced between **-175 and +1000**. A dashboard
with a tab for each bot logs every pick, grades it, and keeps a running record and unit total.

> Joey Chestnut Bot and Kok Gobler Bot are fictional bot characters, not affiliated with any real
> person who shares the name. The picks are for entertainment only.

## The bots

| | Joey Chestnut Bot, "The Don" | Kok Gobler Bot, "Mother" |
|---|---|---|
| Persona | Retired (allegedly) boss of the family | Loud, proud, flamboyant |
| Sports | All covered sports except women's college basketball | **Women's college basketball (NCAAW) only.** Falls back to other sports only when there aren't 5 verified NCAAW plays that day; those picks are tagged "fallback" |
| Philosophy | **Market follower.** Backs the side the sharp money moved toward | **Contrarian.** Fades steam to buy the inflated price on the other side |
| Price zone | -175 to +400, mostly spreads and short moneylines | +150 to +350 underdog moneylines, occasional longshots up to +1000 |
| Staking | Fractional Kelly, 1-3u. Caps at 2u during a drawdown | Bigger on short dogs, capped on longshots. Presses after 3 straight wins |
| Picks/day | 5-7, max 3 per league. **Always the same count as Kok** | 5-7, all NCAAW when possible. **Always the same count as Joey** |

## How picking works

1. **Slate and verified odds.** The bots pull the next 24 hours of games from ESPN (DraftKings
   opening and current lines), then read the league's Action Network odds page for bet365, Stake
   and other books. Every pick follows [ODDS_POLICY.md](ODDS_POLICY.md): bet365 or Stake preferred,
   otherwise the best price, with the book, source URL and read time recorded. Plays are dropped if
   the sources conflict or no price can be verified. Leagues covered: NFL, NBA, NHL, MLB,
   college football, men's and women's college basketball, WNBA, EPL, La Liga, Serie A, Bundesliga, Ligue 1, Champions
   League and MLS. CS2 comes from odds-api.io when `ODDS_API_IO_KEY` is set.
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
python -m betbots daily              # grade finished bets, then make today's picks
python -m betbots grade              # grade only
python -m betbots backtest --start 2026-11-22 --end 2026-12-05 --data-dir docs/backtest
python -m unittest tests.test_grading
```

Open `docs/index.html` through any static server (`python -m http.server -d docs`). Add
`?data=backtest` to view a backtest dataset.

## Schedule (GitHub Actions)

`.github/workflows/bots.yml` runs two jobs:

- **Pick announcement:** `13 16 * * *` (UTC). Grades open bets, makes the day's picks, commits
  the ledger and posts the announcement. **Change this cron to the time you want.**
- **Overnight grading:** `17 9 * * *` (UTC). Settles late games and updates the brains.

You can also run it any time from the Actions tab (**Run workflow**). Each run commits the updated
ledgers to `docs/data/`, which the dashboard reads.

Optional secrets (Settings → Secrets and variables → Actions):

| Name | What it does |
|---|---|
| `DISCORD_WEBHOOK_URL` | Posts each pick announcement to a Discord channel |
| `ODDS_API_IO_KEY` | Enables Counter-Strike 2 match picks (odds-api.io) |
| `ODDS_API_IO_BOOKMAKER` (variable) | Bookmaker used for CS2 prices, default `Bet365` |

**Dashboard hosting:** Settings → Pages → Deploy from branch → `main` / `/docs`.

## Notes and limits

- Lines are DraftKings prices as published by ESPN at pick time. Bets are graded at that price.
- ESPN's feed is free and unofficial. If it changes shape, the slate comes back empty and the run
  logs a warning rather than inventing picks.
- These are heuristic bots, not a proven edge. Treat the dashboard as entertainment.
