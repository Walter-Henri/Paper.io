# Pra que serve este arquivo:
# Cria, atualiza, desenha e apaga as partículas da tela.
# Tem emissor de burst, de trilha e de morte.
# Regra de jogo, colisão e comportamento de entidade ficam de fora.

from __future__ import annotations
from collections import deque
from typing import Deque, List, Tuple
import random
import math
import pygame

from src.config.game_config import SCREEN_WIDTH, SCREEN_HEIGHT


class Particle:
    __slots__ = ("x", "y", "vx", "vy", "life", "max_life",
                 "color", "size", "gravity")

    def __init__(self, x: float, y: float, vx: float, vy: float,
                 life: float, color: Tuple[int, int, int],
                 size: int = 3, gravity: float = 0.0):
        self.x        = x
        self.y        = y
        self.vx       = vx
        self.vy       = vy
        self.life     = life
        self.max_life = life
        self.color    = color
        self.size     = size
        self.gravity  = gravity

    def update(self, dt: float) -> bool:
        self.x  += self.vx * dt
        self.y  += self.vy * dt
        self.vy += self.gravity * dt
        self.life -= dt
        return self.life > 0

    def draw(self, surface: pygame.Surface, ox: float, oy: float) -> None:
        sx = int(self.x - ox)
        sy = int(self.y - oy)
        if sx < -12 or sx > SCREEN_WIDTH + 12 or sy < -12 or sy > SCREEN_HEIGHT + 12:
            return
        t = max(0.0, self.life / self.max_life)
        s = max(1, int(self.size * (0.4 + 0.6 * t)))
        pygame.draw.circle(surface, self.color, (sx, sy), s)


class ParticleSystem:
    def __init__(self, max_particles: int = 800):
        self.max_particles = max_particles
        self.particles: Deque[Particle] = deque(maxlen=max_particles)
        self.rings: Deque[dict] = deque(maxlen=24)

    def clear(self) -> None:
        self.particles.clear()
        self.rings.clear()

    def emit_ring(self, x: float, y: float,
                  color: Tuple[int, int, int],
                  max_radius: float = 48.0,
                  life: float = 0.35) -> None:
        self.rings.append({
            "x": x, "y": y, "color": color,
            "max_r": max_radius, "life": life, "max_life": life,
        })

    def _add(self, p: Particle) -> None:
        self.particles.append(p)

    def emit_burst(self, x: float, y: float,
                   color: Tuple[int, int, int],
                   count: int = 20,
                   speed: float = 120.0,
                   life: float = 0.6) -> None:
        for _ in range(count):
            angle = random.uniform(0, math.tau)
            sp    = random.uniform(speed * 0.3, speed)
            self._add(Particle(
                x, y,
                math.cos(angle) * sp,
                math.sin(angle) * sp,
                random.uniform(life * 0.5, life),
                color,
                size=random.randint(2, 5),
                gravity=random.uniform(0, 40),
            ))

    def emit_claim(self, points: List[Tuple[float, float]],
                   color: Tuple[int, int, int]) -> None:
        """Faísca espalhada pelos pontos do polígono que acabou de ser capturado."""
        if not points:
            return
        step = max(1, len(points) // 25)
        for i in range(0, len(points), step):
            px, py = points[i]
            self.emit_burst(px, py, color, count=4, speed=60, life=0.45)

    def emit_death(self, x: float, y: float,
                   color: Tuple[int, int, int]) -> None:
        self.emit_burst(x, y, color,           count=35, speed=180, life=0.85)
        self.emit_burst(x, y, (255, 255, 255), count=12, speed=100, life=0.5)

    def update(self, dt: float) -> None:
        if self.particles:
            for _ in range(len(self.particles)):
                p = self.particles.popleft()
                if p.update(dt):
                    self.particles.append(p)
        if self.rings:
            for _ in range(len(self.rings)):
                r = self.rings.popleft()
                r["life"] -= dt
                if r["life"] > 0:
                    self.rings.append(r)

    def draw(self, surface: pygame.Surface,
             ox: float, oy: float) -> None:
        if self.rings:
            for rg in self.rings:
                sx = int(rg["x"] - ox)
                sy = int(rg["y"] - oy)
                mr = int(rg["max_r"])
                if sx < -mr or sx > SCREEN_WIDTH + mr or sy < -mr or sy > SCREEN_HEIGHT + mr:
                    continue
                t = 1.0 - (rg["life"] / rg["max_life"])
                rad = max(4, int(rg["max_r"] * t))
                w = max(1, int(3 * (1.0 - t)))
                pygame.draw.circle(surface, rg["color"], (sx, sy), rad, w)
        if not self.particles:
            return
        for p in self.particles:
            p.draw(surface, ox, oy)
