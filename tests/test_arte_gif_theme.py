"""Tema Arte (GIF) — registro, renomeação do tema Atual, selo v1.4.5 e assets.

Cobre a versão 1.4.5: quarta opção em Configurações de Interface
("Arte (GIF) - mapa do Brasil em papel, arte única"), rótulo do tema
"atual" renomeado para "Arte - mapa do Brasil em papel, arte única",
GIF animado (bg.menu_gif) com fallback para o JPG estático e selo de
versão redesenhado nas duas imagens.
"""
import os, sys
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pygame
pygame.init()
from src.systems.theme_manager import (
    ThemeManager, normalize_interface_theme, INTERFACE_THEMES, theme_manager,
)
from src.systems.assets import Assets
from src.systems.sprite_manager import sprite_manager
from src.ui.menus import MainMenu

ATUAL_LABEL = "Arte - mapa do Brasil em papel, arte única"
ARTE_GIF_LABEL = "Arte (GIF) - mapa do Brasil em papel, arte única"


def test_arte_gif_registered():
    assert "arte_gif" in INTERFACE_THEMES
    assert INTERFACE_THEMES["arte_gif"] == ARTE_GIF_LABEL
    assert list(INTERFACE_THEMES) == ["padrao", "atual", "arte_gif", "natalino"]


def test_normalize_arte_gif():
    assert normalize_interface_theme("arte_gif") == "arte_gif"
    assert normalize_interface_theme("GIF") == "arte_gif"
    assert normalize_interface_theme("gif") == "arte_gif"
    assert normalize_interface_theme("lixo") == "padrao"


def test_atual_label_renamed_key_unchanged():
    assert INTERFACE_THEMES["atual"] == ATUAL_LABEL
    tm = ThemeManager()
    tm.set_interface_theme("atual")
    assert tm.interface_theme == "atual"
    assert tm.label() == ATUAL_LABEL


def test_arte_gif_enables_bg():
    tm = ThemeManager()
    tm.set_interface_theme("arte_gif")
    assert tm.interface_theme == "arte_gif"
    assert tm.show_bg is True
    assert tm.is_christmas() is False
    assert tm.label() == ARTE_GIF_LABEL


def test_toggle_bg_from_arte_gif():
    tm = ThemeManager()
    tm.set_interface_theme("arte_gif")
    assert tm.toggle_bg() is False  # bg ligado -> padrao
    assert tm.interface_theme == "padrao"
    assert tm.toggle_bg() is True   # padrao -> atual
    assert tm.interface_theme == "atual"


def test_theme_cycling_four_themes():
    tm = ThemeManager()
    for theme in ("padrao", "atual", "arte_gif", "natalino", "padrao"):
        tm.set_interface_theme(theme)
        assert tm.interface_theme == theme


def test_save_roundtrip_arte_gif(tmp_path):
    import main as main_mod
    save = tmp_path / "save.json"
    main_mod.SAVE_FILE = str(save)
    main_mod._write_save({"interface_theme": "arte_gif", "high_score": 0,
                          "skin_id": 0, "level": 1})
    data = main_mod._load_save()
    assert data["interface_theme"] == "arte_gif"
    assert normalize_interface_theme(data["interface_theme"]) == "arte_gif"


def test_menu_gif_asset_registered_and_loads():
    sprite_manager.load_config()
    assert sprite_manager.is_real("bg.menu_gif"), "bg.menu_gif ausente"
    assert sprite_manager.validate_assets()["bg.menu_gif"] is True
    surf = sprite_manager.get_scaled("bg.menu_gif", 1280, 720)
    assert surf.get_size() == (1280, 720)


def test_get_animated_returns_distinct_frames():
    """O GIF anima: avançar o tempo troca os frames (não é o JPG estático)."""
    sprite_manager.load_config()
    seen = set()
    for _ in range(40):
        surf = sprite_manager.get_animated("bg.menu_gif", 900, 506, dt=0.5)
        assert surf.get_size() == (900, 506)
        seen.add(pygame.image.tostring(surf, "RGBA"))
    assert len(seen) > 1, "GIF não animou: todos os frames idênticos"


def _click(menu, rect):
    menu.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=rect.center))


def test_menu_draws_arte_gif_and_buttons_fit():
    theme_manager.set_interface_theme("arte_gif")
    menu = MainMenu(Assets())
    surf = pygame.Surface((1280, 720))
    menu.show_interface_settings = True
    menu.draw(surf)  # painel com 4 temas + Voltar — sem crash
    rects = menu._interface_btn_rects
    assert set(rects) == {"padrao", "atual", "arte_gif", "natalino", "back"}
    for key, rect in rects.items():
        assert 0 <= rect.top and rect.bottom <= 720, f"botão fora da tela: {key}"
    # ordem vertical: Voltar abaixo do último tema, sem sobrepor
    assert rects["back"].top > rects["natalino"].bottom
    _click(menu, rects["arte_gif"])
    assert theme_manager.interface_theme == "arte_gif"
    menu.draw(surf)  # menu com GIF animado — sem crash
    theme_manager.set_interface_theme("padrao")


def test_missing_gif_falls_back_to_jpg_without_crash():
    """Fallback seguro: sem o GIF, o tema Arte (GIF) usa o JPG estático."""
    theme_manager.set_interface_theme("arte_gif")
    surf = pygame.Surface((1280, 720))
    orig_is_real = sprite_manager.is_real
    sprite_manager.is_real = lambda key: False if key == "bg.menu_gif" else orig_is_real(key)
    try:
        menu = MainMenu(Assets())
        menu.draw(surf)  # sem crash; cai no bg.menu (JPG)
    finally:
        sprite_manager.is_real = orig_is_real
    theme_manager.set_interface_theme("padrao")


def test_seal_images_dimensions_and_gif_structure():
    """Selo v1.4.5: dimensões/frames preservados (o selo é pixel, não texto)."""
    from PIL import Image, ImageSequence
    import pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    jpg = Image.open(root / "assets/sprites/backgrounds/menu_paperworlds.jpg")
    assert jpg.size == (1344, 756)
    gif = Image.open(root / "assets/sprites/backgrounds/menu_paperworlds.gif")
    assert gif.size == (900, 506)
    assert gif.n_frames == 49
    assert gif.info.get("loop") == 0
    durations = []
    canvas = None
    full_frames = []
    for frame in ImageSequence.Iterator(gif):
        durations.append(frame.info.get("duration", 100))
        rgba = frame.convert("RGBA")
        if canvas is None:
            canvas = Image.new("RGBA", rgba.size, (0, 0, 0, 255))
        canvas.paste(rgba, (0, 0), rgba)
        full_frames.append(canvas.copy())
    assert len(durations) == 49
    assert set(durations) == {80, 90, 330, 340, 1330}
    # animação real: quadros compostos distintos ao longo do tempo
    assert full_frames[0].tobytes() != full_frames[24].tobytes()
