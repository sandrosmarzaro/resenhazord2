"""Static preset menu messages for specific command sections."""

MENU_GRUPO = """\t\t\t📝 *COMANDOS DE GRUPO* 📝

🎉 _Criar_
- *,grupo create* valorant
> Cria o grupo valorant com você
- *,grupo create* valorant @fulano @ciclano
> Cria o grupo valorant com você e mais pessoas

⚰️ _Deletar_
- *,grupo delete* valorant
> Deleta o grupo valorant (admin)

✏️ _Editar_
- *,grupo rename* valorant val
> Renomeia o grupo valorant para val (admin)
- *,grupo alias* val vava
> *,grupo vava* também chama o grupo val
- *,grupo delete* vava
> Tira só o apelido

🫂 _Adicionar_
- *,grupo add* val
> Se adiciona no grupo val
- *,grupo add* val @fulano @ciclano
> Adiciona pessoas no grupo val (admin)

🚷 _Sair_
- *,grupo exit* val
> Saia do grupo val
- *,grupo exit* val @fulano @ciclano
> Tire pessoas do grupo val (admin)
- *,grupo exit* val 1º 3º
> Tire pessoas por posição na lista (admin)

📚 Listagem
- *,grupo list*
> Liste os grupos
- *,grupo list* val
> Liste os números no grupo val

💬 _Mensagem_
- *,grupo* val texto
> Mande um texto marcando todos do grupo val"""

MENU_BIBLIA = """\t\t\t📝 *COMANDOS DE BÍBLIA* 📝

🎲 _Aleatório_
- *,biblia*
> Receba um versículo aleatório da bíblia.

📒 _Por Referência_
- *,biblia* _Mateus 1:2_
> Receba o versículo especificado da bíblia.

📚 _Múltiplas Referências_
- *,biblia* _Mateus 1:2-3_
> Receba junto os vários versículos especificados.

_Tradução: Bíblia Livre (CC BY 3.0 BR), via getbible.net_"""

CATEGORY_HEADERS: frozendict[str, str] = frozendict(
    {
        'group': '🫂 FUNÇÕES DE GRUPO 🫂',
        'random': '🎲 FUNÇÕES ALEATÓRIAS 🎲',
        'download': '💾 FUNÇÕES DE DOWNLOAD 💾',
        'info': '📰 INFORMAÇÕES 📰',
        'other': '🙂 OUTRAS FUNÇÕES 🙂',
    }
)

CATEGORY_ORDER: list[str] = ['group', 'random', 'download', 'info', 'other']

ALEATORIA_SUBHEADER = (
    '\n\n_(use as opções *show* e/ou *dm* para enviar imagens'
    ' sem visualização única e no chat privado respectivamente,'
    ' ou *status* para postar no status do grupo)_'
)
