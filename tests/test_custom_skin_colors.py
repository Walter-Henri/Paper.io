"""Rastro e território herdam as cores reais da skin personalizada.

Antes a cor era a média dos pixels pintados: desenho vermelho + roxo
virava rosa-choque, cor que não existe no personagem. Agora primária
é a cor mais frequente do desenho e secundária a segunda mais
frequente — as mesmas que a prévia do editor mostra.
"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pygame

pygame.init()
pygame.display.set_mode((1280, 720))

from src.config.game_config import SKINS
from src.core.game import GameSession
from src.systems.assets import Assets
from src.ui import menus
from src.ui.menus import SkinSelect
from src.ui.skin_editor import dominant_skin_colors

VERMELHO = (230, 30, 40)
ROXO = (150, 40, 200)
VERDE = (40, 200, 90)


def _drawing(cells):
    """Surface 16x16 com (cor, quantidade) preenchendo em ordem."""
    surf = pygame.Surface((16, 16), pygame.SRCALPHA)
    i = 0
    for color, count in cells:
        for _ in range(count):
            surf.set_at((i % 16, i // 16), (*color, 255))
            i += 1
    return surf


def _save(path, surf):
    pygame.image.save(surf, str(path))


def _custom_skin(monkeypatch, path):
    monkeypatch.setattr(menus, "CUSTOM_SKIN_PATH", path)
    sel = SkinSelect(Assets())
    sel.selected = len(SKINS)
    return sel.get_skin()


def test_dominant_colors_are_real_drawing_colors():
    surf = _drawing([(VERMELHO, 128), (ROXO, 128)])
    prim, sec = dominant_skin_colors(surf)
    # Empate: vermelho é mais saturado. Nada da média (190, 35, 120).
    assert prim == VERMELHO and sec == ROXO

    surf = _drawing([(ROXO, 200), (VERMELHO, 40), (VERDE, 16)])
    assert dominant_skin_colors(surf) == (ROXO, VERMELHO)


def test_single_color_secondary_is_darkened_primary():
    surf = _drawing([(VERDE, 256)])
    prim, sec = dominant_skin_colors(surf)
    assert prim == VERDE
    assert sec == tuple(max(0, c - 50) for c in VERDE)


def test_empty_drawing_has_no_colors():
    assert dominant_skin_colors(_drawing([])) is None


def test_selection_skin_inherits_drawing_colors(tmp_path, monkeypatch):
    path = tmp_path / "custom_skin.png"
    _save(path, _drawing([(VERMELHO, 160), (ROXO, 96)]))
    skin = _custom_skin(monkeypatch, path)
    assert skin["id"] == 99
    assert skin["primary"] == VERMELHO
    assert skin["secondary"] == ROXO


def test_redraw_updates_colors_without_restart(tmp_path, monkeypatch):
    path = tmp_path / "custom_skin.png"
    _save(path, _drawing([(VERMELHO, 256)]))
    assert _custom_skin(monkeypatch, path)["primary"] == VERMELHO
    _save(path, _drawing([(VERDE, 200), (ROXO, 56)]))
    skin = _custom_skin(monkeypatch, path)
    assert skin["primary"] == VERDE and skin["secondary"] == ROXO


def test_match_trail_and_territory_use_drawing_colors(tmp_path, monkeypatch):
    path = tmp_path / "custom_skin.png"
    _save(path, _drawing([(VERMELHO, 160), (ROXO, 96)]))
    skin = _custom_skin(monkeypatch, path)

    session = GameSession(skin, 1)
    player = session.player
    assert tuple(player.color) == VERMELHO
    assert tuple(player.secondary) == ROXO
    assert tuple(player.trail.color) == VERMELHO
    assert tuple(session._color_map[player.id]) == VERMELHO
    # Bots continuam nas skins padrão, sem a cor do desenho.
    assert all(tuple(b.color) != VERMELHO for b in session.bots)

    # Anda pra fora do território e confere os pixels da tela:
    # território = primária -35, rastro = secundária/primária/núcleo.
    for _ in range(150):
        session.update(1 / 60, pygame.key.get_pressed())
    assert len(player.trail.points) >= 2
    screen = pygame.Surface((1280, 720))
    session.draw(screen, Assets())
    seen = {screen.get_at((x, y))[:3]
            for y in range(0, 720, 2) for x in range(0, 1280, 2)}
    assert tuple(max(0, c - 35) for c in VERMELHO) in seen  # território
    assert VERMELHO in seen                                  # rastro
    assert ROXO in seen                                      # passada externa
    assert tuple(min(255, c + 50) for c in VERMELHO) in seen  # núcleo
    assert (190, 35, 120) not in seen                        # média antiga, fora
