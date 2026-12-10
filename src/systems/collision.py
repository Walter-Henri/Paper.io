"""
collision.py — TerritórIO: Edição Brasil
-----------------------------------------
Responsabilidade:
    Detectar colisões entre a cabeça de cada entidade e os segmentos
    de trilha das demais entidades no mapa.

Regras de eliminação (Paper.io):
    - Passar sobre o PRÓPRIO rastro NÃO mata, nem jogador nem bot.
    - Quem CORTA a trilha alheia mata o DONO da trilha: o par é
      (killer=cabeça que tocou, victim=dono da trilha). O cortador
      nunca morre por isso; ele fica com o território da vítima.
    - Escudo no DONO da trilha protege o dono contra o corte.

Retorna lista de pares (killer, victim) sem duplicatas de vítima.
Não aplica as mortes diretamente — isso é responsabilidade de game.py.
"""

from __future__ import annotations

import math
from typing import List, Optional, Tuple

from src.config.game_config import KILL_RADIUS
from src.entities.player import Entity


def _point_to_segment_dist2(px: float, py: float,
                             ax: float, ay: float,
                             bx: float, by: float) -> float:
    """Distância quadrática mínima entre (px, py) e o segmento (ax,ay)→(bx,by)."""
    abx, aby = bx - ax, by - ay
    apx, apy = px - ax, py - ay
    ab_len2  = abx * abx + aby * aby
    if ab_len2 < 1e-6:
        return apx * apx + apy * apy
    t = (apx * abx + apy * aby) / ab_len2
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    dx = px - (ax + t * abx)
    dy = py - (ay + t * aby)
    return dx * dx + dy * dy


def _point_to_segment_dist(px: float, py: float,
                            ax: float, ay: float,
                            bx: float, by: float) -> float:
    """
    Distância mínima entre o ponto (px, py) e o segmento (ax,ay)→(bx,by).
    """
    return math.sqrt(_point_to_segment_dist2(px, py, ax, ay, bx, by))


def check_collisions(
    entities: List[Entity],
    player_entity: Entity,
    shield_active: bool,
    shield_blocks_out: Optional[List[Entity]] = None,
) -> List[Tuple[Entity, Entity]]:
    """
    Verifica colisões trilha→cabeça entre todas as entidades vivas.

    Regras implementadas:
        1. Próprio rastro: ignorado para todos — nunca gera morte.
        2. Trilha ALHEIA: quem corta mata o DONO da trilha
           (killer=cabeça que tocou, victim=dono da trilha).
        3. Escudo no dono da trilha protege o dono contra o corte.
    """
    kills: List[Tuple[Entity, Entity]] = []

    for head in entities:
        if not head.alive:
            continue
        hx, hy = head.x, head.y
        radius = max(KILL_RADIUS, head.radius + 2)
        radius2 = radius * radius

        for trail_owner in entities:
            if not trail_owner.alive or not trail_owner.trail.active:
                continue

            # Ignora o proprio rastro: passar sobre ele nao mata ninguem
            if trail_owner is head:
                continue

            trail = trail_owner.trail
            points = trail.points
            if len(points) < 2:
                continue

            # Rejeita rapido pela caixa da trilha antes de varrer os segmentos
            if (hx < trail.min_x - radius or hx > trail.max_x + radius
                    or hy < trail.min_y - radius or hy > trail.max_y + radius):
                continue

            # Testa cada segmento da trilha alheia contra a cabeca
            hit = False
            ax, ay = points[0]
            for i in range(1, len(points)):
                bx, by = points[i]
                if _point_to_segment_dist2(hx, hy, ax, ay, bx, by) < radius2:
                    hit = True
                    break
                ax, ay = bx, by

            if not hit:
                continue

            # Escudo no dono da trilha protege o dono contra o corte
            trail_owner_shielded = (
                (trail_owner is player_entity and shield_active)
                or getattr(trail_owner, "shield_active", False)
            )
            if trail_owner_shielded:
                if shield_blocks_out is not None:
                    shield_blocks_out.append(trail_owner)
                continue   # Dono protegido: ignora este corte e testa as outras trilhas

            kills.append((head, trail_owner))
            break   # Uma colisao por cabeca basta neste frame

    # Remove vitimas duplicadas: cada entidade morre no maximo uma vez por frame
    seen:   set  = set()
    unique: list = []
    for killer, victim in kills:
        if victim.id not in seen:
            seen.add(victim.id)
            unique.append((killer, victim))
    return unique
