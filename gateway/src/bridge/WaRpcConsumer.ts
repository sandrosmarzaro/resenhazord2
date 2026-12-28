import type BrokerPort from '../ports/BrokerPort.js';
import type WhatsAppPort from '../ports/WhatsAppPort.js';
import { personNames } from '../cache/index.js';

type RpcRequest =
  | { method: 'on_whatsapp'; jids: string[] }
  | { method: 'group_metadata'; jid: string }
  | { method: 'group_list' };

export default class WaRpcConsumer {
  private static readonly QUEUE = 'wa_rpc';

  constructor(
    private readonly broker: BrokerPort,
    private readonly whatsapp: WhatsAppPort,
  ) {}

  async start(): Promise<void> {
    await this.broker.respondRpc(WaRpcConsumer.QUEUE, (body) => this.handle(body));
  }

  private async handle(body: Buffer): Promise<Buffer> {
    const request = JSON.parse(body.toString()) as RpcRequest;
    const result = await this.dispatch(request);
    return Buffer.from(JSON.stringify(result));
  }

  private async dispatch(request: RpcRequest): Promise<unknown> {
    switch (request.method) {
      case 'on_whatsapp':
        return { results: await this.whatsapp.onWhatsApp(...request.jids) };
      case 'group_metadata':
        return personNames.fill(await this.whatsapp.groupMetadata(request.jid));
      case 'group_list':
        return { groups: await this.whatsapp.groupList() };
      default:
        return WaRpcConsumer.refuse(request);
    }
  }

  private static refuse(request: never): never {
    throw new Error(`Unknown wa_rpc request: ${JSON.stringify(request)}`);
  }
}
