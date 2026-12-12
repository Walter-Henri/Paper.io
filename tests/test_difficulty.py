"""
test_difficulty.py do TerritórIO: Edição Brasil (v1.3.41)
==========================================================
Aqui vão os testes unitários de src/config/difficulty.py.

A ideia:
    segurar a integridade dos perfis de dificuldade dos bots (DifficultyProfile),
    a coerência dos números e o comportamento determinístico de
    get_profile() e promote_tier() do jeito que tá na versão atual.

O que entra:
    - o perfil 'dificil' existindo em DIFFICULTIES
    - tipos e faixas válidas (speed_multiplier, think_interval, probabilidades)
    - priority_types montado direito e nome não vazio
    - o que get_profile() e promote_tier() devolvem

Pra rodar:
    python -m pytest tests/test_difficulty.py -v
"""

import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest
from src.config.difficulty import DIFFICULTIES, DifficultyProfile, get_profile, promote_tier


class TestDifficultiesExist:
    def test_dificil_present(self):
        """Tem que existir o perfil 'dificil'."""
        assert "dificil" in DIFFICULTIES

    def test_all_values_are_profiles(self):
        """Tudo ali dentro tem que ser instância de DifficultyProfile."""
        for name, prof in DIFFICULTIES.items():
            assert isinstance(prof, DifficultyProfile), (
                f"'{name}' não é DifficultyProfile"
            )


class TestProfileParameters:
    @pytest.mark.parametrize("name", ["dificil"])
    def test_speed_multiplier_positive(self, name):
        """speed_multiplier tem que ser positivo."""
        assert DIFFICULTIES[name].speed_multiplier > 0

    @pytest.mark.parametrize("name", ["dificil"])
    def test_think_interval_positive(self, name):
        """think_interval tem que ser positivo."""
        assert DIFFICULTIES[name].think_interval > 0

    @pytest.mark.parametrize("name", ["dificil"])
    def test_probabilities_in_range(self, name):
        """Probabilidade só vale dentro de [0, 1]."""
        p = DIFFICULTIES[name]
        assert 0.0 <= p.intercept_prob <= 1.0
        assert 0.0 <= p.hunt_prob      <= 1.0

    @pytest.mark.parametrize("name", ["dificil"])
    def test_priority_types_is_list(self, name):
        """priority_types tem que ser uma lista."""
        assert isinstance(DIFFICULTIES[name].priority_types, list)

    @pytest.mark.parametrize("name", ["dificil"])
    def test_name_is_string(self, name):
        """name tem que ser string e não pode vir vazia."""
        assert isinstance(DIFFICULTIES[name].name, str)
        assert len(DIFFICULTIES[name].name) > 0


class TestGetProfile:
    def test_valid_name_returns_dificil(self):
        """get_profile devolve o perfil 'dificil'."""
        p = get_profile("dificil")
        assert p is DIFFICULTIES["dificil"]

    def test_any_name_returns_dificil(self):
        """Não importa o nome: get_profile devolve o perfil 'dificil'."""
        assert get_profile("facil") is DIFFICULTIES["dificil"]
        assert get_profile("MEDIO") is DIFFICULTIES["dificil"]
        assert get_profile("inexistente") is DIFFICULTIES["dificil"]

    def test_promote_tier_returns_dificil(self):
        """promote_tier segura a dificuldade no máximo."""
        assert promote_tier("dificil", 5) == "dificil"
