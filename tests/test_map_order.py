import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from src.core.brazil_maps import STATE_ORDER, STATE_AREAS, STATES
from src.ui.menus import STATE_ORDER as MENU_ORDER

def test_27_sem_duplicatas():
    assert len(STATE_ORDER) == 27 and len(set(STATE_ORDER)) == 27
    assert set(STATE_ORDER) == set(STATES)

def test_ordenado_por_area_crescente():
    areas = [STATE_AREAS[s] for s in STATE_ORDER]
    assert areas == sorted(areas)

def test_menor_e_maior():
    assert STATE_ORDER[0] == "Distrito Federal"
    assert STATE_ORDER[-1] == "Amazonas"
    assert STATE_ORDER[1] == "Sergipe"
    assert STATE_ORDER[8] == "Pernambuco"  # PE é o 9o, não o 1o: não é ele o menor

def test_menu_usa_mesma_ordem():
    # Regressão: o menus.py tinha um fallback na mão com SP em 1o.
    assert MENU_ORDER == STATE_ORDER
