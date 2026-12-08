# Trasferimento delle animazioni da uno scheletro a un altro (Quaternius → MakeHuman, poi Mixamo):
# stessi nomi di ossa (o una mappa), pose di partenza diverse. Per ogni fotogramma ogni osso del
# personaggio prende la stessa ROTAZIONE NEL MONDO che l'osso sorgente ha rispetto alla sua posa
# di riferimento; prima il personaggio viene messo nella stessa posa di riferimento della sorgente
# (ogni osso puntato come l'osso sorgente). Il bacino si sposta come quello della sorgente, in
# proporzione alla lunghezza delle gambe. Il risultato è un'azione normale sul personaggio.
import bpy
from mathutils import Matrix, Vector, Quaternion


def _ordine(arm):
    """Ossa dal padre ai figli."""
    out = []

    def giu(b):
        out.append(b)
        for c in b.children:
            giu(c)

    for b in arm.data.bones:
        if b.parent is None:
            giu(b)
    return out


def _mondo_riposo(arm):
    """Matrici nel mondo di ogni osso a riposo (solo rotazione e posizione)."""
    mw = arm.matrix_world
    return {b.name: mw @ b.matrix_local for b in arm.data.bones}


def _mondo_posa(arm):
    mw = arm.matrix_world
    return {pb.name: mw @ pb.matrix for pb in arm.pose.bones}


def _rot(m):
    return m.to_quaternion().normalized()


BRACCIA = ('upperarm', 'lowerarm', 'hand', 'thumb', 'index', 'middle', 'ring', 'pinky')


def _da_allineare(nome):
    return any(nome.startswith(b) for b in BRACCIA)


def riferimento(src, tgt, mappa, src_rif=None):
    """La posa di riferimento del personaggio: ogni osso mappato punta come il suo osso sorgente
    nella posa di riferimento della sorgente (di solito il riposo). Restituisce le rotazioni nel
    mondo di riferimento del personaggio."""
    s_rif = src_rif or _mondo_riposo(src)
    t_rest = _mondo_riposo(tgt)
    rif = {}
    for b in _ordine(tgt):
        r_rest = _rot(t_rest[b.name])
        if b.parent and b.parent.name in rif:
            # eredita il cambio del padre
            dp = rif[b.parent.name] @ _rot(t_rest[b.parent.name]).inverted()
            r = dp @ r_rest
        else:
            r = r_rest
        s = mappa.get(b.name)
        # si allineano solo braccia e mani (A o T secondo lo scheletro): bacino, schiena, collo,
        # testa e gambe sono già dritti in tutti e due, e le loro ossa «puntano» in modi diversi
        # (allinearle piegava la testa in giù)
        if s and s in s_rif and _da_allineare(b.name):
            # gira l'osso perché la sua direzione (asse y) sia quella dell'osso sorgente
            d_now = r @ Vector((0, 1, 0))
            d_src = _rot(s_rif[s]) @ Vector((0, 1, 0))
            r = d_now.rotation_difference(d_src) @ r
        rif[b.name] = r.normalized()
    return rif


def _avanti(arm, mappa_nome=lambda n: n):
    """Il davanti a riposo: dal tallone alla punta dei piedi (osso foot → ball), in orizzontale."""
    mw = arm.matrix_world
    d = Vector()
    for s_ in 'lr':
        f = arm.data.bones[mappa_nome('foot_' + s_)]
        b = arm.data.bones[mappa_nome('ball_' + s_)]
        d += (mw @ b.head_local) - (mw @ f.head_local)
    d.z = 0
    return d.normalized()


def allinea_verso(src, tgt, mappa):
    """Gira la sorgente perché a riposo guardi dove guarda il personaggio: le rotazioni nel mondo
    si possono copiare solo se i due sono girati allo stesso modo."""
    import math
    inv = {v: k for k, v in mappa.items()}
    a_s = _avanti(src)
    a_t = _avanti(tgt, lambda n: n)
    ang = math.atan2(a_t.y, a_t.x) - math.atan2(a_s.y, a_s.x)
    src.rotation_mode = 'XYZ'
    src.rotation_euler.z += ang
    bpy.context.view_layer.update()
    return ang


def trasferisci(src, tgt, azione, nome, mappa, bacino=('pelvis', 'pelvis'), passo=1, src_rif=None):
    """Crea sul personaggio `tgt` l'azione `nome` copiando `azione` della sorgente `src`."""
    scn = bpy.context.scene
    if not src.get('allineata'):
        allinea_verso(src, tgt, mappa)
        src['allineata'] = 1
    if not src.animation_data:
        src.animation_data_create()
    src.animation_data.action = azione
    if hasattr(src.animation_data, 'action_slot') and azione.slots:
        src.animation_data.action_slot = azione.slots[0]
    f0, f1 = [int(round(x)) for x in azione.frame_range]

    s_rif = src_rif or _mondo_riposo(src)
    t_rif = riferimento(src, tgt, mappa, s_rif)
    t_rest_arm = {b.name: b.matrix_local for b in tgt.data.bones}
    tw = tgt.matrix_world
    tw_rot = _rot(tw)
    # spostamento del bacino: in proporzione all'altezza del bacino a riposo
    sb, tb = bacino
    s_b0 = s_rif[sb].translation
    t_b0 = (tw @ tgt.data.bones[tb].matrix_local).translation
    k = (t_b0.z - tw.translation.z) / max(1e-6, (s_b0.z - src.matrix_world.translation.z))

    act = bpy.data.actions.new(nome)
    if not tgt.animation_data:
        tgt.animation_data_create()
    tgt.animation_data.action = act
    for pb in tgt.pose.bones:
        pb.rotation_mode = 'QUATERNION'

    ordine = _ordine(tgt)
    for f in range(f0, f1 + 1, passo):
        scn.frame_set(f)
        s_now = _mondo_posa(src)
        pose_arm = {}
        for b in ordine:
            pb = tgt.pose.bones[b.name]
            s = mappa.get(b.name)
            if s and s in s_now:
                # rotazione nel mondo = cambio della sorgente rispetto al suo riferimento, applicato
                # al riferimento del personaggio
                r_w = _rot(s_now[s]) @ _rot(s_rif[s]).inverted() @ t_rif[b.name]
            else:
                # osso senza sorgente: segue il padre come a riferimento
                if b.parent and b.parent.name in pose_arm:
                    pr = tw_rot @ _rot(pose_arm[b.parent.name])
                    r_w = pr @ (t_rif[b.parent.name].inverted() @ t_rif[b.name])
                else:
                    r_w = t_rif[b.name]
            r_a = tw_rot.inverted() @ r_w
            # posizione: dal padre (la catena), il bacino come la sorgente
            if b.parent:
                rel = t_rest_arm[b.parent.name].inverted() @ t_rest_arm[b.name]
                head = (pose_arm[b.parent.name] @ rel).translation
            else:
                head = t_rest_arm[b.name].translation
            if b.name == tb and sb in s_now:
                dw = (s_now[sb].translation - s_b0) * k
                head = tw.inverted() @ ((tw @ t_rest_arm[b.name]).translation + dw)
            M = Matrix.Translation(head) @ r_a.to_matrix().to_4x4()
            pose_arm[b.name] = M
            # da armatura a «basis» (la posa relativa al riposo e al padre)
            if b.parent:
                rel = t_rest_arm[b.parent.name].inverted() @ t_rest_arm[b.name]
                basis = rel.inverted() @ pose_arm[b.parent.name].inverted() @ M
            else:
                basis = t_rest_arm[b.name].inverted() @ M
            loc, rot, _ = basis.decompose()
            pb.rotation_quaternion = rot
            pb.keyframe_insert('rotation_quaternion', frame=f)
            if b.name == tb:
                pb.location = loc
                pb.keyframe_insert('location', frame=f)
    return act


def verso(arm, azione, fr=0.5):
    """Dove guarda il personaggio a metà dell'azione: l'angolo (radianti) del davanti del bacino,
    preso dalle due anche (da destra a sinistra) girate di un quarto."""
    import math
    tgt_act = arm.animation_data.action
    arm.animation_data.action = azione
    f0, f1 = azione.frame_range
    bpy.context.scene.frame_set(int(f0 + (f1 - f0) * fr))
    m = arm.matrix_world
    l = (m @ arm.pose.bones['thigh_l'].head)
    r = (m @ arm.pose.bones['thigh_r'].head)
    d = l - r
    arm.animation_data.action = tgt_act
    return math.atan2(d.y, d.x) - math.pi / 2
