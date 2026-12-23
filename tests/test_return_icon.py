"""Ícone do Retorno: o desenho exato do item no mundo em toda
superfície (slot do HUD, COLETADOS, pop-up, minimapa, Como Jogar),
sempre pela mesma função draw_return_icon — só muda escala/posição."""
import os, sys
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pygame
pygame.init()
pygame.display.set_mode((1280, 720))

from src.systems import powerups
from src.systems.assets import Assets
from src.systems.powerups import (
    PowerUpItem, PowerUpManager, PU_RETURN, draw_return_icon,
)
from src.ui import hud as hud_mod
from src.ui import menus as menus_mod
from src.ui.hud import HUD


def _counter(monkeypatch, module):
    calls = []
    real = module.draw_return_icon

    def spy(surface, cx, cy, r, color=(255, 200, 40)):
        calls.append(r)
        return real(surface, cx, cy, r, color=color)

    monkeypatch.setattr(module, "draw_return_icon", spy)
    return calls


class _FakeWorld:
    outline = []
    version = 0


class _FakeSession:
    def __init__(self):
        self.world = _FakeWorld()
        self._eagle_surf = None
        self.entities = []
        self.pu_manager = PowerUpManager(4584, 4584)
        self.pu_manager.items = [PowerUpItem(PU_RETURN, 100, 100)]
        self.pu_manager.collected_counts = {PU_RETURN: 1}


def test_world_item_and_hud_slot_use_shared_icon(monkeypatch):
    calls = _counter(monkeypatch, powerups)
    surf = pygame.Surface((1280, 720))
    item = PowerUpItem(PU_RETURN, 100, 100)
    item.draw(surf, 0, 0)
    assert calls, "item no mundo não usou draw_return_icon"
    calls.clear()
    tiny = Assets().font("tiny")
    mgr = PowerUpManager(4584, 4584)
    mgr.draw_hud(surf, tiny, tiny, 1280, 720, stored_return=True)
    assert calls == [9], "slot do HUD não usou o ícone compartilhado"


def test_hud_surfaces_use_shared_icon(monkeypatch):
    calls = _counter(monkeypatch, hud_mod)
    surf = pygame.Surface((1280, 720))
    h = HUD(Assets())
    session = _FakeSession()
    h._draw_collect_panel(surf, session)
    assert calls == [7], "painel COLETADOS não usou o ícone compartilhado"
    calls.clear()
    h._draw_minimap(surf, session)
    assert calls == [7], "minimapa não usou o ícone compartilhado"
    calls.clear()
    h._draw_return_popup(surf, {"text": "Retorno guardado!",
                                 "life": 3.0, "total": 3.5})
    assert calls == [15], "pop-up não usou o ícone compartilhado"


def test_help_screen_uses_shared_icon(monkeypatch):
    calls = _counter(monkeypatch, menus_mod)
    surf = pygame.Surface((1280, 720))
    menu = menus_mod.MainMenu(Assets())
    menu._draw_help(surf)
    assert calls == [10], "Como Jogar não usou o ícone compartilhado"


def test_icon_is_exact_item_drawing_at_any_scale():
    """Placa azul-marinho com gradiente, moldura e âncora douradas
    presentes do tamanho do COLETADOS ao tamanho do item no mundo."""
    for r in (7, 9, 10, 15):
        surf = pygame.Surface((80, 80))
        surf.fill((10, 12, 22))
        draw_return_icon(surf, 40, 40, r)
        colors = {surf.get_at((x, y))[:3]
                  for x in range(15, 66) for y in range(15, 66)}
        assert (255, 200, 40) in colors, f"sem dourado em r={r}"
        assert any(b > 90 and rr < 60 for rr, g, b in colors), \
            f"sem placa azul-marinho em r={r}"
