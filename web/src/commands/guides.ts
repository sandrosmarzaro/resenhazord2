export type Guide = {
  /** The name shown, when an alias says more than the command's own name. */
  called?: string;
  title: string;
  text: string;
  /** What is asked, without the prefix, and what comes back. */
  examples: [asked: string, gets: string][];
};

/** What the page of each command says, by the command's name. */
export const guides: Record<string, Guide> = {
  dl: {
    called: 'baixar',
    title: 'Baixar vídeo do Instagram, TikTok e YouTube',
    text: 'Manda o link no grupo e o bot responde com o vídeo ou a foto, sem você sair da conversa nem instalar nada.',
    examples: [['baixar https://www.instagram.com/reel/...', 'O vídeo do link, direto no chat']],
  },
  stic: {
    called: 'figurinha',
    title: 'Fazer figurinha com foto, GIF ou vídeo',
    text: 'Manda uma foto ou um vídeo com o comando na legenda e recebe a figurinha pronta. Vídeo vira figurinha animada, com som.',
    examples: [
      ['figurinha', 'A foto ou o vídeo enviado vira figurinha'],
      ['figurinha circle', 'A figurinha sai redonda'],
      ['figurinha mute', 'A figurinha do vídeo sai sem som'],
    ],
  },
  extrair: {
    title: 'Transformar figurinha em imagem ou vídeo',
    text: 'Responde uma figurinha com o comando e recebe a imagem, o GIF ou o vídeo com som que está nela.',
    examples: [
      ['extrair', 'A mídia da figurinha respondida'],
      ['extrair mute', 'O vídeo da figurinha, sem som'],
    ],
  },
  música: {
    title: 'Descobrir música por gênero',
    text: 'Recebe a prévia de uma música popular, de qualquer gênero ou do que você pedir. Também tem música completa e gratuita.',
    examples: [
      ['música rock', 'A prévia de uma música de rock'],
      ['música free', 'Uma música completa de uso livre'],
    ],
  },
  áudio: {
    title: 'Transformar texto em áudio',
    text: 'Escreve a mensagem e o bot fala por você, com a voz do Google. Dá para trocar a língua.',
    examples: [['áudio bom dia, grupo', 'Um áudio dizendo a frase']],
  },
  add: {
    title: 'Adicionar um número ao grupo',
    text: 'Adiciona ao grupo o número que você passar. Sem número, ele sorteia um.',
    examples: [['add', 'Um número sorteado entra no grupo']],
  },
  adm: {
    title: 'Zoar os administradores do grupo',
    text: 'Marca todos os administradores do grupo com uma zoeira sorteada.',
    examples: [['adm', 'Uma mensagem marcando os administradores']],
  },
  ban: {
    title: 'Remover alguém do grupo, com sorteio',
    text: 'Remove quem você marcar. Sem ninguém marcado, vira roleta russa: o bot sorteia quem sai.',
    examples: [
      ['ban @fulano', 'A pessoa marcada sai do grupo'],
      ['ban', 'Alguém sorteado sai do grupo'],
    ],
  },
  config: {
    title: 'Ligar e desligar comandos do bot no grupo',
    text: 'Os administradores escolhem o que o bot pode fazer no grupo e quem pode usar. Também dá para mexer nisso pelo painel do site.',
    examples: [
      ['config', 'O que está ligado e desligado no grupo'],
      ['config off random', 'Desliga os comandos aleatórios'],
      ['config bloquear @fulano', 'A pessoa marcada não usa mais o bot no grupo'],
    ],
  },
  drive: {
    title: 'Guardar mídia do WhatsApp no Discord',
    text: 'Arquiva a mídia do grupo em um canal do Discord, na categoria que você escolher.',
    examples: [
      ['drive memes engraçados', 'A mídia vai para o canal engraçados, da categoria memes'],
    ],
  },
  grupo: {
    title: 'Marcar só uma parte do grupo',
    text: 'Cria listas de pessoas dentro do grupo e marca todas de uma vez, sem incomodar o resto. Bom para chamar quem joga ou quem vai no churrasco.',
    examples: [
      ['grupo create valorant @fulano @ciclano', 'Cria a lista valorant com vocês três'],
      ['grupo valorant bora jogar', 'Marca todo mundo da lista com a mensagem'],
      ['grupo list', 'As listas do grupo'],
    ],
  },
  niver: {
    title: 'Lembrar os aniversários do grupo',
    text: 'Guarda os aniversários da turma e dá parabéns à meia-noite, sozinho.',
    examples: [
      ['niver 21/02', 'Guarda o seu aniversário'],
      ['niver @fulano 01/12', 'Guarda o aniversário de outra pessoa'],
      ['niver', 'Os aniversários do grupo'],
    ],
  },
  status: {
    title: 'Postar no status do grupo',
    text: 'Posta no status do grupo o texto que você escrever, ou a mensagem que você responder.',
    examples: [['status bora pra resenha', 'O texto aparece no status do grupo']],
  },
  bicho: {
    title: 'Resultado do jogo do bicho de hoje',
    text: 'Mostra os resultados do dia, por sorteio e por estado, no meio da conversa.',
    examples: [
      ['bicho', 'Os resultados do dia'],
      ['bicho sp', 'Os resultados de São Paulo'],
    ],
  },
  lua: {
    title: 'Fase da lua hoje',
    text: 'Diz em que fase a lua está agora.',
    examples: [['lua', 'A fase atual da lua']],
  },
  moeda: {
    title: 'Cotação do dólar, euro e bitcoin em reais',
    text: 'Converte moedas, criptomoedas, metais e até Robux para reais, com a cotação do momento.',
    examples: [
      ['moeda', 'As cotações principais em reais'],
      ['moeda 50 usd', 'Quanto valem 50 dólares em reais'],
    ],
  },
  placar: {
    title: 'Placar ao vivo dos jogos de futebol',
    text: 'Mostra os jogos que estão rolando, os que acabaram e os próximos.',
    examples: [
      ['placar', 'Os jogos do momento'],
      ['placar next', 'Os próximos jogos'],
    ],
  },
  screener: {
    title: 'Mapa de calor da bolsa de valores',
    text: 'Desenha o mapa de calor do Ibovespa ou do S&P 500, com o que subiu e o que caiu no dia, na semana, no mês ou no ano.',
    examples: [
      ['screener', 'O mapa da bolsa brasileira'],
      ['screener eua', 'O mapa da bolsa americana'],
    ],
  },
  tabela: {
    title: 'Tabela do Brasileirão e das ligas de futebol',
    text: 'Mostra a classificação com pontos, vitórias, empates e derrotas, do Brasileirão às principais ligas da Europa.',
    examples: [
      ['tabela br', 'A tabela do Brasileirão'],
      ['tabela pl', 'A tabela do Campeonato Inglês'],
    ],
  },
  avisos: {
    title: 'Receber ou desligar os avisos do bot',
    text: 'Escolhe se o bot avisa de novidades e de manutenção. No privado os avisos vêm desligados.',
    examples: [
      ['avisos', 'Como ligar e desligar'],
      ['avisos off', 'Desliga os avisos no privado'],
    ],
  },
  borges: {
    title: 'Quantos nargas o Borges já fumou',
    text: 'Uma piada interna que virou contador: cada vez que alguém pergunta, o número sobe.',
    examples: [['borges', 'A conta do Borges até agora']],
  },
  links: {
    called: 'convite',
    title: 'Links para chamar o bot',
    text: 'Mostra o site e os links para colocar o Resenhazord no WhatsApp, no Discord e no Telegram.',
    examples: [['convite', 'Os links do bot']],
  },
  menu: {
    title: 'Ver todos os comandos no chat',
    text: 'Lista tudo que o bot faz, ou explica só o comando que você pedir.',
    examples: [
      ['menu', 'A lista de comandos'],
      ['menu placar', 'Como usar o placar'],
    ],
  },
  oi: {
    title: 'Dar oi para o bot',
    text: 'Você dá oi e o bot responde com as boas-vindas. Bom para saber se ele está acordado.',
    examples: [['oi', 'As boas-vindas do bot']],
  },
  alcorão: {
    title: 'Versículo aleatório do Alcorão',
    text: 'Recebe um versículo sorteado do Alcorão, em árabe e em português.',
    examples: [['alcorão', 'Um versículo nas duas línguas']],
  },
  animal: {
    title: 'Foto e curiosidade de um animal',
    text: 'Sorteia um animal e manda a foto com uma curiosidade sobre ele.',
    examples: [['animal', 'A foto e a curiosidade']],
  },
  anime: {
    title: 'Sorteador de anime e mangá',
    text: 'Não sabe o que assistir? O bot sorteia um anime ou mangá, com capa e informações. Dá para sortear só entre os mais bem avaliados.',
    examples: [
      ['anime', 'Um anime sorteado'],
      ['manga', 'Um mangá sorteado'],
      ['anime top 100', 'Um entre os 100 mais bem avaliados'],
    ],
  },
  bandeira: {
    title: 'Bandeira de um país sorteado',
    text: 'Sorteia um país e manda a bandeira com informações sobre ele.',
    examples: [
      ['bandeira', 'Uma bandeira sorteada'],
      ['bandeira detail', 'A bandeira com mais detalhes do país'],
    ],
  },
  bíblia: {
    title: 'Versículo da Bíblia no grupo',
    text: 'Sorteia um versículo, ou manda o trecho que você pedir, na tradução Bíblia Livre.',
    examples: [
      ['bíblia', 'Um versículo sorteado'],
      ['bíblia João 3:16', 'O versículo pedido'],
      ['bíblia Mateus 1:2-3', 'Vários versículos de uma vez'],
    ],
  },
  carro: {
    title: 'Carro aleatório com preço da FIPE',
    text: 'Sorteia um carro e manda a foto com modelo, ano e preço na tabela FIPE.',
    examples: [['carro', 'Um carro sorteado']],
  },
  carta: {
    title: 'Tirar uma carta do baralho',
    text: 'Tira uma carta de um baralho completo, para decidir quem paga a conta.',
    examples: [['carta', 'Uma carta sorteada']],
  },
  cerveja: {
    title: 'Descobrir uma cerveja nova',
    text: 'Sorteia uma cerveja e manda a foto com as informações dela.',
    examples: [['cerveja', 'Uma cerveja sorteada']],
  },
  comida: {
    title: 'Receita aleatória para fazer hoje',
    text: 'Sorteia uma receita com foto e modo de preparo.',
    examples: [['comida', 'Uma receita sorteada']],
  },
  cr: {
    title: 'Sorteador de carta e deck de Clash Royale',
    text: 'Recebe uma carta sorteada de Clash Royale, ou um deck inteiro.',
    examples: [
      ['cr', 'Uma carta sorteada'],
      ['cr deck', 'Um deck sorteado'],
    ],
  },
  d20: {
    title: 'Rolar um dado de 20 lados',
    text: 'Rola um d20 no grupo, para a mesa de RPG ou para decidir qualquer coisa.',
    examples: [['d20', 'Um número de 1 a 20']],
  },
  fato: {
    title: 'Curiosidade aleatória ou do dia',
    text: 'Conta uma curiosidade sorteada, ou uma do dia de hoje.',
    examples: [
      ['fato', 'Uma curiosidade sorteada'],
      ['fato hoje', 'A curiosidade de hoje'],
    ],
  },
  filme: {
    title: 'Sorteador de filme e série',
    text: 'Não sabe o que assistir? O bot sorteia um filme ou uma série, com pôster e informações. Dá para sortear só entre os mais bem avaliados.',
    examples: [
      ['filme', 'Um filme sorteado'],
      ['série', 'Uma série sorteada'],
      ['filme top 100', 'Um entre os 100 mais bem avaliados'],
    ],
  },
  fipe: {
    title: 'Preço FIPE de um carro sorteado',
    text: 'Sorteia um carro e mostra o preço dele na tabela FIPE.',
    examples: [['fipe', 'Um carro e o preço dele']],
  },
  game: {
    title: 'Sorteador de jogo',
    text: 'Não sabe o que jogar? O bot sorteia um jogo, com capa e informações.',
    examples: [['game', 'Um jogo sorteado']],
  },
  horóscopo: {
    title: 'Horóscopo do dia por signo',
    text: 'Diz o que os astros reservam hoje para o seu signo.',
    examples: [['horóscopo leão', 'O horóscopo de leão para hoje']],
  },
  hs: {
    title: 'Carta aleatória de Hearthstone',
    text: 'Recebe uma carta sorteada de Hearthstone, ou abre um pacote.',
    examples: [
      ['hs', 'Uma carta sorteada'],
      ['hs booster', 'Um pacote de cartas'],
    ],
  },
  jackpot: {
    title: 'Caça-níqueis de emoji',
    text: 'Puxa a alavanca de um caça-níqueis de emojis. É de brincadeira: não vale dinheiro.',
    examples: [['jackpot', 'O resultado da jogada']],
  },
  jogador: {
    title: 'Sorteador de jogador de futebol',
    text: 'Sorteia um jogador entre os mais valiosos do mundo. Dá para escolher a liga ou receber uma carta no estilo do EA FC.',
    examples: [
      ['jogador', 'Um jogador sorteado'],
      ['jogador fifa', 'A carta do jogador no EA FC'],
    ],
  },
  lol: {
    title: 'Sorteador de campeão de League of Legends',
    text: 'Sorteia o campeão da próxima partida, e pode mandar a build junto.',
    examples: [
      ['lol', 'Um campeão sorteado'],
      ['lol build', 'O campeão com a build'],
    ],
  },
  mateus: {
    title: 'Qual a chance de o Mateus nascer',
    text: 'Uma piada interna: o bot calcula a probabilidade de o Mateus nascer.',
    examples: [['mateus', 'A probabilidade de hoje']],
  },
  mtg: {
    title: 'Carta aleatória de Magic: The Gathering',
    text: 'Recebe uma carta sorteada de Magic, ou abre um pacote.',
    examples: [
      ['mtg', 'Uma carta sorteada'],
      ['mtg booster', 'Um pacote de cartas'],
    ],
  },
  pokémon: {
    title: 'Sorteador de Pokémon',
    text: 'Sorteia um Pokémon com imagem e dados, ou monta um time inteiro.',
    examples: [
      ['pokémon', 'Um Pokémon sorteado'],
      ['pokémon team', 'Um time sorteado'],
    ],
  },
  pokémontcg: {
    title: 'Carta aleatória de Pokémon TCG',
    text: 'Recebe uma carta sorteada do Pokémon TCG, ou abre um pacote.',
    examples: [
      ['pokémontcg', 'Uma carta sorteada'],
      ['pokémontcg booster', 'Um pacote de cartas'],
    ],
  },
  puppy: {
    title: 'Foto de cachorro ou gato',
    text: 'Manda a foto de um cachorro ou de um gato, para melhorar o dia do grupo.',
    examples: [
      ['puppy', 'Uma foto de cachorro ou gato'],
      ['puppy cat', 'Uma foto de gato'],
    ],
  },
  reels: {
    title: 'Reels aleatório do Instagram',
    text: 'Manda um reels do feed do Instagram direto no chat.',
    examples: [['reels', 'Um reels sorteado']],
  },
  short: {
    title: 'Short aleatório do YouTube',
    text: 'Manda um short sorteado, ou um sobre o que você buscar. Quando o YouTube não deixa baixar, vem o link.',
    examples: [
      ['short', 'Um short sorteado'],
      ['short gato caindo', 'Um short sobre a busca'],
    ],
  },
  time: {
    title: 'Sorteador de time de futebol',
    text: 'Sorteia um time com o valor do elenco e a posição na tabela. Pode vir com a escalação.',
    examples: [
      ['time', 'Um time sorteado'],
      ['time full', 'O time com a escalação'],
    ],
  },
  torá: {
    title: 'Versículo aleatório da Torá',
    text: 'Recebe um versículo sorteado da Torá, em hebraico e em português, ou o que você pedir.',
    examples: [['torá', 'Um versículo nas duas línguas']],
  },
  ygo: {
    title: 'Carta aleatória de Yu-Gi-Oh!',
    text: 'Recebe uma carta sorteada de Yu-Gi-Oh!, ou abre um pacote.',
    examples: [
      ['ygo', 'Uma carta sorteada'],
      ['ygo booster', 'Um pacote de cartas'],
    ],
  },
};
