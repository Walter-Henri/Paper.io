"""
territory_fill.py — preenchimento de territorio (PAPERWORLDS)

Camada isolada: so processa mascaras/grade. Pygame nao entra aqui.

Biblioteca escolhida: NumPy (ja no projeto).
- OpenCV: pesado demais para uma mascara de ownership.
- Shapely: bom em vetor continuo; a grade do jogo e discreta.
- Pillow: fill de imagem, sem integracao natural com grid de donos.
- NumPy: mascaras locais, scanline e flood vetorizaveis, pouca RAM.

Algoritmo (Paper.io):
1. Raster da trilha (barreira) ja vem pronta do World.
2. Parede local = nao-jogavel | barreira | territorio do dono no bbox.
3. Flood exterior 4-conectado a partir da borda do bbox.
4. Celulas jogaveis inalcancaveis e ainda nao do dono = conquista.
5. Scanline do poligono da trilha como uniao (cobre falhas de ponte).
6. Fechamento morfologico de buracos de 1 celula.
"""

from __future__ import annotations

from collections import deque
from typing import Iterable, List, Sequence, Set, Tuple

import numpy as np

Cell = Tuple[int, int]
Point = Tuple[float, float]


def closed_polygon(points: Sequence[Point], eps: float = 1.0) -> List[Point]:
    if len(points) < 3:
        return list(points)
    poly = list(points)
    x0, y0 = poly[0]
    x1, y1 = poly[-1]
    if (x0 - x1) * (x0 - x1) + (y0 - y1) * (y0 - y1) > eps * eps:
        poly.append(poly[0])
    else:
        poly[-1] = poly[0]
    return poly


def scanline_fill_local(
    h: int,
    w: int,
    origin_x: int,
    origin_y: int,
    cell: float,
    poly: Sequence[Point],
) -> np.ndarray:
    """Mascara uint8 (h,w) com 1 no interior do poligono (even-odd), coords globais de celula."""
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
    """
    wall: uint8 (h,w) — 1 = bloqueado.
    Retorna reach uint8: 1 = alcancavel a partir da borda (exterior).
    """
    h, w = wall.shape
    reach = np.zeros((h, w), dtype=np.uint8)
    q: deque = deque()

    def push(y: int, x: int) -> None:
        if x < 0 or y < 0 or x >= w or y >= h:
            return
        if wall[y, x] or reach[y, x]:
            return
        reach[y, x] = 1
        q.append((y, x))

    for x in range(w):
        push(0, x)
        push(h - 1, x)
    for y in range(h):
        push(y, 0)
        push(y, w - 1)

    while q:
        y, x = q.popleft()
        push(y + 1, x)
        push(y - 1, x)
        push(y, x + 1)
        push(y, x - 1)
    return reach


def fill_one_cell_holes(owner_mask: np.ndarray, playable: np.ndarray) -> np.ndarray:
    """Marca celulas jogaveis vazias cercadas por >=3 vizinhos dono (4-conexos)."""
    h, w = owner_mask.shape
    extra = np.zeros((h, w), dtype=np.uint8)
    # Vizinhanca por shift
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
    extra[empty & (neigh >= 3)] = 1
    return extra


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
    playable/owner/barrier_local: uint8 (h,w) na janela do bbox.
    owner: 1 se ja e do jogador.
    Retorna claim uint8: 1 = deve virar do dono.
    """
    h, w = playable.shape
    # Parede do flood: nao jogavel, trilha, territorio proprio
    wall = np.zeros((h, w), dtype=np.uint8)
    wall[playable == 0] = 1
    wall[barrier_local != 0] = 1
    wall[owner != 0] = 1

    reach = flood_exterior_local(wall)
    # Interior pelo flood: jogavel, nao alcancavel, nao dono
    by_flood = (playable != 0) & (reach == 0) & (owner == 0)

    scan = scanline_fill_local(h, w, origin_x, origin_y, cell, poly)
    by_scan = (playable != 0) & (scan != 0) & (owner == 0)

    claim = np.zeros((h, w), dtype=np.uint8)
    claim[by_flood | by_scan] = 1
    # Trilha sempre pinta
    claim[barrier_local != 0] = 1
    claim[playable == 0] = 0

    # Buracos de 1 celula dentro da area recem-marcada
    tentative = owner.copy()
    tentative[claim != 0] = 1
    holes = fill_one_cell_holes(tentative, playable)
    claim[holes != 0] = 1
    claim[owner != 0] = 0  # nao recontar dono
    claim[playable == 0] = 0
    return claim


def barrier_to_local(
    barrier: Iterable[Cell],
    min_x: int,
    min_y: int,
    h: int,
    w: int,
) -> np.ndarray:
    local = np.zeros((h, w), dtype=np.uint8)
    for cx, cy in barrier:
        lx = cx - min_x
        ly = cy - min_y
        if 0 <= lx < w and 0 <= ly < h:
            local[ly, lx] = 1
    return local


def polygon_mask_world(
    cols: int,
    rows: int,
    cell: float,
    poly: Sequence[Point],
) -> Tuple[np.ndarray, int]:
    """Mascara completa (rows, cols) para arena do estado — otimiza carregamento."""
    poly_c = closed_polygon(poly)
    mask = scanline_fill_local(rows, cols, 0, 0, cell, poly_c)
    # Garante borda do poligono (scanline pode falhar na aresta)
    # Raster grossa dos segmentos em celulas
    n = len(poly_c)
    for i in range(n - 1):
        x0, y0 = poly_c[i]
        x1, y1 = poly_c[i + 1]
        cx0, cy0 = int(x0 // cell), int(y0 // cell)
        cx1, cy1 = int(x1 // cell), int(y1 // cell)
        dx = abs(cx1 - cx0)
        dy = abs(cy1 - cy0)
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
    count = int(mask.sum())
    return mask, count
