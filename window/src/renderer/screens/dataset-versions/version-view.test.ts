/** Tests of the pure rules of the screen «Conjuntos de datos». */

import { describe, expect, it } from 'vitest';

import { IDS, OLD_VERSION, PREVIEW, PROPOSALS, SECOND_VERSION } from './fixtures.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { failureText } from './calls.ts';
import { categoryEntries, proposalEntries, unplacedEntries } from './PreviewDialogs.tsx';
import { counted, day, figure, listed, percent, FAILURE_TEXTS, TEXTS } from './texts.ts';
import {
  CAP,
  checksOf,
  type Decision,
  type Draft,
  hasOwnDecision,
  MERGE,
  mergeMates,
  ownAnswers,
  type RankRules,
  rankRules,
  draftProblem,
  fieldName,
  EMPTY_DRAFT,
  type Names,
  partsOf,
  placingProblem,
  PlacingProblem,
  proposalText,
  repeatText,
  reportRows,
  requestOf,
  scopeText,
  splitNoteTexts,
  stationName,
  unfairText,
  usageText,
  valueDetail,
  valueName,
  warningsOf,
  withDecisions,
} from './version-view.ts';

// The names of a reader whose reads give nothing.
const NO_NAMES: Names = {
  fields: new Map(),
  values: new Map(),
  stations: new Map(),
  detectors: new Map(),
  problem: undefined,
};

const NAMES: Names = {
  fields: new Map([[IDS.species, 'Especie']]),
  values: new Map([
    [IDS.margay, { name: 'Margay', scientificName: 'Leopardus wiedii', rank: null }],
    [IDS.oncilla, { name: 'Tigrillo', scientificName: null, rank: null }],
    [IDS.leopardus, { name: 'Leopardus', scientificName: null, rank: null }],
    [IDS.pava, { name: 'Pava andina', scientificName: null, rank: 'species' }],
  ]),
  stations: new Map(),
  detectors: new Map(),
  problem: undefined,
};

const COMPLETE: Draft = { ...EMPTY_DRAFT, surveys: [IDS.survey], fields: [IDS.species] };

const MARGAY = { field: IDS.species, value: IDS.margay };
const ONCILLA = { field: IDS.species, value: IDS.oncilla };
const BEAR = { field: IDS.species, value: IDS.bear };
const LEOPARDUS = { field: IDS.species, value: IDS.leopardus };

describe('the words of numbers and lists', () => {
  it('spaces the thousands, joins a list and writes a date', () => {
    expect([figure(30000), percent(0.184), listed(['a', 'b', 'c']), day('2026-10-21')]).toEqual([
      '30\u202F000',
      '18\u00A0%',
      'a, b y c',
      '21 oct 2026',
    ]);
    expect([counted(1, 'lugar', 'lugares'), listed(['a'])]).toEqual(['1 lugar', 'a']);
  });

  it.each([
    [['Sexo', 'Individuo'], 'Sexo e Individuo'],
    [['Sexo', 'Hilo'], 'Sexo e Hilo'],
    [['Nieve', 'Hielo'], 'Nieve y Hielo'],
    [['Sexo', 'Edad'], 'Sexo y Edad'],
  ])('joins %j as «%s»', (names, words) => {
    expect(listed(names)).toBe(words);
  });
});

describe('the sentence', () => {
  it.each<[string, Partial<Draft>, string | undefined]>([
    ['names no scope', { surveys: [] }, TEXTS.noScope],
    ['names a deployment alone', { surveys: [], deployments: ['d'] }, undefined],
    ['names a period alone', { surveys: [], from: '2026-01-01', to: '2026-02-01' }, undefined],
    ['names no field', { fields: [] }, TEXTS.noField],
    ['gives one date alone', { from: '2026-01-01' }, TEXTS.halfPeriod],
    ['ends before it starts', { from: '2026-02-01', to: '2026-01-01' }, TEXTS.backwardPeriod],
    ['lasts one day', { from: '2026-02-01', to: '2026-02-01' }, undefined],
    ['is complete', {}, undefined],
  ])('a sentence that %s', (_, change, problem) => {
    expect(draftProblem({ ...COMPLETE, ...change })).toBe(problem);
  });

  it('asks for a fresh draw of the whole scope and every field, leaving people out (D-961)', () => {
    const draft = {
      ...COMPLETE,
      deployments: ['d'],
      fields: [IDS.species, IDS.behaviour],
      from: '2026-02-01',
      to: '2026-06-30',
    };
    const request = requestOf(draft, true);
    expect(request).toEqual({
      scope: {
        surveys: [IDS.survey],
        deployments: ['d'],
        period: { start: '2026-02-01', end: '2026-06-30' },
      },
      target_fields: [IDS.species, IDS.behaviour],
      evidence_level: 'Final fields',
      decisions: [],
      left_out_media: [],
      parent_version: null,
      retraining_request: null,
      people_media: 'LeaveOut',
      confirmed_without_fair_split: true,
    });
    expect(requestOf(COMPLETE).scope.period).toBeNull();
    expect(requestOf(EMPTY_DRAFT).target_fields).toEqual([]);
  });

  it('keeps one decision for each category, the newer one', () => {
    const category = { field: IDS.species, value: IDS.margay };
    const first = withDecisions(COMPLETE, [{ category, action: 'drop', training_crop_cap: null }]);
    const second = withDecisions(first, [
      { category, action: 'cap training crops', training_crop_cap: 200 },
    ]);
    expect(second.decisions).toEqual([
      { category, action: 'cap training crops', training_crop_cap: 200 },
    ]);
  });

  const merge = {
    category: MARGAY,
    action: 'merge into coarser rank' as const,
    training_crop_cap: null,
  };
  const ranks: RankRules = {
    matesOf: () => [ONCILLA],
    sameGenus: () => true,
    coarserOf: () => LEOPARDUS,
  };
  const oncillaMerge = { ...merge, category: ONCILLA };
  const drop = { category: ONCILLA, action: 'drop' as const, training_crop_cap: null };
  const capped = (category: typeof MARGAY, cap: number) => ({
    category,
    action: 'cap training crops' as const,
    training_crop_cap: cap,
  });
  const cappedMate = withDecisions(COMPLETE, [capped(ONCILLA, 500)]);
  // The proposal of one species alone sends its merge, and the capped mate joins it.
  const mergedCapped = withDecisions(cappedMate, [merge], [], ranks);
  const passed = [merge, oncillaMerge, capped(LEOPARDUS, 500)];
  // Merges that take no mate, so that two species of one genus merge one at a time.
  const alone = { ...ranks, matesOf: () => [] };

  it.each([
    ['untouched', []],
    ['left as it was', [ONCILLA]],
  ])('merges every category of the rank with the chosen one, a mate %s (V2.1)', (_, kept) => {
    const draft = withDecisions(COMPLETE, [merge], kept, ranks);

    expect(draft.decisions).toEqual([merge, oncillaMerge]);
  });

  it('leaves a mate that she drops out of the merge', () => {
    const draft = withDecisions(COMPLETE, [merge, drop], [], ranks);

    expect(draft.decisions).toEqual([merge, drop]);
  });

  it.each([
    ['kept', [], [ONCILLA]],
    ['dropped', [{ category: MARGAY, action: 'drop' as const, training_crop_cap: null }], []],
  ])('takes the whole merge back when one of its categories is %s', (_, decisions, kept) => {
    const merged = withDecisions(COMPLETE, [merge], [], ranks);

    // The dialog sends the other merged category again at its initial choice.
    const draft = withDecisions(merged, [...decisions, ...(kept.length > 0 ? [merge] : [])], kept);

    expect(draft.decisions).toEqual(decisions);
    expect(draft.merged).toEqual([]);
  });

  it.each([
    ['capped before', mergedCapped],
    [
      'capped in the same dialog',
      withDecisions(COMPLETE, [merge, capped(ONCILLA, 500)], [], ranks),
    ],
  ])('passes the cap of a species %s to the coarser category (V2.1)', (_, draft) => {
    expect(requestOf(draft).decisions).toEqual(passed);
  });

  it('holds the newest number for a passed cap too, and gives it back with that number (Q17)', () => {
    const draft = withDecisions(mergedCapped, [capped(BEAR, 300)]);

    const back = withDecisions(draft, [oncillaMerge], [MARGAY]);

    expect(draft.decisions).toEqual([
      merge,
      oncillaMerge,
      capped(LEOPARDUS, 300),
      capped(BEAR, 300),
    ]);
    expect(back.decisions).toEqual([capped(BEAR, 300), capped(ONCILLA, 300)]);
  });

  it.each([
    ['at the mate that she chose', [oncillaMerge], [MARGAY]],
    ['at the capped species', [merge], [ONCILLA]],
  ])('gives a species its cap back when she takes the merge back %s', (_, decisions, kept) => {
    const draft = withDecisions(mergedCapped, decisions, kept);

    expect(draft.decisions).toEqual([capped(ONCILLA, 500)]);
  });

  it('gives no cap back to a species that she drops as she takes the merge back', () => {
    const draft = withDecisions(mergedCapped, [merge, drop]);

    expect(draft.decisions).toEqual([drop]);
  });

  it.each<[string, readonly Decision[], readonly (typeof LEOPARDUS)[]]>([
    ['leaves it', [merge, oncillaMerge], [LEOPARDUS]],
    ['drops it', [{ ...drop, category: LEOPARDUS }], []],
  ])('ends a passed cap for good when she %s at the coarser category', (_, decisions, kept) => {
    const ended = withDecisions(mergedCapped, decisions, kept);

    const back = withDecisions(ended, [oncillaMerge], [MARGAY]);

    expect(ended.decisions.filter((found) => found.action === 'cap training crops')).toEqual([]);
    expect(back.decisions.filter((found) => found.category.value !== IDS.leopardus)).toEqual([]);
  });

  it('keeps a cap that she had put on the coarser category when the merge is taken back', () => {
    const own = withDecisions(cappedMate, [capped(LEOPARDUS, 500)]);
    const merged = withDecisions(own, [merge, capped(LEOPARDUS, 500)], [], ranks);

    const back = withDecisions(merged, [oncillaMerge], [MARGAY]);

    expect(back.decisions).toEqual([capped(LEOPARDUS, 500), capped(ONCILLA, 500)]);
    expect(hasOwnDecision(merged, LEOPARDUS)).toBe(true);
  });

  it('gives one decision to a category that takes its cap back as a species passes one', () => {
    const own = withDecisions(cappedMate, [capped(LEOPARDUS, 500)]);
    // She merges the capped coarser category, which the screen gives no rank above.
    const up = {
      ...alone,
      coarserOf: (found: typeof BEAR) => (found.value === IDS.leopardus ? undefined : LEOPARDUS),
    };
    const gone = withDecisions(own, [{ ...merge, category: LEOPARDUS }], [], up);

    const draft = withDecisions(gone, [oncillaMerge], [LEOPARDUS], up);

    expect(draft.decisions).toEqual([oncillaMerge, capped(LEOPARDUS, 500)]);
  });

  it('ends a passed cap with the last capped species that leaves its merge', () => {
    const first = withDecisions(cappedMate, [{ ...merge, category: ONCILLA }], [], alone);
    const second = withDecisions(withDecisions(first, [capped(MARGAY, 500)]), [merge], [], alone);

    const one = withDecisions(second, [merge], [ONCILLA], alone);
    const none = withDecisions(one, [], [MARGAY], alone);

    expect(one.decisions).toEqual([capped(LEOPARDUS, 500), merge, capped(ONCILLA, 500)]);
    expect(none.decisions).toEqual([capped(ONCILLA, 500), capped(MARGAY, 500)]);
  });

  it.each<[string, Draft, RankRules]>([
    ['the screen cannot tell it', cappedMate, { ...ranks, coarserOf: () => undefined }],
    ['she dropped it', withDecisions(cappedMate, [{ ...drop, category: LEOPARDUS }]), ranks],
  ])('passes no cap to a coarser category where %s, and gives it back', (_, start, found) => {
    const merged = withDecisions(start, [merge], [], found);

    const back = withDecisions(merged, [oncillaMerge], [MARGAY], found);

    expect(merged.decisions.filter((made) => made.training_crop_cap !== null)).toEqual([]);
    expect(new Set(merged.decisions.map((made) => made.category.value)).size).toBe(
      merged.decisions.length,
    );
    expect(back.decisions).toContainEqual(capped(ONCILLA, 500));
  });

  it('keeps a passed cap when a later preview no longer names the coarser category', () => {
    const unnamed = { ...ranks, coarserOf: () => undefined };

    const draft = withDecisions(mergedCapped, [merge], [], unnamed);

    expect(draft.decisions).toEqual([capped(LEOPARDUS, 500), merge, oncillaMerge]);
  });

  it('leaves a passed cap lent when her answer names another category (V2.2)', () => {
    const answered = ownAnswers(mergedCapped, [capped(BEAR, 500)]);

    expect(hasOwnDecision(answered, LEOPARDUS)).toBe(false);
  });

  it('gives the coarser category one cap when two capped species merge at once (V2.1)', () => {
    const both = withDecisions(COMPLETE, [capped(MARGAY, 500), capped(ONCILLA, 500)]);

    const draft = withDecisions(both, [merge], [], ranks);

    expect(draft.decisions).toEqual(passed);
  });

  it('keeps a cap of her own on one genus while a merge has lent a cap to another (Q17)', () => {
    const tremarctos = { field: IDS.species, value: 'tremarctos' };
    const genera: RankRules = {
      ...alone,
      coarserOf: (found) => (found.value === IDS.bear ? tremarctos : LEOPARDUS),
    };
    const lent = withDecisions(cappedMate, [oncillaMerge], [], genera);
    const own = withDecisions(lent, [capped(tremarctos, 500), capped(BEAR, 500)]);
    const merged = withDecisions(own, [{ ...merge, category: BEAR }], [], genera);

    const back = withDecisions(merged, [], [BEAR], genera);

    expect(back.decisions).toContainEqual(capped(tremarctos, 500));
  });

  it('passes no cap of a species that she leaves as it is while merging its mate (Q17)', () => {
    const draft = withDecisions(cappedMate, [merge], [ONCILLA], ranks);

    expect(draft.decisions).toEqual([merge, oncillaMerge]);
  });

  it('takes a whole merge back after a dropped species came back to it (main 4)', () => {
    const ocelot = { field: IDS.species, value: 'ocelot' };
    const ocelotMerge = { ...merge, category: ocelot };
    const three = { ...ranks, matesOf: () => [ONCILLA, ocelot] };
    const merged = withDecisions(COMPLETE, [merge, { ...drop, category: ocelot }], [], three);
    // The merged species have left the preview, which therefore gives them no mate.
    const back = withDecisions(merged, [merge, oncillaMerge], [ocelot], alone);
    const freed = withDecisions(back, [merge, ocelotMerge], [ONCILLA], alone);

    const again = withDecisions(freed, [merge], [ONCILLA, ocelot], three);

    expect(again.decisions).toEqual([merge, oncillaMerge, ocelotMerge]);
  });

  it('counts a passed cap as no answer of hers to a proposal (V2)', () => {
    expect([
      hasOwnDecision(mergedCapped, LEOPARDUS),
      hasOwnDecision(mergedCapped, MARGAY),
      hasOwnDecision(mergedCapped, BEAR),
    ]).toEqual([false, true, false]);
  });

  it('joins a dropped species that comes back to the merge of its genus, and frees both', () => {
    const alone = { ...ranks, matesOf: () => [] };
    const merged = withDecisions(withDecisions(COMPLETE, [drop]), [merge], [], alone);
    const stays = withDecisions(merged, [merge, drop], [], alone);

    const back = withDecisions(merged, [merge], [ONCILLA], alone);
    const freed = withDecisions(back, [oncillaMerge], [MARGAY]);
    const both = withDecisions(merged, [], [ONCILLA, MARGAY], alone);

    expect(stays.decisions).toEqual([merge, drop]);
    expect(back.decisions).toEqual([merge, oncillaMerge]);
    expect(freed.decisions).toEqual([]);
    expect(both.decisions).toEqual([]);
  });

  it('joins a species to the merge that she chooses as she takes its drop back', () => {
    const dropping = withDecisions(COMPLETE, [drop]);

    const draft = withDecisions(dropping, [merge], [ONCILLA], alone);

    expect(draft.decisions).toEqual([merge, oncillaMerge]);
  });

  it('frees a species that came back only with the merge of its own genus', () => {
    const bear = { ...merge, category: BEAR };
    const apart = { ...alone, sameGenus: (one: typeof BEAR) => one.value !== IDS.bear };
    const merged = withDecisions(withDecisions(COMPLETE, [drop]), [merge, bear], [], apart);
    const back = withDecisions(merged, [merge, bear], [ONCILLA], apart);

    const freed = withDecisions(back, [merge, oncillaMerge], [BEAR], apart);

    expect(freed.decisions).toEqual([merge, oncillaMerge]);
  });

  it('merges once a mate that two chosen merges share', () => {
    const draft = withDecisions(COMPLETE, [merge, oncillaMerge], [], ranks);

    expect(draft.decisions).toEqual([merge, oncillaMerge]);
  });

  it('leaves a species of another genus that comes back apart from the merge', () => {
    const apart = { ...ranks, matesOf: () => [], sameGenus: () => false };
    const merged = withDecisions(withDecisions(COMPLETE, [drop]), [merge], [], apart);

    const back = withDecisions(merged, [merge], [ONCILLA], apart);

    expect(back.decisions).toEqual([merge]);
  });

  it('holds one cap for every capped category, the newest (Q17)', () => {
    const draft = withDecisions(withDecisions(COMPLETE, [capped(MARGAY, 200)]), [
      capped(BEAR, 500),
    ]);

    expect(draft.decisions).toEqual([capped(MARGAY, 500), capped(BEAR, 500)]);
  });
});

describe('the categories that a merge takes along (V2.1)', () => {
  const [proposal] = PROPOSALS as [(typeof PROPOSALS)[number]];
  const species = (value: string) => ({
    ...(PREVIEW.categories as [(typeof PREVIEW.categories)[number]])[0],
    category: { field: IDS.species, value },
  });
  const preview = {
    ...PREVIEW,
    categories: [IDS.margay, IDS.oncilla, IDS.bear].map(species),
  };
  const names: Names = {
    ...NO_NAMES,
    values: new Map([
      [IDS.margay, { name: 'Margay', scientificName: 'Leopardus wiedii', rank: null }],
      [IDS.oncilla, { name: 'Tigrillo', scientificName: 'Leopardus tigrinus', rank: null }],
      [IDS.bear, { name: 'Oso', scientificName: 'Tremarctos ornatus', rank: null }],
    ]),
  };

  it('takes what a proposal names, for any of its categories', () => {
    expect(mergeMates(MARGAY, PREVIEW, [proposal], NO_NAMES)).toEqual([ONCILLA]);
    expect(mergeMates(ONCILLA, PREVIEW, [proposal], NO_NAMES)).toEqual([MARGAY]);
  });

  it('takes the species of its genus when no proposal names it', () => {
    expect(mergeMates(ONCILLA, preview, [], names)).toEqual([MARGAY]);
    expect(mergeMates(BEAR, preview, [], names)).toEqual([]);
  });

  it('takes the genus along where PACHA proposes a drop and she merges (V2.1)', () => {
    const dropping = { ...proposal, proposed_action: 'drop' as const, merged_with: [] };

    expect(mergeMates(MARGAY, preview, [dropping], names)).toEqual([ONCILLA]);
  });

  it('finds the coarser category in a proposal, else in the value that bears the genus', () => {
    const genus = { name: 'Leopardus', scientificName: null, rank: null };
    const named = { ...names, values: new Map([...names.values, [IDS.leopardus, genus]]) };

    expect(rankRules(preview, [proposal], NO_NAMES).coarserOf(ONCILLA)).toEqual(LEOPARDUS);
    expect(rankRules(preview, [], named).coarserOf(MARGAY)).toEqual(LEOPARDUS);
    expect(rankRules(preview, [], named).coarserOf(BEAR)).toBeUndefined();

    // The value of a genus may bear a common name beside its scientific one, itself one word.
    const common = { name: 'Gatos', scientificName: 'Leopardus', rank: null };
    const known = { ...names, values: new Map([...names.values, [IDS.leopardus, common]]) };
    expect(rankRules(preview, [], known).coarserOf(MARGAY)).toEqual(LEOPARDUS);
    expect(rankRules(preview, [], known).sameGenus(MARGAY, LEOPARDUS)).toBe(false);
  });

  it('tells two species of one genus of one field from any other pair', () => {
    const { sameGenus } = rankRules(preview, [], names);

    expect(sameGenus(MARGAY, ONCILLA)).toBe(true);
    expect(sameGenus(MARGAY, BEAR)).toBe(false);
    expect(sameGenus(MARGAY, { ...ONCILLA, field: IDS.behaviour })).toBe(false);
    // Two values with no scientific name have no genus to share.
    expect(rankRules(preview, [], NO_NAMES).sameGenus(MARGAY, ONCILLA)).toBe(false);
  });

  it('names the mates in the dialog of all categories and in the dialog of E2 (V2.1)', () => {
    const mates = () => [ONCILLA];

    const entries = [
      ...categoryEntries(PREVIEW, [], names, mates),
      ...unplacedEntries(PREVIEW, names, mates),
    ];

    expect(entries.map((entry) => entry.merge?.[1])).toEqual(
      entries.map(() => 'PACHA une también Tigrillo, para que ninguna categoría contenga a otra.'),
    );
  });

  it('offers to take back what left the preview, saying how it comes back (main 4)', () => {
    const left = { ...preview, categories: [] };
    const decision = (category: typeof MARGAY, action: typeof MERGE | 'drop') => ({
      category,
      action,
      training_crop_cap: null,
    });

    const entries = categoryEntries(
      left,
      [decision(MARGAY, MERGE), decision(ONCILLA, 'drop'), decision(BEAR, 'drop')],
      names,
      () => [],
    );

    expect(entries.map((entry) => [entry.note, entry.choices, entry.keep?.[1]])).toEqual([
      [TEXTS.mergedNote, ['keep', MERGE], TEXTS.undoText],
      [TEXTS.droppedNote, ['keep', 'drop'], TEXTS.undoJoinsText],
      [TEXTS.droppedNote, ['keep', 'drop'], TEXTS.undoText],
    ]);
  });

  it('offers to take back a cap on a category that left the preview (main 4)', () => {
    const cap = { category: LEOPARDUS, action: CAP, training_crop_cap: 500 } as const;

    const entries = categoryEntries({ ...preview, categories: [] }, [cap], names, () => []);

    expect(entries.map((entry) => [entry.note, entry.initial, entry.keep?.[1]])).toEqual([
      [TEXTS.cappedNote, CAP, TEXTS.undoCapText],
    ]);
  });

  it('takes nothing for a category without a scientific name or of a higher rank', () => {
    const genus = {
      ...preview,
      categories: preview.categories.map((found) => ({ ...found, rank: 'genus' as const })),
    };

    expect(mergeMates(ONCILLA, preview, [], NO_NAMES)).toEqual([]);
    expect(mergeMates(ONCILLA, genus, [], names)).toEqual([]);
  });
});

describe('the names', () => {
  it('words a value with its scientific name and rank, and says when it has no name', () => {
    expect(valueName(IDS.margay, NAMES)).toBe('Margay');
    expect(valueName(IDS.tapir, NAMES)).toBe(TEXTS.unnamedValue);
    // A failed read is not a matter of her role.
    expect(valueName(IDS.tapir, { ...NAMES, problem: 'x' })).toBe(TEXTS.unreadName);
    expect(valueDetail(IDS.margay, 'species', NAMES)).toBe('Leopardus wiedii · especie');
    expect(valueDetail(IDS.pava, null, NAMES)).toBe('especie');
    expect(valueDetail(IDS.tapir, null, NAMES)).toBe('');
    expect(fieldName(IDS.behaviour, NAMES)).toBe(TEXTS.unnamedField);
    expect(fieldName(IDS.behaviour, { ...NAMES, problem: 'x' })).toBe(TEXTS.unreadName);
  });

  it('numbers a station by its place in the draw when the role reads no code', () => {
    const [first, second] = PREVIEW.split.random_order;
    const unordered = { ...PREVIEW.split, random_order: [] };
    expect(stationName(second ?? '', PREVIEW.split, NO_NAMES)).toBe('estación 2');
    expect(stationName(first ?? '', unordered, NO_NAMES)).toBe('estación 3');
    expect(
      stationName(first ?? '', PREVIEW.split, {
        ...NO_NAMES,
        stations: new Map([[first ?? '', 'RIV03']]),
      }),
    ).toBe('RIV03');
  });

  it('sorts the stations of a split into test, validation and training (D-819)', () => {
    const names = {
      ...NO_NAMES,
      stations: new Map(IDS.stations.map((s, i) => [s, `E${String(i + 1)}`])),
    };
    expect(partsOf(PREVIEW.split, names)).toEqual({
      test: ['E3', 'E6'],
      validation: ['E1', 'E5'],
      training: ['E2', 'E4', 'E7', 'E8'],
    });
    expect(partsOf({ ...PREVIEW.split, groups: [] }, names).training).toHaveLength(8);
  });
});

describe('the checks of a draw', () => {
  const spread = {
    check: 'SpreadOverLocalitiesAndHabitats' as const,
    station: null,
    test_share: null,
  };
  const testing = (held: number[]) => ({
    ...PREVIEW,
    failed_checks: [spread],
    split: {
      ...PREVIEW.split,
      held_back_stations: held.map((number) => IDS.stations[number - 1] ?? ''),
    },
  });

  it('passes each check of a fair split and words the share held back', () => {
    const checks = checksOf({ ...PREVIEW, unplaced_categories: [] }, NAMES);
    expect(checks.map((check) => check.passes)).toEqual(Array(7).fill(true));
    expect(checks[0]?.text).toBe('16 de 116 pistas a prueba (14\u00A0%)');
    expect(checks[3]?.text).toBe('Prueba en páramo y bosque montano');
    expect(checks[4]?.text).toBe('Prueba en localidad 1 y localidad 2');
  });

  it('names what the test lacks when the spread fails (frame 713:97639)', () => {
    const checks = checksOf(testing([1, 2]), NAMES);

    expect(checks[3]).toEqual({
      passes: false,
      text: 'Prueba solo en páramo: falta bosque montano',
    });
    expect(checks[4]?.text).toContain('falta localidad 2');
  });

  it('blames no value that the held-back stations are too few to reach (D-627)', () => {
    // One station stands in one habitat and one locality, as many as it can.
    const checks = checksOf(testing([3]), NAMES);

    expect(checks.map((check) => check.text).join()).not.toContain('falta');
  });

  it('says that the spread fails when no habitat or locality is left out', () => {
    const checks = checksOf(testing([3, 6]), NAMES);

    expect(checks[3]?.passes).toBe(false);
    expect(checks).toHaveLength(6);
  });

  it('names only the localities and habitats of the stations that test', () => {
    const split = {
      ...PREVIEW.split,
      held_back_stations: PREVIEW.split.held_back_stations.slice(0, 1),
    };

    const checks = checksOf({ ...PREVIEW, split }, NAMES);

    expect(checks[3]?.text).toBe('Prueba en páramo');
    expect(checks[4]?.text).toBe('Prueba en localidad 1');
  });

  it('fails the check that the core lists and names the station over half', () => {
    const checks = checksOf(
      {
        ...PREVIEW,
        failed_checks: [
          {
            check: 'NoStationOverHalfOfTestTracks',
            station: PREVIEW.split.random_order[0] ?? '',
            test_share: 0.6,
          },
          { check: 'SpreadOverLocalitiesAndHabitats', station: null, test_share: null },
          { check: 'MinimumHeldBackStations', station: null, test_share: null },
          { check: 'EachCategoryInTwoGroups', station: null, test_share: null },
        ],
      },
      NAMES,
    );
    const passes = checks.map((check) => check.passes);
    expect(passes).toEqual([true, false, false, false, false, false]);
    expect(checks[2]?.text).toBe('estación 1 tiene el 60\u00A0% de las pistas de prueba');
    expect(checks[4]?.text).toBe(
      'Pava andina queda sin prueba: solo está en estación 7 y estación 8',
    );
    expect(checks[5]?.text).toContain('dos de los cinco grupos');
  });
});

describe('a scope without a fair split (E3)', () => {
  it.each([
    ['TooFewStationsToHoldBack', 2, 'El alcance tiene 2 estaciones y hacen falta 3.'],
    [
      'TooFewStationsToHoldBack',
      3,
      'El alcance tiene 3 estaciones, pero ningún sorteo aparta 3 con la prueba equilibrada.',
    ],
    ['OneStationHoldsEverySequence', 4, TEXTS.unfairOneStation],
  ] as const)('words %s with %s stations in scope', (reason, stations, words) => {
    expect(unfairText({ reason, stations_in_scope: stations, minimum_stations: 3 })).toBe(words);
  });
});

describe('a category without a place', () => {
  it('is E2 when the search passed and E7 when no draw passed (D-642)', () => {
    expect(placingProblem(PREVIEW)).toBe(PlacingProblem.CategoryUnplaced);
    expect(
      placingProblem({
        ...PREVIEW,
        failed_checks: [
          { check: 'EveryCategoryAtHeldBackStation', station: null, test_share: null },
        ],
      }),
    ).toBe(PlacingProblem.NoDrawPasses);
    expect(placingProblem({ ...PREVIEW, unplaced_categories: [] })).toBeUndefined();
  });
});

describe('the warnings and proposals', () => {
  it('words each warning of a category once', () => {
    const [, margay] = PREVIEW.categories;
    expect(margay && warningsOf(margay)).toEqual(['menos de 150 recortes', 'pocos ejemplos']);
    expect(
      margay && warningsOf({ ...margay, warnings: ['FewFrames', 'FewTracks', 'FewStations'] }),
    ).toEqual(['pocos ejemplos']);
  });

  it('words the merge, the drop and the cap (UC-08 V2)', () => {
    const [merge] = PROPOSALS;
    if (merge === undefined) {
      throw new Error('The fixtures hold no proposal.');
    }
    const start = 'Margay tiene 94 recortes para entrenar, menos de 150: PACHA propone';
    expect(proposalText(merge, NAMES)).toBe(`${start} unirla con Tigrillo en Leopardus.`);
    expect(proposalText({ ...merge, merged_with: [], coarser_category: null }, NAMES)).toBe(
      `${start} unirla en su rango superior.`,
    );
    expect(proposalText({ ...merge, proposed_action: 'drop' }, NAMES)).toBe(`${start} quitarla.`);
    expect(proposalText({ ...merge, proposed_action: 'cap training crops' }, NAMES)).toBe(
      `${start} limitar las categorías grandes.`,
    );
  });
});

describe('the report of a version', () => {
  const absent = (change: Partial<NonNullable<typeof OLD_VERSION.absent_media>>) =>
    repeatText({
      ...OLD_VERSION,
      absent_media: {
        awaiting_restore: 0,
        erased: 0,
        in_bin: [],
        lost: 0,
        retained: 0,
        ...change,
      },
    });

  const NEVER = 'selva-2024-v1 nunca se podrá repetir entera';

  it.each<[Parameters<typeof absent>[0], string]>([
    [{ lost: 1 }, `1 medio perdido: la coordinación lo marcó como perdido, así que ${NEVER}.`],
    [{ lost: 2 }, `2 medios perdidos: la coordinación los marcó como perdidos, así que ${NEVER}.`],
    [{ erased: 1 }, `1 medio borrado: una restauración lo salta, así que ${NEVER}.`],
    [{ erased: 3 }, `3 medios borrados: una restauración los salta, así que ${NEVER}.`],
    [
      { retained: 1 },
      '1 medio retenido con «retener»: salió de la carpeta compartida, la única que lee una ' +
        `versión, así que ${NEVER}.`,
    ],
    [
      { awaiting_restore: 10 },
      '10 medios esperan una restauración: nada puede repetirse sobre selva-2024-v1 hasta que ' +
        'la coordinación los restaure.',
    ],
    [
      { in_bin: [{ count: 1, erase_on: '2027-01-05' }] },
      '1 medio en la «Papelera»: la coordinación puede restaurarlo hasta el 5 ene 2027; ' +
        `después, ${NEVER}.`,
    ],
  ])('words the absent media %j (V2.1)', (change, line) => {
    expect(absent(change)).toEqual([line]);
  });

  it('keeps every kind and each erasure day apart (V2.1)', () => {
    const lines = absent({
      awaiting_restore: 10,
      lost: 2,
      erased: 3,
      retained: 1,
      in_bin: [
        { count: 1, erase_on: '2027-02-01' },
        { count: 4, erase_on: '2026-12-02' },
        { count: 2, erase_on: '2027-02-01' },
      ],
    });

    expect(lines).toHaveLength(6);
    expect(lines[4]).toContain('4 medios en la «Papelera»');
    expect(lines[4]).toContain('2 dic 2026');
    expect(lines[5]).toContain('3 medios en la «Papelera»');
    expect(lines[5]).toContain('1 feb 2027');
    expect(absent({})).toEqual([]);
    expect(repeatText(SECOND_VERSION)).toEqual([]);
  });

  it('counts the runs and evaluations that used a version', () => {
    expect(usageText(SECOND_VERSION)).toBe(TEXTS.noUse);
    expect(
      usageText({
        ...SECOND_VERSION,
        runs: [{ run: 'a', model: null, model_state: null }],
        evaluations: [
          { evaluation: 'b', model: 'm' },
          { evaluation: 'c', model: 'm' },
        ],
      }),
    ).toBe('1 entrenamiento · 2 evaluaciones');
  });

  it.each([
    ['Etiquetas', 'labels_changed'],
    ['Valores', 'blanked_values'],
  ] as const)('reports «%s» only when some of them changed', (term, count) => {
    const terms = (found: number): string[] =>
      reportRows({ ...SECOND_VERSION, [count]: found }, NAMES, new Map()).map((row) => row.term);

    expect(terms(0)).not.toContain(term);
    expect(terms(2)).toContain(term);
  });

  it('gives every fact of UC-38 main 2 that the version holds', () => {
    const rows = reportRows(
      {
        ...SECOND_VERSION,
        replaces_line: 'selva-2025',
        restricted_fields: ['Madriguera'],
        blanked_values: 300,
        runs: [
          { run: 'a', model: 'Modelo 18', model_state: 'Current' },
          { run: 'b', model: null, model_state: null },
        ],
        media_moved: [
          { media: 'x', station_then: 'RIV01', station_now: 'RIV02' },
          { media: 'y', station_then: 'RIV01', station_now: 'RIV02' },
        ],
        labels_changed: 2,
      },
      NAMES,
      new Map([[IDS.survey, 'Monitoreo 2026']]),
    );
    const text = Object.fromEntries(rows.map((row) => [row.term, row.lines.join(' | ')]));
    expect(text['Línea y madre']).toBe('Línea de selva-2026; su madre es selva-2025-v1');
    expect(text['Pedido que atiende']).toContain('«Atendido»');
    expect(text['Campo objetivo']).toBe(
      'Especie | Lleva sin comprobar: Comportamiento | Madriguera: restringido, sin valores ni conteos',
    );
    expect(text['Fotos con personas']).toContain('46');
    expect(text['Estaciones']).toBe(
      '3 apartadas: PAR02 (localidad 2), PAR03 (localidad 2) y RIV03 (localidad 1) | ' +
        '2 del grupo 2, que validan: RIV01 (localidad 1) y RIV02 (localidad 1) | ' +
        '3 que entrenan: PAR01 (localidad 2), PAR04 (localidad 2) y RIV04 (localidad 1)',
    );
    expect(text['Entrenamientos']).toBe('Modelo 18, actual; una ejecución sin modelo');
    expect(text['Cambios frente a selva-2025-v1']).toContain(
      'PAR03, nueva en la línea: sorteada en 0,13, bajo la parte de 0,20, va a prueba',
    );
    expect(text['Medios movidos']).toBe('2 medios estaban en RIV01 y ahora en RIV02');
    expect(text['Valores']).toBe('300 valores borrados');
    expect(text['Etiquetas']).toContain('2 etiquetas cambiaron');
    expect(text['Borrado']).toBe('Se puede borrar');
  });

  it('says that a fresh line does not compare and a version with no test is never accepted', () => {
    const rows = reportRows(
      {
        ...OLD_VERSION,
        replaces_line: 'selva-2023',
        deletable: false,
        deletion_blockers: ['AnotherVersionExtendsIt'],
      },
      NAMES,
      new Map(),
    );
    const text = Object.fromEntries(rows.map((row) => [row.term, row.lines.join(' | ')]));
    expect(text['Línea y madre']).toContain('no se comparan');
    expect(text['Estaciones']).toContain('su modelo no se acepta');
    expect(text['Borrado']).toBe('No se puede borrar: otra versión la extiende');
    expect(text['Fotos con personas']).toBeUndefined();
    expect(text['Medios']).toContain('3 medios borrados');
  });

  it('counts one station in the singular and names it without a locality her role reads not', () => {
    const rows = reportRows(
      {
        ...OLD_VERSION,
        stations: [
          { station: 'RIV01', part: 'Unseen', locality: null },
          { station: 'RIV02', part: 'Taught', locality: null },
        ],
      },
      NAMES,
      new Map(),
    );

    const stations = rows.find((row) => row.term === 'Estaciones');

    expect(stations?.lines).toEqual(['1 apartada: RIV01', '1 que entrena: RIV02']);
  });

  it('words the author, the figures, the uses and the changes of a version', () => {
    const rows = reportRows(
      {
        ...SECOND_VERSION,
        deletable: false,
        deletion_blockers: ['TrainingRunNamesVersion', 'ModelDeclaresVersion'],
        evaluations: [
          { evaluation: 'e', model: 'Modelo 7' },
          { evaluation: 'f', model: 'Modelo 8' },
        ],
        stations: [{ station: 'RIV09', part: 'SeenThroughBase', locality: null }],
        changes_from_parent: {
          categories_added: [],
          categories_removed: [IDS.margay],
          examples: [{ category: IDS.pava, in_parent: 30, in_version: 40 }],
          kept_stations: ['RIV03', 'PAR02'],
          new_stations: [{ station: 'PAR04', draw: 0.5, share: 0.2, to_test: false }],
          answers_used: 77,
        },
      },
      NAMES,
      new Map(),
    );
    const text = Object.fromEntries(rows.map((row) => [row.term, row.lines.join(' | ')]));

    expect(text['Generada por']).toBe('Nora Salcedo (coordinación), 21 oct 2026');
    expect(text['Identificador y hash']).toBe('selva-2026-v2 | 9f2c41e0a1b2c3d4');
    expect(text['Pedido que atiende']).toContain('la tasa de corrección del tapir');
    expect(text['Nivel de evidencia']).toBe('solo campos Final');
    expect(text['Detector y umbral']).toBe('Detector de invención v2, 0,2');
    expect(text[TEXTS.categories]).toContain('3, en 3\u202F350 fotos');
    expect(text[TEXTS.categories]).toContain('Pava andina (150 fotos, 9 pistas)');
    expect(text['Evaluaciones']).toBe('sobre Modelo 7; sobre Modelo 8');
    expect(text['Borrado']).toBe(
      'No se puede borrar: la usaron entrenamientos y un modelo la declara como su entrenamiento',
    );
    expect(text['Estaciones']).toContain('RIV09: vistas a través del modelo base');
    expect(text['Cambios frente a selva-2025-v1']).toBe(
      'Se quitó Margay | Ejemplos: Pava andina 30 → 40 | ' +
        'Lugares de prueba conservados: RIV03 y PAR02 | ' +
        'PAR04, nueva en la línea: sorteada en 0,50, sobre la parte de 0,20, entrena | ' +
        '77 respuestas usadas',
    );
  });

  it('offers no merge of a class among all the categories', () => {
    const preview = {
      ...PREVIEW,
      categories: PREVIEW.categories.map((found) => ({ ...found, rank: 'class' as const })),
    };

    const entries = categoryEntries(preview, [], NAMES, () => []);

    expect(entries.map((entry) => entry.choices)).toEqual(
      entries.map(() => ['keep', 'drop', 'cap training crops']),
    );
  });

  it('words each note of the split and labels', () => {
    const notes = splitNoteTexts(
      {
        ...OLD_VERSION,
        split_notes: [
          { kind: 'NoFairSplit', category: null, station: null, test_share: null },
          {
            kind: 'CategoryWithoutHeldBackStation',
            category: IDS.pava,
            station: null,
            test_share: null,
          },
          { kind: 'NoAgreementFigure', category: null, station: null, test_share: null },
          { kind: 'KeptSplitFailsCheck', category: null, station: 'RIV09', test_share: 0.6 },
          { kind: 'FreshDrawNotComparable', category: null, station: null, test_share: null },
        ],
      },
      NAMES,
    );
    expect(notes).toEqual([
      'Sin reparto justo: no tiene prueba en un lugar nuevo.',
      'Pava andina no tiene lugar de prueba.',
      'Sin cifra de acuerdo entre personas.',
      'RIV09 tiene el 60\u00A0% de las pistas de prueba: el reparto conservado ya no pasa la comprobación.',
      'Sus cifras no se comparan con las de la línea anterior.',
    ]);
  });

  it.each([
    [null, 0.6],
    ['RIV09', null],
  ])('invents no share for a kept split with station %s and share %s', (station, share) => {
    const note = { kind: 'KeptSplitFailsCheck' as const, category: null, station };

    const notes = splitNoteTexts(
      { ...SECOND_VERSION, split_notes: [{ ...note, test_share: share }] },
      NAMES,
    );

    expect(notes).toEqual(['El reparto conservado ya no pasa una comprobación.']);
  });

  it('words a scope of deployments by their number', () => {
    const scope = { surveys: [], deployments: ['a', 'b'], period: null };

    expect(scopeText(scope, new Map())).toBe('2 despliegues');
    expect(scopeText({ ...scope, deployments: ['a'] }, new Map())).toBe('1 despliegue');
  });

  it('words a scope with its surveys and period', () => {
    expect(
      scopeText(
        {
          surveys: [IDS.survey, 'x'],
          deployments: [],
          period: { start: '2026-02-01', end: '2026-06-30' },
        },
        new Map([[IDS.survey, 'Monitoreo']]),
      ),
    ).toBe('Monitoreo y una campaña · 1 feb 2026 a 30 jun 2026');
  });
});

describe('the fixes offered for a thin category (V2)', () => {
  const [merge] = PROPOSALS as [(typeof PROPOSALS)[number]];

  it('names the rank above and the categories that merge along (frame 605:93485)', () => {
    const [entry] = proposalEntries([merge], PREVIEW, NAMES);

    expect(entry?.merge).toEqual([
      'Unirla a su rango superior, el género Leopardus',
      'PACHA une también Tigrillo, para que ninguna categoría contenga a otra.',
    ]);
    expect(entry?.note).toBe('94 recortes para entrenar en los grupos 3 a 5.');
  });

  it('counts every station when the version has no groups (E3, V2.1)', () => {
    const split = { ...PREVIEW.split, groups: [] };

    const [entry] = proposalEntries([merge], { ...PREVIEW, split }, NAMES);

    expect(entry?.note).toBe('94 recortes para entrenar en todas las estaciones.');
  });

  it('offers no merge where PACHA names no coarser category', () => {
    const drop = { ...merge, proposed_action: 'drop' as const, coarser_category: null };

    const [entry] = proposalEntries([drop], PREVIEW, NAMES);

    expect(entry?.choices).toEqual(['drop', 'cap training crops']);
  });
});

describe('the fixes offered for a category without a place', () => {
  const category = { field: IDS.species, value: IDS.pava };
  const unplaced = (rank: 'species' | 'class' | null, stations: string[]) => ({
    ...PREVIEW,
    categories: PREVIEW.categories.map((found) => ({ ...found, category, rank })),
    unplaced_categories: [{ category, stations }],
  });

  it.each([
    ['species', true],
    ['class', false],
    [null, false],
  ] as const)('offers to merge a category of rank %s: %s', (rank, offered) => {
    const [entry] = unplacedEntries(unplaced(rank, []), NAMES, () => []);

    expect(entry?.choices.includes('merge into coarser rank')).toBe(offered);
  });

  it.each([
    [IDS.stations.slice(0, 1), TEXTS.keepOneStationText],
    [IDS.stations.slice(0, 2), TEXTS.keepText],
  ])('promises no result of the five groups to one station: %j (E2.2)', (stations, words) => {
    const [entry] = unplacedEntries(unplaced('species', stations), NAMES, () => []);

    expect(entry?.keep?.[1]).toBe(words);
  });
});

describe('a call that failed', () => {
  it.each([
    [{ outcome: CallOutcome.CoreUnavailable }, FAILURE_TEXTS.noCore],
    [{ outcome: CallOutcome.NotSent }, FAILURE_TEXTS.notSent],
    [{ outcome: CallOutcome.Refused, refusal: { status: 403 } }, FAILURE_TEXTS.role],
    [{ outcome: CallOutcome.Refused, refusal: { status: 404 } }, FAILURE_TEXTS.unknown],
    [{ outcome: CallOutcome.Refused, refusal: { status: 501 } }, FAILURE_TEXTS.notBuilt],
    [{ outcome: CallOutcome.Refused, refusal: { status: 503 } }, FAILURE_TEXTS.unavailable],
    [{ outcome: CallOutcome.Refused, refusal: { status: 500 } }, FAILURE_TEXTS.fault],
  ])('is worded for %o', (failed, words) => {
    expect(failureText(failed as never)).toBe(words);
  });
});
