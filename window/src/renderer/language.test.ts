/** The language that the page's address names, which `language.ts` reads when it loads. */

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

beforeEach(() => {
  vi.resetModules();
});

afterEach(() => {
  window.history.replaceState(null, '', '/');
  document.documentElement.removeAttribute('lang');
});

// Loads the file as a page with this address does.
function openPage(search: string): Promise<typeof import('./language.ts')> {
  window.history.replaceState(null, '', `/${search}`);
  return import('./language.ts');
}

describe('language.ts', () => {
  it.each([
    ['', 'Spanish', 'es'],
    ['?language=es', 'Spanish', 'es'],
    ['?language=fr', 'Spanish', 'es'],
    ['?language=English', 'Spanish', 'es'],
    ['?language=en', 'English', 'en'],
    ['?id=home&language=en', 'English', 'en'],
  ])('reads the address «%s» as %s and tells the page', async (search, language, tag) => {
    const { PAGE_LANGUAGE } = await openPage(search);

    expect(PAGE_LANGUAGE).toBe(language);
    expect(document.documentElement.lang).toBe(tag);
  });

  it.each(['es', 'es-EC', 'es-ES'] as const)(
    'keeps the locale %s on a Spanish page and gives en-GB on an English one',
    async (locale) => {
      const spanish = await openPage('');
      vi.resetModules();
      const english = await openPage('?language=en');

      expect(spanish.pageLocale(locale)).toBe(locale);
      expect(english.pageLocale(locale)).toBe('en-GB');
    },
  );
});
