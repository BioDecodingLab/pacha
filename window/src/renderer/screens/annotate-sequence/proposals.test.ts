/**
 * The rules of the models' proposals (UC-02 V5 and E6).
 */

import { describe, expect, it } from 'vitest';

import {
  acceptedOfSaved,
  acceptInDraft,
  callsFor,
  fieldsFilled,
  hasDisagreement,
  keepAccepted,
  labelledBoxes,
  modelNumbers,
  keepingHers,
  opposesModels,
  type ProposalAcceptance,
  proposalCells,
  type ProposalView,
  takenBy,
  waitingFields,
  waitsForSpecies,
} from './proposals.ts';
import { PROPOSAL_TEXTS } from './proposal-texts.ts';
import type { FieldDraft } from './answer-draft.ts';
import {
  FIELD_IDS,
  FIELD_STATUSES,
  FIELDS,
  required,
  SPECIES_CHOICES,
  TRACKS,
} from './fixtures.ts';

const [ONE, TWO] = TRACKS.map((track) => track.track) as [string, string, string];
const FIRST_MODEL = 'm-1';
const SECOND_MODEL = 'm-2';
const GUAN = required(SPECIES_CHOICES[0]).value;
const FOX = required(SPECIES_CHOICES[1]).value;
const WALKING = required(required(FIELDS[2]).choices[0]).value;
const EATING = required(required(FIELDS[2]).choices[1]).value;

function proposal(
  track: string,
  field: string,
  value: string,
  probability: number,
  model: string,
): ProposalView {
  return { track, field, value, probability, models: [model] };
}

// Both models name the guan for animal 1; they differ on animal 2; the behaviour of animal 1
// has two values, and one proposal is on a field that the batch does not ask.
const PROPOSALS: readonly ProposalView[] = [
  proposal(ONE, FIELD_IDS.species, GUAN, 0.8, FIRST_MODEL),
  proposal(ONE, FIELD_IDS.species, GUAN, 0.9, SECOND_MODEL),
  proposal(TWO, FIELD_IDS.species, GUAN, 0.41, FIRST_MODEL),
  proposal(TWO, FIELD_IDS.species, FOX, 0.55, SECOND_MODEL),
  proposal(ONE, FIELD_IDS.behaviour, WALKING, 0.7, FIRST_MODEL),
  proposal(ONE, FIELD_IDS.behaviour, EATING, 0.6, FIRST_MODEL),
  proposal(ONE, 'unasked', 'x', 0.99, FIRST_MODEL),
];
const CELLS = proposalCells(PROPOSALS);

function acceptance(change: Partial<ProposalAcceptance>): ProposalAcceptance {
  return { scope: 'AgreedValues', track: null, field: null, value: null, model: null, ...change };
}

function taken(change: Partial<ProposalAcceptance>): readonly string[] {
  return takenBy(acceptance(change), CELLS, FIELDS).map(
    (one) => `${one.track === ONE ? '1' : '2'}:${one.value}:${one.model}`,
  );
}

describe('the cells of the proposals', () => {
  it('names both models on the value that both propose, with the surer probability', () => {
    const cell = CELLS.find((one) => one.track === ONE && one.field === FIELD_IDS.species);

    expect(cell?.values).toEqual([
      { value: GUAN, probability: 0.9, models: [SECOND_MODEL, FIRST_MODEL] },
    ]);
  });

  it('numbers the models in the order of their identifiers', () => {
    expect([...modelNumbers(PROPOSALS)]).toEqual([
      [FIRST_MODEL, 1],
      [SECOND_MODEL, 2],
    ]);
  });
});

describe('what an acceptance takes', () => {
  it('takes every agreed value and each value of a field of several values', () => {
    expect(taken({})).toEqual([
      `1:${GUAN}:${SECOND_MODEL}`,
      `1:${WALKING}:${FIRST_MODEL}`,
      `1:${EATING}:${FIRST_MODEL}`,
    ]);
  });

  it('takes nothing of the field on which the two models disagree', () => {
    expect(taken({ scope: 'AnimalValues', track: TWO })).toEqual([]);
    expect(taken({ scope: 'FieldForAllAnimals', field: FIELD_IDS.species })).toEqual([
      `1:${GUAN}:${SECOND_MODEL}`,
    ]);
  });

  it('takes the value she clicked with the model she picked between the two', () => {
    const one = { scope: 'OneValue', track: TWO, field: FIELD_IDS.species } as const;

    expect(taken({ ...one, value: FOX, model: SECOND_MODEL })).toEqual([
      `2:${FOX}:${SECOND_MODEL}`,
    ]);
    expect(taken({ ...one, value: FOX, model: FIRST_MODEL })).toEqual([]);
  });

  it('leaves her own answer on a field of one value in a wide acceptance', () => {
    const fills = keepingHers(
      takenBy(acceptance({}), CELLS, FIELDS),
      { [ONE]: { [FIELD_IDS.species]: { kind: 'doubt' } } },
      FIELDS,
    );

    expect(fills.map((one) => one.value)).toEqual([WALKING, EATING]);
    expect(fieldsFilled(fills)).toBe(1);
  });

  it('adds to a field of several values only the values that she has not marked', () => {
    const marked = (entry: FieldDraft): readonly string[] =>
      keepingHers(
        takenBy(acceptance({}), CELLS, FIELDS),
        { [ONE]: { [FIELD_IDS.behaviour]: entry } },
        FIELDS,
      ).map((one) => one.value);

    expect(marked({ kind: 'values', values: [WALKING] })).toEqual([GUAN, EATING]);
    expect(marked({ kind: 'not visible' })).toEqual([GUAN]);
  });
});

describe('one value that she clicks', () => {
  it('fills its own animal and not another with the same proposal', () => {
    expect(taken({ scope: 'OneValue', track: ONE, field: FIELD_IDS.species, value: GUAN })).toEqual(
      [`1:${GUAN}:${SECOND_MODEL}`],
    );
  });
});

describe('what she accepts in her draft', () => {
  const written = acceptInDraft(
    { draft: {}, accepted: {} },
    takenBy(acceptance({}), CELLS, FIELDS),
    FIELDS,
  );

  it('writes each value with its model', () => {
    expect(written.draft[ONE]).toEqual({
      [FIELD_IDS.species]: { kind: 'values', values: [GUAN] },
      [FIELD_IDS.behaviour]: { kind: 'values', values: [WALKING, EATING] },
    });
    expect(written.accepted[ONE]?.[FIELD_IDS.behaviour]).toEqual({
      [WALKING]: FIRST_MODEL,
      [EATING]: FIRST_MODEL,
    });
  });

  it('forgets the model of a value that she removes', () => {
    const kept = keepAccepted(written.accepted, {
      [ONE]: { [FIELD_IDS.behaviour]: { kind: 'values', values: [EATING] } },
    });

    expect(kept).toEqual({ [ONE]: { [FIELD_IDS.behaviour]: { [EATING]: FIRST_MODEL } } });
  });

  it('reads back only the saved answers that came from a model', () => {
    const saved = {
      ...required(TRACKS[0]),
      field_answers: [
        {
          field: FIELD_IDS.species,
          kind: 'value',
          value: GUAN,
          doubt: null,
          model: FIRST_MODEL,
          origin: 'AcceptedProposal',
        },
        {
          field: FIELD_IDS.sex,
          kind: 'value',
          value: 'female',
          doubt: null,
          model: null,
          origin: 'ChosenByAnnotator',
        },
      ],
    } as const;

    expect(acceptedOfSaved([{ ...saved, field_answers: [...saved.field_answers] }])).toEqual({
      [ONE]: { [FIELD_IDS.species]: { [GUAN]: FIRST_MODEL } },
    });
  });
});

describe('a field that depends on the species', () => {
  const sex = required(FIELDS[3]);

  it('waits until she answers the species of that animal', () => {
    const draft = { [ONE]: { [FIELD_IDS.species]: { kind: 'values', values: [GUAN] } } } as const;

    const waits = (field: typeof sex, track: string): boolean =>
      waitsForSpecies(field, FIELDS, FIELD_STATUSES, draft, CELLS, track);

    expect(waits(sex, TWO)).toBe(true);
    expect(waits(sex, ONE)).toBe(false);
    expect(waits(required(FIELDS[2]), TWO)).toBe(false);
  });
});

describe('an accepted number', () => {
  it('is written as a number with its model, and stays while she keeps it', () => {
    const count = { ...required(FIELDS[2]), kind: 'number', several_values: false } as const;
    const value = { track: ONE, field: count.field, value: '3', model: FIRST_MODEL };

    const marks = acceptInDraft({ draft: {}, accepted: {} }, [value], [count]);

    expect(marks.draft[ONE]?.[count.field]).toEqual({ kind: 'number', value: 3 });
    expect(keepAccepted(marks.accepted, marks.draft)).toEqual({
      [ONE]: { [count.field]: { '3': FIRST_MODEL } },
    });
  });
});

describe('the labels of the boxes', () => {
  const box = { bbox_x: 0.1, bbox_y: 0.2, bbox_width: 0.3, bbox_height: 0.4 };
  const view = {
    medium: 'photo',
    instant: null,
    box,
    origin: 'ProposedByDetector',
    suggestion: false,
  } as const;
  const tracks = TRACKS.map((track) => ({
    ...track,
    boxes: [view, { ...view, suggestion: true }],
  }));
  const labels = (draft: Parameters<typeof labelledBoxes>[2]): readonly string[] =>
    labelledBoxes(tracks, FIELDS, draft, PROPOSALS, FIELD_STATUSES).map((one) => one.label);
  const guan = required(SPECIES_CHOICES[0]).name.toLocaleLowerCase('es');

  it('names the only proposed species with its probability and no species of two', () => {
    expect(labels({})).toEqual([`Animal 1 · ${guan} 90\u00a0%`, 'Animal 2', 'Animal 3']);
  });

  it('names no proposed species once the species is Final', () => {
    const statuses = FIELD_STATUSES.map((status) => ({ ...status, progress: 'Done' as const }));

    const [first] = labelledBoxes(tracks, FIELDS, {}, PROPOSALS, statuses);

    expect(first?.label).toBe('Animal 1');
  });

  it('names the species she marked before any proposal', () => {
    const fox = required(SPECIES_CHOICES[1]).name.toLocaleLowerCase('es');

    expect(labels({ [TWO]: { [FIELD_IDS.species]: { kind: 'values', values: [FOX] } } })[1]).toBe(
      `Animal 2 · ${fox}`,
    );
  });
});

describe('the calls of an acceptance (UC-02 V5.4 and E6.1)', () => {
  const wide = acceptance({});
  const fills = takenBy(wide, CELLS, FIELDS);

  const asked = CELLS.filter((cell) => cell.field !== 'unasked');

  it('sends a wide one as made while the core would take exactly what the card fills', () => {
    expect(callsFor(wide, asked, FIELDS, fills, false)).toEqual([{ acceptance: wide, fills }]);
  });

  it.each([
    {
      case: 'the card fills fewer values than the core takes',
      cells: asked,
      values: fills.slice(1),
      behind: false,
    },
    {
      case: 'the core may hold proposals that the screen has not read',
      cells: asked,
      values: fills,
      behind: true,
    },
    {
      case: 'a model proposed a value on a field that the batch does not ask',
      cells: CELLS,
      values: fills,
      behind: false,
    },
  ])('sends one call for each value, naming no model, when $case', ({ cells, values, behind }) => {
    expect(callsFor(wide, cells, FIELDS, values, behind)).toEqual(
      values.map((one) => ({
        acceptance: acceptance({
          scope: 'OneValue',
          track: one.track,
          field: one.field,
          value: one.value,
        }),
        fills: [one],
      })),
    );
  });

  it('sends one value as she picked it, with its model', () => {
    const picked = acceptance({
      scope: 'OneValue',
      track: TWO,
      field: FIELD_IDS.species,
      value: FOX,
      model: SECOND_MODEL,
    });
    const one = takenBy(picked, CELLS, FIELDS);

    expect(callsFor(picked, CELLS, FIELDS, one, true)).toEqual([
      { acceptance: picked, fills: one },
    ]);
  });
});

describe('what the card says of a disagreement (UC-02 step 2 and E6.1)', () => {
  const done = (field: string) =>
    FIELD_STATUSES.map((status) =>
      status.field === field ? { ...status, progress: 'Done' as const } : status,
    );

  it('counts no disagreement on a Done field', () => {
    expect(hasDisagreement(CELLS, FIELDS, FIELD_STATUSES)).toBe(true);
    expect(hasDisagreement(CELLS, FIELDS, done(FIELD_IDS.species))).toBe(false);
  });

  it('opposes two models only where two values name no model in common', () => {
    const opposed = (...values: readonly [string, string][]) =>
      opposesModels(
        proposalCells(
          values.map(([value, model]) => proposal(ONE, FIELD_IDS.species, value, 0.5, model)),
        ),
        FIELDS,
        FIELD_STATUSES,
      );

    expect(opposed([GUAN, FIRST_MODEL], [FOX, SECOND_MODEL])).toBe(true);
    expect(opposed([GUAN, FIRST_MODEL], [FOX, FIRST_MODEL])).toBe(false);
    expect(opposed([GUAN, FIRST_MODEL], [GUAN, SECOND_MODEL], [FOX, FIRST_MODEL])).toBe(false);
  });

  it('names the fields that wait on some animal, and no Done field', () => {
    const named = (statuses: typeof FIELD_STATUSES, animals: readonly string[]) =>
      waitingFields(FIELDS, statuses, {}, CELLS, animals).map((field) => field.field);

    expect(named(FIELD_STATUSES, [ONE, TWO])).toEqual([FIELD_IDS.sex]);
    expect(named(FIELD_STATUSES, [ONE])).toEqual([]);
    expect(named(done(FIELD_IDS.sex), [TWO])).toEqual([]);
  });

  it('keeps a field waiting while no model has proposed a species', () => {
    const sex = required(FIELDS[3]);

    expect(waitsForSpecies(sex, FIELDS, FIELD_STATUSES, {}, [], ONE)).toBe(true);
  });

  it('writes one sentence for two waiting fields', () => {
    expect(PROPOSAL_TEXTS.waitFor(['Sexo', 'Etapa de vida'])).toBe(
      '«Sexo» y «Etapa de vida» esperan tu especie.',
    );
  });
});
