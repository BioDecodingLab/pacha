import { describe, expect, it } from 'vitest';

import { AGAIN, CANCELLED, MODELS_ONLY } from './texts.ts';

// One file or sequence and several take different Spanish words, which no screen test reaches
// for every count.
describe('the counts of a second import, a cancel and the models alone', () => {
  it.each([
    [
      AGAIN.counts(1, 2),
      '1 secuencia ganó o cambió fotos y 2 son nuevas. PACHA no une ninguna secuencia con otra.',
    ],
    [AGAIN.subtitle(2, 1), '2 archivos reemplazados y 1 añadido; ningún registro se duplicó.'],
    [AGAIN.modelsAgain(1), 'Los modelos vuelven a clasificar 1 secuencia'],
    [MODELS_ONLY.withoutText(2), '2 secuencias sin resultado del modelo.'],
    [
      MODELS_ONLY.nothing(1),
      '1 secuencia donde el detector no encontró nada. PACHA nunca la cuenta como vacía.',
    ],
  ])('writes «%s»', (written, expected) => {
    expect(written).toBe(expected);
  });

  it('writes the plural of the answered sequences and the singular of one', () => {
    expect(AGAIN.answered(3, 'sus autores')).toMatch(/^Las 3 que tienen respuestas pasan /);
    expect(AGAIN.answered(1, 'sus autores')).toMatch(/^La que tiene respuestas pasa /);
  });

  it('writes one removed file in the singular', () => {
    expect(CANCELLED.removed(1)).toContain('PACHA quitó el archivo copiado');
  });

  it.each([
    [['A'], 1, 'A clasifica 1 secuencia de la tarjeta'],
    [['A'], 702, 'A clasifica 702 secuencias de la tarjeta'],
    [['A', 'B'], 1, 'A y B clasifican 1 secuencia de la tarjeta'],
    [['A', 'B'], 702, 'A y B clasifican 702 secuencias de la tarjeta'],
  ])('agrees the verb of a run with its models %j over %i', (models, sequences, expected) => {
    expect(MODELS_ONLY.runningText(models, sequences)).toContain(expected);
  });

  it('agrees the verb of the method with its models', () => {
    expect(MODELS_ONLY.method(['A'])).toContain('las propuso A solo');
    expect(MODELS_ONLY.method(['A', 'B'])).toContain('las propusieron A y B solo');
  });

  it.each([
    [2, 0, '2 secuencias ganaron o cambiaron fotos. '],
    [0, 1, '1 secuencia es nueva. '],
    [0, 2, '2 secuencias son nuevas. '],
  ])('names no count of zero for %i changed and %i new sequences', (changed, made, expected) => {
    expect(AGAIN.counts(changed, made)).toBe(`${expected}PACHA no une ninguna secuencia con otra.`);
  });

  it('speaks of one author in the singular', () => {
    expect(AGAIN.authors(['Nadia'])).toBe('quien respondió (Nadia)');
    expect(AGAIN.authors(['Nadia', 'Greta'])).toBe('sus autores (Nadia y Greta)');
    expect(AGAIN.authorsUnknown(2)).toBe('sus autores');
  });

  it.each([
    [undefined, 'PACHA no pudo comprobar si quedan archivos nuevos de esta vez.'],
    [0, 'La tarjeta no conserva ningún archivo nuevo de esta importación.'],
    [1, 'La tarjeta conserva 1 archivo nuevo, registrado durante esta importación.'],
    [12, 'La tarjeta conserva 12 archivos nuevos, registrados durante esta importación.'],
  ])('says what a cancel kept of %s new files', (added, expected) => {
    expect(CANCELLED.keptRemoved(added)).toContain(
      `${expected} Los archivos de las importaciones anteriores se quedan`,
    );
  });
});
