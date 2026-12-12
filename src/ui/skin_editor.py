"""
skin_editor.py — editor da skin personalizada (pixel art 16x16)
================================================================
É aqui que o jogador desenha a própria skin e salva ela em
assets/sprites/players/custom_skin.png.
"""

from __future__ import annotations
from pathlib import Path
from typing import Optional
import pygame

from src.systems.sprite_manager import sprite_manager
from src.ui.ui_theme import draw_panel, draw_button, fit_text, wrap_text

_ROOT = Path(__file__).resolve().parent.parent.parent
CUSTOM_SKIN_PATH = _ROOT / "assets" / "sprites" / "players" / "custom_skin.png"
CUSTOM_SKIN_WARNING = "Para usar a skin personalizada, primeiro você precisa desenhá-la!"
CUSTOM_SKIN_WARNING_MS = 2000


def custom_skin_is_drawn(path: Path = CUSTOM_SKIN_PATH) -> bool:
    """Vê se já tem algum desenho salvo de verdade.

    Só o PNG existir não resolve: se ele estiver vazio, quebrado ou todo
    transparente, pro jogo é igual a ninguém ter desenhado nada.
    """
    try:
        if not path.is_file() or path.stat().st_size == 0:
            return False
        img = pygame.image.load(str(path))
    except (OSError, pygame.error):
        return False
    return any(
        img.get_at((x, y)).a > 0
        for y in range(img.get_height())
        for x in range(img.get_width())
    )

PALETTE = [
    (255, 255, 255), (11, 31, 68),   (245, 200, 75), (214, 69, 69),
    (40, 130, 205),  (63, 168, 98),  (255, 165, 0),  (180, 90, 255),
    (255, 100, 180), (50, 210, 210), (140, 85, 45),  (30, 30, 38),
]


class CustomSkinEditor:
    """Editor de pixel art 16x16 que vive dentro da seleção de skins."""

    def __init__(self, assets, audio=None) -> None:
        self.assets = assets
        self.audio = audio
        self.grid_size = 16
        self.cell_px = 20
        self.selected_color = PALETTE[2]
        self.eraser = False
        self.surface = pygame.Surface((self.grid_size, self.grid_size), pygame.SRCALPHA)
        self._load_existing()

        self._grid_rect = pygame.Rect(0, 0, self.grid_size * self.cell_px, self.grid_size * self.cell_px)
        self._palette_rects: list[tuple[pygame.Rect, tuple[int, int, int]]] = []
        self._btn_rects: dict[str, pygame.Rect] = {}
        self._warning_until_ms = 0
        self._undo_stack: list[pygame.Surface] = []
        self._last_cell: Optional[tuple[int, int]] = None
        self._stroke_erase = False

    def show_warning(self) -> None:
        # Aqui só anota o prazo; quem desenha fica de olho no relógio a cada frame.
        # Desse jeito o aviso some sozinho, sem travar o loop nem os cliques.
        self._warning_until_ms = pygame.time.get_ticks() + CUSTOM_SKIN_WARNING_MS

    def warning_visible(self, now_ms: Optional[int] = None) -> bool:
        now = pygame.time.get_ticks() if now_ms is None else now_ms
        return now < self._warning_until_ms

    def _load_existing(self) -> None:
        if CUSTOM_SKIN_PATH.is_file():
            try:
                img = pygame.image.load(str(CUSTOM_SKIN_PATH))
                self.surface = pygame.transform.smoothscale(img, (self.grid_size, self.grid_size))
                return
            except pygame.error:
                pass
        self.surface.fill((0, 0, 0, 0))
        pygame.draw.rect(self.surface, (40, 130, 205, 255), (2, 2, 12, 12))
        pygame.draw.rect(self.surface, (11, 31, 68, 255), (5, 5, 2, 3))
        pygame.draw.rect(self.surface, (11, 31, 68, 255), (9, 5, 2, 3))

    def _cell_at(self, pos: tuple[int, int]) -> Optional[tuple[int, int]]:
        gx = (pos[0] - self._grid_rect.x) // self.cell_px
        gy = (pos[1] - self._grid_rect.y) // self.cell_px
        if 0 <= gx < self.grid_size and 0 <= gy < self.grid_size:
            return (int(gx), int(gy))
        return None

    def _paint_cell(self, cell: tuple[int, int], erase: bool = False) -> None:
        col = (0, 0, 0, 0) if (erase or self.eraser) else (*self.selected_color, 255)
        self.surface.set_at(cell, col)

    def _paint_at(self, pos: tuple[int, int], erase: bool = False) -> None:
        cell = self._cell_at(pos)
        if cell is not None:
            self._paint_cell(cell, erase)

    def _paint_line(self, pos: tuple[int, int], erase: bool = False) -> None:
        """Arrastar rápido gerava buracos: o MOUSEMOTION pula células.
        Interpola do último ponto pintado até o atual (passos de 1 célula)."""
        cell = self._cell_at(pos)
        if cell is None:
            # Fora da grade: clampa pra borda, senão a linha some ao sair
            # e reentrar do outro lado.
            gx = min(self.grid_size - 1, max(0, (pos[0] - self._grid_rect.x) // self.cell_px))
            gy = min(self.grid_size - 1, max(0, (pos[1] - self._grid_rect.y) // self.cell_px))
            cell = (int(gx), int(gy))
        if self._last_cell is None:
            self._paint_cell(cell, erase)
        else:
            x0, y0 = self._last_cell
            steps = max(abs(cell[0] - x0), abs(cell[1] - y0), 1)
            for i in range(steps + 1):
                self._paint_cell(
                    (round(x0 + (cell[0] - x0) * i / steps),
                     round(y0 + (cell[1] - y0) * i / steps)), erase)
        self._last_cell = cell

    def _push_undo(self) -> None:
        self._undo_stack.append(self.surface.copy())
        if len(self._undo_stack) > 30:
            self._undo_stack.pop(0)

    def undo(self) -> bool:
        if not self._undo_stack:
            return False
        self.surface = self._undo_stack.pop()
        self._last_cell = None
        return True

    def save(self) -> None:
        CUSTOM_SKIN_PATH.parent.mkdir(parents=True, exist_ok=True)
        pygame.image.save(self.surface, str(CUSTOM_SKIN_PATH))
        sprite_manager.load_config()

    def handle_event(self, event: pygame.event.Event) -> Optional[str]:
        if event.type == pygame.KEYDOWN:
            mods = getattr(event, "mod", 0) or pygame.key.get_mods()
            if event.key == pygame.K_z and (mods & pygame.KMOD_CTRL):
                if self.undo() and self.audio:
                    self.audio.play("tap")
                return None
            if event.key == pygame.K_ESCAPE:
                return "close"
        if event.type == pygame.MOUSEBUTTONDOWN:
            if event.button == 1:
                for rect, col in self._palette_rects:
                    if rect.collidepoint(event.pos):
                        self.selected_color = col
                        self.eraser = False
                        if self.audio:
                            self.audio.play("tap")
                        return None
                for action, rect in self._btn_rects.items():
                    if rect.collidepoint(event.pos):
                        if action == "eraser":
                            self.eraser = not self.eraser
                            if self.audio:
                                self.audio.play("tap")
                        elif action == "clear":
                            self._push_undo()
                            self.surface.fill((0, 0, 0, 0))
                            if self.audio:
                                self.audio.play("click2")
                        elif action == "save":
                            self.save()
                            if self.audio:
                                self.audio.play("click")
                            return "saved"
                        elif action == "cancel":
                            if self.audio:
                                self.audio.play("click2")
                            return "close"
                        return None
                if self._cell_at(event.pos) is not None:
                    self._push_undo()
                    self._stroke_erase = False
                    self._last_cell = None
                    self._paint_line(event.pos, erase=False)
            elif event.button == 3:
                if self._cell_at(event.pos) is not None:
                    self._push_undo()
                    self._stroke_erase = True
                    self._last_cell = None
                    self._paint_line(event.pos, erase=True)
        elif event.type == pygame.MOUSEBUTTONUP and event.button in (1, 3):
            self._last_cell = None
        elif event.type == pygame.MOUSEMOTION:
            buttons = getattr(event, "buttons", None) or pygame.mouse.get_pressed()
            if buttons[0] and self._last_cell is not None:
                self._paint_line(event.pos, erase=self._stroke_erase)
            elif buttons[2] and self._last_cell is not None:
                self._paint_line(event.pos, erase=True)
        return None

    def draw(self, surface: pygame.Surface) -> None:
        sw, sh = surface.get_size()
        overlay = pygame.Surface((sw, sh), pygame.SRCALPHA)
        overlay.fill((6, 14, 30, 190))
        surface.blit(overlay, (0, 0))

        pw = min(580, max(360, sw - 48))
        ph = min(460, max(360, sh - 48))
        card = pygame.Rect((sw - pw) // 2, (sh - ph) // 2, pw, ph)
        draw_panel(surface, card, radius=16)

        title = fit_text(self.assets.font("title_sm"), "DESENHAR SKIN (16x16)", (247, 238, 214), pw - 40)
        surface.blit(title, (card.centerx - title.get_width() // 2, card.y + 18))

        self._grid_rect.topleft = (card.x + 28, card.y + 68)
        pygame.draw.rect(surface, (20, 36, 72), self._grid_rect)
        for y in range(self.grid_size):
            for x in range(self.grid_size):
                r = pygame.Rect(
                    self._grid_rect.x + x * self.cell_px,
                    self._grid_rect.y + y * self.cell_px,
                    self.cell_px,
                    self.cell_px,
                )
                c = self.surface.get_at((x, y))
                if c.a > 0:
                    pygame.draw.rect(surface, (c.r, c.g, c.b), r)
                pygame.draw.rect(surface, (45, 70, 115), r, 1)
        pygame.draw.rect(surface, (245, 200, 75), self._grid_rect, 2)

        # Paleta e botões ficam do lado direito
        rx = self._grid_rect.right + 24
        ry = self._grid_rect.y
        self._palette_rects = []
        for idx, col in enumerate(PALETTE):
            cx = rx + (idx % 4) * 38
            cy = ry + (idx // 4) * 38
            pr = pygame.Rect(cx, cy, 32, 32)
            self._palette_rects.append((pr, col))
            pygame.draw.rect(surface, col, pr, border_radius=6)
            bd = (245, 200, 75) if (not self.eraser and self.selected_color == col) else (11, 31, 68)
            pygame.draw.rect(surface, bd, pr, 3 if bd == (245, 200, 75) else 1, border_radius=6)

        bw = max(120, card.right - rx - 24)
        by = ry + 132
        self._btn_rects = {
            "eraser": pygame.Rect(rx, by, bw, 38),
            "clear":  pygame.Rect(rx, by + 48, bw, 38),
            "save":   pygame.Rect(rx, by + 104, bw, 42),
            "cancel": pygame.Rect(rx, by + 154, bw, 38),
        }
        mouse = pygame.mouse.get_pos()
        down = pygame.mouse.get_pressed()[0]
        font_s = self.assets.font("small")
        btns = [
            ("eraser", "Borracha" + (" (ON)" if self.eraser else ""), (55, 68, 102), (245, 200, 75)),
            ("clear",  "Limpar",                                     (95, 55, 65),  (220, 110, 120)),
            ("save",   "Salvar Skin",                                (34, 128, 76), (72, 204, 134)),
            ("cancel", "Voltar",                                     (55, 62, 84),  (150, 165, 200)),
        ]
        for key, txt, bg, bd in btns:
            r = self._btn_rects[key]
            hov = r.collidepoint(mouse)
            draw_button(surface, r, txt, font_s, bg=bg, border=bd, hovered=hov, pressed=hov and down, radius=8)

        if self.warning_visible():
            self._draw_warning(surface)

    def _draw_warning(self, surface: pygame.Surface) -> None:
        sw, sh = surface.get_size()
        shade = pygame.Surface((sw, sh), pygame.SRCALPHA)
        shade.fill((3, 8, 22, 120))
        surface.blit(shade, (0, 0))

        font = self.assets.font("title_sm")
        popup_w = min(920, max(360, sw - 64))
        lines = wrap_text(font, CUSTOM_SKIN_WARNING, popup_w - 72)
        line_h = font.get_linesize()
        popup_h = max(132, len(lines) * line_h + 56)
        popup = pygame.Rect((sw - popup_w) // 2, (sh - popup_h) // 2, popup_w, popup_h)
        draw_panel(
            surface, popup,
            bg=(11, 31, 68, 248), border=(245, 200, 75),
            radius=20, shadow_offset=8,
        )
        y = popup.centery - (len(lines) * line_h) // 2
        for line in lines:
            text = fit_text(font, line, (247, 238, 214), popup_w - 72)
            surface.blit(text, (popup.centerx - text.get_width() // 2, y))
            y += line_h
