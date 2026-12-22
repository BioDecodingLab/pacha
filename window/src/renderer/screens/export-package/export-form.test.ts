/**
 * Unit tests of the rules of the export form: the request that the choices make, when the package
 * is locked and what the form still lacks.
 */

import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import {
  EVIDENCE_LEVELS,
  type ExportChoices,
  FIRST_CHOICES,
  FieldKey,
  locksThePackage,
  missingInput,
  requestOf,
  surveyId,
} from './export-form.ts';

const SURVEY = surveyId('11111111-2222-4333-8444-555555555501');

const COMPLETE: ExportChoices = {
  ...FIRST_CHOICES,
  surveys: [SURVEY],
  title: 'Cámaras del sendero norte, 2025',
  dataLicence: 'CC BY 4.0',
  mediaLicence: 'CC BY-NC 4.0',
  destination: '/exportes',
};

describe('requestOf', () => {
  it('makes an internal request of the scope, the level, the licences and the destination', () => {
    expect(requestOf({ ...COMPLETE, evidence: 'every human answer' })).toEqual({
      scope: { surveys: [SURVEY], deployments: [], period: null },
      evidence_level: 'every human answer',
      media_content: 'Files',
      people_files: false,
      exact_places: false,
      password: null,
      title: 'Cámaras del sendero norte, 2025',
      data_licence: 'CC BY 4.0',
      media_licence: 'CC BY-NC 4.0',
      destination: '/exportes',
      purpose: 'Internal',
      earlier_package: null,
      version: null,
    });
  });

  it('asks for references only when the files of the media stay out', () => {
    expect(requestOf({ ...COMPLETE, files: false }).media_content).toBe('ReferencesOnly');
  });

  it('sends the password when a switch asks for the lock', () => {
    expect(requestOf({ ...COMPLETE, exactPlaces: true, password: 'clave' }).password).toBe('clave');
    expect(requestOf({ ...COMPLETE, peopleFiles: true, password: 'clave' }).password).toBe('clave');
  });

  it('sends no password for a lock that she asked for and left without one', () => {
    expect(requestOf({ ...COMPLETE, exactPlaces: true, password: '' }).password).toBeNull();
  });

  it('never sends a password that she typed before she turned both switches off', () => {
    fc.assert(
      fc.property(fc.string({ minLength: 1 }), (typed) => {
        expect(requestOf({ ...COMPLETE, password: typed }).password).toBeNull();
      }),
    );
  });

  it('keeps each choice in the field that the core reads it from', () => {
    fc.assert(
      fc.property(
        fc.constantFrom(...EVIDENCE_LEVELS),
        fc.boolean(),
        fc.boolean(),
        fc.boolean(),
        (evidence, files, peopleFiles, exactPlaces) => {
          const request = requestOf({ ...COMPLETE, evidence, files, peopleFiles, exactPlaces });

          expect(request.evidence_level).toBe(evidence);
          expect(request.media_content).toBe(files ? 'Files' : 'ReferencesOnly');
          expect(request.people_files).toBe(peopleFiles);
          expect(request.exact_places).toBe(exactPlaces);
        },
      ),
    );
  });
});

describe('locksThePackage', () => {
  it.each([
    { peopleFiles: false, exactPlaces: false, locked: false },
    { peopleFiles: true, exactPlaces: false, locked: true },
    { peopleFiles: false, exactPlaces: true, locked: true },
    { peopleFiles: true, exactPlaces: true, locked: true },
  ])('is $locked for people files $peopleFiles and exact places $exactPlaces', (facts) => {
    expect(locksThePackage({ ...COMPLETE, ...facts })).toBe(facts.locked);
  });

  it('sends the destination without the spaces around it, so no path turns relative', () => {
    expect(requestOf({ ...COMPLETE, destination: ' /exportes ' }).destination).toBe('/exportes');
  });
});

describe('missingInput', () => {
  it('lists the scope and the destination of a form that nobody has touched', () => {
    expect(missingInput(FIRST_CHOICES)).toEqual([FieldKey.Scope, FieldKey.Destination]);
  });

  it('lists nothing for a complete form', () => {
    expect(missingInput(COMPLETE)).toEqual([]);
  });

  it('counts a destination of blanks as empty', () => {
    expect(missingInput({ ...COMPLETE, destination: '   ' })).toEqual([FieldKey.Destination]);
  });

  it('leaves the title and the licences to the core', () => {
    expect(missingInput({ ...COMPLETE, title: '', dataLicence: '', mediaLicence: '' })).toEqual([]);
  });
});
