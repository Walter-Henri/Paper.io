"""Balde de tinta, alternância de ferramenta e prévia do editor de skins.

O balde preenche só a região conectada ortogonalmente, não faz nada
quando a cor alvo já é a selecionada e entra no Ctrl+Z como um passo
só. A prévia mostra território + rastro + cabeça com as cores que o
jogo usa de verdade (primária = média dos pixels pintados).
"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pygame

pygame.init()
pygame.display.set_mode((1280, 720))

from src.systems.assets import Assets
from src.ui.skin_editor import CustomSkinEditor

RED = (214, 69, 69)
BLUE = (40, 130, 205)
GREEN = (63, 168, 98)
TRANSPARENT = (0, 0, 0, 0)


def _editor():
    editor = CustomSkinEditor(Assets())
    # Começa do zero, sem depender da skin salva no disco.
    editor.surface.fill(TRANSPARENT)
    editor._undo_stack.clear()
    editor._version += 1
    return editor


def _px(editor, x, y):
    return tuple(editor.surface.get_at((x, y)))


def _click(editor, pos, button=1):
    return editor.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"button": button, "pos": pos}))


def _cell_pos(editor, cell):
    return (editor._grid_rect.x + cell[0] * editor.cell_px + editor.cell_px // 2,
            editor._grid_rect.y + cell[1] * editor.cell_px + editor.cell_px // 2)


def test_bucket_fills_closed_region_only():
    editor = _editor()
    # Anel vermelho fechado de (4,4) a (11,11); dentro e fora transparentes.
    for i in range(4, 12):
        editor.surface.set_at((i, 4), (*RED, 255))
        editor.surface.set_at((i, 11), (*RED, 255))
        editor.surface.set_at((4, i), (*RED, 255))
        editor.surface.set_at((11, i), (*RED, 255))
    editor.selected_color = BLUE

    assert editor._flood_fill((7, 7)) is True
    assert _px(editor, 7, 7) == (*BLUE, 255)
    assert _px(editor, 5, 5) == (*BLUE, 255)
    assert _px(editor, 0, 0) == TRANSPARENT      # fora do anel não vaza
    assert _px(editor, 15, 15) == TRANSPARENT
    assert _px(editor, 4, 4) == (*RED, 255)      # a borda fica intacta


def test_bucket_fills_open_region_up_to_border():
    editor = _editor()
    for y in range(16):
        for x in range(8):
            editor.surface.set_at((x, y), (*RED, 255))
    editor.selected_color = GREEN

    assert editor._flood_fill((15, 15)) is True
    assert _px(editor, 8, 0) == (*GREEN, 255)
    assert _px(editor, 15, 15) == (*GREEN, 255)
    assert _px(editor, 7, 15) == (*RED, 255)     # outra metade não muda


def test_bucket_same_color_is_noop_and_skips_undo():
    editor = _editor()
    editor.surface.fill((*BLUE, 255))
    editor.selected_color = BLUE

    assert editor._flood_fill((0, 0)) is False
    assert editor._undo_stack == []              # nem entra no histórico
    assert _px(editor, 0, 0) == (*BLUE, 255)


def test_bucket_whole_grid_and_undo_restores():
    editor = _editor()
    editor.surface.fill((*RED, 255))
    editor.selected_color = GREEN

    assert editor._flood_fill((3, 3)) is True
    assert all(_px(editor, x, y) == (*GREEN, 255)
               for y in range(16) for x in range(16))
    # Um Ctrl+Z só desfaz o preenchimento inteiro.
    assert editor.undo() is True
    assert all(_px(editor, x, y) == (*RED, 255)
               for y in range(16) for x in range(16))


def test_bucket_does_not_leak_diagonally():
    editor = _editor()
    # (1,1) só encosta em (0,0) pela diagonal: não pode preencher junto.
    editor.surface.set_at((1, 0), (*RED, 255))
    editor.surface.set_at((0, 1), (*RED, 255))
    editor.selected_color = BLUE

    assert editor._flood_fill((0, 0)) is True
    assert _px(editor, 0, 0) == (*BLUE, 255)
    assert _px(editor, 1, 1) == TRANSPARENT


def test_bucket_with_eraser_and_right_click_erases_region():
    editor = _editor()
    editor.surface.fill((*RED, 255))
    editor.draw(pygame.Surface((1280, 720)))
    editor.tool = "bucket"

    # Botão direito com balde apaga a região inteira.
    _click(editor, _cell_pos(editor, (2, 2)), button=3)
    assert all(_px(editor, x, y) == TRANSPARENT
               for y in range(16) for x in range(16))
    assert editor.undo() is True
    assert _px(editor, 2, 2) == (*RED, 255)

    # Borracha ligada + clique esquerdo com balde também apaga.
    editor.eraser = True
    _click(editor, _cell_pos(editor, (2, 2)), button=1)
    assert _px(editor, 2, 2) == TRANSPARENT


def test_tool_toggle_buttons_and_keys():
    editor = _editor()
    editor.draw(pygame.Surface((1280, 720)))
    assert editor.tool == "brush"

    _click(editor, editor._btn_rects["bucket"].center)
    assert editor.tool == "bucket"
    _click(editor, editor._btn_rects["brush"].center)
    assert editor.tool == "brush"

    editor.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_b}))
    assert editor.tool == "bucket"
    editor.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_p}))
    assert editor.tool == "brush"


def test_bucket_click_fills_and_drag_does_not_paint():
    editor = _editor()
    editor.draw(pygame.Surface((1280, 720)))
    editor.selected_color = BLUE
    editor.tool = "bucket"

    _click(editor, _cell_pos(editor, (0, 0)))
    assert _px(editor, 15, 15) == (*BLUE, 255)   # grade vazia: enche tudo

    # Arrastar depois do clique do balde não vira pincelada.
    editor.undo()
    editor.handle_event(pygame.event.Event(
        pygame.MOUSEMOTION,
        {"pos": _cell_pos(editor, (5, 5)), "buttons": (1, 0, 0)}))
    assert _px(editor, 5, 5) == TRANSPARENT


def test_skin_colors_are_dominant_real_colors():
    editor = _editor()
    prim, sec, has = editor._skin_colors()
    assert prim == (70, 170, 255) and has is False  # azul padrão, sem desenho

    # Vermelho + verde-escuro empatados: primária é a mais saturada
    # (cor real do desenho, não a média (100, 50, 25) de antes).
    editor.surface.set_at((0, 0), (200, 0, 0, 255))
    editor.surface.set_at((1, 0), (0, 100, 50, 255))
    prim, sec, has = editor._skin_colors()
    assert prim == (200, 0, 0) and sec == (0, 100, 50) and has is True


def test_preview_shows_territory_trail_and_head():
    editor = _editor()
    editor.surface.fill((*BLUE, 255))
    editor._version += 1
    surface = pygame.Surface((1280, 720))
    editor.draw(surface)

    rect = editor._preview_rect
    assert rect.width > 300 and rect.height >= 80
    # Território: primária escurecida (-35), igual ao overlay do jogo.
    assert surface.get_at((rect.x + 60, rect.centery))[:3] == (5, 95, 170)
    # Núcleo do rastro: primária clareada (+50), no meio do trecho reto.
    assert surface.get_at((rect.x + 320, rect.y + 62))[:3] == (90, 180, 255)
    # Cabeça: o sprite da skin recortado em círculo, cor cheia no centro.
    assert surface.get_at((rect.x + 452, rect.y + 40))[:3] == BLUE
