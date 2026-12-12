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
from src.systems.theme_manager import theme_manager
from src.ui.ui_theme import fit_text, draw_panel, draw_button, draw_snow
from src.ui.skin_editor import CustomSkinEditor, CUSTOM_SKIN_PATH, custom_skin_is_drawn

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
        self._draw_btn_rect = pygame.Rect(SCREEN_WIDTH - 210, SCREEN_HEIGHT - 56, 184, 38)
        self._last_dt   = 0.016
        self._options   = ["Jogar", "Multijogador (LAN)", "Configurações", "Como Jogar", "Sair"]
        self.fullscreen = False
        self.show_settings = False
        self.show_interface_settings = False
        self._settings_btn_rects: Dict[str, pygame.Rect] = {}
        self._interface_btn_rects: Dict[str, pygame.Rect] = {}
        self._iface_selected = 0
        self._gear_rect = pygame.Rect(24, 20, 44, 44)
        self._start_rect = pygame.Rect(0, 0, 380, 56)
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
                self._editor = CustomSkinEditor(self.assets, self.audio)
                if self.audio:
                    self.audio.play("click")
                return ""
        if self.show_interface_settings:
            from src.systems.theme_manager import INTERFACE_THEMES
            n_iface = len(INTERFACE_THEMES)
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
                from src.systems.theme_manager import INTERFACE_THEMES
                theme_manager.set_interface_theme(list(INTERFACE_THEMES)[self._iface_selected])
                if self.audio:
                    self.audio.play("click")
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
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self.show_settings = False
                if self.audio:
                    self.audio.play("click2")
                return ""
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                for action, rect in self._settings_btn_rects.items():
                    if rect.collidepoint(event.pos):
                        if action == "interface":
                            self.show_settings = False
                            self.show_interface_settings = True
                            from src.systems.theme_manager import INTERFACE_THEMES
                            _keys = list(INTERFACE_THEMES)
                            self._iface_selected = _keys.index(theme_manager.interface_theme) \
                                if theme_manager.interface_theme in _keys else 0
                            if self.audio:
                                self.audio.play("click")
                            return ""
                        if action == "toggle_bg":
                            theme_manager.toggle_bg()
                            if self.audio:
                                self.audio.play("click")
                            return ""
                        if action == "fullscreen":
                            if self.audio:
                                self.audio.play("click")
                            return "fullscreen"
                        if action == "help":
                            self.show_settings = False
                            self.show_help = True
                            if self.audio:
                                self.audio.play("click")
                            return ""
                        if action == "quit":
                            if self.audio:
                                self.audio.play("click2")
                            return "quit"
                        if action == "back":
                            self.show_settings = False
                            if self.audio:
                                self.audio.play("click2")
            return ""
        if self.show_help:
            if event.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
                self.show_help = False
                if self.audio:
                    self.audio.play("click2")
            return ""
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_UP, pygame.K_w):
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
            if self._gear_rect.collidepoint(event.pos):
                self.show_settings = True
                if self.audio:
                    self.audio.play("click")
                return ""
            if self._start_rect.collidepoint(event.pos):
                return "play"
            for i, r in enumerate(self._btn_rects):
                if r.collidepoint(event.pos):
                    return self._activate(i)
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
        if theme_manager.is_christmas() and sprite_manager.is_real("bg.menu_natal"):
            # Tema Natalino: imagem ilustrada (com o título desenhado nela) e os botões
            # do Pygame por cima — do mesmo jeito que era na versão antiga.
            surface.blit(sprite_manager.get_scaled("bg.menu_natal", sw, sh), (0, 0))
        elif theme_manager.show_bg and sprite_manager.is_real("bg.menu"):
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
            self._btn_rects = []
            return
        else:
            surface.blit(self._bg_surf, (0, 0))
        for p in self._particles:
            surface.blit(p["surf"], (int(p["x"]), int(p["y"])))
        draw_snow(surface)
        if self.show_interface_settings:
            self._draw_interface_settings(surface)
            self._btn_rects = []
            return
        if self.show_settings:
            self._draw_settings(surface)
            self._btn_rects = []
            return
        if self.show_help:
            self._draw_help(surface)
            self._btn_rects = []
            return
        if not theme_manager.is_christmas():
            t  = math.sin(self._pulse) * 0.5 + 0.5
            tc = (int(60 + 180 * t), int(130 + 80 * (1 - t)), int(220 + 35 * t))
            title = self.assets.font("title").render("PAPERWORLD", True, tc)
            tr = title.get_rect(center=(SCREEN_WIDTH // 2, 148))
            surface.blit(self._title_shadow, (tr.x + 3, tr.y + 3))
            surface.blit(title, tr)
            surface.blit(self._sub_surf, self._sub_surf.get_rect(center=(SCREEN_WIDTH // 2, 200)))
            surface.blit(self._ver_surf, self._ver_surf.get_rect(center=(SCREEN_WIDTH // 2, 228)))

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
        mouse = pygame.mouse.get_pos()
        for i, opt in enumerate(self._options):
            cy  = 318 + i * 80
            box = pygame.Rect(0, 0, 290, 58)
            box.center = (SCREEN_WIDTH // 2, cy)
            self._btn_rects.append(box)
            hov = box.collidepoint(mouse) or i == self._selected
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
        hov_draw = self._draw_btn_rect.collidepoint(pygame.mouse.get_pos())
        draw_button(
            surface, self._draw_btn_rect, "Desenhar Skin",
            self.assets.font("small"),
            bg=(34, 68, 128), border=(245, 200, 75),
            hovered=hov_draw, pressed=hov_draw and pygame.mouse.get_pressed()[0], radius=8,
        )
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
        btn_h = 56  # bem compacto: os 4 temas + Voltar têm que caber no painel de 460 px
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
            "natalino": "Backgrounds natalinos com neve caindo.",
        }
        mouse = pygame.mouse.get_pos()
        mouse_down = pygame.mouse.get_pressed()[0]
        font_s = self.assets.font("small")
        font_t = self.assets.font("tiny")
        for i, key in enumerate(keys):
            rect = self._interface_btn_rects[key]
            active = theme_manager.interface_theme == key
            hov = rect.collidepoint(mouse) or self._iface_selected == i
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
        draw_button(surface, back, "Voltar", font_s, bg=(55, 62, 84), border=(150, 165, 200),
                    hovered=back.collidepoint(mouse), pressed=back.collidepoint(mouse) and mouse_down, radius=10)

    def _draw_settings(self, surface: pygame.Surface) -> None:
        sw, sh = surface.get_size()
        pw = min(440, max(300, sw - 48))
        ph = min(440, max(300, sh - 48))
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
        btn_h = 46
        start_y = card.y + 128
        gap = 12
        self._settings_btn_rects = {
            "interface":  pygame.Rect(card.x + 32, start_y, btn_w, btn_h),
            "toggle_bg":  pygame.Rect(card.x + 32, start_y + (btn_h + gap), btn_w, btn_h),
            "fullscreen": pygame.Rect(card.x + 32, start_y + 2 * (btn_h + gap), btn_w, btn_h),
            "help":       pygame.Rect(card.x + 32, start_y + 3 * (btn_h + gap), btn_w, btn_h),
            "back":       pygame.Rect(card.x + 32, start_y + 4 * (btn_h + gap), btn_w, btn_h),
        }

        mouse = pygame.mouse.get_pos()
        mouse_down = pygame.mouse.get_pressed()[0]
        font_s = self.assets.font("small")

        bg_txt = "Background: Ativado" if theme_manager.show_bg else "Background: Desativado"
        fs_txt = "Tela Cheia: Ativada" if self.fullscreen else "Tela Cheia: Desativada"
        items = [
            ("interface",  "Configurações de Interface", (34, 68, 128), (245, 200, 75), None),
            ("toggle_bg",  bg_txt,       (34, 68, 128), (245, 200, 75), theme_manager.show_bg),
            ("fullscreen", fs_txt,       (34, 68, 128), (245, 200, 75), self.fullscreen),
            ("help",       "Como Jogar", (34, 68, 128), (245, 200, 75), None),
            ("back",       "Voltar",     (55, 62, 84),  (150, 165, 200), None),
        ]
        for key, text, bg, border, active in items:
            rect = self._settings_btn_rects[key]
            hov = rect.collidepoint(mouse)
            pressed = hov and mouse_down
            draw_button(
                surface, rect, text, font_s,
                bg=bg, border=border, hovered=hov, pressed=pressed, radius=10,
            )
            if active is not None:
                rx = rect.x + 22
                ry = rect.centery + (1 if pressed else 0)
                if active:
                    pygame.draw.circle(surface, (90, 235, 130), (rx, ry), 7)
                    pygame.draw.circle(surface, WHITE, (rx, ry), 3)
                else:
                    pygame.draw.circle(surface, (140, 155, 185), (rx, ry), 7, 2)
            if key == "theme_natalino":
                tx = rect.right - 24
                ty = rect.centery + (1 if pressed else 0)
                pygame.draw.rect(surface, (120, 75, 40), (tx - 2, ty + 7, 4, 5))
                pygame.draw.polygon(surface, (45, 195, 95), [(tx, ty - 2), (tx - 10, ty + 8), (tx + 10, ty + 8)])
                pygame.draw.polygon(surface, (60, 215, 110), [(tx, ty - 8), (tx - 8, ty + 1), (tx + 8, ty + 1)])
                pygame.draw.polygon(surface, (80, 230, 125), [(tx, ty - 13), (tx - 5, ty - 5), (tx + 5, ty - 5)])
                pygame.draw.circle(surface, YELLOW, (tx, ty - 14), 2)
                pygame.draw.circle(surface, (235, 65, 75), (tx - 4, ty + 5), 2)
                pygame.draw.circle(surface, YELLOW, (tx + 4, ty + 2), 2)

    def _draw_help(self, surface: pygame.Surface) -> None:
        sw, sh = surface.get_size()
        pw = min(740, max(320, sw - 48))
        ph = min(580, max(320, sh - 48))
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
                if icon_key and sprite_manager.is_real(icon_key):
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
        self._badge_surf = self.assets.font("tiny").render("✔ SELECIONADO", True, (100, 255, 120))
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
        """Monta a lista que aparece na tela, com a Personalizada sempre por último."""
        base = list(SKINS)
        prim = (70, 170, 255)
        if CUSTOM_SKIN_PATH.is_file():
            try:
                img = pygame.image.load(str(CUSTOM_SKIN_PATH))
                rs, gs, bs, cnt = 0, 0, 0, 0
                w, h = img.get_size()
                for y in range(h):
                    for x in range(w):
                        c = img.get_at((x, y))
                        if c.a > 20:
                            rs += c.r; gs += c.g; bs += c.b; cnt += 1
                if cnt > 0:
                    prim = (rs // cnt, gs // cnt, bs // cnt)
            except pygame.error:
                pass
        sec = (max(0, prim[0] - 50), max(0, prim[1] - 50), max(0, prim[2] - 50))
        base.append({
            "id": 99,
            "name": "Personalizada",
            "primary": prim,
            "secondary": sec,
            "accent": (245, 200, 75),
            "custom": True,
        })
        return base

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
        if theme_manager.is_christmas() and sprite_manager.is_real("bg.select"):
            surface.blit(sprite_manager.get_scaled("bg.select", sw, sh), (0, 0))
        else:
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
            hov = rect.collidepoint(mouse) or i == self.selected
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
            if sprite_manager.is_real("player.default"):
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
        self._draw_btn_rect = pygame.Rect(0, 0, 0, 0)
        self._last_dt   = 0.016
        self.summary: list = []
        self.winner_name: str = ""
        self.placement: int = 0
        self.end_reason: str = ""
        self.is_lan: bool = False

    def set_stats(self, score: float, kills: int,
                  won: bool, level: int, state_name: str,
                  reason: str = "", summary=None, winner_name: str = "",
                  placement: int = 0, end_reason: str = "", is_lan: bool = False) -> None:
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
        self._pulse     = 0.0
        self._selected  = 0
        self._editor    = None
        self._draw_btn_rect = pygame.Rect(0, 0, 0, 0)
        self._last_dt   = 0.016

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
            if res == "saved":
                self._editor = None
                self.selected = len(self._visible_skins()) - 1
            elif res == "close":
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

    def draw(self, surface: pygame.Surface) -> None:
        sw, sh = surface.get_size()
        bg_key = "bg.victory" if self.won else "bg.gameover"
        if theme_manager.is_christmas() and sprite_manager.is_real(bg_key):
            surface.blit(sprite_manager.get_scaled(bg_key, sw, sh), (0, 0))
        else:
            surface.fill((12, 6, 10) if not self.won else (6, 16, 12))
        if self.won:
            for c in self._confetti:
                pygame.draw.rect(
                    surface, c["color"],
                    (int(c["x"]), int(c["y"]), c["size"], c["size"]),
                )

        pw = min(460, max(300, sw - 48))
        extra = min(150, 28 + 22 * len(self.summary)) if self.summary else 0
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
        surface.blit(s1, (stats_rect.centerx - s1.get_width() // 2, stats_rect.y + 14))
        surface.blit(s2, (stats_rect.centerx - s2.get_width() // 2, stats_rect.y + 46))
        btn_y0 = stats_rect.bottom + 24
        if self.summary:
            rows = self.summary[:5]
            rh = 26 + 20 * len(rows)
            rank_rect = pygame.Rect(card.x + 28, stats_rect.bottom + 10, pw - 56, rh)
            draw_panel(surface, rank_rect, bg=(12, 16, 28, 220), border=(60, 80, 120), radius=12, shadow_offset=0)
            hdr = f"Vencedor: {self.winner_name or '—'}" + (f"  •  Você: #{self.placement}" if self.placement else "")
            surface.blit(fit_text(self.assets.font("tiny"), hdr, (160, 185, 230), rank_rect.w - 16),
                         (rank_rect.x + 10, rank_rect.y + 6))
            for i, r in enumerate(rows):
                txt = f"#{i+1}  {str(r.get('name','?'))[:14]}  {r.get('score',0):.1f}%  {r.get('kills',0)} elim."
                col = (255, 230, 100) if (self.placement and i + 1 == self.placement) else (220, 225, 235)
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
            h = self._next_rect.collidepoint(mouse) or self._selected == btn_idx
            btn_idx += 1
            draw_button(
                surface, self._next_rect, "Próximo Nível", font_b,
                bg=(34, 130, 76), border=(72, 210, 130),
                hovered=h, pressed=h and mouse_down, radius=10,
            )
            btn_y += btn_h + gap

        self._retry_rect = pygame.Rect(card.x + 32, btn_y, btn_w, btn_h)
        h = self._retry_rect.collidepoint(mouse) or self._selected == btn_idx
        btn_idx += 1
        draw_button(
            surface, self._retry_rect, "Jogar Novamente", font_b,
            bg=(42, 82, 140), border=(90, 150, 235),
            hovered=h, pressed=h and mouse_down, radius=10,
        )

        self._menu_rect = pygame.Rect(card.x + 32, btn_y + btn_h + gap, btn_w, btn_h)
        h = self._menu_rect.collidepoint(mouse) or self._selected == btn_idx
        draw_button(
            surface, self._menu_rect, "Menu Principal", font_b,
            bg=(60, 56, 76), border=(130, 125, 160),
            hovered=h, pressed=h and mouse_down, radius=10,
        )