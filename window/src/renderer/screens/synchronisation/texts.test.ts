import { describe, expect, it } from 'vitest';

import { atText, offlineForText, offlineText, takesText, volumeText, whenText } from './texts.ts';

describe('offlineText', () => {
  it('says nothing for less than a minute', () => {
    expect(offlineText(59)).toBeUndefined();
  });

  it.each([
    [60, '1 min'],
    [119, '1 min'],
    [3599, '59 min'],
    [3600, '1 h'],
    [5399, '1 h'],
    [86_399, '23 h'],
    [86_400, '1 d'],
    [129_599, '1 d'],
  ])('says %s s as «%s», cut down to its unit', (seconds, text) => {
    expect(offlineText(seconds)).toBe(text);
  });
});

describe('takesText', () => {
  it.each([
    [1, 'menos de un minuto'],
    [60, 'menos de un minuto'],
    [61, 'unos 2 minutos'],
    [150, 'unos 3 minutos'],
    [180, 'unos 3 minutos'],
  ])('says %s s as «%s», rounded up to the minute', (seconds, text) => {
    expect(takesText(seconds)).toBe(text);
  });
});

describe('volumeText', () => {
  it('writes the size with a decimal comma and the unit', () => {
    expect(volumeText(1.25, 'Gigabyte')).toBe('1,3 GB');
    expect(volumeText(800, 'Megabyte')).toBe('800 MB');
  });
});

describe('offlineForText', () => {
  it('puts «desde hace» before the short time', () => {
    expect(offlineForText('1 h')).toBe('desde hace 1 h');
  });
});

describe('atText', () => {
  it.each([
    ['a las 0:30', new Date(2026, 10, 16, 0, 30), false],
    ['a la 1:05', new Date(2026, 10, 16, 1, 5), false],
    ['a las 2:00', new Date(2026, 10, 16, 2, 0), false],
    ['a las 13:07', new Date(2026, 10, 16, 13, 7), false],
    ['a las 10:35:22', new Date(2026, 10, 16, 10, 35, 22), true],
  ])('says «%s», with «a la» only for the first hour', (text, moment, seconds) => {
    expect(atText(moment, seconds)).toBe(text);
  });
});

describe('whenText', () => {
  const NOW = new Date(2026, 10, 18, 0, 10);

  it.each([
    ['a las 0:05', 'today, even a moment before the present', new Date(2026, 10, 18, 0, 5)],
    ['ayer a las 23:50', 'yesterday, just before midnight', new Date(2026, 10, 17, 23, 50)],
    ['ayer a las 0:00', 'yesterday, at its first minute', new Date(2026, 10, 17, 0, 0)],
    ['el 16 de noviembre a las 8:12', 'the day before yesterday', new Date(2026, 10, 16, 8, 12)],
    ['el 3 de octubre a la 1:05', 'an earlier month', new Date(2026, 9, 3, 1, 5)],
    ['el 30 de diciembre de 2025 a las 18:05', 'an earlier year', new Date(2025, 11, 30, 18, 5)],
  ])('says «%s» for a moment of %s', (text, _day, moment) => {
    expect(whenText(moment, NOW)).toBe(text);
  });

  it('shows the seconds of a moment of an earlier day when asked', () => {
    expect(whenText(new Date(2026, 10, 17, 10, 35, 22), NOW, true)).toBe('ayer a las 10:35:22');
  });

  it("counts the days from the person's calendar, across the end of a month", () => {
    const firstOfMonth = new Date(2026, 11, 1, 9, 0);

    expect(whenText(new Date(2026, 10, 30, 23, 59), firstOfMonth)).toBe('ayer a las 23:59');
  });
});
