/**
 * A fake core for the annotation canvas's stories and tests, which answers each medium with its
 * own file. Every station, code and medium is invented, and the photos and the clip are drawn
 * shapes (D-1082, C23 of D-1066).
 */

import { FakeLocalApi } from '../../api/fake-local-api.ts';
import {
  CallOutcome,
  type LocalApi,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import type { MediaFile, MediaView, SequenceToAnswer } from './sequence-view.ts';

/** The annotator of the fixtures. */
export const ANNOTATOR = '0190f2a4-7c3e-7d1a-9b2c-3d4e5f600001';

/** Her assignment on the batch. */
export const ASSIGNMENT = '0190f2a4-7c3e-7d1a-9b2c-3d4e5f600002';

/** The batch she took, with the size that frame 46:841 shows. */
export const BATCH = { code: 'KUY26-0516-5b02', size: 120 } as const;

function medium(number: number, kind: MediaView['kind'], takenAt: string): MediaView {
  return {
    medium: `0190f2a4-7c3e-7d1a-9b2c-3d4e5f6001${String(number).padStart(2, '0')}`,
    kind,
    state: 'available',
    taken_at: takenAt,
  };
}

/** The first photo of the sequence. */
export const FIRST_PHOTO = medium(1, 'still', '2025-05-16T14:11:12');

/** Three photos and a clip of station KUY03, as UC-02's main scenario has them. */
export const MEDIA: readonly MediaView[] = [
  FIRST_PHOTO,
  medium(2, 'still', '2025-05-16T14:11:13'),
  medium(3, 'still', '2025-05-16T14:11:14'),
  medium(4, 'clip', '2025-05-16T14:11:15'),
];

/** The sequence that get_next_sequence returns, with 106 left, itself included. */
export const SEQUENCE: SequenceToAnswer = {
  sequence: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f600010',
  blind: true,
  deployment: {
    station_code: 'KUY03',
    date: '2025-05-16',
    time: '14:11:12',
    height_band: { from_metres: 3000, to_metres: 3500 },
  },
  media: [...MEDIA],
  tracks: [],
  proposals: [],
  fields: [],
  sequences_left: 106,
};

/**
 * Writes bytes as the local API writes a medium's content: URL-safe base64.
 *
 * @param bytes - The file's bytes.
 * @returns The text that get_medium carries.
 */
export function base64Url(bytes: Uint8Array): string {
  let binary = '';
  for (const byte of bytes) {
    binary += String.fromCharCode(byte);
  }
  return btoa(binary).replaceAll('+', '-').replaceAll('/', '_');
}

/**
 * Reads the base64 of a data: address, such as Vite's inline import of a file.
 *
 * @param address - A data: address in base64.
 * @returns The same bytes in URL-safe base64.
 */
export function contentOfDataAddress(address: string): string {
  const comma = address.indexOf(',');
  return address
    .slice(comma + 1)
    .replaceAll('+', '-')
    .replaceAll('/', '_');
}

/**
 * Gives a medium's file as get_medium answers it.
 *
 * @param view - The medium.
 * @param content - The file's bytes in URL-safe base64, or null for a file not shown.
 * @param opens - Whether a reader decodes the file.
 * @returns The answer of get_medium.
 */
export function fileOf(view: MediaView, content: string | null, opens = true): MediaFile {
  return { medium: view.medium, kind: content === null ? null : view.kind, content, opens };
}

/**
 * A fake core that answers get_medium per medium and every other operation as FakeLocalApi
 * does, so a story shows each photo of a sequence with its own file.
 */
export class AnnotationCore implements LocalApi {
  readonly #others = new FakeLocalApi();
  readonly #files = new Map<string, OperationResult<'/media/get_medium'>>();

  /** The calls received so far, oldest first. */
  get calls(): FakeLocalApi['calls'] {
    return this.#others.calls;
  }

  /**
   * Sets the result of every later call to one operation.
   *
   * @param path - The operation's address.
   * @param result - The result that each call receives.
   * @returns The fake.
   */
  answer<P extends OperationPath>(path: P, result: OperationResult<P>): this {
    this.#others.answer(path, result);
    return this;
  }

  /**
   * Sets the result of get_medium for one medium.
   *
   * @param id - The medium.
   * @param result - The result of each call for it.
   * @returns The fake.
   */
  file(id: string, result: OperationResult<'/media/get_medium'>): this {
    this.#files.set(id, result);
    return this;
  }

  /**
   * Gives the result that the test set, the medium's own for get_medium.
   *
   * @param path - The operation's address.
   * @param input - The operation's input.
   * @returns The set result.
   */
  call<P extends OperationPath>(path: P, input: OperationInput<P>): Promise<OperationResult<P>> {
    const answer = this.#others.call(path, input);
    if (path !== '/media/get_medium') {
      return answer;
    }
    const { medium: id } = input as OperationInput<'/media/get_medium'>;
    const file = this.#files.get(id) as OperationResult<P> | undefined;
    return file === undefined ? answer : Promise.resolve(file);
  }

  /**
   * Adds a listener of the changed lists.
   *
   * @param listener - Receives each list that a test announces.
   * @returns A function that removes the listener.
   */
  onListChanged(listener: Parameters<LocalApi['onListChanged']>[0]): () => void {
    return this.#others.onListChanged(listener);
  }
}

/**
 * Makes the fake core of a sequence whose media all open.
 *
 * @param contents - The file of each medium, in URL-safe base64.
 * @param sequence - The sequence that get_next_sequence returns.
 * @returns The fake core.
 */
export function sequenceCore(
  contents: Readonly<Record<string, string>>,
  sequence: SequenceToAnswer | null = SEQUENCE,
): AnnotationCore {
  const core = new AnnotationCore()
    .answer('/annotation/get_next_sequence', { outcome: CallOutcome.Done, answer: sequence })
    .answer('/annotation/count_sequences_left', { outcome: CallOutcome.Done, answer: 106 });
  for (const view of sequence?.media ?? []) {
    const content = contents[view.medium];
    if (content !== undefined) {
      core.file(view.medium, { outcome: CallOutcome.Done, answer: fileOf(view, content) });
    }
  }
  return core;
}
