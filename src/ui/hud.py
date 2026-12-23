# Pra que serve este arquivo:
# Desenhar tudo da HUD enquanto a partida rola:
# barra de cima, ranking do lado, indicadores de power-up,
# minimapa sempre na tela e as notificações.
# Regra de jogo, colisão e comportamento de entidade não entram aqui.

from __future__ import annotations
import math
import time
import weakref
from typing import Dict, Optional, Tuple
import pygame

from src.config.game_config import (
    SCREEN_WIDTH, SCREEN_HEIGHT, WHITE, YELLOW,
    WORLD_WIDTH, WORLD_HEIGHT,
)
from src.systems.sprite_manager import sprite_manager
from src.systems.powerups import POWERUP_DEFS, PU_RETURN, COMBO_DEFS, draw_anchor
from src.ui.ui_theme import draw_panel, draw_button, fit_text


def _draw_heart(surface: pygame.Surface, cx: int, cy: int, filled: bool) -> None:
    """Coraçãozinho desenhado na mão, bem nítido, pra barra de cima."""
    color = (255, 70, 95) if filled else (75, 45, 55)
    r = 4
    pygame.draw.circle(surface, color, (cx - r + 1, cy - 2), r)
    pygame.draw.circle(surface, color, (cx + r - 1, cy - 2), r)
    pygame.draw.polygon(
        surface,
        color,
        [(cx - 2 * r + 1, cy - 1), (cx + 2 * r - 1, cy - 1), (cx, cy + 2 * r)],
    )


def _make_danger_surf(font: pygame.font.Font) -> pygame.Surface:
    """Alerta de perigo com triângulozinho desenhado na mão.

    A fonte Future não tem o glifo de aviso (⚠ vira caixinha),
    então o símbolo vai no desenho, igual ao coração da barra.
    """
    color = (255, 100, 60)
    txt = font.render("VULNERÁVEL — feche a trilha!", True, color)
    tri_w, tri_h, gap = 18, 16, 7
    surf = pygame.Surface(
        (tri_w + gap + txt.get_width(), max(tri_h, txt.get_height())),
        pygame.SRCALPHA,
    )
    cy = surf.get_height() // 2
    top = cy - tri_h // 2
    pygame.draw.polygon(
        surf, color,
        [(tri_w // 2, top), (1, top + tri_h - 1), (tri_w - 2, top + tri_h - 1)],
        2,
    )
    # exclamaçãozinha dentro do triângulo
    pygame.draw.rect(surf, color, (tri_w // 2 - 1, top + 6, 2, 5))
    pygame.draw.circle(surf, color, (tri_w // 2, top + tri_h - 4), 1)
    surf.blit(txt, (tri_w + gap, cy - txt.get_height() // 2))
    return surf


class HUD:
    def __init__(self, assets):
        self.assets = assets

        # Essas superfícies não mudam, então são criadas uma vez só
        self._top_bar_bg = pygame.Surface((SCREEN_WIDTH, 50), pygame.SRCALPHA)
        self._top_bar_bg.fill((10, 12, 20, 220))

        self._shield_border = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
        pygame.draw.rect(
            self._shield_border, (100, 255, 100, 255),
            self._shield_border.get_rect(), 6, border_radius=4,
        )

        self._pause_overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
        self._pause_overlay.fill((0, 0, 0, 160))
        brand = self.assets.font("small").render("PAPERWORLDS", True, (180, 210, 255))
        self._pause_overlay.blit(brand, brand.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 - 48)))
        ptxt = self.assets.font("title_sm").render("PAUSADO  —  P para continuar", True, (255, 220, 50))
        self._pause_overlay.blit(ptxt, ptxt.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2)))

        self._danger_surf = _make_danger_surf(self.assets.font("small"))
        self._minimap_lbl = self.assets.font("tiny").render("MAPA", True, (160, 180, 210))

        # Cache do que muda: só invalida quando o valor muda de verdade
        self._badge_key: Optional[tuple] = None
        self._badge_surf: Optional[pygame.Surface] = None

        self._topbar_key: Optional[tuple] = None
        self._topbar_surf: Optional[pygame.Surface] = None

        self._rank_key: Optional[tuple] = None
        self._rank_surf: Optional[pygame.Surface] = None

        self._collect_key: Optional[tuple] = None
        self._collect_surf: Optional[pygame.Surface] = None

        self._mm_size = 210
        self._mm_bg = pygame.Surface((self._mm_size, self._mm_size), pygame.SRCALPHA)
        self._mm_bg.fill((8, 10, 20, 230))
        mm_raw = pygame.Surface((self._mm_size, self._mm_size))
        self._mm_terrain = mm_raw.convert() if pygame.display.get_surface() is not None else mm_raw

        # Botão de pausa (ícone ⏸) à esquerda do "Vivos", mais o pop-up de pausa
        self.pause_btn_rect = pygame.Rect(SCREEN_WIDTH // 2 - 84, 7, 30, 30)
        # Mesma geometria do _draw_pause_popup: clicar antes do 1º draw
        # pausado não pode acertar rect invisível de outro tamanho.
        pw, ph = 400, 300
        px = (SCREEN_WIDTH - pw) // 2
        py = (SCREEN_HEIGHT - ph) // 2
        self._pause_card_rect = pygame.Rect(px, py, pw, ph)
        self._pause_btn_rects = {
            "resume": pygame.Rect(px + 28, py + 86, pw - 56, 46),
            "menu":   pygame.Rect(px + 28, py + 146, pw - 56, 46),
            "quit":   pygame.Rect(px + 28, py + 206, pw - 56, 46),
        }
        self._mm_session_id: int = -1
        self._mm_version: int = -1
        self._mm_outline_pts: list = []
        self._session_ref = None

        self._notif_cache: Dict[Tuple[str, tuple], Tuple[pygame.Surface, pygame.Surface]] = {}
        self._return_popup_cache: Dict[str, pygame.Surface] = {}
        self._combo_banner_cache: Dict[tuple, pygame.Surface] = {}

    # É por aqui que a HUD é desenhada
    def _reset_caches(self) -> None:
        self._badge_key = self._badge_surf = None
        self._topbar_key = self._topbar_surf = None
        self._rank_key = self._rank_surf = None
        self._collect_key = self._collect_surf = None
        self._mm_session_id = -1
        self._mm_version = -1
        self._mm_outline_pts = []
        self._notif_cache.clear()
        self._return_popup_cache.clear()
        self._combo_banner_cache.clear()

    def draw(self, surface: pygame.Surface,
             session,          # a sessão do jogo (GameSession)
             paused: bool = False) -> None:
        # Sessão nova, caches zerados: ids de entidade reiniciam a cada
        # partida e o painel cacheado vazava nome/cor/placar da anterior.
        if self._session_ref is None or self._session_ref() is not session:
            self._session_ref = weakref.ref(session)
            self._reset_caches()
        self._draw_top_bar(surface, session)
        self._draw_ranking(surface, session)
        self._draw_powerup_panel(surface, session)
        self._draw_collect_panel(surface, session)
        self._draw_state_badge(surface, session)
        self._draw_minimap(surface, session)
        if session.player.outside:
            self._draw_danger(surface, len(session.player.trail.points))
        if session.pu_manager.shield_active:
            self._draw_shield_indicator(surface, session)
        if session.notifications:
            self._draw_notifications(surface, session.notifications)
        if getattr(session, "return_popup", None):
            self._draw_return_popup(surface, session.return_popup)
        if getattr(session, "combo_banner", None):
            self._draw_combo_banner(surface, session.combo_banner)
        if paused:
            self._draw_pause_popup(surface)

    def handle_event(self, event: pygame.event.Event, paused: bool) -> Optional[str]:
        """Cuida do clique no botão de pausa e nos botões do pop-up de pausa."""
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return None
        if not paused:
            if self.pause_btn_rect.collidepoint(event.pos):
                return "pause"
            return None
        for action, rect in self._pause_btn_rects.items():
            if rect.collidepoint(event.pos):
                return action
        return None

    def _draw_pause_popup(self, surface: pygame.Surface) -> None:
        """Desenha o pop-up de pausa centralizado e responsivo, com o jogo pausado."""
        sw, sh = surface.get_size()
        overlay = pygame.Surface((sw, sh), pygame.SRCALPHA)
        overlay.fill((4, 8, 16, 175))
        surface.blit(overlay, (0, 0))

        pw = min(400, max(280, sw - 48))
        ph = min(300, max(240, sh - 48))
        px = (sw - pw) // 2
        py = (sh - ph) // 2
        card = pygame.Rect(px, py, pw, ph)
        self._pause_card_rect = card

        btn_w = pw - 56
        btn_h = 46
        gap = 14
        start_y = py + 86
        self._pause_btn_rects = {
            "resume": pygame.Rect(px + 28, start_y, btn_w, btn_h),
            "menu":   pygame.Rect(px + 28, start_y + (btn_h + gap), btn_w, btn_h),
            "quit":   pygame.Rect(px + 28, start_y + 2 * (btn_h + gap), btn_w, btn_h),
        }

        draw_panel(surface, card, bg=(18, 24, 40, 245), border=(85, 145, 225), radius=16)

        title = fit_text(self.assets.font("title"), "JOGO PAUSADO", WHITE, pw - 40)
        surface.blit(title, (card.centerx - title.get_width() // 2, card.y + 20))

        sub = fit_text(
            self.assets.font("tiny"),
            "Pressione P ou ESC para retomar rapidamente",
            (150, 170, 200),
            pw - 40,
        )
        surface.blit(sub, (card.centerx - sub.get_width() // 2, card.y + 56))

        labels = {
            "resume": ("Continuar Jogando", (38, 128, 84), (72, 204, 134)),
            "menu":   ("Voltar ao Menu Principal", (42, 74, 132), (92, 148, 232)),
            "quit":   ("Fechar o Jogo Completamente", (142, 44, 56), (222, 86, 98)),
        }
        mouse_pos = pygame.mouse.get_pos()
        mouse_down = pygame.mouse.get_pressed()[0]
        font_b = self.assets.font("body")
        for action, rect in self._pause_btn_rects.items():
            text, bg, border = labels[action]
            hovered = rect.collidepoint(mouse_pos)
            draw_button(
                surface,
                rect,
                text,
                font_b,
                bg=bg,
                border=border,
                hovered=hovered,
                pressed=hovered and mouse_down,
                radius=10,
            )

    # Barra de cima
    def _draw_top_bar(self, surface: pygame.Surface, session) -> None:
        player = session.player
        alive = sum(1 for e in session.entities if e.alive)
        lives = max(0, int(getattr(player, "lives", 0)))
        score_t = round(player.score_percent, 1)
        sname = player.skin_name if hasattr(player, "skin_name") else "Você"
        key = (sname, score_t, player.color, alive, player.kills, lives)

        if self._topbar_key != key or self._topbar_surf is None:
            self._topbar_key = key
            bar = self._top_bar_bg.copy()
            font_b = self.assets.font("body")
            font_s = self.assets.font("small")

            score_txt = font_b.render(f"{sname}: {score_t:.1f}%", True, player.color)
            bar.blit(score_txt, (14, 10))
            bar.blit(font_s.render(f"Vivos: {alive}", True, WHITE), (SCREEN_WIDTH // 2 - 40, 14))
            bar.blit(font_s.render(f"Eliminações: {player.kills}", True, YELLOW), (SCREEN_WIDTH // 2 + 60, 14))

            lbl = font_s.render("Vidas:", True, (255, 90, 110))
            total_w = lbl.get_width() + 8 + 4 * 22
            start_x = SCREEN_WIDTH - total_w - 14
            bar.blit(lbl, (start_x, 14))
            hx0 = start_x + lbl.get_width() + 14
            for i in range(4):
                _draw_heart(bar, hx0 + i * 22, 22, filled=(i < lives))

            # Botão de pausa só com o ícone ⏸ desenhado (sem texto)
            pygame.draw.rect(bar, (32, 42, 64), self.pause_btn_rect, border_radius=8)
            pygame.draw.rect(bar, (85, 130, 195), self.pause_btn_rect, 1, border_radius=8)
            bar_w, bar_h, gap = 4, 14, 4
            bx = self.pause_btn_rect.centerx - (bar_w * 2 + gap) // 2
            by = self.pause_btn_rect.centery - bar_h // 2
            pygame.draw.rect(bar, (225, 235, 250), (bx, by, bar_w, bar_h), border_radius=2)
            pygame.draw.rect(bar, (225, 235, 250), (bx + bar_w + gap, by, bar_w, bar_h), border_radius=2)
            self._topbar_surf = bar

        surface.blit(self._topbar_surf, (0, 0))

    # Ranking do lado da tela
    def _ranking_rows(self, session) -> list:
        """Até 9 linhas, jogador sempre visível (mesmo morto/abaixo do 9º,
        na posição real dele)."""
        ranked = sorted(
            [e for e in session.entities if e.alive or e is session.player],
            key=lambda e: e.score_percent, reverse=True,
        )
        rows = [(i + 1, e) for i, e in enumerate(ranked[:9])]
        if session.player not in [e for _, e in rows] and session.player in ranked:
            pos = ranked.index(session.player) + 1
            rows = rows[:8] + [(pos, session.player)]
        return rows

    def _draw_ranking(self, surface: pygame.Surface, session) -> None:
        rows = self._ranking_rows(session)
        # Chave com nome/cor: sem isso, troca de nome/cor no LAN (e sessão
        # nova com mesmos ids/placares) reaproveitava o painel velho.
        key = tuple(
            (pos, e.id, e.name, tuple(e.color), round(e.score_percent, 1),
             int(getattr(e, "lives", 0)), e is session.player, e.alive,
             bool(getattr(e, "is_leader", False)))
            for pos, e in rows
        )
        panel_w = 230
        px      = SCREEN_WIDTH - panel_w - 10
        py      = 58

        if self._rank_key != key or self._rank_surf is None:
            self._rank_key = key
            row_h   = 20
            pad     = 10
            panel_h = pad + (len(rows) + 1) * row_h + pad

            panel = pygame.Surface((panel_w, panel_h), pygame.SRCALPHA)
            panel.fill((10, 12, 22, 210))
            pygame.draw.rect(panel, (55, 60, 100), (0, 0, panel_w, panel_h), 1, border_radius=4)

            font_xs = self.assets.font("tiny")
            hdr     = font_xs.render("RANKING", True, (160, 170, 220))
            panel.blit(hdr, (8, 4))

            pos_colors = [(255, 215, 0), (192, 192, 192), (205, 127, 50)]
            for i, (pos, e) in enumerate(rows):
                ry     = pad + (i + 1) * row_h
                pc     = pos_colors[pos - 1] if pos <= 3 else (140, 140, 140)
                is_you = (e is session.player)

                panel.blit(font_xs.render(f"#{pos}", True, pc), (6, ry))
                if getattr(e, "is_leader", False):
                    # mini coroa do líder no ranking
                    cx, cy = 35, ry + 8
                    pygame.draw.polygon(panel, (255, 200, 40), [
                        (cx - 6, cy + 4), (cx - 6, cy - 3), (cx - 3, cy),
                        (cx, cy - 6), (cx + 3, cy), (cx + 6, cy - 3),
                        (cx + 6, cy + 4)])
                elif pos == 1 and sprite_manager.is_real("ui.star"):
                    star = sprite_manager.get_scaled("ui.star", 12, 12)
                    panel.blit(star, (28, ry + 1))
                else:
                    pygame.draw.circle(panel, e.color, (34, ry + 7), 5)

                name = "VOCÊ" if is_you else e.name[:10]
                nc   = (255, 255, 100) if is_you else (220, 220, 220)
                panel.blit(font_xs.render(name, True, nc), (44, ry))

                lives_e = max(0, int(getattr(e, "lives", 0)))
                pct = font_xs.render(
                    f"{e.score_percent:.1f}%  {lives_e}v", True, (100, 210, 255)
                )
                panel.blit(pct, (panel_w - pct.get_width() - 8, ry))
            self._rank_surf = panel

        surface.blit(self._rank_surf, (px, py))

    # Painelzinho dos power-ups
    def _draw_powerup_panel(self, surface: pygame.Surface,
                             session) -> None:
        pu  = session.pu_manager
        fsm = self.assets.font("small")
        fxs = self.assets.font("tiny")
        # Slots dos dois itens em combo pulsam juntos (mesmo relógio).
        combo_kinds = frozenset(
            kind
            for combo_id in getattr(session.player, "active_combos", set())
            for kind in COMBO_DEFS[combo_id]["kinds"])
        pu.draw_hud(surface, fsm, fxs, SCREEN_WIDTH, SCREEN_HEIGHT,
                    stored_return=bool(getattr(session.player,
                                               "stored_return", False)),
                    combo_kinds=combo_kinds,
                    pulse_t=time.monotonic())

    # Painel de coleta separado por tipo (só do player)
    def _draw_collect_panel(self, surface: pygame.Surface, session) -> None:
        pu = session.pu_manager
        counts = getattr(pu, "collected_counts", None)
        if not counts:
            return
        from src.systems.powerups import POWERUP_DEFS
        kinds = list(POWERUP_DEFS.keys())
        key = (id(pu), pu.collect_version,
               tuple(int(counts.get(k, 0)) for k in kinds))
        panel_w = 168
        row_h = 18
        panel_h = 12 + len(kinds) * row_h + 8
        px, py = 8, SCREEN_HEIGHT - panel_h - 10

        if self._collect_key != key or self._collect_surf is None:
            self._collect_key = key
            font = self.assets.font("tiny")
            panel = pygame.Surface((panel_w, panel_h), pygame.SRCALPHA)
            panel.fill((10, 12, 22, 210))
            pygame.draw.rect(panel, (55, 70, 110), (0, 0, panel_w, panel_h), 1, border_radius=4)
            title = font.render("COLETADOS", True, (160, 175, 210))
            panel.blit(title, (8, 4))
            y = 18
            for kind in kinds:
                d = POWERUP_DEFS[kind]
                color = d.get("color", (200, 200, 200))
                label = d.get("label", kind)[:10]
                skey = d.get("sprite", "")
                n = int(counts.get(kind, 0))
                if kind == PU_RETURN:
                    # mini-placa com a âncora, igual ao item e ao slot
                    pygame.draw.circle(panel, (14, 32, 68), (14, y + 7), 7)
                    pygame.draw.circle(panel, color, (14, y + 7), 7, 1)
                    draw_anchor(panel, 14, y + 8, 6, color=color)
                elif skey and sprite_manager.is_real(skey):
                    icon = sprite_manager.get_scaled(skey, 14, 14)
                    panel.blit(icon, (7, y))
                else:
                    pygame.draw.circle(panel, color, (14, y + 7), 5)
                panel.blit(font.render(label, True, (220, 225, 235)), (25, y))
                num = font.render(str(n), True, YELLOW)
                panel.blit(num, (panel_w - num.get_width() - 8, y))
                y += row_h
            self._collect_surf = panel

        surface.blit(self._collect_surf, (px, py))

    # Selo com estado / nível
    def _draw_state_badge(self, surface: pygame.Surface,
                           session) -> None:
        key = (session.level, session.state_name)
        if self._badge_key != key or self._badge_surf is None:
            self._badge_key = key
            font = self.assets.font("small")
            txt = font.render(
                f"Nível {session.level}  •  {session.state_name}", True, (160, 185, 230)
            )
            badge = pygame.Surface((txt.get_width() + 14, txt.get_height() + 7), pygame.SRCALPHA)
            badge.fill((10, 12, 22, 185))
            badge.blit(txt, (7, 4))
            self._badge_surf = badge
        surface.blit(self._badge_surf, (8, 56))

    # Minimapa que fica sempre visível
    def _draw_minimap(self, surface: pygame.Surface, session) -> None:
        mm = self._mm_size
        mm_x = SCREEN_WIDTH - mm - 12
        mm_y = SCREEN_HEIGHT - mm - 100
        sc = mm / max(WORLD_WIDTH, WORLD_HEIGHT)

        sid = id(session)
        if self._mm_session_id != sid:
            self._mm_session_id = sid
            self._mm_version = -1
            outline = session.world.outline
            if len(outline) >= 3:
                self._mm_outline_pts = [
                    (int(x * sc) + mm_x, int(y * sc) + mm_y) for x, y in outline
                ]
            else:
                self._mm_outline_pts = []

        if self._mm_version != session.world.version and session._eagle_surf is not None:
            self._mm_version = session.world.version
            pygame.transform.scale(session._eagle_surf, (mm, mm), self._mm_terrain)

        surface.blit(self._mm_bg, (mm_x, mm_y))
        surface.blit(self._mm_terrain, (mm_x, mm_y))
        pygame.draw.rect(surface, (90, 120, 170), (mm_x, mm_y, mm, mm), 2, border_radius=4)

        if self._mm_outline_pts:
            pygame.draw.lines(surface, (150, 198, 255), True, self._mm_outline_pts, 1)

        for item in session.pu_manager.items:
            mx = int(item.x * sc) + mm_x
            my = int(item.y * sc) + mm_y
            if mm_x <= mx <= mm_x + mm and mm_y <= my <= mm_y + mm:
                skey = POWERUP_DEFS.get(item.kind, {}).get("sprite")
                if item.kind == PU_RETURN:
                    # item raro se destaca no minimapa: placa + âncora
                    pygame.draw.circle(surface, (14, 32, 68), (mx, my), 7)
                    pygame.draw.circle(surface, item.color, (mx, my), 7, 1)
                    draw_anchor(surface, mx, my + 1, 5, color=item.color)
                elif skey and sprite_manager.is_real(skey):
                    icon = sprite_manager.get_scaled(skey, 12, 12)
                    surface.blit(icon, (mx - 6, my - 6))
                else:
                    pygame.draw.circle(surface, item.color, (mx, my), 4)

        for e in session.entities:
            if not e.alive:
                continue
            mx = int(e.x * sc) + mm_x
            my = int(e.y * sc) + mm_y
            if not (mm_x <= mx <= mm_x + mm and mm_y <= my <= mm_y + mm):
                continue
            if e is session.player:
                # Anel pulsante pra achar o jogador no minimapa de relance.
                pulse = 6 + int(2.5 * (0.5 + 0.5 * math.sin(
                    pygame.time.get_ticks() / 280.0)))
                pygame.draw.circle(surface, (255, 230, 100), (mx, my), pulse, 2)
                pygame.draw.circle(surface, (255, 255, 255), (mx, my), 4)
                pygame.draw.circle(surface, (200, 200, 255), (mx, my), 4, 1)
            else:
                pygame.draw.circle(surface, (0, 0, 0), (mx, my), 3)
                pygame.draw.circle(surface, e.color, (mx, my), 2)

        surface.blit(self._minimap_lbl, (mm_x + 4, mm_y - 16))

    # Alertas e indicadores na tela
    @staticmethod
    def _danger_alpha(points: int, t: float = 0.0) -> int:
        # Graduado desde 5 pontos de rastro: fraco no começo, forte e
        # pulsante com a trilha longa (antes só aparecia depois de 15).
        if points < 5:
            return 0
        frac = min(1.0, (points - 5) / 25.0)
        base = 80 + 120 * frac
        pulse = 55 * frac * (math.sin(t) * 0.5 + 0.5)
        return int(min(255, base + pulse))

    def _draw_danger(self, surface: pygame.Surface, points: int = 16) -> None:
        t     = pygame.time.get_ticks() / 300.0
        alpha = self._danger_alpha(points, t)
        if alpha <= 0:
            return
        self._danger_surf.set_alpha(alpha)
        surface.blit(self._danger_surf, self._danger_surf.get_rect(center=(SCREEN_WIDTH // 2, 70)))

    def _draw_shield_indicator(self, surface: pygame.Surface,
                                session) -> None:
        if not session.pu_manager.shield_active:
            return
        t = pygame.time.get_ticks() / 300.0
        alpha = int(60 + 40 * math.sin(t))
        self._shield_border.set_alpha(alpha)
        surface.blit(self._shield_border, (0, 0))

    # Notificações que aparecem na tela
    def _draw_notifications(self, surface: pygame.Surface,
                             notifications: list) -> None:
        font = self.assets.font("body")
        for i, n in enumerate(notifications[-3:]):
            frac  = min(1.0, n["life"] / 2.5)
            alpha = int(frac * 255)
            key = (n["text"], tuple(n["color"]))
            cached = self._notif_cache.get(key)
            if cached is None:
                if len(self._notif_cache) >= 24:
                    self._notif_cache.clear()
                tsurf = font.render(n["text"], True, n["color"])
                bg = pygame.Surface((tsurf.get_width() + 22, tsurf.get_height() + 10), pygame.SRCALPHA)
                bg.fill((18, 20, 30, 190))
                cached = (tsurf, bg)
                self._notif_cache[key] = cached
            tsurf, bg = cached
            x = SCREEN_WIDTH // 2 - tsurf.get_width() // 2
            y = SCREEN_HEIGHT // 2 - 90 - i * 44
            bg.set_alpha(min(190, alpha))
            tsurf.set_alpha(alpha)
            surface.blit(bg, (x - 11, y - 5))
            surface.blit(tsurf, (x, y))

    # Banner rápido de ativação de combo: painelzinho no topo
    # central (abaixo do alerta de vulnerável), borda nas cores dos
    # dois itens, some sozinho com fade sem bloquear a partida.
    def _draw_combo_banner(self, surface: pygame.Surface,
                           banner: dict) -> None:
        key = (banner["text"], banner["colors"])
        surf = self._combo_banner_cache.get(key)
        if surf is None:
            if len(self._combo_banner_cache) >= 16:
                self._combo_banner_cache.clear()
            font = self.assets.font("small")
            color1, color2 = banner["colors"]
            txt = font.render(banner["text"], True, (245, 240, 220))
            pad_x, pad_y = 30, 9
            w = txt.get_width() + pad_x * 2
            h = txt.get_height() + pad_y * 2
            surf = pygame.Surface((w, h), pygame.SRCALPHA)
            draw_panel(surf, surf.get_rect(), bg=(14, 32, 68, 238),
                       border=color1, radius=12, shadow_offset=0)
            # segunda cor por dentro: assinatura dos dois itens
            pygame.draw.rect(surf, color2, surf.get_rect().inflate(-6, -6),
                             2, border_radius=9)
            # bolinhas dos dois itens nas pontas
            pygame.draw.circle(surf, color1, (16, h // 2), 6)
            pygame.draw.circle(surf, color2, (w - 16, h // 2), 6)
            surf.blit(txt, (w // 2 - txt.get_width() // 2,
                            h // 2 - txt.get_height() // 2))
            self._combo_banner_cache[key] = surf
        life = max(0.0, banner["life"])
        total = max(0.01, banner.get("total", life))
        elapsed = total - life
        alpha = int(255 * max(0.0, min(1.0, life / 0.4, elapsed / 0.12)))
        surf.set_alpha(alpha)
        x = SCREEN_WIDTH // 2 - surf.get_width() // 2
        surface.blit(surf, (x, 112))

    # Pop-up rápido que ensina a consumir o Retorno: painelzinho
    # inferior central, acima dos slots de efeito, sem cobrir ranking,
    # minimapa, COLETADOS nem o slot RETORNO. Some sozinho com fade.
    def _draw_return_popup(self, surface: pygame.Surface, popup: dict) -> None:
        text = popup["text"]
        surf = self._return_popup_cache.get(text)
        if surf is None:
            if len(self._return_popup_cache) >= 8:
                self._return_popup_cache.clear()
            font = self.assets.font("small")
            color = POWERUP_DEFS[PU_RETURN]["color"]
            # Quebra o texto em linhas de até ~500 px (o aviso de
            # coleta é longo demais pra uma linha só).
            max_w = 500
            lines: list = []
            cur = ""
            for word in text.split():
                trial = f"{cur} {word}".strip()
                if cur and font.size(trial)[0] > max_w:
                    lines.append(cur)
                    cur = word
                else:
                    cur = trial
            if cur:
                lines.append(cur)
            line_surfs = [font.render(ln, True, (245, 240, 220))
                          for ln in lines]
            text_w = max(s.get_width() for s in line_surfs)
            line_h = line_surfs[0].get_height() + 2
            icon_w = 34
            pad_x, pad_y = 14, 10
            w = icon_w + text_w + pad_x * 2
            h = max(44, line_h * len(line_surfs) + pad_y * 2)
            surf = pygame.Surface((w, h), pygame.SRCALPHA)
            draw_panel(surf, surf.get_rect(), bg=(14, 32, 68, 238),
                       border=color, radius=12, shadow_offset=0)
            # mini-placa com a âncora, igual ao item no mundo
            pygame.draw.circle(surf, (10, 22, 52),
                               (pad_x + 12, h // 2), 15)
            pygame.draw.circle(surf, color, (pad_x + 12, h // 2), 15, 2)
            draw_anchor(surf, pad_x + 12, h // 2 + 1, 11, color=color)
            ty = (h - line_h * len(line_surfs)) // 2
            for ls in line_surfs:
                surf.blit(ls, (pad_x + icon_w, ty))
                ty += line_h
            self._return_popup_cache[text] = surf
        life = max(0.0, popup["life"])
        total = max(0.01, popup.get("total", life))
        elapsed = total - life
        # Fade-in rápido e fade-out no último meio segundo, igual ao
        # espírito das notificações (que somem proporcional à vida).
        alpha = int(255 * max(0.0, min(1.0, life / 0.5, elapsed / 0.15)))
        surf.set_alpha(alpha)
        x = SCREEN_WIDTH // 2 - surf.get_width() // 2
        y = SCREEN_HEIGHT - 64 - surf.get_height()
        surface.blit(surf, (x, y))

    # Tela de pausa
    def _draw_pause(self, surface: pygame.Surface) -> None:
        surface.blit(self._pause_overlay, (0, 0))
