import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import {
  type AnswerDraft,
  chooseDoubt,
  chooseNotVisible,
  chooseValue,
  EMPTY_DRAFT,
  fieldName,
  type FieldToAnswer,
} from './answer-draft.ts';
import {
  BEHAVIOUR_CHOICES,
  FIELD_IDS,
  FIELD_STATUSES,
  FIELDS,
  PERSON_TRACK,
  required,
  SEQUENCE,
  SPECIES_CHOICES,
  TRACKS,
  VEHICLE_TRACK,
} from './fixtures.ts';
import {
  answerOfDraft,
  blankAnswer,
  durationText,
  type FieldAnswer,
  savedGroups,
  type SequenceAnswer,
} from './save-answer.ts';
import type { SequenceToAnswer } from './sequence-view.ts';
import { raiseCount } from './raised-counts.ts';

const [SPECIES, COUNT, BEHAVIOUR, SEX] = FIELDS as unknown as [
  FieldToAnswer,
  FieldToAnswer,
  FieldToAnswer,
  FieldToAnswer,
];
const [ONE, TWO, THREE] = TRACKS.map((track) => track.track) as [string, string, string];
const TAPIR = required(SPECIES_CHOICES[0]).value;
const BEAR = required(SPECIES_CHOICES[1]).value;
const [WALKS, RUNS] = BEHAVIOUR_CHOICES.map((choice) => choice.value) as [string, string];
const MALE = required(SEX.choices[0]).value;

// Marks the species, the behaviours and the sex on the tracks, as the panel's choices do.
function marked(
  tracks: readonly string[],
  choices: {
    species?: string | undefined;
    behaviours?: readonly string[] | undefined;
    sex?: string | undefined;
  },
): AnswerDraft {
  let draft = EMPTY_DRAFT;
  if (choices.species !== undefined) {
    draft = chooseValue(draft, tracks, SPECIES, choices.species);
  }
  for (const behaviour of choices.behaviours ?? []) {
    draft = chooseValue(draft, tracks, BEHAVIOUR, behaviour);
  }
  if (choices.sex === 'not visible') {
    draft = chooseNotVisible(draft, tracks, SEX);
  } else if (choices.sex !== undefined) {
    draft = chooseValue(draft, tracks, SEX, choices.sex);
  }
  return draft;
}

function answerOf(draft: AnswerDraft, sequence: SequenceToAnswer = SEQUENCE): SequenceAnswer {
  const answer = answerOfDraft(sequence, FIELDS, draft, 7000);
  if (answer === undefined) {
    throw new Error('The sequence holds an animal, so the answer must exist.');
  }
  return answer;
}

function answersOn(answer: SequenceAnswer, track: string): readonly FieldAnswer[] {
  return required(answer.track_answers.find((given) => given.track === track)).field_answers;
}

describe('the duration that the local API reads', () => {
  it.each([
    [0, 'PT0S'],
    [500, 'PT0.5S'],
    [7000, 'PT7S'],
    [12_345, 'PT12.345S'],
    [75_250, 'PT1M15.25S'],
    [3_600_000, 'PT1H'],
    [3_723_004, 'PT1H2M3.004S'],
    // performance.now() gives fractions of a millisecond, which the text rounds.
    [1500.4, 'PT1.5S'],
    [1500.6, 'PT1.501S'],
  ])('writes %d milliseconds as «%s»', (milliseconds, text) => {
    expect(durationText(milliseconds)).toBe(text);
  });

  it('never writes a negative or a non-finite length', () => {
    expect([-5, Number.NaN, Number.POSITIVE_INFINITY].map(durationText)).toEqual([
      'PT0S',
      'PT0S',
      'PT0S',
    ]);
  });

  it('reads back to the millisecond it was given, for any length', () => {
    const parse = (text: string): number => {
      const parts = /^PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?$/u.exec(text);
      if (parts === null) {
        throw new Error(`«${text}» is no duration of the form that the core reads.`);
      }
      const [, hours, minutes, seconds] = parts;
      return Math.round(
        (Number(hours ?? 0) * 3600 + Number(minutes ?? 0) * 60 + Number(seconds ?? 0)) * 1000,
      );
    };
    fc.assert(
      fc.property(fc.integer({ min: 0, max: 400_000_000 }), (milliseconds) => {
        expect(parse(durationText(milliseconds))).toBe(milliseconds);
      }),
    );
  });
});

describe('the answer that «Listo, siguiente» saves (UC-02 step 3)', () => {
  it('names the sequence and the time on screen, and flags nothing it was not asked', () => {
    const answer = answerOf(marked([ONE], { species: TAPIR }));

    expect(answer).toMatchObject({
      sequence: SEQUENCE.sequence,
      blank: false,
      comment: null,
      marked_camera_setup: false,
      raised_counts: [],
      second_look_confirmed: false,
      time_on_screen: 'PT7S',
    });
  });

  it('gives one entry to each animal track and none to a person or a vehicle', () => {
    const sequence = { ...SEQUENCE, tracks: [required(TRACKS[0]), PERSON_TRACK, VEHICLE_TRACK] };

    const answer = answerOf(marked([ONE], { species: TAPIR }), sequence);

    expect(answer.track_answers.map((given) => given.track)).toEqual([ONE]);
  });

  it('gives one value answer to each value she marked, as one she chose herself', () => {
    const answer = answerOf(marked([ONE], { species: TAPIR, behaviours: [WALKS, RUNS] }));

    expect(answersOn(answer, ONE).filter((given) => given.field === BEHAVIOUR.field)).toEqual([
      {
        field: BEHAVIOUR.field,
        kind: 'value',
        value: WALKS,
        doubt: null,
        origin: 'ChosenByAnnotator',
        model: null,
      },
      {
        field: BEHAVIOUR.field,
        kind: 'value',
        value: RUNS,
        doubt: null,
        origin: 'ChosenByAnnotator',
        model: null,
      },
    ]);
  });

  it('answers «No se ve» as a kind of its own, with no value', () => {
    const answer = answerOf(marked([ONE], { species: TAPIR, sex: 'not visible' }));

    expect(answersOn(answer, ONE).find((given) => given.field === SEX.field)).toEqual({
      field: SEX.field,
      kind: 'not visible',
      value: null,
      doubt: null,
      origin: 'ChosenByAnnotator',
      model: null,
    });
  });

  it('answers a flagged species as unknown, with no value and no words, and counts it from the tracks (UC-02 V2.1)', () => {
    const draft = chooseDoubt(
      chooseValue(EMPTY_DRAFT, [THREE], SPECIES, TAPIR),
      [ONE, TWO],
      SPECIES,
    );

    const answer = answerOf(draft);

    expect(answersOn(answer, ONE)).toEqual([
      {
        field: SPECIES.field,
        kind: 'unknown',
        value: null,
        doubt: null,
        origin: 'ChosenByAnnotator',
        model: null,
      },
      {
        field: COUNT.field,
        kind: 'value',
        value: '2',
        doubt: null,
        origin: 'ChosenByAnnotator',
        model: null,
      },
    ]);
    expect(answersOn(answer, THREE).find((given) => given.field === COUNT.field)?.value).toBe('1');
  });

  it('answers a value of a coarser rank as any other value, with no flag and no doubt (UC-02 V3.1)', () => {
    const genus = required(SPECIES_CHOICES.find((choice) => choice.rank === 'genus')).value;

    const answer = answerOf(marked([ONE], { species: genus }));

    expect(answersOn(answer, ONE).find((given) => given.field === SPECIES.field)).toEqual({
      field: SPECIES.field,
      kind: 'value',
      value: genus,
      doubt: null,
      origin: 'ChosenByAnnotator',
      model: null,
    });
  });

  it('counts the tracks that share a species and gives that number as each one’s count', () => {
    const draft = marked([ONE, TWO], { species: TAPIR });
    const withBear = chooseValue(draft, [THREE], SPECIES, BEAR);

    const answer = answerOf(withBear);

    const counts = [ONE, TWO, THREE].map(
      (track) => answersOn(answer, track).find((given) => given.field === COUNT.field)?.value,
    );
    expect(counts).toEqual(['2', '2', '1']);
  });

  it('counts the animals that answer «No se ve» for the species as one group', () => {
    const draft = chooseNotVisible(EMPTY_DRAFT, [ONE, TWO], SPECIES);

    const answer = answerOf(draft);

    expect(answersOn(answer, ONE).map((given) => [given.field, given.kind, given.value])).toEqual([
      [SPECIES.field, 'not visible', null],
      [COUNT.field, 'value', '2'],
    ]);
  });

  it('sends a count that she raised as the count of each animal of its species and as a raised count (UC-02 E5)', () => {
    const draft = chooseValue(marked([ONE, TWO], { species: TAPIR }), [THREE], SPECIES, BEAR);
    const raised = raiseCount({}, TAPIR, 2, 7);
    const answer = answerOfDraft(SEQUENCE, FIELDS, draft, 0, raised);

    const counts = [ONE, TWO, THREE].map(
      (track) =>
        answer?.track_answers
          .find((given) => given.track === track)
          ?.field_answers.find((given) => given.field === COUNT.field)?.value,
    );
    expect(counts).toEqual(['7', '7', '1']);
    expect(answer?.raised_counts).toEqual([{ species: TAPIR, count: 7 }]);
    expect(answer?.second_look_confirmed).toBe(false);
  });

  it('sends no raised count for a count that does not pass the tracks of its species', () => {
    const draft = marked([ONE, TWO], { species: TAPIR });

    const answer = answerOfDraft(SEQUENCE, FIELDS, draft, 0, { [TAPIR]: 2, [BEAR]: 9 });

    expect(answer?.raised_counts).toEqual([]);
    expect(answersOn(answer ?? answerOf(draft), ONE)).toContainEqual(
      expect.objectContaining({ field: COUNT.field, value: '2' }),
    );
  });

  it('orders the raised counts by species, as the core does', () => {
    const draft = chooseValue(marked([ONE], { species: TAPIR }), [TWO], SPECIES, BEAR);

    const answer = answerOfDraft(SEQUENCE, FIELDS, draft, 0, { [TAPIR]: 5, [BEAR]: 4 });

    expect(answer?.raised_counts.map((one) => one.species)).toEqual([BEAR, TAPIR].toSorted());
  });

  it('gives no count to an animal that has no species answer yet', () => {
    const answer = answerOf(marked([ONE], { species: TAPIR }));

    expect(answersOn(answer, TWO)).toEqual([]);
  });

  it('counts every animal as one group when the species is Done', () => {
    const done = {
      ...SEQUENCE,
      fields: FIELD_STATUSES.map((status) =>
        status.field === FIELD_IDS.species ? { ...status, progress: 'Done' as const } : status,
      ),
    };

    const answer = answerOf(marked([ONE], { sex: MALE }), done);

    expect(answersOn(answer, TWO)).toEqual([
      expect.objectContaining({ field: COUNT.field, kind: 'value', value: '3' }),
    ]);
  });

  it('sends a behaviour that she marked for the whole track as its value answer and no span (UC-02 V13.1)', () => {
    const answer = answerOf(marked([ONE], { species: TAPIR, behaviours: [WALKS, RUNS] }));

    const given = required(answer.track_answers.find((track) => track.track === ONE));
    expect(given.behaviour_spans).toEqual([]);
  });

  it('gives a typed number as a value answer', () => {
    const typed: FieldToAnswer = {
      ...COUNT,
      field: 'a-typed-number',
      name: 'Altura',
      depends_on: [],
    };
    const draft: AnswerDraft = { [ONE]: { [typed.field]: { kind: 'number', value: 4.5 } } };

    const answer = answerOfDraft(SEQUENCE, [typed], draft, 0);

    expect(answer?.track_answers[0]?.field_answers).toEqual([
      expect.objectContaining({ field: typed.field, kind: 'value', value: '4.5' }),
    ]);
  });

  it('gives no answer when the sequence holds no animal, so «Listo, siguiente» has nothing to save', () => {
    const sequence = { ...SEQUENCE, tracks: [PERSON_TRACK] };

    expect(answerOfDraft(sequence, FIELDS, EMPTY_DRAFT, 0)).toBeUndefined();
  });

  it('never gives a track or a field that the sequence lacks, whatever she marked', () => {
    const marks = fc.record({
      tracks: fc.subarray([ONE, TWO, THREE], { minLength: 1 }),
      species: fc.option(fc.constantFrom(TAPIR, BEAR), { nil: undefined }),
      behaviours: fc.subarray([WALKS, RUNS]),
      sex: fc.option(fc.constantFrom(MALE, 'not visible' as const), { nil: undefined }),
    });
    fc.assert(
      fc.property(marks, (choices) => {
        const { tracks, ...rest } = choices;
        const answer = answerOf(marked(tracks, rest));

        expect(answer.track_answers.map((given) => given.track)).toEqual([ONE, TWO, THREE]);
        for (const given of answer.track_answers) {
          expect(
            given.field_answers.every((one) => FIELDS.some((f) => f.field === one.field)),
          ).toBe(true);
          // No stretch reaches this call, so no track sends a span, whatever else she marked.
          expect(given.behaviour_spans).toEqual([]);
        }
      }),
    );
  });
});

describe('the answer «No hay animal» (UC-02 step 3, V6)', () => {
  it('is blank, names no track and carries the time on screen', () => {
    expect(blankAnswer(SEQUENCE, 4200)).toEqual({
      sequence: SEQUENCE.sequence,
      blank: true,
      comment: null,
      marked_camera_setup: false,
      raised_counts: [],
      second_look_confirmed: false,
      time_on_screen: 'PT4.2S',
      track_answers: [],
    });
  });
});

describe('the lines of the confirmation (UC-02 step 4)', () => {
  it('names each field, with the value as its list writes it and the count as «de las pistas»', () => {
    const draft = marked([ONE], { species: TAPIR, behaviours: [WALKS], sex: 'not visible' });
    const saved = answerOf(draft);

    const [group] = savedGroups(saved, FIELDS, SEQUENCE.tracks);

    expect(group).toEqual({
      tracks: ['Animal 1'],
      lines: [
        { field: 'Especie', values: ['Tapir de montaña'] },
        { field: 'Cuántos', values: ['1, de las pistas'] },
        { field: 'Qué hace', values: ['Camina'] },
        { field: 'Sexo', values: ['No se ve'] },
      ],
    });
  });

  it('writes each value of a field that takes several', () => {
    const saved = answerOf(marked([ONE], { species: TAPIR, behaviours: [WALKS, RUNS] }));

    const lines = required(savedGroups(saved, FIELDS, SEQUENCE.tracks)[0]).lines;

    expect(lines.find((line) => line.field === 'Qué hace')?.values).toEqual(['Camina', 'Corre']);
  });

  it('joins the animals that hold the same lines into one group and splits the others', () => {
    const draft = chooseValue(marked([ONE, TWO], { species: TAPIR }), [THREE], SPECIES, BEAR);
    const saved = answerOf(draft);

    const groups = savedGroups(saved, FIELDS, SEQUENCE.tracks);

    expect(groups.map((group) => group.tracks)).toEqual([['Animal 1', 'Animal 2'], ['Animal 3']]);
  });

  it('counts the animals that answered «No se ve» apart from one that has no species answer', () => {
    const draft = chooseNotVisible(marked([TWO], { sex: MALE }), [ONE], SPECIES);
    const saved = answerOf(draft);

    const [group] = savedGroups(saved, FIELDS, SEQUENCE.tracks);

    expect(group).toEqual({
      tracks: ['Animal 1'],
      lines: [
        { field: 'Especie', values: ['No se ve'] },
        { field: 'Cuántos', values: ['1, de las pistas'] },
      ],
    });
  });

  it('counts the animals that she flagged apart from one that has no species answer (UC-02 V2)', () => {
    const flagged = answerOf(chooseDoubt(EMPTY_DRAFT, [ONE], SPECIES));

    const [first] = savedGroups(flagged, FIELDS, SEQUENCE.tracks);

    expect(first?.lines).toEqual([
      { field: 'Especie', values: ['Duda'] },
      { field: 'Cuántos', values: ['1, de las pistas'] },
    ]);
  });

  it('shows the bare number when the count is above the tracks that share the species', () => {
    const saved = answerOf(marked([ONE], { species: TAPIR }));
    const raised: SequenceAnswer = {
      ...saved,
      track_answers: saved.track_answers.map((given) => ({
        ...given,
        field_answers: given.field_answers.map((one) =>
          one.field === COUNT.field ? { ...one, value: '7' } : one,
        ),
      })),
    };

    const [group] = savedGroups(raised, FIELDS, SEQUENCE.tracks);

    expect(group?.lines.find((line) => line.field === fieldName(COUNT))?.values).toEqual(['7']);
  });

  it('writes a flagged answer as a doubt and a value that the list lacks as it came', () => {
    const answer: SequenceAnswer = {
      ...blankAnswer(SEQUENCE, 0),
      blank: false,
      track_answers: [
        {
          track: ONE,
          behaviour_spans: [],
          field_answers: [
            {
              field: SEX.field,
              kind: 'unknown',
              value: null,
              doubt: 'creo que macho',
              origin: 'ChosenByAnnotator',
              model: null,
            },
            {
              field: BEHAVIOUR.field,
              kind: 'value',
              value: 'a-retired-value',
              doubt: null,
              origin: 'ChosenByAnnotator',
              model: null,
            },
          ],
        },
      ],
    };

    const [group] = savedGroups(answer, FIELDS, SEQUENCE.tracks);

    expect(group?.lines).toEqual([
      { field: 'Qué hace', values: ['a-retired-value'] },
      { field: 'Sexo', values: ['Duda'] },
    ]);
  });

  it('leaves out a track that the sequence no longer lists and shows its lines all the same', () => {
    const saved = answerOf(marked([ONE], { species: TAPIR }));

    const [group] = savedGroups(
      saved,
      FIELDS,
      SEQUENCE.tracks.filter((track) => track.track !== ONE),
    );

    expect(group?.tracks).toEqual([]);
    expect(group?.lines.map((line) => line.field)).toEqual(['Especie', 'Cuántos']);
  });

  it('reads every animal of the answer, whatever she marked', () => {
    fc.assert(
      fc.property(fc.subarray([ONE, TWO, THREE], { minLength: 1 }), (tracks) => {
        const saved = answerOf(marked(tracks, { species: TAPIR }));

        const names = savedGroups(saved, FIELDS, SEQUENCE.tracks).flatMap((group) => group.tracks);

        expect(names.sort()).toEqual(['Animal 1', 'Animal 2', 'Animal 3']);
      }),
    );
  });
});
