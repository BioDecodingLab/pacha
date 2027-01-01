/**
 * The rules of undo and redo of the answer panel (UC-02 V5 step 4, D-296): a change holds what an
 * act changed, a step writes only that, and the model of an accepted value travels with its value.
 */

import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import {
  type AnswerDraft,
  chooseValue,
  enterNumber,
  type FieldToAnswer,
  markDoubts,
  toggleNotVisible,
} from './answer-draft.ts';
import { BEHAVIOUR_CHOICES, FIELD_IDS, FIELDS, required, TRACKS } from './fixtures.ts';
import {
  type PanelChange,
  panelChange,
  type PanelPart,
  type PanelState,
  renamedChange,
  settledState,
  steppedPanel,
} from './panel-history.ts';
import { acceptInDraft, keepingHers } from './proposals.ts';
import { raiseCount } from './raised-counts.ts';
import { joinedMarks, undoneStep } from './track-marks.ts';

const [SPECIES, , BEHAVIOUR] = FIELDS as readonly [
  FieldToAnswer,
  FieldToAnswer,
  FieldToAnswer,
  FieldToAnswer,
];
// A number that the organisation added, which she types (UC-02 step 3).
const TAIL: FieldToAnswer = { ...required(FIELDS[1]), field: 'tail', depends_on: [] };
const ASKED = [...FIELDS, TAIL];
const SPECIES_VALUES = SPECIES.choices.map((one) => one.value);
const BEHAVIOUR_VALUES = BEHAVIOUR_CHOICES.map((one) => one.value);
const IDS = TRACKS.map((one) => one.track);
const [ONE, TWO] = IDS as [string, string];
const [BEAR, FOX] = SPECIES_VALUES as [string, string];
const EATS = required(BEHAVIOUR_VALUES[0]);

const EMPTY: PanelState = {
  draft: {},
  accepted: {},
  spans: {},
  raised: {},
  comment: null,
  cameraSetup: false,
};

/** One act of hers in the panel, as data that the property test draws. */
type Act =
  | { readonly kind: 'choose'; readonly tracks: readonly string[]; readonly value: string }
  | { readonly kind: 'behaviour'; readonly tracks: readonly string[]; readonly value: string }
  | { readonly kind: 'not visible'; readonly tracks: readonly string[]; readonly field: string }
  | { readonly kind: 'doubt'; readonly tracks: readonly string[]; readonly words: string }
  | { readonly kind: 'number'; readonly tracks: readonly string[]; readonly value?: number }
  | { readonly kind: 'accept'; readonly tracks: readonly string[]; readonly values: string[] }
  | { readonly kind: 'raise'; readonly species: string; readonly count: number }
  | { readonly kind: 'comment'; readonly text: string | null }
  | { readonly kind: 'setup' };

function written(state: PanelState, act: Act): PanelState {
  const drafted = (draft: AnswerDraft): PanelState => ({ ...state, draft });
  const fieldOf = (id: string): FieldToAnswer => required(ASKED.find((one) => one.field === id));
  switch (act.kind) {
    case 'choose':
      return drafted(chooseValue(state.draft, act.tracks, SPECIES, act.value));
    case 'behaviour':
      return drafted(chooseValue(state.draft, act.tracks, BEHAVIOUR, act.value));
    case 'not visible':
      return drafted(toggleNotVisible(state.draft, act.tracks, fieldOf(act.field)));
    case 'doubt':
      return drafted(markDoubts(state.draft, act.tracks, [SPECIES], [], act.words));
    case 'number':
      return drafted(enterNumber(state.draft, act.tracks, TAIL, act.value));
    case 'accept': {
      const taken = act.tracks.flatMap((track) =>
        act.values.map((value) => ({
          track,
          field: SPECIES_VALUES.includes(value) ? SPECIES.field : BEHAVIOUR.field,
          value,
          model: 'model-one',
        })),
      );
      // The screen takes nothing that she has marked herself (UC-02 V5.4).
      return { ...state, ...acceptInDraft(state, keepingHers(taken, state.draft, ASKED), ASKED) };
    }
    case 'raise':
      return { ...state, raised: raiseCount(state.raised, act.species, 0, act.count) };
    case 'comment':
      return { ...state, comment: act.text };
    case 'setup':
      return { ...state, cameraSetup: !state.cameraSetup };
  }
}

const acted = (state: PanelState, act: Act): PanelState =>
  settledState(written(state, act), TRACKS, ASKED, state.draft);

const tracks = fc.subarray(IDS, { minLength: 1 });
const species = fc.constantFrom(...SPECIES_VALUES.slice(0, 3));
const behaviour = fc.constantFrom(...BEHAVIOUR_VALUES.slice(0, 3));
const acts: fc.Arbitrary<Act> = fc.oneof(
  fc.record({ kind: fc.constant('choose' as const), tracks, value: species }),
  fc.record({ kind: fc.constant('behaviour' as const), tracks, value: behaviour }),
  fc.record({
    kind: fc.constant('not visible' as const),
    tracks,
    field: fc.constantFrom(SPECIES.field, BEHAVIOUR.field, TAIL.field),
  }),
  fc.record({ kind: fc.constant('doubt' as const), tracks, words: fc.constantFrom('', 'lejos') }),
  fc.record(
    { kind: fc.constant('number' as const), tracks, value: fc.integer({ min: 1, max: 9 }) },
    { requiredKeys: ['kind', 'tracks'] },
  ),
  fc.record({
    kind: fc.constant('accept' as const),
    tracks,
    values: fc.array(fc.oneof(species, behaviour), { minLength: 1, maxLength: 3 }),
  }),
  fc.record({
    kind: fc.constant('raise' as const),
    species,
    count: fc.integer({ max: 9, min: 0 }),
  }),
  fc.record({ kind: fc.constant('comment' as const), text: fc.option(fc.constant('dos crías')) }),
  fc.record({ kind: fc.constant('setup' as const) }),
);

// The same marks however they are kept: the order of a field's values and of the stretches says
// nothing, and an animal with nothing marked equals one that the record lacks.
function meaning(state: PanelState): unknown {
  const full = <Held>(record: Readonly<Record<string, Held>>, empty: (held: Held) => boolean) =>
    Object.fromEntries(Object.entries(record).filter(([, held]) => !empty(held)));
  const none = (held: object): boolean => Object.keys(held).length === 0;
  const draft = Object.fromEntries(
    Object.entries(state.draft).map(([track, fields]) => [
      track,
      Object.fromEntries(
        Object.entries(fields).map(([field, entry]) => [
          field,
          entry.kind === 'values' ? { ...entry, values: entry.values.toSorted() } : entry,
        ]),
      ),
    ]),
  );
  const spans = Object.fromEntries(
    Object.entries(state.spans).map(([track, held]) => [
      track,
      held.map((span) => `${span.behaviour} ${String(span.start)} ${String(span.end)}`).toSorted(),
    ]),
  );
  return {
    ...state,
    draft: full(draft, none),
    accepted: full(state.accepted, none),
    spans: full(spans, (held) => held.length === 0),
  };
}

const step = (state: PanelState, from: PanelPart, to: PanelPart): PanelState =>
  steppedPanel(state, { from, to }, TRACKS, ASKED);

describe('undo and redo of any series of acts in the panel (UC-02 V5 step 4, D-296)', () => {
  // A stretch of behaviour that the timeline gave her, which an act that unmarks the value drops.
  const first: PanelState = acted(
    { ...EMPTY, spans: { [ONE]: [{ behaviour: EATS, start: 1, end: 2 }] } },
    { kind: 'behaviour', tracks: [ONE], value: EATS },
  );
  const stretched: PanelState = {
    ...first,
    spans: { [ONE]: [{ behaviour: EATS, start: 1, end: 2 }] },
  };

  it('gives the first panel after as many undos, and the last one after as many redos', () => {
    fc.assert(
      fc.property(fc.array(acts, { maxLength: 8 }), (series) => {
        const history: PanelChange[] = [];
        let state = stretched;
        for (const act of series) {
          const next = acted(state, act);
          const change = panelChange(state, next);
          history.push(...(change === undefined ? [] : [change]));
          state = next;
        }
        const last = state;

        for (const change of history.toReversed()) {
          state = step(state, change.after, change.before);
        }
        expect(meaning(state)).toEqual(meaning(stretched));

        for (const change of history) {
          state = step(state, change.before, change.after);
        }
        expect(meaning(state)).toEqual(meaning(last));
      }),
      { numRuns: 300 },
    );
  });
});

describe('what a step leaves as it is (UC-02 V5 step 4, D-296)', () => {
  const chose = acted(EMPTY, { kind: 'choose', tracks: [ONE], value: BEAR });

  it('says nothing changed where an act changes nothing', () => {
    expect(panelChange(chose, acted(chose, { kind: 'choose', tracks: [ONE], value: BEAR }))).toBe(
      undefined,
    );
  });

  it('keeps a count, a comment and a setup mark that she changed since the act', () => {
    const before = acted(EMPTY, { kind: 'choose', tracks: [ONE], value: BEAR });
    const act: PanelState = {
      ...before,
      raised: { [BEAR]: 3 },
      comment: 'una',
      cameraSetup: true,
    };
    const change = required(panelChange(before, act));
    const since: PanelState = { ...act, raised: { [BEAR]: 5 }, comment: 'otra' };

    const undone = step(since, change.after, change.before);

    expect(undone).toMatchObject({ raised: { [BEAR]: 5 }, comment: 'otra', cameraSetup: false });
  });

  it('leaves as hers a value that she holds by hand, when a step would bring its model', () => {
    const accepted = acted(EMPTY, { kind: 'accept', tracks: [ONE], values: [BEAR] });
    const change = required(panelChange(EMPTY, accepted));
    const byHand = acted(EMPTY, { kind: 'choose', tracks: [ONE], value: BEAR });

    const redone = step(byHand, change.before, change.after);

    expect(redone.accepted[ONE]?.[SPECIES.field]).toBeUndefined();
  });

  it('drops a raise once no animal holds its species, and undo brings both back', () => {
    const marked = acted(EMPTY, { kind: 'choose', tracks: [ONE], value: BEAR });
    const raised = acted(marked, { kind: 'raise', species: BEAR, count: 3 });

    const changed = acted(raised, { kind: 'choose', tracks: [ONE], value: FOX });

    expect(changed.raised).toEqual({});
    const change = required(panelChange(raised, changed));
    expect(step(changed, change.after, change.before).raised).toEqual({ [BEAR]: 3 });
  });

  it('says nothing changed where she retypes an accepted number as it was', () => {
    const accepted: PanelState = {
      ...EMPTY,
      draft: { [ONE]: { [TAIL.field]: { kind: 'number', value: 3 } } },
      accepted: { [ONE]: { [TAIL.field]: { '3': 'model-one' } } },
    };

    expect(panelChange(accepted, { ...accepted, accepted: {} })).toBe(undefined);
  });

  it('brings an accepted number back with its model', () => {
    const accepted: PanelState = {
      ...EMPTY,
      draft: { [ONE]: { [TAIL.field]: { kind: 'number', value: 3 } } },
      accepted: { [ONE]: { [TAIL.field]: { '3': 'model-one' } } },
    };
    const change = required(panelChange(EMPTY, accepted));

    const redone = step(step(accepted, change.after, change.before), change.before, change.after);

    expect(redone.accepted).toEqual(accepted.accepted);
  });

  it('names the animal by the identifier that stands for it now', () => {
    const change = required(panelChange(EMPTY, chose));

    const renamed = renamedChange(change, (track) => (track === ONE ? TWO : track));

    expect(step(chose, renamed.before, renamed.after).draft[TWO]).toBeDefined();
    expect(Object.keys(renamed.before.tracks)).toEqual([TWO]);
  });
});

describe('the model of an accepted value goes where the value goes (UC-02 V5.4, V7.4)', () => {
  const held = (model: string) => ({
    values: { [FIELD_IDS.species]: { kind: 'values' as const, values: [FOX] } },
    spans: [],
    accepted: { [FIELD_IDS.species]: { [FOX]: model } },
  });
  const none = { values: {}, spans: [] };

  it('moves to the first animal of a join with the value that it takes', () => {
    const joined = joinedMarks({ [ONE]: none, [TWO]: held('model-two') }, ONE, TWO);

    expect(joined[ONE]?.accepted).toEqual(held('model-two').accepted);
  });

  it('stays with the value that a removed animal still holds when the undo begins', () => {
    const undone = undoneStep(
      { before: { [ONE]: held('model-one') } },
      { [ONE]: held('model-two') },
    );

    expect(undone.to[ONE]?.accepted).toEqual(held('model-two').accepted);
  });

  it('returns with a removed animal that lacks the value', () => {
    const undone = undoneStep({ before: { [ONE]: held('model-one') } }, { [ONE]: none });

    expect(undone.to[ONE]?.accepted).toEqual(held('model-one').accepted);
  });
});
