import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pygame

pygame.init()
pygame.display.set_mode((1280, 720))

from src.systems.assets import Assets
from src.ui import menus
from src.ui.menus import SkinSelect
from src.ui.skin_editor import (
    CUSTOM_SKIN_WARNING,
    CUSTOM_SKIN_WARNING_MS,
    CustomSkinEditor,
    custom_skin_is_drawn,
)


def _save_png(path, color):
    surf = pygame.Surface((16, 16), pygame.SRCALPHA)
    surf.fill(color)
    pygame.image.save(surf, str(path))


def _select_screen(monkeypatch, path):
    monkeypatch.setattr(menus, "CUSTOM_SKIN_PATH", path)
    screen = SkinSelect(Assets())
    surface = pygame.Surface((1280, 720))
    screen.draw(surface)
    return screen


def test_custom_skin_detection(tmp_path):
    missing = tmp_path / "missing.png"
    empty = tmp_path / "empty.png"
    empty.write_bytes(b"")
    broken = tmp_path / "broken.png"
    broken.write_bytes(b"isto nao e um png")
    transparent = tmp_path / "transparent.png"
    _save_png(transparent, (0, 0, 0, 0))
    painted = tmp_path / "painted.png"
    _save_png(painted, (0, 0, 0, 0))
    img = pygame.image.load(str(painted))
    img.set_at((3, 4), (255, 0, 0, 255))
    pygame.image.save(img, str(painted))

    assert not custom_skin_is_drawn(missing)
    assert not custom_skin_is_drawn(empty)
    assert not custom_skin_is_drawn(broken)
    assert not custom_skin_is_drawn(transparent)
    assert custom_skin_is_drawn(painted)


def test_custom_card_is_visible_and_redirects_when_undrawn(tmp_path, monkeypatch):
    path = tmp_path / "custom_skin.png"
    _save_png(path, (0, 0, 0, 0))
    screen = _select_screen(monkeypatch, path)

    assert screen._visible_skins()[-1]["name"] == "Personalizada"
    rect = screen._card_rects[-1]
    event = pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": rect.center}
    )
    before = pygame.time.get_ticks()

    assert screen.handle_event(event) == ""
    assert screen._editor is not None
    assert screen._editor.warning_visible(before)
    assert before < screen._editor._warning_until_ms <= before + CUSTOM_SKIN_WARNING_MS + 50
    assert not screen._editor.warning_visible(
        screen._editor._warning_until_ms
    )


def test_confirm_redirects_when_custom_skin_is_undrawn(tmp_path, monkeypatch):
    screen = _select_screen(monkeypatch, tmp_path / "missing.png")
    screen.selected = len(screen._visible_skins()) - 1

    event = pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_RETURN})

    assert screen.handle_event(event) == ""
    assert screen._editor is not None
    assert screen._editor.warning_visible()


def test_confirm_still_works_when_custom_skin_is_drawn(tmp_path, monkeypatch):
    path = tmp_path / "custom_skin.png"
    _save_png(path, (40, 130, 205, 255))
    screen = _select_screen(monkeypatch, path)
    screen.selected = len(screen._visible_skins()) - 1

    event = pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_RETURN})

    assert screen.handle_event(event) == "confirm"
    assert screen._editor is None


def test_warning_text_and_popup_draw():
    editor = CustomSkinEditor(Assets())
    editor.show_warning()
    surface = pygame.Surface((1280, 720))
    surface.fill((0, 0, 0))
    editor.draw(surface)

    assert CUSTOM_SKIN_WARNING == (
        "Para usar a skin personalizada, primeiro você precisa desenhá-la!"
    )
    assert editor.warning_visible()
    # O meio da tela não é mais o fundo preto: o pop-up desenhou bem ali.
    assert surface.get_at((640, 360))[:3] != (0, 0, 0)
