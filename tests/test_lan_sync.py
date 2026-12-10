import os, sys, time
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pygame
pygame.init()
from src.network.lan import LanClient, LanServer, sanitize_nickname
from src.entities.world import World
from src.entities.trail import Trail
from src.config.game_config import SKINS, CELL_SIZE

def test_sanitize_nickname():
    assert sanitize_nickname("  João_Çãõ  ") == "João_Çãõ"
    assert sanitize_nickname("") == "Jogador"
    assert sanitize_nickname("   ") == "Jogador"
    assert sanitize_nickname("a" * 30) == "a" * 16
    assert sanitize_nickname("A  B\tC") == "A B C"
    assert sanitize_nickname(None, "Anfitrião") == "Anfitrião"

def test_trail_set_points_bbox():
    t = Trail(1, (255, 0, 0))
    t.set_points([(100, 100), (50, 200), (150, 50)])
    assert (t.min_x, t.max_x, t.min_y, t.max_y) == (50, 150, 50, 200)
    t.set_points([])
    assert (t.min_x, t.max_x) == (0.0, 0.0) and not t.active

def test_grid_patch_roundtrip():
    a, b = World(), World()
    # claim em A: poligono fechado em torno de (300,300)
    pts = [(200, 200), (400, 200), (400, 400), (200, 400), (200, 200)]
    a.seed_starting_territory(300, 300, 1, radius_cells=5)
    claimed = a.claim_polygon(pts, 1)
    assert claimed > 0
    patch = a.grid_patch(a.pop_net_dirty_bbox())
    assert patch is not None
    b.apply_grid_patch(patch)
    assert (a._grid_np == b._grid_np).all()
    assert b.count_owned(1) == a.count_owned(1)
    assert b.get_owner(300, 300) == 1

class _Keys:
    def __getitem__(self, k): return False

def test_host_client_grid_and_nickname():
    srv = LanServer(host_name="Host_Ç", skin_idx=0, port=50556)
    ok, err = srv.start()
    assert ok, err
    try:
        cli = LanClient()
        ok, err = cli.connect("127.0.0.1", name="  Cliente_Çãõ  ", skin_idx=1, port=50556)
        assert ok, err
        time.sleep(0.3)
        assert cli.lobby_players and any(p["name"] == "Cliente_Çãõ" for p in cli.lobby_players), cli.lobby_players
        srv.start_match()
        time.sleep(0.2)
        from src.core.game import GameSession
        host = GameSession(SKINS[0], 1, lan_server=srv)
        client = GameSession(SKINS[1], 1, lan_client=cli)
        # nomes: remoto no host e host no cliente
        remote = [e for e in host.entities if e.name == "Cliente_Çãõ"]
        assert remote, [e.name for e in host.entities]
        assert client.player.name == "Cliente_Çãõ"
        # host conquista territorio e envia; cliente aplica
        px, py = host.player.x, host.player.y
        pts = [(px-150, py-150), (px+150, py-150), (px+150, py+150), (px-150, py+150), (px-150, py-150)]
        claimed = host.world.claim_polygon(pts, host.player.id)
        assert claimed > 0
        host._lan_host_step(0.06)
        # cliente pode precisar de 1-2 ticks p/ receber
        for _ in range(5):
            client._lan_client_step(0.016, _Keys())
            time.sleep(0.05)
            if client.world.get_owner(px, py) == host.player.id:
                break
        assert client.world.get_owner(px, py) == host.player.id
        assert client.player.score_percent > 0 or client.world.count_owned(host.player.id) > 0
        host.cleanup(); client.cleanup()
    finally:
        srv.stop(); cli.disconnect()
