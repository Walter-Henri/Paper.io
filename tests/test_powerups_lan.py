import os, sys, time
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pygame
pygame.init()
from src.config.game_config import SKINS
from src.core.game import GameSession
from src.network.lan import LanServer, LanClient
from src.systems.powerups import PowerUpItem, POWERUP_DEFS, MAX_ITEMS

class _Keys:
    def __getitem__(self, k): return False

def _lan_pair(fmt="1v1", bots=False, port=50570):
    srv = LanServer(host_name="Host", skin_idx=0, port=port, format_key=fmt, bots_enabled=bots)
    assert srv.start()[0]
    cli = LanClient()
    assert cli.connect("127.0.0.1", name="Remoto", skin_idx=1, port=port)[0]
    time.sleep(0.25)
    srv.start_match(); time.sleep(0.15)
    host = GameSession(SKINS[0], 1, lan_server=srv, match_format=fmt, bots_enabled=bots)
    client = GameSession(SKINS[1], 1, lan_client=cli, match_format=fmt, bots_enabled=bots)
    return srv, cli, host, client

def test_client_starts_with_no_items():
    # quem manda nos itens é o host: cliente não inventa item próprio (antes ele
    # sorteava os dele até chegar o 1º snapshot).
    srv, cli, host, client = _lan_pair(port=50570)
    try:
        assert len(host.items if hasattr(host, "items") else host.pu_manager.items) > 0
        assert client.pu_manager.items == []
    finally:
        host.cleanup(); client.cleanup(); srv.stop(); cli.disconnect()

def test_remote_human_collects_on_host():
    srv, cli, host, client = _lan_pair(port=50571)
    try:
        remote = [e for e in host.entities if e.kind == "human" and e is not host.player][0]
        item = PowerUpItem("SHIELD", remote.x, remote.y)
        host.pu_manager.items.append(item)
        host.update(1/60, _Keys())
        assert item not in host.pu_manager.items, "remoto não coletou"
        assert "SHIELD" in remote.bot_effects, remote.bot_effects
        assert remote.shield_active is True
    finally:
        host.cleanup(); client.cleanup(); srv.stop(); cli.disconnect()

def test_remote_collect_syncs_to_client():
    srv, cli, host, client = _lan_pair(port=50572)
    try:
        remote = [e for e in host.entities if e.kind == "human" and e is not host.player][0]
        item = PowerUpItem("SPEED", remote.x, remote.y)
        host.pu_manager.items.append(item)
        # host manda estado a ~20 Hz, então precisa de uns >=3 frames pro broadcast sair
        for _ in range(5):
            host.update(1/60, _Keys())
        assert item not in host.pu_manager.items, "remoto não coletou no host"
        for _ in range(10):
            client._lan_client_step(0.016, _Keys()); time.sleep(0.05)
        assert "SPEED" in client.pu_manager.active, client.pu_manager.active
        assert client.player.speed > 155, client.player.speed
        assert client.pu_manager.collected_counts.get("SPEED", 0) >= 1
        assert not any(it.kind == "SPEED" and abs(it.x - remote.x) < 1 for it in client.pu_manager.items)
    finally:
        host.cleanup(); client.cleanup(); srv.stop(); cli.disconnect()

def test_magnet_never_drags_item_out_of_arena():
    from src.core.game import GameSession as GS
    s = GS(SKINS[0], 1)
    try:
        # item encostado na borda jogável e jogador com ímã do lado de fora (pro lado do void)
        x, y = s.player.x, s.player.y
        s.pu_manager.items.append(PowerUpItem("SPEED", x + 30, y))
        s.player.magnet_active = True
        # aqui o ímã puxa pra fora da arena: o alvo cai fora do polígono
        for _ in range(30):
            s.pu_manager.update(0.016, x - 5000, y, 10, False, world=s.world)
        for it in s.pu_manager.items:
            assert s.world.is_playable_point(it.x, it.y), (it.x, it.y)
    finally:
        s.cleanup()

def test_all_spawned_items_are_playable():
    s = GameSession(SKINS[0], 1)
    try:
        assert s.pu_manager.items, "sem itens iniciais"
        for it in s.pu_manager.items:
            assert it.kind in POWERUP_DEFS
            assert s.world.is_playable_point(it.x, it.y), (it.kind, it.x, it.y)
        # 10 s spawnando item de tempos em tempos: nada fora da arena e nada acima do teto
        for _ in range(600):
            s.pu_manager.update(1/60, s.player.x, s.player.y, 10, False, world=s.world)
        assert len(s.pu_manager.items) <= MAX_ITEMS  # teto de verdade é 26, não os 14 do fallback
        for it in s.pu_manager.items:
            assert s.world.is_playable_point(it.x, it.y)
    finally:
        s.cleanup()
