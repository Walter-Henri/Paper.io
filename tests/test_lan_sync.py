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
    # claim em A: fecha um polígono em volta de (300,300)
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
        # confere os nomes: o remoto visto pelo host e o host visto pelo cliente
        remote = [e for e in host.entities if e.name == "Cliente_Çãõ"]
        assert remote, [e.name for e in host.entities]
        assert client.player.name == "Cliente_Çãõ"
        # host conquista território, manda pra rede e o cliente aplica
        px, py = host.player.x, host.player.y
        pts = [(px-150, py-150), (px+150, py-150), (px+150, py+150), (px-150, py+150), (px-150, py-150)]
        claimed = host.world.claim_polygon(pts, host.player.id)
        assert claimed > 0
        host._lan_host_step(0.06)
        # pode levar 1-2 ticks até o cliente receber, então espera um pouco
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

def test_net_trail_points_keeps_start():
    """Rastro comprido mantém o começo (antes cortava em 120 pts e virava cobrinha)."""
    from src.core.game import GameSession
    pts = [(1000.0 + i * 3.5, 500.0) for i in range(300)]
    out = GameSession._net_trail_points(pts)
    assert len(out) == 300
    assert out[0] == [1000.0, 500.0] and out[-1] == [round(pts[-1][0], 1), 500.0]
    big = [(float(i), float(i)) for i in range(3000)]
    out = GameSession._net_trail_points(big)
    assert len(out) <= 601
    assert out[0] == [0.0, 0.0] and out[-1] == [2999.0, 2999.0]

def test_dir_angle_dominant_axis():
    from src.entities.player import Entity
    assert Entity._dir_angle((1, 0)) == 0
    assert Entity._dir_angle((0, -1)) == 90
    assert Entity._dir_angle((-1, 0)) == 180
    assert Entity._dir_angle((0, 1)) == 270
    # diagonal puxando mais pro vertical (bot/remoto): sprite aponta pra cima/baixo
    assert Entity._dir_angle((0.3, -0.95)) == 90
    assert Entity._dir_angle((-0.3, 0.95)) == 270
    assert Entity._dir_angle((0.95, 0.3)) == 0

def test_first_snapshot_snaps_to_host_spawn():
    """Logo no 1º snapshot, cabeça e câmera já caem no spawn do host, em cima do
    território inicial (antes era spawn aleatório local + correção aos poucos,
    e a área inicial ficava fora da tela/invisível). Rastro longo vem inteiro."""
    import math
    srv = LanServer(host_name="Host", skin_idx=0, port=50559)
    ok, err = srv.start()
    assert ok, err
    cli = LanClient()
    try:
        ok, err = cli.connect("127.0.0.1", name="Convidado", skin_idx=1, port=50559)
        assert ok, err
        time.sleep(0.3)
        srv.start_match()
        time.sleep(0.2)
        from src.core.game import GameSession
        host = GameSession(SKINS[0], 1, lan_server=srv)
        client = GameSession(SKINS[1], 1, lan_client=cli)
        remote = host._lan_players[cli.client_id]
        # rastro bem longo do remoto no host: 300 pts, acima do corte antigo de 120
        remote.trail.set_points([(remote.x + i * 3.5, remote.y) for i in range(300)])
        host._lan_host_step(0.06)
        for _ in range(5):
            client._lan_client_step(0.016, _Keys())
            time.sleep(0.05)
            if client._lan_last_applied_seq >= 0:
                break
        assert client._lan_last_applied_seq >= 0
        # cabeça tem que estar no spawn/território do host, não no spawn local
        assert math.hypot(client.player.x - remote.x, client.player.y - remote.y) < 2.0
        assert client.world.get_owner(client.player.x, client.player.y) == client.player.id
        # câmera centrada no jogador, com o território inicial aparecendo na tela
        ox, oy = client.camera.offset()
        assert abs((client.player.x - ox) - 640) < 60
        assert abs((client.player.y - oy) - 360) < 60
        # rastro vem inteiro, começando colado no território
        assert len(client.player.trail.points) == 300
        assert abs(client.player.trail.points[0][0] - remote.x) < 0.2
        host.cleanup(); client.cleanup()
    finally:
        srv.stop(); cli.disconnect()

def test_host_spawn_territory_rendered():
    """No host, a área inicial do anfitrião tem que aparecer: ela está na grade E
    no overlay que desenha o território. Antes o _init_render_caches rodava 2x no
    __init__ do LAN, e na 2ª o dirty bbox já tinha sido consumido — overlay em
    branco e spawn invisível no host (o cliente repintava no 1º snapshot)."""
    srv = LanServer(host_name="Host", skin_idx=0, port=50562)
    ok, err = srv.start()
    assert ok, err
    cli = LanClient()
    try:
        ok, err = cli.connect("127.0.0.1", name="Convidado", skin_idx=1, port=50562)
        assert ok, err
        time.sleep(0.3)
        srv.start_match()
        time.sleep(0.2)
        from src.core.game import GameSession
        host = GameSession(SKINS[0], 1, lan_server=srv)
        p = host.player
        assert host.world.get_owner(p.x, p.y) == p.id
        assert host.world.count_owned(p.id) > 0
        cx, cy = host.world.world_to_cell(p.x, p.y)
        assert host._world_overlay.get_at((cx, cy))[3] == 255
        # tudo que foi conquistado (host, remoto e bots) precisa estar pintado
        import numpy as np
        alpha = pygame.surfarray.array_alpha(host._world_overlay).T
        owned = host.world._grid_np > 0
        assert owned.any() and (alpha[owned] == 255).all()
        host.cleanup()
    finally:
        srv.stop(); cli.disconnect()

class _HeldKeys:
    def __init__(self, held=()):
        self.held = set(held)
    def __getitem__(self, k):
        return k in self.held

def _make_host_client(port):
    srv = LanServer(host_name="Host", skin_idx=0, port=port)
    ok, err = srv.start()
    assert ok, err
    cli = LanClient()
    ok, err = cli.connect("127.0.0.1", name="Convidado", skin_idx=1, port=port)
    assert ok, err
    time.sleep(0.25)
    srv.start_match()
    time.sleep(0.15)
    from src.core.game import GameSession
    host = GameSession(SKINS[0], 1, lan_server=srv)
    client = GameSession(SKINS[1], 1, lan_client=cli)
    for _ in range(6):
        host.update(1/60, _Keys())
        client.update(1/60, _Keys())
        time.sleep(0.01)
    return srv, cli, host, client, host._lan_players[cli.client_id]

def test_player_buffer_queue_executes_both_taps():
    """Dois toques rápidos no mesmo frame: os dois executam, um por update
    (antes o buffer de 1 slot perdia o primeiro — nem o anfitrião tinha)."""
    from src.entities.player import Player
    p = Player(0, 0, SKINS[0])
    p.handle_keydown(pygame.K_UP)
    p.handle_keydown(pygame.K_LEFT)
    p.handle_input(_Keys())
    assert p.direction == (0, -1)
    p.handle_input(_Keys())
    assert p.direction == (-1, 0)

def test_remote_input_same_interpretation_as_host():
    """Segurar DIREITA + toque CIMA tem que virar no host (antes a cadeia
    de envio tinha prioridade invertida e a virada nunca chegava); toque
    rápido já solto na amostragem também chega."""
    srv, cli, host, client, remote = _make_host_client(50565)
    try:
        remote.direction = (1, 0)
        client.player.direction = (1, 0)
        client.player.handle_keydown(pygame.K_UP)
        keys = _HeldKeys({pygame.K_RIGHT, pygame.K_UP})
        for _ in range(10):
            client.update(1/60, keys)
            time.sleep(0.005)
            host.update(1/60, _Keys())
            if tuple(remote.direction) == (0, -1):
                break
        assert tuple(remote.direction) == (0, -1)
        # toque rápido: keydown e nada segurado
        client.player.handle_keydown(pygame.K_DOWN)
        for _ in range(10):
            client.update(1/60, _Keys())
            time.sleep(0.005)
            host.update(1/60, _Keys())
            if tuple(remote.direction) == (0, 1):
                break
        assert tuple(remote.direction) == (0, 1)
        host.cleanup(); client.cleanup()
    finally:
        srv.stop(); cli.disconnect()

def test_remote_input_queue_order_and_cap():
    """CIMA->ESQUERDA entre frames do host: as duas viradas executam, em
    ordem (antes só a última existia). Fila tem teto e seq velho cai."""
    srv, cli, host, client, remote = _make_host_client(50568)
    try:
        remote.direction = (1, 0)
        client.player.direction = (1, 0)
        client.player.handle_keydown(pygame.K_UP)
        client.update(1/60, _HeldKeys({pygame.K_UP}))
        time.sleep(0.01)
        client.player.handle_keydown(pygame.K_LEFT)
        client.update(1/60, _HeldKeys({pygame.K_LEFT}))
        time.sleep(0.01)
        seen = []
        for _ in range(6):
            host.update(1/60, _Keys())
            d = tuple(remote.direction)
            if not seen or seen[-1] != d:
                seen.append(d)
        assert seen == [(0.0, -1.0), (-1.0, 0.0)], seen
        # teto da fila + seq repetido/velho descartado
        for i in range(20):
            cli.send_input(1.0, 0.0, seq=1000 + i)
        cli.send_input(0.0, 1.0, seq=1005)  # velho: não entra
        time.sleep(0.1)
        with srv._lock:
            queue = list(srv._clients[cli.client_id]["queue"])
        assert len(queue) <= 8
        assert (0.0, 1.0) not in queue
        host.cleanup(); client.cleanup()
    finally:
        srv.stop(); cli.disconnect()

def test_host_paused_heartbeat_and_pause_request():
    """Host pausado segue transmitindo: cliente não cai no timeout de 5 s
    e sabe que pausou. Pedido de pausa do convidado chega ao host."""
    srv, cli, host, client, remote = _make_host_client(50571)
    try:
        cli.send_pause_request(True)
        time.sleep(0.1)
        assert srv.pop_pause_request() is True
        assert srv.pop_pause_request() is None
        # simula 6 s sem estado e o host pausado mandando heartbeat
        cli._last_state_ts = time.monotonic() - 6.0
        for _ in range(10):
            host.lan_host_heartbeat(0.05, paused=True)
            time.sleep(0.03)
            client.lan_frozen_step(1/60, _Keys())
        assert not client.finished
        assert client._lan_host_paused is True
        assert cli.last_state_age() < 1.0
        # retomada ecoa no snapshot e o cliente descongela
        for _ in range(10):
            host.lan_host_heartbeat(0.05, paused=False)
            time.sleep(0.03)
            client.lan_frozen_step(1/60, _Keys())
            if not client._lan_host_paused:
                break
        assert client._lan_host_paused is False
        host.cleanup(); client.cleanup()
    finally:
        srv.stop(); cli.disconnect()

def test_prediction_slide_speed_matches_host():
    """Deslizando na barreira, a predição anda a 1.5x igual ao host
    (antes andava na velocidade pura e ficava pra trás na borda)."""
    srv, cli, host, client, remote = _make_host_client(50574)
    try:
        p = client.player
        p.direction = (1, 0)
        p.slide_sign = 1
        x0 = p.x
        client.update(1/60, _HeldKeys({pygame.K_RIGHT}))
        esperado = p.speed * 1.5 / 60.0
        assert abs((p.x - x0) - esperado) < 0.05, (p.x - x0, esperado)
        host.cleanup(); client.cleanup()
    finally:
        srv.stop(); cli.disconnect()
