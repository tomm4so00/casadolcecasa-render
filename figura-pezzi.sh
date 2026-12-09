#!/bin/bash
# I pezzi del personaggio componibile resi su GitHub (workflow Pezzi), poi in WebP nel gioco.
#   bash figura-pezzi.sh <maschio|femmina> <uomo|donna> "<pezzo> <pezzo> ..."
set -e
GENERE=$1
FIG=$2
PEZZI=$3
GIOCO=${GIOCO:-C:/Users/tomma/casadolcecasa-blender}
GH="$(cygpath -u "$LOCALAPPDATA")/Programs/gh/bin/gh.exe"
FF=/c/Users/tomma/Programmi/ffmpeg/bin/ffmpeg.exe
QUI=$(cd "$(dirname "$0")" && pwd)
cd "$QUI"
bash sincronizza.sh
git add -A
git diff --cached --quiet || git commit -qm "Script di Blender aggiornati"
git push -q origin main
PRIMA=$("$GH" run list --workflow pezzi.yml -L1 --json databaseId -q '.[0].databaseId' 2>/dev/null || true)
"$GH" workflow run pezzi.yml -f genere="$GENERE" -f figura="$FIG" -f pezzi="$PEZZI" -f anims="${ANIMS:-cammina fermo siede seduto pugno sviene}" -f suffisso="${SUFFISSO:-}"
RUN=$PRIMA
while [ "$RUN" = "$PRIMA" ]; do sleep 3; RUN=$("$GH" run list --workflow pezzi.yml -L1 --json databaseId -q '.[0].databaseId'); done
echo "GIRO $RUN: https://github.com/tomm4so00/casadolcecasa-render/actions/runs/$RUN"
"$GH" run watch "$RUN" --interval 30 > /dev/null || true
D=pezzi-$FIG-$RUN
rm -rf "$D"
# GitHub a volte rifiuta lo scaricamento (503, troppo traffico): si riprova, il giro è già reso
for t in 1 2 3 4 5; do
  "$GH" run download "$RUN" -n "pezzi-$FIG" -D "$D" && break
  [ $t = 5 ] && exit 1
  echo "scaricamento rifiutato, riprovo fra $((t * 5)) minuti"; sleep $((t * 300))
done
P="$GIOCO/public/corpo-blender/pezzi"
mkdir -p "$P"
for f in "$D"/*.png; do
  b=$(basename "$f" .png)
  $FF -y -loglevel error -i "$f" -c:v libwebp -quality 85 "$P/$b.webp"
done
cp "$D"/*.json "$P/"
# l'indice dei pezzi che ci sono, per figura: il gioco non aspetta quelli che mancano
python - "$P" <<'PY'
import glob, json, os, sys
d = sys.argv[1]
ix = {}
for f in sorted(glob.glob(os.path.join(d, '*.json'))):
    n = os.path.basename(f)[:-5]
    if n == 'indice':
        continue
    fig, pezzo = n.split('-', 1)
    ix.setdefault(fig, []).append(pezzo)
json.dump(ix, open(os.path.join(d, 'indice.json'), 'w'), separators=(',', ':'))
print('INDICE', {k: len(v) for k, v in ix.items()})
PY
ls "$D"/*.json | sed 's|.*/||; s|\.json$||' | tr '\n' ' '
echo
echo PEZZI PRONTI
