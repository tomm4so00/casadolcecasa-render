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
"$GH" workflow run pezzi.yml -f genere="$GENERE" -f figura="$FIG" -f pezzi="$PEZZI" -f anims="${ANIMS:-cammina fermo siede seduto}"
RUN=$PRIMA
while [ "$RUN" = "$PRIMA" ]; do sleep 3; RUN=$("$GH" run list --workflow pezzi.yml -L1 --json databaseId -q '.[0].databaseId'); done
echo "GIRO $RUN: https://github.com/tomm4so00/casadolcecasa-render/actions/runs/$RUN"
"$GH" run watch "$RUN" --interval 30 > /dev/null || true
D=pezzi-$FIG-$RUN
rm -rf "$D"
"$GH" run download "$RUN" -n "pezzi-$FIG" -D "$D"
P="$GIOCO/public/corpo-blender/pezzi"
mkdir -p "$P"
for f in "$D"/*.png; do
  b=$(basename "$f" .png)
  $FF -y -loglevel error -i "$f" -c:v libwebp -quality 85 "$P/$b.webp"
done
cp "$D"/*.json "$P/"
ls "$D"/*.json | sed 's|.*/||; s|\.json$||' | tr '\n' ' '
echo
echo PEZZI PRONTI
