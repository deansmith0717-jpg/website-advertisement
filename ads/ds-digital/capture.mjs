/**
 * capture.mjs — turn dsdigitalia.com into ad footage.
 *
 * Run this on your own machine (the sandbox can't reach the public web):
 *
 *   npm i puppeteer                 # one dependency
 *   node ads/ds-digital/capture.mjs
 *
 * Output (2x device pixels, ready for a 1080p/4K edit):
 *   assets/shots/home-full.png       full homepage
 *   assets/shots/home-hero.png       just the hero block
 *   assets/shots/services-full.png
 *   assets/shots/packages-full.png
 *   assets/shots/work-full.png
 *   assets/shots/software-full.png
 *   assets/shots/mobile-home.png     iPhone-sized view of the hero
 *   assets/shots/layout.json         element boxes in page coordinates
 *
 * Re-run it whenever the site changes; the video build reads from the same folder.
 */

import puppeteer from 'puppeteer';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const OUT = path.join(HERE, 'assets', 'shots');

const CONFIG = {
  BASE: 'https://www.dsdigitalia.com',
  viewport: { width: 1920, height: 1080, deviceScaleFactor: 2 },
  settleMs: 900,
  pages: [
    { name: 'home', path: '/', wait: 1200 },
    { name: 'services', path: '/services' },
    { name: 'packages', path: '/packages' },
    { name: 'work', path: '/work' },
    { name: 'software', path: '/software' },
  ],
  /** element boxes recorded into layout.json (page coordinates) */
  boxes: {
    home: [
      { key: 'h1', selector: 'h1' },
      { key: 'sections', selector: 'main h2', all: true },
      { key: 'ctas', selector: 'a[href*="contact"]', all: true, max: 6 },
    ],
  },
};

fs.mkdirSync(OUT, { recursive: true });

const browser = await puppeteer.launch({ headless: 'new', args: ['--no-sandbox'] });
const page = await browser.newPage();
await page.setViewport(CONFIG.viewport);

// kill animation so the captures are repeatable
await page.emulateMediaFeatures([{ name: 'prefers-reduced-motion', value: 'reduce' }]);

const settle = async (extra = 0) => {
  await page.evaluate(() => document.fonts.ready);
  await new Promise((r) => setTimeout(r, CONFIG.settleMs + extra));
};

const layout = {};

for (const p of CONFIG.pages) {
  const url = CONFIG.BASE + p.path;
  console.log('→', url);
  await page.goto(url, { waitUntil: 'networkidle2', timeout: 60000 });
  await settle(p.wait ?? 0);

  await page.screenshot({ path: path.join(OUT, `${p.name}-full.png`), fullPage: true });
  await page.screenshot({ path: path.join(OUT, `${p.name}-viewport.png`) });

  const specs = CONFIG.boxes[p.name] ?? [];
  if (specs.length) {
    layout[p.name] = { pageH: await page.evaluate(() => document.body.scrollHeight), boxes: {} };
    for (const spec of specs) {
      const data = await page.evaluate((sel, all, max) => {
        const els = [...document.querySelectorAll(sel)];
        const list = (all ? els : els.slice(0, 1)).slice(0, max ?? 999);
        return list.map((el) => {
          const r = el.getBoundingClientRect();
          return {
            x: Math.round(r.left + window.scrollX),
            y: Math.round(r.top + window.scrollY),
            w: Math.round(r.width),
            h: Math.round(r.height),
            text: (el.textContent ?? '').trim().slice(0, 90),
          };
        });
      }, spec.selector, !!spec.all, spec.max ?? 999);
      if (data.length) layout[p.name].boxes[spec.key] = spec.all ? data : data[0];
    }
  }
}

// hero close-up + a phone-sized capture of the same page
await page.goto(CONFIG.BASE, { waitUntil: 'networkidle2' });
await settle(1200);
await page.screenshot({ path: path.join(OUT, 'home-hero.png'), clip: { x: 0, y: 0, width: 1920, height: 1080 } });

await page.setViewport({ width: 430, height: 932, deviceScaleFactor: 3, isMobile: true });
await page.reload({ waitUntil: 'networkidle2' });
await settle(1000);
await page.screenshot({ path: path.join(OUT, 'mobile-home.png'), fullPage: false });

fs.writeFileSync(path.join(OUT, 'layout.json'), JSON.stringify(layout, null, 2));
await browser.close();
console.log('\nDone →', OUT);
