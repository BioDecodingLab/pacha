/**
 * The address of the core's local API, which answers only on this computer.
 *
 * The core binds the loopback address 127.0.0.1 on a port that the system chooses, so two
 * launches or two tests never fight over one port (D-1119).
 */

declare const coreOriginBrand: unique symbol;

/** The origin of the local API, such as `http://127.0.0.1:52817`. */
export type CoreOrigin = string & { readonly [coreOriginBrand]: true };

const HIGHEST_PORT = 65_535;

/**
 * Makes the origin of the local API from the port that the core reports.
 *
 * @param port - The port that the core bound.
 * @returns The origin on the loopback address, as the URL standard writes it.
 * @throws RangeError when the port is not a whole number from 1 to 65535.
 */
export function coreOrigin(port: number): CoreOrigin {
  if (!Number.isInteger(port) || port < 1 || port > HIGHEST_PORT) {
    throw new RangeError(`${String(port)} is not a port from 1 to ${String(HIGHEST_PORT)}.`);
  }
  // The URL standard leaves out http's default port 80, and the client refuses every address
  // whose origin differs from this text, so the text comes from the same parser (S9 of D-1061).
  return new URL(`http://127.0.0.1:${String(port)}`).origin as CoreOrigin;
}

/**
 * Gives the WebSocket address of a path on the local API.
 *
 * @param origin - The origin of the local API.
 * @param path - The socket's path, starting with one slash.
 * @returns The same host and port under the `ws` scheme.
 */
export function coreSocketUrl(origin: CoreOrigin, path: string): string {
  const url = new URL(path, origin);
  url.protocol = 'ws:';
  return url.href;
}
