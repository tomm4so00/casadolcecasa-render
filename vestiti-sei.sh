#!/bin/bash
# Solo i vestiti (maglie, pantaloni, scarpe, cappelli, occhiali, collo) di una figura, con le 6 animazioni (cammina, fermo, siede, seduto, pugno, sviene),
# in giri da meno di 256 lavori (pezzi × animazioni, il limite di GitHub per giro).
#   bash tutti-sei.sh <maschio|femmina> <uomo|donna>
cd "$(dirname "$0")"
export ANIMS="cammina fermo siede seduto pugno sviene"
A="top-plain top-print top-stripes top-xmas top-sweater top-sport top-jersey top-polo top-tank top-plaid top-hawaii top-vest top-hoodie top-jacket top-puffer top-suit top-tuxedo pants-jeans pants-shorts pants-skirt pants-joggers pants-plaid pants-camo pants-sequin pants-ripped pants-cargo"
B1="shoes-base shoes-boots shoes-formal shoes-cap shoes-hightop shoes-checker shoes-slippers shoes-sandals shoes-heels hat-beanie hat-bandana hat-beret hat-bucket hat-cap hat-capback hat-chef hat-tophat hat-fedora hat-cowboy hat-party hat-santa hat-crown"
B2="hat-ltd_crown hat-flowers hat-headphones hat-space glasses-round glasses-square glasses-sun glasses-aviator glasses-ltd_shades glasses-cateye glasses-heart glasses-star glasses-3d glasses-goggles glasses-monocle neck-tie neck-bowtie neck-scarf neck-pearls neck-chain neck-medal neck-backpack"
T="corpo capelli-0 capelli-1 capelli-2 capelli-3 capelli-4 capelli-5 capelli-6 capelli-7 capelli-8 viso-felice viso-sorpreso viso-triste viso-arrabbiato viso-imbarazzato"
for P in "$A" "$B1" "$B2"; do
  echo "== $2 $(echo $P | wc -w) pezzi $(date +%H:%M)"
  bash figura-pezzi.sh $1 $2 "$P" 2>&1 | grep -v "^warning" | tail -3
  sleep 60
done
echo "FIGURA FINITA $2 $(date +%H:%M)"
