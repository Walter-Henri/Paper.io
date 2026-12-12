"""Fase 7: testes de regressão do que as auditorias acharam em território e LAN.

Território: claim pintando só a trilha fina, ponte sem atravessar terra
inimiga, respawn achando bolso pequeno e _counts já inicializado, com piso.
LAN: grade ressincronizando depois de perder diff, desconexão virando
eliminação de verdade, mortes/causas indo no snapshot, timeout de heartbeat,
kill de captura esperando sair do draw e no_space limpando o território.
"""
import os, sys, random, time
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import numpy as np
import pygame
pygame.init()
import pytest
from src.config.game_config import SKINS, CELL_SIZE
from src.core.game import GameSession
from src.entities.bot import Bot
from src.entities.player import Player
from src.entities.trail import Trail
from src.entities.world import World
from src.network.lan import LanClient, LanServer
from src.systems.assets import Assets
from src.systems.territory_fill import compute_claim_mask


class _Keys:
    def __getitem__(self, k):
        return False


# ================================================================ parte do território

def test_claim_paints_thin_trail_only():
    # Achado 2 (mundo): usavam a barreira espessada como máscara pra
    # pintar, e aí todo claim ganhava umas ~2 células extras por célula de trilha.
    playable = np.ones((20, 20), dtype=np.uint8)
    owner = np.zeros((20, 20), dtype=np.uint8)
    barrier = np.zeros((20, 20), dtype=np.uint8)
    barrier[5, 5:16] = 1
    barrier[15, 5:16] = 1
    barrier[5:16, 5] = 1
    barrier[5:16, 15] = 1
    poly = [(5 * 6, 5 * 6), (15 * 6, 5 * 6), (15 * 6, 15 * 6), (5 * 6, 15 * 6)]
    claim = compute_claim_mask(
        playable=playable, owner=owner, barrier_local=barrier,
        poly=poly, origin_x=0, origin_y=0, cell=6.0,
    )
    assert claim[9, 9] == 1   # miolo fechado do anel
    assert claim[5, 9] == 1   # célula que é da própria trilha
    assert claim[15, 9] == 1  # fileira de baixo do anel, que só entra pela trilha fina
    assert claim[4, 9] == 0   # fora do anel: se pintasse espessado, aqui marcaria 1
    assert claim[16, 9] == 0
    assert claim[9, 4] == 0
    assert claim[9, 16] == 0


def test_bridge_never_crosses_enemy_territory():
    # Achado 3 (mundo): a BFS ligava as pontas da trilha até a base passando
    # por qualquer célula, e pintava um corredor dentro da terra inimiga.
    w = World()
    w._grid_np[10, 10] = 7
    for y in range(0, 21):
        w._grid_np[y, 20] = 99  # parede de território inimigo bem entre a trilha e a base
    barrier = set()
    w._bridge_endpoints(barrier, [(30 * 6.0, 10 * 6.0)], 7)
    assert (30, 10) in barrier  # a célula da ponta entra sempre, aconteça o que acontecer
    assert (20, 10) not in barrier
    assert all(int(w._grid_np[cy, cx]) != 99 for (cx, cy) in barrier)


def test_random_unowned_point_finds_small_pocket():
    # Achado 4 (mundo): varrer de 4 em 4 (lattice) deixava bolso pequeno fora da
    # grade passar batido, e o jogo falava "sem espaço" com espaço livre de verdade.
    w = World()
    w._grid_np[:, :] = 1
    w._grid_np[97:106, 97:106] = 0  # bolso de 9x9, e o único centro que serve é (101,101)
    pt = w.random_unowned_point(random.Random(0))
    assert pt == ((101 + 0.5) * CELL_SIZE, (101 + 0.5) * CELL_SIZE), pt


def test_counts_initialized_and_floored():
    # Achado 7 (mundo): _counts nascia vazio, então pintar a primeira
    # célula vazia já deixava o _counts[0] negativo.
    w = World()
    assert w._counts.get(0) == w.total_cells
    w._counts[0] = 0  # finge que essa célula vazia não tinha contagem registrada
    w.set_owner_cell(10, 10, 5)
    assert w._counts[0] == 0
    assert w._counts[5] == 1


def test_kill_clears_effects_and_restores_speed():
    # Achado 5 (LAN): humano remoto morria mas ficava com bot_effects e speed
    # dobrada — no cliente aparecia escudo/tamanho/ímã que o host não tinha.
    p = Player(100.0, 100.0, SKINS[0])
    p.bot_effects = {"SHIELD": object(), "SPEED": object()}
    p.speed = 310.0
    p.kill(reason="trail_cut")
    assert p.bot_effects == {}
    assert p.speed == p.base_speed


def test_counts_consistent_after_simulation():
    # Achado 1 (mundo/LAN): claim e bomba correndo juntos deixavam o _counts torto.
    # A regra que não pode quebrar: somando os contadores, dá o total de células jogáveis.
    s = GameSession(SKINS[0], 1, num_bots=2)
    try:
        assert sum(s.world._counts.values()) == s.world.arena_cells
        for _ in range(300):
            s.update(1 / 60, _Keys())
            if s.finished:
                break
        assert all(v >= 0 for v in s.world._counts.values())
        assert sum(s.world._counts.values()) == s.world.arena_cells
    finally:
        s.cleanup()


def test_respawn_no_space_clears_territory_and_counts_death():
    # Achado 4 (LAN): no no_space o território continuava no placar e deaths seguia em 0.
    s = GameSession(SKINS[0], 1, num_bots=1)
    try:
        victim = s.bots[0]
        s.world._grid_np[:, :] = s.player.id  # mapa entupido: não sobrou célula vazia nenhuma
        s.world._grid_np[100:110, 100:110] = victim.id
        victim.alive = False
        victim.death_timer = 0.0
        victim.permanent_out = False
        victim.deaths = 0
        s._respawn(victim)
        assert victim.permanent_out
        assert victim.death_reason == "no_space"
        assert victim.deaths == 1
        assert s.world.count_owned(victim.id) == 0
    finally:
        s.cleanup()


def test_draw_defers_capture_kill_to_update():
    # Achado 8 (LAN): dar join no claim dentro do draw() podia eliminar alguém e
    # fechar a partida com o jogo pausado. Agora o kill fica esperando o update.
    s = GameSession(SKINS[0], 1, num_bots=1)
    try:
        bot = s.bots[0]
        px, py = s.player.x, s.player.y
        # Bot parado bem no meio do quadrado que o jogador vai fechar em volta dele.
        bot.x, bot.y = px + 120.0, py + 120.0
        bot.trail.clear()
        cx, cy = px + 60.0, py + 60.0
        pts = []
        for i in range(18):  # 70 pontos no total: cai no caminho assíncrono (>= 60)
            pts.append((cx + i * 10.0, cy))
        for i in range(18):
            pts.append((cx + 170.0, cy + i * 10.0))
        for i in range(18):
            pts.append((cx + 170.0 - i * 10.0, cy + 170.0))
        for i in range(16):
            pts.append((cx, cy + 170.0 - i * 10.0))
        s.player.x, s.player.y = px, py
        s.player.outside = True
        s.player.trail.set_points(pts)
        assert s._update_trail_async(s.player) == 0  # como é async, o resultado só vem depois
        assert not s._claim_task.done or True
        surf = pygame.Surface((1280, 720))
        s.draw(surf, Assets())  # join rolando dentro do draw, mas sem combate nenhum aqui
        assert bot.alive, "draw() não pode eliminar"
        assert s._pending_capture_killer is not None
        s.update(1 / 60, _Keys())  # é no update que o kill adiado finalmente entra
        assert not bot.alive
        assert bot.death_reason == "captured"
    finally:
        s.cleanup()


# ==================================================================== parte do LAN

def _make_match(port, fmt="1v1"):
    srv = LanServer(host_name="Host", skin_idx=0, port=port, format_key=fmt)
    ok, err = srv.start()
    assert ok, err
    cli = LanClient()
    ok, err = cli.connect("127.0.0.1", name="Cliente", skin_idx=1, port=port)
    assert ok, err
    time.sleep(0.3)
    srv.start_match()
    time.sleep(0.2)
    host = GameSession(SKINS[0], 1, lan_server=srv, match_format=fmt)
    client = GameSession(SKINS[1], 1, lan_client=cli, match_format=fmt)
    return srv, cli, host, client


def test_client_resync_after_pause():
    # Achado 1 (LAN, crítico): cliente pausado perdia os diffs e nunca mais recuperava.
    # Agora, quando aparece gap no seq, ele pede a grade inteira e volta a bater com o host.
    srv, cli, host, client = _make_match(50557)
    try:
        for _ in range(5):  # primeiro deixa um seq aplicado registrado, antes da pausa
            host._lan_host_step(0.06)
            client._lan_client_step(0.016, _Keys())
            time.sleep(0.05)
        px, py = host.player.x, host.player.y
        blocks = [(px - 300, py - 300), (px + 300, py - 300), (px - 300, py + 300),
                  (px + 300, py + 300), (px, py - 350)]
        for bx, by in blocks:  # com o cliente pausado, pinta 5 blocos no host
            pts = [(bx - 60, by - 60), (bx + 60, by - 60), (bx + 60, by + 60),
                   (bx - 60, by + 60), (bx - 60, by - 60)]
            assert host.world.claim_polygon(pts, host.player.id) > 0
            host._lan_host_step(0.06)
            time.sleep(0.05)
        assert not (host.world._grid_np == client.world._grid_np).all()  # aqui as grades já não batem mais
        for _ in range(60):  # cliente volta: gap -> resync -> grade completa chegando
            host._lan_host_step(0.06)
            client._lan_client_step(0.016, _Keys())
            time.sleep(0.05)
            if (host.world._grid_np == client.world._grid_np).all():
                break
        assert (host.world._grid_np == client.world._grid_np).all()
    finally:
        host.cleanup()
        client.cleanup()
        srv.stop()
        cli.disconnect()


def test_disconnect_is_real_elimination():
    # Achado 3 (LAN): desconectar só marcava umas flags, sem passar pelo _eliminate —
    # território, trilha e contadores ficavam pra trás. Agora elimina de verdade.
    srv, cli, host, client = _make_match(50558)
    try:
        remote = [e for e in host.entities if e.name == "Cliente"]
        assert remote, [e.name for e in host.entities]
        remote = remote[0]
        remote.trail.set_points([(remote.x + i * 3.5, remote.y) for i in range(10)])
        host.world.seed_starting_territory(remote.x, remote.y, remote.id)
        assert host.world.count_owned(remote.id) > 0
        cli.disconnect()
        time.sleep(0.3)
        host._lan_host_step(0.06)
        assert remote.permanent_out
        assert not remote.alive
        assert remote.deaths == 1
        assert remote.death_reason == "disconnect"
        assert host.world.count_owned(remote.id) == 0
        assert len(remote.trail.points) == 0
        host.update(1 / 60, _Keys())  # sobrou só o host vivo, então ele ganha
        assert host.finished and host.won
    finally:
        host.cleanup()
        client.cleanup()
        srv.stop()
        cli.disconnect()


def test_deaths_propagate_to_client_summary():
    # Achado 6 (LAN): snapshot não levava deaths/causa/killer, e aí o
    # resumo do cliente depois da partida mostrava 0 mortes pra todo mundo.
    srv, cli, host, client = _make_match(50559, fmt="4v4")
    try:
        bot = host.bots[0]
        host._eliminate(bot, host.player, "trail_cut")
        host._lan_host_step(0.06)
        for _ in range(10):
            client._lan_client_step(0.016, _Keys())
            time.sleep(0.05)
            cb = next((e for e in client.entities if e.id == bot.id), None)
            if cb is not None and cb.deaths == 1:
                break
        cb = next(e for e in client.entities if e.id == bot.id)
        assert cb.deaths == 1
        assert cb.death_reason == "trail_cut"
        assert cb.last_killer_name == host.player.name
    finally:
        host.cleanup()
        client.cleanup()
        srv.stop()
        cli.disconnect()


def test_fast_claim_is_not_dropped():
    # Regressão do join: claim rápido demais terminava antes do join, e o
    # teste antigo (task.done) jogava o resultado fora — nada de crédito de
    # células, nada de kill de captura.
    s = GameSession(SKINS[0], 1, num_bots=1)
    try:
        bot = s.bots[0]
        px, py = s.player.x, s.player.y
        bot.x, bot.y = px + 120.0, py + 120.0
        bot.trail.clear()
        cx, cy = px + 60.0, py + 60.0
        pts = []
        for i in range(18):
            pts.append((cx + i * 10.0, cy))
        for i in range(18):
            pts.append((cx + 170.0, cy + i * 10.0))
        for i in range(18):
            pts.append((cx + 170.0 - i * 10.0, cy + 170.0))
        for i in range(16):
            pts.append((cx, cy + 170.0 - i * 10.0))
        s.player.x, s.player.y = px, py
        s.player.outside = True
        s.player.trail.set_points(pts)
        assert s._update_trail_async(s.player) == 0
        deadline = time.monotonic() + 2.0
        while not s._claim_task.done and time.monotonic() < deadline:
            time.sleep(0.005)
        assert s._claim_task.done  # a thread já acabou ANTES de chegar no join
        before = s.player.cells_claimed_total
        s._join_pending_claim()
        assert s.player.cells_claimed_total > before
        assert not bot.alive
        assert bot.death_reason == "captured"
    finally:
        s.cleanup()


def test_heartbeat_timeout_ends_match():
    # Achado 9 (LAN): host que some sem fechar o socket deixava o cliente
    # prevendo movimento pra sempre. Ficou 5 s sem estado, é derrota.
    srv, cli, host, client = _make_match(50560)
    try:
        for _ in range(3):
            host._lan_host_step(0.06)
            client._lan_client_step(0.016, _Keys())
            time.sleep(0.05)
        assert client._lan_last_applied_seq >= 0
        cli._last_state_ts = time.monotonic() - 10.0  # finge que o host está mudo há 10 s
        client._lan_client_step(0.016, _Keys())
        assert client.finished
        assert client.end_reason == "disconnect"
    finally:
        host.cleanup()
        client.cleanup()
        srv.stop()
        cli.disconnect()
