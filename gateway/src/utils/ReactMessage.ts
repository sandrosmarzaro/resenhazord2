import type { WAMessage } from '@whiskeysockets/baileys';
import type WhatsAppPort from '../ports/WhatsAppPort.js';

export default class ReactMessage {
  static async run(whatsapp: WhatsAppPort, data: WAMessage): Promise<void> {
    const jid = data.key.remoteJid;
    if (!jid) return;
    await whatsapp.sendMessage(jid, {
      react: {
        text: '👍',
        key: data.key,
      },
    });
  }
}
