"""The commands anyone may run on the home (ADR 0020). A new one runs there only if listed."""

WEB: str = 'web'

WEB_COMMANDS: frozenset[str] = frozenset(
    {
        'alcorão',
        'animal',
        'anime',
        'bandeira',
        'bicho',
        'bíblia',
        'carro',
        'carta',
        'cerveja',
        'comida',
        'cr',
        'd20',
        'fato',
        'filme',
        'fipe',
        'game',
        'horóscopo',
        'hs',
        'jackpot',
        'jogador',
        'links',
        'lol',
        'lua',
        'mateus',
        'menu',
        'moeda',
        'mtg',
        'música',
        'oi',
        'placar',
        'pokémon',
        'pokémontcg',
        'puppy',
        'screener',
        'tabela',
        'time',
        'torá',
        'ygo',
        'áudio',
    }
)

MAINTENANCE_TEXT = 'Estou em manutenção e já volto. 🛠️'
OFF_TEXT = 'Esse comando está desligado por enquanto. 🚧'
SLOW_TEXT = 'Demorou demais e eu desisti. Tenta de novo! 😴'
BROKEN_TEXT = 'Deu ruim aqui do meu lado. Tenta outro comando! 😵'
NO_IMAGE_TEXT = 'A imagem não chegou. 😕'
NO_AUDIO_TEXT = 'O áudio não chegou. 😕'
LONG_AUDIO_TEXT = 'Esse áudio é grande demais pra cá. No grupo eu mando inteiro. 🎧'
