"""Local ComfyUI (127.0.0.1 only) image jobs for PromptFrame: SDXL text-to-image, image-to-image, inpainting, and
Real-ESRGAN upscaling (ComfyUI-native nodes, no extra Python packages).

  studio image --prompt "..." --out bg.png [--width 1024 --height 1792] [--steps 28 --cfg 6.5 --seed 42]
  studio image --prompt "..." --init photo.png --denoise 0.55 --out variant.png           # image-to-image
  studio image --prompt "..." --init photo.png --mask mask.png --out fixed.png             # inpaint (white = repaint)
  studio image --remove-bg in.png --out cutout.png                                         # BiRefNet, transparent PNG
  studio image --upscale-only in.png --out in_4x.png [--scale 2]                           # Real-ESRGAN x4plus
  studio image --prompt "..." --out bg.png --upscale [--scale 2]                           # generate, then upscale
  presets: --preset background|texture|character|product (prompt suffix + size + negative)

Writes out.png and out.png.json (prompt, seed, model, settings, timing) for the licence record of the production.
Requires `studio comfy start` (and `studio comfy stop` afterwards to free VRAM). Standard library only.
"""
from __future__ import annotations

import argparse
import json
import time
import urllib.request
import uuid
from pathlib import Path

HOST = "http://127.0.0.1:8188"
UPSCALER = "RealESRGAN_x4plus.pth"
PRESETS = {
    "background": dict(suffix=", cinematic environment, depth, soft volumetric light, no people, highly detailed", w=1024, h=1792,
                       neg="people, person, text, watermark, logo, blurry, low quality"),
    "texture": dict(suffix=", seamless tileable texture, flat even lighting, top-down, PBR albedo, high detail", w=1024, h=1024,
                    neg="shadows, perspective, objects, text, watermark, vignette"),
    "character": dict(suffix=", original stylized 3D character, full body, clean studio background, soft key light", w=896, h=1152,
                      neg="photo of a real person, celebrity, logo, text, watermark, deformed, extra limbs"),
    "product": dict(suffix=", premium product photography, studio lighting, reflections, sharp focus, minimal backdrop", w=1024, h=1024,
                    neg="text, watermark, logo, blurry, low quality, clutter"),
}


def call(path, data=None, headers=None):
    req = urllib.request.Request(HOST + path, data=data, headers=headers or {})
    with urllib.request.urlopen(req, timeout=600) as r:
        return r.read()


def upload(image: Path) -> str:
    boundary = uuid.uuid4().hex
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{image.name}\"\r\n"
            f"Content-Type: image/png\r\n\r\n").encode() + image.read_bytes() + \
        f"\r\n--{boundary}\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\ntrue\r\n--{boundary}--\r\n".encode()
    res = json.loads(call("/upload/image", body, {"Content-Type": f"multipart/form-data; boundary={boundary}"}))
    return res["name"]


def upscale_nodes(wf, src, scale):
    wf["up_model"] = {"class_type": "UpscaleModelLoader", "inputs": {"model_name": UPSCALER}}
    wf["up"] = {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["up_model", 0], "image": src}}
    out = ["up", 0]
    if scale != 4:  # model is 4x; resize down to the requested factor
        wf["up_scale"] = {"class_type": "ImageScaleBy", "inputs": {"image": out, "upscale_method": "lanczos", "scale_by": scale / 4}}
        out = ["up_scale", 0]
    return out


def workflow(a, init_name=None, mask_name=None):
    if a.remove_bg:
        return {"load": {"class_type": "LoadImage", "inputs": {"image": init_name}},
                "bg": {"class_type": "LoadBackgroundRemovalModel", "inputs": {"bg_removal_name": "birefnet.safetensors"}},
                "mask": {"class_type": "RemoveBackground", "inputs": {"bg_removal_model": ["bg", 0], "image": ["load", 0]}},
                "inv": {"class_type": "InvertMask", "inputs": {"mask": ["mask", 0]}},
                "cut": {"class_type": "JoinImageWithAlpha", "inputs": {"image": ["load", 0], "alpha": ["inv", 0]}},
                "save": {"class_type": "SaveImage", "inputs": {"images": ["cut", 0], "filename_prefix": "studio_cut"}}}
    if a.upscale_only:
        wf = {"load": {"class_type": "LoadImage", "inputs": {"image": init_name}}}
        out = upscale_nodes(wf, ["load", 0], a.scale)
        wf["save"] = {"class_type": "SaveImage", "inputs": {"images": out, "filename_prefix": "studio_up"}}
        return wf
    wf = {
        "ckpt": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": a.ckpt}},
        "pos": {"class_type": "CLIPTextEncode", "inputs": {"text": a.prompt, "clip": ["ckpt", 1]}},
        "neg": {"class_type": "CLIPTextEncode", "inputs": {"text": a.negative, "clip": ["ckpt", 1]}},
        "sample": {"class_type": "KSampler", "inputs": {
            "seed": a.seed, "steps": a.steps, "cfg": a.cfg, "sampler_name": a.sampler, "scheduler": a.scheduler,
            "denoise": (1.0 if mask_name else a.denoise) if init_name else 1.0, "model": ["ckpt", 0],
            "positive": ["pos", 0], "negative": ["neg", 0], "latent_image": ["latent", 0]}},
        "decode": {"class_type": "VAEDecode", "inputs": {"samples": ["sample", 0], "vae": ["ckpt", 2]}},
    }
    if init_name:
        wf["load"] = {"class_type": "LoadImage", "inputs": {"image": init_name}}
        if mask_name:
            wf["mask_img"] = {"class_type": "LoadImage", "inputs": {"image": mask_name}}
            wf["mask"] = {"class_type": "ImageToMask", "inputs": {"image": ["mask_img", 0], "channel": "red"}}
            wf["latent"] = {"class_type": "VAEEncodeForInpaint", "inputs": {"pixels": ["load", 0], "vae": ["ckpt", 2],
                                                                            "mask": ["mask", 0], "grow_mask_by": a.grow_mask}}
            # keep the unmasked pixels exactly: composite the decoded result over the original through the mask
            wf["composite"] = {"class_type": "ImageCompositeMasked", "inputs": {
                "destination": ["load", 0], "source": ["decode", 0], "x": 0, "y": 0, "resize_source": False, "mask": ["mask", 0]}}
        else:
            wf["latent"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["load", 0], "vae": ["ckpt", 2]}}
    else:
        wf["latent"] = {"class_type": "EmptyLatentImage", "inputs": {"width": a.width, "height": a.height, "batch_size": 1}}
    out = ["composite", 0] if mask_name else ["decode", 0]
    if a.upscale:
        out = upscale_nodes(wf, out, a.scale)
    wf["save"] = {"class_type": "SaveImage", "inputs": {"images": out, "filename_prefix": "studio"}}
    return wf


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompt", default="")
    ap.add_argument("--negative", default=None)
    ap.add_argument("--preset", choices=sorted(PRESETS))
    ap.add_argument("--width", type=int, default=0)
    ap.add_argument("--height", type=int, default=0)
    ap.add_argument("--steps", type=int, default=28)
    ap.add_argument("--cfg", type=float, default=6.5)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--sampler", default="dpmpp_2m")
    ap.add_argument("--scheduler", default="karras")
    ap.add_argument("--ckpt", default="sd_xl_base_1.0.safetensors")
    ap.add_argument("--init", type=Path, help="image-to-image / inpaint source")
    ap.add_argument("--denoise", type=float, default=0.55)
    ap.add_argument("--mask", type=Path, help="inpaint mask (white = regenerate), same size as --init")
    ap.add_argument("--grow-mask", type=int, default=8)
    ap.add_argument("--upscale", action="store_true", help="Real-ESRGAN after generation")
    ap.add_argument("--upscale-only", type=Path, help="upscale an existing image, no diffusion")
    ap.add_argument("--remove-bg", type=Path, help="cut the subject out of an existing image (transparent PNG)")
    ap.add_argument("--scale", type=float, default=4.0, help="final upscale factor (model is 4x)")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    p = PRESETS.get(a.preset, {})
    source = a.upscale_only or a.remove_bg
    if not source and not a.prompt:
        ap.error("--prompt is required (except with --upscale-only and --remove-bg)")
    a.prompt = a.prompt + p.get("suffix", "")
    a.negative = a.negative or p.get("neg", "blurry, low quality, watermark, text, logo, deformed")
    a.width, a.height = a.width or p.get("w", 1024), a.height or p.get("h", 1024)
    if a.mask and not a.init:
        ap.error("--mask needs --init")

    init_name = upload(source or a.init) if (source or a.init) else None
    mask_name = upload(a.mask) if a.mask else None
    client = uuid.uuid4().hex
    t0 = time.time()
    res = json.loads(call("/prompt", json.dumps({"prompt": workflow(a, init_name, mask_name), "client_id": client}).encode(),
                          {"Content-Type": "application/json"}))
    pid = res["prompt_id"]
    while True:
        hist = json.loads(call(f"/history/{pid}"))
        if pid in hist:
            h = hist[pid]
            if h.get("status", {}).get("status_str") == "error":
                raise SystemExit(json.dumps(h["status"], indent=1)[:2000])
            imgs = [i for o in h["outputs"].values() for i in o.get("images", [])]
            if imgs:
                break
        if time.time() - t0 > 1800:
            raise SystemExit("timeout")
        time.sleep(1.0)
    img = imgs[0]
    q = f"/view?filename={urllib.request.quote(img['filename'])}&subfolder={urllib.request.quote(img.get('subfolder', ''))}&type={img.get('type', 'output')}"
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_bytes(call(q))
    mode = "remove-bg" if a.remove_bg else "upscale" if a.upscale_only else "inpaint" if a.mask else "img2img" if a.init else "txt2img"
    meta = {k: (str(v) if isinstance(v, Path) else v) for k, v in vars(a).items()}
    lic = ["BiRefNet: MIT"] if a.remove_bg else [] if a.upscale_only else ["SDXL base 1.0: CreativeML Open RAIL++-M"]
    if a.upscale or a.upscale_only:
        lic.append("Real-ESRGAN x4plus: BSD-3-Clause (xinntao)")
    meta.update({"mode": mode, "seconds": round(time.time() - t0, 1), "engine": "ComfyUI (local)", "license": "; ".join(lic)})
    Path(str(a.out) + ".json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print(json.dumps({"out": str(a.out), "mode": mode, "seconds": meta["seconds"]}))


if __name__ == "__main__":
    main()
