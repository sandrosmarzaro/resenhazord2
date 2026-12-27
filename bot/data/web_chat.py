"""The commands anyone may run on the home (ADR 0020). A new one runs there only if listed."""

WEB: str = 'web'

WEB_COMMANDS: frozenset[str] = frozenset(
    {
        'anime',
        'animal',
        'bandeira',
        'bicho',
        'bíblia',
        'carro',
        'carta',
        'cerveja',
        'comida',
        'd20',
        'fato',
        'filme',
        'horóscopo',
        'lua',
        'menu',
        'moeda',
        'placar',
        'pokémon',
        'puppy',
        'tabela',
    }
)
