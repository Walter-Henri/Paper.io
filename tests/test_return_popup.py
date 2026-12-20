import os, sys
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pygame
pygame.init()
pygame.display.set_mode((1280, 720))

from unittest.mock import patch

from src.config.game_config import SKINS
from src.core.game import (
    GameSession,
    RETURN_POPUP_COLLECT_TEXT, RETURN_POPUP_COLLECT_SECONDS,
    RETURN_POPUP_HOME_TEXT, RETURN_POPUP_HOME_SECONDS,
)
from src.systems.assets import Assets
from src.systems.powerups import PowerUpItem, PU_RETURN
from src.ui.hud import HUD


class _Keys:
    def __getitem__(self, k):
        return False


def _session(num_bots=0):
    return GameSession(SKINS[0], 1, num_bots=num_bots)


def test_popup_on_collect_and_expires():
    s = _session()
    try:
        assert s.return_popup is None
        s.pu_manager.items = [PowerUpItem(PU_RETURN, s.player.x, s.player.y)]
        s.update(1 / 60, _Keys())
        assert s.player.stored_return is True
        assert s.return_popup is not None
        assert s.return_popup["text"] == RETURN_POPUP_COLLECT_TEXT
        assert "Espaço" in s.return_popup["text"]
        # relógio simulado: vivo antes dos 3,5 s, some depois
        s._tick_return_popup(RETURN_POPUP_COLLECT_SECONDS - 0.1)
        assert s.return_popup is not None
        s._tick_return_popup(0.2)
        assert s.return_popup is None
    finally:
        s.cleanup()


def test_popup_space_at_home_warns_without_consuming():
    s = _session()
    try:
        s.player.stored_return = True
        assert s.world.is_own_territory(s.player.x, s.player.y, s.player.id)
        s.player.handle_keydown(pygame.K_SPACE)
        s.update(1 / 60, _Keys())
        assert s.player.stored_return is True  # não consumiu
        assert s.return_popup is not None
        assert s.return_popup["text"] == RETURN_POPUP_HOME_TEXT
        s._tick_return_popup(RETURN_POPUP_HOME_SECONDS + 0.1)
        assert s.return_popup is None
    finally:
        s.cleanup()


def test_no_popup_space_without_stored_return():
    s = _session()
    try:
        assert s.player.stored_return is False
        s.player.handle_keydown(pygame.K_SPACE)
        s.update(1 / 60, _Keys())
        assert s.return_popup is None
    finally:
        s.cleanup()


def test_popup_when_leader_reward_grants_return():
    s = _session(num_bots=1)
    try:
        bot = s.bots[0]
        bot.is_leader = True
        s.leader_id = bot.id
        with patch("src.core.game.random.choice", return_value=PU_RETURN):
            s._eliminate(bot, s.player, "trail_cut")
        assert s.player.stored_return is True
        assert s.return_popup is not None
        assert s.return_popup["text"] == RETURN_POPUP_COLLECT_TEXT
    finally:
        s.cleanup()


class _FakeLanClient:
    """Cliente LAN mínimo: só o que o _lan_client_step consulta."""
    connected = True
    input_seq = 0

    def __init__(self):
        self.state = None
        self.return_sends = 0

    def last_state_age(self):
        return 0.0

    def pop_latest_state(self):
        st, self.state = self.state, None
        return st

    def send_input(self, dx, dy, seq=None):
        pass

    def send_return(self, seq=None):
        self.return_sends += 1

    def send_resync(self):
        pass


def _client_session():
    s = _session()
    s.lan_client = _FakeLanClient()
    return s


def test_lan_client_popup_on_snapshot_gain():
    s = _client_session()
    try:
        p = s.player
        assert p.stored_return is False
        s.lan_client.state = {
            "seq": 1,
            "entities": [{
                "id": p.id, "x": p.x, "y": p.y, "dx": 1, "dy": 0,
                "alive": True, "permanent_out": False, "lives": p.lives,
                "kills": 0, "shield_active": False, "ret": True,
                "score": 0.0, "trail": [],
            }],
        }
        s._lan_client_step(0.016, _Keys())
        assert p.stored_return is True
        assert s.return_popup is not None
        assert s.return_popup["text"] == RETURN_POPUP_COLLECT_TEXT
        # snapshot seguinte sem ganho novo: não re-dispara nem renova
        life_before = s.return_popup["life"]
        s.lan_client.state = {
            "seq": 2,
            "entities": [{
                "id": p.id, "x": p.x, "y": p.y, "dx": 1, "dy": 0,
                "alive": True, "permanent_out": False, "lives": p.lives,
                "kills": 0, "shield_active": False, "ret": True,
                "score": 0.0, "trail": [],
            }],
        }
        s._lan_client_step(0.016, _Keys())
        assert s.return_popup["life"] < life_before
    finally:
        s.lan_client = None
        s.cleanup()


def test_lan_client_space_at_home_warns_without_sending():
    s = _client_session()
    try:
        s.player.stored_return = True
        assert s.world.is_own_territory(s.player.x, s.player.y, s.player.id)
        s.player.handle_keydown(pygame.K_SPACE)
        s._lan_client_step(0.016, _Keys())
        assert s.return_popup is not None
        assert s.return_popup["text"] == RETURN_POPUP_HOME_TEXT
        assert s.lan_client.return_sends == 0
        assert s.player.stored_return is True
    finally:
        s.lan_client = None
        s.cleanup()


def test_return_popup_draw_smoke():
    s = _session()
    try:
        hud = HUD(Assets())
        surf = pygame.Surface((1280, 720))
        s._show_return_popup(RETURN_POPUP_COLLECT_TEXT,
                             RETURN_POPUP_COLLECT_SECONDS)
        s._tick_return_popup(0.2)  # passa do fade-in
        hud.draw(surf, s)
        # painel inferior central desenhado (pixel não-fundo na faixa)
        region = pygame.Rect(340, 600, 600, 60)
        colors = {surf.get_at((x, y))[:3]
                  for x in range(region.x, region.right, 7)
                  for y in range(region.y, region.bottom, 5)}
        assert len(colors) > 3
        s._show_return_popup(RETURN_POPUP_HOME_TEXT,
                             RETURN_POPUP_HOME_SECONDS)
        s._tick_return_popup(0.2)
        hud.draw(surf, s)
    finally:
        s.cleanup()
