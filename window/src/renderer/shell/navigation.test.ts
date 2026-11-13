import { describe, expect, it } from 'vitest';

import { NAVIGATION, screenId } from './navigation.ts';

describe('screenId', () => {
  it.each(['inicio', 'anotar', 'respuestas-a-mis-dudas', 'uc-14'])('accepts %s', (text) => {
    expect(screenId(text)).toBe(text);
  });

  it.each(['', 'Inicio', 'mis dudas', '-inicio', 'inicio-', 'anotación'])(
    'refuses %j, which is not lower-case letters, digits and single hyphens',
    (text) => {
      expect(() => screenId(text)).toThrow('is not a screen identifier');
    },
  );
});

describe('NAVIGATION', () => {
  it('holds no entry until a screen task adds one', () => {
    expect(NAVIGATION).toEqual([]);
  });
});
