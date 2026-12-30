# PAPERWORLDS

[![Version](https://img.shields.io/badge/Version-1.9.2-blue)](CHANGELOG.md)
[![Python](https://img.shields.io/badge/Python-≥3.9-green)](https://www.python.org/)
[![Pygame](https://img.shields.io/badge/Pygame-≥2.5.0-red)](https://www.pygame.org/)
[![Tests](https://img.shields.io/badge/Tests-336%20passed-brightgreen)](tests/)

**PAPERWORLDS** é um jogo de ação e estratégia de captura de território desenvolvido em Python e Pygame. Inspirado em clássicos do gênero, o jogo se destaca por utilizar os contornos geográficos reais dos **27 estados brasileiros** como arenas. O objetivo é traçar trilhas, fechar polígonos e pintar o mapa, eliminando adversários e sobrevivendo até dominar a área jogável.

![Gameplay no Distrito Federal — jogador (azul) expandindo território contra 8 bots](docs/images/gameplay.png)

> 📊 **Acompanhe o progresso e atualizações do projeto:** https://status-weld-phi.vercel.app/

> 🗺️ **Arquitetura interativa do projeto:** https://arvore-paper.vercel.app/

> **Projeto em evolução:** sempre que tiver um tempinho livre, estarei fazendo alguma melhoria no jogo — corrigindo bugs, ajustando detalhes e adicionando recursos que não deram para entrar dentro dos prazos. Reportes de bugs, dicas de melhorias, ideias de novos recursos e críticas são muito bem-vindos: é só abrir uma issue aqui no GitHub. — Walter Henrique \<whsv>

## Equipe — Grupo 9 (CIn/UFPE)

**PaperWorld** é o projeto do **Grupo 9** do Centro de Informática da UFPE (CIn/UFPE). A divisão de trabalho está na seção [5. Divisão de trabalho dentro do grupo (quem fez o quê)](#5-divisão-de-trabalho-dentro-do-grupo-quem-fez-o-quê).

| Nome | Login |
| :--- | :--- |
| Walter Henrique da Silva Vasconcelos | `<whsv>` |
| Roberta Lemos de Freitas | `<rlf6>` |
| Landson Ferrer de Albuquerque | `<lfa2>` |
| Gabriel Rocha Oliveira | `<gro2>` |
| Pedro Leandro de Souza Brito | `<plsb>` |


---

## Índice

1. [Destaques do Jogo](#destaques-do-jogo)
2. [Como Executar](#como-executar)
3. [Como Jogar](#como-jogar)
4. [Telas do Jogo](#telas-do-jogo)
5. [Itens Coletáveis](#itens-coletáveis)
6. [As 27 Fases](#as-27-fases)
7. [Multiplayer (LAN)](#multiplayer-lan)
8. [Arquitetura do Projeto](#arquitetura-do-projeto)
9. [Tecnologias e Bibliotecas](#tecnologias-e-bibliotecas)
10. [Documentação Completa](#documentação-completa)
11. [Diagramas e Detalhes por Módulo](#diagramas-e-detalhes-por-módulo)
12. [Histórico Recente (Changelog)](#histórico-recente-changelog)
13. [Equipe — Grupo 9 (CIn/UFPE)](#equipe--grupo-9-cinufpe)
14. [5. Divisão de trabalho dentro do grupo (quem fez o quê)](#5-divisão-de-trabalho-dentro-do-grupo-quem-fez-o-quê)
15. [6. Conceitos da disciplina aplicados no projeto](#6-conceitos-da-disciplina-aplicados-no-projeto)
16. [7. Desafios, erros enfrentados e lições aprendidas](#7-desafios-erros-enfrentados-e-lições-aprendidas)

---

## Destaques do Jogo

- 🗺️ **Mapas Geográficos Reais:** 27 arenas baseadas nos contornos dos estados do Brasil, com suavização inteligente de pontas agudas para garantir jogabilidade fluida.
- ⚡ **Loop com Timestep Fixo:** `clock.tick(FPS)` libera o scheduler do SO entre frames; acumulador `_sim_acc` garante simulação a passos fixos de 1/60 s sem hitch visual, com baixo uso de CPU.
- 🧵 **Conquista Assíncrona:** Trilhas com ≥ 60 pontos disparam `_ClaimTask` em thread daemon, eliminando hitches. Trilhas menores são processadas sincronamente (< 5 ms). Thread anterior é sempre finalizada antes de qualquer leitura de grid.
- 🎨 **Preenchimento Fiel ao Paper.io:** Módulo `territory_fill.py` combina *flood exterior* (parede = trilha + território próprio + área não-jogável) com *scanline* de reforço e fechamento de buracos internos em até 4 passagens. Zero retalhos inimigos no interior.
- 🖥️ **Renderização via `surfarray`:** Overlay do mundo e Eagle View renderizados com `pygame.surfarray.blit_array` sobre paleta NumPy pré-calculada, atualizando apenas o `dirty_bbox` modificado pelo claim. Ganho de **3,0×** no tempo total de frame.
- 🤖 **IA Progressiva:** Todos os bots usam o perfil máximo (`dificil`) com `evolve_for_level()`: a cada nível a IA reage mais rápido, caça mais longe e aceita trilhas mais longas — sem bônus artificial de velocidade.
- 🛡️ **Deslize na Barreira:** Mecânica de *wall-slide* suave a 1,5× de velocidade, seguindo o polígono vetorial do estado via `_outline_segs` pré-computados, com histerese (`SLIDE_RELEASE_PX = 10 px`) para eliminar o efeito serrote.
- ❤️ **Sistema de Vidas:** Cada entidade começa com 4 vidas (`STARTING_LIVES`). Mortes consomem uma vida; chegar a 0 resulta em eliminação permanente (`permanent_out`).
- 🧲 **7 Power-ups:** `EXPANSÃO`, `TURBO`, `BOMBA`, `ESCUDO`, `VISÃO`, **`ÍMÃ`** e o raro **`RETORNO`** (guardado e ativado com **Espaço** para voltar à borda do território fechando a conquista) — veja a tabela completa com efeitos e durações em [Itens Coletáveis](#itens-coletáveis).
- 👑 **Recompensa pelo líder:** quem lidera o ranking com vantagem clara ganha uma coroa sobre a cabeça; quem eliminar o líder recebe um coletável aleatório na hora e recupera 1 vida se estiver faltando.
- 🌐 **Multiplayer (LAN):** até **8 jogadores simultâneos** em rede local, formatos **1v1 (2), 2v2 (4) e 4v4 (8)**, todos contra todos (FFA, sem times), com host autoritativo e sincronização da grade de território em tempo real.
- 🗺️ **Campanha solo em 27 níveis:** mapas dos estados em ordem crescente de área geográfica real (1 Distrito Federal → 27 Amazonas), com tela de vitória e "Próximo Nível".
- 🎨 **Temas de Interface:** Tema Padrão (padrão inicial, sem sprites de fundo), Arte (mapa do Brasil em papel) e Arte (GIF) (a mesma arte animada), em Configurações → Configurações de Interface.
- ✨ **Efeitos na GPU (opcional):** com a placa de vídeo ligada em Configurações, partículas com brilho, combos com onda de choque que distorce a tela, teletransporte com feixe de luz, bloom e vinheta — visual aprimorado sem mudar a jogabilidade. Desligado por padrão; sem GPU compatível, o jogo roda exatamente igual.

---

## Como Executar

### Pré-requisitos
- Python 3.9 ou superior (faixa compatível com as dependências: 3.9 a 3.13)
- `pip` (gerenciador de pacotes do Python)

> Sem Python instalado? Os scripts de inicialização (`iniciar.bat` / `iniciar.sh`) verificam e instalam um Python compatível automaticamente — veja [Execução rápida com os scripts de inicialização](#execução-rápida-com-os-scripts-de-inicialização).

### Instalação
1. Clone este repositório:
```bash
   git clone https://github.com/Walter-Henri/Paper.io.git
   cd Paper.io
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
   python main.py          # modo normal
   python main.py --debug  # ativa logging detalhado
```

### Execução rápida com os scripts de inicialização
Em vez dos passos manuais acima, basta rodar o script da sua plataforma na raiz do projeto — `iniciar.bat` no Windows ou `./iniciar.sh` no Linux/macOS. Os dois fazem tudo sozinhos: verificam se há um Python compatível (3.9 a 3.13), verificam se há atualização do jogo no GitHub, criam/reutilizam o ambiente virtual `.venv/`, instalam as dependências e iniciam o jogo.

Se nenhum Python compatível for encontrado, o script instala um automaticamente (versão alvo: **Python 3.12**), sempre a partir de fontes oficiais:

- **Windows (`iniciar.bat`):** instala via `winget` (`Python.Python.3.12`) ou, se o winget não estiver disponível, baixa o instalador oficial de [python.org](https://www.python.org/downloads/) e instala só para o seu usuário, sem precisar de administrador.
- **Linux (`iniciar.sh`):** instala pelo gerenciador de pacotes do sistema (`apt`, `dnf` ou `pacman`) — a versão exata é a oferecida pela sua distribuição, dentro da faixa compatível. Como isso exige permissão de administrador, o script avisa antes que a **senha `sudo` será solicitada**. Se você tiver receio de informar a senha, inspecione o código-fonte deste repositório — em especial o próprio `iniciar.sh` — para verificar que não há nada prejudicial: ele só instala o Python e as dependências do jogo.
- **macOS (`iniciar.sh`):** instala via Homebrew (`python@3.12`), sem pedir senha `sudo`.

Se a instalação automática falhar, o script mostra uma mensagem de erro clara e encerra sem iniciar o jogo; nesse caso, instale um Python compatível manualmente e rode o script de novo.

**Atualização automática do jogo:** a cada execução, os dois scripts comparam a versão local (arquivo `VERSION`) com a versão publicada no GitHub e, se houver versão nova — ou alteração no repositório, quando o jogo foi clonado com Git — atualizam o jogo automaticamente antes de iniciar, reiniciando o script uma única vez já na versão nova. A atualização **nunca apaga o progresso do jogador**: a pasta `progresso/` (recorde, nível atual e skin personalizada), o `territorio_save.json`, a skin personalizada e o ambiente `.venv/` são preservados. Em instalações clonadas com Git, a atualização é um `git pull` apenas fast-forward (sem merge e sem sobrescrever alterações locais; se não for possível, o script avisa e segue com a versão local); nas demais, o script baixa o zip do repositório e copia os arquivos por cima. Sem internet ou com o GitHub inacessível, o script avisa e inicia a versão local normalmente — a verificação de atualização nunca impede de jogar.

### Testes
```bash
   pip install pytest
   python -m pytest tests/ -v   # 272 testes passando
   python tests/run_tests.py    # runner sem dependência de pytest
```

---

## Como Jogar

### Controles
| Tecla | Ação |
| :--- | :--- |
| **Setas** ou **WASD** | Mover o personagem (permite curvas de 180°) |
| **F11** ou **Alt + Enter** | Alternar modo Tela Cheia (sem reiniciar a partida) |
| **P** | Pausar o jogo |
| **Espaço** | Ativar o **Retorno** guardado (volta à borda do território fechando a conquista) |
| **Esc** | Voltar ao menu principal |
| **M** | Mutar/Desmutar o áudio |

### Mecânicas Principais

1. **Conquista:** Saia da sua área segura, desenhe uma trilha e retorne a ela. Ao fechar o polígono, toda a área interna (incluindo território inimigo capturado e quaisquer lacunas internas) será pintada com a sua cor.

2. **Sistema de Vidas:** Cada personagem começa com **4 vidas** (exibidas no HUD como corações ❤). Cada morte consome uma vida. Sem vidas restantes, o personagem é eliminado permanentemente (`permanent_out`).

3. **Ressurreição:** Para renascer, é necessário um disco de raio 4 células (`RESPAWN_CLEAR_RADIUS_CELLS`) totalmente livre e jogável. Se não houver espaço, aquele personagem específico recebe **Game Over**, mas a partida continua para os demais.

4. **Deslize na Barreira:** Ao encostar no contorno do estado, a velocidade aumenta em 1,5×. O movimento segue suavemente o polígono vetorial do estado. O personagem só se solta da parede quando aponta para o interior e há folga suficiente (`SLIDE_RELEASE_PX = 10 px`).

5. **Combate:** Cortar a trilha de um inimigo o elimina (consome uma das suas vidas) e transfere todo o seu território para você. Passar sobre o **próprio rastro não mata** (regra do Paper.io) — só morre quem tem o rastro cortado por outro jogador ou bot.

6. **Power-ups:** 7 tipos de itens espalhados pelo mapa, com efeitos e durações em [Itens Coletáveis](#itens-coletáveis). O **Retorno** é raro, fica guardado ao coletar (1 por vez) e é ativado com **Espaço** fora do território: a cabeça volta ao ponto de saída do rastro e o loop fecha como conquista normal. Dentro do território ele não é consumido, e morte já decidida no tick não é salva pelo teleporte. Ao guardar o item, um pop-up rápido no HUD ensina o consumo ("Retorno guardado! Aperte Espaço fora do território para voltar fechando o rastro."); apertar Espaço em casa mostra o aviso "Saia do território para usar o Retorno", sem consumir.

7. **Recompensa pelo líder:** após 10 s de partida, quem tiver pelo menos 300 células e 25% a mais de território que o segundo lugar ganha uma **coroa** sobre a cabeça (empate ou vantagem pequena: ninguém é coroado). Quem eliminar o líder recebe **um coletável aleatório** na hora e **+1 vida** se estiver com vidas faltando (teto de 4). Bots tratam o líder como alvo preferencial.

### Condições de Vitória

A partida termina de duas formas:
- **Território:** Qualquer entidade (jogador ou bot) conquista ≥ **99,5%** das células jogáveis da arena.
- **Eliminação:** O jogador está vivo e **todos os adversários** foram permanentemente eliminados (`permanent_out`) — no solo, os 8 bots; na LAN, os demais jogadores e bots.

A condição de derrota individual (Game Over sem encerrar a partida) ocorre ao jogador consumir suas 4 vidas ou não haver espaço para renascer.

---

## Telas do Jogo

### Menu inicial — 3 temas de interface

A tela inicial muda conforme o tema escolhido em Configurações → Configurações de Interface. A escolha fica salva e vale para menu, seleção, vitória e game over.

| Tema Padrão | Arte |
| :---: | :---: |
| ![Menu do Tema Padrão: fundo escuro procedural com grade e botões do jogo](docs/images/menu_padrao.png) | ![Menu do tema Arte: mapa do Brasil em papel, arte única](docs/images/menu_arte.jpg) |
| Fundo procedural com grade e botões do jogo | Mapa do Brasil em papel, arte única |

O tema **Arte (GIF)** usa a mesma arte do tema Arte, mas animada (GIF de 49 frames) — é o único background animado do jogo.

### Gameplay

![Partida no Distrito Federal: jogador azul expandindo território, bots disputando o mapa, HUD com vidas, placar e ranking](docs/images/gameplay.png)

Partida solo no nível 1 (Distrito Federal) contra 8 bots: o jogador desenha trilhas para fora do território e fecha polígonos para pintar o mapa. O HUD mostra vidas, porcentagem de território, ranking e os itens coletados.

### Seleção de personagem e skin

![Tela de seleção de personagem: 10 cores, card de skin personalizada, barra de nível e botões Voltar, Jogar e Multijogador](docs/images/selecao_skin.png)

Antes de jogar, o jogador escolhe uma das **10 cores** (Azure, Crimson, Emerald, Amber, Violet, Rose, Teal, Gold, Indigo, Lime) ou a skin **Personalizada** (id 99), desenhada no editor de skins ("Desenhar Skin", grade 16×16 com 12 cores). Na mesma tela, escolhe-se o nível da campanha (D / E ou as setas). No multiplayer LAN, a skin personalizada não entra: lá a cor é o `skin_idx` (0–9), exclusivo por jogador e validado pelo host.

### Editor de skin personalizada

![Editor de skin personalizada: grade 16×16, paleta de 12 cores, ferramentas Pincel e Balde com o balde de tinta ativo e prévia em partida com território, rastro e cabeça](docs/images/editor-skin-personalizada.png)

O botão **Desenhar Skin** abre o editor de pixel art da skin **Personalizada** (id 99): grade **16×16**, paleta de **12 cores** e as ferramentas **Pincel (P)** e **Balde de Tinta (B)** — a ferramenta ativa fica destacada — além de **Borracha**, **Limpar**, **Ctrl+Z** para desfazer e **Salvar Skin**. O balde preenche de uma vez toda a região conectada da mesma cor, e o desenho é salvo em `progresso/skin_personalizada/custom_skin.png` (fonte da verdade; `assets/sprites/players/custom_skin.png` é o espelho que o sprite_manager carrega em partida, sincronizado na inicialização e a cada salvamento).

Embaixo da grade, a **prévia em partida** mostra a skin exatamente como ela aparece jogando — cabeça, rastro e área de território conquistado — e atualiza em tempo real conforme o jogador desenha. Selecionar a **Personalizada** sem nenhum desenho salvo não inicia a partida: o jogo abre o editor com o aviso "Para usar a skin personalizada, primeiro você precisa desenhá-la!". Com o desenho salvo, basta selecionar e jogar. No multiplayer LAN, a skin personalizada fica de fora: lá a cor (`skin_idx` 0–9) é o que identifica cada jogador.

### Tela de vitória

![Tela de vitória do nível 1: painel com território conquistado, eliminações e botões Próximo Nível, Jogar Novamente e Menu Principal](docs/images/vitoria.png)

Ao vencer um nível, a tela mostra o território conquistado e as eliminações, com os botões **Próximo Nível** (avança na campanha), **Jogar Novamente** (repete o nível) e **Menu Principal**. Vencer o nível 27 (Amazonas) encerra a campanha com "Campanha concluída!".

### Tela de derrota

![Tela de derrota: GAME OVER, território conquistado e eliminações, com botões Jogar Novamente e Menu Principal](docs/images/derrota.png)

Ao perder as 4 vidas (ou ficar sem espaço para renascer), aparece o **GAME OVER** com o território conquistado e as eliminações da partida, e os botões **Jogar Novamente** e **Menu Principal**. Na LAN, a derrota de um jogador não encerra a partida para os demais.

---

## Itens Coletáveis

Os itens aparecem espalhados pela arena: **até 26 itens** simultâneos no mapa, com novos itens a cada **2,6 s**, em lotes de 4. Coletar o mesmo efeito de novo **reinicia o tempo** — os efeitos não acumulam. Bots e humanos remotos (LAN) também coletam e recebem os efeitos. O **Retorno** é o item raro: peso de spawn bem menor (~3% de cada sorteio) e no máximo 1 no chão por vez. Valores exatos de `POWERUP_DEFS` e `SPAWN_WEIGHTS` em `src/systems/powerups.py`.

| Ícone | Item | Duração | Efeito |
| :---: | :--- | :---: | :--- |
| <img src="assets/sprites/powerups/size_up.svg" alt="Ícone do item Expansão" width="48"> | **EXPANSÃO** (`SIZE_UP`) | 4 s | Dobra o tamanho do personagem (raio ×2): trilha mais larga e área de coleta maior. |
| <img src="assets/sprites/powerups/speed.svg" alt="Ícone do item Turbo" width="48"> | **TURBO** (`SPEED`) | 3 s | Velocidade dobrada (×2). |
| <img src="assets/sprites/powerups/bomb.svg" alt="Ícone do item Bomba" width="48"> | **BOMBA** (`BOMB`) | instantâneo | Conquista uma área circular de **90 px de raio** ao redor do ponto da coleta para quem coletou. |
| <img src="assets/sprites/powerups/shield.svg" alt="Ícone do item Escudo" width="48"> | **ESCUDO** (`SHIELD`) | 3 s | Protege a trilha do dono contra cortes: enquanto ativo, ninguém consegue cortar o seu rastro. |
| <img src="assets/sprites/powerups/eagle.svg" alt="Ícone do item Visão" width="48"> | **VISÃO** (`EAGLE`) | 5 s | Câmera afastada (zoom 0,70, visão ~43% maior) com o jogador no centro — o "Eagle View". |
| <img src="assets/sprites/powerups/magnet.svg" alt="Ícone do item Ímã" width="48"> | **ÍMÃ** (`MAGNET`) | 5 s | Atrai os itens próximos (raio de 240 px) para o jogador; também amplia em 1,6× o limiar de fechamento rápido da trilha. |
| <img src="assets/sprites/powerups/return.svg" alt="Ícone do item Retorno" width="48"> | **RETORNO** (`RETURN`) | guardado | Item raro: fica guardado ao coletar (1 por vez, HUD mostra o slot). Apertando **Espaço** fora do território, a cabeça volta ao ponto de saída do rastro e o loop fecha como conquista normal. Não consome dentro do território e não salva morte já decidida. |

O HUD exibe os efeitos ativos e o painel **COLETADOS** conta quantos itens de cada tipo o jogador já pegou na partida.

### Combos entre itens

Quando duas propriedades combinam, o combo ativa com assinatura visual própria: banner rápido **"COMBO: nome"**, anel e partículas nas cores dos dois itens e os slots dos dois efeitos pulsando juntos no HUD. Bots também ativam combos (banner só para o jogador local) e, no LAN, o host decide e os clientes reproduzem os efeitos.

| Combo | Itens | Efeito |
| :--- | :--- | :--- |
| **Bomba Colossal** | Expansão + Bomba | A explosão dobra o raio (90 → 180 px), com onda de choque em duas cores. |
| **Deslize Turbo** | Turbo + barreira | Deslizando colado na barreira com Turbo, o multiplicador da barreira dobra o boost: **6× a velocidade base** (Turbo solto segue 2×; barreira sem Turbo segue 1,5×). Linhas de velocidade e pós-imagens da cabeça enquanto durar. |
| **Campo Gravitacional** | Ímã + Expansão | O raio do Ímã dobra (240 → 480 px), com anéis de atração visíveis ao redor da cabeça. |
| **Vórtice** | Turbo + Ímã | Em velocidade, o Ímã puxa bem mais rápido (190 → 430 px/s), varrendo os itens do caminho com rastro espiral de partículas. |
| **Âncora Blindada** | Escudo + Retorno | Usar o Retorno com Escudo ativo gera uma onda de choque na chegada que empurra inimigos próximos para longe do pouso (só posição: não mata nem corta rastro alheio). |
| **Implosão** | Bomba + Ímã | Ao coletar a Bomba com Ímã ativo, os coletáveis ao redor são puxados para o centro antes da explosão — e continuam coletáveis depois. |
| **Visão de Águia** | Visão + Turbo | O zoom abre ainda mais (0,70 → 0,55) com vinheta de vento nas bordas da tela; volta suave ao expirar qualquer um dos dois. |
| **Aríete** | Escudo + Turbo | Cortar o rastro de um inimigo protegido por Escudo **atravessa** o escudo dele. **Balanceamento:** só o primeiro corte de cada ativação do Escudo é "grátis" — e mesmo ele consome **metade do tempo restante** do seu Escudo; um segundo corte na mesma ativação consome o Escudo por completo. |

### Efeitos na GPU (placa de vídeo) — opcional

Em **Configurações → "Efeitos na GPU (placa de vídeo)"** dá pra ligar uma camada de efeitos desenhada pela placa de vídeo (OpenGL via `moderngl`, dependência opcional que os scripts de inicialização tentam instalar sem travar o jogo). **Desligado por padrão** e sem efeito nenhum na jogabilidade ou no multiplayer — é só visual local:

- **Partículas aprimoradas:** milhares de partículas com brilho aditivo (o modo normal usa no máximo 800 na CPU), em coleta, conquista, morte e teletransporte do Retorno (feixe de luz + partículas ascendentes nos dois pontos).
- **Combos impressionantes:** Bomba Colossal com bola de fogo e onda de choque distorcendo a tela; Deslize Turbo com linhas de velocidade; Campo Gravitacional e Vórtice com anéis/espirais luminosos; Âncora Blindada com onda dourada; Implosão com sucção visual; Visão de Águia com vento nas bordas; Aríete com faíscas intensas.
- **Upgrade visual geral:** bloom nos efeitos brilhantes, brilho suave sob as cabeças, vinheta, cores um pouco mais vivas e escala da tela com filtro linear.
- **Escolha no início da partida:** ao iniciar uma partida solo, antes da contagem de 3 segundos, o jogo pergunta quem desenha os efeitos — **GPU** (placa de vídeo: divide o trabalho com o processador e libera os efeitos aprimorados) ou **CPU** (processador: efeitos clássicos). A caixinha **"Não mostrar aviso novamente"** vem pré-selecionada: escolhendo sem desmarcar, nunca pergunta de novo; desmarcando, pergunta na próxima partida. Quem já ligou nas Configurações, ou já tinha respondido "não mostrar mais" na versão anterior, não é perguntado. Sem GPU/moderngl, a pergunta nem aparece e a partida começa em CPU.
- **Multiplayer:** o padrão é **CPU**. Nas telas de anfitrião/cliente do lobby há um botão discreto **CPU/GPU** no canto do painel pra trocar naquela sessão (visual local de cada jogador, sem mudar a sincronização). Ao sair do multiplayer, volta a preferência solo salva.
- **Fallback total:** sem `moderngl`, sem placa de vídeo ou com driver incompatível, a opção aparece como indisponível **com o motivo exato** (e clicar nela tenta de novo) e o jogo roda exatamente como no modo normal — inclusive se o contexto gráfico cair no meio, ele volta sozinho sem crash. Rode sempre pelo `iniciar.bat`/`iniciar.sh`: eles instalam e verificam o `moderngl` no mesmo ambiente que executa o jogo.

---

## As 27 Fases

A campanha solo tem **27 fases**, uma para cada estado brasileiro. Os mapas usam os contornos geográficos reais dos estados, em **ordem crescente de área geográfica real** — do menor para o maior: o nível 1 é o Distrito Federal (menor) e o nível 27 é o Amazonas (maior). A ordem é calculada pela área do polígono (shoelace sobre lon·cos(lat)) em `src/core/brazil_maps.py` e travada por teste (`tests/test_map_order.py`).

| Nível | Estado | Nível | Estado | Nível | Estado |
| :---: | :--- | :---: | :--- | :---: | :--- |
| 1 | Distrito Federal | 10 | Amapá | 19 | Tocantins |
| 2 | Sergipe | 11 | Ceará | 20 | Maranhão |
| 3 | Alagoas | 12 | Acre | 21 | Goiás |
| 4 | Rio de Janeiro | 13 | Paraná | 22 | Mato Grosso do Sul |
| 5 | Espírito Santo | 14 | Roraima | 23 | Bahia |
| 6 | Rio Grande do Norte | 15 | Rondônia | 24 | Minas Gerais |
| 7 | Paraíba | 16 | São Paulo | 25 | Mato Grosso |
| 8 | Santa Catarina | 17 | Piauí | 26 | Pará |
| 9 | Pernambuco | 18 | Rio Grande do Sul | 27 | Amazonas |

Vencer um nível destrava o próximo; a vitória no nível 27 encerra a campanha. O progresso fica salvo e a campanha sempre recomeça do nível 1 para um save novo.

---

## Multiplayer (LAN)

Até **8 jogadores simultâneos** em rede local, todos contra todos (FFA, sem times).

![Lobby LAN do host: jogadores conectados, formato 4v4 e seleção exclusiva de cores](docs/images/lobby.png)

![Partida multiplayer LAN 1v1 com 2 jogadores humanos: tela do host (Anfitrião) à esquerda e tela do cliente (Convidado) à direita, com territórios e ranking sincronizados](docs/images/multiplayer-lan-2-jogadores.png)

*Partida 1v1 com 2 jogadores humanos, sem bots: host (Anfitrião) à esquerda e cliente (Convidado) à direita. O multiplayer funciona entre 2 computadores diferentes, através do IP do host, e também em um único computador, com host e cliente na mesma máquina — como nesta captura, feita com as duas instâncias conectadas via `127.0.0.1`.*

### Como jogar

O multiplayer funciona de dois jeitos: entre **2 computadores diferentes** na mesma rede local (acesso remoto pelo IP do host) e também em **um único computador**, com duas instâncias do jogo abertas na mesma máquina.

**Entre 2 computadores (rede local):**

1. No PC do host: menu principal → **Multijogador (LAN)**, informe o nickname, escolha a cor e clique em **Criar Sala (Anfitrião)**. O lobby mostra **Seu IP Local** e a porta (**50555**).
2. No outro PC: menu principal → **Multijogador (LAN)**, informe o nickname, escolha uma cor livre e clique em **Entrar em Sala (Cliente)**.
3. No campo **Endereço IP do Anfitrião**, digite o IP mostrado no lobby do host e clique em **Conectar** (ou pressione **Enter**).
4. Com todos no lobby, o host escolhe formato (**F**), **Com Bots / Só PvP** (**B**) e mapa, e clica em **Iniciar Partida**.

**Testado entre computadores diferentes:** o modo LAN/Wi-Fi foi testado com computadores diferentes na mesma rede e funcionou perfeitamente — o host cria a sala e o cliente entra pelo IP do anfitrião (porta 50555).

**Na mesma máquina (1 computador, 2 instâncias):**

1. Abra o jogo duas vezes no mesmo PC — por exemplo, `python main.py` em dois terminais, na pasta do projeto. Não há trava de instância única.
2. Na primeira janela (host): menu principal → **Multijogador (LAN)**, informe o nickname, escolha a cor e clique em **Criar Sala (Anfitrião)**. Deixe o lobby aberto.
3. Na segunda janela (cliente): menu principal → **Multijogador (LAN)**, informe outro nickname, escolha uma cor diferente e clique em **Entrar em Sala (Cliente)**.
4. No campo **Endereço IP do Anfitrião**, mantenha `127.0.0.1` (já vem preenchido — é o endereço da própria máquina) e clique em **Conectar** (ou pressione **Enter**).
5. De volta à janela do host, escolha formato (**F**), **Com Bots / Só PvP** (**B**) e mapa, e clique em **Iniciar Partida**. As duas janelas entram na mesma partida, cada uma com seu jogador.

> Limitação da mesma máquina: só a janela em foco recebe o teclado, então os dois jogadores não controlam ao mesmo tempo no mesmo teclado — na prática, esse modo serve para testar a partida, tirar capturas ou alternar o controle entre as janelas. Para jogar de verdade, cada um no seu computador. As duas instâncias abertas da mesma pasta também compartilham o arquivo de save (`territorio_save.json`).

> **Se o cliente não conectar:** confira se os dois computadores estão na mesma rede Wi-Fi/LAN, se o IP digitado é o **Seu IP Local** mostrado no lobby do anfitrião e se o firewall do computador do anfitrião liberou a porta **50555**. Na mesma máquina, use `127.0.0.1`.

### Formatos

| Formato | Slots | Jogadores simultâneos |
| :--- | :---: | :--- |
| **1 vs 1** | 2 | 2 |
| **2 vs 2** | 4 | 4 |
| **4 vs 4** | 8 | 8 |

O host escolhe o formato no lobby (botão ou tecla **F**) e se a sala usa bots (botão ou tecla **B**: **Com Bots / Só PvP**). Slots vazios são preenchidos por bots quando os bots estão ativos; no modo Só PvP são necessários pelo menos 2 humanos. Sala cheia é recusada.

Cada jogador escolhe uma cor exclusiva no lobby (fileira de cores ou teclas **1–0**): a cor ocupada fica indisponível para os demais, trocar libera a anterior e sair da sala libera a cor. O host valida todas as escolhas.

### Sincronização e regras
- **Host autoritativo:** o host simula a partida e envia snapshots a ~20 Hz com o diff da grade de território (grade completa na primeira transmissão), nomes, cores, placar, power-ups e fim de partida.
- **Ressincronização:** se o cliente detecta um gap na sequência dos snapshots, pede a grade completa ao host e o jogo continua sem divergência.
- **Mesmas regras do solo:** próprio rastro não mata; cortar a trilha alheia elimina o dono; vitória por ≥ 99,5% do mapa ou último sobrevivente; 4 vidas por entidade.
- **Desconexão:** jogador que cai é eliminado de verdade — o território dele volta a ser neutro e a partida continua para os demais. Sem resposta do host por 5 s, o cliente encerra por desconexão.
- **Revanche:** "Jogar Novamente" volta ao lobby com a mesma sala, sem fechar os sockets.

---

## Arquitetura do Projeto

O código é modular, seguindo o princípio da responsabilidade única. O loop principal roda no processo principal com timestep fixo de 1/60 s, com uma única thread extra (`_ClaimTask`) para claims grandes de território.

```text
paperworlds/
├── main.py                   # Loop principal, máquina de estados, fullscreen, save/load
├── requirements.txt
├── territorio_save.json      # Registro antigo: tema, volume, skin escolhida (fonte da migração)
├── progresso/                # Memória persistente local (gitignored): recorde.json, nivel_atual.json, skin_personalizada/
│
├── src/
│   ├── config/
│   │   ├── game_config.py    # Todas as constantes (tela, mundo, física, cores, skins, PUs)
│   │   ├── difficulty.py     # DifficultyProfile + evolve_for_level() (perfil único: dificil)
│   │   └── sprite_config.py  # Fallback Python de sprites quando sprites.json indisponível
│   │
│   ├── core/
│   │   ├── game.py           # GameSession, _ClaimTask, spawn, update, draw, claim assíncrono, LAN host/cliente
│   │   ├── brazil_maps.py    # Polígonos dos 27 estados + suavização (_simplify + _chamfer)
│   │   └── log_setup.py      # Configuração de logging (ativado com --debug)
│   │
│   ├── network/
│   │   └── lan.py            # LanServer / LanClient, protocolo JSON, sanitize_nickname, resync
│   │
│   ├── entities/
│   │   ├── world.py          # Ownership grid NumPy, física de borda, resolve_motion, claim
│   │   ├── player.py         # Entity base + Player; sistema de vidas; handle_input/keydown
│   │   ├── bot.py            # IA com FSM; update_ai; _do_expand/return/evade/hunt/intercept
│   │   └── trail.py          # Amostragem por dist mínima, filtro de deflexão, is_near_start
│   │
│   ├── systems/
│   │   ├── territory_fill.py # flood_exterior + scanline híbrido; fechamento de buracos (NumPy)
│   │   ├── camera.py         # Câmera com lerp; zoom Eagle Eye
│   │   ├── collision.py      # Detecção ponto-segmento trilha→cabeça; shield_blocks_out
│   │   ├── particles.py      # emit_claim, emit_burst, emit_ring, emit_death; culling de viewport
│   │   ├── powerups.py       # 7 power-ups; spawn em lote; seed inicial; efeitos em bots
│   │   ├── audio.py          # Música + 10 SFX .ogg; fallback procedural via NumPy
│   │   ├── assets.py         # Fontes Kenney Future TTF com fallback SysFont
│   │   └── sprite_manager.py # Cache SVG/PNG; is_real(); get_tinted(); get_tinted_rotated()
│   │
│   └── ui/
│       ├── menus.py          # MainMenu, SkinSelect, GameOverScreen (cache de superfícies)
│       ├── lan_lobby.py      # LanLobbyScreen: criar/entrar em sala, formato, bots
│       └── hud.py            # Barra superior (vidas/score), ranking, minimapa, COLETADOS
│
├── assets/
│   ├── audio/                # 6 arquivos .ogg (Kenney)
│   ├── fonts/                # Kenney Future, Kenney Future Narrow (.ttf)
│   ├── sprites/              # SVGs de player, bot, bots, powerups, ui_kenney
│   └── data/
│       └── sprites.json      # Mapeamento de chaves → caminhos de sprites
│
├── tests/                    # 272 testes (pytest)
│   ├── run_tests.py
│   ├── test_world.py
│   ├── test_collision.py
│   ├── test_trail.py
│   ├── test_difficulty.py
│   ├── test_sprite_manager.py
│   ├── test_lan_sync.py          # sincronização de grade host/cliente
│   ├── test_world_lan_fixes.py   # claim, respawn, desconexão, resync, heartbeat
│   ├── test_bot_logic_fixes.py   # IA: amostragem, retorno, evade, reversão
│   ├── test_self_trail_regression.py  # próprio rastro nunca mata
│   ├── test_level_progression.py # campanha 1 → 27
│   ├── test_map_order.py         # ordem dos estados por área real
│   ├── test_stability_formats.py # formatos 1v1/2v2/4v4
│   ├── test_powerups_lan.py      # coletáveis no multiplayer
│   ├── test_interface_theme.py   # Tema Padrão / Arte / Arte (GIF)
│   ├── test_combos.py            # os 8 combos entre itens + Aríete balanceado
│   └── test_arte_gif_theme.py      # Arte (GIF): registro, animação, fallback
│
└── docs/
    ├── ARQUITETURA.md        # Fluxo da partida, estados e estrutura de dados
    ├── BIBLIOTECAS.md        # Detalhamento de cada dependência
    ├── ESQUEMA.md            # Esquema completo de constantes, classes e funções
    ├── DIAGRAMAS.md          # Índice dos diagramas
    ├── diagramas/            # Diagramas atomizados por responsabilidade (00–09)
    └── images/               # Imagens deste README (capturas reais do jogo)
```

> **Nota:** Os arquivos `__init__.py` nos subdiretórios são intencionalmente vazios, servindo apenas para declarar os namespaces dos pacotes Python.

### Módulos e arquivos complementares

Além da árvore acima, estes arquivos fazem parte do projeto (não listados na árvore original):

- **`src/systems/theme_manager.py`** — gerencia os 4 temas de interface (padrão Observer) com persistência no save; valor desconhecido cai no Tema Padrão.
- **`src/ui/skin_editor.py`** — `CustomSkinEditor`: editor de skin personalizada (grade 16×16, 12 cores, pincel, balde de tinta, borracha e prévia em partida), salva em PNG (skin id 99).
- **`src/ui/ui_theme.py`** — tema visual compartilhado (`fit_text`, `draw_panel`, `draw_button`) usado por menus e telas.
- **`assets/data/state_outlines.json`** — coordenadas (longitude/latitude) dos contornos dos 27 estados; `src/core/brazil_maps.py` projeta para pixels e suaviza o polígono (`_simplify_ring` + `_chamfer_ring`).
- **`index.html` / `arch_data.js` / `vercel.json`** — site navegável com a árvore completa da arquitetura (deploy via Vercel).
- **`scripts/analyze_arch.py` / `scripts/compute_state_order.py`** — análise da arquitetura (gera os dados do site) e cálculo da ordem dos 27 estados por área real.
- **`iniciar.sh` / `iniciar.bat`** — instalação e inicialização automática (Linux / Windows); **`pytest.ini`** — configuração do pytest.

> Nota: a memória persistente do progresso vive em `progresso/` (`src/systems/progresso.py`): `recorde.json` (recorde de território em porcentagem 0–100 + estatísticas da partida do recorde), `nivel_atual.json` (nível atual/último conquistado da campanha, salvo automaticamente a cada avanço e carregado ao iniciar) e `skin_personalizada/custom_skin.png`. O `territorio_save.json` (`SAVE_FILE`) continua válido como registro de tema/volume/skin escolhida e é a fonte da migração de recorde/nível de quem já jogava. Ao salvar automaticamente (recorde, nível ou skin), um ícone de disquete aparece no canto inferior direito por ~2 segundos.

### Ordem do `update()` em `GameSession.update`

1. `_join_pending_claim` (claim da thread anterior)
2. `Player.handle_input` + velocidade × multiplicador dos power-ups
3. `Bot.update_ai` (todos os bots)
4. `World.resolve_motion` (todos) + `Entity.update_visual`
5. `_update_trail_async` → `World.claim_polygon` (thread se ≥ 60 pontos)
6. `_join_pending_claim` (antes de colisões, bombas e placar)
7. `collision.check_collisions` (com proteção do escudo)
8. `PowerUpManager.update` (coleta de jogador, bots e humanos remotos)
9. `PowerUpManager.update_bot_effects`
10. `score_percent = World.ownership_percent`
11. LAN host → snapshot ~20 Hz / LAN cliente → aplica o snapshot
12. `Camera.follow(player)`

### Parâmetros Fundamentais do Mundo

| Constante | Valor | Significado |
| :--- | :--- | :--- |
| `WORLD_COLS` / `WORLD_ROWS` | **764 × 764** | Grade de ownership (75% da área de 882²; escala linear √0,75) |
| `CELL_SIZE` | 6 px | Tamanho de cada célula em pixels → mundo de 4584 × 4584 px |
| `PLAYER_SPEED` | 155 px/s | Velocidade base do jogador |
| `BOT_SPEED_BASE` | 125 px/s | Velocidade base dos bots (multiplicada pelo perfil de dificuldade) |
| `WALL_SLIDE_SPEED_MULT` | 1,5× | Aceleração ao deslizar no contorno |
| `SLIDE_RELEASE_PX` | 10 px | Histerese para sair do wall-slide |
| `STARTING_LIVES` | 4 | Vidas iniciais de cada entidade |
| `RESPAWN_CLEAR_RADIUS_CELLS` | 4 | Raio mínimo de disco livre para renascer |
| `NUM_BOTS` | 8 | Bots adversários por partida no solo (na LAN, conforme os slots do formato) |
| `MAX_LAN_PLAYERS` | 8 | Máximo de jogadores simultâneos no multiplayer LAN |
| `MATCH_FORMATS` | 1v1/2v2/4v4 | Formatos FFA: 2, 4 e 8 slots |
| `PU_MAX_ITEMS` | 26 | Máximo de power-ups simultâneos no mapa |
| `_ASYNC_CLAIM_THRESHOLD` | 60 pts | Trilhas com ≥ 60 pontos usam thread daemon; abaixo, execução síncrona |

---

## Tecnologias e Bibliotecas

| Pacote | Versão Mínima | Função no Projeto |
| :--- | :--- | :--- |
| **pygame** | `2.5.0` | Janela SCALED+DOUBLEBUF, eventos, superfícies, fontes, mixer (22050 Hz) e controle de FPS. |
| **numpy** | `1.24.0` | Grade de território (`int16`/`uint8`), paletas de renderização (`surfarray.blit_array`), algoritmos de preenchimento em `territory_fill.py` e síntese de áudio procedural em `audio.py`. |
| **Pillow** | `10.0.0` | Leitura dos frames do GIF animado do tema Arte (GIF) e carregamento da skin personalizada desenhada pelo jogador. |
| **stdlib** | Python 3.9+ | `threading` (claim assíncrono), `math` (geometria/outline), `json` (save/sprites), `typing` (anotações), `collections.deque` (flood fill em `territory_fill.py`). |

### O que foi delegado a cada biblioteca

Esta análise responde ao ponto 2 do "maior erro" (ver Desafios, erros e lições aprendidas): para reduzir a complexidade, várias funções foram terceirizadas para bibliotecas externas ou nativas, em vez de implementadas do zero.

- **Pygame — tudo que é "jogo" em nível de sistema:** criação da janela (`set_mode` com `SCALED` + `DOUBLEBUF` + `vsync`), fila de eventos (teclado, mouse, fechar janela), renderização de superfícies e texto (fontes TTF), mixer de áudio (música e SFX) e controle de FPS (`Clock`). Sem o Pygame, cada uma dessas tarefas exigiria código de plataforma — a equipe só precisou aprender a API dele, não a programar janelas.
- **NumPy — tudo que é matriz e volume de dados:** a grade de território é um `ndarray` (`int16`/`uint8`) em vez de listas de listas; `transfer_owner`, `clear_owner` e o preenchimento operam sobre a grade inteira de uma vez. A renderização usa `pygame.surfarray.blit_array` sobre uma paleta pré-calculada, atualizando só o retângulo modificado pelo claim. O áudio procedural também é sintetizado com NumPy (amostras geradas por vetores, não por laço). Resultado medido: ganho de **3,0×** no tempo total de frame (ver Destaques do Jogo).
- **Pillow — tudo que o Pygame não decodifica:** os 49 frames do GIF animado do tema Arte são lidos com `PIL.Image`/`ImageSequence` em `SpriteManager.get_animated`, e a skin desenhada pelo jogador é carregada de PNG. Sem o Pillow, a equipe teria de escrever um decodificador de GIF ou abrir mão da animação.
- **Biblioteca padrão — infraestrutura sem dependência externa:** `threading` (claim em thread daemon e threads de rede), `socket` (TCP), `json` (todos os dados externos), `math` (geometria), `collections.deque` (flood fill **iterativo** — propositalmente sem recursão, para não estourar a pilha em áreas grandes), `logging` e `struct`/`zlib` (protocolo de rede).
- **JSON como "banco de dados" de assets e mapas:** `sprites.json` concentra os caminhos de sprites, sons e fontes; `state_outlines.json` concentra as coordenadas dos 27 estados; `territorio_save.json` concentra o progresso. Trocar um asset ou corrigir um mapa não exige tocar em nenhuma linha de Python.

---

## Documentação Completa

Para detalhes técnicos profundos, consulte os documentos especializados na raiz e na pasta `docs/` do repositório:

| Arquivo | Conteúdo |
| :--- | :--- |
| [DOCUMENTACAO.md](DOCUMENTACAO.md) | Regras detalhadas, controles e tabela de configurações. |
| [CHANGELOG.md](CHANGELOG.md) | Histórico completo de todas as versões e correções de bugs. |
| [docs/ARQUITETURA.md](docs/ARQUITETURA.md) | Fluxo da partida, estados da aplicação e estrutura de dados. |
| [docs/BIBLIOTECAS.md](docs/BIBLIOTECAS.md) | Detalhamento de cada módulo da biblioteca padrão e externa utilizado. |
| [docs/ESQUEMA.md](docs/ESQUEMA.md) | Esquema completo de classes e funções. |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Arquitetura modular e fluxo de execução (em inglês). |

---

## Diagramas e Detalhes por Módulo

A pasta `docs/diagramas/` contém a documentação técnica atomizada, com diagramas de classes, sequências de execução e dependências divididos por responsabilidade:

| Arquivo | Conteúdo |
| :--- | :--- |
| [docs/diagramas/00-indice.md](docs/diagramas/00-indice.md) | **Índice principal** e ponto de entrada dos diagramas. |
| [docs/diagramas/01-regras-e-interacao.md](docs/diagramas/01-regras-e-interacao.md) | Vitória, derrota, vidas, níveis e input. |
| [docs/diagramas/02-bibliotecas.md](docs/diagramas/02-bibliotecas.md) | Detalhamento de pygame, numpy e stdlib. |
| [docs/diagramas/03-main.md](docs/diagramas/03-main.md) | Fluxo de `main.py` e estados da aplicação. |
| [docs/diagramas/04-config.md](docs/diagramas/04-config.md) | Configurações de jogo, dificuldade e sprites. |
| [docs/diagramas/05-core.md](docs/diagramas/05-core.md) | Loop principal, mapas do Brasil e logging. |
| [docs/diagramas/06-entities.md](docs/diagramas/06-entities.md) | `world`, `player`, `bot` e `trail`. |
| [docs/diagramas/07-systems.md](docs/diagramas/07-systems.md) | `territory_fill`, colisão, câmera, power-ups, áudio, partículas e sprites. |
| [docs/diagramas/08-ui.md](docs/diagramas/08-ui.md) | Menus, HUD e sistema de notificações. |
| [docs/diagramas/09-dependencias-e-gatilhos.md](docs/diagramas/09-dependencias-e-gatilhos.md) | Grafo de dependências e tabela de gatilhos. |

> 💡 **Dica:** Um site navegável com a árvore completa de diagramas está disponível na pasta `site/` na raiz do projeto (deploy via Vercel).

---

## Histórico Recente (Changelog)

### **Auditoria completa de lógica de jogo — fases 1 a 7** (2026-12-10)
- **Multiplayer LAN:** host autoritativo com snapshot a ~20 Hz (diff RLE da grade), ressincronização por gap de sequência, desconexão como eliminação real, timeout de heartbeat de 5 s e revanche sem fechar sockets. Formatos FFA **1v1, 2v2 e 4v4** (até 8 jogadores).
- **Regra do Paper.io:** passar sobre o próprio rastro **não mata** (jogador, humano remoto ou bot). Só morre quem tem o rastro cortado por outro.
- **Território:** claim pinta a trilha fina (sem faixa extra), flood exclui o halo externo, ponte de claim não atravessa terra inimiga, respawn encontra bolsos pequenos, claim rápido não é mais descartado.
- **IA/bots:** amostragem uniforme, retorno preferindo o próprio território, evade com lookahead 28, sem reversão de 180°, intercept validado e anti-stuck corrigido. Jogador: toque de direção vence a tecla segurada; tecla vale no countdown.
- **Mapas e progressão:** 27 estados em ordem crescente de área geográfica real (1 DF → 27 Amazonas); campanha começa no nível 1; vitória no 27 encerra a campanha.
- **Temas de interface:** Tema Padrão (padrão), Arte (mapa do Brasil em papel, JPG estático) e Arte (GIF) (a mesma arte animada, 49 frames), com persistência em `save.json`.
- **Verificação:** **165 testes passando** (`pytest`), `pyflakes` limpo, boot headless de 6 s sem crash. Detalhes em [AUDITORIA_CORRECAO.md](AUDITORIA_CORRECAO.md).

### **v1.3.41** (2026-12-01)
- **Renderização:** Overlay do mundo e Eagle View migrados para superfícies 32-bit com `surfarray.blit_array`, atualizando apenas o `dirty_bbox` modificado. Ganho de **3,0×** no tempo total de frame e **8,9×** na média de `update()`.
- **Performance:** Grid `World` migrado para `numpy.ndarray` (`int16`/`uint8`), vetorizando `transfer_owner`, `clear_owner` e `claim_enclosed_area`. Contornos de estado pré-computados (`_outline_segs`).
- **Assets:** Corrigido carregamento de fontes Kenney e 6 arquivos `.ogg`; caminhos de sprites corrigidos para `.svg`; criados `player_default.svg`, `bot_default.svg`, `magnet.svg` e `star.svg`.
- **Novo power-up `ÍMÃ` (`PU_MAGNET`):** Atrai itens próximos (240 px) e amplia o limiar de fechamento de trilha em 1,6×. Funciona para jogador e bots.
- **Corrigido `EXPANSÃO` (`PU_SIZE_UP`):** Escala visual suave, hitbox correto e restauração limpa ao expirar.
- **Loop principal:** Troca de `tick_busy_loop` para `clock.tick(FPS)` (reduz uso ocioso de CPU); adicionado `GameSession.cleanup()` ao sair.
- **Cache de UI:** `HUD`, `MainMenu`, `SkinSelect` e `GameOverScreen` cacheiam superfícies estáticas para evitar re-renders.
- **Bugfix:** Crash ao pressionar seta direita (`K_RIGHT`) corrigido em `player.py`.

### **v1.3.22** (2026-12-01)
- Corrigido bug crítico NumPy: máscara `uint8` tratada como indexação inteira em vez de booleana — interior da conquista quase não pintava.
- Barreira da trilha espessada; ponte aos endpoints com caminho completo (até 32 células).
- Flood com parede = trilha + território próprio; trilha sempre vira do dono.
- Fechamento de buracos internos em várias passagens.

### **v1.3.21** (2026-12-01)
- Dificuldade fixa no máximo: perfis `fácil`/`médio` removidos; bots sempre usam `dificil` + `evolve_for_level()`.
- **Sistema de vidas:** 4 vidas para jogador e bots; perde 1 por morte; 0 vidas = eliminação permanente / Game Over do jogador.
- HUD: corações de vidas na barra superior; ranking exibe vidas restantes de cada entidade.

### **v1.3.20** (2026-11-30)
- Removida a mecânica Título do Predador (badge, stats, notificação e texto de ajuda).
- Minimapa sempre ativo na partida. Renderização mais leve (passo 16, sem painel Predador).

### **v1.3.19** (2026-11-30)
- Contadores individuais de coleta do jogador (`PowerUpManager.collected_counts`) + painel HUD "COLETADOS".
- Arena com **75% da área** da grade 882×882 (escala linear √0,75 → **764×764 células**).
- Spawn de power-ups: `PU_MAX_ITEMS=14`, lote de 2 a cada 2,6 s, seed inicial no começo da partida.

### **v1.3.18** (2026-11-30)
- **Novo módulo `src/systems/territory_fill.py`:** Flood exterior local (NumPy) unido a scanline de reforço e fechamento de buracos de 1 célula. Substitui scanline isolada que falhava em polígonos abertos.
- Deslize na barreira segue o contorno vetorial do estado (não a grade em escada). Sem saltos, sem inversão de lado; liberação apenas com folga e direção para o interior.
- Conquista por scanline: interior completo, sem retalhos inimigos e sem buracos.
- Reescrita completa de README, arquitetura, bibliotecas, esquema atômico e diagramas em `docs/`.

### **v1.3.17** (2026-11-29)
- Deslize na barreira segue o contorno vetorial do estado (não a grade em escada). Sem saltos, sem inversão de lado; liberação apenas com folga e direção para o interior.
- Conquista por scanline: interior completo, sem retalhos inimigos e sem buracos.
- Reescrita completa de README, arquitetura, bibliotecas, esquema atômico e diagramas em `docs/`.

---

## 5. Divisão de trabalho dentro do grupo (quem fez o quê)

### Divisão registrada pelo grupo (transcrita da apresentação)

- **Walter Henrique da Silva Vasconcelos** — maior parte da programação e do desenvolvimento do código.
- **Roberta Lemos de Freitas** — colaborou na programação e na implementação das funcionalidades.
- **Pedro Leandro de Souza Brito e Gabriel Rocha Oliveira** — parte visual e estética, com alterações no código.
- **Landson Ferrer de Albuquerque** — relatório, organização e participação no código.
- **Participação geral** — todos estudaram e contribuíram, direta ou indiretamente.

### Organização do trabalho por frentes do projeto

A tabela abaixo organiza as frentes de trabalho do projeto para facilitar a leitura. Ela é uma **organização por frentes inferida a partir da divisão registrada acima e da estrutura do código** — não é um registro de autoria por commit (o histórico do Git registra os commits no nome de `Walter-Henri`, usuário do repositório).

| Frente | O que envolve | Responsáveis (conforme a divisão registrada) |
| :--- | :--- | :--- |
| **Programação e implementação do jogo** | Loop principal, `GameSession`, regras, colisão, território, power-ups, HUD e menus | Walter (maior parte), com Roberta |
| **Multiplayer / rede TCP** | `LanServer`/`LanClient`, snapshot, lobby, cores exclusivas, sincronização de estado | Walter Henrique |
| **Mapas e coordenadas** | `state_outlines.json`, `brazil_maps.py`, ordem dos estados por área, campanha 1→27 | Walter, com Roberta |
| **Sprites, áudio e fontes** | `sprites.json`, SVGs dos coletáveis, artes dos menus, músicas e SFX, temas de interface | Pedro e Gabriel (visual/estética), com alterações no código |
| **Movimentação e controles** | `handle_input`, WASD/setas, deslize na barreira, câmera | Walter, com Roberta |
| **Sincronização de estado e bots** | FSM dos bots, `DifficultyProfile`, snapshot da grade, coletáveis no multiplayer | Walter Henrique |
| **Relatório, organização e apresentação** | Relatório do projeto, slides, organização e participação no código | Landson |

### Comunicação e organização interna

- **Telegram:** comunicação da equipe.
- **GitHub:** versionamento e colaboração — `github.com/Walter-Henri/Paper.io` (branches `main`, `Gabriel` e `Landson`).
- **VS Code e PyCharm:** ambientes de desenvolvimento usados pela equipe.

---

## 6. Conceitos da disciplina aplicados no projeto

Os conteúdos da disciplina aparecem em todo o código. A tabela resume o mapeamento; os itens abaixo detalham onde cada conceito foi usado, com arquivos e funções reais.

| Conceito | Onde foi usado (arquivos/funções) |
| :--- | :--- |
| **Lista 1 — Comandos Condicionais** | `check_collisions`, `_check_win`, seleção de estado da FSM, validação de versão/cor no join LAN |
| **Lista 2 — Laços de Repetição** | Loop principal, atualização de entidades a cada frame, varreduras da grade, spawn de power-ups |
| **Lista 3 — Listas e Tuplas** | `Trail.points`, polígonos como listas de tuplas `(x, y)`, `SKINS`, `BOT_NAMES` |
| **Prova 1 — Condicionais + Laços + Listas e Tuplas** | Combinação dos três em `GameSession.update`, `World.claim_polygon` e `Bot.update_ai` |
| **Lista 4 — Funções** | `claim_polygon`, `check_collisions`, `update_ai`, `sanitize_nickname`, `state_arena_polygon` |
| **Lista 5 — Dicionários** | `POWERUP_DEFS`, `INTERFACE_THEMES`, `MATCH_FORMATS`, `DIFFICULTIES`, `sprites.json`, `SAVE_FILE` |
| **Lista 6 — Recursão** | Apenas 2 usos pontuais (ver abaixo) — o flood fill **não** é recursivo |
| **Prova 2 — Funções + Dicionários** | Combinação dos dois em `PowerUpManager`, `ThemeManager` e `LanServer` |

### Lista 1 — Comandos Condicionais

Condicionais (`if` / `elif` / `else`) decidem o comportamento do jogo em praticamente todos os módulos:

- **`src/systems/collision.py` — `check_collisions`:** se a cabeça de uma entidade toca a trilha de outra, há morte; se o dono da trilha tem escudo ativo, o corte é ignorado.
- **`src/core/game.py` — `_check_win`:** se alguma entidade atinge ≥ 99,5% das células jogáveis (ou é a última sobrevivente), a partida termina com vitória.
- **`src/entities/bot.py` — `update_ai`:** a FSM escolhe o estado por prioridade com condicionais encadeadas (perigo → retorno → power-up → interceptação → caça → expansão).
- **`src/network/lan.py` — `_accept_loop`:** se a versão do cliente difere da do servidor, se a partida já começou ou se a sala está cheia, o join é recusado com mensagem de erro.
- **`src/systems/theme_manager.py` — `normalize_interface_theme`:** se o tema salvo for desconhecido, cai no Tema Padrão.

### Lista 2 — Laços de Repetição

- **`main.py` — loop principal (`while True`):** a cada iteração (passo fixo de 1/60 s) processa eventos, atualiza a partida e redesenha a tela.
- **`src/core/game.py` — `GameSession.update`:** laços `for` atualizam todos os bots, todas as entidades e todos os efeitos ativos a cada frame.
- **`src/entities/world.py` e `src/systems/territory_fill.py`:** varreduras da grade (laços aninhados e vetorização NumPy) para contar território, pintar o claim e fazer o flood fill.
- **`src/network/lan.py` — `_recv_exact`:** laço `while` que lê do socket até completar exatamente o número de bytes esperado.
- **`src/systems/powerups.py`:** laço de spawn (novos itens a cada 2,6 s, em lotes de 4, até 26 no mapa).

### Lista 3 — Listas e Tuplas

- **`src/entities/trail.py` — `Trail.points`:** lista de tuplas `(x, y)` com os pontos da trilha ativa; a lista cresce enquanto o jogador desenha e é limpa após o claim ou a morte.
- **Polígonos dos estados:** cada estado é uma lista de tuplas `(x, y)` (em `brazil_maps.py`, após projetar as coordenadas de `state_outlines.json` para pixels).
- **`src/config/game_config.py` — `SKINS`:** lista de 10 dicionários (um por cor, ids 0–9); `BOT_NAMES`: lista com 16 nomes sorteados para os bots; `DIRECTIONS`: tuplas `(0, −1)`, `(0, 1)`, `(−1, 0)`, `(1, 0)`.

### Prova 1 — Condicionais + Laços + Listas e Tuplas

A Prova 1 combina os três primeiros conteúdos, e essa combinação é o coração do jogo: em `GameSession.update`, um laço percorre a lista de entidades, condicionais decidem o que acontece com cada uma (mover, reivindicar, colidir, coletar) e as listas de tuplas guardam trilhas e polígonos. O mesmo padrão aparece em `World.claim_polygon` (laço sobre os pontos do polígono, condicional por célula) e em `Bot.update_ai` (laço de reavaliação, condicionais de prioridade, listas de entidades e de itens).

### Lista 4 — Funções

O projeto é organizado em funções com responsabilidade única, por exemplo:

- **`src/entities/world.py` — `claim_polygon(points, owner_id)`:** rasteriza o polígono fechado e pinta o território.
- **`src/systems/collision.py` — `check_collisions(entities, player, shield_active)`:** detecção ponto-segmento trilha→cabeça.
- **`src/entities/bot.py` — `update_ai(dt, world, entities, powerup_items)`:** tick da IA; `_do_expand`, `_do_return`, `_do_evade`, `_best_powerup`, `_find_hunt_target`, `_find_intercept`.
- **`src/network/lan.py` — `sanitize_nickname(name)`:** normaliza apelidos (máx. 16 caracteres, acentos preservados); `normalize_skin_idx(value)`: valida o índice de cor.
- **`src/core/brazil_maps.py` — `state_arena_polygon(state_id)`, `_simplify_ring()`, `_chamfer_ring()`:** contorno do estado, simplificação e chanfro.

### Lista 5 — Dicionários

Dicionários guardam configurações e estados indexados por chave:

- **`src/systems/powerups.py` — `POWERUP_DEFS`:** dicionário `tipo → {duration, color, label, sprite}` com os 6 coletáveis.
- **`src/systems/theme_manager.py` — `INTERFACE_THEMES`:** dicionário `chave → rótulo` com os 4 temas; `_LEGACY_ALIASES` mapeia nomes antigos para as chaves atuais.
- **`src/config/game_config.py` — `MATCH_FORMATS`:** dicionário `formato → {label, total}` (1v1, 2v2, 4v4).
- **`src/config/difficulty.py` — `DIFFICULTIES`:** dicionário com o perfil `dificil`.
- **`assets/data/sprites.json`:** arquivo JSON carregado como dicionário — cada chave (ex.: `powerup.speed`, `bg.menu`) mapeia para `{path, scale, width, height, ...}`.
- **`src/network/lan.py` — `LanServer._clients`:** dicionário `client_id → {sock, name, skin_idx, dir}` com todos os clientes conectados; o save (`territorio_save.json`) também é um dicionário (`interface_theme`, `skin_id`, `high_score`).

### Lista 6 — Recursão

Com transparência: **a recursão quase não aparece no projeto — são apenas 2 usos pontuais**, e o algoritmo que pareceria o candidato óbvio a recursão (o flood fill) é propositalmente **iterativo**.

1. **`src/network/lan.py` — `normalize_skin_idx(value, fallback=0)`:** se o valor não for um inteiro válido, a função chama a si mesma com o fallback — e, como o fallback final é `0`, a recursão tem no máximo **um nível** de profundidade. É uma validação com fallback recursivo, não um algoritmo recursivo.
2. **`src/core/game.py` — `final_owner` (função aninhada):** ao eliminar um jogador, o território dele é transferido para quem o eliminou; se esse beneficiário também já tiver sido eliminado, a função segue a cadeia de beneficiários até encontrar um dono vivo — com guarda de **no máximo 8 passos**, para nunca entrar em loop infinito.

O **flood fill** de `src/systems/territory_fill.py` **não** usa recursão: ele usa uma fila (`collections.deque`) em laço, justamente porque uma versão recursiva estouraria a pilha em áreas grandes (a grade tem 764×764 células). A escolha foi deliberada: iteração onde o problema é grande, recursão só onde o problema é trivialmente pequeno.

### Prova 2 — Funções + Dicionários

A Prova 2 combina funções e dicionários, padrão presente em todo o projeto: `PowerUpManager` consulta `POWERUP_DEFS` para aplicar efeitos; `ThemeManager` consulta `INTERFACE_THEMES` para trocar de tema; `LanServer` consulta `MATCH_FORMATS` para o total de slots e mantém `_clients` como dicionário de conexões. Em todos os casos, a função implementa a lógica e o dicionário guarda os dados que a parametrizam — a mesma separação entre código e dados que organiza o projeto inteiro.

---

## 7. Desafios, erros enfrentados e lições aprendidas

### Qual foi o maior erro cometido durante o projeto? Como vocês lidaram com ele?

#### Erro 1 — O eixo invertido do Pygame

O maior erro — nas palavras da equipe, "o bendito do eixo invertido do Pygame" — foi a dificuldade de adaptação ao sistema de coordenadas do Pygame em relação ao plano cartesiano tradicional. No Pygame, a origem `(0, 0)` fica no **canto superior esquerdo** da tela e o eixo **y cresce para baixo**; no plano cartesiano que a equipe conhecia da matemática, a origem fica embaixo e o y cresce para cima. Isso foi "muito chato para acostumar", porque todo movimento, toda direção e todo mapa precisavam ser pensados com o eixo invertido: no código, `DIR_UP = (0, −1)` e `DIR_DOWN = (0, 1)` — para cima, o y **diminui**.

**Como lidaram:** com muitos vídeos tutoriais, consultas ao Gemini e a conversão explícita de coordenadas cartesianas para a grade do Pygame. Na prática, essa conversão vive em `src/core/brazil_maps.py`: as coordenadas geográficas (`state_outlines.json`, longitude/latitude) são projetadas para pixels da grade, e o polígono resultante é usado com a convenção do Pygame em todo o resto do código (`World.resolve_motion`, `Trail`, `Camera`). Uma vez centralizada a conversão em um só lugar, o restante do código passou a trabalhar sempre no mesmo sistema de coordenadas, e o erro deixou de se espalhar.

#### Erro 2 — Terceirização de funções do Pygame para outras dependências

O segundo maior erro foi perceber — tarde demais — que certas funções tinham sido "terceirizadas" para outras dependências e bibliotecas nativas para reduzir a complexidade, sem que a equipe dominasse totalmente o que estava sendo delegado. A solução passou por entender, na prática, o que cada biblioteca faz pelo projeto (análise detalhada em "O que foi delegado a cada biblioteca", na seção Tecnologias e Bibliotecas):

- **Pygame** ficou com janela, eventos, superfícies, fontes, mixer e FPS — tudo que é infraestrutura de jogo em nível de sistema. A equipe precisou aprender a API dele (e não a programar janelas do zero), mas também precisou entender seus limites: por exemplo, o Pygame **não decodifica GIF animado**, o que só apareceu quando o tema Arte (GIF) foi implementado.
- **NumPy** ficou com a grade de território e os algoritmos de preenchimento. O erro aqui foi tratar o NumPy como "só uma biblioteca de matrizes": na prática, detalhes como indexação booleana vs. inteira (`uint8` tratado como índice inteiro em vez de máscara booleana, bug da v1.3.22) e o `OverflowError` com NumPy 2.x em `np.uint32(map_rgb(...))` (corrigido com máscara `& 0xFFFFFFFF`) só foram entendidos lendo a documentação e os erros — e cada um virou um teste de regressão.
- **Pillow** ficou com a decodificação do GIF e o carregamento da skin em PNG — duas tarefas que o Pygame não faz, resolvidas com poucas linhas, mas que exigiram entender o formato dos frames (`PIL.Image` / `ImageSequence`) e a conversão de superfícies paletizadas (8 bits) para 32 bits.
- **Biblioteca padrão** ficou com o resto: `threading` (claims em thread e rede), `socket` (TCP), `json` (dados), `math` (geometria) e `collections.deque` (flood fill iterativo). O aprendizado central foi que delegar não elimina a complexidade — ela só muda de lugar: é preciso conhecer a biblioteca delegada tão bem quanto o código que ela substitui.

### Qual foi o maior desafio enfrentado durante o projeto? Como vocês lidaram com ele?

#### Desafio 1 — Integrar o multiplayer

De início, a ideia era adaptar a comunicação P2P de um projeto antigo para este jogo. A equipe avaliou essa base e a substituiu pelo protocolo **TCP**, com **host autoritativo**: um jogador cria a sala e simula a partida; os demais apenas enviam entradas e aplicam o estado que o host envia. O servidor escuta na porta **50555** (`DEFAULT_LAN_PORT` em `src/network/lan.py`), com framing de 4 bytes (uint32 big-endian) + JSON comprimido com zlib. Os formatos são **1v1, 2v2, 4v4 e FFA** (todos contra todos, sem times), para até **8 jogadores simultâneos**, e os **bots preenchem os slots vazios até o total do formato** (no modo Só PvP, são necessários pelo menos 2 humanos). O detalhamento completo da sincronização está no desafio 5, abaixo.

#### Desafio 2 — Gerenciar sprites sem mexer diretamente no código Python

A solução foi centralizar os caminhos (`path`) de cada sprite, som e fonte em um arquivo chamado **`sprites.json`** (`assets/data/sprites.json`): cada chave (ex.: `powerup.speed`, `bg.menu`, `player.default`) mapeia para o caminho do arquivo e suas propriedades. Para trocar um asset, basta editar o JSON — nenhum `.py` precisa mudar. O `SpriteManager` (`src/systems/sprite_manager.py`) carrega esse JSON com cache, tem fallback em `src/config/sprite_config.py` se o JSON falhar e um círculo cinza como último recurso, então o jogo nunca trava por um asset ausente. O mesmo arquivo concentra as entradas de sons e fontes.

#### Desafio 3 — Nunca ter usado o Pygame antes

Ninguém da equipe tinha usado o Pygame. A superação veio com tutoriais no YouTube e a leitura de parte da documentação, para entender como implementar mecânicas básicas — por exemplo, fazer o personagem se mover com as teclas **WASD** e as **teclas de seta** (`Player.handle_input` em `src/entities/player.py`: o toque de direção vence a tecla segurada, e a tecla vale já no countdown). O aprendizado foi incremental: primeiro janela e eventos, depois movimento, depois colisão, depois o resto — e cada conceito novo da disciplina (condicionais, laços, funções, dicionários) foi aplicado no código conforme era aprendido (ver seção 6).

#### Desafio 4 — Criar 27 mapas com os contornos exatos dos estados

Mais uma vez, o JSON salvou o projeto: as posições exatas dos contornos estão em **`state_outlines.json`**, montadas através de coordenadas de pontos. Um módulo carregador (`src/core/brazil_maps.py`) lê essas coordenadas e aplica um escalonador (projeção lon/lat → pixels pela bounding box) para formar o contorno exato dos 27 estados do Brasil. Como as coordenadas reais têm pontas agudas que travavam o movimento, o módulo ainda suaviza o polígono em dois estágios (`_simplify_ring` + `_chamfer_ring`), e a ordem dos estados na campanha (do menor para o maior, por área geográfica real) é calculada sobre esses polígonos e travada por teste.

#### Desafio 5 — Lógica de compartilhamento de estado de mapa e bots

O desafio mais profundo foi a lógica para compartilhar o estado do mapa e dos bots — posições, transmissão da área conquistada, itens coletáveis e a diferenciação entre players no multiplayer (cores e nicknames diferentes entre players). A solução, já concluída, funciona assim:

- **Sincronização por snapshot (20 Hz):** o host envia o estado a ~20 Hz como *diff* RLE da grade de território (a grade completa vai na 1ª transmissão), incluindo nome, cor, score, células, power-ups, notificações e fim de partida (`finished`/`winner_id`). O cliente não simula nem semeia power-ups: aplica grade, entidades, trilhas e efeitos do host, com predição local do movimento via `World.resolve_motion`.
- **Resync e heartbeat:** o cliente detecta *gap* de sequência e pede a grade completa (`resync`); o host reenvia no próximo broadcast. Sem estado por **5 s**, o cliente encerra por desconexão — e a desconexão vira eliminação de verdade: o território do jogador volta a neutro, a morte é contada e não há respawn.
- **Lobby LAN:** criar sala (host) ou entrar por IP do host; troca de formato com a tecla **[F]**, modo Com Bots / Só PvP com a tecla **[B]** e revanche sem fechar os sockets (`reset_match` / `reset_match_state`).
- **Seleção exclusiva de cores no multiplayer:** a cor é o `skin_idx` (0–9) da tabela `SKINS`. O host é a autoridade (mapa `player_id → skin_idx` sob lock; **primeiro a chegar vence**); entrar com uma cor ocupada faz o jogador ganhar a primeira cor livre (avisado no `welcome`); trocar, sair ou desconectar libera a cor; e os bots usam apenas as cores livres. A skin personalizada (id 99) fica fora do lobby LAN justamente porque lá a cor identifica o jogador — dono de território, de trilha e de posição no ranking.

### Quais as lições aprendidas durante o projeto?

- **Ler a documentação das bibliotecas é muito importante e evita bastante dor de cabeça.** Vários bugs do projeto (indexação do NumPy, GIF no Pygame, superfícies paletizadas) só existiram porque a equipe usou uma função sem ler como ela realmente se comporta. Depois que o hábito de consultar a documentação entrou no fluxo, os erros desse tipo praticamente sumiram.
- **Até aquilo que parece simples pode virar um grande problema se for mal implementado ou mal importado.** Um eixo invertido, um import errado, um `path` trocado no JSON — detalhes pequenos travaram o projeto por horas. A resposta foi **modularizar o código** (cada módulo com uma responsabilidade só, ver Arquitetura do Projeto) e **separar os dados em JSON e configurações** (`sprites.json`, `state_outlines.json`, `game_config.py`): assim, um erro fica contido no módulo ou no dado onde nasceu, e corrigir não exige reescrever o resto.

> Desenvolvido com ❤️ e Python.
