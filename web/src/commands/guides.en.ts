import type { Guide } from './guides.js';

/** The same pages as in `guides.ts`, by the name the bot also answers to in English. */
export const guides: Record<string, Guide> = {
  dl: {
    title: 'Download videos from Instagram, TikTok and YouTube',
    text: 'Send the link to the group and the bot answers with the video or the photo. Nobody leaves the chat or installs anything.',
    examples: [['dl https://www.instagram.com/reel/...', 'The video behind the link, in the chat']],
  },
  stic: {
    called: 'sticker',
    title: 'Make stickers from photos, GIFs and videos',
    text: 'Send a photo or a video with the command as its caption and get the sticker. A video becomes an animated sticker, with sound.',
    examples: [
      ['sticker', 'The photo or video becomes a sticker'],
      ['sticker circle', 'A round sticker'],
      ['sticker mute', 'The video sticker comes without sound'],
    ],
  },
  extrair: {
    called: 'extract',
    title: 'Turn a sticker back into an image or a video',
    text: 'Reply to a sticker with the command and get the image, the GIF or the video with sound that is in it.',
    examples: [
      ['extract', 'What is inside the sticker'],
      ['extract mute', 'The video of the sticker, without sound'],
    ],
  },
  música: {
    called: 'music',
    title: 'Discover music by genre',
    text: 'Get the preview of a popular song, of any genre or of the one you ask for. It also has whole songs that are free to use.',
    examples: [
      ['music rock', 'The preview of a rock song'],
      ['music free', 'A whole song, free to use'],
    ],
  },
  áudio: {
    called: 'audio',
    title: 'Turn text into speech',
    text: 'Write the message and the bot says it for you, with the voice of Google. You can change the language.',
    examples: [['audio en-us good morning, everyone', 'An audio saying it in English']],
  },
  add: {
    title: 'Add a number to the group',
    text: 'Adds the number you give to the group. Without one, it draws a number.',
    examples: [['add', 'A random number joins the group']],
  },
  adm: {
    title: 'Tease the admins of the group',
    text: 'Tags every admin of the group with a random joke.',
    examples: [['adm', 'A message that tags the admins']],
  },
  ban: {
    title: 'Remove someone from the group, or let luck decide',
    text: 'Removes whoever you tag. With nobody tagged it is Russian roulette: the bot draws who leaves.',
    examples: [
      ['ban @someone', 'The person leaves the group'],
      ['ban', 'Someone at random leaves the group'],
    ],
  },
  config: {
    title: "Turn the bot's commands on and off in a group",
    text: 'Admins choose what the bot may do in the group and who may use it. The panel on the site does the same.',
    examples: [
      ['config', 'What is on and off in the group'],
      ['config off random', 'Turns the random commands off'],
      ['config bloquear @someone', 'That person can no longer use the bot in the group'],
    ],
  },
  drive: {
    title: 'Keep WhatsApp media on Discord',
    text: "Stores the group's media in a Discord channel, under the category you choose.",
    examples: [['drive memes funny', 'The media goes to the channel funny, under memes']],
  },
  grupo: {
    called: 'group',
    title: 'Tag only part of the group',
    text: 'Makes lists of people inside the group and tags them all at once, leaving the rest in peace. Good for calling who plays or who is coming to the barbecue.',
    examples: [
      ['group create valorant @one @two', 'Makes the list valorant with the three of you'],
      ['group valorant who is in?', 'Tags everyone on the list with the message'],
      ['group list', 'The lists of the group'],
    ],
  },
  niver: {
    called: 'birthday',
    title: "Remember the group's birthdays",
    text: 'Keeps the birthdays of the group and says happy birthday at midnight, on its own.',
    examples: [
      ['birthday 21/02', 'Keeps your birthday, day first'],
      ['birthday @someone 01/12', "Keeps someone else's birthday"],
      ['birthday', 'The birthdays of the group'],
    ],
  },
  status: {
    title: "Post to the group's status",
    text: "Posts what you write to the group's status, or the message you reply to.",
    examples: [['status party tonight', "The text shows in the group's status"]],
  },
  bicho: {
    title: "Today's results of jogo do bicho",
    text: "Shows the day's results of the Brazilian animal lottery, by draw and by state.",
    examples: [
      ['bicho', "The day's results"],
      ['bicho sp', 'The results of São Paulo'],
    ],
  },
  lua: {
    called: 'moon',
    title: 'The phase of the moon today',
    text: 'Tells which phase the moon is in now.',
    examples: [['moon', 'The current phase of the moon']],
  },
  moeda: {
    called: 'currency',
    title: 'Dollar, euro and bitcoin in Brazilian reais',
    text: 'Converts currencies, crypto, metals and even Robux to Brazilian reais, at the rate of the moment.',
    examples: [
      ['currency', 'The main rates in reais'],
      ['currency 50 usd', 'What 50 dollars are worth in reais'],
    ],
  },
  placar: {
    called: 'score',
    title: 'Live football scores',
    text: 'Shows the matches being played, the ones that ended and the next ones.',
    examples: [
      ['score', 'The matches of the moment'],
      ['score next', 'The next matches'],
    ],
  },
  screener: {
    called: 'heatmap',
    title: 'Heat map of the stock market',
    text: 'Draws the heat map of the S&P 500 or of the Brazilian Ibovespa, with what rose and fell in the day, the week, the month or the year.',
    examples: [
      ['heatmap usa', 'The map of the American market'],
      ['heatmap', 'The map of the Brazilian market'],
    ],
  },
  tabela: {
    called: 'table',
    title: 'Football league tables',
    text: 'Shows the table with points, wins, draws and losses, from the Brasileirão to the main leagues of Europe.',
    examples: [
      ['table pl', 'The Premier League table'],
      ['table br', 'The Brasileirão table'],
    ],
  },
  avisos: {
    called: 'announcements',
    title: "Turn the bot's notices on or off",
    text: 'Chooses whether the bot tells you about news and maintenance. In private chats the notices start off.',
    examples: [
      ['announcements', 'How to turn them on and off'],
      ['announcements off', 'Turns the notices off in the private chat'],
    ],
  },
  borges: {
    title: 'How many hookahs Borges has smoked',
    text: 'An inside joke that became a counter: every time someone asks, the number goes up.',
    examples: [['borges', 'The count so far']],
  },
  links: {
    called: 'invite',
    title: 'Links to invite the bot',
    text: 'Shows the site and the links to bring Resenhazord to WhatsApp, Discord and Telegram.',
    examples: [['invite', 'The links of the bot']],
  },
  menu: {
    title: 'See every command in the chat',
    text: 'Lists all that the bot does, or explains only the command you ask about.',
    examples: [
      ['menu', 'The list of commands'],
      ['menu score', 'How to use the scores'],
    ],
  },
  oi: {
    called: 'hi',
    title: 'Say hi to the bot',
    text: 'You say hi and the bot welcomes you. Good for knowing whether it is awake.',
    examples: [['hi', 'A welcome from the bot']],
  },
  alcorão: {
    called: 'quran',
    title: 'Random verse of the Quran',
    text: 'Get a random verse of the Quran, in Arabic and in Portuguese.',
    examples: [['quran', 'A verse in both languages']],
  },
  animal: {
    title: 'Photo and fun fact of an animal',
    text: 'Draws an animal and sends its photo with a fun fact.',
    examples: [['animal', 'The photo and the fact']],
  },
  anime: {
    title: 'Random anime and manga picker',
    text: 'Nothing to watch? The bot draws an anime or a manga, with cover and details. It can draw only from the best rated.',
    examples: [
      ['anime', 'A random anime'],
      ['manga', 'A random manga'],
      ['anime top 100', 'One of the 100 best rated'],
    ],
  },
  bandeira: {
    called: 'flag',
    title: 'Flag of a random country',
    text: 'Draws a country and sends its flag with some facts.',
    examples: [
      ['flag', 'A random flag'],
      ['flag detail', 'The flag with more about the country'],
    ],
  },
  bíblia: {
    called: 'bible',
    title: 'Bible verses in the group',
    text: 'Draws a verse, or sends the one you ask for, in a Portuguese translation.',
    examples: [
      ['bible', 'A random verse'],
      ['bible João 3:16', 'The verse you asked for'],
      ['bible Mateus 1:2-3', 'Several verses at once'],
    ],
  },
  carro: {
    called: 'car',
    title: 'Random car with its price in Brazil',
    text: 'Draws a car and sends its photo with model, year and price in FIPE, the Brazilian reference table.',
    examples: [['car', 'A random car']],
  },
  carta: {
    called: 'card',
    title: 'Draw a playing card',
    text: 'Draws a card from a full deck, to settle who pays the bill.',
    examples: [['card', 'A random card']],
  },
  cerveja: {
    called: 'beer',
    title: 'Discover a new beer',
    text: 'Draws a beer and sends its photo and details.',
    examples: [['beer', 'A random beer']],
  },
  comida: {
    called: 'food',
    title: 'Random recipe to cook today',
    text: 'Draws a recipe with a photo and how to make it.',
    examples: [['food', 'A random recipe']],
  },
  cr: {
    called: 'clashroyale',
    title: 'Random Clash Royale card and deck',
    text: 'Get a random Clash Royale card, or a whole deck.',
    examples: [
      ['clashroyale', 'A random card'],
      ['clashroyale deck', 'A random deck'],
    ],
  },
  d20: {
    title: 'Roll a 20-sided die',
    text: 'Rolls a d20 in the group, for the RPG table or to settle anything.',
    examples: [['d20', 'A number from 1 to 20']],
  },
  fato: {
    called: 'fact',
    title: 'Random fun fact, or the one of the day',
    text: 'Tells a random fun fact, or one about today.',
    examples: [
      ['fact', 'A random fact'],
      ['fact hoje', 'The fact of the day'],
    ],
  },
  filme: {
    called: 'movie',
    title: 'Random movie and series picker',
    text: 'Nothing to watch? The bot draws a movie or a series, with poster and details. It can draw only from the best rated.',
    examples: [
      ['movie', 'A random movie'],
      ['series', 'A random series'],
      ['movie top 100', 'One of the 100 best rated'],
    ],
  },
  fipe: {
    title: 'Price of a random car in Brazil',
    text: 'Draws a car and shows its price in FIPE, the Brazilian reference table.',
    examples: [['fipe', 'A car and its price']],
  },
  game: {
    title: 'Random game picker',
    text: 'Nothing to play? The bot draws a game, with cover and details.',
    examples: [['game', 'A random game']],
  },
  horóscopo: {
    called: 'horoscope',
    title: "Today's horoscope by sign",
    text: 'Tells what the stars hold for your sign today.',
    examples: [['horoscope leo', "Today's horoscope for Leo"]],
  },
  hs: {
    called: 'hearthstone',
    title: 'Random Hearthstone card',
    text: 'Get a random Hearthstone card, or open a pack.',
    examples: [
      ['hearthstone', 'A random card'],
      ['hearthstone booster', 'A pack of cards'],
    ],
  },
  jackpot: {
    called: 'slot',
    title: 'Emoji slot machine',
    text: 'Pulls the lever of an emoji slot machine. It is only for fun: no money involved.',
    examples: [['slot', 'The result of the spin']],
  },
  jogador: {
    called: 'player',
    title: 'Random football player',
    text: 'Draws one of the most valuable players in the world. You can choose the league, or get an EA FC style card.',
    examples: [
      ['player', 'A random player'],
      ['player fifa', 'The card of the player in EA FC'],
    ],
  },
  lol: {
    title: 'Random League of Legends champion',
    text: 'Draws the champion of your next match, and can send the build too.',
    examples: [
      ['lol', 'A random champion'],
      ['lol build', 'The champion with the build'],
    ],
  },
  mateus: {
    title: 'What are the odds of Mateus being born',
    text: 'An inside joke: the bot works out the odds of Mateus being born.',
    examples: [['mateus', "Today's odds"]],
  },
  mtg: {
    called: 'magic',
    title: 'Random Magic: The Gathering card',
    text: 'Get a random Magic card, or open a pack.',
    examples: [
      ['magic', 'A random card'],
      ['magic booster', 'A pack of cards'],
    ],
  },
  pokémon: {
    title: 'Random Pokémon picker',
    text: 'Draws a Pokémon with image and stats, or puts a whole team together.',
    examples: [
      ['pokémon', 'A random Pokémon'],
      ['pokémon team', 'A random team'],
    ],
  },
  pokémontcg: {
    called: 'ptcg',
    title: 'Random Pokémon TCG card',
    text: 'Get a random Pokémon TCG card, or open a pack.',
    examples: [
      ['ptcg', 'A random card'],
      ['ptcg booster', 'A pack of cards'],
    ],
  },
  puppy: {
    title: 'Photo of a dog or a cat',
    text: "Sends the photo of a dog or a cat, to make the group's day better.",
    examples: [
      ['puppy', 'A photo of a dog or a cat'],
      ['puppy cat', 'A photo of a cat'],
    ],
  },
  reels: {
    title: 'Random Instagram reel',
    text: 'Sends a reel from the Instagram feed straight to the chat.',
    examples: [['reels', 'A random reel']],
  },
  short: {
    title: 'Random YouTube short',
    text: 'Sends a random short, or one about what you search for. When YouTube refuses the download, the link comes instead.',
    examples: [
      ['short', 'A random short'],
      ['short cat falling', 'A short about the search'],
    ],
  },
  time: {
    called: 'team',
    title: 'Random football team',
    text: 'Draws a team with the value of its squad and its place in the table. The line-up can come too.',
    examples: [
      ['team', 'A random team'],
      ['team full', 'The team with its line-up'],
    ],
  },
  torá: {
    called: 'torah',
    title: 'Random verse of the Torah',
    text: 'Get a random verse of the Torah, in Hebrew and in Portuguese, or the one you ask for.',
    examples: [
      ['torah', 'A verse in both languages'],
      ['torah Exodus 3:14', 'The verse you asked for'],
    ],
  },
  ygo: {
    title: 'Random Yu-Gi-Oh! card',
    text: 'Get a random Yu-Gi-Oh! card, or open a pack.',
    examples: [
      ['ygo', 'A random card'],
      ['ygo booster', 'A pack of cards'],
    ],
  },
};
