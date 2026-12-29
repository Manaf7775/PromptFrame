// What a viewer can really see: measured in the finished picture, not in the style sheet.
// The same moment is photographed twice, with and without one thing. Where nothing changes, the thing is invisible, whatever its CSS says.
//   texts    all letters are switched off at once; the difference gives the contrast of every word against what is really behind it
//   objects  one object of the scene specification is hidden, then inverted: how much of its shape differs from what is behind it
//   frames   brightness of the picture, and how much of its height stays empty
// Started by core/probe.mjs; core/appearance.py turns the measurements into findings.

/* In the page: every word that is on screen now. */
function wordsNow(W, H) {
  const alpha = (e) => { let a = 1; for (let q = e; q && q !== document.documentElement; q = q.parentElement) a *= Number(getComputedStyle(q).opacity); return a; };
  const res = [], order = new Map(), range = document.createRange(), walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = walk.nextNode(); n; n = walk.nextNode()) {
    const e = n.parentElement;
    if (!n.data.trim() || !e || /^(SCRIPT|STYLE|TEMPLATE|NOSCRIPT|TITLE)$/i.test(e.tagName)) continue;
    const s = getComputedStyle(e), svg = !!e.closest("svg"), fill = svg ? s.fill : s.webkitTextFillColor || s.color;
    let block = e;
    if (svg) block = e.closest("text") || e;
    else while (block.parentElement && getComputedStyle(block).display.startsWith("inline") && block.parentElement !== document.body) block = block.parentElement;
    const first = order.get(block) || 0; // the place of a word in its line tells two equal words apart
    order.set(block, first + n.data.trim().split(/\s+/).length);
    if (s.visibility !== "visible" || fill.startsWith("url(") || (s.backgroundClip || s.webkitBackgroundClip || "").includes("text")) continue;
    const a = alpha(e);
    if (a < 0.1) continue;
    let nth = first - 1;
    const id = block.closest("[id]"), why = e.closest("[data-visibility-exempt]");
    for (const m of n.data.matchAll(/\S+/g)) {
      nth++;
      range.setStart(n, m.index); range.setEnd(n, m.index + m[0].length);
      const r = range.getBoundingClientRect();
      if (r.width < 4 || r.height < 8 || r.left < 0 || r.top < 0 || r.right > W || r.bottom > H) continue;
      const deg = svg ? 1 : e.offsetHeight ? e.getBoundingClientRect().height / e.offsetHeight : 1;
      res.push({ w: m[0], i: nth, text: block.textContent.replace(/\s+/g, " ").trim().slice(0, 80), scene: e.closest("[data-composition-id]")?.dataset.compositionId || "main", element: id && id.id !== "root" ? `#${id.id}` : block.tagName.toLowerCase(),
        color: fill, a: +a.toFixed(2), size: Math.round(parseFloat(s.fontSize) * deg), x: r.left, y: r.top, r: r.right, b: r.bottom, exempt: why ? why.getAttribute("data-visibility-exempt") : null });
    }
  }
  return res;
}

/* Compares pictures. Runs in the page itself: a second tab would put the film into the background, where it is no longer painted. */
function labCode() {
  const load = async (b64) => {
    const bmp = await createImageBitmap(new Blob([Uint8Array.from(atob(b64), (c) => c.charCodeAt(0))], { type: "image/png" }));
    const c = new OffscreenCanvas(bmp.width, bmp.height).getContext("2d", { willReadFrequently: true });
    c.drawImage(bmp, 0, 0);
    return c.getImageData(0, 0, bmp.width, bmp.height);
  };
  const LIN = Float64Array.from({ length: 256 }, (_, v) => ((v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  const lum = (r, g, b) => 0.2126 * LIN[r] + 0.7152 * LIN[g] + 0.0722 * LIN[b];
  const ratio = (x, y) => (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
  const lab = (r, g, b) => { // OKLab: equal distances look about equally different
    const [R, G, B] = [LIN[r], LIN[g], LIN[b]];
    const l = Math.cbrt(0.4122214708 * R + 0.5363325363 * G + 0.0514459929 * B), m = Math.cbrt(0.2119034982 * R + 0.6806995451 * G + 0.1073969566 * B), s = Math.cbrt(0.0883024619 * R + 0.2817188376 * G + 0.6299787005 * B);
    return [0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s, 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s, 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s];
  };
  const mid = (v) => { v.sort((a, b) => a - b); return v.length ? v[v.length >> 1] : 0; };
  const dist = (p, q, i) => Math.abs(p[i] - q[i]) + Math.abs(p[i + 1] - q[i + 1]) + Math.abs(p[i + 2] - q[i + 2]);

  window.__apWords = async (withText, without, rects) => {
    const [A, B] = [await load(withText), await load(without)], w = A.width, a = A.data, b = B.data;
    const res = rects.map(([x0, y0, x1, y1]) => {
      const [l, t, r, d] = [Math.max(0, Math.floor(x0)), Math.max(0, Math.floor(y0)), Math.min(w, Math.ceil(x1)), Math.min(A.height, Math.ceil(y1))];
      let top = 0;
      for (let y = t; y < d; y++) for (let x = l; x < r; x++) top = Math.max(top, dist(a, b, (y * w + x) * 4));
      if (top < 9) return { c: 1, n: 0, cross: 0 };
      const c = [], ground = new Map();
      for (let y = t; y < d; y++) for (let x = l; x < r; x++) {
        const i = (y * w + x) * 4;
        if (dist(a, b, i) >= 0.6 * top) c.push(ratio(lum(a[i], a[i + 1], a[i + 2]), lum(b[i], b[i + 1], b[i + 2])));
        const k = ((b[i] >> 5) << 6) | ((b[i + 1] >> 5) << 3) | (b[i + 2] >> 5);
        const g = ground.get(k);
        if (g) g.n++; else ground.set(k, { n: 1, i });
      }
      const main = [...ground.values()].reduce((p, q) => (q.n > p.n ? q : p)), L = lum(b[main.i], b[main.i + 1], b[main.i + 2]);
      let other = 0, all = 0; // a line or a shape behind the middle of the word that is clearly different from the ground
      for (let y = Math.round(t + (d - t) * 0.22); y < d - (d - t) * 0.22; y++) for (let x = l; x < r; x++) {
        const i = (y * w + x) * 4; all++;
        if (ratio(lum(b[i], b[i + 1], b[i + 2]), L) > 2) other++;
      }
      return { c: +mid(c).toFixed(2), n: c.length, cross: +(other / Math.max(1, all)).toFixed(3) };
    });
    // The picture without letters: its brightness, and the highest band of rows in which nothing is drawn
    const step = 4, rows = [], light = [];
    for (let y = 0; y < B.height; y += step) {
      let quiet = true;
      const f = (y * w + 8) * 4;
      for (let x = 8; x < w - 8; x += step) { const i = (y * w + x) * 4; if (x % 32 === 8) light.push(lum(b[i], b[i + 1], b[i + 2])); if (Math.abs(b[i] - b[f]) + Math.abs(b[i + 1] - b[f + 1]) + Math.abs(b[i + 2] - b[f + 2]) > 60) quiet = false; }
      rows.push(quiet);
    }
    for (const [, y0, , y1] of rects) for (let k = Math.floor(y0 / step); k <= y1 / step && k < rows.length; k++) rows[k] = false;
    let best = [0, 0], from = 0;
    for (let k = 0; k <= rows.length; k++) if (!rows[k]) { if (k - from > best[1] - best[0]) best = [from, k]; from = k + 1; }
    return { words: res, light: +(light.reduce((p, q) => p + q, 0) / light.length).toFixed(4), empty: best.map((k) => +((k * step) / B.height).toFixed(3)) };
  };

  window.__apObject = async (shown, hidden, inverted) => {
    const [A, B, C] = [await load(shown), await load(hidden), await load(inverted)], a = A.data, b = B.data, c = C.data, con = [];
    let shape = 0, seen = 0;
    for (let i = 0; i < a.length; i += 4) {
      const d = dist(a, b, i);
      if (d < 9 && dist(b, c, i) < 24) continue;
      shape++;
      const k = ratio(lum(a[i], a[i + 1], a[i + 2]), lum(b[i], b[i + 1], b[i + 2]));
      const p = lab(a[i], a[i + 1], a[i + 2]), q = lab(b[i], b[i + 1], b[i + 2]);
      if (k >= 1.5 || Math.hypot(p[0] - q[0], p[1] - q[1], p[2] - q[2]) >= 0.15) { seen++; con.push(k); }
    }
    return { shape, seen, contrast: +mid(con).toFixed(2) };
  };
}

const FEW = 48; // more extra looks than this are never taken; a film that needs them has long been stopped

/* Extra moments: a caption word that cannot be read gets four more looks, to tell a short transition from words that nobody can read. Inside a longer run nothing new would be learned. */
function closer(words, seen) {
  const bad = new Set(words.filter((w) => w.scene === "captions" && w.a >= 0.9 && w.exempt === null && (w.c < 3.3 || w.n < 12)).map((w) => w.t)), all = [...seen].sort((a, b) => a - b), res = [];
  for (const t of bad) {
    const k = all.indexOf(t);
    if (bad.has(all[k - 1]) && t - all[k - 1] >= 0.4 || bad.has(all[k + 1]) && all[k + 1] - t >= 0.4) continue; // two regular looks in a row: that is long enough
    for (const d of [-0.25, -0.125, 0.125, 0.25]) res.push(t + d);
  }
  return res;
}

export async function appearance(page, { W, H, moments, extra = [], end = Infinity, objects }) {
  await page.evaluate(labCode);
  await page.evaluate(() => {
    const s = document.createElement("style");
    s.textContent = `*{transition:none!important}
      html.ap-mute *{-webkit-text-fill-color:transparent!important;/* a shadow stays: it is the ground that makes such letters readable */-webkit-text-stroke-color:transparent!important;text-decoration-color:transparent!important}
      html.ap-mute svg :is(text,tspan,textPath){fill:transparent!important;stroke:transparent!important}
      .ap-hide,.ap-hide *{visibility:hidden!important} .ap-invert{filter:invert(1)!important}`;
    document.head.append(s);
    window.__apSeek = (t) => (window.__player?.renderSeek ? window.__player.renderSeek(t) : window.__player.seek(t));
    window.__apFind = (scene, sel) => {
      const id = CSS.escape(scene), host = document.querySelector(`[data-composition-id="${id}"][data-start]`) || document.querySelector(`[data-composition-id="${id}"]`);
      try { return host?.querySelector(sel) || document.querySelector(sel); } catch { return null; } // or in a layer below the scene
    };
  });
  const shot = (clip) => page.screenshot({ encoding: "base64", type: "png", optimizeForSpeed: true, captureBeyondViewport: false, ...(clip ? { clip } : {}) });
  const res = { words: [], frames: [], objects: [] };
  const seen = new Set();
  const look = async (t, more) => {
    seen.add(t);
    await page.evaluate((x) => window.__apSeek(x), t);
    const ws = await page.evaluate(wordsNow, W, H), A = await shot();
    await page.evaluate(() => document.documentElement.classList.add("ap-mute"));
    const B = await shot();
    await page.evaluate(() => document.documentElement.classList.remove("ap-mute"));
    const m = await page.evaluate((a, b, r) => window.__apWords(a, b, r), A, B, ws.map((w) => [w.x, w.y, w.r, w.b]));
    ws.forEach((w, i) => { const { x, y, r, b, ...rest } = w; res.words.push({ t, ...rest, ...m.words[i], ...(more ? { more } : {}) }); });
    if (!more) res.frames.push({ t, light: m.light, empty: m.empty });
  };
  for (const t of moments) await look(t, false);
  let left = FEW;
  for (const list of [extra, null]) for (const x of list || closer(res.words, seen)) {
    const t = +x.toFixed(3);
    if (left > 0 && t > 0 && t < end && ![...seen].some((s) => Math.abs(s - t) < 0.06)) { left--; await look(t, true); }
  }
  for (const o of objects) {
    await page.evaluate((x) => window.__apSeek(x), o.t);
    const clip = await page.evaluate((s, q, w, h) => {
      const r = window.__apFind(s, q)?.getBoundingClientRect();
      if (!r) return null;
      const [x, y, X, Y] = [Math.max(0, Math.floor(r.left - 14)), Math.max(0, Math.floor(r.top - 14)), Math.min(w, Math.ceil(r.right + 14)), Math.min(h, Math.ceil(r.bottom + 14))];
      return X - x < 2 || Y - y < 2 ? null : { x, y, width: X - x, height: Y - y, exempt: window.__apFind(s, q).closest("[data-visibility-exempt]")?.getAttribute("data-visibility-exempt") ?? null };
    }, o.scene, o.selector, W, H);
    if (!clip) { res.objects.push({ ...o, off: true }); continue; }
    const { exempt, ...box } = clip, pics = [await shot(box)];
    for (const k of ["ap-hide", "ap-invert"]) {
      await page.evaluate((s, q, c) => window.__apFind(s, q).classList.add(c), o.scene, o.selector, k);
      pics.push(await shot(box));
      await page.evaluate((s, q, c) => window.__apFind(s, q).classList.remove(c), o.scene, o.selector, k);
    }
    res.objects.push({ ...o, exempt, area: +((clip.width * clip.height) / (W * H)).toFixed(4), ...(await page.evaluate((a, b, c) => window.__apObject(a, b, c), ...pics)) });
  }
  return res;
}
