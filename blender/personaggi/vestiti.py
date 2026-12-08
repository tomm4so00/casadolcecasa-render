# I vestiti di partenza del gioco sul corpo MakeHuman: Maglietta Classica (#3498db), Jeans Blu
# (#34495e), Sneakers Bianche (#f5f6fa). Base: i completi MakeHuman (CC0) già adattati al corpo e
# allo scheletro, separati in pezzi (ogni capo è uno strato) e colorati con i colori del catalogo:
# la stoffa tiene le sue pieghe (ombre e rilievo della texture), il colore lo dà il gioco.
#   blender -b --python vestiti.py -- <cartella> <maschio|femmina> [acconciatura 0-8]
import bpy, bmesh, os, sys, glob, math
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
sys.path.insert(0, os.path.dirname(__file__))
from comune import *
import mh
from mh import HumanService, DATI

COMPLETO = {'maschio': 'male_casualsuit06', 'femmina': 'female_casualsuit01'}
SCARPE = 'shoes05'
COLORI = {'maglietta': '#3498db', 'jeans': '#34495e', 'scarpe': '#f5f6fa'}


def stoffa(nome, colore, cartella, base, usa_diffuse=True, contrasto=(0.55, 1.15), rug=0.85):
    """Stoffa del colore del gioco: luminosità della texture (pieghe, trama) × colore, più il
    rilievo della texture normale. Con usa_diffuse=False si usa solo l'ombra (ao): via disegni e
    loghi del completo originale."""
    m = bpy.data.materials.new(nome)
    m.use_nodes = True
    nt = m.node_tree
    n = nt.nodes
    L = nt.links
    b = n['Principled BSDF']
    b.inputs['Roughness'].default_value = rug
    uv = n.new('ShaderNodeUVMap')

    def img(suff, non_colore=False):
        f = glob.glob(f'{cartella}/{base}_{suff}.png')
        if not f:
            return None
        t = n.new('ShaderNodeTexImage')
        t.image = bpy.data.images.load(f[0], check_existing=True)
        if non_colore:
            t.image.colorspace_settings.name = 'Non-Color'
        L.new(uv.outputs['UV'], t.inputs['Vector'])
        return t

    sorgente = img('diffuse') if usa_diffuse else (img('ao') or img('diffuse'))
    col = n.new('ShaderNodeRGB')
    col.outputs[0].default_value = (*srgb(colore), 1)
    if sorgente:
        bw = n.new('ShaderNodeRGBToBW')
        L.new(sorgente.outputs['Color'], bw.inputs[0])
        mp = n.new('ShaderNodeMapRange')
        mp.inputs['To Min'].default_value = contrasto[0]
        mp.inputs['To Max'].default_value = contrasto[1]
        L.new(bw.outputs[0], mp.inputs['Value'])
        mix = n.new('ShaderNodeMix')
        mix.data_type = 'RGBA'
        mix.blend_type = 'MULTIPLY'
        mix.inputs['Factor'].default_value = 1
        L.new(col.outputs[0], mix.inputs['A'])
        L.new(mp.outputs['Result'], mix.inputs['B'])
        L.new(mix.outputs['Result'], b.inputs['Base Color'])
        if sorgente.image and sorgente.image.name.endswith('diffuse.png'):
            # la trasparenza della texture (orli, lacci) resta
            L.new(sorgente.outputs['Alpha'], b.inputs['Alpha'])
    else:
        L.new(col.outputs[0], b.inputs['Base Color'])
    nm_t = img('normal', True)
    if nm_t:
        nm = n.new('ShaderNodeNormalMap')
        nm.inputs['Strength'].default_value = 1.0
        L.new(nm_t.outputs['Color'], nm.inputs['Color'])
        L.new(nm.outputs['Normal'], b.inputs['Normal'])
    return m


def separa(o):
    """Divide un oggetto nei suoi pezzi staccati; restituisce la lista dei pezzi."""
    for x in bpy.context.selected_objects:
        x.select_set(False)
    bpy.context.view_layer.objects.active = o
    o.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.separate(type='LOOSE')
    bpy.ops.object.mode_set(mode='OBJECT')
    return list(bpy.context.selected_objects)


def veste(corpo, genere):
    """Aggiunge maglietta, jeans e scarpe; restituisce {'maglietta': [...], 'jeans': [...],
    'scarpe': [...]} (oggetti di ogni strato)."""
    strati = {'maglietta': [], 'jeans': [], 'scarpe': []}
    nome = COMPLETO[genere]
    cartella = DATI + f'clothes/{nome}'
    prima = set(bpy.data.objects)
    HumanService.add_mhclo_asset(glob.glob(cartella + '/*.mhclo')[0], corpo, asset_type='Clothes', subdiv_levels=1)
    abito = [o for o in bpy.data.objects if o not in prima and o.type == 'MESH'][0]
    pezzi = separa(abito)
    # sopra la vita è la maglietta, sotto i jeans (dal centro di ogni pezzo)
    zv = None
    arm = corpo.parent
    zv = (arm.matrix_world @ arm.data.bones['spine_01'].head_local).z
    for p in pezzi:
        c = sum((p.matrix_world @ Vector(v) for v in p.bound_box), Vector()) / 8
        strati['maglietta' if c.z > zv else 'jeans'].append(p)
    mag = stoffa('maglietta', COLORI['maglietta'], cartella, nome, usa_diffuse=False, contrasto=(0.5, 1.2))
    jea = stoffa('jeans', COLORI['jeans'], cartella, nome, usa_diffuse=True, contrasto=(0.45, 1.6))
    for k, mat in (('maglietta', mag), ('jeans', jea)):
        for p in strati[k]:
            p.data.materials.clear()
            p.data.materials.append(mat)
            p.name = k
    cs = DATI + f'clothes/{SCARPE}'
    prima = set(bpy.data.objects)
    HumanService.add_mhclo_asset(glob.glob(cs + '/*.mhclo')[0], corpo, asset_type='Clothes', subdiv_levels=1)
    sc = [o for o in bpy.data.objects if o not in prima and o.type == 'MESH']
    msc = stoffa('scarpe', COLORI['scarpe'], cs, SCARPE, usa_diffuse=True, contrasto=(0.7, 1.08), rug=0.6)
    for p in sc:
        p.data.materials.clear()
        p.data.materials.append(msc)
        p.name = 'scarpe'
    strati['scarpe'] = sc
    return strati


if __name__ == '__main__':
    a = argomenti()
    out, genere = a[:2]
    capelli_i = int(a[2]) if len(a) > 2 else (0 if genere == 'maschio' else 2)
    os.makedirs(out, exist_ok=True)
    pulisci()
    S = 9
    s, cam = scena(S, int(70 * S), int(80 * S), centro=(0, 0, 34), campioni=64)
    s.render.use_freestyle = False
    corpo, arm = mh.persona(genere)
    bpy.context.view_layer.update()
    k = mh.ALTO / corpo.dimensions.z
    arm.scale = [v * k for v in arm.scale]
    bpy.context.view_layer.update()
    strati = veste(corpo, genere)
    print('STRATI', {k: len(v) for k, v in strati.items()})
    # i capelli, nella posa di partenza
    import pettina
    T = pettina.Testa(corpo)
    capelli = pettina.stile(capelli_i, T, '#4a2c1a')
    for p in capelli:
        pettina.attacca(p, arm)
    # le animazioni
    import base
    from trasferisci import trasferisci, verso
    prima = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=base.ANIM[0])
    nuovi = [o for o in bpy.data.objects if o not in prima]
    src = [o for o in nuovi if o.type == 'ARMATURE'][0]
    for o in nuovi:
        if o.type == 'MESH':
            bpy.data.objects.remove(o)
    hs = max((src.matrix_world @ b.head_local).z for b in src.data.bones)
    ht = max((arm.matrix_world @ b.head_local).z for b in arm.data.bones)
    src.scale = [v * ht / hs for v in src.scale]
    src.hide_render = True
    bpy.context.view_layer.update()
    mappa = {b.name: b.name for b in arm.data.bones if b.name in src.data.bones}
    mappa['head'] = 'Head'
    mappa['Root'] = 'root'
    for az, frs in (('Idle_Loop', [0.3]), ('Walk_Loop', [0.0, 0.25])):
        arm.rotation_euler.z = 0
        act = trasferisci(src, arm, bpy.data.actions[az], 'mh_' + az, mappa)
        v = verso(arm, act)
        arm.animation_data.action = act
        f0, f1 = act.frame_range
        for fr in frs:
            for giro in (0, 180):
                arm.rotation_euler.z = math.radians(giro) - v
                s.frame_set(int(f0 + (f1 - f0) * fr))
                rendi(f'{out}/{genere}-{az}-{fr}-{giro}.png')
    print('FATTO')
