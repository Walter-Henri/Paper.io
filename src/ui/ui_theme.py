"""
ui_theme.py — visual compartilhado dos menus e pop-ups.
As cores oficiais do PaperWorlds: azul-marinho (#0B1F44), creme (#F7EED6) e dourado (#F5C84B).
"""

from __future__ import annotations
import random
import pygame
from src.systems.theme_manager import theme_manager

_SNOWFLAKES: list[list[float]] = []


def draw_snow(surface: pygame.Surface, dt: float = 0.016) -> None:
    """Joga os floquinhos de neve na tela quando o Tema Natalino está ligado."""
    if not theme_manager.is_christmas():
        return
    dt = min(max(dt, 0.0), 0.1)  # dt real, mas sem teleporte após engasgo
    sw, sh = surface.get_size()
    if not _SNOWFLAKES:
        for _ in range(45):
            _SNOWFLAKES.append([
                random.uniform(0, sw),
                random.uniform(0, sh),
                random.uniform(22, 55),
                random.uniform(1.5, 3.5),
            ])
    for flake in _SNOWFLAKES:
        flake[1] = (flake[1] + flake[2] * dt) % sh
        flake[0] = (flake[0] + random.uniform(-8, 8) * dt) % sw
        pygame.draw.circle(surface, (240, 248, 255), (int(flake[0]), int(flake[1])), int(flake[3]))


def fit_text(
    font: pygame.font.Font,
    text: str,
    color: tuple[int, int, int],
    max_width: int,
) -> pygame.Surface:
    """Renderiza o texto já garantindo que ele não passa de max_width."""
    surf = font.render(text, True, color)
    if max_width > 16 and surf.get_width() > max_width:
        ratio = max_width / surf.get_width()
        new_w = max(1, int(surf.get_width() * ratio))
        new_h = max(1, int(surf.get_height() * ratio))
        surf = pygame.transform.smoothscale(surf, (new_w, new_h))
    return surf


def wrap_text(font: pygame.font.Font, text: str, max_width: int) -> list[str]:
    """Parte o texto em várias linhas pra caber dentro de max_width."""
    words = text.split()
    if not words:
        return [""]
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        candidate = f"{current} {word}"
        if font.size(candidate)[0] <= max_width:
            current = candidate
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def draw_panel(
    surface: pygame.Surface,
    rect: pygame.Rect,
    bg: tuple[int, int, int, int] = (14, 32, 68, 244),
    border: tuple[int, int, int] = (245, 200, 75),
    radius: int = 16,
    shadow_offset: int = 6,
) -> None:
    """Desenha o painel com sombrinha suave, fundo azul-marinho e borda dourada."""
    if shadow_offset > 0:
        shadow = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
        pygame.draw.rect(shadow, (0, 0, 0, 120), shadow.get_rect(), border_radius=radius)
        surface.blit(shadow, (rect.x + shadow_offset, rect.y + shadow_offset))

    if theme_manager.is_christmas():
        pal = theme_manager.get_palette()
        bg = pal["panel_bg"]
        border = pal["panel_border"]

    panel = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
    pygame.draw.rect(panel, bg, panel.get_rect(), border_radius=radius)
    pygame.draw.rect(panel, border, panel.get_rect(), 2, border_radius=radius)
    if theme_manager.is_christmas():
        # Nevezinha discreta no topo do painel
        pygame.draw.line(panel, (240, 248, 255), (radius, 2), (rect.w - radius, 2), 3)
    surface.blit(panel, rect.topleft)


def draw_button(
    surface: pygame.Surface,
    rect: pygame.Rect,
    text: str,
    font: pygame.font.Font,
    bg: tuple[int, int, int],
    border: tuple[int, int, int],
    hovered: bool = False,
    pressed: bool = False,
    radius: int = 10,
    text_color: tuple[int, int, int] = (245, 248, 255),
    text_pad_left: int = 0,
) -> None:
    """Desenha o botão com sombra, hover, resposta ao clique e texto que cabe.

    text_pad_left: guarda um espaço na esquerda (ex.: o círculo de rádio) —
    o texto fica centralizado no que sobra, sem invadir esse espaço."""
    if rect.w <= 0 or rect.h <= 0:
        return  # retângulo vazio: sem isso, o texto acabava desenhado em (0,0)
    draw_rect = rect.copy()
    if pressed:
        draw_rect.y += 2
    elif hovered:
        draw_rect.y -= 1

    shadow_rect = draw_rect.move(0, 3)
    shadow = pygame.Surface((shadow_rect.w, shadow_rect.h), pygame.SRCALPHA)
    pygame.draw.rect(shadow, (0, 0, 0, 100), shadow.get_rect(), border_radius=radius)
    surface.blit(shadow, shadow_rect.topleft)

    fill = tuple(min(255, c + 24) for c in bg) if hovered else bg
    if pressed:
        fill = tuple(max(0, c - 14) for c in bg)

    pygame.draw.rect(surface, fill, draw_rect, border_radius=radius)
    pygame.draw.rect(surface, border, draw_rect, 2 if hovered else 1, border_radius=radius)
    if theme_manager.is_christmas():
        pygame.draw.line(
            surface, (240, 248, 255),
            (draw_rect.x + radius, draw_rect.y + 1),
            (draw_rect.right - radius, draw_rect.y + 1), 2,
        )

    lbl = fit_text(font, text, text_color, draw_rect.w - 24 - text_pad_left)
    surface.blit(
        lbl,
        (
            draw_rect.centerx + text_pad_left // 2 - lbl.get_width() // 2,
            draw_rect.centery - lbl.get_height() // 2,
        ),
    )
