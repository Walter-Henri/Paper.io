# 🌍 PAPERWORLDS

[![Version](https://img.shields.io/badge/Version-1.3.23-blue)](CHANGELOG.md)
[![Python](https://img.shields.io/badge/Python-≥3.9-green)](https://www.python.org/)
[![Pygame](https://img.shields.io/badge/Pygame-≥2.5.0-red)](https://www.pygame.org/)
[![License](https://img.shields.io/badge/License-MIT-yellow)](LICENSE)

**PAPERWORLDS** é um jogo de ação e estratégia de captura de território desenvolvido em Python e Pygame. Inspirado em clássicos do gênero, o jogo se destaca por utilizar os contornos geográficos reais dos **estados brasileiros** como arenas. O objetivo é traçar trilhas, fechar polígonos e pintar o mapa, eliminando adversários e sobrevivendo até dominar 100% da área jogável.

---

## 📑 Índice

1. [✨ Destaques do Jogo](#-destaques-do-jogo)
2. [🚀 Como Executar](#-como-executar)
3. [🎮 Como Jogar](#-como-jogar)
4. [🏗️ Arquitetura do Projeto](#️-arquitetura-do-projeto)
5. [📚 Tecnologias e Bibliotecas](#-tecnologias-e-bibliotecas)
6. [📖 Documentação Completa](#-documentação-completa)
7. [🗺️ Diagramas e Detalhes por Módulo](#️-diagramas-e-detalhes-por-módulo)
8. [📜 Histórico Recente (Changelog)](#-histórico-recente-changelog)

---

## ✨ Destaques do Jogo

- 🗺️ **Mapas Geográficos Reais:** 27 arenas baseadas nos contornos dos estados do Brasil, com suavização inteligente de pontas agudas para garantir jogabilidade fluida.
- ⚡ **Performance de 60 FPS:** Loop de jogo com timestep fixo e `tick_busy_loop` para precisão de ±0.5ms, eliminando travamentos (hitches).
- 🧵 **Conquista Assíncrona:** Algoritmo de preenchimento de território (`claim`) em thread daemon separada para áreas grandes, reduzindo o tempo de processamento de 37ms para 4ms.
- 🎨 **Preenchimento por Scanline:** Conquista de polígonos fechados 100% precisa, sem buracos, sem capturar células externas e eliminando qualquer retalho de território inimigo no interior.
- 🤖 **IA Adaptativa:** Bots com perfis de dificuldade que evoluem por nível (fuga, interceptação, caça e expansão).
- 🛡️ **Deslize na Barreira:** Mecânica de *wall-slide* suave a 1.5x de velocidade, seguindo o polígono do estado com histerese, sem oscilações ou "efeito serrote".

---

## 🚀 Como Executar

### Pré-requisitos
- Python 3.9 ou superior
- `pip` (gerenciador de pacotes do Python)

### Instalação
1. Clone este repositório:
```bash
   git clone https://github.com/seu-usuario/paperworlds.git
   cd paperworlds
```
2. Crie e ative um ambiente virtual (recomendado):
```bash
   python -m venv venv
   source venv/bin/activate  # No Windows: venv\Scripts\activate
```
3. Instale as dependências:
```bash
   pip install -r requirements.txt
```
4. Execute o jogo:
```bash
   python main.py
```

---

## 🎮 Como Jogar

### Controles
| Tecla | Ação |
| :--- | :--- |
| **Setas** ou **WASD** | Mover o personagem (permite curvas de 180°) |
| **F11** ou **Alt + Enter** | Alternar modo Tela Cheia (sem reiniciar a partida) |
| **P** | Pausar o jogo |
| **Esc** | Voltar ao menu principal |
| **M** | Mutar/Desmutar o áudio |

### Mecânicas Principais
1. **Conquista:** Saia da sua área segura, desenhe uma trilha e retorne a ela. Ao fechar o polígono, toda a área interna (incluindo território inimigo) será pintada com a sua cor.
2. **Deslize na Barreira:** Ao encostar no contorno do estado, sua velocidade aumenta em 1,5×. O movimento segue suavemente o polígono. Você só se solta da parede se apontar para o interior e houver folga suficiente (`SLIDE_RELEASE_PX`).
3. **Combate:** Cortar a trilha de um inimigo o elimina e transfere todo o seu território para você.
4. **Ressurreição:** Para renascer, é necessário um disco de raio 4 células (`RESPAWN_CLEAR_RADIUS_CELLS`) totalmente livre e jogável. Se não houver espaço, aquele personagem específico recebe **GAME OVER**, mas a partida continua para os demais até que alguém atinja 100%.

---

## 🏗️ Arquitetura do Projeto

O código é modular, seguindo o princípio da responsabilidade única. O loop principal roda no processo principal, com uma única thread extra (`_ClaimTask`) para cálculos pesados de conquista.

```text
src/
├── __init__.py          # Marcador de pacote (vazio)
├── config/              # Constantes, cores, perfis de dificuldade e sprites
├── core/                
│   ├── game.py          # Loop principal, GameSession, spawn de bots e claims assíncronos
│   ├── brazil_maps.py   # Carregamento e suavização dos polígonos dos estados
│   └── log_setup.py     # Configuração de logging
├── entities/            
│   ├── world.py         # Grade de território (ownership grid), física de borda e scanline
│   ├── player.py        # Entidade do jogador e input
│   ├── bot.py           # Lógica de IA e tomada de decisão
│   └── trail.py         # Amostragem, filtragem de zigue-zague e fechamento de trilhas
├── systems/             # Câmera, colisão, áudio, partículas e power-ups
└── ui/                  
    ├── menus.py         # MainMenu, SkinSelect e GameOverScreen
    └── hud.py           # Renderização modular do HUD (minimapa, ranking, badges, notificações)
```
> **Nota:** Os arquivos `__init__.py` nos subdiretórios são intencionalmente vazios, servindo apenas para declarar os namespaces dos pacotes Python.

---

## 📚 Tecnologias e Bibliotecas

| Pacote | Versão Mínima | Função no Projeto |
| :--- | :--- | :--- |
| **pygame** | `2.5.0` | Janela, eventos, desenho (superfícies, fontes), mixer de áudio e controle de FPS. |
| **numpy** | `1.24.0` | **Exclusivamente** para geração de amostras de áudio sintético (`src/systems/audio.py`). Não é usado na física ou no grid. |
| **stdlib** | Python 3.9+ | `threading` (claims assíncronos), `math` (geometria/scanline), `json` (saves), `typing` (anotações), `collections.deque` (flood fill). |

---

## 📖 Documentação Completa

Para detalhes técnicos profundos, consulte os documentos especializados na raiz e na pasta `docs/` do repositório:

| Arquivo | Conteúdo |
| :--- | :--- |
| [DOCUMENTACAO.md](DOCUMENTACAO.md) | Regras detalhadas, controles e tabela de configurações. |
| [CHANGELOG.md](CHANGELOG.md) | Histórico completo de todas as versões e correções de bugs. |
| [docs/ARQUITETURA.md](docs/ARQUITETURA.md) | Fluxo da partida, estados da aplicação e estrutura de dados. |
| [docs/BIBLIOTECAS.md](docs/BIBLIOTECAS.md) | Detalhamento de cada módulo da biblioteca padrão e externa utilizado. |
| [docs/ESQUEMA.md](docs/ESQUEMA.md) | Esquema completo de constantes, classes e funções. |

---

## 🗺️ Diagramas e Detalhes por Módulo

A pasta `docs/diagramas/` contém a documentação técnica atomizada, com diagramas de classes, sequências de execução e dependências divididos por responsabilidade:

| Arquivo | Conteúdo |
| :--- | :--- |
| [docs/diagramas/00-indice.md](docs/diagramas/00-indice.md) | **Índice principal** e ponto de entrada dos diagramas. |
| [docs/diagramas/01-regras-e-interacao.md](docs/diagramas/01-regras-e-interacao.md) | Vitória, derrota, níveis e input. |
| [docs/diagramas/02-bibliotecas.md](docs/diagramas/02-bibliotecas.md) | Detalhamento de pygame, numpy e stdlib. |
| [docs/diagramas/03-main.md](docs/diagramas/03-main.md) | Fluxo de `main.py` e estados da aplicação. |
| [docs/diagramas/04-config.md](docs/diagramas/04-config.md) | Configurações de jogo, dificuldade e sprites. |
| [docs/diagramas/05-core.md](docs/diagramas/05-core.md) | Loop principal, mapas do Brasil e logging. |
| [docs/diagramas/06-entities.md](docs/diagramas/06-entities.md) | `world`, `player`, `bot` e `trail`. |
| [docs/diagramas/07-systems.md](docs/diagramas/07-systems.md) | Colisão, câmera, power-ups, áudio e partículas. |
| [docs/diagramas/08-ui.md](docs/diagramas/08-ui.md) | Menus e HUD. |
| [docs/diagramas/09-dependencias-e-gatilhos.md](docs/diagramas/09-dependencias-e-gatilhos.md) | Grafo de dependências e tabela de gatilhos. |

> 💡 **Dica:** Um site navegável com a árvore completa de diagramas está disponível na pasta `site/` na raiz do projeto (deploy via Vercel).

---

## 📜 Histórico Recente (Changelog)

### **v1.3.17** (2026-11-29)
- **Deslize na Barreira:** Agora segue o contorno real do estado (não a grade em escada). Sem saltos, sem inversão de lado e com liberação apenas quando há folga e direção para o interior.
- **Conquista (Claim):** Preenchimento do polígono fechado por *scanline*. Garante interior completo, sem retalhos inimigos e sem buracos.
- **Documentação:** Reescrita completa do README, arquitetura, bibliotecas, esquema atômico e diagramas na pasta `docs/`.

### **v1.3.16** (2026-11-29)
- **Performance:** Otimização do `claim_polygon` de 37ms para 4ms (8× mais rápido) usando buffers pré-alocados e eliminando re-rasterização.
- **Estabilidade:** Troca para `clock.tick_busy_loop(FPS)` garantindo 60 FPS estáveis com precisão de ±0.5ms.
- **Multithreading:** Implementação de `_ClaimTask` em thread daemon para claims grandes, sem race conditions.
- **Correção Visual:** Filtro de deflexão em `trail.py` eliminou o "efeito serrote" nas trilhas próximas às bordas.

---

## 📄 Licença

Este projeto está licenciado sob a **MIT License**. Sinta-se livre para estudar, modificar e contribuir com o desenvolvimento.

> Desenvolvido com ❤️ e Python.
