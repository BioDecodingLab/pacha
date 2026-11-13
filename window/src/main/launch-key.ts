/**
 * The launch key: the secret that the window makes at each start and hands the core (S9 of
 * D-1061).
 *
 * Every request to the local API carries the key, so a web page or another program on the same
 * computer cannot call the core. The key never appears in a log, a printed form or a page.
 */

import { randomBytes } from 'node:crypto';
import { inspect } from 'node:util';

/**
 * The number of random bytes in a key.
 *
 * 32 bytes give 256 bits, out of reach of guessing, and their base64url text of 43 characters
 * passes the core's minimum of 32 characters (MINIMUM_LENGTH in `pacha.local_api.launch_key`).
 */
export const LAUNCH_KEY_BYTES = 32;

/** A source of random bytes, such as Node's `randomBytes`. */
export type RandomBytes = (size: number) => Buffer;

const HIDDEN = 'LaunchKey(hidden)';

/** The secret of one launch, which hides its text from every printed form. */
export class LaunchKey {
  readonly #text: string;

  private constructor(text: string) {
    this.#text = text;
  }

  /**
   * Makes the key of a new launch.
   *
   * @param random - The source of random bytes; tests hand in a fixed one.
   * @returns A key of LAUNCH_KEY_BYTES random bytes, written in base64url.
   */
  static create(random: RandomBytes = randomBytes): LaunchKey {
    return new LaunchKey(random(LAUNCH_KEY_BYTES).toString('base64url'));
  }

  /**
   * Gives the value of the Authorization header that every call to the local API carries.
   *
   * @returns `Bearer` and the key's text, the HTTP standard's bearer scheme.
   */
  authorization(): string {
    return `Bearer ${this.#text}`;
  }

  /**
   * Gives the key's text, which only the core's start receives.
   *
   * @returns The key's text.
   */
  handOver(): string {
    return this.#text;
  }

  /** @returns A placeholder, because logs never hold a key (QA-0). */
  toString(): string {
    return HIDDEN;
  }

  /** @returns A placeholder, so a key inside an object that becomes JSON stays hidden. */
  toJSON(): string {
    return HIDDEN;
  }

  /** @returns A placeholder for Node's `console.log` and `util.inspect`. */
  [inspect.custom](): string {
    return HIDDEN;
  }
}
