# Stickman rig (original, SVG) — markup

Copy this block into a composition, replace `hero` with a unique prefix per character and set `--stick-ink` / `--stick-accent` (the scarf is the character's identity colour — keep it the same in every scene for continuity). Position and move the character with GSAP `x`/`y`/`scale` on the `<svg>` itself (no CSS transform on it). Ground (feet) is at y = 130 in the viewBox.

```html
<svg id="hero" class="stick" viewBox="-200 -230 400 400" width="400" height="400"
     style="position:absolute; left:340px; top:900px; --stick-ink:#15161A; --stick-accent:#FF5A1F; overflow:visible">
  <g fill="none" stroke="var(--stick-ink)" stroke-width="12" stroke-linecap="round" stroke-linejoin="round">
    <g id="hero-legL"><line x1="0" y1="0" x2="0" y2="65"/><g id="hero-shinL"><line x1="0" y1="65" x2="0" y2="130"/><line x1="0" y1="130" x2="-18" y2="130"/></g></g>
    <g id="hero-legR"><line x1="0" y1="0" x2="0" y2="65"/><g id="hero-shinR"><line x1="0" y1="65" x2="0" y2="130"/><line x1="0" y1="130" x2="18" y2="130"/></g></g>
    <g id="hero-body">
      <line x1="0" y1="0" x2="0" y2="-100"/>
      <path d="M -20 -98 L 20 -98 L 12 -78 Z" fill="var(--stick-accent)" stroke="var(--stick-accent)" stroke-width="6"/>
      <g id="hero-armL"><line x1="0" y1="-98" x2="0" y2="-43"/><g id="hero-foreL"><line x1="0" y1="-43" x2="0" y2="10"/><circle cx="0" cy="14" r="8" fill="var(--stick-ink)"/></g></g>
      <g id="hero-armR"><line x1="0" y1="-98" x2="0" y2="-43"/><g id="hero-foreR"><line x1="0" y1="-43" x2="0" y2="10"/><circle cx="0" cy="14" r="8" fill="var(--stick-ink)"/></g></g>
      <g id="hero-head">
        <circle cx="0" cy="-150" r="42" fill="var(--stick-ink)" stroke="none"/>
        <circle id="hero-eyeL" cx="-14" cy="-157" r="6" fill="#fff" stroke="none"/>
        <circle id="hero-eyeR" cx="14" cy="-157" r="6" fill="#fff" stroke="none"/>
        <path id="hero-m-smile" d="M -15 -134 Q 0 -122 15 -134" stroke="#fff" stroke-width="5"/>
        <ellipse id="hero-m-open" cx="0" cy="-130" rx="9" ry="10" fill="#fff" stroke="none" opacity="0"/>
        <path id="hero-m-flat" d="M -12 -131 L 12 -131" stroke="#fff" stroke-width="5" opacity="0"/>
        <path id="hero-m-frown" d="M -14 -126 Q 0 -136 14 -126" stroke="#fff" stroke-width="5" opacity="0"/>
      </g>
    </g>
  </g>
</svg>
```

Script (in the same composition, before `window.__timelines[...] = tl`):
```js
STICK.setup("hero", "stand");
STICK.wave(tl, "hero", 0.3, 1.5);
STICK.talk(tl, "hero", [[0.4, 0.7], [0.8, 1.2]]);   // word times from production/words.json minus the scene start
STICK.pose(tl, "hero", "point", 2.0);
```
A second character: same block with prefix `pal`, another accent colour, mirrored by placing it to the right; use `pointLeft` to point at the first.
