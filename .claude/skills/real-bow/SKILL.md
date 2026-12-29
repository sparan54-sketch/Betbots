---
name: real-bow
description: Use whenever a character on the site bows (a respectful Japanese-style bow, a thank-you bow, a greeting), or a bow already there is changed. A bow is a forward hinge at the hips with a straight back, a pause at the bottom and a slower rise, never a squash. Proves it with a check.
---

# A real bow

Why: on Dec 29, 2026 Ryemoto Tagamelder's poster "bow" was `scaleY(.8)` on his upper body. He just got shorter and
taller, and the user said plainly that it is not a bow.

## What a bow is (a standing bow, ojigi)
1. **It bends at the hips, not the waist or the neck.** The back and neck stay in one straight line, and the upper
   body tips forward as one piece. The legs and feet do not move at all.
2. **Depth:** a light bow is about 15 degrees, a respectful bow about 30, a deep one about 45. Default to about 30
   (on screen a 2D tilt of 20 to 30 degrees reads as that). Never past 50: that is a fold.
3. **Eyes go down with the head.** The head follows the spine; at the bottom the face turns toward the floor, so with
   a hat on, the brim comes down over the eyes.
4. **Hands stay put:** at the sides, together in front, or on whatever they already hold.
5. **Timing:** go down in about 1 second, hold still at the bottom for 1 to 2 seconds, then rise a little slower than
   you went down. Stand still between bows. It is calm; never bouncy.

## How to draw it on this site
- **Rig, don't squash.** Cut the figure into pieces: the still part (legs, feet, anything they stand on, plus the
  belt) and the moving upper body, head and hat. Nest them so the head rides on the torso and the hat on the head,
  then the neck and the belt can never come apart. See `ryRig()` in `docs/index.html`.
- **Torso:** `rotate()` about the hip point toward the way the figure faces, with a small `scaleY(.9)` for the lean
  toward the viewer. **Head:** a few more degrees and a little flatter. **Hat:** slides down over the eyes.
- **Nothing shows through the hinge.** Keep the belt band in the still layer, and fill or clear what sits behind the
  upper body, so no gap or ghost appears at the hip as the torso tips.
- Feet on the ground: the still layer never animates (the ground-contact skill's check covers it).
- Reduced motion: stand upright, no bow.

## Check (required before calling it done)
Serve `docs/` (`cd docs && python3 -m http.server 8790`), then for each bowing figure:
`node .claude/skills/real-bow/check_bow.js "http://localhost:8790/?xmas=0#chode" ".notice .ry-torso" ".notice .n-photo > g > image"`
`node .claude/skills/real-bow/check_bow.js "http://localhost:8790/?xmas=0#chode" ".cc-scene .ry-torso" '.cc-ry g[clip-path^="url(#ry-l"] image'`
Each must print PASS. It fails a squash with no tilt, a fold past 50 degrees, no hold at the bottom, a rise faster
than the drop, and any movement of the still lower body. The Dec 29 squash fails it ("no forward tilt ... it only
squashes to 80% height"). Then screenshot the standing pose and the deepest pose and look at them side by side.
