---
name: void-check
description: Use when a bot's player prop was voided as "did not play" and the user doubts it, or after any grading run that produced a "did not play" void. Re-checks each one against ESPN's box score, fixes the name matcher if needed, and regrades the pick.
---

# Void check: was that player really out?

A player prop is voided as "did not play" when the grader can't find the player in ESPN's box score.
That also happens when he DID play but his name is written differently. For example, ESPN wrote
"Anthony Richardson Sr." while the books wrote "Anthony Richardson" (Dec 20, 2026). Never trust a
"did not play" void without checking it.

## Steps

1. From the repo root, report every "did not play" void:
   `python .claude/skills/void-check/check_voids.py`
   - `WRONG VOID`: he's in the box score. The void is a mistake.
   - `CHECK`: someone with the same last name is in the box score. Look at both names; if it's him,
     the matcher needs a fix (step 2).
   - `ok`: he's not in the box score, so the void stands.
2. If a name format beat the matcher, fix `same_player` / `bare_name` in `betbots/props.py` (every
   bot's prop grading goes through them). Add the case to `tests/test_props_names.py`, then run
   `python -m unittest discover -s tests -q`.
3. Reopen the wrong voids, then grade:
   `python .claude/skills/void-check/check_voids.py --fix`
   `ODDS_API_KEY=proxy-injected python -m betbots grade`
   The pick settles on the real stat. An alt prop's main line is regraded with it, and the trial
   tracker and the record update.
4. Commit `docs/data` (and any code), then push and check that the "Publish dashboard" run passes.
5. Tell the user the player's real stat line, the new result, and the units change. Say which voids stood.
