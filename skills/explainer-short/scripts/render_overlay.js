// node render_overlay.js <html> <outdir> <from> <to> [step]: one transparent 1080x1920 PNG per frame (calls relayout() then render(f))
// node render_overlay.js <html> <outdir> caps: light look only, every caption once in its board and close-up style
// The light look also writes s<frame>_<k>.png: extra moments inside a moving frame, averaged into motion blur.
const path = require('path'), fs = require('fs');
const puppeteer = require(path.join(__dirname, '..', 'node_modules', 'puppeteer'));
(async () => {
  try {
    const [html, out, a, b, st] = [process.argv[2], process.argv[3], +process.argv[4], +process.argv[5], +(process.argv[6] || 1)];
    fs.mkdirSync(out, { recursive: true });
    const br = await puppeteer.launch({ headless: 'new', args: ['--allow-file-access-from-files', '--font-render-hinting=none'] });
    const p = await br.newPage(); await p.setViewport({ width: 1080, height: 1920, deviceScaleFactor: 1 });
    await p.goto('file://' + path.resolve(html));
    await p.evaluate(async () => { await document.fonts.ready; await Promise.all([...document.images].map(i => i.decode().catch(() => {}))); relayout(); });
    const light = await p.evaluate(() => typeof caption === 'function');
    if (process.argv[4] === 'caps') {
      const n = light ? await p.evaluate(() => D.captions.length) : 0;
      for (let i = 0; i < n; i++) for (const s of ['b', 'c']) {
        const w = await p.evaluate((i, s) => caption(i, s), i, s);
        if (w > 860 && s === 'b') console.log(`caption ${i} is ${Math.round(w)} px wide, over 860: split it`);
        await p.screenshot({ path: `${out}/${s}${i}.png`, omitBackground: true, clip: { x: 0, y: 900, width: 1080, height: 500 } });
      }
    } else if (light) for (let f = a; f < b; f += st) {
      const sub = await p.evaluate(f => samples(f), f), id = String(f).padStart(5, '0');
      for (let k = 0; k < sub; k++) { await p.evaluate(f => render(f), f + k / sub * .5); await p.screenshot({ path: `${out}/${k ? `s${id}_${k}` : `o${id}`}.png`, omitBackground: true }); }
    } else for (let f = a; f < b; f += st) { await p.evaluate(f => render(f), f); await p.screenshot({ path: `${out}/o${String(f).padStart(5, '0')}.png`, omitBackground: true }); }
    await br.close().catch(() => {});
    setTimeout(() => process.exit(0), 1500);
  } catch (err) {
    console.error(err && err.stack ? err.stack : err);
    process.exit(1);
  }
})();
