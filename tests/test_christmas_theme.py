"""Tema Natalino na berlinda: registro, persistência, troca de tema e assets.

É a reimplementação do tema natalino (1.4.3) sendo cobrada: terceira opção em
Configurações de Interface, com backgrounds natalinos e neve caindo.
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
from src.ui.menus import MainMenu, SkinSelect, GameOverScreen
from src.ui.ui_theme import draw_snow

NATAL_KEYS = ["bg.menu_natal", "bg.select", "bg.gameover", "bg.victory", "bg.game"]


def test_natalino_registered():
    assert "natalino" in INTERFACE_THEMES
    assert INTERFACE_THEMES["natalino"] == "Tema Natalino"
    assert list(INTERFACE_THEMES) == ["padrao", "atual", "arte_gif", "natalino"]
    assert normalize_interface_theme("natalino") == "natalino"
    assert normalize_interface_theme("NATALINO") == "natalino"


def test_natalino_enables_bg_and_christmas():
    tm = ThemeManager()
    tm.set_interface_theme("natalino")
    assert tm.interface_theme == "natalino"
    assert tm.show_bg is True
    assert tm.is_christmas() is True
    assert tm.label() == "Tema Natalino"
    pal = tm.get_palette()
    assert pal["panel_border"] == (215, 65, 75)  # vermelho da paleta natalina
    assert pal["snow"] == (240, 248, 255)


def test_theme_cycling_no_error():
    tm = ThemeManager()
    for theme in ("padrao", "natalino", "atual", "natalino", "padrao"):
        tm.set_interface_theme(theme)
        assert tm.interface_theme == theme
    assert tm.is_christmas() is False
    # toggle_bg: do natalino (bg ligado) volta pro padrao; do padrao vai pro atual
    tm.set_interface_theme("natalino")
    assert tm.toggle_bg() is False
    assert tm.interface_theme == "padrao"
    assert tm.toggle_bg() is True
    assert tm.interface_theme == "atual"


def test_natal_assets_exist_and_load():
    sprite_manager.load_config()
    for key in NATAL_KEYS:
        assert sprite_manager.is_real(key), f"asset natalino ausente: {key}"
        surf = sprite_manager.get_scaled(key, 1280, 720)
        assert surf.get_size() == (1280, 720)


def test_draw_snow_no_crash_and_only_when_christmas():
    surf = pygame.Surface((1280, 720))
    before = surf.copy()
    theme_manager.set_interface_theme("padrao")
    draw_snow(surf)
    assert surf.get_at((0, 0)) == before.get_at((0, 0))
    theme_manager.set_interface_theme("natalino")
    for _ in range(5):
        draw_snow(surf, 0.016)  # não quebra; os flocos vão caindo
    theme_manager.set_interface_theme("padrao")


def _click(menu, rect):
    menu.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=rect.center))


def test_interface_menu_three_options_and_draws():
    theme_manager.set_interface_theme("padrao")
    menu = MainMenu(Assets())
    surf = pygame.Surface((1280, 720))
    menu.show_interface_settings = True
    menu.draw(surf)
    assert set(menu._interface_btn_rects) == {"padrao", "atual", "arte_gif", "natalino", "back"}
    _click(menu, menu._interface_btn_rects["natalino"])
    assert theme_manager.interface_theme == "natalino"
    # menu com bg natalino + neve sem quebrar; título do Pygame some (já tá na imagem)
    menu.draw(surf)
    # pelo teclado: _iface_selected arranca em 0 (padrao); 3× DOWN e chega no natalino
    menu.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN))
    menu.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN))
    menu.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN))
    menu.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    assert theme_manager.interface_theme == "natalino"
    menu.draw(surf)
    theme_manager.set_interface_theme("padrao")


def test_select_and_gameover_use_natal_backgrounds():
    theme_manager.set_interface_theme("natalino")
    surf = pygame.Surface((1280, 720))
    sel = SkinSelect(Assets())
    sel.draw(surf)  # bg.select natalino desenhando sem quebrar
    over = GameOverScreen(Assets())
    over.set_stats(score=50.0, kills=1, won=True, level=1, state_name="DF", summary=[])
    over.draw(surf)  # bg.victory natalino desenhando sem quebrar
    over.set_stats(score=10.0, kills=0, won=False, level=1, state_name="DF",
                   reason="Teste", summary=[])
    over.draw(surf)  # bg.gameover natalino desenhando sem quebrar
    theme_manager.set_interface_theme("padrao")


def test_missing_natal_asset_falls_back_without_crash():
    """Se faltar o asset natalino, o menu se vira com o fundo
    procedural (nada de cair no bg do tema Atual) e não quebra."""
    theme_manager.set_interface_theme("natalino")
    surf = pygame.Surface((1280, 720))
    orig_is_real = sprite_manager.is_real
    sprite_manager.is_real = lambda key: False if key == "bg.menu_natal" else orig_is_real(key)
    try:
        menu = MainMenu(Assets())
        menu.draw(surf)  # não quebra; a neve segue caindo
        draw_snow(surf)
    finally:
        sprite_manager.is_real = orig_is_real
    theme_manager.set_interface_theme("padrao")


def test_save_roundtrip_natalino(tmp_path):
    import main as main_mod
    save = tmp_path / "save.json"
    main_mod.SAVE_FILE = str(save)
    main_mod._write_save({"interface_theme": "natalino", "high_score": 0,
                          "skin_id": 0, "level": 1})
    data = main_mod._load_save()
    assert data["interface_theme"] == "natalino"
    assert normalize_interface_theme(data["interface_theme"]) == "natalino"
