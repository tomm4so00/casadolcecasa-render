# Prova completa su un personaggio solo: la donna con il caschetto e il completo di partenza, a
# strati separati (corpo, viso, capelli, maglietta, pantaloni, scarpe). Ogni strato si rende con gli
# altri «in holdout»: è bucato da ciò che gli sta davanti, così nel gioco gli strati si sommano senza
# coprirsi a vicenda (braccio davanti o dietro la maglietta lo decide il 3D, una volta per tutte).
#
# Versi: il gioco ha x verso destra-giù e y verso sinistra-giù; α = angolo di marcia nel gioco
# (0 = +x). Lo specchio dello schermo scambia x e y (α ↔ 90° − α): si rendono solo 0, 45, 180,
# 225, 315 per camminare e stare fermi, 0 e 180 per sedersi; gli altri il gioco li gira.
#
#   blender -b --python strati.py -- <cartella> [prova]
# Con «prova» un fotogramma per animazione e un verso solo (un paio di minuti).
import bpy, os, sys, math, json, time
from mathutils import Vector

QUI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, QUI)
sys.path.insert(0, os.path.join(QUI, 'personaggi'))
from comune import *
import mh, vestiti, pettina, base
from trasferisci import trasferisci, verso

a = argomenti()
OUT = a[0]
PROVA = len(a) > 1 and a[1] == 'prova'
os.makedirs(OUT, exist_ok=True)

S = 3.2  # pixel per unità del gioco: il doppio della scala del telefono (1,6)
LARG, ALT = 176, 272
GENERE = os.environ.get('GENERE', 'femmina')
# caschetto per la donna (finisce al mento, segue la testa senza simulare le ciocche), corti per l'uomo
CAPELLI = int(os.environ.get('CAPELLI', '6' if GENERE == 'femmina' else '0'))
# PEZZO: si rende un pezzo solo, per il personaggio componibile del gioco: 'corpo' (pelle e viso,
# senza buchi: i capi gli vanno sopra), 'capelli-<0-8>' o un capo del registro (personaggi/capi.py)
PEZZO = os.environ.get('PEZZO')
if PEZZO and PEZZO.startswith('capelli-'):
    CAPELLI = int(PEZZO.split('-')[1])
NEUTRO = '#d9d9d9'  # i vestiti si rendono chiari e senza colore: lo dà il gioco

# animazione: (nome Quaternius, fotogrammi presi, versi α)
CAMMINA = [0, 45, 180, 225, 315]
SEDUTO = [0, 180]
ANIM = {
    'cammina': ('Walk_Loop', 12, CAMMINA, True),
    # da fermi si muove solo il respiro: 4 fotogrammi bastano
    'fermo': ('Idle_Loop', 4, CAMMINA, True),
    'siede': ('Sitting_Enter', 6, SEDUTO, False),
    'seduto': ('Sitting_Idle_Loop', 6, SEDUTO, True),
}
if os.environ.get('SOLO'):
    ANIM = {k_: v for k_, v in ANIM.items() if k_ in os.environ['SOLO'].split(',')}

pulisci()
# MOTORE=eevee per la prova del motore veloce (di serie Cycles)
MOTORE = 'BLENDER_EEVEE' if os.environ.get('MOTORE') == 'eevee' else 'CYCLES'
s, cam = scena(S, LARG, ALT, centro=(0, 0, 30), motore=MOTORE, campioni=16)
if MOTORE != 'CYCLES':
    s.eevee.taa_render_samples = 16
s.render.use_freestyle = False
s.render.use_persistent_data = True

corpo, arm = mh.persona(GENERE)
bpy.context.view_layer.update()
k = mh.ALTO / corpo.dimensions.z
arm.scale = [v * k for v in arm.scale]
bpy.context.view_layer.update()
# i capelli PRIMA dei vestiti: i vestiti nascondono la pelle sotto di loro e la testa verrebbe
# misurata su un corpo coi buchi
T = pettina.Testa(corpo)
capelli = pettina.stile(CAPELLI, T, '#b39b80')
for p in capelli:
    pettina.attacca(p, arm)
strati_v = vestiti.veste(corpo, GENERE)

# vestiti neutri: stessa stoffa (pieghe e trama), colore chiaro; niente trasparenze della texture
cart = vestiti.DATI + 'clothes/'
neutri = {
    'maglietta': vestiti.stoffa('n-mag', NEUTRO, cart + vestiti.COMPLETO[GENERE], vestiti.COMPLETO[GENERE], usa_diffuse=False, contrasto=(0.55, 1.1)),
    'jeans': vestiti.stoffa('n-jea', NEUTRO, cart + vestiti.COMPLETO[GENERE], vestiti.COMPLETO[GENERE], usa_diffuse=True, contrasto=(0.6, 1.25)),
    'scarpe': vestiti.stoffa('n-sca', NEUTRO, cart + vestiti.SCARPE, vestiti.SCARPE, usa_diffuse=True, contrasto=(0.75, 1.05), rug=0.6),
}
for m in neutri.values():
    b = m.node_tree.nodes['Principled BSDF']
    for l in list(b.inputs['Alpha'].links):
        m.node_tree.links.remove(l)
for kk, objs in strati_v.items():
    for o in objs:
        o.data.materials.clear()
        o.data.materials.append(neutri[kk])

STRATI = {
    'corpo': [corpo],
    'viso': [o for o in bpy.data.objects if o.type == 'MESH' and any(t in o.name for t in ('high-poly', 'eyebrow', 'eyelashes'))],
    'capelli': capelli,
    'maglietta': strati_v['maglietta'],
    'pantaloni': strati_v['jeans'],
    'scarpe': strati_v['scarpe'],
}
tutti = [o for v in STRATI.values() for o in v]
if PEZZO:
    import capi

    viso_ = STRATI['viso']
    maschere = [m for m in corpo.modifiers if m.type == 'MASK' and m.name.startswith('Delete.')]
    tenere = []
    if PEZZO == 'corpo':
        STRATI, fermi = {'corpo': [corpo], 'viso': viso_}, []
    elif PEZZO.startswith('capelli-'):
        # i capelli dietro le spalle li nasconde la maglietta di partenza (aderente come quasi tutte)
        STRATI, fermi = {'capelli': capelli}, [corpo] + viso_ + strati_v['maglietta']
    else:
        STRATI, tenere = capi.capo(PEZZO, corpo, arm, GENERE, strati_v)
        fermi = [corpo] + viso_
    for m in maschere:
        m.show_render = m.show_viewport = m.name in tenere
    tutti = list({o for v in STRATI.values() for o in v} | set(fermi))
    for o in bpy.data.objects:
        if o.type in ('MESH', 'CURVES', 'CURVE'):
            o.hide_render = o not in tutti
    print('PEZZO', PEZZO, {k_: [o.name for o in v] for k_, v in STRATI.items()}, 'fermi', [o.name for o in fermi], 'maschere', tenere)
print('STRATI', {k_: [o.name for o in v] for k_, v in STRATI.items()})

# le animazioni Quaternius sul corpo MakeHuman
prima = set(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=base.ANIM[0])
nuovi = [o for o in bpy.data.objects if o not in prima]
src = [o for o in nuovi if o.type == 'ARMATURE'][0]
for o in nuovi:
    if o.type == 'MESH':
        bpy.data.objects.remove(o)
bpy.context.view_layer.update()
hs = max((src.matrix_world @ b.head_local).z for b in src.data.bones)
ht = max((arm.matrix_world @ b.head_local).z for b in arm.data.bones)
src.scale = [v * ht / hs for v in src.scale]
src.hide_render = True
bpy.context.view_layer.update()
mappa = {b.name: b.name for b in arm.data.bones if b.name in src.data.bones}
mappa['head'] = 'Head'
mappa['Root'] = 'root'
# quanto sta alta la caviglia da terra, in piedi (a riposo)
CAVIGLIA = min((arm.matrix_world @ arm.data.bones[f'foot_{l}'].head_local).z for l in 'lr')

ancora = None
dati = {'scala': S, 'cella': [LARG, ALT], 'strati': list(STRATI), 'anim': {}, 'pezzo': PEZZO}
t0 = time.time()
n_rese = 0


def gioco(p):
    """Da Blender alle coordinate del gioco."""
    return (p.x, -p.y, p.z)


# ---- braccia che entrano nel corpo: le animazioni sono fatte per un manichino più magro (cosce,
# fianchi), e una mano «appoggiata» sulla coscia finiva dentro la gamba. A ogni fotogramma si
# controlla che avambraccio e mano stiano FUORI dal resto del corpo di almeno lo spessore dei
# vestiti; se no il braccio gira dalla spalla, verso fuori, finché non esce.
from mathutils.bvhtree import BVHTree
from mathutils import Matrix, Quaternion
import bmesh

VESTITI = 0.3  # spessore dei vestiti sopra la pelle (unità del gioco): poco, se no le braccia si allargano
_vg = {g.name: g.index for g in corpo.vertex_groups}


def _pesi(nomi):
    ii = {_vg[n] for n in _vg if any(n.startswith(x) for x in nomi)}
    out = []
    for v in corpo.data.vertices:
        out.append(sum(g.weight for g in v.groups if g.group in ii))
    return out


_braccio = {}
for l in 'lr':
    dita = _pesi([f'{d}_0{k}_{l}' for d in ('thumb', 'index', 'middle', 'ring', 'pinky') for k in (1, 2, 3)])
    _braccio[l] = [a + b for a, b in zip(_pesi([f'lowerarm_{l}', f'hand_{l}']), dita)]
_tutto_braccio = _pesi(['upperarm', 'lowerarm', 'hand', 'thumb', 'index', 'middle', 'ring', 'pinky', 'clavicle'])
# solo la pelle vera: il corpo di MakeHuman contiene anche forme di servizio (gonna, calzamaglia,
# cubetti delle giunture) che di solito sono nascoste
_pelle = _pesi(['body'])
SEDE = {l: [i for i, w in enumerate(_braccio[l]) if w > 0.6 and _pelle[i] > 0.5] for l in 'lr'}
OSTACOLO = [i for i, w in enumerate(_tutto_braccio) if w < 0.02 and _pelle[i] > 0.5]


def _corpo_ora():
    """I vertici del corpo nel mondo, nella posa di adesso (senza le maschere dei vestiti)."""
    maschere = [m for m in corpo.modifiers if m.type == 'MASK']
    for m in maschere:
        m.show_viewport = False
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    ev = corpo.evaluated_get(dg)
    me = ev.to_mesh()
    mw = corpo.matrix_world
    pts = [mw @ v.co for v in me.vertices]
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.transform(mw)
    ev.to_mesh_clear()
    for m in maschere:
        m.show_viewport = True
    return pts, bm


def _dentro(pts, bvh, idx):
    """Spinta (verso fuori) dei vertici troppo vicini o dentro il corpo, e quanti sono."""
    spinta = Vector()
    n = 0
    for i in idx:
        p = pts[i]
        loc, nor, _, d = bvh.find_nearest(p, 6.0)
        if loc is None:
            continue
        sd = (p - loc).dot(nor)  # con il segno: negativo = dentro
        if sd < VESTITI:
            spinta += nor * (VESTITI - sd)
            n += 1
    return spinta, n


def correggi_braccia(max_passi=24):
    """Gira ogni braccio dalla spalla finché avambraccio e mano non toccano più il corpo."""
    if len(corpo.data.vertices) == 0:
        return 0
    giri = 0
    for l in 'lr':
        for _ in range(max_passi):
            pts, bm = _corpo_ora()
            if len(pts) != len(corpo.data.vertices):
                return giri
            ost = bm.copy()
            ost.verts.ensure_lookup_table()
            tieni = set(OSTACOLO)
            via = [v for v in ost.verts if v.index not in tieni]
            bmesh.ops.delete(ost, geom=via, context='VERTS')
            bvh = BVHTree.FromBMesh(ost)
            spinta, n = _dentro(pts, bvh, SEDE[l])
            if os.environ.get('DBG'):
                print('DBG', l, n, round(spinta.length, 2), [i for i in SEDE[l] if (lambda r: r[0] is not None and (pts[i]-r[0]).dot(r[1]) < VESTITI)(bvh.find_nearest(pts[i], 6.0))][:8])
            ost.free()
            bm.free()
            if n == 0:
                break
            pb_s = arm.pose.bones[f'upperarm_{l}']
            mw = arm.matrix_world
            spalla = mw @ pb_s.head
            mano = mw @ arm.pose.bones[f'hand_{l}'].head
            asse = (mano - spalla).cross(spinta)
            if asse.length < 1e-6:
                break
            # nel sistema dell'armatura: rotazione di 2,5° attorno alla spalla, verso la spinta
            asse_a = (mw.to_3x3().inverted() @ asse).normalized()
            R = Matrix.Rotation(math.radians(2.5), 4, asse_a)
            h = pb_s.head.copy()
            pb_s.matrix = Matrix.Translation(h) @ R @ Matrix.Translation(-h) @ pb_s.matrix
            # nella chiave dell'azione: se no l'animazione rimette la posa di prima
            pb_s.keyframe_insert('rotation_quaternion', frame=bpy.context.scene.frame_current)
            bpy.context.view_layer.update()
            giri += 1
    return giri


def stringi_gambe(quanto=1.15):
    """Da fermi le animazioni Quaternius stanno a gambe larghe: ogni coscia gira dall'anca verso
    il centro finché le caviglie non sono larghe come le anche (per `quanto`); il piede torna
    com'era (piatto) e poi tutto si riappoggia a terra."""
    mw = arm.matrix_world
    anche = {l: mw @ arm.pose.bones[f'thigh_{l}'].head for l in 'lr'}
    cav = {l: mw @ arm.pose.bones[f'foot_{l}'].head for l in 'lr'}
    asse_x = (anche['l'] - anche['r'])
    asse_x.z = 0
    if asse_x.length < 1e-6:
        return
    asse_x.normalize()
    mezzo = (anche['l'] + anche['r']) / 2
    larghe = abs((anche['l'] - anche['r']).dot(asse_x))
    for l in 'lr':
        a, c = anche[l], cav[l]
        lato = (c - mezzo).dot(asse_x)
        voluto = math.copysign(larghe * quanto / 2, lato)
        if abs(lato) <= abs(voluto):
            continue
        c2 = c - asse_x * (lato - voluto)
        v1, v2 = (c - a), (c2 - a)
        v2 = v2.normalized() * v1.length
        q = v1.rotation_difference(v2)
        inv = mw.to_3x3().inverted()
        R = (inv @ q.to_matrix() @ mw.to_3x3()).to_4x4()
        pt = arm.pose.bones[f'thigh_{l}']
        pf = arm.pose.bones[f'foot_{l}']
        piede = pf.matrix.copy()
        h = pt.head.copy()
        pt.matrix = Matrix.Translation(h) @ R @ Matrix.Translation(-h) @ pt.matrix
        pt.keyframe_insert('rotation_quaternion', frame=bpy.context.scene.frame_current)
        bpy.context.view_layer.update()
        # il piede resta orientato come prima (piatto), nel punto nuovo
        nuovo = piede.copy()
        nuovo.translation = pf.matrix.translation
        pf.matrix = nuovo
        pf.keyframe_insert('rotation_quaternion', frame=bpy.context.scene.frame_current)
        bpy.context.view_layer.update()


def dritto(osso, quanto):
    """Porta l'asse di un osso verso l'alto (per `quanto`), girato sempre dove guardava."""
    pb_h = arm.pose.bones[osso]
    mw = arm.matrix_world
    asse = (mw.to_3x3() @ (pb_h.matrix.to_3x3() @ Vector((0, 1, 0)))).normalized()
    q = Quaternion().slerp(asse.rotation_difference(Vector((0, 0, 1))), quanto)
    inv = mw.to_3x3().inverted()
    R = (inv @ q.to_matrix() @ mw.to_3x3()).to_4x4()
    h = pb_h.head.copy()
    pb_h.matrix = Matrix.Translation(h) @ R @ Matrix.Translation(-h) @ pb_h.matrix
    pb_h.keyframe_insert('rotation_quaternion', frame=bpy.context.scene.frame_current)
    bpy.context.view_layer.update()


def testa_dritta(quanto=0.85):
    """Le animazioni Quaternius tengono la testa china: dall'alto del gioco si vedeva solo la cima
    della testa, niente faccia. La testa torna quasi dritta (asse dell'osso verso l'alto), girata
    sempre dove guardava."""
    pb_h = arm.pose.bones['head']
    mw = arm.matrix_world
    asse = (mw.to_3x3() @ (pb_h.matrix.to_3x3() @ Vector((0, 1, 0)))).normalized()
    q = asse.rotation_difference(Vector((0, 0, 1)))
    q = Quaternion().slerp(q, quanto)
    inv = mw.to_3x3().inverted()
    R = (inv @ q.to_matrix() @ mw.to_3x3()).to_4x4()
    h = pb_h.head.copy()
    pb_h.matrix = Matrix.Translation(h) @ R @ Matrix.Translation(-h) @ pb_h.matrix
    pb_h.keyframe_insert('rotation_quaternion', frame=bpy.context.scene.frame_current)
    bpy.context.view_layer.update()


SOLO_VERSI = [int(x) for x in os.environ['VERSI'].split(',')] if os.environ.get('VERSI') else None

for nome, (az, n, versi, ciclo) in ANIM.items():
    arm.rotation_euler.z = 0
    act = trasferisci(src, arm, bpy.data.actions[az], 'mh_' + az, mappa)
    v0 = verso(arm, act, 0.5 if ciclo else 0.0)
    if nome == 'seduto':
        # seduti il davanti è dove vanno le ginocchia (le anche girate ingannano)
        arm.animation_data.action = act
        s.frame_set(int(act.frame_range[0]))
        bpy.context.view_layer.update()
        mw = arm.matrix_world
        d = Vector()
        for l in 'lr':
            d += (mw @ arm.pose.bones[f'calf_{l}'].head) - (mw @ arm.pose.bones[f'thigh_{l}'].head)
        v0 = math.atan2(d.y, d.x)
    print('VERSO', nome, round(math.degrees(v0), 1))
    arm.animation_data.action = act
    f0, f1 = act.frame_range
    # il passo resta sul posto: si toglie lo spostamento medio del bacino lungo il ciclo
    pb = arm.pose.bones['pelvis']
    if PROVA:
        n = 1
        versi = versi[1:2] if len(versi) > 1 else versi
    if os.environ.get('N'):
        n = int(os.environ['N'])
    if SOLO_VERSI:
        versi = [v_ for v_ in versi if v_ in SOLO_VERSI]
    info = {'n': n, 'versi': versi, 'ciclo': ciclo, 'bacino': {}}
    for alfa in versi:
        arm.rotation_euler.z = math.radians(-alfa) - v0
        arm.location.x = arm.location.y = 0
        centra = None  # seduti: lo spostamento che tiene la figura nel riquadro (uguale per tutto il verso)
        for i in range(n):
            # nei cicli l'ultimo fotogramma è uguale al primo: si prende il tratto [0, 1)
            t = i / n if ciclo else i / max(1, n - 1)
            s.frame_set(int(round(f0 + (f1 - f0) * t)))
            bpy.context.view_layer.update()
            if ancora is None:
                ancora = punto_px((0, 0, 0))
            # seduti: i piedi restano a terra (le animazioni Quaternius scendono sotto il pavimento)
            arm.location.z = 0
            if nome in ('seduto', 'siede'):
                bpy.context.view_layer.update()
                piedi = min((arm.matrix_world @ arm.pose.bones[f'foot_{l}'].head).z for l in 'lr')
                arm.location.z = CAVIGLIA - piedi
                bpy.context.view_layer.update()
                # le ginocchia vanno avanti e i piedi uscivano dal riquadro: la figura si centra fra
                # bacino e piedi (il gioco mette il bacino sopra la seduta, misurato dopo)
                if centra is None:
                    if nome == 'siede':
                        # sedersi finisce nella posa da seduti: lo stesso spostamento di «seduto»,
                        # preso dall'ultimo fotogramma, così nel passaggio la figura non salta
                        s.frame_set(int(f1))
                        bpy.context.view_layer.update()
                    mw_ = arm.matrix_world
                    bac = mw_ @ pb.head
                    pie = sum(((mw_ @ arm.pose.bones[f'foot_{l}'].head) for l in 'lr'), Vector()) / 2
                    m_ = (bac + pie) / 2
                    centra = Vector((-m_.x, -m_.y))
                    if nome == 'siede':
                        s.frame_set(int(round(f0 + (f1 - f0) * t)))
                        bpy.context.view_layer.update()
                arm.location.x, arm.location.y = centra
                bpy.context.view_layer.update()
            if nome in ('fermo', 'cammina'):
                # le spalle curve in avanti delle animazioni: la schiena alta si raddrizza a metà
                dritto('spine_03', 0.5)
                testa_dritta()
            if nome == 'fermo':
                # l'uomo ha le anche più strette: i piedi un po' più larghi delle anche
                stringi_gambe(1.15 if GENERE == 'femmina' else 1.4)
                bpy.context.view_layer.update()
                piedi = min((arm.matrix_world @ arm.pose.bones[f'foot_{l}'].head).z for l in 'lr')
                arm.location.z = CAVIGLIA - piedi
                bpy.context.view_layer.update()
            giri = correggi_braccia()
            if giri:
                print('BRACCIA', nome, alfa, i, giri)
            if i == n - 1 and nome in ('seduto', 'siede'):
                # dove sta il bacino (nel gioco va sopra la seduta)
                bw = gioco(arm.matrix_world @ pb.head)
                info['bacino'][alfa] = [round(bw[0], 2), round(bw[1], 2), round(bw[2], 2)]
            for st, objs in STRATI.items():
                for o in tutti:
                    o.is_holdout = o not in objs
                # i capi a disegni: nello strato 'b' si buca il colore di fondo, negli altri il disegno
                for m_ in bpy.data.materials:
                    if m_.node_tree and 'STRATO' in m_.node_tree.nodes:
                        m_.node_tree.nodes['STRATO'].outputs[0].default_value = 1.0 if st == 'b' else 0.0
                rendi(f'{OUT}/{nome}-{alfa}-{i:02d}-{st}.png')
                n_rese += 1
        print('FATTO', nome, alfa, n_rese, round(time.time() - t0))
    dati['anim'][nome] = info

dati['ancora'] = [round(ancora[0], 2), round(ancora[1], 2)]
with open(f'{OUT}/strati.json', 'w') as f:
    json.dump(dati, f, indent=1)
print('FINE', n_rese, 'immagini in', round(time.time() - t0), 's')
