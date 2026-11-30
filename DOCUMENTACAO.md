# PAPERWORLDS — Documentação

**Versão:** 1.3.17 (`VERSION` e `GAME_VERSION`)

Índice: [README.md](README.md) · [CHANGELOG.md](CHANGELOG.md) · [docs/ARQUITETURA.md](docs/ARQUITETURA.md) · [docs/BIBLIOTECAS.md](docs/BIBLIOTECAS.md) · [docs/ESQUEMA.md](docs/ESQUEMA.md) · [docs/DIAGRAMAS.md](docs/DIAGRAMAS.md)

## Visão geral

PAPERWORLDS é um jogo de captura de território em Python e Pygame. O jogador e os bots traçam trilhas, fecham áreas e pintam o mapa. Os mapas seguem o contorno dos estados brasileiros.

## Requisitos

- Python >= 3.9
- pygame >= 2.5
- numpy >= 1.24 (tons sintéticos do áudio)

```bash
pip install -r requirements.txt
python main.py
```

## Como jogar

- Setas ou WASD. Pode virar 180 graus e voltar pelo mesmo caminho.
- Saia da sua área, desenhe uma trilha e volte para conquistar o interior.
- Cortar a trilha de um inimigo elimina e transfere o território dele.
- A partida termina quando alguém pinta 100% da área jogável.
- Quem não encontra espaço livre para renascer recebe GAME OVER sozinho. Os demais continuam.

## Controles

| Tecla | Ação |
|-------|------|
| Setas / WASD | Mover |
| F11 ou Alt+Enter | Tela cheia |
| Menu "Tela Cheia" | Mesma troca, sem reiniciar |
| P | Pausar |
| Esc | Voltar ao menu |
| M | Mute |

No início de cada nível, depois da escolha do personagem, há uma contagem de 3 segundos. A versão aparece na tela inicial.

## Deslize na barreira

Enquanto o personagem encosta no contorno do mapa:

- A velocidade fica em 1,5× (`WALL_SLIDE_SPEED_MULT`).
- O movimento segue o polígono do estado, alguns pixels para dentro.
- O lado do deslize fica travado.
- Só sai da parede se a direção apontar para o interior e houver folga.

## Conquista

`World.claim_enclosed_area` pinta o polígono fechado da trilha por scanline. Toda célula jogável dentro do desenho passa a ser do dono, inclusive retalho de outro personagem.

## Ressurreição

| Constante | Valor | Significado |
|-----------|-------|-------------|
| `RESPAWN_CLEAR_RADIUS_CELLS` | 4 | Disco mínimo de células livres e jogáveis |
| `RESPAWN_SEED_RADIUS_CELLS` | 4 | Território inicial depois do respawn |

Sem esse disco, o jogador vai para a tela de GAME OVER e o bot fica `permanent_out`.

## Configuração

| Item | Valor |
|------|-------|
| FPS | 60, passo fixo (`TARGET_DT` em `main.py`) |
| Janela | 1280 × 720 |
| Mapa | 882 × 882 células, 6 px, 5292 px |
| Bots | 8 |
| Velocidade do jogador | 155 |
| Velocidade base do bot | 125 |
| Deslize na parede | 1,5× |

O progresso fica em `territorio_save.json` (recorde, skin e nível).

## Diagramas e site

- Markdown repartido: [`docs/diagramas/`](docs/diagramas/)
- Índice: [`docs/DIAGRAMAS.md`](docs/DIAGRAMAS.md)
- Site em árvore (Mermaid no navegador, deploy Vercel): pasta [`site/`](site/)

```bash
cd site && npx --yes serve public -p 3000
```
