"""Esporta un lottatore per l'app iOS.

    python blender/export_fighter.py -- blender/fighters/ren.json ios/IronArena/Resources/Fighters

Produce <nome>.usdz (mesh, scheletro, texture, animazioni) e <nome>.clips.json.
"""
import bpy, sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mhbuild, sculpt, anim, texpaint
import numpy as np

args = sys.argv[sys.argv.index("--") + 1:]
cfg_path, outdir = args[0], args[1]
cfg = json.load(open(cfg_path))
os.makedirs(outdir, exist_ok=True)
t0 = time.time()

bpy.ops.wm.read_factory_settings(use_empty=True)
arm, data = mhbuild.build(cfg_path)
name = arm["fighter"]
body = bpy.data.objects[name + "_body"]

# ---- 1. scultura ad alta risoluzione e bake sul corpo leggero
hi = sculpt.sculpt_body(body, data, arm, **cfg.get("sculpt", {}))
arm.data.pose_position = "REST"
for m in body.modifiers:
    if m.type == "SUBSURF":
        m.show_render = False; m.show_viewport = False

size = cfg.get("texture_size", 2048)
sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.samples = 16
sc.render.bake.use_selected_to_active = True
sc.render.bake.cage_extrusion = 0.03
sc.render.bake.max_ray_distance = 0.06
sc.render.bake.margin = 8


def bake(kind, colorspace="Non-Color", float_buf=False):
    img = bpy.data.images.new(f"{name}_{kind.lower()}", size, size, alpha=False, float_buffer=float_buf)
    img.colorspace_settings.name = colorspace
    mat = body.data.materials[0]
    nt = mat.node_tree
    node = nt.nodes.new("ShaderNodeTexImage"); node.image = img
    nt.nodes.active = node
    for o in bpy.context.selected_objects:
        o.select_set(False)
    hi.select_set(True); body.select_set(True)
    bpy.context.view_layer.objects.active = body
    if kind == "NORMAL":
        sc.render.bake.normal_space = "TANGENT"
    bpy.ops.object.bake(type=kind)
    nt.nodes.remove(node)
    return img


normal_img = bake("NORMAL")
sc.cycles.samples = 24
ao_img = bake("AO")
print("BAKE", round(time.time() - t0), "s")

# ---- 2. pelle: colore base + occlusione + variazioni, normal map
ao = np.empty(size * size * 4, np.float32); ao_img.pixels.foreach_get(ao)
ao = ao.reshape(size, size, 4)[..., 0]
skin = np.asarray(mhbuild.srgb(cfg["colors"]["skin"]))
rng = np.random.default_rng(1)
noise = rng.normal(0, 1, (size // 8, size // 8))
noise = np.kron(noise, np.ones((8, 8)))[:size, :size]
fine = rng.normal(0, 1, (size, size))
var = 1 + 0.035 * noise + 0.02 * fine
cav = 0.55 + 0.45 * ao ** 1.4                        # i solchi muscolari si scuriscono
red = np.clip(1 - ao, 0, 1)[..., None] * np.array([0.10, -0.02, -0.03])
rgb = skin[None, None, :] * (var * cav)[..., None] + red * skin
skin_img = texpaint.to_image(f"{name}_skin_col", rgb[::-1] if False else rgb)

mat = bpy.data.materials.new(f"{name}_skin_game")
mat.use_nodes = True
nt = mat.node_tree
b = nt.nodes["Principled BSDF"]
tc = nt.nodes.new("ShaderNodeTexImage"); tc.image = skin_img
nt.links.new(tc.outputs["Color"], b.inputs["Base Color"])
tn = nt.nodes.new("ShaderNodeTexImage"); tn.image = normal_img
nm = nt.nodes.new("ShaderNodeNormalMap")
nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
b.inputs["Roughness"].default_value = 0.5
b.inputs["Subsurface Weight"].default_value = 0.1
normal_img.pack()
body.data.materials.clear(); body.data.materials.append(mat)
bpy.data.objects.remove(hi)

# ---- 3. leggerezza per il telefono: niente suddivisione sui pezzi
for o in bpy.context.scene.objects:
    if o.type == "MESH":
        for m in list(o.modifiers):
            if m.type == "SUBSURF":
                o.modifiers.remove(m)
arm.data.pose_position = "POSE"

# ---- 4. animazioni
table = anim.animate(arm, data)
print("ANIM", round(time.time() - t0), "s")

# ---- 5. esportazione
path = os.path.join(outdir, name + ".usdz")
bpy.ops.wm.usd_export(
    filepath=path, export_animation=True, export_armatures=True, only_deform_bones=True,
    export_materials=True, generate_preview_surface=True, export_textures_mode="NEW",
    export_uvmaps=True, export_normals=True, evaluation_mode="RENDER",
    convert_orientation=True, export_global_forward_selection="NEGATIVE_Z",
    export_global_up_selection="Y", export_lights=False, export_cameras=False,
    triangulate_meshes=True, usdz_downscale_size="2048")
json.dump(table, open(os.path.join(outdir, name + ".clips.json"), "w"), indent=2)
tris = sum(len(o.data.polygons) for o in bpy.context.scene.objects if o.type == "MESH")
print("EXPORT", path, os.path.getsize(path) // 1024, "KB, poligoni", tris, "tempo", round(time.time() - t0), "s")
