"""Optional art bake: blender -b -P tools/render_pedal.py [-- --draft] [-- --desk] [-- --dry]
(Blender 5.x), after python tools/face_paint.py and python tools/desk_wood.py.

The normal MPC build uses this script's checked-in results in tools/chassis/: pedal.png (the plate, 1280 x 628, RGBA
on a transparent film with the pedal's own shadow), desk.png (--desk: the butcher-block desk alone under the same lights),
anchors.json (where every live control sits on the screen) and the toggle patches (tog_<name>_<0|1>.png: each mini
toggle down and up). All geometry, materials and lighting are original. Positions are in inches (face_geom.py).
Same route as Junkz 0.2.0 (handbook references/pedal-3d-process.md).
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import face_geom as G  # noqa: E402

DRAFT = "--draft" in sys.argv
DESK = "--desk" in sys.argv          # the desk alone (desk.png)
DRY = "--dry" in sys.argv            # print the framing, render nothing
OUT = TOOLS / "chassis"
OUT.mkdir(exist_ok=True)
SW, SH = 1280, 628
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = 24 if DRAFT else 220
scene.cycles.use_denoising = True
prefs = bpy.context.preferences.addons["cycles"].preferences
for backend in ("OPTIX", "CUDA", "HIP", "METAL"):
    try:
        prefs.compute_device_type = backend
        prefs.refresh_devices()
        if any(dev.type == backend for dev in prefs.devices):
            for dev in prefs.devices:
                dev.use = dev.type == backend
            scene.cycles.device = "GPU"
            break
    except (TypeError, RuntimeError):
        continue
scene.render.resolution_x, scene.render.resolution_y = SW, SH
scene.render.resolution_percentage = 100
scene.render.film_transparent = not DESK
scene.render.image_settings.color_mode = "RGB" if DESK else "RGBA"
scene.world = bpy.data.worlds.new("Dim studio")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.17, 0.17, 0.18, 1)
scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.30
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"


def material(name, color, metal=0.0, rough=0.4, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    if coat:
        p.inputs["Coat Weight"].default_value = coat
        p.inputs["Coat Roughness"].default_value = 0.08
    return m


def srgb(c):
    return tuple(((v / 255.0) / 12.92) if v / 255.0 <= 0.04045 else (((v / 255.0) + 0.055) / 1.055) ** 2.4 for v in c)


ALU = srgb((192, 194, 196))
chrome = material("Chrome", (0.86, 0.86, 0.86), 1.0, 0.08)
nickel = material("Satin nickel", (0.62, 0.62, 0.61), 1.0, 0.30)
black = material("Satin black knob", (0.012, 0.012, 0.013), 0.0, 0.32, 0.25)
screwm = material("Black oxide screw", (0.05, 0.05, 0.055), 0.8, 0.35)
rubber = material("Black plastic", (0.012, 0.012, 0.012), 0.0, 0.5)
led_red = material("LED lens", srgb((120, 8, 10)), 0.0, 0.10, 0.9)

# the top: the print on brushed aluminium. Bare metal is metallic, the black ink is not; the walls are plain metal.
alu = material("Brushed aluminium", ALU, 1.0, 0.34)
nt = alu.node_tree
bsdf = nt.nodes["Principled BSDF"]
bsdf.inputs["Anisotropic"].default_value = 0.35
tc = nt.nodes.new("ShaderNodeTexCoord")
mp = nt.nodes.new("ShaderNodeMapping")
mp.inputs["Location"].default_value = (0.5, 0.5, 0)
mp.inputs["Scale"].default_value = (1.0 / G.PED_W, 1.0 / G.PED_L, 1)
tex = nt.nodes.new("ShaderNodeTexImage")
tex.image = bpy.data.images.load(str(OUT / "face.png"))
tex.extension = "EXTEND"
tex.interpolation = "Cubic"
geo = nt.nodes.new("ShaderNodeNewGeometry")
sep = nt.nodes.new("ShaderNodeSeparateXYZ")
top = nt.nodes.new("ShaderNodeMapRange")
top.inputs["From Min"].default_value = 0.55
top.inputs["From Max"].default_value = 0.90
mixc = nt.nodes.new("ShaderNodeMix")
mixc.data_type = "RGBA"
mixc.inputs["A"].default_value = (*ALU, 1)
bw = nt.nodes.new("ShaderNodeRGBToBW")
inkm = nt.nodes.new("ShaderNodeMapRange")           # luminance -> 1 on the ink, 0 on the metal
inkm.inputs["From Min"].default_value = 0.10
inkm.inputs["From Max"].default_value = 0.04
mul = nt.nodes.new("ShaderNodeMath")
mul.operation = "MULTIPLY"
metal = nt.nodes.new("ShaderNodeMath")
metal.operation = "SUBTRACT"
metal.inputs[0].default_value = 1.0
rough = nt.nodes.new("ShaderNodeMapRange")
rough.inputs["To Min"].default_value = 0.34
rough.inputs["To Max"].default_value = 0.78
nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
nt.links.new(geo.outputs["Normal"], sep.inputs["Vector"])
nt.links.new(sep.outputs["Z"], top.inputs["Value"])
nt.links.new(top.outputs["Result"], mixc.inputs["Factor"])
nt.links.new(tex.outputs["Color"], mixc.inputs["B"])
nt.links.new(mixc.outputs["Result"], bsdf.inputs["Base Color"])
nt.links.new(tex.outputs["Color"], bw.inputs["Color"])
nt.links.new(bw.outputs["Val"], inkm.inputs["Value"])
nt.links.new(inkm.outputs["Result"], mul.inputs[0])
nt.links.new(top.outputs["Result"], mul.inputs[1])
nt.links.new(mul.outputs["Value"], metal.inputs[1])
nt.links.new(metal.outputs["Value"], bsdf.inputs["Metallic"])
nt.links.new(mul.outputs["Value"], rough.inputs["Value"])
nt.links.new(rough.outputs["Result"], bsdf.inputs["Roughness"])
spec = nt.nodes.new("ShaderNodeMapRange")            # the ink: little sheen, so it reads black, not grey
spec.inputs["To Min"].default_value = 0.5
spec.inputs["To Max"].default_value = 0.12
nt.links.new(mul.outputs["Value"], spec.inputs["Value"])
nt.links.new(spec.outputs["Result"], bsdf.inputs["Specular IOR Level"])


def finish(obj, name, mat, bevel=0.0, segments=4):
    obj.name = name
    obj.data.materials.append(mat)
    if bevel:
        mod = obj.modifiers.new("Rolled edge", "BEVEL")
        mod.width = bevel
        mod.segments = segments
        normal = obj.modifiers.new("Machined normals", "WEIGHTED_NORMAL")
        normal.keep_sharp = True
    return obj


def box(name, loc, dims, mat, bevel=0.035, segments=4):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.dimensions = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(o, name, mat, bevel, segments)


def cyl(name, loc, r, h, mat, rot=(0, 0, 0), bevel=0.012, n=96):
    bpy.ops.mesh.primitive_cylinder_add(vertices=n, radius=r, depth=h, location=loc, rotation=rot)
    o = bpy.context.object
    for f in o.data.polygons:
        f.use_smooth = len(f.vertices) == 4
    return finish(o, name, mat, bevel)


def lathe(name, x, y, z0, profile, mat, knurl=0, depth=0.0, seg=240):
    """A turned part from (z, r, knurl weight) rings; knurl > 0 cuts that many fine ribs where the weight is 1."""
    bm = bmesh.new()
    loops = []
    for zf, rf, kw in profile:
        loop = []
        for i in range(seg):
            a = i * math.tau / seg
            rib = 1.0 - depth * kw * (0.5 - 0.5 * math.cos(knurl * a)) if knurl else 1.0
            r = rf * rib
            loop.append(bm.verts.new((r * math.cos(a), r * math.sin(a), zf)))
        loops.append(loop)
    for la, lb in zip(loops, loops[1:]):
        for i in range(seg):
            j = (i + 1) % seg
            bm.faces.new((la[i], la[j], lb[j], lb[i]))
    cap = bm.verts.new((0, 0, profile[-1][0]))
    for i in range(seg):
        bm.faces.new((loops[-1][i], loops[-1][(i + 1) % seg], cap))
    bm.faces.new(list(reversed(loops[0])))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for f in me.polygons:
        f.use_smooth = True
    o = bpy.data.objects.new(name, me)
    o.location = (x, y, z0)
    scene.collection.objects.link(o)
    me.materials.append(mat)
    return o


def knob_profile(R, h):
    """The pedal's knob: a knurled skirt, a short plain shoulder, a gently chamfered flat top."""
    return [(0.00, 0.97 * R, 1.0), (0.02 * h, R, 1.0), (0.72 * h, R, 1.0), (0.78 * h, 0.985 * R, 0.4), (0.90 * h, 0.95 * R, 0.0),
            (0.96 * h, 0.90 * R, 0.0), (0.99 * h, 0.84 * R, 0.0), (h, 0.78 * R, 0.0), (h, 0.0001, 0.0)]


H = G.PED_H
# the desk: an oiled butcher-block top (tools/desk_wood.py draws the colour and the relief, 192 px per inch).
# Under the pedal it is the shadow catcher, so the plate carries the pedal's real shadow and the wood's warm bounce;
# with --desk it is rendered by itself, as the page background.
TABLE_W, TABLE_H, TABLE_CX = 18.0, 10.0, 4.0
wood = bpy.data.materials.new("Butcher block")
wood.use_nodes = True
wn = wood.node_tree
wb = wn.nodes["Principled BSDF"]
wtc = wn.nodes.new("ShaderNodeTexCoord")
wmp = wn.nodes.new("ShaderNodeMapping")
wmp.inputs["Location"].default_value = (0.5 - TABLE_CX / TABLE_W, 0.5, 0)
wmp.inputs["Scale"].default_value = (1.0 / TABLE_W, 1.0 / TABLE_H, 1)
wcol = wn.nodes.new("ShaderNodeTexImage")
wcol.image = bpy.data.images.load(str(OUT / "desk_albedo.png"))
wcol.interpolation = "Cubic"
whgt = wn.nodes.new("ShaderNodeTexImage")
whgt.image = bpy.data.images.load(str(OUT / "desk_height.png"))
whgt.image.colorspace_settings.name = "Non-Color"
wbump = wn.nodes.new("ShaderNodeBump")
wbump.inputs["Strength"].default_value = 0.22
wbump.inputs["Distance"].default_value = 0.012
wrough = wn.nodes.new("ShaderNodeMapRange")       # pores and seams stay matt, the sanded wood takes the oil
wrough.inputs["To Min"].default_value = 0.68
wrough.inputs["To Max"].default_value = 0.50
wn.links.new(wtc.outputs["Object"], wmp.inputs["Vector"])
wn.links.new(wmp.outputs["Vector"], wcol.inputs["Vector"])
wn.links.new(wmp.outputs["Vector"], whgt.inputs["Vector"])
wn.links.new(wcol.outputs["Color"], wb.inputs["Base Color"])
wn.links.new(whgt.outputs["Color"], wbump.inputs["Height"])
wn.links.new(wbump.outputs["Normal"], wb.inputs["Normal"])
wn.links.new(whgt.outputs["Color"], wrough.inputs["Value"])
wn.links.new(wrough.outputs["Result"], wb.inputs["Roughness"])
wb.inputs["Coat Weight"].default_value = 0.10
wb.inputs["Coat Roughness"].default_value = 0.34

H = G.PED_H
bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 0, 0))
catcher = bpy.context.object
catcher.name = "Desk"
catcher.data.materials.append(wood)
catcher.is_shadow_catcher = not DESK
box("Die-cast box", (0, 0, H / 2), (G.PED_W, G.PED_L, H), alu, 0.10, 12)
box("Base plate", (0, 0, 0.012), (G.PED_W - 0.03, G.PED_L - 0.03, 0.05), rubber, 0.01)

anchors = {"knobs": {}}
U = G.UNIT


def knob_anchor(name, x, y, z, r):
    anchors["knobs"][name] = dict(c=(x, y, z), ex=(x + r, y, z), ey=(x, y + r, z), ez=(x, y, z - r))


# RANGE: GAIN is the outer ring (low, wide), ONSET the cap that stands out of it
R = G.KNOB_R * U
RI = G.INNER_R * U
x, y = G.model_xy(*G.RANGE)
cyl("Pot nut", (x, y, H + 0.012), R * 0.70, 0.024, nickel, bevel=0.004, n=6)
HR = 0.17
ring = [(0.0, 0.97 * R, 1.0), (0.02, R, 1.0), (0.80 * HR, R, 1.0), (0.92 * HR, 0.96 * R, 0.0), (HR, 0.90 * R, 0.0), (HR, RI * 1.02, 0.0),
        (HR - 0.01, RI * 1.0, 0.0)]
lathe("GAIN ring", x, y, H + 0.03, ring, black, knurl=56, depth=0.035)
HI = 0.44
lathe("ONSET cap", x, y, H + 0.03, knob_profile(RI, HI), black, knurl=40, depth=0.05)
knob_anchor("Gain", x, y, H + 0.03 + HR, R)
knob_anchor("Onset", x, y, H + 0.03 + HI, RI)

# TYPE
x, y = G.model_xy(*G.TYPE)
cyl("Pot nut", (x, y, H + 0.012), R * 0.70, 0.024, nickel, bevel=0.004, n=6)
HT = 0.40
lathe("TYPE knob", x, y, H + 0.03, knob_profile(R, HT), black, knurl=56, depth=0.035)
knob_anchor("Type", x, y, H + 0.03 + HT, R)

# footswitch: washer, hex nut, threaded bushing, the plunger
fx, fy = G.model_xy(*G.FS)
cyl("Switch washer", (fx, fy, H + 0.010), 0.38, 0.020, nickel, bevel=0.004)
o = cyl("Switch nut", (fx, fy, H + 0.062), 0.355, 0.084, chrome, bevel=0.015, n=6)
o.rotation_euler = (0, 0, math.radians(21))
cyl("Switch bushing", (fx, fy, H + 0.15), 0.265, 0.12, chrome, bevel=0.013)
cyl("Switch plunger", (fx, fy, H + 0.29), 0.215, 0.22, chrome, bevel=0.044)

# the mini toggles' nuts and bushings (their bats are rendered per position below)
TOG = {}
for name, (u, v) in G.TOGGLES.items():
    tx, ty = G.model_xy(u, v)
    TOG[name] = (tx, ty)
    cyl("Toggle washer", (tx, ty, H + 0.006), 0.135, 0.012, nickel, bevel=0.003)
    cyl("Toggle nut", (tx, ty, H + 0.030), 0.118, 0.040, chrome, bevel=0.008, n=6)
    cyl("Toggle bushing", (tx, ty, H + 0.078), 0.074, 0.060, chrome, bevel=0.010)
    cyl("Toggle well", (tx, ty, H + 0.109), 0.046, 0.006, rubber, bevel=0)

# the feedback LEDs: red lenses in the ink
for (u, v) in G.LEDS:
    lx, ly = G.model_xy(u, v)
    cyl("LED", (lx, ly, H + 0.010), G.LED_R * U, 0.028, led_red, bevel=0.012, n=48)

# corner screws: black oxide pan heads with a cross
for (u, v) in G.SCREWS:
    sx, sy = G.model_xy(u, v)
    cyl("Screw", (sx, sy, H + 0.018), 0.085, 0.036, screwm, bevel=0.016, n=48)
    for rot in (0, math.pi / 2):
        b = box("Screw slot", (sx, sy, H + 0.036), (0.11, 0.022, 0.02), rubber, 0.002)
        b.rotation_euler = (0, 0, rot + 0.5)

# jacks on both sides
jx, jy = G.model_xy(0, G.JACK_V)
for side in (-1, 1):
    px = side * G.PED_W / 2
    rot = (0, math.pi / 2, 0)
    cyl("Jack washer", (px + side * 0.008, jy, 0.62), 0.255, 0.016, rubber, rot, bevel=0.004)
    cyl("Jack nut", (px + side * 0.045, jy, 0.62), 0.225, 0.055, nickel, rot, bevel=0.012, n=6)
    cyl("Jack sleeve", (px + side * 0.105, jy, 0.62), 0.160, 0.075, nickel, rot, bevel=0.012)
    cyl("Jack bore", (px + side * 0.144, jy, 0.62), 0.105, 0.004, rubber, rot, bevel=0)


def area(name, loc, power, color, size, height, aim=(0, 0, 1.0)):
    bpy.ops.object.light_add(type="AREA", location=loc)
    ob = bpy.context.object
    ob.name = name
    ob.rotation_euler = (Vector(aim) - ob.location).to_track_quat("-Z", "Y").to_euler()
    ob.data.energy = power
    ob.data.color = color
    ob.data.shape = "RECTANGLE"
    ob.data.size = size
    ob.data.size_y = height


area("Key softbox", (-6.5, 2.5, 10), 1300, (1.0, 0.97, 0.93), 7, 5)
area("Front fill", (1.5, -9, 6), 380, (1.0, 0.98, 0.96), 8, 3)
area("Right edge", (8, 1, 5), 480, (0.82, 0.90, 1.0), 4, 6)
area("Back strip", (0, 9, 6), 420, (1.0, 0.92, 0.82), 9, 1.2)
# the big soft reflector the top mirrors toward the camera: it is what makes the aluminium read bright
area("Overhead reflector", (0, 7.0, 19.0), 900, (1.0, 1.0, 1.0), 16, 12, aim=(0, 0, 0))

# camera: in front of and above the pedal, the pedal framed on the left of the screen. Less tilt than Junkz: the
# TYPE and RANGE print sits above the knobs and a standing knob hides what is behind it.
TILT = math.radians(15)
DIST = 22.1                           # the pedal at 95 %, wood round it (0.2.1)
target = Vector((0, -0.02, H * 0.60))
bpy.ops.object.camera_add(location=target + Vector((0, -math.sin(TILT) * DIST, math.cos(TILT) * DIST)))
cam = bpy.context.object
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.type = "PERSP"
cam.data.lens = 70
cam.data.shift_x = 0.3495
cam.data.shift_y = 0.0
scene.camera = cam
bpy.context.view_layer.update()


def pixel(pos):
    v = world_to_camera_view(scene, cam, Vector(pos))
    return [round(SW * v.x, 2), round(SH * (1 - v.y), 2)]


layout = {"knobs": {k: {n: pixel(p) for n, p in d.items()} for k, d in anchors["knobs"].items()}}
layout["leds"] = [pixel((*G.model_xy(u, v), H + 0.03)) for (u, v) in G.LEDS]
layout["led_r"] = round(pixel((G.model_xy(*G.LEDS[0])[0] + G.LED_R * U, G.model_xy(*G.LEDS[0])[1], H))[0] - layout["leds"][0][0], 2)
layout["footswitch"] = dict(c=pixel((fx, fy, H + 0.25)), top=pixel((fx, fy + 0.38, H + 0.40)), bottom=pixel((fx, fy - 0.39, H)),
                            left=pixel((fx - 0.42, fy, H + 0.1)), right=pixel((fx + 0.42, fy, H + 0.1)))
corners = [pixel((sx * G.PED_W / 2, sy * G.PED_L / 2, z)) for sx in (-1, 1) for sy in (-1, 1) for z in (0, H)]
layout["box"] = [min(c[0] for c in corners), min(c[1] for c in corners), max(c[0] for c in corners), max(c[1] for c in corners)]
PATCH = (58, 76)
layout["toggles"] = {}
for name, (tx, ty) in TOG.items():
    c = pixel((tx, ty, H + 0.16))
    gx, gy = round(c[0]), round(c[1])
    layout["toggles"][name] = dict(c=c, patch=[gx - PATCH[0] // 2, gy - PATCH[1] // 2, PATCH[0], PATCH[1]])
print("BOX", layout["box"])
if DRY:
    sys.exit(0)
if DESK:
    for ob in scene.objects:
        if ob.type == "MESH" and ob is not catcher:
            ob.hide_render = True
    scene.render.filepath = str(OUT / ("desk_draft.png" if DRAFT else "desk.png"))
    bpy.ops.render.render(write_still=True)
    sys.exit(0)
(OUT / "anchors.json").write_text(json.dumps(layout, indent=1) + "\n")
scene.render.filepath = str(OUT / ("pedal_draft.png" if DRAFT else "pedal.png"))
bpy.ops.render.render(write_still=True)


def bat(tx, ty, ang):
    """The toggle's bat, leaning toward the top of the pedal (ang > 0, ON) or toward the player (ang < 0)."""
    pivot = Vector((tx, ty, H + 0.090))
    d = Vector((0, math.sin(ang), math.cos(ang)))
    rot = (-ang, 0, 0)
    a = cyl("Toggle bat", pivot + 0.14 * d, 0.032, 0.28, chrome, rot, 0.028, 48)
    b = cyl("Toggle bat root", pivot + 0.01 * d, 0.046, 0.05, chrome, rot, 0.018, 48)
    return a, b


if DRAFT:
    objs = [o for name, (tx, ty) in TOG.items() for o in bat(tx, ty, 0.42)]
    scene.render.filepath = str(OUT / "pedal_draft_bats.png")
    bpy.ops.render.render(write_still=True)
else:
    # each toggle in each position, as a patch of whole screen pixels that lines up with the plate
    scene.render.use_border = True
    scene.render.use_crop_to_border = True
    for name, (tx, ty) in TOG.items():
        x0, y0, pw, ph = layout["toggles"][name]["patch"]
        scene.render.border_min_x = (x0 + 0.01) / SW
        scene.render.border_max_x = (x0 + pw + 0.01) / SW
        scene.render.border_min_y = (SH - y0 - ph + 0.01) / SH
        scene.render.border_max_y = (SH - y0 + 0.01) / SH
        for pos, ang in enumerate((-0.42, 0.42)):
            objs = bat(tx, ty, ang)
            scene.render.filepath = str(OUT / ("tog_%s_%d.png" % (name.lower(), pos)))
            bpy.ops.render.render(write_still=True)
            for o in objs:
                bpy.data.objects.remove(o, do_unlink=True)
