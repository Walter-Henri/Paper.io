# Pra que serve este arquivo:
# Carrega as fontes do jogo e deixa elas prontas pra uso.
# É aqui que fica o acesso às fontes Future (CC0), num lugar só.
# Nada de regra de jogo aqui, nem sprite (isso é com o sprite_manager) ou som (audio.py).

from __future__ import annotations
import logging
import os
import pygame
from typing import Dict

logger = logging.getLogger(__name__)

_ROOT      = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
_FONTS_DIR = os.path.join(_ROOT, "assets", "fonts")


class Assets:
    def __init__(self):
        self.fonts: Dict[str, pygame.font.Font] = {}
        self._load_fonts()

    def _load_fonts(self) -> None:
        specs = [
            ("title",    "Future.ttf",        56),
            ("title_sm", "Future.ttf",        36),
            ("medium",   "Future Narrow.ttf", 24),
            ("body",     "Future Narrow.ttf", 28),
            ("small",    "Future Narrow.ttf", 18),
            ("tag",      "Future Narrow.ttf", 15),
            ("tiny",     "Future Narrow.ttf", 14),
        ]
        for name, filename, size in specs:
            path = os.path.join(_FONTS_DIR, filename)
            try:
                if os.path.isfile(path):
                    self.fonts[name] = pygame.font.Font(path, size)
                else:
                    logger.warning("Assets: fonte não encontrada: %s", path)
                    self.fonts[name] = pygame.font.SysFont(
                        "Arial", size, bold=name.startswith("title"))
            except (pygame.error, OSError) as exc:
                logger.warning("Assets: erro ao carregar fonte %s — %s", path, exc)
                self.fonts[name] = pygame.font.SysFont("Arial", size)

    def font(self, name: str) -> pygame.font.Font:
        return (self.fonts.get(name)
                or self.fonts.get("body")
                or pygame.font.SysFont("Arial", 24))
