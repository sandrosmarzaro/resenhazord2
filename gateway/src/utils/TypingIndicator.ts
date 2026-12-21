import type WhatsAppPort from '../ports/WhatsAppPort.js';

export default class TypingIndicator {
  static async start(whatsapp: WhatsAppPort, jid: string): Promise<void> {
    try {
      await whatsapp.sendPresenceUpdate('composing', jid);
    } catch {
      // best-effort — never block command execution
    }
  }

  static async stop(whatsapp: WhatsAppPort, jid: string): Promise<void> {
    try {
      await whatsapp.sendPresenceUpdate('paused', jid);
    } catch {
      // best-effort — never block command execution
    }
  }
}
