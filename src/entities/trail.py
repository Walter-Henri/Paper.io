# Pra que serve este arquivo:
# Guardar e cuidar da trilha que uma entidade deixa pra trás
# enquanto anda fora do próprio território.
# Guarda os pontos, respeita a distância mínima entre amostras
# e avisa quando chega perto do ponto inicial (hora de fechar o loop).
# ---
# É a trilha do personagem: amostra ponto e testa se voltou pro início.
#   · o add_point barra ponto que ia virar zigue-zague angular
#     (deflexão acima de MAX_DEFLECT_DEG comparada ao segmento anterior)
#   · O filtro é de leve: só barra se a deflexão for grande demais
#     E a distância for pequena (pra não barrar virada de verdade)
#   · Nada de buffer circular ou interpolação pesada — é só 1 teste de ângulo
# ---
# Lógica de jogo, colisão e desenho ficam fora daqui.

from __future__ import annotations
import math
from typing import List, Tuple

Point = Tuple[float, float]

# Maior deflexão (°) aceita por passo antes de tratar como serrote.
# Ponto com deflexão maior só cai fora se estiver a menos de JITTER_DIST do anterior
# — aí ele é descartado. Virada genuína (longe da borda) continua valendo.
_MAX_DEFLECT_DEG: float = 45.0
_JITTER_DIST:     float = 2.0   # px — abaixo disso o filtro entra em ação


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
        # Refaz min/max olhando os pontos atuais; precisa disso quando um
        # ponto é substituído, porque o _expand_bbox só sabe crescer a caixa.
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
        Coloca (x,y) na trilha se ele estiver a pelo menos min_dist do último ponto.
        Também segura micro-zigue-zague: o ponto cai fora se a deflexão pro
        segmento anterior for exagerada E a distância for pequena.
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
            return   # perto demais do último — ignora

        dist = math.sqrt(dist2)
        if dist < 1e-9:
            return   # cabeça parada no mesmo lugar (min_dist=0): não entra ponto
            # novo. Sem essa trava, o cosseno ali embaixo dividia por zero
            # (ZeroDivisionError) e o update() derrubava a partida inteira.

        # Anti-serrote só pra micro-tremor (< 2 px). Uma curva de verdade
        # de 90° tem o próximo ponto a uns ~3,5 px (amostragem da trilha):
        # com o limite velho de 6 px, o canto do loop virava
        # uma diagonal e o polígono de claim perdia justamente o canto.
        if dist < _JITTER_DIST and len(self.points) >= 2:
            prev = self.points[-2]
            # Vetor de onde a trilha veio
            ax, ay = last[0] - prev[0], last[1] - prev[1]
            la = math.hypot(ax, ay)
            if la > 1e-9:
                # Vetor pra onde ela quer ir agora
                bx, by = dx, dy
                lb = dist
                # Cosseno entre esses dois vetores
                cos_ang = (ax * bx + ay * by) / (la * lb)
                # Deflexão em graus (0° = segue reto, 180° = voltou pra trás)
                ang = math.degrees(math.acos(max(-1.0, min(1.0, cos_ang))))
                if ang > _MAX_DEFLECT_DEG:
                    # Deflexão grande demais em distância curta: é serrote.
                    # Troca o último ponto pela posição atual (segura
                    # a suavidade) e refaz a caixa: o ponto que saiu
                    # podia ser o extremo dela, e o _expand_bbox só cresce.
                    self.points[-1] = (x, y)
                    self._recompute_bbox()
                    return

        self.points.append((x, y))
        self._expand_bbox(x, y)

    def set_points(self, points) -> None:
        """Troca a trilha pelos pontos que vieram da rede, já com a bbox certa.
        Jogar direto no .points (jeito antigo no cliente) deixava
        min/max velhos: trilha fora da tela acabava desenhada e trilha visível
        era jogada fora pelo culling do Entity.draw()."""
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
