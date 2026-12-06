# Odds source policy (both bots)

Both Joey Chestnut and The Kok Gobler follow these rules on every pick. The rules are written as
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
  - **Counter-Strike:** HLTV and Oddspedia refuse automated readers (HTTP 403), so no CS2 line can
    be verified from them. CS2 is skipped unless an `ODDS_API_IO_KEY` is configured, in which case
    the named bookmaker's price is read from odds-api.io and recorded the same way.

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

- **Re-check the -175 to +1000 range against the price you actually recorded.**
  - The range check runs on the final recorded price after the book is chosen, not on the
    screening line.

- **If you can't find enough verified plays to make 5, make fewer and say why. Do not pad with
  unverified picks.**
  - The bot posts only verified plays. If there are fewer than 5, the announcement says so and
    lists how many plays were dropped and why.

## 2. Equal cards

- **Both bots post the same number of picks.**
  - Each bot ranks its own verified plays (up to 7), and then both cards are cut to the smaller of
    the two counts. Each bot keeps its best-ranked plays.
  - A card is never padded to match the other bot.
  - If that leaves fewer than 5, both announcements say why.
