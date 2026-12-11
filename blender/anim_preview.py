"""Foglio delle pose chiave: blender python anim_preview.py -- config.json out.png"""
import bpy, sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mhbuild, anim
args = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
arm, data = mhbuild.build(args[0])
for o in bpy.context.scene.objects:
    if o.type == "MESH":
        for m in list(o.modifiers):
            if m.type == "SUBSURF": o.modifiers.remove(m)
table = anim.animate(arm, data)["clips"]
sc = bpy.context.scene
H = arm["height"]
tgt = bpy.data.objects.new("t", None); sc.collection.objects.link(tgt); tgt.location = (0, -0.25, H * 0.5)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.location = (4.2, -1.6, H * 0.6); cam.data.lens = 50
cam.constraints.new("TRACK_TO").target = tgt; sc.camera = cam
for loc, e in (((3, -3, 4), 900), ((-3, 2, 3), 500)):
    l = bpy.data.objects.new("l", bpy.data.lights.new("l", "AREA")); l.data.energy = e; l.data.size = 3
    l.location = loc; sc.collection.objects.link(l); l.constraints.new("TRACK_TO").target = tgt
sc.world = bpy.data.worlds.new("w"); sc.world.color = (0.05, 0.05, 0.06)
sc.render.engine = "CYCLES"; sc.cycles.samples = 12; sc.cycles.use_denoising = True
sc.render.resolution_x, sc.render.resolution_y = 360, 480
sc.view_settings.view_transform = "AgX"
shots = [("idle", 0), ("walk_fwd", 6), ("guard", 0), ("punch", 7), ("kick", 10), ("hit", 3), ("ko", 20), ("win", 0)]
outs = []
for clip, off in shots:
    sc.frame_set(table[clip]["start"] + off)
    p = f"/tmp/claude-0/s/879997390190/scratchpad/pose_{clip}.png"
    sc.render.filepath = p; bpy.ops.render.render(write_still=True); outs.append(p)
print("POSES", ";".join(outs))
