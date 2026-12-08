# Le espressioni del viso (gli umori del gioco: felice, sorpreso, triste, arrabbiato, imbarazzato)
# dalle unità di espressione di MakeHuman: deformazioni del corpo (shape key) che non hanno bisogno
# di uno scheletro del viso. Sopracciglia e ciglia (maglie a parte) seguono la pelle più vicina.
import os, sys, glob
import bpy
from mathutils import Vector
from mathutils.kdtree import KDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mh import TargetService

UNITA = None


def _cartella():
    import bl_ext.user_default.mpfb as m
    return os.path.join(os.path.dirname(m.__file__), 'data', 'targets', 'expression', 'units', 'caucasian')


# per ogni umore, le unità e quanto (0..1); sinistra e destra insieme dove serve
def _ambo(nome, w):
    return {nome.replace('*', 'left'): w, nome.replace('*', 'right'): w}


UMORI = {
    # più marcate del vero: sul telefono il viso è piccolo e l'umore deve leggersi al volo
    'felice': {'mouth-corner-puller': 1.5, 'mouth-elevation': 0.35, 'mouth-open': 0.2, **_ambo('eye-*-slit', 0.55), **_ambo('eyebrows-*-extern-up', 0.5)},
    'sorpreso': {**_ambo('eyebrows-*-up', 1.6), **_ambo('eye-*-opened-up', 1.3), 'mouth-open': 0.9},
    'triste': {**_ambo('eyebrows-*-inner-up', 1.7), 'mouth-depression': 1.4, **_ambo('eye-*-slit', 0.35)},
    'arrabbiato': {**_ambo('eyebrows-*-down', 1.8), 'mouth-depression-retraction': 1.0, 'mouth-compression': 0.6, **_ambo('nose-*-elevation', 1.0), **_ambo('nose-*-dilatation', 0.9), **_ambo('eye-*-slit', 0.6)},
    'imbarazzato': {'mouth-corner-puller': 0.7, 'mouth-compression': 0.4, **_ambo('eyebrows-*-inner-up', 1.0), **_ambo('eye-*-slit', 0.3)},
}


def applica(corpo, figli, umore):
    """Mette sul corpo le unità dell'umore e sposta sopracciglia e ciglia con la pelle."""
    dove = _cartella()
    me = corpo.data
    if not me.shape_keys:
        corpo.shape_key_add(name='Basis', from_mix=False)
    base = [v.co.copy() for v in me.vertices]
    for nome, w in UMORI[umore].items():
        f = os.path.join(dove, nome + '.target.gz')
        TargetService.load_target(corpo, f, weight=w, name='espr-' + nome)
    bpy.context.view_layer.update()
    # lo spostamento di ogni vertice del corpo (mix delle shape key, senza scheletro né maschere)
    kb = me.shape_keys.key_blocks
    rif = kb[0]
    spost = [Vector() for _ in me.vertices]
    for k in kb:
        if k.name.startswith('espr-') and k.value > 0:
            for i, (a, b) in enumerate(zip(k.data, rif.data)):
                d = a.co - b.co
                if d.length_squared > 1e-12:
                    spost[i] += d * k.value
    import capi
    mwc = corpo.matrix_world
    rot = mwc.to_3x3()
    # le posizioni vere (con la corporatura): sopracciglia e ciglia stanno lì, non sul corpo base
    for k in kb:
        if k.name.startswith('espr-'):
            k.mute = True
    vere = capi.pelle(corpo)
    for k in kb:
        if k.name.startswith('espr-'):
            k.mute = False
    kd = KDTree(len(vere))
    for i, p in enumerate(vere):
        kd.insert(p, i)
    kd.balance()
    for o in figli:
        if not o.data.shape_keys:
            o.shape_key_add(name='Basis', from_mix=False)
        sk = o.shape_key_add(name='espr', from_mix=False)
        mwo = o.matrix_world
        inv = mwo.to_3x3().inverted()
        for v, d in zip(o.data.vertices, sk.data):
            vicini = kd.find_n(mwo @ v.co, 3)
            tot = Vector()
            pesi = 0.0
            for _, i, dist in vicini:
                w = 1.0 / max(dist, 1e-3)
                tot += (rot @ spost[i]) * w
                pesi += w
            d.co = v.co + inv @ (tot / max(pesi, 1e-9))
        sk.value = 1.0
    print('UMORE', umore, {k.name: round(k.value, 2) for k in kb if k.name.startswith('espr-')})


def solo_testa(corpo):
    """Del corpo resta solo la testa (il resto lo disegna il pezzo del corpo, sotto)."""
    g = corpo.vertex_groups.get('head')
    m = corpo.modifiers.new('solo-testa', 'MASK')
    m.vertex_group = g.name
    m.threshold = 0.35


def guance(corpo):
    """Le guance (per il rossore): pelle davanti al viso, fra naso e orecchie, all'altezza degli zigomi."""
    import capi
    T = capi.testa(corpo)  # misurata a maschere spente: con le maschere gli indici non tornano
    a = corpo.data.attributes.get('motivo') or corpo.data.attributes.new('motivo', 'FLOAT', 'POINT')
    vals = []
    for p in capi.pelle(corpo):
        u = (p - T.c)
        # sotto gli zigomi e lontano dagli occhi; sfumata verso il bordo, non una macchia piena
        dx = (abs(u.x) - 0.46 * T.r.x) / (0.28 * T.r.x)
        dz = (u.z + 0.3 * T.r.z) / (0.16 * T.r.z)
        d2 = dx * dx + dz * dz
        vals.append(max(0.0, 1.0 - d2) ** 1.5 if u.y < -0.45 * T.r.y else 0.0)
    a.data.foreach_set('value', vals)
