"""
test_sprite_manager.py, do TerritórIO: Edição Brasil (v1.3.41)
==============================================================
Aqui ficam os testes unitários de src/systems/sprite_manager.py.

A ideia é:
    Conferir se o SpriteManager carrega sprite, se vira com fallback, escala, tinge
    e cuida do cache rodando headless, sem janela de verdade
    (com SDL_VIDEODRIVER=dummy e SDL_AUDIODRIVER=dummy).

O que passa por aqui:
    - Carregar o JSON de configuração mais de uma vez sem dar problema (idempotente)
    - Chave que não existe cai no fallback em vez de quebrar
    - Cache das superfícies já escalonadas (get_scaled e clear_scaled_cache)
    - Pré-carregar (preload), conferir se é sprite de verdade (is_real) e tingir (get_tinted)
    - Subir sem janela gráfica visível, sem quebrar nada

Pra rodar:
    python -m pytest tests/test_sprite_manager.py -v
"""

import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest
import pygame

# pygame sobe em modo headless antes de qualquer import que mexa com Surface
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
pygame.init()
pygame.display.set_mode((1, 1))


from src.systems.sprite_manager import SpriteManager


# ===========================================================================
# Fixture: cada teste ganha sua instância, sem usar a singleton global
# ===========================================================================

@pytest.fixture
def sm() -> SpriteManager:
    """SpriteManager só deste teste, sem mexer na instância global."""
    manager = SpriteManager()
    manager.load_config()
    return manager


# ===========================================================================
# Carregando a configuração
# ===========================================================================

class TestConfigLoading:
    def test_config_loads_without_error(self, sm: SpriteManager):
        """load_config tem que rodar sem levantar exceção."""
        sm2 = SpriteManager()
        sm2.load_config()   # chamar de novo não pode dar problema (idempotente)

    def test_config_contains_powerup_keys(self, sm: SpriteManager):
        """As chaves dos 5 power-ups precisam estar no config."""
        for key in ["powerup.size_up", "powerup.speed",
                    "powerup.bomb",    "powerup.shield", "powerup.eagle"]:
            assert key in sm._config, f"Chave '{key}' ausente na configuração"

    def test_config_contains_player_key(self, sm: SpriteManager):
        """A chave do jogador tem que existir."""
        assert "player.default" in sm._config

    def test_config_contains_bot_key(self, sm: SpriteManager):
        """A chave do bot tem que existir."""
        assert "bot.default" in sm._config


# ===========================================================================
# get(): o que volta e o cache
# ===========================================================================

class TestGet:
    def test_get_returns_surface(self, sm: SpriteManager):
        """get() devolve um pygame.Surface pra qualquer chave que pedirem."""
        surf = sm.get("player.default")
        assert isinstance(surf, pygame.Surface)

    def test_get_unknown_key_returns_fallback(self, sm: SpriteManager):
        """Chave que não existe devolve a Surface de fallback, sem levantar exceção."""
        surf = sm.get("chave.que.nao.existe")
        assert isinstance(surf, pygame.Surface)

    def test_get_caches_result(self, sm: SpriteManager):
        """Chamar get() de novo devolve o mesmo objeto, vindo do cache."""
        s1 = sm.get("player.default")
        s2 = sm.get("player.default")
        assert s1 is s2

    def test_fallback_has_nonzero_size(self, sm: SpriteManager):
        """A Surface de fallback não pode vir com tamanho zerado: dimensões > 0."""
        surf = sm.get("chave.inexistente.xyz")
        w, h = surf.get_size()
        assert w > 0 and h > 0


# ===========================================================================
# get_scaled() em ação
# ===========================================================================

class TestGetScaled:
    def test_scaled_dimensions(self, sm: SpriteManager):
        """get_scaled devolve a Surface exatamente no tamanho pedido."""
        surf = sm.get_scaled("player.default", 64, 64)
        assert surf.get_size() == (64, 64)

    def test_scaled_caches_by_dimensions(self, sm: SpriteManager):
        """Mesmo tamanho pedido duas vezes: volta o mesmo objeto do cache."""
        s1 = sm.get_scaled("player.default", 32, 32)
        s2 = sm.get_scaled("player.default", 32, 32)
        assert s1 is s2

    def test_scaled_different_sizes_different_objects(self, sm: SpriteManager):
        """Tamanhos diferentes têm que gerar objetos diferentes."""
        s1 = sm.get_scaled("player.default", 32, 32)
        s2 = sm.get_scaled("player.default", 64, 64)
        assert s1 is not s2


# ===========================================================================
# clear_scaled_cache(), preload(), is_real() e get_tinted()
# ===========================================================================

class TestCacheManagement:
    def test_clear_scaled_cache_forces_new_surface(self, sm: SpriteManager):
        """Depois do clear_scaled_cache, o get_scaled() monta uma Surface nova."""
        s1 = sm.get_scaled("player.default", 32, 32)
        sm.clear_scaled_cache()
        s2 = sm.get_scaled("player.default", 32, 32)
        assert s1 is not s2

    def test_preload_does_not_raise(self, sm: SpriteManager):
        """preload() carrega os sprites sem levantar exceção."""
        sm.preload(["player.default", "inexistente.xyz"])
        assert isinstance(sm.get("player.default"), pygame.Surface)


class TestSpriteHelpers:
    def test_is_real_returns_bool(self, sm: SpriteManager):
        """is_real() responde bool tanto pra chave válida quanto pra inválida."""
        assert isinstance(sm.is_real("player.default"), bool)
        assert sm.is_real("chave.que.nao.existe") is False

    def test_get_tinted_returns_surface(self, sm: SpriteManager):
        """get_tinted() devolve uma Surface tingida."""
        surf = sm.get_tinted("player.default", (255, 0, 0), 32, 32)
        assert isinstance(surf, pygame.Surface)

    def test_list_sprites_and_validate_assets(self, sm: SpriteManager):
        """list_sprites('background'), validate_assets() e get_animated() têm que funcionar."""
        bgs = sm.list_sprites("background")
        assert "bg.menu" in bgs
        report = sm.validate_assets()
        assert isinstance(report, dict)
        assert all(report.values())
        anim = sm.get_animated("bg.menu", 1280, 720, 0.016)
        assert isinstance(anim, pygame.Surface)
