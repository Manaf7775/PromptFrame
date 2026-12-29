---
name: generate-image
description: "Generate or edit images on this computer with ComfyUI and SDXL: text to image, image to image, inpainting, upscaling, background removal. Use for AI images, backgrounds or cutting out a subject. Needs the Full profile."
---

# /generate-image

1. `studio comfy start` (localhost only), `studio comfy status`.
2. Create: `studio image --prompt "…" --width 768 --height 1344 --seed 42 --out <project>/assets/images/<name>.png`. Presets: `--preset background|texture|character|product`.
3. Edit: `--init <png> --denoise 0.5`; inpaint: add `--mask <png>`, white is repainted. Enlarge: `studio image --upscale-only <png> --scale 2 --out <png>`. Cut out: `studio image --remove-bg <png> --out <png>`.
4. `studio comfy stop` frees the graphics memory.

Open every image before using it. Each output has a JSON file with prompt, seed and model; note it in `production/ASSETS.md`. No real people, logos or trademarks. If image generation is not installed, use shapes, type and SVG instead; it never blocks a production.
