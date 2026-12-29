"""PromptFrame character + set library for Blender 5.3 (background mode). Original designs, procedural, editable.

    import os, sys; sys.path.insert(0, os.path.join(os.environ["STUDIO_ROOT"], "engines", "blender", "scripts"))
    import studio_lib as sl, characters as ch
    sl.init_scene(1080, 1920, 30, seconds=6, engine="EEVEE", samples=32)
    set_ = ch.studio_set("podcast")                      # or "desk" (personal studio with monitor + keyboard)
    host = ch.presenter("Host", loc=(-0.75, 0, 0), facing=20)
    bot  = ch.robot("Bot", loc=(0.75, 0, 0), facing=-20)
    ch.sit(host, set_["chairs"][0]); ch.idle(host, 1, 180); ch.idle(bot, 1, 180)
    ch.lipsync(host, "production/host_cues.json", offset_s=0.0)   # Rhubarb JSON (studio lipsync)
    ch.gesture(host, "explain", 40); ch.expression(bot, "happy", 90)
    cam = ch.shot("wide", target=(0, 0, 1.1)); ...

Characters
  presenter(name, skin, hair, top, pants, shoes, beard)  stylized human (original design): armature with
      root/hips/spine/chest/neck/head/arms/hands/legs; parts are rigid-parented to bones (toy/claymation rig).
  robot(name, body, accent, eye)                          floating companion: body/head/arms bones, emissive
      eyes + mouth bar, antenna, hover ring.
Animation (all keyframed; Blender 5 layered actions)
  pose(char, frame, name|dict) · idle(char, f0, f1) · blink(char, frame) · gesture(char, name, frame)
  (wave, point, explain, think, present, nod, shrug, celebrate) · typing(char, f0, f1) · sit(char, chair)
  walk(char, f0, f1, start, end) · look_at(char, frame, yaw, pitch) · expression(char, name, frame)
  (neutral, happy, surprised, thinking, sad) · lipsync(char, rhubarb_json, offset_s)
Sets + camera
  studio_set("podcast"|"desk") · shot(name, target, loc, lens) · cut(cam, frame) · push_in · shake · dof
  screen_media(obj, image_or_sequence) · save(path)
Rigify
  rigify_check() enables the bundled Rigify add-on and generates a human metarig rig (verification + starting point
  for hand-modelled characters). The library characters use the simpler rigid rig on purpose: fast, robust, editable.
"""
from __future__ import annotations

import json
import math
import random

import bpy
from mathutils import Euler, Matrix, Vector

import studio_lib as sl

R = math.radians


# ------------------------------------------------------------------ materials
def mat(name, color, rough=0.5, metal=0.0, emit=None, strength=0.0, sss=0.0, coat=0.0):
    m = sl.pbr(name, color, metallic=metal, roughness=rough, emission=emit, strength=strength)
    b = m.node_tree.nodes["Principled BSDF"]
    for k, v in (("Subsurface Weight", sss), ("Coat Weight", coat)):
        if v and k in b.inputs:
            b.inputs[k].default_value = v
    if sss and "Subsurface Radius" in b.inputs:
        b.inputs["Subsurface Radius"].default_value = (0.9, 0.35, 0.2)
    return m


def hexrgb(h):
    h = h.lstrip("#")
    return tuple((int(h[i:i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4))


# ------------------------------------------------------------------ primitives
def _sel(o):
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o


def ellipsoid(name, loc, scale, material, seg=32, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=seg // 2, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    o.scale = scale
    bpy.ops.object.shade_smooth()
    o.data.materials.append(material)
    return o


def rbox(name, loc, size, material, bevel=0.3, rot=(0, 0, 0)):
    """Rounded box: size = full extents (x, y, z); bevel = fraction of the smallest half-extent."""
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    o.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    mod = o.modifiers.new("Bevel", "BEVEL")
    mod.width = min(size) / 2 * bevel
    mod.segments = 6
    mod.limit_method = "NONE"
    bpy.ops.object.shade_smooth()
    o.data.materials.append(material)
    return o


def cylinder(name, p0, p1, radius, material, verts=24):
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=radius, depth=d.length, location=(p0 + p1) / 2)
    o = bpy.context.active_object
    o.name = name
    o.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    bpy.ops.object.shade_smooth()
    o.data.materials.append(material)
    return o


def limb(name, p0, p1, radius, material):
    """Capsule-like ellipsoid between two points (rest pose)."""
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    o = ellipsoid(name, (p0 + p1) / 2, (radius, radius, d.length / 2 + radius * 0.6), material)
    o.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    return o


# ------------------------------------------------------------------ rig
class Char:
    def __init__(self, name, kind, arm):
        self.name, self.kind, self.arm = name, kind, arm
        self.parts = {}
        self.eyes, self.brows, self.pupils = [], [], []
        self.mouth = None
        self.rest = {}

    def bone(self, n):
        return self.arm.pose.bones[n]


def _armature(name, bones):
    ad = bpy.data.armatures.new(name + "_rig")
    arm = bpy.data.objects.new(name + "_rig", ad)
    bpy.context.collection.objects.link(arm)
    _sel(arm)
    bpy.ops.object.mode_set(mode="EDIT")
    for n, h, t, p in bones:
        eb = ad.edit_bones.new(n)
        eb.head, eb.tail = h, t
        eb.roll = 0.0
        if p:
            eb.parent = ad.edit_bones[p]
    bpy.ops.object.mode_set(mode="OBJECT")
    for pb in arm.pose.bones:
        pb.rotation_mode = "XYZ"
    ad.display_type = "STICK"
    arm.show_in_front = True
    arm.hide_render = True
    return arm


def _attach(obj, arm, bone):
    b = arm.data.bones[bone]
    P = arm.matrix_world @ b.matrix_local @ Matrix.Translation((0, b.length, 0))
    obj.parent = arm
    obj.parent_type = "BONE"
    obj.parent_bone = bone
    obj.matrix_parent_inverse = P.inverted()


def _place(char, loc, facing):
    char.arm.location = loc
    char.arm.rotation_euler = (0, 0, R(facing))
    for o in char.parts.values():
        o["char"] = char.name


# ------------------------------------------------------------------ characters
def presenter(name="Host", loc=(0, 0, 0), facing=0, skin="#C98E6B", hair="#1B1410", top="#2D5BFF", pants="#1E2233",
              shoes="#F2F2F2", beard=True, eyes="#2A1A12"):
    """Original stylized human presenter (≈1.8 m), friendly big-head proportions."""
    bones = [("root", (0, 0, 0), (0, 0, 0.3), None), ("hips", (0, 0, 0.92), (0, 0, 1.05), "root"),
             ("spine", (0, 0, 1.05), (0, 0, 1.25), "hips"), ("chest", (0, 0, 1.25), (0, 0, 1.45), "spine"),
             ("neck", (0, 0, 1.45), (0, 0, 1.56), "chest"), ("head", (0, 0, 1.56), (0, 0, 1.95), "neck")]
    for s, x in (("L", 1), ("R", -1)):
        bones += [(f"shoulder.{s}", (0.05 * x, 0, 1.42), (0.2 * x, 0, 1.42), "chest"),
                  (f"upper_arm.{s}", (0.21 * x, 0, 1.41), (0.23 * x, 0, 1.13), f"shoulder.{s}"),
                  (f"forearm.{s}", (0.23 * x, 0, 1.13), (0.245 * x, 0, 0.88), f"upper_arm.{s}"),
                  (f"hand.{s}", (0.245 * x, 0, 0.88), (0.25 * x, 0, 0.8), f"forearm.{s}"),
                  (f"thigh.{s}", (0.1 * x, 0, 0.93), (0.1 * x, 0, 0.52), "hips"),
                  (f"shin.{s}", (0.1 * x, 0, 0.52), (0.1 * x, 0, 0.1), f"thigh.{s}"),
                  (f"foot.{s}", (0.1 * x, 0, 0.1), (0.1 * x, -0.12, 0.03), f"shin.{s}")]
    arm = _armature(name, bones)
    c = Char(name, "human", arm)
    m_skin = mat(f"{name}_skin", hexrgb(skin), 0.55, sss=0.12)
    m_hair = mat(f"{name}_hair", hexrgb(hair), 0.65)
    m_top = mat(f"{name}_top", hexrgb(top), 0.8)
    m_pants = mat(f"{name}_pants", hexrgb(pants), 0.85)
    m_shoe = mat(f"{name}_shoe", hexrgb(shoes), 0.5)
    m_white = mat(f"{name}_eyewhite", (0.92, 0.92, 0.9), 0.25)
    m_iris = mat(f"{name}_iris", hexrgb(eyes), 0.2, coat=0.6)
    m_mouth = mat(f"{name}_mouth", (0.07, 0.012, 0.015), 0.7)
    P = c.parts
    P["pelvis"] = ellipsoid(f"{name}_pelvis", (0, 0, 0.97), (0.19, 0.13, 0.12), m_pants); _attach(P["pelvis"], arm, "hips")
    P["belly"] = ellipsoid(f"{name}_belly", (0, 0, 1.13), (0.185, 0.13, 0.13), m_top); _attach(P["belly"], arm, "spine")
    P["torso"] = ellipsoid(f"{name}_torso", (0, 0, 1.3), (0.22, 0.145, 0.19), m_top); _attach(P["torso"], arm, "chest")
    P["hood"] = ellipsoid(f"{name}_collar", (0, 0.01, 1.45), (0.12, 0.1, 0.05), m_top); _attach(P["hood"], arm, "chest")
    P["neck"] = ellipsoid(f"{name}_neck", (0, 0, 1.51), (0.055, 0.055, 0.07), m_skin); _attach(P["neck"], arm, "neck")
    P["head"] = ellipsoid(f"{name}_head", (0, 0, 1.75), (0.18, 0.19, 0.215), m_skin); _attach(P["head"], arm, "head")
    P["jaw"] = ellipsoid(f"{name}_jaw", (0, -0.02, 1.64), (0.145, 0.15, 0.1), m_skin); _attach(P["jaw"], arm, "head")
    P["hair"] = ellipsoid(f"{name}_hair", (0, 0.03, 1.83), (0.19, 0.195, 0.16), m_hair); _attach(P["hair"], arm, "head")
    P["fringe"] = ellipsoid(f"{name}_fringe", (0.03, -0.12, 1.89), (0.14, 0.07, 0.05), m_hair, rot=(R(-20), 0, R(-8))); _attach(P["fringe"], arm, "head")
    if beard:
        P["beard"] = ellipsoid(f"{name}_beard", (0, -0.035, 1.615), (0.15, 0.15, 0.085), m_hair); _attach(P["beard"], arm, "head")
    for s, x in (("L", 1), ("R", -1)):
        P[f"ear.{s}"] = ellipsoid(f"{name}_ear.{s}", (0.178 * x, 0.0, 1.74), (0.03, 0.02, 0.045), m_skin); _attach(P[f"ear.{s}"], arm, "head")
        e = ellipsoid(f"{name}_eye.{s}", (0.068 * x, -0.16, 1.765), (0.036, 0.03, 0.04), m_white); _attach(e, arm, "head")
        p = ellipsoid(f"{name}_pupil.{s}", (0.068 * x, -0.187, 1.763), (0.021, 0.008, 0.024), m_iris); _attach(p, arm, "head")
        b = rbox(f"{name}_brow.{s}", (0.072 * x, -0.17, 1.83), (0.075, 0.02, 0.018), m_hair, bevel=0.9, rot=(0, R(-6 * x), 0)); _attach(b, arm, "head")
        c.eyes.append(e); c.pupils.append(p); c.brows.append(b)
        P[f"eye.{s}"], P[f"pupil.{s}"], P[f"brow.{s}"] = e, p, b
        P[f"shoulder.{s}"] = ellipsoid(f"{name}_shoulder.{s}", (0.2 * x, 0, 1.39), (0.08, 0.08, 0.07), m_top); _attach(P[f"shoulder.{s}"], arm, f"shoulder.{s}")
        P[f"uarm.{s}"] = limb(f"{name}_uarm.{s}", (0.21 * x, 0, 1.4), (0.23 * x, 0, 1.14), 0.058, m_top); _attach(P[f"uarm.{s}"], arm, f"upper_arm.{s}")
        P[f"farm.{s}"] = limb(f"{name}_farm.{s}", (0.23 * x, 0, 1.13), (0.245 * x, 0, 0.9), 0.05, m_top); _attach(P[f"farm.{s}"], arm, f"forearm.{s}")
        P[f"hand.{s}"] = ellipsoid(f"{name}_hand.{s}", (0.248 * x, 0, 0.85), (0.045, 0.03, 0.06), m_skin); _attach(P[f"hand.{s}"], arm, f"hand.{s}")
        P[f"thumb.{s}"] = ellipsoid(f"{name}_thumb.{s}", (0.235 * x, -0.03, 0.87), (0.016, 0.016, 0.03), m_skin); _attach(P[f"thumb.{s}"], arm, f"hand.{s}")
        P[f"thigh.{s}"] = limb(f"{name}_thigh.{s}", (0.1 * x, 0, 0.92), (0.1 * x, 0, 0.53), 0.08, m_pants); _attach(P[f"thigh.{s}"], arm, f"thigh.{s}")
        P[f"shin.{s}"] = limb(f"{name}_shin.{s}", (0.1 * x, 0, 0.52), (0.1 * x, 0, 0.12), 0.062, m_pants); _attach(P[f"shin.{s}"], arm, f"shin.{s}")
        P[f"shoe.{s}"] = ellipsoid(f"{name}_shoe.{s}", (0.1 * x, -0.04, 0.05), (0.065, 0.12, 0.05), m_shoe); _attach(P[f"shoe.{s}"], arm, f"foot.{s}")
    P["nose"] = ellipsoid(f"{name}_nose", (0, -0.198, 1.72), (0.024, 0.022, 0.028), m_skin); _attach(P["nose"], arm, "head")
    c.mouth = ellipsoid(f"{name}_mouth", (0, -0.168, 1.655), (0.042, 0.02, 0.011), m_mouth); _attach(c.mouth, arm, "head")
    P["mouth"] = c.mouth
    c.rest = {o.name: tuple(o.scale) for o in [c.mouth, *c.eyes, *c.pupils]}
    c.rest.update({f"{o.name}@loc": tuple(o.location) for o in [*c.brows, *c.pupils]})
    _place(c, loc, facing)
    pose(c, 1, "rest")
    return c


def robot(name="Bot", loc=(0, 0, 0), facing=0, body="#EEF1F6", accent="#FF7A1A", eye="#3FE0FF", float_height=0.0):
    """Original floating robot companion (≈1.1 m tall incl. hover ring), glossy shell, emissive face."""
    bones = [("root", (0, 0, 0.55), (0, 0, 0.75), None), ("body", (0, 0, 0.75), (0, 0, 1.2), "root"),
             ("head", (0, 0, 1.24), (0, 0, 1.6), "body")]
    for s, x in (("L", 1), ("R", -1)):
        bones += [(f"arm.{s}", (0.27 * x, 0, 1.1), (0.29 * x, 0, 0.92), "body"), (f"hand.{s}", (0.29 * x, 0, 0.92), (0.29 * x, 0, 0.84), f"arm.{s}")]
    arm = _armature(name, bones)
    c = Char(name, "robot", arm)
    m_body = mat(f"{name}_shell", hexrgb(body), 0.22, coat=0.8)
    m_acc = mat(f"{name}_accent", hexrgb(accent), 0.35, coat=0.4)
    m_visor = mat(f"{name}_visor", (0.01, 0.012, 0.02), 0.12, metal=0.3, coat=1.0)
    m_eye = mat(f"{name}_eye", hexrgb(eye), 0.3, emit=hexrgb(eye), strength=6.0)
    m_joint = mat(f"{name}_joint", (0.08, 0.09, 0.11), 0.4, metal=0.6)
    P = c.parts
    P["body"] = ellipsoid(f"{name}_body", (0, 0, 0.98), (0.22, 0.2, 0.25), m_body); _attach(P["body"], arm, "body")
    P["belt"] = cylinder(f"{name}_belt", (0, 0, 0.94), (0, 0, 0.98), 0.215, m_acc); _attach(P["belt"], arm, "body")
    P["core"] = ellipsoid(f"{name}_core", (0, -0.19, 1.06), (0.045, 0.02, 0.045), m_eye); _attach(P["core"], arm, "body")
    P["neck"] = cylinder(f"{name}_neck", (0, 0, 1.2), (0, 0, 1.28), 0.06, m_joint); _attach(P["neck"], arm, "head")
    P["head"] = rbox(f"{name}_head", (0, 0, 1.42), (0.36, 0.3, 0.27), m_body, bevel=0.75); _attach(P["head"], arm, "head")
    P["visor"] = rbox(f"{name}_visor", (0, -0.075, 1.42), (0.3, 0.17, 0.2), m_visor, bevel=0.8); _attach(P["visor"], arm, "head")
    P["antenna"] = cylinder(f"{name}_antenna", (0, 0, 1.55), (0, 0, 1.68), 0.008, m_joint); _attach(P["antenna"], arm, "head")
    P["tip"] = ellipsoid(f"{name}_tip", (0, 0, 1.69), (0.022,) * 3, m_eye); _attach(P["tip"], arm, "head")
    for s, x in (("L", 1), ("R", -1)):
        P[f"ear.{s}"] = cylinder(f"{name}_ear.{s}", (0.175 * x, 0, 1.42), (0.2 * x, 0, 1.42), 0.055, m_acc); _attach(P[f"ear.{s}"], arm, "head")
        e = ellipsoid(f"{name}_eye.{s}", (0.068 * x, -0.161, 1.445), (0.03, 0.01, 0.042), m_eye); _attach(e, arm, "head")
        c.eyes.append(e); P[f"eye.{s}"] = e
        P[f"arm.{s}"] = limb(f"{name}_arm.{s}", (0.27 * x, 0, 1.08), (0.29 * x, 0, 0.94), 0.045, m_body); _attach(P[f"arm.{s}"], arm, f"arm.{s}")
        P[f"hand.{s}"] = ellipsoid(f"{name}_hand.{s}", (0.29 * x, 0, 0.88), (0.05, 0.045, 0.055), m_acc); _attach(P[f"hand.{s}"], arm, f"hand.{s}")
    c.mouth = ellipsoid(f"{name}_mouth", (0, -0.161, 1.365), (0.05, 0.008, 0.009), m_eye); _attach(c.mouth, arm, "head")
    P["mouth"] = c.mouth
    bpy.ops.mesh.primitive_torus_add(major_radius=0.13, minor_radius=0.018, location=(0, 0, 0.7))
    ring = bpy.context.active_object; ring.name = f"{name}_hover"; ring.data.materials.append(m_eye)
    bpy.ops.object.shade_smooth(); _attach(ring, arm, "root"); P["hover"] = ring
    c.rest = {o.name: tuple(o.scale) for o in [c.mouth, *c.eyes]}
    _place(c, (loc[0], loc[1], loc[2] + float_height), facing)
    pose(c, 1, "rest")
    return c


# ------------------------------------------------------------------ posing
POSES = {
    "human": {
        "rest": {"upper_arm.L": (0, 0, 0), "upper_arm.R": (0, 0, 0), "forearm.L": (0, 0, 0), "forearm.R": (0, 0, 0),
                 "hand.L": (0, 0, 0), "hand.R": (0, 0, 0), "head": (0, 0, 0), "neck": (0, 0, 0), "chest": (0, 0, 0)},
        "wave": {"upper_arm.R": (0, 0, -150), "forearm.R": (0, 0, -20), "hand.R": (0, 0, 0)},
        "wave2": {"upper_arm.R": (0, 0, -150), "forearm.R": (0, 0, 20), "hand.R": (0, 0, 0)},
        "point": {"upper_arm.R": (70, 0, -20), "forearm.R": (10, 0, 0), "hand.R": (0, 0, 0)},
        "explain": {"upper_arm.L": (40, 0, 25), "forearm.L": (60, 0, 0), "upper_arm.R": (40, 0, -25), "forearm.R": (60, 0, 0),
                    "hand.L": (0, 0, 20), "hand.R": (0, 0, -20)},
        "explain2": {"upper_arm.L": (35, 0, 35), "forearm.L": (50, 0, 0), "upper_arm.R": (45, 0, -15), "forearm.R": (70, 0, 0)},
        "think": {"upper_arm.R": (30, 0, -10), "forearm.R": (140, 0, 25), "hand.R": (0, 0, 0), "head": (-8, 0, -10)},
        "present": {"upper_arm.R": (45, 0, -55), "forearm.R": (15, 0, 0), "hand.R": (0, 0, -20)},
        "shrug": {"upper_arm.L": (10, 0, 30), "forearm.L": (80, 0, 30), "upper_arm.R": (10, 0, -30), "forearm.R": (80, 0, -30),
                  "head": (0, 0, 8), "chest": (0, 0, 0)},
        "celebrate": {"upper_arm.L": (0, 0, 160), "forearm.L": (0, 0, 10), "upper_arm.R": (0, 0, -160), "forearm.R": (0, 0, -10)},
        "type": {"upper_arm.L": (35, 0, 8), "forearm.L": (65, 0, -10), "upper_arm.R": (35, 0, -8), "forearm.R": (65, 0, 10),
                 "hand.L": (-10, 0, 0), "hand.R": (-10, 0, 0)},
        "sit": {"thigh.L": (90, 0, 0), "thigh.R": (90, 0, 0), "shin.L": (-90, 0, 0), "shin.R": (-90, 0, 0), "foot.L": (0, 0, 0), "foot.R": (0, 0, 0)},
        "stand": {"thigh.L": (0, 0, 0), "thigh.R": (0, 0, 0), "shin.L": (0, 0, 0), "shin.R": (0, 0, 0)},
    },
    "robot": {
        "rest": {"arm.L": (0, 0, 10), "arm.R": (0, 0, -10), "hand.L": (0, 0, 0), "hand.R": (0, 0, 0), "head": (0, 0, 0), "body": (0, 0, 0)},
        "wave": {"arm.R": (0, 0, -140), "hand.R": (0, 0, -20)},
        "wave2": {"arm.R": (0, 0, -140), "hand.R": (0, 0, 20)},
        "point": {"arm.R": (75, 0, -15)},
        "explain": {"arm.L": (45, 0, 30), "arm.R": (45, 0, -30), "hand.L": (30, 0, 0), "hand.R": (30, 0, 0)},
        "explain2": {"arm.L": (30, 0, 40), "arm.R": (60, 0, -20)},
        "think": {"arm.R": (100, 0, 30), "head": (-6, 0, 12)},
        "present": {"arm.R": (40, 0, -60)},
        "shrug": {"arm.L": (20, 0, 60), "arm.R": (20, 0, -60), "head": (0, 10, 0)},
        "celebrate": {"arm.L": (0, 0, 150), "arm.R": (0, 0, -150)},
        "type": {"arm.L": (60, 0, 10), "arm.R": (60, 0, -10)},
    },
}


def rot(char, bone, deg, frame=None):
    """Set a bone rotation in intuitive degrees: for limbs hanging down (arms, legs) +X swings forward and +Z swings
    outward on the left (use -Z outward on the right); spine/neck/head: +X tips forward, +Y turns, +Z tilts."""
    b = char.arm.data.bones[bone]
    x, y, z = deg
    if b.vector.z < -0.5 * b.length:  # bone hangs down: its local X/Z point the other way round
        x, z = -x, -z
    pb = char.bone(bone)
    pb.rotation_euler = Euler((R(x), R(y), R(z)), "XYZ")
    if frame is not None:
        pb.keyframe_insert("rotation_euler", frame=frame)


def pose(char, frame, name_or_dict, interp="BEZIER"):
    d = POSES[char.kind][name_or_dict] if isinstance(name_or_dict, str) else name_or_dict
    for bone, r in d.items():
        if bone not in char.arm.pose.bones:
            continue
        rot(char, bone, r, frame)
    return frame


def hold(char, f0, f1, name):
    pose(char, f0, name)
    pose(char, f1, name)


def gesture(char, name, frame, hold_frames=24, ease_frames=8, back_to="rest"):
    """Rest → gesture → hold → rest. Two-key gestures (wave) oscillate."""
    pose(char, frame, back_to if back_to in POSES[char.kind] else "rest")
    if name in ("wave",):
        f = frame + ease_frames
        for i in range(4):
            pose(char, f + i * 6, "wave" if i % 2 == 0 else "wave2")
        end = f + 4 * 6
    elif name == "nod":
        b = "neck" if char.kind == "human" else "head"
        for i, a in enumerate((0, 12, -2, 10, 0)):
            k = char.bone(b); k.rotation_euler.x = R(a); k.keyframe_insert("rotation_euler", frame=frame + i * 5)
        return frame + 25
    else:
        pose(char, frame + ease_frames, name)
        end = frame + ease_frames + hold_frames
        pose(char, end, name)
    pose(char, end + ease_frames, back_to if back_to in POSES[char.kind] else "rest")
    return end + ease_frames


def typing(char, f0, f1, speed=4):
    """Seated typing: forearms forward, hands tapping alternately."""
    pose(char, f0, "type")
    f = f0 + 6
    i = 0
    while f < f1 - 6:
        for s, ph in (("L", 0), ("R", 1)):
            rot(char, f"hand.{s}", (-10 + (14 if (i + ph) % 2 else -4), 0, 0), f)
        f += speed
        i += 1
    pose(char, f1, "type")


def sit(char, chair=None, frame=1):
    """Seat a human on a chair object (uses the chair's 'seat_height' property) or at a given height."""
    pose(char, frame, "sit")
    seat = chair["seat_height"] if chair is not None and "seat_height" in chair else 0.5
    h = char.bone("hips")
    # hips sit on the seat: lower the root so the thighs (z≈0.92 at rest) rest at seat height + thigh radius
    r = char.bone("root")
    r.location = (0, -(0.92 - seat - 0.08), 0)  # bone space: Y is up
    r.keyframe_insert("location", frame=frame)
    if chair is not None:
        char.arm.location.x, char.arm.location.y = chair.location.x, chair.location.y + 0.02
        char.arm.rotation_euler.z = chair.rotation_euler.z
    h.rotation_euler = Euler((R(-6), 0, 0), "XYZ")
    h.keyframe_insert("rotation_euler", frame=frame)


def idle(char, f0, f1, seed=0, amount=1.0):
    """Breathing + subtle sway + blinks (human), hover bob + sway + blinks (robot). Deterministic per seed."""
    rnd = random.Random(seed + hash(char.name) % 1000)
    period = 72
    if char.kind == "human":
        for f in range(f0, f1 + 1, period // 4):
            ph = (f - f0) / period * 2 * math.pi
            ch_ = char.bone("chest")
            ch_.rotation_euler.x = R(1.5 * amount * math.sin(ph))
            ch_.rotation_euler.y = R(1.2 * amount * math.sin(ph * 0.5 + 1))
            ch_.keyframe_insert("rotation_euler", frame=f)
            sp = char.bone("spine")
            sp.rotation_euler.z = R(1.5 * amount * math.sin(ph * 0.37))
            sp.keyframe_insert("rotation_euler", frame=f)
    else:
        for f in range(f0, f1 + 1, 12):
            ph = (f - f0) / 60 * 2 * math.pi
            rt = char.bone("root")
            rt.location = (0, 0.035 * amount * math.sin(ph), 0)
            rt.keyframe_insert("location", frame=f)
            bd = char.bone("body")
            bd.rotation_euler = Euler((R(2 * math.sin(ph * 0.5)), R(2.5 * math.sin(ph * 0.31)), 0), "XYZ")
            bd.keyframe_insert("rotation_euler", frame=f)
    f = f0 + rnd.randint(20, 60)
    while f < f1 - 6:
        blink(char, f)
        f += rnd.randint(70, 130)


def blink(char, frame):
    for e in char.eyes + char.pupils:
        sx, sy, sz = char.rest[e.name]
        for df, k in ((0, 1.0), (2, 0.08), (4, 1.0)):
            e.scale = (sx, sy, sz * k)
            e.keyframe_insert("scale", frame=frame + df)


def look_at(char, frame, yaw=0.0, pitch=0.0, bone=None):
    b = char.bone(bone or "head")
    b.rotation_euler = Euler((R(pitch), R(yaw), 0), "XYZ")
    b.keyframe_insert("rotation_euler", frame=frame)


EXPR = {  # brow lift (m), brow tilt (deg, + = inner up), pupil scale, mouth (sx, sz) multipliers when silent
    "neutral": (0.0, 0, 1.0, (1.0, 1.0)), "happy": (0.008, -4, 1.0, (1.35, 1.6)),
    "surprised": (0.022, 6, 1.25, (0.8, 3.0)), "thinking": (0.012, 10, 0.9, (0.7, 0.9)), "sad": (-0.004, 14, 0.95, (0.8, 0.8)),
}


def expression(char, name, frame, mouth=True):
    lift, tilt, psc, (mx, mz) = EXPR[name]
    if char.kind == "human":
        for i, b in enumerate(char.brows):
            x, y, z = char.rest[f"{b.name}@loc"]
            b.location = (x, y, z + lift * (1.4 if name == "thinking" and i == 0 else 1.0))
            b.keyframe_insert("location", frame=frame)
            side = 1 if i == 0 else -1
            b.rotation_euler.y = R(-6 * side - tilt * side)
            b.keyframe_insert("rotation_euler", frame=frame)
        for p in char.pupils:
            sx, sy, sz = char.rest[p.name]
            p.scale = (sx * psc, sy, sz * psc)
            p.keyframe_insert("scale", frame=frame)
    else:
        for i, e in enumerate(char.eyes):
            sx, sy, sz = char.rest[e.name]
            k = {"happy": (1.2, 0.55), "surprised": (1.25, 1.3), "thinking": ((1.0, 0.5) if i == 0 else (1.0, 1.0)),
                 "sad": (1.0, 0.7), "neutral": (1.0, 1.0)}[name]
            e.scale = (sx * k[0], sy, sz * k[1])
            e.keyframe_insert("scale", frame=frame)
    if mouth and char.mouth is not None:
        sx, sy, sz = char.rest[char.mouth.name]
        char.mouth.scale = (sx * mx, sy, sz * mz)
        char.mouth.keyframe_insert("scale", frame=frame)


# Rhubarb mouth shapes → (width, height) multipliers of the rest mouth
VISEME = {"X": (1.0, 0.8), "A": (0.85, 0.35), "B": (1.05, 1.5), "C": (1.15, 2.3), "D": (1.25, 3.3),
          "E": (0.8, 2.5), "F": (0.55, 1.7), "G": (1.05, 1.1), "H": (1.0, 2.0)}


def lipsync(char, cues, offset_s=0.0, fps=None, gain=1.0):
    """Key the mouth from Rhubarb cues (path to `studio lipsync` JSON, or the list of {start,end,value})."""
    if isinstance(cues, str):
        with open(cues, encoding="utf-8") as f:
            cues = json.load(f)["mouthCues"]
    fps = fps or bpy.context.scene.render.fps
    m = char.mouth
    sx, sy, sz = char.rest[m.name]
    last = None
    for c in cues:
        f = int(round((c["start"] + offset_s) * fps)) + 1
        w, h = VISEME.get(c["value"], (1, 1))
        h = 1 + (h - 1) * gain
        if last is not None and f - last >= 2:
            m.keyframe_insert("scale", frame=f - 1)  # hold previous shape until 1 frame before the change
        m.scale = (sx * w, sy, sz * h)
        m.keyframe_insert("scale", frame=f)
        last = f
    return len(cues)


def walk(char, f0, f1, start, end, stride_frames=16, swing=28):
    """Simple walk cycle with root translation from start (x, y) to end (x, y)."""
    char.arm.location.x, char.arm.location.y = start
    char.arm.keyframe_insert("location", frame=f0)
    char.arm.location.x, char.arm.location.y = end
    char.arm.keyframe_insert("location", frame=f1)
    for f in range(f0, f1 + 1, stride_frames // 2):
        k = 1 if ((f - f0) // (stride_frames // 2)) % 2 == 0 else -1
        for s, sign in (("L", 1), ("R", -1)):
            rot(char, f"thigh.{s}", (swing * k * sign, 0, 0), f)
            rot(char, f"shin.{s}", (-25 if k * sign < 0 else -5, 0, 0), f)
            rot(char, f"upper_arm.{s}", (-swing * 0.8 * k * sign, 0, 0), f)
        r = char.bone("root"); r.location = (0, 0.02 if k > 0 else 0.0, 0); r.keyframe_insert("location", frame=f)


# ------------------------------------------------------------------ sets
def studio_set(kind="podcast", wall="#141824", floor_col="#3A2A22", accent="#2D5BFF", warm="#FFB36B", screen="#1A2C66"):
    """'podcast': two chairs, round desk, mics, LED wall, big screen. 'desk': personal AI studio — desk, monitor,
    keyboard, chair, shelves, LED strips, window light. Returns a dict of the key objects."""
    out = {"chairs": []}
    m_wall = mat("set_wall", hexrgb(wall), 0.85)
    m_floor = mat("set_floor", hexrgb(floor_col), 0.45)
    m_desk = mat("set_desk", (0.06, 0.06, 0.07), 0.3, coat=0.5)
    m_wood = mat("set_wood", hexrgb("#8A5A3C"), 0.5)
    m_metal = mat("set_metal", (0.5, 0.52, 0.55), 0.3, metal=1.0)
    m_led = mat("set_led", hexrgb(accent), 0.4, emit=hexrgb(accent), strength=8)
    m_warm = mat("set_warm", hexrgb(warm), 0.4, emit=hexrgb(warm), strength=6)
    m_fabric = mat("set_fabric", hexrgb("#2B2F3A"), 0.9)
    m_plant = mat("set_plant", hexrgb("#2E7D4F"), 0.6)
    m_screen = mat("set_screen", (0.02, 0.03, 0.06), 0.2, emit=hexrgb(screen), strength=2.0)
    out["floor"] = rbox("set_floor", (0, 0, -0.05), (14, 14, 0.1), m_floor, bevel=0.01)
    out["wall"] = rbox("set_wall", (0, 2.6, 4), (14, 0.2, 8), m_wall, bevel=0.01)
    out["rug"] = cylinder("set_rug", (0, 0.2, 0.0), (0, 0.2, 0.012), 2.0, mat("set_rug", hexrgb("#24283A"), 0.95), verts=64)
    for i, x in enumerate((-3.2, -2.4, 2.4, 3.2)):
        out[f"led{i}"] = rbox(f"set_led{i}", (x, 2.45, 2.2), (0.06, 0.06, 3.2), m_led, bevel=0.5)
    out["shelf"] = rbox("set_shelf", (-2.8, 2.35, 1.6), (1.4, 0.3, 0.05), m_wood, bevel=0.2)
    for i in range(5):
        rbox(f"set_book{i}", (-3.3 + i * 0.14, 2.35, 1.75), (0.1, 0.22, 0.25 + 0.04 * (i % 3)), mat(f"set_book{i}", hexrgb(["#E85D3F", "#F2C14E", "#3D7BF7", "#2BB673", "#8E5CF7"][i]), 0.6), bevel=0.15)
    out["plant_pot"] = cylinder("set_pot", (2.9, 1.6, 0), (2.9, 1.6, 0.45), 0.22, mat("set_pot", hexrgb("#D9D2C5"), 0.6))
    for i in range(7):
        a = i / 7 * 2 * math.pi
        ellipsoid(f"set_leaf{i}", (2.9 + 0.18 * math.cos(a), 1.6 + 0.18 * math.sin(a), 0.75 + 0.12 * (i % 3)), (0.12, 0.05, 0.3), m_plant, rot=(R(25 * math.cos(a)), R(25 * math.sin(a)), a))
    if kind == "podcast":
        out["screen"] = rbox("set_screen", (0, 2.45, 2.3), (3.2, 0.06, 1.8), m_screen, bevel=0.05)
        out["desk"] = cylinder("set_desk", (0, 0.35, 0.72), (0, 0.35, 0.78), 0.75, m_desk, verts=64)
        cylinder("set_desk_leg", (0, 0.35, 0), (0, 0.35, 0.72), 0.08, m_metal)
        for i, (x, rot) in enumerate(((-0.85, 20), (0.85, -20))):
            ch_ = chair(f"set_chair{i}", (x, -0.15, 0), rot, m_fabric, m_metal)
            out["chairs"].append(ch_)
            cylinder(f"set_mic_arm{i}", (x * 0.55, 0.35, 0.78), (x * 0.55, 0.0, 1.32), 0.012, m_metal)
            ellipsoid(f"set_mic{i}", (x * 0.55, -0.02, 1.36), (0.035, 0.035, 0.07), mat(f"set_mic{i}", (0.03, 0.03, 0.035), 0.35, metal=0.4))
        out["lamp"] = ellipsoid("set_lamp", (-2.2, 1.9, 1.9), (0.2, 0.2, 0.2), m_warm)
    else:  # desk
        out["desk"] = rbox("set_desk", (0, 0.55, 0.74), (1.8, 0.8, 0.06), m_desk, bevel=0.3)
        for x in (-0.82, 0.82):
            rbox("set_desk_leg", (x, 0.55, 0.37), (0.05, 0.7, 0.72), m_metal, bevel=0.3)
        out["monitor"] = rbox("set_monitor", (0, 0.78, 1.17), (1.05, 0.04, 0.62), mat("set_bezel", (0.02, 0.02, 0.025), 0.3), bevel=0.15)
        out["screen"] = rbox("set_screen", (0, 0.755, 1.17), (0.99, 0.01, 0.56), m_screen, bevel=0.05)
        cylinder("set_monitor_stand", (0, 0.82, 0.77), (0, 0.82, 0.88), 0.03, m_metal)
        out["keyboard"] = rbox("set_keyboard", (0, 0.38, 0.785), (0.46, 0.15, 0.02), mat("set_keys", (0.12, 0.12, 0.14), 0.5), bevel=0.4)
        out["mouse"] = ellipsoid("set_mouse", (0.36, 0.38, 0.785), (0.035, 0.055, 0.018), mat("set_mouse", (0.12, 0.12, 0.14), 0.4))
        out["mug"] = cylinder("set_mug", (-0.55, 0.45, 0.77), (-0.55, 0.45, 0.88), 0.045, mat("set_mug", hexrgb("#F2F2F2"), 0.4))
        out["lamp"] = ellipsoid("set_lamp", (0.7, 0.8, 1.05), (0.09, 0.09, 0.09), m_warm)
        out["chairs"].append(chair("set_chair0", (0, -0.15, 0), 0, m_fabric, m_metal))
        out["window"] = rbox("set_window", (-2.0, 2.48, 2.3), (1.6, 0.05, 1.9), mat("set_window", hexrgb("#9FC3FF"), 0.3, emit=hexrgb("#9FC3FF"), strength=3), bevel=0.02)
    return out


def chair(name, loc, rot_deg, m_fabric, m_metal, seat_height=0.5):
    seat = rbox(name, (loc[0], loc[1], seat_height - 0.04), (0.55, 0.52, 0.1), m_fabric, bevel=0.6, rot=(0, 0, R(rot_deg)))
    back = rbox(name + "_back", (0, 0.27, 0.35), (0.52, 0.08, 0.6), m_fabric, bevel=0.6)
    back.parent = seat
    back.location = (0, 0.26, 0.33)
    back.rotation_euler = (R(-8), 0, 0)
    cylinder(name + "_post", (loc[0], loc[1], 0.05), (loc[0], loc[1], seat_height - 0.08), 0.03, m_metal)
    cylinder(name + "_base", (loc[0], loc[1], 0.0), (loc[0], loc[1], 0.04), 0.3, m_metal, verts=32)
    seat["seat_height"] = seat_height
    return seat


def studio_lights(key=900, warm="#FFD2A6", cool="#7FA8FF", target=(0, 0, 1.2)):
    """Warm key (camera left), cool rim (behind), soft fill; plus a dim world. Returns the lights."""
    def area(name, loc, energy, color, size):
        d = bpy.data.lights.new(name, "AREA")
        d.energy, d.color, d.size = energy, hexrgb(color) if isinstance(color, str) else color, size
        o = bpy.data.objects.new(name, d)
        bpy.context.collection.objects.link(o)
        o.location = loc
        direction = Vector(target) - Vector(loc)
        o.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        return o
    k = area("L_key", (-2.6, -3.0, 3.2), key, warm, 2.5)
    r = area("L_rim", (2.4, 2.2, 3.0), key * 1.3, cool, 1.5)
    f = area("L_fill", (3.0, -2.5, 1.4), key * 0.25, "#CFD8FF", 4)
    t = area("L_top", (0, 0.4, 4.0), key * 0.35, "#FFFFFF", 3)
    w = bpy.context.scene.world.node_tree.nodes["Background"]
    w.inputs[0].default_value = (0.012, 0.014, 0.022, 1)
    w.inputs[1].default_value = 1.0
    return k, r, f, t


# ------------------------------------------------------------------ camera
def shot(name, target=(0, 0, 1.2), loc=(0, -4.5, 1.4), lens=40, fstop=None):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.sensor_width = 36
    cam = bpy.data.objects.new(name, cd)
    bpy.context.collection.objects.link(cam)
    cam.location = loc
    tgt = bpy.data.objects.new(name + "_target", None)
    tgt.location = target
    bpy.context.collection.objects.link(tgt)
    c = cam.constraints.new("TRACK_TO")
    c.target, c.track_axis, c.up_axis = tgt, "TRACK_NEGATIVE_Z", "UP_Y"
    if fstop:
        cd.dof.use_dof = True
        cd.dof.focus_object = tgt
        cd.dof.aperture_fstop = fstop
    if bpy.context.scene.camera is None:
        bpy.context.scene.camera = cam
    cam["target"] = tgt.name
    return cam


def head_point(char, up=0.0):
    """World position of a character's head bone (for aiming close-ups)."""
    sc = bpy.context.scene
    sc.frame_set(sc.frame_start)
    bpy.context.view_layer.update()
    pb = char.arm.pose.bones["head"]  # posed (seated/floating) position, not the rest pose
    p = char.arm.matrix_world @ pb.head.lerp(pb.tail, 0.5)
    return (p.x, p.y, p.z + up)


def close_up(name, char, dist=1.7, side=0.35, lens=50, up=-0.2, fstop=2.8):
    """Close shot framed on head + shoulders, camera in front of the character (−Y side)."""
    tx, ty, tz = head_point(char, up)
    return shot(name, target=(tx, ty, tz), loc=(tx - side * (1 if tx > 0 else -1), ty - dist, tz + 0.05), lens=lens, fstop=fstop)


def cut(cam, frame):
    """Switch the active camera at a frame (timeline marker bound to the camera)."""
    m = bpy.context.scene.timeline_markers.new(f"cut_{cam.name}_{frame}", frame=frame)
    m.camera = cam
    if frame <= bpy.context.scene.frame_start:
        bpy.context.scene.camera = cam


def push_in(cam, f0, f1, amount=0.25, ease="BEZIER"):
    tgt = bpy.data.objects[cam["target"]]
    a = cam.location.copy()
    b = a.lerp(tgt.location, amount)
    sl.dolly(cam, tuple(a), tuple(b), f0, f1, ease)


def move(obj, f0, f1, start, end, ease="BEZIER"):
    obj.location = start
    obj.keyframe_insert("location", frame=f0)
    obj.location = end
    obj.keyframe_insert("location", frame=f1)
    sl._interp(obj, ease)


def _fcurves(obj):
    ad = obj.animation_data
    if not ad or not ad.action:
        return []
    try:
        return list(ad.action.fcurves)
    except AttributeError:
        return [fc for layer in ad.action.layers for strip in layer.strips for bag in strip.channelbags for fc in bag.fcurves]


def shake(cam, strength=0.01, scale=25.0, seed=1):
    """Handheld feel: noise modifiers on the camera location curves (keys the current location if none)."""
    if not _fcurves(cam):
        cam.keyframe_insert("location", frame=bpy.context.scene.frame_start)
    for i, fc in enumerate(c for c in _fcurves(cam) if c.data_path == "location"):
        n = fc.modifiers.new("NOISE")
        n.strength, n.scale, n.phase = strength * (1.0 if i != 1 else 0.4), scale, seed * 7 + i * 13


def screen_media(obj, path, sequence_frames=0, strength=1.4, start_frame=1):
    """Show an image (or a PNG sequence: give the first frame path and the frame count) on a screen object."""
    m = bpy.data.materials.new(obj.name + "_media")
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    tex = nt.nodes.new("ShaderNodeTexImage")
    coord = nt.nodes.new("ShaderNodeTexCoord")
    mapping = nt.nodes.new("ShaderNodeMapping")
    img = bpy.data.images.load(path)
    if sequence_frames:
        img.source = "SEQUENCE"
        tex.image_user.frame_duration = sequence_frames
        tex.image_user.frame_start = start_frame
        tex.image_user.use_auto_refresh = True
    tex.image = img
    # project the image on the front face (local X/Z of the box, normalised by its dimensions)
    mapping.vector_type = "POINT"
    dims = obj.dimensions
    mapping.inputs["Scale"].default_value = (1 / max(dims.x, 1e-4), 1, 1 / max(dims.z, 1e-4))
    mapping.inputs["Location"].default_value = (0.5, 0, 0.5)
    nt.links.new(coord.outputs["Object"], mapping.inputs["Vector"])
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(mapping.outputs["Vector"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["X"], comb.inputs["X"])
    nt.links.new(sep.outputs["Z"], comb.inputs["Y"])
    nt.links.new(comb.outputs["Vector"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], em.inputs["Color"])
    em.inputs["Strength"].default_value = strength
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    obj.data.materials.clear()
    obj.data.materials.append(m)
    return m


# ------------------------------------------------------------------ render helpers
def look(motion_blur=True, contrast="Medium High Contrast", exposure=0.0, bloom=False):
    sc = bpy.context.scene
    sc.render.use_motion_blur = motion_blur
    try:
        sc.view_settings.look = f"AgX - {contrast}"
    except TypeError:
        pass
    sc.view_settings.exposure = exposure


def save(path):
    bpy.ops.wm.save_as_mainfile(filepath=path, check_existing=False)


# ------------------------------------------------------------------ Rigify
def rigify_check():
    """Enable the bundled Rigify add-on and generate a rig from the human metarig. Returns (ok, bone_count)."""
    import addon_utils
    mod = next((m.__name__ for m in addon_utils.modules() if m.__name__.split(".")[-1] == "rigify"), "rigify")
    addon_utils.enable(mod, default_set=True)
    bpy.ops.object.armature_human_metarig_add()
    meta = bpy.context.active_object
    _sel(meta)
    bpy.ops.pose.rigify_generate()
    rig = next((o for o in bpy.data.objects if o.type == "ARMATURE" and o is not meta and o.name.lower().startswith("rig")), None)
    return (rig is not None, len(rig.data.bones) if rig else 0, mod)
