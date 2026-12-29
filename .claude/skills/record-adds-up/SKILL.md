---
name: record-adds-up
description: Use whenever a bot's tab shows a record (W-L, units, win %) next to a list of its picks or results, or either one is added or changed. The list must hold every graded pick and add up to the record, or say plainly it is only the latest few. Proves it with a check on every tab.
---

# Record adds up

A record and a list of results on the same tab must agree, or the list must say it is partial. Why: on Dec 28, 2026
The Little Angry Bot's tab showed "my rekord 10-5" and right under it "wat hapend", his last 8 picks (6-2), with no
label. The record was right; the list just wasn't all of them. The user caught it, and El Chapo's "Últimos resultados"
had the same problem.

## Rules
1. **A history list next to a record shows every graded pick**, grouped by day (newest first) with each day's
   W-L and units, and ends with a total line. Build it with `byDay()` and `tallyOf()` in `docs/index.html`, over the
   same picks the record counts.
2. **The total line equals the record exactly.** Mark the record `data-record="W-L-P"` and the total
   `data-scope="all" data-tally="W-L-P"`, and say it in words on the page ("= my rekord!!", "= el récord").
3. **Units add from the stored results, unrounded** (`p.pl` has 3 decimals; `summarize()` rounds the sum once).
   Never add the rounded row values: +0.763 shown as +0.76 drifts the total by pennies.
4. **A list that is only the latest few** (the scoreboards' "Last 10" squares) carries a visible "Last 10" label
   right on it and no total that could be read as the record.
5. **Voids and pushes** are shown in the day line and the total, never silently dropped.

## Check (required before calling it done)
Serve `docs/` (`cd docs && python3 -m http.server 8790`), then run:
`node .claude/skills/record-adds-up/check_records.js "http://localhost:8790/?xmas=0"`
It must print PASS for every tab it lists and exit 0. It FAILs when a list's total differs from its tab's record, or
when a results list ("wat hapend", "resultados", "results", "history") has no full-history total. The Dec 28 page
(before the fix) FAILs on both the angry and cartel tabs. Then screenshot the list at phone width and look at it.
