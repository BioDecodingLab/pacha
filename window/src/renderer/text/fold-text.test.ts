import { describe, expect, it } from 'vitest';

import { foldText } from './fold-text.ts';

describe('foldText', () => {
  it('folds capitals and accents', () => {
    expect(foldText('ÁGUILA Mora')).toBe('aguila mora');
  });
});
