/**
 * The record files that went a day without their two time stamps, read from a coordinator's
 * unread notices of the kind «StampPending» (UC-10 E11, D-599).
 *
 * No operation of the catalog lists the files that wait for their stamps now. The core also keeps
 * a notice after the stamps arrive, so the dialog words each file in the past: it went a day
 * without its stamps.
 */

import { readKeys } from '../background-work/notice-view.ts';
import type { components } from '../../../shared/api/schema.ts';

/** A notice as `list_notices` gives it. */
export type Notice = components['schemas']['Notice'];

/** One record file that went a day without its stamps. */
export interface UnstampedFile {
  /** The start of the fingerprint of the key of the computer that sent the file. */
  readonly computer: string;
  /** The file's number in the series of that computer (D-581). */
  readonly number: number;
  /** When the coordinator's computer first saw the file. */
  readonly seenAt: Date;
}

// A record file's name ends with the first 16 characters of its computer's key and its number of
// four digits or more (D-582).
const NAME_END = /-([0-9a-f]{16})-(\d{4,})\.jsonl$/u;

function fileOf(notice: Notice): UnstampedFile | undefined {
  const keys = readKeys(notice.text);
  const file = keys?.['file'];
  const since = keys?.['since'];
  if (typeof file !== 'string' || typeof since !== 'string') {
    return undefined;
  }
  const name = NAME_END.exec(file);
  const seenAt = new Date(since);
  if (name?.[1] === undefined || name[2] === undefined || Number.isNaN(seenAt.getTime())) {
    return undefined;
  }
  return { computer: name[1], number: Number(name[2]), seenAt };
}

/**
 * Reads the files that the unread notices of pending stamps name.
 *
 * @param notices - The person's notices.
 * @returns The files in the order of the notices; a notice of another kind, one that she read and
 *     one whose text does not name a record file give no file.
 */
export function unstampedFilesOf(notices: readonly Notice[]): readonly UnstampedFile[] {
  return notices
    .filter((notice) => notice.kind === 'StampPending' && !notice.read)
    .flatMap((notice) => {
      const file = fileOf(notice);
      return file === undefined ? [] : [file];
    });
}
