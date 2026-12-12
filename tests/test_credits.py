import os, re, sys
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pygame
pygame.init()
from src.config.game_config import GAME_VERSION, LAST_UPDATE_DATE
from src.systems.assets import Assets
from src.systems.theme_manager import theme_manager
from src.ui import credits
from src.ui.menus import MainMenu


def _menu():
    theme_manager.set_interface_theme("padrao")
    # força 1280x720 sempre: outro teste (sprite_manager) deixa o display em (1,1)
    return MainMenu(Assets()), pygame.display.set_mode((1280, 720))


def _click(menu, pos):
    return menu.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos))


def _key(menu, key):
    return menu.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key))


def test_credits_button_bottom_right_without_overlap():
    menu, surf = _menu()
    menu.draw(surf)
    rect = menu._credits_btn_rect
    assert rect.right <= 1280 - 10 and rect.bottom <= 720 - 10
    assert rect.x > 1000 and rect.y > 600  # canto inferior direito
    # retangular no padrão dos botões do menu, alinhado com o
    # Desenhar Skin (mesma base) e com o rótulo cabendo com folga
    assert rect.w > rect.h * 3
    assert rect.bottom == menu._draw_btn_rect.bottom
    assert rect.x >= menu._draw_btn_rect.right + 12
    # não sobrepõe Desenhar Skin nem os botões principais
    assert not rect.colliderect(menu._draw_btn_rect)
    for btn in menu._btn_rects:
        assert not rect.colliderect(btn)
    # nem a faixa do ícone de autosave (acima do botão, mesma borda)
    autosave = pygame.Rect(1280 - 40 - 14, 720 - 40 - 64, 40, 40)
    assert not rect.colliderect(autosave)


def test_heartbeat_pulse_only_at_session_start():
    assert credits.pulse_active(0)
    assert credits.pulse_active(credits.CREDITS_PULSE_MS - 1)
    assert not credits.pulse_active(credits.CREDITS_PULSE_MS)
    assert not credits.pulse_active(60_000)
    # batimento: pico forte, vale, segundo pico mais fraco (tum-tum)
    assert credits.pulse_scale(0) > credits.pulse_scale(500)
    assert credits.pulse_scale(200) > credits.pulse_scale(110)
    assert credits.pulse_scale(0) > credits.pulse_scale(200)
    assert credits.pulse_scale(credits.CREDITS_PULSE_MS + 1) == 1.0


def test_pulse_does_not_return_after_match():
    menu, _ = _menu()
    start = menu._session_start_ms
    assert menu.credits_pulse_active(start + 1000)
    # "voltou da partida" minutos depois: mesma sessão, sem pulso
    assert not menu.credits_pulse_active(start + 5 * 60_000)


def test_glow_is_persistent_and_varies():
    values = {credits.glow_alpha(t) for t in range(0, 4800, 200)}
    assert len(values) > 3                 # anima de verdade
    assert all(0 < v < 160 for v in values)  # sutil, sem estourar


def test_modal_opens_and_closes():
    menu, surf = _menu()
    menu.draw(surf)
    center = menu._credits_btn_rect.center
    _click(menu, center)
    assert menu._credits_open
    menu.draw(surf)  # modal desenhado sem exceção
    _key(menu, pygame.K_ESCAPE)
    assert not menu._credits_open
    _click(menu, center)
    assert menu._credits_open
    _click(menu, (10, 10))  # clique fora fecha
    assert not menu._credits_open
    _click(menu, center)
    panel = credits.credits_panel_rect(1280, 720)
    _click(menu, credits.credits_close_rect(panel).center)  # X fecha
    assert not menu._credits_open


def test_modal_blocks_buttons_and_shortcuts_behind():
    menu, surf = _menu()
    menu.draw(surf)
    _click(menu, menu._credits_btn_rect.center)
    assert menu._credits_open
    # clique em "Jogar" atrás do modal não inicia partida
    assert _click(menu, menu._btn_rects[0].center) == ""
    assert menu._credits_open
    # Enter/Espaço/setas não vazam pro menu
    assert _key(menu, pygame.K_RETURN) == ""
    assert _key(menu, pygame.K_SPACE) == ""
    assert _key(menu, pygame.K_DOWN) == ""
    assert menu._credits_open
    # clique dentro do painel (fora do X) mantém aberto
    panel = credits.credits_panel_rect(1280, 720)
    _click(menu, panel.center)
    assert menu._credits_open


def test_button_not_clickable_with_panel_open():
    menu, surf = _menu()
    menu.show_settings = True
    menu.draw(surf)
    _click(menu, menu._credits_btn_rect.center)
    assert not menu._credits_open


def test_credits_content_and_dates():
    assert credits.MAIN_DEVELOPER == "Walter Henrique <whsv>"
    assert credits.PRESENTATION_DATE == "11/12/2026"
    assert LAST_UPDATE_DATE == "12/12/2026"
    assert re.fullmatch(r"\d{2}/\d{2}/\d{4}", LAST_UPDATE_DATE)
    logins = [login for _, login, _ in credits.TEAM]
    assert logins == ["<whsv>", "<rlf6>", "<plsb>", "<gro2>", "<lfa2>"]
    names = " ".join(name for name, _, _ in credits.TEAM)
    for expected in ("Walter Henrique da Silva Vasconcelos",
                     "Roberta Lemos de Freitas",
                     "Pedro Leandro de Souza Brito",
                     "Gabriel Rocha Oliveira",
                     "Landson Ferrer de Albuquerque"):
        assert expected in names
    assert GAME_VERSION == "1.6.2"
