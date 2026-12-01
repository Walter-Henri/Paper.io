"""
collision.py — TerritórIO: Edição Brasil
-----------------------------------------
Responsabilidade:
    Detectar colisões entre a cabeça de cada entidade e os segmentos
    de trilha das demais entidades no mapa.

Regras de eliminação:
    - Nenhuma entidade (jogador ou bot) morre pela PRÓPRIA trilha.
      Autocolisão é completamente ignorada para todos.
    - Uma entidade morre ao tocar a trilha de OUTRA entidade.
    - O escudo ativo protege o JOGADOR de morrer por trilha alheia.

Retorna lista de pares (killer, victim) sem duplicatas de vítima.
Não aplica as mortes diretamente — isso é responsabilidade de game.py.

Correção v1.3.2:
    Autocolisão removida também para bots (antes era parcialmente
    mantida via MIN_SELF_TRAIL / SELF_IMMUNITY_POINTS, o que causava
    eliminação incorreta ao atravessar a própria trilha).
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
        1. Autocolisão ignorada para TODOS (jogador e bots).
           Nenhuma entidade morre ao atravessar a própria trilha.
        2. Colisão com trilha ALHEIA elimina a entidade colidindo (quem cortou é killer,
           dono da trilha é victim).
        3. Escudo ativo protege o jogador (e bots com escudo) de morrer ao tocar trilha.
    """
    kills: List[Tuple[Entity, Entity]] = []

    for head in entities:
        if not head.alive:
            continue
        hx, hy = head.x, head.y
        radius = max(KILL_RADIUS, head.radius + 2)
        radius2 = radius * radius
        head_shielded = (
            (head is player_entity and shield_active)
            or getattr(head, "shield_active", False)
        )

        for trail_owner in entities:
            if not trail_owner.alive or not trail_owner.trail.active:
                continue

            # REGRA 1: autocolisão ignorada para todos
            if trail_owner is head:
                continue

            trail = trail_owner.trail
            points = trail.points
            if len(points) < 2:
                continue

            # Rejeição rápida por AABB da trilha antes de iterar segmentos
            if (hx < trail.min_x - radius or hx > trail.max_x + radius
                    or hy < trail.min_y - radius or hy > trail.max_y + radius):
                continue

            # Verifica cada segmento da trilha alheia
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

            # REGRA 2: escudo protege a entidade contra a trilha alheia,
            # mas a trilha do protegido/atacante não causa morte indevida.
            if head_shielded:
                if shield_blocks_out is not None:
                    shield_blocks_out.append(head)
                break   # protegido — ignora todos os hits desta iteração

            kills.append((head, trail_owner))
            break   # uma colisão por cabeça é suficiente

    # Remove duplicatas de vítimas (cada entidade morre no máximo uma vez)
    seen:   set  = set()
    unique: list = []
    for killer, victim in kills:
        if victim.id not in seen:
            seen.add(victim.id)
            unique.append((killer, victim))
    return unique
