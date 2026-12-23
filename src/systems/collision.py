"""
collision.py — colisão de trilha no TerritórIO: Edição Brasil
=============================================================
Pra que serve:
    Achar quando a cabeça de uma entidade encosta nos segmentos
    de trilha das outras entidades espalhadas pelo mapa.

Como funciona a eliminação (regra do Paper.io):
    - Passar por cima do PRÓPRIO rastro NÃO mata ninguém, nem jogador nem bot.
    - Quem CORTA a trilha de outro mata o DONO dela: o par sai como
      (killer=cabeça que tocou, victim=dono da trilha). Quem cortou
      nunca morre por isso e ainda fica com o território da vítima.
    - Se o DONO da trilha estiver de escudo, o escudo segura o corte.
    - Combo Aríete (Escudo+Turbo em quem corta): o corte ATRAVESSA o
      escudo do dono e mata mesmo assim — o custo no escudo de quem
      cortou é aplicado pelo game.py (ram_hits_out).

Devolve a lista de pares (killer, victim), sem repetir vítima.
Quem aplica a morte de fato não é aqui — isso fica com o game.py.
"""

from __future__ import annotations

import math
from typing import List, Optional, Tuple

from src.config.game_config import KILL_RADIUS
from src.entities.player import Entity


def _point_to_segment_dist2(px: float, py: float,
                             ax: float, ay: float,
                             bx: float, by: float) -> float:
    """Menor distância ao quadrado de (px, py) até o segmento (ax,ay)→(bx,by)."""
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
    Menor distância do ponto (px, py) até o segmento (ax,ay)→(bx,by).
    """
    return math.sqrt(_point_to_segment_dist2(px, py, ax, ay, bx, by))


def check_collisions(
    entities: List[Entity],
    player_entity: Entity,
    shield_active: bool,
    shield_blocks_out: Optional[List[Entity]] = None,
    ram_hits_out: Optional[List[Entity]] = None,
) -> List[Tuple[Entity, Entity]]:
    """
    Confere as colisões de trilha com cabeça entre todo mundo que está vivo.

    As regras são estas:
        1. Rastro próprio: ignorado pra todo mundo — nunca mata.
        2. Trilha dos OUTROS: quem corta mata o DONO dela
           (killer=cabeça que tocou, victim=dono da trilha).
        3. Escudo no dono da trilha segura o corte e ele não morre.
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

            # O próprio rastro a gente ignora: passar por cima dele não mata ninguém
            if trail_owner is head:
                continue

            trail = trail_owner.trail
            points = trail.points
            if len(points) < 2:
                continue

            # Antes de varrer segmento por segmento, descarta rápido pela caixa da trilha
            if (hx < trail.min_x - radius or hx > trail.max_x + radius
                    or hy < trail.min_y - radius or hy > trail.max_y + radius):
                continue

            # Aí sim testa cada pedaço da trilha dos outros contra a cabeça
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

            # Se o dono da trilha estiver de escudo, ele não morre no corte
            trail_owner_shielded = (
                (trail_owner is player_entity and shield_active)
                or getattr(trail_owner, "shield_active", False)
            )
            if trail_owner_shielded:
                # Aríete: quem corta de Escudo+Turbo atravessa o
                # escudo do dono da trilha. O corte vale (mata) e o
                # game.py cobra o preço no escudo do cortador.
                ram = (getattr(head, "shield_active", False)
                       and getattr(head, "turbo_active", False))
                if not ram:
                    if shield_blocks_out is not None:
                        shield_blocks_out.append(trail_owner)
                    continue   # Dono protegido, então pula esse corte e segue pras outras trilhas
                if ram_hits_out is not None:
                    ram_hits_out.append(head)

            # Sem break: cabeça que corta DUAS trilhas no mesmo frame mata
            # os dois donos. Antes só o primeiro da lista morria.
            kills.append((head, trail_owner))

    # Tira vítima repetida da lista: ninguém morre duas vezes no mesmo frame
    seen:   set  = set()
    unique: list = []
    for killer, victim in kills:
        if victim.id not in seen:
            seen.add(victim.id)
            unique.append((killer, victim))
    return unique
