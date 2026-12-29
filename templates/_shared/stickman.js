/* PromptFrame SVG stickman rig (original). Markup: see STICKMAN.md (copy the <svg> block, rename the prefix).
   Load once in the root index.html <head> after gsap:  <script src="assets/shared/stickman.js"></script>
   In a composition script (before registering the timeline):
     STICK.setup("hero", "stand");                 // pivots + starting pose (state at t = 0)
     STICK.pose(tl, "hero", "wave", 0.4);          // ease into a pose at t
     STICK.wave(tl, "hero", 0.4, 1.6);             // waving hand between t0 and t1
     STICK.walk(tl, "hero", 2.0, 3.6);             // walk cycle (move the <svg> itself with SM/GSAP x)
     STICK.talk(tl, "hero", [[0.5, 0.8], [0.9, 1.3]]);   // mouth opens on each [start, end] word
     STICK.blink(tl, "hero", 1.1);  STICK.face(tl, "hero", "surprised", 2.0);
   Poses: stand, wave, point, pointLeft, think, cheer, shrug, sad, surprised, present, sit, run, hips.
   Angles in degrees; +rotation is clockwise on screen. Arms hang down at 0; "L" is the arm on the viewer's left.
*/
(function () {
  const PIV = { body: "0 0", head: "0 -104", armL: "0 -98", foreL: "0 -43", armR: "0 -98", foreR: "0 -43",
                legL: "0 0", shinL: "0 65", legR: "0 0", shinR: "0 65" };
  const POSES = {
    stand:     { body: 0, head: 0, armL: 12, foreL: 4, armR: -12, foreR: -4, legL: 7, shinL: -3, legR: -7, shinR: 3 },
    wave:      { armL: 12, foreL: 4, armR: -140, foreR: -25, head: -6 },
    point:     { armR: -92, foreR: 0, armL: 14, foreL: 4, head: -4, body: -3 },
    pointLeft: { armL: 92, foreL: 0, armR: -14, foreR: -4, head: 4, body: 3 },
    think:     { armR: -35, foreR: -135, armL: 30, foreL: 70, head: 9 },
    cheer:     { armL: 128, foreL: 24, armR: -128, foreR: -24, head: 0, body: 0 },
    shrug:     { armL: 55, foreL: -95, armR: -55, foreR: 95, head: -7 },
    sad:       { armL: 4, foreL: 0, armR: -4, foreR: 0, head: 16, body: 5 },
    surprised: { armL: 70, foreL: 60, armR: -70, foreR: -60, head: -5, body: -2 },
    present:   { armR: -60, foreR: -35, armL: 14, foreL: 4, body: -2 },
    hips:      { armL: 45, foreL: -110, armR: -45, foreR: 110 },
    sit:       { legL: 85, shinL: -85, legR: 75, shinR: -78, body: 0 },
    run:       { armL: -40, foreL: 80, armR: 40, foreR: -80, legL: 35, shinL: -50, legR: -30, shinR: 10, body: 8 },
  };
  const parts = (id) => Object.keys(PIV);
  const el = (id, p) => `#${id}-${p}`;
  const STICK = {
    POSES, PIV,
    setup(id, pose = "stand") {
      for (const p of parts(id)) {
        const n = document.querySelector(el(id, p));
        if (n) gsap.set(n, { svgOrigin: PIV[p], rotation: (POSES[pose] || {})[p] ?? POSES.stand[p] ?? 0 });
      }
      STICK.face(null, id, "smile");
    },
    pose(tl, id, name, t, dur = 0.35, ease = "power2.inOut") {
      const P = typeof name === "string" ? POSES[name] : name;
      for (const [p, a] of Object.entries(P)) {
        if (document.querySelector(el(id, p))) tl.to(el(id, p), { rotation: a, svgOrigin: PIV[p], duration: dur, ease }, t);
      }
      return t + dur;
    },
    wave(tl, id, t0, t1, speed = 0.22) {
      STICK.pose(tl, id, "wave", t0, 0.25);
      let t = t0 + 0.25, k = 0;
      while (t + speed < t1 - 0.25) { tl.to(el(id, "foreR"), { rotation: k % 2 ? -25 : 22, svgOrigin: PIV.foreR, duration: speed, ease: "sine.inOut" }, t); t += speed; k++; }
      return STICK.pose(tl, id, "stand", t1 - 0.25, 0.25);
    },
    walk(tl, id, t0, t1, step = 0.3) {
      let t = t0, k = 0;
      while (t < t1 - 0.01) {
        const s = k % 2 ? 1 : -1, d = Math.min(step, t1 - t);
        tl.to(el(id, "legL"), { rotation: 24 * s, svgOrigin: PIV.legL, duration: d, ease: "sine.inOut" }, t);
        tl.to(el(id, "legR"), { rotation: -24 * s, svgOrigin: PIV.legR, duration: d, ease: "sine.inOut" }, t);
        tl.to(el(id, "shinL"), { rotation: s > 0 ? -30 : -4, svgOrigin: PIV.shinL, duration: d, ease: "sine.inOut" }, t);
        tl.to(el(id, "shinR"), { rotation: s > 0 ? 4 : 30, svgOrigin: PIV.shinR, duration: d, ease: "sine.inOut" }, t);
        tl.to(el(id, "armL"), { rotation: -22 * s + 10, svgOrigin: PIV.armL, duration: d, ease: "sine.inOut" }, t);
        tl.to(el(id, "armR"), { rotation: 22 * s - 10, svgOrigin: PIV.armR, duration: d, ease: "sine.inOut" }, t);
        tl.fromTo(el(id, "body"), { y: 0 }, { y: -6, duration: d / 2, ease: "sine.out", yoyo: true, repeat: 1 }, t);
        t += step; k++;
      }
      return STICK.pose(tl, id, "stand", t1, 0.2);
    },
    blink(tl, id, t) {
      tl.to([el(id, "eyeL"), el(id, "eyeR")], { scaleY: 0.1, transformOrigin: "50% 50%", duration: 0.06, ease: "none" }, t);
      tl.to([el(id, "eyeL"), el(id, "eyeR")], { scaleY: 1, transformOrigin: "50% 50%", duration: 0.08, ease: "none" }, t + 0.1);
    },
    /** mouth/face: smile | open | flat | frown | surprised (surprised = open + eyes wide) */
    face(tl, id, name, t = 0) {
      const all = ["smile", "open", "flat", "frown"], show = name === "surprised" ? "open" : name;
      for (const m of all) {
        const sel = `#${id}-m-${m}`;
        if (!document.querySelector(sel)) continue;
        if (tl) tl.set(sel, { opacity: m === show ? 1 : 0 }, t); else gsap.set(sel, { opacity: m === show ? 1 : 0 });
      }
      const eyes = [el(id, "eyeL"), el(id, "eyeR")];
      if (tl) tl.to(eyes, { scale: name === "surprised" ? 1.35 : 1, transformOrigin: "50% 50%", duration: 0.15 }, t);
    },
    /** mouth opens on each [start, end] (seconds, composition time), rests on `rest` */
    talk(tl, id, words, rest = "smile") {
      for (const [a, b] of words) {
        STICK.face(tl, id, "open", a);
        STICK.face(tl, id, rest, a + Math.max(0.06, (b - a) * 0.6));
      }
    },
    /** idle breathing: tiny body bob between t0 and t1 */
    idle(tl, id, t0, t1, period = 1.6) {
      for (let t = t0; t < t1 - 0.01; t += period) {
        tl.fromTo(el(id, "body"), { y: 0 }, { y: -4, duration: Math.min(period, t1 - t) / 2, ease: "sine.inOut", yoyo: true, repeat: 1 }, t);
      }
    },
  };
  window.STICK = STICK;
})();
