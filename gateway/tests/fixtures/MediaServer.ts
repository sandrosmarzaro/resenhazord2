import { createServer, type IncomingMessage, type ServerResponse, type Server } from 'node:http';
import type { AddressInfo } from 'node:net';

type Route = (request: IncomingMessage, response: ServerResponse) => void;

// Stands in for the core's GET /media/{id}: a real HTTP server on a free local port.
export async function startMediaServer(
  route: Route,
): Promise<{ url: string; close(): Promise<void> }> {
  const server: Server = createServer(route);
  await new Promise<void>((resolve) => server.listen(0, '127.0.0.1', resolve));
  const { port } = server.address() as AddressInfo; // listen on a port always yields AddressInfo
  return {
    url: `http://127.0.0.1:${port}/media/abc`,
    close: () =>
      new Promise<void>((resolve) => {
        server.closeAllConnections();
        server.close(() => resolve());
      }),
  };
}

export function serves(body: Buffer): Route {
  return (_request, response) => {
    response.writeHead(200, { 'Content-Length': body.length });
    response.end(body);
  };
}
