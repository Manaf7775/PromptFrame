"""Podcast plate: presenter + robot companion at the studio desk, cut to whoever speaks, lip-synced per speaker.
Run through `studio plate <project> [--engine EEVEE|CYCLES] [--scale 0.5] [--seconds N]` (needs `studio voice` first).
Reads production/narration.timing.json (segments with speaker/start/end), production/lipsync_<speaker>.json,
meta.json "blender" (host look, set colours). Writes renders/plate/f_####.png and renders/plate.blend."""
import json
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(os.environ["STUDIO_ROOT"]) / "engines" / "blender" / "scripts"))
import bpy  # noqa: E402
import characters as ch  # noqa: E402
import studio_lib as sl  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:]
proj, engine, scale = Path(argv[0]), argv[1], float(argv[2])
limit = float(argv[3]) if len(argv) > 3 else 0.0
timing = json.loads((proj / "production" / "narration.timing.json").read_text(encoding="utf-8"))
meta = json.loads((proj / "meta.json").read_text(encoding="utf-8")) if (proj / "meta.json").exists() else {}
bm = meta.get("blender", {})
st = proj / "production" / "scene_times.json"
total = json.loads(st.read_text(encoding="utf-8"))["total"] if st.exists() else timing["duration"] + 1.5
fps = 30
seconds = min(total, limit) if limit else total
W, H = int(1080 * scale) // 2 * 2, int(1920 * scale) // 2 * 2
sl.init_scene(W, H, fps, seconds=seconds, engine=engine, samples=int(bm.get("samples", 24 if engine == "CYCLES" else 48)))
if engine == "CYCLES":
    print("GPU", sl.use_gpu())
F = int(round(total * fps))

# ---- set and cast (same look in every episode = continuity)
s = ch.studio_set("podcast", wall=bm.get("wall", "#1F1B18"), floor_col=bm.get("floor", "#3A2A22"),
                  accent=bm.get("led", "#FF7A1A"), warm=bm.get("warm", "#FFB36B"), screen=bm.get("screen", "#2A1C14"))
host = ch.presenter("Host", facing=20, **bm.get("host", {}))
bot = ch.robot("Bot", facing=-20, **bm.get("robot", {}))
ch.sit(host, s["chairs"][0])
bot.arm.location = (0.85, -0.15, 0.35)
bot.arm.rotation_euler.z = ch.R(-20)
cast = {"host": host, "robot": bot}
ch.idle(host, 1, F)
ch.idle(bot, 1, F, seed=3)
ch.expression(host, "happy", 1)
ch.expression(bot, "happy", 1)

# ---- lip-sync per speaker (cues are on the full-length stem, so no offset)
for sp, c in cast.items():
    f = proj / "production" / f"lipsync_{sp}.json"
    if f.exists():
        print("lipsync", sp, ch.lipsync(c, str(f)))

# ---- performance: speaker gestures on each line, listener nods, both blink
segs = timing["segments"]
moves = ["explain", "explain2", "present", "explain", "think"]
for i, g in enumerate(segs):
    c = cast.get(g.get("speaker"), host)
    other = bot if c is host else host
    f0, f1 = int(g["start"] * fps) + 1, int(g["end"] * fps) + 1
    ch.gesture(c, moves[i % len(moves)], f0 + 3, hold_frames=max(8, int((f1 - f0) * 0.45)), ease_frames=7)
    ch.gesture(other, "nod", f0 + int((f1 - f0) * 0.55))
    if i == len(segs) - 1:
        ch.expression(c, "happy", f0)
r = random.Random(11)
for c in cast.values():
    f = 20 + r.randint(0, 30)
    while f < F:
        ch.blink(c, f)
        f += 60 + r.randint(0, 50)

# ---- cameras: wide two-shot, close-ups; cut to the speaker, wide every fourth line and at the end
wide = ch.shot("wide", target=(0, 0.2, 1.05), loc=(0, -4.2, 1.5), lens=32)
bpy.context.view_layer.update()
duo = ch.shot("duo", target=(0, 0.2, 1.05), loc=(0, -4.6, 1.45), lens=32)
duo.data.shift_y = 0.17  # both characters sit lower in the frame, leaving the top free for a topic card
bpy.context.view_layer.update()
close = {"host": ch.close_up("c_host", host), "robot": ch.close_up("c_robot", bot)}
for cam in [wide, duo, *close.values()]:
    ch.push_in(cam, 1, F, 0.08)
ch.cut(wide, 1)
for i, g in enumerate(segs):
    if i == 0:
        continue  # the cold open stays wide under the title card
    cam = duo if g.get("card") else wide if i % 4 == 3 else close.get(g.get("speaker"), wide)
    ch.cut(cam, int(max(0.0, g["start"] - 0.12) * fps) + 1)
ch.cut(wide, int((segs[-1]["end"] + 0.25) * fps) + 1)
ch.studio_lights(key=bm.get("key", 750))
ch.look()

(proj / "renders" / "plate").mkdir(parents=True, exist_ok=True)
sl.output_png_sequence(str(proj / "renders" / "plate" / "f_"))
bpy.context.scene.render.use_overwrite = False  # keep finished frames, so an interrupted render continues
bpy.ops.render.render(animation=True)
ch.save(str(proj / "renders" / "plate.blend"))
print("PLATE", json.dumps({"frames": bpy.context.scene.frame_end, "size": [W, H], "engine": engine}))
