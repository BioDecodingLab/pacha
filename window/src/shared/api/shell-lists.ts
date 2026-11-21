/**
 * The lists of the Desktop shell that the core announces over its WebSocket (D-1059).
 *
 * The core keeps the lists, and its socket `/changes` sends one message per changed list, such
 * as `{"list": "notices"}`. A page then reads that list again through its address. The names
 * mirror the core's enumeration ShellList, which a test reads from the core's source, so the two
 * cannot drift apart unnoticed.
 */

/** The four lists of the Desktop shell. */
export const ShellList = {
  /** The background work of UC-50, with its progress and time left. */
  BackgroundTasks: 'background_tasks',
  /** The queue of heavy tasks that share the computer's processor or GPU. */
  HardwareQueue: 'hardware_queue',
  /** The notices of UC-51. */
  Notices: 'notices',
  /** The log of measured times. */
  MeasurementEvents: 'measurement_events',
} as const;

/** One of the lists of the Desktop shell. */
export type ShellList = (typeof ShellList)[keyof typeof ShellList];

const SHELL_LISTS: ReadonlySet<string> = new Set(Object.values(ShellList));

function isShellList(value: unknown): value is ShellList {
  return typeof value === 'string' && SHELL_LISTS.has(value);
}

/**
 * Reads the list that one message of the core names.
 *
 * @param text - The message's text, as the socket delivered it.
 * @returns The list, or undefined when the text is no message of a changed list.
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
