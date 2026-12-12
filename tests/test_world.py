"""
test_world.py, do TerritórIO: Edição Brasil (v1.3.41)
=====================================================
Testes unitários da grade de território, em src/entities/world.py.

A ideia é:
    Conferir a grade (World): quem é dono de cada célula, passar território
    de um pro outro, limpar dono e capturar área fechando polígono.

O que passa por aqui:
    - Tamanho da grade (WORLD_COLS × WORLD_ROWS) e ela começando vazia
    - Ler e escrever dono de célula (get_owner / set_owner_cell), com os limites
    - Saber se o ponto é do próprio território (is_own_territory)
    - Contagem de células, porcentagem do território e quem está na frente
    - Seed do território inicial, limpeza (clear_owner) e transferência (transfer_owner)
    - Captura fechando polígono (claim_polygon)

Pra rodar:
    python -m pytest tests/test_world.py -v
"""

import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest
from src.entities.world import World
from src.config.game_config import CELL_SIZE, WORLD_COLS, WORLD_ROWS


# ===========================================================================
# Fixture usada nos testes
# ===========================================================================

@pytest.fixture
def world() -> World:
    """World limpinho, um pra cada teste."""
    return World()


# ===========================================================================
# Como a grade nasce
# ===========================================================================

class TestWorldInit:
    def test_grid_size(self, world: World) -> None:
        """A grade tem que ter WORLD_COLS * WORLD_ROWS células no total."""
        assert len(world.grid) == WORLD_COLS * WORLD_ROWS

    def test_grid_starts_empty(self, world: World) -> None:
        """No começo, toda célula está sem dono: owner = 0."""
        assert all(v == 0 for v in world.grid)

    def test_total_cells(self, world: World) -> None:
        """total_cells é só cols x rows, nada além disso."""
        assert world.total_cells == WORLD_COLS * WORLD_ROWS


# ===========================================================================
# Lendo e escrevendo dono de célula
# ===========================================================================

class TestOwnership:
    def test_set_and_get_owner(self, world: World) -> None:
        """O que set_owner_cell grava, get_owner tem que devolver igualzinho."""
        world.set_owner_cell(5, 5, owner_id=1)
        wx = 5 * CELL_SIZE + CELL_SIZE // 2
        wy = 5 * CELL_SIZE + CELL_SIZE // 2
        assert world.get_owner(wx, wy) == 1

    def test_out_of_bounds_returns_minus_one(self, world: World) -> None:
        """Coordenada fora da grade devolve -1, sem inventar dono."""
        assert world.get_owner(-10, -10) == -1
        assert world.get_owner(99_999, 99_999) == -1

    def test_is_own_territory(self, world: World) -> None:
        """is_own_territory só diz True pro dono certo da célula."""
        world.set_owner_cell(10, 10, owner_id=2)
        wx = 10 * CELL_SIZE + 1
        wy = 10 * CELL_SIZE + 1
        assert world.is_own_territory(wx, wy, owner_id=2) is True
        assert world.is_own_territory(wx, wy, owner_id=3) is False

    def test_overwrite_owner(self, world: World) -> None:
        """Escrever por cima de uma célula troca o dono dela de verdade."""
        world.set_owner_cell(2, 2, owner_id=1)
        world.set_owner_cell(2, 2, owner_id=7)
        wx = 2 * CELL_SIZE + 1
        wy = 2 * CELL_SIZE + 1
        assert world.get_owner(wx, wy) == 7


# ===========================================================================
# Contagem de células e porcentagem
# ===========================================================================

class TestCounting:
    def test_count_owned_increases(self, world: World) -> None:
        """count_owned sobe conforme vão atribuindo célula pro dono."""
        for cx in range(5):
            for cy in range(5):
                world.set_owner_cell(cx, cy, owner_id=1)
        assert world.count_owned(1) == 25

    def test_count_owned_zero_initially(self, world: World) -> None:
        """Antes de atribuir qualquer célula, count_owned fica em 0."""
        assert world.count_owned(99) == 0

    def test_ownership_percent_range(self, world: World) -> None:
        """ownership_percent nunca sai da faixa de 0 a 100."""
        world.set_owner_cell(0, 0, owner_id=1)
        pct = world.ownership_percent(1)
        assert 0.0 <= pct <= 100.0

    def test_ownership_percent_full(self, world: World) -> None:
        """Quem é dono de tudo fica com ~100% do território."""
        for cy in range(WORLD_ROWS):
            for cx in range(WORLD_COLS):
                world.set_owner_cell(cx, cy, owner_id=5)
        pct = world.ownership_percent(5)
        assert abs(pct - 100.0) < 0.01


# ===========================================================================
# Seed inicial e limpeza de dono
# ===========================================================================

class TestSeedAndClear:
    def test_seed_creates_territory(self, world: World) -> None:
        """seed_starting_territory marca as células em volta do ponto."""
        cx = WORLD_COLS // 2
        cy = WORLD_ROWS // 2
        world.seed_starting_territory(
            cx * CELL_SIZE, cy * CELL_SIZE, owner_id=3, radius_cells=5
        )
        assert world.count_owned(3) > 0

    def test_seed_radius_respected(self, world: World) -> None:
        """Célula fora do raio do seed não pode entrar no território."""
        world.seed_starting_territory(0, 0, owner_id=4, radius_cells=2)
        # célula bem longe daqui não pode ser do dono 4
        wx = 20 * CELL_SIZE
        wy = 20 * CELL_SIZE
        assert world.get_owner(wx, wy) != 4

    def test_clear_owner(self, world: World) -> None:
        """clear_owner apaga todas as células do dono que foi passado."""
        world.set_owner_cell(1, 1, owner_id=6)
        world.set_owner_cell(2, 2, owner_id=6)
        world.clear_owner(6)
        assert world.count_owned(6) == 0


# ===========================================================================
# Capturando área com polígono
# ===========================================================================

class TestClaimPolygon:
    def test_claim_simple_square(self, world: World) -> None:
        """Fechou um quadrado, as células de dentro são capturadas."""
        s = CELL_SIZE * 10   # tamanho do lado do quadrado, em pixels
        cx = 100
        cy = 100
        square = [
            (cx,     cy),
            (cx + s, cy),
            (cx + s, cy + s),
            (cx,     cy + s),
            (cx,     cy),
        ]
        claimed = world.claim_polygon(square, owner_id=8)
        assert claimed > 0

    def test_claim_does_not_affect_outside(self, world: World) -> None:
        """Célula fora do polígono não pode ser capturada junto."""
        # polígono pequenininho ali no canto
        s = CELL_SIZE * 3
        poly = [(0, 0), (s, 0), (s, s), (0, s), (0, 0)]
        world.claim_polygon(poly, owner_id=9)
        # ponto bem longe do polígono
        far_x = WORLD_COLS * CELL_SIZE - CELL_SIZE
        far_y = WORLD_ROWS * CELL_SIZE - CELL_SIZE
        assert world.get_owner(far_x, far_y) != 9

    def test_claim_empty_polygon_returns_zero(self, world: World) -> None:
        """Polígono vazio ou com menos de 3 pontos devolve 0 e não captura nada."""
        assert world.claim_polygon([], owner_id=1) == 0
        assert world.claim_polygon([(0, 0), (10, 10)], owner_id=1) == 0


# ===========================================================================
# Transferindo dono e conferindo o percentual
# ===========================================================================

class TestTransferAndPercent:
    def test_transfer_owner(self, world: World) -> None:
        """transfer_owner passa as células de um dono pro outro."""
        world.set_owner_cell(0, 0, owner_id=1)
        world.set_owner_cell(1, 1, owner_id=1)
        moved = world.transfer_owner(from_id=1, to_id=2)
        assert moved == 2
        assert world.count_owned(1) == 0
        assert world.count_owned(2) == 2

    def test_ownership_percent(self, world: World) -> None:
        """Depois de atribuir célula, ownership_percent fica positivo."""
        world.set_owner_cell(0, 0, owner_id=1)
        assert world.ownership_percent(1) > 0.0
