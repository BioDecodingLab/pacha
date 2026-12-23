/**
 * The fake core of a sequence with proposals of two models, for the tests, the stories and the
 * journeys of UC-02 V5, V18, E6 and E7. Every model, station and medium is invented (D-1082, C23
 * of D-1066).
 */

import type { components } from '../../../shared/api/schema.ts';
import { CallOutcome } from '../../api/local-api.ts';
import {
  type AnnotationCore,
  BEHAVIOUR_CHOICES,
  FIELD_IDS,
  MEDIA,
  required,
  SEQUENCE,
  sequenceCore,
  SPECIES_CHOICES,
  TRACKS,
} from './fixtures.ts';
import type { SequenceToAnswer } from './sequence-view.ts';

type Schemas = components['schemas'];

/** The two models that propose, numbered 1 and 2 on the screen in this order. */
export const MODEL = {
  first: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f600501',
  second: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f600502',
} as const;

/** The file that stands for every medium, for tests that draw nothing. */
export const CONTENTS: Readonly<Record<string, string>> = Object.fromEntries(
  MEDIA.map((view) => [view.medium, 'AAEC']),
);

const [bear, tapir, fox] = [
  required(SPECIES_CHOICES[1]),
  required(SPECIES_CHOICES[2]),
  required(SPECIES_CHOICES[5]),
];

const first = required(TRACKS[0]);
const second = required(TRACKS[1]);

function proposal(
  track: string,
  field: string,
  value: string,
  probability: number,
  model: string,
): Schemas['TrackProposalView'] {
  return { track, field, value, probability, models: [model] };
}

function box(at: number, x: number): Schemas['BoxView'] {
  return {
    box: { bbox_x: x, bbox_y: 0.3, bbox_width: 0.3, bbox_height: 0.45 },
    medium: required(MEDIA[at]).medium,
    instant: null,
    origin: 'ProposedByDetector',
    suggestion: false,
  };
}

/**
 * A sequence with two animals: the models agree on everything of the first and name two species
 * for the second, as frame 47:3005 draws them.
 */
export const PROPOSED: SequenceToAnswer = {
  ...SEQUENCE,
  tracks: [
    { ...first, boxes: [box(0, 0.08), box(1, 0.12)] },
    { ...second, boxes: [box(0, 0.6), box(1, 0.62)] },
  ],
  proposals: [
    proposal(first.track, FIELD_IDS.species, bear.value, 0.92, MODEL.first),
    proposal(
      first.track,
      FIELD_IDS.behaviour,
      required(BEHAVIOUR_CHOICES[0]).value,
      0.8,
      MODEL.second,
    ),
    proposal(second.track, FIELD_IDS.species, tapir.value, 0.55, MODEL.first),
    proposal(second.track, FIELD_IDS.species, fox.value, 0.61, MODEL.second),
  ],
};

/** The frames that get_animal_preview gives for the second animal. */
export const PREVIEW: Schemas['AnimalPreview'] = {
  track: second.track,
  frames: [box(0, 0.6), box(1, 0.62)],
};

const STAGES = [
  'Detector',
  'Tracker',
  'SpeciesModel',
  'BehaviourModel',
  'SexModel',
  'LifeStageModel',
] as const;

function stages(done: number): Schemas['PreparationProgress'] {
  return {
    stages: STAGES.map((stage, at) => ({ stage, done: at < done, usual_duration: 'PT15S' })),
    stages_left: STAGES.length - done,
  };
}

/** A preparation whose first stage ended and whose tracker runs. */
export const RUNNING_STAGES = stages(1);

/** A preparation with no stage left. */
export const PREPARED_STAGES = stages(STAGES.length);

/** The five parts of the guide of a first sequence, in the order that list_guide_parts gives. */
export const ALL_PARTS: Schemas['GuidePart'][] = (
  ['Media', 'Tracks', 'ModelProposals', 'Timeline', 'Answer'] as const
).map((part) => ({ part, line: part, key: '' }));

/**
 * Makes the fake core of PROPOSED: prepared, with no guide, whose acceptances, preview and
 * removal succeed. A test or a story sets another result for the operation it examines.
 *
 * @param contents - The file of each medium, in URL-safe base64.
 * @param sequence - The sequence that get_next_sequence returns.
 * @returns The fake core.
 */
export function proposalsCore(
  contents: Readonly<Record<string, string>> = CONTENTS,
  sequence: SequenceToAnswer = PROPOSED,
): AnnotationCore {
  const done = CallOutcome.Done;
  return sequenceCore(contents, sequence)
    .answer('/annotation/accept_proposals', { outcome: done, answer: undefined })
    .answer('/annotation/delete_boxes', { outcome: done, answer: undefined })
    .answer('/annotation/set_aside_sequence', { outcome: done, answer: undefined })
    .answer('/annotation/close_guide', { outcome: done, answer: undefined })
    .answer('/annotation/list_guide_parts', { outcome: done, answer: [] })
    .answer('/annotation/get_animal_preview', { outcome: done, answer: PREVIEW })
    .answer('/annotation/list_tracks', { outcome: done, answer: [...sequence.tracks] })
    .answer('/media/get_preparation_progress', { outcome: done, answer: PREPARED_STAGES });
}
