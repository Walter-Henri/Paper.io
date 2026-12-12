"""
territory_fill.py — como o território é preenchido (PAPERWORLDS)

A ideia é a do Paper.io, quando você volta pra base:
  parede = trilha (espessada) + território próprio + parte não jogável
  flood por fora, saindo da borda do bbox
  célula que o flood não alcança + trilha = área conquistada
  buraco de 1 célula é fechado depois (em várias passagens)

A trilha entra pintada sempre, pra não quebrar a ligação — nem
no visual, nem na grade — com o território que já era do jogador.
"""

from __future__ import annotations

from collections import deque
from typing import Iterable, List, Sequence, Tuple

import numpy as np

Cell = Tuple[int, int]
Point = Tuple[float, float]


def closed_polygon(points: Sequence[Point], eps: float = 1.0) -> List[Point]:
    if len(points) < 3:
        return list(points)
    poly = list(points)
    x0, y0 = poly[0]
    x1, y1 = poly[-1]
    if (x0 - x1) ** 2 + (y0 - y1) ** 2 > eps * eps:
        poly.append(poly[0])
    else:
        poly[-1] = poly[0]
    return poly


def scanline_fill_local(
    h: int, w: int, origin_x: int, origin_y: int, cell: float, poly: Sequence[Point],
) -> np.ndarray:
    mask = np.zeros((h, w), dtype=np.uint8)
    if len(poly) < 3:
        return mask
    for ly in range(h):
        cy = origin_y + ly
        py = (cy + 0.5) * cell
        xs: List[float] = []
        for i in range(len(poly) - 1):
            x1, y1 = poly[i]
            x2, y2 = poly[i + 1]
            if (y1 > py) == (y2 > py):
                continue
            dy = y2 - y1
            if abs(dy) < 1e-12:
                continue
            xs.append(x1 + (py - y1) * (x2 - x1) / dy)
        if len(xs) < 2:
            continue
        xs.sort()
        pair = 0
        while pair + 1 < len(xs):
            c0 = int(xs[pair] // cell) - origin_x
            c1 = int(xs[pair + 1] // cell) - origin_x
            if c1 < c0:
                c0, c1 = c1, c0
            c0 = max(0, c0)
            c1 = min(w - 1, c1)
            if c0 <= c1:
                mask[ly, c0 : c1 + 1] = 1
            pair += 2
    return mask


def flood_exterior_local(wall: np.ndarray) -> np.ndarray:
    """Flood-fill de 4 lados, por scanlines, começando pelas bordas da janela."""
    h, w = wall.shape
    if h == 0 or w == 0:
        return np.zeros((h, w), dtype=np.uint8)
    w_list = wall.tolist()
    r_list = [[0] * w for _ in range(h)]
    q: deque = deque()

    for x in range(w):
        if not w_list[0][x]:
            q.append((0, x))
        if h > 1 and not w_list[h - 1][x]:
            q.append((h - 1, x))
    for y in range(1, h - 1):
        if not w_list[y][0]:
            q.append((y, 0))
        if w > 1 and not w_list[y][w - 1]:
            q.append((y, w - 1))

    while q:
        y, x = q.popleft()
        if r_list[y][x] or w_list[y][x]:
            continue
        row_w = w_list[y]
        row_r = r_list[y]
        lx = x
        while lx > 0 and not row_w[lx - 1] and not row_r[lx - 1]:
            lx -= 1
        rx = x
        while rx + 1 < w and not row_w[rx + 1] and not row_r[rx + 1]:
            rx += 1
        row_r[lx:rx + 1] = [1] * (rx - lx + 1)

        if y > 0:
            up_w = w_list[y - 1]
            up_r = r_list[y - 1]
            in_span = False
            for cx in range(lx, rx + 1):
                if not up_w[cx] and not up_r[cx]:
                    if not in_span:
                        q.append((y - 1, cx))
                        in_span = True
                else:
                    in_span = False
        if y + 1 < h:
            dn_w = w_list[y + 1]
            dn_r = r_list[y + 1]
            in_span = False
            for cx in range(lx, rx + 1):
                if not dn_w[cx] and not dn_r[cx]:
                    if not in_span:
                        q.append((y + 1, cx))
                        in_span = True
                else:
                    in_span = False

    return np.asarray(r_list, dtype=np.uint8)


def find_enclosed_territory_holes(
    grid_np: np.ndarray,
    play_np: np.ndarray,
    owner_id: int,
) -> Tuple[np.ndarray, int, int] | None:
    """
    Acha todos os buracos/lacunas de dentro que estão totalmente cercados
    pelo território do `owner_id` (igualzinho ao Paper.io original).
    Devolve (mascara_booleana_local, x0, y0), ou None se não tiver território.
    """
    ys, xs = np.nonzero(grid_np == owner_id)
    if ys.size == 0:
        return None
    x0 = int(xs.min())
    y0 = int(ys.min())
    x1 = int(xs.max())
    y1 = int(ys.max())
    w = x1 - x0 + 1
    h = y1 - y0 + 1
    if w < 3 or h < 3:
        return None

    # Essa borda de 1 célula livre em volta do bbox é o que deixa o flood de fora entrar
    padded_wall = np.zeros((h + 2, w + 2), dtype=np.uint8)
    g_slice = grid_np[y0:y1 + 1, x0:x1 + 1]
    p_slice = play_np[y0:y1 + 1, x0:x1 + 1]
    padded_wall[1:-1, 1:-1] = ((g_slice == owner_id) | (p_slice == 0)).astype(np.uint8)

    reach = flood_exterior_local(padded_wall)[1:-1, 1:-1]
    enclosed = (reach == 0) & (g_slice != owner_id) & (p_slice != 0)
    if not np.any(enclosed):
        return None
    return enclosed, x0, y0


def thicken_barrier_local(barrier: np.ndarray) -> np.ndarray:
    """Engrossa a barreira em 1 célula pros 4 lados (pra flood não vazar na diagonal)."""
    out = barrier.copy()
    out[1:, :] |= barrier[:-1, :]
    out[:-1, :] |= barrier[1:, :]
    out[:, 1:] |= barrier[:, :-1]
    out[:, :-1] |= barrier[:, 1:]
    return out


def fill_one_cell_holes(owner_mask: np.ndarray, playable: np.ndarray) -> np.ndarray:
    up = np.zeros_like(owner_mask)
    down = np.zeros_like(owner_mask)
    left = np.zeros_like(owner_mask)
    right = np.zeros_like(owner_mask)
    up[1:, :] = owner_mask[:-1, :]
    down[:-1, :] = owner_mask[1:, :]
    left[:, 1:] = owner_mask[:, :-1]
    right[:, :-1] = owner_mask[:, 1:]
    neigh = up.astype(np.int16) + down + left + right
    empty = (playable != 0) & (owner_mask == 0)
    return ((empty) & (neigh >= 3)).astype(np.uint8)


def compute_claim_mask(
    *,
    playable: np.ndarray,
    owner: np.ndarray,
    barrier_local: np.ndarray,
    poly: Sequence[Point],
    origin_x: int,
    origin_y: int,
    cell: float,
) -> np.ndarray:
    """
    claim = parte de dentro fechada pela trilha+território próprio, junto com a trilha.
    Isso garante que a trilha liga o bloco novo ao território que já existia.
    """
    # Barreira fechada, sem brecha
    barrier = thicken_barrier_local(barrier_local)

    wall = np.zeros_like(playable)
    wall[playable == 0] = 1
    wall[barrier != 0] = 1
    wall[owner != 0] = 1

    reach = flood_exterior_local(wall)
    # Engrossar a parede impede o flood de vazar na diagonal, mas o halo
    # (esse espessamento) FORA do loop não é trilha nem parte de dentro: o flood
    # via ele como inalcançável e todo claim ganhava ~2 células a mais
    # por célula de trilha. Halo que encosta no exterior está fora do loop
    # e sai do claim; halo dentro do loop é área fechada, então fica.
    halo = (barrier != 0) & (barrier_local == 0)
    ext = reach != 0
    ext_dil = np.zeros_like(ext)
    ext_dil[1:, :] |= ext[:-1, :]
    ext_dil[:-1, :] |= ext[1:, :]
    ext_dil[:, 1:] |= ext[:, :-1]
    ext_dil[:, :-1] |= ext[:, 1:]
    outside_halo = halo & ext_dil
    by_flood = (playable != 0) & (reach == 0) & (owner == 0) & ~outside_halo

    # Scanline aqui é só reforço, pra loop que se fecha sozinho (sem território no bbox)
    has_own = bool(owner.any())
    if has_own:
        by_scan = np.zeros_like(playable)
    else:
        scan = scanline_fill_local(
            playable.shape[0], playable.shape[1],
            origin_x, origin_y, cell, poly,
        )
        by_scan = (playable != 0) & (scan != 0) & (owner == 0)

    # Cuidado: a máscara tem que ser bool — se for uint8, o NumPy trata como índice inteiro
    fill_mask = by_flood | (by_scan.astype(bool))
    claim = np.zeros_like(playable)
    claim[fill_mask] = 1

    # A trilha SEMPRE passa pro dono (é ela que liga com o território antigo).
    # Pinta só a trilha FINA (barrier_local): a versão espessada serve
    # só de parede pro flood (pra não vazar na diagonal). Pintar a faixa
    # espessada dava ~2 células extras por célula de trilha em todo claim.
    trail_mask = (barrier_local != 0) & (playable != 0) & (owner == 0)
    claim[trail_mask] = 1

    # Fecha os buracos que sobraram dentro (até 4 passagens)
    tentative = owner.copy()
    tentative[claim != 0] = 1
    for _ in range(4):
        holes = fill_one_cell_holes(tentative, playable)
        if not holes.any():
            break
        hm = holes.astype(bool)
        claim[hm] = 1
        tentative[hm] = 1

    claim[owner != 0] = 0
    claim[playable == 0] = 0
    return claim


def barrier_to_local(
    barrier: Iterable[Cell], min_x: int, min_y: int, h: int, w: int,
) -> np.ndarray:
    local = np.zeros((h, w), dtype=np.uint8)
    for cx, cy in barrier:
        lx, ly = cx - min_x, cy - min_y
        if 0 <= lx < w and 0 <= ly < h:
            local[ly, lx] = 1
    return local


def polygon_mask_world(
    cols: int, rows: int, cell: float, poly: Sequence[Point],
) -> Tuple[np.ndarray, int]:
    poly_c = closed_polygon(poly)
    mask = scanline_fill_local(rows, cols, 0, 0, cell, poly_c)
    n = len(poly_c)
    for i in range(max(0, n - 1)):
        x0, y0 = poly_c[i]
        x1, y1 = poly_c[i + 1]
        cx0, cy0 = int(x0 // cell), int(y0 // cell)
        cx1, cy1 = int(x1 // cell), int(y1 // cell)
        dx, dy = abs(cx1 - cx0), abs(cy1 - cy0)
        sx = 1 if cx0 < cx1 else -1
        sy = 1 if cy0 < cy1 else -1
        err = dx - dy
        x, y = cx0, cy0
        while True:
            if 0 <= x < cols and 0 <= y < rows:
                mask[y, x] = 1
            if x == cx1 and y == cy1:
                break
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                x += sx
            if e2 < dx:
                err += dx
                y += sy
    return mask, int(mask.sum())
