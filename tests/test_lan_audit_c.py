"""Regressões da auditoria área C (rede LAN): revanche, roster, timeouts."""
import os, sys, time, socket, struct, threading, zlib, json
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pygame
pygame.init()
from src.config.game_config import SKINS, GAME_VERSION
from src.core.game import GameSession
from src.network.lan import LanClient, LanServer, _send_msg


class _Keys:
    def __getitem__(self, k):
        return False


def _wait(fn, timeout=3.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if fn():
            return True
        time.sleep(0.03)
    return bool(fn())


def _pair(port, fmt="1v1", bots=False):
    srv = LanServer(host_name="Host", skin_idx=0, port=port,
                    format_key=fmt, bots_enabled=bots)
    assert srv.start()[0]
    cli = LanClient()
    assert cli.connect("127.0.0.1", name="Convidado", skin_idx=1, port=port)[0]
    time.sleep(0.25)
    srv.start_match()
    time.sleep(0.15)
    host = GameSession(SKINS[0], 1, lan_server=srv, match_format=fmt, bots_enabled=bots)
    client = GameSession(SKINS[1], 1, lan_client=cli, match_format=fmt, bots_enabled=bots)
    return srv, cli, host, client


def test_rematch_guest_playable_from_first_command_and_not_stuck():
    # Host clica revanche e larga antes do convidado clicar: convidado não
    # fica preso no lobby, snapshot finished velho não encerra a sessão
    # nova e o primeiro input (seq=1) não é descartado pelo seq antigo.
    srv, cli, host, client = _pair(50660)
    try:
        cli.send_input(0.0, -1.0, seq=50)
        time.sleep(0.15)
        host.update(1 / 60, _Keys())
        host._finish(won=True, winner_id=host.player.id, end_reason="last_survivor")
        time.sleep(0.2)
        client._lan_client_step(0.016, _Keys())
        assert client.finished
        host.cleanup(keep_lan=True)
        client.cleanup(keep_lan=True)
        srv.reset_match()
        time.sleep(0.15)
        srv.start_match()
        time.sleep(0.15)
        cli.reset_match_state()  # clique tardio do convidado
        assert cli.match_started, "convidado preso no lobby após a revanche"
        assert cli._latest_state is None
        host2 = GameSession(SKINS[0], 1, lan_server=srv, match_format="1v1", bots_enabled=False)
        client2 = GameSession(SKINS[1], 1, lan_client=cli, match_format="1v1", bots_enabled=False)
        try:
            assert not client2.finished
            remote = host2._lan_players[cli.client_id]
            client2.player.direction = (1, 0)
            client2.player.handle_keydown(pygame.K_UP)
            client2.update(1 / 60, _Keys())
            time.sleep(0.15)
            host2.update(1 / 60, _Keys())
            assert tuple(remote.direction) == (0.0, -1.0), remote.direction
        finally:
            host2.cleanup(); client2.cleanup()
    finally:
        srv.stop(); cli.disconnect()


def test_rematch_client_waits_when_host_has_not_started():
    srv, cli, host, client = _pair(50661)
    try:
        host._finish(won=True, winner_id=host.player.id, end_reason="last_survivor")
        time.sleep(0.2)
        host.cleanup(keep_lan=True)
        client.cleanup(keep_lan=True)
        cli.reset_match_state()
        assert not cli.match_started
        srv.reset_match()
        time.sleep(0.15)
        assert not cli.match_started
        srv.start_match()
        assert _wait(lambda: cli.match_started)
        assert cli.match_roster and cli.match_roster[1]["id"] == cli.client_id
    finally:
        srv.stop(); cli.disconnect()


def test_disconnect_during_death_is_not_zombie_respawn():
    srv, cli, host, client = _pair(50662)
    try:
        remote = host._lan_players[cli.client_id]
        remote.alive = False
        remote.death_timer = 0.01
        remote.permanent_out = False
        deaths = remote.deaths
        cli.disconnect()
        time.sleep(0.3)
        for _ in range(10):
            host.update(1 / 60, _Keys())
        assert not remote.alive
        assert remote.permanent_out
        assert remote.death_reason == "disconnect"
        assert remote.deaths == deaths  # morte já contada não conta de novo
        assert host.world.count_owned(remote.id) == 0
    finally:
        host.cleanup(); client.cleanup(); srv.stop(); cli.disconnect()


def test_frozen_roster_keeps_entity_ids_when_player_leaves_at_start():
    srv = LanServer(host_name="Host", skin_idx=0, port=50663,
                    format_key="2v2", bots_enabled=False)
    assert srv.start()[0]
    a, b = LanClient(), LanClient()
    try:
        assert a.connect("127.0.0.1", name="A", skin_idx=1, port=50663)[0]
        assert b.connect("127.0.0.1", name="B", skin_idx=2, port=50663)[0]
        time.sleep(0.25)
        srv.start_match()
        time.sleep(0.15)
        assert [p["name"] for p in a.match_roster] == ["Host", "A", "B"]
        b.disconnect()  # sai logo no início, antes das sessões nascerem
        time.sleep(0.3)
        assert len(srv._clients) == 1
        host = GameSession(SKINS[0], 1, lan_server=srv, match_format="2v2", bots_enabled=False)
        client = GameSession(SKINS[1], 1, lan_client=a, match_format="2v2", bots_enabled=False)
        try:
            assert [e.id for e in host.entities] == [e.id for e in client.entities]
            assert [e.name for e in host.entities] == ["Host", "A", "B"]
            host.update(1 / 60, _Keys())  # queda do B vira eliminação
            assert host._lan_players[b.client_id].permanent_out
        finally:
            host.cleanup(); client.cleanup()
    finally:
        srv.stop(); a.disconnect(); b.disconnect()


def test_broadcast_send_timeout_removes_client_that_stops_reading():
    srv = LanServer(host_name="Host", skin_idx=0, port=50664,
                    format_key="2v2", bots_enabled=False)
    assert srv.start()[0]
    raw = socket.socket()
    try:
        raw.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
        raw.connect(("127.0.0.1", 50664))
        _send_msg(raw, {"type": "join", "name": "Travado", "skin_idx": 1,
                        "version": GAME_VERSION})
        assert _wait(lambda: len(srv._clients) == 1)
        cid = next(iter(srv._clients))
        blob = os.urandom(200_000).hex()  # incompressível: enche o buffer
        started = time.monotonic()
        for _ in range(60):
            srv.broadcast({"type": "state", "seq": 0, "blob": blob})
            if cid not in srv._clients:
                break
        elapsed = time.monotonic() - started
        assert cid not in srv._clients, "cliente que não lê não foi removido"
        assert cid in srv._disconnected_ids
        assert elapsed < 15.0, elapsed  # broadcast não congelou o host
    finally:
        raw.close(); srv.stop()


def test_resync_resends_meta_powerups_and_notifs():
    srv, cli, host, client = _pair(50665)
    try:
        payloads = []
        orig_broadcast = srv.broadcast
        srv.broadcast = lambda p: (payloads.append(p), orig_broadcast(p))[1]
        host._push_notif("Aviso resync", (255, 255, 100))
        for _ in range(3):
            host._lan_host_step(0.06)
            time.sleep(0.05)
            client._lan_client_step(0.016, _Keys())
        assert all("powerups" in p for p in payloads)  # powerups sempre
        assert client.pu_manager.items
        assert any(n["text"] == "Aviso resync" for n in client.notifications)
        # Delta perdido: cliente perde itens/notificação e a meta de uma
        # entidade que parou de mudar; sem resync nada disso voltava.
        client.pu_manager.items = []
        client.notifications = []
        host_ent = host.player
        client_ent = next(e for e in client.entities if e.id == host_ent.id)
        client_ent.name = "Errado"
        host._lan_host_step(0.06)
        time.sleep(0.05)
        client._lan_client_step(0.016, _Keys())
        assert client_ent.name == "Errado"  # delta: meta não reenviada
        cli._last_resync_ts = 0.0
        cli.send_resync()
        time.sleep(0.15)
        host._lan_host_step(0.06)
        time.sleep(0.05)
        client._lan_client_step(0.016, _Keys())
        assert client_ent.name == host_ent.name
        assert client.pu_manager.items
        assert any(n["text"] == "Aviso resync" for n in client.notifications)
    finally:
        host.cleanup(); client.cleanup(); srv.stop(); cli.disconnect()


def test_timeout_without_first_snapshot_ends_match():
    srv, cli, host, client = _pair(50666)
    try:
        assert client._lan_last_applied_seq < 0  # nenhum snapshot ainda
        cli._last_state_ts = time.monotonic() - 6.0
        client._lan_client_step(0.016, _Keys())
        assert client.finished
        assert client.end_reason == "disconnect"
    finally:
        host.cleanup(); client.cleanup(); srv.stop(); cli.disconnect()


def _fake_reply_server(port, payload):
    def run():
        s = socket.socket()
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("127.0.0.1", port))
        s.listen(1)
        conn, _ = s.accept()
        hdr = conn.recv(4)
        conn.recv(struct.unpack("!I", hdr)[0])
        raw = zlib.compress(json.dumps(payload).encode())
        conn.sendall(struct.pack("!I", len(raw)) + raw)
        time.sleep(0.2)
        conn.close(); s.close()
    threading.Thread(target=run, daemon=True).start()
    time.sleep(0.1)


def test_connect_malformed_reply_does_not_crash():
    for port, payload in [(50667, ["welcome"]),
                          (50668, {"type": "welcome"}),
                          (50669, {"type": "welcome", "client_id": "x"})]:
        _fake_reply_server(port, payload)
        ok, err = LanClient().connect("127.0.0.1", name="X", port=port)
        assert not ok and err


def test_stop_then_recreate_room_same_port_and_restart_resets():
    srv = LanServer(host_name="Host", skin_idx=0, port=50670,
                    format_key="1v1", bots_enabled=False)
    assert srv.start()[0]
    cli = LanClient()
    assert cli.connect("127.0.0.1", name="A", skin_idx=1, port=50670)[0]
    time.sleep(0.2)
    srv.start_match()
    srv.stop()  # voltar ao menu fecha tudo
    cli.disconnect()
    assert not srv.running and not srv.started and not srv._clients
    # Sala nova na mesma porta (objeto novo) e restart do mesmo objeto.
    srv2 = LanServer(host_name="Host", skin_idx=0, port=50670,
                     format_key="1v1", bots_enabled=False)
    assert srv2.start()[0]
    cli2 = LanClient()
    try:
        assert cli2.connect("127.0.0.1", name="B", skin_idx=1, port=50670)[0]
        cli2.disconnect()
        srv2.stop()
        assert srv2.start()[0]
        cli3 = LanClient()
        try:
            assert cli3.connect("127.0.0.1", name="C", skin_idx=1, port=50670)[0]
            assert cli3.client_id == 1  # ids resetados no restart
            assert not srv2.started
        finally:
            cli3.disconnect()
    finally:
        srv2.stop()


def test_finish_exits_pause_on_client():
    srv, cli, host, client = _pair(50671)
    try:
        host._lan_paused = True
        client._lan_host_paused = True
        host._finish(won=True, winner_id=host.player.id, end_reason="last_survivor")
        assert host._lan_paused is False
        time.sleep(0.2)
        client.lan_frozen_step(0.016, _Keys())
        assert client.finished
        assert client._lan_host_paused is False
    finally:
        host.cleanup(); client.cleanup(); srv.stop(); cli.disconnect()


def test_skin_cannot_change_mid_match_and_throttles():
    srv, cli, host, client = _pair(50672)
    try:
        assert srv.set_host_skin(5) is False
        cli.request_skin(5)
        time.sleep(0.25)
        assert [p["skin_idx"] for p in srv.get_players_info()] == [0, 1]
    finally:
        host.cleanup(); client.cleanup(); srv.stop(); cli.disconnect()

    srv = LanServer(host_name="Host", skin_idx=0, port=50673,
                    format_key="2v2", bots_enabled=False)
    assert srv.start()[0]
    cli = LanClient()
    try:
        assert cli.connect("127.0.0.1", name="A", skin_idx=1, port=50673)[0]
        time.sleep(0.2)
        cli.request_skin(3)
        cli.request_skin(4)  # flood imediato: throttle derruba
        assert _wait(lambda: cli.skin_idx == 3)
        time.sleep(0.2)
        assert cli.skin_idx == 3
        cli.request_skin(4)
        assert _wait(lambda: cli.skin_idx == 4)
        # Throttle de resync no host: 5 pedidos viram 1.
        for _ in range(5):
            cli._send({"type": "resync"})
        time.sleep(0.25)
        assert srv.pop_resync_requested() == [cli.client_id]
    finally:
        srv.stop(); cli.disconnect()


def test_duplicate_nickname_gets_suffix():
    srv = LanServer(host_name="Ana", skin_idx=0, port=50674,
                    format_key="2v2", bots_enabled=False)
    assert srv.start()[0]
    a, b = LanClient(), LanClient()
    try:
        assert a.connect("127.0.0.1", name="ana", skin_idx=1, port=50674)[0]
        assert b.connect("127.0.0.1", name="Ana", skin_idx=2, port=50674)[0]
        time.sleep(0.25)
        names = [p["name"] for p in srv.get_players_info()]
        assert names == ["Ana", "ana 2", "Ana 3"], names
        assert a.name == "ana 2" and b.name == "Ana 3"
    finally:
        srv.stop(); a.disconnect(); b.disconnect()


def test_concurrent_broadcasts_do_not_corrupt_framing():
    srv = LanServer(host_name="Host", skin_idx=0, port=50675,
                    format_key="2v2", bots_enabled=False)
    assert srv.start()[0]
    cli = LanClient()
    try:
        assert cli.connect("127.0.0.1", name="A", skin_idx=1, port=50675)[0]
        time.sleep(0.2)
        blob = os.urandom(4000).hex()
        threads = [
            threading.Thread(target=lambda n=n: [
                srv.broadcast({"type": "state", "seq": n * 100 + i, "blob": blob})
                for i in range(25)])
            for n in range(4)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10)
        time.sleep(0.3)
        assert cli.connected, cli.error_message
        assert cli.pop_latest_state() is not None
    finally:
        srv.stop(); cli.disconnect()
