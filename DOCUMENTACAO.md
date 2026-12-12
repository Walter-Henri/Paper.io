# PAPERWORLDS — Documentação

**Versão:** 1.5.0 (`VERSION` e `GAME_VERSION`)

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
- Passar sobre o **próprio rastro não mata** (regra do Paper.io) — jogador, humano remoto ou bot só morre quando outro corta seu rastro.
- Jogadores ou bots que estiverem dentro da **área recém-conquistada** no exato instante do fechamento também são eliminados (territórios antigos não causam eliminação).
- Cada participante começa com **4 vidas** (`STARTING_LIVES`). Ao morrer, perde 1 vida e renasce se houver espaço livre.

## Condições de Vitória, Derrota e Progresso

- **Vitória (avança para o próximo nível)**:
  1. Conquistar **≥ 99,5%** da área jogável do estado (`count_owned >= int(arena_cells * 0.995)`), **OU**
  2. Eliminar permanentemente **todos os adversários** (`permanent_out == True` para todos) — no solo, os 8 bots; na LAN, os demais jogadores e bots (último sobrevivente).
- **Derrota (Game Over)**:
  1. Perder todas as **4 vidas** (`lives == 0`), **OU**
  2. Não existir espaço livre mínimo (`RESPAWN_CLEAR_RADIUS_CELLS = 4`) para renascer após uma morte, **OU**
  3. Um bot atingir **≥ 99,5%** da área jogável antes do jogador.
- **Acompanhamento de Progresso**:
  - **Barra superior**: porcentagem do território conquistado, quantidade de vivos, eliminações e vidas restantes.
  - **Ranking lateral**: top 6 participantes vivos por porcentagem (com estrela no `#1`) e vidas restantes.
  - **Minimapa**: sempre ativo no canto inferior direito mostrando territórios, itens e posições em tempo real.
  - **Painéis inferiores**: contadores de power-ups coletados (`COLETADOS`) e barras de duração dos efeitos ativos.

## Multijogador (LAN)

Até **8 jogadores simultâneos** em rede local, todos contra todos (FFA, sem times).

- **Entrar:** Menu Principal → `Multijogador (LAN)` → `Criar Sala (Anfitrião)` (host) ou `Entrar em Sala (Cliente)` (cliente, pelo IP do host).
- **Entre 2 computadores:** o host cria a sala e o lobby mostra `Seu IP Local` e a porta (`50555`); no outro PC, o cliente entra em `Entrar em Sala (Cliente)`, digita esse IP no campo `Endereço IP do Anfitrião` e clica em `Conectar`. O host inicia em `Iniciar Partida`.
- **Teste entre computadores diferentes:** o modo LAN/Wi-Fi foi testado com computadores diferentes na mesma rede e funcionou perfeitamente (host cria a sala, cliente entra pelo IP do anfitrião, porta `50555`).
- **Na mesma máquina:** abrir o jogo duas vezes no mesmo PC (ex.: `python main.py` em dois terminais; não há trava de instância única). Na primeira janela, criar a sala como anfitrião e deixar o lobby aberto; na segunda, `Entrar em Sala (Cliente)` com outro nickname e outra cor, manter o IP `127.0.0.1` (já vem preenchido) e clicar em `Conectar`; depois o host clica em `Iniciar Partida`. Limitação: só a janela em foco recebe o teclado, então os dois não controlam ao mesmo tempo no mesmo teclado — serve para teste/captura; para jogar, um PC por jogador.
- **Formatos:** `1 vs 1` (2 slots), `2 vs 2` (4 slots) e `4 vs 4` (8 slots). O host escolhe o formato no lobby (botão ou tecla `F`) e se a sala usa bots (botão ou tecla `B`: `Com Bots` / `Só PvP`). Slots vazios são preenchidos por bots quando ativos; no modo Só PvP são necessários pelo menos 2 humanos.
- **Seleção de cores:** cada jogador escolhe uma cor exclusiva no lobby (fileira com as 10 cores dos personagens, clique ou teclas `1–0`); a cor ocupada fica indisponível para os demais, trocar libera a anterior e sair da sala libera a cor. O **host valida** todas as escolhas (primeiro pedido vence); o cliente só aplica a cor quando o `lobby_state` confirmar. Na partida, cada entidade usa a cor escolhida; bots nunca usam cor de humano. A skin Personalizada não participa do lobby LAN.
- **Mesmas regras do solo:** próprio rastro não mata; cortar a trilha alheia elimina o dono; vitória por ≥ 99,5% do mapa ou último sobrevivente; 4 vidas por entidade; coletáveis funcionam para humanos remotos.
- **Desconexão:** quem cai é eliminado de verdade — o território volta a ser neutro e a partida continua. Sem resposta do host por 5 s, o cliente encerra por desconexão.
- **Revanche:** `Jogar Novamente` volta ao lobby com a mesma sala, sem fechar os sockets.

## Campanha solo e temas

- **Campanha:** 27 níveis em ordem crescente de área geográfica real dos estados (1 Distrito Federal → 27 Amazonas). A campanha começa no nível 1; vencer mostra a tela de vitória com `Próximo Nível`; vencer o nível 27 encerra a campanha.
- **Temas de interface:** Configurações → `Configurações de Interface`: `Tema Padrão` (padrão inicial, sem sprites de fundo), `Arte - mapa do Brasil em papel, arte única` (com `bg.menu`, JPG estático), `Arte (GIF) - mapa do Brasil em papel, arte única` (a mesma arte em GIF animado, `bg.menu_gif`, 49 frames) ou `Tema Natalino` (backgrounds natalinos no menu, seleção de skin, vitória e game over, com neve caindo e paleta natalina). A escolha é salva em `save.json` (`interface_theme`) e persiste entre telas e partidas. O botão Background, a partir do Natalino, volta para Padrão.

## Menus e Fluxo de Telas

- **Menu Principal**: `Jogar`, `Multijogador (LAN)`, `Tela Cheia` (`ON`/`OFF`), `Configurações`, `Como Jogar` (instruções completas e ícones de power-ups) e `Sair`.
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
| Bots (solo) | 8 |
| Multiplayer LAN | até 8 jogadores simultâneos; formatos 1v1 (2), 2v2 (4), 4v4 (8), FFA |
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
