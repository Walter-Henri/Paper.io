"""
theme_manager.py — Gerenciador de Tema de Interface do PaperWorlds
-------------------------------------------------------------------
Três temas de interface, sem times nem dependência de sprites:
  · "padrao"  — Tema Padrão (padrão inicial): renderização limpa, SEM
    sprites de background (o menu usa o fundo procedural _bg_surf).
  · "atual"   — Arte - mapa do Brasil em papel, arte única: imagem
    estática (bg.menu) onde o código já a usava.
  · "arte_gif" — Arte (GIF) - mapa do Brasil em papel, arte única: a
    mesma arte em GIF animado (bg.menu_gif).
  · "natalino" — Tema Natalino: backgrounds natalinos (bg.menu_natal,
    bg.select, bg.victory, bg.gameover) + neve caindo (draw_snow).

`show_bg` é derivado do tema (True em "atual", "arte_gif" e
"natalino") — o código antigo o tratava como flag solta e o padrão
era True, então o jogo abria sempre com sprite. Qualquer valor salvo
desconhecido cai em "padrao".
"""

from __future__ import annotations
from typing import Callable, Dict, List

THEME_DEFAULT = "padrao"
THEME_CHRISTMAS = "natalino"
INTERFACE_THEMES: Dict[str, str] = {
    "padrao": "Tema Padrão",
    "atual": "Arte - mapa do Brasil em papel, arte única",
    "arte_gif": "Arte (GIF) - mapa do Brasil em papel, arte única",
    "natalino": "Tema Natalino",
}
# Compatibilidade com saves antigos: "theme" guardava "padrao".
_LEGACY_ALIASES = {"default": "padrao", "current": "atual", "atual": "atual", "padrao": "padrao", "natalino": "natalino", "arte_gif": "arte_gif", "gif": "arte_gif"}


def normalize_interface_theme(value: object) -> str:
    """Normaliza qualquer valor salvo/externo para um tema válido."""
    key = _LEGACY_ALIASES.get(str(value or "").strip().lower(), "")
    return key if key in INTERFACE_THEMES else THEME_DEFAULT


class ThemeManager:
    """Gerencia o tema de interface e notificações (Observer)."""

    def __init__(self) -> None:
        self._theme: str = THEME_DEFAULT
        self.show_bg: bool = False  # padrao = sem sprites de background
        self._observers: List[Callable[[str], None]] = []

    def set_interface_theme(self, theme: object) -> str:
        """Aplica o tema (com fallback seguro) e notifica observadores."""
        self._theme = normalize_interface_theme(theme)
        self.show_bg = self._theme in ("atual", "arte_gif", "natalino")
        for cb in list(self._observers):
            cb(self._theme)
        return self._theme

    def toggle_bg(self) -> bool:
        """Compat: alterna background ligado/desligado; retorna show_bg.
        De tema com bg ligado volta para "padrao"; de "padrao" vai
        para "atual"."""
        self.set_interface_theme("atual" if not self.show_bg else "padrao")
        return self.show_bg

    @property
    def interface_theme(self) -> str:
        return self._theme

    @property
    def current(self) -> str:
        return self._theme

    def is_christmas(self) -> bool:
        return self._theme == THEME_CHRISTMAS

    def subscribe(self, callback: Callable[[str], None]) -> None:
        if callback not in self._observers:
            self._observers.append(callback)

    def set_theme(self, theme: str) -> None:
        """Compat (main.py antigo): aplica o tema dado, sem ignorá-lo.
        Antes: ignorava o argumento e fixava 'padrao' sempre."""
        self.set_interface_theme(theme)

    def label(self) -> str:
        return INTERFACE_THEMES.get(self._theme, INTERFACE_THEMES[THEME_DEFAULT])

    def get_palette(self) -> Dict[str, tuple]:
        if self.is_christmas():
            return {
                "panel_bg": (18, 30, 26, 242),
                "panel_border": (215, 65, 75),
                "accent": (245, 200, 75),
                "btn_bg": (28, 95, 62),
                "btn_border": (225, 80, 90),
                "snow": (240, 248, 255),
            }
        return {
            "panel_bg": (14, 32, 68, 244),
            "panel_border": (245, 200, 75),
            "accent": (245, 200, 75),
            "btn_bg": (247, 238, 214),
            "btn_border": (11, 31, 68),
            "cream": (247, 238, 214),
            "navy": (11, 31, 68),
        }


theme_manager = ThemeManager()
