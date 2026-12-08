# Persone vere con MakeHuman (MPFB, materiali CC0): corpo di corporatura normale, pelle, occhi,
# sopracciglia, ciglia e lo scheletro «da motore di gioco» (nomi delle ossa come le animazioni
# Quaternius). Uso: blender -b --python mh.py -- <cartella> <maschio|femmina>
import bpy, os, sys, glob, math

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
sys.path.insert(0, os.path.dirname(__file__))
from comune import *

import addon_utils

addon_utils.enable('bl_ext.user_default.mpfb', default_set=True)
from bl_ext.user_default.mpfb.services.humanservice import HumanService
from bl_ext.user_default.mpfb.services.targetservice import TargetService

# i dati di MPFB stanno nella cartella utente di Blender: così vale sul PC e sulle macchine di GitHub
DATI = os.path.join(bpy.utils.resource_path('USER'), 'extensions', '.user', 'user_default', 'mpfb', 'data').replace(os.sep, '/') + '/'
ALTO = 68.0


def primo(schema):
    f = sorted(glob.glob(DATI + schema))
    if not f:
        raise RuntimeError('manca ' + schema)
    return f[0]


def persona(genere, eta=0.5, muscoli=0.5, peso=0.5):
    """Uomo o donna di corporatura normale, sui 25 anni (age 0.5 = 25 in MakeHuman)."""
    macro = TargetService.get_default_macro_info_dict()
    macro['gender'] = 1.0 if genere == 'maschio' else 0.0
    macro['age'] = eta
    macro['muscle'] = muscoli
    macro['weight'] = peso
    macro['height'] = 0.5
    macro['race'] = {'asian': 0.0, 'caucasian': 1.0, 'african': 0.0}
    corpo = HumanService.create_human(macro_detail_dict=macro, feet_on_ground=True, scale=0.1)
    # prima lo scheletro, poi occhi e sopracciglia: così si attaccano anche loro alle ossa
    HumanService.add_builtin_rig(corpo, 'game_engine')
    sk = 'young_caucasian_male' if genere == 'maschio' else 'young_caucasian_female'
    HumanService.set_character_skin(primo(f'skins/{sk}/*.mhmat'), corpo, skin_type='ENHANCED_SSS')
    HumanService.add_mhclo_asset(primo('eyes/high-poly/*.mhclo'), corpo, asset_type='Eyes', subdiv_levels=0)
    HumanService.add_mhclo_asset(primo('eyebrows/eyebrow001/*.mhclo' if genere == 'maschio' else 'eyebrows/eyebrow010/*.mhclo'), corpo, asset_type='Eyebrows', subdiv_levels=0)
    HumanService.add_mhclo_asset(primo('eyelashes/eyelashes01/*.mhclo'), corpo, asset_type='Eyelashes', subdiv_levels=0)
    arm = corpo.parent
    return corpo, arm


if __name__ == '__main__':
    out, genere = argomenti()[:2]
    os.makedirs(out, exist_ok=True)
    pulisci()
    S = 9
    s, cam = scena(S, int(70 * S), int(80 * S), centro=(0, 0, 34), campioni=48)
    s.render.use_freestyle = False
    corpo, arm = persona(genere)
    print('OGGETTI', [(o.name, o.type, o.parent.name if o.parent else None) for o in bpy.data.objects])
    print('OSSA', [b.name for b in arm.data.bones][:12])
    # altezza del gioco
    bpy.context.view_layer.update()
    h = arm.dimensions.z if arm else corpo.dimensions.z
    k = ALTO / corpo.dimensions.z
    arm.scale = [v * k for v in arm.scale]
    arm.rotation_euler.z = math.radians(float(os.environ.get('GIRO', '0')))
    for g_ in (0, 90, 180):
        arm.rotation_euler.z = math.radians(g_)
        rendi(f'{out}/{genere}-{g_}.png')
    print('FATTO')
