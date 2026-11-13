/**
 * The main process's client of the local API, the only code that sends the launch key.
 *
 * A page's call arrives as untrusted data, because any script that runs in a page can call the
 * bridge. The client therefore checks the call's shape and keeps every request on the local
 * API's origin before it adds the key (S9 of D-1061).
 */

import {
  HttpMethod,
  type LocalApiCall,
  type LocalApiReply,
  RefusalReason,
  ReplyOutcome,
} from '../shared/bridge.ts';
import type { CoreOrigin } from './core-origin.ts';
import type { LaunchKey } from './launch-key.ts';

/** The part of the Fetch API that the client uses, so tests can hand in a fake. */
export type HttpFetch = (url: string, init: RequestInit) => Promise<Response>;

const METHODS: ReadonlySet<string> = new Set(Object.values(HttpMethod));

const CORE_UNAVAILABLE: LocalApiReply = { outcome: ReplyOutcome.CoreUnavailable };

function refusal(reason: RefusalReason): LocalApiReply {
  return { outcome: ReplyOutcome.Refused, reason };
}

function isRecord(value: unknown): value is Readonly<Record<string, unknown>> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

/**
 * Reads a page's call, or tells that it is not one.
 *
 * @param value - What the page sent over the bridge.
 * @returns The call, or undefined when the method is unknown, the path is not text or a GET
 *   carries an input.
 */
export function readLocalApiCall(value: unknown): LocalApiCall | undefined {
  if (!isRecord(value)) {
    return undefined;
  }
  const { method, path, body } = value;
  if (typeof method !== 'string' || !METHODS.has(method) || typeof path !== 'string') {
    return undefined;
  }
  if (method === HttpMethod.Get) {
    // HTTP gives a GET no body, and fetch throws on one before any byte leaves. The page must
    // learn that its call cannot travel, never that the core is down.
    return body === undefined ? { method: HttpMethod.Get, path } : undefined;
  }
  return { method: method as Exclude<HttpMethod, typeof HttpMethod.Get>, path, body };
}

/**
 * Resolves a call's path on the local API, or tells that it leads elsewhere.
 *
 * A path such as `//example.org/x` or `http://example.org/x` would send the key to another
 * host, so only a path with one leading slash that stays on the origin passes. The comparison
 * of origins comes last and must stay: the URL parser deletes every tab, line feed and carriage
 * return first, so `/\t/example.org/x` passes the text checks and leads to example.org (S9 of
 * D-1061). The same deletion can hide a user name or a password before the local host, as in
 * `/\t/user:secret@127.0.0.1:4567/x`. Fetch throws on such an address before it connects, so
 * the client refuses it, and the page never hears that the core is down while it runs. A path
 * that the parser cannot read, such as `/\t/`, names no address and is refused too, so the page
 * gets a refusal in place of an error.
 *
 * @param origin - The origin of the local API.
 * @param path - The path that a page asked for.
 * @returns The address on the local API, or undefined when the path leaves it.
 */
export function addressOnLocalApi(origin: CoreOrigin, path: string): URL | undefined {
  if (!path.startsWith('/') || path.startsWith('//') || path.includes('\\')) {
    return undefined;
  }
  const address = URL.parse(path, origin);
  if (address?.origin !== origin || address.username !== '' || address.password !== '') {
    return undefined;
  }
  return address;
}

function encodedBody(body: unknown): string | undefined {
  try {
    return JSON.stringify(body);
  } catch {
    return undefined;
  }
}

async function readBody(response: Response): Promise<unknown> {
  const text = await response.text();
  if (text === '') {
    return null;
  }
  // The local API answers JSON, as FastAPI does; any other text reaches the page as it came.
  try {
    return JSON.parse(text) as unknown;
  } catch {
    return text;
  }
}

/** Sends the pages' calls to one launch of the core, with that launch's key. */
export class LocalApiClient {
  readonly #origin: CoreOrigin;
  readonly #launchKey: LaunchKey;
  readonly #fetch: HttpFetch;

  /**
   * Connects the client to one launch of the core.
   *
   * @param origin - The origin of the local API.
   * @param launchKey - The key of this launch.
   * @param fetchPort - The Fetch API; tests hand in a fake.
   */
  constructor(origin: CoreOrigin, launchKey: LaunchKey, fetchPort: HttpFetch = fetch) {
    this.#origin = origin;
    this.#launchKey = launchKey;
    this.#fetch = fetchPort;
  }

  /**
   * Sends one call of a page to the local API.
   *
   * @param value - What the page sent over the bridge.
   * @returns The core's answer, a refusal that names its reason, or the news that the core
   *   does not answer.
   */
  async send(value: unknown): Promise<LocalApiReply> {
    const call = readLocalApiCall(value);
    if (call === undefined) {
      return refusal(RefusalReason.InvalidCall);
    }
    const address = addressOnLocalApi(this.#origin, call.path);
    if (address === undefined) {
      return refusal(RefusalReason.OutsideLocalApi);
    }
    const headers: Record<string, string> = { Authorization: this.#launchKey.authorization() };
    // A redirect is never followed. A followed 307 or 308 would send the page's input outside the
    // local API, and the other host's answer would reach the page as the core's (S9 of D-1061).
    // The key itself would stay behind, since fetch drops the Authorization header on a redirect
    // to another origin. The redirect reaches the page as an answer with its status, because the
    // core did answer.
    const init: RequestInit = { method: call.method, headers, redirect: 'manual' };
    if (call.body !== undefined) {
      const body = encodedBody(call.body);
      if (body === undefined) {
        return refusal(RefusalReason.InvalidCall);
      }
      headers['Content-Type'] = 'application/json';
      init.body = body;
    }
    try {
      const response = await this.#fetch(address.href, init);
      return {
        outcome: ReplyOutcome.Answered,
        status: response.status,
        body: await readBody(response),
      };
    } catch {
      // The checks above leave fetch only one way to fail: the connection. The core has not
      // started, has stopped, or dropped the connection in the middle of its answer, and the
      // page shows that state instead of an error.
      return CORE_UNAVAILABLE;
    }
  }
}
