"""
theme_manager.py — quem cuida do tema de interface do PaperWorlds
===================================================================
São três temas de interface, sem time e sem depender de sprite:
  · "padrao"  — Tema Padrão (o que abre de cara): visual limpo, SEM
    sprite de background (o menu usa o fundo procedural _bg_surf).
  · "atual"   — Arte - mapa do Brasil em papel, arte única: a imagem
    parada (bg.menu) nos lugares onde o código já usava ela.
  · "arte_gif" — Arte (GIF) - mapa do Brasil em papel, arte única: a
    mesma arte, só que em GIF animado (bg.menu_gif).
  · "natalino" — Tema Natalino: backgrounds de Natal (bg.menu_natal,
    bg.select, bg.victory, bg.gameover) + neve caindo (draw_snow).

O `show_bg` sai do tema (True em "atual", "arte_gif" e
"natalino") — antes o código tratava ele como flag solta, com padrão
True, e aí o jogo abria sempre com sprite. Valor salvo que a gente
não conhece cai em "padrao".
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
# Save antigo: na época, "theme" guardava "padrao".
_LEGACY_ALIASES = {"default": "padrao", "current": "atual", "atual": "atual", "padrao": "padrao", "natalino": "natalino", "arte_gif": "arte_gif", "gif": "arte_gif"}


def normalize_interface_theme(value: object) -> str:
    """Pega qualquer valor salvo/de fora e devolve um tema que existe."""
    key = _LEGACY_ALIASES.get(str(value or "").strip().lower(), "")
    return key if key in INTERFACE_THEMES else THEME_DEFAULT


class ThemeManager:
    """Guarda o tema de interface e avisa quem estiver ouvindo (Observer)."""

    def __init__(self) -> None:
        self._theme: str = THEME_DEFAULT
        self.show_bg: bool = False  # padrao quer dizer sem sprite de background
        self._observers: List[Callable[[str], None]] = []

    def set_interface_theme(self, theme: object) -> str:
        """Troca o tema (com fallback seguro) e avisa os observadores."""
        self._theme = normalize_interface_theme(theme)
        self.show_bg = self._theme in ("atual", "arte_gif", "natalino")
        for cb in list(self._observers):
            cb(self._theme)
        return self._theme

    def toggle_bg(self) -> bool:
        """Compat: liga/desliga o background e devolve o show_bg.
        Se estava num tema com bg, volta pra "padrao"; se estava em
        "padrao", vai pra "atual"."""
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
        """Compat (main.py antigo): aplica o tema que foi passado, sem ignorar.
        Antes ele ignorava o argumento e fixava 'padrao' sempre."""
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
