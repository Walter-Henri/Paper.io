"""Fase 7 — regressão dos 10 achados da auditoria de IA/movimentação.

Cada teste mira um bug concreto com mundo falso (FakeWorld), sem depender
de partida real: amostragem do _strategic_turn, retorno à base, evade,
_reversão em _steer_to, intercept fora do mapa, anti-stuck, input do
jogador e filtro anti-serrote da trilha.
"""
import os, sys
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import math
import pygame
pygame.init()
import pytest
from src.config.game_config import (
    SKINS, DIR_UP, DIR_DOWN, DIR_LEFT, DIR_RIGHT, CELL_SIZE,
)
from src.entities.bot import Bot
from src.entities.player import Player
from src.entities.trail import Trail


class FakeWorld:
    """Mundo mínimo: o teste decide o que é jogável e de quem é cada célula."""
    def __init__(self, playable=None, owner=None, own=None):
        self.playable = playable or (lambda x, y: True)
        self.owner = owner or (lambda x, y: 0)
        self.own = own or (lambda x, y, oid: False)

    def is_playable_point(self, x, y):
        return bool(self.playable(x, y))

    def get_owner(self, x, y):
        return self.owner(x, y)

    def is_own_territory(self, x, y, owner_id):
        return bool(self.own(x, y, owner_id))


def _bot(x=500.0, y=500.0, direction=DIR_UP):
    b = Bot(x, y, SKINS[1], name="T")
    b.set_direction(*direction)
    return b


def test_strategic_turn_samples_uniform_steps():
    # Achado 1: o passo era multiplicado pelo índice (6, 18, 36, 60, 90,
    # 126 px) e uma parede a 24 px caía entre duas amostras.
    seen = []
    w = FakeWorld(
        playable=lambda x, y: seen.append((x, y)) or True,
        owner=lambda x, y: 0,
    )
    b = _bot()
    b._strategic_turn(w)
    dists = sorted({round(math.hypot(px - 500.0, py - 500.0)) for px, py in seen})
    assert dists == [6, 12, 18, 24, 30, 36], dists
    assert len(seen) == 24  # 4 direções x 6 passos


def test_strategic_turn_prefer_own_returns_home():
    # Achado 2 (parte 1): com prefer_own, célula própria vale mais que
    # célula sem dono — o bot volta para casa em vez de expandir.
    b = _bot()
    # Cima/baixo bloqueados: senao eles tambem veriam celulas sem dono e o
    # desempate seria por ruido aleatorio.
    w = FakeWorld(
        playable=lambda x, y: x != 500.0 or y == 500.0,
        owner=lambda x, y: b.id if x < 500 else 0,
    )
    b._strategic_turn(w, prefer_own=True)
    assert b.direction == DIR_LEFT
    b.set_direction(*DIR_UP)
    b._strategic_turn(w, prefer_own=False)
    assert b.direction == DIR_RIGHT


def test_do_return_fallback_prefers_home():
    # Achado 2 (parte 2): sem raio reto até casa (mapa côncavo), o fallback
    # antigo premiava célula sem dono e empurrava o bot para fora.
    b = _bot()
    w = FakeWorld(
        playable=lambda x, y: True,
        owner=lambda x, y: b.id if x < 500 else 0,
        # Casa só além de 400 px: nenhum raio de 28 passos (336 px) acha.
        own=lambda x, y, oid: x < 100,
    )
    b._do_return(w)
    assert b.direction == DIR_LEFT


def test_do_evade_finds_distant_home():
    # Achado 4: evade usava lookahead 12 (144 px) e casa a 150-336 px não
    # era vista — o bot fugia para longe em vez de voltar para casa.
    b = _bot()
    enemy = _bot(x=560.0, y=500.0)
    w = FakeWorld(
        playable=lambda x, y: True,
        owner=lambda x, y: 0,
        # Casa só para cima, a 168 px.
        own=lambda x, y, oid: y <= 500 - 168,
    )
    b._do_evade(w, [b, enemy])
    assert b.direction == DIR_UP


def test_steer_to_never_reverses():
    # Achado 5: o docstring prometia excluir a reversão de 180°, mas o
    # código a permitia — o bot voltava sobre a própria trilha.
    b = _bot(direction=DIR_RIGHT)
    b._steer_to(100.0, 500.0)  # alvo diretamente atrás
    assert b.direction != DIR_LEFT
    assert b.direction == DIR_UP  # desempate: primeira direção com dot 0


def test_find_intercept_validates_predicted_point():
    # Achado 10: o ponto previsto podia cair fora do mapa e guiar o bot
    # para a parede. Agora mira na posição atual do inimigo.
    me = _bot(x=540.0, y=500.0)
    enemy = _bot(x=595.0, y=500.0, direction=DIR_RIGHT)
    enemy.drawing = True
    enemy.trail.set_points([(595.0 - i * 3.5, 500.0) for i in range(60)])
    w = FakeWorld(playable=lambda x, y: x <= 600)
    pt = me._find_intercept(w, [me, enemy])
    assert pt is not None
    assert w.is_playable_point(*pt), pt
    assert pt == (595.0, 500.0), pt


def test_force_unstick_never_current_or_reverse():
    # Achado 8: o sorteio incluía a direção atual (empurrar a parede) e a
    # reversão. Agora só sai pelas perpendiculares.
    b = _bot(direction=DIR_RIGHT)
    w = FakeWorld(playable=lambda x, y: False)  # nada jogável: cai no sorteio
    for _ in range(20):
        b.set_direction(*DIR_RIGHT)
        b._force_unstick(w)
        assert b.direction in (DIR_UP, DIR_DOWN), b.direction


def test_force_unstick_uses_short_perpendicular():
    # Achado 8 (parte 2): perto de um canto, o ponto a 30 px pode ser
    # parede com espaço livre a 12 px.
    b = _bot(direction=DIR_RIGHT)
    w = FakeWorld(
        playable=lambda x, y: abs(x - 500.0) < 1 and abs(y - 500.0 - 12) < 1
    )
    b._force_unstick(w)
    assert b.direction == DIR_DOWN


class _Keys(dict):
    def __missing__(self, k):
        return False


def test_player_tap_direction_beats_held_key():
    # Achado 3: segurando DIREITA e tocando CIMA, o toque durava 1 frame e
    # a tecla segurada voltava a mandar. Agora o toque vale enquanto a
    # tecla dele estiver pressionada.
    p = Player(500.0, 500.0, SKINS[0])
    p.set_direction(*DIR_RIGHT)
    keys = _Keys({pygame.K_RIGHT: True, pygame.K_d: True})
    p.handle_keydown(pygame.K_UP)
    p.handle_input(keys)
    assert p.direction == DIR_UP
    keys[pygame.K_UP] = True  # jogador mantém CIMA pressionada
    keys[pygame.K_w] = True
    p.handle_input(keys)
    assert p.direction == DIR_UP
    p.handle_input(keys)
    assert p.direction == DIR_UP
    keys[pygame.K_UP] = False  # solta CIMA: volta a valer a tecla segurada
    keys[pygame.K_w] = False
    p.handle_input(keys)
    assert p.direction == DIR_RIGHT


def test_trail_corner_preserved():
    # Achado 6: curva legítima de 90° com o próximo ponto a ~3,5 px era
    # substituída por uma diagonal — o polígono de claim perdia o canto.
    t = Trail(1, (255, 0, 0))
    for x in (0.0, 3.5, 7.0, 10.5):
        t.add_point(x, 0.0)
    t.add_point(10.5, 3.5)
    t.add_point(10.5, 7.0)
    assert (10.5, 0.0) in t.points, t.points
    assert len(t.points) == 6, t.points


def test_trail_bbox_recomputed_after_replace():
    # Achado 7: ao substituir o último ponto, o extremo antigo ficava na
    # caixa e o bbox passava a ser maior que a trilha real.
    t = Trail(1, (255, 0, 0))
    t.add_point(0.0, 0.0)
    t.add_point(10.0, 0.0)
    assert t.max_x == 10.0
    t.add_point(9.0, 1.2, min_dist=0)  # micro-tremor agudo: substitui
    assert t.points[-1] == (9.0, 1.2), t.points
    assert t.max_x == 9.0, (t.min_x, t.max_x)
    assert t.min_x == 0.0 and t.min_y == 0.0 and t.max_y == 1.2
