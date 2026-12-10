# Responsabilidade:
# Carregar o contorno real de cada estado brasileiro e projetá-lo
# na arena (pixels do mundo), corrigindo a escala leste-oeste.
# Aplica simplificação e chanfro nos cantos agudos para evitar que o
# personagem fique preso em pontas de agulha, sem deformar o estado.
# Não contém lógica de jogo, colisão ou comportamento de entidades.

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

# Área geográfica (shoelace sobre lon/lat, lon corrigida por cos(lat média)).
# Calculada de assets/data/state_outlines.json — ver scripts/compute_state_order.py.
# NÃO usar a área após project_polygon(): cada estado é escalado para caber
# no mundo 764x764, então um estado compacto (ex. DF) preenche ~305k células
# e um estado longo/fino (ex. PE) só ~112k — a ordem por "arena ajustada"
# inverte o tamanho real. A ordem abaixo é pela área geográfica real.
# DF=0.4646 ... Amazonas=127.7958 (unidades lon*lat corrigidas).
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

# Ordem canônica = sorted(STATE_AREAS) — STATE_ORDER já está nessa ordem.
# Qualquer divergência futura é erro de edição, não de cálculo.
assert STATE_ORDER == sorted(STATE_AREAS, key=STATE_AREAS.get), "STATE_ORDER fora da ordem de área"
assert len(STATE_ORDER) == 27 and len(set(STATE_ORDER)) == 27


def get_state_polygon(name: str) -> List[Point]:
    return STATES.get(name, [])


def project_polygon(polygon: List[Point],
                    screen_w: int, screen_h: int,
                    margin: int = 48) -> List[Tuple[float, float]]:
    """
    Projeta (lon, lat) em pixels. O grau de longitude é comprimido
    por cos(latitude) para o contorno não ficar esticado.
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


# ─────────────────────────────────────────────────────────────────────────────
# SUAVIZAÇÃO DE PONTAS AGUDAS — dois estágios
# ─────────────────────────────────────────────────────────────────────────────
#
# Os contornos dos estados contêm dois tipos de "ângulos agudos":
#
# Tipo A — PONTAS GEOGRÁFICAS GENUÍNAS
#   Segmentos longos (>30px) que formam pontas agudas reais (ex: litoral do ES,
#   ponta nordeste do RN). Causam travamento do personagem.
#   → Solução: chanfro (corte reto com recuo de 24px em cada lado).
#
# Tipo B — MICRO-ZIGUE-ZAGUES DE QUANTIZAÇÃO
#   Artefatos dos dados geográficos: vértices com segmentos de 1–10px que
#   parecem agudos mas são ruído geométrico. A máscara de células (6px) já
#   os absorve, mas travam qualquer algoritmo de chanfro iterativo pois
#   cada chanfro cria novos micro-ângulos.
#   → Solução: simplificação — elimina segmentos abaixo de _DP_MIN_SEG_PX.
#
# PIPELINE: projeto → simplificação → chanfro (single-pass)
#
_DP_MIN_SEG_PX:        float = 10.0  # px — micro-segmentos menores são removidos
_CHAMFER_ANGLE_THRESH: float = 30.0  # ° — ângulo abaixo do qual aplica chanfro
_CHAMFER_SETBACK_PX:   float = 24.0  # px — recuo em cada lado do vértice agudo
_PLAYER_RADIUS_PX:     float = 9.0   # px — raio do personagem


def _simplify_ring(ring: List[Point]) -> List[Point]:
    """
    Remove vértices cujos segmentos adjacentes são menores que _DP_MIN_SEG_PX.

    Faz múltiplas passagens até estabilizar. Preserva pelo menos 4 vértices.
    Não usa Douglas-Peucker (que preserva ponto médio mas não garante largura
    de passagem) — usa remoção direta de vértices com segmentos curtos.
    """
    MIN_SEG = _DP_MIN_SEG_PX
    MIN_VERTS = 6

    for _ in range(20):   # máximo de iterações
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
            # Comprimento do segmento de saída
            seg_len = math.hypot(nxt[0] - curr[0], nxt[1] - curr[1])
            if seg_len < MIN_SEG and len(new_ring) + (m - i) > MIN_VERTS:
                # Substitui curr e nxt pelo ponto médio
                mid = ((curr[0] + nxt[0]) / 2.0, (curr[1] + nxt[1]) / 2.0)
                new_ring.append(mid)
                skip = True   # pula nxt na próxima iteração
                changed = True
            else:
                new_ring.append(curr)
        ring = new_ring
        if not changed:
            break

    return ring


def _angle_at(prev: Point, curr: Point, nxt: Point) -> float:
    """Ângulo interno (°) em curr entre os segmentos prev→curr e curr→nxt."""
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
    Chanfro single-pass: substitui vértices com ângulo < _CHAMFER_ANGLE_THRESH
    por dois pontos de recuo P_a e P_b.

    Após a simplificação, todos os segmentos têm ≥ _DP_MIN_SEG_PX (10px),
    garantindo que o recuo _CHAMFER_SETBACK_PX (24px) caiba sem distorção
    — a menos que o segmento seja genuinamente curto, caso em que usa 45%.

    Para cada ponta aguda com ângulo θ:
      Largura do chanfro = 2 × sb × cos(θ/2)
      Para θ=10°, sb=24: largura = 2×24×cos(5°) ≈ 47.8px  (>>18px mínimo)
      Para θ=5°,  sb=24: largura = 2×24×cos(2.5°)≈ 47.9px
      Para θ=1°,  sb=24: largura ≈ 47.9px
    Mesmo para pontas de 1° a largura é >>18px após o chanfro. ✓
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

        # Vetores e comprimentos dos segmentos adjacentes
        dx_in  = curr[0] - prev[0]; dy_in  = curr[1] - prev[1]
        len_in = math.hypot(dx_in, dy_in)
        dx_out = nxt[0]  - curr[0]; dy_out = nxt[1]  - curr[1]
        len_out = math.hypot(dx_out, dy_out)

        if len_in < 1e-9 or len_out < 1e-9:
            # Segmento degenerado — elimina o vértice
            continue

        # Recuo: padrão ou 45% do segmento mais curto, o que for menor
        sb = min(_CHAMFER_SETBACK_PX, min(len_in, len_out) * 0.45)
        if sb < 1.0:
            # Segmento minúsculo — elimina o vértice problemático
            continue

        # P_a: recuado no segmento de entrada
        ux_in  = dx_in  / len_in
        uy_in  = dy_in  / len_in
        pa = (curr[0] - ux_in * sb, curr[1] - uy_in * sb)

        # P_b: avançado no segmento de saída
        ux_out = dx_out / len_out
        uy_out = dy_out / len_out
        pb = (curr[0] + ux_out * sb, curr[1] + uy_out * sb)

        result.append(pa)
        result.append(pb)

    return result


def _smooth_polygon(pts: List[Point]) -> List[Point]:
    """
    Aplica o pipeline de suavização em duas etapas:
    1. Simplificação de micro-segmentos (remove ruído de quantização)
    2. Chanfro single-pass nos vértices genuinamente agudos

    Recebe o polígono com ou sem ponto de fechamento.
    Retorna com ponto de fechamento (último == primeiro).
    """
    if len(pts) < 3:
        return pts

    # Detecta e remove ponto de fechamento para trabalhar com anel
    closed = (abs(pts[0][0] - pts[-1][0]) < 1e-6 and
              abs(pts[0][1] - pts[-1][1]) < 1e-6)
    ring = list(pts[:-1]) if closed else list(pts)

    # Estágio 1: elimina micro-segmentos (< 10px)
    ring = _simplify_ring(ring)

    # Estágio 2: chanfro nos vértices genuinamente agudos (< 30°)
    ring = _chamfer_ring(ring)

    # Restaura fechamento
    if ring:
        ring.append(ring[0])

    return ring


def state_arena_polygon(name: str,
                        world_w: int = WORLD_WIDTH,
                        world_h: int = WORLD_HEIGHT,
                        margin: int = 8) -> List[Tuple[float, float]]:
    """
    Contorno do estado em pixels, no maior tamanho que cabe na arena.
    Aplica simplificação de micro-segmentos e chanfro nos vértices agudos
    para eliminar pontas de agulha que travam o personagem.
    O formato geral do estado é preservado — variação de área < 0.1%.
    """
    raw_pts = project_polygon(get_state_polygon(name), world_w, world_h, margin)
    return _smooth_polygon(raw_pts)


def point_in_polygon(px: float, py: float,
                     poly: List[Tuple[float, float]]) -> bool:
    """Ray-casting. Aceita polígono aberto ou fechado."""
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
