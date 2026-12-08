# Pezzi comuni della prova di Blender: telecamera come quella del gioco, luci, materiali,
# rendering con lo sfondo trasparente, contorno e il JSON del punto a terra (handdrawn.ts).
#
# Coordinate: si modella in unità del gioco. Il gioco ha x verso destra-giù e y verso
# sinistra-giù (è «mancino»), quindi qui g(x, y, z) -> Blender (x, -y, z).
import bpy, bmesh, math, json, os, sys
import numpy as np
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

ELEV = math.degrees(math.atan(1 / math.sqrt(2)))  # 35,26°: isometria vera, come isoProject


def g(x, y, z=0):
    return Vector((x, -y, z))


def pulisci():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def scena(scala, larg, alt, centro=(0, 0, 0), motore='CYCLES', campioni=48, contorno=True):
    """Telecamera ortografica isometrica: `scala` pixel del PNG per unità del gioco."""
    s = bpy.context.scene
    s.render.engine = motore
    if motore == 'CYCLES':
        s.cycles.samples = campioni
        s.cycles.use_denoising = True
        s.cycles.device = 'CPU'
    s.render.resolution_x, s.render.resolution_y = larg, alt
    s.render.resolution_percentage = 100
    s.render.film_transparent = True
    s.view_settings.view_transform = 'Standard'
    s.view_settings.look = 'None'
    s.render.image_settings.file_format = 'PNG'
    s.render.image_settings.color_mode = 'RGBA'
    cd = bpy.data.cameras.new('cam')
    cd.type = 'ORTHO'
    cd.ortho_scale = 0.8165 * max(larg, alt) / scala
    cd.clip_start, cd.clip_end = 1, 5000
    cam = bpy.data.objects.new('cam', cd)
    s.collection.objects.link(cam)
    cam.rotation_euler = (math.radians(90 - ELEV), 0, math.radians(45))
    fwd = cam.rotation_euler.to_matrix() @ Vector((0, 0, -1))
    c = g(*centro)
    cam.location = c - fwd * 1500
    s.camera = cam
    # il cielo: luce morbida un po' calda; il sole da sinistra in alto, come le ombre del gioco
    w = bpy.data.worlds.new('mondo')
    w.use_nodes = True
    bg = w.node_tree.nodes['Background']
    bg.inputs[0].default_value = (0.78, 0.80, 0.84, 1)
    bg.inputs[1].default_value = 0.9
    s.world = w
    sole = bpy.data.lights.new('sole', 'SUN')
    sole.energy = 3.2
    sole.angle = math.radians(25)
    so = bpy.data.objects.new('sole', sole)
    so.rotation_euler = (math.radians(42), 0, math.radians(-35))
    s.collection.objects.link(so)
    if contorno:
        s.render.use_freestyle = True
        s.render.line_thickness_mode = 'ABSOLUTE'
        s.render.line_thickness = max(1.0, scala * 0.32)
        vl = s.view_layers[0]
        ls = vl.freestyle_settings.linesets[0]
        ls.select_by_visibility = True
        ls.select_silhouette = ls.select_border = ls.select_crease = True
        vl.freestyle_settings.crease_angle = math.radians(120)
        st = ls.linestyle or bpy.data.linestyles.new('contorno')
        ls.linestyle = st
        st.color = (0.16, 0.12, 0.10)
        st.alpha = 0.75
    return s, cam


def materiale(nome, colore, rugosita=0.55, metallo=0.0, emissione=None, forza=1.0, alfa=1.0):
    m = bpy.data.materials.new(nome)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*srgb(colore), 1)
    b.inputs['Roughness'].default_value = rugosita
    b.inputs['Metallic'].default_value = metallo
    if emissione:
        b.inputs['Emission Color'].default_value = (*srgb(emissione), 1)
        b.inputs['Emission Strength'].default_value = forza
    if alfa < 1:
        b.inputs['Alpha'].default_value = alfa
    return m


def srgb(h):
    """'#rrggbb' -> colore lineare (Blender lavora in lineare)."""
    h = h.lstrip('#')
    c = [int(h[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(((v + 0.055) / 1.055) ** 2.4 if v > 0.04045 else v / 12.92 for v in c)


def oggetto(nome, mesh, mat=None, liscio=True):
    o = bpy.data.objects.new(nome, mesh)
    bpy.context.scene.collection.objects.link(o)
    if mat:
        o.data.materials.append(mat)
    if liscio:
        for p in o.data.polygons:
            p.use_smooth = True
    return o


def scatola(nome, cx, cy, z0, w, h, alt, mat, smusso=2.0, segmenti=3):
    """Una scatola del gioco (centro cx, cy; larga w in x, profonda h in y) con gli spigoli tondi."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    for v in bm.verts:
        v.co = Vector((v.co.x * w, v.co.y * h, v.co.z * alt + alt / 2))
    me = bpy.data.meshes.new(nome)
    bm.to_mesh(me)
    o = oggetto(nome, me, mat, liscio=False)
    o.location = g(cx, cy, z0)
    if smusso:
        bv = o.modifiers.new('smusso', 'BEVEL')
        bv.width = smusso
        bv.segments = segmenti
        bv.limit_method = 'NONE'
        o.modifiers.new('wn', 'WEIGHTED_NORMAL')
        o.data.shade_smooth() if hasattr(o.data, 'shade_smooth') else None
    return o


def cilindro(nome, cx, cy, z0, rx, ry, alt, mat, lati=48, tappi=True):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=tappi, segments=lati, radius1=1, radius2=1, depth=1)
    for v in bm.verts:
        v.co = Vector((v.co.x * rx, v.co.y * ry, (v.co.z + 0.5) * alt))
    me = bpy.data.meshes.new(nome)
    bm.to_mesh(me)
    o = oggetto(nome, me, mat)
    o.location = g(cx, cy, z0)
    return o


def visibili(oggetti_si):
    """Mostra al rendering solo questi oggetti (più telecamera e luci)."""
    for o in bpy.context.scene.objects:
        if o.type in ('CAMERA', 'LIGHT'):
            continue
        o.hide_render = o not in oggetti_si


def punto_px(p):
    """Dove finisce sul PNG il punto del gioco p = (x, y, z)."""
    s = bpy.context.scene
    v = world_to_camera_view(s, s.camera, g(*p))
    return (v.x * s.render.resolution_x, (1 - v.y) * s.render.resolution_y)


def rendi(percorso):
    bpy.context.scene.render.filepath = percorso
    bpy.ops.render.render(write_still=True)


def json_disegno(percorso, id_, scala, ancora, ingombro, larg, alt):
    with open(percorso, 'w') as f:
        json.dump(
            {
                'id': id_,
                'rot': 0,
                'scala': scala,
                'ancora': {'x': round(ancora[0], 1), 'y': round(ancora[1], 1)},
                'ingombro': ingombro,
                'larghezza': larg,
                'altezza': alt,
                'fonte': 'blender',
            },
            f,
            indent=2,
        )


def argomenti():
    return sys.argv[sys.argv.index('--') + 1 :] if '--' in sys.argv else []
