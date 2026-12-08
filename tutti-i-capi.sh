#!/bin/bash
# Tutti i capi, per uomo e donna, in giri da meno di 256 lavori (il limite di GitHub per giro).
cd "$(dirname "$0")"
A="top-plain top-print top-stripes top-xmas top-sweater top-sport top-jersey top-polo top-tank top-plaid top-hawaii top-vest top-hoodie top-jacket top-puffer top-suit top-tuxedo pants-jeans pants-shorts pants-skirt pants-joggers pants-plaid pants-camo pants-sequin pants-ripped pants-cargo"
B="shoes-base shoes-boots shoes-formal shoes-cap shoes-hightop shoes-checker shoes-slippers shoes-sandals shoes-heels hat-beanie hat-bandana hat-beret hat-bucket hat-cap hat-capback hat-chef hat-tophat hat-fedora hat-cowboy hat-party hat-santa hat-crown hat-ltd_crown hat-flowers hat-headphones hat-space glasses-round glasses-square glasses-sun glasses-aviator glasses-ltd_shades glasses-cateye glasses-heart glasses-star glasses-3d glasses-goggles glasses-monocle neck-tie neck-bowtie neck-scarf neck-pearls neck-chain neck-medal neck-backpack"
for f in "maschio uomo" "femmina donna"; do
  set -- $f
  for P in "$A" "$B"; do
    echo "== $2 $(echo $P | wc -w) pezzi $(date +%H:%M)"
    bash figura-pezzi.sh $1 $2 "$P" 2>&1 | grep -v "^warning" | tail -3
  done
done
echo "TUTTO FINITO $(date +%H:%M)"
