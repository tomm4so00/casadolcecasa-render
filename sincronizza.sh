#!/bin/bash
# Copia qui gli script di Blender da prove-grafica (dove si scrivono e si provano sul PC).
set -e
DA=C:/Users/tomma/prove-grafica/blender
QUI=$(cd "$(dirname "$0")" && pwd)
cp "$DA/comune.py" "$QUI/blender/"
for f in mh vestiti pettina trasferisci base capi espressioni; do cp "$DA/personaggi/$f.py" "$QUI/blender/personaggi/"; done
for f in strati impacchetta; do cp "$DA/completa/$f.py" "$QUI/blender/completa/"; done
