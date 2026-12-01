# PAPERWORLDS — Documentação

**Versão:** 1.3.23 (`VERSION` e `GAME_VERSION`)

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
- Saia da sua área, desenhe uma trilha e volte à sua área (ou feche o loop) para conquistar o interior.
- Cortar a trilha de um inimigo elimina-o e transfere o território dele para quem cortou.
- Jogadores ou bots que estiverem dentro da **área recém-conquistada** no exato instante do fechamento também são eliminados (territórios antigos não causam eliminação).
- Cada participante começa com **4 vidas** (`STARTING_LIVES`). Ao morrer, perde 1 vida e renasce se houver espaço livre.

## Condições de Vitória, Derrota e Progresso

- **Vitória (avança para o próximo nível)**:
  1. Conquistar **≥ 99,5%** da área jogável do estado (`count_owned >= int(arena_cells * 0.995)`), **OU**
  2. Eliminar permanentemente **todos os bots adversários** (`permanent_out == True` para todos os bots).
- **Derrota (Game Over)**:
  1. Perder todas as **4 vidas** (`lives == 0`), **OU**
  2. Não existir espaço livre mínimo (`RESPAWN_CLEAR_RADIUS_CELLS = 4`) para renascer após uma morte, **OU**
  3. Um bot atingir **≥ 99,5%** da área jogável antes do jogador.
- **Acompanhamento de Progresso**:
  - **Barra superior**: porcentagem do território conquistado, quantidade de vivos, eliminações e vidas restantes.
  - **Ranking lateral**: top 6 participantes vivos por porcentagem (com estrela no `#1`) e vidas restantes.
  - **Minimapa**: sempre ativo no canto inferior direito mostrando territórios, itens e posições em tempo real.
  - **Painéis inferiores**: contadores de power-ups coletados (`COLETADOS`) e barras de duração dos efeitos ativos.

## Menus e Fluxo de Telas

- **Menu Principal**: `Jogar`, `Tela Cheia` (`ON`/`OFF`), `Como Jogar` (instruções completas e ícones de power-ups) e `Sair`.
- **Seleção de Personagem**: escolha entre 10 skins com pré-visualização do sprite real.
- **Partida**: contagem regressiva de 3 segundos, pausa com `P` e retorno ao menu com `ESC`.
- **Vitória / Game Over**: exibe resultado, estado, porcentagem e eliminações, com opções `Próximo Nível` (quando vence), `Jogar Novamente` e `Menu Principal` (navegação por setas + `Enter` ou mouse).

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

`World.claim_enclosed_area` pinta o polígono fechado da trilha por flood-fill/scanline e executa auto-fill fiel ao Paper.io (`find_enclosed_territory_holes`) para fechar quaisquer lacunas internas contidas no perímetro conquistado. Toda célula jogável dentro do desenho passa a ser do dono, inclusive retalho de outro personagem.

## Power-ups

| Item | Duração | Efeito |
|------|---------|--------|
| `EXPANSÃO` (`SIZE_UP`) | 4,0 s | Dobra tamanho visual e hitbox de corte/coleta (Player e Bots) |
| `TURBO` (`SPEED`) | 3,0 s | Dobra a velocidade |
| `BOMBA` (`BOMB`) | Instantâneo | Explosão circular de tinta (`r = 90 px`) |
| `ESCUDO` (`SHIELD`) | 3,0 s | Imunidade contra trilhas inimigas (Player e Bots) |
| `VISÃO` (`EAGLE`) | 5,0 s | Zoom afastado do mapa |
| `ÍMÃ` (`MAGNET`) | 5,0 s | Atrai power-ups próximos (`240 px`) e amplia fechamento de trilha (`1,6×`) |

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
| Mapa | 764 × 764 células, 6 px, 4584 px |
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
