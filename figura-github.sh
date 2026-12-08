#!/bin/bash
# Come completa/figura.sh, ma i render li fa GitHub, 14 macchine in parallelo: copia gli script,
# li carica, lancia il giro, aspetta, scarica i fogli e li mette in WebP nella cartella del gioco.
#   bash figura-github.sh <maschio|femmina> <nome nel gioco: uomo|donna> [CAPELLI=3 ...]
# ANIMS="cammina fermo" per rifare solo quelle (ma i fogli si rifanno da quelle sole: di solito tutte).
set -e
GENERE=$1
NOME=$2
shift 2
EXTRA="$*"
GIOCO=${GIOCO:-C:/Users/tomma/casadolcecasa-blender}
GH="$(cygpath -u "$LOCALAPPDATA")/Programs/gh/bin/gh.exe"
FF=/c/Users/tomma/Programmi/ffmpeg/bin/ffmpeg.exe
QUI=$(cd "$(dirname "$0")" && pwd)
cd "$QUI"
bash sincronizza.sh
git add -A
git diff --cached --quiet || git commit -qm "Script di Blender aggiornati"
git push -q origin main
PRIMA=$("$GH" run list --workflow figura.yml -L1 --json databaseId -q '.[0].databaseId' 2>/dev/null || true)
"$GH" workflow run figura.yml -f genere="$GENERE" -f nome="$NOME" -f anims="${ANIMS:-cammina fermo siede seduto}" -f extra="$EXTRA"
RUN=$PRIMA
while [ "$RUN" = "$PRIMA" ]; do sleep 3; RUN=$("$GH" run list --workflow figura.yml -L1 --json databaseId -q '.[0].databaseId'); done
echo "GIRO $RUN: https://github.com/tomm4so00/casadolcecasa-render/actions/runs/$RUN"
"$GH" run watch "$RUN" --exit-status --interval 20 > /dev/null
rm -rf "fogli-$NOME"
"$GH" run download "$RUN" -n "figura-$NOME" -D "fogli-$NOME"
D="$GIOCO/public/corpo-blender"
for f in fogli-$NOME/$NOME-*.png; do
  b=$(basename "$f" .png)
  $FF -y -loglevel error -i "$f" -c:v libwebp -quality 85 "$D/$b.webp"
done
cp "fogli-$NOME/$NOME.json" "$D/$NOME.json"
du -cb "$D/$NOME"* | tail -1
echo FIGURA PRONTA
