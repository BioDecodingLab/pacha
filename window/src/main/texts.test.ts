import { describe, expect, it } from 'vitest';

import { MAIN_TEXTS } from './texts.ts';

// The letters and marks that Spanish writes and English does not.
const SPANISH_MARKS = /[áéíóúñ¿¡«»]/i;

// Every string of a language, so a text added to the type is checked too.
function textsOf(value: object | string): readonly string[] {
  return typeof value === 'string'
    ? [value]
    : Object.values(value as Readonly<Record<string, object | string>>).flatMap(textsOf);
}

describe('the texts of the main process', () => {
  it('writes every English text in English, never as its Spanish one', () => {
    const spanish = new Set(textsOf(MAIN_TEXTS.Spanish));

    const notEnglish = textsOf(MAIN_TEXTS.English).filter(
      (text) => SPANISH_MARKS.test(text) || spanish.has(text),
    );

    expect(notEnglish).toEqual([]);
  });

  // The person must find the item that the dialog names, in the language of the tray.
  it.each([
    ['Spanish', '«Salir de PACHA»'],
    ['English', '“Quit PACHA”'],
  ] as const)(
    'names the tray’s quit item in the dialog of the silent store, in %s',
    (language, named) => {
      const texts = MAIN_TEXTS[language];

      expect(named.slice(1, -1)).toBe(texts.quitPacha);
      expect(texts.storeSilent.detail).toContain(named);
    },
  );
});
