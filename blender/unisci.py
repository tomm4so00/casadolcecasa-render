# Unisce i pezzi resi in parallelo (un'animazione e un verso per macchina) in una cartella sola,
# con un strati.json come quello di un giro unico sul PC.
#   python3 unisci.py <cartella dei pezzi> <cartella di uscita>
import glob, json, os, shutil, sys

src, dst = sys.argv[1:3]
os.makedirs(dst, exist_ok=True)
ORDINE = ['cammina', 'fermo', 'siede', 'seduto', 'pugno', 'sviene']
D = None
anim = {}
for d in sorted(glob.glob(os.path.join(src, '*', ''))):
    X = json.load(open(os.path.join(d, 'strati.json')))
    for f in os.listdir(d):
        if f.endswith('.png'):
            shutil.copy(os.path.join(d, f), dst)
    if D is None:
        D = X
    # l'ancora dipende solo dalla telecamera: deve tornare uguale in tutti i pezzi
    assert all(abs(a - b) < 0.05 for a, b in zip(X['ancora'], D['ancora'])), (d, X['ancora'], D['ancora'])
    for an, info in X['anim'].items():
        if an not in anim:
            anim[an] = info
            continue
        I = anim[an]
        assert I['n'] == info['n'], (an, I['n'], info['n'])
        I['versi'] = sorted(set(I['versi']) | set(info['versi']))
        I['bacino'].update(info['bacino'])
        I.setdefault('testa', {}).update(info.get('testa', {}))
# le animazioni nell'ordine solito, quelle nuove in coda
D['anim'] = {an: anim[an] for an in ORDINE + sorted(set(anim) - set(ORDINE)) if an in anim}
json.dump(D, open(os.path.join(dst, 'strati.json'), 'w'), indent=1)
print('UNITO', {an: v['versi'] for an, v in D['anim'].items()})
