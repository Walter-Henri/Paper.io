# Responsabilidade:
# Representar e gerenciar a trilha deixada por uma entidade
# enquanto ela se move fora do próprio território.
# Armazena pontos, controla distância mínima entre amostras
# e verifica proximidade ao ponto inicial (para fechar o loop).
#
# Trilha do personagem. Amostra pontos e testa proximidade do inicio.
#   · add_point filtra pontos que causariam zigue-zague angular
#     (ângulo de deflexão > MAX_DEFLECT_DEG em relação ao segmento anterior)
#   · A filtragem é suave: só rejeita pontos se a deflexão for muito grande
#     E a distância for pequena (evita rejeitar mudanças de direção legítimas)
#   · Sem buffer circular nem interpolação pesada — apenas 1 teste de ângulo
#
# Não contém lógica de jogo, colisão ou renderização.

from __future__ import annotations
import math
from typing import List, Tuple

Point = Tuple[float, float]

# Deflexão máxima (°) permitida por passo para suprimir o serrote.
# Pontos com deflexão maior APENAS se a distância ao anterior for < JITTER_DIST
# são descartados. Mudanças de direção genuínas (longe da borda) são preservadas.
_MAX_DEFLECT_DEG: float = 45.0
_JITTER_DIST:     float = 2.0   # px — distancia abaixo da qual aplica o filtro


class Trail:
    __slots__ = ("owner_id", "color", "points", "active",
                 "min_x", "min_y", "max_x", "max_y")

    def __init__(self, owner_id: int, color: Tuple[int, int, int]):
        self.owner_id = owner_id
        self.color    = color
        self.points:  List[Point] = []
        self.active   = True
        self.min_x    = 0.0
        self.min_y    = 0.0
        self.max_x    = 0.0
        self.max_y    = 0.0

    def _recompute_bbox(self) -> None:
        # Recalcula min/max a partir dos pontos atuais; usada quando um
        # ponto e substituido, porque _expand_bbox so cresce a caixa.
        xs = [p[0] for p in self.points]
        ys = [p[1] for p in self.points]
        self.min_x, self.max_x = min(xs), max(xs)
        self.min_y, self.max_y = min(ys), max(ys)

    def _expand_bbox(self, x: float, y: float) -> None:
        if len(self.points) == 1:
            self.min_x = self.max_x = x
            self.min_y = self.max_y = y
        else:
            if x < self.min_x: self.min_x = x
            elif x > self.max_x: self.max_x = x
            if y < self.min_y: self.min_y = y
            elif y > self.max_y: self.max_y = y

    def add_point(self, x: float, y: float,
                  min_dist: float = 3.5) -> None:
        """
        Adiciona (x,y) à trilha se a distância ao último ponto >= min_dist.
        Filtra micro-zigue-zagues: descarta o ponto se a deflexão em relação
        ao segmento anterior for excessiva E a distância for pequena.
        """
        if not self.points:
            self.points.append((x, y))
            self.min_x = self.max_x = x
            self.min_y = self.max_y = y
            return

        last = self.points[-1]
        dx, dy = x - last[0], y - last[1]
        dist2 = dx * dx + dy * dy

        if dist2 < min_dist * min_dist:
            return   # ponto muito próximo — descarta

        dist = math.sqrt(dist2)
        if dist < 1e-9:
            return   # cabeça parada no mesmo ponto (min_dist=0): sem ponto
            # novo. Sem isto, o cálculo do cosseno abaixo dividia por zero
            # (ZeroDivisionError) e o update() abortava a partida.

        # Filtro anti-serrote: so para micro-tremor (< 2 px). Curva legitima
        # de 90 graus tem o proximo ponto a ~3,5 px (amostragem da trilha):
        # com o limite antigo de 6 px o canto do loop era substituido por
        # uma diagonal e o poligono de claim perdia o canto.
        if dist < _JITTER_DIST and len(self.points) >= 2:
            prev = self.points[-2]
            # Vetor do segmento anterior
            ax, ay = last[0] - prev[0], last[1] - prev[1]
            la = math.hypot(ax, ay)
            if la > 1e-9:
                # Vetor do novo segmento
                bx, by = dx, dy
                lb = dist
                # Cosseno do ângulo entre os dois segmentos
                cos_ang = (ax * bx + ay * by) / (la * lb)
                # Ângulo de deflexão (0° = mesma direção, 180° = inversão)
                ang = math.degrees(math.acos(max(-1.0, min(1.0, cos_ang))))
                if ang > _MAX_DEFLECT_DEG:
                    # Deflexao excessiva em distancia curta: serrote.
                    # Substitui o ultimo ponto pela posicao atual (mantem
                    # a suavidade) e refaz a caixa: o ponto substituido
                    # podia ser o extremo dela e _expand_bbox so cresce.
                    self.points[-1] = (x, y)
                    self._recompute_bbox()
                    return

        self.points.append((x, y))
        self._expand_bbox(x, y)

    def set_points(self, points) -> None:
        """Substitui a trilha por pontos recebidos via rede, com bbox correta.
        A atribuição direta a .points (código antigo no cliente) deixava
        min/max obsoletos: trilha fora da tela era desenhada e trilha visível
        era descartada pelo culling em Entity.draw()."""
        self.points = [(float(x), float(y)) for x, y in points]
        if self.points:
            xs = [p[0] for p in self.points]; ys = [p[1] for p in self.points]
            self.min_x, self.max_x = min(xs), max(xs)
            self.min_y, self.max_y = min(ys), max(ys)
        else:
            self.min_x = self.min_y = self.max_x = self.max_y = 0.0
        self.active = len(self.points) >= 2

    def clear(self) -> None:
        self.points.clear()
        self.active = True
        self.min_x = self.min_y = self.max_x = self.max_y = 0.0

    def is_near_start(self, x: float, y: float,
                      threshold: float = 22.0) -> bool:
        if len(self.points) < 4:
            return False
        sx, sy = self.points[0]
        return (x - sx) ** 2 + (y - sy) ** 2 <= threshold * threshold
