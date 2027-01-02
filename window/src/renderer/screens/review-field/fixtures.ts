/**
 * A fake core for the review screen's stories and tests, with the scene of UC-16's main scenario:
 * a night sequence whose species an annotator flagged, two earlier answers and a model's proposal
 * that stay hidden until the expert answers. Every person, station and species is invented, and
 * the photos are drawn shapes (D-1082, C23 of D-1066).
 */

import type { components } from '../../../shared/api/schema.ts';
import {
  CallOutcome,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import { AnnotationCore, fileOf, MEDIA } from '../annotate-sequence/fixtures.ts';
import type {
  AnsweredFieldView,
  BrokenRule,
  DoubtfulField,
  FieldOutcome,
  ObservationFieldView,
  SequenceUnderReview,
} from './review-view.ts';

type Schemas = components['schemas'];

/** The expert who reviews. */
export const EXPERT = '0190f2a4-7c3e-7d1a-9b2c-3d4e5f6a0001';

/** Her review assignment. */
export const REVIEW_ASSIGNMENT = '0190f2a4-7c3e-7d1a-9b2c-3d4e5f6a0002';

/** The batch of her assignment, with the code that frame 50:1784 shows. */
export const REVIEW_BATCH_CODE = 'MPC25-1003-5b02';

/** The species field of the observation fields. */
export const SPECIES_FIELD = '0190f2a4-7c3e-7d1a-9b2c-3d4e5f6a0010';

/** The values of the species field. */
export const VALUES = {
  tigrillo: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f6a0021',
  margay: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f6a0022',
  leopardus: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f6a0023',
  puma: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f6a0024',
} as const;

function value(
  id: string,
  name: string,
  scientific: string,
  extra: Partial<Schemas['FieldValueView']> = {},
): Schemas['FieldValueView'] {
  return {
    value: id,
    name,
    name_translations: [],
    scientific_name: scientific,
    answers: 0,
    camtrap_term: null,
    definitions: [],
    earlier_names: [],
    shown_first: true,
    identified_individually: false,
    status: 'Current',
    ...extra,
  };
}

/** The species field as get_observation_field gives it. */
export const SPECIES: ObservationFieldView = {
  field: SPECIES_FIELD,
  name: 'Especie',
  name_translations: [],
  kind: 'species',
  answer_granularity: 'one answer per animal',
  depends_on: [],
  description: null,
  fixed: false,
  hidden: false,
  range: null,
  readers: null,
  retired: false,
  several_values: false,
  tolerance: null,
  unit: null,
  values: [
    value(VALUES.tigrillo, 'tigrillo', 'Leopardus pardalis'),
    value(VALUES.margay, 'margay', 'Leopardus wiedii'),
    value(VALUES.leopardus, 'Leopardus', 'Leopardus', { shown_first: false }),
    value(VALUES.puma, 'puma', 'Puma concolor', { shown_first: false }),
  ],
};

/** The count field, which takes a number from 1 to 99. */
export const COUNT_FIELD = '0190f2a4-7c3e-7d1a-9b2c-3d4e5f6a0011';

/** The count field as get_observation_field gives it. */
export const COUNT: ObservationFieldView = {
  ...SPECIES,
  field: COUNT_FIELD,
  name: 'Cuántos',
  kind: 'number',
  range: { lowest: 1, highest: 99 },
  unit: 'animales',
  values: [],
};

/** The life-stage field, a list of values. */
export const STAGE_FIELD = '0190f2a4-7c3e-7d1a-9b2c-3d4e5f6a0012';

/** The life-stage field as get_observation_field gives it. */
export const STAGE: ObservationFieldView = {
  ...SPECIES,
  field: STAGE_FIELD,
  name: 'Edad',
  kind: 'list of values',
  values: [
    value('0190f2a4-7c3e-7d1a-9b2c-3d4e5f6a0031', 'adulto', ''),
    value('0190f2a4-7c3e-7d1a-9b2c-3d4e5f6a0032', 'juvenil', ''),
  ],
};

/** The people of the scene, by the display name that the core gives. */
export const PEOPLE = {
  flagger: 'Marta Quispe',
  annotator: 'Gabriel R.',
  expert: 'Greta',
} as const;

function mediumUnderReview(index: number): Schemas['MediaSummary'] {
  const source = MEDIA[index];
  if (source === undefined) {
    throw new Error(`The annotation fixtures hold no medium at ${String(index)}.`);
  }
  return {
    medium: source.medium,
    kind: source.kind,
    taken_at: source.taken_at,
    status: null,
    duration: null,
  };
}

/** The doubtful field of the main scenario: the species flagged by an annotator. */
export function doubtfulField(
  id: string,
  observationField: string = SPECIES_FIELD,
  extra: Partial<DoubtfulField> = {},
): DoubtfulField {
  return {
    field: id,
    observation_field: observationField,
    animal: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f6a0041',
    answers_needed: [
      { annotators: 1, experts_or_specialists: 1 },
      { annotators: 0, experts_or_specialists: 2 },
    ],
    flagged_by: PEOPLE.flagger,
    held_back: null,
    not_blind: false,
    reasons: ['flag'],
    state: 'Open',
    ...extra,
  };
}

/**
 * Builds a sequence under review whose one doubtful field is at a place of the batch.
 *
 * @param number - The number that makes the identifiers of the sequence and its field.
 * @param position - The field's place in the batch, from 1.
 * @param field - The doubtful field, or undefined for the species flag.
 * @returns The sequence that get_next_doubtful_field gives.
 */
export function under(
  number: number,
  position: number,
  field?: DoubtfulField,
): SequenceUnderReview {
  const suffix = String(number).padStart(4, '0');
  return {
    assignment: REVIEW_ASSIGNMENT,
    batch: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f6a0003',
    sequence: `0190f2a4-7c3e-7d1a-9b2c-3d4e5f6b${suffix}`,
    fields: [field ?? doubtfulField(`0190f2a4-7c3e-7d1a-9b2c-3d4e5f6c${suffix}`)],
    media: [mediumUnderReview(0), mediumUnderReview(1), mediumUnderReview(2)],
    place: { station: 'MPC04', date: '2025-05-18', time: '03:16:14', height_band: null },
    position: { position, total: 62 },
    sequences_left: [
      '0190f2a4-7c3e-7d1a-9b2c-3d4e5f6b9001',
      '0190f2a4-7c3e-7d1a-9b2c-3d4e5f6b9002',
    ],
    tracks: [
      {
        track: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f6a0041',
        number: 1,
        kind: 'animal',
        boxes: [],
      },
    ],
    kept_work: null,
    recovered: false,
  };
}

/** The field of the main scenario, 12th of her batch of 62. */
export const MAIN = under(1, 12);

/** The next field, 13th of the batch. */
export const SECOND = under(2, 13);

/** The tracks of the animals of the sequences of the other kinds of answer. */
export const ANIMALS = {
  first: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f6a0041',
  third: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f6a0043',
} as const;

/** The main sequence with the detector's box of the animal on its first photo (UC-16 V1). */
export const BOXED: SequenceUnderReview = {
  ...MAIN,
  tracks: [
    {
      track: ANIMALS.first,
      number: 1,
      kind: 'animal',
      boxes: [
        {
          media: mediumUnderReview(0).medium,
          bbox_x: 0.3,
          bbox_y: 0.4,
          bbox_width: 0.2,
          bbox_height: 0.2,
          origin: 'ProposedByDetector',
        },
      ],
    },
  ],
};

/** A sequence with the species of two of its three animals flagged (UC-16 V4). */
export const TWO_DOUBTS: SequenceUnderReview = {
  ...MAIN,
  fields: [
    fieldOf(MAIN),
    doubtfulField('0190f2a4-7c3e-7d1a-9b2c-3d4e5f6c0103', SPECIES_FIELD, {
      animal: ANIMALS.third,
      flagged_by: PEOPLE.annotator,
    }),
  ],
  tracks: [1, 2, 3].map((number) => ({
    track: `0190f2a4-7c3e-7d1a-9b2c-3d4e5f6a004${String(number)}`,
    number,
    kind: 'animal' as const,
    boxes: [],
  })),
};

/** The sequence of two doubts, whose second field was Final before she answers (UC-16 V10). */
export const OTHER_FINAL: SequenceUnderReview = {
  ...TWO_DOUBTS,
  fields: TWO_DOUBTS.fields.map((field, index) =>
    index === 0 ? field : { ...field, state: 'Final' },
  ),
};

/** The main sequence, whose answers she showed as a coordinator (UC-16 E9). */
export const SHOWN: SequenceUnderReview = {
  ...MAIN,
  fields: [doubtfulField(fieldOf(MAIN).field, SPECIES_FIELD, { not_blind: true })],
};

/** What her answer on the main field did: margay leads by 2,09 points, and the rule asks 2,94. */
export function outcomeOf(field: string, extra: Partial<FieldOutcome> = {}): FieldOutcome {
  return {
    field,
    answer: {
      author: PEOPLE.expert,
      author_role: 'expert',
      comment: null,
      count: null,
      counted_as_vote: true,
      doubt: null,
      flagged: false,
      kind: 'value',
      not_blind: false,
      points: 3_480_000,
      rank: 'species',
      tracks: [],
      value: VALUES.margay,
    },
    answers_needed: [
      { annotators: 0, experts_or_specialists: 1 },
      { annotators: 2, experts_or_specialists: 0 },
    ],
    in_review_queue: true,
    standing: {
      agreeing_people: 1,
      retirement_threshold: 2_940_000,
      options: [
        { value: VALUES.margay, points: 3_480_000, agreeing_people: 1 },
        { value: VALUES.tigrillo, points: 1_390_000, agreeing_people: 1 },
      ],
    },
    state: 'Open',
    waits_for_another_expert: false,
    was_final_when_answered: false,
    ...extra,
  };
}

/** How the rule stands after her unknown: the core gives it as the option «unknown». */
export const UNKNOWN_STANDING: FieldOutcome['standing'] = {
  agreeing_people: 1,
  retirement_threshold: 2_940_000,
  options: [
    { value: 'unknown', points: 3_480_000, agreeing_people: 1 },
    { value: VALUES.tigrillo, points: 1_390_000, agreeing_people: 1 },
  ],
};

/** What get_answered_field gives once she answered the main field. */
export function answeredOf(
  field: string,
  extra: Partial<AnsweredFieldView> = {},
): AnsweredFieldView {
  return {
    outcome: outcomeOf(field),
    earlier_answers: [
      {
        author: PEOPLE.flagger,
        author_role: 'annotator',
        comment: null,
        count: null,
        counted_as_vote: false,
        doubt: { reason: 'flag', text: '¿tigrillo o margay? La cola se ve larga' },
        flagged: true,
        kind: 'unknown',
        not_blind: false,
        points: null,
        rank: null,
        tracks: [],
        value: null,
      },
      {
        author: PEOPLE.annotator,
        author_role: 'annotator',
        comment: 'La cola es corta.',
        count: null,
        counted_as_vote: true,
        doubt: null,
        flagged: false,
        kind: 'value',
        not_blind: false,
        points: 1_390_000,
        rank: 'species',
        tracks: [],
        value: VALUES.tigrillo,
      },
    ],
    proposals: [
      {
        model: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f6a0051',
        value: VALUES.tigrillo,
        probability: 0.54,
        detection_threshold: 0.2,
        untested: false,
      },
    ],
    conversation: [
      {
        message: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f6a0061',
        author: PEOPLE.flagger,
        author_role: 'annotator',
        field,
        reference: null,
        text: 'Parece un tigrillo, pero podría ser un margay; la cola se ve larga.',
        text_erased: false,
        written_at: '2026-12-10T09:30:00',
        addressed_to_me: false,
        waiting_to_be_sent: false,
      },
    ],
    sequences_left: [],
    ...extra,
  };
}

/** Her assignment while she holds it. */
export const OPEN_REVIEW: Schemas['AssignmentSummary'] = {
  assignment: REVIEW_ASSIGNMENT,
  batch: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f6a0003',
  code: REVIEW_BATCH_CODE,
  kind: 'review',
  state: 'Being worked',
  sequences_left: 0,
  media_size: 2_400_000_000,
  holder: EXPERT,
  sequence_count: 62,
};

/** Her assignment once she ended the batch. */
export const COMPLETE_REVIEW: Schemas['AssignmentSummary'] = { ...OPEN_REVIEW, state: 'Complete' };

/** Her counts as frame 927:139341 draws them: 59 answered and 3 escalated. */
export const FINAL_PROGRESS: Schemas['ReviewProgress'] = {
  assignment: REVIEW_ASSIGNMENT,
  answered: 59,
  escalated: 3,
};

/** The rule that a count above the tracks breaks, at the level of a second look. */
export const COUNT_WARNING: BrokenRule = {
  part: COUNT_FIELD,
  rule: 'count above its tracks',
  severity: 'Warning',
};

/** The rule that a count of zero breaks, as `COUNT_OF_ZERO` of the core words it. */
export const COUNT_OF_ZERO: BrokenRule = {
  part: COUNT_FIELD,
  rule: 'an animal with a count of zero',
  severity: 'Error',
};

/** A rule that blocks the save and that the screen has no words for, on the species field. */
export const BLOCKING_RULE: BrokenRule = {
  part: SPECIES_FIELD,
  rule: 'a rule of the organisation',
  severity: 'Error',
};

/** The observation fields by identifier, for get_observation_field. */
const FIELDS = new Map<string, ObservationFieldView>(
  [SPECIES, COUNT, STAGE].map((one) => [one.field, one]),
);

/** The refusal that an unknown identifier gets. */
const UNKNOWN = {
  outcome: CallOutcome.Refused,
  refusal: { status: 404, body: { exception: 'UnknownIdentifier' } },
} as const;

/** One answer that the core received, with the field it was for. */
export interface ReceivedAnswer {
  readonly field: string;
  readonly answer: Schemas['Answer'];
}

/**
 * A fake core of a review batch. It gives each waiting field in order, keeps the answers it
 * receives, reveals a field only after its answer, puts a set-aside field last, and ends the batch
 * when asked. A test sets another result for one operation with `force`.
 */
export class ReviewCore extends AnnotationCore {
  /** The answers received, oldest first. */
  readonly received: ReceivedAnswer[] = [];
  /** The fields set aside, oldest first, each with the value she had chosen. */
  readonly setAside: { field: string; chosen: string | null }[] = [];
  readonly #all: SequenceUnderReview[];
  readonly #waiting: string[];
  readonly #answered = new Set<string>();
  readonly #forced = new Map<OperationPath, unknown>();
  readonly #held = new Map<OperationPath, Promise<void>>();
  #ended = false;
  #answeredCount = 0;

  /**
   * Fills the batch.
   *
   * @param fields - The sequences under review, in the batch's order.
   * @param answeredBefore - How many fields she answered before this session.
   */
  constructor(fields: readonly SequenceUnderReview[] = [MAIN, SECOND], answeredBefore = 0) {
    super();
    this.#all = [...fields];
    this.#waiting = fields.map((one) => fieldOf(one).field);
    this.#answeredCount = answeredBefore;
    for (const view of MEDIA.slice(0, 3)) {
      this.file(view.medium, { outcome: CallOutcome.Done, answer: fileOf(view, null, false) });
    }
  }

  /**
   * Sets the result of every later call to one operation, whatever the batch holds.
   *
   * @param path - The operation's address.
   * @param result - The result that each call receives.
   * @returns The fake.
   */
  force<P extends OperationPath>(path: P, result: OperationResult<P>): this {
    this.#forced.set(path, result);
    return this;
  }

  /**
   * Holds the answer of every later call to one operation, which still counts at once, until the
   * test calls the function that this gives back.
   *
   * @param path - The operation's address.
   * @returns The function that lets the held calls answer.
   */
  hold(path: OperationPath): () => void {
    let release: () => void = () => undefined;
    this.#held.set(
      path,
      new Promise<void>((resolve) => {
        release = resolve;
      }),
    );
    return release;
  }

  /**
   * Gives the result that the batch and the test set.
   *
   * @param path - The operation's address.
   * @param input - The operation's input.
   * @returns The result of the call.
   */
  override async call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    // The call counts and changes the batch at once, and only its answer waits.
    const result = await this.#answer(path, input);
    await this.#held.get(path);
    return result;
  }

  #answer<P extends OperationPath>(path: P, input: OperationInput<P>): Promise<OperationResult<P>> {
    const forced = this.#forced.get(path) as OperationResult<P> | undefined;
    if (forced !== undefined) {
      void super.call(path, input);
      return Promise.resolve(forced);
    }
    const mine = this.#own(path, input);
    if (mine === undefined) {
      return super.call(path, input);
    }
    void super.call(path, input);
    return Promise.resolve(mine as OperationResult<P>);
  }

  // The core reveals the answer that it received, so a journey reads its own answer back. The
  // one value of the fixtures above the species is the genus Leopardus.
  #outcomeOfReceived(field: string): FieldOutcome {
    const base = outcomeOf(field);
    const given = this.received.findLast((one) => one.field === field)?.answer;
    if (given === undefined) {
      return base;
    }
    const asked = this.#all.flatMap((one) => one.fields).find((one) => one.field === field);
    const rank = given.value === VALUES.leopardus ? 'genus' : 'species';
    return outcomeOf(field, {
      answer: {
        ...base.answer,
        kind: given.kind,
        value: given.value,
        count: given.count,
        comment: given.comment,
        rank: given.value === null ? null : rank,
        not_blind: asked?.not_blind ?? false,
      },
      standing: given.kind === 'unknown' ? UNKNOWN_STANDING : base.standing,
      was_final_when_answered: asked?.state === 'Final',
    });
  }

  // The real core counts the tracks of the sequence, and record_answer creates none, so her box
  // of a person or a vehicle only marks its photo as not public (D-966). The real core also counts
  // a track on which a current answer names a person or a vehicle, which this fake leaves out.
  #peopleOf(field: string): Schemas['PeopleAndVehicles'] {
    const sequence = this.#all.find((one) => one.fields.some((each) => each.field === field));
    const tracks = sequence?.tracks ?? [];
    const asked = new Set(sequence?.fields.map((one) => one.field));
    const media = this.received
      .filter((one) => asked.has(one.field))
      .flatMap((one) => one.answer.tracks)
      .filter((edit) => edit.kind !== 'animal')
      .flatMap((edit) => edit.boxes.map((box) => box.media));
    return {
      people: tracks.filter((one) => one.kind === 'person').length,
      vehicles: tracks.filter((one) => one.kind === 'vehicle').length,
      media_not_public: [...new Set(media)],
    };
  }

  #own(path: OperationPath, input: unknown): unknown {
    const found = (field: string): SequenceUnderReview | undefined =>
      this.#all.find((one) => fieldOf(one).field === field);
    const done = (answer: unknown): unknown => ({ outcome: CallOutcome.Done, answer });
    switch (path) {
      case '/annotation/get_next_doubtful_field': {
        const next = this.#waiting[0];
        const sequence = next === undefined ? undefined : found(next);
        return done(this.#ended || sequence === undefined ? null : sequence);
      }
      case '/annotation/get_adjacent_doubtful_field': {
        const { field_of_a_sequence: from, direction } =
          input as OperationInput<'/annotation/get_adjacent_doubtful_field'>;
        const at = this.#all.findIndex((one) => one.fields.some((each) => each.field === from));
        const neighbour = this.#all[at + (direction === 'Next' ? 1 : -1)];
        return neighbour === undefined || at < 0 ? UNKNOWN : done(neighbour);
      }
      case '/annotation/get_observation_field': {
        const { field } = input as OperationInput<'/annotation/get_observation_field'>;
        const known = FIELDS.get(field);
        return known === undefined ? UNKNOWN : done(known);
      }
      case '/annotation/record_answer': {
        const { field_of_a_sequence: field, answer } =
          input as OperationInput<'/annotation/record_answer'>;
        this.received.push({ field, answer });
        this.#answered.add(field);
        this.#answeredCount += 1;
        const at = this.#waiting.indexOf(field);
        if (at >= 0) {
          this.#waiting.splice(at, 1);
        }
        return done(undefined);
      }
      case '/annotation/get_answered_field': {
        const { field_of_a_sequence: field } =
          input as OperationInput<'/annotation/get_answered_field'>;
        return this.#answered.has(field)
          ? done(answeredOf(field, { outcome: this.#outcomeOfReceived(field) }))
          : UNKNOWN;
      }
      case '/annotation/get_field_outcome': {
        const { field_of_a_sequence: field } =
          input as OperationInput<'/annotation/get_field_outcome'>;
        return this.#answered.has(field) ? done(this.#outcomeOfReceived(field)) : UNKNOWN;
      }
      case '/annotation/set_aside_field': {
        const { field_of_a_sequence: field, work } =
          input as OperationInput<'/annotation/set_aside_field'>;
        this.setAside.push({ field, chosen: work.chosen_value });
        const at = this.#waiting.indexOf(field);
        if (at >= 0) {
          this.#waiting.splice(at, 1);
          this.#waiting.push(field);
        }
        return done(undefined);
      }
      case '/annotation/get_answer_lock': {
        const { field_of_a_sequence: field } =
          input as OperationInput<'/annotation/get_answer_lock'>;
        const locked = this.#answered.has(field);
        return done({ locked, may_add_comment: locked, may_escalate: locked });
      }
      case '/annotation/get_people_and_vehicles': {
        const { field_of_a_sequence: field } =
          input as OperationInput<'/annotation/get_people_and_vehicles'>;
        return done(this.#peopleOf(field));
      }
      case '/annotation/list_broken_consistency_rules':
        return done([]);
      case '/annotation/get_review_progress':
        return done({ ...FINAL_PROGRESS, answered: this.#answeredCount });
      case '/annotation/get_assignment':
        return done(this.#ended ? COMPLETE_REVIEW : OPEN_REVIEW);
      case '/annotation/end_batch':
        this.#ended = true;
        return done(undefined);
      default:
        return undefined;
    }
  }
}

/**
 * Gives the one doubtful field of a sequence under review.
 *
 * @param sequence - A sequence under review that holds one doubtful field.
 * @returns The field.
 */
export function fieldOf(sequence: SequenceUnderReview): DoubtfulField {
  const [field] = sequence.fields;
  if (field === undefined) {
    throw new Error('The fixture sequence holds no doubtful field.');
  }
  return field;
}

/**
 * Makes the core of a batch with the fields of the scene, and the drawn media given to the
 * stage.
 *
 * @param contents - The file of each medium, in URL-safe base64.
 * @param fields - The sequences under review, in the batch's order.
 * @returns The fake core.
 */
export function reviewCore(
  contents: Readonly<Record<string, string>> = {},
  fields: readonly SequenceUnderReview[] = [MAIN, SECOND],
): ReviewCore {
  const core = new ReviewCore(fields);
  for (const view of MEDIA.slice(0, 3)) {
    const content = contents[view.medium];
    if (content !== undefined) {
      core.file(view.medium, { outcome: CallOutcome.Done, answer: fileOf(view, content) });
    }
  }
  return core;
}
