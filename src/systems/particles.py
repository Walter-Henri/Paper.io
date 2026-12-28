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
    def __init__(self, max_particles: int = 800, gpu=None):
        self.max_particles = max_particles
        # Camada GPU opcional (src/systems/gpu_effects.py): ligada,
        # os emit_* delegam pra ela (milhares de partículas com glow
        # + pós-processamento); desligada, tudo é exatamente o CPU
        # de sempre. A troca pode acontecer no meio da partida.
        self.gpu = gpu
        self.particles: Deque[Particle] = deque(maxlen=max_particles)
        self.rings: Deque[dict] = deque(maxlen=24)
        # Feixes temporários (teletransporte do Retorno): linha de luz
        # ligando saída e chegada, some em ~0,45 s.
        self.beams: Deque[dict] = deque(maxlen=12)
        self._beam_surf: pygame.Surface | None = None

    def attach_gpu(self, gpu) -> None:
        self.gpu = gpu

    @property
    def _gpu_on(self) -> bool:
        return self.gpu is not None and getattr(self.gpu, "enabled", False)

    def clear(self) -> None:
        self.particles.clear()
        self.rings.clear()
        self.beams.clear()
        if self.gpu is not None:
            self.gpu.clear()

    def emit_ring(self, x: float, y: float,
                  color: Tuple[int, int, int],
                  max_radius: float = 48.0,
                  life: float = 0.35) -> None:
        if self._gpu_on:
            self.gpu.emit_ring(x, y, color, max_radius=max_radius,
                               life=life)
            return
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
        if self._gpu_on:
            self.gpu.emit_burst(x, y, color, count=count,
                                speed=speed, life=life)
            return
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
        if self._gpu_on:
            self.gpu.emit_claim(points, color)
            return
        step = max(1, len(points) // 25)
        for i in range(0, len(points), step):
            px, py = points[i]
            self.emit_burst(px, py, color, count=4, speed=60, life=0.45)

    def emit_death(self, x: float, y: float,
                   color: Tuple[int, int, int]) -> None:
        if self._gpu_on:
            self.gpu.emit_death(x, y, color)
            return
        self.emit_burst(x, y, color,           count=35, speed=180, life=0.85)
        self.emit_burst(x, y, (255, 255, 255), count=12, speed=100, life=0.5)

    def emit_teleport(self, x1: float, y1: float,
                      x2: float, y2: float,
                      color: Tuple[int, int, int] = (255, 200, 40)) -> None:
        """Efeito completo do Retorno: explosão e anel onde a cabeça
        estava, feixe de partículas ligando saída e chegada e clarão
        com anel onde pousa. Curto (~0,5 s), sem bloquear o jogo."""
        if self._gpu_on:
            self.gpu.emit_teleport(x1, y1, x2, y2, color)
            return
        white = (255, 246, 214)
        # Saída: a cabeça some num clarão dourado.
        self.emit_burst(x1, y1, color, count=26, speed=175, life=0.55)
        self.emit_burst(x1, y1, white, count=10, speed=110, life=0.4)
        self.emit_ring(x1, y1, color, max_radius=56.0, life=0.45)
        # Feixe: partículas espalhadas ao longo do caminho, com leve
        # dispersão perpendicular, mais a linha de luz que desbota.
        dist = math.hypot(x2 - x1, y2 - y1)
        if dist > 24.0:
            self.beams.append({
                "x1": x1, "y1": y1, "x2": x2, "y2": y2,
                "color": color, "life": 0.45, "max_life": 0.45,
            })
            steps = max(8, min(42, int(dist / 26.0)))
            px = -(y2 - y1) / dist
            py = (x2 - x1) / dist
            for i in range(steps + 1):
                t = i / steps
                jitter = random.uniform(-7.0, 7.0)
                self._add(Particle(
                    x1 + (x2 - x1) * t + px * jitter,
                    y1 + (y2 - y1) * t + py * jitter,
                    px * random.uniform(-26.0, 26.0),
                    py * random.uniform(-26.0, 26.0) - 18.0,
                    random.uniform(0.3, 0.5),
                    color if i % 3 else white,
                    size=random.randint(2, 5),
                    gravity=-30.0,
                ))
        # Chegada: clarão e anel onde a cabeça pousa no território.
        self.emit_burst(x2, y2, color, count=26, speed=165, life=0.55)
        self.emit_burst(x2, y2, white, count=12, speed=120, life=0.42)
        self.emit_ring(x2, y2, color, max_radius=62.0, life=0.5)
        self.emit_ring(x2, y2, white, max_radius=34.0, life=0.35)

    def emit_combo(self, x: float, y: float,
                   color1: Tuple[int, int, int],
                   color2: Tuple[int, int, int],
                   radius: float = 56.0,
                   combo_id=None) -> None:
        """Assinatura visual de ativação de combo: explosão de
        partículas nas cores dos dois itens + dois anéis, um de
        cada cor, expandindo juntos."""
        if self._gpu_on:
            self.gpu.emit_combo(x, y, color1, color2, radius=radius,
                                combo_id=combo_id)
            return
        self.emit_burst(x, y, color1, count=18, speed=170, life=0.55)
        self.emit_burst(x, y, color2, count=18, speed=140, life=0.55)
        self.emit_ring(x, y, color1, max_radius=radius, life=0.45)
        self.emit_ring(x, y, color2, max_radius=radius * 0.72,
                       life=0.5)

    def emit_vortex(self, x: float, y: float,
                    color1: Tuple[int, int, int],
                    color2: Tuple[int, int, int]) -> None:
        """Espiral do Vórtice (Turbo+Ímã): partículas orbitando a
        cabeça e fechando pro centro, nas cores dos dois itens."""
        if self._gpu_on:
            self.gpu.emit_vortex(x, y, color1, color2)
            return
        for i in range(4):
            ang = random.uniform(0, math.tau)
            r = random.uniform(34.0, 52.0)
            px = x + math.cos(ang) * r
            py = y + math.sin(ang) * r
            # velocidade tangencial (giro) + um empurrão pro centro
            vx = -math.sin(ang) * 190.0 - math.cos(ang) * 70.0
            vy = math.cos(ang) * 190.0 - math.sin(ang) * 70.0
            self._add(Particle(
                px, py, vx, vy, random.uniform(0.3, 0.45),
                color1 if i % 2 else color2,
                size=random.randint(2, 4), gravity=0.0,
            ))

    def update(self, dt: float) -> None:
        if self._gpu_on:
            self.gpu.update(dt)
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
        if self.beams:
            for _ in range(len(self.beams)):
                b = self.beams.popleft()
                b["life"] -= dt
                if b["life"] > 0:
                    self.beams.append(b)

    def draw(self, surface: pygame.Surface,
             ox: float, oy: float) -> None:
        # Feixes do teletransporte por baixo dos anéis/partículas:
        # linha grossa translúcida + núcleo claro, desbotando juntos.
        for bm in self.beams:
            x1, y1 = int(bm["x1"] - ox), int(bm["y1"] - oy)
            x2, y2 = int(bm["x2"] - ox), int(bm["y2"] - oy)
            if (max(x1, x2) < -20 or min(x1, x2) > SCREEN_WIDTH + 20
                    or max(y1, y2) < -20 or min(y1, y2) > SCREEN_HEIGHT + 20):
                continue
            frac = max(0.0, bm["life"] / bm["max_life"])
            if self._beam_surf is None:
                self._beam_surf = pygame.Surface(
                    (SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
            beam = self._beam_surf
            beam.fill((0, 0, 0, 0))
            pygame.draw.line(beam, (*bm["color"], int(120 * frac)),
                             (x1, y1), (x2, y2), 7)
            pygame.draw.line(beam, (255, 246, 214, int(200 * frac)),
                             (x1, y1), (x2, y2), 2)
            surface.blit(beam, (0, 0))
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
