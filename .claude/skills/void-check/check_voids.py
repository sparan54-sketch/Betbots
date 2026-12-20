"""Re-check every player prop the bots voided as "did not play" against ESPN's box score.

    python .claude/skills/void-check/check_voids.py          # report only
    python .claude/skills/void-check/check_voids.py --fix    # reopen wrong voids, then run: python -m betbots grade

A void is WRONG when the player shows up in the game's box score with at least one stat line: the name matched
nothing at grading time (a suffix like "Sr."/"Jr.", a nickname, a spelling) even though he played. With --fix the
pick goes back to open (result None, pl 0) so the normal grader settles it with the real stat.
Run from the repo root.
"""
import glob
import json
import os
import sys

sys.path.insert(0, os.getcwd())
from betbots import espn, props  # noqa: E402

DATA = "docs/data"


def box_names(summary):
    """Every athlete in the box score who has a stat line: {display name: team abbreviation}."""
    out = {}
    for team in (summary.get("boxscore") or {}).get("players", []) or []:
        abbr = (team.get("team") or {}).get("abbreviation", "")
        for st in team.get("statistics", []) or []:
            for a in st.get("athletes", []) or []:
                if a.get("stats"):
                    out[(a.get("athlete") or {}).get("displayName", "")] = abbr
    return out


def suspects(player, names):
    """Box score names that are the same player (fixed matcher) or share his last name (worth a look)."""
    same = [n for n in names if props.same_player(player, n)]
    last = props.bare_name(player).split()[-1:] if player else []
    near = [n for n in names if n not in same and last and props.bare_name(n).split()[-1:] == last]
    return same, near


def main(fix=False):
    reopened = 0
    for path in sorted(glob.glob(f"{DATA}/*.json")):
        try:
            data = json.load(open(path))
        except Exception:
            continue
        if not isinstance(data, dict) or "picks" not in data:
            continue
        changed = False
        for p in data["picks"]:
            final = str(p.get("final") or "")
            if p.get("result") != "void" or "did not play" not in final or not p.get("player"):
                continue
            try:
                names = box_names(espn.summary(p["league"], p["event_id"]))
            except Exception as e:
                print(f"? {os.path.basename(path)} {p['date']} {p['pick']}: box score unavailable ({type(e).__name__})")
                continue
            same, near = suspects(p["player"], names)
            tag = f"{os.path.basename(path)} {p['date']} {p['pick']}"
            if same:
                print(f"WRONG VOID  {tag}: box score has {', '.join(same)}")
                if fix:
                    p.update(result=None, pl=0.0)
                    p.pop("final", None)
                    p.pop("graded_at", None)
                    changed = True
                    reopened += 1
            elif near:
                print(f"CHECK       {tag}: same last name in box score: {', '.join(near)} (fix props.same_player if it's him)")
            else:
                print(f"ok          {tag}: not in the box score, void stands")
        if changed:
            json.dump(data, open(path, "w"), indent=1)
    if fix and reopened:
        print(f"Reopened {reopened}. Now run: python -m betbots grade")
    return reopened


if __name__ == "__main__":
    main(fix="--fix" in sys.argv)
