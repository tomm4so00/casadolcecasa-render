# Capelli veri (curve sottili) pettinati dallo script, per le 9 acconciature del gioco
# (catalogues.ts BODY_PARTS.hairStyle), fedeli al disegno di oggi. Ogni capello parte dalla cute
# dentro l'attaccatura, segue il «verso del pettine» dell'acconciatura e non entra mai nella testa.
#   blender -b --python pettina.py -- <cartella> <maschio|femmina> [stili 0-8]
import bpy, bmesh, os, sys, math, random
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
sys.path.insert(0, os.path.dirname(__file__))
from comune import *
import mh

NOMI = ['corti', 'rasati', 'lunghi', 'coda', 'afro', 'cresta', 'caschetto', 'chignon', 'ciuffo']
FRANGIA = 0.5  # la frangetta finisce sopra le sopracciglia, come nel disegno di oggi


class Testa:
    """La testa: centro, raggi, la cute (facce sopra l'attaccatura) e il controllo delle collisioni
    con tutto il corpo. Angolo az: 0 davanti, ±π dietro, positivo verso la sinistra del personaggio
    (+X: MakeHuman guarda -Y). Altezza h: -1 mento, +1 cima."""

    def __init__(self, corpo):
        dg = bpy.context.evaluated_depsgraph_get()
        ev = corpo.evaluated_get(dg)
        me = ev.to_mesh()
        mw = corpo.matrix_world
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.transform(mw)
        bm.verts.ensure_lookup_table()
        # per le collisioni il corpo senza braccia: nella posa di partenza sono aperte, nel gioco
        # stanno lungo i fianchi; i capelli lunghi devono cadere su spalle e schiena
        ostacoli = bm.copy()
        dl = ostacoli.verts.layers.deform.active
        # con la posa «fermo» (braccia giù, POSA=1) spalle e braccio restano ostacoli: i capelli
        # lunghi si appoggiano sul deltoide invece di cadere nel buco lasciato dal braccio
        via_ossa = ('lowerarm_l', 'lowerarm_r', 'hand_l', 'hand_r') if os.environ.get('POSA') else ('upperarm_l', 'upperarm_r', 'lowerarm_l', 'lowerarm_r', 'hand_l', 'hand_r')
        braccia = [corpo.vertex_groups[n].index for n in via_ossa if n in corpo.vertex_groups]
        if dl is not None:
            via = [v for v in ostacoli.verts if sum(v[dl].get(i, 0) for i in braccia) > 0.35]
            bmesh.ops.delete(ostacoli, geom=via, context='VERTS')
        self.bvh = self.bvh_tutto = BVHTree.FromBMesh(ostacoli)
        gi = corpo.vertex_groups['head'].index
        testa = set(v.index for v in corpo.data.vertices if any(g_.group == gi and g_.weight > 0.9 for g_ in v.groups))
        ps = [bm.verts[i].co.copy() for i in testa if i < len(bm.verts)]
        lo = Vector([min(p[i] for p in ps) for i in range(3)])
        hi = Vector([max(p[i] for p in ps) for i in range(3)])
        self._lo, self._hi = lo, hi
        self.c = (lo + hi) / 2
        self.r = (hi - lo) / 2
        # senza orecchie: per le acconciature che le coprono (lunghi, caschetto) i capelli ci
        # passano sopra lisci invece di impigliarsi
        c_ = (lo + hi) / 2
        r_ = (hi - lo) / 2
        lisci = ostacoli.copy()
        via = [v for v in lisci.verts if abs(v.co.x - c_.x) > 0.86 * r_.x and -0.5 < (v.co.z - c_.z) / r_.z < 0.45 and abs(v.co.y - c_.y) < 0.7 * r_.y]
        bmesh.ops.delete(lisci, geom=via, context='VERTS')
        self.bvh_lisci = BVHTree.FromBMesh(lisci)
        bm.verts.ensure_lookup_table()
        self.facce = [f for f in bm.faces if all(v.index in testa for v in f.verts)]
        self.bm = bm

    def dove(self, p):
        u = p - self.c
        return math.atan2(-u.x, -u.y), u.z / self.r.z

    def radici(self, n, dentro, seme=1):
        """n punti a caso sulla cute dove dentro(az, h) è vero, con la normale."""
        random.seed(seme)
        cand = []
        for f in self.facce:
            c = f.calc_center_median()
            az, h = self.dove(c)
            if dentro(az, h):
                cand.append((f, f.calc_area()))
        tot = sum(a for _, a in cand)
        out = []
        for f, a in cand:
            k = n * a / tot
            m = int(k) + (1 if random.random() < k - int(k) else 0)
            vs = [v.co for v in f.verts]
            for _ in range(m):
                # punto a caso nel poligono (triangoli a ventaglio)
                i = random.randrange(1, len(vs) - 1)
                a_, b_ = random.random(), random.random()
                if a_ + b_ > 1:
                    a_, b_ = 1 - a_, 1 - b_
                p = vs[0] + (vs[i] - vs[0]) * a_ + (vs[i + 1] - vs[0]) * b_
                out.append((p, f.normal.copy()))
        return out

    def fuori(self, p, minimo):
        """Se p è dentro il corpo o troppo vicino, lo porta a `minimo` dalla pelle."""
        loc, nor, _, dist = self.bvh.find_nearest(p)
        if loc is None:
            return p
        d = (p - loc).dot(nor)
        if d < minimo:
            return loc + nor * minimo
        return p


def tangente(v, n):
    t = v - n * v.dot(n)
    return t.normalized() if t.length > 1e-6 else t


def ciocca(T, p0, n0, direzione, passi, lungo, stacco=0.25, gravita=0.0):
    """Un capello: parte da p0 un po' fuori dalla cute e a ogni passo va dove dice
    direzione(p, t) (t da 0 a 1), restando fuori dalla testa; la gravità lo tira giù."""
    p = p0 + n0 * stacco
    pts = [p.copy()]
    step = lungo / passi
    for i in range(passi):
        t = (i + 1) / passi
        d = direzione(p, t)
        if gravita:
            d = (d + Vector((0, 0, -gravita * t))).normalized()
        p = T.fuori(p + d * step, stacco)
        pts.append(p.copy())
    return pts


def cade(T, p0, n0, d0, lungo, passi=18, peso=0.3, stacco=0.25, forza=None, rumore=0.035, seme=0, aderenza=0.0, fino_a=None):
    """Un capello che cade come uno vero: parte nel verso del pettine, a ogni passo la gravità lo
    piega un poco verso il basso (niente angoli), si appoggia alla testa e alle spalle senza
    entrarci; `forza(p, t)` aggiunge una spinta (l'orlo che rientra, il ciuffo che torna
    indietro), `rumore` lo rende un po' irregolare."""
    rnd = random.Random(seme)
    p = p0 + n0 * stacco
    d = d0.normalized()
    pts = [p.copy()]
    step = lungo / passi
    for k in range(passi):
        t = (k + 1) / passi
        nd = d + Vector((0, 0, -peso))
        if forza:
            nd += forza(p, t)
        if aderenza and (fino_a is None or p.z > fino_a):
            # pettinati: restano appoggiati alla testa (verso la pelle quanto si allontanano)
            # verso una forma liscia attorno alla testa (orecchie comprese): niente capelli
            # che si infilano attorno alle orecchie
            u = p - T.c
            e = Vector((u.x / T.r.x, u.y / T.r.y, u.z / T.r.z))
            r_ = e.length
            if r_ > 1.12:
                nd += -u.normalized() * aderenza * min(1.0, (r_ - 1.12) * 3)
        nd += Vector((rnd.gauss(0, rumore), rnd.gauss(0, rumore), rnd.gauss(0, rumore)))
        nd.normalize()
        q = T.fuori(p + nd * step, stacco)
        if (q - p).length > 1e-6:
            d = (q - p).normalized()
        p = q
        pts.append(p.copy())
    return pts


def raccogli(ciocche, guide=260, forza=0.45, seme=3):
    """I capelli vicini si raccolgono in ciocche verso le punte (come i capelli veri): ogni
    capello si avvicina, più in punta, al capello-guida più vicino alla sua radice."""
    from mathutils.kdtree import KDTree
    per_lung = {}
    for idx, c in enumerate(ciocche):
        per_lung.setdefault(len(c), []).append(idx)
    rnd = random.Random(seme)
    for n, idxs in per_lung.items():
        if len(idxs) < 20 or n < 4:
            continue
        g = rnd.sample(idxs, min(guide, len(idxs) // 8 + 1))
        kd = KDTree(len(g))
        for j, gi in enumerate(g):
            kd.insert(ciocche[gi][0], j)
        kd.balance()
        nuove = {}
        for idx in idxs:
            _, j, _ = kd.find(ciocche[idx][0])
            gc = ciocche[g[j]]
            c = ciocche[idx]
            sp = c[0] - gc[0]
            out = []
            for k in range(n):
                t = k / (n - 1)
                f = forza * t * t
                tgt = gc[k] + sp
                out.append(c[k] + ((gc[k] + sp * (1 - 0.7 * t)) - c[k]) * f)
            nuove[idx] = out
        for idx, c in nuove.items():
            ciocche[idx] = c
    return ciocche


def capelli(nome, ciocche, raggio, colore, punta=0.25):
    """L'oggetto dei capelli (curve vere): un raggio che si assottiglia verso la punta."""
    cv = bpy.data.hair_curves.new(nome)
    if not ciocche:
        cv.add_curves([2])
        ciocche = [[Vector(), Vector((0, 0, 0.01))]]
    else:
        cv.add_curves([len(c) for c in ciocche])
    flat = [x for c in ciocche for p in c for x in p]
    cv.position_data.foreach_set('vector', flat)
    rad = cv.attributes.get('radius') or cv.attributes.new('radius', 'FLOAT', 'POINT')
    rr = []
    for c in ciocche:
        n = len(c)
        rr += [raggio * (1 - (1 - punta) * (j / max(1, n - 1))) for j in range(n)]
    rad.data.foreach_set('value', rr)
    o = bpy.data.objects.new(nome, cv)
    bpy.context.scene.collection.objects.link(o)
    m = bpy.data.materials.new('capelli ' + nome)
    m.use_nodes = True
    nt = m.node_tree
    for n_ in list(nt.nodes):
        if n_.type != 'OUTPUT_MATERIAL':
            nt.nodes.remove(n_)
    hb = nt.nodes.new('ShaderNodeBsdfHairPrincipled')
    hb.parametrization = 'COLOR'
    hb.inputs['Color'].default_value = (*srgb(colore), 1)
    hb.inputs['Roughness'].default_value = 0.32
    hb.inputs['Radial Roughness'].default_value = 0.4
    if 'Random Color' in hb.inputs:
        hb.inputs['Random Color'].default_value = 0.08
    nt.links.new(hb.outputs[0], nt.nodes['Material Output'].inputs[0])
    cv.materials.append(m)
    return o


def rasatura(T, nome, att, colore):
    """I capelli rasati: un velo sulla cute con tanti puntini del colore dei capelli (la pelle si
    vede tra un puntino e l'altro), più fitti in alto."""
    bm = bmesh.new()
    vmap = {}
    bordo = {}
    for f in T.facce:
        c = f.calc_center_median()
        az, h = T.dove(c)
        if h < att(az) - 0.1:
            continue
        vs = []
        for v in f.verts:
            if v.index not in vmap:
                vmap[v.index] = bm.verts.new(v.co + v.normal * 0.12)
                a_, h_ = T.dove(v.co)
                # sfuma sul bordo del taglio (niente scalini)
                bordo[vmap[v.index]] = max(0.0, min(1.0, (h_ - att(a_) + 0.1) / 0.2))
            vs.append(vmap[v.index])
        try:
            bm.faces.new(vs)
        except ValueError:
            pass
    bm.verts.index_update()
    pesi = [0.0] * len(bm.verts)
    for v, w in bordo.items():
        pesi[v.index] = w
    me = bpy.data.meshes.new(nome)
    bm.to_mesh(me)
    at = me.attributes.new('bordo', 'FLOAT', 'POINT')
    at.data.foreach_set('value', pesi)
    for p in me.polygons:
        p.use_smooth = True
    o = bpy.data.objects.new(nome, me)
    bpy.context.scene.collection.objects.link(o)
    m = bpy.data.materials.new(nome)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*srgb(colore), 1)
    b.inputs['Roughness'].default_value = 0.85
    tc = nt.nodes.new('ShaderNodeTexCoord')
    vo = nt.nodes.new('ShaderNodeTexVoronoi')
    vo.feature = 'F1'
    vo.inputs['Scale'].default_value = 28.0
    nt.links.new(tc.outputs['Object'], vo.inputs['Vector'])
    rm = nt.nodes.new('ShaderNodeMapRange')
    rm.inputs['From Min'].default_value = 0.0
    rm.inputs['From Max'].default_value = 0.42
    rm.inputs['To Min'].default_value = 0.9
    rm.inputs['To Max'].default_value = 0.45
    nt.links.new(vo.outputs['Distance'], rm.inputs['Value'])
    ab = nt.nodes.new('ShaderNodeAttribute')
    ab.attribute_name = 'bordo'
    mu = nt.nodes.new('ShaderNodeMath')
    mu.operation = 'MULTIPLY'
    nt.links.new(rm.outputs['Result'], mu.inputs[0])
    nt.links.new(ab.outputs['Fac'], mu.inputs[1])
    nt.links.new(mu.outputs[0], b.inputs['Alpha'])
    me.materials.append(m)
    return o


def attacca(o, arm):
    mw = o.matrix_world.copy()
    o.parent = arm
    o.parent_type = 'BONE'
    o.parent_bone = 'head'
    o.matrix_world = mw


def attaccatura(fronte, lati, nuca, larga=0.6):
    def f(az):
        a = abs(az)
        if a < larga:
            return fronte
        if a < math.pi / 2:
            t = (a - larga) / (math.pi / 2 - larga)
            return fronte + (lati - fronte) * (0.5 - 0.5 * math.cos(t * math.pi))
        t = (a - math.pi / 2) / (math.pi / 2)
        return lati + (nuca - lati) * (0.5 - 0.5 * math.cos(t * math.pi))
    return f


# ---------------------------------------------------------------- le acconciature
def stile(i, T, colore, densita=1.0):
    T.bvh = T.bvh_tutto
    C, R = T.c, T.r
    GIU = Vector((0, 0, -1))
    AVANTI = Vector((0, -1, 0))
    corona = C + Vector((0, 0.35 * R.y, 0.9 * R.z))  # il vortice, dietro in cima
    ciocche = []
    pezzi = []
    gruppo = []  # per il controllo a colori (DEBUGCOL): 0 frangia, 1 davanti, 2 lati e dietro

    def da_corona(p, n):
        """Il verso naturale: dal vortice verso fuori, lungo la testa."""
        return tangente(p - corona, n)

    def frangia_qui(az, h):
        return abs(az) < 0.75 and h > FRANGIA - 0.05

    def normale(p):
        loc, nor, _, _ = T.bvh.find_nearest(p)
        return nor if nor is not None else (p - C).normalized()

    if i in (0, 2, 3, 6, 7):
        # la frangetta, per tutte le acconciature che ce l'hanno nel gioco: dall'attaccatura in
        # avanti e giù, tagliata dritta all'altezza della frangia
        att = 0.55
        for p0, n0 in T.radici(int(2600 * densita), lambda az, h: abs(az) < 0.75 and att - 0.05 < h < att + 0.35, seme=7):
            az, h = T.dove(p0)
            lun = (h - FRANGIA) * R.z * 1.3

            d0 = tangente(AVANTI * 0.9 + GIU * 0.6 + Vector((-math.sin(az) * 0.25, 0, 0)), n0)
            sem = len(ciocche) + 11
            lun *= random.Random(sem).uniform(0.92, 1.05)
            pts = cade(T, p0, n0, d0, max(1.0, lun + 0.8), passi=10, peso=0.28, stacco=0.18, seme=sem)
            # taglio dritto all'altezza della frangia, con le punte appena irregolari
            zf = C.z + FRANGIA * R.z + random.Random(sem + 5).uniform(-0.12, 0.12)
            pts = [q for q in pts if q.z > zf]
            if len(pts) >= 3:
                ciocche.append(pts)
                gruppo.append(0)

    if i == 0:  # corti: aderenti, pettinati dalla corona, orecchie fuori
        att = attaccatura(0.55, 0.2, -0.3)
        for p0, n0 in T.radici(int(9000 * densita), lambda az, h: h > att(az) and not (abs(az) < 0.75 and h < 0.9), seme=1):
            sem = len(ciocche)
            ciocche.append(cade(T, p0, n0, da_corona(p0 + n0, n0) if (p0 - corona).length > 0.3 else tangente(AVANTI, n0), 3.4 * random.Random(sem).uniform(0.94, 1.04), passi=8, peso=0.12, stacco=0.2, seme=sem, rumore=0.015, aderenza=0.8))
        # il vortice: capelli corti in tutte le direzioni, così la cute non si vede
        for p0, n0 in T.radici(int(2200 * densita), lambda az, h: h > 0.6 and abs(az) > 2.0, seme=21):
            r = random.Random(len(ciocche))
            d0 = (da_corona(p0 + n0, n0) + tangente(Vector((r.uniform(-1, 1), r.uniform(-1, 1), 0)), n0) * 0.4).normalized()
            ciocche.append(cade(T, p0, n0, d0, 1.9, passi=8, peso=0.1, stacco=0.25, seme=len(ciocche), rumore=0.015))
    elif i == 1:  # rasati: un velo di puntini sulla cute
        att = attaccatura(0.55, 0.22, -0.35)
        pezzi.append(rasatura(T, 'rasati', att, colore))
    elif i in (2, 6):  # lunghi (alle spalle) e caschetto (al mento, l'orlo che rientra)
        if i == 6:
            # il caschetto copre le orecchie: le orecchie (solo la parte che sporge dal cranio)
            # non fanno da ostacolo, così i capelli non si gonfiano lì sopra
            T.bvh = T.bvh_lisci
        fine = C.z - (2.7 if i == 2 else 0.95) * R.z
        att = attaccatura(0.55, 0.0, -0.45)
        for p0, n0 in T.radici(int(14000 * densita), lambda az, h: h > att(az) and not (abs(az) < 0.75 and h < 0.9), seme=3):
            sem = len(ciocche)
            rnd = random.Random(sem)
            lato = 1.0 if p0.x >= C.x else -1.0
            az, h = T.dove(p0)
            # la riga in mezzo: davanti i capelli partono di lato, dietro dalla corona in giù
            if abs(az) < (1.6 if i == 2 else 1.05):
                d0 = tangente(Vector((lato * 0.6, 0.55, -0.6)) if i == 2 else Vector((lato * 0.35, 0.95, -0.5)), n0)
            else:
                # lati e dietro: giù e un poco indietro, mai verso il viso
                d0 = tangente(Vector((lato * 0.25, 0.35, -1.0)), n0)
            taglio = fine + rnd.uniform(-0.35, 0.35) * (1 if i == 6 else 2.5)

            def spinta(p, t, lato=lato, taglio=taglio):
                f = Vector()
                if p.y < C.y - 0.05 * R.y and p.z < C.z + 0.45 * R.z and abs(p.x - C.x) < 1.05 * R.x:
                    # il viso resta libero: le ciocche davanti scivolano ai lati della faccia
                    f += Vector((lato * 0.6, 0.45, 0))
                if i == 2 and p.z < C.z - 0.6 * R.z and p.y < C.y + 0.3 * R.y:
                    # sotto la mascella, davanti al collo: tornano dietro le spalle (niente ciuffi sul petto)
                    f += Vector((0, 0.18, 0))
                if i == 2 and p.z < C.z - 0.6 * R.z and abs(p.x - C.x) > 1.15 * R.x:
                    # sulle spalle larghe (l'uomo) le ciocche scivolavano verso il braccio e facevano
                    # una palla: tornano verso la schiena
                    f += Vector((-lato * 0.3 * min(1.0, (abs(p.x - C.x) - 1.15 * R.x) / R.x), 0.1, 0))
                if i == 6 and p.z < taglio + 1.6:
                    # l'orlo del caschetto rientra verso il collo
                    dentro = Vector((C.x - p.x, C.y - p.y, 0))
                    if dentro.length > 1e-4:
                        f += dentro.normalized() * 0.45 * (1 - (p.z - taglio) / 1.6)
                return f
            # lunghe abbastanza da arrivare sempre al taglio: quelle della corona girano attorno
            # alla nuca e prima finivano sopra le altre (lo scalino dietro)
            lun = (p0.z - taglio) * (1.2 if i == 6 else 1.6) + (2.0 if i == 6 else 4.0)
            pts = cade(T, p0, n0, d0, lun, passi=26 if i == 6 else 34, peso=0.32, stacco=0.75 if i == 6 else 0.3, forza=spinta, seme=sem, aderenza=1.0 if i == 6 else 1.4, fino_a=C.z + (0.1 if i == 6 else -0.55) * R.z, rumore=0.01)
            # tagliati all'altezza giusta (punte un poco irregolari)
            if i == 2:
                # sotto la mascella i capelli stanno dietro le spalle (niente ciuffi sul petto)
                zm = C.z - 0.7 * R.z
                yb = C.y + 0.55 * R.y
                for k, q in enumerate(pts):
                    if q.z < zm:
                        f_ = min(1.0, (zm - q.z) / 2.0)
                        if q.y < yb:
                            q = Vector((q.x, q.y + (yb - q.y) * f_, q.z))
                        # e non più larghi della testa: dietro la schiena, non sulle spalle, dove nel
                        # gioco il braccio che oscilla ci passerebbe dentro (i capelli seguono la testa)
                        xm = 1.3 * R.x
                        if abs(q.x - C.x) > xm:
                            q = Vector((q.x - math.copysign((abs(q.x - C.x) - xm) * f_, q.x - C.x), q.y, q.z))
                        pts[k] = T.fuori(q, 0.3)
            tagliati = [q for q in pts if q.z > taglio]
            ciocche.append(tagliati if len(tagliati) >= 3 else pts[:3])
            gruppo.append(1 if abs(az) < 1.6 else 2)
    elif i == 3:  # coda: l'elastico al centro dietro la testa, la coda scende lungo la nuca
        el = T.fuori(C + Vector((0, 1.0 * R.y, 0.15 * R.z)), 0.9)
        dietro = Vector((0, 1, 0))
        att = attaccatura(0.55, 0.15, -0.35)
        for p0, n0 in T.radici(int(9000 * densita), lambda az, h: h > att(az) and not (abs(az) < 0.75 and h < 0.9), seme=4):
            sem = len(ciocche)
            rnd = random.Random(sem)

            def verso_el(p, t):
                n = normale(p)
                return tangente(el - p, n) * 0.8
            testa_pts = cade(T, p0, n0, tangente(el - p0, n0), (el - p0).length * 1.05, passi=10, peso=0.0, stacco=0.25, forza=verso_el, rumore=0.008, seme=sem, aderenza=1.0)
            # dall'elastico: un poco indietro, poi giù; la coda si stringe verso la punta
            o_ = el + Vector((rnd.gauss(0, 0.55), 0, rnd.gauss(0, 0.55)))
            asse = el + Vector((0, 1.2, -2.0))

            def stringi(p, t, o_=o_):
                q = Vector((asse.x - p.x, 0, 0))
                return q * 0.12 * t
            coda = cade(T, o_, dietro, dietro * 0.8 + Vector((0, 0, -0.6)), 11 * rnd.uniform(0.9, 1.04), passi=16, peso=0.35, stacco=0.3, forza=stringi, seme=sem + 1, rumore=0.01)
            ciocche.append(testa_pts + coda[1:])
        bpy.ops.mesh.primitive_torus_add(location=el, major_radius=1.05, minor_radius=0.4)
        tor = bpy.context.active_object
        tor.rotation_euler = dietro.to_track_quat('Z', 'Y').to_euler()
        tor.data.materials.append(materiale('elastico', '#e74c3c', rugosita=0.45))
        pezzi.append(tor)
    elif i == 4:  # afro: ricci che escono in una nuvola grande
        att = attaccatura(0.42, 0.0, -0.45)
        for p0, n0 in T.radici(int(12000 * densita), lambda az, h: h > att(az), seme=5):
            random.seed(int(abs(p0.x * 997 + p0.y * 131 + p0.z * 17)))
            ph = random.random() * 6.28

            def d(p, t, n0=n0, ph=ph):
                # un'elica attorno alla direzione verso fuori
                a = t * 22 + ph
                side = n0.cross(Vector((0, 0, 1)))
                side = side.normalized() if side.length > 1e-4 else Vector((1, 0, 0))
                up = n0.cross(side)
                return (n0 * 0.8 + side * math.cos(a) * 0.9 + up * math.sin(a) * 0.9).normalized()
            ciocche.append(ciocca(T, p0, n0, d, 18, 0.62 * (R.x + R.z) * (0.85 + 0.3 * random.random()), stacco=0.25))
    elif i == 5:  # cresta: lati rasati, al centro capelli dritti a punte
        att = attaccatura(0.55, 0.22, -0.35)
        pezzi.append(rasatura(T, 'cresta lati', att, colore))
        for p0, n0 in T.radici(int(20000 * densita), lambda az, h: h > att(az) and abs(T.c.x - 0) >= 0, seme=6):
            if abs(p0.x - C.x) < 0.2 * R.x and T.dove(p0)[1] > -0.1:
                # la striscia: dritta verso l'alto, in avanti davanti; raccolta a punte
                az, h = T.dove(p0)
                k = round(((math.atan2(p0.z - C.z, -(p0.y - C.y))) / 0.35))
                alto = 4.5 if p0.y < C.y else 3.2
                cima = C + Vector((0, 0, 0)) + (p0 - C).normalized() * ((p0 - C).length + alto)
                if p0.y < C.y:
                    cima += AVANTI * 1.6
                ciocche.append(ciocca(T, p0, n0, lambda p, t, cima=cima: (cima - p).normalized(), 6, alto * 1.05, stacco=0.1))

    elif i == 7:  # chignon: tutto tirato verso la cima e avvolto in una crocchia tonda
        rb = 2.5
        B = T.fuori(C + Vector((0, 0.15 * R.y, R.z)), 0.3) + Vector((0, 0, rb * 0.85))
        base = B - Vector((0, 0, rb * 0.8))
        att = attaccatura(0.55, 0.15, -0.35)
        rad = T.radici(int(9000 * densita), lambda az, h: h > att(az) and not (abs(az) < 0.75 and h < 0.9), seme=8)
        for j, (p0, n0) in enumerate(rad):
            def verso_b(p, t):
                n = normale(p)
                return tangente(base - p, n) * 0.8
            pts = cade(T, p0, n0, tangente(base - p0, n0), (base - p0).length * 1.05, passi=10, peso=0.0, stacco=0.25, forza=verso_b, rumore=0.01, seme=j)
            # avvolto sulla palla: una spirale che sale dalla base alla cima, ogni capello sfasato
            a0 = j * 2.39996
            giro = []
            for k in range(1, 15):
                s_ = k / 14
                lat = -0.75 + s_ * 2.0
                lon = a0 + s_ * 7.5
                rr = rb * (1.0 + 0.04 * math.sin(lon * 3 + j))
                giro.append(B + Vector((math.cos(lat) * math.cos(lon) * rr, math.cos(lat) * math.sin(lon) * rr, math.sin(lat) * rr * 0.9)))
            ciocche.append(pts + giro)
        # dentro la crocchia: un nucleo del colore dei capelli (tra un capello e l'altro non si vede il vuoto)
        bpy.ops.mesh.primitive_uv_sphere_add(location=B, radius=rb * 0.88)
        nucleo = bpy.context.active_object
        nucleo.scale.z = 0.9
        nucleo.data.materials.append(materiale('nucleo', colore, rugosita=0.6))
        pezzi.append(nucleo)
    elif i == 8:  # ciuffo: lati corti, sopra pettinati all'indietro, davanti un ciuffo morbido che si alza e torna indietro
        att = attaccatura(0.6, 0.22, -0.3)
        for p0, n0 in T.radici(int(12000 * densita), lambda az, h: h > att(az), seme=9):
            az, h = T.dove(p0)
            sem = len(ciocche)
            rnd = random.Random(sem)
            sopra = abs(p0.x - C.x) < 0.62 * R.x and h > 0.35
            if sopra and p0.y < C.y + 0.2 * R.y:
                # il ciuffo: più lungo e alto davanti, si alza e ricade all'indietro sulla testa
                davanti_k = max(0.0, min(1.0, (C.y + 0.2 * R.y - p0.y) / (1.2 * R.y)))
                lun = (3.2 + 2.6 * davanti_k) * rnd.uniform(0.94, 1.04)

                def indietro(p, t):
                    return Vector((0, 1.2 * t, -0.35 * t))
                d0 = (n0 * (0.6 + 0.5 * davanti_k) + Vector((0, 0.35, 0)) + AVANTI * 0.25 * davanti_k).normalized()
                ciocche.append(cade(T, p0, n0, d0, lun, passi=16, peso=0.0, stacco=0.2, forza=indietro, rumore=0.01, seme=sem))
            elif sopra:
                # la parte alta dietro il ciuffo: pettinata indietro
                ciocche.append(cade(T, p0, n0, tangente(Vector((0, 1, -0.2)), n0), 3.0 * rnd.uniform(0.92, 1.05), passi=16, peso=0.05, stacco=0.25, rumore=0.01, seme=sem, aderenza=0.8))
            else:
                # i lati e la nuca: corti, pettinati indietro
                ciocche.append(cade(T, p0, n0, tangente(Vector((0, 1, -0.5)), n0), 1.3 * rnd.uniform(0.9, 1.08), passi=16, peso=0.05, stacco=0.15, rumore=0.01, seme=sem, aderenza=1.0))
    print('CIOCCHE', i, len(ciocche), sum(1 for c in ciocche if abs(T.dove(c[0])[0]) < 0.95))
    if i not in (1, 4) and not os.environ.get('SENZA_CIOCCHE'):
        ciocche = raccogli(ciocche, forza=0.35 if i in (0, 8) else 0.3 if i in (2, 3) else 0.5)
    if os.environ.get('DEBUGCOL') and len(gruppo) == len(ciocche):
        out_ = []
        for g_, col in ((0, '#e03030'), (1, '#3060e0'), (2, '#30b040')):
            sel = [c for c, gg in zip(ciocche, gruppo) if gg == g_]
            out_.append(capelli(f'{NOMI[i]}{g_}', sel, 0.05, col))
        return out_ + pezzi
    o = capelli(NOMI[i], ciocche, 0.05 if i not in (1, 5) else 0.035, colore)
    return [o] + pezzi


if __name__ == '__main__':
    a = argomenti()
    out, genere = a[:2]
    quali = [int(x) for x in a[2].split(',')] if len(a) > 2 else list(range(9))
    dens = float(os.environ.get('DENSITA', '1'))
    os.makedirs(out, exist_ok=True)
    pulisci()
    S = 16
    s, cam = scena(S, int(34 * S), int(36 * S), centro=(0, 0, 60), campioni=64)
    s.render.use_freestyle = False
    corpo, arm = mh.persona(genere)
    bpy.context.view_layer.update()
    k = mh.ALTO / corpo.dimensions.z
    arm.scale = [v * k for v in arm.scale]
    bpy.context.view_layer.update()
    # in piedi a braccia giù (la posa «fermo» delle animazioni): i capelli lunghi cadono sulle
    # spalle vere, non sulle braccia aperte della posa di partenza
    import base
    from trasferisci import trasferisci, verso
    gira = 0.0
    if os.environ.get('POSA'):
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
        bpy.context.view_layer.update()
        mappa = {b.name: b.name for b in arm.data.bones if b.name in src.data.bones}
        mappa['head'] = 'Head'
        mappa['Root'] = 'root'
        act = trasferisci(src, arm, bpy.data.actions['Idle_Loop'], 'fermo', mappa)
        # schiena, collo e testa dritti (la testa guarda avanti); braccia e gambe dalla posa vera
        for fc, coll in base.curve(act):
            if any(f'"{n}"' in fc.data_path for n in ('spine_01', 'spine_02', 'spine_03', 'neck_01', 'head')):
                coll.remove(fc)
        for n in ('spine_01', 'spine_02', 'spine_03', 'neck_01', 'head'):
            arm.pose.bones[n].rotation_quaternion = (1, 0, 0, 0)
        src.hide_render = True
        gira = -math.pi / 2 - verso(arm, act)  # guarda -Y, come nella posa di partenza
        arm.animation_data.action = act
        s.frame_set(int(act.frame_range[0]))
        arm.rotation_euler.z = gira
        bpy.context.view_layer.update()
    T = Testa(corpo)
    # l'inquadratura sulla testa
    fwd = cam.rotation_euler.to_matrix() @ Vector((0, 0, -1))
    cam.location = T.c + Vector((0, 0, -1.5)) - fwd * 1500
    print('TESTA', tuple(round(x, 1) for x in T.c), tuple(round(x, 1) for x in T.r), len(T.facce))
    for i in quali:
        pezzi = stile(i, T, '#4a2c1a', dens)
        for p in pezzi:
            attacca(p, arm)
        for giro, v in ((0, 'davanti'), (180, 'dietro')):
            arm.rotation_euler.z = gira + math.radians(giro)
            bpy.context.view_layer.update()
            # l'inquadratura segue la testa
            hc = arm.matrix_world @ arm.pose.bones['head'].head
            cam.location = hc + Vector((0, 0, 3.0)) - fwd * 1500
            rendi(f'{out}/{genere}-{i}-{v}.png')
        arm.rotation_euler.z = gira
        # la scena va aggiornata: i capelli dopo si attaccano all'osso nella posa giusta
        bpy.context.view_layer.update()
        for p in pezzi:
            bpy.data.objects.remove(p, do_unlink=True)
        print('STILE', i, NOMI[i], len(bpy.data.objects))
    print('FATTO')
