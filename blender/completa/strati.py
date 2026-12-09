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
# largo abbastanza anche per chi è sdraiato in diagonale (svenire); i fogli si ritagliano lo stesso
LARG, ALT = 240, 272
# i pezzi della testa (corpo col viso, capelli, cappelli, occhiali) più fitti: il viso deve leggersi
# bene anche sui telefoni con lo schermo denso (le espressioni)
_P = os.environ.get('PEZZO') or ''
if os.environ.get('S'):
    S = float(os.environ['S'])
elif _P == 'corpo' or _P.split('-')[0] in ('capelli', 'hat', 'glasses', 'viso'):
    S = 5.6
LARG, ALT = int(round(LARG * S / 3.2)), int(round(ALT * S / 3.2))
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
    # il pugno: dalla carica al braccio teso (la prima metà del Jab), il gioco sceglie il fotogramma
    'pugno': ('Punch_Jab', 6, CAMMINA, False, 0.45),
    # svenire: da in piedi a terra (il gioco va avanti e indietro, anche per rialzarsi)
    'sviene': ('Death01', 8, CAMMINA, False),
    # con la valigia in mano (l'arrivo): il braccio destro giù, la valigia è un pezzo a sé che segue
    # la mano. Fogli a parte (<pezzo>~valigia): SOLO=valigia,valigiaferma
    'valigia': ('Walk_Loop', 12, CAMMINA, True),
    'valigiaferma': ('Idle_Loop', 4, CAMMINA, True),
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
# una luce morbida da davanti (dalla parte della telecamera) solo sulla pelle e sul viso: dall'alto
# il viso restava in ombra sotto la fronte
_fill = bpy.data.lights.new('viso', 'SUN')
_fill.energy = float(os.environ.get('LUCE_VISO', '2.2'))
_fill.angle = math.radians(40)
LUCE_VISO = bpy.data.objects.new('luce-viso', _fill)
LUCE_VISO.rotation_euler = cam.rotation_euler.copy()
s.collection.objects.link(LUCE_VISO)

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
# la luce del viso illumina solo pelle e occhi (collegamento delle luci di Cycles)
_pelle = bpy.data.collections.new('pelle')
for o_ in [corpo] + STRATI['viso']:
    _pelle.objects.link(o_)
LUCE_VISO.light_linking.receiver_collection = _pelle
def solo_in(m, nome):
    """Il materiale si vede solo nello strato `nome`; negli altri è bucato (Holdout)."""
    nt = m.node_tree
    out = next(n_ for n_ in nt.nodes if n_.bl_idname == 'ShaderNodeOutputMaterial')
    sh = out.inputs['Surface'].links[0].from_socket
    v = nt.nodes.new('ShaderNodeValue')
    v.name = 'NASCOSTO'
    ho = nt.nodes.new('ShaderNodeHoldout')
    mx = nt.nodes.new('ShaderNodeMixShader')
    nt.links.new(v.outputs[0], mx.inputs['Fac'])
    nt.links.new(sh, mx.inputs[1])
    nt.links.new(ho.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], out.inputs['Surface'])
    m['solo'] = nome


VALIGIA = None  # la valigia (PEZZO=valigia…), messa nella mano a ogni fotogramma
if PEZZO:
    import capi

    viso_ = STRATI['viso']
    maschere = [m for m in corpo.modifiers if m.type == 'MASK' and m.name.startswith('Delete.')]
    tenere = []
    if PEZZO.startswith('viso-'):
        # un umore del gioco (viso-felice…): la sola testa, con le unità di espressione MakeHuman;
        # il gioco la mette sopra il corpo, sotto capelli e cappelli
        import espressioni
        umore = PEZZO.split('-', 1)[1]
        espressioni.applica(corpo, viso_, umore)
        rossore = umore == 'imbarazzato'
        if rossore:
            # prima di tagliare via il corpo: la testa si misura sul corpo intero
            espressioni.guance(corpo)
        espressioni.solo_testa(corpo)
        for m_ in corpo.data.materials:
            solo_in(m_, 'labbra' if m_.name.endswith('.lips') else 'corpo')
            if rossore and not m_.name.endswith('.lips'):
                # le guance rosse sono uno strato a parte (colore dal gioco) che si posa sopra la pelle
                nt = m_.node_tree
                at = nt.nodes.new('ShaderNodeAttribute')
                at.attribute_name = 'motivo'
                mx = next(n_ for n_ in nt.nodes if n_.bl_idname == 'ShaderNodeMixShader' and n_.inputs['Fac'].links and n_.inputs['Fac'].links[0].from_node.name == 'NASCOSTO')
                v_ = nt.nodes['NASCOSTO']
                # nascosto = NASCOSTO per la pelle fuori dalle guance; nelle guance si vede solo nello strato «guance»
                g_ = nt.nodes.new('ShaderNodeValue')
                g_.name = 'GUANCE'
                sel = nt.nodes.new('ShaderNodeMix')
                sel.data_type = 'FLOAT'
                nt.links.new(at.outputs['Fac'], sel.inputs['Factor'])
                nt.links.new(v_.outputs[0], sel.inputs['A'])
                nt.links.new(g_.outputs[0], sel.inputs['B'])
                nt.links.new(sel.outputs['Result'], mx.inputs['Fac'])
        sopr = [o_ for o_ in viso_ if 'eyebrow' in o_.name]
        STRATI = {'corpo': [corpo], 'labbra': [corpo], 'sopracciglia': sopr, 'viso': [o_ for o_ in viso_ if o_ not in sopr]}
        if rossore:
            STRATI['guance'] = [corpo]
        fermi = []
    elif PEZZO == 'corpo':
        # pelle, labbra (colore loro, dal gioco), sopracciglia (del colore dei capelli) e occhi:
        # le labbra sono lo stesso oggetto della pelle, separate dal materiale Human.lips
        for m_ in corpo.data.materials:
            solo_in(m_, 'labbra' if m_.name.endswith('.lips') else 'corpo')
        sopr = [o_ for o_ in viso_ if 'eyebrow' in o_.name]
        STRATI = {'corpo': [corpo], 'labbra': [corpo], 'sopracciglia': sopr, 'viso': [o_ for o_ in viso_ if o_ not in sopr]}
        fermi = []
    elif PEZZO in ('valigia', 'valigia-viaggio'):
        # la valigia dell'arrivo (marrone) o quella da viaggio (blu con gli adesivi), tenuta per il
        # manico: lunga 22, spessa 8, alta 16; l'origine è il manico, la si mette sulla mano a ogni
        # fotogramma (sposta_valigia)
        import bmesh as bm_
        from comune import scatola, materiale
        viaggio = PEZZO == 'valigia-viaggio'
        guscio = materiale('valigia', '#2f6fb3' if viaggio else '#8a5a35', rugosita=0.45)
        bordo = materiale('bordo', '#c8cdd0' if viaggio else '#4a2f1c', rugosita=0.4, metallo=0.6 if viaggio else 0.0)
        pezzi_v = [scatola('valigia', 0, 0, -19, 22, 8, 16, guscio, smusso=1.4)]
        for sx in (-1, 1):
            for sz in (-18.2, -4.8):
                pezzi_v.append(scatola('angolo', sx * 10.2, 0, sz, 2.2, 8.4, 1.6, bordo, smusso=0.5))
        pezzi_v.append(scatola('cerniera', 0, 0, -11.4, 22.2, 8.2, 0.5, bordo, smusso=0.2))
        pezzi_v.append(scatola('manico', 0, 0, -3, 7, 1.6, 1.6, materiale('manico', '#2b2b2b', rugosita=0.6), smusso=0.6))
        for sx in (-3, 3):
            pezzi_v.append(scatola('attacco', sx, 0, -3.4, 1.2, 1.4, 1.2, bordo, smusso=0.3))
        if viaggio:
            import random as rnd_
            r_ = rnd_.Random(5)
            for k, col in enumerate(('#f2c94c', '#e8604c', '#ffffff', '#9bc47a', '#f39c12')):
                for sy in (-1, 1):
                    pezzi_v.append(scatola('adesivo', r_.uniform(-7, 7), sy * 4.05, -16 + r_.uniform(0, 9), 3.4, 0.2, 2.6, materiale('a%d' % k, col, rugosita=0.6), smusso=0.2))
        bpy.ops.object.select_all(action='DESELECT')
        for o_ in pezzi_v:
            o_.select_set(True)
        bpy.context.view_layer.objects.active = pezzi_v[0]
        # applica smussi e unisce: un oggetto solo, con l'origine sul manico
        for o_ in pezzi_v:
            bpy.context.view_layer.objects.active = o_
            for md in list(o_.modifiers):
                bpy.ops.object.modifier_apply(modifier=md.name)
        bpy.context.view_layer.objects.active = pezzi_v[0]
        bpy.ops.object.join()
        VALIGIA = pezzi_v[0]
        bpy.context.scene.cursor.location = (0, 0, 0)
        bpy.ops.object.origin_set(type='ORIGIN_CURSOR')
        STRATI, fermi = {'n': [VALIGIA]}, [corpo] + viso_
    elif PEZZO.startswith('capelli-'):
        # i capelli dietro le spalle li nasconde la maglietta di partenza (aderente come quasi tutte)
        STRATI, fermi = {'capelli': capelli}, [corpo] + viso_ + strati_v['maglietta']
    else:
        STRATI, tenere = capi.capo(PEZZO, corpo, arm, GENERE, strati_v)
        fermi = [corpo] + viso_
        # il dentro dei vestiti più scuro: da sdraiati, dall'orlo della maglia si vedeva un tubo
        # vuoto dello stesso colore; così è l'ombra dentro la stoffa
        fatti_ = set()
        for o_ in {o for v in STRATI.values() for o in v}:
            for m_ in (getattr(o_.data, 'materials', None) or []):
                if not m_ or m_.name in fatti_ or not m_.node_tree or 'Principled BSDF' not in m_.node_tree.nodes:
                    continue
                fatti_.add(m_.name)
                nt_ = m_.node_tree
                bc = nt_.nodes['Principled BSDF'].inputs['Base Color']
                geo = nt_.nodes.new('ShaderNodeNewGeometry')
                mx_ = nt_.nodes.new('ShaderNodeMix')
                mx_.data_type, mx_.blend_type = 'RGBA', 'MULTIPLY'
                if bc.links:
                    nt_.links.new(bc.links[0].from_socket, mx_.inputs[6])
                else:
                    mx_.inputs[6].default_value = bc.default_value
                mx_.inputs[7].default_value = (0.3, 0.3, 0.3, 1)
                nt_.links.new(geo.outputs['Backfacing'], mx_.inputs[0])
                nt_.links.new(mx_.outputs[2], bc)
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

ancora = punto_px((0, 0, 0))  # il punto a terra nel riquadro normale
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


def braccio_giu(l='r'):
    """Con la valigia: il braccio pende dritto lungo il fianco, appena fuori (il gomito non si
    piega), qualunque cosa facesse l'animazione."""
    mw = arm.matrix_world
    inv = mw.to_3x3().inverted()
    fuori = (mw @ arm.pose.bones[f'upperarm_{l}'].head) - (mw @ arm.pose.bones['spine_03'].head)
    fuori.z = 0
    giu = (Vector((0, 0, -1)) + fuori.normalized() * 0.12).normalized()
    for osso, fine in ((f'upperarm_{l}', f'lowerarm_{l}'), (f'lowerarm_{l}', f'hand_{l}')):
        pb_ = arm.pose.bones[osso]
        a_, b_ = mw @ pb_.head, mw @ arm.pose.bones[fine].head
        q = (b_ - a_).rotation_difference(giu)
        R = (inv @ q.to_matrix() @ mw.to_3x3()).to_4x4()
        h = pb_.head.copy()
        pb_.matrix = Matrix.Translation(h) @ R @ Matrix.Translation(-h) @ pb_.matrix
        pb_.keyframe_insert('rotation_quaternion', frame=bpy.context.scene.frame_current)
        bpy.context.view_layer.update()


_davanti_bacino = None


def sposta_valigia(l='r'):
    """La valigia per il manico nella mano, il lato lungo nel verso del passo."""
    global _davanti_bacino
    if VALIGIA is None:
        return
    mw = arm.matrix_world
    if _davanti_bacino is None:
        _davanti_bacino = (arm.data.bones['pelvis'].matrix_local.to_3x3().inverted() @ Vector((0, -1, 0))).normalized()
    av = mw.to_3x3() @ (arm.pose.bones['pelvis'].matrix.to_3x3() @ _davanti_bacino)
    av.z = 0
    av = av.normalized() if av.length > 1e-6 else Vector((0, -1, 0))
    mano = mw @ arm.pose.bones[f'hand_{l}'].head
    # la mano stringe il manico un po' sotto il polso
    VALIGIA.matrix_world = Matrix.Translation(mano + Vector((0, 0, -1.6))) @ Matrix.Rotation(math.atan2(av.y, av.x), 4, 'Z')
    bpy.context.view_layer.update()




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


def mani_sulle_cosce(quanto=1.0):
    """Seduti, le mani delle animazioni restano sospese sopra le ginocchia: ogni braccio gira dalla
    spalla (il gomito resta piegato com'era) finché la mano non si posa a metà coscia, sopra."""
    mw = arm.matrix_world
    for l in 'lr':
        pu = arm.pose.bones[f'upperarm_{l}']
        sp = mw @ pu.head
        mano = mw @ arm.pose.bones[f'hand_{l}'].head
        coscia = (mw @ arm.pose.bones[f'thigh_{l}'].head).lerp(mw @ arm.pose.bones[f'calf_{l}'].head, 0.62)
        meta = coscia + Vector((0, 0, 2.6))
        v1, v2 = mano - sp, meta - sp
        if v1.length < 1e-6 or v2.length < 1e-6:
            continue
        q = Quaternion().slerp(v1.rotation_difference(v2), quanto)
        inv = mw.to_3x3().inverted()
        R = (inv @ q.to_matrix() @ mw.to_3x3()).to_4x4()
        h = pu.head.copy()
        pu.matrix = Matrix.Translation(h) @ R @ Matrix.Translation(-h) @ pu.matrix
        pu.keyframe_insert('rotation_quaternion', frame=bpy.context.scene.frame_current)
        bpy.context.view_layer.update()


MENTO = math.radians(float(os.environ.get('MENTO', '30')))
_davanti_testa = None


def testa_dritta(quanto=0.85, mento=None):
    """Le animazioni Quaternius tengono la testa china: dall'alto del gioco si vedeva solo la cima
    della testa, niente faccia. La testa torna quasi dritta (asse dell'osso verso l'alto), girata
    sempre dove guardava."""
    global _davanti_testa
    pb_h = arm.pose.bones['head']
    mw = arm.matrix_world
    if _davanti_testa is None:
        # dove guarda il viso, nel riferimento dell'osso (a riposo MakeHuman guarda verso -Y)
        _davanti_testa = (arm.data.bones['head'].matrix_local.to_3x3().inverted() @ Vector((0, -1, 0))).normalized()
    asse = (mw.to_3x3() @ (pb_h.matrix.to_3x3() @ Vector((0, 1, 0)))).normalized()
    av = (mw.to_3x3() @ (pb_h.matrix.to_3x3() @ _davanti_testa))
    av.z = 0
    av = av.normalized() if av.length > 1e-6 else Vector((0, -1, 0))
    # il mento un po' su: la telecamera del gioco guarda dall'alto, così il viso le va incontro
    m = MENTO if mento is None else mento
    su = (Vector((0, 0, 1)) * math.cos(m) - av * math.sin(m)).normalized()
    q = asse.rotation_difference(su)
    q = Quaternion().slerp(q, quanto)
    inv = mw.to_3x3().inverted()
    R = (inv @ q.to_matrix() @ mw.to_3x3()).to_4x4()
    h = pb_h.head.copy()
    pb_h.matrix = Matrix.Translation(h) @ R @ Matrix.Translation(-h) @ pb_h.matrix
    pb_h.keyframe_insert('rotation_quaternion', frame=bpy.context.scene.frame_current)
    bpy.context.view_layer.update()


SOLO_VERSI = [int(x) for x in os.environ['VERSI'].split(',')] if os.environ.get('VERSI') else None

for nome, (az, n, versi, ciclo, *quanto) in ANIM.items():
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
    if quanto:
        # solo una parte dell'azione (il pugno fino al braccio teso)
        f1 = f0 + (f1 - f0) * quanto[0]
    # il passo resta sul posto: si toglie lo spostamento medio del bacino lungo il ciclo
    pb = arm.pose.bones['pelvis']
    if PROVA:
        n = 1
        versi = versi[1:2] if len(versi) > 1 else versi
    if os.environ.get('N'):
        n = int(os.environ['N'])
    if SOLO_VERSI:
        versi = [v_ for v_ in versi if v_ in SOLO_VERSI]
    info = {'n': n, 'versi': versi, 'ciclo': ciclo, 'bacino': {}, 'testa': {}}
    # chi sviene, fra in piedi e a terra, occupa più spazio: un riquadro suo, più grande, coi pixel
    # della stessa grandezza (la scala ortografica va col lato più lungo) e il suo punto a terra
    res0 = (s.render.resolution_x, s.render.resolution_y, cam.data.ortho_scale)
    if nome == 'sviene':
        s.render.resolution_x, s.render.resolution_y = int(LARG * 1.6), int(ALT * 1.3)
        cam.data.ortho_scale = res0[2] * max(s.render.resolution_x, s.render.resolution_y) / max(res0[0], res0[1])
        bpy.context.view_layer.update()
        info['cella'] = [s.render.resolution_x, s.render.resolution_y]
        info['ancora'] = list(punto_px((0, 0, 0)))
    for alfa in versi:
        arm.rotation_euler.z = math.radians(-alfa) - v0
        arm.location.x = arm.location.y = 0
        centra = None  # seduti: lo spostamento che tiene la figura nel riquadro (uguale per tutto il verso)
        for i in range(n):
            # nei cicli l'ultimo fotogramma è uguale al primo: si prende il tratto [0, 1)
            t = i / n if ciclo else i / max(1, n - 1)
            s.frame_set(int(round(f0 + (f1 - f0) * t)))
            bpy.context.view_layer.update()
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
            if nome == 'sviene':
                # a terra la figura usciva dal riquadro: si centra fra testa e piedi dell'ultimo
                # fotogramma (uguale per tutto il verso); il gioco la rimette a posto coi piedi
                # dell'inizio (in «bacino», come per le sedute)
                if centra is None:
                    # i punti estremi in piedi (primo fotogramma) e a terra (ultimo), sullo schermo
                    estremi = []
                    for fr_ in (f0, f1):
                        s.frame_set(int(fr_))
                        bpy.context.view_layer.update()
                        mw_ = arm.matrix_world
                        ossa = ['head', 'foot_l', 'foot_r', 'hand_l', 'hand_r']
                        for o_ in ossa:
                            estremi.append(Vector(gioco(mw_ @ arm.pose.bones[o_].head)))
                        estremi.append(Vector(gioco(mw_ @ arm.pose.bones['head'].head)) + Vector((0, 0, 12)))
                    px_ = [Vector(punto_px(tuple(e))) for e in estremi]
                    c_ = Vector(((min(v.x for v in px_) + max(v.x for v in px_)) / 2, (min(v.y for v in px_) + max(v.y for v in px_)) / 2))
                    # lo spostamento a terra che porta quel rettangolo al centro del riquadro (dal
                    # punto a terra, che sta in basso, la figura sdraiata usciva)
                    o0 = Vector(punto_px((0, 0, 0)))
                    jx = Vector(punto_px((1, 0, 0))) - o0
                    jy = Vector(punto_px((0, 1, 0))) - o0
                    voluto = Vector((s.render.resolution_x / 2, s.render.resolution_y / 2)) - c_
                    det = jx.x * jy.y - jx.y * jy.x
                    dx = (voluto.x * jy.y - voluto.y * jy.x) / det
                    dy = (jx.x * voluto.y - jx.y * voluto.x) / det
                    sh = g(dx, dy, 0) - g(0, 0, 0)
                    centra = Vector((sh.x, sh.y))
                    print('SVIENE', alfa, [tuple(round(c, 1) for c in v) for v in px_], tuple(round(c, 1) for c in c_), round(dx, 1), round(dy, 1))
                    s.frame_set(int(round(f0 + (f1 - f0) * t)))
                    bpy.context.view_layer.update()
                    s.frame_set(int(round(f0 + (f1 - f0) * t)))
                    bpy.context.view_layer.update()
                arm.location.x, arm.location.y = centra
                bpy.context.view_layer.update()
                if i == 0:
                    mw_ = arm.matrix_world
                    pw = gioco(sum(((mw_ @ arm.pose.bones[f'foot_{l}'].head) for l in 'lr'), Vector()) / 2)
                    info['bacino'][alfa] = [round(pw[0], 2), round(pw[1], 2), 0.0]
            if nome in ('fermo', 'cammina', 'pugno', 'valigia', 'valigiaferma'):
                # le spalle curve in avanti delle animazioni: la schiena alta si raddrizza a metà
                dritto('spine_03', 0.5)
                testa_dritta()
            if nome in ('seduto', 'siede'):
                # seduti la testa china e le mani sospese: testa su e mani posate sulle cosce (nel
                # sedersi a poco a poco, così l'ultimo fotogramma è già la posa da seduti)
                k_ = 1.0 if nome == 'seduto' else t
                dritto('spine_03', 0.5 * k_)
                testa_dritta(0.85 * k_)
                mani_sulle_cosce(k_)
            if nome == 'fermo':
                # l'uomo ha le anche più strette: i piedi un po' più larghi delle anche
                stringi_gambe(1.15 if GENERE == 'femmina' else 1.4)
                bpy.context.view_layer.update()
                piedi = min((arm.matrix_world @ arm.pose.bones[f'foot_{l}'].head).z for l in 'lr')
                arm.location.z = CAVIGLIA - piedi
                bpy.context.view_layer.update()
            if nome in ('valigia', 'valigiaferma'):
                braccio_giu('r')
            giri = correggi_braccia()
            if giri:
                print('BRACCIA', nome, alfa, i, giri)
            if nome in ('valigia', 'valigiaferma'):
                sposta_valigia('r')
            if i == n - 1 and nome == 'sviene':
                # dove finisce la testa, a terra: il gioco ci fa girare le stelline
                tw = gioco(arm.matrix_world @ arm.pose.bones['head'].head)
                info['testa'][alfa] = [round(tw[0], 2), round(tw[1], 2), round(tw[2], 2)]
            if i == n - 1 and nome in ('seduto', 'siede'):
                # dove sta il bacino (nel gioco va sopra la seduta)
                bw = gioco(arm.matrix_world @ pb.head)
                info['bacino'][alfa] = [round(bw[0], 2), round(bw[1], 2), round(bw[2], 2)]
            for st, objs in STRATI.items():
                for o in tutti:
                    o.is_holdout = o not in objs
                # i capi a disegni: nello strato 'b' si buca il colore di fondo, negli altri il disegno
                for m_ in bpy.data.materials:
                    if m_.node_tree and 'NASCOSTO' in m_.node_tree.nodes:
                        m_.node_tree.nodes['NASCOSTO'].outputs[0].default_value = 0.0 if m_.get('solo') == st else 1.0
                    if m_.node_tree and 'GUANCE' in m_.node_tree.nodes:
                        m_.node_tree.nodes['GUANCE'].outputs[0].default_value = 0.0 if st in ('guance', 'corpo') else 1.0  # la pelle resta intera sotto il rossore
                    if m_.node_tree and 'STRATO' in m_.node_tree.nodes:
                        m_.node_tree.nodes['STRATO'].outputs[0].default_value = 1.0 if st == 'b' else 0.0
                rendi(f'{OUT}/{nome}-{alfa}-{i:02d}-{st}.png')
                n_rese += 1
        print('FATTO', nome, alfa, n_rese, round(time.time() - t0))
    dati['anim'][nome] = info
    s.render.resolution_x, s.render.resolution_y, cam.data.ortho_scale = res0

dati['ancora'] = [round(ancora[0], 2), round(ancora[1], 2)]
with open(f'{OUT}/strati.json', 'w') as f:
    json.dump(dati, f, indent=1)
print('FINE', n_rese, 'immagini in', round(time.time() - t0), 's')
