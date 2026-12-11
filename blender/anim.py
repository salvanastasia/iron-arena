"""Animazioni dei lottatori, definite come pose chiave.

Ogni posa indica:
- posizione delle mani e dei piedi (in metri, personaggio alto 1.88 m che
  guarda verso -Y, piede sinistro avanti in guardia);
- spostamento e rotazione del bacino, rotazione del busto e della testa;
- se i pugni sono chiusi.
Le mani e i piedi sono guidati da IK; alla fine tutto viene cotto (bake)
sulle ossa, cosi' l'USDZ contiene solo rotazioni delle ossa.

Tutte le clip stanno su un'unica timeline; `clips()` restituisce gli
intervalli usati dall'app (Fighter.swift).
"""
import bpy, math, json
from mathutils import Vector, Euler, Matrix

FPS = 30

# ---------------------------------------------------------------- pose base
GUARD = {
    "pelvis": ((0.0, 0.0, -0.07), (0, 0, -32)),        # (spostamento, rotazione gradi xyz)
    "spine": (6, 0, 6),                                  # piegato avanti, ruotato
    "head": (-6, 0, 24),
    "hand_l": (0.13, -0.38, 1.50), "hand_r": (-0.05, -0.27, 1.43),
    "foot_l": (0.13, -0.24, 0.0), "foot_r": (-0.17, 0.22, 0.0),
    "fist": 1.0,
}


def pose(base=GUARD, **over):
    p = dict(base)
    p.update(over)
    return p


def shift(p, key, dx=0, dy=0, dz=0):
    x, y, z = p[key]
    return (x + dx, y + dy, z + dz)


# ---------------------------------------------------------------- clip
def build_clips():
    G = GUARD
    clips = {}
    # respiro in guardia
    clips["idle"] = (True, [
        (0, G),
        (20, pose(pelvis=((0, 0, -0.085), (0, 0, -32)), hand_l=shift(G, "hand_l", dz=-0.015),
                  hand_r=shift(G, "hand_r", dz=-0.015), spine=(8, 0, 6))),
        (40, G)])
    # passi avanti: il piede davanti avanza, poi recupera il dietro (sul posto)
    step = 0.10
    clips["walk_fwd"] = (True, [
        (0, G),
        (6, pose(foot_l=shift(G, "foot_l", dy=-step, dz=0.05), pelvis=((0, -0.03, -0.065), (0, 0, -32)))),
        (12, pose(foot_l=shift(G, "foot_l", dy=-step), pelvis=((0, -0.05, -0.075), (0, 0, -32)),
                  foot_r=G["foot_r"])),
        (18, pose(foot_l=shift(G, "foot_l", dy=-step * 0.5), foot_r=shift(G, "foot_r", dy=-step * 0.5, dz=0.05),
                  pelvis=((0, -0.03, -0.065), (0, 0, -32)))),
        (24, G)])
    clips["walk_back"] = (True, [
        (0, G),
        (6, pose(foot_r=shift(G, "foot_r", dy=step, dz=0.05), pelvis=((0, 0.03, -0.065), (0, 0, -32)))),
        (12, pose(foot_r=shift(G, "foot_r", dy=step), pelvis=((0, 0.05, -0.075), (0, 0, -32)))),
        (18, pose(foot_l=shift(G, "foot_l", dy=step * 0.5, dz=0.05), foot_r=shift(G, "foot_r", dy=step * 0.5),
                  pelvis=((0, 0.03, -0.065), (0, 0, -32)))),
        (24, G)])
    # guardia alta
    clips["guard"] = (True, [
        (0, pose(hand_l=(0.09, -0.22, 1.66), hand_r=(-0.07, -0.20, 1.64), spine=(14, 0, 2), head=(10, 0, 18),
                 pelvis=((0, 0.02, -0.10), (0, 0, -25)))),
        (20, pose(hand_l=(0.09, -0.22, 1.65), hand_r=(-0.07, -0.20, 1.63), spine=(15, 0, 2), head=(10, 0, 18),
                  pelvis=((0, 0.02, -0.105), (0, 0, -25)))),
        (40, pose(hand_l=(0.09, -0.22, 1.66), hand_r=(-0.07, -0.20, 1.64), spine=(14, 0, 2), head=(10, 0, 18),
                  pelvis=((0, 0.02, -0.10), (0, 0, -25))))])
    # diretto di destro (mano dietro), molto rotato
    clips["punch"] = (False, [
        (0, G),
        (3, pose(hand_r=(-0.10, -0.18, 1.42), pelvis=((0, 0.02, -0.08), (0, 0, -40)), spine=(4, 0, 12))),
        (6, pose(hand_r=(0.02, -0.80, 1.50), hand_l=(0.16, -0.20, 1.52), pelvis=((0, -0.07, -0.09), (0, 0, 10)),
                 spine=(10, 0, -18), head=(-4, 0, -6), foot_r=shift(G, "foot_r", dx=0.04))),
        (8, pose(hand_r=(0.02, -0.78, 1.50), hand_l=(0.16, -0.20, 1.52), pelvis=((0, -0.07, -0.09), (0, 0, 10)),
                 spine=(10, 0, -18), head=(-4, 0, -6), foot_r=shift(G, "foot_r", dx=0.04))),
        (14, G)])
    # calcio frontale/circolare con la gamba dietro
    clips["kick"] = (False, [
        (0, G),
        (5, pose(foot_r=(-0.06, -0.10, 0.55), pelvis=((0, 0.03, -0.03), (-8, 0, -10)), spine=(-6, 0, 4),
                 hand_r=(-0.12, -0.15, 1.38))),
        (9, pose(foot_r=(0.02, -0.90, 1.05), pelvis=((0, 0.06, 0.0), (-25, 0, 15)), spine=(-14, 0, -8),
                 hand_r=(-0.28, 0.05, 1.20), hand_l=(0.16, -0.30, 1.50), head=(4, 0, 0))),
        (12, pose(foot_r=(0.02, -0.88, 1.03), pelvis=((0, 0.06, 0.0), (-25, 0, 15)), spine=(-14, 0, -8),
                  hand_r=(-0.28, 0.05, 1.20), hand_l=(0.16, -0.30, 1.50), head=(4, 0, 0))),
        (16, pose(foot_r=(-0.08, -0.15, 0.50), pelvis=((0, 0.02, -0.04), (-6, 0, -20)), spine=(-4, 0, 2))),
        (21, G)])
    # colpo subito: testa e busto indietro
    clips["hit"] = (False, [
        (0, G),
        (3, pose(spine=(-16, 0, 14), head=(-25, 0, 30), pelvis=((0, 0.06, -0.08), (6, 0, -36)),
                 hand_l=(0.20, -0.28, 1.42), hand_r=(-0.10, -0.15, 1.35))),
        (11, G)])
    # parata: piccolo sobbalzo in guardia alta
    clips["block"] = (False, [
        (0, pose(hand_l=(0.09, -0.22, 1.66), hand_r=(-0.07, -0.20, 1.64), spine=(14, 0, 2), head=(10, 0, 18),
                 pelvis=((0, 0.02, -0.10), (0, 0, -25)))),
        (3, pose(hand_l=(0.09, -0.17, 1.66), hand_r=(-0.07, -0.15, 1.64), spine=(8, 0, 2), head=(4, 0, 18),
                 pelvis=((0, 0.06, -0.11), (0, 0, -25)))),
        (8, pose(hand_l=(0.09, -0.22, 1.66), hand_r=(-0.07, -0.20, 1.64), spine=(14, 0, 2), head=(10, 0, 18),
                 pelvis=((0, 0.02, -0.10), (0, 0, -25))))])
    # KO: cade all'indietro e resta a terra
    clips["ko"] = (False, [
        (0, G),
        (5, pose(spine=(-25, 0, 10), head=(-30, 0, 20), pelvis=((0, 0.15, -0.15), (20, 0, -20)),
                 hand_l=(0.35, 0.0, 1.30), hand_r=(-0.35, 0.05, 1.25), fist=0.3,
                 foot_l=(0.13, -0.30, 0.10), foot_r=(-0.17, 0.10, 0.0))),
        (14, pose(spine=(-10, 0, 0), head=(-20, 0, 10), pelvis=((0, 0.55, -0.80), (75, 0, -5)),
                  hand_l=(0.55, 0.60, 0.25), hand_r=(-0.55, 0.65, 0.22), fist=0.2,
                  foot_l=(0.20, -0.25, 0.10), foot_r=(-0.20, -0.10, 0.06))),
        (20, pose(spine=(0, 0, 0), head=(-10, 0, 25), pelvis=((0, 0.62, -0.88), (88, 0, 0)),
                  hand_l=(0.60, 0.75, 0.12), hand_r=(-0.60, 0.80, 0.10), fist=0.1,
                  foot_l=(0.22, -0.30, 0.05), foot_r=(-0.20, -0.20, 0.04)))])
    # vittoria: pugno al cielo
    clips["win"] = (True, [
        (0, pose(hand_r=(-0.20, -0.10, 2.10), hand_l=(0.20, -0.10, 1.10), pelvis=((0, 0, -0.02), (0, 0, -10)),
                 spine=(-4, 0, 0), head=(-12, 0, 5), foot_l=(0.15, -0.12, 0.0), foot_r=(-0.15, 0.10, 0.0))),
        (20, pose(hand_r=(-0.20, -0.10, 2.14), hand_l=(0.20, -0.10, 1.10), pelvis=((0, 0, -0.01), (0, 0, -10)),
                  spine=(-6, 0, 0), head=(-15, 0, 5), foot_l=(0.15, -0.12, 0.0), foot_r=(-0.15, 0.10, 0.0))),
        (40, pose(hand_r=(-0.20, -0.10, 2.10), hand_l=(0.20, -0.10, 1.10), pelvis=((0, 0, -0.02), (0, 0, -10)),
                  spine=(-4, 0, 0), head=(-12, 0, 5), foot_l=(0.15, -0.12, 0.0), foot_r=(-0.15, 0.10, 0.0)))])
    return clips


ORDER = ["idle", "walk_fwd", "walk_back", "guard", "punch", "kick", "hit", "block", "ko", "win"]
FINGERS = [f"{f}_{k:02d}_{s}" for f in ("index", "middle", "ring", "pinky") for k in (1, 2, 3) for s in ("l", "r")]


# ---------------------------------------------------------------- rig di controllo
def setup_ik(arm):
    """Crea empties per mani/piedi e i vincoli IK. Restituisce il dizionario degli empties."""
    sc = bpy.context.scene
    ctrl = {}
    for name in ("hand_l", "hand_r", "foot_l", "foot_r", "pole_arm_l", "pole_arm_r", "pole_leg_l", "pole_leg_r"):
        e = bpy.data.objects.new("ctl_" + name, None)
        e.empty_display_size = 0.05
        sc.collection.objects.link(e)
        ctrl[name] = e
    pb = arm.pose.bones
    for s, sg in (("l", 1), ("r", -1)):
        c = pb[f"lowerarm_{s}"].constraints.new("IK")
        c.target = ctrl[f"hand_{s}"]; c.chain_count = 2
        c.pole_target = ctrl[f"pole_arm_{s}"]; c.pole_angle = math.radians(-90)
        c = pb[f"calf_{s}"].constraints.new("IK")
        c.target = ctrl[f"foot_{s}"]; c.chain_count = 2
        c.pole_target = ctrl[f"pole_leg_{s}"]; c.pole_angle = math.radians(-90)
    return ctrl


def apply_pose(arm, ctrl, p, scale, rest):
    """Imposta empties e ossa per la posa p (non inserisce chiavi)."""
    pb = arm.pose.bones
    (dx, dy, dz), (rx, ry, rz) = p["pelvis"]
    pel = pb["pelvis"]
    pel.location = Vector((0, 0, 0))
    # lo spostamento e' in coordinate mondo: lo porto nello spazio dell'osso
    rest_mat = arm.data.bones["pelvis"].matrix_local.to_3x3()
    pel.location = rest_mat.inverted() @ (Vector((dx, dy, dz)) * scale)
    world_rot = Euler([math.radians(a) for a in (rx, ry, rz)]).to_matrix()
    pel.rotation_mode = "QUATERNION"
    pel.rotation_quaternion = (rest_mat.inverted() @ world_rot @ rest_mat).to_quaternion()
    sx, sy, sz = p["spine"]
    for b in ("spine_01", "spine_02", "spine_03"):
        _rot_world(arm, b, (sx / 3, sy / 3, sz / 3))
    hx, hy, hz = p["head"]
    _rot_world(arm, "neck_01", (hx * 0.4, hy * 0.4, hz * 0.4))
    _rot_world(arm, "head", (hx * 0.6, hy * 0.6, hz * 0.6))
    for k in ("hand_l", "hand_r", "foot_l", "foot_r"):
        x, y, z = p[k]
        if k.startswith("foot"):
            z += rest["ankle_h"]
        ctrl[k].location = Vector((x, y, z)) * scale
    # poli: gomiti in fuori/in basso, ginocchia avanti
    hl, hr = Vector(p["hand_l"]), Vector(p["hand_r"])
    ctrl["pole_arm_l"].location = Vector((0.55, 0.25, 1.0)) * scale + Vector((0, 0, (hl.z - 1.45) * 0.5 * scale))
    ctrl["pole_arm_r"].location = Vector((-0.55, 0.25, 1.0)) * scale + Vector((0, 0, (hr.z - 1.45) * 0.5 * scale))
    fl, fr = Vector(p["foot_l"]), Vector(p["foot_r"])
    ctrl["pole_leg_l"].location = Vector((fl.x + 0.08, fl.y - 0.8, 0.55)) * scale
    ctrl["pole_leg_r"].location = Vector((fr.x - 0.08, fr.y - 0.8, 0.55)) * scale
    fist = p.get("fist", 1.0)
    for f in FINGERS:
        if f in pb:
            pb[f].rotation_mode = "XYZ"
            pb[f].rotation_euler = Euler((math.radians(75 * fist), 0, 0))
    for s in ("l", "r"):
        for k in ("thumb_02", "thumb_03"):
            b = f"{k}_{s}"
            if b in pb:
                pb[b].rotation_mode = "XYZ"
                pb[b].rotation_euler = Euler((math.radians(40 * fist), 0, 0))


def _rot_world(arm, bone, deg):
    pb = arm.pose.bones[bone]
    rest = arm.data.bones[bone].matrix_local.to_3x3()
    rot = Euler([math.radians(a) for a in deg]).to_matrix()
    pb.rotation_mode = "QUATERNION"
    pb.rotation_quaternion = (rest.inverted() @ rot @ rest).to_quaternion()


def key_all(arm, ctrl, frame):
    for e in ctrl.values():
        e.keyframe_insert("location", frame=frame)
    for pb in arm.pose.bones:
        if pb.rotation_mode == "QUATERNION":
            pb.keyframe_insert("rotation_quaternion", frame=frame)
        else:
            pb.keyframe_insert("rotation_euler", frame=frame)
        if pb.name == "pelvis":
            pb.keyframe_insert("location", frame=frame)


def animate(arm, data, scale=None, bake=True):
    """Crea tutte le clip sulla timeline. Restituisce la tabella delle clip."""
    if scale is None:
        scale = arm["height"] / 1.88
    rest = {"ankle_h": data.group_center("joint-l-ankle").z / scale}
    ctrl = setup_ik(arm)
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
    clips = build_clips()
    table = {}
    cursor = 1
    for name in ORDER:
        loop, keys = clips[name]
        start = cursor
        for f, p in keys:
            apply_pose(arm, ctrl, p, scale, rest)
            key_all(arm, ctrl, start + f)
        end = start + keys[-1][0]
        table[name] = {"start": start, "end": end, "loop": loop}
        cursor = end + 2
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 1, cursor
    sc.render.fps = FPS
    if bake:
        bake_to_bones(arm, 1, cursor)
        for e in ctrl.values():
            bpy.data.objects.remove(e)
    return {"fps": FPS, "clips": table}


def bake_to_bones(arm, start, end):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode="POSE")
    bpy.ops.pose.select_all(action="SELECT")
    bpy.ops.nla.bake(frame_start=start, frame_end=end, only_selected=True, visual_keying=True,
                     clear_constraints=True, use_current_action=True, bake_types={"POSE"})
    bpy.ops.object.mode_set(mode="OBJECT")
