"""Seleção exclusiva de cores (SKINS) no multiplayer LAN.

Cobre: autoridade do host, conflito por ordem de chegada, troca liberando
a cor anterior, liberação na desconexão, propagação do mapa de cores,
UI do lobby e cores das entidades no início da partida (incl. bots sem
colidir com humanos e sala cheia com 8 jogadores).
"""
import os, sys, time
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pygame
pygame.init()
from src.config.game_config import SKINS
from src.network.lan import LanClient, LanServer, normalize_skin_idx, first_free_skin_idx
from src.systems.assets import Assets
from src.ui.lan_lobby import LanLobbyScreen


def _wait(fn, timeout=3.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if fn():
            return True
        time.sleep(0.05)
    return bool(fn())


def _skin_of(players, name):
    for p in players:
        if p["name"] == name:
            return int(p["skin_idx"])
    raise AssertionError(f"{name} não está na sala: {players}")


def _click(lobby, rect):
    lobby.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=rect.center))


def test_normalize_and_first_free():
    assert normalize_skin_idx(0) == 0
    assert normalize_skin_idx(99) == 99 % len(SKINS)
    assert normalize_skin_idx(-1) == len(SKINS) - 1
    assert normalize_skin_idx("lixo") == 0
    assert normalize_skin_idx(None) == 0
    assert first_free_skin_idx({0, 1, 2}) == 3
    assert first_free_skin_idx(set(range(len(SKINS)))) == 0  # sem livre: não crasha
    assert first_free_skin_idx(set()) == 0


def test_request_skin_unit_no_network():
    srv = LanServer(host_name="Host", skin_idx=0, port=50557)
    assert srv.request_skin(0, 5) is True
    assert srv.host_skin_idx == 5
    assert srv.request_skin(0, 5) is True  # repetir a própria cor não é conflito
    assert srv.request_skin(99, 1) is False  # jogador inexistente
    assert srv.request_skin(0, "lixo") is True  # normaliza p/ 0 (livre)
    assert srv.host_skin_idx == 0


def test_join_with_taken_color_gets_first_free():
    srv = LanServer(host_name="Host", skin_idx=0, port=50558)
    assert srv.start()[0]
    try:
        cli = LanClient()
        try:
            ok, err = cli.connect("127.0.0.1", name="Cliente", skin_idx=0, port=50558)
            assert ok, err
            assert cli.skin_idx == 1, cli.skin_idx  # 0 ocupada pelo host -> 1
            assert _wait(lambda: _skin_of(srv.get_players_info(), "Cliente") == 1)
            assert [p["skin_idx"] for p in srv.get_players_info()] == [0, 1]
        finally:
            cli.disconnect()
    finally:
        srv.stop()


def test_simultaneous_conflict_first_arrival_wins():
    srv = LanServer(host_name="Host", skin_idx=0, port=50559, format_key="4v4")
    assert srv.start()[0]
    try:
        a = LanClient(); b = LanClient()
        try:
            assert a.connect("127.0.0.1", name="A", skin_idx=1, port=50559)[0]
            assert b.connect("127.0.0.1", name="B", skin_idx=2, port=50559)[0]
            # Dois pedidos da mesma cor livre (3): A chega primeiro.
            a.request_skin(3)
            assert _wait(lambda: _skin_of(srv.get_players_info(), "A") == 3)
            b.request_skin(3)
            time.sleep(0.3)
            assert _skin_of(srv.get_players_info(), "A") == 3
            assert _skin_of(srv.get_players_info(), "B") == 2  # mantém a anterior
            assert b.skin_idx == 2
            # Troca libera a anterior: A vai p/ 4, B pode pegar 3.
            a.request_skin(4)
            assert _wait(lambda: _skin_of(srv.get_players_info(), "A") == 4)
            b.request_skin(3)
            assert _wait(lambda: _skin_of(srv.get_players_info(), "B") == 3)
            assert _wait(lambda: _skin_of(srv.get_players_info(), "A") == 4)
        finally:
            a.disconnect(); b.disconnect()
    finally:
        srv.stop()


def test_disconnect_frees_color():
    srv = LanServer(host_name="Host", skin_idx=0, port=50560)
    assert srv.start()[0]
    try:
        a = LanClient()
        assert a.connect("127.0.0.1", name="A", skin_idx=7, port=50560)[0]
        assert _wait(lambda: len(srv.get_players_info()) == 2)
        a.disconnect()
        assert _wait(lambda: len(srv.get_players_info()) == 1), srv.get_players_info()
        c = LanClient()
        try:
            assert c.connect("127.0.0.1", name="C", skin_idx=7, port=50560)[0]
            assert c.skin_idx == 7  # cor liberada pela saída de A
        finally:
            c.disconnect()
    finally:
        srv.stop()


def test_host_color_change_propagates_to_client():
    srv = LanServer(host_name="Host", skin_idx=0, port=50561)
    assert srv.start()[0]
    try:
        cli = LanClient()
        try:
            assert cli.connect("127.0.0.1", name="Cliente", skin_idx=1, port=50561)[0]
            assert _wait(lambda: cli.lobby_players)
            assert srv.set_host_skin(5) is True
            assert _wait(lambda: _skin_of(cli.lobby_players, "Host") == 5), cli.lobby_players
            assert cli.skin_idx == 1  # cor do cliente não muda junto
        finally:
            cli.disconnect()
    finally:
        srv.stop()


def test_lobby_ui_host_click_and_client_click():
    surf = pygame.Surface((1280, 720))
    srv_lobby = LanLobbyScreen(Assets())
    srv_lobby.player_name = "Host"
    srv_lobby.skin_idx = 0
    srv_lobby._start_host()
    assert srv_lobby.mode == "host" and srv_lobby.server is not None
    srv = srv_lobby.server
    try:
        srv_lobby.draw(surf)
        assert len(srv_lobby._color_rects) == len(SKINS)
        # Host clica numa cor livre (2): muda na hora.
        _click(srv_lobby, srv_lobby._color_rects[2][0])
        assert srv_lobby.skin_idx == 2 and srv.host_skin_idx == 2
        # Cliente ocupa a cor 3; host clica nela: recusado, mantém 2.
        cli = LanClient()
        try:
            assert cli.connect("127.0.0.1", name="Cliente", skin_idx=3, port=50555)[0]
            assert _wait(lambda: len(srv.get_players_info()) == 2)
            srv_lobby.draw(surf)
            assert srv_lobby.taken_skins() == {3: "Cliente"}
            _click(srv_lobby, srv_lobby._color_rects[3][0])
            assert srv_lobby.skin_idx == 2 and srv.host_skin_idx == 2
            assert srv_lobby.error_msg, "esperava erro de cor em uso"
            # Cliente (outro lobby) clica numa cor livre: host confirma via rede.
            cli_lobby = LanLobbyScreen(Assets())
            cli_lobby.client = cli
            cli_lobby.mode = "client_wait"
            cli_lobby.skin_idx = 3
            cli_lobby.draw(surf)
            assert cli_lobby.taken_skins() == {2: "Host"}
            _click(cli_lobby, cli_lobby._color_rects[4][0])
            assert _wait(lambda: cli.skin_idx == 4), cli.skin_idx
            cli_lobby.update(0.016)
            assert cli_lobby.skin_idx == 4
            assert _wait(lambda: _skin_of(srv.get_players_info(), "Cliente") == 4)
            # Cliente clica na cor do host (2): recusado localmente, sem envio.
            cli_lobby.draw(surf)
            _click(cli_lobby, cli_lobby._color_rects[2][0])
            time.sleep(0.2)
            assert cli.skin_idx == 4
        finally:
            cli.disconnect()
    finally:
        srv_lobby.cleanup()


def test_match_start_entities_use_chosen_colors():
    from src.core.game import GameSession
    srv = LanServer(host_name="Host", skin_idx=2, port=50562, format_key="4v4", bots_enabled=True)
    assert srv.start()[0]
    try:
        cli = LanClient()
        try:
            assert cli.connect("127.0.0.1", name="Cliente", skin_idx=5, port=50562)[0]
            assert _wait(lambda: len(srv.get_players_info()) == 2)
            srv.start_match()
            time.sleep(0.2)
            host = GameSession(SKINS[2], 1, lan_server=srv)
            client = GameSession(SKINS[5], 1, lan_client=cli)
            try:
                humans_host = [e for e in host.entities if e.kind == "human"]
                assert {tuple(e.color) for e in humans_host} == {
                    SKINS[2]["primary"], SKINS[5]["primary"]}, [(e.name, e.color) for e in humans_host]
                remote = [e for e in host.entities if e.name == "Cliente"]
                assert remote and tuple(remote[0].color) == SKINS[5]["primary"]
                assert tuple(client.player.color) == SKINS[5]["primary"]
                assert tuple(host.player.color) == SKINS[2]["primary"]
                # Bots: 6 (8 slots - 2 humanos), nenhum com cor de humano,
                # e sem repetir cor entre si.
                bots = [e for e in host.entities if e.kind == "bot"]
                assert len(bots) == 6, len(bots)
                bot_colors = {tuple(b.color) for b in bots}
                assert len(bot_colors) == len(bots)
                assert not bot_colors & {SKINS[2]["primary"], SKINS[5]["primary"]}
            finally:
                host.cleanup(); client.cleanup()
        finally:
            cli.disconnect()
    finally:
        srv.stop()


def test_full_room_unique_colors():
    srv = LanServer(host_name="Host", skin_idx=0, port=50563, format_key="4v4", bots_enabled=True)
    assert srv.start()[0]
    clients = []
    try:
        for i in range(1, 8):
            cli = LanClient()
            ok, err = cli.connect("127.0.0.1", name=f"J{i}", skin_idx=i, port=50563)
            assert ok, err
            clients.append(cli)
        assert _wait(lambda: len(srv.get_players_info()) == 8, timeout=5.0), srv.get_players_info()
        skins = [p["skin_idx"] for p in srv.get_players_info()]
        assert sorted(skins) == list(range(8)), skins  # 8 humanos, 8 cores únicas
        assert sorted(c.skin_idx for c in clients) == list(range(1, 8))
    finally:
        for cli in clients:
            cli.disconnect()
        srv.stop()


def test_init_lan_players_dedupes_duplicate_skins():
    """Sala vinda de servidor antigo com cores duplicadas: o jogo desempata
    na criação das entidades, sem duplicar cor nem crashar."""
    from src.core.game import GameSession

    class _FakeServer:
        format_key = "4v4"
        bots_enabled = False
        total_slots = 8
        def stop(self):
            pass
        def get_players_info(self):
            return [
                {"id": 0, "name": "Host", "skin_idx": 0, "is_host": True},
                {"id": 1, "name": "A", "skin_idx": 0},
                {"id": 2, "name": "B", "skin_idx": 0},
            ]

    session = GameSession(SKINS[0], 1, lan_server=_FakeServer())
    try:
        humans = [e for e in session.entities if e.kind == "human"]
        colors = [tuple(e.color) for e in humans]
        assert len(colors) == len(set(colors)) == 3, colors
        assert colors[0] == SKINS[0]["primary"]
    finally:
        session.cleanup()
