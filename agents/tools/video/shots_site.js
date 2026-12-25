// Full-page screenshots of the built site, phone and desktop, for review.
//   node shots_site.js http://127.0.0.1:4173 outdir
const puppeteer = require('puppeteer-core');
const path = require('path');
const fs = require('fs');
const BASE = process.argv[2] || 'http://127.0.0.1:4173';
const OUT = process.argv[3] || 'siteshots';
fs.mkdirSync(OUT, { recursive: true });
const PAGES = [
  ['home', '/'], ['features', '/features'], ['signup', '/login?mode=signup'], ['signin', '/login'], ['contact', '/contact'],
];
(async () => {
  const browser = await puppeteer.launch({
    executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    headless: 'new', args: ['--no-sandbox', '--hide-scrollbars', '--font-render-hinting=none'],
  });
  for (const [mode, vp] of [['phone', { width: 390, height: 844, deviceScaleFactor: 2, isMobile: true, hasTouch: true }], ['desktop', { width: 1280, height: 900, deviceScaleFactor: 1 }]]) {
    for (const [name, route] of PAGES) {
      const page = await browser.newPage();
      await page.setViewport(vp);
      if (vp.isMobile) await page.setUserAgent('Mozilla/5.0 (Linux; Android 13; SM-A135F) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36');
      const errors = [];
      page.on('pageerror', e => errors.push(e.message));
      page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
      await page.goto(BASE + route, { waitUntil: 'networkidle0', timeout: 60000 });
      await page.evaluate(() => document.fonts.ready);
      // the home page scrolls inside a div, so measure that instead of the body
      const h = await page.evaluate(() => {
        const sc = document.querySelector('#root > div');
        return Math.max(document.documentElement.scrollHeight, sc ? sc.scrollHeight : 0);
      });
      // let scroll-in animations fire
      await page.evaluate(async () => {
        const sc = document.querySelector('#root > div');
        const el = sc && sc.scrollHeight > sc.clientHeight ? sc : document.scrollingElement;
        for (let y = 0; y < el.scrollHeight; y += 500) { el.scrollTo(0, y); await new Promise(r => setTimeout(r, 120)); }
        el.scrollTo(0, 0); await new Promise(r => setTimeout(r, 400));
      });
      await page.setViewport({ ...vp, height: Math.min(h + 20, 16000) });
      await new Promise(r => setTimeout(r, 600));
      await page.screenshot({ path: path.join(OUT, `${mode}-${name}.png`), fullPage: false, type: 'png' });
      const words = await page.evaluate(() => (document.body.innerText || '').split(/\s+/).filter(Boolean).length);
      console.log(`${mode}/${name}: height ${h}px, ${words} words${errors.length ? ', ERRORS: ' + errors.slice(0, 3).join(' | ') : ''}`);
      await page.close();
    }
  }
  await browser.close();
})();
