"""credits.py — botão "?" e modal de Créditos da tela inicial.

Botão circular no canto inferior direito do menu principal, com dois
efeitos que coexistem sem brigar:
- pulso de coração TEMPORÁRIO: só nos primeiros segundos da sessão
  (CREDITS_PULSE_MS), pra chamar atenção ao abrir o jogo; depois para
  e não volta — nem retornando ao menu após uma partida. Quem guarda
  o início da sessão é o MainMenu (criado uma vez em main.py).
- brilho sutil PERSISTENTE: halo suave respirando enquanto a tela
  inicial estiver visível.

O clique abre um modal sobre o menu (ESC ou clique fora fecha, e os
botões de trás ficam bloqueados enquanto ele está aberto — quem
garante isso é o MainMenu.handle_event).

O ícone "?" é texto mesmo: conferido por renderização que o glifo
existe nas fontes Kenney Future/Future Narrow (diferente de ⚠/✔).
"""
from __future__ import annotations

import math
from typing import Optional

import pygame

from src.config.game_config import GAME_VERSION, LAST_UPDATE_DATE, WHITE, YELLOW
from src.ui.ui_theme import draw_panel, fit_text

# ---------------------------------------------------------------------------
# Conteúdo dos créditos — EDITE AQUI.
#
# Equipe: uma tupla por participante, no formato
#   ("Nome completo", "<login>", "contribuição no projeto")
# A ordem da lista é a ordem exibida no modal. O desenvolvedor
# principal aparece em destaque acima da lista (MAIN_DEVELOPER) e
# também consta na equipe.
# A data da apresentação é fixa (PRESENTATION_DATE). A data da última
# atualização fica em LAST_UPDATE_DATE, em src/config/game_config.py —
# atualize lá a cada nova versão do jogo.
# ---------------------------------------------------------------------------
MAIN_DEVELOPER = "Walter Henrique <whsv>"
PRESENTATION_DATE = "11/12/2026"
TEAM = [
    ("Walter Henrique da Silva Vasconcelos", "<whsv>",
     "maior parte da programação"),
    ("Roberta Lemos de Freitas", "<rlf6>",
     "programação e implementação com Walter"),
    ("Pedro Leandro de Souza Brito", "<plsb>",
     "visual, estética e alterações de código"),
    ("Gabriel Rocha Oliveira", "<gro2>",
     "visual, estética e alterações de código"),
    ("Landson Ferrer de Albuquerque", "<lfa2>",
     "relatório, organização e participação no código"),
]

# Duração do pulso de coração inicial (ms). Depois disso, só o brilho.
CREDITS_PULSE_MS = 5000
_PULSE_CYCLE_MS = 1000   # um batimento (tum-tum) por segundo
_GLOW_PERIOD_MS = 2400   # respiração do brilho persistente

BUTTON_DIAM = 48
BUTTON_MARGIN = 14

_GOLD = (245, 200, 75)
_BG = (34, 68, 128)
_BG_HOVER = (52, 96, 168)
_BG_PRESSED = (24, 50, 96)


def credits_button_rect(screen_w: int, screen_h: int) -> pygame.Rect:
    """Rect do botão "?" no canto inferior direito, com margem segura.

    O ícone de autosave (src/ui/autosave.py) ocupa a faixa logo acima
    (y de H-104 a H-64, mesma borda direita) e o botão Desenhar Skin
    fica à esquerda — nenhum dos três se sobrepõe.
    """
    return pygame.Rect(screen_w - BUTTON_MARGIN - BUTTON_DIAM,
                       screen_h - BUTTON_MARGIN - BUTTON_DIAM,
                       BUTTON_DIAM, BUTTON_DIAM)


def pulse_active(elapsed_ms: int) -> bool:
    """True só durante a janela inicial do pulso de coração."""
    return 0 <= elapsed_ms < CREDITS_PULSE_MS


def pulse_scale(elapsed_ms: int) -> float:
    """Escala do botão no batimento cardíaco (1.0 fora da janela).

    Dois pulsos por ciclo (tum-tum): um forte e um mais fraco logo
    depois, com decaimento gaussiano. A amplitude some nos últimos
    600 ms pra animação terminar suave, sem corte seco.
    """
    if not pulse_active(elapsed_ms):
        return 1.0
    phase = (elapsed_ms % _PULSE_CYCLE_MS) / _PULSE_CYCLE_MS
    beat = (math.exp(-((phase - 0.0) / 0.07) ** 2)
            + 0.55 * math.exp(-((phase - 0.20) / 0.06) ** 2))
    fade = min(1.0, (CREDITS_PULSE_MS - elapsed_ms) / 600.0)
    return 1.0 + 0.16 * beat * fade


def glow_alpha(now_ms: int) -> int:
    """Alpha do halo persistente: respiração suave, sempre presente."""
    t = (now_ms % _GLOW_PERIOD_MS) / _GLOW_PERIOD_MS
    return int(55 + 35 * (0.5 + 0.5 * math.sin(t * 2 * math.pi)))


def draw_credits_button(surface: pygame.Surface, assets,
                        elapsed_ms: int, now_ms: Optional[int] = None,
                        mouse_pos: Optional[tuple] = None,
                        pressed: Optional[bool] = None) -> pygame.Rect:
    """Desenha o botão "?" (brilho + pulso inicial + hover/clique).

    Devolve o rect clicável (tamanho base, sem a escala do pulso).
    """
    now = pygame.time.get_ticks() if now_ms is None else int(now_ms)
    rect = credits_button_rect(surface.get_width(), surface.get_height())
    pos = pygame.mouse.get_pos() if mouse_pos is None else mouse_pos
    hovered = rect.collidepoint(pos)
    if pressed is None:
        pressed = hovered and pygame.mouse.get_pressed()[0]

    scale = pulse_scale(elapsed_ms)
    if hovered and not pressed:
        scale *= 1.06
    if pressed:
        scale *= 0.96
    radius = max(8, int(BUTTON_DIAM / 2 * scale))
    center = rect.center

    # Brilho persistente: halo dourado suave atrás do botão. Durante o
    # pulso inicial ele acompanha a escala e ganha um pouco de força.
    halo_r = radius + 10
    halo = pygame.Surface((halo_r * 2, halo_r * 2), pygame.SRCALPHA)
    alpha = glow_alpha(now)
    if pulse_active(elapsed_ms):
        alpha = min(160, alpha + int(70 * (scale - 1.0) / 0.16))
    for r in range(halo_r, radius, -2):
        a = int(alpha * (halo_r - r) / max(1, halo_r - radius))
        pygame.draw.circle(halo, (*_GOLD, a), (halo_r, halo_r), r)
    surface.blit(halo, (center[0] - halo_r, center[1] - halo_r))

    # Corpo do botão: sombra, círculo, borda dourada e o "?".
    shadow = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
    pygame.draw.circle(shadow, (0, 0, 0, 110), (radius, radius), radius)
    surface.blit(shadow, (center[0] - radius, center[1] - radius + 3))
    bg = _BG_PRESSED if pressed else (_BG_HOVER if hovered else _BG)
    pygame.draw.circle(surface, bg, center, radius)
    pygame.draw.circle(surface, _GOLD, center, radius, 3 if hovered else 2)
    q = assets.font("medium").render("?", True, YELLOW if hovered else WHITE)
    surface.blit(q, q.get_rect(center=(center[0], center[1] - 1)))
    return rect


def credits_panel_rect(screen_w: int, screen_h: int) -> pygame.Rect:
    pw = min(680, max(340, screen_w - 48))
    ph = min(580, max(380, screen_h - 48))
    return pygame.Rect(screen_w // 2 - pw // 2, screen_h // 2 - ph // 2, pw, ph)


def credits_close_rect(panel: pygame.Rect) -> pygame.Rect:
    """Botão X no canto superior direito do modal."""
    return pygame.Rect(panel.right - 46, panel.y + 12, 34, 34)


def draw_credits_modal(surface: pygame.Surface, assets,
                       mouse_pos: Optional[tuple] = None) -> pygame.Rect:
    """Overlay de créditos sobre a tela inicial. Devolve o rect do painel."""
    sw, sh = surface.get_size()
    dim = pygame.Surface((sw, sh), pygame.SRCALPHA)
    dim.fill((5, 8, 16, 165))
    surface.blit(dim, (0, 0))

    panel = credits_panel_rect(sw, sh)
    draw_panel(surface, panel)
    pos = pygame.mouse.get_pos() if mouse_pos is None else mouse_pos
    cx = panel.centerx
    y = panel.y + 36

    def center_line(text, font_key, color, dy, max_w=None):
        nonlocal y
        surf = fit_text(assets.font(font_key), text, color,
                        max_w or (panel.w - 64))
        surface.blit(surf, surf.get_rect(center=(cx, y)))
        y += dy

    center_line("CRÉDITOS", "title_sm", YELLOW, 42)
    center_line("Desenvolvedor principal", "small", (160, 195, 235), 36)
    # Destaque do desenvolvedor principal: pílula dourada atrás do nome.
    name = fit_text(assets.font("body"), MAIN_DEVELOPER, YELLOW, panel.w - 120)
    pill = pygame.Rect(0, 0, name.get_width() + 44, 46)
    pill.center = (cx, y)
    pygame.draw.rect(surface, (52, 44, 18), pill, border_radius=12)
    pygame.draw.rect(surface, _GOLD, pill, 2, border_radius=12)
    surface.blit(name, name.get_rect(center=pill.center))
    y += 48

    center_line("Equipe — Grupo 9 (CIn/UFPE)", "medium", (160, 195, 235), 32)
    for member, login, role in TEAM:
        center_line(f"{member} {login}", "small", WHITE, 20)
        center_line(role, "tag", (150, 165, 195), 26)

    y += 2
    pygame.draw.line(surface, (90, 120, 170),
                     (panel.x + 56, y), (panel.right - 56, y), 1)
    y += 22
    center_line(f"Apresentação: {PRESENTATION_DATE}", "small", WHITE, 24)
    center_line(f"Última atualização: {LAST_UPDATE_DATE}", "small", WHITE, 24)
    center_line(f"PAPERWORLDS versão {GAME_VERSION}", "tag",
                (150, 165, 195), 26)
    center_line("ESC ou clique fora para fechar", "tag", (130, 140, 160), 0)

    # Botão X de fechar, com hover.
    close = credits_close_rect(panel)
    hov = close.collidepoint(pos)
    pygame.draw.circle(surface, _BG_HOVER if hov else _BG,
                       close.center, close.w // 2)
    pygame.draw.circle(surface, _GOLD, close.center, close.w // 2,
                       2 if hov else 1)
    # X desenhado com linhas: o glifo da fonte Kenney parece um H.
    d = 6
    xcol = YELLOW if hov else WHITE
    pygame.draw.line(surface, xcol,
                     (close.centerx - d, close.centery - d),
                     (close.centerx + d, close.centery + d), 3)
    pygame.draw.line(surface, xcol,
                     (close.centerx - d, close.centery + d),
                     (close.centerx + d, close.centery - d), 3)
    return panel
