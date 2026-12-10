# Responsabilidade:
# Centralizar todas as configurações visuais dos sprites do jogo.
# Define caminho, escala, dimensões, opacidade e parâmetros de animação
# para cada recurso identificado por uma chave intuitiva.
# Não contém lógica; apenas dados de configuração.
# Para adicionar um novo sprite: registre sua chave e configuração abaixo.

# Estrutura de cada entrada:
# "chave.identificador": {
#     "path"    : caminho relativo à raiz do projeto (None = fallback procedural)
#     "scale"   : multiplicador de escala (1.0 = tamanho original)
#     "width"   : largura final em px (None = mantém proporção via scale)
#     "height"  : altura final em px  (None = mantém proporção via scale)
#     "opacity" : 0–255 (255 = totalmente opaco)
#     "frames"  : número de quadros para sprites animados (1 = estático)
#     "fps"     : velocidade da animação em quadros/segundo
#     "loop"    : True = animação em loop, False = reproduz uma vez
# }

SPRITE_CONFIG: dict = {

    # Jogador
    "player.default": {
        "path":    "assets/sprites/players/player_default.svg",
        "scale":   1.0,
        "width":   None,
        "height":  None,
        "opacity": 255,
        "frames":  1,
        "fps":     0,
        "loop":    False,
    },
    "player.shield": {
        "path":    None,          # fallback: anel verde procedural
        "scale":   1.0,
        "width":   None,
        "height":  None,
        "opacity": 200,
        "frames":  1,
        "fps":     0,
        "loop":    True,
    },

    # Bots
    "bot.default": {
        "path":    "assets/sprites/bots/bot_default.svg",
        "scale":   1.0,
        "width":   None,
        "height":  None,
        "opacity": 255,
        "frames":  1,
        "fps":     0,
        "loop":    False,
    },

    # Power-ups
    "powerup.size_up": {
        "path":    "assets/sprites/powerups/size_up.svg",
        "scale":   1.0,
        "width":   32,
        "height":  32,
        "opacity": 255,
        "frames":  1,
        "fps":     0,
        "loop":    False,
    },
    "powerup.speed": {
        "path":    "assets/sprites/powerups/speed.svg",
        "scale":   1.0,
        "width":   32,
        "height":  32,
        "opacity": 255,
        "frames":  1,
        "fps":     0,
        "loop":    False,
    },
    "powerup.bomb": {
        "path":    "assets/sprites/powerups/bomb.svg",
        "scale":   1.0,
        "width":   32,
        "height":  32,
        "opacity": 255,
        "frames":  1,
        "fps":     0,
        "loop":    False,
    },
    "powerup.shield": {
        "path":    "assets/sprites/powerups/shield.svg",
        "scale":   1.0,
        "width":   32,
        "height":  32,
        "opacity": 255,
        "frames":  1,
        "fps":     0,
        "loop":    False,
    },
    "powerup.eagle": {
        "path":    "assets/sprites/powerups/eagle.svg",
        "scale":   1.0,
        "width":   32,
        "height":  32,
        "opacity": 255,
        "frames":  1,
        "fps":     0,
        "loop":    False,
    },
    "powerup.magnet": {
        "path":    "assets/sprites/powerups/magnet.svg",
        "scale":   1.0,
        "width":   32,
        "height":  32,
        "opacity": 255,
        "frames":  1,
        "fps":     0,
        "loop":    False,
    },

    # Efeitos
    "effect.explosion": {
        "path":    None,          # fallback: círculo procedural animado
        "scale":   1.0,
        "width":   None,
        "height":  None,
        "opacity": 220,
        "frames":  1,
        "fps":     0,
        "loop":    False,
    },
    "effect.particle": {
        "path":    None,          # fallback: círculo procedural
        "scale":   1.0,
        "width":   None,
        "height":  None,
        "opacity": 255,
        "frames":  1,
        "fps":     0,
        "loop":    False,
    },

    # Interface
    "ui.btn_blue": {
        "path":    "assets/sprites/ui/blue/button_rectangle_depth_gradient.png",
        "scale":   1.0,
        "width":   None,
        "height":  None,
        "opacity": 255,
        "frames":  1,
        "fps":     0,
        "loop":    False,
    },
    "ui.btn_green": {
        "path":    "assets/sprites/ui/green/button_rectangle_depth_gradient.png",
        "scale":   1.0,
        "width":   None,
        "height":  None,
        "opacity": 255,
        "frames":  1,
        "fps":     0,
        "loop":    False,
    },
    "ui.btn_green_hover": {
        "path":    "assets/sprites/ui/green/button_rectangle_depth_gloss.png",
        "scale":   1.0,
        "width":   None,
        "height":  None,
        "opacity": 255,
        "frames":  1,
        "fps":     0,
        "loop":    False,
    },
    "ui.btn_red": {
        "path":    "assets/sprites/ui/red/button_rectangle_depth_gradient.png",
        "scale":   1.0,
        "width":   None,
        "height":  None,
        "opacity": 255,
        "frames":  1,
        "fps":     0,
        "loop":    False,
    },
    "ui.btn_yellow": {
        "path":    "assets/sprites/ui/yellow/button_rectangle_depth_gradient.png",
        "scale":   1.0,
        "width":   None,
        "height":  None,
        "opacity": 255,
        "frames":  1,
        "fps":     0,
        "loop":    False,
    },
    "ui.btn_yellow_hover": {
        "path":    "assets/sprites/ui/yellow/button_rectangle_depth_gloss.png",
        "scale":   1.0,
        "width":   None,
        "height":  None,
        "opacity": 255,
        "frames":  1,
        "fps":     0,
        "loop":    False,
    },
    "ui.star": {
        "path":    "assets/sprites/ui/star.svg",
        "scale":   1.0,
        "width":   32,
        "height":  32,
        "opacity": 255,
        "frames":  1,
        "fps":     0,
        "loop":    False,
    },

    # Fundos
    "bg.menu": {
        "path":    None,          # fallback: gradiente procedural
        "scale":   1.0,
        "width":   None,
        "height":  None,
        "opacity": 255,
        "frames":  1,
        "fps":     0,
        "loop":    False,
    },
    "bg.menu_gif": {
        "path":    "assets/sprites/backgrounds/menu_paperworlds.gif",
        "scale":   1.0,
        "width":   None,
        "height":  None,
        "opacity": 255,
        "frames":  1,
        "fps":     0,
        "loop":    False,
    },
    "bg.game": {
        "path":    "assets/sprites/backgrounds/fundo_natal.jpeg",
        "scale":   1.0,
        "width":   None,
        "height":  None,
        "opacity": 255,
        "frames":  1,
        "fps":     0,
        "loop":    False,
    },
    # Fundos natalinos (mesmos caminhos de assets/data/sprites.json;
    # o JSON tem prioridade — isto só vale se ele falhar ao carregar)
    "bg.menu_natal": {
        "path":    "assets/sprites/backgrounds/interface_natal.png",
        "scale":   1.0,
        "width":   None,
        "height":  None,
        "opacity": 255,
        "frames":  1,
        "fps":     0,
        "loop":    False,
    },
    "bg.select": {
        "path":    "assets/sprites/backgrounds/selecao_natal.jpeg",
        "scale":   1.0,
        "width":   None,
        "height":  None,
        "opacity": 255,
        "frames":  1,
        "fps":     0,
        "loop":    False,
    },
    "bg.gameover": {
        "path":    "assets/sprites/backgrounds/eliminado_natal.jpeg",
        "scale":   1.0,
        "width":   None,
        "height":  None,
        "opacity": 255,
        "frames":  1,
        "fps":     0,
        "loop":    False,
    },
    "bg.victory": {
        "path":    "assets/sprites/backgrounds/vitoria_natal.jpeg",
        "scale":   1.0,
        "width":   None,
        "height":  None,
        "opacity": 255,
        "frames":  1,
        "fps":     0,
        "loop":    False,
    },
}

# Mapeamento de animações
# Estrutura preparada para futuras animações por spritesheet ou sequência.
# Cada entrada define o conjunto de quadros de um estado de animação.
ANIMATION_CONFIG: dict = {
    "player.idle": {
        "sprite_key": "player.default",
        "frames":     1,
        "fps":        0,
        "loop":       True,
    },
    "bot.idle": {
        "sprite_key": "bot.default",
        "frames":     1,
        "fps":        0,
        "loop":       True,
    },
    # Futuras animações:
    # "player.death": { "sprite_key": "player.death", "frames": 8, "fps": 12, "loop": False },
    # "powerup.collect": { "sprite_key": "effect.explosion", "frames": 6, "fps": 15, "loop": False },
}
