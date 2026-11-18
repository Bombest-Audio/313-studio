# Builds the 313 Box front (3D-printed face plate + real parts) in Blender and renders it in layers.
#   blender -b -P box3d.py -- <what> <out.png>      what = base | pad | key | shoulder | knob
# Units: 1 Blender unit = 1 mm. World X/Y are the PCB's own frame (Y up, so the board is at negative Y).
import bpy, bmesh, sys, math
from mathutils import Vector

WHAT, OUT = sys.argv[-2], sys.argv[-1]
FONT = "/System/Library/Fonts/Supplemental/DIN Condensed Bold.ttf"

PLATE_TOP = 3.0
WALL = 1.8                     # how far the face plate reaches past the PCB edge

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def srgb(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4) for v in c]
    return (*lin, 1)


def material(name, hexcolor, rough=0.5, metal=0.0, bump=0.0, emit=None, emit_strength=0.0, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    n = m.node_tree.nodes
    b = n['Principled BSDF']
    b.inputs['Base Color'].default_value = srgb(hexcolor)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    if coat:
        b.inputs['Coat Weight'].default_value = coat
    if emit:
        b.inputs['Emission Color'].default_value = srgb(emit)
        b.inputs['Emission Strength'].default_value = emit_strength
    if bump:
        noise = n.new('ShaderNodeTexNoise'); noise.inputs['Scale'].default_value = 900; noise.inputs['Detail'].default_value = 6
        bm = n.new('ShaderNodeBump'); bm.inputs['Strength'].default_value = bump; bm.inputs['Distance'].default_value = 0.02
        m.node_tree.links.new(noise.outputs['Fac'], bm.inputs['Height'])
        m.node_tree.links.new(bm.outputs['Normal'], b.inputs['Normal'])
    return m


MAT = {
    'plate': material('plate', '#34445d', rough=0.62, bump=0.5),
    'cream': material('cream', '#ece2cc', rough=0.52, bump=0.35),
    'knob': material('knob', '#1b1e24', rough=0.42, bump=0.15),
    'amber': material('amber', '#f2a93b', rough=0.4, emit='#f2a93b', emit_strength=0.25),
    'bezel': material('bezel', '#0b0c0f', rough=0.35),
    'glass': material('glass', '#030406', rough=0.06, coat=1.0),
    'smoke': material('smoke', '#0c0e13', rough=0.08, coat=1.0),
    'pcb': material('pcb', '#0e3a28', rough=0.45),
    'gold': material('gold', '#c9a24a', rough=0.3, metal=1.0),
    'steel': material('steel', '#b9bec6', rough=0.3, metal=1.0),
    'led': material('led', '#ff3b2f', rough=0.15, emit='#ff2a1a', emit_strength=3.0),
    'print': material('print', '#dfe5ec', rough=0.7),
}


def activate(o):
    bpy.ops.object.select_all(action='DESELECT')
    bpy.context.view_layer.objects.active = o
    o.select_set(True)


def apply_all(o):
    activate(o)
    for mod in list(o.modifiers):
        bpy.ops.object.modifier_apply(modifier=mod.name)


def shade_smooth(o):
    activate(o)
    bpy.ops.object.shade_smooth()


def rbox(name, w, h, d, loc, radius, mat, seg=4):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.active_object
    o.name = name
    o.scale = (w, h, d)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    bv = o.modifiers.new('bv', 'BEVEL')
    bv.width = radius; bv.segments = seg; bv.limit_method = 'ANGLE'
    apply_all(o)
    shade_smooth(o)
    o.data.materials.append(MAT[mat])
    return o


def cyl(name, r, d, loc, mat, verts=96, bevel=0.0):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=d, location=loc)
    o = bpy.context.active_object
    o.name = name
    if bevel:
        bv = o.modifiers.new('bv', 'BEVEL'); bv.width = bevel; bv.segments = 4; bv.limit_method = 'ANGLE'
        apply_all(o)
    shade_smooth(o)
    o.data.materials.append(MAT[mat])
    return o


def bezier(p0, p1, p2, p3, n=40):
    pts = []
    for i in range(1, n + 1):
        t = i / n
        u = 1 - t
        pts.append((u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]))
    return pts


def quad(p0, p1, p2, n=20):
    return bezier(p0, ((p0[0] + 2 * p1[0]) / 3, (p0[1] + 2 * p1[1]) / 3), ((p2[0] + 2 * p1[0]) / 3, (p2[1] + 2 * p1[1]) / 3), p2, n)


def outline_points():
    """The PCB outline in board mm (X right, Y down from the top-left corner), measured from the P5 model render."""
    pts = [(9, 0), (121, 0)]
    pts += quad((121, 0), (130, 0), (130, 9))
    pts += [(130, 91)]
    pts += bezier((130, 91), (130, 101), (123, 107.7), (113, 107.7))
    pts += bezier((113, 107.7), (100, 107.7), (90.6, 98), (90.6, 85.8))
    pts += [(39.4, 85.8)]
    pts += bezier((39.4, 85.8), (39.4, 98), (30, 107.7), (17, 107.7))
    pts += bezier((17, 107.7), (7, 107.7), (0, 101), (0, 91))
    pts += [(0, 9)]
    pts += quad((0, 9), (0, 0), (9, 0))
    return pts


def world(x, y):
    """Board mm -> world mm."""
    return (x + 50, -(y + 50))


def make_plate():
    pts = [world(*p) for p in outline_points()]
    curve = bpy.data.curves.new('outline', 'CURVE')
    curve.dimensions = '2D'
    sp = curve.splines.new('POLY')
    sp.points.add(len(pts) - 1)
    for p, (x, y) in zip(sp.points, pts):
        p.co = (x, y, 0, 1)
    sp.use_cyclic_u = True
    curve.fill_mode = 'BOTH'
    curve.extrude = PLATE_TOP / 2
    curve.offset = -WALL             # a negative offset grows the outline (curve normals point inward)
    o = bpy.data.objects.new('plate', curve)
    scene.collection.objects.link(o)
    activate(o)
    bpy.ops.object.convert(target='MESH')
    o = bpy.context.active_object
    o.location.z = PLATE_TOP / 2
    bpy.ops.object.transform_apply(location=True)
    return o


PADS = [(100 + (n % 4) * 10, -105 - (n // 4) * 8) for n in range(16)]
FACE = {'SOUND': (84, -90), 'PATTERN': (84, -102), 'TEMPO': (84, -114), 'STEP': (146, -90), 'MUTE': (146, -102), 'PLAY': (146, -114)}
SHOULDER = {'SHIFT': (71, -53.4), 'LIVE': (159.2, -53.4)}
KNOBS = {'TONE': (66, -65.7), 'DECAY': (83, -65.7), 'FX': (147, -65.7)}
OLED_MODULE = ((114.9, -70.4), 39.0, 37.2)
OLED_GLASS = ((115.0, -68.4), 29.2, 14.6)
SENSE = ((165, -63.5), 12, 7)
LED = (165, -76)
MIC_BOARD = ((169, -89), 13)


def text(label, loc, size, align='CENTER'):
    c = bpy.data.curves.new('t', 'FONT')
    c.body = label
    c.font = bpy.data.fonts.load(FONT)
    c.size = size
    c.align_x = align
    c.align_y = 'CENTER'
    c.extrude = 0.02
    o = bpy.data.objects.new('t', c)
    o.location = (loc[0], loc[1], PLATE_TOP + 0.02)
    o.data.materials.append(MAT['print'])
    scene.collection.objects.link(o)
    return o


def knob(loc):
    pts = []
    n = 72
    for i in range(n):
        a = 2 * math.pi * i / n
        r = 7.5 if i % 2 == 0 else 7.2
        pts.append((r * math.cos(a), r * math.sin(a)))
    me = bpy.data.meshes.new('skirt')
    bm = bmesh.new()
    bot = [bm.verts.new((x, y, 0)) for x, y in pts]
    top = [bm.verts.new((x, y, 4.6)) for x, y in pts]
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((bot[i], bot[j], top[j], top[i]))
    bm.faces.new(top)
    bm.to_mesh(me); bm.free()
    skirt = bpy.data.objects.new('skirt', me)
    scene.collection.objects.link(skirt)
    skirt.data.materials.append(MAT['knob'])
    shade_smooth(skirt)
    cap = cyl('cap', 6.6, 4.4, (0, 0, 4.6 + 2.2), 'knob', bevel=0.55)
    mark = rbox('mark', 1.1, 5.6, 0.3, (0, 3.2, 4.6 + 4.4 + 0.1), 0.1, 'amber', seg=2)
    parts = [skirt, cap, mark]
    for p in parts:
        p.location += Vector((loc[0], loc[1], PLATE_TOP))
    return parts


def build_cutters():
    cutters = []
    for x, y in PADS:
        cutters.append(rbox('c', 9.0, 7.4, 6, (x, y, 3), 1.2, 'plate'))
    for x, y in FACE.values():
        cutters.append(cyl('c', 4.2, 6, (x, y, 3), 'plate'))
    for x, y in SHOULDER.values():
        cutters.append(rbox('c', 8.8, 5.0, 6, (x, y, 3), 0.9, 'plate'))
    for x, y in KNOBS.values():
        cutters.append(cyl('c', 8.3, 6, (x, y, 3), 'plate'))
    (ox, oy), ow, oh = OLED_MODULE
    cutters.append(rbox('c', ow + 0.5, oh + 0.5, 6, (ox, oy, 3), 0.8, 'plate'))
    (sx, sy), sw, sh = SENSE
    cutters.append(rbox('c', sw, sh, 6, (sx, sy, 3), 0.6, 'plate'))
    cutters.append(cyl('c', 2.0, 6, (LED[0], LED[1], 3), 'plate'))
    for c in cutters:
        c.location.z = 1.0 + 3         # blind pockets: the floor is 1 mm above the back
    return cutters


def build_base():
    plate = make_plate()
    plate.data.materials.append(MAT['plate'])
    cutters = build_cutters()
    for c in cutters:
        n0 = len(plate.data.polygons)
        bo = plate.modifiers.new('cut', 'BOOLEAN')
        bo.object = c; bo.operation = 'DIFFERENCE'; bo.solver = 'EXACT'
        apply_all(plate)
        print('CUT', c.name, round(c.location.x,1), round(c.location.y,1), 'vol?', len(c.data.polygons), n0, '->', len(plate.data.polygons))
        bpy.data.objects.remove(c)
    bv = plate.modifiers.new('bv', 'BEVEL')
    bv.width = 0.45; bv.segments = 3; bv.limit_method = 'ANGLE'; bv.angle_limit = math.radians(50)
    apply_all(plate)
    activate(plate)
    bpy.ops.object.shade_flat()
    # modules and parts that stay fixed
    (ox, oy), ow, oh = OLED_MODULE
    rbox('oled', ow, oh, 2.6, (ox, oy, 1.0 + 1.3 + 0.3), 0.5, 'bezel')
    (gx, gy), gw, gh = OLED_GLASS
    rbox('glass', gw, gh, 0.2, (gx, gy, 1.0 + 2.6 + 0.3), 0.15, 'glass', seg=2)
    (sx, sy), sw, sh = SENSE
    rbox('smoke', sw - 0.3, sh - 0.3, 0.6, (sx, sy, 2.4), 0.3, 'smoke', seg=3)
    led = cyl('led', 1.45, 2.6, (LED[0], LED[1], PLATE_TOP + 0.5), 'led', verts=48, bevel=0.5)
    (mx, my), ms = MIC_BOARD
    rbox('mic', ms, ms, 1.4, (mx, my, PLATE_TOP + 0.7), 0.4, 'pcb')
    cyl('micring', 2.6, 0.2, (mx, my, PLATE_TOP + 1.45), 'gold', verts=48)
    cyl('michole', 1.3, 0.25, (mx, my, PLATE_TOP + 1.5), 'bezel', verts=32)
    # printed labels
    for name, (x, y) in FACE.items():
        left = x < 115
        text(name, (x - 6.0 if left else x + 6.0, y), 3.3, 'RIGHT' if left else 'LEFT')
    for name, (x, y) in KNOBS.items():
        text(name, (x, y - 10.4), 3.3)
    text('SHIFT', (SHOULDER['SHIFT'][0] - 6.5, SHOULDER['SHIFT'][1]), 3.3, 'RIGHT')
    text('LIVE', (SHOULDER['LIVE'][0] + 6.5, SHOULDER['LIVE'][1]), 3.3, 'LEFT')
    text('SENSE', (SENSE[0][0], SENSE[0][1] - 6.2), 3.0)
    text('PWR', (LED[0] + 4.0, LED[1]), 3.0, 'LEFT')
    text('313 BOX', (58, -128), 8.0, 'LEFT')


def build_sprite():
    if WHAT == 'pad':
        o = rbox('pad', 8.6, 7.0, 3.6, (0, 0, 1.8), 0.9, 'cream', seg=6)
        return [o], (12, 12)
    if WHAT == 'key':
        o = cyl('key', 3.6, 3.8, (0, 0, 1.9), 'cream', bevel=0.7)
        return [o], (10, 10)
    if WHAT == 'shoulder':
        o = rbox('shoulder', 8.0, 4.2, 3.2, (0, 0, 1.6), 0.8, 'cream', seg=5)
        return [o], (12, 8)
    parts = knob((0, 0))
    for p in parts:
        p.location.z -= PLATE_TOP
    return parts, (18, 18)


def camera(center, width, size_px):
    cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
    scene.collection.objects.link(cam)
    cam.data.type = 'ORTHO'
    cam.data.ortho_scale = width
    cam.location = (center[0], center[1], 80)
    scene.camera = cam
    scene.render.resolution_x, scene.render.resolution_y = size_px


def sun(name, direction, strength, angle_deg):
    d = bpy.data.lights.new(name, 'SUN')
    d.energy = strength
    d.angle = math.radians(angle_deg)
    o = bpy.data.objects.new(name, d)
    o.rotation_euler = Vector(direction).to_track_quat('-Z', 'Y').to_euler()
    scene.collection.objects.link(o)


if WHAT == 'base':
    build_base()
    camera((115, -102.5), 140, (2240, 1840))
else:
    parts, extent = build_sprite()
    px = 40
    camera((0, 0), max(extent), (int(extent[0] * px * max(extent) / max(extent)), int(extent[1] * px)))
    scene.camera.data.ortho_scale = max(extent)

# the same light for every layer so the pieces match when they are put together
sun('key', (0.55, -0.7, -1.0), 3.2, 10)
sun('fill', (-0.7, 0.3, -1.0), 0.7, 25)
world = bpy.data.worlds.new('w')
world.use_nodes = True
world.node_tree.nodes['Background'].inputs[0].default_value = (0.06, 0.065, 0.075, 1)
world.node_tree.nodes['Background'].inputs[1].default_value = 0.8
scene.world = world
scene.render.engine = 'CYCLES'
import os
scene.cycles.samples = int(os.environ.get('SAMPLES','96'))
scene.cycles.use_denoising = True
scene.render.film_transparent = True
scene.render.filepath = OUT
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGBA'
scene.view_settings.view_transform = 'Standard'
bpy.ops.render.render(write_still=True)
