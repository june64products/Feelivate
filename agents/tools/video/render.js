// Frame renderer: loads index.html, seeks the deterministic timeline to each
// frame time, screenshots 1080x1920 PNGs.  Usage:
//   node render.js [--from 0] [--to 450] [--fps 30] [--out frames] [--stills 0.5,1.2,...]
const puppeteer = require('puppeteer-core');
const path = require('path');
const fs = require('fs');

const args = process.argv.slice(2);
const opt = (k, d) => { const i = args.indexOf('--' + k); return i >= 0 ? args[i + 1] : d; };
const FPS = +opt('fps', 30);
const FROM = +opt('from', 0);
const TO = +opt('to', 450);
const OUT = opt('out', 'frames');
const STILLS = opt('stills', null);
const PAGE = opt('page', 'index.html');
const VW = +opt('w', 1080), VH = +opt('h', 1920);
const EVENTS_OUT = opt('events', 'events.json');
const CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const browser = await puppeteer.launch({
    executablePath: CHROME, headless: 'new',
    args: ['--no-sandbox', '--disable-gpu-vsync', '--hide-scrollbars', '--font-render-hinting=none',
           '--allow-file-access-from-files', '--disable-web-security'],
  });
  const page = await browser.newPage();
  await page.setViewport({ width: VW, height: VH, deviceScaleFactor: 1 });
  page.on('pageerror', e => console.error('PAGE ERROR', e.message));
  page.on('console', m => { if (m.type() === 'error' || m.type() === 'warning') console.error('CONSOLE', m.text()); });
  await page.goto('file://' + path.resolve(PAGE), { waitUntil: 'load' });
  await page.evaluate(() => document.fonts.ready);
  await page.evaluate(async () => { if (window.__ready) await window.__ready; });
  const events = await page.evaluate(() => window.EVENTS);
  fs.writeFileSync(EVENTS_OUT, JSON.stringify(events));
  console.log('events', events.length);
  const t0 = Date.now();
  if (STILLS) {
    for (const s of STILLS.split(',')) {
      const t = +s;
      await page.evaluate(t => window.seek(t), t);
      await page.screenshot({ path: path.join(OUT, `still_${t.toFixed(2)}.png`), type: 'png' });
      console.log('still', t);
    }
  } else {
    for (let f = FROM; f < TO; f++) {
      const t = f / FPS;
      await page.evaluate(t => window.seek(t), t);
      await page.screenshot({ path: path.join(OUT, `f_${String(f).padStart(4, '0')}.png`), type: 'png' });
      if (f % 30 === 0) console.log('frame', f, ((Date.now() - t0) / 1000).toFixed(1) + 's');
    }
  }
  await browser.close();
  console.log('done', ((Date.now() - t0) / 1000).toFixed(1) + 's');
})().catch(e => { console.error(e); process.exit(1); });
