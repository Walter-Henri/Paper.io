"""
theme_manager.py — Gerenciador de Tema do PaperWorlds
-----------------------------------------------------
Fornece a paleta oficial azul-marinho, creme e dourado do PaperWorlds.
"""

from __future__ import annotations
from typing import Callable, Dict, List

THEME_DEFAULT = "padrao"


class ThemeManager:
    """Gerencia o tema oficial do PaperWorlds e notificações (Observer)."""

    def __init__(self) -> None:
        self._theme: str = THEME_DEFAULT
        self.show_bg: bool = True
        self._observers: List[Callable[[str], None]] = []

    def toggle_bg(self) -> bool:
        self.show_bg = not self.show_bg
        return self.show_bg

    @property
    def current(self) -> str:
        return self._theme

    def is_christmas(self) -> bool:
        return False

    def subscribe(self, callback: Callable[[str], None]) -> None:
        if callback not in self._observers:
            self._observers.append(callback)

    def set_theme(self, theme: str) -> None:
        self._theme = THEME_DEFAULT
        for cb in list(self._observers):
            cb(self._theme)

    def label(self) -> str:
        return "PaperWorlds"

    def get_palette(self) -> Dict[str, tuple]:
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
