"""
theme_manager.py — Gerenciador de Temas (Padrão vs. Natalino)
--------------------------------------------------------------
Implementa o padrão Observer para notificar UI, menus e renderização
sempre que o tema ativo é alterado, mantendo desacoplamento total.
"""

from __future__ import annotations
from typing import Callable, Dict, List

THEME_DEFAULT = "padrao"
THEME_CHRISTMAS = "natalino"
VALID_THEMES = (THEME_DEFAULT, THEME_CHRISTMAS)


class ThemeManager:
    """Gerencia o tema ativo, paletas e notificações (Observer)."""

    def __init__(self) -> None:
        self._theme: str = THEME_DEFAULT
        self._observers: List[Callable[[str], None]] = []

    @property
    def current(self) -> str:
        return self._theme

    def is_christmas(self) -> bool:
        return self._theme == THEME_CHRISTMAS

    def subscribe(self, callback: Callable[[str], None]) -> None:
        if callback not in self._observers:
            self._observers.append(callback)

    def set_theme(self, theme: str) -> None:
        if theme not in VALID_THEMES:
            theme = THEME_DEFAULT
        if theme == self._theme:
            return
        self._theme = theme
        for cb in list(self._observers):
            cb(self._theme)

    def toggle(self) -> str:
        nxt = THEME_DEFAULT if self.is_christmas() else THEME_CHRISTMAS
        self.set_theme(nxt)
        return nxt

    def label(self) -> str:
        return "Natalino" if self.is_christmas() else "Padrão"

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
            "panel_bg": (18, 24, 40, 242),
            "panel_border": (75, 135, 215),
            "accent": (56, 189, 248),
            "btn_bg": (42, 74, 132),
            "btn_border": (92, 148, 232),
            "snow": (220, 230, 245),
        }


theme_manager = ThemeManager()
