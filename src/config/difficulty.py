"""
Perfis de dificuldade dos bots (difficulty.py) — TerritórIO: Edição Brasil
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Pra que serve:
    Aqui ficam os perfis de dificuldade dos bots, tudo num lugar só e
    fácil de mexer. Cada perfil mexe nos parâmetros de IA sem inflar a
    velocidade na mão — o que muda é a qualidade das decisões, não uma
    vantagem numérica de velocidade.

Como usar:
    from src.config.difficulty import DifficultyProfile, DIFFICULTIES  # o tipo do perfil e o dicionário de perfis
    profile = DIFFICULTIES["dificil"]  # pega o perfil pelo nome
    bot = Bot(x, y, skin, difficulty_profile=profile)  # e entrega pro bot na criação

Na prática o jogo só usa o perfil dificil (o maximo).
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import List


@dataclass(frozen=True)
class DifficultyProfile:
    """
    Perfil de dificuldade de um bot. Imutável de propósito.

    O que cada campo quer dizer:
        name                — nome do nível que aparece na tela
        speed_multiplier    — multiplicador em cima de BOT_SPEED_BASE (1.0 = base)
        think_interval      — de quantos em quantos segundos a IA reavalia
                              (quanto menor, mais rápido ela reage)
        hunt_range_factor   — fator em cima de AI_HUNT_RANGE (1.0 = base)
        danger_range_factor — fator em cima de AI_DANGER_RANGE
        max_trail_factor    — fração da trilha máxima antes de voltar
                              (menor = volta mais cedo = mais cauteloso)
        intercept_prob      — chance de tentar interceptação a cada frame
        hunt_prob           — chance de partir pra caça a cada frame
        powerup_max_dist    — até onde vale desviar atrás de power-up (px)
        lookahead_steps     — quantos passos à frente prever na interceptação
        priority_types      — power-ups preferidos, do mais pro menos importante
    """
    name:                str
    speed_multiplier:    float
    think_interval:      float
    hunt_range_factor:   float
    danger_range_factor: float
    max_trail_factor:    float
    intercept_prob:      float
    hunt_prob:           float
    powerup_max_dist:    float
    lookahead_steps:     int
    priority_types:      List[str] = field(default_factory=list)


# ----------------------------------------
# perfis de dificuldade (hoje só tem o dificil)
# ----------------------------------------
DIFFICULTIES: dict[str, DifficultyProfile] = {
    "dificil": DifficultyProfile(
        name                = "Difícil",
        speed_multiplier    = 1.08,
        think_interval      = 0.14,      # pensa ~7× por segundo, então reage rápido
        hunt_range_factor   = 1.20,
        danger_range_factor = 1.15,
        max_trail_factor    = 0.88,      # topa deixar a trilha crescer mais antes de voltar
        intercept_prob      = 0.40,
        hunt_prob           = 0.45,
        powerup_max_dist    = 260.0,
        lookahead_steps     = 4,
        priority_types      = ["SPEED", "BOMB", "SIZE_UP", "SHIELD", "EAGLE"],
    )
}

# perfil que entra quando ninguém especifica outro
DEFAULT_DIFFICULTY = "dificil"


def get_profile(name: str = "dificil") -> DifficultyProfile:
    """Devolve sempre o perfil maximo (dificil) — facil/medio foram removidos."""
    return DIFFICULTIES["dificil"]


_TIERS = ("dificil",)


def promote_tier(name: str, level: int) -> str:
    """Não promove nada: dificuldade fixa no maximo."""
    return "dificil"


def evolve_for_level(profile: DifficultyProfile, level: int) -> DifficultyProfile:
    """
    Deixa o perfil mais afiado conforme a fase sobe. Nível 1 = perfil base.
    A cada fase seguinte o bot decide mais rápido, fica mais agressivo
    e enxerga mais longe, sempre com teto pra os números não explodirem.
    """
    steps = max(0, int(level) - 1)
    if steps == 0:
        return profile
    return DifficultyProfile(
        name=profile.name,
        speed_multiplier=min(1.25, profile.speed_multiplier + 0.02 * steps),
        think_interval=max(0.07, profile.think_interval * (0.92 ** steps)),
        hunt_range_factor=min(1.85, profile.hunt_range_factor + 0.05 * steps),
        danger_range_factor=min(1.70, profile.danger_range_factor + 0.04 * steps),
        max_trail_factor=min(0.95, profile.max_trail_factor + 0.02 * steps),
        intercept_prob=min(0.75, profile.intercept_prob + 0.035 * steps),
        hunt_prob=min(0.80, profile.hunt_prob + 0.035 * steps),
        powerup_max_dist=min(420.0, profile.powerup_max_dist + 18.0 * steps),
        lookahead_steps=min(8, profile.lookahead_steps + steps // 2),
        priority_types=list(profile.priority_types),
    )
