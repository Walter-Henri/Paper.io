# Pra que serve este arquivo:
# As cinco telas da interface: menu principal, seleção de skin,
# pausa, game over e vitória. Também cuida dos eventos, das animações de UI e das transições.
# Regra de jogo, colisão, power-up e comportamento de entidade ficam fora.

from __future__ import annotations
import random
import math
from typing import Dict, Optional
import pygame

from src.config.game_config import (
    SCREEN_WIDTH, SCREEN_HEIGHT, WHITE, YELLOW, SKINS, GAME_VERSION,
)
from src.systems.sprite_manager import sprite_manager
from src.systems.powerups import draw_return_icon
from src.systems.theme_manager import theme_manager
from src.ui.ui_theme import fit_text, draw_panel, draw_button
from src.ui.credits import (
    credits_button_rect, credits_close_rect, credits_panel_rect,
    draw_credits_button, draw_credits_modal, pulse_active,
)
from src.ui.skin_editor import (
    CustomSkinEditor, CUSTOM_SKIN_PATH, CUSTOM_SKIN_FALLBACK,
    custom_skin_is_drawn, dominant_skin_colors,
)

# A ordem dos níveis mora num lugar só: src/core/brazil_maps.py (ordenada por área).
# O fallback antigo repetia a ordem de antes da correção (SP em 1º) e ia
# divergindo do GameSession sem ninguém ver — foi removido.
from src.core.brazil_maps import STATE_ORDER


def _draw_ui_button(surface: pygame.Surface, rect: pygame.Rect,
                        normal_key: str, hover_key: str,
                        hovered: bool,
                        tint: Optional[tuple[int, int, int]] = None) -> bool:
    """Desenha o botão com o sprite de verdade do UI Pack, quando ele existe."""
    key = hover_key if hovered else normal_key
    if not sprite_manager.is_real(key):
        return False
    if tint is not None:
        surf = sprite_manager.get_tinted(key, tint, rect.width, rect.height)
    else:
        surf = sprite_manager.get_scaled(key, rect.width, rect.height)
    surface.blit(surf, rect.topleft)
    return True


# Tela do menu principal
class MainMenu:
    def __init__(self, assets, audio=None):
        self.assets     = assets
        self.audio      = audio
        self.show_help  = False
        self._pulse     = 0.0
        self._particles = []
        for i in range(55):
            r = random.randint(3, 8)
            color = SKINS[i % len(SKINS)]["primary"]
            alpha = random.randint(35, 100)
            ps = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
            pygame.draw.circle(ps, (*color, alpha), (r, r), r)
            self._particles.append({
                "x": random.uniform(0, SCREEN_WIDTH),
                "y": random.uniform(0, SCREEN_HEIGHT),
                "vx": random.uniform(-18, 18),
                "vy": random.uniform(-18, 18),
                "surf": ps,
            })
        self._selected  = 0
        self._editor    = None
        # Desenhar Skin à esquerda do quadro de Créditos (placa
        # quadrada de 56 no canto, mesma base, folga de 16), com o
        # ícone de autosave logo acima do quadro — nenhum dos três
        # se sobrepõe, nem no pico do pulso inicial.
        self._draw_btn_rect = pygame.Rect(SCREEN_WIDTH - 270, SCREEN_HEIGHT - 56, 184, 38)
        # Créditos: o MainMenu nasce uma vez por sessão (main.py), então
        # guardar o início aqui faz o pulso de coração rodar só na
        # abertura do jogo e nunca voltar ao retornar de uma partida.
        self._credits_open = False
        self._session_start_ms = pygame.time.get_ticks()
        self._credits_btn_rect = credits_button_rect(SCREEN_WIDTH, SCREEN_HEIGHT)
        self._last_dt   = 0.016
        self._options   = ["Jogar", "Multijogador (LAN)", "Configurações", "Como Jogar", "Sair"]
        self.fullscreen = False
        # Modo GPU (efeitos na placa de vídeo): main.py mantém estes
        # três campos em sincronia com a camada de efeitos.
        self.gpu_enabled = False
        self.gpu_available = True
        self.gpu_unavailable_reason = ""
        self.show_settings = False
        self.show_interface_settings = False
        self._settings_btn_rects: Dict[str, pygame.Rect] = {}
        self._interface_btn_rects: Dict[str, pygame.Rect] = {}
        self._iface_selected = 0
        self._settings_selected = 0
        self.high_score = 0.0
        # Engrenagem/start só existem desenhados na arte do tema Arte;
        # fora dele os rects ficam vazios (antes o _start_rect inicial
        # (0,0,380,56) era zona de clique invisível no canto do Padrão,
        # e o rect da Arte sobrevivia sobre o botão Sair do Padrão).
        self._gear_rect = pygame.Rect(0, 0, 0, 0)
        self._start_rect = pygame.Rect(0, 0, 0, 0)
        self._btn_rects = []

        # Fundo + grade + textos fixos já prontos, guardados em cache
        self._bg_surf = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        self._bg_surf.fill((18, 20, 30))
        for i in range(10):
            sh = 18 + i * 2
            pygame.draw.rect(
                self._bg_surf, (sh, sh + 3, sh + 9),
                (0, i * (SCREEN_HEIGHT // 10), SCREEN_WIDTH, SCREEN_HEIGHT // 10 + 2),
            )
        for x in range(0, SCREEN_WIDTH, 44):
            pygame.draw.line(self._bg_surf, (28, 32, 46), (x, 0), (x, SCREEN_HEIGHT))
        for y in range(0, SCREEN_HEIGHT, 44):
            pygame.draw.line(self._bg_surf, (28, 32, 46), (0, y), (SCREEN_WIDTH, y))

        self._title_shadow = self.assets.font("title").render("PAPERWORLD", True, (20, 15, 5))
        self._sub_surf = self.assets.font("small").render(
            "Estados do Brasil  ·  Python  ·  Pygame  ·  27 mapas",
            True, (145, 158, 185),
        )
        self._ver_surf = self.assets.font("tiny").render(
            f"versão {GAME_VERSION}", True, (170, 190, 220),
        )
        self._hint_surf = self.assets.font("tiny").render(
            "Setas / WASD  ·  Enter para confirmar", True, (100, 110, 130),
        )
        self._btn_shadow = pygame.Surface((296, 64), pygame.SRCALPHA)
        pygame.draw.rect(self._btn_shadow, (0, 0, 0, 80), self._btn_shadow.get_rect(), border_radius=14)
        self._label_cache: Dict[tuple, pygame.Surface] = {}
        self._help_panel: Optional[pygame.Surface] = None

    def update(self, dt: float) -> None:
        self._last_dt = dt
        self._pulse += dt * 2.2
        for p in self._particles:
            p["x"] = (p["x"] + p["vx"] * dt) % SCREEN_WIDTH
            p["y"] = (p["y"] + p["vy"] * dt) % SCREEN_HEIGHT

    def _arte_mode(self) -> bool:
        # Mesma condição do draw: arte de fundo com engrenagem/start nela.
        return (theme_manager.show_bg
                and sprite_manager.is_real("bg.menu"))

    def _draw_skin_button(self, surface: pygame.Surface) -> None:
        hov_draw = self._draw_btn_rect.collidepoint(pygame.mouse.get_pos())
        draw_button(
            surface, self._draw_btn_rect, "Desenhar Skin",
            self.assets.font("small"),
            bg=(34, 68, 128), border=(245, 200, 75),
            hovered=hov_draw, pressed=hov_draw and pygame.mouse.get_pressed()[0], radius=8,
        )

    def _draw_record(self, surface: pygame.Surface, center_y: int) -> None:
        # Sempre visível, inclusive 0.0% sem salvamento: recorde é
        # porcentagem 0–100 (progresso/recorde.json), sem conversão.
        rec = self.assets.font("small").render(
            f"Recorde: {min(100.0, max(0.0, self.high_score)):.1f}%", True, YELLOW)
        surface.blit(rec, rec.get_rect(center=(SCREEN_WIDTH // 2, center_y)))

    def _credits_elapsed_ms(self, now_ms: Optional[int] = None) -> int:
        now = pygame.time.get_ticks() if now_ms is None else int(now_ms)
        return now - self._session_start_ms

    def credits_pulse_active(self, now_ms: Optional[int] = None) -> bool:
        """Pulso de coração do botão "?": só na abertura da sessão."""
        return pulse_active(self._credits_elapsed_ms(now_ms))

    def _draw_credits(self, surface: pygame.Surface) -> None:
        # Botão na face principal do menu; com o modal aberto, o
        # overlay cobre a tela (o botão fica atrás do escurecimento).
        self._credits_btn_rect = draw_credits_button(
            surface, self.assets, self._credits_elapsed_ms())
        if self._credits_open:
            draw_credits_modal(surface, self.assets)

    def handle_event(self, event: pygame.event.Event) -> str:
        if self._editor is not None:
            res = self._editor.handle_event(event)
            if res in ("saved", "close"):
                # Menu não tem seleção de skin: salvar só fecha o editor.
                # (Antes copiava o handler da seleção e morria com
                # AttributeError em _visible_skins, derrubando o jogo.)
                self._editor = None
            return ""
        if self._credits_open:
            # Modal de créditos: ESC, clique fora ou no X fecha; todo o
            # resto é engolido aqui — botões e atalhos de trás não vazam.
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self._credits_open = False
                if self.audio:
                    self.audio.play("click2")
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                panel = credits_panel_rect(SCREEN_WIDTH, SCREEN_HEIGHT)
                if (not panel.collidepoint(event.pos)
                        or credits_close_rect(panel).collidepoint(event.pos)):
                    self._credits_open = False
                    if self.audio:
                        self.audio.play("click2")
            return ""
        # Desenhar Skin e Créditos só clicam quando estão desenhados:
        # sem painel aberto (face principal do menu).
        if not (self.show_settings or self.show_interface_settings or self.show_help):
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if self._credits_btn_rect.collidepoint(event.pos):
                    self._credits_open = True
                    if self.audio:
                        self.audio.play("click")
                    return ""
                if self._draw_btn_rect.collidepoint(event.pos):
                    self._editor = CustomSkinEditor(self.assets, self.audio)
                    if self.audio:
                        self.audio.play("click")
                    return ""
        if self.show_interface_settings:
            from src.systems.theme_manager import INTERFACE_THEMES
            n_iface = len(INTERFACE_THEMES) + 1  # temas + Voltar
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self.show_interface_settings = False
                self.show_settings = True
                if self.audio:
                    self.audio.play("click2")
                return ""
            if event.type == pygame.KEYDOWN and event.key in (pygame.K_UP, pygame.K_w):
                self._iface_selected = (self._iface_selected - 1) % n_iface
                if self.audio:
                    self.audio.play("tap")
                return ""
            if event.type == pygame.KEYDOWN and event.key in (pygame.K_DOWN, pygame.K_s):
                self._iface_selected = (self._iface_selected + 1) % n_iface
                if self.audio:
                    self.audio.play("tap")
                return ""
            if event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_SPACE):
                if self._iface_selected >= len(INTERFACE_THEMES):
                    self.show_interface_settings = False
                    self.show_settings = True
                    if self.audio:
                        self.audio.play("click2")
                    return ""
                theme_manager.set_interface_theme(list(INTERFACE_THEMES)[self._iface_selected])
                if self.audio:
                    self.audio.play("click")
                return ""
            if event.type == pygame.MOUSEMOTION:
                # Mouse move o mesmo destaque do teclado: nunca dois acesos.
                for i, action in enumerate(list(INTERFACE_THEMES) + ["back"]):
                    rect = self._interface_btn_rects.get(action)
                    if rect is not None and rect.collidepoint(event.pos):
                        self._iface_selected = i
                        break
                return ""
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                for action, rect in self._interface_btn_rects.items():
                    if rect.collidepoint(event.pos):
                        if action in INTERFACE_THEMES:
                            theme_manager.set_interface_theme(action)
                            if self.audio:
                                self.audio.play("click")
                            return ""
                        if action == "back":
                            self.show_interface_settings = False
                            self.show_settings = True
                            if self.audio:
                                self.audio.play("click2")
                            return ""
            return ""
        if self.show_settings:
            actions = ["interface", "toggle_bg", "fullscreen", "gpu", "help", "back"]
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self.show_settings = False
                if self.audio:
                    self.audio.play("click2")
                return ""
            if event.type == pygame.KEYDOWN and event.key in (pygame.K_UP, pygame.K_w):
                self._settings_selected = (self._settings_selected - 1) % len(actions)
                if self.audio:
                    self.audio.play("tap")
                return ""
            if event.type == pygame.KEYDOWN and event.key in (pygame.K_DOWN, pygame.K_s):
                self._settings_selected = (self._settings_selected + 1) % len(actions)
                if self.audio:
                    self.audio.play("tap")
                return ""
            if event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_SPACE):
                return self._activate_setting(actions[self._settings_selected])
            if event.type == pygame.MOUSEMOTION:
                for i, action in enumerate(actions):
                    rect = self._settings_btn_rects.get(action)
                    if rect is not None and rect.collidepoint(event.pos):
                        self._settings_selected = i
                        break
                return ""
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                for action, rect in self._settings_btn_rects.items():
                    if rect.collidepoint(event.pos):
                        return self._activate_setting(action)
            return ""
        if self.show_help:
            if event.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
                self.show_help = False
                if self.audio:
                    self.audio.play("click2")
            return ""
        if event.type == pygame.KEYDOWN:
            if self._arte_mode():
                # Na Arte não há lista de botões desenhada: seta não tem
                # feedback nenhum, então não mexe em seleção invisível;
                # Enter/Espaço é o botão de jogar da arte.
                if event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    return "play"
            elif event.key in (pygame.K_UP, pygame.K_w):
                self._selected = (self._selected - 1) % len(self._options)
                if self.audio:
                    self.audio.play("tap")
            elif event.key in (pygame.K_DOWN, pygame.K_s):
                self._selected = (self._selected + 1) % len(self._options)
                if self.audio:
                    self.audio.play("tap")
            elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                return self._activate(self._selected)
        if event.type == pygame.MOUSEMOTION:
            for i, r in enumerate(self._btn_rects):
                if r.collidepoint(event.pos):
                    if self._selected != i and self.audio:
                        self.audio.play("tap2")
                    self._selected = i
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self._arte_mode() and self._gear_rect.collidepoint(event.pos):
                self.show_settings = True
                if self.audio:
                    self.audio.play("click")
                return ""
            if self._arte_mode() and self._start_rect.collidepoint(event.pos):
                return "play"
            for i, r in enumerate(self._btn_rects):
                if r.collidepoint(event.pos):
                    return self._activate(i)
        return ""

    def _activate_setting(self, action: str) -> str:
        if action == "interface":
            self.show_settings = False
            self.show_interface_settings = True
            from src.systems.theme_manager import INTERFACE_THEMES
            _keys = list(INTERFACE_THEMES)
            self._iface_selected = _keys.index(theme_manager.interface_theme) \
                if theme_manager.interface_theme in _keys else 0
            if self.audio:
                self.audio.play("click")
        elif action == "toggle_bg":
            theme_manager.toggle_bg()
            if self.audio:
                self.audio.play("click")
        elif action == "fullscreen":
            if self.audio:
                self.audio.play("click")
            return "fullscreen"
        elif action == "gpu":
            # Mesmo "Indisponível" o clique tenta de novo: a falha
            # pode ter sido transitória (driver/perfil) e travar a
            # opção pela sessão inteira era o bug. O main chama
            # enable() de novo e o motivo é atualizado na tela.
            if self.audio:
                self.audio.play("click" if self.gpu_available
                                else "click2")
            return "toggle_gpu"
        elif action == "help":
            self.show_settings = False
            self.show_help = True
            if self.audio:
                self.audio.play("click")
        elif action == "back":
            self.show_settings = False
            if self.audio:
                self.audio.play("click2")
        return ""

    def _activate(self, index: int) -> str:
        opt = self._options[index]
        if opt == "Jogar":         return "play"
        if opt == "Multijogador (LAN)": return "multiplayer"
        if opt == "Sair":          return "quit"
        if opt == "Tela Cheia":    return "fullscreen"
        if opt == "Configurações":
            if self.audio:
                self.audio.play("click")
            self.show_settings = True
            return ""
        if opt == "Como Jogar":
            if self.audio:
                self.audio.play("click")
            self.show_help = True
        return ""

    def draw(self, surface: pygame.Surface) -> None:
        sw, sh = surface.get_size()
        if theme_manager.show_bg and sprite_manager.is_real("bg.menu"):
            # Tema Arte (GIF): a mesma arte em GIF animado; se o GIF sumir,
            # volta pro JPG parado (bg.menu) sem quebrar nada.
            menu_bg_key = "bg.menu_gif" if (
                theme_manager.interface_theme == "arte_gif"
                and sprite_manager.is_real("bg.menu_gif")
            ) else "bg.menu"
            surface.blit(sprite_manager.get_animated(menu_bg_key, sw, sh, self._last_dt), (0, 0))
            self._gear_rect = pygame.Rect(int(sw * 0.015), int(sh * 0.025), 54, 54)
            self._start_rect = pygame.Rect(sw // 2 - 200, int(sh * 0.84), 400, 62)
            if self.show_interface_settings:
                self._draw_interface_settings(surface)
            elif self.show_settings:
                self._draw_settings(surface)
            elif self.show_help:
                self._draw_help(surface)
            else:
                # Botão visível também na Arte (antes clicava invisível)
                # e recorde legível sobre a arte, com fundo.
                rec = self.assets.font("small").render(
                    f"Recorde: {min(100.0, max(0.0, self.high_score)):.1f}%", True, YELLOW)
                pill = pygame.Rect(14, SCREEN_HEIGHT - 56,
                                   rec.get_width() + 24, 38)
                pygame.draw.rect(surface, (15, 20, 32), pill, border_radius=8)
                pygame.draw.rect(surface, (245, 200, 75), pill, 1, border_radius=8)
                surface.blit(rec, rec.get_rect(center=pill.center))
                self._draw_skin_button(surface)
                self._draw_credits(surface)
            self._btn_rects = []
            if self._editor is not None:
                self._editor.draw(surface)  # editor sempre por cima de tudo
            return
        else:
            surface.blit(self._bg_surf, (0, 0))
        # Fora da Arte, engrenagem/start não existem: rect vazio, sem clique fantasma.
        self._gear_rect = pygame.Rect(0, 0, 0, 0)
        self._start_rect = pygame.Rect(0, 0, 0, 0)
        for p in self._particles:
            surface.blit(p["surf"], (int(p["x"]), int(p["y"])))
        if self.show_interface_settings:
            self._draw_interface_settings(surface)
            self._btn_rects = []
            if self._editor is not None:
                self._editor.draw(surface)
            return
        if self.show_settings:
            self._draw_settings(surface)
            self._btn_rects = []
            if self._editor is not None:
                self._editor.draw(surface)
            return
        if self.show_help:
            self._draw_help(surface)
            self._btn_rects = []
            if self._editor is not None:
                self._editor.draw(surface)
            return
        t  = math.sin(self._pulse) * 0.5 + 0.5
        tc = (int(60 + 180 * t), int(130 + 80 * (1 - t)), int(220 + 35 * t))
        title = self.assets.font("title").render("PAPERWORLD", True, tc)
        tr = title.get_rect(center=(SCREEN_WIDTH // 2, 148))
        surface.blit(self._title_shadow, (tr.x + 3, tr.y + 3))
        surface.blit(title, tr)
        surface.blit(self._sub_surf, self._sub_surf.get_rect(center=(SCREEN_WIDTH // 2, 200)))
        surface.blit(self._ver_surf, self._ver_surf.get_rect(center=(SCREEN_WIDTH // 2, 228)))
        self._draw_record(surface, 258)
        self._btn_rects = []
        btn_styles = {
            "Jogar":         ("ui.btn_green",  "ui.btn_green_hover",  None,            (30, 150, 70),  (50, 200, 100)),
            # Bug escondido que o Tema Padrão expôs: "Multijogador (LAN)"
            # estava em _options, mas faltava aqui — o caminho com sprite de bg
            # voltava antes do loop, então o KeyError nunca aparecia.
            "Multijogador (LAN)": ("ui.btn_yellow", "ui.btn_yellow_hover", (140, 200, 255), (40, 90, 140),  (70, 140, 200)),
            "Configurações": ("ui.btn_yellow", "ui.btn_yellow_hover", (140, 200, 255), (40, 90, 140),  (70, 140, 200)),
            "Tela Cheia":    ("ui.btn_yellow", "ui.btn_yellow_hover", (140, 200, 255), (40, 90, 140),  (70, 140, 200)),
            "Como Jogar":    ("ui.btn_yellow", "ui.btn_yellow_hover", None,            (50, 90, 160),  (80, 130, 210)),
            "Sair":          ("ui.btn_yellow", "ui.btn_yellow_hover", (255, 130, 130), (150, 40, 40),  (200, 60, 60)),
        }
        for i, opt in enumerate(self._options):
            cy  = 318 + i * 80
            box = pygame.Rect(0, 0, 290, 58)
            box.center = (SCREEN_WIDTH // 2, cy)
            self._btn_rects.append(box)
            hov = i == self._selected  # um destaque só (mouse move a seleção)
            nkey, hkey, tint, norm, hi = btn_styles[opt]
            surface.blit(self._btn_shadow, (box.x - 3, box.y - 3))
            if not _draw_ui_button(surface, box, nkey, hkey, hov, tint=tint):
                bg_col = hi if hov else norm
                bd_col = tuple(min(255, c + 70) for c in bg_col)
                pygame.draw.rect(surface, bg_col, box, border_radius=12)
                pygame.draw.rect(surface, bd_col, box, 3 if hov else 2, border_radius=12)

            label = ("Tela Cheia: ON" if self.fullscreen else "Tela Cheia: OFF") if opt == "Tela Cheia" else opt
            col = YELLOW if hov else WHITE
            lkey = (label, col, box.width)
            lbl = self._label_cache.get(lkey)
            if lbl is None:
                # O fit_text encolhe o texto pra caber no botão (antes era render
                # direto e "MULTIJOGADOR (LAN)"/"CONFIGURAÇÕES" vazavam pra fora).
                lbl = fit_text(self.assets.font("body"), label, col, box.width - 24)
                self._label_cache[lkey] = lbl
            # Sombrinha no texto pra dar pra ler em cima de sprite claro
            skey = (label, (15, 20, 30), box.width)
            slbl = self._label_cache.get(skey)
            if slbl is None:
                slbl = fit_text(self.assets.font("body"), label, (15, 20, 30), box.width - 24)
                self._label_cache[skey] = slbl
            lr = lbl.get_rect(center=(box.centerx, box.centery - 2))
            surface.blit(slbl, (lr.x + 1, lr.y + 2))
            surface.blit(lbl, lr)
        surface.blit(self._hint_surf, self._hint_surf.get_rect(midleft=(14, SCREEN_HEIGHT - 24)))
        self._draw_skin_button(surface)
        self._draw_credits(surface)
        if self._editor is not None:
            self._editor.draw(surface)

    def _draw_interface_settings(self, surface: pygame.Surface) -> None:
        """Tela pra escolher o tema de interface (quatro temas, sem depender de
        sprite que não existe: só painel/botão desenhado pelo Pygame)."""
        from src.systems.theme_manager import INTERFACE_THEMES
        sw, sh = surface.get_size()
        pw = min(480, max(320, sw - 48))
        ph = min(460, max(320, sh - 48))
        px = (sw - pw) // 2
        py = (sh - ph) // 2
        card = pygame.Rect(px, py, pw, ph)
        draw_panel(surface, card, radius=16)
        title = fit_text(self.assets.font("title"), "INTERFACE", WHITE, pw - 40)
        surface.blit(title, (card.centerx - title.get_width() // 2, card.y + 20))
        sub = fit_text(self.assets.font("small"), "Escolha o tema visual do jogo", YELLOW, pw - 40)
        surface.blit(sub, (card.centerx - sub.get_width() // 2, card.y + 88))
        btn_w = pw - 64
        btn_h = 56  # bem compacto: os 3 temas + Voltar têm que caber no painel de 460 px
        start_y = card.y + 128
        gap = 10
        keys = list(INTERFACE_THEMES)
        self._interface_btn_rects = {
            key: pygame.Rect(card.x + 32, start_y + i * (btn_h + gap), btn_w, btn_h)
            for i, key in enumerate(keys)
        }
        self._interface_btn_rects["back"] = pygame.Rect(
            card.x + 32, start_y + len(keys) * (btn_h + gap) + 10, btn_w, 44)
        descs = {
            "padrao": "Renderização limpa, sem sprites de background.",
            "atual": "Arte do mapa do Brasil em papel (imagem estática).",
            "arte_gif": "Arte do mapa do Brasil em papel, animada (GIF).",
        }
        mouse_down = pygame.mouse.get_pressed()[0]
        font_s = self.assets.font("small")
        font_t = self.assets.font("tiny")
        for i, key in enumerate(keys):
            rect = self._interface_btn_rects[key]
            active = theme_manager.interface_theme == key
            hov = self._iface_selected == i  # um destaque só
            draw_button(surface, rect, INTERFACE_THEMES[key], font_s,
                        bg=(34, 68, 128) if not active else (30, 110, 60),
                        border=(245, 200, 75) if active else (110, 160, 230),
                        hovered=hov, pressed=hov and mouse_down, radius=10,
                        text_pad_left=42)  # guarda o espaço do círculo de rádio na esquerda
            # rádio: quem está selecionado ganha o círculo verde cheio
            rx, ry = rect.x + 24, rect.y + 20
            if active:
                pygame.draw.circle(surface, (90, 235, 130), (rx, ry), 8)
                pygame.draw.circle(surface, WHITE, (rx, ry), 3)
            else:
                pygame.draw.circle(surface, (140, 155, 185), (rx, ry), 8, 2)
            d = fit_text(font_t, descs[key], (200, 210, 230), rect.w - 60)
            surface.blit(d, (rect.x + 42, rect.y + 38))
        back = self._interface_btn_rects["back"]
        back_hov = self._iface_selected == len(keys)
        draw_button(surface, back, "Voltar", font_s, bg=(55, 62, 84), border=(150, 165, 200),
                    hovered=back_hov, pressed=back_hov and mouse_down, radius=10)

    def _draw_settings(self, surface: pygame.Surface) -> None:
        sw, sh = surface.get_size()
        pw = min(480, max(300, sw - 48))
        ph = min(530, max(300, sh - 48))
        px = (sw - pw) // 2
        py = (sh - ph) // 2
        card = pygame.Rect(px, py, pw, ph)
        draw_panel(surface, card, radius=16)

        title = fit_text(self.assets.font("title"), "CONFIGURAÇÕES", WHITE, pw - 40)
        surface.blit(title, (card.centerx - title.get_width() // 2, card.y + 20))

        sub = fit_text(
            self.assets.font("small"),
            f"Tema de interface: {theme_manager.label()}",
            YELLOW,
            pw - 40,
        )
        surface.blit(sub, (card.centerx - sub.get_width() // 2, card.y + 88))

        btn_w = pw - 64
        btn_h = 44
        start_y = card.y + 122
        gap = 10
        self._settings_btn_rects = {
            "interface":  pygame.Rect(card.x + 32, start_y, btn_w, btn_h),
            "toggle_bg":  pygame.Rect(card.x + 32, start_y + (btn_h + gap), btn_w, btn_h),
            "fullscreen": pygame.Rect(card.x + 32, start_y + 2 * (btn_h + gap), btn_w, btn_h),
            "gpu":        pygame.Rect(card.x + 32, start_y + 3 * (btn_h + gap), btn_w, btn_h),
            "help":       pygame.Rect(card.x + 32, start_y + 4 * (btn_h + gap), btn_w, btn_h),
            "back":       pygame.Rect(card.x + 32, start_y + 5 * (btn_h + gap), btn_w, btn_h),
        }

        mouse_down = pygame.mouse.get_pressed()[0]
        font_s = self.assets.font("small")

        bg_txt = "Background: Ativado" if theme_manager.show_bg else "Background: Desativado"
        fs_txt = "Tela Cheia: Ativada" if self.fullscreen else "Tela Cheia: Desativada"
        if not self.gpu_available:
            gpu_txt = "Efeitos na GPU (placa de vídeo): Indisponível"
        elif self.gpu_enabled:
            gpu_txt = "Efeitos na GPU (placa de vídeo): Ativado"
        else:
            gpu_txt = "Efeitos na GPU (placa de vídeo): Desativado"
        items = [
            ("interface",  "Configurações de Interface", (34, 68, 128), (245, 200, 75), None),
            ("toggle_bg",  bg_txt,       (34, 68, 128), (245, 200, 75), theme_manager.show_bg),
            ("fullscreen", fs_txt,       (34, 68, 128), (245, 200, 75), self.fullscreen),
            ("gpu",        gpu_txt,      (34, 68, 128) if self.gpu_available else (45, 50, 66),
             (245, 200, 75) if self.gpu_available else (100, 110, 135),
             self.gpu_enabled if self.gpu_available else None),
            ("help",       "Como Jogar", (34, 68, 128), (245, 200, 75), None),
            ("back",       "Voltar",     (55, 62, 84),  (150, 165, 200), None),
        ]
        for idx, (key, text, bg, border, active) in enumerate(items):
            rect = self._settings_btn_rects[key]
            hov = idx == self._settings_selected  # um destaque só
            pressed = hov and mouse_down
            draw_button(
                surface, rect, text, font_s,
                bg=bg, border=border, hovered=hov, pressed=pressed, radius=10,
                # guarda o espaço do círculo de rádio (o texto longo
                # da opção GPU encavalava nele)
                text_pad_left=36 if active is not None else 0,
            )
            if active is not None:
                rx = rect.x + 22
                ry = rect.centery + (1 if pressed else 0)
                if active:
                    pygame.draw.circle(surface, (90, 235, 130), (rx, ry), 7)
                    pygame.draw.circle(surface, WHITE, (rx, ry), 3)
                else:
                    pygame.draw.circle(surface, (140, 155, 185), (rx, ry), 7, 2)
        # Rodapé do painel: o que a opção GPU faz (ou por que não dá).
        if not self.gpu_available:
            # O motivo exato, não um genérico: é ele que diz se
            # faltou instalar o moderngl ou se o driver recusou.
            reason = (self.gpu_unavailable_reason or "").strip()
            note = (f"Indisponível: {reason} — clique para tentar "
                    f"de novo." if reason else
                    "GPU indisponível neste computador; o jogo "
                    "segue normal. Clique para tentar de novo.")
        elif self.gpu_enabled:
            note = "Efeitos aprimorados desenhados na placa de vídeo."
        else:
            note = "Ligue para partículas e combos mais bonitos (GPU)."
        # Quebra em linhas legíveis: espremer o motivo inteiro numa
        # linha só (fit_text) deixava a fonte minúscula e ilegível —
        # justamente o texto que o jogador precisa ler.
        note_font = self.assets.font("tiny")
        lines, current = [], ""
        for word in note.split():
            trial = f"{current} {word}".strip()
            if note_font.size(trial)[0] <= pw - 56 or not current:
                current = trial
            else:
                lines.append(current)
                current = word
        if current:
            lines.append(current)
        line_h = note_font.get_height() + 2
        note_y = card.bottom - 18 - line_h * len(lines)
        for line in lines[:4]:
            note_surf = fit_text(note_font, line,
                                 (170, 190, 220), pw - 56)
            surface.blit(note_surf,
                         (card.centerx - note_surf.get_width() // 2,
                          note_y))
            note_y += line_h
    def _draw_help(self, surface: pygame.Surface) -> None:
        sw, sh = surface.get_size()
        pw = min(740, max(320, sw - 48))
        ph = min(664, max(320, sh - 48))
        px = sw // 2 - pw // 2
        py = sh // 2 - ph // 2
        if self._help_panel is None or self._help_panel.get_size() != (pw, ph):
            panel = pygame.Surface((pw, ph), pygame.SRCALPHA)
            pygame.draw.rect(panel, (14, 18, 30, 244), (0, 0, pw, ph), border_radius=14)
            pygame.draw.rect(panel, (75, 135, 215), (0, 0, pw, ph), 2, border_radius=14)
            lines = [
                ("COMO JOGAR", True, YELLOW, None),
                ("Mova com Setas ou WASD  ·  Saia da base para traçar trilha", False, WHITE, None),
                ("Volte à sua área ou feche o loop para conquistar território", False, WHITE, None),
                ("Corte trilhas inimigas ou engula rivais na nova área fechada", False, WHITE, None),
                ("NÃO deixe ninguém cortar SUA trilha (você tem 4 vidas)", False, (255, 120, 80), None),
                ("", False, WHITE, None),
                ("VITÓRIA E DERROTA", True, (120, 235, 150), None),
                ("Vitória: conquiste >= 99,5% do estado OU elimine todos os bots", False, (180, 255, 190), None),
                ("Derrota: perca as 4 vidas ou fique sem espaço para renascer", False, (255, 150, 140), None),
                ("Progresso: veja % no topo, Ranking (#1) e Minimapa", False, (160, 195, 235), None),
                ("", False, WHITE, None),
                ("POWER-UPS COLETÁVEIS", True, (200, 200, 255), None),
                ("EXPANSÃO — dobra tamanho e alcance de corte por 4s", False, (255, 165, 0), "powerup.size_up"),
                ("TURBO — dobra velocidade por 3s", False, (0, 220, 255), "powerup.speed"),
                ("BOMBA — explosão de tinta ao redor", False, (255, 80, 80), "powerup.bomb"),
                ("ESCUDO — imunidade contra trilhas por 3s", False, (100, 255, 100), "powerup.shield"),
                ("VISÃO — zoom afastado do mapa por 5s", False, (200, 150, 255), "powerup.eagle"),
                ("ÍMÃ — atrai itens e facilita fechar trilhas por 5s", False, (255, 110, 220), "powerup.magnet"),
                ("RETORNO — raro: fica guardado, Espaço volta fechando o rastro", False, (255, 200, 40), "powerup.return"),
                ("", False, WHITE, None),
                ("COMBOS: itens que combinam ativam efeito extra + banner", True, (255, 220, 120), None),
                ("Expansão+Bomba=Colossal · Turbo+barreira=6x · Ímã+Expansão=480px", False, (230, 225, 200), None),
                ("Turbo+Ímã=Vórtice · Escudo+Retorno=onda · Bomba+Ímã=Implosão", False, (230, 225, 200), None),
                ("Visão+Turbo=zoom 0,55 · Escudo+Turbo=Aríete (atravessa escudo)", False, (230, 225, 200), None),
                ("", False, WHITE, None),
                ("EFEITOS NA GPU (PLACA DE VÍDEO)", True, (140, 220, 255), None),
                ("No início da partida solo, escolha GPU (efeitos aprimorados,", False, (200, 225, 245), None),
                ("trabalho dividido com o processador) ou CPU (efeitos clássicos).", False, (200, 225, 245), None),
                ("No multiplayer o padrão é CPU; troque no botão do lobby.", False, (200, 225, 245), None),
                ("Sem placa de vídeo compatível, o jogo segue exatamente igual.", False, (200, 225, 245), None),
                ("", False, WHITE, None),
                ("Clique ou pressione qualquer tecla para voltar", False, (140, 140, 160), None),
            ]
            y = 26
            for text, big, color, icon_key in lines:
                if not text:
                    y += 10
                    continue
                font = self.assets.font("body") if big else self.assets.font("small")
                max_w = pw - (88 if icon_key else 48)
                surf = fit_text(font, text, color, max_w)
                rect = surf.get_rect(center=(pw // 2 + (12 if icon_key else 0), y))
                if icon_key == "powerup.return":
                    # Retorno não tem sprite: o ícone é o desenho
                    # exato do item no mundo, só em escala menor
                    draw_return_icon(panel, rect.x - 16, rect.centery, 10)
                elif icon_key and sprite_manager.is_real(icon_key):
                    icon = sprite_manager.get_scaled(icon_key, 20, 20)
                    panel.blit(icon, (rect.x - 26, rect.centery - 10))
                panel.blit(surf, rect)
                y += 32 if big else 23
            self._help_panel = panel
        surface.blit(self._help_panel, (px, py))


# Tela de seleção de skin
class SkinSelect:
    def __init__(self, assets, audio=None):
        self.assets         = assets
        self.audio          = audio
        self.selected       = 0
        self._editor        = None
        self._draw_btn_rect = pygame.Rect(SCREEN_WIDTH - 210, SCREEN_HEIGHT - 56, 184, 38)
        self.level          = 1
        self.max_level      = len(STATE_ORDER)
        self._card_rects    = []
        self._lvl_prev_rect: Optional[pygame.Rect] = None
        self._lvl_next_rect: Optional[pygame.Rect] = None
        self._play_rect: Optional[pygame.Rect]     = None
        self._back_rect: Optional[pygame.Rect]     = None
        self._pulse         = 0.0
        # desenho personalizado do card, em cache por (mtime, tamanho, diâmetro)
        self._custom_card_cache: dict = {}

        self._bg_surf = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        self._bg_surf.fill((14, 16, 26))
        for x in range(0, SCREEN_WIDTH, 44):
            pygame.draw.line(self._bg_surf, (22, 25, 36), (x, 0), (x, SCREEN_HEIGHT))
        for y in range(0, SCREEN_HEIGHT, 44):
            pygame.draw.line(self._bg_surf, (22, 25, 36), (0, y), (SCREEN_WIDTH, y))

        self._title_surf = self.assets.font("title_sm").render("Escolha seu Personagem", True, YELLOW)
        self._hint_surf = self.assets.font("tiny").render(
            "Setas: personagem  ·  D / E: nível  ·  Enter: jogar  ·  ESC: voltar",
            True, (110, 115, 140),
        )
        # check desenhado na mão: a fonte não tem o glifo ✔ (vira caixinha)
        badge_txt = self.assets.font("tiny").render("SELECIONADO", True, (100, 255, 120))
        self._badge_surf = pygame.Surface(
            (14 + badge_txt.get_width(), badge_txt.get_height()), pygame.SRCALPHA
        )
        badge_cy = self._badge_surf.get_height() // 2
        pygame.draw.lines(
            self._badge_surf, (100, 255, 120), False,
            [(1, badge_cy), (5, badge_cy + 4), (11, badge_cy - 5)], 2,
        )
        self._badge_surf.blit(badge_txt, (14, 0))
        self._card_shadow = pygame.Surface((144, 166), pygame.SRCALPHA)
        pygame.draw.rect(self._card_shadow, (0, 0, 0, 90), self._card_shadow.get_rect(), border_radius=14)
        self._glow_layers = [
            pygame.Surface((136 + w * 4, 158 + w * 4), pygame.SRCALPHA)
            for w in range(4, 0, -1)
        ]
        self._name_cache = {
            (i, sel): self.assets.font("small").render(
                skin["name"], True, YELLOW if sel else WHITE
            )
            for i, skin in enumerate(SKINS)
            for sel in (False, True)
        }

    def update(self, dt: float) -> None:
        self._pulse += dt * 2.4

    def _change_level(self, delta: int) -> None:
        self.level += delta
        if self.level < 1:
            self.level = self.max_level
        elif self.level > self.max_level:
            self.level = 1
        if self.audio:
            self.audio.play("tap")

    def _selected_state_name(self) -> str:
        if not STATE_ORDER:
            return ""
        return STATE_ORDER[(self.level - 1) % len(STATE_ORDER)]

    def _custom_skin_drawn(self) -> bool:
        return custom_skin_is_drawn(CUSTOM_SKIN_PATH)

    def _selected_is_custom(self) -> bool:
        skins = self._visible_skins()
        return 0 <= self.selected < len(skins) and bool(skins[self.selected].get("custom"))

    def _open_editor(self, *, warn_if_undrawn: bool = False) -> None:
        self._editor = CustomSkinEditor(self.assets, self.audio)
        if warn_if_undrawn:
            self._editor.show_warning()
        if self.audio:
            self.audio.play("click")

    def _action_or_editor(self, action: str) -> str:
        # Personalizada em branco não entra em partida: vai direto pro
        # editor, com o aviso aparecendo por cima, em vez de confirmar a seleção.
        if self._selected_is_custom() and not self._custom_skin_drawn():
            self._open_editor(warn_if_undrawn=True)
            return ""
        return action

    def handle_event(self, event: pygame.event.Event) -> str:
        if self._editor is not None:
            res = self._editor.handle_event(event)
            if res == "saved":
                self._editor = None
                self.selected = len(self._visible_skins()) - 1
            elif res == "close":
                self._editor = None
            return ""
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self._draw_btn_rect.collidepoint(event.pos):
                self._open_editor()
                return ""
        n_skins = max(1, len(self._visible_skins()))
        if event.type == pygame.KEYDOWN:
            moved = False
            if event.key == pygame.K_LEFT:  self.selected = (self.selected - 1) % n_skins; moved = True
            if event.key == pygame.K_RIGHT: self.selected = (self.selected + 1) % n_skins; moved = True
            if event.key == pygame.K_UP:    self.selected = (self.selected - 5) % n_skins; moved = True
            if event.key == pygame.K_DOWN:  self.selected = (self.selected + 5) % n_skins; moved = True
            if moved and self.audio:
                self.audio.play("switch")
            if event.key == pygame.K_d:
                self._change_level(-1)
            elif event.key == pygame.K_e:
                self._change_level(1)
            if event.key in (pygame.K_RETURN, pygame.K_SPACE): return self._action_or_editor("confirm")
            if event.key == pygame.K_ESCAPE: return "back"

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self._lvl_prev_rect and self._lvl_prev_rect.collidepoint(event.pos):
                self._change_level(-1)
                return ""
            if self._lvl_next_rect and self._lvl_next_rect.collidepoint(event.pos):
                self._change_level(1)
                return ""
            if self._play_rect and self._play_rect.collidepoint(event.pos):
                return self._action_or_editor("confirm")
            if getattr(self, "_lan_rect", None) and self._lan_rect.collidepoint(event.pos):
                return self._action_or_editor("multiplayer")
            if self._back_rect and self._back_rect.collidepoint(event.pos):
                return "back"
            skins = self._visible_skins()
            for i, r in enumerate(self._card_rects):
                if r.collidepoint(event.pos):
                    was_selected = self.selected == i
                    self.selected = i
                    if i < len(skins) and skins[i].get("custom") and not self._custom_skin_drawn():
                        self._open_editor(warn_if_undrawn=True)
                        return ""
                    if was_selected:
                        return self._action_or_editor("confirm")
                    if self.audio:
                        self.audio.play("switch")
                    return ""

        if event.type == pygame.MOUSEMOTION:
            for i, r in enumerate(self._card_rects):
                if r.collidepoint(event.pos):
                    if self.selected != i and self.audio:
                        self.audio.play("tap2")
                    self.selected = i
                    break
        return ""

    def _visible_skins(self) -> list[dict]:
        """Monta a lista que aparece na tela, com a Personalizada sempre por último.

        As cores da Personalizada são as dominantes reais do desenho
        (dominant_skin_colors): primária é a mais frequente e
        secundária a segunda — rastro e território herdam essas cores
        em partida. Lido do arquivo a cada chamada, então redesenhar
        e jogar de novo já usa a cor nova, sem reiniciar o jogo.
        """
        base = list(SKINS)
        prim = CUSTOM_SKIN_FALLBACK
        sec = tuple(max(0, c - 50) for c in prim)
        if CUSTOM_SKIN_PATH.is_file():
            try:
                colors = dominant_skin_colors(
                    pygame.image.load(str(CUSTOM_SKIN_PATH)))
            except pygame.error:
                colors = None
            if colors is not None:
                prim, sec = colors
        base.append({
            "id": 99,
            "name": "Personalizada",
            "primary": prim,
            "secondary": sec,
            "accent": (245, 200, 75),
            "custom": True,
        })
        return base

    def _custom_card_surf(self, diam: int) -> Optional[pygame.Surface]:
        """Desenho personalizado recortado em círculo pro card PERSONALIZADA.

        Mesma receita da cabeça em partida (escala + máscara circular
        BLEND_RGBA_MIN), com vizinho mais próximo pra não borrar o pixel
        art 16x16 e um anel dourado pra leitura sobre o fundo do card.
        Sem desenho (ausente/vazio/transparente/quebrado) devolve None e
        o card mantém o ícone genérico de sempre. Cache por
        (mtime, tamanho, diâmetro): voltar do editor depois de salvar ou
        limpar reflete na hora, sem reler o PNG a cada frame.
        """
        try:
            st = CUSTOM_SKIN_PATH.stat()
        except OSError:
            return None
        key = (st.st_mtime_ns, st.st_size, diam)
        if key in self._custom_card_cache:
            return self._custom_card_cache[key]
        surf: Optional[pygame.Surface] = None
        try:
            img = pygame.image.load(str(CUSTOM_SKIN_PATH))
        except (OSError, pygame.error):
            img = None
        if img is not None and any(
            img.get_at((x, y)).a > 0
            for y in range(img.get_height())
            for x in range(img.get_width())
        ):
            scaled = pygame.transform.scale(img, (diam, diam))
            circ = pygame.Surface((diam, diam), pygame.SRCALPHA)
            pygame.draw.circle(circ, (255, 255, 255, 255),
                               (diam // 2, diam // 2), diam // 2)
            surf = scaled.copy()
            surf.blit(circ, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
            pygame.draw.circle(surf, (245, 200, 75),
                               (diam // 2, diam // 2), diam // 2 - 1, 2)
        if len(self._custom_card_cache) >= 8:
            self._custom_card_cache.clear()
        self._custom_card_cache[key] = surf
        return surf

    def get_skin(self) -> dict:
        skins = self._visible_skins()
        idx = min(self.selected, len(skins) - 1)
        return skins[idx]

    def _draw_arrow_btn(self, surface: pygame.Surface, rect: pygame.Rect,
                        direction: int, hovered: bool, pressed: bool) -> None:
        """Botão de seta desenhado com triângulo (nada de caractere Unicode)."""
        draw_button(
            surface, rect, "", self.assets.font("body"),
            bg=(42, 74, 132), border=(92, 148, 232),
            hovered=hovered, pressed=pressed, radius=9,
        )
        cx, cy = rect.center
        if pressed:
            cy += 1
        col = YELLOW if hovered else WHITE
        if direction < 0:
            pts = [(cx - 6, cy), (cx + 5, cy - 8), (cx + 5, cy + 8)]
        else:
            pts = [(cx + 6, cy), (cx - 5, cy - 8), (cx - 5, cy + 8)]
        pygame.draw.polygon(surface, col, pts)

    def _draw_action_btn(self, surface: pygame.Surface, rect: pygame.Rect,
                         label: str, nkey: str, hkey: str,
                         hovered: bool, pressed: bool,
                         bg: tuple, border: tuple,
                         tint: Optional[tuple[int, int, int]] = None) -> None:
        if not _draw_ui_button(surface, rect, nkey, hkey, hovered, tint=tint):
            draw_button(
                surface, rect, "", self.assets.font("body"),
                bg=bg, border=border, hovered=hovered, pressed=pressed, radius=11,
            )
        font_b = self.assets.font("body")
        col = YELLOW if hovered else WHITE
        max_w = max(40, rect.width - 28)
        txt = fit_text(font_b, label, col, max_w)
        shd = fit_text(font_b, label, (15, 20, 30), max_w)
        tr = txt.get_rect(center=(rect.centerx, rect.centery - 1))
        surface.blit(shd, (tr.x + 1, tr.y + 2))
        surface.blit(txt, tr)

    def draw(self, surface: pygame.Surface) -> None:
        sw, sh = surface.get_size()
        surface.blit(self._bg_surf, (0, 0))
        surface.blit(self._title_surf, self._title_surf.get_rect(center=(SCREEN_WIDTH // 2, 44)))

        self._card_rects = []
        skins = self._visible_skins()
        if self.selected >= len(skins):
            self.selected = 0

        cols = 5
        rows = max(1, math.ceil(len(skins) / cols))
        if rows <= 2:
            card_w, card_h, gap, sy_start = 136, 152, 18, 86
        else:
            card_w, card_h, gap, sy_start = 136, 132, 12, 74

        total_w = cols * (card_w + gap) - gap
        sx_start = SCREEN_WIDTH // 2 - total_w // 2
        mouse = pygame.mouse.get_pos()
        mouse_down = pygame.mouse.get_pressed()[0]

        for i, skin in enumerate(skins):
            col, row = i % cols, i // cols
            x = sx_start + col * (card_w + gap)
            y = sy_start + row * (card_h + gap + 10)
            rect = pygame.Rect(x, y, card_w, card_h)
            self._card_rects.append(rect)
            hov = i == self.selected  # um destaque só (mouse move a seleção)
            sel = i == self.selected
            bg_col = (55, 60, 80) if hov else (32, 36, 50)
            surface.blit(self._card_shadow, (rect.x - 4, rect.y - 4), area=(0, 0, card_w + 8, card_h + 8))
            pygame.draw.rect(surface, bg_col, rect, border_radius=12)
            if sel:
                t = math.sin(self._pulse) * 0.5 + 0.5
                bc = tuple(int(c * 0.7 + 255 * 0.3 * t) for c in skin["primary"])
                for idx_w, w in enumerate(range(4, 0, -1)):
                    gs = self._glow_layers[idx_w]
                    gs.fill((0, 0, 0, 0))
                    glow_box = pygame.Rect(0, 0, card_w + w * 4, card_h + w * 4)
                    pygame.draw.rect(gs, (*bc, 40 * w), glow_box, w * 2, border_radius=14)
                    surface.blit(gs, (rect.x - w * 2, rect.y - w * 2), area=glow_box)
                pygame.draw.rect(surface, bc, rect, 3, border_radius=12)
            elif hov:
                pygame.draw.rect(surface, (140, 145, 170), rect, 2, border_radius=12)
            else:
                pygame.draw.rect(surface, (55, 60, 80), rect, 1, border_radius=12)
            cx = rect.centerx
            cy = rect.y + (55 if rows <= 2 else 46)
            r_out = 30 if sel else 26
            # PERSONALIZADA com desenho salvo mostra o desenho de verdade,
            # no mesmo tamanho/centro do ícone das outras skins.
            custom_surf = (self._custom_card_surf(r_out * 2 + 6)
                           if skin.get("custom") else None)
            if custom_surf is not None:
                surface.blit(custom_surf, (cx - custom_surf.get_width() // 2,
                                           cy - custom_surf.get_height() // 2))
            elif sprite_manager.is_real("player.default"):
                diam = r_out * 2 + 6
                sp = sprite_manager.get_tinted_rotated("player.default", skin["primary"], diam, diam, 0)
                surface.blit(sp, (cx - diam // 2, cy - diam // 2))
            else:
                pygame.draw.circle(surface, skin["secondary"], (cx, cy), r_out + 3)
                pygame.draw.circle(surface, skin["primary"],   (cx, cy), r_out)
                pygame.draw.circle(surface, skin["accent"],    (cx, cy), r_out, 2)
                hi = tuple(min(255, c + 90) for c in skin["primary"])
                pygame.draw.circle(surface, hi, (cx - r_out // 3, cy - r_out // 3), r_out // 3)
                pygame.draw.circle(surface, skin["accent"], (cx + 8, cy), 5)
            if (i, sel) not in self._name_cache:
                self._name_cache[(i, sel)] = self.assets.font("small").render(
                    skin["name"], True, YELLOW if sel else WHITE
                )
            nm = self._name_cache[(i, sel)]
            surface.blit(nm, nm.get_rect(center=(cx, rect.bottom - 30)))
            if sel:
                surface.blit(self._badge_surf, self._badge_surf.get_rect(center=(cx, rect.bottom - 13)))

        # Onde escolhe o nível e mostra o estado
        cards_bottom = sy_start + (rows - 1) * (card_h + gap + 10) + card_h
        panel_w, panel_h = 460, 58
        panel_rect = pygame.Rect(SCREEN_WIDTH // 2 - panel_w // 2, cards_bottom + 18, panel_w, panel_h)
        draw_panel(surface, panel_rect, bg=(22, 26, 42, 235), border=(75, 115, 185), radius=12, shadow_offset=2)

        btn_sq = 40
        pad_in = 9
        self._lvl_prev_rect = pygame.Rect(panel_rect.x + pad_in, panel_rect.centery - btn_sq // 2, btn_sq, btn_sq)
        self._lvl_next_rect = pygame.Rect(panel_rect.right - pad_in - btn_sq, panel_rect.centery - btn_sq // 2, btn_sq, btn_sq)

        hov_prev = self._lvl_prev_rect.collidepoint(mouse)
        hov_next = self._lvl_next_rect.collidepoint(mouse)
        self._draw_arrow_btn(surface, self._lvl_prev_rect, -1, hov_prev, hov_prev and mouse_down)
        self._draw_arrow_btn(surface, self._lvl_next_rect,  1, hov_next, hov_next and mouse_down)

        text_max_w = panel_w - (btn_sq + pad_in) * 2 - 16
        lvl_sub = fit_text(
            self.assets.font("tiny"),
            f"NÍVEL {self.level} DE {self.max_level}",
            (165, 195, 240),
            text_max_w,
        )
        state_lbl = fit_text(
            self.assets.font("body"),
            self._selected_state_name(),
            YELLOW,
            text_max_w,
        )
        surface.blit(lvl_sub, lvl_sub.get_rect(center=(panel_rect.centerx, panel_rect.y + 17)))
        surface.blit(state_lbl, state_lbl.get_rect(center=(panel_rect.centerx, panel_rect.y + 39)))

        # Botões de voltar e de jogar
        btn_y = panel_rect.bottom + 14
        btn_h = 48
        self._back_rect = pygame.Rect(SCREEN_WIDTH // 2 - 349, btn_y, 190, btn_h)
        self._play_rect = pygame.Rect(SCREEN_WIDTH // 2 - 135, btn_y, 210, btn_h)
        self._lan_rect  = pygame.Rect(SCREEN_WIDTH // 2 + 99,  btn_y, 250, btn_h)

        hov_back = self._back_rect.collidepoint(mouse)
        hov_play = self._play_rect.collidepoint(mouse)
        hov_lan  = self._lan_rect.collidepoint(mouse)
        self._draw_action_btn(
            surface, self._back_rect, "Voltar",
            "ui.btn_yellow", "ui.btn_yellow_hover",
            hov_back, hov_back and mouse_down,
            bg=(60, 56, 76), border=(130, 125, 160),
            tint=(175, 185, 210),
        )
        self._draw_action_btn(
            surface, self._play_rect, "Jogar",
            "ui.btn_green", "ui.btn_green_hover",
            hov_play, hov_play and mouse_down,
            bg=(30, 150, 70), border=(50, 200, 100),
        )
        self._draw_action_btn(
            surface, self._lan_rect, "Multijogador",
            "ui.btn_green", "ui.btn_green_hover",
            hov_lan, hov_lan and mouse_down,
            bg=(34, 95, 170), border=(90, 175, 255),
        )

        surface.blit(self._hint_surf, self._hint_surf.get_rect(midleft=(14, SCREEN_HEIGHT - 24)))
        hov_draw = self._draw_btn_rect.collidepoint(pygame.mouse.get_pos())
        draw_button(
            surface, self._draw_btn_rect, "Desenhar Skin",
            self.assets.font("small"),
            bg=(34, 68, 128), border=(245, 200, 75),
            hovered=hov_draw, pressed=hov_draw and pygame.mouse.get_pressed()[0], radius=8,
        )
        if self._editor is not None:
            self._editor.draw(surface)


# Telas de game over e de vitória
class GameOverScreen:
    def __init__(self, assets, audio=None):
        self.assets      = assets
        self.audio       = audio
        self.score       = 0.0
        self.kills       = 0
        self.won         = False
        self.level       = 1
        self.state_name  = ""
        self.reason      = ""
        self._confetti   = [
            {"x": random.uniform(0, SCREEN_WIDTH), "y": random.uniform(-SCREEN_HEIGHT, 0),
             "vy": random.uniform(80, 200), "vx": random.uniform(-30, 30),
             "color": SKINS[i % len(SKINS)]["primary"], "size": random.randint(5, 11)}
            for i in range(80)
        ]
        self._pulse      = 0.0
        self._selected   = 0
        self._next_rect  = None
        self._retry_rect = None
        self._menu_rect  = None
        self._brand_surf = self.assets.font("small").render("PAPERWORLD", True, (180, 200, 230))
        self._go_title   = self.assets.font("title").render("GAME OVER", True, (255, 70, 70))
        self._stats_bg   = pygame.Surface((420, 112), pygame.SRCALPHA)
        self._stats_bg.fill((16, 20, 32, 200))
        pygame.draw.rect(self._stats_bg, (70, 85, 130), (0, 0, 420, 112), 1, border_radius=10)
        self._label_cache: Dict[tuple, pygame.Surface] = {}
        # Antes, _editor/_draw_btn_rect só nasciam depois do set_stats() —
        # se o handle_event() viesse antes, era AttributeError na certa.
        self._editor    = None
        # Botão de verdade, desenhado no draw (antes era rect vazio:
        # editor inalcançável aqui e, se aberto, nem desenhado era).
        self._draw_btn_rect = pygame.Rect(SCREEN_WIDTH - 210, SCREEN_HEIGHT - 56, 184, 38)
        self._last_dt   = 0.016
        self.high_score = 0.0
        self.new_record = False
        self.summary: list = []
        self.winner_name: str = ""
        self.placement: int = 0
        self.end_reason: str = ""
        self.is_lan: bool = False

    def set_stats(self, score: float, kills: int,
                  won: bool, level: int, state_name: str,
                  reason: str = "", summary=None, winner_name: str = "",
                  placement: int = 0, end_reason: str = "", is_lan: bool = False,
                  high_score: float = 0.0, new_record: bool = False) -> None:
        self.score      = score
        self.kills      = kills
        self.won        = won
        self.level      = level
        self.state_name = state_name
        self.reason     = reason
        self.summary    = list(summary or [])
        self.winner_name = winner_name
        self.placement  = placement
        self.end_reason = end_reason
        self.is_lan     = is_lan
        self.high_score = high_score
        self.new_record = new_record
        self._pulse     = 0.0
        self._selected  = 0
        self._editor    = None
        # Rects da partida anterior não valem pra esta tela.
        self._next_rect = self._retry_rect = self._menu_rect = None

    def update(self, dt: float) -> None:
        self._pulse += dt * 2.0
        if self.won:
            for c in self._confetti:
                c["x"] += c["vx"] * dt
                c["y"] += c["vy"] * dt
                if c["y"] > SCREEN_HEIGHT:
                    c["y"] = -20
                    c["x"] = random.uniform(0, SCREEN_WIDTH)

    def _actions_list(self) -> list[str]:
        # No LAN não tem "Próximo Nível" — quem escolhe o próximo mapa é o lobby.
        # "Jogar Novamente" no LAN quer dizer voltar pro lobby, na mesma sala.
        # No último nível (27, Amazonas) não tem próximo — a campanha acabou.
        if self.is_lan:
            return ["restart", "menu"]
        if self.won and self.level < len(STATE_ORDER):
            return ["next_level", "restart", "menu"]
        return ["restart", "menu"]

    def handle_event(self, event: pygame.event.Event) -> str:
        if self._editor is not None:
            res = self._editor.handle_event(event)
            if res in ("saved", "close"):
                # Game over não tem seleção de skin: salvar só fecha.
                # (Antes: AttributeError em _visible_skins, jogo caía.)
                self._editor = None
            return ""
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self._draw_btn_rect.collidepoint(event.pos):
                self._editor = CustomSkinEditor(self.assets, self.audio)
                if self.audio:
                    self.audio.play("click")
                return ""
        actions = self._actions_list()
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_UP, pygame.K_w):
                self._selected = (self._selected - 1) % len(actions)
                if self.audio:
                    self.audio.play("tap")
            elif event.key in (pygame.K_DOWN, pygame.K_s):
                self._selected = (self._selected + 1) % len(actions)
                if self.audio:
                    self.audio.play("tap")
            elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                return actions[self._selected]
            elif event.key == pygame.K_r:
                return "restart"
            elif event.key == pygame.K_ESCAPE:
                return "menu"
            elif self.won and "next_level" in actions and event.key == pygame.K_n:
                return "next_level"
        if event.type == pygame.MOUSEMOTION:
            rects = [r for r in (self._next_rect, self._retry_rect, self._menu_rect) if r is not None]
            for i, r in enumerate(rects):
                if r.collidepoint(event.pos):
                    if self._selected != i and self.audio:
                        self.audio.play("tap2")
                    self._selected = i
                    break
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self._next_rect  and self._next_rect.collidepoint(event.pos):  return "next_level"
            if self._retry_rect and self._retry_rect.collidepoint(event.pos): return "restart"
            if self._menu_rect  and self._menu_rect.collidepoint(event.pos):  return "menu"
        return ""

    def _lbl(self, font_key: str, text: str, color: tuple) -> pygame.Surface:
        key = (font_key, text, color)
        s = self._label_cache.get(key)
        if s is None:
            if len(self._label_cache) >= 64:
                self._label_cache.clear()
            s = self.assets.font(font_key).render(text, True, color)
            self._label_cache[key] = s
        return s

    def _summary_rows(self) -> list:
        """Até 9 linhas, com o jogador sempre visível: se ele ficou
        abaixo do 9º, a última linha é a dele, na posição real."""
        rows = [(i + 1, r) for i, r in enumerate(self.summary[:9])]
        if self.placement > 9 and self.placement <= len(self.summary):
            rows = rows[:8] + [(self.placement, self.summary[self.placement - 1])]
        return rows

    def draw(self, surface: pygame.Surface) -> None:
        sw, sh = surface.get_size()
        surface.fill((12, 6, 10) if not self.won else (6, 16, 12))
        if self.won:
            for c in self._confetti:
                pygame.draw.rect(
                    surface, c["color"],
                    (int(c["x"]), int(c["y"]), c["size"], c["size"]),
                )

        pw = min(460, max(300, sw - 48))
        extra = (36 + 20 * len(self._summary_rows())) if self.summary else 0
        ph = min((524 if self.won else 464) + extra, max(320, sh - 48))
        px = (sw - pw) // 2
        py = (sh - ph) // 2
        card = pygame.Rect(px, py, pw, ph)

        border_col = (70, 200, 120) if self.won else (210, 75, 85)
        bg_col = (14, 26, 20, 242) if self.won else (26, 14, 18, 242)
        draw_panel(surface, card, bg=bg_col, border=border_col, radius=18)

        brand = fit_text(self.assets.font("tiny"), "PAPERWORLD  •  EDIÇÃO BRASIL", (150, 170, 200), pw - 40)
        surface.blit(brand, (card.centerx - brand.get_width() // 2, card.y + 18))

        if self.won:
            t = math.sin(self._pulse) * 0.5 + 0.5
            tc = (int(80 + 160 * t), 235, int(100 + 100 * t))
            title = fit_text(self.assets.font("title"), "VITÓRIA!", tc, pw - 90)
            if self.level >= len(STATE_ORDER):
                sub_txt = "Campanha concluída! Todos os 27 estados conquistados."
            else:
                sub_txt = f"Nível {self.level} concluído  •  {self.state_name}"
            sub_col = YELLOW
        else:
            title = fit_text(self.assets.font("title"), "GAME OVER", (255, 95, 105), pw - 48)
            sub_txt = self.reason or "Sua trilha foi cortada."
            sub_col = (220, 175, 175)

        tr = title.get_rect(center=(card.centerx, card.y + 68))
        surface.blit(title, tr)
        if self.won and sprite_manager.is_real("ui.star"):
            star = sprite_manager.get_scaled("ui.star", 30, 30)
            surface.blit(star, (tr.left - 38, tr.centery - 15))
            surface.blit(star, (tr.right + 8, tr.centery - 15))

        sub = fit_text(self.assets.font("small"), sub_txt, sub_col, pw - 48)
        surface.blit(sub, (card.centerx - sub.get_width() // 2, card.y + 128))

        stats_rect = pygame.Rect(card.x + 28, card.y + 166, pw - 56, 84)
        draw_panel(surface, stats_rect, bg=(12, 16, 28, 220), border=(60, 80, 120), radius=12, shadow_offset=0)
        s1 = fit_text(self.assets.font("body"), f"Território: {self.score:.1f}%", YELLOW, stats_rect.w - 24)
        s2 = fit_text(self.assets.font("body"), f"Eliminações: {self.kills}", WHITE, stats_rect.w - 24)
        surface.blit(s1, (stats_rect.centerx - s1.get_width() // 2, stats_rect.y + 6))
        surface.blit(s2, (stats_rect.centerx - s2.get_width() // 2, stats_rect.y + 34))
        if self.new_record:
            s3 = fit_text(self.assets.font("small"), "Novo recorde!", (120, 255, 150), stats_rect.w - 24)
            surface.blit(s3, (stats_rect.centerx - s3.get_width() // 2, stats_rect.y + 60))
        elif self.high_score > 0:
            s3 = fit_text(self.assets.font("small"), f"Recorde: {self.high_score:.1f}%",
                          (200, 210, 230), stats_rect.w - 24)
            surface.blit(s3, (stats_rect.centerx - s3.get_width() // 2, stats_rect.y + 60))
        btn_y0 = stats_rect.bottom + 24
        if self.summary:
            rows = self._summary_rows()
            rh = 26 + 20 * len(rows)
            rank_rect = pygame.Rect(card.x + 28, stats_rect.bottom + 10, pw - 56, rh)
            draw_panel(surface, rank_rect, bg=(12, 16, 28, 220), border=(60, 80, 120), radius=12, shadow_offset=0)
            hdr = f"Vencedor: {self.winner_name or '—'}" + (f"  •  Você: #{self.placement}" if self.placement else "")
            surface.blit(fit_text(self.assets.font("tiny"), hdr, (160, 185, 230), rank_rect.w - 16),
                         (rank_rect.x + 10, rank_rect.y + 6))
            for i, (pos, r) in enumerate(rows):
                try:
                    rscore = float(r.get('score', 0))
                except (TypeError, ValueError):
                    rscore = 0.0
                txt = f"#{pos}  {str(r.get('name','?'))[:14]}  {rscore:.1f}%  {r.get('kills',0)} elim."
                col = (255, 230, 100) if (self.placement and pos == self.placement) else (220, 225, 235)
                surface.blit(self.assets.font("tiny").render(txt, True, col), (rank_rect.x + 10, rank_rect.y + 26 + i * 20))
            btn_y0 = rank_rect.bottom + 18

        mouse = pygame.mouse.get_pos()
        mouse_down = pygame.mouse.get_pressed()[0]
        font_b = self.assets.font("body")
        btn_w = pw - 64
        btn_h = 46
        btn_y = btn_y0
        gap = 12
        btn_idx = 0

        self._next_rect = None
        if self.won and not self.is_lan and "next_level" in self._actions_list():
            self._next_rect = pygame.Rect(card.x + 32, btn_y, btn_w, btn_h)
            h = self._selected == btn_idx
            btn_idx += 1
            draw_button(
                surface, self._next_rect, "Próximo Nível", font_b,
                bg=(34, 130, 76), border=(72, 210, 130),
                hovered=h, pressed=h and mouse_down, radius=10,
            )
            btn_y += btn_h + gap

        self._retry_rect = pygame.Rect(card.x + 32, btn_y, btn_w, btn_h)
        h = self._selected == btn_idx
        btn_idx += 1
        draw_button(
            surface, self._retry_rect, "Jogar Novamente", font_b,
            bg=(42, 82, 140), border=(90, 150, 235),
            hovered=h, pressed=h and mouse_down, radius=10,
        )

        self._menu_rect = pygame.Rect(card.x + 32, btn_y + btn_h + gap, btn_w, btn_h)
        h = self._selected == btn_idx
        draw_button(
            surface, self._menu_rect, "Menu Principal", font_b,
            bg=(60, 56, 76), border=(130, 125, 160),
            hovered=h, pressed=h and mouse_down, radius=10,
        )
        hov_draw = self._draw_btn_rect.collidepoint(mouse)
        draw_button(
            surface, self._draw_btn_rect, "Desenhar Skin",
            self.assets.font("small"),
            bg=(34, 68, 128), border=(245, 200, 75),
            hovered=hov_draw, pressed=hov_draw and mouse_down, radius=8,
        )
        if self._editor is not None:
            self._editor.draw(surface)  # editor sempre por cima de tudo