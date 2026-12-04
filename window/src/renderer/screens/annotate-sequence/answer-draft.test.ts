import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import {
  type AnswerDraft,
  answerLines,
  answerRows,
  chooseNotVisible,
  chooseValue,
  clearField,
  draftOfSavedAnswers,
  EMPTY_DRAFT,
  enterNumber,
  fieldLine,
  fieldName,
  groupsOfOtherKinds,
  isAnimal,
  isCountField,
  lacksFieldsOrValues,
  markOfNotVisible,
  markOfValue,
  numberOfSelection,
  spanishText,
  speciesFieldOf,
  speciesGroups,
  toggleNotVisible,
  trackName,
  type TrackView,
} from './answer-draft.ts';
import {
  BEHAVIOUR_CHOICES,
  FIELD_IDS,
  FIELD_STATUSES,
  FIELDS,
  SPECIES_CHOICES,
  TRACKS,
  required,
} from './fixtures.ts';

const SPECIES = required(FIELDS[0]);
const COUNT = required(FIELDS[1]);
const BEHAVIOUR = required(FIELDS[2]);
const SEX = required(FIELDS[3]);
const [ONE, TWO, THREE] = TRACKS.map((track) => track.track) as [string, string, string];
const TAPIR = required(SPECIES_CHOICES[0]).value;
const BEAR = required(SPECIES_CHOICES[1]).value;
const [WALKS, RUNS, EATS] = BEHAVIOUR_CHOICES.map((choice) => choice.value) as [
  string,
  string,
  string,
];

const PERSON: TrackView = { ...required(TRACKS[0]), track: 'a-person', observation_type: 'person' };
const VEHICLE: TrackView = {
  ...required(TRACKS[0]),
  track: 'a-vehicle',
  observation_type: 'vehicle',
};

describe('the texts of a field and a value', () => {
  it('takes the Spanish translation when the author gave one, and the written text otherwise', () => {
    expect(spanishText('Count', [{ language: 'Spanish', text: 'Cuántos' }])).toBe('Cuántos');
    expect(spanishText('Count', [{ language: 'English', text: 'Number' }])).toBe('Count');
    expect(spanishText('Count', [])).toBe('Count');
  });

  it('names a field and a track as the panel writes them', () => {
    expect(fieldName(SPECIES)).toBe('Especie');
    expect(trackName({ ...required(TRACKS[0]), observation_type: 'person' }, 1)).toBe('Persona 2');
    expect(trackName({ ...required(TRACKS[0]), observation_type: 'vehicle' }, 0)).toBe(
      'Vehículo 1',
    );
    expect(trackName(required(TRACKS[2]), 2)).toBe('Animal 3');
  });
});

describe('the fields that the rules tell apart', () => {
  it('finds the species field and the count that depends on it', () => {
    expect(speciesFieldOf(FIELDS)).toBe(SPECIES);
    expect(isCountField(COUNT, FIELDS)).toBe(true);
    expect(isCountField(SEX, FIELDS)).toBe(false);
  });

  it('leaves a number that depends on no species to her hands', () => {
    const tail = { ...COUNT, field: 'tail', depends_on: [] };

    expect(isCountField(tail, [...FIELDS, tail])).toBe(false);
  });

  it('finds no species field in a batch that asks none', () => {
    expect(speciesFieldOf([SEX, BEHAVIOUR])).toBeUndefined();
  });
});

describe('a choice applies to every selected animal (UC-02 step 3)', () => {
  it('marks the species on each of two selected animals and leaves the third alone', () => {
    const draft = chooseValue(EMPTY_DRAFT, [ONE, TWO], SPECIES, TAPIR);

    expect(draft[ONE]?.[SPECIES.field]).toEqual({ kind: 'values', values: [TAPIR] });
    expect(draft[TWO]?.[SPECIES.field]).toEqual({ kind: 'values', values: [TAPIR] });
    expect(draft[THREE]).toBeUndefined();
  });

  it('replaces the earlier species of a single-valued field', () => {
    const first = chooseValue(EMPTY_DRAFT, [ONE], SPECIES, TAPIR);

    const second = chooseValue(first, [ONE], SPECIES, BEAR);

    expect(second[ONE]?.[SPECIES.field]).toEqual({ kind: 'values', values: [BEAR] });
  });

  it('keeps each behaviour she marks, in the order of the list', () => {
    let draft = chooseValue(EMPTY_DRAFT, [ONE], BEHAVIOUR, EATS);
    draft = chooseValue(draft, [ONE], BEHAVIOUR, WALKS);

    expect(draft[ONE]?.[BEHAVIOUR.field]).toEqual({ kind: 'values', values: [WALKS, EATS] });
  });

  it('unmarks a behaviour that every selected animal has, and drops the field once it is empty', () => {
    const both = chooseValue(EMPTY_DRAFT, [ONE, TWO], BEHAVIOUR, RUNS);

    const none = chooseValue(both, [ONE, TWO], BEHAVIOUR, RUNS);

    expect(none[ONE]?.[BEHAVIOUR.field]).toBeUndefined();
    expect(none[TWO]?.[BEHAVIOUR.field]).toBeUndefined();
  });

  it('marks a behaviour on all selected animals when only some have it', () => {
    const some = chooseValue(EMPTY_DRAFT, [ONE], BEHAVIOUR, RUNS);
    expect(markOfValue(some, [ONE, TWO], BEHAVIOUR.field, RUNS)).toBe('mixed');

    const all = chooseValue(some, [ONE, TWO], BEHAVIOUR, RUNS);

    expect(markOfValue(all, [ONE, TWO], BEHAVIOUR.field, RUNS)).toBe('on');
  });

  it('reads off for a value that nobody has and for an empty selection', () => {
    const draft = chooseValue(EMPTY_DRAFT, [ONE], SPECIES, TAPIR);

    expect(markOfValue(draft, [TWO], SPECIES.field, TAPIR)).toBe('off');
    expect(markOfValue(draft, [], SPECIES.field, TAPIR)).toBe('off');
    expect(markOfNotVisible(draft, [], SPECIES.field)).toBe('off');
  });

  it('keeps «No se ve» and a value apart: each replaces the other', () => {
    const marked = chooseValue(EMPTY_DRAFT, [ONE], BEHAVIOUR, WALKS);

    const hidden = chooseNotVisible(marked, [ONE], BEHAVIOUR);
    expect(hidden[ONE]?.[BEHAVIOUR.field]).toEqual({ kind: 'not visible' });
    expect(markOfNotVisible(hidden, [ONE], BEHAVIOUR.field)).toBe('on');

    const again = chooseValue(hidden, [ONE], BEHAVIOUR, RUNS);
    expect(again[ONE]?.[BEHAVIOUR.field]).toEqual({ kind: 'values', values: [RUNS] });
  });

  it('toggles «No se ve» off when every selected animal has it', () => {
    const on = toggleNotVisible(EMPTY_DRAFT, [ONE, TWO], SEX);
    expect(markOfNotVisible(on, [ONE, TWO], SEX.field)).toBe('on');

    const off = toggleNotVisible(on, [ONE, TWO], SEX);

    expect(off[ONE]?.[SEX.field]).toBeUndefined();
  });

  it('clears the answer of a field on the selected animals only', () => {
    const draft = chooseValue(EMPTY_DRAFT, [ONE, TWO], SEX, required(SEX.choices[0]).value);

    const cleared = clearField(draft, [ONE], SEX);

    expect(cleared[ONE]?.[SEX.field]).toBeUndefined();
    expect(cleared[TWO]?.[SEX.field]).toBeDefined();
  });

  it('changes no earlier draft', () => {
    const before = chooseValue(EMPTY_DRAFT, [ONE], SPECIES, TAPIR);
    const copy = structuredClone(before);

    chooseValue(before, [ONE, TWO], SPECIES, BEAR);
    chooseNotVisible(before, [ONE], SPECIES);

    expect(before).toEqual(copy);
  });

  it('marks the chosen value on exactly the selected animals, whatever the selection', () => {
    const ids = [ONE, TWO, THREE];
    fc.assert(
      fc.property(
        fc.subarray(ids),
        fc.constantFrom(...SPECIES_CHOICES.map((choice) => choice.value)),
        (selected, value) => {
          const draft = chooseValue(EMPTY_DRAFT, selected, SPECIES, value);

          for (const id of ids) {
            const entry = draft[id]?.[SPECIES.field];
            expect(entry !== undefined).toBe(selected.includes(id));
          }
          expect(markOfValue(draft, selected, SPECIES.field, value)).toBe(
            selected.length === 0 ? 'off' : 'on',
          );
        },
      ),
    );
  });

  it('never leaves a multi-valued entry empty or with a repeated value', () => {
    const ids = [ONE, TWO, THREE];
    const step = fc.record({
      selected: fc.subarray(ids, { minLength: 1 }),
      value: fc.constantFrom(WALKS, RUNS, EATS),
    });
    fc.assert(
      fc.property(fc.array(step, { maxLength: 12 }), (steps) => {
        let draft: AnswerDraft = EMPTY_DRAFT;
        for (const { selected, value } of steps) {
          draft = chooseValue(draft, selected, BEHAVIOUR, value);
        }
        for (const entries of Object.values(draft)) {
          const entry = entries[BEHAVIOUR.field];
          if (entry?.kind === 'values') {
            expect(entry.values.length).toBeGreaterThan(0);
            expect(new Set(entry.values).size).toBe(entry.values.length);
          }
        }
      }),
    );
  });
});

describe('a number field that she types', () => {
  const tail = { ...COUNT, field: 'tail', depends_on: [], unit: 'cm' };

  it('sets the number on every selected animal and takes it away when the box empties', () => {
    const set = enterNumber(EMPTY_DRAFT, [ONE, TWO], tail, 42);
    expect(numberOfSelection(set, [ONE, TWO], tail)).toEqual({ kind: 'same', value: 42 });

    const emptied = enterNumber(set, [ONE, TWO], tail, undefined);

    expect(numberOfSelection(emptied, [ONE, TWO], tail)).toEqual({ kind: 'none' });
  });

  it('reads mixed when the selected animals hold different numbers or only some hold one', () => {
    const different = enterNumber(enterNumber(EMPTY_DRAFT, [ONE], tail, 40), [TWO], tail, 41);
    expect(numberOfSelection(different, [ONE, TWO], tail)).toEqual({ kind: 'mixed' });

    const some = enterNumber(EMPTY_DRAFT, [ONE], tail, 40);
    expect(numberOfSelection(some, [ONE, TWO], tail)).toEqual({ kind: 'mixed' });
  });
});

describe('what PACHA would save for the sequence', () => {
  it('counts the tracks of each species, so the count is never typed', () => {
    let draft = chooseValue(EMPTY_DRAFT, [ONE, TWO], SPECIES, TAPIR);
    draft = chooseValue(draft, [THREE], SPECIES, BEAR);

    const groups = speciesGroups(draft, TRACKS, SPECIES);

    expect(groups.map((group) => [group.species, group.tracks.length])).toEqual([
      [TAPIR, 2],
      [BEAR, 1],
    ]);
  });

  it('groups the animals with no species answer apart, and «No se ve» on its own', () => {
    const draft = chooseNotVisible(chooseValue(EMPTY_DRAFT, [ONE], SPECIES, TAPIR), [TWO], SPECIES);

    const groups = speciesGroups(draft, TRACKS, SPECIES);

    expect(groups.map((group) => [group.species, group.notVisible, group.tracks.length])).toEqual([
      [TAPIR, false, 1],
      [undefined, true, 1],
      [undefined, false, 1],
    ]);
  });

  it('puts every track in exactly one group', () => {
    fc.assert(
      fc.property(
        fc.array(
          fc.record({
            selected: fc.subarray([ONE, TWO, THREE]),
            value: fc.constantFrom(...SPECIES_CHOICES.map((choice) => choice.value)),
          }),
          { maxLength: 8 },
        ),
        (steps) => {
          let draft: AnswerDraft = EMPTY_DRAFT;
          for (const { selected, value } of steps) {
            draft = chooseValue(draft, selected, SPECIES, value);
          }

          const groups = speciesGroups(draft, TRACKS, SPECIES);

          expect(groups.reduce((sum, group) => sum + group.tracks.length, 0)).toBe(TRACKS.length);
        },
      ),
    );
  });

  it('writes what she marked on an animal in the other fields, leaving out the species and the count', () => {
    let draft = chooseValue(EMPTY_DRAFT, [ONE], SPECIES, TAPIR);
    draft = chooseValue(draft, [ONE], BEHAVIOUR, WALKS);
    draft = chooseValue(draft, [ONE], BEHAVIOUR, EATS);
    draft = chooseNotVisible(draft, [ONE], SEX);

    expect(answerLines(draft, ONE, FIELDS)).toEqual([
      { field: 'Qué hace', text: 'Camina, Come' },
      { field: 'Sexo', text: 'No se ve' },
    ]);
  });

  it('writes a number with its unit', () => {
    const tail = { ...COUNT, field: 'tail', name: 'Largo de la cola', depends_on: [], unit: 'cm' };
    const draft = enterNumber(EMPTY_DRAFT, [ONE], tail, 42);

    expect(answerLines(draft, ONE, [tail])).toEqual([{ field: 'Largo de la cola', text: '42 cm' }]);
  });
});

describe('animals that hold the same answers', () => {
  it('joins them in one row, in the order of the sequence', () => {
    let draft = chooseValue(EMPTY_DRAFT, [ONE, TWO, THREE], BEHAVIOUR, WALKS);
    draft = chooseNotVisible(draft, [ONE, THREE], SEX);

    const rows = answerRows(draft, TRACKS, FIELDS);

    expect(rows.map((row) => [row.tracks.map((track) => track.track), row.lines.length])).toEqual([
      [[ONE, THREE], 2],
      [[TWO], 1],
    ]);
  });

  it('gives each animal a row of its own when the answers differ', () => {
    const draft = chooseValue(EMPTY_DRAFT, [ONE], BEHAVIOUR, WALKS);

    expect(answerRows(draft, TRACKS, FIELDS).map((row) => row.tracks.length)).toEqual([1, 2]);
  });

  it('puts every animal in exactly one row', () => {
    fc.assert(
      fc.property(
        fc.array(
          fc.record({
            selected: fc.subarray([ONE, TWO, THREE]),
            value: fc.constantFrom(WALKS, RUNS, EATS),
          }),
          { maxLength: 8 },
        ),
        (steps) => {
          let draft: AnswerDraft = EMPTY_DRAFT;
          for (const { selected, value } of steps) {
            draft = chooseValue(draft, selected, BEHAVIOUR, value);
          }

          const rows = answerRows(draft, TRACKS, FIELDS);

          expect(rows.reduce((sum, row) => sum + row.tracks.length, 0)).toBe(TRACKS.length);
        },
      ),
    );
  });
});

describe('the line above the buttons', () => {
  it('names the fields she answered on every animal and those still missing', () => {
    let draft = chooseValue(EMPTY_DRAFT, [ONE, TWO, THREE], SPECIES, TAPIR);
    draft = chooseValue(draft, [ONE], SEX, required(SEX.choices[0]).value);

    const line = fieldLine(FIELDS, FIELD_STATUSES, draft, TRACKS);

    expect(line).toEqual({
      answered: ['Especie', 'Cuántos'],
      missing: ['Qué hace', 'Sexo'],
    });
  });

  it('counts a field answered only when every animal answered it', () => {
    const draft = chooseValue(EMPTY_DRAFT, [ONE, TWO], SPECIES, TAPIR);

    expect(fieldLine(FIELDS, FIELD_STATUSES, draft, TRACKS)?.missing).toContain('Especie');
  });

  it('counts a field that is Done as answered, and the count with its species', () => {
    const done = FIELD_STATUSES.map((status) =>
      status.field === FIELD_IDS.species ? { ...status, progress: 'Done' as const } : status,
    );

    const line = fieldLine(FIELDS, done, EMPTY_DRAFT, TRACKS);

    expect(line?.answered).toEqual(['Especie', 'Cuántos']);
  });

  it('leaves a field of the kind individual out of both lists', () => {
    const individual = { ...SEX, field: 'who', name: 'Individuo', kind: 'individual' as const };

    const line = fieldLine([...FIELDS, individual], FIELD_STATUSES, EMPTY_DRAFT, TRACKS);

    expect([...(line?.answered ?? []), ...(line?.missing ?? [])]).not.toContain('Individuo');
  });

  it('gives no line to a sequence without tracks', () => {
    expect(fieldLine(FIELDS, FIELD_STATUSES, EMPTY_DRAFT, [])).toBeUndefined();
  });

  it('leaves a person or a vehicle out of the missing fields and gives no line without an animal', () => {
    const everything = [
      [SPECIES, TAPIR],
      [BEHAVIOUR, WALKS],
      [SEX, required(SEX.choices[0]).value],
    ] as const;
    let draft: AnswerDraft = EMPTY_DRAFT;
    for (const [field, value] of everything) {
      draft = chooseValue(draft, [ONE], field, value);
    }

    expect(
      fieldLine(FIELDS, FIELD_STATUSES, draft, [required(TRACKS[0]), PERSON, VEHICLE])?.missing,
    ).toEqual([]);
    expect(fieldLine(FIELDS, FIELD_STATUSES, EMPTY_DRAFT, [PERSON, VEHICLE])).toBeUndefined();
  });
});

describe('a person or a vehicle takes no field (frame 490:948)', () => {
  it('tells an animal from a person and a vehicle', () => {
    expect([required(TRACKS[0]), PERSON, VEHICLE].map(isAnimal)).toEqual([true, false, false]);
  });

  it('groups the people and the vehicles apart, in the order in which each kind appears', () => {
    const second: TrackView = { ...PERSON, track: 'second-person' };

    const groups = groupsOfOtherKinds([VEHICLE, required(TRACKS[0]), PERSON, second]);

    expect(groups.map((group) => [group.kind, group.tracks.map((track) => track.track)])).toEqual([
      ['vehicle', [VEHICLE.track]],
      ['person', [PERSON.track, 'second-person']],
    ]);
    expect(groupsOfOtherKinds(TRACKS)).toEqual([]);
  });

  it('starts the draft with nothing for a person, even when the core holds an answer', () => {
    const answered: TrackView = {
      ...PERSON,
      field_answers: [
        {
          field: FIELD_IDS.sex,
          kind: 'not visible',
          value: null,
          doubt: null,
          model: null,
          origin: 'ChosenByAnnotator',
        },
      ],
      behaviour_spans: [{ behaviour: WALKS, start: 'PT0S', end: 'PT2S' }],
    };

    expect(draftOfSavedAnswers([answered], FIELDS)).toEqual({});
  });
});

describe('her saved answers start the draft', () => {
  const saved: TrackView = {
    ...required(TRACKS[0]),
    field_answers: [
      {
        field: FIELD_IDS.species,
        kind: 'value',
        value: TAPIR,
        doubt: null,
        model: null,
        origin: 'ChosenByAnnotator',
      },
      {
        field: FIELD_IDS.sex,
        kind: 'not visible',
        value: null,
        doubt: null,
        model: null,
        origin: 'ChosenByAnnotator',
      },
      {
        field: FIELD_IDS.lifeStage,
        kind: 'value',
        value: 'x',
        doubt: null,
        model: null,
        origin: 'ChosenByAnnotator',
      },
    ],
    behaviour_spans: [
      { behaviour: WALKS, start: 'PT0S', end: 'PT2S' },
      { behaviour: EATS, start: 'PT2S', end: 'PT4S' },
      { behaviour: WALKS, start: 'PT4S', end: 'PT5S' },
    ],
  };

  it('reads the values, «No se ve» and each behaviour of the spans once', () => {
    const draft = draftOfSavedAnswers([saved, required(TRACKS[1])], FIELDS);

    expect(draft[ONE]).toEqual({
      [FIELD_IDS.species]: { kind: 'values', values: [TAPIR] },
      [FIELD_IDS.sex]: { kind: 'not visible' },
      [FIELD_IDS.behaviour]: { kind: 'values', values: [WALKS, EATS] },
    });
    expect(draft[TWO]).toBeUndefined();
  });

  it('skips an answer that she flagged as unknown and one of a field the batch does not ask', () => {
    const flagged: TrackView = {
      ...required(TRACKS[0]),
      field_answers: [
        {
          field: FIELD_IDS.sex,
          kind: 'unknown',
          value: null,
          doubt: 'quizá macho',
          model: null,
          origin: 'ChosenByAnnotator',
        },
      ],
    };

    expect(draftOfSavedAnswers([flagged], FIELDS)).toEqual({});
  });

  it('reads a saved number as a number', () => {
    const tail = { ...COUNT, field: 'tail', depends_on: [] };
    const track: TrackView = {
      ...required(TRACKS[0]),
      field_answers: [
        {
          field: 'tail',
          kind: 'value',
          value: '41.5',
          doubt: null,
          model: null,
          origin: 'ChosenByAnnotator',
        },
      ],
    };

    expect(draftOfSavedAnswers([track], [tail])[ONE]).toEqual({
      tail: { kind: 'number', value: 41.5 },
    });
  });
});

describe('when the panel reads the list of fields again', () => {
  it('asks again for a field that the list lacks', () => {
    const lacking = [
      ...FIELD_STATUSES,
      { field: 'new', progress: 'Missing' as const, choices: [] },
    ];

    expect(lacksFieldsOrValues(lacking, FIELDS)).toBe(true);
  });

  it('asks again for a value that the list lacks', () => {
    const lacking = FIELD_STATUSES.map((status) =>
      status.field === FIELD_IDS.sex
        ? { ...status, choices: [...status.choices, { value: 'new', definition: null }] }
        : status,
    );

    expect(lacksFieldsOrValues(lacking, FIELDS)).toBe(true);
  });

  it('keeps the list when it holds every field and value of the sequence', () => {
    expect(lacksFieldsOrValues(FIELD_STATUSES, FIELDS)).toBe(false);
    expect(lacksFieldsOrValues([], FIELDS)).toBe(false);
  });
});
