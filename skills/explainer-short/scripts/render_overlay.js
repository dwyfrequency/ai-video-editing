// node render_overlay.js <html> <outdir> <from> <to> [step]: one transparent 1080x1920 PNG per frame (calls relayout() then render(f))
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
    for (let f = a; f < b; f += st) { await p.evaluate(f => render(f), f); await p.screenshot({ path: `${out}/o${String(f).padStart(5, '0')}.png`, omitBackground: true }); }
    await br.close().catch(() => {});
    setTimeout(() => process.exit(0), 1500);
  } catch (err) {
    console.error(err && err.stack ? err.stack : err);
    process.exit(1);
  }
})();
