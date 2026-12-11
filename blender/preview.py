"""Render di anteprima di un lottatore: blender python preview.py -- config.json out.png [posa]"""
import bpy, sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mhbuild
from mathutils import Vector
args = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
arm, data = mhbuild.build(args[0])
if len(args) > 2:
    import poses; poses.apply_static(arm, args[2])
h = arm["height"]
sc = bpy.context.scene
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.lens = 50; cam.location = (h * 0.9, -h * 2.6, h * 0.55)
tgt = bpy.data.objects.new("t", None); sc.collection.objects.link(tgt); tgt.location = (0, 0, h * 0.5)
c = cam.constraints.new("TRACK_TO"); c.target = tgt
sc.camera = cam
def light(loc, e, s, col=(1, 1, 1)):
    l = bpy.data.objects.new("l", bpy.data.lights.new("l", "AREA")); l.data.energy = e; l.data.size = s
    l.data.color = col; l.location = loc; sc.collection.objects.link(l)
    k = l.constraints.new("TRACK_TO"); k.target = tgt
light((-3, -4, 4), 900, 3, (1, .95, .9)); light((4, -1, 3), 600, 2, (.8, .85, 1)); light((0, 4, 4), 900, 2)
floor = bpy.data.objects.new("floor", bpy.data.meshes.new("floor")); sc.collection.objects.link(floor)
import bmesh; bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=10); bm.to_mesh(floor.data)
floor.data.materials.append(mhbuild.material("floor", (0.03, 0.03, 0.035), rough=0.8))
sc.world = bpy.data.worlds.new("w"); sc.world.color = (0.02, 0.02, 0.025)
sc.render.engine = "CYCLES"; sc.cycles.samples = 48; sc.cycles.use_denoising = True
sc.render.resolution_x = 800; sc.render.resolution_y = 1000
sc.view_settings.view_transform = "AgX"
sc.render.filepath = args[1]; bpy.ops.render.render(write_still=True)
