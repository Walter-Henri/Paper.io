"""
test_sprite_manager.py — TerritórIO: Edição Brasil (v1.3.41)
--------------------------------------------------------------
Testes unitários para src/systems/sprite_manager.py.

Objetivo:
    Validar o carregamento de sprites, fallbacks, escalonamento, tingimento
    e gerenciamento de cache do SpriteManager em ambiente headless
    (SDL_VIDEODRIVER=dummy e SDL_AUDIODRIVER=dummy).

Cobre:
    - Carregamento idempotente do arquivo JSON de configuração
    - Retorno de fallback para chaves inexistentes
    - Cache de superfícies escalonadas (get_scaled e clear_scaled_cache)
    - Pré-carregamento (preload), verificação (is_real) e tingimento (get_tinted)
    - Inicialização segura sem janela gráfica visível

Execute com:
    python -m pytest tests/test_sprite_manager.py -v
"""

import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest
import pygame

# Inicializa pygame em modo headless antes de qualquer import que use Surface
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
pygame.init()
pygame.display.set_mode((1, 1))


from src.systems.sprite_manager import SpriteManager


# ---------------------------------------------------------------------------
# Fixture: instância isolada por teste (não usa a singleton global)
# ---------------------------------------------------------------------------

@pytest.fixture
def sm() -> SpriteManager:
    """SpriteManager isolado (não usa instância global)."""
    manager = SpriteManager()
    manager.load_config()
    return manager


# ---------------------------------------------------------------------------
# Carregamento de configuração
# ---------------------------------------------------------------------------

class TestConfigLoading:
    def test_config_loads_without_error(self, sm: SpriteManager):
        """load_config não deve lançar exceção."""
        sm2 = SpriteManager()
        sm2.load_config()   # segunda chamada deve ser idempotente

    def test_config_contains_powerup_keys(self, sm: SpriteManager):
        """Chaves dos 5 power-ups devem estar presentes."""
        for key in ["powerup.size_up", "powerup.speed",
                    "powerup.bomb",    "powerup.shield", "powerup.eagle"]:
            assert key in sm._config, f"Chave '{key}' ausente na configuração"

    def test_config_contains_player_key(self, sm: SpriteManager):
        """Chave do jogador deve existir."""
        assert "player.default" in sm._config

    def test_config_contains_bot_key(self, sm: SpriteManager):
        """Chave do bot deve existir."""
        assert "bot.default" in sm._config


# ---------------------------------------------------------------------------
# get() — retorno e cache
# ---------------------------------------------------------------------------

class TestGet:
    def test_get_returns_surface(self, sm: SpriteManager):
        """get() deve retornar pygame.Surface para qualquer chave."""
        surf = sm.get("player.default")
        assert isinstance(surf, pygame.Surface)

    def test_get_unknown_key_returns_fallback(self, sm: SpriteManager):
        """Chave inexistente deve retornar Surface de fallback, não lançar exceção."""
        surf = sm.get("chave.que.nao.existe")
        assert isinstance(surf, pygame.Surface)

    def test_get_caches_result(self, sm: SpriteManager):
        """Segunda chamada a get() deve retornar o mesmo objeto (cache)."""
        s1 = sm.get("player.default")
        s2 = sm.get("player.default")
        assert s1 is s2

    def test_fallback_has_nonzero_size(self, sm: SpriteManager):
        """Surface de fallback deve ter dimensões > 0."""
        surf = sm.get("chave.inexistente.xyz")
        w, h = surf.get_size()
        assert w > 0 and h > 0


# ---------------------------------------------------------------------------
# get_scaled()
# ---------------------------------------------------------------------------

class TestGetScaled:
    def test_scaled_dimensions(self, sm: SpriteManager):
        """get_scaled deve retornar Surface com as dimensões solicitadas."""
        surf = sm.get_scaled("player.default", 64, 64)
        assert surf.get_size() == (64, 64)

    def test_scaled_caches_by_dimensions(self, sm: SpriteManager):
        """Duas chamadas com as mesmas dimensões devem retornar o mesmo objeto."""
        s1 = sm.get_scaled("player.default", 32, 32)
        s2 = sm.get_scaled("player.default", 32, 32)
        assert s1 is s2

    def test_scaled_different_sizes_different_objects(self, sm: SpriteManager):
        """Dimensões diferentes devem produzir objetos diferentes."""
        s1 = sm.get_scaled("player.default", 32, 32)
        s2 = sm.get_scaled("player.default", 64, 64)
        assert s1 is not s2


# ---------------------------------------------------------------------------
# clear_scaled_cache() e preload() / is_real() / get_tinted()
# ---------------------------------------------------------------------------

class TestCacheManagement:
    def test_clear_scaled_cache_forces_new_surface(self, sm: SpriteManager):
        """Após clear_scaled_cache, get_scaled() deve gerar nova Surface."""
        s1 = sm.get_scaled("player.default", 32, 32)
        sm.clear_scaled_cache()
        s2 = sm.get_scaled("player.default", 32, 32)
        assert s1 is not s2

    def test_preload_does_not_raise(self, sm: SpriteManager):
        """preload() deve carregar sprites sem lançar exceção."""
        sm.preload(["player.default", "inexistente.xyz"])
        assert isinstance(sm.get("player.default"), pygame.Surface)


class TestSpriteHelpers:
    def test_is_real_returns_bool(self, sm: SpriteManager):
        """is_real() deve retornar bool para chaves válidas e inválidas."""
        assert isinstance(sm.is_real("player.default"), bool)
        assert sm.is_real("chave.que.nao.existe") is False

    def test_get_tinted_returns_surface(self, sm: SpriteManager):
        """get_tinted() deve retornar uma Surface."""
        surf = sm.get_tinted("player.default", (255, 0, 0), 32, 32)
        assert isinstance(surf, pygame.Surface)

    def test_list_sprites_and_validate_assets(self, sm: SpriteManager):
        """list_sprites('background'), validate_assets() e get_animated() devem funcionar."""
        bgs = sm.list_sprites("background")
        assert "bg.menu" in bgs
        report = sm.validate_assets()
        assert isinstance(report, dict)
        assert all(report.values())
        anim = sm.get_animated("bg.menu", 1280, 720, 0.016)
        assert isinstance(anim, pygame.Surface)
