// Ground-contact check for anything that walks, rolls or rides in a page's scene.
// Usage: node check_ground.js <page url> <css selector of the moving element's picture> <ground y in the SVG's units> [seconds=16]
// Samples the element's lowest point 40 times across the loop and fails if it is ever more than 1 unit off the ground.
const { chromium } = require('playwright');
(async () => {
  const [url, sel, groundArg, secsArg] = process.argv.slice(2);
  const ground = +groundArg, secs = +(secsArg || 16), N = 40;
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1280, height: 900 } });
  await p.goto(url); await p.waitForSelector(sel); await p.waitForTimeout(800);
  let worst = 0, bad = [];
  for (let i = 0; i < N; i++) {
    const r = await p.evaluate(s => {
      const el = document.querySelector(s), svg = el.ownerSVGElement, m = svg.getScreenCTM().inverse(), b = el.getBoundingClientRect();
      const pt = svg.createSVGPoint(); pt.x = b.left + b.width / 2; pt.y = b.bottom; return pt.matrixTransform(m).y;
    }, sel);
    const off = Math.abs(r - ground); worst = Math.max(worst, off);
    if (off > 1) bad.push(`t=${(i * secs / N).toFixed(1)}s bottom=${r.toFixed(1)}`);
    await p.waitForTimeout(secs * 1000 / N);
  }
  await b.close();
  console.log(bad.length ? `FAIL: off the ground ${bad.length}/${N} samples (worst ${worst.toFixed(1)} units)\n` + bad.join("\n") : `PASS: on the ground in all ${N} samples (worst ${worst.toFixed(2)} units)`);
  process.exit(bad.length ? 1 : 0);
})();
