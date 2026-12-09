# Impacchetta i fotogrammi di strati.py: un foglio unico per strato (stessa disposizione per tutti),
# ogni fotogramma ritagliato attorno a ciò che c'è (l'unione di tutti gli strati). Gli strati che il
# gioco tinge (pelle, capelli, vestiti) diventano grigi neutri, schiariti perché la parte in luce
# valga circa 1: il gioco li moltiplica per il colore e la luce resta quella giusta.
#   blender -b --python impacchetta.py -- <cartella dei png> <cartella di uscita> <nome>
import bpy, os, sys, json, math
import numpy as np

src, dst, nome = sys.argv[sys.argv.index('--') + 1 :][:3]
os.makedirs(dst, exist_ok=True)
D = json.load(open(f'{src}/strati.json'))
W, H = D['cella']
# il gioco tinge tutto tranne il viso (occhi, sopracciglia) e gli strati «n» dei capi (fibbie, lenti)
TINTI = {st for st in D['strati'] if st not in ('viso', 'n')}
LARGO = 2048
MARGINE = 4  # spazio per il contorno che il gioco aggiunge attorno alla figura


def leggi(p, W=W, H=H):
    im = bpy.data.images.load(p)
    a = np.empty(W * H * 4, dtype=np.float32)
    im.pixels.foreach_get(a)
    bpy.data.images.remove(im)
    return a.reshape(H, W, 4)[::-1]  # Blender parte dal basso


fotogrammi = []  # (anim, verso, i)
for an, info in D['anim'].items():
    for v in info['versi']:
        for i in range(info['n']):
            fotogrammi.append((an, v, i))

px = {}
rett = []
for an, v, i in fotogrammi:
    # un'animazione può avere un riquadro suo, col suo punto a terra (svenire)
    Wa, Ha = D['anim'][an].get('cella', (W, H))
    axa, aya = D['anim'][an].get('ancora', D['ancora'])
    strati = {st: leggi(f'{src}/{an}-{v}-{i:02d}-{st}.png', Wa, Ha) for st in D['strati']}
    alfa = sum(s[..., 3] for s in strati.values())
    ys, xs = np.nonzero(alfa > 0.004)
    if xs.size:
        x0, x1 = max(0, xs.min() - MARGINE), min(Wa, xs.max() + 1 + MARGINE)
        y0, y1 = max(0, ys.min() - MARGINE), min(Ha, ys.max() + 1 + MARGINE)
    else:
        # il pezzo non si vede da qui (la cravatta da dietro): un pixel trasparente sul punto a terra
        ax, ay = min(Wa - 1, int(axa)), min(Ha - 1, int(aya))
        x0, x1, y0, y1 = ax, ax + 1, ay, ay + 1
    px[(an, v, i)] = {st: s[y0:y1, x0:x1] for st, s in strati.items()}
    rett.append([(an, v, i), int(x0), int(y0), int(x1 - x0), int(y1 - y0), axa, aya])

# scaffali: i fotogrammi in fila, dal più alto
ordine = sorted(rett, key=lambda r: -r[4])
x = y = alt_riga = 0
pos = {}
for k, x0, y0, w, h, *_ in ordine:
    if x + w > LARGO:
        x, y = 0, y + alt_riga
        alt_riga = 0
    pos[k] = (x, y)
    x += w
    alt_riga = max(alt_riga, h)
ALTO = y + alt_riga

# guadagno degli strati tinti: la luce piena (il 92° percentile della luminosità) a 1
lum = lambda a: 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]
guadagno = {}
for st in D['strati']:
    if st not in TINTI:
        continue
    vals = np.concatenate([lum(p[st])[p[st][..., 3] > 0.95] for p in px.values()])
    guadagno[st] = float(min(2.5, 1.0 / max(0.05, np.percentile(vals, 92)))) if len(vals) else 1.0

ax, ay = D['ancora']
uscita = {'scala': D['scala'], 'strati': D['strati'], 'tinti': sorted(TINTI), 'foglio': [LARGO, ALTO], 'anim': {}}
for an, info in D['anim'].items():
    uscita['anim'][an] = {'n': info['n'], 'versi': info['versi'], 'ciclo': info['ciclo'], 'bacino': info['bacino'], 'f': {}}
    if info.get('testa'):
        uscita['anim'][an]['testa'] = info['testa']
for k, x0, y0, w, h, ax, ay in rett:
    an, v, i = k
    sx, sy = pos[k]
    # rettangolo nel foglio e dove sta rispetto al punto a terra (in pixel del foglio)
    uscita['anim'][an]['f'].setdefault(str(v), []).append([sx, sy, w, h, round(x0 - ax, 1), round(y0 - ay, 1)])

for st in D['strati']:
    foglio = np.zeros((ALTO, LARGO, 4), dtype=np.float32)
    for k, x0, y0, w, h, *_ in rett:
        sx, sy = pos[k]
        a = px[k][st].copy()
        if st in TINTI:
            g = np.clip(lum(a) * guadagno[st], 0, 1)
            a[..., 0] = a[..., 1] = a[..., 2] = g
        foglio[sy : sy + h, sx : sx + w] = a
    im = bpy.data.images.new(st, LARGO, ALTO, alpha=True)
    im.pixels.foreach_set(foglio[::-1].ravel())
    im.filepath_raw = f'{dst}/{nome}-{st}.png'
    im.file_format = 'PNG'
    im.save()
    print('FOGLIO', st, guadagno.get(st))

json.dump(uscita, open(f'{dst}/{nome}.json', 'w'), separators=(',', ':'))
print('FINE', LARGO, ALTO, len(rett), 'fotogrammi')
