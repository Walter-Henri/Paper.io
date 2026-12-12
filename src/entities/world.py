"""
world.py do PAPERWORLDS, v1.3.41
=============================================================================
Pra que serve:
    Cuida da grade de território do mundo (ownership grid).
    Dá pra ler, escrever, contar e capturar área por aqui.

O que foi corrigido na v1.3.16:
    BUG-1 — claim_polygon tava lento:
        · wall_paint já vem pré-alocado em self._buf_c (nada de criar bytearray de 777kB a cada claim)
        · barrier_base reaproveita o barrier que já foi calculado (sem rasterizar de novo)
        · claim_enclosed_area agora já recebe o barrier pronto → o ThreadPoolExecutor
            consegue chamar sem brigar (cada worker tem seu World ou um barrier isolado)

    BUG-4 — barreira com efeito serrote:
        · _clearance_ok saiu, entrou _near_wall (distância de verdade até a parede)
        · slide_sign só zera quando o personagem se afasta ≥ SLIDE_RELEASE_PX
            da barreira, e some aquela oscilação 0↔±1 que mexia na velocidade
        · _walk_safe anda com passo adaptativo: 1px colado nas fronteiras, 4px no espaço livre
        · posição final clampada com margem SLIDE_MARGIN_PX pra não ficar oscilando

    Andando pelo mapa:
        · resolve_motion estabilizado tanto pro mapa retangular quanto pro contorno de estado
        · sem catapultagem, sem OOB, deslizando macio a 1.5× a velocidade base

    Conquista (do jeito da v1.3.14, mantido):
        · wall_flood só usa a barreira da trilha (sem owner_id → nada de ilhamento falso)
        · claim idempotente (rodar a 2ª passagem devolve 0)
        · _counts sempre batendo com o grid
=============================================================================
"""

from __future__ import annotations

import logging
import math
from collections import deque
from typing import List, Optional, Set, Tuple

import numpy as np

logger = logging.getLogger(__name__)

from src.config.game_config import (
    CELL_SIZE, WORLD_COLS, WORLD_ROWS,
    RESPAWN_CLEAR_RADIUS_CELLS,
)
from src.systems.territory_fill import (
    barrier_to_local,
    closed_polygon,
    compute_claim_mask,
    find_enclosed_territory_holes,
    polygon_mask_world,
)

# quanto acelera deslizando colado na barreira
WALL_SLIDE_SPEED_MULT: float = 1.5

# folguinha mínima entre o centro do personagem e a borda (px)
# fica baixinha (1.0px) de propósito, senão a posição oscila
SLIDE_MARGIN_PX: float = 1.0

# quantos px o personagem tem que se afastar da parede
# pra gente zerar o slide_sign (histerese — segura a oscilação)
SLIDE_RELEASE_PX: float = 10.0

# a partir daqui, em px, já conta como "perto da parede"
SLIDE_ENTER_PX: float = 4.0

# maior passo por volta do _walk_safe quando tá tudo livre
_WALK_STEP_FAR: float = 4.0
# maior passo quando tá perto da fronteira
_WALK_STEP_NEAR: float = 1.0
# abaixo dessa distância, vai no passo fininho
_WALK_NEAR_DIST: float = 6.0


class World:
    def __init__(self) -> None:
        self.cols        = WORLD_COLS
        self.rows        = WORLD_ROWS
        self.cell        = CELL_SIZE
        self._grid_np    = np.zeros((self.rows, self.cols), dtype=np.int16)
        self.grid        = self._grid_np.ravel()
        self.total_cells = self.cols * self.rows
        self.arena_cells = self.total_cells
        self._play_np    = np.ones((self.rows, self.cols), dtype=np.uint8)
        self.playable    = self._play_np.ravel()
        self.has_mask    = False
        self.outline:    List[Tuple[float, float]] = []
        self._outline_segs: List[Tuple[float, float, float, float, float, float, float, float, float, float, float]] = []
        self._outline_lengths: List[float] = []
        self._counts:    dict = {0: self.total_cells}
        self.version:    int = 0
        self._dirty_bbox: Optional[Tuple[int, int, int, int]] = (0, 0, self.cols - 1, self.rows - 1)
        # bbox acumulada pra rede, separada da de renderização: o _sync_render_caches
        # consome o _dirty_bbox no draw e apagaria o diff antes do host mandar.
        self._net_dirty_bbox: Optional[Tuple[int, int, int, int]] = (0, 0, self.cols - 1, self.rows - 1)
        self.last_claimed_cells: Set[Tuple[int, int]] = set()

    def _mark_dirty(self, min_x: int, min_y: int, max_x: int, max_y: int) -> None:
        self.version += 1
        if self._dirty_bbox is None:
            self._dirty_bbox = (min_x, min_y, max_x, max_y)
        else:
            ox0, oy0, ox1, oy1 = self._dirty_bbox
            self._dirty_bbox = (
                min(ox0, min_x), min(oy0, min_y),
                max(ox1, max_x), max(oy1, max_y),
            )
        if self._net_dirty_bbox is None:
            self._net_dirty_bbox = (min_x, min_y, max_x, max_y)
        else:
            ox0, oy0, ox1, oy1 = self._net_dirty_bbox
            self._net_dirty_bbox = (
                min(ox0, min_x), min(oy0, min_y),
                max(ox1, max_x), max(oy1, max_y),
            )

    def pop_net_dirty_bbox(self):
        bbox = self._net_dirty_bbox
        self._net_dirty_bbox = None
        return bbox

    @staticmethod
    def _rle_encode_grid(grid_slice) -> list:
        """RLE linha a linha (não atravessa de linha): [[owner, run], ...], prontinho pra JSON."""
        out = []
        for row in grid_slice:
            prev = None; run = 0
            for v in row.tolist():
                v = int(v)
                if v == prev:
                    run += 1
                else:
                    if prev is not None:
                        out.append([prev, run])
                    prev, run = v, 1
            if prev is not None:
                out.append([prev, run])
        return out

    def grid_patch(self, bbox) -> Optional[dict]:
        if bbox is None:
            return None
        x0, y0, x1, y1 = bbox
        sl = self._grid_np[y0:y1 + 1, x0:x1 + 1]
        return {"x0": int(x0), "y0": int(y0), "x1": int(x1), "y1": int(y1),
                "w": int(x1 - x0 + 1), "h": int(y1 - y0 + 1),
                "rle": self._rle_encode_grid(sl)}

    def grid_full_patch(self) -> dict:
        return self.grid_patch((0, 0, self.cols - 1, self.rows - 1))

    def apply_grid_patch(self, patch: dict) -> None:
        """Aplica o patch RLE que veio do host. Mexe no _counts pela diferença (sem
        recontar o mundo todo) e marca dirty pra renderizar. Não encosta no _net_dirty."""
        import numpy as _np
        x0, y0, w, h = int(patch["x0"]), int(patch["y0"]), int(patch["w"]), int(patch["h"])
        arr = _np.zeros((h, w), dtype=_np.int16)
        idx = 0
        rle = patch["rle"]
        for ly in range(h):
            lx = 0
            while lx < w:
                owner, run = rle[idx]; idx += 1
                arr[ly, lx:lx + run] = int(owner)
                lx += run
        old = self._grid_np[y0:y0 + h, x0:x0 + w]
        if _np.array_equal(old, arr):
            return
        ovals, ocnts = _np.unique(old, return_counts=True)
        for ov, cnt in zip(ovals.tolist(), ocnts.tolist()):
            self._counts[ov] = max(0, self._counts.get(ov, 0) - int(cnt))
        nvals, ncnts = _np.unique(arr, return_counts=True)
        for nv, cnt in zip(nvals.tolist(), ncnts.tolist()):
            self._counts[nv] = self._counts.get(nv, 0) + int(cnt)
        self._grid_np[y0:y0 + h, x0:x0 + w] = arr
        # dirty de renderização na mão mesmo (sem encostar no _net_dirty_bbox)
        self.version += 1
        if self._dirty_bbox is None:
            self._dirty_bbox = (x0, y0, x0 + w - 1, y0 + h - 1)
        else:
            ox0, oy0, ox1, oy1 = self._dirty_bbox
            self._dirty_bbox = (min(ox0, x0), min(oy0, y0), max(ox1, x0 + w - 1), max(oy1, y0 + h - 1))

    def consume_dirty_bbox(self) -> Optional[Tuple[int, int, int, int]]:
        bbox = self._dirty_bbox
        self._dirty_bbox = None
        return bbox

    # ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~ #
    #  mexendo na grade                                                  #
    # ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~ #

    def _idx(self, cx: int, cy: int) -> int:
        return cy * self.cols + cx

    def in_bounds_cell(self, cx: int, cy: int) -> bool:
        return 0 <= cx < self.cols and 0 <= cy < self.rows

    def world_to_cell(self, x: float, y: float) -> Tuple[int, int]:
        return int(x // self.cell), int(y // self.cell)

    def get_owner(self, x: float, y: float) -> int:
        cx, cy = self.world_to_cell(x, y)
        if not self.in_bounds_cell(cx, cy):
            return -1
        return int(self._grid_np[cy, cx])

    def set_owner_cell(self, cx: int, cy: int, owner_id: int) -> None:
        if not self.in_bounds_cell(cx, cy):
            return
        if not self._play_np[cy, cx]:
            return
        old = int(self._grid_np[cy, cx])
        if old != owner_id:
            self._grid_np[cy, cx] = owner_id
            # nunca abaixo de zero: o contador não fica negativo nem se algum
            # caminho pintar uma célula cuja contagem não tinha sido registrada.
            self._counts[old]      = max(0, self._counts.get(old,      0) - 1)
            self._counts[owner_id] = self._counts.get(owner_id, 0) + 1
            self._mark_dirty(cx, cy, cx, cy)

    def is_playable_point(self, x: float, y: float) -> bool:
        cx, cy = self.world_to_cell(x, y)
        if not self.in_bounds_cell(cx, cy):
            return False
        return bool(self._play_np[cy, cx])

    def is_own_territory(self, x: float, y: float, owner_id: int) -> bool:
        return self.get_owner(x, y) == owner_id

    def count_owned(self, owner_id: int) -> int:
        return max(0, self._counts.get(owner_id, 0))

    def ownership_percent(self, owner_id: int) -> float:
        base = self.arena_cells or self.total_cells
        return (self.count_owned(owner_id) / base) * 100.0

    def transfer_owner(self, from_id: int, to_id: int) -> int:
        if from_id == to_id or from_id == 0 or to_id == 0:
            return 0
        mask = self._grid_np == from_id
        ys, xs = np.nonzero(mask)
        moved = int(ys.size)
        if moved:
            self._grid_np[mask] = to_id
            self._counts[from_id] = 0
            self._counts[to_id]   = self._counts.get(to_id, 0) + moved
            self._mark_dirty(int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()))
        return moved

    # ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~ #
    #  ANDANDO — resolve_motion (v1.3.17)                               #
    # ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~ #

    def resolve_motion(self, x: float, y: float,
                       vx: float, vy: float,
                       dt: float, radius: float,
                       slide_sign: int = 0) -> Tuple[float, float, int]:
        """
        Tenta mover a entidade de (x,y) com velocidade (vx,vy) por dt segundos.

        v1.3.16 — o conserto do serrote:
            · slide_sign com histerese: só zera afastado ≥ SLIDE_RELEASE_PX
            · acaba a oscilação 0↔±1 que mudava a velocidade a cada frame

        Devolve (nx, ny, new_slide_sign).
        new_slide_sign != 0 → quem chamou aplica o WALL_SLIDE_SPEED_MULT.
        """
        speed = math.hypot(vx, vy)
        if speed < 1e-4 or dt <= 0:
            return x, y, slide_sign

        nx = x + vx * dt
        ny = y + vy * dt

        # olha a distância até a parede pra histerese do slide_sign
        near = self._near_wall(x, y, SLIDE_ENTER_PX)

        if not near and slide_sign != 0:
            # já afastou o bastante pra soltar o deslize?
            far_enough = not self._near_wall(x, y, SLIDE_RELEASE_PX)
            if far_enough:
                slide_sign = 0

        # Reversão de input ao longo do contorno atualiza o slide_sign
        # mesmo quando o passo é livre: sem isso o sinal velho mandava no
        # próximo deslize (e no bônus de velocidade) contra o comando.
        if slide_sign != 0 and self.has_mask and len(self.outline) >= 3:
            _seg, _along, tx, ty, _ix, _iy, qx, qy = self._outline_hit(x, y)
            if math.hypot(x - qx, y - qy) < SLIDE_RELEASE_PX:
                ux, uy = vx / speed, vy / speed
                if (ux * tx + uy * ty) * slide_sign < -0.5:
                    slide_sign = -slide_sign

        # confere também o meio do passo: testando só o destino, a
        # entidade atravessava uma fenda não-jogável mais fina que o
        # passo (~3 px) sem ninguém perceber. O raio do corpo segue sem
        # margem extra — o rastro é desenhado no centro e tem que colar
        # na borda igualzinho ao Paper.io original.
        mx, my = (x + nx) * 0.5, (y + ny) * 0.5
        if (self.is_playable_point(nx, ny)
                and self.is_playable_point(mx, my)
                and not self._near_wall(nx, ny, SLIDE_MARGIN_PX)):
            # destino livre e com folga boa: anda normal
            return nx, ny, slide_sign

        # destino ruim ou perto demais da borda → desliza pelo contorno
        fx, fy, new_sign = self._slide_motion(x, y, vx, vy, dt, radius, slide_sign)
        return fx, fy, new_sign

    def _slide_motion(self, x: float, y: float,
                      vx: float, vy: float,
                      dt: float, radius: float,
                      slide_sign: int) -> Tuple[float, float, int]:
        """Desliza coladinho no contorno de verdade do mapa, sem pular a máscara."""
        speed = math.hypot(vx, vy)
        if speed < 1e-4:
            return x, y, 0

        if self.has_mask and len(self.outline) >= 3:
            return self._slide_on_outline(x, y, vx, vy, dt, slide_sign, speed)

        dist = speed * dt
        tx, ty, ix, iy = self._get_wall_axes(x, y, vx, vy)
        ux, uy = vx / speed, vy / speed
        if ux * tx + uy * ty < 0.0:
            tx, ty = -tx, -ty
        # sai da parede se a intenção é ir pra dentro e o passo tá livre.
        if ux * ix + uy * iy > 0.5 and self.is_playable_point(x + ux * dist, y + uy * dist):
            if not self._near_wall(x + ix * 8.0, y + iy * 8.0, 4.0):
                return x + ux * dist, y + uy * dist, 0
        if slide_sign == 0:
            prefer = 1 if ux * tx + uy * ty >= 0.0 else -1
        elif abs(ux * tx + uy * ty) > 0.5:
            # Input forte ao longo da parede (tx já alinhada a ele acima):
            # a reversão manda, não o slide_sign velho.
            prefer = 1
        else:
            prefer = slide_sign
        m, fx, fy = self._walk_safe(x, y, tx * prefer, ty * prefer, dist)
        if m < dist * 0.15:
            m2, fx2, fy2 = self._walk_safe(x, y, -tx * prefer, -ty * prefer, dist)
            if m2 > m:
                prefer = -prefer
                fx, fy = fx2, fy2
        if not self.is_playable_point(fx, fy):
            fx, fy = self._clamp_to_playable(x, y, fx, fy, ix, iy)
        return fx, fy, prefer

    def _slide_on_outline(self, x, y, vx, vy, dt, slide_sign, speed):
        seg, along, tx, ty, ix, iy, _qx, _qy = self._outline_hit(x, y)
        ux, uy = vx / speed, vy / speed
        inward = ux * ix + uy * iy
        dist = speed * dt
        # jogador/bot querendo sair: passo pra dentro, longe da borda.
        if inward > 0.45:
            nx, ny = x + ux * dist, y + uy * dist
            if (self.is_playable_point(nx, ny)
                    and not self._near_wall(nx, ny, SLIDE_RELEASE_PX)):
                return nx, ny, 0
        if slide_sign == 0:
            prefer = 1 if (ux * tx + uy * ty) >= 0.0 else -1
        else:
            prefer = 1 if slide_sign > 0 else -1
            # Reversão de input ao longo da borda vence a histerese do
            # slide_sign: antes, deslizando pra leste e apertando oeste,
            # o personagem seguia pra leste contra o comando.
            if (ux * tx + uy * ty) * prefer < -0.5:
                prefer = -prefer
        fx, fy = self._outline_travel(seg, along, prefer * dist)
        _s, _a, _tx, _ty, ix, iy, qx, qy = self._outline_hit(fx, fy)
        inset = 8.0
        px, py = qx + ix * inset, qy + iy * inset
        if not self.is_playable_point(px, py):
            px, py = fx, fy
            for k in (6.0, 4.0, 2.0, 1.0):
                txp, typ = fx + ix * k, fy + iy * k
                if self.is_playable_point(txp, typ):
                    px, py = txp, typ
                    break
            if not self.is_playable_point(px, py):
                px, py = x, y
        return px, py, prefer

    def _outline_hit(self, x: float, y: float):
        segs = self._outline_segs
        if not segs:
            return (0, 0.0, 1.0, 0.0, 0.0, 1.0, x, y)
        best_d2 = 1e18
        best = (0, 0.0, 1.0, 0.0, 0.0, 1.0, x, y)
        for i, (ax, ay, ex, ey, len2, seg_len, _inv, tx, ty, ix, iy) in enumerate(segs):
            if len2 < 1e-6:
                continue
            t = ((x - ax) * ex + (y - ay) * ey) / len2
            if t < 0.0:
                t = 0.0
            elif t > 1.0:
                t = 1.0
            qx = ax + ex * t
            qy = ay + ey * t
            dx = x - qx
            dy = y - qy
            d2 = dx * dx + dy * dy
            if d2 < best_d2:
                best_d2 = d2
                best = (i, t * seg_len, tx, ty, ix, iy, qx, qy)
        return best

    def _outline_travel(self, seg: int, along: float, delta: float):
        outline = self.outline
        n = len(outline)
        lengths = self._outline_lengths
        if not lengths:
            return outline[0] if outline else (0.0, 0.0)
        guard = 0
        while delta > 1e-4 and guard < n * 2:
            guard += 1
            L = lengths[seg]
            if L < 1e-6:
                seg = (seg + 1) % n
                along = 0.0
                continue
            room = L - along
            if delta <= room:
                along += delta
                delta = 0.0
                break
            delta -= room
            seg = (seg + 1) % n
            along = 0.0
        guard = 0
        while delta < -1e-4 and guard < n * 2:
            guard += 1
            if along + delta >= 0.0:
                along += delta
                delta = 0.0
                break
            delta += along
            seg = (seg - 1) % n
            along = lengths[seg]
        L = lengths[seg] or 1.0
        t = max(0.0, min(1.0, along / L))
        ax, ay = outline[seg]
        bx, by = outline[(seg + 1) % n]
        return ax + (bx - ax) * t, ay + (by - ay) * t

    def _near_wall(self, x: float, y: float, dist: float) -> bool:
        if not self.is_playable_point(x, y):
            return True
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            if not self.is_playable_point(x + dx * dist, y + dy * dist):
                return True
        return False

    def _get_wall_axes(self, x: float, y: float,
                       vx: float = 0.0, vy: float = 0.0) -> Tuple[float, float, float, float]:
        if self.has_mask and len(self.outline) >= 3:
            return self._outline_axes_smooth(x, y, vx, vy)
        speed = math.hypot(vx, vy)
        if speed > 1.0:
            return self._rect_axes_v(x, y, vx / speed, vy / speed)
        return self._rect_axes(x, y, 9.0)

    def _walk_safe(self, x: float, y: float,
                   hx: float, hy: float,
                   dist: float) -> Tuple[float, float, float]:
        """
        Anda com (x,y) na direção (hx,hy) por até `dist` pixels.
        Passo que se adapta: 4px longe da borda, 1px pertinho dela.
        Devolve (distância_percorrida, final_x, final_y).
        """
        cx, cy = x, y
        moved  = 0.0

        while moved + 0.01 < dist:
            remain = dist - moved
            # vê a distância até a parede pra escolher o tamanho do passo
            near = self._near_wall(cx, cy, _WALK_NEAR_DIST)
            step = min(_WALK_STEP_NEAR if near else _WALK_STEP_FAR, remain)

            nx = cx + hx * step
            ny = cy + hy * step

            if not self.is_playable_point(nx, ny):
                # busca binária pra achar até onde dá pra ir sem dar ruim
                lo, hi = 0.0, step
                for _ in range(10):
                    mid = (lo + hi) * 0.5
                    if self.is_playable_point(cx + hx * mid, cy + hy * mid):
                        lo = mid
                    else:
                        hi = mid
                if lo > 0.005:
                    cx += hx * lo
                    cy += hy * lo
                    moved += lo
                break

            cx, cy = nx, ny
            moved  += step

        return moved, cx, cy

    def _nudge_inward(self, x: float, y: float,
                      ix: float, iy: float,
                      amount: float) -> Tuple[float, float]:
        if not self.is_playable_point(x, y):
            for k in (4.0, 3.0, 2.0, 1.0, 0.5):
                px, py = x + ix * k, y + iy * k
                if self.is_playable_point(px, py):
                    return px, py
            return x, y
        px, py = x + ix * amount, y + iy * amount
        if self.is_playable_point(px, py):
            return px, py
        for k in (0.75, 0.5, 0.25, 0.0):
            px2, py2 = x + ix * amount * k, y + iy * amount * k
            if self.is_playable_point(px2, py2):
                return px2, py2
        return x, y

    def _clamp_to_playable(self, ox: float, oy: float,
                            x: float, y: float,
                            ix: float, iy: float) -> Tuple[float, float]:
        if self.is_playable_point(x, y):
            return x, y
        lo, hi = 0.0, 1.0
        for _ in range(12):
            mid = (lo + hi) * 0.5
            if self.is_playable_point(ox + (x - ox) * mid, oy + (y - oy) * mid):
                lo = mid
            else:
                hi = mid
        mx = ox + (x - ox) * lo
        my = oy + (y - oy) * lo
        if self.is_playable_point(mx, my):
            return mx, my
        if self.is_playable_point(ox, oy):
            return ox, oy
        return self._nudge_inward(ox, oy, ix, iy, 4.0)

    # ~~~ eixos de contato ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

    def _rect_axes(self, x: float, y: float,
                   radius: float) -> Tuple[float, float, float, float]:
        span_x = self.cols * self.cell
        span_y = self.rows * self.cell
        m = radius
        left   = x - m
        right  = (span_x - m) - x
        top    = y - m
        bottom = (span_y - m) - y
        nearest = min(left, right, top, bottom)
        if nearest == left:
            return 0.0, 1.0, 1.0, 0.0
        if nearest == right:
            return 0.0, 1.0, -1.0, 0.0
        if nearest == top:
            return 1.0, 0.0, 0.0, 1.0
        return 1.0, 0.0, 0.0, -1.0

    def _rect_axes_v(self, x: float, y: float,
                     ux: float, uy: float) -> Tuple[float, float, float, float]:
        span_x = self.cols * self.cell
        span_y = self.rows * self.cell
        near_left = x < span_x * 0.5
        near_top  = y < span_y * 0.5
        d_lr = x if near_left else (span_x - x)
        d_tb = y if near_top  else (span_y - y)
        if d_lr <= d_tb:
            ix = 1.0 if near_left else -1.0
            return 0.0, 1.0, ix, 0.0
        iy = 1.0 if near_top else -1.0
        return 1.0, 0.0, 0.0, iy

    def _outline_axes_smooth(self, x: float, y: float,
                             vx: float = 0.0,
                             vy: float = 0.0) -> Tuple[float, float, float, float]:
        """Tangente suavizada pros contornos de estado cheios de canto agudo."""
        outline = self.outline
        n = len(outline)
        if n < 3:
            return 1.0, 0.0, 1.0, 0.0

        best_d2 = 1e18
        best_i  = 0
        qx, qy  = x, y

        for i in range(n):
            ax, ay = outline[i]
            bx, by = outline[(i + 1) % n]
            ex, ey = bx - ax, by - ay
            len2 = ex * ex + ey * ey
            if len2 < 1e-6:
                continue
            t  = max(0.0, min(1.0, ((x - ax) * ex + (y - ay) * ey) / len2))
            px = ax + ex * t
            py = ay + ey * t
            d2 = (x - px) ** 2 + (y - py) ** 2
            if d2 < best_d2:
                best_d2 = d2
                best_i  = i
                qx, qy  = px, py

        ax, ay = outline[best_i]
        bx, by = outline[(best_i + 1) % n]
        ex, ey = bx - ax, by - ay
        seg_len = math.sqrt(ex * ex + ey * ey)
        if seg_len < 1e-9:
            return 1.0, 0.0, 1.0, 0.0
        inv = 1.0 / seg_len
        tx, ty = ex * inv, ey * inv

        # suaviza a tangente onde o canto é agudo
        CORNER_BLEND_DIST = 48.0
        ACUTE_THRESH_COS  = math.cos(math.radians(40.0))

        for vi in (best_i, (best_i + 1) % n):
            vi_prev = (vi - 1) % n
            vi_next = (vi + 1) % n
            ax0, ay0 = outline[vi_prev]; bx0, by0 = outline[vi]
            ax1, ay1 = outline[vi];     bx1, by1 = outline[vi_next]
            e0x, e0y = bx0 - ax0, by0 - ay0
            e1x, e1y = bx1 - ax1, by1 - ay1
            l0 = math.hypot(e0x, e0y)
            l1 = math.hypot(e1x, e1y)
            if l0 < 1e-9 or l1 < 1e-9:
                continue
            t0x, t0y = e0x / l0, e0y / l0
            t1x, t1y = e1x / l1, e1y / l1
            dot = t0x * t1x + t0y * t1y
            if dot > ACUTE_THRESH_COS:
                continue
            vx0, vy0 = outline[vi]
            dist_to_v = math.hypot(x - vx0, y - vy0)
            if dist_to_v > CORNER_BLEND_DIST:
                continue
            alpha = max(0.0, 1.0 - dist_to_v / CORNER_BLEND_DIST)
            speed = math.hypot(vx, vy)
            if speed > 1e-4:
                ux, uy = vx / speed, vy / speed
                w_in  = max(0.0, ux * t0x + uy * t0y)
                w_out = max(0.0, ux * t1x + uy * t1y)
                total = w_in + w_out
                if total > 1e-9:
                    blend_tx = (t0x * w_in + t1x * w_out) / total
                    blend_ty = (t0y * w_in + t1y * w_out) / total
                    blen = math.hypot(blend_tx, blend_ty)
                    if blen > 1e-9:
                        blend_tx /= blen; blend_ty /= blen
                        final_tx = tx + alpha * (blend_tx - tx)
                        final_ty = ty + alpha * (blend_ty - ty)
                        fn = math.hypot(final_tx, final_ty)
                        if fn > 1e-9:
                            tx, ty = final_tx / fn, final_ty / fn
            break

        n1x, n1y = -ty, tx
        if self.is_playable_point(qx + n1x * 10.0, qy + n1y * 10.0):
            ix, iy = n1x, n1y
        else:
            ix, iy = ty, -tx

        return tx, ty, ix, iy

    def _outline_axes(self, x: float, y: float) -> Tuple[float, float, float, float]:
        return self._outline_axes_smooth(x, y)

    # ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~ #
    #  coisinhas úteis do mundo                                          #
    # ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~ #

    def apply_arena_polygon(self, points: List[Tuple[float, float]]) -> None:
        # scanline com NumPy: foge do O(celulas * arestas) do point_in_polygon célula a célula.
        if len(points) < 3:
            return
        arr, count = polygon_mask_world(self.cols, self.rows, float(self.cell), points)
        if count < 32:
            # antes quebrava calado e o jogo seguia com a máscara do mapa
            # anterior (ou o retângulo inteiro): arena errada e nenhum aviso.
            logger.warning("apply_arena_polygon: poligono com %d celulas; mascara mantida", count)
            return
        self._play_np = np.ascontiguousarray(arr, dtype=np.uint8)
        self.playable = self._play_np.ravel()
        self.arena_cells = int(count)
        self.has_mask = True
        self.outline = list(points)
        # célula sem dono = arena menos o que já tem dono.
        owned = sum(v for k, v in self._counts.items() if k != 0)
        self._counts[0] = max(0, int(count) - owned)

        # já deixa segmentos e comprimentos do contorno prontos (sem alocar por frame)
        segs = []
        lengths = []
        n = len(self.outline)
        for i in range(n):
            ax, ay = self.outline[i]
            bx, by = self.outline[(i + 1) % n]
            ex, ey = bx - ax, by - ay
            len2 = ex * ex + ey * ey
            seg_len = math.sqrt(len2)
            lengths.append(seg_len)
            if len2 < 1e-6:
                segs.append((ax, ay, ex, ey, len2, seg_len, 0.0, 1.0, 0.0, 0.0, 1.0))
                continue
            inv = 1.0 / seg_len
            tx, ty = ex * inv, ey * inv
            n1x, n1y = -ty, tx
            mx, my = ax + ex * 0.5, ay + ey * 0.5
            # normal apontando pra dentro: testa os DOIS lados a 6 px e a 12 px.
            # Num istmo fininho (< 24 px), os dois lados são não-jogáveis a
            # 12 px e o teste antigo invertia a normal, jogando a entidade
            # pra fora do contorno. Sem um lado jogável que decida, mantém
            # o n1 em vez de inverter no escuro.
            ix, iy = n1x, n1y
            for _off in (6.0, 12.0):
                _plus = self.is_playable_point(mx + n1x * _off, my + n1y * _off)
                _minus = self.is_playable_point(mx - n1x * _off, my - n1y * _off)
                if _plus and not _minus:
                    ix, iy = n1x, n1y
                    break
                if _minus and not _plus:
                    ix, iy = -n1x, -n1y
                    break
            segs.append((ax, ay, ex, ey, len2, seg_len, inv, tx, ty, ix, iy))
        self._outline_segs = segs
        self._outline_lengths = lengths
        self._mark_dirty(0, 0, self.cols - 1, self.rows - 1)

    def random_playable_point(self, rng, margin: float = 48.0,
                               attempts: int = 80) -> Tuple[float, float]:
        for _ in range(attempts):
            x = rng.uniform(margin, self.cols * self.cell - margin)
            y = rng.uniform(margin, self.rows * self.cell - margin)
            if self.is_playable_point(x, y):
                return x, y
        return self.playable_spawn()

    def playable_spawn(self) -> Tuple[float, float]:
        sx = sy = n = 0
        for cy in range(0, self.rows, 2):
            base = cy * self.cols
            for cx in range(0, self.cols, 2):
                if self.playable[base + cx]:
                    sx += cx; sy += cy; n += 1
        if not n:
            return self.cols * self.cell * 0.5, self.rows * self.cell * 0.5
        cx0 = int(sx / n); cy0 = int(sy / n)
        if self.playable[self._idx(cx0, cy0)]:
            return (cx0 + 0.5) * self.cell, (cy0 + 0.5) * self.cell
        for radius in range(1, max(self.cols, self.rows)):
            for dy in range(-radius, radius + 1):
                for dx in range(-radius, radius + 1):
                    nx, ny = cx0 + dx, cy0 + dy
                    if self.in_bounds_cell(nx, ny) and self.playable[self._idx(nx, ny)]:
                        return (nx + 0.5) * self.cell, (ny + 0.5) * self.cell
        return self.cols * self.cell * 0.5, self.rows * self.cell * 0.5

    def seed_starting_territory(self, x: float, y: float,
                                 owner_id: int,
                                 radius_cells: int = 7,
                                 only_empty: bool = False) -> None:
        cx, cy = self.world_to_cell(x, y)
        r2 = radius_cells * radius_cells
        for dy in range(-radius_cells, radius_cells + 1):
            for dx in range(-radius_cells, radius_cells + 1):
                if dx * dx + dy * dy > r2:
                    continue
                nx, ny = cx + dx, cy + dy
                if not self.in_bounds_cell(nx, ny):
                    continue
                if only_empty and self.grid[self._idx(nx, ny)] not in (0, owner_id):
                    continue
                self.set_owner_cell(nx, ny, owner_id)

    def has_clear_respawn_space(self, cx: int, cy: int,
                                  radius: int = RESPAWN_CLEAR_RADIUS_CELLS) -> bool:
        r2 = radius * radius
        for dy in range(-radius, radius + 1):
            for dx in range(-radius, radius + 1):
                if dx * dx + dy * dy > r2:
                    continue
                nx, ny = cx + dx, cy + dy
                if not self.in_bounds_cell(nx, ny):
                    return False
                i = self._idx(nx, ny)
                if not self.playable[i] or self.grid[i] != 0:
                    return False
        return True

    def random_unowned_point(self, rng, attempts: int = 80, occupied=None,
                             avoid=None):
        span_x = self.cols * self.cell
        span_y = self.rows * self.cell
        radius = RESPAWN_CLEAR_RADIUS_CELLS
        occupied = occupied or ()

        def far_from_others(x, y) -> bool:
            for ox, oy, rad in occupied:
                if (x - ox) ** 2 + (y - oy) ** 2 < (rad + self.cell * radius) ** 2:
                    return False
            return True

        for _ in range(attempts):
            x = rng.uniform(0, span_x)
            y = rng.uniform(0, span_y)
            cx, cy = self.world_to_cell(x, y)
            px = (cx + 0.5) * self.cell
            py = (cy + 0.5) * self.cell
            if (self.has_clear_respawn_space(cx, cy, radius)
                    and far_from_others(px, py)
                    and (avoid is None or avoid(px, py))):
                return px, py
        # varre todas as células vazias e jogáveis (numpy): o lattice
        # antigo (passo 4) deixava passar bolsinhos fora da grade e o
        # jogo falava "sem espaco" mesmo tendo espaço livre de verdade. A
        # lista de candidatas só tem célula vazia, então sai barato
        # justamente com o mapa lotado — que é o caso que importa.
        ys, xs = np.nonzero((self._play_np == 1) & (self._grid_np == 0))
        for cy, cx in zip(ys.tolist(), xs.tolist()):
            if not self.has_clear_respawn_space(cx, cy, radius):
                continue
            px = (cx + 0.5) * self.cell
            py = (cy + 0.5) * self.cell
            if far_from_others(px, py) and (avoid is None or avoid(px, py)):
                return px, py
        return None

    def clear_owner(self, owner_id: int) -> None:
        if owner_id == 0:
            return
        mask = self._grid_np == owner_id
        ys, xs = np.nonzero(mask)
        if ys.size:
            self._grid_np[mask] = 0
            # As células voltam pro neutro na contagem também: sem isso o
            # _counts[0] ficava curto pra sempre e a soma divergia do grid.
            self._counts[0] = self._counts.get(0, 0) + int(ys.size)
            self._mark_dirty(int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()))
        self._counts[owner_id] = 0

    # ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~ #
    #  capturando território (v1.3.14 + otimização v1.3.16)              #
    # ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~ #

    def _rasterize_segment(self, ax: float, ay: float,
                           bx: float, by: float) -> Set[Tuple[int, int]]:
        cells: Set[Tuple[int, int]] = set()
        x0, y0 = int(ax // self.cell), int(ay // self.cell)
        x1, y1 = int(bx // self.cell), int(by // self.cell)
        dx = abs(x1 - x0); dy = abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx - dy
        while True:
            if self.in_bounds_cell(x0, y0):
                cells.add((x0, y0))
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            step_x = e2 > -dy
            step_y = e2 < dx
            if step_x and step_y and self.in_bounds_cell(x0 + sx, y0):
                cells.add((x0 + sx, y0))
            if step_x:
                err -= dy; x0 += sx
            if step_y:
                err += dx; y0 += sy
        return cells

    def _seal_diagonal_gaps(self, barrier: Set[Tuple[int, int]],
                             owner_id: int) -> None:
        extra: List[Tuple[int, int]] = []
        for cx, cy in barrier:
            for dx, dy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
                ox, oy = cx + dx, cy + dy
                if not self.in_bounds_cell(ox, oy):
                    continue
                if self.grid[self._idx(ox, oy)] != owner_id:
                    continue
                ex, ey = cx + dx, cy
                if not self.in_bounds_cell(ex, ey) or self.grid[self._idx(ex, ey)] == owner_id:
                    ex, ey = cx, cy + dy
                if self.in_bounds_cell(ex, ey):
                    extra.append((ex, ey))
        barrier.update(extra)

    def _bridge_endpoints(self, barrier: Set[Tuple[int, int]],
                          trail_points: List[Tuple[float, float]],
                          owner_id: int) -> None:
        """Costura as pontas do rastro no território próprio (até 32 células)."""
        cell = self.cell
        max_steps = 32
        for px, py in (trail_points[0], trail_points[-1]):
            ecx, ecy = int(px // cell), int(py // cell)
            if self.in_bounds_cell(ecx, ecy):
                barrier.add((ecx, ecy))
            found = None
            queue: deque = deque([(ecx, ecy, 0)])
            seen = {(ecx, ecy)}
            parent = {(ecx, ecy): None}
            while queue:
                cx, cy, dist = queue.popleft()
                if not self.in_bounds_cell(cx, cy):
                    continue
                if self.grid[self._idx(cx, cy)] == owner_id:
                    found = (cx, cy)
                    break
                if dist >= max_steps:
                    continue
                for ddx, ddy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nxt = (cx + ddx, cy + ddy)
                    if nxt in seen:
                        continue
                    # a ponte só passa por célula jogável sem dono ou própria:
                    # se atravessasse terra inimiga, pintava um corredor de até
                    # 32 células por dentro dela quando a base era roubada entre
                    # sair e voltar com o rastro.
                    nx, ny = nxt
                    if not self.in_bounds_cell(nx, ny):
                        continue
                    if not self._play_np[ny, nx]:
                        continue
                    _own = int(self._grid_np[ny, nx])
                    if _own != 0 and _own != owner_id:
                        continue
                    seen.add(nxt)
                    parent[nxt] = (cx, cy)
                    queue.append((nxt[0], nxt[1], dist + 1))
            if found is None:
                continue
            # rasteriza o caminho todinho até o território (conexão bem sólida)
            cur = found
            while cur is not None:
                barrier.add(cur)
                cur = parent.get(cur)

    def claim_enclosed_area(self, trail_points: List[Tuple[float, float]],
                             owner_id: int) -> int:
        """
        Captura híbrida (NumPy):
        flood por fora com parede = rastro + território próprio + não-jogável,
        junta com o scanline do polígono do rastro e fecha buraquinho de 1 célula.
        """
        if len(trail_points) < 3:
            return 0

        barrier: Set[Tuple[int, int]] = set()
        for i in range(len(trail_points) - 1):
            ax, ay = trail_points[i]
            bx, by = trail_points[i + 1]
            barrier |= self._rasterize_segment(ax, ay, bx, by)

        sx, sy = trail_points[0]
        ex, ey = trail_points[-1]
        if (sx - ex) ** 2 + (sy - ey) ** 2 <= (self.cell * 3) ** 2:
            barrier |= self._rasterize_segment(ex, ey, sx, sy)
        if not barrier:
            return 0

        self._seal_diagonal_gaps(barrier, owner_id)
        self._bridge_endpoints(barrier, trail_points, owner_id)

        pad = 14
        min_x = max(0, min(c[0] for c in barrier) - pad)
        min_y = max(0, min(c[1] for c in barrier) - pad)
        max_x = min(self.cols - 1, max(c[0] for c in barrier) + pad)
        max_y = min(self.rows - 1, max(c[1] for c in barrier) + pad)
        w = max_x - min_x + 1
        h = max_y - min_y + 1
        if w <= 1 or h <= 1:
            return 0

        playable_local = self._play_np[min_y:max_y + 1, min_x:max_x + 1].copy()
        grid_slice = self._grid_np[min_y:max_y + 1, min_x:max_x + 1]
        owner_local = (grid_slice == owner_id).astype(np.uint8)

        barrier_local = barrier_to_local(barrier, min_x, min_y, h, w)
        poly = closed_polygon(trail_points, eps=float(self.cell))

        claim = compute_claim_mask(
            playable=playable_local,
            owner=owner_local,
            barrier_local=barrier_local,
            poly=poly,
            origin_x=min_x,
            origin_y=min_y,
            cell=float(self.cell),
        )
        # pinta a trilha INTEIRA, sem exceção (pra conectar com o território velho)
        claim[barrier_local != 0] = 1

        self.last_claimed_cells.clear()
        apply_mask = (claim != 0) & (playable_local != 0) & (grid_slice != owner_id)
        claimed = int(np.count_nonzero(apply_mask))
        if claimed > 0:
            c_ys, c_xs = np.nonzero(apply_mask)
            self.last_claimed_cells.update(
                zip((min_x + c_xs).tolist(), (min_y + c_ys).tolist())
            )
            old_vals = grid_slice[apply_mask]
            vals, cnts = np.unique(old_vals, return_counts=True)
            for ov, cnt in zip(vals.tolist(), cnts.tolist()):
                self._counts[ov] = max(0, self._counts.get(ov, 0) - cnt)
            self._counts[owner_id] = self._counts.get(owner_id, 0) + claimed
            grid_slice[apply_mask] = owner_id
            self._mark_dirty(min_x, min_y, max_x, max_y)

        # auto-fill do jeitinho do Paper.io: fecha qualquer lacuna interna
        # que esteja todinha dentro do perímetro do território conquistado.
        hole_res = find_enclosed_territory_holes(self._grid_np, self._play_np, owner_id)
        if hole_res is not None:
            enclosed, hx0, hy0 = hole_res
            hh, hw = enclosed.shape
            h_slice = self._grid_np[hy0:hy0 + hh, hx0:hx0 + hw]
            extra = int(np.count_nonzero(enclosed))
            if extra > 0:
                e_ys, e_xs = np.nonzero(enclosed)
                self.last_claimed_cells.update(
                    zip((hx0 + e_xs).tolist(), (hy0 + e_ys).tolist())
                )
                old_vals = h_slice[enclosed]
                vals, cnts = np.unique(old_vals, return_counts=True)
                for ov, cnt in zip(vals.tolist(), cnts.tolist()):
                    self._counts[ov] = max(0, self._counts.get(ov, 0) - cnt)
                self._counts[owner_id] = self._counts.get(owner_id, 0) + extra
                h_slice[enclosed] = owner_id
                self._mark_dirty(hx0, hy0, hx0 + hw - 1, hy0 + hh - 1)
                claimed += extra
        return claimed

    def claim_polygon(self, points: List[Tuple[float, float]],
                      owner_id: int) -> int:
        return self.claim_enclosed_area(points, owner_id)
