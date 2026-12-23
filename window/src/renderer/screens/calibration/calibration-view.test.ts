import { describe, expect, it } from 'vitest';

import {
  changedRows,
  dayText,
  figure,
  instantOf,
  percent,
  standingOf,
  timeOfDay,
  weightText,
} from './calibration-view.ts';
import { COMPUTED_AT, OTHER, PREVIEW, PREVIOUS, previewId } from './fixtures.ts';
import { TEXTS } from './texts.ts';

describe('what became of an accepted calibration', () => {
  const ours = PREVIEW.calibration;
  const version = PREVIEW.rule_version;

  it.each([
    ['counts', ours, version, 'saved'],
    ['counts although the rule changed afterwards', ours, version + 1, 'saved'],
    ['waits while the replaced one still counts', PREVIOUS, version, 'waiting'],
    ['lost to a third one', OTHER, version, 'otherCounted'],
    ['lost to a third one and a newer rule', OTHER, version + 1, 'otherCounted'],
    ['lost to a newer rule', PREVIOUS, version + 1, 'ruleChanged'],
  ])('%s', (_case, counted, ruleVersion, standing) => {
    expect(standingOf(PREVIEW, counted, ruleVersion)).toBe(standing);
  });

  it('waits for the first calibration while none counts', () => {
    expect(standingOf({ ...PREVIEW, replaces: null }, null, version)).toBe('waiting');
  });
});

describe('the instant of a preview', () => {
  it('reads the milliseconds that a UUID version 7 starts with', () => {
    expect(instantOf(previewId(COMPUTED_AT))).toBe(COMPUTED_AT);
  });

  it('is none for another version', () => {
    expect(instantOf('6f1d2c3b-4a59-4e68-9d7a-000000000001')).toBeNull();
  });
});

describe('how figures and times are written', () => {
  it.each([
    [0.9, '0,90'],
    [0.8333, '0,83'],
    [0.99, '0,99'],
    [0.995, '0,995'],
  ])('writes the reliability %s as %s', (value, text) => {
    expect(figure(value)).toBe(text);
  });

  it.each([
    [0.968, '96,8\u00a0%'],
    [0.7, '70\u00a0%'],
  ])('writes the share %s as %s', (value, text) => {
    expect(percent(value)).toBe(text);
  });

  it.each([
    [5.46, '5,5'],
    [9.94, '9,9'],
    [10.4, '10'],
  ])('writes the weight %s as %s', (value, text) => {
    expect(weightText(value)).toBe(text);
  });

  it('writes the day and the time of this computer', () => {
    const local = new Date(2026, 9, 1, 6, 5).toISOString();

    expect([dayText(local), timeOfDay(local)]).toEqual(['1 oct', '06:05']);
  });
});

describe('the words of a count', () => {
  it.each([
    [
      1,
      'llegó 1 campo confirmado por expertos, 1 campo Final cambió y llegó 1 respuesta más.',
      '1 vez',
    ],
    [
      2,
      'llegaron 2 campos confirmados por expertos, 2 campos Final cambiaron y llegaron ' +
        '2 respuestas más.',
      '2 veces',
    ],
  ])('agree with %s', (count, arrivals, times) => {
    const since = TEXTS.dialog.since('las 10:43', count, count, count);

    expect(since.replaceAll('\u00a0', ' ')).toBe(`Desde las 10:43 ${arrivals}`);
    expect(TEXTS.change.earlier(count).replaceAll('\u00a0', ' ')).toBe(
      ` · cambió de estado ${times} antes`,
    );
  });
});

describe('the values that the dialog lists', () => {
  const row = {
    person: 'person',
    target: 'target',
    record: 0.9,
    easy: 0.9,
    hard: 0.7,
    atBound: false,
  };

  it('leaves out a figure that reads the same before and after', () => {
    const same = { ...row, inUse: 0.901, reliability: 0.904 };
    const moved = { ...row, inUse: 0.9, reliability: 0.91 };

    expect(changedRows([same, moved])).toEqual([moved]);
  });
});
