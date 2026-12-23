import os, sys, json, tempfile
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pygame
pygame.init()
from src.systems.theme_manager import ThemeManager, normalize_interface_theme, INTERFACE_THEMES
from src.systems.assets import Assets
from src.ui.menus import MainMenu
from src.systems.theme_manager import theme_manager

def test_default_is_padrao_without_sprites():
    tm = ThemeManager()
    assert tm.interface_theme == "padrao" and tm.show_bg is False
    assert tm.label() == "Tema Padrão"

def test_removed_theme_save_falls_back_to_padrao():
    # Save de versão antiga com tema removido: cai no Padrão sem
    # crash e sem apagar o resto do progresso.
    assert normalize_interface_theme("natalino") == "padrao"
    tm = ThemeManager()
    tm.set_interface_theme("natalino")
    assert tm.interface_theme == "padrao" and tm.show_bg is False
    assert list(INTERFACE_THEMES) == ["padrao", "atual", "arte_gif"]

def test_unknown_value_falls_back_to_padrao():
    assert normalize_interface_theme("lixo") == "padrao"
    assert normalize_interface_theme(None) == "padrao"
    assert normalize_interface_theme("atual") == "atual"
    tm = ThemeManager()
    tm.set_interface_theme("inexistente")
    assert tm.interface_theme == "padrao" and tm.show_bg is False

def test_atual_enables_bg_sprites():
    tm = ThemeManager()
    tm.set_interface_theme("atual")
    assert tm.interface_theme == "atual" and tm.show_bg is True
    assert tm.label() == "Arte"
    assert tm.toggle_bg() is False  # e volta direto pro padrao
    assert tm.interface_theme == "padrao"

def test_legacy_set_theme_applies_argument():
    tm = ThemeManager()
    tm.set_theme("atual")  # antigamente ignorava o argumento e cravava "padrao"
    assert tm.interface_theme == "atual"

def _click(menu, rect):
    menu.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=rect.center))

def test_settings_to_interface_and_back():
    theme_manager.set_interface_theme("padrao")
    menu = MainMenu(Assets())
    surf = pygame.Surface((1280, 720))
    menu.show_settings = True
    menu.draw(surf)
    assert "interface" in menu._settings_btn_rects
    _click(menu, menu._settings_btn_rects["interface"])
    assert menu.show_interface_settings is True
    menu.draw(surf)
    assert set(menu._interface_btn_rects) == {"padrao", "atual", "arte_gif", "back"}
    _click(menu, menu._interface_btn_rects["atual"])
    assert theme_manager.interface_theme == "atual" and theme_manager.show_bg is True
    menu.draw(surf)  # tema atual: caminho com sprite de bg, sem quebrar
    _click(menu, menu._interface_btn_rects["arte_gif"])
    assert theme_manager.interface_theme == "arte_gif" and theme_manager.show_bg is True
    menu.draw(surf)  # tema arte GIF: caminho com GIF animado, sem quebrar
    _click(menu, menu._interface_btn_rects["back"])
    assert menu.show_settings is True and menu.show_interface_settings is False
    menu.draw(surf)

def test_interface_keyboard_selection():
    theme_manager.set_interface_theme("padrao")
    menu = MainMenu(Assets())
    menu.show_interface_settings = True
    menu.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN))
    menu.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    assert theme_manager.interface_theme == "atual"
    menu.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert menu.show_settings is True and menu.show_interface_settings is False

def test_save_roundtrip_interface_theme(tmp_path):
    import main as main_mod
    save = tmp_path / "save.json"
    main_mod.SAVE_FILE = str(save)
    main_mod._write_save({"interface_theme": "atual", "high_score": 0, "skin_id": 0, "level": 1})
    data = main_mod._load_save()
    assert data["interface_theme"] == "atual"
    # save velho, só com "theme", segue legível (fallback do main.py)
    main_mod._write_save({"theme": "atual"})
    assert main_mod._load_save()["theme"] == "atual"
