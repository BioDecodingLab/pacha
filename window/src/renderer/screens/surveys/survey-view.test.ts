import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import { CallOutcome } from '../../api/local-api.ts';
import { failureText } from './loading.ts';
import {
  isoDay,
  needsTrapNightsWarning,
  periodsDiffer,
  readKeyed,
  suggestedMembers,
  sumNights,
  SurveyStatus,
  surveyStatus,
} from './survey-view.ts';
import {
  FAILURE_TEXTS,
  formatCount,
  formatDay,
  formatMomentDay,
  formatPeriod,
  TEXTS,
  undoBlockerText,
  undoChangeText,
} from './texts.ts';

const PERIOD = { start: '2026-07-01', end: '2026-09-30' };

describe('surveyStatus', () => {
  it.each([
    ['2026-06-30', SurveyStatus.Upcoming],
    ['2026-07-01', SurveyStatus.Running],
    ['2026-09-30', SurveyStatus.Running],
    ['2026-10-01', SurveyStatus.Ended],
  ])('places %s against a period of July to September as %s', (today, expected) => {
    expect(surveyStatus(PERIOD, today)).toBe(expected);
  });

  it('agrees with the calendar for any day and period', () => {
    const day = fc.date({
      min: new Date(2000, 0, 1),
      max: new Date(2040, 0, 1),
      noInvalidDate: true,
    });
    fc.assert(
      fc.property(day, day, day, (first, second, today) => {
        const [start, end] = first <= second ? [first, second] : [second, first];
        const status = surveyStatus({ start: isoDay(start), end: isoDay(end) }, isoDay(today));
        const day0 = isoDay(today);
        if (day0 < isoDay(start)) {
          expect(status).toBe(SurveyStatus.Upcoming);
        } else if (day0 > isoDay(end)) {
          expect(status).toBe(SurveyStatus.Ended);
        } else {
          expect(status).toBe(SurveyStatus.Running);
        }
      }),
    );
  });
});

describe('needsTrapNightsWarning', () => {
  it.each([
    [{ before: 0, after: 828 }, false],
    [{ before: 2163, after: 2163 }, false],
    [{ before: 2163, after: 2171 }, true],
    [{ before: 2055, after: 2043 }, true],
  ])('warns for %o: %s', (change, expected) => {
    expect(needsTrapNightsWarning(change)).toBe(expected);
  });

  it('never warns a survey that counts no trap-nights yet', () => {
    fc.assert(
      fc.property(fc.nat(), (after) => {
        expect(needsTrapNightsWarning({ before: 0, after })).toBe(false);
      }),
    );
  });
});

describe('readKeyed', () => {
  it('splits at the first colon only, so a value keeps its own colons', () => {
    expect(readKeyed('name_returns:Piloto: 2024')).toEqual({
      key: 'name_returns',
      value: 'Piloto: 2024',
    });
    expect(readKeyed('deleted_again')).toEqual({ key: 'deleted_again', value: undefined });
  });

  it('gives back the text it split', () => {
    fc.assert(
      fc.property(fc.string(), (text) => {
        const { key, value } = readKeyed(text);
        expect(value === undefined ? key : `${key}:${value}`).toBe(text);
      }),
    );
  });
});

describe('the sums and periods', () => {
  it('adds the nights of the deployments, zero for none', () => {
    expect(sumNights([])).toBe(0);
    expect(sumNights([{ nights_counted: 92 }, { nights_counted: 8 }])).toBe(100);
  });

  it('tells two periods apart by either end', () => {
    expect(periodsDiffer(PERIOD, { ...PERIOD })).toBe(false);
    expect(periodsDiffer(PERIOD, { ...PERIOD, end: '2026-12-20' })).toBe(true);
    expect(periodsDiffer(PERIOD, { ...PERIOD, start: '2026-06-01' })).toBe(true);
  });
});

describe('the Spanish formats', () => {
  it('writes numbers with an unbreakable space between thousands', () => {
    expect(formatCount(828)).toBe('828');
    expect(formatCount(2055)).toBe('2\u00a0055');
    expect(formatCount(1234567)).toBe('1\u00a0234\u00a0567');
  });

  it('keeps every digit of any number in order', () => {
    fc.assert(
      fc.property(fc.nat(), (value) => {
        expect(formatCount(value).replaceAll('\u00a0', '')).toBe(String(value));
      }),
    );
  });

  it('writes days and periods as the Figma does', () => {
    expect(formatDay('2025-03-03')).toBe('3 mar 2025');
    expect(formatDay('2026-09-30')).toBe('30 sep 2026');
    expect(formatPeriod(PERIOD)).toBe('1 jul 2026 – 30 sep 2026');
    expect(formatMomentDay('2026-10-03T12:00:00Z')).toBe('3 oct 2026');
  });

  it('chooses the singular for one deployment and one survey', () => {
    expect(TEXTS.deploymentsCount(1)).toBe('1 despliegue');
    expect(TEXTS.surveysCount(1)).toBe('1 campaña');
    expect(TEXTS.addAll(1)).toBe('Añadir el despliegue');
    expect(TEXTS.added(1, 'Época seca 2026')).toBe('1 despliegue cuenta ahora en Época seca 2026.');
    expect(TEXTS.overlappingLead(1)).toMatch(/^1 despliegue se cruza/);
    expect(TEXTS.overlappingRest(92)).toMatch(/ 92 noches-cámara/);
    expect(TEXTS.notYetIn(1, 'X')).toMatch(/aún no está en X/);
  });

  it('words a generalised area with its precision, and an exact one without', () => {
    expect(TEXTS.area(0, 'De 1, 2 a 3, 4')).toMatch(/lugares exactos/);
    expect(TEXTS.area(11, 'De 1, 2 a 3, 4')).toMatch(/a unos 11 km/);
  });
});

describe('the words of the undo', () => {
  it('words each change and each blocker of the core', () => {
    expect(undoChangeText('deleted_again', 'PIL24')).toBe('PIL24 saldrá otra vez de las listas.');
    expect(undoChangeText('name_returns:Piloto 2024', 'PIL24')).toMatch(/Piloto 2024/);
    expect(undoChangeText('deployments_stop_counting:3', 'PIL24')).toMatch(/Sus 3 despliegues/);
    expect(undoChangeText('trap_nights_stop_counting:251', 'PIL24')).toMatch(/251 noches/);
    expect(undoChangeText('something_new', 'PIL24')).toBe('something_new');
    expect(undoBlockerText('survey_changed')).toMatch(/cambió la campaña/);
    expect(undoBlockerText('deployment_added:RIV20-2002')).toMatch(
      /añadió el despliegue RIV20-2002/,
    );
    expect(undoBlockerText('deployment_removed:RIV20-2002')).toMatch(/quitó el despliegue/);
    expect(undoBlockerText('deployments_changed')).toMatch(/cambió los despliegues/);
    expect(undoBlockerText('exported')).toBe('No se puede deshacer: exported.');
  });
});

describe('failureText', () => {
  it.each([
    [403, FAILURE_TEXTS.role],
    [404, FAILURE_TEXTS.unknown],
    [422, FAILURE_TEXTS.fault],
    [500, FAILURE_TEXTS.fault],
    [501, FAILURE_TEXTS.notBuilt],
    [503, FAILURE_TEXTS.unavailable],
  ])('words a refusal of status %i', (status, expected) => {
    expect(failureText({ outcome: CallOutcome.Refused, refusal: { status } })).toBe(expected);
  });

  it('words a missing core and a call that the window did not send', () => {
    expect(failureText({ outcome: CallOutcome.CoreUnavailable })).toBe(FAILURE_TEXTS.noCore);
    expect(failureText({ outcome: CallOutcome.NotSent })).toBe(FAILURE_TEXTS.notSent);
  });
});

describe('suggestedMembers', () => {
  const members = [
    { person: 'c', full_name: 'Norberto Quiroga' },
    { person: 'a', full_name: 'Raúl Peñaranda' },
    { person: 'b', full_name: 'Nora Salcedo' },
    { person: 'd', full_name: '' },
  ];
  const names = (typed: string, added: readonly (string | null)[] = []): readonly string[] =>
    suggestedMembers(members, typed, added).map((found) => found.full_name);

  it('offers, in alphabetical order, the members whose full name holds what she typed', () => {
    expect(names('nor')).toEqual(['Nora Salcedo', 'Norberto Quiroga']);
    expect(names('ALCE')).toEqual(['Nora Salcedo']);
  });

  it('orders the names as Spanish does, an accented initial beside its letter', () => {
    const others = [
      { person: 'e', full_name: 'Zoe Bravo' },
      { person: 'f', full_name: 'Álvaro Bravo' },
    ];

    const found = suggestedMembers(others, 'bravo', []).map((member) => member.full_name);

    expect(found).toEqual(['Álvaro Bravo', 'Zoe Bravo']);
  });

  it('ignores accents and the spaces around what she typed', () => {
    expect(names('  raul pena ')).toEqual(['Raúl Peñaranda']);
    expect(names('Raúl')).toEqual(['Raúl Peñaranda']);
  });

  it('offers nobody while the field holds no letter', () => {
    expect(names('')).toEqual([]);
    expect(names('   ')).toEqual([]);
  });

  it('leaves out a member who is already a contributor', () => {
    expect(names('nor', ['b', null])).toEqual(['Norberto Quiroga']);
  });
});
