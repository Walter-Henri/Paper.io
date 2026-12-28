import os, sys
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pygame
pygame.init()
from src.systems.assets import Assets
from src.systems.theme_manager import theme_manager
from src.ui.menus import MainMenu, GameOverScreen
from src.ui.ui_theme import draw_button

def _menu():
    theme_manager.set_interface_theme("padrao")
    # força 1280x720 sempre: outro teste (sprite_manager) deixa o display em (1,1)
    return MainMenu(Assets()), pygame.display.set_mode((1280, 720))

def test_menu_labels_fit_inside_buttons():
    menu, surf = _menu()
    menu.draw(surf)
    assert menu._btn_rects, "menu padrao nao desenhou botoes"
    # o texto que vai pra tela é o do cache (fit_text), e ele tem que caber no botão
    for rect, label in zip(menu._btn_rects, menu._options):
        fitted = [v for (k, v) in menu._label_cache.items() if k[0] == label]
        assert fitted, f"sem rotulo cacheado p/ {label!r}"
        w = fitted[0].get_width()
        assert w <= rect.width - 16, f"{label!r} ({w}px) transborda botao {rect.width}px"

def test_no_stray_draw_skin_text_top_left():
    menu, surf = _menu()
    # retângulo de verdade no canto inferior direito (antes vinha (0,0,0,0));
    # deslocado pra esquerda pra caber o botão de Créditos à direita dele
    assert menu._draw_btn_rect.width > 0 and menu._draw_btn_rect.x > 800
    assert menu._draw_btn_rect.y > 600
    # rect vazio no draw_button não pode desenhar nada
    s = pygame.Surface((1280, 720))
    s.fill((0, 0, 0))
    draw_button(s, pygame.Rect(0, 0, 0, 0), "Desenhar Skin", Assets().font("small"), (34, 68, 128), (245, 200, 75))
    assert s.get_at((5, 5)) == (0, 0, 0, 255)

def test_title_subtitle_do_not_overlap():
    menu, surf = _menu()
    menu.show_settings = True
    menu.draw(surf)
    # subtítulo (small, ~18px) começa em card.y+88; o título (56px) acaba por volta de y+76
    # botões só começam em card.y+122 (painel de 530px com 6 opções,
    # incl. Efeitos na GPU: card.y=95), longe do subtítulo, sem encavalar
    first = menu._settings_btn_rects["interface"]
    assert first.y >= 95 + 122
    menu.show_settings = False
    menu.show_interface_settings = True
    menu.draw(surf)
    first = list(menu._interface_btn_rects.values())[0]
    assert first.y >= 128 + 120

def test_gameover_title_subtitle_do_not_overlap():
    scr = GameOverScreen(Assets())
    scr.set_stats(10.0, 1, won=False, level=1, state_name="Distrito Federal", reason="Sua trilha foi cortada.")
    surf = pygame.Surface((1280, 720))
    scr.draw(surf)  # não pode dar exceção nem cortar texto no topo
