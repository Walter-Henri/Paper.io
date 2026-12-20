import os, sys, time, math
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pygame
pygame.init()
pygame.display.set_mode((1280, 720))

from src.config.game_config import SKINS
from src.core.game import GameSession
from src.network.lan import LanServer, LanClient
from src.systems.assets import Assets
from src.systems.particles import ParticleSystem
from src.systems.powerups import (
    PowerUpItem, PowerUpManager, PU_RETURN, RETURN_HUD_SLOT_W,
)


class _Keys:
    def __getitem__(self, k):
        return False


def _open_trail(s, e, size=220):
    x0, y0 = e.x + 42, e.y
    pts = [(x0, y0), (x0 + size, y0), (x0 + size, y0 + size),
           (x0 + size // 2, y0 + size)]
    dense = []
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        for i in range(8):
            dense.append((ax + (bx - ax) * i / 8, ay + (by - ay) * i / 8))
    dense.append(pts[-1])
    e.trail.set_points(dense)
    e.trail.active = True
    e.outside = True
    e.drawing = True
    e.x, e.y = pts[-1]
    return pts[0]


def test_return_hud_slot_texts_do_not_overlap():
    """Bug do HUD: 'RETORNO' e 'ESPAÇO' eram desenhados na mesma
    linha dentro de 96 px e se sobrepunham. O slot largo tem que
    caber ícone + rótulo + tecla com folga, na fonte real do jogo."""
    tiny = Assets().font("tiny")
    label_w = tiny.size("RETORNO")[0]
    key_w = tiny.size("ESPAÇO")[0]
    icon_w = 21  # mini-placa da âncora + respiro até o rótulo
    assert icon_w + label_w + 8 + key_w <= RETURN_HUD_SLOT_W
    # e desenha sem erro, com outro efeito ativo ao lado
    mgr = PowerUpManager(4584, 4584)
    from src.systems.powerups import ActiveEffect, PU_SPEED
    mgr.active[PU_SPEED] = ActiveEffect(PU_SPEED, 3.0)
    surf = pygame.Surface((1280, 720))
    mgr.draw_hud(surf, tiny, tiny, 1280, 720, stored_return=True)


def test_teleport_effect_particles_beam_and_rings():
    ps = ParticleSystem()
    ps.emit_teleport(100.0, 100.0, 700.0, 420.0)
    # partículas na saída, ao longo do feixe e na chegada
    assert len(ps.particles) >= 60
    assert len(ps.beams) == 1
    assert len(ps.rings) >= 3
    near_from = [p for p in ps.particles
                 if math.hypot(p.x - 100, p.y - 100) < 30]
    near_to = [p for p in ps.particles
               if math.hypot(p.x - 700, p.y - 420) < 30]
    mid = [p for p in ps.particles
           if math.hypot(p.x - 400, p.y - 260) < 60]
    assert near_from and near_to and mid
    # some sozinho em ~0,5 s
    for _ in range(40):
        ps.update(1 / 60)
    assert len(ps.beams) == 0
    assert len(ps.rings) == 0


def test_return_activation_emits_teleport_effect():
    s = GameSession(SKINS[0], 1, num_bots=0)
    try:
        start = _open_trail(s, s.player)
        from_x, from_y = s.player.x, s.player.y
        s.player.stored_return = True
        s.particles.clear()
        assert s._activate_return(s.player) is True
        assert len(s.particles.beams) == 1
        beam = s.particles.beams[0]
        assert math.hypot(beam["x1"] - from_x, beam["y1"] - from_y) < 2
        assert math.hypot(beam["x2"] - s.player.x,
                          beam["y2"] - s.player.y) < 2
        assert len(s.particles.particles) >= 60
        assert math.hypot(s.player.x - start[0],
                          s.player.y - start[1]) < 90
    finally:
        s.cleanup()


def test_return_item_draws_bigger_than_common_orb():
    surf = pygame.Surface((400, 200))
    surf.fill((10, 12, 22))
    item = PowerUpItem(PU_RETURN, 100, 100)
    item._pulse = 1.2
    item.draw(surf, 0, 0)
    # placa azul-marinho e moldura/âncora douradas presentes
    colors = {surf.get_at((x, y))[:3]
              for x in range(70, 131) for y in range(70, 131)}
    assert (255, 200, 40) in colors
    assert any(b > 90 and r < 60 for r, g, b in colors)  # azul-marinho


def test_lan_client_reproduces_teleport_effect():
    srv = LanServer(host_name="Host", skin_idx=0, port=50583,
                    format_key="1v1", bots_enabled=False)
    assert srv.start()[0]
    cli = LanClient()
    assert cli.connect("127.0.0.1", name="Remoto", skin_idx=1,
                       port=50583)[0]
    time.sleep(0.25)
    srv.start_match()
    time.sleep(0.15)
    host = GameSession(SKINS[0], 1, lan_server=srv, match_format="1v1",
                       bots_enabled=False)
    client = GameSession(SKINS[1], 1, lan_client=cli, match_format="1v1",
                         bots_enabled=False)
    try:
        remote = [e for e in host.entities
                  if e.kind == "human" and e is not host.player][0]
        _open_trail(host, remote)
        remote.stored_return = True
        for _ in range(6):
            host.update(1 / 60, _Keys())
            client._lan_client_step(0.016, _Keys())
            time.sleep(0.03)
        assert client.player.stored_return is True
        client.particles.clear()
        # cliente aperta Espaço: host executa e manda o evento; o
        # cliente reproduz o efeito de teletransporte ao receber.
        client.player.handle_keydown(pygame.K_SPACE)
        saw_beam = False
        for _ in range(14):
            client._lan_client_step(0.016, _Keys())
            host.update(1 / 60, _Keys())
            if client.particles.beams:
                saw_beam = True
            time.sleep(0.03)
        assert remote.stored_return is False
        assert saw_beam, "cliente não reproduziu o feixe do teletransporte"
        assert client.player.stored_return is False
    finally:
        host.cleanup()
        client.cleanup()
        srv.stop()
        cli.disconnect()
