// Record check: every pick list marked as the whole history must add up to the record shown on the same tab.
// Usage: node check_records.js [page url]   (serve docs/ first: cd docs && python3 -m http.server 8790)
// Each tab's record carries data-record="W-L-P"; a full history list carries data-scope="all" data-tally="W-L-P".
// A tab with a record and a pick history that has no data-scope="all" tally fails too (a partial list needs a
// visible "last N" label and is listed for a look). Prints PASS or FAIL per tab.
const { chromium } = require('playwright');
(async () => {
  const base = (process.argv[2] || 'http://localhost:8790/?xmas=0').split('#')[0];
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1280, height: 900 } });
  await p.goto(base); await p.waitForTimeout(1500);
  const tabs = await p.$$eval('[id^="tab-"]', els => els.map(e => e.id.slice(4)));
  let bad = 0;
  for (const t of tabs) {
    await p.goto('about:blank'); await p.goto(`${base}#${t}`);              // the page reads its tab on load
    await p.waitForFunction(t => document.getElementById('tab-' + t).children.length, t); await p.waitForTimeout(400);
    const r = await p.evaluate(t => {
      const el = document.getElementById('tab-' + t);
      const rec = [...el.querySelectorAll('[data-record]')].map(e => e.dataset.record);
      const all = [...el.querySelectorAll('[data-scope="all"][data-tally]')].map(e => e.dataset.tally);
      const lists = [...el.querySelectorAll('h3')].filter(h => /hapend|resultados|results|history/i.test(h.textContent)).map(h => h.textContent.trim());
      return { rec, all, lists };
    }, t);
    if (!r.rec.length && !r.lists.length) continue;
    const off = r.all.filter(x => !r.rec.includes(x)).concat(r.all.length && !r.rec.length ? ['(no data-record)'] : []);
    const unmarked = r.lists.length > r.all.length;
    if (off.length || unmarked) {
      bad++;
      console.log(`FAIL ${t}: record ${r.rec.join(', ')}; list totals ${r.all.join(', ') || 'none'}` +
                  (unmarked ? `; a history list (${r.lists.join(', ')}) has no full-history tally` : ''));
    } else console.log(`PASS ${t}: record ${r.rec[0]}` + (r.all.length ? `, history adds up to ${r.all[0]}` : ''));
  }
  if (!bad && !tabs.length) { console.log('FAIL: no tabs found'); bad = 1;
  }
  await b.close();
  process.exit(bad ? 1 : 0);
})();
