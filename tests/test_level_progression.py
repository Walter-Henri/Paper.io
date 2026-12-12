"""Níveis subindo em ordem, do menor pro maior (fase 6).

Na campanha solo começa no nível 1 (Distrito Federal). Ganhou, aparece a
tela de vitória com "Próximo Nível", que abre o nível seguinte (2 =
Sergipe, e assim por diante); no 27 (Amazonas) não tem próximo, acabou a campanha.
"""
import os, sys
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pygame
pygame.init()
from src.config.game_config import SKINS
from src.core.game import GameSession
from src.core.brazil_maps import STATE_ORDER
from src.systems.assets import Assets
from src.ui.menus import GameOverScreen

def _screen(won, level, is_lan=False):
    scr = GameOverScreen(Assets())
    scr.set_stats(99.0, 0, won=won, level=level, state_name=STATE_ORDER[level - 1],
                  reason="", is_lan=is_lan)
    return scr

def _draw(scr):
    surf = pygame.Surface((1280, 720))
    scr.draw(surf)
    return surf

def test_level_order_is_ascending_by_area():
    assert STATE_ORDER[0] == "Distrito Federal"
    assert STATE_ORDER[1] == "Sergipe"
    assert STATE_ORDER[-1] == "Amazonas"
    assert len(STATE_ORDER) == 27

def test_session_maps_level_to_state():
    for lvl, name in ((1, "Distrito Federal"), (2, "Sergipe"), (27, "Amazonas")):
        s = GameSession(SKINS[0], lvl)
        try:
            assert s.state_name == name, (lvl, s.state_name)
        finally:
            s.cleanup()

def test_level_28_does_not_wrap_to_level_1():
    s = GameSession(SKINS[0], 28)
    try:
        assert s.state_name == "Amazonas"  # preso no 27, não dá a volta pro DF
    finally:
        s.cleanup()

def test_victory_screen_offers_next_level():
    scr = _screen(won=True, level=1)
    assert "next_level" in scr._actions_list()
    _draw(scr)
    assert scr._next_rect is not None
    ev = pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": scr._next_rect.center})
    assert scr.handle_event(ev) == "next_level"
    # apertar N faz o mesmo avanço
    ev = pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_n})
    assert scr.handle_event(ev) == "next_level"

def test_victory_at_level_26_offers_next_level_27():
    scr = _screen(won=True, level=26)
    assert "next_level" in scr._actions_list()
    _draw(scr)
    assert scr._next_rect is not None

def test_victory_at_level_27_has_no_next_level():
    scr = _screen(won=True, level=27)
    assert scr._actions_list() == ["restart", "menu"]
    _draw(scr)
    assert scr._next_rect is None
    ev = pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_n})
    assert scr.handle_event(ev) != "next_level"

def test_defeat_has_no_next_level():
    scr = _screen(won=False, level=1)
    assert "next_level" not in scr._actions_list()
    _draw(scr)
    assert scr._next_rect is None

def test_lan_victory_has_no_next_level():
    scr = _screen(won=True, level=1, is_lan=True)
    assert scr._actions_list() == ["restart", "menu"]

def test_advance_sequence_1_to_5():
    # imita o avanço que o main.py faz: ganhou no N, próximo é N+1
    level = 1
    seen = []
    for _ in range(4):
        s = GameSession(SKINS[0], level)
        seen.append(s.state_name)
        s.cleanup()
        level = min(level + 1, 27)
    assert seen == ["Distrito Federal", "Sergipe", "Alagoas", "Rio de Janeiro"]
