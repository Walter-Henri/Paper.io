"""credits.py — botão de Créditos e modal de Créditos da tela inicial.

Botão quadrado com ícone "?" no canto inferior direito do menu
principal: placa própria, desenhada só pra ele — moldura dourada em
camadas (borda grossa + filete interno + rebites nos cantos),
gradiente azul-marinho com faixa de brilho no topo, sombra e o "?"
grande com sombrinha, no acabamento dos demais elementos do jogo
sem copiar o formato de nenhum botão do menu. Alinhado na fileira
do botão Desenhar Skin, abaixo do ícone de autosave.

Dois efeitos coexistem sem brigar:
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

# Placa quadrada: lado um pouco maior que a altura dos botões
# vizinhos (38) pro "?" respirar e o quadro ter presença própria,
# com a base alinhada à do Desenhar Skin.
BUTTON_SIZE = 56
BUTTON_MARGIN = 14
BUTTON_BOTTOM = 18   # mesma base do Desenhar Skin (H-56 + 38)
BUTTON_RADIUS = 12

_GOLD = (245, 200, 75)
_GOLD_BRIGHT = (255, 222, 125)
_BG = (34, 68, 128)
_BG_HOVER = (52, 96, 168)
# Gradiente da placa (topo → base) por estado.
_PLATE_TOP = (46, 82, 146)
_PLATE_BOTTOM = (17, 32, 62)
_PLATE_TOP_HOVER = (62, 104, 176)
_PLATE_BOTTOM_HOVER = (23, 44, 86)
_face_cache: dict = {}


def credits_button_rect(screen_w: int, screen_h: int) -> pygame.Rect:
    """Rect do botão de Créditos no canto inferior direito.

    Quadro quadrado alinhado na fileira do Desenhar Skin (mesma
    base, à direita dele com folga) e abaixo do ícone de autosave
    (y de H-132 a H-92, mesma borda direita) — nenhum dos três se
    sobrepõe, nem no pico do pulso inicial.
    """
    return pygame.Rect(screen_w - BUTTON_MARGIN - BUTTON_SIZE,
                       screen_h - BUTTON_BOTTOM - BUTTON_SIZE,
                       BUTTON_SIZE, BUTTON_SIZE)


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


def _lerp_color(a: tuple, b: tuple, t: float) -> tuple:
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _button_face(assets, hovered: bool, pressed: bool) -> pygame.Surface:
    """Face da placa quadrada no tamanho base (cacheada por estado).

    Desenho próprio, com primitivas: gradiente azul-marinho com
    faixa de brilho no topo (recortados nos cantos arredondados,
    como a cabeça do personagem), moldura dourada grossa, filete
    interno, rebites dourados nos cantos e o "?" grande com
    sombrinha — o acabamento do jogo numa peça só dele.
    """
    key = (hovered, pressed)
    face = _face_cache.get(key)
    if face is not None:
        return face
    s = BUTTON_SIZE
    top = _PLATE_TOP_HOVER if hovered else _PLATE_TOP
    bottom = _PLATE_BOTTOM_HOVER if hovered else _PLATE_BOTTOM
    if pressed:
        top = _lerp_color(top, (0, 0, 0), 0.18)
        bottom = _lerp_color(bottom, (0, 0, 0), 0.18)

    # Gradiente vertical + brilho no topo, recortados no quadro.
    plate = pygame.Surface((s, s), pygame.SRCALPHA)
    for yy in range(s):
        pygame.draw.line(plate, _lerp_color(top, bottom, yy / (s - 1)),
                         (0, yy), (s, yy))
    gloss_h = int(s * 0.46)
    for yy in range(gloss_h):
        alpha = int((64 if hovered else 46) * (1 - yy / gloss_h))
        pygame.draw.line(plate, (255, 255, 255, alpha), (0, yy), (s, yy))
    mask = pygame.Surface((s, s), pygame.SRCALPHA)
    pygame.draw.rect(mask, (255, 255, 255, 255), mask.get_rect(),
                     border_radius=BUTTON_RADIUS)
    plate.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)

    face = pygame.Surface((s, s), pygame.SRCALPHA)
    face.blit(plate, (0, 0))
    # Moldura: borda dourada grossa + filete interno translúcido.
    frame = _GOLD_BRIGHT if hovered else _GOLD
    pygame.draw.rect(face, frame, face.get_rect(), 3,
                     border_radius=BUTTON_RADIUS)
    pygame.draw.rect(face, (*_GOLD, 150), face.get_rect().inflate(-10, -10),
                     1, border_radius=BUTTON_RADIUS - 4)
    # Rebites nos cantos, dentro do filete: cara de placa fixada.
    for cx, cy in ((9, 9), (s - 10, 9), (9, s - 10), (s - 10, s - 10)):
        pygame.draw.circle(face, (*frame, 210), (cx, cy), 2)
    # "?" grande e centralizado, branco com sombrinha escura igual
    # aos rótulos dos botões do menu.
    font = assets.font("title_sm")
    glyph = font.render("?", True, WHITE)
    shadow = font.render("?", True, (10, 14, 24))
    gr = glyph.get_rect(center=(s // 2, s // 2 - 1))
    face.blit(shadow, (gr.x + 1, gr.y + 2))
    face.blit(glyph, gr)
    _face_cache[key] = face
    return face


def draw_credits_button(surface: pygame.Surface, assets,
                        elapsed_ms: int, now_ms: Optional[int] = None,
                        mouse_pos: Optional[tuple] = None,
                        pressed: Optional[bool] = None) -> pygame.Rect:
    """Desenha o botão de Créditos (brilho + pulso inicial + hover/clique).

    Hover e clique seguem o padrão dos outros botões: placa mais
    clara e moldura acesa no hover com leve subida, afundamento ao
    pressionar. O pulso de coração escala o quadro inteiro em volta
    do centro, sem distorcer o desenho.
    Devolve o rect clicável (tamanho base, sem a escala do pulso).
    """
    now = pygame.time.get_ticks() if now_ms is None else int(now_ms)
    rect = credits_button_rect(surface.get_width(), surface.get_height())
    pos = pygame.mouse.get_pos() if mouse_pos is None else mouse_pos
    hovered = rect.collidepoint(pos)
    if pressed is None:
        pressed = hovered and pygame.mouse.get_pressed()[0]

    scale = pulse_scale(elapsed_ms)
    w = h = max(8, int(BUTTON_SIZE * scale))
    draw_rect = pygame.Rect(0, 0, w, h)
    draw_rect.center = rect.center
    if pressed:
        draw_rect.y += 2
    elif hovered:
        draw_rect.y -= 1
    radius = max(4, int(BUTTON_RADIUS * scale))

    # Brilho persistente: halo dourado suave atrás do quadro, no
    # mesmo formato quadrado. Durante o pulso inicial ele acompanha
    # a escala e ganha um pouco de força.
    alpha = glow_alpha(now)
    if pulse_active(elapsed_ms):
        alpha = min(160, alpha + int(70 * (scale - 1.0) / 0.16))
    for grow in (7, 5, 3):
        halo_rect = draw_rect.inflate(grow * 2, grow * 2)
        halo = pygame.Surface(halo_rect.size, pygame.SRCALPHA)
        a = int(alpha * (8 - grow) / 8)
        pygame.draw.rect(halo, (*_GOLD, a), halo.get_rect(),
                         border_radius=radius + grow)
        surface.blit(halo, halo_rect.topleft)

    # Sombra igual à dos botões do menu, deslocada pra baixo.
    shadow = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.rect(shadow, (0, 0, 0, 90), shadow.get_rect(),
                     border_radius=radius)
    surface.blit(shadow, (draw_rect.x, draw_rect.y + 3))

    face = _button_face(assets, hovered, pressed)
    if (w, h) != (BUTTON_SIZE, BUTTON_SIZE):
        face = pygame.transform.smoothscale(face, (w, h))
    surface.blit(face, draw_rect.topleft)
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
