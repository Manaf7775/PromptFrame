"""Smoke test: build a lit product scene and render frames.
blender -b --factory-startup -P smoke_render.py -- <out_pattern e.g. C:/x/frame_####.png> [engine CYCLES|EEVEE] [device GPU|CPU] [frames]"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import studio_lib as sl  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
out = argv[0] if argv else os.path.join(os.getcwd(), "blender_####.png")
engine = argv[1] if len(argv) > 1 else "CYCLES"
device = argv[2] if len(argv) > 2 else "CPU"
frames = int(argv[3]) if len(argv) > 3 else 1

sl.init_scene(540, 960, 30, seconds=frames / 30, engine=engine, samples=16)
backend = "CPU"
if engine.upper() == "CYCLES" and device.upper() == "GPU":
    backend = sl.use_gpu()
glass = sl.pbr("Shell", (0.05, 0.07, 0.15), metallic=0.8, roughness=0.4)
core = sl.pbr("Core", (0.15, 0.05, 0.3), emission=(0.55, 0.36, 0.96), strength=6)
ground = sl.pbr("Ground", (0.02, 0.02, 0.03), roughness=0.3)
sl.floor(mat=ground)
hero = sl.hero_icosphere(1.2, 1, glass, (0, 0, 1.4))
inner = sl.hero_icosphere(0.5, 0, core, (0, 0, 1.4))
sl.studio_lighting()
cam, _ = sl.camera((0, -7, 2.2), (0, 0, 1.3), lens=40)
sl.spin(hero, 0.25)
sl.output_png_sequence(out)
t0 = time.time()
sl.render_animation()
print(f"SMOKE_RESULT engine={engine} backend={backend} frames={frames} seconds={time.time() - t0:.1f}")
