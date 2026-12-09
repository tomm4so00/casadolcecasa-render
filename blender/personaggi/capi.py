# Il registro dei capi del gioco in Blender: per ogni pezzo (slot-stile o slot-id del catalogo) una
# funzione che veste il corpo e restituisce gli strati del pezzo ({'a': oggetti tinti col colore,
# 'b': col secondo colore, 'n': non tinti}) e le maschere della pelle da tenere accese (la pelle
# coperta da QUEL capo; quelle degli altri capi si spengono, perché nel gioco gli altri capi cambiano).
#
# I disegni sulla stoffa (righe, quadri, stelle, numeri…) sono una «maschera» per vertice (attributo
# 'motivo', 0 = colore, 1 = secondo colore) calcolata qui in Python sulla posa di partenza. Lo stesso
# oggetto sta negli strati 'a' e 'b': in ognuno la parte dell'altro colore è bucata (Holdout), e
# strati.py sceglie quale col valore STRATO del materiale.
#
# Coordinate: unità del gioco, il corpo è alto 68; MakeHuman guarda verso -Y, +X è la sua sinistra.
import os, sys, glob, math, random
import bpy, bmesh
import numpy as np
from mathutils import Vector, Matrix
from mathutils.kdtree import KDTree

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from comune import srgb
import vestiti
from mh import HumanService, DATI

NEUTRO = '#d9d9d9'


# ---------------------------------------------------------------- materiali
def neutra(nome, asset=None, usa_diffuse=False, contrasto=(0.55, 1.1), rug=0.85):
    """Stoffa chiara senza colore (lo dà il gioco): pieghe e rilievo della texture dell'asset, se c'è."""
    if asset:
        m = vestiti.stoffa(nome, NEUTRO, DATI + 'clothes/' + asset, asset, usa_diffuse=usa_diffuse, contrasto=contrasto, rug=rug)
        b = m.node_tree.nodes['Principled BSDF']
        for l in list(b.inputs['Alpha'].links):
            m.node_tree.links.remove(l)
        return m
    m = bpy.data.materials.new(nome)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*srgb(NEUTRO), 1)
    b.inputs['Roughness'].default_value = rug
    return m


def lucida(nome, rug=0.25, metallo=0.0):
    """Materiale liscio (pelle lucida, plastica, metallo): chiaro, il colore lo dà il gioco."""
    m = neutra(nome, rug=rug)
    m.node_tree.nodes['Principled BSDF'].inputs['Metallic'].default_value = metallo
    return m


def fisso(nome, colore, rug=0.6, metallo=0.0):
    """Materiale col suo colore vero, per gli strati «n» (camicia bianca, lenti, fibbie)."""
    m = bpy.data.materials.new(nome)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*srgb(colore), 1)
    b.inputs['Roughness'].default_value = rug
    b.inputs['Metallic'].default_value = metallo
    return m


def con_motivo(m):
    """Il materiale si buca dove il motivo è dell'altro strato: fac = |motivo − STRATO|."""
    nt = m.node_tree
    n, L = nt.nodes, nt.links
    if 'STRATO' in n:
        return m
    out = n['Material Output']
    sh = out.inputs['Surface'].links[0].from_socket
    at = n.new('ShaderNodeAttribute')
    at.attribute_name = 'motivo'
    # il confine netto a metà (fra due vertici di colore diverso), non una sfumatura lunga un lato
    netto = n.new('ShaderNodeMapRange')
    netto.inputs['From Min'].default_value = 0.42
    netto.inputs['From Max'].default_value = 0.58
    netto.clamp = True
    L.new(at.outputs['Fac'], netto.inputs['Value'])
    st = n.new('ShaderNodeValue')
    st.name = 'STRATO'
    st.outputs[0].default_value = 0.0
    d = n.new('ShaderNodeMath')
    d.operation = 'SUBTRACT'
    L.new(netto.outputs['Result'], d.inputs[0])
    L.new(st.outputs[0], d.inputs[1])
    a = n.new('ShaderNodeMath')
    a.operation = 'ABSOLUTE'
    L.new(d.outputs[0], a.inputs[0])
    ho = n.new('ShaderNodeHoldout')
    mx = n.new('ShaderNodeMixShader')
    L.new(a.outputs[0], mx.inputs['Fac'])
    L.new(sh, mx.inputs[1])
    L.new(ho.outputs[0], mx.inputs[2])
    L.new(mx.outputs[0], out.inputs['Surface'])
    return m


def metti(objs, m):
    for o in objs:
        o.data.materials.clear()
        o.data.materials.append(m)


# ---------------------------------------------------------------- vestiti MakeHuman
def asset(nome, corpo):
    """Un vestito MakeHuman sul corpo, diviso nei suoi pezzi staccati."""
    prima = set(bpy.data.objects)
    HumanService.add_mhclo_asset(glob.glob(DATI + f'clothes/{nome}/*.mhclo')[0], corpo, asset_type='Clothes', subdiv_levels=1)
    o = [x for x in bpy.data.objects if x not in prima and x.type == 'MESH'][0]
    return vestiti.separa(o)


def centro(o):
    return sum((o.matrix_world @ Vector(v) for v in o.bound_box), Vector()) / 8


def sopra_vita(pezzi, z=39.0):
    """Le parti sopra la vita (maglie) e sotto (pantaloni), dal centro di ogni parte."""
    su = [p for p in pezzi if centro(p).z > z]
    giu = [p for p in pezzi if centro(p).z <= z]
    return su, giu


def butta(objs):
    for o in objs:
        bpy.data.objects.remove(o)


def unisci(objs):
    """Più oggetti in uno (stesso modificatore di scheletro)."""
    if len(objs) == 1:
        return objs[0]
    for x in bpy.context.selected_objects:
        x.select_set(False)
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    return objs[0]


def copia(o, nome):
    c = o.copy()
    c.data = o.data.copy()
    c.name = nome
    bpy.context.scene.collection.objects.link(c)
    return c


# ---------------------------------------------------------------- geometria nella posa di partenza
def mondo(o):
    mw = o.matrix_world
    return [mw @ v.co for v in o.data.vertices]


def cancella(o, via):
    """Cancella i vertici per cui via(p) è vero (p nel mondo)."""
    mw = o.matrix_world
    bm = bmesh.new()
    bm.from_mesh(o.data)
    togli = [v for v in bm.verts if via(mw @ v.co)]
    bmesh.ops.delete(bm, geom=togli, context='VERTS')
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()


def sposta(o, f):
    """Sposta ogni vertice: p (mondo), n (normale nel mondo) → nuovo p."""
    mw = o.matrix_world
    mi = mw.inverted()
    rot = mw.to_3x3().normalized()
    nuovi = []
    for v in o.data.vertices:
        p = mw @ v.co
        n = (rot @ v.normal).normalized()
        nuovi.append(mi @ f(p, n))
    for v, c in zip(o.data.vertices, nuovi):
        v.co = c
    o.data.update()


def motivo(o, f, giri=3, lato_min=0.12):
    """La maschera del disegno: f(p, n) → 0..1 per ogni vertice (p e n nel mondo, posa di partenza).
    I lati a cavallo di due colori si dividono (giri volte, finché sono più lunghi di lato_min): il
    confine, che il materiale rende netto a metà, segue il disegno e non gli scalini della stoffa."""
    mw = o.matrix_world
    rot = mw.to_3x3().normalized()

    def valuta():
        return [float(f(mw @ v.co, (rot @ v.normal).normalized())) for v in o.data.vertices]
    vals = valuta()
    sc = mw.to_scale()[0]
    for _ in range(giri):
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bm.verts.ensure_lookup_table()
        conf = [e for e in bm.edges
                if abs(vals[e.verts[0].index] - vals[e.verts[1].index]) > 0.5 and e.calc_length() * sc > lato_min]
        if not conf:
            bm.free()
            break
        bmesh.ops.subdivide_edges(bm, edges=conf, cuts=1, use_grid_fill=True)
        bm.to_mesh(o.data)
        bm.free()
        o.data.update()
        vals = valuta()
    a = o.data.attributes.get('motivo') or o.data.attributes.new('motivo', 'FLOAT', 'POINT')
    a.data.foreach_set('value', vals)
    o.data.update()


def infittisci(o, tagli=1):
    """Più vertici, per i disegni piccoli (stelle, numeri): suddivide senza cambiare la forma."""
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=tagli, use_grid_fill=True)
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()


def pelle(corpo):
    """Le posizioni vere dei vertici del corpo (nel mondo): con le deformazioni della corporatura
    (shape key di MakeHuman), a maschere spente. v.co da solo è il corpo base di MakeHuman, che ha
    altre misure: le zone calcolate lì finivano altrove (le guance sulla fronte)."""
    mk = [m for m in corpo.modifiers if m.type == 'MASK']
    vecchi = [m.show_viewport for m in mk]
    for m in mk:
        m.show_viewport = False
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    ev = corpo.evaluated_get(dg)
    me = ev.to_mesh()
    mw = corpo.matrix_world
    pts = [mw @ v.co for v in me.vertices]
    ev.to_mesh_clear()
    for m, v in zip(mk, vecchi):
        m.show_viewport = v
    bpy.context.view_layer.update()
    assert len(pts) == len(corpo.data.vertices)
    return pts


def ripara_maschera(corpo, gruppo, objs, d=1.6, dove=None):
    """Dopo aver tagliato un capo (maniche, buchi) la pelle torna visibile dove il capo non c'è più:
    resta nascosta solo vicino ai vertici rimasti."""
    if gruppo not in corpo.vertex_groups:
        return
    g = corpo.vertex_groups[gruppo]
    pts = [p for o in objs for p in mondo(o)]
    kd = KDTree(len(pts))
    for i, p in enumerate(pts):
        kd.insert(p, i)
    kd.balance()
    pp = pelle(corpo)
    via = []
    for v in corpo.data.vertices:
        if any(x.group == g.index and x.weight > 0 for x in v.groups):
            if dove is not None and not dove(pp[v.index]):
                continue
            _, _, dist = kd.find(pp[v.index])
            if dist is None or dist > d:
                via.append(v.index)
    g.remove(via)


def nascondi(corpo, gruppo, dove):
    """Aggiunge alla maschera del capo la pelle dove(p) (posa di partenza): sotto le gonne e i
    leggings le gambe non devono bucare la stoffa."""
    g = corpo.vertex_groups.get(gruppo) or corpo.vertex_groups.new(name=gruppo)
    pp = pelle(corpo)
    g.add([i for i, p in enumerate(pp) if dove(p)], 1.0, 'REPLACE')


def pesi_da(o, sorgente):
    """Copia i pesi dello scheletro dal vertice più vicino di `sorgente` (per i pezzi aggiunti)."""
    sp = mondo(sorgente)
    kd = KDTree(len(sp))
    for i, p in enumerate(sp):
        kd.insert(p, i)
    kd.balance()
    nomi = {g.index: g.name for g in sorgente.vertex_groups}
    for g in sorgente.vertex_groups:
        if g.name not in o.vertex_groups:
            o.vertex_groups.new(name=g.name)
    for v, p in zip(o.data.vertices, mondo(o)):
        _, i, _ = kd.find(p)
        for x in sorgente.data.vertices[i].groups:
            o.vertex_groups[nomi[x.group]].add([v.index], x.weight, 'REPLACE')
    arm = next((m.object for m in sorgente.modifiers if m.type == 'ARMATURE'), None)
    # figlio dello scheletro come i vestiti: i vertici restano dove sono nel mondo
    if arm is not None and o.parent is None:
        o.parent = arm
        o.matrix_parent_inverse = arm.matrix_world.inverted()
    if arm and not any(m.type == 'ARMATURE' for m in o.modifiers):
        md = o.modifiers.new('Armature', 'ARMATURE')
        md.object = arm


def nuovo(nome, bm, sorgente=None, osso=None, arm=None):
    """Un oggetto da un bmesh (coordinate nel mondo): pesi copiati da `sorgente`, o rigido su un osso."""
    me = bpy.data.meshes.new(nome)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(nome, me)
    bpy.context.scene.collection.objects.link(o)
    for p in me.polygons:
        p.use_smooth = True
    if sorgente is not None:
        pesi_da(o, sorgente)
    elif osso:
        # rigido su un osso, ma legato come i vestiti (tutto il peso su quell'osso): il figlio di un
        # osso prendeva anche la scala dello scheletro e finiva enorme e fuori posto
        g = o.vertex_groups.new(name=osso)
        g.add([v.index for v in me.vertices], 1.0, 'REPLACE')
        o.parent = arm
        o.matrix_parent_inverse = arm.matrix_world.inverted()
        md = o.modifiers.new('Armature', 'ARMATURE')
        md.object = arm
    return o


def estrudi_collo(o, zmin, alto, fuori):
    """Allunga lo scollo: in su (dolcevita) o in fuori (colletto). Il bordo più alto del capo."""
    bm = bmesh.new()
    bm.from_mesh(o.data)
    mw = o.matrix_world
    mi = mw.inverted()
    bordo = [e for e in bm.edges if e.is_boundary and all((mw @ v.co).z > zmin and abs((mw @ v.co).x) < 6 for v in e.verts)]
    vs = {v for e in bordo for v in e.verts}
    c = sum((mw @ v.co for v in vs), Vector()) / max(1, len(vs))
    dentro = [mw @ v.co for v in vs]
    r = bmesh.ops.extrude_edge_only(bm, edges=bordo)
    fuori_ = []
    for v in [g for g in r['geom'] if isinstance(g, bmesh.types.BMVert)]:
        p = mw @ v.co
        d = Vector((p.x - c.x, p.y - c.y, 0))
        d = d.normalized() if d.length > 1e-6 else Vector((0, -1, 0))
        v.co = mi @ (p + d * fuori + Vector((0, 0, alto)))
        fuori_.append(mw @ v.co)
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()
    return dentro, fuori_


def fra_i_giri(dentro, fuori):
    """Il colletto aggiunto da estrudi_collo: i punti fra il giro dello scollo e quello nuovo."""
    kd = []
    for pts in (dentro, fuori):
        k = KDTree(max(1, len(pts)))
        for i, p in enumerate(pts):
            k.insert(p, i)
        k.balance()
        kd.append(k)
    largo = sum(((a - b).length for a, b in zip(dentro, fuori)), 0.0) / max(1, min(len(dentro), len(fuori)))
    largo = max(largo, 0.5)
    return lambda p: kd[0].find(p)[2] + kd[1].find(p)[2] < largo * 1.25


def vicino_ai_bordi(o, zmin=-1e9):
    """Distanza di ogni punto dal bordo aperto del capo più vicino (per bordini e orli)."""
    bm = bmesh.new()
    bm.from_mesh(o.data)
    mw = o.matrix_world
    bordo = [mw @ v.co for v in bm.verts if v.is_boundary and (mw @ v.co).z > zmin]
    bm.free()
    kd = KDTree(max(1, len(bordo)))
    for i, p in enumerate(bordo):
        kd.insert(p, i)
    kd.balance()
    return lambda p: kd.find(p)[2] if bordo else 1e9


def sul_davanti(o, x, z):
    """Il punto della superficie del capo davanti, in (x, z): un raggio da davanti verso la schiena."""
    from mathutils.bvhtree import BVHTree
    dg = bpy.context.evaluated_depsgraph_get()
    bvh = BVHTree.FromObject(o, dg)
    mi = o.matrix_world.inverted()
    hit = bvh.ray_cast(mi @ Vector((x, -30, z)), (mi.to_3x3() @ Vector((0, 1, 0))).normalized())
    return None if hit[0] is None else o.matrix_world @ hit[0]


# ---------------------------------------------------------------- disegni (maschere)
def quadri(passo, riga):
    """Scozzese: righe orizzontali e verticali larghe, più una sottile in mezzo."""
    def f(p, n):
        u = (p.x + 100) % passo
        w = (p.z + 100) % passo
        larga = u < riga or w < riga
        sottile = abs(u - passo / 2) < 0.2 or abs(w - passo / 2) < 0.2
        return 1.0 if (larga or sottile) else 0.0
    return f


def macchie(seme, scala, soglia):
    """Macchie a caso (mimetico): rumore liscio fatto di onde."""
    rnd = random.Random(seme)
    onde = [(Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-1, 1))).normalized() / scala, rnd.uniform(0, 6.28)) for _ in range(9)]
    return lambda p, n: 1.0 if sum(math.sin(d.dot(p) + f) for d, f in onde) / 3 > soglia else 0.0


def davanti(n, soglia=0.3):
    return n.y < -soglia


def poligono(punti):
    """Dentro un poligono (lista di (x, z)), regola pari-dispari."""
    def dentro(x, z):
        c = False
        j = len(punti) - 1
        for i in range(len(punti)):
            xi, zi = punti[i]
            xj, zj = punti[j]
            if (zi > z) != (zj > z) and x < (xj - xi) * (z - zi) / (zj - zi + 1e-12) + xi:
                c = not c
            j = i
        return c
    return dentro


def stella(cx, cz, r, punte=5):
    pts = []
    for i in range(2 * punte):
        a = math.pi * i / punte
        rr = r if i % 2 == 0 else 0.42 * r
        pts.append((cx + rr * math.sin(a), cz + rr * math.cos(a)))
    return poligono(pts)


def cifra(car, x0, z0, h):
    """Una cifra a segmenti, alta h, con l'angolo in basso a sinistra in (x0, z0) VISTO DI FRONTE
    (la sinistra di chi guarda è il −X... cioè +X del personaggio va a destra: u = −x)."""
    seg = {'0': 'abcdef', '1': 'bc', '2': 'abged', '3': 'abgcd', '4': 'fgbc', '5': 'afgcd', '6': 'afgedc', '7': 'abc', '8': 'abcdefg', '9': 'abcdfg'}[car]
    w = h * 0.55
    s = h * 0.17
    rett = {
        'a': (0, h - s, w, h), 'b': (w - s, h / 2, w, h), 'c': (w - s, 0, w, h / 2),
        'd': (0, 0, w, s), 'e': (0, 0, s, h / 2), 'f': (0, h / 2, s, h), 'g': (0, h / 2 - s / 2, w, h / 2 + s / 2),
    }

    def dentro(x, z):
        u, v = x - x0, z - z0
        return any(a <= u <= c and b <= v <= d for a, b, c, d in (rett[k] for k in seg))
    return dentro


def con_strati(o, f, extra_a=(), extra_b=()):
    """Oggetto col motivo: sta in 'a' e in 'b', ognuno bucato dove c'è l'altro."""
    motivo(o, f)
    for m in o.data.materials:
        con_motivo(m)
    return {'a': [o, *extra_a], 'b': [o, *extra_b]}


# ---------------------------------------------------------------- maglie
def maglietta(genere, sv):
    """La maglietta di partenza (già addosso, strato 'maglietta' di vestiti.veste)."""
    return sv['maglietta'][0], 'Delete.' + vestiti.COMPLETO[genere]


def maniche_lunghe(corpo):
    su, giu = sopra_vita(asset('male_casualsuit02', corpo))
    butta(giu)
    o = unisci(su)
    metti([o], neutra('m-lunghe', 'male_casualsuit02', usa_diffuse=False, contrasto=(0.5, 1.15)))
    return o, 'Delete.male_casualsuit02'


def camicia(corpo):
    su, giu = sopra_vita(asset('male_casualsuit03', corpo))
    butta(giu)
    o = unisci(su)
    metti([o], neutra('camicia', 'male_casualsuit03', usa_diffuse=False, contrasto=(0.5, 1.15)))
    return o, 'Delete.male_casualsuit03'


def infittisci_dove(o, dove, tagli=1, giri=1):
    """Come infittisci, ma solo i lati coi due vertici dove(p): un taglio pulito senza appesantire il resto."""
    mw = o.matrix_world
    for _ in range(giri):
        bm = bmesh.new()
        bm.from_mesh(o.data)
        ed = [e for e in bm.edges if all(dove(mw @ v.co) for v in e.verts)]
        if ed:
            bmesh.ops.subdivide_edges(bm, edges=ed, cuts=tagli, use_grid_fill=True)
        bm.to_mesh(o.data)
        bm.free()
    o.data.update()


def scollo_v(o, profondo=5.0, largo=3.0, ztop=57.5):
    # prima più fitta attorno alla V: il taglio segue le due linee e non gli scalini della stoffa
    zb = ztop - profondo
    infittisci_dove(o, lambda p: p.y < -1 and p.z > zb - 1.5 and abs(p.x) < largo * 1.6 + 1, tagli=1, giri=2)
    cancella(o, lambda p: p.y < -2 and p.z > zb and abs(p.x) < largo * (p.z - zb) / profondo)


def t_plain(corpo, arm, genere, sv):
    o, g = maglietta(genere, sv)
    return {'a': [o]}, [g]


def t_print(corpo, arm, genere, sv):
    o, g = maglietta(genere, sv)
    infittisci(o)
    stelle = [stella(0.0, 48.0, 4.4), stella(4.8, 52.5, 1.1), stella(-4.6, 43.8, 1.0)]
    return con_strati(o, lambda p, n: 1.0 if davanti(n) and any(s(p.x, p.z) for s in stelle) else 0.0), [g]


def t_stripes(corpo, arm, genere, sv):
    o, g = maniche_lunghe(corpo)
    infittisci(o, 2)
    # righe orizzontali dal petto in giù, anche sulle maniche; spalle e scollo del colore di fondo
    return con_strati(o, lambda p, n: 1.0 if p.z < 53.5 and (p.z % 2.4) < 1.1 else 0.0), [g]


def t_xmas(corpo, arm, genere, sv):
    o, g = maniche_lunghe(corpo)
    infittisci(o)

    def f(p, n):
        # due fasce chiare, in mezzo un'onda a zigzag, fiocchi di neve in alto
        if 51.2 < p.z < 51.9 or 41.6 < p.z < 42.3:
            return 1.0
        zz = 46.6 + 1.1 * (abs(((p.x + 50) % 3.0) - 1.5) - 0.75)
        if abs(p.z - zz) < 0.45:
            return 1.0
        if 53.0 < p.z < 55.6:
            u = (p.x + 50) % 3.4
            return 1.0 if (abs(u - 1.7) < 0.22 and abs(p.z - 54.3) < 1.1) or (abs(p.z - 54.3) < 0.22 and abs(u - 1.7) < 1.1) else 0.0
        return 0.0
    return con_strati(o, f), [g]


def t_sweater(corpo, arm, genere, sv):
    o, g = maniche_lunghe(corpo)
    estrudi_collo(o, 55.0, 3.0, 0.2)  # dolcevita
    infittisci(o)

    def treccia(p, n):
        # trecce verticali (secondo colore, più scuro) su davanti e dietro
        if abs(p.x) > 7.5:
            return 0.0
        u = (p.x + 50) % 3.2
        onda = 0.55 * math.sin(p.z * 2.2)
        return 1.0 if abs(u - 1.6 - onda) < 0.3 or abs(u - 1.6 + onda) < 0.3 else 0.0
    return con_strati(o, treccia), [g]


def attorno_al_braccio(arm):
    """L'angolo di un punto attorno all'asse del braccio (ossa nella posa di partenza): 0 sul
    davanti, pi/2 sul fuori. None lontano dalle braccia. Per le righe che corrono lungo le maniche."""
    mw = arm.matrix_world
    B = arm.data.bones
    seg = []
    for l in ('l', 'r'):
        a, b, c = (mw @ B[n + '_' + l].head_local for n in ('upperarm', 'lowerarm', 'hand'))
        seg += [(a, b), (b, c)]

    def ang(p):
        best = None
        for a, b in seg:
            ab = b - a
            t = max(0.0, min(1.0, (p - a).dot(ab) / ab.length_squared))
            q = a + ab * t
            if best is None or (p - q).length < best[0]:
                best = ((p - q).length, q, ab.normalized(), t)
        d, q, ax, t = best
        if d > 3.5 or t <= 0.0:
            return None
        r = p - q
        r -= ax * r.dot(ax)
        avanti = Vector((0, -1, 0)) - ax * (-ax.y)
        fuori = Vector((1 if p.x > 0 else -1, 0, 0))
        fuori -= ax * ax.dot(fuori)
        return math.atan2(r.dot(fuori.normalized()), r.dot(avanti.normalized()))
    return ang


def t_sport(corpo, arm, genere, sv):
    o, g = maniche_lunghe(corpo)
    infittisci(o)
    giro = attorno_al_braccio(corpo.parent or arm)

    def f(p, n):
        # due righe lungo le maniche, fra il davanti e il fuori, dalla spalla al polso
        if abs(p.x) > 7.5:
            a = giro(p)
            if a is not None:
                return 1.0 if 0.62 < a < 0.9 or 1.08 < a < 1.36 else 0.0
        # la cerniera
        return 1.0 if davanti(n) and abs(p.x) < 0.22 else 0.0
    return con_strati(o, f), [g]

def t_jersey(corpo, arm, genere, sv):
    o, g = maglietta(genere, sv)
    scollo_v(o, profondo=4.5, largo=2.8)
    ripara_maschera(corpo, g, [o], d=0.8)  # nella V la pelle
    infittisci(o)
    d1 = cifra('1', -3.4, 43.6, 5.6)
    d0 = cifra('0', 0.4, 43.6, 5.6)

    def f(p, n):
        if abs(p.x) > 10.2:
            return 1.0  # fondo delle maniche del secondo colore
        if davanti(n) and (d1(p.x, p.z) or d0(p.x, p.z)):
            return 1.0
        return 0.0
    return con_strati(o, f), [g]


def t_polo(corpo, arm, genere, sv):
    o, g = maglietta(genere, sv)
    colletto = fra_i_giri(*estrudi_collo(o, 55.0, 0.7, 1.5))
    infittisci(o)

    def f(p, n):
        if colletto(p):
            return 1.0  # il colletto
        if davanti(n) and abs(p.x) < 0.4 and 51 < p.z < 56:
            return 1.0  # l'abbottonatura
        return 0.0
    return con_strati(o, f), [g]


def t_tank(corpo, arm, genere, sv):
    o, g = maglietta(genere, sv)
    infittisci_dove(o, lambda p: abs(abs(p.x) - 7.0) < 1.5 and p.z < 58, tagli=1, giri=2)
    cancella(o, lambda p: abs(p.x) > 7.0 and p.z < 57)
    scollo_v(o, profondo=3.0, largo=3.6)
    # dopo lo scollo: nella V si vede la pelle, non l'interno della schiena
    ripara_maschera(corpo, g, [o], d=0.8)
    infittisci(o)
    d = vicino_ai_bordi(o, zmin=44)
    return con_strati(o, lambda p, n: 1.0 if d(p) < 0.55 else 0.0), [g]


def t_plaid(corpo, arm, genere, sv):
    o, g = camicia(corpo)
    infittisci(o, 2)
    return con_strati(o, quadri(2.2, 0.55)), [g]


def t_hawaii(corpo, arm, genere, sv):
    o, g = camicia(corpo)
    cancella(o, lambda p: abs(p.x) > 11.5)
    ripara_maschera(corpo, g, [o])
    infittisci(o, 2)
    rnd = random.Random(7)
    fiori = [Vector((rnd.uniform(-11, 11), rnd.uniform(-8, 6), rnd.uniform(37, 57))) for _ in range(130)]

    def f(p, n):
        for c in fiori:
            d = p - c
            if d.length < 1.5:
                a = math.atan2(d.z, d.x)
                return 1.0 if d.length < 0.5 + 0.8 * abs(math.cos(2.5 * a)) else 0.0
        return 0.0
    return con_strati(o, f), [g]


def t_vest(corpo, arm, genere, sv):
    # camicia chiara (colore) e sopra il gilet (secondo colore), aperto a V davanti
    cam, g = camicia(corpo)
    gil = copia(cam, 'gilet')
    cancella(gil, lambda p: abs(p.x) > 8.0 or p.z > 57.5 or (p.y < -2 and p.z > 49.5 and abs(p.x) < 3.4 * (p.z - 49.5) / 8))
    sposta(gil, lambda p, n: p + n * 0.35)
    metti([gil], neutra('gilet', 'male_casualsuit03', usa_diffuse=False, contrasto=(0.6, 1.05)))
    return {'a': [cam], 'b': [gil]}, [g]


def t_hoodie(corpo, arm, genere, sv):
    o, g = maniche_lunghe(corpo)
    # il cappuccio abbassato dietro il collo: un guscio a mezzaluna sulla nuca
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=14, radius=1.0)
    for v in bm.verts:
        x, y, z = v.co
        v.co = Vector((x * 6.0, 3.4 + y * 3.4, 55.6 + z * 3.0))
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.y < 2.4 or v.co.z < 53.6], context='VERTS')
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=0.4)
    cap = nuovo('cappuccio', bm, sorgente=o)
    # i cordini (secondo colore)
    # appoggiati sul davanti della felpa: si cerca la stoffa con un raggio da davanti
    from mathutils.bvhtree import BVHTree
    dg = bpy.context.evaluated_depsgraph_get()
    bvh = BVHTree.FromObject(o, dg)
    mi = o.matrix_world.inverted()
    corde = bmesh.new()
    for sx in (-1.4, 1.4):
        for z in [56.0 - i * 0.5 for i in range(11)]:
            hit = bvh.ray_cast(mi @ Vector((sx, -30, z)), (0, 1, 0))
            if hit[0] is None:
                continue
            q = o.matrix_world @ hit[0]
            bmesh.ops.create_uvsphere(corde, u_segments=6, v_segments=4, radius=0.24, matrix=Matrix.Translation(q + Vector((0, -0.25, 0))))
    cor = nuovo('cordini', corde, sorgente=o)
    metti([o, cap], neutra('felpa', 'male_casualsuit02', usa_diffuse=False, contrasto=(0.55, 1.1)))
    metti([cor], neutra('cordini', rug=0.6))
    return {'a': [o, cap], 'b': [cor]}, [g]


def giacca(corpo):
    """La giacca MakeHuman (completo 05) e la maglia sotto."""
    su, giu = sopra_vita(asset('male_casualsuit05', corpo))
    butta(giu)
    su.sort(key=lambda p: -len(p.data.vertices))
    gia, sotto = su[0], su[1:]
    metti([gia], neutra('giacca', 'male_casualsuit05', usa_diffuse=False, contrasto=(0.5, 1.15)))
    metti(sotto, neutra('sotto', 'male_casualsuit05', usa_diffuse=False, contrasto=(0.7, 1.05)))
    return gia, sotto, 'Delete.male_casualsuit05'


def t_jacket(corpo, arm, genere, sv):
    gia, sotto, g = giacca(corpo)
    return {'a': [gia], 'b': sotto}, [g]


def t_puffer(corpo, arm, genere, sv):
    gia, sotto, g = giacca(corpo)
    butta(sotto)
    # imbottito: gonfio a sbuffi orizzontali, le cuciture del secondo colore
    infittisci(gia)
    sposta(gia, lambda p, n: p + n * (0.25 + 0.3 * abs(math.sin(p.z * math.pi / 2.6))))
    metti([gia], lucida('piumino', rug=0.45))
    return con_strati(gia, lambda p, n: 1.0 if abs(math.sin(p.z * math.pi / 2.6)) < 0.17 else 0.0), [g]


def elegante(corpo):
    """Il completo elegante MakeHuman: giacca, camicia e cravatta sono un pezzo solo; si dividono
    guardando il colore della texture sotto ogni faccia."""
    su, giu = sopra_vita(asset('male_elegantsuit01', corpo))
    butta(giu)
    o = unisci(su)
    tex = sorted(glob.glob(DATI + 'clothes/male_elegantsuit01/*diffuse*.png'))[0]
    im = bpy.data.images.load(tex)
    W, H = im.size
    px = np.empty(W * H * 4, dtype=np.float32)
    im.pixels.foreach_get(px)
    px = px.reshape(H, W, 4)
    uv = o.data.uv_layers.active.data
    tipo = []
    for f in o.data.polygons:
        u = sum(uv[i].uv.x for i in f.loop_indices) / f.loop_total
        v = sum(uv[i].uv.y for i in f.loop_indices) / f.loop_total
        c = px[min(H - 1, max(0, int(v * H))), min(W - 1, max(0, int(u * W))), :3]
        lum = float(c.mean())
        sat = float(c.max() - c.min())
        tipo.append('camicia' if lum > 0.55 and sat < 0.12 else ('cravatta' if sat > 0.06 or lum > 0.28 else 'giacca'))
    pezzi = {}
    for nome in ('giacca', 'camicia', 'cravatta'):
        c = copia(o, nome)
        bm = bmesh.new()
        bm.from_mesh(c.data)
        bm.faces.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[bm.faces[i] for i, t in enumerate(tipo) if t != nome], context='FACES')
        bm.to_mesh(c.data)
        bm.free()
        pezzi[nome] = c
    bpy.data.objects.remove(o)
    print('ELEGANTE', {k: len(v.data.polygons) for k, v in pezzi.items()})
    return pezzi, 'Delete.male_elegantsuit01'


def t_suit(corpo, arm, genere, sv):
    p, g = elegante(corpo)
    metti([p['giacca']], neutra('giacca-el', 'male_elegantsuit01', usa_diffuse=False, contrasto=(0.55, 1.1)))
    metti([p['camicia']], fisso('camicia-bianca', '#f4f4f2', rug=0.7))
    metti([p['cravatta']], lucida('cravatta', rug=0.45))
    return {'a': [p['giacca']], 'b': [p['cravatta']], 'n': [p['camicia']]}, [g]


def t_tuxedo(corpo, arm, genere, sv):
    p, g = elegante(corpo)
    butta([p['cravatta']])
    metti([p['giacca']], neutra('smoking', 'male_elegantsuit01', usa_diffuse=False, contrasto=(0.55, 1.1)))
    metti([p['camicia']], fisso('camicia-bianca', '#f4f4f2', rug=0.7))
    # il papillon (secondo colore): due coni schiacciati e un nodo, sotto il mento
    bm = bmesh.new()
    for sx in (-1, 1):
        bmesh.ops.create_cone(bm, cap_ends=True, segments=10, radius1=0.95, radius2=0.12, depth=1.5,
                              matrix=Matrix.Translation((sx * 0.75, -4.9, 56.3)) @ Matrix.Rotation(sx * math.pi / 2, 4, 'Y') @ Matrix.Diagonal((1, 0.55, 1, 1)))
    bmesh.ops.create_uvsphere(bm, u_segments=8, v_segments=6, radius=0.35, matrix=Matrix.Translation((0, -5.0, 56.3)))
    pap = nuovo('papillon', bm, osso='neck_01', arm=corpo.parent)
    metti([pap], fisso('papillon', '#151515', rug=0.4))
    # il fazzoletto nel taschino (secondo colore), sul petto a sinistra
    q = sul_davanti(p['giacca'], 4.6, 51.6)
    taschino = bmesh.new()
    if q is not None:
        bmesh.ops.create_cone(taschino, cap_ends=True, segments=3, radius1=0.9, radius2=0.05, depth=1.4,
                              matrix=Matrix.Translation(q + Vector((0, -0.15, 0.5))) @ Matrix.Diagonal((1, 0.25, 1, 1)))
    faz = nuovo('fazzoletto', taschino, sorgente=p['giacca'])
    metti([faz], neutra('fazzoletto', rug=0.7))
    return {'a': [p['giacca']], 'b': [faz], 'n': [p['camicia'], pap]}, [g]


def sul_lato(o, da, verso):
    """Il punto della superficie del capo colpito da un raggio da `da` (mondo) in direzione `verso`."""
    from mathutils.bvhtree import BVHTree
    dg = bpy.context.evaluated_depsgraph_get()
    bvh = BVHTree.FromObject(o, dg)
    mi = o.matrix_world.inverted()
    hit = bvh.ray_cast(mi @ Vector(da), (mi.to_3x3() @ Vector(verso)).normalized())
    return None if hit[0] is None else o.matrix_world @ hit[0]


# ---------------------------------------------------------------- pantaloni
def jeans(genere, sv):
    return sv['jeans'][0], 'Delete.' + vestiti.COMPLETO[genere]


def sotto_di(nome, corpo, mat_asset=True):
    """La parte sotto la vita di un completo MakeHuman (pantaloni, gonna, shorts, leggings)."""
    su, giu = sopra_vita(asset(nome, corpo))
    butta(su)
    o = unisci(giu)
    metti([o], neutra('p-' + nome, nome if mat_asset else None, usa_diffuse=False, contrasto=(0.5, 1.15)))
    g = 'Delete.' + nome
    # si scopre solo la pelle sopra la vita (lì c'era la maglia del completo): le gambe sotto la
    # gonna restano nascoste, se no nel passo bucano la stoffa
    ripara_maschera(corpo, g, [o], dove=lambda p: p.z > 39.5)
    return o, g


def p_shorts(corpo, arm, genere, sv):
    o, g = sotto_di('female_casualsuit02', corpo)
    return {'a': [o]}, [g]


def p_skirt(corpo, arm, genere, sv):
    o, g = sotto_di('female_elegantsuit01', corpo)
    nascondi(corpo, g, lambda p: 25.0 < p.z < 40.0 and abs(p.x) < 11)
    return {'a': [o]}, [g]


def p_joggers(corpo, arm, genere, sv):
    o, g = sotto_di('female_sportsuit01', corpo)
    nascondi(corpo, g, lambda p: 3.5 < p.z < 39.0 and abs(p.x) < 11)
    infittisci(o)
    # due righe (secondo colore) lungo il fuori della gamba
    return con_strati(o, lambda p, n: 1.0 if n.x * p.x > 0 and p.z < 37 and (0.08 < abs(n.y) < 0.32) else 0.0), [g]


def p_plaid(corpo, arm, genere, sv):
    o, g = jeans(genere, sv)
    infittisci(o, 2)
    return con_strati(o, quadri(2.4, 0.5)), [g]


def p_camo(corpo, arm, genere, sv):
    o, g = jeans(genere, sv)
    infittisci(o, 2)
    return con_strati(o, macchie(3, 1.6, 0.15)), [g]


def p_sequin(corpo, arm, genere, sv):
    o, g = jeans(genere, sv)
    infittisci(o, 2)
    metti([o], lucida('paillettes', rug=0.2, metallo=0.6))
    rnd = random.Random(11)
    return con_strati(o, lambda p, n: 1.0 if rnd.random() < 0.18 else 0.0), [g]


def p_ripped(corpo, arm, genere, sv):
    o, g = jeans(genere, sv)
    # strappi sulle ginocchia e uno sulla coscia: la pelle si vede sotto
    # (lato della gamba, altezza, raggi): al centro della gamba vera a quell'altezza e sul suo
    # davanti, che fra uomo e donna cambiano (a x e y fisse sulla donna finivano di lato)
    pts = mondo(o)

    def centro_gamba(lato, z):
        vic = [p for p in pts if p.x * lato > 0.5 and abs(p.z - z) < 1.0]
        if not vic:
            return lato * 4.6, -1.0
        return sum(p.x for p in vic) / len(vic), sum(p.y for p in vic) / len(vic)
    buchi = []
    for lato, z, rx, rz in ((1, 20.5, 1.5, 1.0), (-1, 21.5, 1.3, 0.8), (-1, 30.5, 1.0, 0.5)):
        cx, cy = centro_gamba(lato, z)
        buchi.append((cx, cy, z, rx, rz))

    def dentro(p, k=1.0):
        return any(p.y < cy - 0.4 and ((p.x - x) / (rx * k)) ** 2 + ((p.z - z) / (rz * k)) ** 2 < 1 for x, cy, z, rx, rz in buchi)
    # gli strappi non sono buchi veri (sotto, fra stoffa e gamba, si vedeva il dentro scuro dei
    # jeans): sono il secondo colore del capo, che il gioco tinge col colore della pelle
    # più fitta attorno agli strappi: sul jeans largo della donna dentro non cadeva nessun vertice
    infittisci_dove(o, lambda p: dentro(p, 1.8), tagli=1, giri=3)
    return con_strati(o, lambda p, n: 1.0 if dentro(p) else 0.0), [g]


def p_cargo(corpo, arm, genere, sv):
    o, g = jeans(genere, sv)
    # le tasche grandi sui fianchi delle cosce (secondo colore)
    bm = bmesh.new()
    for sx in (-1, 1):
        q = sul_lato(o, (sx * 30, -0.5, 28.5), (-sx, 0, 0))
        if q is None:
            continue
        bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation(q + Vector((sx * 0.35, 0, 0))) @ Matrix.Diagonal((0.9, 3.2, 3.6, 1)))
        bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation(q + Vector((sx * 0.6, 0, 1.8))) @ Matrix.Diagonal((0.5, 3.4, 0.8, 1)))
    ta = nuovo('tasche', bm, sorgente=o)
    metti([ta], neutra('tasche', rug=0.85))
    return {'a': [o], 'b': [ta]}, [g]


# ---------------------------------------------------------------- scarpe
def scarpa(nome, corpo):
    pz = asset(nome, corpo)
    o = unisci(pz)
    metti([o], neutra('s-' + nome, nome, usa_diffuse=True, contrasto=(0.7, 1.08), rug=0.6))
    return o, 'Delete.' + nome


def s_boots(corpo, arm, genere, sv):
    o, g = scarpa('shoes03', corpo)
    return {'a': [o]}, [g]


def s_formal(corpo, arm, genere, sv):
    o, g = scarpa('shoes04', corpo)
    metti([o], lucida('formali', rug=0.3))
    return {'a': [o]}, [g]


def s_cap(corpo, arm, genere, sv):
    # le scarpe d'oro: eleganti, di metallo lucido
    o, g = scarpa('shoes01', corpo)
    metti([o], lucida('oro', rug=0.25, metallo=0.9))
    return {'a': [o]}, [g]


def s_hightop(corpo, arm, genere, sv):
    o, g = scarpa('shoes03', corpo)
    infittisci(o)
    # suola e punta del secondo colore, come le scarpe da basket
    return con_strati(o, lambda p, n: 1.0 if p.z < 0.9 or (p.z < 2.2 and p.y < -4.5) else 0.0), [g]


def s_checker(corpo, arm, genere, sv):
    o, g = scarpa('shoes02', corpo)
    infittisci(o, 2)

    def f(p, n):
        if p.z < 0.7:
            return 1.0  # suola chiara
        return 1.0 if (int(math.floor(p.x / 0.8)) + int(math.floor(p.y / 0.8)) + int(math.floor(p.z / 0.8))) % 2 == 0 else 0.0
    return con_strati(o, f), [g]


def s_slippers(corpo, arm, genere, sv):
    o, g = scarpa('shoes05', corpo)
    # pantofole: morbide e gonfie, senza lacci
    sposta(o, lambda p, n: p + n * 0.35)
    metti([o], neutra('pantofole', rug=0.95))
    return {'a': [o]}, [g]


def s_sandals(corpo, arm, genere, sv):
    o, g = scarpa('shoes02', corpo)
    # restano la suola e tre fasce sul piede: il resto è piede nudo
    fasce = [(-5.5, 1.1), (-3.2, 1.0), (-0.4, 0.9)]
    cancella(o, lambda p: p.z > 0.55 and not any(abs(p.y - y) < w / 2 for y, w in fasce))
    ripara_maschera(corpo, g, [o], d=0.7)
    return {'a': [o]}, [g]


def s_heels(corpo, arm, genere, sv):
    o, g = scarpa('shoes04', corpo)
    # décolleté: scollata sopra il collo del piede, e un tacco sottile sotto il tallone
    cancella(o, lambda p: p.z > 2.4 or (p.z > 1.3 and p.y < -2.0))
    ripara_maschera(corpo, g, [o], d=0.8)
    bm = bmesh.new()
    for sx in (-1, 1):
        x = sx * 7.7
        bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=0.25, radius2=0.5, depth=1.6,
                              matrix=Matrix.Translation((x, 2.0, 0.6)))
    tac = nuovo('tacchi', bm, sorgente=o)
    metti([o, tac], lucida('vernice', rug=0.2))
    return {'a': [o, tac]}, [g]


# ---------------------------------------------------------------- cappelli (rigidi sulla testa)
_TESTA = {}


def testa(corpo):
    """Centro e raggi della testa (come per i capelli), misurati una volta."""
    if 'T' not in _TESTA:
        import pettina
        # le maschere dei vestiti tolgono vertici al corpo: gli indici non tornerebbero più e la
        # testa misurata finirebbe sul petto, grande il doppio
        mk = [m for m in corpo.modifiers if m.type == 'MASK']
        vecchi = [m.show_viewport for m in mk]
        for m in mk:
            m.show_viewport = False
        bpy.context.view_layer.update()
        _TESTA['T'] = pettina.Testa(corpo)
        for m, v in zip(mk, vecchi):
            m.show_viewport = v
        bpy.context.view_layer.update()
    return _TESTA['T']


def tornio(bm, profilo, cx, cy, kx, ky, seg=40, chiudi_su=False, inclina=None):
    """Superficie di rotazione: profilo [(raggio, z)], ellittica (kx, ky) attorno a (cx, cy).
    inclina(x, y, z) → z: per piegare le tese."""
    anelli = []
    for r, z in profilo:
        an = []
        for i in range(seg):
            a = 2 * math.pi * i / seg
            x, y = cx + r * kx * math.cos(a), cy + r * ky * math.sin(a)
            zz = inclina(x - cx, y - cy, z) if inclina else z
            an.append(bm.verts.new((x, y, zz)))
        anelli.append(an)
    for a1, a2 in zip(anelli, anelli[1:]):
        for i in range(seg):
            j = (i + 1) % seg
            bm.faces.new((a1[i], a1[j], a2[j], a2[i]))
    if chiudi_su:
        bm.faces.new(list(reversed(anelli[-1])))
    return anelli


def palla(bm, c, r, sx=1, sy=1, sz=1, seg=12):
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=max(6, seg // 2), radius=r,
                              matrix=Matrix.Translation(c) @ Matrix.Diagonal((sx, sy, sz, 1)))


def cono(bm, base, cima, r1, r2, seg=16):
    d = Vector(cima) - Vector(base)
    rot = d.to_track_quat('Z', 'Y').to_matrix().to_4x4()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r1, radius2=r2, depth=d.length,
                          matrix=Matrix.Translation((Vector(base) + Vector(cima)) / 2) @ rot)


def spessa(bm, s=0.25):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=s)


def cupola(bm, T, zb, gonfio=1.12, sopra=0.7, seg=40, n=10):
    """Una calotta che copre la testa dal bordo zb fino a poco sopra la cima."""
    top = T.c.z + T.r.z + sopra
    prof = []
    for i in range(n + 1):
        u = i / n
        a = u * math.pi / 2
        prof.append((max(0.02, math.cos(a)), zb + (top - zb) * math.sin(a)))
    return tornio(bm, prof, T.c.x, T.c.y, T.r.x * gonfio, T.r.y * gonfio, seg=seg, chiudi_su=True)


def sulla_testa(nome, bm, arm, m):
    o = nuovo(nome, bm, osso='head', arm=arm)
    metti([o], m)
    return o


def h_beanie(corpo, arm, genere, sv):
    T = testa(corpo)
    zb = T.c.z + 0.28 * T.r.z  # sopra le sopracciglia: il viso si deve leggere
    bm = bmesh.new()
    cupola(bm, T, zb + 1.4, gonfio=1.14, sopra=0.9)
    spessa(bm)
    ber = sulla_testa('berretto', bm, arm, neutra('lana', rug=0.95))
    infittisci(ber)
    motivo(ber, lambda p, n: 0.0)
    # il risvolto (a coste) e il pompon bianco
    rv = bmesh.new()
    tornio(rv, [(1.0, zb), (1.04, zb + 0.7), (1.04, zb + 1.5)], T.c.x, T.c.y, T.r.x * 1.2, T.r.y * 1.2)
    spessa(rv, 0.3)
    ris = sulla_testa('risvolto', rv, arm, neutra('lana2', rug=0.95))
    pp = bmesh.new()
    palla(pp, (T.c.x, T.c.y, T.c.z + T.r.z + 1.9), 1.2, seg=14)
    pom = sulla_testa('pompon', pp, arm, fisso('pompon', '#f5f5f5', rug=1.0))
    return {'a': [ber, ris], 'n': [pom]}, []


def h_bandana(corpo, arm, genere, sv):
    T = testa(corpo)
    zb = T.c.z + 0.35 * T.r.z
    bm = bmesh.new()
    cupola(bm, T, zb, gonfio=1.09, sopra=0.35)
    spessa(bm, 0.2)
    # il nodo dietro, con le due punte
    palla(bm, (T.c.x, T.c.y + T.r.y * 1.1, zb + 0.4), 0.7)
    for sx in (-1, 1):
        cono(bm, (T.c.x, T.c.y + T.r.y * 1.1, zb + 0.3), (T.c.x + sx * 1.4, T.c.y + T.r.y * 1.1 + 1.9, zb - 1.5), 0.5, 0.1, seg=6)
    o = sulla_testa('bandana', bm, arm, neutra('cotone', rug=0.85))
    infittisci(o)
    rnd = random.Random(5)
    pois = [Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(0, 1))).normalized() for _ in range(26)]
    c = Vector((T.c.x, T.c.y, T.c.z))
    # i pois bianchi: piccoli cerchi sulla calotta
    motivo(o, lambda p, n: 1.0 if any(((p - c).normalized() - d).length < 0.13 for d in pois) else 0.0)
    for m in o.data.materials:
        con_motivo(m)
    return {'a': [o], 'b': [o]}, []


def h_beret(corpo, arm, genere, sv):
    T = testa(corpo)
    zb = T.c.z + 0.45 * T.r.z
    bm = bmesh.new()
    prof = [(1.0, zb), (1.25, zb + 0.9), (1.3, zb + 1.6), (1.1, zb + 2.3), (0.6, zb + 2.7), (0.02, zb + 2.85)]
    tornio(bm, prof, T.c.x, T.c.y, T.r.x * 1.08, T.r.y * 1.08, chiudi_su=True,
           inclina=lambda x, y, z: z + 0.12 * x)  # piegato di lato
    cono(bm, (T.c.x - 0.5, T.c.y, zb + 2.8), (T.c.x - 0.7, T.c.y, zb + 3.6), 0.18, 0.12, seg=8)
    spessa(bm, 0.2)
    return {'a': [sulla_testa('basco', bm, arm, neutra('feltro', rug=0.9))]}, []


def tesa(bm, T, zb, rin, rout, kx=1.0, ky=1.0, piega=None, dy=0.0):
    tornio(bm, [(rin, zb), (rout, zb)], T.c.x, T.c.y + dy, T.r.x * kx, T.r.y * ky, inclina=piega)


def h_bucket(corpo, arm, genere, sv):
    T = testa(corpo)
    zb = T.c.z + 0.42 * T.r.z
    bm = bmesh.new()
    prof = [(1.0, zb), (0.97, zb + 2.0), (0.85, zb + 3.2), (0.02, zb + 3.4)]
    tornio(bm, prof, T.c.x, T.c.y, T.r.x * 1.13, T.r.y * 1.13, chiudi_su=True)
    tornio(bm, [(1.0, zb), (1.42, zb - 0.7)], T.c.x, T.c.y, T.r.x * 1.13, T.r.y * 1.13)
    spessa(bm, 0.22)
    return {'a': [sulla_testa('secchiello', bm, arm, neutra('paglia', rug=0.9))]}, []


def berretto_visiera(corpo, arm, dietro):
    T = testa(corpo)
    zb = T.c.z + 0.42 * T.r.z
    bm = bmesh.new()
    cupola(bm, T, zb, gonfio=1.12, sopra=0.6)
    palla(bm, (T.c.x, T.c.y, T.c.z + T.r.z + 0.7), 0.35, seg=8)
    # la visiera: mezzo disco davanti (o dietro), un po' curva
    s = 1 if dietro else -1
    v0 = T.c.y + s * T.r.y * 1.0
    seg = 14
    anello_in, anello_out = [], []
    for i in range(seg + 1):
        a = math.pi * i / seg
        x = T.c.x + T.r.x * 1.05 * math.cos(a)
        yi = T.c.y + s * T.r.y * 1.06 * math.sin(a)
        yo = v0 + s * 4.2 * math.sin(a)
        anello_in.append(bm.verts.new((x, yi, zb + 0.1)))
        anello_out.append(bm.verts.new((x, yo, zb - 0.35 - 0.3 * math.sin(a))))
    for i in range(seg):
        bm.faces.new((anello_in[i], anello_in[i + 1], anello_out[i + 1], anello_out[i]))
    spessa(bm, 0.25)
    return sulla_testa('berretto', bm, arm, neutra('cotone-b', rug=0.8))


def h_cap(corpo, arm, genere, sv):
    return {'a': [berretto_visiera(corpo, arm, False)]}, []


def h_capback(corpo, arm, genere, sv):
    return {'a': [berretto_visiera(corpo, arm, True)]}, []


def h_chef(corpo, arm, genere, sv):
    T = testa(corpo)
    zb = T.c.z + 0.4 * T.r.z
    bm = bmesh.new()
    prof = [(1.0, zb), (1.0, zb + 2.2), (1.12, zb + 3.0), (1.32, zb + 5.0), (1.34, zb + 6.6), (1.1, zb + 7.6), (0.5, zb + 8.0), (0.02, zb + 8.05)]
    an = tornio(bm, prof, T.c.x, T.c.y, T.r.x * 1.1, T.r.y * 1.1, chiudi_su=True)
    # sbuffi: pieghe verticali nella parte gonfia
    for ring in an[2:7]:
        for i, v in enumerate(ring):
            d = Vector((v.co.x - T.c.x, v.co.y - T.c.y, 0))
            v.co += d.normalized() * 0.35 * math.cos(i * 2 * math.pi * 8 / len(ring))
    spessa(bm, 0.2)
    return {'a': [sulla_testa('cuoco', bm, arm, neutra('cotone-c', rug=0.95))]}, []


def h_tophat(corpo, arm, genere, sv):
    T = testa(corpo)
    zb = T.c.z + 0.45 * T.r.z
    bm = bmesh.new()
    tornio(bm, [(1.0, zb), (1.02, zb + 2.0), (1.06, zb + 7.5), (0.02, zb + 7.5)], T.c.x, T.c.y, T.r.x * 1.1, T.r.y * 1.1, chiudi_su=True)
    tesa(bm, T, zb, 1.0, 1.75, 1.1, 1.1, piega=lambda x, y, z: z + 0.08 * abs(x))
    spessa(bm, 0.25)
    cil = sulla_testa('cilindro', bm, arm, neutra('feltro-c', rug=0.5))
    nb = bmesh.new()
    tornio(nb, [(1.0, zb + 0.25), (1.0, zb + 1.5)], T.c.x, T.c.y, T.r.x * 1.13, T.r.y * 1.13)
    spessa(nb, 0.1)
    nas = sulla_testa('nastro', nb, arm, neutra('raso', rug=0.4))
    return {'a': [cil], 'b': [nas]}, []


def cappello_tesa(corpo, arm, alto, r_tesa, piega, pizzico):
    T = testa(corpo)
    zb = T.c.z + 0.48 * T.r.z
    bm = bmesh.new()
    prof = [(1.0, zb), (0.98, zb + alto * 0.6), (0.9, zb + alto), (0.02, zb + alto - pizzico)]
    an = tornio(bm, prof, T.c.x, T.c.y, T.r.x * 1.1, T.r.y * 1.12, chiudi_su=True)
    # la piega in cima (fedora, cowboy): il centro scende, i lati restano alti
    for v in an[-2]:
        v.co.z -= pizzico * 0.4 * abs(math.cos(math.atan2(v.co.y - T.c.y, v.co.x - T.c.x)))
    tesa(bm, T, zb, 1.0, r_tesa, 1.1, 1.12, piega=piega)
    spessa(bm, 0.25)
    cap = sulla_testa('cappello', bm, arm, neutra('feltro-f', rug=0.75))
    nb = bmesh.new()
    tornio(nb, [(1.0, zb + 0.2), (0.99, zb + 1.1)], T.c.x, T.c.y, T.r.x * 1.12, T.r.y * 1.14)
    spessa(nb, 0.1)
    return cap, sulla_testa('nastro', nb, arm, neutra('raso-f', rug=0.5))


def h_fedora(corpo, arm, genere, sv):
    cap, nas = cappello_tesa(corpo, arm, 3.8, 1.6, lambda x, y, z: z - 0.06 * max(0, -y) + 0.05 * max(0, y), 0.8)
    return {'a': [cap], 'b': [nas]}, []


def h_cowboy(corpo, arm, genere, sv):
    cap, nas = cappello_tesa(corpo, arm, 4.0, 2.1, lambda x, y, z: z + 0.035 * x * x - 0.05 * max(0, -y), 1.0)
    return {'a': [cap, nas]}, []


def h_party(corpo, arm, genere, sv):
    T = testa(corpo)
    zb = T.c.z + 0.6 * T.r.z
    bm = bmesh.new()
    cono(bm, (T.c.x, T.c.y, zb), (T.c.x, T.c.y, zb + 7.5), T.r.x * 0.75, 0.05, seg=32)
    palla(bm, (T.c.x, T.c.y, zb + 7.7), 0.7)
    o = sulla_testa('festa', bm, arm, lucida('carta', rug=0.6))
    infittisci(o, 2)
    # righe a spirale (secondo colore) e il pompon
    c = Vector((T.c.x, T.c.y))
    return con_strati(o, lambda p, n: 1.0 if p.z > zb + 7.2 or ((p.z - zb) * 0.9 + math.atan2(p.y - c.y, p.x - c.x) / math.pi) % 2.0 < 0.7 else 0.0), []


def h_santa(corpo, arm, genere, sv):
    T = testa(corpo)
    zb = T.c.z + 0.42 * T.r.z
    bm = bmesh.new()
    # il cono che si piega all'indietro e di lato
    prof = []
    for i in range(12):
        u = i / 11
        prof.append((max(0.03, 1.0 - u), zb + 0.8 + 6.5 * u))
    an = tornio(bm, prof, T.c.x, T.c.y, T.r.x * 1.12, T.r.y * 1.12, chiudi_su=True)
    for k, ring in enumerate(an):
        u = k / 11
        for v in ring:
            v.co.x += 3.5 * u * u
            v.co.y += 1.5 * u * u
            v.co.z -= 3.5 * u ** 3
    spessa(bm, 0.2)
    cap = sulla_testa('babbo', bm, arm, neutra('velluto', rug=0.9))
    pel = bmesh.new()
    tornio(pel, [(1.0, zb - 0.3), (1.08, zb + 0.4), (1.05, zb + 1.2)], T.c.x, T.c.y, T.r.x * 1.18, T.r.y * 1.18)
    spessa(pel, 0.5)
    palla(pel, (T.c.x + 3.5, T.c.y + 1.5, zb + 0.8 + 6.5 - 3.5), 0.9)
    bianco = sulla_testa('pelliccia', pel, arm, fisso('pelliccia', '#f6f6f6', rug=1.0))
    return {'a': [cap], 'n': [bianco]}, []


def h_crown(corpo, arm, genere, sv):
    T = testa(corpo)
    zb = T.c.z + 0.65 * T.r.z
    bm = bmesh.new()
    seg = 40
    punte = 5
    an1 = []
    an2 = []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        x, y = T.c.x + T.r.x * 0.95 * math.cos(a), T.c.y + T.r.y * 0.95 * math.sin(a)
        f = abs(math.cos(punte * a / 2))
        an1.append(bm.verts.new((x, y, zb)))
        an2.append(bm.verts.new((x, y, zb + 1.3 + 2.0 * f ** 3)))
    for i in range(seg):
        j = (i + 1) % seg
        bm.faces.new((an1[i], an1[j], an2[j], an2[i]))
    spessa(bm, 0.25)
    oro = sulla_testa('corona', bm, arm, lucida('oro-c', rug=0.25, metallo=0.95))
    gm = bmesh.new()
    for i in range(punte):
        a = 2 * math.pi * i / punte - math.pi / 2
        palla(gm, (T.c.x + T.r.x * 1.0 * math.cos(a), T.c.y + T.r.y * 1.0 * math.sin(a), zb + 0.8), 0.38, seg=10)
    gem = sulla_testa('gemme', gm, arm, fisso('gemme', '#e0245e', rug=0.1))
    return {'a': [oro], 'n': [gem]}, []


def h_crown_ltd(corpo, arm, genere, sv):
    r, _ = h_crown(corpo, arm, genere, sv)
    for o in r['n']:
        metti([o], lucida('gemme-b', rug=0.1))
    return {'a': r['a'], 'b': r['n']}, []


def h_flowers(corpo, arm, genere, sv):
    T = testa(corpo)
    zb = T.c.z + 0.55 * T.r.z
    fo = bmesh.new()
    fi = bmesh.new()
    n = 14
    for i in range(n):
        a = 2 * math.pi * i / n
        p = Vector((T.c.x + T.r.x * 1.12 * math.cos(a), T.c.y + T.r.y * 1.12 * math.sin(a), zb + 0.2 * math.sin(3 * a)))
        palla(fo, p + Vector((0, 0, -0.3)), 0.75, 1.0, 1.0, 0.45, seg=8)
        if i % 2 == 0:
            palla(fi, p + Vector((0, 0, 0.25)), 0.85, 1.0, 1.0, 0.55, seg=10)
    fog = sulla_testa('foglie', fo, arm, neutra('foglie', rug=0.7))
    fio = sulla_testa('fiori', fi, arm, neutra('petali', rug=0.6))
    return {'a': [fog], 'b': [fio]}, []


def h_headphones(corpo, arm, genere, sv):
    T = testa(corpo)
    bm = bmesh.new()
    # l'archetto sopra la testa, da orecchio a orecchio
    seg = 20
    for i in range(seg):
        a0 = math.pi * i / seg
        a1 = math.pi * (i + 1) / seg
        p0 = Vector((T.c.x + T.r.x * 1.18 * math.cos(a0), T.c.y + 0.3, T.c.z + 0.2 + (T.r.z + 0.9) * math.sin(a0)))
        p1 = Vector((T.c.x + T.r.x * 1.18 * math.cos(a1), T.c.y + 0.3, T.c.z + 0.2 + (T.r.z + 0.9) * math.sin(a1)))
        cono(bm, p0, p1, 0.35, 0.35, seg=8)
    arch = sulla_testa('archetto', bm, arm, lucida('plastica', rug=0.35))
    cu = bmesh.new()
    for sx in (-1, 1):
        x = T.c.x + sx * T.r.x * 1.05
        cono(cu, (x, T.c.y + 0.3, T.c.z - 0.3), (x + sx * 1.1, T.c.y + 0.3, T.c.z - 0.3), 1.5, 1.3, seg=20)
    cuf = sulla_testa('cuffie', cu, arm, lucida('cuscinetti', rug=0.4))
    return {'a': [arch], 'b': [cuf]}, []


def h_space(corpo, arm, genere, sv):
    T = testa(corpo)
    bm = bmesh.new()
    palla(bm, (T.c.x, T.c.y - 0.2, T.c.z + 0.6), 1.0, T.r.x * 1.45, T.r.y * 1.45, T.r.z * 1.3, seg=32)
    # il casco si apre sotto, sul collo
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < T.c.z - T.r.z * 0.85], context='VERTS')
    vetro = bpy.data.materials.new('vetro')
    vetro.use_nodes = True
    nt = vetro.node_tree
    b = nt.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (0.85, 0.9, 0.95, 1)
    b.inputs['Roughness'].default_value = 0.05
    b.inputs['Alpha'].default_value = 0.22
    casco = sulla_testa('casco', bm, arm, vetro)
    an = bmesh.new()
    tornio(an, [(1.0, T.c.z - T.r.z * 0.85 - 0.6), (1.0, T.c.z - T.r.z * 0.85 + 0.4)], T.c.x, T.c.y - 0.2, T.r.x * 1.4, T.r.y * 1.4)
    spessa(an, 0.6)
    anello = sulla_testa('anello', an, arm, lucida('anello', rug=0.4))
    return {'a': [anello], 'n': [casco]}, []


# ---------------------------------------------------------------- occhiali
def faccia_davanti(corpo, x, z):
    """Il punto della pelle davanti al viso in (x, z), nella posa di partenza."""
    from mathutils.bvhtree import BVHTree
    mk = [m for m in corpo.modifiers if m.type == 'MASK']
    vecchi = [m.show_viewport for m in mk]
    for m in mk:
        m.show_viewport = False
    dg = bpy.context.evaluated_depsgraph_get()
    bvh = BVHTree.FromObject(corpo, dg)
    for m, v in zip(mk, vecchi):
        m.show_viewport = v
    mi = corpo.matrix_world.inverted()
    hit = bvh.ray_cast(mi @ Vector((x, -40, z)), (mi.to_3x3() @ Vector((0, 1, 0))).normalized())
    return None if hit[0] is None else corpo.matrix_world @ hit[0]


def forma(nome, n=40):
    """Il contorno di una lente (x, z) attorno a 0, largo circa 2."""
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        c, s = math.cos(a), math.sin(a)
        if nome == 'round':
            x, z = c, s
        elif nome in ('square', 'sun', '3d'):
            e = 6.0
            x = math.copysign(abs(c) ** (2 / e), c) * 1.15
            z = math.copysign(abs(s) ** (2 / e), s) * (0.85 if nome != 'sun' else 0.8)
        elif nome == 'aviator':
            x, z = 1.1 * c, (0.75 * s if s > 0 else 1.05 * s) - 0.1 * c * c
        elif nome == 'cateye':
            x, z = 1.15 * c, 0.75 * s + 0.35 * max(0.0, c) ** 3 * (1 if s > -0.2 else 0)
        elif nome == 'heart':
            # cuore: curva classica
            tt = a
            x = 16 * math.sin(tt) ** 3 / 15
            z = (13 * math.cos(tt) - 5 * math.cos(2 * tt) - 2 * math.cos(3 * tt) - math.cos(4 * tt)) / 15 + 0.1
        elif nome == 'star':
            r = 1.2 if i % 2 == 0 else 0.55
            aa = 2 * math.pi * i / n
            x, z = r * math.sin(aa), r * math.cos(aa)
        else:
            x, z = c, s
        pts.append((x, z))
    return pts


def occhiali(corpo, arm, nome, scala=0.82, lenti='scure', colore_lenti=None, montatura=0.22):
    T = testa(corpo)
    ze = T.c.z + 0.12 * T.r.z
    dx = 1.25
    q = faccia_davanti(corpo, dx, ze)
    y0 = (q.y if q is not None else T.c.y - T.r.y) - 0.55
    n = 10 if nome == 'star' else 40
    fr = bmesh.new()
    le = bmesh.new()
    for sx in (-1, 1):
        cx = sx * dx
        pts = forma(nome, n)
        out = [fr.verts.new((cx + x * scala * (1 + montatura / 2), y0, ze + z * scala * (1 + montatura / 2))) for x, z in pts]
        inn = [fr.verts.new((cx + x * scala * (1 - montatura / 2), y0, ze + z * scala * (1 - montatura / 2))) for x, z in pts]
        for i in range(len(pts)):
            j = (i + 1) % len(pts)
            fr.faces.new((out[i], out[j], inn[j], inn[i]))
        lv = [le.verts.new((cx + x * scala * (1 - montatura / 2), y0 + 0.08, ze + z * scala * (1 - montatura / 2))) for x, z in pts]
        le.faces.new(lv)
    spessa(fr, 0.2)
    # il ponte e le stanghette fino alle orecchie
    cono(fr, (-dx + 0.75 * scala, y0, ze + 0.2), (dx - 0.75 * scala, y0, ze + 0.2), 0.11, 0.11, seg=6)
    for sx in (-1, 1):
        cono(fr, (sx * (dx + 1.05 * scala), y0 + 0.1, ze + 0.2), (sx * T.r.x * 0.98, T.c.y + 0.5, ze), 0.1, 0.1, seg=6)
    mont = sulla_testa('montatura', fr, arm, lucida('montatura', rug=0.3))
    if lenti == 'b':
        lente = sulla_testa('lenti', le, arm, lucida('lenti-b', rug=0.08))
        return {'a': [mont], 'b': [lente]}, []
    if lenti == '3d':
        rosso = bmesh.new()
        blu = bmesh.new()
        for f in list(le.faces):
            pass
        bpy.data.meshes.new('x')
        lente = sulla_testa('lenti', le, arm, fisso('lenti', '#c0392b', rug=0.1))
        # lente sinistra (di chi guarda) rossa, destra blu
        lente.data.materials.append(fisso('lenti-blu', '#2e86de', rug=0.1))
        for p in lente.data.polygons:
            p.material_index = 0 if (lente.matrix_world @ p.center).x < 0 else 1
        return {'a': [mont], 'n': [lente]}, []
    m = bpy.data.materials.new('vetro-scuro')
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*srgb(colore_lenti or '#151a22'), 1)
    b.inputs['Roughness'].default_value = 0.05
    b.inputs['Alpha'].default_value = 0.85 if lenti == 'scure' else 0.18
    lente = sulla_testa('lenti', le, arm, m)
    return {'a': [mont], 'n': [lente]}, []


def g_round(c, a, g, s):
    return occhiali(c, a, 'round', lenti='chiare')


def g_square(c, a, g, s):
    return occhiali(c, a, 'square', lenti='chiare', montatura=0.32)


def g_sun(c, a, g, s):
    return occhiali(c, a, 'sun', lenti='scure', montatura=0.3)


def g_aviator(c, a, g, s):
    return occhiali(c, a, 'aviator', lenti='scure', montatura=0.14)


def g_shades(c, a, g, s):
    # gli occhiali da sole a goccia in edizione limitata: lenti del secondo colore
    return occhiali(c, a, 'aviator', lenti='b', montatura=0.14)


def g_cateye(c, a, g, s):
    return occhiali(c, a, 'cateye', lenti='scure', montatura=0.3)


def g_heart(c, a, g, s):
    return occhiali(c, a, 'heart', lenti='scure', colore_lenti='#5a1030', montatura=0.25)


def g_star(c, a, g, s):
    return occhiali(c, a, 'star', lenti='scure', colore_lenti='#3a2a05', montatura=0.25)


def g_3d(c, a, g, s):
    return occhiali(c, a, '3d', lenti='3d', montatura=0.3)


def g_goggles(corpo, arm, genere, sv):
    T = testa(corpo)
    ze = T.c.z + 0.12 * T.r.z
    q = faccia_davanti(corpo, 0, ze)
    y0 = (q.y if q is not None else T.c.y - T.r.y) - 0.9
    # la maschera: una lente unica curva davanti agli occhi (secondo colore), l'elastico attorno
    le = bmesh.new()
    tornio(le, [(1.0, ze - 1.0), (1.0, ze + 1.0)], T.c.x, T.c.y, T.r.x * 1.08, (T.c.y - y0) * 1.0, seg=48)
    bmesh.ops.delete(le, geom=[v for v in le.verts if v.co.y > T.c.y - (T.c.y - y0) * 0.55], context='VERTS')
    spessa(le, 0.35)
    lente = sulla_testa('maschera', le, arm, lucida('maschera', rug=0.08, metallo=0.3))
    el = bmesh.new()
    tornio(el, [(1.0, ze - 0.45), (1.0, ze + 0.45)], T.c.x, T.c.y, T.r.x * 1.1, T.r.y * 1.1, seg=48)
    spessa(el, 0.15)
    ela = sulla_testa('elastico', el, arm, neutra('elastico', rug=0.8))
    return {'a': [ela], 'b': [lente]}, []


def g_monocle(corpo, arm, genere, sv):
    T = testa(corpo)
    ze = T.c.z + 0.12 * T.r.z
    q = faccia_davanti(corpo, -1.25, ze)
    y0 = (q.y if q is not None else T.c.y - T.r.y) - 0.5
    fr = bmesh.new()
    pts = forma('round')
    out = [fr.verts.new((-1.25 + x * 0.95, y0, ze + z * 0.95)) for x, z in pts]
    inn = [fr.verts.new((-1.25 + x * 0.8, y0, ze + z * 0.8)) for x, z in pts]
    for i in range(len(pts)):
        j = (i + 1) % len(pts)
        fr.faces.new((out[i], out[j], inn[j], inn[i]))
    spessa(fr, 0.2)
    # la catenella che scende sul petto
    prev = Vector((-1.25 - 0.9, y0, ze - 0.3))
    for k in range(1, 9):
        p = Vector((-2.4 - 0.15 * k, y0 + 0.2 * k, ze - 1.1 * k))
        cono(fr, prev, p, 0.07, 0.07, seg=5)
        prev = p
    mont = sulla_testa('monocolo', fr, arm, lucida('oro-m', rug=0.25, metallo=0.95))
    le = bmesh.new()
    le.faces.new([le.verts.new((-1.25 + x * 0.8, y0 + 0.05, ze + z * 0.8)) for x, z in pts])
    m = bpy.data.materials.new('vetro-m')
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Roughness'].default_value = 0.03
    b.inputs['Alpha'].default_value = 0.15
    return {'a': [mont], 'n': [sulla_testa('lente', le, arm, m)]}, []


# ---------------------------------------------------------------- al collo
def al_collo(nome, bm, corpo, m):
    o = nuovo(nome, bm, sorgente=corpo)
    metti([o], m)
    return o


def petto(corpo, x, z, stacco=0.9):
    """Un punto davanti al petto, staccato dalla pelle quanto basta per stare sopra la maglia."""
    q = faccia_davanti(corpo, x, z)
    return Vector((x, (q.y if q else -6.0) - stacco, z))


def n_tie(corpo, arm, genere, sv):
    bm = bmesh.new()
    # la cravatta: nodo sotto il colletto e la lama che si allarga e scende fino alla pancia
    prof = [(56.4, 0.45), (55.6, 0.35), (54.8, 0.5), (49.0, 0.85), (44.5, 0.95), (43.6, 0.0)]
    prima = None
    for z, w in prof:
        c = petto(corpo, 0, z, 0.75)
        riga = [bm.verts.new((c.x - w, c.y, c.z)), bm.verts.new((c.x, c.y - 0.2, c.z)), bm.verts.new((c.x + w, c.y, c.z))]
        if prima:
            bm.faces.new((prima[0], prima[1], riga[1], riga[0]))
            bm.faces.new((prima[1], prima[2], riga[2], riga[1]))
        prima = riga
    spessa(bm, 0.15)
    return {'a': [al_collo('cravatta', bm, corpo, lucida('seta', rug=0.4))]}, []


def n_bowtie(corpo, arm, genere, sv):
    bm = bmesh.new()
    c = petto(corpo, 0, 56.2, 0.7)
    for sx in (-1, 1):
        cono(bm, (c.x, c.y, c.z), (c.x + sx * 1.7, c.y, c.z), 0.1, 0.9, seg=10)
    palla(bm, c + Vector((0, -0.1, 0)), 0.4)
    o = al_collo('papillon', bm, corpo, lucida('seta-p', rug=0.4))
    return {'a': [o]}, []


def n_scarf(corpo, arm, genere, sv):
    bm = bmesh.new()
    # l'anello attorno al collo e i due lembi davanti
    tornio(bm, [(1.0, 55.0), (1.12, 56.2), (1.0, 57.6)], 0, 0.2, 3.4, 3.3, seg=36)
    spessa(bm, 0.6)
    for sx, lung in ((-0.9, 9.0), (0.7, 7.0)):
        # il lembo parte dal giro (sotto il collo) e scende appoggiato al petto, sopra la maglia:
        # una fila di pezzi corti che seguono la curva, non un'asse dritta che entra nel petto
        n = 6
        # il primo punto sul giro stesso, davanti: così il lembo non si stacca dalla sciarpa
        giro = Vector((sx, 0.2 - 3.3 * 1.12 * math.sqrt(max(0.0, 1 - (sx / 3.4) ** 2)) - 0.3, 55.4))
        pts = [giro] + [petto(corpo, sx * (1 + 0.3 * k / n), 54.6 - (lung - 0.8) * (k - 1) / (n - 1), 1.5) for k in range(1, n + 1)]
        for c0, c1 in zip(pts, pts[1:]):
            d = c1 - c0
            rot = Vector((0, 0, -1)).rotation_difference(d.normalized()).to_matrix().to_4x4()
            bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((c0 + c1) / 2) @ rot @ Matrix.Diagonal((1.8, 0.45, d.length + 0.25, 1)))
    o = al_collo('sciarpa', bm, corpo, neutra('lana-s', rug=0.95))
    infittisci(o)
    return con_strati(o, lambda p, n: 1.0 if (p.z % 1.6) < 0.5 else 0.0), []


def n_pearls(corpo, arm, genere, sv):
    bm = bmesh.new()
    n = 30
    for i in range(n):
        a = 2 * math.pi * i / n
        # la collana scende davanti (più bassa sul petto che dietro)
        x, y = 3.3 * math.cos(a), 0.3 + 3.2 * math.sin(a)
        z = 55.6 - 1.4 * max(0.0, -math.sin(a)) ** 2
        p = Vector((x, y, z))
        if math.sin(a) < -0.2:
            q = petto(corpo, x, z, 0.35)
            p.y = min(p.y, q.y)
        palla(bm, p, 0.32, seg=8)
    return {'a': [al_collo('perle', bm, corpo, lucida('perla', rug=0.15))]}, []


def n_chain(corpo, arm, genere, sv):
    bm = bmesh.new()
    n = 26
    prev = None
    primo = None
    for i in range(n + 1):
        a = 2 * math.pi * i / n
        x, y = 3.2 * math.cos(a), 0.3 + 3.1 * math.sin(a)
        z = 55.4 - 3.0 * max(0.0, -math.sin(a)) ** 2
        p = Vector((x, y, z))
        if math.sin(a) < -0.2:
            q = petto(corpo, x, z, 0.35)
            p.y = min(p.y, q.y)
        if prev is not None:
            cono(bm, prev, p, 0.2, 0.2, seg=6)
        prev = p
    return {'a': [al_collo('catena', bm, corpo, lucida('oro-n', rug=0.2, metallo=0.95))]}, []


def n_medal(corpo, arm, genere, sv):
    na = bmesh.new()
    me = bmesh.new()
    giu = petto(corpo, 0, 49.5, 0.5)
    for sx in (-1, 1):
        cima = Vector((sx * 2.6, 0.3, 56.6))
        mid = petto(corpo, sx * 1.4, 53.5, 0.45)
        cono(na, cima, mid, 0.45, 0.45, seg=4)
        cono(na, mid, giu + Vector((0, 0, 0.8)), 0.45, 0.45, seg=4)
    nastro = al_collo('nastro', na, corpo, neutra('raso-m', rug=0.5))
    cono(me, giu + Vector((0, 0.15, 0)), giu + Vector((0, -0.35, 0)), 1.3, 1.3, seg=24)
    med = al_collo('medaglia', me, corpo, lucida('oro-med', rug=0.25, metallo=0.95))
    return {'a': [med], 'b': [nastro]}, []


def n_backpack(corpo, arm, genere, sv):
    zz = bmesh.new()
    # lo zaino sulla schiena e gli spallacci sulle spalle (secondo colore)
    q = None
    from mathutils.bvhtree import BVHTree
    bmesh.ops.create_cube(zz, size=1.0, matrix=Matrix.Translation((0, 5.6, 47.5)) @ Matrix.Diagonal((9.0, 3.4, 11.0, 1)))
    bmesh.ops.bevel(zz, geom=zz.edges[:], offset=1.0, segments=3, affect='EDGES')
    bmesh.ops.create_cube(zz, size=1.0, matrix=Matrix.Translation((0, 7.6, 45.0)) @ Matrix.Diagonal((6.5, 1.4, 5.0, 1)))
    zai = al_collo('zaino', zz, corpo, neutra('nylon', rug=0.7))
    sp = bmesh.new()
    for sx in (-1, 1):
        pts = [Vector((sx * 2.6, 4.0, 52.0)), Vector((sx * 3.2, 1.5, 57.2)), petto(corpo, sx * 3.6, 55.0, 0.5), petto(corpo, sx * 4.2, 49.0, 0.5), Vector((sx * 5.2, 3.0, 42.5))]
        for p0, p1 in zip(pts, pts[1:]):
            cono(sp, p0, p1, 0.55, 0.55, seg=4)
    spa = al_collo('spallacci', sp, corpo, neutra('cinghie', rug=0.8))
    return {'a': [zai], 'b': [spa]}, []


def _base(chiave):
    def f(corpo, arm, genere, sv):
        nomi = {'maglietta': vestiti.COMPLETO[genere], 'jeans': vestiti.COMPLETO[genere], 'scarpe': vestiti.SCARPE}
        return {'a': sv[chiave]}, ['Delete.' + nomi[chiave]]

    return f


CAPI = {
    'top-plain': t_plain,
    'top-print': t_print,
    'top-stripes': t_stripes,
    'top-xmas': t_xmas,
    'top-sweater': t_sweater,
    'top-sport': t_sport,
    'top-jersey': t_jersey,
    'top-polo': t_polo,
    'top-tank': t_tank,
    'top-plaid': t_plaid,
    'top-hawaii': t_hawaii,
    'top-vest': t_vest,
    'top-hoodie': t_hoodie,
    'top-jacket': t_jacket,
    'top-puffer': t_puffer,
    'top-suit': t_suit,
    'top-tuxedo': t_tuxedo,
    'pants-jeans': _base('jeans'),
    'pants-shorts': p_shorts,
    'pants-skirt': p_skirt,
    'pants-joggers': p_joggers,
    'pants-plaid': p_plaid,
    'pants-camo': p_camo,
    'pants-sequin': p_sequin,
    'pants-ripped': p_ripped,
    'pants-cargo': p_cargo,
    'shoes-base': _base('scarpe'),
    'shoes-boots': s_boots,
    'shoes-formal': s_formal,
    'shoes-cap': s_cap,
    'shoes-hightop': s_hightop,
    'shoes-checker': s_checker,
    'shoes-slippers': s_slippers,
    'shoes-sandals': s_sandals,
    'shoes-heels': s_heels,
    'hat-beanie': h_beanie,
    'hat-bandana': h_bandana,
    'hat-beret': h_beret,
    'hat-bucket': h_bucket,
    'hat-cap': h_cap,
    'hat-capback': h_capback,
    'hat-chef': h_chef,
    'hat-tophat': h_tophat,
    'hat-fedora': h_fedora,
    'hat-cowboy': h_cowboy,
    'hat-party': h_party,
    'hat-santa': h_santa,
    'hat-crown': h_crown,
    'hat-ltd_crown': h_crown_ltd,
    'hat-flowers': h_flowers,
    'hat-headphones': h_headphones,
    'hat-space': h_space,
    'glasses-round': g_round,
    'glasses-square': g_square,
    'glasses-sun': g_sun,
    'glasses-aviator': g_aviator,
    'glasses-ltd_shades': g_shades,
    'glasses-cateye': g_cateye,
    'glasses-heart': g_heart,
    'glasses-star': g_star,
    'glasses-3d': g_3d,
    'glasses-goggles': g_goggles,
    'glasses-monocle': g_monocle,
    'neck-tie': n_tie,
    'neck-bowtie': n_bowtie,
    'neck-scarf': n_scarf,
    'neck-pearls': n_pearls,
    'neck-chain': n_chain,
    'neck-medal': n_medal,
    'neck-backpack': n_backpack,
}


def capo(nome, corpo, arm, genere, sv):
    if nome not in CAPI:
        raise KeyError('capo sconosciuto: ' + nome)
    return CAPI[nome](corpo, arm, genere, sv)
