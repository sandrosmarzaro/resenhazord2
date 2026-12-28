TOGGLED: frozendict[bool | None, str] = frozendict(
    {True: '✅ Ativado', False: '🚫 Desativado', None: '↩️ Resetado ao padrão'}
)
DEV_REPLIES: frozendict[bool, str] = frozendict(
    {
        True: '✅ Devs podem configurar o bot neste grupo.',
        False: '🚫 Devs voltam a precisar ser admin aqui.',
    }
)
