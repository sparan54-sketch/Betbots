---
name: ground-contact
description: Use whenever a page's scene gets a character, vehicle or animal that walks, rolls, rides or bounces (cartoon or a cut-out photo), or one already there is moved, resized or re-animated. Keeps wheels and feet on the ground through the whole motion and proves it with a sampled check.
---

# Ground contact

Anything that moves along the ground in a scene must touch the ground in every frame of its loop: wheels on the
grass, feet on the floor. Why: on Dec 25, 2026 The Little Angry Bot's trike at the cookout bounced with
`translateY(-3px) rotate(1.5deg)` and floated off the grass, and its turn-around jumped sideways; the user caught it.

## Rules
1. **Anchor at the contact point.** Size and place the picture so its lowest opaque pixel sits exactly on the ground
   line (crop cut-outs to their bounding box first, so there is no transparent strip under the wheels). Write the
   ground line on the element as `data-ground="<y>"`.
2. **Bounce without leaving the ground.** A ride or walk "bob" is a squash anchored at the bottom
   (`transform-box: fill-box; transform-origin: 50% 100%; scaleY(.97..1)`). Never `translateY` up and never `rotate`
   a rolling thing (a tilt lifts one wheel). A walking figure may lift a foot, but the other foot stays planted.
3. **Turn around in place.** In SVG the default transform origin is (0,0), so `scaleX(-1)` mirrors to the left of the
   anchor: add the picture's width to the x of every flipped keyframe, or it jumps by its own width at the turn.
4. **Stay where the user can see it.** Phones crop scenes drawn with `preserveAspectRatio="xMidYMax slice"`: keep the
   path inside the part a 400px-wide phone shows.
5. **Reduced motion:** park it on the ground, mid-scene.

## Check (required before calling it done)
Run the sampler over one full loop; it must print PASS:
`node .claude/skills/ground-contact/check_ground.js "http://localhost:8790/?xmas=0#hood" ".trike-lap image" 374 16`
(serve `docs/` first: `cd docs && python3 -m http.server 8790`). Then screenshot it at three moments of the loop,
including the turn, and look at them.
