"""Costruzione di un lottatore da dati MakeHuman (CC0) dentro Blender.

Uso tipico (da un altro script eseguito con il modulo bpy):
    import mhbuild
    fighter = mhbuild.build("blender/fighters/kai.json")

Coordinate: l'OBJ MakeHuman e' Y-up in decimetri. In Blender usiamo
(x, -z, y) * 0.1, poi trasliamo in modo che i piedi tocchino z = 0.
Il personaggio guarda verso -Y (verso la camera frontale di Blender).
"""
import bpy, bmesh, gzip, json, math, os
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MH = os.path.join(ROOT, "third_party", "makehuman")


# ---------------------------------------------------------------- OBJ + target
class MHData:
    def __init__(self, targets):
        self.V, self.VT, self.faces = [], [], []   # faces: (group, [v], [vt])
        group = None
        for line in open(os.path.join(MH, "base.obj")):
            if line.startswith("v "):
                self.V.append([float(x) for x in line.split()[1:4]])
            elif line.startswith("vt "):
                self.VT.append([float(x) for x in line.split()[1:3]])
            elif line.startswith("g "):
                group = line.split()[1]
            elif line.startswith("f "):
                vs, ts = [], []
                for tok in line.split()[1:]:
                    p = tok.split("/")
                    vs.append(int(p[0]) - 1)
                    ts.append(int(p[1]) - 1 if len(p) > 1 and p[1] else -1)
                self.faces.append((group, vs, ts))
        for name, w in targets:
            path = os.path.join(MH, "targets", name + ".target.gz")
            for line in gzip.open(path, "rt"):
                p = line.split()
                if len(p) != 4 or p[0].startswith("#"):
                    continue
                v = self.V[int(p[0])]
                v[0] += w * float(p[1]); v[1] += w * float(p[2]); v[2] += w * float(p[3])
        # conversione in coordinate Blender
        self.B = [Vector((x * 0.1, -z * 0.1, y * 0.1)) for x, y, z in self.V]
        body_idx = {i for g, vs, _ in self.faces if g == "body" for i in vs}
        floor = min(self.B[i].z for i in body_idx)
        for v in self.B:
            v.z -= floor
        self.groups = {}
        for g, vs, _ in self.faces:
            self.groups.setdefault(g, set()).update(vs)

    def group_center(self, g):
        idx = self.groups[g]
        return sum((self.B[i] for i in idx), Vector()) / len(idx)

    def mean(self, idx):
        return sum((self.B[i] for i in idx), Vector()) / len(idx)


# ---------------------------------------------------------------- helpers
def link(obj):
    bpy.context.scene.collection.objects.link(obj)
    return obj


def make_part(data, name, groups, face_filter=None, weights=None):
    """Crea una mesh dai gruppi OBJ indicati, con UV e pesi dello scheletro."""
    faces = [f for f in data.faces if f[0] in groups and (face_filter is None or face_filter(data, f))]
    used = sorted({i for _, vs, _ in faces for i in vs})
    remap = {g: l for l, g in enumerate(used)}
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bverts = [bm.verts.new(data.B[g]) for g in used]
    bm.verts.ensure_lookup_table()
    uv = bm.loops.layers.uv.new("UVMap")
    for _, vs, ts in faces:
        try:
            f = bm.faces.new([bverts[remap[i]] for i in vs])
        except ValueError:
            continue
        f.smooth = True
        for loop, t in zip(f.loops, ts):
            if t >= 0:
                loop[uv].uv = data.VT[t]
    bm.to_mesh(me); bm.free()
    obj = link(bpy.data.objects.new(name, me))
    if weights:
        for bone, pairs in weights.items():
            vg = None
            for gi, w in pairs:
                li = remap.get(gi)
                if li is None:
                    continue
                if vg is None:
                    vg = obj.vertex_groups.new(name=bone)
                vg.add([li], w, "REPLACE")
    obj["mh_used"] = len(used)
    return obj


def material(name, color, rough=0.5, metal=0.0, sss=0.0, sheen=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if sss:
        b.inputs["Subsurface Weight"].default_value = sss
        b.inputs["Subsurface Radius"].default_value = (1.0, 0.35, 0.2)
    if sheen:
        b.inputs["Sheen Weight"].default_value = sheen
    return m


def srgb(hexstr):
    """'#rrggbb' -> colore lineare per Blender."""
    h = hexstr.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)


# ---------------------------------------------------------------- armatura
def build_armature(data, name):
    rig = json.load(open(os.path.join(MH, "rig", "rig.game_engine.json")))
    arm = bpy.data.armatures.new(name + "_rig")
    obj = link(bpy.data.objects.new(name + "_rig", arm))
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode="EDIT")

    def pos(spec):
        if spec["strategy"] == "CUBE":
            return data.group_center(spec["cube_name"])
        if spec["strategy"] == "MEAN":
            return data.mean(spec["vertex_indices"])
        if spec["strategy"] == "VERTEX":
            return data.B[spec["vertex_index"]].copy()
        raise ValueError(spec["strategy"])

    for bname, b in rig.items():
        eb = arm.edit_bones.new(bname)
        eb.head = pos(b["head"]); eb.tail = pos(b["tail"])
        if (eb.tail - eb.head).length < 1e-4:
            eb.tail = eb.head + Vector((0, 0, 0.05))
        eb.roll = b.get("roll", 0)
    for bname, b in rig.items():
        eb = arm.edit_bones[bname]
        if b["parent"]:
            eb.parent = arm.edit_bones[b["parent"]]
            eb.use_connect = b.get("use_connect", False)
    bpy.ops.object.mode_set(mode="OBJECT")
    return obj


def attach(mesh, arm_obj):
    mesh.parent = arm_obj
    mod = mesh.modifiers.new("Armature", "ARMATURE")
    mod.object = arm_obj


def push_out(obj, dist):
    """Sposta i vertici lungo la normale (per vestiti che non entrano nel corpo)."""
    me = obj.data
    me.update()
    for v in me.vertices:
        v.co += v.normal * dist


# ---------------------------------------------------------------- personaggio
def build(config_path):
    cfg = json.load(open(config_path))
    name = cfg["name"]
    data = MHData(cfg["targets"])
    weights = json.load(open(os.path.join(MH, "rig", "weights.game_engine.json")))["weights"]
    arm = build_armature(data, name)
    col = cfg["colors"]

    body = make_part(data, name + "_body", {"body"}, weights=weights)
    body.data.materials.append(material(name + "_skin", srgb(col["skin"]), rough=0.48, sss=0.12))

    # occhi: sclera + iride in base alla direzione della faccia
    for side in ("l", "r"):
        eye = make_part(data, f"{name}_eye_{side}", {f"helper-{side}-eye"}, weights=weights)
        eye.data.materials.append(material(name + "_sclera", srgb("#e9e4dc"), rough=0.15))
        eye.data.materials.append(material(name + "_iris", srgb(col.get("eyes", "#3b2a1e")), rough=0.1))
        c = sum((v.co for v in eye.data.vertices), Vector()) / len(eye.data.vertices)
        for p in eye.data.polygons:
            d = (p.center - c).normalized()
            if d.y < -0.82:
                p.material_index = 1
        attach(eye, arm)

    # ciglia
    lashes = make_part(data, name + "_lashes",
                       {g for g in data.groups if "eyelashes" in g}, weights=weights)
    lashes.data.materials.append(material(name + "_lash", srgb("#120d0a"), rough=0.6))
    attach(lashes, arm)

    # pantaloni dal "helper-tights", tagliati all'altezza scelta
    pants_cfg = cfg.get("pants")
    if pants_cfg:
        body_h = max(data.B[i].z for i in data.groups["body"])
        cut_lo = pants_cfg.get("bottom", 0.0) * body_h
        cut_hi = pants_cfg.get("top", 1.0) * body_h

        def keep(d, f):
            z = sum(d.B[i].z for i in f[1]) / len(f[1])
            xs = max(abs(d.B[i].x) for i in f[1])
            return cut_lo <= z <= cut_hi and xs < 0.32
        pants = make_part(data, name + "_pants", {"helper-tights"}, keep, weights=weights)
        # gi largo: piu' spinta verso il basso (gamba svasata)
        loose, flare = pants_cfg.get("loose", 0.004), pants_cfg.get("flare", 0.0)
        pants.data.update()
        for v in pants.data.vertices:
            k = max(0.0, 1 - v.co.z / cut_hi)
            v.co += v.normal * (loose + flare * k)
        pants.data.materials.append(material(name + "_cloth", srgb(col["pants"]), rough=0.85, sheen=0.3))
        sol = pants.modifiers.new("Solidify", "SOLIDIFY"); sol.thickness = 0.004; sol.offset = 1
        attach(pants, arm)

    # capelli corti: calotta presa dalle facce della testa sopra l'attaccatura
    hair_cfg = cfg.get("hair")
    if hair_cfg:
        eye = data.group_center("joint-l-eye"); neck = data.group_center("joint-neck")
        fh = hair_cfg.get("forehead", 0.055); nape = hair_cfg.get("nape", -0.035)

        def scalp(d, f):
            c = sum((d.B[i] for i in f[1]), Vector()) / len(f[1])
            if c.z < neck.z + 0.04:
                return False
            return c.z > eye.z + fh or (c.y > eye.y + 0.085 and c.z > eye.z + nape) \
                or (abs(c.x) > 0.072 and c.y > eye.y + 0.05 and c.z > eye.z + 0.02)
        hair = make_part(data, name + "_hair", {"body"}, scalp, weights=weights)
        push_out(hair, hair_cfg.get("volume", 0.004))
        hair.data.materials.append(material(name + "_hairmat", srgb(col["hair"]), rough=0.6, sheen=0.6))
        sol = hair.modifiers.new("Solidify", "SOLIDIFY"); sol.thickness = hair_cfg.get("thickness", 0.008); sol.offset = 1
        attach(hair, arm)

    attach(body, arm)
    for o in [o for o in bpy.context.scene.objects if o.type == "MESH" and o.parent == arm]:
        sub = o.modifiers.new("Subdivision", "SUBSURF"); sub.levels = 1; sub.render_levels = 1
        # la suddivisione va prima dell'armatura? no: armatura prima, suddivisione dopo
    arm["height"] = max(data.B[i].z for i in data.groups["body"])
    arm["fighter"] = name
    return arm, data
