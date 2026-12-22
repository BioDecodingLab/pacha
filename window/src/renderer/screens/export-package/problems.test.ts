/**
 * Unit tests of how the export screen sorts the problems of the core: which stop a new request,
 * and which field or band holds each one (UC-11 E3 and E4).
 */

import { describe, expect, it } from 'vitest';

import { FIRST_CHOICES, FieldKey, surveyId } from './export-form.ts';
import {
  type ExportProblem,
  hasErrors,
  isBlocking,
  NO_ERRORS,
  sortProblems,
  stopsAtStepOne,
  whereOf,
} from './problems.ts';
import { PROBLEM_TEXTS } from './texts.ts';

function problem(
  kind: ExportProblem['kind'],
  field: string | null,
  message = 'the cause, in English',
): ExportProblem {
  return { kind, file: null, field, message };
}

const COMPLETE = {
  ...FIRST_CHOICES,
  surveys: [surveyId('11111111-2222-4333-8444-555555555501')],
  destination: '/exportes',
};

describe('isBlocking', () => {
  it.each([
    ['MetadataIncomplete', true],
    ['LicenceNotAccepted', true],
    ['ValidationError', false],
    ['DestinationLacksRoom', false],
    ['ExportStopped', false],
    ['CloudStoreUnreachable', false],
    ['ExactCoordinateFound', false],
  ] as const)('is %s for %s', (kind, blocking) => {
    expect(isBlocking(problem(kind, null))).toBe(blocking);
  });
});

describe('sortProblems', () => {
  it('keeps the words of the media licence for a licence that the core refuses there', () => {
    const { fields } = sortProblems([problem('LicenceNotAccepted', 'media licence')]);

    expect(fields[FieldKey.MediaLicence]).toBe(PROBLEM_TEXTS.fields[FieldKey.MediaLicence]);
  });

  it.each([
    ['title', FieldKey.Title],
    ['data licence', FieldKey.DataLicence],
    ['media licence', FieldKey.MediaLicence],
    ['password', FieldKey.Password],
    ['people files', FieldKey.PeopleFiles],
    ['sampling design', FieldKey.Design],
    ['contributors', FieldKey.Authors],
  ] as const)('puts a problem of «%s» under its field', (name, key) => {
    expect(sortProblems([problem('MetadataIncomplete', name)])).toEqual({
      fields: { [key]: PROBLEM_TEXTS.fields[key] },
      others: [],
    });
  });

  it('words a data licence that GBIF does not accept as that licence’s own error', () => {
    const { fields } = sortProblems([problem('LicenceNotAccepted', 'data licence')]);

    expect(fields).toEqual({ dataLicence: PROBLEM_TEXTS.licenceNotAccepted });
  });

  it('keeps the first problem of a field', () => {
    const { fields } = sortProblems([
      problem('LicenceNotAccepted', 'data licence'),
      problem('MetadataIncomplete', 'data licence'),
    ]);

    expect(fields.dataLicence).toBe(PROBLEM_TEXTS.licenceNotAccepted);
  });

  it('leaves a problem of a field that the form lacks in the band, with the core’s message', () => {
    const version = problem('MetadataIncomplete', 'version', 'the version is no number');
    const file = problem('ValidationError', null);

    expect(sortProblems([version, file])).toEqual({ fields: {}, others: [version, file] });
  });

  it.each(['ExactCoordinateFound', 'ValidationError'] as const)(
    'leaves a problem of kind %s in the band, though its field bears the name «title»',
    (kind) => {
      const found = problem(kind, 'title');

      expect(sortProblems([found])).toEqual({ fields: {}, others: [found] });
    },
  );
});

describe('stopsAtStepOne', () => {
  it('stops nothing when the form is complete and the core finds no problem of the metadata', () => {
    expect(stopsAtStepOne(COMPLETE, [])).toEqual(NO_ERRORS);
  });

  it('ignores what the last run met, so a retry after a full disk starts', () => {
    const lastRun = [
      problem('DestinationLacksRoom', null),
      problem('ValidationError', 'deployments.csv'),
      problem('ExportStopped', null),
    ];

    expect(stopsAtStepOne(COMPLETE, lastRun)).toEqual(NO_ERRORS);
  });

  it('adds the fields that the form lacks to the fields that the core names', () => {
    const { fields } = stopsAtStepOne(FIRST_CHOICES, [problem('MetadataIncomplete', 'title')]);

    expect(Object.keys(fields).toSorted()).toEqual(['destination', 'scope', 'title']);
  });

  it('keeps a blocking problem that names no field for the band', () => {
    const odd = problem('MetadataIncomplete', 'version', 'the version is no number');

    expect(stopsAtStepOne(COMPLETE, [odd, problem('ExportStopped', null)]).others).toEqual([odd]);
  });
});

describe('hasErrors', () => {
  it('is false for no error, and true for a field or a problem in the band', () => {
    expect(hasErrors(NO_ERRORS)).toBe(false);
    expect(hasErrors({ fields: { title: 'x' }, others: [] })).toBe(true);
    expect(hasErrors({ fields: {}, others: [problem('ExportStopped', null)] })).toBe(true);
  });
});

describe('whereOf', () => {
  it('names the file and the field, the file alone, the field alone, or neither', () => {
    const base = problem('ValidationError', null);

    expect(whereOf({ ...base, file: 'deployments.csv', field: 'deploymentID' })).toBe(
      'archivo deployments.csv, campo deploymentID',
    );
    expect(whereOf({ ...base, file: 'media.csv' })).toBe('archivo media.csv');
    expect(whereOf({ ...base, field: 'title' })).toBe('campo title');
    expect(whereOf(base)).toBe('');
  });
});
