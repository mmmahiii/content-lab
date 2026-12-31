/**
 * The ready-made drawings (factory assets/stock.json.gz): Noto Emoji's objects, each with the pen line
 * round it that everything else in a reel has.
 *   npm pack @iconify-json/noto && tar xf *.tgz && node scripts/stock/build.js package/icons.json
 * Noto Emoji is Apache-2.0 (assets/stock-LICENSE.txt). Nothing here runs in the app.
 */
const fs = require('fs'); const path = require('path'); const zlib = require('zlib');
const { chromium } = require('playwright');
const PEN = 4.4;
(async () => {
  const icons = JSON.parse(fs.readFileSync(process.argv[2], 'utf8')).icons;
  const names = {}; const want = [];
  for (const line of fs.readFileSync(path.join(__dirname, 'names.txt'), 'utf8').split('\n')) {
    const m = /^([\w-]+) = (.+)$/.exec(line.trim());
    if (!m || !icons[m[1]]) continue;
    want.push(m[1]);
    for (const n of m[2].split(', ')) names[n] = m[1];
  }
  const b = await chromium.launch(); const page = await b.newPage();
  await page.setContent('<svg id="s" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" width="512" height="512"></svg>');
  const things = {};
  for (const n of want) {
    things[n] = await page.evaluate(([body, id, pen]) => {
      const NS = 'http://www.w3.org/2000/svg'; const s = document.getElementById('s');
      s.innerHTML = `<g>${body}</g>`;
      const art = s.firstChild;
      for (let go = 0; go < 9; go++) {
        const uses = [...art.querySelectorAll('use')]; if (!uses.length) break;
        for (const u of uses) {
          const src = art.querySelector(u.getAttribute('href') || u.getAttribute('xlink:href')); const g = document.createElementNS(NS, 'g');
          for (const a of [...u.attributes]) if (!/href|^x$|^y$|width|height/.test(a.name)) g.setAttribute(a.name, a.value);
          const x = u.getAttribute('x') || 0, y = u.getAttribute('y') || 0;
          if (+x || +y) g.setAttribute('transform', `${g.getAttribute('transform') || ''} translate(${x} ${y})`);
          if (src) { const c = src.cloneNode(true); c.removeAttribute('id'); if (c.tagName === 'symbol') g.append(...c.childNodes); else g.append(c); }
          u.replaceWith(g);
        }
      }
      art.querySelectorAll('symbol').forEach((e) => e.remove());
      // One name of its own for every gradient, or two drawings in one picture borrow each other's colours.
      const used = {}; let k = 0;
      art.querySelectorAll('[id]').forEach((e) => { used[e.id] = `${id}-${k++}`; e.id = used[e.id]; });
      let html = art.innerHTML.replace(/url\(#([^)]+)\)/g, (_, q) => `url(#${used[q] || q})`).replace(/href="#([^"]+)"/g, (_, q) => `href="#${used[q] || q}"`).replace(/ xmlns(:\w+)?="[^"]*"/g, '');
      html = html.replace(/-?\d*\.\d{3,}/g, (v) => String(+(+v).toFixed(2)));
      const edge = art.cloneNode(true);
      // A glow or a shine is not part of the shape.
      const faint = (e) => { const f = /url\(#([^)]+)\)/.exec(e.getAttribute('fill') || ''); const o = e.getAttribute('opacity') ?? e.getAttribute('fill-opacity') ?? 1;
        return +o < 0.6 || (f && [...(art.querySelector('#' + CSS.escape(used[f[1]] || f[1]))?.querySelectorAll('stop') || [])].some((q) => +(q.getAttribute('stop-opacity') ?? 1) < 0.5)); };
      edge.querySelectorAll('*').forEach((e) => { if (faint(e)) e.remove(); });
      edge.querySelectorAll('defs, clipPath, linearGradient, radialGradient, mask, filter').forEach((e) => e.remove());
      edge.querySelectorAll('*').forEach((e) => {
        for (const a of ['id', 'opacity', 'fill-opacity', 'clip-path', 'mask', 'filter', 'style', 'class']) e.removeAttribute(a);
        if (e.getAttribute('fill') !== 'none') e.removeAttribute('fill');
        if (e.getAttribute('stroke') && e.getAttribute('stroke') !== 'none') e.setAttribute('stroke-width', String((+e.getAttribute('stroke-width') || 1) + pen));
        e.removeAttribute('stroke');
      });
      const back = `<g fill="#1b1b1b" stroke="#1b1b1b" stroke-width="${pen}" stroke-linejoin="round">${edge.innerHTML.replace(/ xmlns(:\w+)?="[^"]*"/g, '').replace(/-?\d*\.\d{3,}/g, (v) => String(+(+v).toFixed(2)))}</g>`;
      s.innerHTML = `<g>${back}</g>`;
      const q = s.firstChild.getBBox(); const p = pen / 2 + 0.6;
      const box = [q.x - p, q.y - p, q.width + 2 * p, q.height + 2 * p].map((v) => +v.toFixed(1));
      const big = 260 / Math.max(box[2], box[3]);
      return { svg: `<svg data-by='stock' viewBox='${box.join(' ')}'>${back}${html}</svg>`, w: Math.round(box[2] * big), h: Math.round(box[3] * big) };
    }, [icons[n].body, `s-${n}`, PEN]);
  }
  await b.close();
  const out = path.join(__dirname, '../../packages/factory/src/content_lab_factory/assets/stock.json.gz');
  fs.writeFileSync(out, zlib.gzipSync(JSON.stringify({ names, things }), { level: 9 }));
  console.log(Object.keys(things).length, 'drawings,', Object.keys(names).length, 'names,', fs.statSync(out).size, 'bytes');
})();
