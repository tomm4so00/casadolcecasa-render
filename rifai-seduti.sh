#!/bin/bash
# 9/12 notte: la posa da seduti nuova (mani sulle cosce, testa su) è arrivata dopo l'inizio del
# primo giro di tutti-i-capi: si rifanno quel giro e le teste di uomo e donna.
cd "$(dirname "$0")"
A="top-plain top-print top-stripes top-xmas top-sweater top-sport top-jersey top-polo top-tank top-plaid top-hawaii top-vest top-hoodie top-jacket top-puffer top-suit top-tuxedo pants-jeans pants-shorts pants-skirt pants-joggers pants-plaid pants-camo pants-sequin pants-ripped pants-cargo"
T="corpo capelli-0 capelli-1 capelli-2 capelli-3 capelli-4 capelli-5 capelli-6 capelli-7 capelli-8 viso-felice viso-sorpreso viso-triste viso-arrabbiato viso-imbarazzato"
giro() { echo "== $2 $(echo $3 | wc -w) pezzi $(date +%H:%M)"; bash figura-pezzi.sh $1 $2 "$3" 2>&1 | grep -v "^warning" | tail -3; sleep 60; }
giro maschio uomo "$A"
giro maschio uomo "$T"
giro femmina donna "$T"
echo "SEDUTI FINITI $(date +%H:%M)"
