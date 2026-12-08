# Il registro dei capi del gioco in Blender: per ogni pezzo (slot-stile o slot-id del catalogo) una
# funzione che veste il corpo e restituisce gli strati del pezzo ({'a': oggetti tinti col colore,
# 'b': col secondo colore, 'n': non tinti}) e le maschere della pelle da tenere accese (la pelle
# coperta da QUEL capo; quelle degli altri capi si spengono, perché nel gioco gli altri capi cambiano).
import os, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vestiti


def _base(chiave):
    def f(corpo, arm, genere, sv):
        nomi = {'maglietta': vestiti.COMPLETO[genere], 'jeans': vestiti.COMPLETO[genere], 'scarpe': vestiti.SCARPE}
        return {'a': sv[chiave]}, ['Delete.' + nomi[chiave]]

    return f


# i capi di partenza: quelli che strati.py mette già addosso (vestiti.veste)
CAPI = {
    'top-plain': _base('maglietta'),
    'pants-jeans': _base('jeans'),
    'shoes-base': _base('scarpe'),
}


def capo(nome, corpo, arm, genere, sv):
    if nome not in CAPI:
        raise KeyError('capo sconosciuto: ' + nome)
    return CAPI[nome](corpo, arm, genere, sv)
