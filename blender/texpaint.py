"""Texture dipinte da script.

1) Cuoce in un'immagine la posizione 3D di ogni texel (bake EMIT di Cycles).
2) Una funzione Python/numpy decide il colore di ogni texel partendo dalla
   sua posizione: bordi, motivi, trame del tessuto. I bordi risultano puliti
   alla risoluzione della texture, non dipendono dalle facce della mesh.
"""
import bpy
import numpy as np


def bake_positions(obj, size=1024, uv="UVMap"):
    """Restituisce (P, mask): P e' (size, size, 3) in coordinate mondo, mask e' bool."""
    scene = bpy.context.scene
    prev_engine = scene.render.engine
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 1
    scene.cycles.use_denoising = False
    img = bpy.data.images.new(obj.name + "_pos", size, size, alpha=True, float_buffer=True)
    img.generated_color = (0, 0, 0, 0)
    tmp = bpy.data.materials.new("pos_tmp")
    tmp.use_nodes = True
    nt = tmp.node_tree
    nt.nodes.clear()
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    em = nt.nodes.new("ShaderNodeEmission")
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = img
    nt.links.new(geo.outputs["Position"], em.inputs["Color"])
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    nt.nodes.active = tex
    saved = [s.material for s in obj.material_slots]
    me = obj.data
    saved_idx = [p.material_index for p in me.polygons]
    me.materials.clear(); me.materials.append(tmp)
    # bake senza modificatori che cambiano la forma (armatura in posa di riposo)
    mods = [(m, m.show_render) for m in obj.modifiers]
    for m, _ in mods:
        if m.type in {"SOLIDIFY"}:
            m.show_render = False
    for o in bpy.context.selected_objects:
        o.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    scene.render.bake.margin = 6
    scene.render.bake.use_clear = True
    bpy.ops.object.bake(type="EMIT")
    for m, v in mods:
        m.show_render = v
    me.materials.clear()
    for m in saved:
        me.materials.append(m)
    for p, i in zip(me.polygons, saved_idx):
        p.material_index = i
    bpy.data.materials.remove(tmp)
    px = np.empty(size * size * 4, np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(size, size, 4)
    bpy.context.scene.render.engine = prev_engine
    bpy.data.images.remove(img)
    return px[..., :3].astype(np.float64), px[..., 3] > 0.5


def to_image(name, rgb, mask=None):
    """rgb (H,W,3) lineare 0..1 -> immagine Blender impacchettata (va nell'USDZ)."""
    h, w, _ = rgb.shape
    img = bpy.data.images.new(name, w, h, alpha=False)
    # i valori calcolati sono lineari: li converto in sRGB per il PNG
    a = np.ones((h, w, 1))
    img.pixels.foreach_set(np.concatenate([lin2srgb(np.clip(rgb, 0, 1)), a], 2).astype(np.float32).ravel())
    img.update()
    import os, tempfile
    path = os.path.join(tempfile.gettempdir(), "ironarena_tex", name + ".png")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    img.source = "FILE"
    img.reload()
    img.pack()
    return img


def lin2srgb(c):
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(np.maximum(c, 1e-9), 1 / 2.4) - 0.055)


def textured_material(name, img, rough=0.9, sheen=0.4, metal=0.0, rough_img=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = img
    nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Sheen Weight"].default_value = sheen
    if rough_img is not None:
        r = nt.nodes.new("ShaderNodeTexImage"); r.image = rough_img
        r.image.colorspace_settings.name = "Non-Color"
        nt.links.new(r.outputs["Color"], b.inputs["Roughness"])
    return m


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    t = t[..., None]
    return np.asarray(a) * (1 - t) + np.asarray(b) * t


def weave(P, scale=900.0, amount=0.06):
    """Trama del cotone: piccola griglia ondulata."""
    return 1 - amount * (0.5 + 0.25 * np.sin(P[..., 0] * scale) * np.sin(P[..., 2] * scale)
                         + 0.25 * np.sin((P[..., 0] + P[..., 1]) * scale * 0.7))


def damask(P, scale=60.0):
    """Motivo damascato tono su tono (0..1)."""
    x, y, z = P[..., 0] * scale, P[..., 1] * scale, P[..., 2] * scale
    u = x + 0.6 * y
    a = np.sin(u) * np.sin(z) + 0.5 * np.sin(2 * u + z) * np.cos(2 * z - u)
    petals = np.cos(3 * np.arctan2(np.sin(z), np.sin(u)))
    return smoothstep(0.55, 0.85, np.abs(a) + 0.25 * petals)


def hair_strand_texture(name, base, tip, w=512, h=1024, strands=420, seed=3):
    """Texture RGBA per le hair cards: u attraverso la ciocca, v dalla radice (v=1) alla punta (v=0).
    Restituisce (immagine colore con alpha)."""
    rng = np.random.default_rng(seed)
    rgb = np.zeros((h, w, 3)); alpha = np.zeros((h, w))
    vv = np.linspace(1, 0, h)[:, None]                     # 1 = radice (riga 0 dell'array = alto)
    xs = np.arange(w)[None, :]
    base = np.asarray(base); tip = np.asarray(tip)
    for _ in range(strands):
        x0 = rng.uniform(0.04, 0.96) * w
        length = rng.uniform(0.55, 1.0)                    # quanta parte della card copre
        width = rng.uniform(0.8, 2.4)
        wave = rng.uniform(2, 9); phase = rng.uniform(0, 6.3); amp = rng.uniform(0, 6)
        # la ciocca converge verso il centro verso la punta (forma a ciuffo)
        cx = x0 + (w / 2 - x0) * (1 - vv) * 0.35 + amp * np.sin(vv * wave + phase)
        d = np.abs(xs - cx)
        cover = (vv > (1 - length)).astype(float)
        taper = np.clip((vv - (1 - length)) / 0.25, 0, 1)    # punta sottile
        a = np.clip(1 - d / (width * (0.35 + 0.65 * taper)), 0, 1) * cover
        shade = rng.uniform(0.75, 1.15)
        col = (base[None, None, :] * vv[..., None] + tip[None, None, :] * (1 - vv[..., None])) * shade
        rgb = rgb * (1 - a[..., None]) + col * a[..., None]
        alpha = np.maximum(alpha, a)
    # radice piu' scura (occlusione)
    rgb *= (0.55 + 0.45 * np.clip((1 - vv) / 0.25, 0, 1))[..., None] * 0.6 + 0.4
    img = bpy.data.images.new(name, w, h, alpha=True)
    px = np.concatenate([lin2srgb(np.clip(rgb, 0, 1)), alpha[..., None]], 2)[::-1]   # Blender: riga 0 = basso
    img.pixels.foreach_set(px.astype(np.float32).ravel())
    img.update()
    import os, tempfile
    path = os.path.join(tempfile.gettempdir(), "ironarena_tex", name + ".png")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.filepath_raw = path; img.file_format = "PNG"; img.save()
    img.source = "FILE"; img.reload(); img.alpha_mode = "STRAIGHT"; img.pack()
    return img


def hair_material(name, img):
    """Materiale per hair cards: colore e trasparenza a ritaglio dalla texture."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = img
    nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
    # ritaglio netto: alpha > 0.5 (l'esportatore USD lo traduce in opacityThreshold)
    gt = nt.nodes.new("ShaderNodeMath"); gt.operation = "GREATER_THAN"; gt.inputs[1].default_value = 0.5
    nt.links.new(t.outputs["Alpha"], gt.inputs[0])
    nt.links.new(gt.outputs[0], b.inputs["Alpha"])
    b.inputs["Roughness"].default_value = 0.42
    b.inputs["Sheen Weight"].default_value = 0.3
    b.inputs["Coat Weight"].default_value = 0.0
    try:
        b.inputs["Anisotropic"].default_value = 0.6
    except KeyError:
        pass
    m.surface_render_method = "DITHERED"
    m.use_backface_culling = False
    return m
