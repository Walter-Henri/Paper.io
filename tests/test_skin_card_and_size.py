"""Card PERSONALIZADA mostra o desenho salvo + personagem maior em partida."""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pygame

pygame.init()
pygame.display.set_mode((1280, 720))

from src.config.game_config import KILL_RADIUS, PLAYER_RADIUS, TRAIL_WIDTH
from src.entities import player as player_mod
from src.entities.player import Entity, Player
from src.systems.assets import Assets
from src.ui import menus
from src.ui.menus import SkinSelect

MAGENTA = (255, 0, 255)
CYAN = (0, 220, 255)


def _save_png(path, color):
    surf = pygame.Surface((16, 16), pygame.SRCALPHA)
    surf.fill((*color, 255) if color else (0, 0, 0, 0))
    pygame.image.save(surf, str(path))


def _bump_mtime(path):
    st = path.stat()
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))


def _screen(monkeypatch, path):
    monkeypatch.setattr(menus, "CUSTOM_SKIN_PATH", path)
    return SkinSelect(Assets())


def test_card_shows_saved_drawing(tmp_path, monkeypatch):
    path = tmp_path / "custom_skin.png"
    _save_png(path, MAGENTA)
    screen = _screen(monkeypatch, path)

    surf = screen._custom_card_surf(66)
    assert surf is not None
    assert surf.get_size() == (66, 66)
    # centro é a cor do desenho; canto é transparente (recorte circular)
    assert surf.get_at((33, 33))[:3] == MAGENTA
    assert surf.get_at((1, 1)).a == 0

    # e aparece de fato no card desenhado na tela de seleção
    surface = pygame.Surface((1280, 720))
    screen.draw(surface)
    rect = screen._card_rects[-1]
    assert surface.get_at((rect.centerx, rect.y + 46))[:3] == MAGENTA


def test_card_without_drawing_keeps_generic_icon(tmp_path, monkeypatch):
    path = tmp_path / "custom_skin.png"
    screen = _screen(monkeypatch, path)
    assert screen._custom_card_surf(66) is None  # arquivo ausente

    _save_png(path, None)  # transparente
    _bump_mtime(path)
    assert screen._custom_card_surf(66) is None

    path.write_bytes(b"isto nao e um png")  # quebrado
    _bump_mtime(path)
    assert screen._custom_card_surf(66) is None

    # tela desenha sem erro e sem a cor de desenho nenhum no card
    surface = pygame.Surface((1280, 720))
    screen.draw(surface)
    rect = screen._card_rects[-1]
    assert surface.get_at((rect.centerx, rect.y + 46))[:3] != MAGENTA


def test_card_updates_after_save_and_clear(tmp_path, monkeypatch):
    path = tmp_path / "custom_skin.png"
    _save_png(path, MAGENTA)
    screen = _screen(monkeypatch, path)
    assert screen._custom_card_surf(58).get_at((29, 29))[:3] == MAGENTA

    # salvou desenho novo no editor: card reflete sem reiniciar
    _save_png(path, CYAN)
    _bump_mtime(path)
    assert screen._custom_card_surf(58).get_at((29, 29))[:3] == CYAN

    # limpou a skin: volta ao ícone genérico
    _save_png(path, None)
    _bump_mtime(path)
    assert screen._custom_card_surf(58) is None


def test_character_size_values():
    # personagem um pouco maior: raio 9 -> 11 (+22% no diâmetro),
    # rastro acompanha 5 -> 6; derivados seguem a mesma base.
    assert PLAYER_RADIUS == 11
    assert TRAIL_WIDTH == 6
    assert KILL_RADIUS == PLAYER_RADIUS + 2

    ent = Entity(100, 100, (70, 170, 255), 155.0)
    assert ent.radius == 11
    ent.size_multiplier = 2.0  # Expansão dobra a partir do novo base
    assert ent.radius == 22


def test_custom_head_same_diameter_as_default_sprite(monkeypatch):
    # skin personalizada era desenhada com diâmetro r*2 (menor que o
    # sprite padrão, r*2+6); agora os dois têm o mesmo tamanho.
    drawn = pygame.Surface((16, 16), pygame.SRCALPHA)
    drawn.fill((*MAGENTA, 255))

    class _StubSprites:
        @staticmethod
        def is_real(key):
            return key == "skin.custom"

        @staticmethod
        def get_scaled(key, w, h):
            return pygame.transform.scale(drawn, (w, h))

    monkeypatch.setattr(player_mod, "sprite_manager", _StubSprites)
    p = Player(200, 200, {"id": 99, "name": "Personalizada",
                          "primary": MAGENTA, "secondary": MAGENTA,
                          "accent": (255, 255, 255)})
    surface = pygame.Surface((400, 400), pygame.SRCALPHA)
    p.draw(surface, (0, 0))

    # diâmetro esperado: PLAYER_RADIUS*2+6 = 28 -> alcança 13 px do centro
    assert surface.get_at((200 + 13, 200))[:3] == MAGENTA
    assert surface.get_at((200 - 13, 200))[:3] == MAGENTA
    assert surface.get_at((200 + 15, 200)).a == 0
