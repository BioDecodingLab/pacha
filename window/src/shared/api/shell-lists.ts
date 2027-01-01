/**
 * The names that the core announces over its WebSocket (D-1059): the lists of the Desktop shell
 * and the exchange.
 *
 * The core keeps the lists, and its socket `/changes` sends one message per changed list, such
 * as `{"list": "notices"}`, or `{"list": "exchange"}` for the exchange. A page then reads that
 * list, or the exchange's standing, again through its address. The names
 * mirror the core's enumeration ShellList, which a test reads from the core's source, so the two
 * cannot drift apart unnoticed.
 */

/** The four lists of the Desktop shell, and the exchange. */
export const ShellList = {
  /** The background work of UC-50, with its progress and time left. */
  BackgroundTasks: 'background_tasks',
  /** The queue of heavy tasks that share the computer's processor or GPU. */
  HardwareQueue: 'hardware_queue',
  /** The notices of UC-51. */
  Notices: 'notices',
  /** The log of measured times. */
  MeasurementEvents: 'measurement_events',
  // No list of the shell: records entered the outbox, or an exchange started or ended, so the
  // pill reads its standing again (UC-10, D-1114).
  Exchange: 'exchange',
} as const;

/** One of the names that the core announces. */
export type ShellList = (typeof ShellList)[keyof typeof ShellList];

const SHELL_LISTS: ReadonlySet<string> = new Set(Object.values(ShellList));

function isShellList(value: unknown): value is ShellList {
  return typeof value === 'string' && SHELL_LISTS.has(value);
}

/**
 * Reads the name that one message of the core carries.
 *
 * @param text - The message's text, as the socket delivered it.
 * @returns The name, or undefined when the text is no message of a change.
 */
export function readListChanged(text: string): ShellList | undefined {
  let message: unknown;
  try {
    message = JSON.parse(text);
  } catch {
    // A message that is not JSON names no list. The window drops it, because a page that threw
    // here would stop hearing every later change.
    return undefined;
  }
  if (typeof message !== 'object' || message === null || !('list' in message)) {
    return undefined;
  }
  return isShellList(message.list) ? message.list : undefined;
}
