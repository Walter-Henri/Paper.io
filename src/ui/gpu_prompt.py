# Pra que serve este arquivo:
# Modal da pergunta dos 10 minutos: depois de 10 min de partida
# acumulados, o jogo oferece ligar os efeitos na placa de vídeo.
# Aparece só no menu ou na pausa (nunca no meio da partida), uma
# única vez: as opções são exatamente "Ativa o uso da GPU agora" e
# "Não mostrar mais essa mensagem". ESC adia pra próxima volta ao
# menu/pausa — a escolha do usuário nunca se perde.

from __future__ import annotations
from typing import Dict, Optional
import pygame

from src.config.game_config import SCREEN_WIDTH, SCREEN_HEIGHT, YELLOW
from src.ui.ui_theme import fit_text, draw_panel, draw_button

GPU_PROMPT_TITLE = "Efeitos na placa de vídeo (GPU)"
GPU_PROMPT_BODY = (
    "Seu computador pode desenhar os efeitos especiais na placa de "
    "vídeo: partículas com brilho, combos com ondas de choque e "
    "visual mais bonito. Quer ativar agora? Dá pra mudar depois em "
    "Configurações."
)
GPU_PROMPT_ACTIVATE = "Ativa o uso da GPU agora"
GPU_PROMPT_DISMISS = "Não mostrar mais essa mensagem"


class GpuPrompt:
    """Modal bloqueante no padrão visual do jogo (painel azul-marinho,
    borda dourada, como Créditos/Configurações)."""

    def __init__(self, assets, audio=None):
        self.assets = assets
        self.audio = audio
        self._rects: Dict[str, pygame.Rect] = {}
        self._selected = 0
        self._actions = ["activate", "dismiss"]

    def _layout(self) -> pygame.Rect:
        pw, ph = 620, 384
        card = pygame.Rect((SCREEN_WIDTH - pw) // 2,
                           (SCREEN_HEIGHT - ph) // 2, pw, ph)
        btn_w, btn_h, gap = pw - 80, 52, 14
        start_y = card.y + ph - 40 - 2 * btn_h - gap
        self._rects = {
            "activate": pygame.Rect(card.x + 40, start_y, btn_w, btn_h),
            "dismiss": pygame.Rect(card.x + 40,
                                   start_y + btn_h + gap, btn_w, btn_h),
        }
        return card

    def handle_event(self, event: pygame.event.Event) -> Optional[str]:
        """Devolve "activate", "dismiss", "defer" (ESC) ou None."""
        self._layout()
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                if self.audio:
                    self.audio.play("click2")
                return "defer"
            if event.key in (pygame.K_UP, pygame.K_w,
                             pygame.K_DOWN, pygame.K_s):
                self._selected = 1 - self._selected
                if self.audio:
                    self.audio.play("tap")
                return None
            if event.key in (pygame.K_RETURN, pygame.K_SPACE):
                if self.audio:
                    self.audio.play("click")
                return self._actions[self._selected]
        elif event.type == pygame.MOUSEMOTION:
            for i, action in enumerate(self._actions):
                if self._rects[action].collidepoint(event.pos):
                    self._selected = i
                    break
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for action in self._actions:
                if self._rects[action].collidepoint(event.pos):
                    if self.audio:
                        self.audio.play("click")
                    return action
        return None

    def draw(self, surface: pygame.Surface) -> None:
        card = self._layout()
        overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT),
                                 pygame.SRCALPHA)
        overlay.fill((4, 6, 12, 165))
        surface.blit(overlay, (0, 0))
        draw_panel(surface, card, radius=16)
        title = fit_text(self.assets.font("body"), GPU_PROMPT_TITLE,
                         YELLOW, card.w - 48)
        surface.blit(title, (card.centerx - title.get_width() // 2,
                             card.y + 26))
        # Corpo quebrado em linhas que cabem no painel.
        from src.ui.ui_theme import wrap_text
        y = card.y + 74
        for line in wrap_text(self.assets.font("small"), GPU_PROMPT_BODY,
                              card.w - 72):
            surf = self.assets.font("small").render(
                line, True, (225, 235, 248))
            surface.blit(surf, (card.centerx - surf.get_width() // 2, y))
            y += 26
        mouse_down = pygame.mouse.get_pressed()[0]
        labels = {"activate": GPU_PROMPT_ACTIVATE,
                  "dismiss": GPU_PROMPT_DISMISS}
        for i, action in enumerate(self._actions):
            hov = i == self._selected
            draw_button(
                surface, self._rects[action], labels[action],
                self.assets.font("small"),
                bg=(30, 110, 60) if action == "activate"
                else (55, 62, 84),
                border=(245, 200, 75) if hov else (110, 160, 230),
                hovered=hov, pressed=hov and mouse_down, radius=10)
        hint = self.assets.font("tiny").render(
            "Setas + Enter, clique, ou ESC para decidir depois",
            True, (150, 165, 195))
        surface.blit(hint, (card.centerx - hint.get_width() // 2,
                            card.bottom - 30))
