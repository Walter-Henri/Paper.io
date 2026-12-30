# CHANGELOG — PAPERWORLDS

## 1.9.2 (2026-12-29)

### Escolha GPU/CPU no início da partida e no lobby
- **Pergunta no início da partida solo:** a pergunta dos 10 minutos foi substituída — ao iniciar a partida, antes da contagem de 3 segundos, o jogo pergunta quem desenha os efeitos: **GPU** (placa de vídeo, divide o trabalho com o processador e libera os efeitos aprimorados) ou **CPU** (processador, efeitos clássicos), com explicação breve. A caixinha **"Não mostrar aviso novamente"** vem pré-selecionada: escolhendo sem desmarcar, nunca pergunta de novo; desmarcando, pergunta na próxima partida. ESC volta sem iniciar. A escolha vale já para aquela partida, fica salva e é refletida nas Configurações.
- **Migração:** save antigo não quebra — quem já respondeu "não mostrar mais" ou já ativou a GPU nas Configurações não é perguntado de novo; o campo `play_seconds` da pergunta antiga é descartado. Sem GPU/`moderngl`, a pergunta nem aparece e a partida começa direto em CPU; se o enable falhar, fallback pra CPU e a partida segue.
- **Multiplayer:** **CPU é o padrão** ao entrar no lobby, independente da preferência solo. Nas telas de anfitrião/cliente há um botão discreto **CPU/GPU** no canto do painel (tecla G também alterna) pra trocar naquela sessão — visual local de cada jogador, sem mudar snapshot/protocolo nem atrasar os outros. GPU indisponível mostra o motivo sem bloquear o lobby. Ao sair do multiplayer, volta a preferência solo salva; revanche mantém a escolha da sessão.
- Versão 1.9.0 → **1.9.2** (correção/ajuste de UX: PATCH +2, pela regra de versionamento).
- Verificação: `pytest` **336 passed** (regras da pergunta, caixinha pré-selecionada, migração do save antigo, lobby com CPU pré-selecionado/troca/indisponível), boot headless e screenshots da tela de escolha e do lobby conferidas.

## 1.9.0 (2026-12-28)

### Modo GPU opcional com efeitos aprimorados
- **Camada OpenGL opcional (`src/systems/gpu_effects.py`, via `moderngl`):** o jogo continua desenhando no Pygame; com o modo GPU ligado, o frame vira textura e a placa de vídeo aplica pós-processamento (bloom, vinheta, ondas de choque que distorcem a tela, vento da Visão de Águia, linhas de velocidade do Deslize Turbo, escala com filtro linear) e desenha até 8.192 partículas com brilho aditivo. Brilho suave sob as cabeças e cores um pouco mais vivas completam o upgrade visual.
- **Efeitos aprimorados só no modo GPU:** os 8 combos ganham assinatura própria (Bomba Colossal com bola de fogo + shockwave, Implosão com sucção, Âncora Blindada com onda dourada, Aríete com faíscas intensas, Campo Gravitacional/Vórtice luminosos), teletransporte do Retorno com feixe de luz e partículas ascendentes, coleta/conquista/morte com clarões. No modo normal, tudo exatamente como antes; LAN intacto (efeito é só visual local).
- **Configuração:** "Efeitos na GPU (placa de vídeo)" em Configurações, **desativada por padrão**, persistida no save, liga/desliga sem reiniciar. Sem `moderngl`/GPU/driver compatível, a opção aparece indisponível e o jogo roda igual — inclusive com fallback automático se o contexto cair no meio.
- **Pergunta aos 10 minutos:** após 10 min de partida acumulados (persistido entre sessões), o jogo pergunta uma única vez, no menu ou na pausa, com as opções "Ativa o uso da GPU agora" e "Não mostrar mais essa mensagem" (ESC adia). Quem já ativou nas Configurações, ou não tem GPU, não é perguntado. Pra testar rápido: `PAPERWORLDS_GPU_PROMPT_SECONDS=20`.
- **Dependência opcional:** `moderngl>=5.8` no `requirements.txt`; `iniciar.bat`/`iniciar.sh` instalam sem esconder o erro, reverificam o import no mesmo `.venv` que roda o jogo e recriam `.venv` criada com Python incompatível — sem impedir o jogo de abrir em caso de falha.
- **Correção da detecção (relato em notebook com GPU boa mostrando "Indisponível"):** Configurações agora mostra o motivo exato da indisponibilidade (biblioteca ausente neste Python × driver recusou o contexto), clicar na opção tenta de novo em vez de travar a sessão, a criação do contexto tenta perfil core → compatibility → driver decide (notebook híbrido), e a inicialização registra no log Python, executável e presença do `moderngl`.
- Versão 1.8.2 → **1.9.0** (feature nova: MINOR +1, PATCH 0, pela regra de versionamento).
- **Correção do piscar de tela no modo GPU (relato em notebook):** a janela OpenGL agora pede vsync (swap interval 1 via SDL2) a cada recriação — sem ele o swap dessincronizava do refresh do painel — e o frame sobe pra GPU em duas texturas alternadas (ping-pong), nunca escrevendo na textura que o frame anterior ainda exibe. Um único swap por frame, como já era.
- Verificação: `pytest` **336 passed** (18 em `tests/test_gpu_effects.py`, incluindo motivo/retry/perfis/scripts/vsync/apresentação), boot headless nos dois modos e render OpenGL software (llvmpipe) conferido em screenshot; visual final em GPU real fica pra conferência na máquina do jogador.

## 1.8.2 (2026-12-23)

### Limpeza final de Natal + ícone exato do Retorno
- **Ícone do Retorno igual ao item:** slot do HUD, painel COLETADOS, pop-up de ensino, minimapa e tela Como Jogar agora desenham o Retorno com a mesma função do item no mundo (`draw_return_icon`: placa azul-marinho com gradiente e brilho, moldura dourada em camadas e âncora dourada) — só muda escala e posição, sem versão simplificada. A linha do Retorno no Como Jogar ganhou o ícone (antes era a única sem).
- **Skins natalinas removidas:** as entradas órfãs `skin.papai_noel`, `skin.elfo`, `skin.rena` e `skin.boneco_neve` saíram de `assets/data/sprites.json` (não existiam na lista de skins jogáveis — só as 10 cores Azure–Lime e a Personalizada id 99 — nem eram referenciadas pelo código). Varredura completa em código, dados, README, site de arquitetura, docs e testes: nenhum resíduo do tema de Natal restou, exceto o histórico deste CHANGELOG e a migração que faz save antigo com o tema removido cair no Tema Padrão sem crash.
- **Ícones dos coletáveis no README:** a tabela de Itens Coletáveis mostra o ícone exato de cada item do jogo (`docs/images/coletaveis/`, 128×128 com fundo transparente; os seis itens comuns rasterizados dos mesmos SVGs que o jogo carrega e o Retorno desenhado pela mesma `draw_return_icon` do item no mundo), substituindo o emoji ⚓ da linha do Retorno.
- Versão 1.8.0 → **1.8.2** (limpeza/correção: PATCH +2, pela regra de versionamento).
- Verificação: `pytest` **318 passed** (4 novos em `tests/test_return_icon.py`: item no mundo, slot, COLETADOS, minimapa, pop-up e Como Jogar usando a mesma função de desenho), boot headless de 6 s sem crash, screenshots da seleção de skins, do HUD/COLETADOS/pop-up e do Como Jogar conferidas.

## 1.8.0 (2026-12-23)

### Combos entre itens + remoção do tema Natalino
- **Sistema de combos:** quando duas propriedades combinam, o combo ativa com assinatura visual própria — banner rápido "COMBO: nome" (sem bloquear a partida), anel e partículas nas cores dos dois itens e os slots dos dois efeitos pulsando juntos no HUD. Banner uma vez por ativação; bots também ativam (sem banner) e, no LAN, o host decide e os clientes reproduzem partículas e o próprio banner (campo opcional `combos` no snapshot).
- **Bomba Colossal (Expansão + Bomba):** a explosão dobra o raio (90 → 180 px) com onda de choque em duas cores.
- **Deslize Turbo (Turbo + barreira):** deslizando colado na barreira com Turbo, o multiplicador da barreira dobra o boost — **6× a velocidade base** (Turbo solto segue 2×; barreira sem Turbo segue 1,5×), com linhas de velocidade e pós-imagens da cabeça. A predição do cliente LAN usa a mesma conta.
- **Campo Gravitacional (Ímã + Expansão):** raio do Ímã dobra (240 → 480 px), com anéis de atração visíveis ao redor da cabeça.
- **Vórtice (Turbo + Ímã):** em velocidade o Ímã puxa bem mais rápido (190 → 430 px/s), varrendo os itens do caminho com rastro espiral de partículas.
- **Âncora Blindada (Escudo + Retorno):** usar o Retorno com Escudo ativo gera onda de choque na chegada que empurra inimigos próximos para longe do pouso — só posição, sem matar, sem cortar rastro alheio e respeitando os limites do mapa.
- **Implosão (Bomba + Ímã):** coletar a Bomba com Ímã ativo puxa primeiro os coletáveis ao redor para o centro da explosão; os itens puxados continuam coletáveis normalmente depois.
- **Visão de Águia (Visão + Turbo):** o zoom abre ainda mais (0,70 → 0,55) com vinheta de vento nas bordas da tela, com transição suave ao ligar e ao expirar qualquer um dos dois.
- **Aríete (Escudo + Turbo), com balanceamento:** cortar o rastro de um inimigo protegido por Escudo atravessa o escudo dele. Para não virar invencibilidade ofensiva sem custo, só o primeiro corte de cada ativação do Escudo é "grátis" — e mesmo ele consome **metade do tempo restante** do Escudo de quem cortou; um segundo corte na mesma ativação consome o Escudo por completo.
- **Tema Natalino removido:** opção no menu, neve, paleta e backgrounds exclusivos saíram do jogo (restam Tema Padrão, Arte e Arte (GIF)), sem código morto. Save antigo com o tema removido selecionado cai automaticamente no Tema Padrão, sem apagar progresso, recorde ou skin.
- Versão 1.7.4 → **1.8.0** (feature nova: MINOR +1 e PATCH 0, pela regra de versionamento).
- Verificação: `pytest` **314 passed** (13 novos em `tests/test_combos.py`: os 8 combos com efeito e banner, conta 6× do Deslize Turbo, limite do Aríete, banner uma vez por ativação, bot ativando sem banner e cliente LAN reproduzindo o evento; testes do tema removido saíram e a migração do save antigo é coberta), boot headless de 6 s sem crash, screenshots do menu de temas e dos combos conferidas.

## 1.7.4 (2026-12-20)

### Âncora do Retorno redesenhada, HUD corrigido e efeito de teletransporte
- **Texto do HUD corrigido:** o slot do Retorno desenhava "RETORNO" e "ESPAÇO" sobrepostos na mesma linha dentro dos 96 px dos efeitos temporários (texto embaralhado). O slot agora é mais largo (188 px), com mini-placa azul-marinho da âncora, rótulo e tecla legíveis sem sobreposição; os slots seguintes deslocam conforme a largura.
- **Item redesenhado:** o Retorno no mundo virou uma placa azul-marinho com gradiente, faixa de brilho, moldura dourada em camadas e âncora dourada bem desenhada (traço grosso, juntas redondas, garras abertas), com sombra, flutuação, pulso de halo e faíscas orbitando — reconhecível como item raro, na mesma família visual do pop-up e do botão de Créditos. HUD, pop-up, painel COLETADOS e minimapa usam a mesma mini-placa.
- **Efeito de teletransporte ao usar:** clarão e partículas douradas onde a cabeça estava, feixe de luz com partículas ligando saída e chegada e clarão com anéis onde pousa no território (~0,5 s, sem bloquear o jogo). Vale para jogador, bots e LAN: o host manda o evento no snapshot (campo opcional `teleports`) e cada cliente reproduz o efeito.
- Versão 1.7.2 → **1.7.4** (correção visual: PATCH +2, pela regra de versionamento).
- Verificação: `pytest` **309 passed** (5 novos em `tests/test_return_visuals.py`: geometria do slot sem sobreposição na fonte real, partículas/feixe/anéis do teletransporte, ativação emitindo o efeito, item desenhado com placa e âncora, cliente LAN reproduzindo o feixe), boot headless de 6 s sem crash, screenshots do item novo/HUD legível e do teletransporte conferidas.

## 1.7.2 (2026-12-20)

### Pop-up ensinando a consumir o Retorno
- Ao guardar o **Retorno** — coletando do chão ou recebendo na recompensa pelo líder — um **pop-up pequeno e rápido** aparece no HUD (painel inferior central com a âncora dourada, acima dos slots de efeito, sem bloquear a partida nem roubar input): "Retorno guardado! Aperte Espaço fora do território para voltar fechando o rastro." Some sozinho em ~3,5 s com fade, e aparece toda vez que coletar (item raro, sem spam).
- Apertar **Espaço** dentro do território (ou sem rastro) com um Retorno guardado mostra o aviso curto "Saia do território para usar o Retorno" (~2 s), sem consumir o item. Sem Retorno guardado, Espaço continua sem fazer nada e sem aviso.
- Só para o humano local: bots não mostram pop-up e, no LAN, cada cliente mostra o seu quando o snapshot informa que ele guardou (sem tráfego novo); o aviso de uso em casa no cliente é decidido localmente, sem mandar comando à toa pro host.
- Versão 1.7.0 → **1.7.2** (melhoria de UX: PATCH +2, pela regra de versionamento).
- Verificação: `pytest` **304 passed** (7 novos em `tests/test_return_popup.py`: pop-up ao coletar e expiração no relógio simulado, aviso ao apertar Espaço em casa sem consumir, sem aviso sem item guardado, pop-up via recompensa pelo líder, cliente LAN ganhando pelo snapshot e avisando em casa sem enviar comando, smoke de desenho no HUD), boot headless de 6 s sem crash, screenshots do pop-up de coleta e do aviso em casa conferidas.

## 1.7.0 (2026-12-20)

### Coletável Retorno + Recompensa pelo líder
- Novo coletável **Retorno** (âncora dourada desenhada com primitivas): item raro (peso de spawn 2 contra 10 dos comuns, ~3% de cada sorteio, no máximo 1 no chão por vez) que **não ativa na coleta** — fica guardado (1 por vez; coletar outro com um guardado deixa o item no chão) e aparece no HUD. Apertando **Espaço** fora do território, a cabeça volta ao ponto de saída do rastro e o loop fecha como conquista normal (claim, transferências e eliminações por captura incluídos). Dentro do território ou sem rastro aberto, não consome; a ativação resolve depois das colisões do tick, então morte já decidida não é salva pelo teleporte. Morrer perde o Retorno guardado.
- Nova mecânica **Recompensa pelo líder**: após 10 s de partida, quem tiver pelo menos 300 células e 25% a mais de território que o segundo lugar ganha uma **coroa** dourada sobre a cabeça (empate ou vantagem pequena: ninguém é coroado) e mini coroa no ranking. Quem eliminar o líder recebe **um coletável aleatório** na hora (Retorno vai guardado; se já tiver um, sorteia outro) e **+1 vida garantida** se estiver faltando (teto de 4), com notificação e partículas douradas.
- Bots coletam o Retorno com prioridade, ativam sob ameaça ou com rastro longo e inimigo perto, e tratam o líder coroado como alvo preferencial em hunt/intercept (evade/return continuam prioritários). No LAN, o host decide tudo: ativação do cliente vai como comando numerado (`return`), Retorno guardado e coroa viajam no snapshot em campos opcionais (`ret`/`leader`) — cliente/host antigos não quebram.
- Versão 1.6.6 → **1.7.0** (feature nova: MINOR +1 e PATCH 0, pela regra de versionamento).
- Verificação: `pytest` **297 passed** (11 novos em `tests/test_return_and_bounty.py`: coleta guardada sem empilhar, ativação fechando claim, não consome em casa, não salva morte decidida, raridade/teto no spawn, bot ativando sob ameaça, regras da coroa, recompensa com item e vida, sincronização LAN de Retorno e coroa), boot headless de 6 s sem crash, screenshots do item/HUD, do retorno fechando território e do líder coroado conferidas.

## 1.6.6 (2026-12-12)

### Botão de Créditos quadrado, com design próprio
- O botão de Créditos virou um **quadro quadrado** (56×56) com design único e personalizado no canto inferior direito: placa de gradiente azul-marinho com faixa de brilho no topo, moldura dourada em camadas (borda grossa, filete interno e rebites nos cantos), sombra e o ícone "?" grande e centralizado com sombrinha — peça desenhada para o jogo, sem copiar o formato circular original nem o retangular dos botões do menu. O Desenhar Skin voltou para perto dele (mesma base, folga de 16 px) e o ícone de autosave subiu para não encostar no quadro; nenhum dos três se sobrepõe, nem no pico do pulso.
- Comportamento preservado: pulso de coração só nos primeiros 5 segundos da sessão (escalando o quadro inteiro sem distorcer), brilho dourado sutil persistente atrás do quadro, hover com placa mais clara e moldura acesa, afundamento ao clicar, modal de Créditos intacto (conteúdo, ESC/clique fora/X, bloqueio dos botões de trás) e botão inerte com painel aberto. Legível nos 4 temas de interface.
- Versão 1.6.4 → **1.6.6** (correção de design: PATCH +2, pela regra de versionamento).
- Verificação: `pytest` **286 passed** (geometria do botão atualizada em `tests/test_credits.py`), boot headless de 6 s sem crash, screenshots do menu (repouso com brilho e autosave, pico do pulso), do modal e de tema alternativo conferidas.

## 1.6.4 (2026-12-12)

### Rastro e território herdam as cores da skin personalizada
- A cor do jogador com skin personalizada era a **média** dos pixels pintados: desenho vermelho + roxo virava rosa-choque no rastro e no território, uma cor que não existe no personagem. Agora primária é a cor **mais frequente** do desenho e secundária a **segunda mais frequente** (`dominant_skin_colors` em `src/ui/skin_editor.py`, reusado pela seleção de skins e pela prévia do editor, que continua fiel à partida): território na primária escurecida (-35), rastro em 3 passadas (secundária do desenho, primária, núcleo +50), minimapa/ranque/HUD na mesma cor da entidade. Empate de frequência desempata pela cor mais saturada; desenho de uma cor só mantém secundária = primária -50. Redesenhar e jogar de novo já usa a cor nova (a seleção relê o arquivo), sem reiniciar o jogo. Bots, skins padrão e LAN inalterados.
- Versão 1.6.2 → **1.6.4** (correção/melhoria de comportamento: PATCH +2, pela regra de versionamento).
- Verificação: `pytest` **286 passed** (6 novos em `tests/test_custom_skin_colors.py`), boot headless de 6 s sem crash, screenshots antes/depois em partida com desenho vermelho/roxo conferidas.

## 1.6.2 (2026-12-12)

### Botão de Créditos redesenhado no padrão visual do jogo
- O botão circular "?" parecia um selo genérico fora da identidade visual. Agora é o botão retangular **"? CRÉDITOS"** (172×40) no canto inferior direito, alinhado na fileira do Desenhar Skin (que deslocou-se para a esquerda; ícone de autosave segue logo acima, sem sobreposição nem no pico do pulso), reusando o sistema visual existente: sprite amarelo do UI Pack (`ui.btn_yellow`/`ui.btn_yellow_hover`, o mesmo do "Como Jogar" — informação/ajuda), sombra e rótulo com sombrinha igual aos botões principais, gloss e leve subida no hover, afundamento ao clicar; sem o sprite, cai para o `draw_button` azul-marinho/dourado do Desenhar Skin.
- Comportamento preservado: pulso de coração só nos primeiros 5 segundos da sessão (escalando o botão inteiro sem distorcer), brilho dourado sutil persistente no formato retangular, modal de Créditos intacto (conteúdo, ESC/clique fora/X, bloqueio dos botões de trás) e botão inerte com painel aberto. Legível nos 4 temas de interface.
- Versão 1.6.0 → **1.6.2** (correção de design: PATCH +2, pela regra de versionamento).
- Verificação: `pytest` **280 passed** (geometria do botão atualizada em `tests/test_credits.py`), boot headless de 6 s sem crash, screenshots antes/depois do menu (pulso e repouso com autosave), do modal e dos temas Natalino e Arte conferidas.

## 1.6.0 (2026-12-12)

### Botão de Créditos na tela inicial
- Novo botão circular "?" no canto inferior direito do menu principal (o botão Desenhar Skin deslocou-se para a esquerda e o ícone de autosave fica logo acima — nenhum dos três se sobrepõe), com feedback de hover e clique e legível nos 4 temas de interface. O glifo "?" existe nas fontes Kenney (conferido por renderização); o X de fechar é desenhado com linhas, porque o glifo da fonte parece um H.
- Pulso de coração temporário só na abertura do jogo: batimento rítmico (tum-tum, ~1 ciclo/s) por 5 segundos (`CREDITS_PULSE_MS` em `src/ui/credits.py`), depois para e não volta durante a sessão — nem ao retornar ao menu após uma partida, porque o início da sessão é guardado no `MainMenu`, criado uma vez em `main.py`. Brilho sutil animado persiste enquanto a tela inicial estiver visível.
- Modal de Créditos sobre o menu (ESC, clique fora ou botão X fecha; botões e atalhos de trás ficam bloqueados enquanto aberto): desenvolvedor principal em destaque ("Walter Henrique <whsv>"), equipe do Grupo 9 (CIn/UFPE) com contribuições, data da apresentação fixa (11/12/2026), data da última atualização (`LAST_UPDATE_DATE` em `src/config/game_config.py`, atualizar a cada nova versão) e versão do jogo. Lista de participantes editável em `TEAM`, no topo de `src/ui/credits.py`.
- Verificação: `pytest` **280 passed** (8 novos em `tests/test_credits.py`), boot headless de 6 s sem crash, screenshots do menu com o botão (pulso + autosave) e do modal nos temas Padrão e Natalino conferidas.

## 1.5.0 (2026-12-12)

### Memória persistente e autosave (progresso/)
- Nova pasta local `progresso/` (no `.gitignore`, criada na inicialização com arquivos padrão se não existir, escrita atômica, tolerante a arquivo corrompido/ausente): `recorde.json` (recorde de território + estatísticas da partida do recorde — nível, eliminações, mortes, células conquistadas, vitória), `nivel_atual.json` (nível atual e último conquistado da campanha) e `skin_personalizada/custom_skin.png` (desenho do editor, id 99).
- Recorde atualiza automaticamente ao ser batido; nível salva automaticamente a cada avanço (vitória solo, Próximo Nível e escolha na seleção) e o jogo abre no nível salvo. Ícone clássico de autosave (disquete desenhado com primitivas) no canto inferior direito por ~2 segundos a cada salvamento automático, sem bloquear o gameplay; salvar de novo reinicia o tempo.
- Compatibilidade: `territorio_save.json` continua válido (tema, volume, skin escolhida) e é a fonte da migração — sem `progresso/`, recorde e nível antigos são aproveitados. A skin antiga em `assets/sprites/players/custom_skin.png` migra para `progresso/skin_personalizada/` (fonte da verdade de editor, card PERSONALIZADA e prévia); o caminho antigo vira espelho sincronizado para o sprite_manager carregar em partida. Sem desenho válido, fallback seguro para a skin padrão.

### Correções: game over 0.0% e recorde preso em 100%
- Game over/ranque mostravam sempre **0.0%**: a porcentagem era relida da grade depois de o território do eliminado ser transferido/limpo. Agora a porcentagem real (1 casa decimal) é congelada no instante da eliminação definitiva/fim da partida — derrota, vitória/último sobrevivente, solo e LAN (host envia o valor congelado no snapshot; cliente não relê a grade local).
- Recorde do menu preso em **100%**: o `territorio_save.json` versionado trazia `high_score: 100.0` (todo clone nascia com recorde impossível) e a derrota zerada nunca atualizava. Arquivo corrigido para `0.0`; sem salvamento o recorde começa em **0.0%** e o menu sempre exibe o recorde real salvo. Unidade padronizada em todo o caminho: **porcentagem de 0 a 100** (`ownership_percent`, `score_percent`, `recorde_percent`), sem multiplicar por 100 duas vezes.
- Verificação: `pytest` **272 passed** (19 novos em `tests/test_progresso_autosave.py`), boot headless de 6 s sem crash, screenshots de menu com recorde real, game over com porcentagem real e ícone de autosave conferidas.

## 1.4.5 (2026-12-10)

### Atualização de assets e documentação (2026-12-11)
- Novo background do menu do Tema Natalino: `assets/sprites/backgrounds/interface_natal.png` substituído pela arte PaperWorld de Natal (convertida para PNG válido, 1600×900), mantendo o nome do arquivo e sem alteração em `assets/data/sprites.json`. Galeria do README atualizada (`docs/images/menu_natalino.jpg`).
- Captura de gameplay multiplayer com 2 jogadores humanos adicionada ao README (`docs/images/multiplayer-lan-2-jogadores.png`), com o detalhe de que o multiplayer funciona entre 2 computadores diferentes, através do IP do host, e também em um único computador (host e cliente na mesma máquina, como na captura via `127.0.0.1`).
- Verificação: `pytest` **165 passed**, boot headless de 6 s sem crash, screenshot do menu natalino com o novo background conferida.

### Tema Arte (GIF) e renomeação do tema Atual
- Quarta opção em Configurações → Configurações de Interface: **Arte (GIF) - mapa do Brasil em papel, arte única** — a mesma arte do tema Atual, em GIF animado (`bg.menu_gif` → `menu_paperworlds.gif`, 49 frames); o tema Atual continua com o JPG estático (`bg.menu`). Se o GIF faltar, o menu cai no JPG estático sem crash.
- Renomeação: "Tema Atual" passa a **Arte - mapa do Brasil em papel, arte única** (a chave `atual` não muda; saves antigos continuam válidos). Persistência em `save.json` (`interface_theme`) pelo mecanismo existente; `show_bg=True` também no novo tema.
- Selo de versão desenhado dentro da arte do mapa do Brasil atualizado de "v1.3.41" para **"v1.4.5"** no JPG (`menu_paperworlds.jpg`) e em todos os 49 frames do GIF, preservando dimensões (1344×756 / 900×506), durações e loop infinito.
- Verificação: `pytest` **165 passed** (12 testes novos em `tests/test_arte_gif_theme.py`), boot headless sem crash, screenshots do menu nos 4 temas conferidas (2 frames distintos do GIF para provar a animação).

## 1.4.4 (2026-12-10)

### Seleção exclusiva de cores no multiplayer LAN
- Lobby LAN ganha fileira com as 10 cores dos personagens (`SKINS`): cada jogador escolhe a sua antes da partida (clique ou teclas 1–0), com a própria destacada (borda dourada + check), ocupadas marcadas com X e lista de jogadores com bolinha na cor de cada um.
- Exclusividade validada pelo host (não só na UI): `LanServer.request_skin()` decide sob lock por ordem de chegada — primeiro vence, o outro mantém a cor anterior; troca libera a anterior; saída/desconexão libera a cor (a entrada some do mapa e o host retransmite o lobby).
- Join com cor ocupada não é rejeitado: o host atribui a primeira cor livre e informa no `welcome`; cliente pede troca via mensagem `skin` e só aplica quando o `lobby_state` confirmar. 10 cores para no máximo 8 jogadores, então sempre há cor livre.
- Início da partida usa as cores escolhidas (`_init_lan_players` + desempate final anti-duplicata); bots nunca usam cor de humano (`_spawn_bots` evita humanos e bots existentes — corrigida duplicata no preenchimento incremental) e, se necessário, são recoloridos em `_init_lan_players`.
- Verificação: `pytest` **153 passed** (10 testes novos em `tests/test_lan_color_selection.py`), boot headless sem crash, screenshots do lobby (host/cliente) conferidas.

## 1.4.3 (2026-12-10)

### Tema Natalino reimplementado
- Terceira opção em Configurações → Configurações de Interface: **Tema Natalino**, ao lado de Padrão e Atual; persistência em `save.json` (`interface_theme`) pelo mecanismo existente.
- Assets recuperados da versão antiga: `interface_natal.png` (menu), `selecao_natal.jpeg` (seleção de skin), `vitoria_natal.jpeg` (vitória), `eliminado_natal.jpeg` (game over) e `fundo_natal.jpeg` (arena, registrado como `bg.game`); registrados em `assets/data/sprites.json` (`bg.menu_natal`, `bg.select`, `bg.gameover`, `bg.victory`, `bg.game`) com fallback em `src/config/sprite_config.py`.
- Neve caindo (`draw_snow`) restaurada em menu, HUD e telas; paleta natalina (painéis verde-escuro/borda vermelha) em `get_palette()`; fallback seguro — sem o asset natalino o menu cai no fundo procedural, sem crash.
- `toggle_bg()` (botão Background): de Natalino volta para Padrão; de Padrão vai para Atual.
- Verificação: `pytest` **143 passed** (9 testes novos em `tests/test_christmas_theme.py`), `pyflakes` limpo, boot headless sem crash, screenshots dos 3 temas conferidas.

## 1.4.2 (2026-12-08)

### Versão e Documentação
- Atualizada a versão do jogo para `1.4.2` em `src/config/game_config.py`, `README.md` e `CHANGELOG.md`.
- Revisão e alinhamento da documentação com o estado atual do código-fonte.

### Auditoria completa de lógica de jogo — fases 1 a 7 (2026-12-10)
- **Multiplayer LAN (fase 1):** corrigida a causa raiz — o host nunca enviava a grade de território ao cliente. Snapshot autoritativo a ~20 Hz (diff RLE, grade completa na 1ª transmissão) com nomes, cores, placar, power-ups e fim de partida. Formatos FFA **1v1 (2), 2v2 (4) e 4v4 (8)** — até 8 jogadores simultâneos; lobby com escolha de formato (`F`) e bots (`B`); `sanitize_nickname()` única (máx. 16 caracteres).
- **Estabilização (fase 2):** corrigido `NameError` em `_finish()` (variável `winner` inexistente) que quebrava toda vitória/derrota; vitória por ≥ 99,5% ou último sobrevivente; resumo pós-partida top 5; revanche volta ao lobby sem fechar sockets.
- **Temas de interface (fase 3):** Configurações → Configurações de Interface (`Tema Padrão` padrão, `Tema Atual`); persistência em `save.json`; corrigido `KeyError` de "Multijogador (LAN)" em `btn_styles`.
- **Defeitos visuais e coletáveis (fase 4):** rótulos que transbordavam, títulos sobrepostos e botão com retângulo zero corrigidos; humano remoto passou a coletar power-ups (host envia `fx`, cliente aplica); ímã não arrasta item para fora da arena.
- **Progressão (fase 6):** campanha começa no nível 1 (DF); "Próximo Nível" avança na ordem crescente (1 DF → 27 Amazonas); "Jogar Novamente" repete o nível; vitória no 27 encerra a campanha.
- **Auditoria fase 7:** próprio rastro **não mata** (regra do Paper.io); claim pinta a trilha fina e o flood exclui o halo externo; ponte de claim não atravessa terra inimiga; respawn encontra bolsos pequenos; claim rápido não é mais descartado; ressincronização de grade por gap de sequência; desconexão vira eliminação real; timeout de heartbeat de 5 s; `shutdown()` antes de `close()` nos sockets LAN; bots com amostragem uniforme, retorno preferindo o próprio território, evade com lookahead 28 e sem reversão de 180°; toque de direção vence a tecla segurada.
- **Verificação:** `pytest` **134 passed** (24 testes novos), `pyflakes` limpo, boot headless de 6 s sem crash. Detalhes em `AUDITORIA_CORRECAO.md` (seções Fases 1–7).

## 1.4.0 (2026-12-07)

### Áudio e Música
- Adicionadas trilhas sonoras dedicadas para o menu principal (`music_menu.ogg`) e para as partidas (`music_jogo.ogg`).
- Atualizada a barra inferior direita de controle de som para exibir `[+]` no atalho de aumentar volume (`[M] Mutar | [-] Diminuir | [+] Aumentar`).

### Interface, Temas e Controles
- Adicionado suporte ao **Tema Natalino** e **Tema Padrão** na tela de Configurações, com marcador circular do tema ativo e ícone vetorial de árvore de Natal sem sobreposição de texto.
- Reposicionadas as legendas de atalhos do Menu Principal e da Seleção de Personagem para o canto inferior esquerdo.
- Separados os controles na tela de Escolha de Personagem: **Setas** navegam apenas entre personagens, enquanto **`D`** retrocede e **`E`** avança na seleção de nível/estado.
- Removido caractere Unicode sem suporte na fonte (`✓`) e substituído por indicador vetorial.

## 1.3.23 (2026-12-01)

### Desempenho e Memória
- Renderização do mapa e Eagle View migrada para superfícies 32-bit cacheadas (`surfarray.blit_array`) atualizadas apenas no `dirty_bbox` quando o grid muda (ganho de **3,0×** no tempo total de frame e **8,9×** na média de `update()`).
- Grade `World` migrada para `numpy.ndarray` (`int16`/`uint8`), vetorizando `transfer_owner`, `clear_owner` e `claim_enclosed_area`, e pré-calculando segmentos do contorno do estado (`_outline_segs`).
- Cache de superfícies no `HUD` (barra superior, ranking, painel `COLETADOS`, badge, minimapa, pausa, escudo), nos menus (`MainMenu`, `SkinSelect`, `GameOverScreen`), nas entidades (`_glow_cache`, `_tag_surf`) e culling de viewport em partículas, itens e entidades.
- `main.py` alterado de `clock.tick_busy_loop(FPS)` para `clock.tick(FPS)` (reduz uso ocioso de CPU) e adicionado `GameSession.cleanup()` ao sair da partida.

### Assets, Sprites e Áudio
- Corrigido `_ROOT` em `assets.py` e `audio.py` (subia 3 níveis em vez de 2), restaurando o carregamento das fontes `Kenney Future` e de todos os 6 arquivos `.ogg` em `assets/audio/`.
- Corrigidos os caminhos dos power-ups em `sprites.json` e `sprite_config.py` de `.png` para `.svg`, adicionando `sprite_manager.is_real()` e `get_tinted_rotated()`.
- Criados sprites SVG coesos: `player_default.svg`, `bot_default.svg`, `magnet.svg` e `star.svg`.
- Integrados botões Kenney UI (`ui_kenney/green` e `yellow`) nos menus e SFX completos (`claim`, `claim2`, `kill`, `death`, `powerup`, `bomb`, `shield_hit`, `respawn`, `tap`, `switch`) em toda a partida.

### Mecânicas, IA e Correções de Bugs
- Corrigido crash ao pressionar seta direita (`K_RIGHT: DIR_RIGHT` em `player.py`) e tratamento de exceções no loop de `main.py`.
- Novo coletável **`ÍMÃ` (`PU_MAGNET`)**: atrai itens próximos (`240 px`) e amplia o fechamento rápido de trilha (`1,6×`) para Player e Bots.
- Corrigido **`EXPANSÃO` (`PU_SIZE_UP`)** para Player e Bots: escala visual suave (`_vis_radius`), hitbox/alcance de corte (`head.radius + 2`) e restauração limpa ao expirar ou morrer.
- Auto-fill de território fiel ao Paper.io (`find_enclosed_territory_holes` + flood-fill por scanline) fechando quaisquer lacunas internas no perímetro conquistado.
- IA dos bots aprimorada: avaliação dinâmica de perigo (distância do inimigo vs. distância até casa), caça ao ponto mais próximo da trilha inimiga e retorno de longo alcance.

## 1.3.22 (2026-12-01)

### Conquista de territorio
- Bug critico NumPy: mascara `uint8` em `claim[mask]=1` era tratada como indexacao inteira, nao boolean — interior quase nao pintava.
- Barreira da trilha espessada; ponte aos endpoints ate 32 celulas com caminho completo.
- Flood com parede = trilha + territorio proprio; trilha sempre vira do dono (conexao com base).
- Fechamento de buracos em varias passagens.

## 1.3.21 (2026-12-01)

- Dificuldade fixa no maximo: perfil facil/medio removidos; bots sempre usam `dificil` (+ evolve por nivel).
- Sistema de vidas: 4 vidas para player e bots; perde 1 por morte; 0 vidas = eliminado permanente / GAME OVER do player.
- HUD: coracoes/vidas do player na barra superior; ranking mostra vidas restantes.

## 1.3.20 (2026-11-30)

- Removida a mecanica Titulo do Predador (badge, stats, notificacao, texto de ajuda e game over).
- Minimapa sempre ativo na partida (independente de kills).
- Minimapa mais leve: passo 16, menos Surfaces e sem painel Predador.

## 1.3.19 (2026-11-30)

### Recursos
- Contadores individuais de coleta do player (`PowerUpManager.collected_counts`) + painel HUD "COLETADOS".
- Mapa com **75% da area** da grade 882×882 (escala linear √0.75 → 764×764 células).
- Mais spawners: `PU_MAX_ITEMS=14`, lote de 2 a cada 2.6s, seed inicial, separação mínima e só em área jogável.

### Arquivos
- `src/config/game_config.py`, `src/systems/powerups.py`, `src/core/game.py`, `src/ui/hud.py`

## 1.3.18 (2026-11-30)

### Captura de territorio (auditoria)

Diagnostico:
- Scanline isolada falhava quando a trilha nao formava poligono geometrico fechado contra o territorio (ponte curta / borda do mapa).
- Flood so com barreira vazava em gaps; flood com territorio proprio sem bbox apertado gerava ilhas falsas.
- `apply_arena_polygon` com `point_in_polygon` por celula travava o carregamento (O(celulas x arestas)).

Correcao:
- Novo modulo `src/systems/territory_fill.py` (NumPy): flood exterior local (parede = trilha + territorio do dono + nao-jogavel) unido a scanline do poligono e fechamento de buracos de 1 celula.
- `World.claim_enclosed_area` delega a essa camada; Pygame continua so na renderizacao/input.
- Arena do estado gerada por scanline NumPy (~20ms em vez de travar).

Bibliotecas avaliadas: OpenCV (pesado), Shapely (vetorial continuo), Pillow (imagem), NumPy (escolhido — ja dependia, mascaras discretas).

### Testes
- Retangulo com retalho inimigo: 0 scraps.
- Poligono irregular e capturas consecutivas: ok.
- Territorio alheio distante preservado.
- Carregamento de estado < 30ms na maquina de teste.


## 1.3.17 (2026-11-29)

- Deslize na barreira segue o contorno do estado (não a grade em escada). Sem salto e sem inversão de lado.
- Sai da parede só quando o movimento aponta para dentro e há folga.
- Conquista pinta o polígono fechado da trilha por scanline: interior completo, sem retalho inimigo e sem buraco.
- Documentação reescrita: README, arquitetura, bibliotecas, esquema atômico e diagramas em `docs/`.

## 1.3.16 (2026-11-29)

### Correção de bugs, otimização de desempenho e melhoria de física

**BUG 1 — Preenchimento do território (desempenho)**
- `claim_polygon` levava até 37ms para áreas grandes, causando hitch visível a 60 FPS.
- Causa: `wall_paint = bytearray(total_cells)` alocava 777 kB por chamada; `barrier_base`
  re-rasterizava toda a trilha uma segunda vez.
- Correção em `world.py`:
  - `self._buf_c` pré-alocado no `__init__` como terceiro buffer reutilizável.
  - `barrier_base` capturado como `set(barrier)` antes do `_seal_diagonal_gaps`,
    eliminando a re-rasterização completa.
  - Resultado: claim grande (180 pontos) caiu de **37ms → 4ms** (melhoria de 8×).

**BUG 2 — FPS estável a 60**
- `main.py` trocou `clock.tick(FPS)` por `clock.tick_busy_loop(FPS)`.
  Em Windows/Linux com scheduler de 15ms, o busy-loop garante precisão de ±0.5ms
  em vez dos ±15ms do tick convencional.
- O passo fixo de simulação (`TARGET_DT = 1/60`) e o acumulador `_sim_acc`
  já estavam corretos; a única mudança foi no temporizador do frame.
- 1000 passos consecutivos de simulação validados sem NaN, Inf ou OOB.

**BUG 3 — Multithreading para claim assíncrono**
- Classe `_ClaimTask` em `game.py`: executa `claim_polygon` em thread daemon separada.
- Estratégia segura: a thread trabalha sobre uma CÓPIA dos `trail_points`;
  `_join_pending_claim()` é chamado no início de cada `update()` ANTES de qualquer
  leitura do grid — garante consistência de dados entre frames.
- Nunca há dois claims simultâneos: um novo claim só inicia após o anterior terminar.
- Threshold: trilhas com < 60 pontos são executadas sincronamente (overhead de thread
  > ganho para claims pequenos).
- Race condition verificada: dois claims sequenciais via threads distintas não
  corrompem o grid nem os `_counts`.

**BUG 4 — Efeito serrote na barreira**
- Duas causas raiz identificadas e corrigidas:

  Causa A — `_clearance_ok` oscilava `slide_sign` entre 0 e ±1 a cada frame:
    - `_clearance_ok` verificava 4px de folga em 4 direções; na borda, ora passava
      ora não passava, alternando `slide_sign` e consequentemente a velocidade
      efetiva entre 155px/s e 232px/s — oscilação de 5px por frame.
    - Substituído por `_near_wall` com **histerese**: `slide_sign` só é liberado
      quando o personagem se afasta ≥ `SLIDE_RELEASE_PX = 10px` da parede.
    - `_slide_motion` só chama `_nudge_inward` quando a posição final é
      genuinamente inválida — não em todo frame (antes causava oscilação de 3px).
    - Resultado: **0.000px de oscilação** nas 4 bordas (era 5px).

  Causa B — `Trail.add_point` adicionava pontos em zigue-zague próximo à borda:
    - Novo filtro em `trail.py`: descarta pontos com deflexão > `_MAX_DEFLECT_DEG=45°`
      quando a distância ao anterior é < `_JITTER_DIST=6px`.
    - Pontos distantes (mudanças legítimas de direção) nunca são filtrados.
    - Trilha suave e contínua sem serrilhado visual.

## 1.3.15 (2026-11-28)

### Suavização de pontas agudas nos mapas dos estados do Brasil

**Problema:** O personagem e os bots ficavam presos nas pontas de agulha dos
contornos geográficos dos estados (ângulos < 30°, largura de passagem < 18px).
Foram identificados dois tipos distintos de ângulos problemáticos:

- **Tipo A — Pontas geográficas genuínas:** segmentos longos (>30px) que se
  encontram em ângulo agudo real (ex: litoral do ES, ponta nordeste do RN).
  Causam travamento físico do personagem.
- **Tipo B — Micro-zigue-zagues de quantização:** artefatos dos dados geográficos
  projetados — vértices com segmentos de 1–10px que parecem agudos mas são ruído.
  Travam qualquer algoritmo de chanfro iterativo pois cada chanfro cria novos
  micro-ângulos.

**Correções implementadas em `brazil_maps.py`:**
- Pipeline de suavização em dois estágios aplicado em `state_arena_polygon()`:
  1. `_simplify_ring()`: elimina micro-segmentos (< 10px) por substituição pelo
     ponto médio. Remove o ruído de quantização sem distorcer a forma do estado.
  2. `_chamfer_ring()`: chanfro single-pass nos vértices genuinamente agudos
     (< 30°). Substitui cada vértice por dois pontos de recuo (24px), criando um
     segmento de chanfro de ~47px — largura >> 18px mínima para o personagem.
- Variação de área: < 0.1% em todos os 27 estados (imperceptível visualmente).
- Formato dos estados preservado: apenas pontas de agulha recebem chanfro.

**Correções implementadas em `world.py`:**
- Novo método `_outline_axes_smooth()`: ao calcular a tangente de deslize em
  contornos de estado (máscara), interpola a tangente entre os dois segmentos
  adjacentes quando o personagem está próximo (< 48px) de um canto agudo (< 40°).
  Isso suaviza a mudança de direção do deslize ao redor das pontas, eliminando
  o "enganchamento" mesmo quando a geometria do contorno ainda tem cantos agudos
  residuais.
- `_get_wall_axes()` passa a chamar `_outline_axes_smooth()` em vez de
  `_outline_axes()` para contornos de estado.

**Resultado:**
- Personagem e bots deslizam suavemente ao longo de pontas e cantos em todos os
  27 estados do Brasil.
- Nenhum estado perde mais de 0.5% de área após o chanfro.
- As mecânicas de colisão, conquista e velocidade de deslize (1.5×) permanecem
  intactas.

## 1.3.14 (2026-11-28)

### Aprimoramento do sistema de conquista, delimitação e preenchimento de territórios

**Causa raiz corrigida (bug D17):**
O método `claim_enclosed_area` em `world.py` usava um único `wall` buffer para
bloquear simultaneamente o flood exterior e delimitar o interior a ser pintado.
Quando o jogador percorria o mesmo caminho pela segunda vez, o `_seal_diagonal_gaps`
adicionava à barreira células externas ao polígono (a 100–107% do raio), pois o
território existente ao redor as tornava elegíveis para selamento diagonal.
Essas células externas ficavam com `wall=1` no flood exterior, isolando-as
artificialmente do espaço externo — e sendo capturadas indevidamente.

**Correções implementadas em `world.py`:**
- Separação de dois buffers de bloqueio com responsabilidades distintas:
  - `wall_flood`: usado para o flood exterior; contém apenas barreira de trilha +
    células não-jogáveis. NÃO inclui `owner==owner_id` nem células extras do `_seal`.
    Para isso, a barreira base (sem seal) é recalculada apenas para o flood.
  - `wall_paint`: contém barreira completa (com seal+bridge) + território existente
    do dono, usado internamente para consistência da área fechada.
- O critério de pintura passou a ser exclusivamente `not reach[i]` (flood exterior):
  uma célula é capturada se e somente se o flood exterior não a alcança.
  O antigo critério `in_barrier` foi removido — ele capturava células que o
  `_seal_diagonal_gaps` adicionou fora do polígono na 2ª passagem.
- `claim_enclosed_area` passa a ser idempotente: reclamar a mesma área duas vezes
  retorna 0 e não altera o grid nem os `_counts`.

**Garantias do novo sistema:**
- 100% de preenchimento interno sem nenhum buraco.
- Zero captura de células externas (flood não vaza).
- Território adversário dentro da área fechada é sempre eliminado.
- Conquistas consecutivas e sobrepostas são estáveis.
- `grid` e `_counts` permanecem sincronizados após qualquer número de conquistas.
- Comportamento idêntico para jogador humano e todos os bots.

## 1.3.13 (2026-11-28)

### Correção definitiva do sistema de barreiras

**Causa raiz corrigida:**
O método `_motion_step` em `world.py` apresentava três falhas críticas:
1. `_nudge_inside` podia deslocar a entidade para posições inválidas (fora da área jogável),
   causando catapultagem e teletransporte.
2. O algoritmo `_walk` usava passo de 1,25 px — grande demais para precisão em cantos,
   causando travamentos e atravessamentos na máscara.
3. Não havia clamp final garantindo que a posição resultante fosse sempre válida.

**Correções implementadas em `world.py`:**
- Reescrita completa do sistema de movimentação (`resolve_motion`).
- `_walk_safe`: passo de 1,0 px + busca binária precisa (10 iterações) para encontrar
  exatamente o limite da barreira sem cruzá-lo.
- `_nudge_inward`: empurra levemente para dentro da área jogável sem nunca atravessar
  para o lado oposto da barreira.
- `_clamp_to_playable`: busca binária no segmento origem→destino garante que a posição
  final seja SEMPRE válida; último recurso retorna a origem.
- Separação clara entre `_rect_axes`, `_rect_axes_v` e `_outline_axes` para resolver
  corretamente a tangente/normal em cantos retangulares e contornos de estado.
- Ausência de qualquer `_push_inside` agressivo que era a fonte das catapultagens.

**Correções implementadas em `game.py`:**
- Multiplicador de velocidade 1,5× aplicado quando `slide_sign != 0` (entidade em
  contato com a barreira) antes de chamar `resolve_motion`.
- Velocidade retorna ao valor base (1,0×) automaticamente quando `slide_sign == 0`.
- Importação de `WALL_SLIDE_SPEED_MULT` do `world.py`.

**Resultado:**
- Barreira completamente intransponível para jogador e bots.
- Deslize suave a 1,5× a velocidade normal ao encostar na parede.
- Velocidade normalizada ao afastar da parede.
- Nenhuma catapultagem, teletransporte ou eliminação indevida por colisão com barreira.
- Funciona para mapa retangular e para contorno de estado (máscara poligonal).

## 1.3.12 (2026-11-28)

(versão sem changelog — ver estado do repositório)

## 1.3.11 (2026-11-28)

- Mapa: largura e altura * 1,5 (588 -> 882 celulas, 5292 px). Area * 2,25.
- Conquista: interior fechado absorve retalhos inimigos e vazios (propriedade real da grade).
- Respawn rejeita territorio ocupado, mascara invalida e posicao sobre outro personagem. Sem espaco: GAME OVER so daquele personagem.
- Menu "Tela Cheia" alem de F11 / Alt+Enter, sem reiniciar a partida.
- Menos alocacao no flood (buffers reutilizados) e menos retangulos no minimapa e na visao de aguia.
- Threads: nao aplicadas no mapa. O estado e mutavel e o GIL do CPython nao acelera o flood em Python puro sem risco de corrida.

## 1.3.10 (2026-11-27)

- Sem espaco livre para renascer: GAME OVER apenas para aquele personagem (player ou bot).
- Bots sem espaco ficam permanentemente fora (`permanent_out`).
- Fullscreen: F11 ou Alt+Enter.
- Area do mapa * 1,5 (588x588 celulas, 3528 px).

## 1.3.9 (2026-11-27)

### Ressurreicao
- Regra fixa `RESPAWN_CLEAR_RADIUS_CELLS = 4`: so renasce se houver um disco de celulas jogaveis e sem tinta com esse raio.
- `RESPAWN_SEED_RADIUS_CELLS = 4` define o territorio inicial apos renascer.
- Sem espaco livre suficiente, o personagem nao renasce ate abrir area vazia (ou ate a partida terminar em 100%).

### Preenchimento de territorio
- Preenchimento tipo tinta para qualquer forma plana (curva, circular, irregular).
- Trilha mais grossa, flood local e passagem extra para fechar buracos internos.

### Performance
- Removidas superficies do mapa inteiro no desenho da borda (principal causa de travadas).
- Territorio e void desenhados em faixas horizontais.
- Movimento em um unico passo por frame; simulacao com timestep fixo a 60 Hz.

### Movimento
- Player e bots podem virar 180 e voltar pelo mesmo caminho.
- Deslize na barreira solta quando a direcao deixa a parede.

### Limpeza
- Imports nao usados removidos.
- Comentarios padronizados no estilo simples `# Comentario` (sem barras ASCII).
- Codigo morto de `update_position` removido.

### Identidade
- Nome do jogo: PAPERWORLDS em titulo, menus e HUD.

---

## 1.3.8 (2026-11-27)

- Mapa com 4x a area (480x480 celulas, 2880x2880 px).
- Timestep fixo a 60 FPS.
- Desgrudar da barreira facilitado.

## 1.3.7 (2026-11-27)

- Deslize na barreira mais estavel (menos inversao de lado).

## 1.3.6 (2026-11-27)

- Roubo de territorio ao eliminar adversario.
- Deslize na barreira real do mapa.
- Marcador visual do jogador (circulo + seta, 2 s).
- Cap de 60 FPS e renomeacao para PAPERWORLDS.

## 1.3.5

- Mapa dos estados em escala maxima.
- Ressurreicao em celulas nao pintadas ate 100% de dominio.

## 1.3.4

- Correcao da camera Visao de Aguia (segue o player e mostra trilhas).
- Contornos dos estados brasileiros alinhados ao geojson.

## 1.3.3

- Nickname flutuante sobre player e bots.
- Evolucao de dificuldade dos bots por fase.
- Correcao do preenchimento de area conquistada.

## 1.3.2

- Base TerritórIO Edição Brasil (refactor modular).
