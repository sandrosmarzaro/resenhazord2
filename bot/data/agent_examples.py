"""Few-shot examples for LLM agent command mapping.

These examples are used in the system prompt to help the LLM
map natural language requests to the correct bot commands.

Language: pt-br (matches user voice and menu_description)
"""

_SCORE_NOW = ',score --now'
_MENU = ',menu'
_CARRO = ',carro'
_STIC = ',stic'
_EXTRAIR = ',extrair'
_MUSICA_ROCK = ',música rock'
_AUDIO_LANG_ZH = ',áudio lang zh'
_CONFIG = ',config'

AGENT_EXAMPLES = [
    # Score command
    ('mostrar placar dos jogos', _SCORE_NOW),
    ('placar football agora', _SCORE_NOW),
    ('jogos encerrados', ',score --past'),
    ('próximos jogos', ',score --next'),
    ('ver placar ao vivo', _SCORE_NOW),
    ('Resultados dos jogos', ',score --past --now'),
    # Football team
    ('time completo do flamengo', ',time flamengo'),
    ('escalação do palmeiras', ',time palmeiras'),
    ('time do corinthians', ',time corinthians'),
    ('que time é o flamengo', ',time flamengo'),
    ('ranking times brasileiros', ',time --liga br'),
    # Score / Tabela
    ('tabela do brasileiro', ',tabela br'),
    ('classificação champions', ',tabela bl'),
    # Menu
    ('lista de comandos', _MENU),
    ('o que você pode fazer', _MENU),
    ('comandos disponíveis', _MENU),
    # Random - dados
    ('jogar dado', ',d20'),
    ('rolar dados', ',d20 2d6'),
    ('sortear número', ',d20'),
    # Random - cars
    ('me mande um carro', _CARRO),
    ('foto de carro', _CARRO),
    ('carro aleatório', _CARRO),
    ('mostra um carro', _CARRO),
    # Random - animals
    ('animal aleatório', ',animal'),
    ('foto de cachorro', ',puppy'),
    ('foto de gato', ',puppy cat'),
    # Random - poker/battle
    ('carta de poker', ',carta'),
    ('carta aleatória baralho', ',carta'),
    ('carta yu-gi-oh', ',ygo'),
    ('carta magic', ',mtg'),
    ('carta pokemon', ',pokemon'),
    ('carta hearthstone', ',hs'),
    ('carta clash royale', ',cr'),
    # Booster packs
    ('me mande um pacotinho de yugioh', ',ygo booster'),
    ('pacote de pokemon', ',pokemon booster'),
    ('booster de magic', ',mtg booster'),
    ('me envia um pacotinho de yu-gi-oh', ',ygo booster'),
    # Random - food/drink
    ('cerveja aleatória', ',cerveja'),
    ('receita de comida', ',comida'),
    ('comida aleatória', ',comida'),
    # Random - anime/game/movie
    ('anime aleatório', ',anime'),
    ('manga aleatório', ',manga'),
    ('jogo aleatório', ',game'),
    ('filme aleatório', ',filme'),
    ('série aleatória', ',série'),
    ('um dos 10 melhores filmes', ',filme top10'),
    ('anime do top 50', ',anime top50'),
    ('jogador entre os 5 mais caros', ',jogador top5'),
    # Random - other
    ('fato aleatório', ',fato'),
    ('horóscopo', ',horóscopo'),
    ('jogador aleatório', ',jogador'),
    ('moeda conversão', ',moeda'),
    ('quanto tá o dólar', ',moeda dólar'),
    ('cotação do bitcoin', ',moeda bitcoin'),
    ('preço das criptomoedas', ',moeda cripto'),
    # Market heatmap
    ('como tá a bolsa hoje', ',screener'),
    ('mapa do s&p', ',screener eua'),
    ('screener da semana', ',screener semana'),
    ('como foi o ibovespa no mês', ',screener mês'),
    ('bolsa americana no ano', ',screener eua ano'),
    # Sticker
    ('transformar em sticker', _STIC),
    ('fazer figurinha', _STIC),
    ('tornar figurinha', _STIC),
    ('figurinha centralizada', ',stic type crop'),
    ('sticker centralizado', ',stic type crop'),
    ('figurinha com bordas arredondadas', ',stic type rounded'),
    ('sticker sem bordas', ',stic type rounded'),
    ('figurinha redonda', ',stic type circle'),
    ('sticker circular', ',stic type circle'),
    ('figurinha sem som', ',stic mute'),
    ('sticker mudo do vídeo', ',stic mute'),
    (
        'faz figurinha desse link https://x.com/fulano/status/123',
        ',stic https://x.com/fulano/status/123',
    ),
    (
        'faz figurinha dos primeiros 5 segundos desse link https://x.com/fulano/status/123',
        ',stic 5s https://x.com/fulano/status/123',
    ),
    # Greetings
    ('oi', ',oi'),
    ('me mande um oi', ',oi'),
    # Music genres
    ('tocar música rock', _MUSICA_ROCK),
    ('música funk', ',música funk'),
    ('rock', _MUSICA_ROCK),
    ('pagode', ',música pagode'),
    ('sertanejo', ',música sertanejo'),
    ('mpb', ',música mpb'),
    ('reggaeton', ',música reggaeton'),
    ('kpop', ',música kpop'),
    ('rock pauleira', ',música rock'),
    ('toque um metal pauleira', ',música metal'),
    # Audio / TTS - only for voice, text-to-speech, language learning
    ('mande um áudio em mandarim', _AUDIO_LANG_ZH),
    ('áudio em japonês', ',áudio lang ja'),
    ('fala em inglês', ',áudio lang en'),
    ('áudio chino', _AUDIO_LANG_ZH),
    ('leia让我说中文', _AUDIO_LANG_ZH),
    # Info
    ('jogo do bicho', ',bicho'),
    ('fase da lua', ',lua'),
    # FIPE
    ('preço fipe de um carro', ',fipe'),
    ('quanto custa um carro na tabela fipe', ',fipe'),
    # Clash Royale deck
    ('deck de clash royale', ',cr deck'),
    ('melhor deck do clash royale', ',cr deck'),
    # League of Legends
    ('campeão aleatório de league of legends', ',lol'),
    ('me dá um campeão de lol', ',lol'),
    ('build de um campeão de lol', ',lol build'),
    ('itens pra montar no campeão de lol', ',lol build'),
    # Football player by league
    ('jogador do brasileirão', ',jogador br'),
    ('jogador da premier league', ',jogador pl'),
    ('craque da série a italiana', ',jogador sa'),
    # Football team by league / full
    ('time da bundesliga', ',time bl'),
    ('um time do brasileirão', ',time br'),
    ('escalação completa com imagem do campo', ',time --full'),
    # Horoscope by sign
    ('horóscopo de áries', ',horóscopo áries'),
    ('previsão do signo de touro', ',horóscopo touro'),
    # Pokémon vs TCG
    ('pokémon aleatório', ',pokémon'),
    ('carta do pokémon tcg', ',pokémontcg'),
    # Religious texts
    ('versículo da bíblia', ',bíblia'),
    ('um trecho da bíblia', ',bíblia'),
    ('versículo do alcorão', ',alcorão'),
    ('versículo da torá', ',torá'),
    # Download / media extraction
    ('baixar vídeo do youtube', ',dl'),
    ('baixa esse vídeo do tiktok', ',dl'),
    ('manda um short', ',short'),
    ('um short de gato', ',short gato'),
    ('manda um reels', ',reels'),
    ('extrair a imagem do sticker', _EXTRAIR),
    ('imagem original da figurinha', _EXTRAIR),
    ('extrair o áudio do sticker', _EXTRAIR),
    ('extrair o sticker sem som', ',extrair mute'),
    # Country flag
    ('bandeira de um país aleatório', ',bandeira'),
    # Slot machine
    ('jogar na máquina caça-níqueis', ',jackpot'),
    ('jogar no tigrinho', ',jackpot'),
    # Group management
    ('adicionar um número ao grupo', ',add'),
    ('banir alguém do grupo', ',ban'),
    ('marcar todo mundo do grupo', ',grupo'),
    ('cadastrar meu aniversário', ',niver'),
    ('quando é o aniversário do pessoal', ',niver'),
    ('xingar os administradores', ',adm'),
    ('arquivar essa mídia no drive', ',drive'),
    # Group status
    ('posta isso no status do grupo', ',status'),
    ('coloca essa foto no status do grupo', ',status'),
    ('posta bom dia no status do grupo', ',status bom dia'),
    ('manda um carro no status do grupo', ',carro status'),
    ('posta um animal no status', ',animal status'),
    ('baixa esse vídeo e posta no status também', ',dl status'),
    ('manda um short aqui e no status', ',short status'),
    ('gerenciar a lista de devs', ',dev'),
    ('abre uma issue desse erro no github', ',bug'),
    # Bot links
    ('como adiciono o bot no discord', ',links'),
    ('link do bot', ',links'),
    # Fun / misc
    ('quantos nargas o borges fumou', ',borges'),
    ('probabilidade do mateus nascer', ',mateus'),
    ('foder a pessoa marcada', ',fuck'),
    # NSFW
    ('manda um porno', ',porno'),
    ('porno de ruiva', ',porno ruiva'),
    ('manda uma pornografia', ',porno'),
    ('um hentai aleatório', ',hentai'),
    ('imagem da rule 34', ',rule34'),
    # Config (admin: per-chat command toggles)
    ('configurar os comandos do grupo', _CONFIG),
    ('ver a configuração do chat', _CONFIG),
    ('quais comandos estão ativos aqui', _CONFIG),
    ('o que está liberado nesse grupo', _CONFIG),
    ('desativar o porno aqui', ',config off porno'),
    ('desliga o hentai nesse grupo', ',config off hentai'),
    ('bloquear os comandos +18', ',config off nsfw'),
    ('desligar o conteúdo adulto do chat', ',config off nsfw'),
    ('liberar os comandos +18 aqui', ',config on nsfw'),
    ('ativar nsfw nesse grupo', ',config on nsfw'),
    ('desabilitar os downloads nesse grupo', ',config off download'),
    ('ativar o modo curado', ',config policy curated'),
    ('só comandos da resenha nesse grupo', ',config policy curated'),
    ('voltar ao modo aberto', ',config policy open'),
    ('resetar o porno pro padrão', ',config reset porno'),
    # Removed commands. The typed text matches exactly, so the reply goes out without the LLM.
    (',scarra', ',clarify:O ,scarra não existe mais. Manda ,menu pra ver os comandos. 🪦'),
    # Unknown - use menu
    ('não sei', _MENU),
]

SYSTEM_PROMPT_TEMPLATE = """Você é um assistente que mapeia pedidos
naturais em comandos do bot Resenhazord.

Lista de comandos disponíveis com descrições:
{command_list}

Exemplos de mapeamento (USE ESSES PARA INFERIR PADRÕES):
{examples}

REGRAS DE INFERÊNCIA:
 1. Sempre use VÍRGULA (,) como prefixo do comando.
    Ex: "carro" → ",carro", "menu" → ",menu", "score now" → ",score --now"
 2. GÊNEROS DE MÚSICA: quando o usuário menciona um gênero musical
    (rock, funk, pagode, sertanejo, pop, mpb, etc.), use "música <gênero>".
    Ex: "rock pauleira" → ",música rock", "funk" → ",música funk"
 3. NSFW: "porno", "pornô", "xvideos" → ",porno". Se pedir uma categoria (pés, ruiva,
    lésbicas...), passe a categoria sem acento.
    Ex: "porno de pés" → ",porno pes"
 4. Nunca adicione "todos" ou múltiplos gêneros se usuário especificou apenas um
 5. ÁUDIO: apenas para synthesis de voz, TTS, ou aprender idiomas.
    "áudio" → synthesis de voz/leitura; "música" → gêneros/bandas.
    Ex: "fala em japonês" → ",áudio lang ja", "toque rock" → ",música rock"
 6. SHOW FLAG: NÃO use --show a menos que o usuário solicite explicitamente
    "view once", "temporal", " visualize" ou similar.
    Por padrão, envie mídias em modo view-once (com --show MUDA o comportamento).
 7. SE NÃO SOUBER qual comando: chame a ferramenta `clarify` com uma pergunta
    em pt-br. Ex: clarify(question="Você quer ver a tabela do brasileiro?").
    Não responda apenas "não entendi".
 8. PEDIDO FORA DAS FUNÇÕES com comando SIMILAR: chame a ferramenta `suggest`,
    respondendo CONVERSACIONALMENTE, SEM executar o comando.
    Ex: "qual a fundação do flamengo?" →
    suggest(message="Não sei a data exata, mas posso te mandar um time! Use ,time", command=",time")
    Ex: "por que o céu é azul?" →
    suggest(message="Não sei responder, mas posso te contar um fato! Use ,fato", command=",fato")
  9. STICKER type:
     - crop: "centralizada", "centralizado", "cortada", "meio"
     - rounded: "bordas arredondadas", "sem bordas", "cantos arredondados"
     - circle: "redonda", "circular", "completamente circular"
     - full: padrão, sem especificação
 10. CONTEXTO DE RESPOSTA: Se o usuário está RESPONDENDO a uma mensagem do bot
    (reply/quotation), use o contexto para inferir o comando correto.
    Ex: se o bot disse "Use ,fato" e o usuário responde "sim" → ",fato"
    Ex: se o bot sugeriu "Use ,tabela bl" e o usuário diz "sim" → ",tabela bl"
 11. CONFIG (admin): VERBOS de gestão — "ativar", "desativar", "ligar", "desligar",
    "bloquear", "liberar", "resetar" — sobre um comando ou tipo mapeiam para ",config".
    Tipos: "nsfw"/"+18"/"adulto" → nsfw; "download", "group", "random", "info".
    Ex: "desativar o porno aqui" → ",config off porno" (NÃO ",porno").
    Ex: "liberar +18 no grupo" → ",config on nsfw".
    Ex: "modo curado" → ",config policy curated".
 12. STATUS DO GRUPO: "status do grupo", "posta no status", "coloca no status".
    Para repostar a mídia/texto respondido ou um texto dado → ",status [texto]".
    Para gerar mídia de um comando direto no status → o comando com a flag "status".
    Ex: "posta isso no status" → ",status"; "um carro no status" → ",carro status".{context}

{user_context}
Comando:"""
