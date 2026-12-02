"""
test_difficulty.py — TerritórIO: Edição Brasil (v1.3.23)
----------------------------------------------------------
Testes unitários para src/config/difficulty.py.

Objetivo:
    Garantir a integridade dos perfis de dificuldade dos bots (DifficultyProfile),
    a coerência dos parâmetros numéricos e o comportamento determinístico de
    get_profile() e promote_tier() na versão atual.

Cobre:
    - Existência do perfil 'dificil' em DIFFICULTIES
    - Tipos e intervalos válidos (speed_multiplier, think_interval, probabilidades)
    - Estrutura de priority_types e nome não vazio
    - Retorno de get_profile() e promote_tier()

Execute com:
    python -m pytest tests/test_difficulty.py -v
"""

import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest
from src.config.difficulty import DIFFICULTIES, DifficultyProfile, get_profile, promote_tier


class TestDifficultiesExist:
    def test_dificil_present(self):
        """O perfil 'dificil' deve existir."""
        assert "dificil" in DIFFICULTIES

    def test_all_values_are_profiles(self):
        """Todos os valores devem ser instâncias de DifficultyProfile."""
        for name, prof in DIFFICULTIES.items():
            assert isinstance(prof, DifficultyProfile), (
                f"'{name}' não é DifficultyProfile"
            )


class TestProfileParameters:
    @pytest.mark.parametrize("name", ["dificil"])
    def test_speed_multiplier_positive(self, name):
        """speed_multiplier deve ser positivo."""
        assert DIFFICULTIES[name].speed_multiplier > 0

    @pytest.mark.parametrize("name", ["dificil"])
    def test_think_interval_positive(self, name):
        """think_interval deve ser positivo."""
        assert DIFFICULTIES[name].think_interval > 0

    @pytest.mark.parametrize("name", ["dificil"])
    def test_probabilities_in_range(self, name):
        """Probabilidades devem estar em [0, 1]."""
        p = DIFFICULTIES[name]
        assert 0.0 <= p.intercept_prob <= 1.0
        assert 0.0 <= p.hunt_prob      <= 1.0

    @pytest.mark.parametrize("name", ["dificil"])
    def test_priority_types_is_list(self, name):
        """priority_types deve ser uma lista."""
        assert isinstance(DIFFICULTIES[name].priority_types, list)

    @pytest.mark.parametrize("name", ["dificil"])
    def test_name_is_string(self, name):
        """name deve ser uma string não vazia."""
        assert isinstance(DIFFICULTIES[name].name, str)
        assert len(DIFFICULTIES[name].name) > 0


class TestGetProfile:
    def test_valid_name_returns_dificil(self):
        """get_profile retorna o perfil 'dificil'."""
        p = get_profile("dificil")
        assert p is DIFFICULTIES["dificil"]

    def test_any_name_returns_dificil(self):
        """get_profile sempre retorna o perfil 'dificil'."""
        assert get_profile("facil") is DIFFICULTIES["dificil"]
        assert get_profile("MEDIO") is DIFFICULTIES["dificil"]
        assert get_profile("inexistente") is DIFFICULTIES["dificil"]

    def test_promote_tier_returns_dificil(self):
        """promote_tier mantém dificuldade máxima."""
        assert promote_tier("dificil", 5) == "dificil"
