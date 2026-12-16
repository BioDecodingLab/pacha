/**
 * PACHA's own update source: a feed on the loopback address that offers one version.
 *
 * electron-updater installs from a feed, as a web server describes it. PACHA's installers come
 * from a folder of releases in the organisation's cloud folder (D-1074), and the core has already
 * downloaded one of them and checked its signature against the release key (D-592). The feed
 * hands electron-updater exactly that file, with the SHA-512 that the core computed while it
 * checked, so electron-updater refuses a file that changed after the check. The feed answers on
 * the computer's own address only, offers no other file and lives for one install.
 */

import { createReadStream } from 'node:fs';
import { stat } from 'node:fs/promises';
import { createServer, type Server, type ServerResponse } from 'node:http';
import type { AddressInfo } from 'node:net';
import { basename } from 'node:path';
import { pipeline } from 'node:stream';

import type { ReadyUpdate } from './ready-update.ts';

const LOOPBACK = '127.0.0.1';

/**
 * Writes a version as the three numbers that semantic versions have.
 *
 * @param version - One to three numbers, such as `1.1`, as the core writes a version.
 * @returns The three numbers, such as `1.1.0`, which electron-updater compares.
 */
export function semanticVersion(version: string): string {
  const numbers = version.split('.');
  while (numbers.length < 3) {
    numbers.push('0');
  }
  return numbers.join('.');
}

/**
 * Writes the feed's description of the version, in the form electron-updater reads.
 *
 * @param update - The version that the core named.
 * @param releaseDate - When the feed was made; electron-updater needs a date and shows none.
 * @returns The text of a `latest.yml` file. Each value is a JSON string, which YAML reads too.
 */
export function feedDescription(update: ReadyUpdate, releaseDate: Date): string {
  const name = JSON.stringify(basename(update.packagePath));
  return [
    `version: ${JSON.stringify(semanticVersion(update.version))}`,
    'files:',
    `  - url: ${name}`,
    `    sha512: ${JSON.stringify(update.sha512)}`,
    `    size: ${String(update.size)}`,
    `path: ${name}`,
    `sha512: ${JSON.stringify(update.sha512)}`,
    `releaseDate: ${JSON.stringify(releaseDate.toISOString())}`,
    '',
  ].join('\n');
}

function refuse(response: ServerResponse, status: number): void {
  response.writeHead(status, { 'Content-Length': 0 });
  response.end();
}

async function sendPackage(update: ReadyUpdate, response: ServerResponse): Promise<void> {
  const size = (await stat(update.packagePath)).size;
  if (size !== update.size) {
    // The file changed since the core checked it, so the installer must not take it.
    refuse(response, 409);
    return;
  }
  response.writeHead(200, {
    'Content-Type': 'application/octet-stream',
    'Content-Length': size,
  });
  // A caller that leaves half way must not leave the file open, which pipeline guarantees.
  pipeline(createReadStream(update.packagePath), response, () => undefined);
}

/** A feed that serves one checked version while an install reads it. */
export class UpdateFeed {
  readonly #server: Server;
  /** The feed's address, which electron-updater takes as its base. */
  readonly url: string;

  private constructor(server: Server, bound: AddressInfo) {
    this.#server = server;
    // The address comes from the socket, not from the constant that was asked for, so a feed that
    // listened on every address would show it in its own url.
    this.url = `http://${bound.address}:${String(bound.port)}/`;
  }

  /**
   * Starts serving a version on a port that the system chooses.
   *
   * @param update - The version that the core named, with its installer.
   * @param releaseDate - The date that the feed's description shows.
   * @returns The running feed.
   */
  static async start(update: ReadyUpdate, releaseDate: Date = new Date()): Promise<UpdateFeed> {
    const description = feedDescription(update, releaseDate);
    const packageName = `/${encodeURIComponent(basename(update.packagePath))}`;
    const server = createServer((request, response) => {
      if (request.method !== 'GET') {
        refuse(response, 405);
        return;
      }
      // A caller names the file by its path only; the query and the fragment do not matter.
      const path = (request.url ?? '').split('?')[0] ?? '';
      if (path.endsWith('.yml')) {
        response.writeHead(200, { 'Content-Type': 'text/yaml; charset=utf-8' });
        response.end(description);
      } else if (path === packageName) {
        sendPackage(update, response).catch(() => {
          refuse(response, 500);
        });
      } else {
        refuse(response, 404);
      }
    });
    await new Promise<void>((resolve, reject) => {
      server.once('error', reject);
      server.listen(0, LOOPBACK, resolve);
    });
    return new UpdateFeed(server, server.address() as AddressInfo);
  }

  /** Stops serving, and ends the connections that are still open. */
  close(): Promise<void> {
    return new Promise((resolve) => {
      this.#server.close(() => {
        resolve();
      });
      this.#server.closeAllConnections();
    });
  }
}
