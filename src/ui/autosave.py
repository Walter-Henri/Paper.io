"""autosave.py — ícone clássico de salvamento automático.

Ao salvar automaticamente (recorde, nível ou skin personalizada) um
disquete desenhado com primitivas — a fonte Kenney não tem glifo de
save — aparece discreto no canto inferior direito por ~2 segundos e
some sozinho. Salvar de novo durante a exibição reinicia o tempo.
Não bloqueia gameplay nem rouba foco: é só desenho por cima do frame.
"""
from __future__ import annotations

from typing import Optional

import pygame

AUTOSAVE_MS = 2000

_until_ms = 0


def notify_autosave(now_ms: Optional[int] = None) -> None:
    """Marca um salvamento automático: ícone visível por ~2 s a partir daqui."""
    global _until_ms
    now = pygame.time.get_ticks() if now_ms is None else int(now_ms)
    _until_ms = now + AUTOSAVE_MS


def autosave_visible(now_ms: Optional[int] = None) -> bool:
    now = pygame.time.get_ticks() if now_ms is None else int(now_ms)
    return now < _until_ms


def reset_autosave() -> None:
    global _until_ms
    _until_ms = 0


def draw_autosave_icon(surface: pygame.Surface,
                       now_ms: Optional[int] = None) -> bool:
    """Desenha o disquete se estiver no prazo; devolve se desenhou."""
    if not autosave_visible(now_ms):
        return False
    # Canto inferior direito, acima do quadro de Créditos (56 de
    # lado, base em H-18) e do botão Desenhar Skin.
    size = 40
    x = surface.get_width() - size - 14
    y = surface.get_height() - size - 92
    pill = pygame.Surface((size, size), pygame.SRCALPHA)
    pygame.draw.rect(pill, (15, 20, 32, 190), (0, 0, size, size), border_radius=9)
    pygame.draw.rect(pill, (90, 120, 170, 200), (0, 0, size, size), 1, border_radius=9)
    # Disquete: corpo, canto cortado, janela metálica e etiqueta.
    body = [(9, 8), (26, 8), (32, 14), (32, 32), (9, 32)]
    pygame.draw.polygon(pill, (70, 140, 230), body)
    pygame.draw.polygon(pill, (200, 225, 255), body, 1)
    pygame.draw.rect(pill, (225, 235, 248), (14, 8, 13, 10))
    pygame.draw.rect(pill, (40, 70, 120), (22, 10, 4, 6))
    pygame.draw.rect(pill, (245, 248, 255), (13, 21, 15, 11))
    pygame.draw.line(pill, (120, 150, 190), (15, 25), (26, 25), 1)
    pygame.draw.line(pill, (120, 150, 190), (15, 28), (26, 28), 1)
    surface.blit(pill, (x, y))
    return True
