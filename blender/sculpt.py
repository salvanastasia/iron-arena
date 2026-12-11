"""Scultura anatomica procedurale: muscoli e vene.

Crea una copia ad alta risoluzione del corpo e sposta i vertici lungo la
normale secondo una serie di "feature" anatomiche (solchi, masse muscolari,
vene). Il risultato si usa per cuocere (bake) una normal map sul modello
leggero usato nel gioco.

Sistemi di coordinate usati:
- busto: X = x / spalla.x, Z = (z - bacino.z) / (clavicola.z - bacino.z)
  visto di fronte (o da dietro per la schiena);
- arti: t lungo l'osso (0 = attacco, 1 = fine) e angolo theta attorno
  all'osso, in gradi (0 = davanti, +90 = lato esterno/alto, 180 = dietro).
"""
import bpy, math
import numpy as np


# ------------------------------------------------------------- funzioni base
def seg_dist(P, A, B):
    """Distanza di punti P (N,2) dal segmento AB."""
    A = np.asarray(A, float); B = np.asarray(B, float)
    AB = B - A
    L2 = max(float(AB @ AB), 1e-12)
    t = np.clip(((P - A) @ AB) / L2, 0, 1)
    proj = A + t[:, None] * AB
    return np.linalg.norm(P - proj, axis=1), t


def poly_dist(P, pts):
    """Distanza minima dalla polilinea e parametro lungo la linea (0..1)."""
    best = np.full(len(P), 1e9); along = np.zeros(len(P))
    n = len(pts) - 1
    for k in range(n):
        d, t = seg_dist(P, pts[k], pts[k + 1])
        m = d < best
        best[m] = d[m]; along[m] = (k + t[m]) / n
    return best, along


def gauss(d, w):
    return np.exp(-(d / w) ** 2)


def taper(along, a=0.12):
    """Sfuma gli estremi di una linea (0 agli estremi, 1 al centro)."""
    return np.clip(along / a, 0, 1) * np.clip((1 - along) / a, 0, 1)


def smooth01(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


# ------------------------------------------------------------- definizione muscoli
# (X, Z) busto frontale. depth negativo = solco, positivo = massa.
FRONT = [
    # nome,                punti,                                         larghezza, profondita
    ("linea_alba",         [(0, 0.20), (0, 0.45), (0, 0.63)],              0.008, -0.0045),
    ("tendine_1",          [(-0.30, 0.545), (0, 0.53), (0.30, 0.545)],     0.006, -0.0035),
    ("tendine_2",          [(-0.32, 0.445), (0, 0.43), (0.32, 0.445)],     0.006, -0.0035),
    ("tendine_3",          [(-0.30, 0.33), (0, 0.315), (0.30, 0.33)],      0.006, -0.003),
    ("semilunare_l",       [(0.34, 0.62), (0.40, 0.45), (0.37, 0.25), (0.24, 0.05)], 0.010, -0.005),
    ("semilunare_r",       [(-0.34, 0.62), (-0.40, 0.45), (-0.37, 0.25), (-0.24, 0.05)], 0.010, -0.005),
    ("sotto_pettorale_l",  [(0.04, 0.60), (0.30, 0.625), (0.58, 0.67), (0.78, 0.74), (0.86, 0.80)], 0.012, -0.009),
    ("sotto_pettorale_r",  [(-0.04, 0.60), (-0.30, 0.625), (-0.58, 0.67), (-0.78, 0.74), (-0.86, 0.80)], 0.012, -0.009),
    ("sterno",             [(0, 0.62), (0, 0.80), (0, 0.95)],              0.012, -0.0045),
    ("deltopettorale_l",   [(0.58, 1.00), (0.78, 0.88), (0.90, 0.76)],     0.009, -0.005),
    ("deltopettorale_r",   [(-0.58, 1.00), (-0.78, 0.88), (-0.90, 0.76)],  0.009, -0.005),
    ("clavicola_l",        [(0.12, 1.02), (0.45, 1.03), (0.78, 1.06)],     0.006, 0.003),
    ("clavicola_r",        [(-0.12, 1.02), (-0.45, 1.03), (-0.78, 1.06)],  0.006, 0.003),
    ("inguine_l",          [(0.58, 0.10), (0.38, 0.0), (0.16, -0.13)],     0.010, -0.0065),
    ("inguine_r",          [(-0.58, 0.10), (-0.38, 0.0), (-0.16, -0.13)],  0.010, -0.0065),
]
# dentato anteriore: "dita" oblique sul fianco
for k, z in enumerate((0.44, 0.51, 0.58)):
    for s in (1, -1):
        FRONT.append((f"dentato_{k}_{s}", [(s * 0.74, z - 0.025), (s * 0.86, z + 0.02)], 0.006, -0.004))

# masse (blob ellittici): centro (X,Z), raggi (X,Z), altezza
FRONT_MASS = [
    ("pettorale_l", (0.40, 0.76), (0.42, 0.16), 0.010),
    ("pettorale_r", (-0.40, 0.76), (0.42, 0.16), 0.010),
    ("obliquo_l",   (0.62, 0.18), (0.14, 0.17), 0.006),
    ("obliquo_r",   (-0.62, 0.18), (0.14, 0.17), 0.006),
]
for zc in (0.585, 0.49, 0.385, 0.27):              # blocchi addominali
    for s in (1, -1):
        FRONT_MASS.append((f"addome_{zc}_{s}", (s * 0.17, zc), (0.14, 0.045), 0.0035))

BACK = [
    ("colonna",            [(0, 0.05), (0, 0.50), (0, 1.0)],               0.012, -0.007),
    ("scapola_l",          [(0.30, 0.95), (0.36, 0.80), (0.48, 0.64), (0.62, 0.58)], 0.010, -0.0045),
    ("scapola_r",          [(-0.30, 0.95), (-0.36, 0.80), (-0.48, 0.64), (-0.62, 0.58)], 0.010, -0.0045),
    ("spina_scapola_l",    [(0.32, 0.92), (0.80, 1.00)],                   0.007, 0.003),
    ("spina_scapola_r",    [(-0.32, 0.92), (-0.80, 1.00)],                 0.007, 0.003),
]
BACK_MASS = [
    ("erettori_l", (0.13, 0.25), (0.08, 0.30), 0.007),
    ("erettori_r", (-0.13, 0.25), (0.08, 0.30), 0.007),
    ("dorsale_l",  (0.55, 0.55), (0.25, 0.25), 0.007),
    ("dorsale_r",  (-0.55, 0.55), (0.25, 0.25), 0.007),
    ("trapezio",   (0.0, 0.95), (0.55, 0.20), 0.006),
]

# arti: (t, theta) ; theta in gradi
UPPERARM = [
    ("bic_tric_med",  [(0.30, -95), (0.90, -90)], 0.008, -0.005),
    ("bic_tric_lat",  [(0.42, 95), (0.92, 90)],   0.008, -0.005),
    ("deltoide_bordo",[(0.05, 30), (0.38, 75), (0.45, 100), (0.38, 130), (0.08, 175)], 0.009, -0.006),
    ("tricipite_U",   [(0.55, 150), (0.75, 170), (0.80, 190), (0.75, 210), (0.50, 225)], 0.008, -0.004),
]
UPPERARM_MASS = [
    ("bicipite",  (0.62, -5), (0.26, 55), 0.010),
    ("deltoide",  (0.15, 95), (0.20, 85), 0.009),
    ("tricipite", (0.45, 185), (0.30, 45), 0.007),
]
FOREARM = [
    ("flessori_estensori", [(0.08, 75), (0.70, 100)], 0.008, -0.004),
    ("ulna",               [(0.05, -150), (0.95, -170)], 0.006, -0.003),
]
FOREARM_MASS = [
    ("brachioradiale", (0.20, 45), (0.22, 45), 0.008),
    ("flessori",       (0.25, -40), (0.25, 50), 0.006),
    ("estensori",      (0.25, 140), (0.25, 40), 0.006),
]
THIGH = [
    ("retto_l",  [(0.15, 22), (0.80, 18)],  0.008, -0.004),
    ("retto_m",  [(0.15, -22), (0.75, -20)], 0.008, -0.004),
    ("sartorio", [(0.05, 45), (0.45, 0), (0.85, -60)], 0.009, -0.004),
    ("ileotib",  [(0.20, 92), (0.90, 95)],  0.010, -0.004),
]
THIGH_MASS = [
    ("vasto_mediale", (0.82, -40), (0.12, 35), 0.010),
    ("vasto_laterale", (0.55, 65), (0.28, 30), 0.007),
    ("retto_femorale", (0.45, 0), (0.30, 22), 0.006),
]
CALF = [
    ("gastro_centro", [(0.12, 180), (0.42, 180)], 0.007, -0.004),
    ("tibia",         [(0.10, -18), (0.85, -10)], 0.006, 0.0025),
]
CALF_MASS = [
    ("gastro_med", (0.25, -150), (0.17, 35), 0.010),
    ("gastro_lat", (0.22, 150), (0.15, 30), 0.008),
]

# vene: (t, theta) su braccio e avambraccio. altezza e larghezza in metri
VEINS_UPPER = [
    ("cefalica",   [(0.20, 70), (0.45, 62), (0.70, 52), (0.98, 45)]),
    ("bicipite_v", [(0.30, 8), (0.50, -2), (0.66, 10), (0.88, 2)]),
    ("bicipite_v2", [(0.45, -30), (0.62, -22), (0.80, -35)]),
    ("basilica_s", [(0.55, -70), (0.80, -60), (0.98, -55)]),
]
VEINS_FORE = [
    ("cefalica_av",  [(0.0, 45), (0.25, 38), (0.55, 30), (0.85, 45), (0.98, 60)]),
    ("mediana_cub",  [(0.02, 40), (0.10, 0), (0.17, -40), (0.22, -60)]),
    ("basilica",     [(0.15, -60), (0.45, -70), (0.80, -85), (0.98, -95)]),
    ("mediana_av",   [(0.10, -5), (0.40, -15), (0.70, -10), (0.95, -20)]),
    ("dorsale_av",   [(0.35, 120), (0.65, 110), (0.95, 100)]),
    ("ramo_av",      [(0.30, 32), (0.50, 5), (0.75, -12)]),
]
# dorso della mano: t dal polso (0) alle nocche (1); theta 180 = dorso
VEINS_HAND = [
    ("mano_1", [(0.0, 150), (0.45, 165), (0.95, 175)]),
    ("mano_2", [(0.05, 195), (0.40, 185), (0.90, 200)]),
    ("mano_3", [(0.30, 165), (0.45, 185), (0.60, 210)]),
]


# ------------------------------------------------------------- applicazione
def _limb_frame(head, tail, side_sign, lateral_is_up):
    a = tail - head
    L = np.linalg.norm(a); a = a / L
    front = np.array([0, -1.0, 0]); front -= (front @ a) * a; front /= np.linalg.norm(front)
    if lateral_is_up:
        lat = np.array([0, 0, 1.0])
    else:
        lat = np.array([side_sign, 0, 0.0])
    lat -= (lat @ a) * a; lat -= (lat @ front) * front; lat /= np.linalg.norm(lat)
    return a, L, front, lat


def _limb_coords(P, head, tail, side_sign, lateral_is_up):
    a, L, front, lat = _limb_frame(head, tail, side_sign, lateral_is_up)
    rel = P - head
    t = (rel @ a) / L
    radial = rel - np.outer(rel @ a, a)
    R = np.linalg.norm(radial, axis=1) + 1e-6
    th = np.degrees(np.arctan2(radial @ lat, radial @ front))
    return t, th, R, L


def _limb_features(disp, P, mask, head, tail, side, lat_up, lines, masses, veins, scale, vein_h, mass=1.0, groove=1.0):
    t, th, R, L = _limb_coords(P, head, tail, side, lat_up)
    Rm = np.median(R[mask > 0.5]) if np.any(mask > 0.5) else 0.05
    # spazio "srotolato" in metri: (t*L, theta*R)
    def unwrap(th_ref):
        d = (th - th_ref + 180) % 360 - 180      # differenza angolare
        return d
    for _, pts, w, depth in lines:
        # distanza approssimata: linearizzo attorno al primo theta della linea
        th0 = pts[0][1]
        Q = np.stack([t * L, unwrap(th0) * math.pi / 180 * Rm], 1)
        pp = [(pt * L, ((pth - th0 + 180) % 360 - 180) * math.pi / 180 * Rm) for pt, pth in pts]
        d, al = poly_dist(Q, pp)
        disp += mask * depth * (groove if depth < 0 else mass) * scale * gauss(d, w * scale) * taper(al)
    for _, (tc, thc), (rt, rth), h in masses:
        dt = (t - tc) / rt; dth = unwrap(thc) / rth
        disp += mask * h * mass * scale * smooth01(1 - np.sqrt(dt ** 2 + dth ** 2)) ** 1.5
    for name, pts in veins:
        th0 = pts[0][1]
        # leggera ondulazione per non avere linee perfette
        wig = 0.0025 * np.sin(t * 37 + hash(name) % 7)
        Q = np.stack([t * L, unwrap(th0) * math.pi / 180 * Rm + wig], 1)
        pp = [(pt * L, ((pth - th0 + 180) % 360 - 180) * math.pi / 180 * Rm) for pt, pth in pts]
        d, al = poly_dist(Q, pp)
        disp += mask * vein_h * scale * gauss(d, 0.0026 * scale) * taper(al, 0.08)


def sculpt_body(body, data, arm, level=2, strength=1.0, veins=1.0, mass=1.0, groove=1.0):
    """Restituisce una nuova mesh ad alta risoluzione scolpita."""
    hi = body.copy(); hi.data = body.data.copy(); hi.name = body.name + "_hi"
    bpy.context.scene.collection.objects.link(hi)
    for m in list(hi.modifiers):
        hi.modifiers.remove(m)
    hi.parent = None
    sub = hi.modifiers.new("sub", "SUBSURF"); sub.levels = level; sub.render_levels = level
    bpy.context.view_layer.objects.active = hi
    for o in bpy.context.selected_objects:
        o.select_set(False)
    hi.select_set(True)
    bpy.ops.object.modifier_apply(modifier="sub")
    me = hi.data
    n = len(me.vertices)
    P = np.empty(n * 3); me.vertices.foreach_get("co", P); P = P.reshape(-1, 3)
    me.update()
    N = np.empty(n * 3); me.vertices.foreach_get("normal", N); N = N.reshape(-1, 3)

    # pesi dello scheletro come maschere (una sola passata sui vertici)
    names = ("upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r", "thigh_l", "thigh_r",
             "calf_l", "calf_r", "hand_l", "hand_r", "neck_01", "head", "clavicle_l", "clavicle_r")
    gidx = {hi.vertex_groups[b].index: b for b in names if b in hi.vertex_groups}
    W = {b: np.zeros(n) for b in names}
    for v in me.vertices:
        for gr in v.groups:
            b = gidx.get(gr.group)
            if b:
                W[b][v.index] = gr.weight

    g = data.group_center
    pel = np.array(g("joint-pelvis")); clav = np.array(g("joint-l-clavicle"))
    sx = g("joint-l-shoulder").x
    span = clav[2] - pel[2]
    H = arm["height"]; scale = H / 1.88 * strength
    disp = np.zeros(n)

    # ---- busto
    limbs = W["upperarm_l"] + W["upperarm_r"] + W["lowerarm_l"] + W["lowerarm_r"] + \
        W["thigh_l"] * 0.7 + W["thigh_r"] * 0.7 + W["hand_l"] + W["hand_r"] + W["neck_01"] + W["head"]
    torso_m = np.clip(1 - limbs, 0, 1) * smooth01((P[:, 2] - (pel[2] - 0.12)) / 0.05)
    front_m = torso_m * smooth01((-N[:, 1] - 0.05) / 0.35)
    back_m = torso_m * smooth01((N[:, 1] - 0.05) / 0.35)
    XZ = np.stack([P[:, 0], P[:, 2]], 1)

    def to_abs(X, Z):
        return (X * sx, pel[2] + Z * span)

    for mask, lines, masses in ((front_m, FRONT, FRONT_MASS), (back_m, BACK, BACK_MASS)):
        for _, pts, wd, depth in lines:
            d, al = poly_dist(XZ, [to_abs(*p) for p in pts])
            disp += mask * depth * (groove if depth < 0 else mass) * scale * gauss(d, wd * scale) * taper(al)
        for _, (cx, cz), (rx, rz), h in masses:
            ax, az = to_abs(cx, cz)
            dd = np.sqrt(((P[:, 0] - ax) / (rx * sx)) ** 2 + ((P[:, 2] - az) / (rz * span)) ** 2)
            disp += mask * h * mass * scale * smooth01(1 - dd) ** 1.5

    # ---- arti
    vh = 0.0019 * veins
    for s, side in ((1, "l"), (-1, "r")):
        sh = np.array(g(f"joint-{side}-shoulder")); el = np.array(g(f"joint-{side}-elbow"))
        hd = np.array(g(f"joint-{side}-hand"))
        hip = np.array(g(f"joint-{side}-upper-leg")); kn = np.array(g(f"joint-{side}-knee"))
        an = np.array(g(f"joint-{side}-ankle"))
        _limb_features(disp, P, W[f"upperarm_{side}"], sh, el, s, True,
                       UPPERARM, UPPERARM_MASS, VEINS_UPPER, scale, vh, mass, groove)
        _limb_features(disp, P, W[f"lowerarm_{side}"], el, hd, s, True,
                       FOREARM, FOREARM_MASS, VEINS_FORE, scale, vh, mass, groove)
        h3 = np.array(g(f"joint-{side}-hand-3")) if f"joint-{side}-hand-3" in data.groups else hd + (hd - el) * 0.4
        _limb_features(disp, P, W[f"hand_{side}"], hd, h3, s, True,
                       [], [], VEINS_HAND, scale, vh * 0.8, mass, groove)
        _limb_features(disp, P, W[f"thigh_{side}"], hip, kn, s, False,
                       THIGH, THIGH_MASS, [], scale, 0, mass, groove)
        _limb_features(disp, P, W[f"calf_{side}"], kn, an, s, False,
                       CALF, CALF_MASS, [], scale, 0, mass, groove)

    P2 = P + N * disp[:, None]
    me.vertices.foreach_set("co", P2.ravel())
    me.update()
    hi["disp_max"] = float(np.abs(disp).max())
    return hi
