"""Vestiti e capelli generati dalla forma del corpo.

Ogni capo prende un sottoinsieme delle facce del corpo (o di una mesh di
supporto MakeHuman), lo gonfia lungo la normale e riceve gli stessi pesi
dello scheletro, cosi' segue le animazioni senza lavoro extra.
"""
import bpy, bmesh, math, random
from mathutils import Vector
import mhbuild as mh


def vertex_weights(weights):
    vw = {}
    for bone, pairs in weights.items():
        for i, w in pairs:
            vw.setdefault(i, {})[bone] = vw.get(i, {}).get(bone, 0) + w
    return vw


def face_bones(vw, f):
    acc = {}
    for i in f[1]:
        for b, w in vw.get(i, {}).items():
            acc[b] = acc.get(b, 0) + w / len(f[1])
    return acc


def center(d, f):
    return sum((d.B[i] for i in f[1]), Vector()) / len(f[1])


def limb_t(p, a, b):
    ab = b - a
    return (p - a).dot(ab) / ab.length_squared


def inflate(obj, dist):
    obj.data.update()
    for v in obj.data.vertices:
        v.co += v.normal * dist


def solidify(obj, t):
    s = obj.modifiers.new("Solidify", "SOLIDIFY"); s.thickness = t; s.offset = 1
    return s


def set_face_materials(obj, fn):
    """fn(face_center) -> indice materiale."""
    for p in obj.data.polygons:
        p.material_index = fn(p.center)


# ------------------------------------------------------------------ taglio pulito
def _bisect(obj, plane_co, plane_no, face_ok=None, remove="inner"):
    """Taglia la mesh con un piano ed elimina un lato. face_ok(centro) limita
    il taglio alle facce indicate (per non tagliare parti lontane)."""
    bm = bmesh.new(); bm.from_mesh(obj.data)
    faces = [f for f in bm.faces if face_ok is None or face_ok(f.calc_center_median())]
    geom = list({e for f in faces for e in f.edges}) + faces + list({v for f in faces for v in f.verts})
    res = bmesh.ops.bisect_plane(bm, geom=geom, plane_co=plane_co, plane_no=plane_no, dist=1e-5)
    pn = Vector(plane_no).normalized(); pc = Vector(plane_co)
    cut_faces = {f for f in bm.faces if face_ok is None or face_ok(f.calc_center_median())}
    kill = []
    for f in cut_faces:
        d = (f.calc_center_median() - pc).dot(pn)
        if (remove == "inner" and d < 0) or (remove == "outer" and d > 0):
            kill.append(f)
    bmesh.ops.delete(bm, geom=kill, context="FACES")
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context="VERTS")
    bm.to_mesh(obj.data); bm.free()


# ------------------------------------------------------------------ giacca
def jacket(data, weights, vw, arm, name, cfg, colors):
    import texpaint as tp
    import numpy as np
    g = data.group_center
    pel = g("joint-pelvis"); neck = g("joint-neck"); clav = g("joint-l-clavicle")
    sh = {"l": g("joint-l-shoulder"), "r": g("joint-r-shoulder")}
    el = {"l": g("joint-l-elbow"), "r": g("joint-r-elbow")}
    span = clav.z - pel.z
    hem = pel.z + cfg.get("hem", -0.02)
    sleeve = cfg.get("sleeve", 0.55)
    axis_y = (g("joint-spine-3").y + g("joint-spine-1").y) / 2
    ob, ot = cfg.get("open_bottom", 0.075), cfg.get("open_top", 0.10)
    slope = (ot - ob) / span
    neck_z = neck.z - 0.035

    def keep(d, f):                                     # insieme largo, poi tagli puliti
        c = center(d, f); fb = face_bones(vw, f)
        if c.z < hem - 0.05:
            return False
        good = sum(w for b, w in fb.items() if b.startswith(("spine", "pelvis", "clavicle", "upperarm")))
        if good < 0.55:                                  # solo busto, spalle e braccio
            return False
        for s in ("l", "r"):
            if fb.get(f"upperarm_{s}", 0) > 0.3 and limb_t(c, sh[s], el[s]) > sleeve + 0.12:
                return False
        return True

    obj = mh.make_part(data, name + "_jacket", {"body"}, keep, weights)
    _bisect(obj, (0, 0, hem), (0, 0, 1), face_ok=lambda c: abs(c.x) < 0.3, remove="inner")
    for s in ("l", "r"):
        sgn = 1 if s == "l" else -1
        ax = (el[s] - sh[s]).normalized()
        co = sh[s] + (el[s] - sh[s]) * sleeve
        def near_arm(c, a=sh[s], b=el[s]):
            t = max(0.0, min(1.0, limb_t(c, a, b)))
            return (c - (a + (b - a) * t)).length < 0.11 and limb_t(c, a, b) > 0.15
        _bisect(obj, co, ax, face_ok=near_arm, remove="outer")
        # apertura davanti: piano |x| = ob + slope*(z - pel.z)
        _bisect(obj, (sgn * ob, 0, pel.z), (sgn, 0, -slope * sgn * sgn),
                face_ok=lambda c, sgn=sgn: c.y < axis_y - 0.01 and sgn * c.x >= -0.002 and abs(c.x) < 0.2,
                remove="inner")
    _bisect(obj, (0, 0, neck_z), (0, 0, 1), face_ok=lambda c: c.y < axis_y - 0.01 and abs(c.x) < 0.16,
            remove="outer")
    inflate(obj, cfg.get("loose", 0.012))

    P, m = tp.bake_positions(obj, 1024)
    tw = cfg.get("trim", 0.024)
    x, y, z = P[..., 0], P[..., 1], P[..., 2]
    d_hem = z - hem
    d_open = np.where(y < axis_y, np.abs(x) - (ob + slope * (z - pel.z)), 9)
    d_neck = np.where(y < axis_y + 0.02, neck_z - z, 9)
    d_sl = np.full(z.shape, 9.0)
    for s in ("l", "r"):
        a = np.array(sh[s]); b = np.array(el[s]); L = np.linalg.norm(b - a)
        t = ((P - a) @ ((b - a) / L)) / L
        tt = np.clip(t, 0, 1)[..., None]
        near = np.linalg.norm(P - (a + (b - a) * tt), axis=-1) < 0.12
        side = near & (t > 0.15)
        d_sl = np.where(side, np.minimum(d_sl, (sleeve - t) * L), d_sl)
    d = np.minimum.reduce([d_hem, d_open, d_neck, d_sl])
    trim = 1 - tp.smoothstep(tw - 0.002, tw + 0.002, d)
    base = np.asarray(colors["jacket"]) * (1 + 0.6 * tp.damask(P))[..., None]   # damascato tono su tono
    rgb = tp.mix(base, colors["trim"], trim) * tp.weave(P)[..., None]
    img = tp.to_image(name + "_jacket_col", rgb)
    obj.data.materials.append(tp.textured_material(name + "_jacket_mat", img, rough=0.9, sheen=0.12))
    solidify(obj, 0.005)
    return obj


# ------------------------------------------------------------------ pantaloni
def pants(data, weights, arm, name, cfg, colors):
    import texpaint as tp
    import numpy as np
    H = max(data.B[i].z for i in data.groups["body"])
    lo, hi = cfg.get("bottom", 0.045) * H, cfg.get("top", 0.60) * H

    def keep(d, f):
        c = center(d, f)
        return lo - 0.04 <= c.z <= hi + 0.04 and max(abs(d.B[i].x) for i in f[1]) < 0.32
    obj = mh.make_part(data, name + "_pants", {"helper-tights"}, keep, weights)
    _bisect(obj, (0, 0, lo), (0, 0, 1), remove="inner")
    _bisect(obj, (0, 0, hi), (0, 0, 1), remove="outer")
    obj.data.update()
    loose, flare = cfg.get("loose", 0.012), cfg.get("flare", 0.03)
    for v in obj.data.vertices:
        k = max(0.0, 1 - v.co.z / hi)
        v.co += v.normal * (loose + flare * k * k)

    P, m = tp.bake_positions(obj, 1024)
    x, y, z = P[..., 0], P[..., 1], P[..., 2]
    a_leg = tp.smoothstep(0.003, -0.003, x)                   # 1 sulla gamba destra (x<0)
    # motivo a schegge sulla parte bassa della gamba scura
    ang = np.arctan2(y, x + 0.11)
    saw = np.abs(((ang * 4.0 / np.pi) % 2) - 1)               # dente di sega
    edge = cfg.get("motif_height", 0.22) * H + 0.11 * H * saw ** 1.5
    d = z - edge
    light_part = tp.smoothstep(0.003, -0.003, d)               # sotto la linea: chiaro
    gold = (tp.smoothstep(-0.012, -0.008, d) * tp.smoothstep(0.004, 0.0, d))
    col_a = tp.mix(colors["pants_a"], colors["pants_b"], light_part)
    col_a = tp.mix(col_a, colors["gold"], gold)
    rgb = tp.mix(colors["pants_b"], col_a, a_leg) * tp.weave(P)[..., None]
    img = tp.to_image(name + "_pants_col", rgb)
    obj.data.materials.append(tp.textured_material(name + "_pants_mat", img, rough=0.9, sheen=0.12))
    solidify(obj, 0.004)
    return obj


# ------------------------------------------------------------------ guanti e bracciali
def gauntlets(data, weights, vw, arm, name, cfg, mats_metal, mat_glove):
    g = data.group_center
    out = []
    for s in ("l", "r"):
        el, hd = g(f"joint-{s}-elbow"), g(f"joint-{s}-hand")

        def keep_g(d, f, s=s, el=el, hd=hd):
            fb = face_bones(vw, f)
            return fb.get(f"lowerarm_{s}", 0) > 0.35 and limb_t(center(d, f), el, hd) > cfg.get("start", 0.42)
        ga = mh.make_part(data, f"{name}_gauntlet_{s}", {"body"}, keep_g, weights)
        inflate(ga, 0.011)
        for m in mats_metal:
            ga.data.materials.append(m)
        st = cfg.get("start", 0.42)

        def stripes(c, el=el, hd=hd):
            t = limb_t(c, el, hd)
            if t < st + 0.06 or t > 0.93:
                return 0                                       # bordi argento
            return 1 if int((t - st) * 22) % 3 == 1 else 0     # fasce rosse
        set_face_materials(ga, stripes)
        solidify(ga, 0.004)
        out.append(ga)

        def keep_h(d, f, s=s):
            fb = face_bones(vw, f)
            return fb.get(f"hand_{s}", 0) > 0.6          # senza dita: solo palmo e dorso
        gl = mh.make_part(data, f"{name}_glove_{s}", {"body"}, keep_h, weights)
        inflate(gl, 0.0009)                                    # aderente come pelle
        gl.data.materials.append(mat_glove)
        solidify(gl, 0.0007)
        out.append(gl)
    return out


# ------------------------------------------------------------------ sandali
def sandals(data, weights, vw, arm, name, mats_metal, mat_sole):
    out = []
    for s in ("l", "r"):
        def keep_top(d, f, s=s):
            fb = face_bones(vw, f); c = center(d, f)
            return fb.get(f"foot_{s}", 0) > 0.5 and 0.035 < c.z < 0.11
        top = mh.make_part(data, f"{name}_sandal_{s}", {"body"}, keep_top, weights)
        inflate(top, 0.007)
        for m in mats_metal:
            top.data.materials.append(m)
        set_face_materials(top, lambda c: 1 if int(c.z * 140) % 3 == 0 else 0)
        solidify(top, 0.004)
        out.append(top)
        # suola: lastra sotto il piede
        idx = [i for i, ws in vw.items() if (ws.get(f"foot_{s}", 0) + ws.get(f"ball_{s}", 0)) > 0.5
               and i in data.groups["body"]]
        xs = [data.B[i].x for i in idx]; ys = [data.B[i].y for i in idx]
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        me = bpy.data.meshes.new(f"{name}_sole_{s}"); bm.to_mesh(me); bm.free()
        sole = mh.link(bpy.data.objects.new(f"{name}_sole_{s}", me))
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        for v in me.vertices:
            v.co = Vector((cx + v.co.x * (max(xs) - min(xs) + 0.012), cy + v.co.y * (max(ys) - min(ys) + 0.01),
                           0.006 + v.co.z * 0.014))
        vg = sole.vertex_groups.new(name=f"foot_{s}"); vg.add(list(range(len(me.vertices))), 1.0, "REPLACE")
        bev = sole.modifiers.new("Bevel", "BEVEL"); bev.width = 0.004; bev.segments = 2
        me.materials.append(mat_sole)
        out.append(sole)
    return out


# ------------------------------------------------------------------ capelli scalati
def layered_hair(data, arm, name, cfg, mat):
    """Capelli a ciocche scalate con riga centrale, lunghezza media.

    Ogni ciocca e' una "lama" che parte dalla riga, segue la calotta cranica
    e poi ricade per gravita', con la punta leggermente all'infuori."""
    rnd = random.Random(cfg.get("seed", 11))
    g = data.group_center
    head_c = g("joint-head"); top = g("joint-head-2")
    R = (top.z - head_c.z) * 1.02                       # raggio della calotta
    hc = Vector((0, head_c.y + 0.018, top.z - R))
    drop = cfg.get("drop", 0.10)                        # quanto scendono sotto la testa

    def sph(az, el, r):
        az, el = math.radians(az), math.radians(el)
        return hc + Vector((math.sin(az) * math.cos(el) * r, -math.cos(az) * math.cos(el) * r * 1.08,
                            math.sin(el) * r))

    strands = []   # (az0, el0, az1, el1, extra_drop, width)
    for side in (1, -1):
        # frangia: dalla riga verso i lati della fronte
        for k in range(10):
            az0 = side * (3 + k * 2.2); az1 = side * (18 + k * 6)
            strands.append((az0, 74 - k * 2, az1, rnd.uniform(22, 34), 0.0, rnd.uniform(0.05, 0.065)))
        # lati: fino alla mascella / collo
        for k in range(13):
            az0 = side * (10 + k * 6); az1 = side * (62 + k * 5.5)
            strands.append((az0 + rnd.uniform(-2, 2), 80 - k * 1.5, az1, rnd.uniform(-52, -40),
                            drop * rnd.uniform(0.4, 0.9), rnd.uniform(0.055, 0.075)))
        # dietro
        for k in range(12):
            az0 = side * (35 + k * 11); az1 = side * (118 + k * 5.5)
            strands.append((az0, 70 - k * 4, min(az1, 178) * 1.0, -62, drop * rnd.uniform(0.8, 1.2),
                            rnd.uniform(0.06, 0.08)))
    # ciocche sulla riga e sulla nuca per chiudere i buchi
    for k in range(14):
        strands.append((rnd.uniform(-8, 8), 86, rnd.choice((-1, 1)) * rnd.uniform(100, 178), rnd.uniform(-55, -35),
                        drop * rnd.uniform(0.6, 1.0), 0.08))

    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    seg = 14
    layers = cfg.get("cards_per_strand", 3)
    for az0, el0, az1, el1, xdrop, w in strands:
        pts = []
        for i in range(seg + 1):
            t = i / seg
            u = min(1.0, t / 0.75)
            az = az0 + (az1 - az0) * (1 - (1 - u) ** 2)
            el = el0 + (el1 - el0) * u
            r = R * (1.03 + 0.05 * u + 0.03 * math.sin(u * math.pi))
            p = sph(az, el, r)
            if t > 0.75:
                k = (t - 0.75) / 0.25
                out = Vector((p.x - hc.x, p.y - hc.y, 0)).normalized()
                p = p + Vector((0, 0, -xdrop * k)) + out * 0.03 * k * k
            pts.append(p)
        # piu' "card" sovrapposte per ciocca, ruotate e sfalsate: danno volume
        for layer in range(layers):
            twist = math.radians(rnd.uniform(-28, 28))
            lift = 0.002 + layer * 0.0025
            lat = rnd.uniform(-0.4, 0.4) * w
            ww0 = w * rnd.uniform(0.85, 1.35)
            u0 = rnd.choice((0.0, 0.5))                       # meta' texture diverse
            prev = None
            for i, p in enumerate(pts):
                t = i / seg
                tang = (pts[min(i + 1, seg)] - pts[max(i - 1, 0)]).normalized()
                normal = (p - hc).normalized()
                side_ax = tang.cross(normal).normalized()
                side_ax = side_ax * math.cos(twist) + normal * math.sin(twist)
                ww = ww0 * (1 - 0.55 * t)
                c = p + normal * lift + side_ax * lat * (0.3 + t)
                ring = (bm.verts.new(c - side_ax * ww * 0.5), bm.verts.new(c + side_ax * ww * 0.5))
                if prev:
                    f = bm.faces.new((prev[0][0], prev[0][1], ring[1], ring[0]))
                    tp_, tc_ = prev[1], t
                    for loop, uv in zip(f.loops, ((u0, 1 - tp_), (u0 + 0.5, 1 - tp_), (u0 + 0.5, 1 - tc_), (u0, 1 - tc_))):
                        loop[uvl].uv = uv
                prev = (ring, t)
    me = bpy.data.meshes.new(name + "_hair")
    bm.to_mesh(me); bm.free()
    for p in me.polygons:
        p.use_smooth = True
    obj = mh.link(bpy.data.objects.new(name + "_hair", me))
    vg = obj.vertex_groups.new(name="head")
    vg.add(list(range(len(me.vertices))), 1.0, "REPLACE")
    me.materials.append(mat)
    return obj


# ------------------------------------------------------------------ outfit completo
def fabric(name, color, rough=0.92, sheen=0.45):
    """Tessuto opaco (cotone grezzo), niente lucido tipo raso."""
    return mh.material(name, color, rough=rough, sheen=sheen)


def build_outfit(data, weights, arm, name, cfg):
    vw = vertex_weights(weights)
    c = cfg["outfit"]; col = {k: mh.srgb(v) for k, v in c["colors"].items()}
    objs = []
    if "jacket" in c:
        objs.append(jacket(data, weights, vw, arm, name, c["jacket"], col))
    if "pants" in c:
        objs.append(pants(data, weights, arm, name, c["pants"], col))
    metal = [mh.material(name + "_steel", col["steel"], rough=0.28, metal=1.0),
             mh.material(name + "_red", col["accent"], rough=0.5)]
    if c.get("gauntlets"):
        objs += gauntlets(data, weights, vw, arm, name, c["gauntlets"], metal,
                          mh.material(name + "_leather", col["glove"], rough=0.55))
    if c.get("sandals"):
        objs += sandals(data, weights, vw, arm, name, metal, mh.material(name + "_sole", (0.02, 0.02, 0.02), rough=0.8))
    if "hair" in c:
        import texpaint as tp
        tip = tuple(min(1, x * 1.35) for x in col["hair"])
        img = tp.hair_strand_texture(name + "_hair_strands", col["hair"], tip)
        style = spiky_hair if c["hair"].get("style") == "spiky" else layered_hair
        objs.append(style(data, arm, name, c["hair"], tp.hair_material(name + "_hair_cards", img)))
    for o in objs:
        mh.attach(o, arm)
    return objs


# ------------------------------------------------------------------ capelli a punte (verso l'alto)
def spiky_hair(data, arm, name, cfg, mat):
    """Punte anime rivolte in alto e indietro, aderenti alla testa.
    Ogni punta = 3 hair card incrociate a stella, che si assottigliano."""
    rnd = random.Random(cfg.get("seed", 21))
    g = data.group_center
    head_c = g("joint-head"); top = g("joint-head-2")
    R = (top.z - head_c.z) * 1.0
    hc = Vector((0, head_c.y + 0.02, top.z - R))
    lift = cfg.get("lift", 1.0)            # quanto puntano verso l'alto
    Ls = cfg.get("length", 1.0)

    def sph(az, el, r):
        a, e = math.radians(az), math.radians(el)
        return hc + Vector((math.sin(a) * math.cos(e) * r, -math.cos(a) * math.cos(e) * r * 1.08, math.sin(e) * r))

    from mathutils.bvhtree import BVHTree
    head_faces = [f[1] for f in data.faces if f[0] == "body" and center(data, f).z > head_c.z - 0.08]
    bvh = BVHTree.FromPolygons([v.copy() for v in data.B], head_faces)
    sph_raw = sph

    def sph(az, el, r):
        """Punto sulla superficie vera del cranio, appena sotto la pelle."""
        p = sph_raw(az, el, r)
        hit = bvh.ray_cast(hc, (p - hc).normalized())
        if hit[0] is None:
            return p
        return hit[0] - hit[1] * 0.004

    spikes = []    # (radice, direzione, lunghezza, larghezza, curva)
    flow = Vector((0, 0.75, 0.65)).normalized()           # su e indietro
    for el, n, L, w in ((86, 6, 0.17, 0.075), (76, 12, 0.18, 0.072), (64, 16, 0.17, 0.07),
                        (51, 20, 0.15, 0.066), (38, 22, 0.12, 0.06), (25, 22, 0.09, 0.055), (13, 18, 0.07, 0.05)):
        for k in range(n):
            az = -180 + (k + rnd.uniform(0.25, 0.75)) * 360 / n
            if abs(az) < 58 and el < 58:
                continue
            if abs(az) < 75 and el < 30:                   # tempie scoperte davanti alle orecchie
                continue
            root = sph(az, el, R * 0.96)
            nrm = (root - hc).normalized()
            fl = flow * lift
            if el < 40 and abs(az) > 95:                   # nuca: verso il basso-dietro
                fl = Vector((0, 0.5, -0.8)).normalized()
            elif abs(az) > 60:                             # lati: indietro
                fl = (Vector((math.copysign(0.25, az), 1.0, 0.35))).normalized()
            tang = (fl - nrm * fl.dot(nrm)).normalized()
            d = (tang * 0.82 + nrm * cfg.get("stand", 0.42)).normalized()
            spikes.append((root, d, L * Ls * rnd.uniform(0.8, 1.15), w * rnd.uniform(0.9, 1.15),
                           -nrm * 0.25 + Vector((0, 0.3, 0))))
    # ciuffi davanti che salgono e ricadono in avanti
    for k in range(6):
        az = -40 + k * 16 + rnd.uniform(-4, 4)
        root = sph(az, 52 + rnd.uniform(-3, 3), R * 0.96)
        nrm = (root - hc).normalized()
        d = (Vector((math.sin(math.radians(az)) * 0.25, -0.2, 1.0)).normalized() * 0.8 + nrm * 0.3).normalized()
        spikes.append((root, d, 0.14 * Ls * rnd.uniform(0.85, 1.1), 0.065, Vector((0, -0.6, -0.9))))
    for az in (-16, 7):
        root = sph(az, 60, R * 0.96)
        spikes.append((root, Vector((math.sin(math.radians(az)) * 0.2, -0.6, -0.8)).normalized(),
                       0.11 * Ls, 0.04, Vector((0, -0.2, -0.6))))

    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    seg = 8
    for root, d, L, w, bend in spikes:
        pts = [root + d * L * (i / seg) + bend * (L * i / seg) ** 2 * 1.6 for i in range(seg + 1)]
        u0 = rnd.choice((0.0, 0.5))
        for c in range(3):                                   # 3 card a stella
            ang = math.pi * c / 3 + rnd.uniform(-0.15, 0.15)
            prev = None
            for i, p in enumerate(pts):
                t = i / seg
                tang = (pts[min(i + 1, seg)] - pts[max(i - 1, 0)]).normalized()
                ref = Vector((0, 0, 1)) if abs(tang.z) < 0.9 else Vector((1, 0, 0))
                a1 = tang.cross(ref).normalized(); a2 = tang.cross(a1).normalized()
                ax = a1 * math.cos(ang) + a2 * math.sin(ang)
                ww = w * (1 - t) ** 0.9 + 0.002
                ring = (bm.verts.new(p - ax * ww * 0.5), bm.verts.new(p + ax * ww * 0.5))
                if prev:
                    f = bm.faces.new((prev[0][0], prev[0][1], ring[1], ring[0]))
                    for loop, uv in zip(f.loops, ((u0, 1 - prev[1]), (u0 + 0.5, 1 - prev[1]),
                                                  (u0 + 0.5, 1 - t), (u0, 1 - t))):
                        loop[uvl].uv = uv
                prev = (ring, t)
    me = bpy.data.meshes.new(name + "_hair")
    bm.to_mesh(me); bm.free()
    for p in me.polygons:
        p.use_smooth = True
    obj = mh.link(bpy.data.objects.new(name + "_hair", me))
    vg = obj.vertex_groups.new(name="head")
    vg.add(list(range(len(me.vertices))), 1.0, "REPLACE")
    me.materials.append(mat)
    return obj
