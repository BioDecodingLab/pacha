/** The words of another's lock and what she may ask beside it (UC-06 main.1, E3). */

import { describe, expect, it } from 'vitest';

import type { components } from '../../../shared/api/schema.ts';
import type { SurveyPlaces } from './calls.ts';
import { freeDeployments, levelWords, lockedSentence, lockOver } from './locks.ts';
import type { PartitionScope } from './partition-view.ts';
import { fewWords } from './texts.ts';

const PLACES: SurveyPlaces = {
  stations: [
    { station: 's3', code: 'RIV03' },
    { station: 's4', code: 'RIV04' },
    { station: 's5', code: 'RIV05' },
  ],
  deployments: [
    { deployment: 'd3', station: 's3', code: 'RIV03-D1' },
    { deployment: 'd4a', station: 's4', code: 'RIV04-D1' },
    { deployment: 'd4b', station: 's4', code: 'RIV04-D2' },
  ],
};

const scope = (changes: Partial<PartitionScope>): PartitionScope => ({
  kind: 'Annotation',
  level: 'Stations',
  survey: 'survey',
  stations: [],
  deployments: [],
  prioritised_set: null,
  batches: [],
  ...changes,
});

const lock = (shared: PartitionScope): components['schemas']['LockConflict'] => ({
  holder: 'holder',
  since: '2026-11-02T15:00:00Z',
  asked_fields: [],
  asked_for: shared,
  shared_levels: [shared],
});

const onD4a = lock(scope({ level: 'Deployments', deployments: ['d4a'] }));

describe('the words of a level', () => {
  it.each([
    [scope({ level: 'Survey' }), 'la campaña'],
    [scope({ level: 'PrioritisedSet' }), 'el conjunto priorizado'],
    [scope({ stations: ['s3'] }), 'la estación RIV03'],
    [scope({ stations: ['s3', 's4'] }), 'las estaciones RIV03 y RIV04'],
    [scope({ stations: ['s3', 's4', 's5'] }), 'las estaciones RIV03, RIV04 y RIV05'],
    [scope({ level: 'Deployments', deployments: ['d4a'] }), 'el despliegue RIV04-D1'],
    [
      scope({ level: 'Deployments', deployments: ['d4a', 'd4b'] }),
      'los despliegues RIV04-D1 y RIV04-D2',
    ],
  ])('names %j', (level, words) => {
    expect(levelWords([level], PLACES)).toBe(words);
  });
});

describe('what a lock covers', () => {
  it.each([
    ['its station', { station: 's4' }, true],
    ['its deployment', { station: 's4', deployment: 'd4a' }, true],
    ['another deployment of the station', { station: 's4', deployment: 'd4b' }, false],
    ['another station', { station: 's3' }, false],
  ])('a lock on one deployment covers %s: %s', (_, level, covered) => {
    expect(lockOver([onD4a], PLACES, level) !== undefined).toBe(covered);
  });

  it.each([
    ['a lock on the station', lock(scope({ stations: ['s4'] }))],
    ['a lock on the whole survey', lock(scope({ level: 'Survey' }))],
  ])('%s covers each of its deployments', (_, held) => {
    expect(lockOver([held], PLACES, { station: 's4', deployment: 'd4b' })).toBeDefined();
  });

  it.each([
    [scope({ stations: ['s4'] }), ['d4b']],
    [scope({ level: 'Survey' }), ['d3', 'd4b']],
    [scope({ level: 'Deployments', deployments: ['d4a'] }), undefined],
    [scope({ level: 'Deployments', deployments: ['d4a', 'd4b'] }), ['d4b']],
    [scope({ stations: ['s3'] }), undefined],
    [scope({ level: 'PrioritisedSet' }), undefined],
  ])('leaves free of %j the deployments %j', (hers, free) => {
    expect(freeDeployments(hers, [onD4a], PLACES)?.map((item) => item.deployment)).toEqual(free);
  });
});

describe('a list that may hold dozens', () => {
  it('names three, and counts the rest of four', () => {
    expect(fewWords(['a', 'b', 'c'])).toBe('a, b y c');
    expect(fewWords(['a', 'b', 'c', 'd'])).toBe('a, b y 2 más');
  });
});

describe('the line of a lock under the sentence (UC-06 E3.1)', () => {
  it('names what the other asked when it is wider than the levels both share', () => {
    const wider = {
      ...onD4a,
      asked_for: scope({ stations: ['s4'] }),
    };

    expect(lockedSentence(wider, PLACES, new Map([['holder', 'Nora']]))).toMatch(
      /^Nora reservó el despliegue RIV04-D1 desde las \d\d:\d\d y pidió la estación RIV04, con todos/,
    );
  });
});
