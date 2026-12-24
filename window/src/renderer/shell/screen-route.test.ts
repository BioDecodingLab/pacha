import { act, renderHook } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';

import { screenId } from './navigation.ts';
import { hashOf, screenIdOfHash, useScreenAddress } from './screen-route.ts';

afterEach(() => {
  window.location.hash = '';
});

describe('screenIdOfHash', () => {
  it('reads the screen of an address such as #/lotes', () => {
    expect(screenIdOfHash('#/lotes')).toBe('lotes');
    expect(screenIdOfHash(hashOf(screenId('campanas-y-despliegues')))).toBe(
      'campanas-y-despliegues',
    );
  });

  it('reads the screen of an address that names one record', () => {
    expect(screenIdOfHash('#/conversaciones/11111111-2222-3333-4444-555555555555')).toBe(
      'conversaciones',
    );
  });

  it.each([
    '',
    '#',
    '#/',
    '#lotes',
    '#/Lotes',
    '#/lotes/7',
    '#/lotes/11111111-2222-3333-4444-555555555555/x',
    // The whole segment must be the identifier.
    '#/lotes/x11111111-2222-3333-4444-555555555555',
    '#/lotes/11111111-2222-3333-4444-555555555555x',
    '#/campañas',
  ])('reads no screen from %j', (hash) => {
    expect(screenIdOfHash(hash)).toBeUndefined();
  });
});

describe('useScreenAddress', () => {
  it('follows the address as it changes, and opens a screen by changing it', async () => {
    window.location.hash = '#/lotes';
    const { result } = renderHook(() => useScreenAddress());
    expect(result.current[0]).toBe('lotes');

    await act(async () => {
      result.current[1](screenId('personas'));
      await new Promise((settled) => {
        window.addEventListener('hashchange', settled, { once: true });
      });
    });

    expect(window.location.hash).toBe('#/personas');
    expect(result.current[0]).toBe('personas');
  });
});
