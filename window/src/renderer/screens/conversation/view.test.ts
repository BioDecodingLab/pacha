import { describe, expect, it } from 'vitest';

import { conversationHash, sequenceOfHash } from './address.ts';
import { message, SEQUENCE } from './fixtures.ts';
import {
  citedMedia,
  clockOf,
  durationOfClock,
  heldMedia,
  namedMedia,
  referenceName,
  secondsOfDuration,
  type Schemas,
  whenWritten,
} from './view.ts';

const medium = (kind: 'still' | 'clip', id: string): Schemas['MediaSummary'] => ({
  medium: id,
  kind,
  duration: kind === 'clip' ? 'PT15S' : null,
  taken_at: null,
  status: null,
});

describe('moments of a clip', () => {
  it.each([
    ['PT7S', 7],
    ['PT1M5S', 65],
    ['PT1H2.9S', 3602],
    ['P1DT1S', 86_401],
    ['siete', 0],
  ])('reads %s as %i seconds', (duration, seconds) => {
    expect(secondsOfDuration(duration)).toBe(seconds);
  });

  it('writes and reads the clock of a clip', () => {
    expect(clockOf(65)).toBe('1:05');
    expect(durationOfClock(' 1:05 ')).toBe('PT65S');
  });

  it.each(['', '7', '0:7', '0:60', 'a:00'])('reads no moment from %j', (text) => {
    expect(durationOfClock(text)).toBeUndefined();
  });
});

describe('the names of media', () => {
  const media = namedMedia([medium('still', 'a'), medium('clip', 'b'), medium('still', 'c')]);

  it('numbers photos among photos and leaves a lone clip without a number', () => {
    expect(media.map((each) => each.name)).toEqual(['foto 1', 'video', 'foto 2']);
    expect(namedMedia([medium('clip', 'a'), medium('clip', 'b')])[1]?.name).toBe('video 2');
  });

  it('names a reference with its moment', () => {
    expect(referenceName({ medium: 'b', instant: 'PT7S' }, media)).toBe('video en 0:07');
    expect(referenceName({ medium: 'z', instant: null }, media)).toBe('un medio');
  });

  it('says which media the sequence holds, with the range of the cited clip (UC-45 E4)', () => {
    const second = { ...medium('clip', 'd'), duration: 'PT30S' };
    const two = namedMedia([medium('still', 'a'), medium('clip', 'b'), second]);

    expect(heldMedia(two, 'd')).toBe(
      'La secuencia tiene 1 foto, un video de 15 segundos y un video de 30 segundos. El momento debe estar entre 0:00 y 0:30.',
    );
    expect(heldMedia(media, 'a')).toBe('La secuencia tiene 2 fotos y un video de 15 segundos.');
    // A sequence of clips alone names no photo.
    expect(heldMedia(namedMedia([medium('clip', 'b')]), 'x')).toBe(
      'La secuencia tiene un video de 15 segundos.',
    );
  });

  it('names each cited medium once, a clip by any moment of it', () => {
    const cites = (cited: string, instant: string | null) =>
      message({ reference: { medium: cited, instant } });
    const messages = [cites('a', null), cites('b', null), cites('b', 'PT7S'), cites('a', null)];

    expect(citedMedia([...messages, message({})]).map((each) => each.name)).toEqual([
      'medio citado 1',
      'video citado 2',
    ]);
    expect(citedMedia([cites('b', 'PT7S'), cites('b', null)])).toMatchObject([
      { name: 'video citado', clip: true },
    ]);
  });
});

describe('how long ago a message was written', () => {
  const now = new Date(2026, 2, 16, 15, 0, 0);
  const at = (day: number, hour: number, minute = 0): string =>
    new Date(2026, 2, day, hour, minute, 0).toISOString();

  it.each([
    [at(16, 15), 'ahora'],
    [at(16, 14, 59), 'hace 1 min'],
    [at(16, 14, 55), 'hace 5 min'],
    [at(16, 14), 'hace 1 h'],
    [at(16, 13), 'hoy'],
    [at(16, 9), 'hoy'],
    [at(15, 23), 'ayer'],
    [at(14, 10), 'hace 2 días'],
    [at(10, 15), 'hace 6 días'],
    [at(9, 15), '9 mar 2026'],
    // The clock of the computer that signed the message may run ahead of this one.
    [at(17, 8), 'ahora'],
  ])('says %s as %s', (writtenAt, words) => {
    expect(whenWritten(writtenAt, now)).toBe(words);
  });

  it('counts calendar days, so last night is «ayer» in the morning', () => {
    expect(whenWritten(at(15, 23), new Date(2026, 2, 16, 9, 0, 0))).toBe('ayer');
  });
});

describe('the address of a conversation', () => {
  it('names the sequence that the screen opens', () => {
    expect(sequenceOfHash(conversationHash(SEQUENCE))).toBe(SEQUENCE);
    expect(sequenceOfHash('#/conversaciones')).toBeUndefined();
    expect(sequenceOfHash('#/conversaciones/7')).toBeUndefined();
  });
});
