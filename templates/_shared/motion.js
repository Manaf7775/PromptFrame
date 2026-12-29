/* PromptFrame motion helpers (GSAP). Only tween elements that exist in the HTML; never create timed elements here.
   Load once in the root index.html <head> after gsap: <script src="assets/shared/motion.js"></script>
   Usage inside a composition script:  SM.enter(tl, "#title", 0.2);  SM.exit(tl, "#title", 2.6);  SM.count(tl, "#n", 0, 87, 1.0, 1.2);
*/
(function () {
  const E = { enter: "power3.out", exit: "power3.in", move: "power2.inOut", pop: "back.out(1.7)", snap: "power4.out" };
  const D = { enter: 0.38, exit: 0.2, move: 0.9, pop: 0.35, stagger: 0.07 };
  const SM = {
    E, D,
    /** element(s) arrive: from a direction ("up"|"down"|"left"|"right"|"none") with optional blur */
    enter(tl, sel, t, o = {}) {
      const d = o.from || "up", dist = o.dist ?? 80;
      const from = { opacity: 0, x: d === "left" ? -dist : d === "right" ? dist : 0, y: d === "up" ? dist : d === "down" ? -dist : 0 };
      if (o.blur) from.filter = `blur(${o.blur}px)`;
      const to = { opacity: 1, x: 0, y: 0, duration: o.dur ?? D.enter, ease: o.ease || E.enter, stagger: o.stagger ?? 0 };
      if (o.blur) to.filter = "blur(0px)";
      return tl.fromTo(sel, from, to, t);
    },
    /** element(s) leave fast */
    exit(tl, sel, t, o = {}) {
      const d = o.to || "up", dist = o.dist ?? 160;
      return tl.to(sel, { opacity: 0, x: d === "left" ? -dist : d === "right" ? dist : 0, y: d === "up" ? -dist : d === "down" ? dist : 0,
        filter: o.blur === false ? "none" : `blur(${o.blur ?? 12}px)`, duration: o.dur ?? D.exit, ease: o.ease || E.exit }, t);
    },
    /** object lands with overshoot */
    pop(tl, sel, t, o = {}) {
      return tl.fromTo(sel, { scale: o.from ?? 0, opacity: 0 }, { scale: 1, opacity: 1, duration: o.dur ?? D.pop, ease: o.ease || E.pop, stagger: o.stagger ?? 0 }, t);
    },
    /** whip transition: blur-slide out (pair with an enter from the opposite side in the next scene) */
    whip(tl, sel, t, dir = "left") { return SM.exit(tl, sel, t, { to: dir, dist: 300, blur: 16, dur: 0.2 }); },
    /** solid wipe panel crossing the frame: panel is an element with position:absolute; inset:0 */
    wipe(tl, panel, t, dur = 0.45, dir = "left") {
      const a = dir === "left" ? "100%" : "-100%", b = dir === "left" ? "-100%" : "100%";
      return tl.fromTo(panel, { xPercent: 0, x: a }, { x: b, duration: dur, ease: "power2.inOut" }, t);
    },
    /** draw an SVG stroke (path/line with pathLength="1" and stroke-dasharray="1") */
    draw(tl, sel, t, dur = 0.6, ease = "power2.out") {
      return tl.fromTo(sel, { strokeDashoffset: 1 }, { strokeDashoffset: 0, duration: dur, ease }, t);
    },
    /** count a number inside an element from a to b (integers unless decimals given) */
    count(tl, sel, a, b, t, dur = 1.0, o = {}) {
      const el = document.querySelector(sel), obj = { v: a }, dec = o.decimals ?? 0, pre = o.prefix || "", suf = o.suffix || "";
      el.textContent = pre + a.toFixed(dec) + suf;
      return tl.to(obj, { v: b, duration: dur, ease: o.ease || "power2.out",
        onUpdate: () => { el.textContent = pre + obj.v.toFixed(dec) + suf; } }, t);
    },
    /** type text into an element character by character (deterministic: driven by the tween) */
    type(tl, sel, text, t, cps = 28) {
      const el = document.querySelector(sel), obj = { n: 0 };
      el.textContent = "";
      return tl.to(obj, { n: text.length, duration: text.length / cps, ease: "none",
        onUpdate: () => { el.textContent = text.slice(0, Math.round(obj.n)); } }, t);
    },
    /** seeded pseudo-random (use instead of Math.random) */
    rng(seed) { let s = seed >>> 0; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296); },
  };
  window.SM = SM;
})();
