// Watches every visible text of a composition, many times per second, and reports what is painted over it.
// `hyperframes check` looks at nine moments and does not count SVG shapes as covers; this closes that gap.
// It also reports artwork that runs behind text, text over text, text outside the picture or the safe area, every waiver it met,
// and where the objects of production/scene_specs.json are at each moment (core/specs.py compares that with the specification).
// Usage: node probe.mjs <hyperframes/dist> <project> <out.json> [in.json] [fps]      (started by core/quality.py)
import { readdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { appearance } from "./appearance.mjs";

const [dist, project, out, input, fps = "15"] = process.argv.slice(2);
const { scenes = [], safe = null } = input ? JSON.parse(readFileSync(input, "utf8")) : {};

// The file names carry a build hash, so find them by their stable part. A missing one is an error, never a silent pass.
async function engine(name, fn) {
  const file = readdirSync(dist).find((f) => f.startsWith(`${name}-`) && f.endsWith(".js"));
  const mod = file && (await import(pathToFileURL(join(dist, file)).href));
  if (typeof mod?.[fn] !== "function") throw new Error(`this HyperFrames version has no ${name}/${fn}; core/probe.mjs needs an update`);
  return mod[fn];
}

/* Runs inside the page. */
function watch(fps, specs, safe) {
  const SAFE = 0.5; // a layer at least this opaque hides text
  const style = document.createElement("style");
  style.textContent = "*{pointer-events:auto!important} svg *{pointer-events:visiblePainted!important}";
  document.head.append(style); // elementsFromPoint then follows real shapes: fills, strokes, round corners, clips
  const W = innerWidth, H = innerHeight;
  const total = Number(document.querySelector('[data-composition-id="main"]')?.dataset.duration) || window.__player?.getDuration?.() || 0;
  const seek = (t) => {
    if (window.__player?.renderSeek) window.__player.renderSeek(t);
    else if (window.__player?.seek) window.__player.seek(t);
    else throw new Error("the composition cannot be moved to a time");
  };
  const css = getComputedStyle;
  const SHAPES = "path,rect,circle,ellipse,polygon,polyline,line,use,image,text,tspan";
  const pixel = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  pixel.canvas.width = pixel.canvas.height = 1;
  const rgba = (c) => {
    if (!c || c === "none" || c === "transparent") return [0, 0, 0, 0];
    const m = c.match(/^rgba?\(([^)]+)\)$/);
    if (m) { const v = m[1].split(/[\s,/]+/).map(Number); return [v[0], v[1], v[2], v[3] ?? 1]; }
    pixel.clearRect(0, 0, 1, 1); pixel.fillStyle = "#000"; pixel.fillStyle = c; pixel.fillRect(0, 0, 1, 1); // oklch(), color()
    const d = pixel.getImageData(0, 0, 1, 1).data;
    return [d[0], d[1], d[2], d[3] / 255];
  };
  const lum = (c) => { const f = (v) => ((v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4); return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
  const contrast = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
  const name = (e) => { const n = e.closest("[id]"); return n && n.id !== "root" ? `#${n.id}` : e.getAttribute("class") ? `.${e.getAttribute("class").split(/\s+/)[0]}` : e.tagName.toLowerCase(); };
  const scene = (e) => e.closest("[data-composition-id]")?.dataset.compositionId || "main";

  let opacity, layers; // per sampled moment
  const alphaOf = (e) => {
    if (!e || e === document.documentElement) return 1;
    if (!opacity.has(e)) opacity.set(e, Number(css(e).opacity) * alphaOf(e.parentElement));
    return opacity.get(e);
  };
  // How a layer paints: { a: opacity, c: solid colour or null }
  const layer = (e) => {
    if (layers.has(e)) return layers.get(e);
    const s = css(e), own = alphaOf(e);
    let r = { a: 0, c: null };
    if (own < 0.02 || s.visibility !== "visible" || (s.maskImage || "none") !== "none") r = { a: 0, c: null };
    else if (e.matches(SHAPES) && e.ownerSVGElement) {
      if (/^(use|image)$/.test(e.tagName)) r = { a: own, c: null };
      else {
        const paint = (p, o) => (p === "none" ? 0 : p.startsWith("url(") ? 1 : rgba(p)[3]) * Number(o);
        const fill = paint(s.fill, s.fillOpacity), stroke = paint(s.stroke, s.strokeOpacity);
        r = { a: own * Math.max(fill, stroke), c: fill >= stroke && !s.fill.startsWith("url(") ? rgba(s.fill) : stroke > fill && !s.stroke.startsWith("url(") ? rgba(s.stroke) : null };
      }
    } else if (e.tagName === "VIDEO") r = { a: own, c: null };
    else if (e.tagName === "IMG" || e.tagName === "CANVAS") r = { a: own, c: null, raster: true };
    else { const b = rgba(s.backgroundColor); r = { a: own * b[3], c: s.backgroundImage === "none" ? b : null }; }
    layers.set(e, r);
    return r;
  };
  const rasterAlpha = (e, x, y) => {
    const r = e.getBoundingClientRect(), w = e.naturalWidth || e.width, h = e.naturalHeight || e.height;
    try {
      pixel.clearRect(0, 0, 1, 1);
      pixel.drawImage(e, Math.min(w - 1, ((x - r.left) / r.width) * w), Math.min(h - 1, ((y - r.top) / r.height) * h), 1, 1, 0, 0, 1, 1);
      return pixel.getImageData(0, 0, 1, 1).data[3] / 255;
    } catch { return 1; }
  };
  const huge = (e) => { // wipes, scene grounds and full-frame media: a transition, not a mistake
    const r = e.getBoundingClientRect();
    const w = Math.min(r.right, W) - Math.max(r.left, 0), h = Math.min(r.bottom, H) - Math.max(r.top, 0);
    return (r.width >= W * 0.9 && r.height >= H * 0.9) || w * h >= W * H * 0.6;
  };

  // Text blocks: all text of the nearest element that is not inline.
  const blocks = () => {
    const map = new Map(), walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let n = walk.nextNode(); n; n = walk.nextNode()) {
      if (!n.data.trim()) continue;
      let e = n.parentElement;
      if (!e || /^(SCRIPT|STYLE|TEMPLATE|NOSCRIPT|TITLE)$/i.test(e.tagName) || alphaOf(e) < SAFE) continue;
      if (e.closest("svg")) e = e.closest("text") || e;
      else while (e.parentElement && css(e).display.startsWith("inline") && e.parentElement !== document.body) e = e.parentElement;
      if (!map.has(e)) map.set(e, []);
      map.get(e).push(n);
    }
    return map;
  };
  const range = document.createRange();
  const seen = new Map(), runs = [], open = new Map();
  // Things that last: note(list, key, ...) extends the run of the same key, or starts a new one after a gap
  const lists = { waived: [], behind: [], collisions: [], cut: [], unsafe: [] }, going = new Map();
  const note = (list, key, t, worst, data) => {
    const k = `${list} ${key}`;
    let run = going.get(k);
    if (!run || t - run.end > 0.2) { run = { ...data, start: t, end: t, samples: 0, worst: 0 }; going.set(k, run); lists[list].push(run); }
    run.end = t; run.samples++; run.worst = Math.max(run.worst, worst);
    if (data.contrast !== undefined) run.contrast = Math.min(run.contrast, data.contrast);
  };
  const lastBox = new Map();

  // Objects of the scene specifications
  const hosts = new Map(specs.map((s) => [s.id, document.querySelector(`[data-composition-id="${CSS.escape(s.id)}"][data-start]`) || document.querySelector(`[data-composition-id="${CSS.escape(s.id)}"]`)]));
  // An object may be drawn in a layer that is on screen during the whole scene
  const during = (s) => (s.layers || []).flatMap((i) => [...document.querySelectorAll(`[data-composition-id="${CSS.escape(i)}"]`)]);
  const find = (s, sel) => { try { return hosts.get(s.id)?.querySelector(sel) || during(s).map((e) => e.querySelector(sel)).find(Boolean) || null; } catch { return null; } };
  const angle = (e) => {
    if (e.ownerSVGElement) { const m = e.getScreenCTM(); return m ? (Math.atan2(m.b, m.a) * 180) / Math.PI : 0; }
    let sum = 0;
    for (let q = e; q && q !== document.body; q = q.parentElement) {
      const s = css(q);
      if (s.transform !== "none") { const m = new DOMMatrix(s.transform); sum += (Math.atan2(m.b, m.a) * 180) / Math.PI; }
      if (s.rotate && s.rotate !== "none") sum += parseFloat(s.rotate) || 0;
    }
    return sum;
  };
  const paintOf = (e) => {
    for (const q of [e, ...e.querySelectorAll("*")]) {
      if (q.ownerSVGElement && !q.matches(SHAPES)) continue;
      const s = css(q);
      for (const c of !q.ownerSVGElement ? [s.backgroundColor] : /^(line|polyline)$/i.test(q.tagName) ? [s.stroke] : [s.fill, s.stroke]) if (c && !c.startsWith("url(") && rgba(c)[3] > 0.2) return rgba(c).slice(0, 3).map(Math.round);
    }
    return null;
  };
  // Arrows that the specification does not list, and things that grow: watched in every film
  const claimed = specs.flatMap((s) => (s.look || []).map((o) => find(s, o))).filter(Boolean);
  const arrows = [...document.querySelectorAll('[marker-end],[marker-start],[id*="arrow" i],[class*="arrow" i]')].filter((e) => e.closest("[data-composition-id]") && !e.closest("defs,marker,symbol") && !claimed.some((c) => c.contains(e) || e.contains(c)));
  const auto = arrows.filter((e) => !arrows.some((o) => o !== e && o.contains(e))).slice(0, 12).map((e, i) => { e.dataset.ap = i; return { e, scene: scene(e), name: name(e), selector: `[data-ap="${i}"]`, on: [] }; });
  const growing = [...document.querySelectorAll("[data-composition-id] svg g, [data-composition-id] [id]")].filter((e) => !e.matches("[data-composition-id],#root,svg,defs *,.scene")).slice(0, 300).map((e) => ({ e }));
  const ownScale = (e) => {
    if (e.ownerSVGElement) { const p = e.parentElement?.getScreenCTM?.(), m = e.getScreenCTM(); if (!p || !m) return 1; const k = Math.hypot(p.a, p.b); return k ? Math.hypot(m.a, m.b) / k : 1; }
    const s = css(e).transform; if (s === "none") return 1; const m = new DOMMatrix(s); return Math.hypot(m.a, m.b);
  };
  const extras = (t) => {
    for (const a of auto) if (alphaOf(a.e) >= 0.5 && css(a.e).visibility === "visible") a.on.push(+t.toFixed(3));
    for (const g of growing) {
      if (alphaOf(g.e) < 0.5) continue;
      const s = ownScale(g.e);
      if (s < 0.05 || (g.lo && s >= g.lo.s && s <= g.hi.s)) continue;
      const r = g.e.getBoundingClientRect(), v = { s, t, x: r.left + r.width / 2, y: r.top + r.height / 2, size: Math.max(r.width, r.height) };
      if (!r.width || !r.height) continue;
      if (!g.lo || s < g.lo.s) g.lo = v;
      if (!g.hi || s > g.hi.s) g.hi = v;
    }
  };
  // Where an arrow really runs: its shape against the real shapes of the objects, not against their boxes. A ring has a hole.
  const outlines = (e) => (e.getTotalLength ? [e] : [...e.querySelectorAll(SHAPES)].filter((q) => q.getTotalLength)).slice(0, 40);
  const solid = (c, o) => c !== "none" && (c.startsWith("url(") || rgba(c)[3] * Number(o) > 0.05);
  const inside = (e, x, y) => {
    const list = outlines(e);
    if (!list.length) { const r = e.getBoundingClientRect(); return x >= r.left && x <= r.right && y >= r.top && y <= r.bottom; }
    return list.some((q) => {
      const s = css(q), m = q.getScreenCTM();
      if (!m || s.visibility !== "visible" || alphaOf(q) < 0.1) return false;
      const at = new DOMPoint(x, y).matrixTransform(m.inverse());
      return (solid(s.fill, s.fillOpacity) && q.isPointInFill(at)) || (solid(s.stroke, s.strokeOpacity) && q.isPointInStroke(at));
    });
  };
  const distance = (e, x, y) => {
    if (inside(e, x, y)) return 0;
    const list = outlines(e);
    if (!list.length) { const r = e.getBoundingClientRect(); return Math.hypot(Math.max(0, r.left - x, x - r.right), Math.max(0, r.top - y, y - r.bottom)); }
    let best = Infinity;
    for (const q of list) {
      const m = q.getScreenCTM(), L = q.getTotalLength(), k = Math.min(200, Math.max(24, Math.round(L / 6)));
      if (m) for (let i = 0; i <= k; i++) { const p = q.getPointAtLength((L * i) / k).matrixTransform(m); best = Math.min(best, Math.hypot(p.x - x, p.y - y)); }
    }
    return best;
  };
  // An arrow may be a group: then its line is the one that carries the head, or the longest one
  const lineOf = (e) => {
    if (!e || e.getTotalLength) return e;
    const list = [...e.querySelectorAll("path,line,polyline")].filter((q) => !q.closest("defs,marker"));
    return list.find((q) => css(q).markerEnd !== "none" || css(q).markerStart !== "none") || list.sort((a, b) => b.getTotalLength() - a.getTotalLength())[0] || null;
  };
  const flow = (s, line, at, names) => {
    const near = {}, through = {}, px = at.reduce((sum, q, i) => sum + (i ? Math.hypot(q.x - at[i - 1].x, q.y - at[i - 1].y) : 0), 0);
    const cut = Math.max(1, Math.ceil(px / 60 / 3)); // a look every 3 px, so that a thin wall is not stepped over
    for (const o of names) {
      const e = find(s, o);
      if (!e) continue;
      near[o] = [distance(e, at[0].x, at[0].y) / H, distance(e, at.at(-1).x, at.at(-1).y) / H].map((v) => +v.toFixed(4));
      const parts = [], all = (at.length - 1) * cut;
      for (let i = 0; i <= all; i++) {
        const k = Math.min(at.length - 2, Math.floor(i / cut)), f = i / cut - k;
        if (!inside(e, at[k].x + (at[k + 1].x - at[k].x) * f, at[k].y + (at[k + 1].y - at[k].y) * f)) continue;
        const last = parts.at(-1), u = +(i / all).toFixed(3);
        if (last && u - last[1] <= 1.6 / all + 0.002) last[1] = u; else parts.push([u, u]);
      }
      through[o] = parts;
    }
    return { near, through, length: +(px / H).toFixed(4) };
  };
  const tracks = {}, paths = {}, flows = {};
  for (const s of specs) { tracks[s.id] = Object.fromEntries(s.objects.map((o) => [o, []])); paths[s.id] = {}; }
  const measure = (t) => {
    for (const s of specs) {
      const host = hosts.get(s.id), from = s.start, len = s.duration;
      if (!host || t < from || t >= from + len) continue;
      for (const o of s.objects) {
        const e = find(s, o);
        if (!e) { tracks[s.id][o] = null; continue; }
        const r = e.getBoundingClientRect(), list = tracks[s.id][o], raw = angle(e), prev = list.at(-1);
        let rot = raw;
        if (prev) { let d = raw - prev.raw; d -= 360 * Math.round(d / 360); rot = prev.rot + d; }
        const v = css(e).visibility === "visible" ? alphaOf(e) : 0;
        list.push({ t: +(t - from).toFixed(3), x: (r.left + r.width / 2) / W, y: (r.top + r.height / 2) / H, w: r.width / W, h: r.height / H, rot, raw, a: +v.toFixed(2),
          ...(list.length && t + 2 / fps < from + len ? {} : { color: paintOf(e), text: e.textContent.replace(/\s+/g, " ").trim().slice(0, 80) }) });
      }
      for (const p of s.paths) {
        const host = find(s, p), e = lineOf(host);
        if (!e?.getTotalLength) { paths[s.id][p] = null; continue; }
        const m = e.getScreenCTM(), n = 60, L = e.getTotalLength(), at = [];
        for (let k = 0; k <= n; k++) at.push(e.getPointAtLength((L * k) / n).matrixTransform(m));
        const cap = css(e), head = cap.markerEnd !== "none" ? (cap.markerStart !== "none" ? "both" : "end") : cap.markerStart !== "none" ? "start" : "";
        if (head === "start") at.reverse(); // the arrow points to where its head is
        let sweep = 0, before = null;
        for (let k = 1; k <= n; k++) {
          const a = (Math.atan2(at[k].y - at[k - 1].y, at[k].x - at[k - 1].x) * 180) / Math.PI;
          if (before !== null) { let d = a - before; d -= 360 * Math.round(d / 360); sweep += d; }
          before = a;
        }
        // the centre of the circle through the start, the middle and the end
        const [A, B, C] = [at[0], at[n / 2], at[n]], D = 2 * (A.x * (B.y - C.y) + B.x * (C.y - A.y) + C.x * (A.y - B.y)), sq = (q) => q.x * q.x + q.y * q.y;
        const center = Math.abs(D) < 1 ? null : [(sq(A) * (B.y - C.y) + sq(B) * (C.y - A.y) + sq(C) * (A.y - B.y)) / D / W, (sq(A) * (C.x - B.x) + sq(B) * (A.x - C.x) + sq(C) * (B.x - A.x)) / D / H];
        paths[s.id][p] = { center, sweep, from: [at[0].x / W, at[0].y / H], to: [at[n].x / W, at[n].y / H], a: alphaOf(e), head, line: !!head || (["path", "line", "polyline"].includes(e.tagName) && (e.tagName === "line" || cap.fill === "none")) };
        const names = s.flows?.[p], key = `${s.id} ${p}`;
        if (names?.length && alphaOf(e) >= 0.5 && (!flows[key] || t - flows[key].t >= 0.45)) flows[key] = { t, ...flow(s, e, at, names) };
        if (flows[key]) Object.assign(paths[s.id][p], { near: flows[key].near, through: flows[key].through, length: flows[key].length });
      }
    }
  };
  const steps = Math.floor(total * fps);
  for (let i = 0; i <= steps; i++) {
    const t = i / fps;
    seek(Math.min(t, total - 0.001));
    opacity = new Map(); layers = new Map();
    measure(t);
    extras(t);
    const shown = []; // the lines of every readable text at this moment
    for (const [el, nodes] of blocks()) {
      const pts = [], rects = [];
      let all = 0, outside = 0;
      for (const n of nodes) {
        const s = css(n.parentElement), fill = n.parentElement.closest("svg") ? s.fill : s.webkitTextFillColor || s.color;
        if (s.visibility !== "visible" || (!fill.startsWith("url(") && rgba(fill)[3] < SAFE)) continue;
        const outlined = s.textShadow !== "none" || parseFloat(s.webkitTextStrokeWidth) > 0;
        range.selectNodeContents(n);
        for (const r of range.getClientRects()) {
          if (r.width < 4 || r.height < 8) continue;
          rects.push(r);
          const k = Math.max(2, Math.min(14, Math.round(r.width / (r.height * 0.35))));
          for (let a = 0; a < k; a++) for (const fy of [0.35, 0.5, 0.65]) {
            const x = r.left + ((a + 0.5) / k) * r.width, y = r.top + fy * r.height;
            all++;
            if (x < 0 || y < 0 || x >= W || y >= H) outside++;
            else pts.push([x, y, outlined || fill.startsWith("url(") ? null : rgba(fill), n]);
          }
        }
      }
      if (!pts.length) continue;
      let visible = 0, bad = 0;
      const covers = new Map(), waived = new Map(), art = new Map(), words = new Map();
      for (const [x, y, color, word] of pts) {
        const stack = document.elementsFromPoint(x, y);
        const at = stack.findIndex((h) => el === h || el.contains(h));
        if (at < 0) continue; // clipped away: not on screen
        let hidden = false, cover = null, kind = "covered";
        for (const h of stack.slice(0, at)) {
          if (h.contains(el)) continue;
          const l = layer(h);
          if (l.a * (l.raster && l.a >= SAFE ? rasterAlpha(h, x, y) : 1) < SAFE) continue;
          if (huge(h)) { hidden = true; break; }
          const ok = h.closest("[data-layout-allow-occlusion]");
          const by = ok && !ok.contains(el) ? ok : el.closest("[data-layout-allow-occlusion]");
          if (by) { waived.set(by, (waived.get(by) || 0) + 1); continue; }
          cover ??= h;
        }
        if (hidden) continue;
        visible++;
        words.set(word, (words.get(word) || 0) + 1);
        if (!cover && color && !el.closest("[data-layout-allow-occlusion]")) {
          for (const h of stack.slice(at)) { // the first solid layer below decides whether the letters can be seen
            if (h !== el && el.contains(h) && !(rgba(css(h).backgroundColor)[3] > 0)) continue;
            const l = layer(h);
            if (l.a < 0.05) continue;
            if (l.a >= 0.9 && l.c && !huge(h) && css(h).mixBlendMode === "normal" && contrast(color, l.c) < 1.3) { cover = h; kind = "same colour"; }
            break;
          }
        }
        if (!cover) {
          for (const h of stack.slice(at)) { // what is directly behind this point of the text, before the ground?
            if (h === el || el.contains(h) || h.contains(el)) { if (h !== document.documentElement && layer(h).a >= 0.5) break; continue; }
            const l = layer(h);
            if (l.a * (l.raster ? rasterAlpha(h, x, y) : 1) < 0.2) continue;
            if (huge(h)) break;
            const was = art.get(h) || { n: 0, low: 99, by: new Map() };
            was.n++; was.by.set(word, (was.by.get(word) || 0) + 1);
            if (color && l.c && l.a >= 0.6) was.low = Math.min(was.low, contrast(color, l.c));
            art.set(h, was);
            break;
          }
        }
        if (cover) { bad++; const key = name(cover); covers.set(key, kind); }
      }
      const text = el.textContent.replace(/\s+/g, " ").trim().slice(0, 80);
      if (visible >= pts.length * 0.5 && !seen.has(text)) seen.set(text, { text, scene: scene(el), at: +t.toFixed(2) });
      if (visible >= 3) {
        const who = { text, scene: scene(el), element: name(el) }, box = el.getBoundingClientRect(), was = lastBox.get(el);
        const still = was && Math.abs(was.left - box.left) < 1 && Math.abs(was.top - box.top) < 1 && Math.abs(was.width - box.width) < 1;
        lastBox.set(el, box);
        for (const [by, n] of waived) note("waived", text + name(by), t, n / visible, { ...who, by: name(by), reason: by.getAttribute("data-layout-allow-occlusion") || "" });
        const share = (n) => n / visible, groups = new Map(); // shapes of one drawing count together
        for (const [h, v] of art) {
          const g = groups.get(name(h)) || { n: 0, low: 99, by: new Map() };
          g.n += v.n; g.low = Math.min(g.low, v.low);
          for (const [w, n] of v.by) g.by.set(w, (g.by.get(w) || 0) + n);
          groups.set(name(h), g);
        }
        for (const [by, v] of groups) { // the part of the word that suffers most; a shape behind the whole text is a panel
          const worst = Math.max(...[...v.by].map(([w, n]) => n / words.get(w)));
          if (worst >= 0.1 && share(v.n) <= 0.9) note("behind", text + by, t, worst, { ...who, by, contrast: +v.low.toFixed(1) });
        }
        if (still && outside / all > 0.05) note("cut", text, t, outside / all, who);
        if (still && safe && !el.closest("[data-layout-allow-safe-zone]")) {
          const out = Math.max(...rects.map((r) => Math.max(safe.top - r.top - r.height * 0.2, r.bottom - r.height * 0.2 - safe.bottom, safe.left - r.left, r.right - safe.right)));
          if (out > 24) note("unsafe", text, t, out, who);
        }
        if (visible >= pts.length * 0.5) shown.push({ el, who, rects });
      }
      const share = visible ? bad / visible : 0;
      if (visible < 3 || share < 0.12) continue;
      let run = open.get(el);
      if (!run || t - run.end > 0.2) { run = { text, element: name(el), scene: scene(el), start: t, end: t, samples: 0, worst: 0, covers: {} }; open.set(el, run); runs.push(run); }
      run.end = t; run.samples++; run.worst = Math.max(run.worst, share);
      for (const [k, v] of covers) run.covers[k] = v;
    }
    for (let a = 0; a < shown.length; a++) for (let b = a + 1; b < shown.length; b++) {
      const [p, q] = [shown[a], shown[b]];
      if (p.el.contains(q.el) || q.el.contains(p.el) || p.el.closest("[data-layout-allow-overlap]") || q.el.closest("[data-layout-allow-overlap]")) continue;
      let worst = 0;
      for (const r of p.rects) for (const s of q.rects) { // line boxes are taller than their letters
        const h = Math.min(r.bottom - r.height * 0.2, s.bottom - s.height * 0.2) - Math.max(r.top + r.height * 0.2, s.top + s.height * 0.2), w = Math.min(r.right, s.right) - Math.max(r.left, s.left);
        if (h > 0 && w > 0) worst = Math.max(worst, (w * h) / (0.6 * Math.min(r.width * r.height, s.width * s.height)));
      }
      if (worst > 0.1) note("collisions", `${p.who.text}|${q.who.text}`, t, worst, { ...p.who, other: q.who.text, otherScene: q.who.scene });
    }
  }
  const tidy = (list, min) => list.filter((r) => r.samples >= min).map((r) => ({ ...r, start: +r.start.toFixed(2), end: +(r.end + 1 / fps).toFixed(2), worst: +r.worst.toFixed(2) }));
  const marks = {}; // every marker that switches off a layout rule, here and in `hyperframes check`
  for (const e of document.querySelectorAll("*")) for (const n of e.getAttributeNames()) if (n.startsWith("data-layout-allow-") || n === "data-layout-ignore") {
    (marks[n] ??= []).push({ scene: scene(e), element: name(e), reason: e.getAttribute(n) || "" });
  }
  const apart = growing.filter((g) => g.lo && g.hi.s / g.lo.s >= 1.6).map((g) => ({ g, d: Math.hypot(g.hi.x - g.lo.x, g.hi.y - g.lo.y) })).filter(({ g, d }) => d >= 0.06 * H && d >= g.hi.size)
    .map(({ g, d }) => ({ scene: scene(g.e), name: name(g.e), at: +Math.min(g.lo.t, g.hi.t).toFixed(2), ratio: +(g.hi.s / g.lo.s).toFixed(1), travel: +(d / H).toFixed(3) }));
  return { duration: total, fps, aspect: W / H, apart: apart.filter((a, i) => apart.findIndex((b) => b.name === a.name && b.scene === a.scene) === i), arrows: auto.map(({ e, ...a }) => a), moments: steps + 1, texts: [...seen.values()], marks, tracks, paths,
    waived: tidy(lists.waived, 2), behind: tidy(lists.behind, 2), collisions: tidy(lists.collisions, 3), cut: tidy(lists.cut, 5), unsafe: tidy(lists.unsafe, 5),
    overlaps: runs.filter((r) => r.samples >= 2).map((r) => ({ ...r, start: +r.start.toFixed(2), end: +(r.end + 1 / fps).toFixed(2), worst: +r.worst.toFixed(2) })) };
}

// When to look: every half second, and while a scene has just arrived
function looks(res) {
  const end = res.duration - 0.05, want = [];
  for (let t = 0.25; t < end; t += 0.5) want.push(t);
  return want.map((t) => +t.toFixed(3));
}
// Moments that the half seconds miss: just before and after each cut, and caption lines that are gone before the next look
function between(res, cuts) {
  const caps = res.texts.filter((x) => x.scene === "captions").map((x) => x.at).sort((a, b) => a - b), at = looks(res);
  const short = caps.map((t, i) => [t + 0.1, (caps[i + 1] ?? res.duration) - 0.05]).filter(([a, b]) => b > a && b - a < 0.5 && !at.some((t) => t >= a && t <= b)).map(([a, b]) => (a + b) / 2);
  return [...cuts.filter((c) => c > 0.2 && c < res.duration - 0.2).flatMap((c) => [c - 0.08, c + 0.12]), ...short];
}
// Each object and arrow of the specification at up to six moments while it is meant to be seen, and other arrows at three
function targets(res) {
  const list = [], some = (on, n) => [...new Set(Array.from({ length: Math.min(n, on.length) }, (_, k) => on[Math.round(((k + 0.5) / Math.min(n, on.length)) * (on.length - 1))]))];
  for (const s of scenes) for (const o of s.look || []) {
    const on = (res.tracks[s.id]?.[o] || []).filter((p) => p.a >= 0.5).map((p) => p.t);
    for (const t of some(on, 6)) list.push({ scene: s.id, selector: o, listed: true, t: +(s.start + t).toFixed(3) });
  }
  for (const a of res.arrows) for (const t of some(a.on, 3)) list.push({ scene: a.scene, selector: a.selector, name: a.name, listed: false, t });
  return list;
}

let server, browser;
try {
  const html = await (await engine("bundleWithLocalizedFonts", "bundleWithLocalizedFonts"))(project);
  server = await (await engine("staticProjectServer", "serveStaticProjectHtml"))(project, html, undefined, [], false);
  const session = await (await engine("captureCompositionFrame", "openSettledCompositionPage"))(html, server.url, { timeoutMs: 45000, navigationTimeoutMs: 45000, waitForFontsMs: 5000, onBrowser: (b) => (browser = b), browserGpuMode: "software" }); // reading pictures back from a graphics card took 700 ms each, without one 40 ms
  if (session.renderReadyTimedOut) throw new Error("the composition did not become ready within 45 s");
  session.page.setDefaultTimeout(0);
  const res = await session.page.evaluate(watch, Number(fps), scenes, safe);
  if (!(res.duration > 0) || res.moments < 2) throw new Error("the composition has no length");
  const view = await session.page.evaluate(() => ({ W: innerWidth, H: innerHeight }));
  const cuts = await session.page.evaluate(() => [...new Set([...document.querySelectorAll("[data-composition-id][data-start]")].map((e) => Number(e.dataset.start)))]);
  const t0 = Date.now();
  res.seen = await appearance(session.page, { ...view, moments: looks(res), extra: between(res, cuts), end: res.duration - 0.05, objects: targets(res) });
  Object.assign(res.seen, { seconds: (Date.now() - t0) / 1000, size: [view.W, view.H], apart: res.apart });
  writeFileSync(out, JSON.stringify(res, null, 1));
} catch (e) {
  console.error(`ERROR ${e?.stack || e}`);
  process.exitCode = 1;
} finally {
  await browser?.close().catch(() => {});
  await server?.close?.();
  setTimeout(() => process.exit(), 500).unref();
}
