/**
 * The main process's WebSocket to the core, which relays the core's messages to the pages.
 *
 * The core pushes the changes of the Desktop shell's lists over this socket (D-1059). The main
 * process opens it with the launch key in the Authorization header, which a page's WebSocket
 * could not send (S9 of D-1061).
 */

import WebSocket from 'ws';

import type { LaunchKey } from './launch-key.ts';

/** The part of a WebSocket that the relay uses, so tests can hand in a fake. */
export interface SocketConnection {
  on(event: 'message', listener: (data: WebSocket.RawData, isBinary: boolean) => void): unknown;
  on(event: 'error', listener: (error: Error) => void): unknown;
  on(event: 'close', listener: (code: number) => void): unknown;
  close(): void;
}

/** What the relay does with the socket's messages and its end. */
export interface CoreSocketListeners {
  /** Receives each text message of the core. */
  readonly message: (text: string) => void;
  /** Learns that the socket closed, with the close code of RFC 6455. */
  readonly closed: (code: number) => void;
}

/** Opens a WebSocket with the given headers on its opening request. */
export type SocketOpener = (
  url: string,
  headers: Readonly<Record<string, string>>,
) => SocketConnection;

const openWithWs: SocketOpener = (url, headers) => new WebSocket(url, { headers: { ...headers } });

function messageText(data: WebSocket.RawData): string {
  if (Array.isArray(data)) {
    return Buffer.concat(data).toString('utf8');
  }
  if (data instanceof ArrayBuffer) {
    return Buffer.from(data).toString('utf8');
  }
  return data.toString('utf8');
}

/** One open WebSocket to the core; closing it, or leaving a `using` block, ends the relay. */
export class CoreSocket implements Disposable {
  readonly #connection: SocketConnection;

  /**
   * Opens the socket and relays each text message.
   *
   * @param url - The socket's address on the local API.
   * @param launchKey - The key of this launch.
   * @param listeners - What to do with each message and with the socket's end.
   * @param open - Opens the WebSocket; tests hand in a fake.
   */
  constructor(
    url: string,
    launchKey: LaunchKey,
    listeners: CoreSocketListeners,
    open: SocketOpener = openWithWs,
  ) {
    this.#connection = open(url, { Authorization: launchKey.authorization() });
    this.#connection.on('message', (data, isBinary) => {
      // The core sends JSON text; a binary frame has no reader in the pages, so it stops here.
      if (!isBinary) {
        listeners.message(messageText(data));
      }
    });
    // A refused opening or a lost connection emits an error before the close. Without a
    // listener, Node would throw the error and end the main process, so the close alone reports
    // the end.
    this.#connection.on('error', () => undefined);
    this.#connection.on('close', (code) => {
      listeners.closed(code);
    });
  }

  /** Closes the socket. */
  close(): void {
    this.#connection.close();
  }

  /** Closes the socket at the end of a `using` block. */
  [Symbol.dispose](): void {
    this.close();
  }
}
