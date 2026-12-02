"""Rebuild the silent mascot loop with Blender (CPU) and ffmpeg.
Run from the repository root:
blender -b -P tools/render_mascot.py -- /path/to/frames
ffmpeg -framerate 20 -i /path/to/frames/frame-%04d.png -vf hqdn3d=2.5:2:3:2 -c:v libx264 -crf 20 -preset slow -pix_fmt yuv420p -movflags +faststart -an media/haku-wave.mp4
ffmpeg -i media/haku-wave.mp4 -frames:v 1 -c:v libwebp -quality 88 media/haku-still.webp
"""
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector

out = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
out.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

def material(name, rgb, roughness=.42):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*rgb, 1)
    mat.use_nodes = True
    shader = mat.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = (*rgb, 1)
    shader.inputs["Roughness"].default_value = roughness
    return mat

clay = material("Fired tangerine", (.85,.205,.054))
apricot = material("Apricot enamel", (.96,.41,.11))
ink = material("Deep olive", (.042,.059,.048))
cream = material("Rice paper", (.98,.89,.65))
gold = material("Marigold", (1,.61,.085))
ground = material("Warm paper", (.80,.69,.55), .83)

def pivot(name, loc=(0,0,0), parent=None):
    obj = bpy.data.objects.new(name, None)
    scene.collection.objects.link(obj)
    obj.parent = parent
    obj.location = loc
    return obj

root = pivot("Body")
def oval(name, loc, scale, mat, parent=root):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=40, ring_count=24)
    obj = bpy.context.object
    obj.name, obj.parent, obj.location, obj.scale = name, parent, loc, scale
    obj.data.materials.append(mat)
    for face in obj.data.polygons:
        face.use_smooth = True
    return obj

# A folded, scalloped shell with two swept-back petals at the crown.
oval("Shell", (0,0,1.26), (1.08,.70,.92), clay)
for side in (-1,1):
    petal = oval("Crown petal", (side*.48,.06,1.88), (.49,.48,.67), clay)
    petal.rotation_euler.y = side*.46
    oval("Earpiece", (side*1.01,0,1.31), (.18,.28,.26), apricot)
    oval("Boot", (side*.47,-.12,.23), (.35,.45,.22), ink)
oval("Face rim", (0,-.52,1.40), (.85,.29,.58), apricot)
oval("Face", (0,-.62,1.42), (.77,.24,.49), ink)
eyes = [oval("Eye", (side*.256,-.839,1.49), (.069,.025,.115), cream) for side in (-1,1)]
for x in (-.08,0,.08):
    oval("Speaker", (x,-.588,.78), (.019,.024,.026), ink)
arm = pivot("Waving arm", (1.01,-.03,.86), root)
oval("Raised mitten", (.16,-.03,.15), (.179,.213,.31), apricot, arm).rotation_euler.y=.6
oval("Resting mitten", (-1.02,-.025,.86), (.177,.208,.28), apricot).rotation_euler.y=-.30
oval("Antenna stem", (0,.09,2.42), (.045,.045,.27), ink)
oval("Beacon", (0,.09,2.68), (.16,.16,.16), gold)

bpy.ops.mesh.primitive_plane_add(size=200)
bpy.context.object.data.materials.append(ground)
scene.world = bpy.data.worlds.new("Daylight")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value=(.94,.86,.72,1)
scene.world.node_tree.nodes["Background"].inputs[1].default_value=.68
def aim(obj, target):
    obj.rotation_euler = (Vector(target)-obj.location).to_track_quat("-Z","Y").to_euler()
def light(name, loc, power, size):
    bpy.ops.object.light_add(type="AREA", location=loc)
    obj = bpy.context.object
    obj.name, obj.data.energy, obj.data.shape, obj.data.size = name,power,"DISK",size
    aim(obj,(0,0,1))
light("Large softbox", (-3.8,-4.5,6),400,4)
light("Rim", (3.2,2,5.4),280,3)
bpy.ops.object.camera_add(location=(2.4,-9.6,3.25))
cam=bpy.context.object
aim(cam,(0,0,1.35))
cam.data.type, cam.data.ortho_scale = "ORTHO", 4.6
scene.camera=cam
scene.render.engine="CYCLES"
scene.cycles.samples=26
scene.cycles.use_denoising=False
scene.cycles.device="CPU"
scene.render.threads_mode="FIXED"
scene.render.threads=4
scene.render.resolution_x,scene.render.resolution_y=448,368
scene.render.resolution_percentage=100
scene.render.film_transparent=False
scene.view_settings.view_transform="AgX"
scene.render.image_settings.file_format="PNG"
scene.render.fps=20
scene.frame_start,scene.frame_end=1,80
for frame in range(1,82):
    phase=2*math.pi*(frame-1)/80
    root.location.z=.035*(1-math.cos(phase))
    root.rotation_euler.z=.23*math.sin(phase)
    root.rotation_euler.y=.055*math.sin(phase+.5)
    arm.rotation_euler.y=.22+.37*math.sin(2*phase-.5)
    for path in ["location","rotation_euler"]:
        root.keyframe_insert(data_path=path,frame=frame)
    arm.keyframe_insert(data_path="rotation_euler", frame=frame)
    for eye in eyes:
        eye.scale.z=.115*(1-.9*max(0,math.cos(phase-2.4))**100)
        eye.keyframe_insert(data_path="scale",frame=frame)
scene.render.filepath=str(out/"frame-")
bpy.ops.render.render(animation=True)
