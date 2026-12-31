/**
 * The language of the page, which its address names, and the locale that writes its dates and
 * numbers (D-466).
 *
 * The page keeps one language until it loads again, because its texts are constants that each
 * module reads once, when it loads. Only this file reads the address, so no other file can
 * decide the language in a way of its own (ADR-0046).
 */

import type { components } from '../shared/api/schema.ts';

/** A language of PACHA, by the name that `change_language` gives it. */
export type Language = components['schemas']['InterfaceLanguage'];

/** A locale of the Spanish screens. Spain and Ecuador write some dates and numbers differently. */
export type SpanishLocale = 'es' | 'es-EC' | 'es-ES';

/** A locale of the page: the Spanish one that a call names, or the one of every English page. */
export type PageLocale = SpanishLocale | 'en-GB';

// Without a page, as in a test that runs in Node, nobody chose a language, so the texts stay
// in Spanish. Any other value of the address gives Spanish too, the language of every text.
function languageOfAddress(): Language {
  if (typeof document === 'undefined') {
    return 'Spanish';
  }
  const named = new URLSearchParams(document.location.search).get('language');
  return named === 'en' ? 'English' : 'Spanish';
}

/** The language in which the page shows its texts until it loads again. */
export const PAGE_LANGUAGE: Language = languageOfAddress();

/**
 * Chooses the locale that writes a date, a number, a list or an order of names on this page.
 *
 * An English page writes with the British locale, which puts the day before the month and
 * counts 24 hours, as the Spanish screens do. A person who changes the language therefore never
 * reads 4/5 as another day (ADR-0046).
 *
 * @param spanish - The locale that the call uses on a Spanish page.
 * @returns That locale on a Spanish page, and `en-GB` on an English one.
 */
export function pageLocale(spanish: SpanishLocale): PageLocale {
  return PAGE_LANGUAGE === 'English' ? 'en-GB' : spanish;
}

// A screen reader chooses its voice by the language that the page declares (criterion 3.1.1 of
// WCAG 2.2, which D-1106 sets at level AA), and index.html declares Spanish.
if (typeof document !== 'undefined') {
  document.documentElement.lang = PAGE_LANGUAGE === 'English' ? 'en' : 'es';
}
