/**
 * Properties of the consensus rule page's pure rules: how a percent rounds, how her changes move
 * onto another version and which categories keep a species sensitive (Robust Python, Ch. 23).
 */

import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import { PARAMETERS } from './fixtures.ts';
import {
  changesOf,
  listedSpecies,
  percentDown,
  pointsOf,
  rebase,
  type RuleParameters,
  sameParameters,
  type ThreatCategory,
  withCategories,
} from './rule-view.ts';

const SPECIES = ['s1', 's2', 's3'] as const;
const FIELDS = ['f1', 'f2'] as const;

const parameters: fc.Arbitrary<RuleParameters> = fc
  .record({
    minimum_agreeing_people: fc.integer({ min: 1, max: 10 }),
    audit_line: fc.constantFrom(0.51, 0.7, 0.99),
    individual_needs_expert: fc.boolean(),
    sensitive_species: fc.subarray([...SPECIES]),
    accepted_proposals: fc.subarray(['p1', 'p2']),
    number_field_limits: fc.uniqueArray(
      fc.record({
        field: fc.constantFrom(...FIELDS),
        range_low: fc.constantFrom(0, 1),
        range_high: fc.constantFrom(10, 20),
        tolerance: fc.constantFrom(1, 2),
      }),
      { selector: (each) => each.field },
    ),
  })
  .map((drawn) => ({ ...PARAMETERS, ...drawn }));

describe('moving her changes onto the version now in force (UC-37 E2 and E3)', () => {
  it('gives her draft back when nothing changed in between', () => {
    fc.assert(
      fc.property(parameters, parameters, (old, draft) => {
        const moved = rebase(old, draft, old);

        // A setting that she dropped stays, since the next version copies it anyway (D-803).
        const dropped = old.number_field_limits.filter(
          (held) => !draft.number_field_limits.some((each) => each.field === held.field),
        );
        expect(
          sameParameters(moved, {
            ...draft,
            number_field_limits: [...draft.number_field_limits, ...dropped],
          }),
        ).toBe(true);
      }),
    );
  });

  it('keeps the other version wherever she changed nothing', () => {
    fc.assert(
      fc.property(parameters, parameters, (old, next) => {
        expect(sameParameters(rebase(old, old, next), next)).toBe(true);
      }),
    );
  });

  it('keeps each value that she changed, whatever the other version holds', () => {
    fc.assert(
      fc.property(parameters, parameters, parameters, (old, draft, next) => {
        const moved = rebase(old, draft, next);

        if (draft.minimum_agreeing_people !== old.minimum_agreeing_people) {
          expect(moved.minimum_agreeing_people).toBe(draft.minimum_agreeing_people);
        }
        for (const id of SPECIES) {
          const hers = draft.sensitive_species.includes(id);
          const changed = hers !== old.sensitive_species.includes(id);
          expect(moved.sensitive_species.includes(id)).toBe(
            changed ? hers : next.sensitive_species.includes(id),
          );
        }
      }),
    );
  });

  it('counts two sets of parameters as the same in any order of their lists', () => {
    fc.assert(
      fc.property(parameters, (drawn) => {
        const turned = {
          ...drawn,
          sensitive_species: [...drawn.sensitive_species].reverse(),
          number_field_limits: [...drawn.number_field_limits].reverse(),
        };

        expect(sameParameters(drawn, turned)).toBe(true);
      }),
    );
  });
});

describe('the species groups in her hands (UC-37 main.1)', () => {
  const deer = { species_group: 'g1', name: 'Deer', rank: 'species', species: ['s1', 's2'] };
  const cats = { species_group: null, name: 'Cats', rank: 'genus', species: ['s3'] };
  const bats = { species_group: null, name: 'Bats', rank: 'genus', species: [] };
  const holding = (...groups: object[]): RuleParameters => ({
    ...PARAMETERS,
    accepted_ranks: groups as RuleParameters['accepted_ranks'],
  });

  it('carries each group that she forms, which has no identifier yet, onto the next version', () => {
    const moved = rebase(holding(deer), holding(deer, cats, bats), holding(deer));

    expect(moved.accepted_ranks).toEqual([deer, cats, bats]);
  });

  it('reads the species of a group in any order as the same', () => {
    const turned = { ...deer, species: ['s2', 's1'] };

    expect(sameParameters(holding(deer), holding(turned))).toBe(true);
    expect(sameParameters(holding(deer), holding({ ...deer, species: ['s1'] }))).toBe(false);
  });
});

describe('a percent (UC-37, rules)', () => {
  it('never shows more than the probability it stands for', () => {
    fc.assert(
      fc.property(fc.double({ min: 0, max: 1, noNaN: true }), (probability) => {
        const shown = Number(percentDown(probability).replace(' %', '').replace(',', '.'));

        expect(shown).toBeLessThanOrEqual(probability * 100 + 1e-4);
        expect(shown).toBeGreaterThan(probability * 100 - 0.0101);
      }),
    );
  });

  it.each([
    [0.98459, '98,45 %'],
    [0.9846, '98,46 %'],
    [0.97, '97,0 %'],
    [0.57, '57,0 %'],
  ])('writes %s as %s', (probability, text) => {
    expect(percentDown(probability)).toBe(text);
  });
});

describe('the categories that keep a species sensitive (D-696)', () => {
  it.each<[ThreatCategory | null, boolean]>([
    ['Extinct', true],
    ['Extinct in the Wild', true],
    ['Critically Endangered', true],
    ['Endangered', true],
    ['Vulnerable', true],
    ['Near Threatened', false],
    ['Data Deficient', false],
    ['Not Evaluated', false],
    [null, false],
  ])('adds a species that a list gives as %s: %s', (category, added) => {
    for (const lists of [
      { iucn: category, national: null },
      { iucn: null, national: category },
    ]) {
      const threat = { species: 's1', ...lists, sensitive: false };

      const next = withCategories({ ...PARAMETERS, sensitive_species: [] }, threat);

      expect(next.sensitive_species.includes('s1')).toBe(added);
      expect(listedSpecies(next).has('s1')).toBe(added);
    }
  });
});

describe('what a version holds beside what she sends (RuleSettings.of)', () => {
  const tapir = PARAMETERS.threat_categories[0]?.species ?? '';

  it('reads two entries that differ only in the mark as the same', () => {
    const unmarked = {
      ...PARAMETERS,
      threat_categories: PARAMETERS.threat_categories.map((each) => ({
        ...each,
        sensitive: each.species !== tapir,
      })),
    };

    expect(sameParameters(unmarked, PARAMETERS)).toBe(true);
  });

  it('reads the entry of a species marked by hand as no change of categories', () => {
    const marked = {
      ...PARAMETERS,
      threat_categories: [
        ...PARAMETERS.threat_categories,
        { species: 's9', iucn: null, national: null, sensitive: true },
      ],
    };

    expect(changesOf(PARAMETERS, marked)).toEqual([]);
  });

  it('lists a changed restricted field', () => {
    const agreements = [{ field: 'f1', agreeing_answers: 2 }];

    expect(
      changesOf(PARAMETERS, { ...PARAMETERS, restricted_field_agreements: agreements }),
    ).toEqual([{ kind: 'agreements', field: 'f1' }]);
  });
});

describe('the points of a probability (D-691)', () => {
  it.each([
    [0.8, '1,39'],
    [0, undefined],
    [1, undefined],
  ])('gives %s the points %s', (probability, points) => {
    expect(pointsOf(probability)).toBe(points);
  });
});
