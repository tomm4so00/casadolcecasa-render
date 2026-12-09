#!/bin/bash
# Le animazioni con la valigia (valigia, valigiaferma) per tutti i pezzi e le due valigie, in fogli
# a parte (<pezzo>~valigia): un giro per figura.
cd "$(dirname "$0")"
export ANIMS="valigia valigiaferma" SUFFISSO="~valigia"
T="corpo capelli-0 capelli-1 capelli-2 capelli-3 capelli-4 capelli-5 capelli-6 capelli-7 capelli-8 viso-felice viso-sorpreso viso-triste viso-arrabbiato viso-imbarazzato"
A="top-plain top-print top-stripes top-xmas top-sweater top-sport top-jersey top-polo top-tank top-plaid top-hawaii top-vest top-hoodie top-jacket top-puffer top-suit top-tuxedo pants-jeans pants-shorts pants-skirt pants-joggers pants-plaid pants-camo pants-sequin pants-ripped pants-cargo"
B="shoes-base shoes-boots shoes-formal shoes-cap shoes-hightop shoes-checker shoes-slippers shoes-sandals shoes-heels hat-beanie hat-bandana hat-beret hat-bucket hat-cap hat-capback hat-chef hat-tophat hat-fedora hat-cowboy hat-party hat-santa hat-crown hat-ltd_crown hat-flowers hat-headphones hat-space glasses-round glasses-square glasses-sun glasses-aviator glasses-ltd_shades glasses-cateye glasses-heart glasses-star glasses-3d glasses-goggles glasses-monocle neck-tie neck-bowtie neck-scarf neck-pearls neck-chain neck-medal neck-backpack"
for f in "maschio uomo" "femmina donna"; do
  set -- $f
  echo "== valigia $2 $(date +%H:%M)"
  bash figura-pezzi.sh $1 $2 "valigia valigia-viaggio $T $A $B" 2>&1 | grep -v "^warning" | grep -v "^$2-" | tail -3
  sleep 30
done
echo "VALIGIA FINITA $(date +%H:%M)"
