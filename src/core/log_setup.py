"""
Configuração de log (log_setup.py) — TerritórIO: Edição Brasil
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Pra que serve:
    Configurar o logging nativo do Python pro projeto inteiro.
    Aqui se define nível, formato e pra onde vai (console + arquivo opcional).
    Chama uma vez só, e antes de importar qualquer módulo do jogo
    que use logging.

Como usar:
    from src.core.log_setup import configure_logging  # importa a função de configuração
    configure_logging(debug=False)   # rodando pra valer (produção)
    configure_logging(debug=True)    # mexendo no código — verbose

Não tem lógica de jogo aqui, nem dependência de Pygame.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent.parent


def configure_logging(debug: bool = False,
                      log_file: str | None = None) -> None:
    """
    Liga o logging global do projeto.

    O que entra:
        debug    — True sobe o nível pra DEBUG (verbose); False fica em INFO
        log_file — caminho de um arquivo de log extra (opcional)

    A saída sai assim:
        [LEVEL] modulo: mensagem
    """
    level  = logging.DEBUG if debug else logging.INFO
    fmt    = "[%(levelname)s] %(name)s: %(message)s"
    handlers: list[logging.Handler] = [
        logging.StreamHandler(sys.stdout)
    ]

    if log_file:
        path = _ROOT / log_file
        path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(path, encoding="utf-8")
        file_handler.setFormatter(logging.Formatter(fmt))
        handlers.append(file_handler)

    logging.basicConfig(level=level, format=fmt, handlers=handlers, force=True)

    # cala a boca dos módulos externos (só ruído)
    logging.getLogger("pygame").setLevel(logging.WARNING)
