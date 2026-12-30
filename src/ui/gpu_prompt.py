# Pra que serve este arquivo:
# Tela de escolha GPU/CPU no início da partida solo: ao apertar pra
# iniciar, ANTES da contagem de 3 segundos, o jogo pergunta quem
# desenha os efeitos especiais — a GPU (placa de vídeo), dividindo o
# trabalho com o processador e liberando os efeitos aprimorados, ou
# a CPU (processador), com os efeitos clássicos. A caixinha "Não
# mostrar aviso novamente" vem PRÉ-SELECIONADA: escolhendo sem
# desmarcar, nunca pergunta de novo; desmarcando, pergunta na
# próxima partida. ESC volta sem iniciar a partida.

from __future__ import annotations
from typing import Dict, Optional, Tuple, Union
import pygame

from src.config.game_config import SCREEN_WIDTH, SCREEN_HEIGHT, YELLOW
from src.ui.ui_theme import fit_text, draw_panel, draw_button, wrap_text

GPU_CHOICE_TITLE = "Quem desenha os efeitos especiais?"
GPU_CHOICE_BODY = (
    "Usar a GPU (placa de vídeo) divide o trabalho com o "
    "processador e libera os efeitos aprimorados: milhares de "
    "partículas com brilho, combos com ondas de choque e visual "
    "mais bonito. Na CPU (processador), os efeitos são os "
    "clássicos. Dá pra mudar depois em Configurações."
)
GPU_CHOICE_GPU = "GPU"
GPU_CHOICE_GPU_SUB = "placa de vídeo"
GPU_CHOICE_CPU = "CPU"
GPU_CHOICE_CPU_SUB = "processador"
GPU_CHOICE_DONT_SHOW = "Não mostrar aviso novamente"


class GpuChoicePrompt:
    """Modal bloqueante no padrão visual do jogo (painel azul-marinho,
    borda dourada, como Créditos/Configurações)."""

    def __init__(self, assets, audio=None):
        self.assets = assets
        self.audio = audio
        self._rects: Dict[str, pygame.Rect] = {}
        self._selected = 0  # 0 = GPU, 1 = CPU
        self._actions = ["gpu", "cpu"]
        # Pré-selecionada a cada abertura (pedido do Walter).
        self.dont_show = True

    def reset(self) -> None:
        """Prepara pra abrir: caixinha pré-selecionada e GPU em
        destaque (é a opção recomendada; CPU é um clique/seta)."""
        self.dont_show = True
        self._selected = 0
        self._layout()

    def _layout(self) -> pygame.Rect:
        pw, ph = 680, 470
        card = pygame.Rect((SCREEN_WIDTH - pw) // 2,
                           (SCREEN_HEIGHT - ph) // 2, pw, ph)
        btn_w, btn_h, gap = 288, 96, 24
        btn_y = card.y + 266
        self._rects = {
            "gpu": pygame.Rect(card.x + 40, btn_y, btn_w, btn_h),
            "cpu": pygame.Rect(card.x + 40 + btn_w + gap, btn_y,
                               btn_w, btn_h),
            "checkbox": pygame.Rect(card.centerx - 190,
                                    btn_y + btn_h + 22, 380, 30),
        }
        return card

    def handle_event(
            self, event: pygame.event.Event
    ) -> Optional[Union[str, Tuple[str, bool]]]:
        """Devolve ("gpu"|"cpu", dont_show), "cancel" (ESC) ou None."""
        self._layout()
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                if self.audio:
                    self.audio.play("click2")
                return "cancel"
            if event.key in (pygame.K_LEFT, pygame.K_a,
                             pygame.K_RIGHT, pygame.K_d,
                             pygame.K_TAB):
                self._selected = 1 - self._selected
                if self.audio:
                    self.audio.play("tap")
                return None
            if event.key == pygame.K_g:
                if self.audio:
                    self.audio.play("click")
                return ("gpu", self.dont_show)
            if event.key == pygame.K_c:
                if self.audio:
                    self.audio.play("click")
                return ("cpu", self.dont_show)
            if event.key in (pygame.K_RETURN, pygame.K_SPACE):
                if self.audio:
                    self.audio.play("click")
                return (self._actions[self._selected], self.dont_show)
        elif event.type == pygame.MOUSEMOTION:
            for i, action in enumerate(self._actions):
                if self._rects[action].collidepoint(event.pos):
                    self._selected = i
                    break
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self._rects["checkbox"].collidepoint(event.pos):
                self.dont_show = not self.dont_show
                if self.audio:
                    self.audio.play("tap")
                return None
            for action in self._actions:
                if self._rects[action].collidepoint(event.pos):
                    if self.audio:
                        self.audio.play("click")
                    return (action, self.dont_show)
        return None

    def draw(self, surface: pygame.Surface) -> None:
        card = self._layout()
        overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT),
                                 pygame.SRCALPHA)
        overlay.fill((4, 6, 12, 165))
        surface.blit(overlay, (0, 0))
        draw_panel(surface, card, radius=16)
        title = fit_text(self.assets.font("body"), GPU_CHOICE_TITLE,
                         YELLOW, card.w - 48)
        surface.blit(title, (card.centerx - title.get_width() // 2,
                             card.y + 28))
        y = card.y + 82
        for line in wrap_text(self.assets.font("small"),
                              GPU_CHOICE_BODY, card.w - 88):
            surf = self.assets.font("small").render(
                line, True, (225, 235, 248))
            surface.blit(surf, (card.centerx - surf.get_width() // 2, y))
            y += 27
        mouse_down = pygame.mouse.get_pressed()[0]
        labels = {"gpu": (GPU_CHOICE_GPU, GPU_CHOICE_GPU_SUB),
                  "cpu": (GPU_CHOICE_CPU, GPU_CHOICE_CPU_SUB)}
        for i, action in enumerate(self._actions):
            rect = self._rects[action]
            hov = i == self._selected
            draw_button(
                surface, rect, "", self.assets.font("small"),
                bg=(30, 110, 60) if action == "gpu" else (55, 62, 84),
                border=(245, 200, 75) if hov else (110, 160, 230),
                hovered=hov, pressed=hov and mouse_down, radius=12)
            name, sub = labels[action]
            name_surf = self.assets.font("title_sm").render(
                name, True, (245, 248, 255))
            surface.blit(name_surf, name_surf.get_rect(
                center=(rect.centerx, rect.y + 34)))
            sub_surf = self.assets.font("small").render(
                sub, True, (200, 215, 238))
            surface.blit(sub_surf, sub_surf.get_rect(
                center=(rect.centerx, rect.y + 68)))
        # Caixinha "Não mostrar aviso novamente" (pré-selecionada).
        box = self._rects["checkbox"]
        check = pygame.Rect(box.x, box.y + 4, 22, 22)
        pygame.draw.rect(surface, (36, 42, 64), check, border_radius=5)
        pygame.draw.rect(surface, (245, 200, 75), check, 2,
                         border_radius=5)
        if self.dont_show:
            # Check desenhado na mão (a fonte não tem o glifo).
            pygame.draw.lines(
                surface, (120, 255, 160), False,
                [(check.x + 4, check.centery),
                 (check.centerx - 1, check.bottom - 5),
                 (check.right - 4, check.y + 4)], 3)
        label = self.assets.font("small").render(
            GPU_CHOICE_DONT_SHOW, True, (225, 235, 248))
        surface.blit(label, (check.right + 10,
                             box.y + (box.h - label.get_height()) // 2))
        hint = self.assets.font("tiny").render(
            "Setas + Enter, clique, ou ESC para voltar",
            True, (150, 165, 195))
        surface.blit(hint, (card.centerx - hint.get_width() // 2,
                            card.bottom - 30))
