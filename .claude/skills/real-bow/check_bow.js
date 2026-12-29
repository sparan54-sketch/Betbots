// Bow check: proves a bowing figure really bows (hinges forward at the hips) and does not just squash.
// Usage: node check_bow.js <page url> <css selector of the upper-body group> [<css selector of the still lower body>]
// (serve docs/ first: cd docs && python3 -m http.server 8790)
// Steps the page's animations through one loop of the upper body (80 samples) and reads its transform:
//   FAIL if the deepest pose has no forward tilt (under 12 deg) - a scaleY squash reads as shrinking, not bowing
//   FAIL if the tilt goes past 50 deg (that is a fold, not a bow)
//   FAIL if it never holds at the bottom (under 1 s within 90% of the deepest tilt)
//   FAIL if it rises faster than it went down
//   FAIL if the still lower body moves at all (feet and legs stay planted)
const { chromium } = require('playwright');
(async () => {
  const [url, sel, still] = process.argv.slice(2);
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1280, height: 900 } });
  await p.goto(url); await p.waitForSelector(sel); await p.waitForTimeout(800);
  for (const css of process.env.EXTRA_CSS ? [process.env.EXTRA_CSS] : []) await p.addStyleTag({ content: css });
  const dur = await p.evaluate(s => parseFloat(getComputedStyle(document.querySelector(s)).animationDuration) * 1000, sel);
  const N = 80, rows = [];
  for (let i = 0; i < N; i++) {
    const t = i * dur / N;
    rows.push(await p.evaluate(([s, st, t]) => {
      document.getAnimations().forEach(a => { a.pause(); a.currentTime = t; });
      const m = new DOMMatrix(getComputedStyle(document.querySelector(s)).transform);
      const sb = st ? document.querySelector(st).getBoundingClientRect() : null;
      return { ang: Math.atan2(m.b, m.a) * 180 / Math.PI, sy: Math.hypot(m.c, m.d), still: sb && [sb.left, sb.top, sb.right, sb.bottom].map(v => +v.toFixed(2)).join(",") };
    }, [sel, still, t]));
  }
  await b.close();
  const step = dur / N / 1000, tilt = rows.map(r => Math.abs(r.ang)), max = Math.max(...tilt), minSy = Math.min(...rows.map(r => r.sy));
  const deep = tilt.filter(a => a >= 0.9 * max).length * step;
  const first = tilt.findIndex(a => a > 1), bottom = tilt.findIndex(a => a >= 0.9 * max), last = tilt.lastIndexOf(tilt.filter(a => a >= 0.9 * max).pop());
  const back = tilt.findIndex((a, i) => i > last && a <= 1);
  const down = (bottom - first) * step, up = ((back < 0 ? N : back) - last) * step;
  const fails = [];
  if (max < 12) fails.push(`no forward tilt (deepest ${max.toFixed(1)} deg${minSy < 0.95 ? `, it only squashes to ${(minSy * 100).toFixed(0)}% height` : ""}): that is not a bow`);
  if (max > 50) fails.push(`tilts ${max.toFixed(1)} deg: deeper than any standing bow`);
  if (max >= 12 && deep < 1) fails.push(`holds the bottom only ${deep.toFixed(1)} s (a bow pauses about 1-2 s)`);
  if (max >= 12 && up + 1e-6 < down) fails.push(`rises in ${up.toFixed(1)} s but went down in ${down.toFixed(1)} s (rise slower than the drop)`);
  const stills = new Set(rows.map(r => r.still)); if (still && stills.size > 1) fails.push(`the lower body moved (${stills.size} different positions)`);
  console.log(fails.length ? "FAIL: " + fails.join("; ") : `PASS: hinges ${max.toFixed(1)} deg forward, down ${down.toFixed(1)} s, holds ${deep.toFixed(1)} s, up ${up.toFixed(1)} s${still ? ", lower body still" : ""}`);
  process.exit(fails.length ? 1 : 0);
})();
