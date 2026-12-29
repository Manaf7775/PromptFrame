"""Reusable Blender (5.x) helpers for PromptFrame. Import from a script run with:
    blender -b --factory-startup -P your_script.py -- <args>
Inside the script:  import sys, os; sys.path.insert(0, os.path.dirname(__file__)); import studio_lib as sl

Covers: scene init, studio product lighting, camera moves, object animation, procedural environment,
text animation, transparent renders, image sequences, video renders and GPU (HIP) / CPU device selection.
"""
from __future__ import annotations

import math

import bpy


# ---------- scene ----------
def init_scene(width=1080, height=1920, fps=30, seconds=5.0, engine="EEVEE", samples=64):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.resolution_x, sc.render.resolution_y = width, height
    sc.render.resolution_percentage = 100
    sc.render.fps = fps
    sc.frame_start, sc.frame_end = 1, max(1, int(round(seconds * fps)))
    set_engine(engine, samples)
    world = bpy.data.worlds.new("World")
    sc.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.004, 0.005, 0.01, 1)
    sc.view_settings.view_transform = "AgX" if "AgX" in [i.identifier for i in sc.view_settings.bl_rna.properties["view_transform"].enum_items] else "Filmic"
    return sc


def set_engine(engine="EEVEE", samples=64):
    sc = bpy.context.scene
    ids = [i.identifier for i in sc.render.bl_rna.properties["engine"].enum_items]
    if engine.upper() == "CYCLES":
        sc.render.engine = "CYCLES"
        sc.cycles.samples = samples
        sc.cycles.use_denoising = True
    else:
        sc.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in ids else "BLENDER_EEVEE"
        try:
            sc.eevee.taa_render_samples = samples
        except AttributeError:
            pass


def use_gpu(prefer=("HIP", "ONEAPI", "CUDA", "OPTIX", "METAL")) -> str:
    """Enable a Cycles GPU backend if one has devices; returns the backend used or 'CPU'."""
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for backend in prefer:
        try:
            prefs.compute_device_type = backend
        except TypeError:
            continue
        prefs.get_devices()
        devs = [d for d in prefs.devices if d.type == backend]
        if devs:
            for d in prefs.devices:
                d.use = d.type == backend
            bpy.context.scene.cycles.device = "GPU"
            return backend + ":" + ",".join(d.name for d in devs)
    bpy.context.scene.cycles.device = "CPU"
    return "CPU"


# ---------- materials ----------
def pbr(name, color=(0.8, 0.8, 0.8), metallic=0.0, roughness=0.45, emission=None, strength=0.0, alpha=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Metallic"].default_value = metallic
    b.inputs["Roughness"].default_value = roughness
    b.inputs["Alpha"].default_value = alpha
    if emission:
        b.inputs["Emission Color"].default_value = (*emission, 1)
        b.inputs["Emission Strength"].default_value = strength
    return m


# ---------- lighting ----------
def studio_lighting(key_energy=1200, rim_color=(0.18, 0.55, 1.0), fill_color=(0.55, 0.36, 0.96)):
    """Warm key upper-left, cool rim behind, coloured fill: product-shot lighting."""
    def area(name, loc, rot, energy, color, size):
        d = bpy.data.lights.new(name, "AREA")
        d.energy, d.color, d.size = energy, color, size
        o = bpy.data.objects.new(name, d)
        o.location, o.rotation_euler = loc, rot
        bpy.context.collection.objects.link(o)
        return o
    key = area("Key", (-4, -4, 5), (math.radians(50), 0, math.radians(-45)), key_energy, (1.0, 0.92, 0.82), 3)
    rim = area("Rim", (3, 4, 3), (math.radians(-60), 0, math.radians(150)), key_energy * 1.4, rim_color, 2)
    fill = area("Fill", (4, -3, 0.5), (math.radians(80), 0, math.radians(50)), key_energy * 0.35, fill_color, 4)
    return key, rim, fill


# ---------- camera ----------
def camera(loc=(0, -8, 1.5), target=(0, 0, 1), lens=35):
    cd = bpy.data.cameras.new("Camera")
    cd.lens = lens
    cam = bpy.data.objects.new("Camera", cd)
    bpy.context.collection.objects.link(cam)
    cam.location = loc
    tgt = bpy.data.objects.new("CamTarget", None)
    tgt.location = target
    bpy.context.collection.objects.link(tgt)
    c = cam.constraints.new("TRACK_TO")
    c.target, c.track_axis, c.up_axis = tgt, "TRACK_NEGATIVE_Z", "UP_Y"
    bpy.context.scene.camera = cam
    return cam, tgt


def dolly(cam, start_loc, end_loc, f0=None, f1=None, ease="BEZIER"):
    sc = bpy.context.scene
    f0 = f0 or sc.frame_start
    f1 = f1 or sc.frame_end
    cam.location = start_loc
    cam.keyframe_insert("location", frame=f0)
    cam.location = end_loc
    cam.keyframe_insert("location", frame=f1)
    _interp(cam, ease)


def orbit(cam, radius=8, height=1.5, degrees=90, f0=None, f1=None):
    sc = bpy.context.scene
    f0 = f0 or sc.frame_start
    f1 = f1 or sc.frame_end
    for f in range(f0, f1 + 1, max(1, (f1 - f0) // 12)):
        a = math.radians(-90 + degrees * (f - f0) / max(1, f1 - f0))
        cam.location = (radius * math.cos(a), radius * math.sin(a), height)
        cam.keyframe_insert("location", frame=f)


# ---------- animation ----------
def spin(obj, turns=1.0, axis="Z", f0=None, f1=None):
    sc = bpy.context.scene
    f0 = f0 or sc.frame_start
    f1 = f1 or sc.frame_end
    i = "XYZ".index(axis)
    obj.rotation_euler[i] = 0
    obj.keyframe_insert("rotation_euler", index=i, frame=f0)
    obj.rotation_euler[i] = turns * 2 * math.pi
    obj.keyframe_insert("rotation_euler", index=i, frame=f1)
    _interp(obj, "LINEAR")


def pop_in(obj, f0, dur=12, scale=1.0):
    obj.scale = (0.001,) * 3
    obj.keyframe_insert("scale", frame=f0)
    obj.scale = (scale,) * 3
    obj.keyframe_insert("scale", frame=f0 + dur)
    _interp(obj, "BEZIER")


def _interp(obj, mode):
    ad = obj.animation_data
    if not ad or not ad.action:
        return
    try:
        curves = ad.action.fcurves
    except AttributeError:  # Blender 5 layered actions
        curves = [fc for layer in ad.action.layers for strip in layer.strips for bag in strip.channelbags for fc in bag.fcurves]
    for fc in curves:
        for k in fc.keyframe_points:
            k.interpolation = mode


# ---------- objects / environment ----------
def hero_icosphere(radius=1.2, subdiv=1, mat=None, loc=(0, 0, 1.2)):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=subdiv, radius=radius, location=loc)
    o = bpy.context.active_object
    bpy.ops.object.shade_flat()
    if mat:
        o.data.materials.append(mat)
    return o


def floor(size=60, mat=None):
    bpy.ops.mesh.primitive_plane_add(size=size, location=(0, 0, 0))
    o = bpy.context.active_object
    if mat:
        o.data.materials.append(mat)
    return o


def procedural_pillars(count=40, seed=7, radius=14, mat=None):
    """Geometry-free procedural set: a ring of pillars of seeded heights (deterministic)."""
    import random
    rnd = random.Random(seed)
    objs = []
    for i in range(count):
        a = 2 * math.pi * i / count
        h = 0.5 + rnd.random() * 4
        bpy.ops.mesh.primitive_cube_add(size=1, location=(radius * math.cos(a), radius * math.sin(a), h / 2))
        o = bpy.context.active_object
        o.scale = (0.4, 0.4, h)
        if mat:
            o.data.materials.append(mat)
        objs.append(o)
    return objs


def text(body, size=0.6, loc=(0, 0, 2.6), mat=None, extrude=0.04):
    bpy.ops.object.text_add(location=loc, rotation=(math.radians(90), 0, 0))
    t = bpy.context.active_object
    t.data.body = body
    t.data.size = size
    t.data.extrude = extrude
    t.data.align_x = "CENTER"
    if mat:
        t.data.materials.append(mat)
    return t


# ---------- output ----------
def output_png_sequence(path_pattern, transparent=False):
    sc = bpy.context.scene
    sc.render.film_transparent = transparent
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA" if transparent else "RGB"
    sc.render.filepath = path_pattern


def render_animation():
    bpy.ops.render.render(animation=True)


def render_still(path, frame=1):
    sc = bpy.context.scene
    sc.frame_set(frame)
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)


# Blender 5 removed the built-in FFmpeg movie output path in favour of image sequences for reliability here;
# encode sequences with FFmpeg:  ffmpeg -framerate 30 -i frame_%04d.png -c:v libx264 -pix_fmt yuv420p out.mp4
