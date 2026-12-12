"""
skin_editor.py — editor da skin personalizada (pixel art 16x16)
================================================================
É aqui que o jogador desenha a própria skin. A fonte da verdade é
progresso/skin_personalizada/custom_skin.png (autosave do editor,
card PERSONALIZADA e prévia leem de lá). O caminho antigo
assets/sprites/players/custom_skin.png é só espelho pro
sprite_manager (sprites.json aponta skin.custom pra lá e o arquivo
precisa existir pro validate_assets): sincronizado na inicialização
e a cada salvamento, e fonte da migração de quem já tinha desenho.
"""

from __future__ import annotations
from collections import deque
from pathlib import Path
from typing import Optional
import pygame

from src.config.game_config import BG_COLOR, CELL_SIZE, GRID_COLOR, PLAYER_RADIUS, TRAIL_WIDTH
from src.systems import progresso
from src.systems.sprite_manager import sprite_manager
from src.ui.autosave import notify_autosave
from src.ui.ui_theme import draw_panel, draw_button, fit_text, wrap_text

_ROOT = Path(__file__).resolve().parent.parent.parent
CUSTOM_SKIN_PATH = progresso.skin_path()
LEGACY_CUSTOM_SKIN_PATH = _ROOT / "assets" / "sprites" / "players" / "custom_skin.png"
CUSTOM_SKIN_WARNING = "Para usar a skin personalizada, primeiro você precisa desenhá-la!"
CUSTOM_SKIN_WARNING_MS = 2000
# Azul de sempre quando ainda não há desenho (card/prévia sem pintura).
CUSTOM_SKIN_FALLBACK = (70, 170, 255)


def dominant_skin_colors(surface: pygame.Surface):
    """Cores reais do desenho: (primária, secundária) ou None.

    Primária é a cor pintada mais frequente (alfa > 20) e secundária a
    segunda mais frequente — são essas que rastro e território herdam
    em partida. Antes era a média dos pixels, que inventava uma cor
    que não existe no desenho (vermelho + roxo virava rosa-choque).
    Empate de frequência desempata pela cor mais saturada e depois
    pela primeira na varredura, pra ser determinístico. Desenho de uma
    cor só: secundária é a primária escurecida (-50), como nas skins
    padrão. Sem nada pintado devolve None.
    """
    counts: dict[tuple[int, int, int], list[int]] = {}
    order = 0
    for y in range(surface.get_height()):
        for x in range(surface.get_width()):
            c = surface.get_at((x, y))
            if c.a > 20:
                key = (c.r, c.g, c.b)
                entry = counts.get(key)
                if entry is None:
                    counts[key] = [1, order]
                    order += 1
                else:
                    entry[0] += 1
    if not counts:
        return None
    ranked = sorted(
        counts.items(),
        key=lambda kv: (-kv[1][0], -(max(kv[0]) - min(kv[0])), kv[1][1]),
    )
    primary = ranked[0][0]
    if len(ranked) > 1:
        secondary = ranked[1][0]
    else:
        secondary = tuple(max(0, c - 50) for c in primary)
    return primary, secondary


def _png_is_drawn(path: Path) -> bool:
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


def _copy_atomic(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(f".{dst.name}.tmp")
    tmp.write_bytes(src.read_bytes())
    tmp.replace(dst)


def ensure_custom_skin_migrated() -> bool:
    """Sincroniza a skin entre progresso/ (verdade) e assets/ (espelho).

    - progresso/ com desenho: espelha pra assets/ se estiver diferente
      (é de lá que o sprite_manager carrega skin.custom em partida).
    - progresso/ sem desenho e assets/ com desenho antigo: migra pra
      progresso/, pra quem já desenhou não perder a skin.
    Escrita atômica (temporário + replace). Devolve True se copiou.
    """
    try:
        if _png_is_drawn(CUSTOM_SKIN_PATH):
            if (not LEGACY_CUSTOM_SKIN_PATH.is_file()
                    or LEGACY_CUSTOM_SKIN_PATH.read_bytes()
                    != CUSTOM_SKIN_PATH.read_bytes()):
                _copy_atomic(CUSTOM_SKIN_PATH, LEGACY_CUSTOM_SKIN_PATH)
                sprite_manager.load_config()
                return True
            return False
        if not _png_is_drawn(LEGACY_CUSTOM_SKIN_PATH):
            return False
        _copy_atomic(LEGACY_CUSTOM_SKIN_PATH, CUSTOM_SKIN_PATH)
        sprite_manager.load_config()
        return True
    except OSError:
        return False


def custom_skin_is_drawn(path: Path = CUSTOM_SKIN_PATH) -> bool:
    """Vê se já tem algum desenho salvo de verdade.

    Só o PNG existir não resolve: se ele estiver vazio, quebrado ou todo
    transparente, pro jogo é igual a ninguém ter desenhado nada. No
    caminho padrão, antes migra o desenho antigo de assets/ se preciso.
    """
    if Path(path) == CUSTOM_SKIN_PATH:
        ensure_custom_skin_migrated()
    return _png_is_drawn(Path(path))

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
        # Ferramenta ativa: "brush" pinta célula a célula (com arrasto),
        # "bucket" é o balde de tinta que preenche a região conectada.
        self.tool = "brush"
        self.surface = pygame.Surface((self.grid_size, self.grid_size), pygame.SRCALPHA)
        self._load_existing()

        self._grid_rect = pygame.Rect(0, 0, self.grid_size * self.cell_px, self.grid_size * self.cell_px)
        self._palette_rects: list[tuple[pygame.Rect, tuple[int, int, int]]] = []
        self._btn_rects: dict[str, pygame.Rect] = {}
        self._warning_until_ms = 0
        self._undo_stack: list[pygame.Surface] = []
        self._last_cell: Optional[tuple[int, int]] = None
        self._stroke_erase = False
        # Versão do desenho: sobe a cada pincelada/balde/desfazer/limpar.
        # A prévia em partida usa isso pra saber quando precisa remontar
        # a cena, em vez de recalcular cor média e sprite a cada frame.
        self._version = 0
        self._preview_cache: Optional[tuple[int, tuple[int, int], pygame.Surface]] = None
        self._preview_rect = pygame.Rect(0, 0, 0, 0)

    def show_warning(self) -> None:
        # Aqui só anota o prazo; quem desenha fica de olho no relógio a cada frame.
        # Desse jeito o aviso some sozinho, sem travar o loop nem os cliques.
        self._warning_until_ms = pygame.time.get_ticks() + CUSTOM_SKIN_WARNING_MS

    def warning_visible(self, now_ms: Optional[int] = None) -> bool:
        now = pygame.time.get_ticks() if now_ms is None else now_ms
        return now < self._warning_until_ms

    def _load_existing(self) -> None:
        ensure_custom_skin_migrated()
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
        self._version += 1

    def _flood_fill(self, cell: tuple[int, int], erase: bool = False) -> bool:
        """Balde de tinta: preenche a região conectada da mesma cor.

        Só vizinhos ortogonais (cima/baixo/esquerda/direita), igual ao
        Paint. Iterativo com deque: a grade é só 16x16, mas recursão
        aqui seria pedir pra estourar a pilha numa região grande.
        Cor alvo igual à nova não faz nada — nem entra no Ctrl+Z.
        Devolve True se preencheu alguma coisa.
        """
        target = self.surface.get_at(cell)
        new = (0, 0, 0, 0) if (erase or self.eraser) else (*self.selected_color, 255)
        if tuple(target) == new:
            return False
        # Um passo só no histórico: desfazer volta o preenchimento inteiro.
        self._push_undo()
        stack = deque([cell])
        while stack:
            x, y = stack.pop()
            if self.surface.get_at((x, y)) != target:
                continue
            self.surface.set_at((x, y), new)
            if x > 0:
                stack.append((x - 1, y))
            if x < self.grid_size - 1:
                stack.append((x + 1, y))
            if y > 0:
                stack.append((x, y - 1))
            if y < self.grid_size - 1:
                stack.append((x, y + 1))
        self._version += 1
        return True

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
        self._version += 1
        return True

    def save(self) -> None:
        """Autosave da skin em progresso/skin_personalizada/ (atômico)."""
        CUSTOM_SKIN_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = CUSTOM_SKIN_PATH.with_name(f".{CUSTOM_SKIN_PATH.name}.tmp.png")
        pygame.image.save(self.surface, str(tmp))
        tmp.replace(CUSTOM_SKIN_PATH)
        try:
            _copy_atomic(CUSTOM_SKIN_PATH, LEGACY_CUSTOM_SKIN_PATH)
        except OSError:
            pass  # espelho falhou: progresso/ continua sendo a verdade
        sprite_manager.load_config()
        notify_autosave()

    def _set_tool(self, tool: str) -> None:
        if tool != self.tool:
            self.tool = tool
            self._last_cell = None
            if self.audio:
                self.audio.play("tap")

    def _skin_colors(self):
        """(primária, secundária, tem_desenho) do desenho atual.

        Cores dominantes reais do desenho (dominant_skin_colors),
        igualzinho ao que a seleção de skins calcula em
        menus._visible_skins — é o que rastro e território herdam em
        partida. Sem nada pintado cai no azul padrão.
        """
        colors = dominant_skin_colors(self.surface)
        if colors is None:
            fallback = CUSTOM_SKIN_FALLBACK
            return fallback, tuple(max(0, c - 50) for c in fallback), False
        return colors[0], colors[1], True

    def _preview_scene(self, size: tuple[int, int]) -> pygame.Surface:
        """Monta a ceninha da prévia: território, rastro e cabeça.

        Mesma receita do jogo, só ampliada: fundo BG_COLOR com grade,
        território na cor primária escurecida (-35, igual ao overlay),
        rastro em 3 passadas (secundária do desenho, primária, núcleo
        +50) e cabeça = sprite recortado em círculo, igual ao
        Entity.draw.
        Fica em cache por versão do desenho: editar qualquer célula
        remonta a cena no frame seguinte.
        """
        cached = self._preview_cache
        if cached is not None and cached[0] == self._version and cached[1] == size:
            return cached[2]
        w, h = size
        scene = pygame.Surface((w, h), pygame.SRCALPHA)
        scene.fill(BG_COLOR)
        scale = 2.2  # ampliação da prévia em relação à partida (1x)
        step = max(12, int(CELL_SIZE * 4 * scale))
        for gx in range(0, w, step):
            pygame.draw.line(scene, GRID_COLOR, (gx, 0), (gx, h))
        for gy in range(0, h, step):
            pygame.draw.line(scene, GRID_COLOR, (0, gy), (w, gy))

        prim, secondary, has_drawing = self._skin_colors()
        territory = tuple(max(0, c - 35) for c in prim)
        core = tuple(min(255, c + 50) for c in prim)

        cy = h // 2
        # Área conquistada à esquerda, rastro saindo dela até a cabeça.
        terr = pygame.Rect(16, cy - 32, 196, 64)
        pygame.draw.rect(scene, territory, terr, border_radius=16)
        head_c = (min(w - 44, 452), cy - 6)
        trail_pts = [
            (terr.right - 16, cy + 16),
            (300, cy + 16),
            (348, cy + 16),
            (380, head_c[1]),
            head_c,
        ]
        pygame.draw.lines(scene, secondary, False, trail_pts,
                          max(2, round((TRAIL_WIDTH + 4) * scale)))
        pygame.draw.lines(scene, prim, False, trail_pts,
                          max(2, round(TRAIL_WIDTH * scale)))
        pygame.draw.lines(scene, core, False, trail_pts,
                          max(1, round((TRAIL_WIDTH - 2) * scale)))

        # Cabeça: mesmo recorte circular e mesmo diâmetro do jogo
        # (PLAYER_RADIUS*2+6, igual ao sprite padrão), só ampliado.
        diam = max(4, int((PLAYER_RADIUS * 2 + 6) * scale))
        scaled = pygame.transform.smoothscale(self.surface, (diam, diam))
        circ = pygame.Surface((diam, diam), pygame.SRCALPHA)
        pygame.draw.circle(circ, (255, 255, 255, 255), (diam // 2, diam // 2), diam // 2)
        masked = scaled.copy()
        masked.blit(circ, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        scene.blit(masked, (head_c[0] - diam // 2, head_c[1] - diam // 2))
        if not has_drawing:
            # Nada pintado: na partida a cabeça ficaria invisível, então
            # a prévia mostra só o contorno de onde ela vai ficar.
            pygame.draw.circle(scene, (90, 105, 140), head_c, diam // 2, 2)

        # Cantos arredondados da ceninha, mesmo truque da máscara.
        mask = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.rect(mask, (255, 255, 255, 255), (0, 0, w, h), border_radius=8)
        scene.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)

        self._preview_cache = (self._version, size, scene)
        return scene

    def handle_event(self, event: pygame.event.Event) -> Optional[str]:
        if event.type == pygame.KEYDOWN:
            mods = getattr(event, "mod", 0) or pygame.key.get_mods()
            if event.key == pygame.K_z and (mods & pygame.KMOD_CTRL):
                if self.undo() and self.audio:
                    self.audio.play("tap")
                return None
            if event.key == pygame.K_p:
                self._set_tool("brush")
                return None
            if event.key == pygame.K_b:
                self._set_tool("bucket")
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
                        if action == "brush":
                            self._set_tool("brush")
                        elif action == "bucket":
                            self._set_tool("bucket")
                        elif action == "eraser":
                            self.eraser = not self.eraser
                            if self.audio:
                                self.audio.play("tap")
                        elif action == "clear":
                            self._push_undo()
                            self.surface.fill((0, 0, 0, 0))
                            self._version += 1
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
                cell = self._cell_at(event.pos)
                if cell is not None:
                    if self.tool == "bucket":
                        # Balde é clique único, sem arrasto: não arma
                        # _last_cell, então o MOUSEMOTION não pinta depois.
                        if self._flood_fill(cell, erase=False) and self.audio:
                            self.audio.play("tap")
                    else:
                        self._push_undo()
                        self._stroke_erase = False
                        self._last_cell = None
                        self._paint_line(event.pos, erase=False)
            elif event.button == 3:
                cell = self._cell_at(event.pos)
                if cell is not None:
                    if self.tool == "bucket":
                        # Botão direito com balde apaga a região inteira,
                        # igual ao pincel com botão direito apaga célula.
                        if self._flood_fill(cell, erase=True) and self.audio:
                            self.audio.play("tap")
                    else:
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

        pw = min(640, max(560, sw - 48))
        ph = min(560, max(500, sh - 48))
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
        by = ry + 128
        tool_w = (bw - 8) // 2
        self._btn_rects = {
            "brush":  pygame.Rect(rx, by, tool_w, 38),
            "bucket": pygame.Rect(rx + tool_w + 8, by, bw - tool_w - 8, 38),
            "eraser": pygame.Rect(rx, by + 48, bw, 38),
            "clear":  pygame.Rect(rx, by + 96, bw, 38),
            "save":   pygame.Rect(rx, by + 152, bw, 42),
            "cancel": pygame.Rect(rx, by + 204, bw, 38),
        }
        mouse = pygame.mouse.get_pos()
        down = pygame.mouse.get_pressed()[0]
        font_s = self.assets.font("small")
        # Ferramenta ativa ganha borda dourada, igual à cor selecionada
        # na paleta: dá pra ver de longe qual tá valendo.
        btns = [
            ("brush",  "Pincel (P)", (55, 68, 102), (245, 200, 75) if self.tool == "brush" else (150, 165, 200)),
            ("bucket", "Balde (B)",  (55, 68, 102), (245, 200, 75) if self.tool == "bucket" else (150, 165, 200)),
            ("eraser", "Borracha" + (" (ON)" if self.eraser else ""), (55, 68, 102), (245, 200, 75)),
            ("clear",  "Limpar",                                     (95, 55, 65),  (220, 110, 120)),
            ("save",   "Salvar Skin",                                (34, 128, 76), (72, 204, 134)),
            ("cancel", "Voltar",                                     (55, 62, 84),  (150, 165, 200)),
        ]
        for key, txt, bg, bd in btns:
            r = self._btn_rects[key]
            hov = r.collidepoint(mouse)
            draw_button(surface, r, txt, font_s, bg=bg, border=bd, hovered=hov, pressed=hov and down, radius=8)

        # Prévia em partida: território + rastro + cabeça, atualizando
        # a cada edição (a cena remonta quando a versão do desenho muda).
        label = fit_text(font_s, "Prévia em partida", (247, 238, 214), pw - 56)
        surface.blit(label, (card.x + 28, card.y + 402))
        self._preview_rect = pygame.Rect(card.x + 28, card.bottom - 116, pw - 56, 92)
        surface.blit(self._preview_scene(self._preview_rect.size),
                     self._preview_rect.topleft)
        pygame.draw.rect(surface, (45, 70, 115), self._preview_rect, 1, border_radius=8)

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
