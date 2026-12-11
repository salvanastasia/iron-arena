"""Render ravvicinati della scultura: blender python sculpt_preview.py -- config.json outdir"""
import bpy, sys, os, math, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mhbuild, sculpt
from mathutils import Vector
args = sys.argv[sys.argv.index("--") + 1:]
cfg, outdir = args[0], args[1]
bpy.ops.wm.read_factory_settings(use_empty=True)
arm, data = mhbuild.build(cfg)
body = bpy.data.objects[arm["fighter"] + "_body"]
t = time.time()
import json
sc_cfg = json.load(open(cfg)).get("sculpt", {})
hi = sculpt.sculpt_body(body, data, arm, **sc_cfg)
print("SCULPT", round(time.time() - t, 1), "s, verts", len(hi.data.vertices), "max", hi["disp_max"])
hi.parent = arm; hi.matrix_parent_inverse = arm.matrix_world.inverted()
body.hide_render = True
H = arm["height"]; sc = bpy.context.scene
tgt = bpy.data.objects.new("t", None); sc.collection.objects.link(tgt)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.constraints.new("TRACK_TO").target = tgt; sc.camera = cam
def light(loc, e, s, col=(1, 1, 1)):
    l = bpy.data.objects.new("l", bpy.data.lights.new("l", "AREA")); l.data.energy = e; l.data.size = s
    l.data.color = col; l.location = loc; sc.collection.objects.link(l)
    l.constraints.new("TRACK_TO").target = tgt
light((-1.6, -1.0, H + 1.2), 520, 0.6, (1, .93, .86))   # key radente dall'alto
light((1.8, -0.6, H * 0.8), 60, 1.0, (.75, .82, 1))
light((0.3, 2.2, H + 0.5), 380, 1.0)
sc.world = bpy.data.worlds.new("w"); sc.world.color = (0.015, 0.015, 0.018)
sc.render.engine = "CYCLES"; sc.cycles.samples = 40; sc.cycles.use_denoising = True
sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast"
shots = {
  "torso": ((0.25, -1.25, 1.45), (0, 0, 1.32), 900, 1000, 50),
  "arm":   ((0.75, -0.95, 1.45), (0.36, 0, 1.32), 900, 900, 50),
  "back":  ((-0.25, 1.3, 1.45), (0, 0, 1.30), 900, 1000, 50),
  "legs":  ((0.4, -1.6, 0.6), (0, 0, 0.55), 900, 1000, 50),
  "full":  ((1.4, -4.2, 1.2), (0, 0, 0.98), 900, 1300, 50),
  "head":  ((0.25, -0.75, 1.80), (0, -0.03, 1.74), 900, 900, 60),
  "hand":  ((0.80, -0.62, 1.32), (0.55, -0.22, 1.13), 900, 900, 60),
}
only = os.environ.get("SHOTS")
if only:
    shots = {k: v for k, v in shots.items() if k in only.split(",")}
for name, (loc, look, rx, ry, lens) in shots.items():
    cam.location = loc; tgt.location = look; cam.data.lens = lens
    sc.render.resolution_x = rx; sc.render.resolution_y = ry
    sc.render.filepath = os.path.join(outdir, f"{arm['fighter']}_{name}.png")
    bpy.ops.render.render(write_still=True)
