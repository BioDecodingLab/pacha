import { describe, expect, it } from 'vitest';

import {
  blockedNotice,
  COUNT_ABOVE_TRACKS_RULE,
  errorsOf,
  listOfNames,
  MISSING_FIELD_RULE,
  missingFields,
  raisedLines,
  type RuleViolation,
  secondLookTexts,
  warningsOf,
} from './answer-checks.ts';
import { fieldName } from './answer-draft.ts';
import { FIELD_IDS, FIELDS, required, SPECIES_CHOICES, TRACKS } from './fixtures.ts';

const SPECIES = required(FIELDS[0]);
const TAPIR = required(SPECIES_CHOICES[0]);
const [ONE, TWO] = TRACKS.map((track) => track.track);

function missing(field: string, track: string | null = null): RuleViolation {
  return { rule: MISSING_FIELD_RULE, field, track, severity: 'Error' };
}

const COUNT_WARNING: RuleViolation = {
  rule: COUNT_ABOVE_TRACKS_RULE,
  field: FIELD_IDS.count,
  track: ONE ?? null,
  severity: 'Warning',
};

describe('what the core says of her answer (UC-02 E5, E8)', () => {
  it('splits the violations by severity', () => {
    const all = [missing(FIELD_IDS.sex), COUNT_WARNING];

    expect(errorsOf(all)).toEqual([missing(FIELD_IDS.sex)]);
    expect(warningsOf(all)).toEqual([COUNT_WARNING]);
  });

  it.each([
    [['A'], '«A»'],
    [['A', 'B'], '«A» y «B»'],
    [['A', 'B', 'C'], '«A», «B» y «C»'],
  ])('writes the names %j as %s', (names, text) => {
    expect(listOfNames(names)).toBe(text);
  });

  it('names a missing field once however many animals miss it, in the order of the batch', () => {
    const violations = [
      missing(FIELD_IDS.sex, TWO ?? null),
      missing(FIELD_IDS.behaviour, ONE ?? null),
      missing(FIELD_IDS.behaviour, TWO ?? null),
    ];

    expect(missingFields(violations, FIELDS).map(fieldName)).toEqual(['Qué hace', 'Sexo']);
  });

  it('names no field for a violation of another rule or of a field that the batch does not list', () => {
    const violations = [COUNT_WARNING, missing('0190f2a4-7c3e-7d1a-9b2c-3d4e5f6002ff')];

    expect(missingFields(violations, FIELDS)).toEqual([]);
  });
});

describe('the notice that blocks the save (frame 305:39864)', () => {
  it('follows the frame when the missing field is one that she can flag', () => {
    expect(blockedNotice([missing(FIELD_IDS.species)], FIELDS, [SPECIES])).toBe(
      'Falta responder «Especie». Elige un valor, «No se ve» o marca una duda: todavía no se guardó nada.',
    );
  });

  it('offers no flag for a field that she cannot flag', () => {
    expect(blockedNotice([missing(FIELD_IDS.behaviour)], FIELDS, [SPECIES])).toBe(
      'Falta responder «Qué hace». Elige un valor o «No se ve»: todavía no se guardó nada.',
    );
  });

  it('offers no flag when one of the missing fields cannot be flagged', () => {
    const errors = [missing(FIELD_IDS.species), missing(FIELD_IDS.sex)];

    expect(blockedNotice(errors, FIELDS, [SPECIES])).toBe(
      'Falta responder «Especie» y «Sexo». Elige un valor o «No se ve»: todavía no se guardó nada.',
    );
  });

  it('lists several missing fields', () => {
    const errors = [missing(FIELD_IDS.sex), missing(FIELD_IDS.behaviour)];

    expect(blockedNotice(errors, FIELDS, [])).toContain('Falta responder «Qué hace» y «Sexo».');
  });

  it('says «un campo», with no flag, when the violation names no field that the batch lists', () => {
    expect(blockedNotice([missing('unknown')], FIELDS, [SPECIES])).toBe(
      'Falta responder un campo. Elige un valor o «No se ve»: todavía no se guardó nada.',
    );
  });

  it('says that a rule it does not know is broken, without naming it', () => {
    const error: RuleViolation = {
      rule: 'individual without a species',
      field: null,
      track: ONE ?? null,
      severity: 'Error',
    };

    expect(blockedNotice([error], FIELDS, [SPECIES])).toBe(
      'Tu respuesta rompe una regla de PACHA: todavía no se guardó nada.',
    );
  });

  it('says both when a field is missing and another rule is broken', () => {
    const other: RuleViolation = {
      rule: 'another rule',
      field: null,
      track: null,
      severity: 'Error',
    };

    const text = blockedNotice([missing(FIELD_IDS.sex), other], FIELDS, []);

    expect(text).toContain('Falta responder «Sexo».');
    expect(text).toContain('Tu respuesta rompe una regla de PACHA');
  });
});

describe('the dialog that asks for a second look (frame 51:2537)', () => {
  const one = { species: 'Pava andina', count: 7, tracks: 3 };

  it('follows the frame for one raised count', () => {
    expect(secondLookTexts([one])).toEqual({
      title: 'Mira otra vez la cuenta',
      description:
        'Subiste la cuenta de Pava andina a 7, y hay 3 pistas. Si el grupo es más grande de lo que puedes marcar uno por uno, guarda otra vez y se queda 7. Si no, revisa la cuenta. Enter no guarda.',
      keep: 'Guardar con 7',
      review: 'Revisar la cuenta',
    });
  });

  it('writes «1 pista» for a single track', () => {
    expect(secondLookTexts([{ ...one, tracks: 1 }]).description).toContain('y hay 1 pista.');
  });

  it('says the same in the plural for several counts', () => {
    const texts = secondLookTexts([one, { species: 'Oso andino', count: 12, tracks: 2 }]);

    expect(texts.title).toBe('Mira otra vez las cuentas');
    expect(texts.description).toContain('Subiste la cuenta de Pava andina a 7, y hay 3 pistas.');
    expect(texts.description).toContain('Subiste la cuenta de Oso andino a 12, y hay 2 pistas.');
    expect(texts.keep).toBe('Guardar con esas cuentas');
    expect(texts.review).toBe('Revisar las cuentas');
  });

  it('asks for the same look without a count when a warning names none', () => {
    expect(secondLookTexts([])).toEqual({
      title: 'Mira otra vez tu respuesta',
      description:
        'Una regla de PACHA pide que mires otra vez tu respuesta. Si está bien, guárdala otra vez. Si no, corrígela. Enter no guarda.',
      keep: 'Guardar así',
      review: 'Revisar la respuesta',
    });
  });

  it('names each raised count after its species and leaves out one that the list lacks', () => {
    const lines = raisedLines(
      [
        { species: TAPIR.value, count: 7 },
        { species: 'unlisted', count: 5 },
      ],
      () => 3,
      SPECIES,
    );

    expect(lines).toEqual([{ species: 'Tapir de montaña', count: 7, tracks: 3 }]);
    expect(raisedLines([{ species: TAPIR.value, count: 7 }], () => 3, undefined)).toEqual([]);
  });
});
