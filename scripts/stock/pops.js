/**
 * The icons put over real clips (factory assets/pops): Microsoft's Fluent Emoji (MIT) as sharp pictures, and the
 * Prophet's name with "peace be upon him", set from Unicode text in an open Arabic font (never drawn by an AI).
 *   npm pack @iconify-json/fluent-emoji @fontsource/amiri, unpack each, then
 *   node scripts/stock/pops.js <fluent-emoji>/icons.json <amiri>/files
 *   then crop each picture and save it as .webp.
 * Licences: assets/pops/LICENSE.txt. Nothing here runs in the app.
 */
const fs = require('fs'); const path = require('path');
const { chromium } = require('playwright');
const OUT = path.join(__dirname, '../../packages/factory/src/content_lab_factory/assets/pops');
// Our own names, where theirs is long or is used for something else here.
const THEIRS = { 'clockwise-arrows': 'counterclockwise-arrows-button', 'sleeping-sign': 'zzz', 'ocean-wave': 'water-wave', 'open-hands': 'palms-up-together' };
const DRAWN = new Set(['clock', 'calendar', 'clockwise-arrows']); // these move in parts, so reels/pops.py draws them
(async () => {
  const set = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
  const words = fs.readFileSync(path.join(OUT, 'words.txt'), 'utf8');
  const want = new Set([...words.matchAll(/^([\w-]+) \[/gm)].map((m) => m[1]).concat('battery'));
  const b = await chromium.launch(); const page = await b.newPage({ viewport: { width: 1400, height: 800 } });
  const save = async (name, html, sel) => {
    await page.setContent(`<body style="margin:0;background:transparent">${html}`);
    await page.evaluate(() => document.fonts.ready); await page.waitForTimeout(sel ? 300 : 0);
    const png = await (sel ? page.locator(sel) : page).screenshot({ omitBackground: true, ...(sel ? {} : { clip: { x: 0, y: 0, width: 600, height: 600 } }) });
    fs.writeFileSync(path.join(OUT, `${name}.png`), png);
  };
  const missing = [];
  for (const n of process.argv[4] ? [] : want) {
    if (DRAWN.has(n) || fs.existsSync(path.join(OUT, `${n}.webp`))) continue; // only new ones; delete one to draw it again
    const id = THEIRS[n] || n; const icon = set.icons[id] || set.icons[(set.aliases[id] || {}).parent];
    if (!icon) { missing.push(n); continue; }
    await save(n, `<svg width="600" height="600" viewBox="0 0 32 32">${icon.body}</svg>`);
  }
  const font = fs.readFileSync(path.join(process.argv[3], 'amiri-arabic-700-normal.woff2')).toString('base64');
  await save('muhammad', `<style>@font-face{font-family:R;src:url(data:font/woff2;base64,${font})}</style>
    <div id="a" dir="rtl" lang="ar" style="display:inline-flex;align-items:center;gap:30px;padding:90px 46px 40px;font-family:R;color:#ffe23d;line-height:1.5">
    <span style="font-size:400px">\u0645\u062d\u0645\u062f</span><span style="font-size:330px">\ufdfa</span></div>`, '#a');
  await b.close();
  console.log('missing:', missing.join(' ') || 'none');
})();
