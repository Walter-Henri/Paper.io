# Pra que serve este arquivo:
# juntar num lugar só toda a configuração visual dos sprites do jogo.
# Aqui fica caminho, escala, dimensões, opacidade e animação de cada
# recurso, identificado por uma chave fácil de lembrar.
# Nada de lógica aqui dentro, só dado de configuração.
# Sprite novo? Registra a chave e a configuração dele aqui embaixo.

# Cada entrada tem esta cara:
# "chave.identificador": {   <- exemplo de entrada
#     "path"    : caminho a partir da raiz do projeto (None = fallback procedural)
#     "scale"   : multiplicador de escala (1.0 = tamanho de origem)
#     "width"   : largura final em px (None = a proporção vem do scale)
#     "height"  : altura final em px  (None = a proporção vem do scale)
#     "opacity" : de 0 a 255 (255 = opaco de vez)
#     "frames"  : quantos quadros tem o sprite animado (1 = parado/estático)
#     "fps"     : velocidade da animação, em quadros por segundo
#     "loop"    : True repete a animação; False toca uma vez só
# }   <- fecha a entrada

SPRITE_CONFIG: dict = {

    # jogador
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
        "path":    None,          # sem arquivo: desenha um anel verde procedural
        "scale":   1.0,
        "width":   None,
        "height":  None,
        "opacity": 200,
        "frames":  1,
        "fps":     0,
        "loop":    True,
    },

    # bots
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

    # power-ups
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

    # efeitos
    "effect.explosion": {
        "path":    None,          # sem arquivo: círculo procedural animado
        "scale":   1.0,
        "width":   None,
        "height":  None,
        "opacity": 220,
        "frames":  1,
        "fps":     0,
        "loop":    False,
    },
    "effect.particle": {
        "path":    None,          # sem arquivo: círculo procedural
        "scale":   1.0,
        "width":   None,
        "height":  None,
        "opacity": 255,
        "frames":  1,
        "fps":     0,
        "loop":    False,
    },

    # interface (UI)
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

    # fundos
    "bg.menu": {
        "path":    None,          # sem arquivo: gradiente procedural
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
    # fundos de Natal (mesmos caminhos de assets/data/sprites.json;
    # quem manda é o JSON — isto aqui só vale se ele falhar ao carregar)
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

# animações: como cada estado se monta
# Estrutura já deixada pronta pras animações futuras, via spritesheet ou sequência.
# Cada entrada diz quais quadros formam um estado de animação.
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
    # animações que ainda vão entrar:
    # ex.: "player.death": { "sprite_key": "player.death", "frames": 8, "fps": 12, "loop": False },
    # ex.: "powerup.collect": { "sprite_key": "effect.explosion", "frames": 6, "fps": 15, "loop": False },
}
