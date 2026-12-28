import type { components } from './api/schema.js';

type Schemas = components['schemas'];
type Told = Exclude<Schemas['DeliveryStatus'], 'waiting' | 'sending'>;

const count = (many: number, one: string, more: string) => `${many} ${many === 1 ? one : more}`;

const pt = {
  title: 'Avisar os grupos',
  how: 'No WhatsApp sai um por vez, das 9h às 21h, até 100 por dia. Um admin desliga no grupo com ,config off avisos. No privado, só recebe quem mandou ,avisos on.',
  receive: (many: number) => count(many, 'chat recebe', 'chats recebem'),
  chats: (many: number) => count(many, 'chat', 'chats'),
  refresh: 'Atualizar',
  list: 'Avisos',
  attachment: (name: string) => `Anexo: ${name}`,
  retryRetract: 'Tentar os que faltaram',
  saved: 'Rascunho salvo. Ninguém recebeu nada ainda.',
  detached: 'Tirei o anexo.',
  tested: 'Mandei só pra você. Olha o privado do bot.',
  untested: { 409: 'O bot não sabe por onde te mandar. Falta o seu contato no OWNER_JIDS.' },
  refusals: {
    401: 'Sua sessão acabou. Entra de novo.',
    400: 'Essa hora já passou.',
    413: 'O anexo passa de 10 MB, o limite do Discord.',
    409: 'Esse aviso mudou enquanto você olhava. Confere a lista.',
    422: 'Ninguém nessas plataformas recebe avisos.',
    503: 'A plataforma não respondeu. Tenta de novo daqui a pouco.',
  },
  actions: {
    edit: 'Mudar',
    test: 'Mandar só pra mim',
    send: 'Mandar pra todos',
    schedule: 'Agendar',
    delete: 'Apagar',
    unschedule: 'Cancelar o horário',
    stop: 'Parar',
    resume: 'Continuar',
    retract: 'Apagar para todos',
  },
  editor: {
    edit: 'Mudar o rascunho',
    write: 'Escrever',
    message: 'Mensagem',
    example: '*Novidade*: agora o bot...',
    length: (length: number, limit: number) => `${length} de ${limit}. Vale *negrito* e _itálico_.`,
    where: 'Para onde',
    silent: 'sem resposta',
    attach: 'Anexo, se quiser',
    detach: (name: string) => `Tirar ${name}`,
    save: 'Salvar rascunho',
    cancel: 'Deixar como estava',
  },
  schedule: {
    title: 'Agendar',
    when: 'Quando',
    save: 'Agendar o aviso',
    cancel: 'Agora não',
  },
  ask: {
    send: {
      title: 'Mandar pra todos',
      accept: 'Mandar',
      text: (chats: string, platforms: string) =>
        `Vai para ${chats} em ${platforms}. Dá pra apagar depois, mas quem já leu, leu.`,
    },
    retract: {
      title: 'Apagar para todos',
      accept: 'Apagar de todos',
      text: 'O bot apaga a mensagem em cada chat, onde a plataforma ainda deixar. O Telegram só deixa nas primeiras 48 horas.',
    },
    delete: {
      title: 'Apagar o rascunho',
      accept: 'Apagar rascunho',
      text: 'O texto some de vez. Ninguém recebeu esse aviso.',
    },
  },
  situation: {
    draft: (places: string) => `Rascunho. ${places}`,
    due: (moment: string, places: string) => `Sai em ${moment}. ${places}`,
    written: (moment: string) => `Escrito em ${moment}. `,
    queued: (many: number) => `${many} na fila`,
    status: {
      draft: '',
      scheduled: 'Agendado.',
      retracting: 'Apagando para todos.',
      retracted: 'Apagado para todos.',
      sending: 'Mandando agora.',
      done: 'Terminado.',
      stopped: 'Parado.',
    } as Record<NonNullable<Schemas['Announcement']['status']>, string>,
    stopped: {
      person: 'Alguém parou.',
      session_lost: 'Parou sozinho: o WhatsApp precisa ser pareado de novo.',
      failures: 'Parou sozinho: cinco envios seguidos falharam.',
    } as Record<Schemas['StopReason'], string>,
    results: {
      sent: (many) => count(many, 'mandado', 'mandados'),
      failed: (many) => count(many, 'falhou', 'falharam'),
      unknown: (many) => `${many} sem saber se chegou`,
      skipped: (many) => count(many, 'pulado', 'pulados'),
      retracted: (many) => count(many, 'apagado', 'apagados'),
      kept: (many) => `${many} sem dar pra apagar`,
    } as Record<Told, (many: number) => string>,
  },
};

export type AnnouncementTexts = typeof pt;

const en: AnnouncementTexts = {
  title: 'Announce to the groups',
  how: 'On WhatsApp they go one at a time, from 9 AM to 9 PM, up to 100 a day. An admin turns them off in the group with ,config off avisos. In private, only who sent ,announcements on gets them.',
  receive: (many) => count(many, 'chat gets it', 'chats get it'),
  chats: (many) => count(many, 'chat', 'chats'),
  refresh: 'Refresh',
  list: 'Announcements',
  attachment: (name) => `Attachment: ${name}`,
  retryRetract: 'Try the ones left',
  saved: 'Draft saved. Nobody got anything yet.',
  detached: 'I took the attachment off.',
  tested: 'I sent it only to you. Look at your private chat with the bot.',
  untested: {
    409: 'The bot does not know where to send it to you. Your contact is missing from OWNER_JIDS.',
  },
  refusals: {
    401: 'Your session is over. Sign in again.',
    400: 'That time has already passed.',
    413: 'The attachment is over 10 MB, the limit of Discord.',
    409: 'That announcement changed while you were looking. Check the list.',
    422: 'Nobody on those platforms gets announcements.',
    503: 'The platform did not answer. Try again in a little while.',
  },
  actions: {
    edit: 'Edit',
    test: 'Send only to me',
    send: 'Send to everyone',
    schedule: 'Schedule',
    delete: 'Delete',
    unschedule: 'Cancel the time',
    stop: 'Stop',
    resume: 'Resume',
    retract: 'Delete for everyone',
  },
  editor: {
    edit: 'Edit the draft',
    write: 'Write',
    message: 'Message',
    example: '*News*: now the bot...',
    length: (length, limit) => `${length} of ${limit}. *Bold* and _italic_ work.`,
    where: 'Where to',
    silent: 'no answer',
    attach: 'Attachment, if you want',
    detach: (name) => `Take off ${name}`,
    save: 'Save draft',
    cancel: 'Leave it as it was',
  },
  schedule: {
    title: 'Schedule',
    when: 'When',
    save: 'Schedule the announcement',
    cancel: 'Not now',
  },
  ask: {
    send: {
      title: 'Send to everyone',
      accept: 'Send',
      text: (chats, platforms) =>
        `It goes to ${chats} on ${platforms}. You can delete it later, but who read it, read it.`,
    },
    retract: {
      title: 'Delete for everyone',
      accept: 'Delete from all',
      text: 'The bot deletes the message in each chat, where the platform still allows it. Telegram only does in the first 48 hours.',
    },
    delete: {
      title: 'Delete the draft',
      accept: 'Delete draft',
      text: 'The text is gone for good. Nobody got this announcement.',
    },
  },
  situation: {
    draft: (places) => `Draft. ${places}`,
    due: (moment, places) => `Goes out on ${moment}. ${places}`,
    written: (moment) => `Written on ${moment}. `,
    queued: (many) => `${many} in the queue`,
    status: {
      draft: '',
      scheduled: 'Scheduled.',
      retracting: 'Deleting for everyone.',
      retracted: 'Deleted for everyone.',
      sending: 'Sending now.',
      done: 'Finished.',
      stopped: 'Stopped.',
    },
    stopped: {
      person: 'Someone stopped it.',
      session_lost: 'It stopped by itself: WhatsApp has to be paired again.',
      failures: 'It stopped by itself: five sends in a row failed.',
    },
    results: {
      sent: (many) => `${many} sent`,
      failed: (many) => `${many} failed`,
      unknown: (many) => `${many} that may not have arrived`,
      skipped: (many) => `${many} skipped`,
      retracted: (many) => `${many} deleted`,
      kept: (many) => `${many} that can not be deleted`,
    },
  },
};

export const announcementTexts = { pt, en };
