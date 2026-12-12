"""Apagar contínuo segurando o BACKSPACE nos campos do lobby LAN.

Antes era um clique por caractere. Agora: KEYDOWN apaga um na hora,
segurar repete depois de um delay curto, soltar (ou trocar de campo/
modo, ou perder o foco) para na hora. Vale pro nickname e pro IP.
"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pygame

pygame.init()
pygame.display.set_mode((1280, 720))

from src.systems.assets import Assets
from src.ui.lan_lobby import LanLobbyScreen

DT = 1.0 / 60.0


def _lobby(mode="choice"):
    lobby = LanLobbyScreen(Assets())
    lobby.mode = mode
    return lobby


def _keydown(lobby, key, unicode=""):
    return lobby.handle_event(
        pygame.event.Event(pygame.KEYDOWN, {"key": key, "unicode": unicode}))


def _keyup(lobby, key):
    return lobby.handle_event(pygame.event.Event(pygame.KEYUP, {"key": key}))


def _hold(lobby, seconds):
    for _ in range(int(seconds / DT)):
        lobby.update(DT)


def test_hold_backspace_deletes_continuously_in_choice():
    lobby = _lobby("choice")
    lobby.player_name = "WalterHenrique"  # 14 caracteres

    _keydown(lobby, pygame.K_BACKSPACE)
    assert lobby.player_name == "WalterHenriqu"  # um na hora

    _hold(lobby, 0.30)  # ainda dentro do delay: não repete
    assert lobby.player_name == "WalterHenriqu"

    _hold(lobby, 0.60)  # segurando: apaga vários seguidos
    assert len(lobby.player_name) < 10

    _keyup(lobby, pygame.K_BACKSPACE)
    stopped_at = lobby.player_name
    _hold(lobby, 1.0)
    assert lobby.player_name == stopped_at  # soltou, parou


def test_hold_backspace_works_on_ip_and_name_fields():
    lobby = _lobby("join")
    lobby.active_field = "ip"
    lobby.ip_text = "192.168.100.200"
    lobby.player_name = "Walter"

    _keydown(lobby, pygame.K_BACKSPACE)
    _hold(lobby, 0.80)
    assert len(lobby.ip_text) < 12
    assert lobby.player_name == "Walter"  # outro campo intacto

    # TAB troca de campo e para a repetição: segurar não apaga o nome.
    _keydown(lobby, pygame.K_TAB)
    assert lobby.active_field == "name"
    _hold(lobby, 1.0)
    assert lobby.player_name == "Walter"


def test_repeat_stops_on_mode_change_and_focus_loss():
    lobby = _lobby("choice")
    lobby.player_name = "WalterHenrique"
    _keydown(lobby, pygame.K_BACKSPACE)
    lobby.mode = "host"  # criou a sala segurando a tecla
    _hold(lobby, 1.0)
    assert lobby.player_name == "WalterHenriqu"
    assert lobby._bs_held is False

    lobby = _lobby("choice")
    lobby.player_name = "WalterHenrique"
    _keydown(lobby, pygame.K_BACKSPACE)
    lobby.handle_event(pygame.event.Event(pygame.WINDOWFOCUSLOST, {}))
    _hold(lobby, 1.0)
    assert lobby.player_name == "WalterHenriqu"
    assert lobby._bs_held is False


def test_typing_and_limit_still_work():
    lobby = _lobby("choice")
    lobby.player_name = ""
    for ch in "JoséÁvila123456789":
        _keydown(lobby, pygame.K_a, unicode=ch)
    assert lobby.player_name == "JoséÁvila1234567"  # teto de 16, acentos ok

    # Apagar isolado continua apagando um por clique.
    _keydown(lobby, pygame.K_BACKSPACE)
    _keyup(lobby, pygame.K_BACKSPACE)
    assert lobby.player_name == "JoséÁvila123456"
