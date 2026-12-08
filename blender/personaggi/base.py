# Il corpo base (Quaternius, CC0) con la telecamera del gioco: carica il modello e le animazioni,
# ingrandisce la testa e rende qualche posa. Uso:
#   blender -b --python base.py -- <cartella> <maschio|femmina> <testa> <azione:fotogramma,...>
import bpy, sys, os, math

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from comune import *

R = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'scarichi').replace(os.sep, '/') + '/'
CORPI = R + 'Universal Base Characters[Standard]/Universal Base Characters[Standard]/Base Characters/Godot - UE/'
ANIM = [
    R + 'Universal Animation Library[Standard]/Universal Animation Library[Standard]/Unreal-Godot/UAL1_Standard.glb',
    R + 'Universal Animation Library 2[Standard]/Universal Animation Library 2[Standard]/Unreal-Godot/UAL2_Standard.glb',
]
ALTEZZA = 66  # unità del gioco dalla suola alla cima della testa, come il personaggio di adesso


def carica(genere):
    """Il corpo nella scena: armatura scalata alle unità del gioco, girata verso +x del gioco."""
    nome = 'Superhero_Male_FullBody' if genere == 'maschio' else 'Superhero_Female_FullBody'
    prima = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=CORPI + nome + '.gltf')
    nuovi = [o for o in bpy.data.objects if o not in prima]
    arm = [o for o in nuovi if o.type == 'ARMATURE'][0]
    for o in nuovi:
        if o.name.startswith('Icosphere'):
            bpy.data.objects.remove(o)
    # le animazioni: si tengono solo le azioni, i manichini si buttano
    for f in ANIM:
        prima = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=f)
        for o in set(bpy.data.objects) - prima:
            bpy.data.objects.remove(o)
    return arm


def misura(arm):
    """Scala l'armatura perché il personaggio sia alto ALTEZZA unità."""
    bpy.context.view_layer.update()
    corpo = [o for o in bpy.data.objects if o.type == 'MESH' and o.parent == arm]
    zs = []
    dg = bpy.context.evaluated_depsgraph_get()
    for o in corpo:
        ev = o.evaluated_get(dg)
        zs += [(ev.matrix_world @ v.co).z for v in ev.data.vertices]
    h = max(zs) - min(zs)
    arm.scale = [s * ALTEZZA / h for s in arm.scale]
    return corpo


def posa(arm, azione, fotogramma):
    if not arm.animation_data:
        arm.animation_data_create()
    a = bpy.data.actions.get(azione)
    arm.animation_data.action = a
    # in Blender 5 un'azione può avere più «slot»: si prende il primo
    if hasattr(arm.animation_data, 'action_slot') and a.slots:
        arm.animation_data.action_slot = a.slots[0]
    f0, f1 = a.frame_range
    bpy.context.scene.frame_set(int(f0 + (f1 - f0) * fotogramma))


def curve(a):
    """Le curve di un'azione (in Blender 5 stanno negli strati e nei «channelbag»)."""
    if hasattr(a, 'fcurves') and len(getattr(a, 'fcurves', [])):
        return list(a.fcurves), a.fcurves
    out = []
    for L in a.layers:
        for st in L.strips:
            for cb in st.channelbags:
                out += [(fc, cb.fcurves) for fc in cb.fcurves]
    return out


def solo_rotazioni():
    """Le animazioni muovono le ossa ruotandole: si tolgono le scale (e gli spostamenti, tranne
    il bacino), così le proporzioni da cartone restano a ogni fotogramma."""
    for a in bpy.data.actions:
        for fc, coll in curve(a):
            p = fc.data_path
            if p.endswith('.scale') or (p.endswith('.location') and 'pelvis' not in p and 'root' not in p):
                coll.remove(fc)


# proporzioni da cartone: ossa scalate in posa, figli che non ereditano dove non serve
STILE = {
    'Head': (1.75, 1.75, 1.75),
    'neck_01': (0.8, 1.0, 0.8),
    'spine_03': (0.86, 1.0, 0.86),
    'upperarm_l': (0.85, 1.0, 0.85),
    'upperarm_r': (0.85, 1.0, 0.85),
    'thigh_l': (0.95, 1.0, 0.95),
    'thigh_r': (0.95, 1.0, 0.95),
    'hand_l': (1.15, 1.15, 1.15),
    'hand_r': (1.15, 1.15, 1.15),
}


def testa(arm, k):
    # la testa cresce uguale in ogni verso, anche se il collo è più stretto
    arm.data.bones['Head'].inherit_scale = 'NONE'
    for n, sc in STILE.items():
        pb = arm.pose.bones[n]
        pb.scale = (sc[0] * k / 1.75, sc[1] * k / 1.75, sc[2] * k / 1.75) if n == 'Head' else sc


if __name__ == '__main__':
    out, genere, k, pose = argomenti()
    os.makedirs(out, exist_ok=True)
    pulisci()
    S = float(os.environ.get('SCALA', '4'))
    s, cam = scena(S, int(65 * S), int(105 * S), centro=(0, 0, 36), campioni=32)
    arm = carica(genere)
    solo_rotazioni()
    corpo = misura(arm)
    arm.rotation_mode = 'XYZ'
    arm.rotation_euler = (0, 0, math.radians(float(os.environ.get('GIRO', '0'))))
    for p in pose.split(','):
        az, fr = p.split(':')
        testa(arm, float(k))
        posa(arm, az, float(fr))
        rendi(f'{out}/{genere}-{k}-{az}-{fr}.png')
    print('FATTO')
