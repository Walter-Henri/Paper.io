"""
test_trail.py, do TerritórIO: Edição Brasil (v1.3.41)
=====================================================
Testes unitários da trilha, em src/entities/trail.py.

A ideia é:
    Conferir como a trilha (Trail) se comporta enquanto a entidade anda
    fora do território dela, sem depender de parte gráfica nenhuma.

O que passa por aqui:
    - Trilha começando vazia e ativa
    - Ponto novo só entra respeitando a distância mínima entre amostras
    - Limpar a trilha (clear) e ela voltar a ficar ativa
    - Conta do comprimento e o aviso de perto do começo (is_near_start)

Pra rodar:
    python -m pytest tests/test_trail.py -v
"""

import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import math
import pytest
from src.entities.trail import Trail


@pytest.fixture
def trail() -> Trail:
    return Trail(owner_id=1, color=(100, 200, 100))


class TestAddPoint:
    def test_first_point_always_added(self, trail: Trail):
        trail.add_point(10.0, 20.0, min_dist=5.0)
        assert len(trail.points) == 1

    def test_too_close_point_ignored(self, trail: Trail):
        trail.add_point(0.0, 0.0)
        trail.add_point(1.0, 0.0, min_dist=5.0)   # andou só 1, menos que os 5 mínimos
        assert len(trail.points) == 1

    def test_far_enough_point_added(self, trail: Trail):
        trail.add_point(0.0, 0.0)
        trail.add_point(10.0, 0.0, min_dist=5.0)
        assert len(trail.points) == 2

    def test_multiple_points(self, trail: Trail):
        for i in range(5):
            trail.add_point(float(i * 10), 0.0, min_dist=5.0)
        assert len(trail.points) == 5


class TestClear:
    def test_clear_empties_points(self, trail: Trail):
        trail.add_point(0.0, 0.0)
        trail.add_point(10.0, 0.0)
        trail.clear()
        assert len(trail.points) == 0

    def test_clear_resets_active(self, trail: Trail):
        trail.active = False
        trail.clear()
        assert trail.active is True


class TestIsNearStart:
    def test_too_few_points_returns_false(self, trail: Trail):
        trail.add_point(0.0, 0.0, min_dist=0)
        trail.add_point(5.0, 0.0, min_dist=0)
        assert trail.is_near_start(5.0, 0.0) is False

    def test_near_start_detected(self, trail: Trail):
        # monta 6 pontos pra poder checar o começo
        for i in range(6):
            trail.add_point(float(i * 10), 0.0, min_dist=0)
        # posição colada no ponto inicial (0,0)
        assert trail.is_near_start(5.0, 0.0, threshold=10.0) is True

    def test_far_from_start_not_detected(self, trail: Trail):
        for i in range(6):
            trail.add_point(float(i * 10), 0.0, min_dist=0)
        # posição bem longe de onde a trilha começou
        assert trail.is_near_start(500.0, 500.0, threshold=10.0) is False
