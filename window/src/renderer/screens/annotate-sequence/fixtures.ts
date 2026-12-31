/**
 * A fake core for the annotation canvas's stories and tests, which answers each medium with its
 * own file. Every station, code and medium is invented, and the photos and the clip are drawn
 * shapes (D-1082, C23 of D-1066).
 */

import type { components } from '../../../shared/api/schema.ts';
import { FakeLocalApi } from '../../api/fake-local-api.ts';
import {
  CallOutcome,
  type LocalApi,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import {
  COUNT_ABOVE_TRACKS_RULE,
  MISSING_FIELD_RULE,
  type RuleViolation,
} from './answer-checks.ts';
import type { ChoiceView, FieldStatus, FieldToAnswer, TrackView } from './answer-draft.ts';
import type { SequenceAnswer } from './save-answer.ts';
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

/**
 * Gives a fixture that a test reads by position, and fails with a clear message when it is
 * missing, so a test never needs a non-null assertion.
 *
 * @param value - The element at the position, or undefined when the list is shorter.
 * @returns The element.
 * @throws Error when the position holds no element, a fault of the test.
 */
export function required<T>(value: T | undefined): T {
  if (value === undefined) {
    throw new Error('The fixture has no element at that position.');
  }
  return value;
}

function field(number: number): string {
  return `0190f2a4-7c3e-7d1a-9b2c-3d4e5f6002${String(number).padStart(2, '0')}`;
}

function value(number: number): string {
  return `0190f2a4-7c3e-7d1a-9b2c-3d4e5f6003${String(number).padStart(2, '0')}`;
}

/** The identifier of each field of the fixtures. */
export const FIELD_IDS = {
  species: field(1),
  count: field(2),
  behaviour: field(3),
  sex: field(4),
  lifeStage: field(5),
} as const;

function choice(number: number, name: string, extra: Partial<ChoiceView> = {}): ChoiceView {
  return {
    value: value(number),
    name,
    name_translations: [],
    definition: null,
    definition_translations: [],
    scientific_name: null,
    rank: null,
    shown_first: false,
    last_answered_at: null,
    ...extra,
  };
}

function species(
  number: number,
  name: string,
  scientific: string,
  rank: ChoiceView['rank'],
  extra: Partial<ChoiceView> = {},
): ChoiceView {
  return choice(number, name, { scientific_name: scientific, rank, ...extra });
}

/** The species list of the invented organisation: its first values and a few others. */
export const SPECIES_CHOICES: readonly ChoiceView[] = [
  species(1, 'Tapir de montaña', 'Tapirus pinchaque', 'species', {
    shown_first: true,
    last_answered_at: '2026-11-20T10:30:00Z',
  }),
  species(2, 'Oso andino', 'Tremarctos ornatus', 'species', { shown_first: true }),
  species(3, 'Tigrillo', 'Leopardus tigrinus', 'species', { shown_first: true }),
  species(4, 'Puma', 'Puma concolor', 'species', { shown_first: true }),
  species(5, 'Venado de cola blanca', 'Odocoileus virginianus', 'species', {
    shown_first: true,
    last_answered_at: '2026-11-20T09:15:00Z',
  }),
  species(6, 'Zorro andino', 'Lycalopex culpaeus', 'species', {
    shown_first: true,
    last_answered_at: '2026-11-19T16:40:00Z',
  }),
  species(7, 'Felinos pequeños', 'Leopardus', 'genus', { shown_first: true }),
  species(8, 'Comadrejas y afines', 'Mustelidae', 'family', { shown_first: true }),
  species(9, 'Aves', 'Aves', 'class', { shown_first: true }),
  species(10, 'Águila mora', 'Geranoaetus melanoleucus', 'species'),
  species(11, 'Conejo de monte', 'Sylvilagus andinus', 'species'),
  species(12, 'Ratones y afines', 'Rodentia', 'order'),
];

function behaviour(number: number, name: string, definition: string): ChoiceView {
  return choice(40 + number, name, { definition });
}

/** The behaviours of the invented organisation, each with its one-line definition (D-808). */
export const BEHAVIOUR_CHOICES: readonly ChoiceView[] = [
  behaviour(1, 'Camina', 'Avanza al paso.'),
  behaviour(2, 'Corre', 'Avanza a la carrera.'),
  behaviour(3, 'Come', 'Come, pasta, ramonea u hoza en busca de comida.'),
  behaviour(4, 'Descansa', 'Está echado, sentado o quieto.'),
];

function listField(
  id: string,
  name: string,
  choices: readonly ChoiceView[],
  extra: Partial<FieldToAnswer> = {},
): FieldToAnswer {
  return {
    field: id,
    name,
    name_translations: [],
    kind: 'list of values',
    several_values: false,
    answer_granularity: 'one answer per animal',
    unit: null,
    range: null,
    depends_on: [],
    choices: [...choices],
    ...extra,
  };
}

/**
 * The fields of the invented batch, as list_fields_to_answer gives them: each field after the
 * fields it depends on, and the others by name (D-805).
 */
export const FIELDS: readonly FieldToAnswer[] = [
  listField(FIELD_IDS.species, 'Especie', SPECIES_CHOICES, { kind: 'species' }),
  listField(FIELD_IDS.count, 'Cuántos', [], {
    kind: 'number',
    unit: '',
    depends_on: [FIELD_IDS.species],
  }),
  listField(FIELD_IDS.behaviour, 'Qué hace', BEHAVIOUR_CHOICES, {
    several_values: true,
    answer_granularity: 'time ranges along the track',
  }),
  listField(FIELD_IDS.sex, 'Sexo', [choice(50, 'Macho'), choice(51, 'Hembra')], {
    depends_on: [FIELD_IDS.species],
  }),
];

/** The progress of each field on the sequence: she answered none yet. */
export const FIELD_STATUSES: readonly FieldStatus[] = FIELDS.map((one) => ({
  field: one.field,
  progress: 'Missing',
  choices: one.choices.map((entry) => ({ value: entry.value, definition: entry.definition })),
}));

function track(number: number, kind: TrackView['observation_type'] = 'animal'): TrackView {
  return {
    track: `0190f2a4-7c3e-7d1a-9b2c-3d4e5f6004${String(number).padStart(2, '0')}`,
    observation_type: kind,
    best_view: FIRST_PHOTO.medium,
    boxes: [],
    field_answers: [],
    behaviour_spans: [],
    following_progress: null,
    individual: null,
  };
}

/** The three animals that the detector followed across the media. */
export const TRACKS: readonly TrackView[] = [track(1), track(2), track(3)];

/** A person that the detector followed, for a sequence that holds people (UC-02 V8). */
export const PERSON_TRACK: TrackView = track(4, 'person');

/** A vehicle that the detector followed, which takes no field either (frame 490:948). */
export const VEHICLE_TRACK: TrackView = track(5, 'vehicle');

/** The sequence that get_next_sequence returns, with 106 left, itself included. */
export const SEQUENCE: SequenceToAnswer = {
  sequence: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f600010',
  blind: false,
  deployment: {
    station_code: 'KUY03',
    date: '2025-05-16',
    time: '14:11:12',
    height_band: { from_metres: 3000, to_metres: 3500 },
  },
  media: [...MEDIA],
  tracks: [...TRACKS],
  proposals: [],
  fields: [...FIELD_STATUSES],
  sequences_left: 106,
};

/** The violation that the core gives for a field without an answer on a track (UC-02 E8). */
export function missingField(field: string, track: string): RuleViolation {
  return { rule: MISSING_FIELD_RULE, field, track, severity: 'Error' };
}

/** The violation that the core gives for a count above the tracks of its species (UC-02 E5). */
export function countAboveTracks(field: string, track: string): RuleViolation {
  return { rule: COUNT_ABOVE_TRACKS_RULE, field, track, severity: 'Warning' };
}

/** The sequence that follows SEQUENCE once she saves it: one animal, with 105 left. */
export const NEXT_SEQUENCE: SequenceToAnswer = {
  ...SEQUENCE,
  sequence: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f600011',
  tracks: [track(11)],
  sequences_left: 105,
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

  /**
   * Tells every listener that a list changed, as the core does over its WebSocket.
   *
   * @param list - The changed list.
   */
  announce(list: Parameters<FakeLocalApi['announce']>[0]): void {
    this.#others.announce(list);
  }
}

// Every stage of the preparation has ended, since she saves only then (UC-02 E7.2).
const NO_STAGE_LEFT: OperationResult<'/media/get_preparation_progress'> = {
  outcome: CallOutcome.Done,
  answer: { stages: [], stages_left: 0 },
};

/**
 * Makes the fake core of a sequence whose media all open.
 *
 * @param contents - The file of each medium, in URL-safe base64.
 * @param sequence - The sequence that get_next_sequence returns.
 * @param fields - The fields that list_fields_to_answer returns.
 * @param fake - The fake core to set up, when a test needs one that answers on its own.
 * @returns The fake core.
 */
export function sequenceCore(
  contents: Readonly<Record<string, string>>,
  sequence: SequenceToAnswer | null = SEQUENCE,
  fields: readonly FieldToAnswer[] = FIELDS,
  fake: AnnotationCore = new AnnotationCore(),
): AnnotationCore {
  const core = fake
    .answer('/annotation/get_next_sequence', { outcome: CallOutcome.Done, answer: sequence })
    .answer('/annotation/list_fields_to_answer', { outcome: CallOutcome.Done, answer: [...fields] })
    .answer('/annotation/count_sequences_left', { outcome: CallOutcome.Done, answer: 106 })
    .answer('/annotation/list_rule_violations', { outcome: CallOutcome.Done, answer: [] })
    .answer('/annotation/record_sequence_answers', { outcome: CallOutcome.Done, answer: undefined })
    .answer('/annotation/keep_partial_answer', { outcome: CallOutcome.Done, answer: undefined })
    .answer('/annotation/set_aside_sequence', { outcome: CallOutcome.Done, answer: undefined })
    .answer('/annotation/get_current_answer', { outcome: CallOutcome.Done, answer: null })
    .answer('/desktop_shell/list_background_tasks', { outcome: CallOutcome.Done, answer: [] })
    .answer('/models/list_recomputed_proposals', { outcome: CallOutcome.Done, answer: [] })
    .answer('/media/get_preparation_progress', NO_STAGE_LEFT);
  for (const view of sequence?.media ?? []) {
    const content = contents[view.medium];
    if (content !== undefined) {
      core.file(view.medium, { outcome: CallOutcome.Done, answer: fileOf(view, content) });
    }
  }
  return core;
}

/**
 * A fake core that keeps the answers it saves and gives them back through get_current_answer, so
 * a test follows her answer from the panel to the confirmation. A save that the test set to fail
 * keeps nothing.
 */
export class SavingCore extends AnnotationCore {
  readonly #kept = new Map<string, SequenceAnswer>();
  readonly #afterSave = new Map<OperationPath, unknown>();

  /**
   * Sets the result that every call to one operation receives once a save has succeeded, as the
   * core answers a read after the answer is in: the next sequence, and one sequence fewer left.
   *
   * @param path - The operation's address.
   * @param result - The result that each call receives after a successful save.
   * @returns The fake.
   */
  afterSave<P extends OperationPath>(path: P, result: OperationResult<P>): this {
    this.#afterSave.set(path, result);
    return this;
  }

  /**
   * Records the call; a save that succeeds keeps the answer, and get_current_answer gives it back.
   *
   * @param path - The operation's address.
   * @param input - The operation's input.
   * @returns The kept answer for get_current_answer, the set result for every other operation.
   */
  override async call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    const later = this.#kept.size === 0 ? undefined : this.#afterSave.get(path);
    if (later !== undefined) {
      this.answer(path, later as OperationResult<P>);
    }
    const result = await super.call(path, input);
    if (path === '/annotation/record_sequence_answers' && result.outcome === CallOutcome.Done) {
      const { sequence, answer } = input as OperationInput<'/annotation/record_sequence_answers'>;
      this.#kept.set(sequence, answer);
    }
    if (path === '/annotation/get_current_answer' && result.outcome === CallOutcome.Done) {
      const { sequence } = input as OperationInput<'/annotation/get_current_answer'>;
      // The generic result type cannot name the answer of one operation, so the kept answer
      // crosses through unknown, as every other answer of the fake does.
      const kept: unknown = { outcome: CallOutcome.Done, answer: this.#kept.get(sequence) ?? null };
      return kept as OperationResult<P>;
    }
    return result;
  }
}

/**
 * A fake core that holds the read of the next sequence after a save until the test opens the
 * gate, so a test or a story sees the screen between the save and the arrival of that sequence.
 * A gate that nobody opens keeps the screen there.
 */
export class HeldCore extends SavingCore {
  #opened: () => void = () => undefined;
  readonly #gate = new Promise<void>((resolve) => {
    this.#opened = resolve;
  });
  #saved = false;

  /** Lets the held read of the next sequence answer. */
  open(): void {
    this.#opened();
  }

  /**
   * Holds get_next_sequence once a save has succeeded; every other call goes through.
   *
   * @param path - The operation's address.
   * @param input - The operation's input.
   * @returns The result of the call, once the gate lets a held read through.
   */
  override async call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    if (path === '/annotation/get_next_sequence' && this.#saved) {
      await this.#gate;
    }
    const result = await super.call(path, input);
    if (path === '/annotation/record_sequence_answers' && result.outcome === CallOutcome.Done) {
      this.#saved = true;
    }
    return result;
  }
}

/**
 * Makes the fake core of a batch in which she saves one sequence and meets the next: the next
 * sequence is SEQUENCE until a save succeeds and NEXT_SEQUENCE after it, and the sequences left
 * fall from 106 to 105.
 *
 * @param contents - The file of each medium, in URL-safe base64.
 * @param core - The fake to fill, when a test needs a subclass of it.
 * @returns The fake core, whose save succeeds until a test sets another result.
 */
export function savingCore(
  contents: Readonly<Record<string, string>>,
  core: SavingCore = new SavingCore(),
): SavingCore {
  core
    .answer('/annotation/list_fields_to_answer', { outcome: CallOutcome.Done, answer: [...FIELDS] })
    .answer('/annotation/list_rule_violations', { outcome: CallOutcome.Done, answer: [] })
    .answer('/annotation/record_sequence_answers', { outcome: CallOutcome.Done, answer: undefined })
    .answer('/annotation/keep_partial_answer', { outcome: CallOutcome.Done, answer: undefined })
    .answer('/annotation/set_aside_sequence', { outcome: CallOutcome.Done, answer: undefined })
    .answer('/annotation/get_current_answer', { outcome: CallOutcome.Done, answer: null })
    .answer('/media/get_preparation_progress', NO_STAGE_LEFT)
    .answer('/desktop_shell/list_background_tasks', { outcome: CallOutcome.Done, answer: [] })
    .answer('/models/list_recomputed_proposals', { outcome: CallOutcome.Done, answer: [] })
    .answer('/annotation/get_next_sequence', { outcome: CallOutcome.Done, answer: SEQUENCE })
    .afterSave('/annotation/get_next_sequence', {
      outcome: CallOutcome.Done,
      answer: NEXT_SEQUENCE,
    })
    .answer('/annotation/count_sequences_left', { outcome: CallOutcome.Done, answer: 106 })
    .afterSave('/annotation/count_sequences_left', { outcome: CallOutcome.Done, answer: 105 });
  for (const view of SEQUENCE.media) {
    const content = contents[view.medium];
    if (content !== undefined) {
      core.file(view.medium, { outcome: CallOutcome.Done, answer: fileOf(view, content) });
    }
  }
  return core;
}

/** The batch of the end question, with the 40 sequences that frame 183:17881 counts. */
export const FINISHED_BATCH = { code: 'KUY26-0516-5b02', size: 40 } as const;

/** Her counts as frame 183:17881 draws them: 37 answered, 2 flagged and 1 blank. */
export const ANSWER_COUNTS: components['schemas']['AnswerCounts'] = {
  answered: 37,
  flagged: 2,
  blank: 1,
};

/** The media that leave her computer when the batch ends: 1,8 GB, as frame 512:91681 says. */
export const FREED_BYTES = 1_800_000_000;

/** Her assignment while she still holds it, with nothing left to answer. */
export const OPEN_ASSIGNMENT: components['schemas']['AssignmentSummary'] = {
  assignment: ASSIGNMENT,
  batch: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f600003',
  code: FINISHED_BATCH.code,
  kind: 'annotation',
  state: 'Being worked',
  sequences_left: 0,
  media_size: 2_400_000_000,
  holder: ANNOTATOR,
  sequence_count: FINISHED_BATCH.size,
};

/** Her assignment once she ended the batch. */
export const COMPLETE_ASSIGNMENT: components['schemas']['AssignmentSummary'] = {
  ...OPEN_ASSIGNMENT,
  state: 'Complete',
};

/**
 * A fake core that answers as the core does once the batch has ended: after a successful
 * end_batch, get_assignment gives the Complete assignment, and a test sets another result for the
 * reads after the end with `afterEnd`.
 */
export class EndingCore extends AnnotationCore {
  #ended = false;
  readonly #afterEnd = new Map<OperationPath, unknown>();

  /**
   * Sets the result that every call to one operation receives once end_batch has succeeded.
   *
   * @param path - The operation's address.
   * @param result - The result that each call receives after a successful end.
   * @returns The fake.
   */
  afterEnd<P extends OperationPath>(path: P, result: OperationResult<P>): this {
    this.#afterEnd.set(path, result);
    return this;
  }

  /**
   * Gives the result that the test set, or the one for after the end once the end succeeded.
   *
   * @param path - The operation's address.
   * @param input - The operation's input.
   * @returns The result of the call.
   */
  override async call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    const later = this.#ended ? this.#afterEnd.get(path) : undefined;
    if (later !== undefined) {
      this.answer(path, later as OperationResult<P>);
    }
    const result = await super.call(path, input);
    if (path === '/annotation/end_batch' && result.outcome === CallOutcome.Done) {
      this.#ended = true;
    }
    return result;
  }
}

/**
 * Makes the fake core of a batch in which she answered every sequence: get_next_sequence gives
 * none, her counts are those of frame 183:17881 and the end succeeds.
 *
 * @param contents - The file of each medium, in URL-safe base64.
 * @returns The fake core.
 */
export function endingCore(contents: Readonly<Record<string, string>> = {}): EndingCore {
  const core = new EndingCore()
    .answer('/annotation/get_next_sequence', { outcome: CallOutcome.Done, answer: null })
    .answer('/annotation/count_sequences_left', { outcome: CallOutcome.Done, answer: 0 })
    .answer('/annotation/list_fields_to_answer', { outcome: CallOutcome.Done, answer: [...FIELDS] })
    .answer('/annotation/get_answer_counts', { outcome: CallOutcome.Done, answer: ANSWER_COUNTS })
    .answer('/annotation/get_assignment', { outcome: CallOutcome.Done, answer: OPEN_ASSIGNMENT })
    .answer('/annotation/get_space_freed', { outcome: CallOutcome.Done, answer: FREED_BYTES })
    .answer('/annotation/end_batch', { outcome: CallOutcome.Done, answer: undefined })
    .afterEnd('/annotation/get_assignment', {
      outcome: CallOutcome.Done,
      answer: COMPLETE_ASSIGNMENT,
    });
  for (const view of SEQUENCE.media) {
    const content = contents[view.medium];
    if (content !== undefined) {
      core.file(view.medium, { outcome: CallOutcome.Done, answer: fileOf(view, content) });
    }
  }
  return core;
}
