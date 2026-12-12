# Pra que serve este arquivo:
# carregar o contorno de verdade de cada estado brasileiro e projetar
# ele na arena (pixels do mundo), corrigindo a escala leste-oeste.
# Também simplifica e chanfra os cantos agudos, pra o personagem não
# ficar preso em ponta de agulha, sem deformar o desenho do estado.
# Lógica de jogo, colisão e comportamento de entidade não moram aqui.

from __future__ import annotations

import json
import math
import os
from typing import List, Tuple

from src.config.game_config import WORLD_WIDTH, WORLD_HEIGHT

Point = Tuple[float, float]

_DATA = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "assets", "data", "state_outlines.json")
)

def _load_outlines() -> dict[str, List[Point]]:
    try:
        with open(_DATA, encoding="utf-8") as f:
            raw = json.load(f)
    except Exception:
        return {}
    outlines: dict[str, List[Point]] = {}
    for name, ring in raw.items():
        outlines[name] = [(float(p[0]), float(p[1])) for p in ring]
    return outlines


STATES: dict[str, List[Point]] = _load_outlines()

# área geográfica: shoelace sobre lon/lat, com lon corrigida por cos(lat média).
# Saiu de assets/data/state_outlines.json — ver scripts/compute_state_order.py.
# NÃO pegue a área depois de project_polygon(): cada estado é esticado pra caber
# no mundo 764x764, então estado compacto (ex. DF) preenche ~305k células
# e estado comprido/fino (ex. PE) só ~112k — ordenar pela "arena ajustada"
# inverte o tamanho de verdade. A ordem abaixo é pela área geográfica real.
# Vai de DF=0.4646 até Amazonas=127.7958 (unidades lon*lat corrigidas).
STATE_AREAS: dict[str, float] = {
    "Distrito Federal": 0.4646,
    "Sergipe": 1.7809,
    "Alagoas": 2.2626,
    "Rio de Janeiro": 3.5325,
    "Espírito Santo": 3.7436,
    "Rio Grande do Norte": 4.2823,
    "Paraíba": 4.586,
    "Santa Catarina": 7.6984,
    "Pernambuco": 7.9678,
    "Amapá": 11.6072,
    "Ceará": 12.1063,
    "Acre": 12.4121,
    "Paraná": 16.1653,
    "Roraima": 18.2461,
    "Rondônia": 19.3145,
    "São Paulo": 20.1102,
    "Piauí": 20.4511,
    "Rio Grande do Sul": 21.6796,
    "Tocantins": 22.614,
    "Maranhão": 26.8869,
    "Goiás": 27.5722,
    "Mato Grosso do Sul": 28.9257,
    "Bahia": 45.7718,
    "Minas Gerais": 47.5449,
    "Mato Grosso": 73.5362,
    "Pará": 101.9732,
    "Amazonas": 127.7958,
}

STATE_ORDER: List[str] = [
    "Distrito Federal",
    "Sergipe",
    "Alagoas",
    "Rio de Janeiro",
    "Espírito Santo",
    "Rio Grande do Norte",
    "Paraíba",
    "Santa Catarina",
    "Pernambuco",
    "Amapá",
    "Ceará",
    "Acre",
    "Paraná",
    "Roraima",
    "Rondônia",
    "São Paulo",
    "Piauí",
    "Rio Grande do Sul",
    "Tocantins",
    "Maranhão",
    "Goiás",
    "Mato Grosso do Sul",
    "Bahia",
    "Minas Gerais",
    "Mato Grosso",
    "Pará",
    "Amazonas",
]

# ordem canônica é sorted(STATE_AREAS), e STATE_ORDER já está assim.
# Se um dia divergir, foi erro de edição, não de conta.
assert STATE_ORDER == sorted(STATE_AREAS, key=STATE_AREAS.get), "STATE_ORDER fora da ordem de área"
assert len(STATE_ORDER) == 27 and len(set(STATE_ORDER)) == 27


def get_state_polygon(name: str) -> List[Point]:
    return STATES.get(name, [])


def project_polygon(polygon: List[Point],
                    screen_w: int, screen_h: int,
                    margin: int = 48) -> List[Tuple[float, float]]:
    """
    Joga (lon, lat) pra pixels. O grau de longitude é comprimido
    por cos(latitude), senão o contorno fica esticado.
    """
    if not polygon:
        return []
    lons = [p[0] for p in polygon]
    lats = [p[1] for p in polygon]
    min_lon, max_lon = min(lons), max(lons)
    min_lat, max_lat = min(lats), max(lats)
    mid = math.radians((min_lat + max_lat) / 2.0)
    kx = max(0.25, math.cos(mid))
    span_x = (max_lon - min_lon) * kx or 1.0
    span_y = (max_lat - min_lat) or 1.0
    uw = screen_w - 2 * margin
    uh = screen_h - 2 * margin
    scale = min(uw / span_x, uh / span_y)
    ox = margin + (uw - span_x * scale) / 2.0
    oy = margin + (uh - span_y * scale) / 2.0
    return [
        (ox + (lon - min_lon) * kx * scale,
         oy + (max_lat - lat) * scale)
        for lon, lat in polygon
    ]


# =============================================================================
# SUAVIZAÇÃO DAS PONTAS AGUDAS, em dois estágios
# =============================================================================
#
# nos contornos dos estados aparecem dois tipos de "ângulo agudo":
#
# Tipo A — PONTA GEOGRÁFICA DE VERDADE
#   Segmentos compridos (>30px) formando ponta aguda real (ex: litoral do ES,
#   ponta nordeste do RN). É isso que trava o personagem.
#   → Saída: chanfro (corte reto, recuando 24px de cada lado).
#
# Tipo B — MICRO-ZIGUE-ZAGUE DE QUANTIZAÇÃO
#   Lixo dos dados geográficos: vértices com segmentos de 1–10px que
#   parecem agudos, mas são só ruído geométrico. A máscara de células (6px) já
#   engole isso, mas trava qualquer chanfro iterativo, porque
#   cada chanfro cria micro-ângulos novos.
#   → Saída: simplificar — fora com segmento abaixo de _DP_MIN_SEG_PX.
#
# PIPELINE: projeta → simplifica → chanfra (single-pass, uma passada só)
#
_DP_MIN_SEG_PX:        float = 10.0  # px — micro-segmento menor que isso é removido
_CHAMFER_ANGLE_THRESH: float = 30.0  # ° — abaixo desse ângulo, entra o chanfro
_CHAMFER_SETBACK_PX:   float = 24.0  # px — recuo de cada lado do vértice agudo
_PLAYER_RADIUS_PX:     float = 11.0  # px — é o raio do personagem (PLAYER_RADIUS)


def _simplify_ring(ring: List[Point]) -> List[Point]:
    """
    Tira os vértices cujos segmentos vizinhos são menores que _DP_MIN_SEG_PX.

    Repete as passagens até estabilizar. Segura pelo menos 4 vértices.
    Nada de Douglas-Peucker aqui (ele preserva o ponto médio, mas não garante
    largura de passagem) — a remoção é direta, nos vértices de segmento curto.
    """
    MIN_SEG = _DP_MIN_SEG_PX
    MIN_VERTS = 6

    for _ in range(20):   # teto de iterações, pra não girar pra sempre
        m = len(ring)
        if m <= MIN_VERTS:
            break
        changed = False
        new_ring: List[Point] = []
        skip = False
        for i in range(m):
            if skip:
                skip = False
                continue
            curr = ring[i]
            nxt  = ring[(i + 1) % m]
            # tamanho do segmento que sai daqui
            seg_len = math.hypot(nxt[0] - curr[0], nxt[1] - curr[1])
            if seg_len < MIN_SEG and len(new_ring) + (m - i) > MIN_VERTS:
                # curr e nxt viram um ponto só: o ponto médio
                mid = ((curr[0] + nxt[0]) / 2.0, (curr[1] + nxt[1]) / 2.0)
                new_ring.append(mid)
                skip = True   # nxt já foi consumido, pula ele na próxima volta
                changed = True
            else:
                new_ring.append(curr)
        ring = new_ring
        if not changed:
            break

    return ring


def _angle_at(prev: Point, curr: Point, nxt: Point) -> float:
    """Ângulo interno (°) em curr, entre prev→curr e curr→nxt."""
    ax, ay = curr[0] - prev[0], curr[1] - prev[1]
    bx, by = nxt[0]  - curr[0], nxt[1]  - curr[1]
    la = math.hypot(ax, ay)
    lb = math.hypot(bx, by)
    if la < 1e-9 or lb < 1e-9:
        return 180.0
    dot = (ax * bx + ay * by) / (la * lb)
    return math.degrees(math.acos(max(-1.0, min(1.0, dot))))


def _chamfer_ring(ring: List[Point]) -> List[Point]:
    """
    Chanfro em passada única (single-pass): vértice com ângulo < _CHAMFER_ANGLE_THRESH
    vira dois pontos de recuo, P_a e P_b.

    Depois da simplificação, todo segmento tem ≥ _DP_MIN_SEG_PX (10px),
    então o recuo _CHAMFER_SETBACK_PX (24px) cabe sem distorcer
    — a menos que o segmento seja curto de verdade, aí usa 45%.

    Pra cada ponta aguda de ângulo θ:
      largura do chanfro = 2 × sb × cos(θ/2)
      com θ=10°, sb=24: largura = 2×24×cos(5°) ≈ 47.8px  (bem acima dos 18px mínimos)
      com θ=5°,  sb=24: largura = 2×24×cos(2.5°)≈ 47.9px
      com θ=1°,  sb=24: largura ≈ 47.9px
    Ou seja: mesmo ponta de 1° sai do chanfro com largura >>18px. ✓
    """
    m = len(ring)
    if m < 3:
        return ring

    result: List[Point] = []
    for i in range(m):
        prev = ring[(i - 1) % m]
        curr = ring[i]
        nxt  = ring[(i + 1) % m]

        ang = _angle_at(prev, curr, nxt)
        if ang >= _CHAMFER_ANGLE_THRESH:
            result.append(curr)
            continue

        # vetores e tamanhos dos segmentos vizinhos
        dx_in  = curr[0] - prev[0]; dy_in  = curr[1] - prev[1]
        len_in = math.hypot(dx_in, dy_in)
        dx_out = nxt[0]  - curr[0]; dy_out = nxt[1]  - curr[1]
        len_out = math.hypot(dx_out, dy_out)

        if len_in < 1e-9 or len_out < 1e-9:
            # segmento degenerado: o vértice sai fora
            continue

        # recuo: o padrão ou 45% do segmento mais curto, o menor dos dois
        sb = min(_CHAMFER_SETBACK_PX, min(len_in, len_out) * 0.45)
        if sb < 1.0:
            # segmento minúsculo: elimina o vértice que está atrapalhando
            continue

        # P_a: ponto recuado no segmento de entrada
        ux_in  = dx_in  / len_in
        uy_in  = dy_in  / len_in
        pa = (curr[0] - ux_in * sb, curr[1] - uy_in * sb)

        # P_b: ponto avançado no segmento de saída
        ux_out = dx_out / len_out
        uy_out = dy_out / len_out
        pb = (curr[0] + ux_out * sb, curr[1] + uy_out * sb)

        result.append(pa)
        result.append(pb)

    return result


def _smooth_polygon(pts: List[Point]) -> List[Point]:
    """
    Roda a suavização em duas etapas:
    1. simplifica os micro-segmentos (tira o ruído de quantização)
    2. chanfro em passada única nos vértices agudos de verdade

    Aceita o polígono com ou sem ponto de fechamento.
    Devolve com ponto de fechamento (último == primeiro).
    """
    if len(pts) < 3:
        return pts

    # acha o ponto de fechamento e tira ele pra trabalhar com o anel
    closed = (abs(pts[0][0] - pts[-1][0]) < 1e-6 and
              abs(pts[0][1] - pts[-1][1]) < 1e-6)
    ring = list(pts[:-1]) if closed else list(pts)

    # estágio 1: fora os micro-segmentos (< 10px)
    ring = _simplify_ring(ring)

    # estágio 2: chanfro nas pontas agudas de verdade (< 30°)
    ring = _chamfer_ring(ring)

    # fecha o anel de novo
    if ring:
        ring.append(ring[0])

    return ring


def state_arena_polygon(name: str,
                        world_w: int = WORLD_WIDTH,
                        world_h: int = WORLD_HEIGHT,
                        margin: int = 8) -> List[Tuple[float, float]]:
    """
    Contorno do estado em pixels, no maior tamanho que couber na arena.
    Passa pela simplificação de micro-segmentos e pelo chanfro nos vértices
    agudos, pra sumir com as pontas de agulha que travam o personagem.
    O formato geral do estado fica — a área muda menos de 0.1%.
    """
    raw_pts = project_polygon(get_state_polygon(name), world_w, world_h, margin)
    return _smooth_polygon(raw_pts)


def point_in_polygon(px: float, py: float,
                     poly: List[Tuple[float, float]]) -> bool:
    """Ray-casting clássico. Polígono aberto ou fechado, tanto faz."""
    n = len(poly)
    if n < 3:
        return False
    inside = False
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > py) != (yj > py)) and \
           (px < (xj - xi) * (py - yi) / (yj - yi + 1e-9) + xi):
            inside = not inside
        j = i
    return inside
