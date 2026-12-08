#!/bin/bash
# 8/12 notte: i pezzi dell'uomo non scaricati (503), le teste col mento nuovo, i 5 visi, i capi corretti.
cd "$(dirname "$0")"
B="shoes-base shoes-boots shoes-formal shoes-cap shoes-hightop shoes-checker shoes-slippers shoes-sandals shoes-heels hat-beanie hat-bandana hat-beret hat-bucket hat-cap hat-capback hat-chef hat-tophat hat-fedora hat-cowboy hat-party hat-santa hat-crown hat-ltd_crown hat-flowers hat-headphones hat-space glasses-round glasses-square glasses-sun glasses-aviator glasses-ltd_shades glasses-cateye glasses-heart glasses-star glasses-3d glasses-goggles glasses-monocle neck-tie neck-bowtie neck-scarf neck-pearls neck-chain neck-medal neck-backpack"
T="corpo capelli-0 capelli-1 capelli-2 capelli-3 capelli-4 capelli-5 capelli-6 capelli-7 capelli-8 viso-felice viso-sorpreso viso-triste viso-arrabbiato viso-imbarazzato"
giro() { echo "== $1 $(echo $3 | wc -w) pezzi $(date +%H:%M)"; bash figura-pezzi.sh $1 $2 "$3" 2>&1 | grep -v "^warning" | tail -4; }
giro maschio uomo "$B"; sleep 120
giro maschio uomo "$T top-tank top-hawaii pants-skirt pants-joggers pants-shorts pants-ripped"; sleep 120
giro femmina donna "$T neck-medal"
echo "TUTTO FINITO $(date +%H:%M)"
