/**
 * Unit tests of what the screen says about a model that PACHA keeps (UC-28 E9 and E10): each
 * use in one order, and where the weights may go.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { ACT_IDS, ACT_MODELS, actRow, use } from './act-fixtures.ts';
import { DELETION_TEXTS, keptText, refusedText } from './act-texts.ts';
import type { ModelRow } from './model-view.ts';

const LARGE = actRow({
  model: ACT_IDS.detectorLarge,
  name: 'MegaDetector',
  version: 'v6',
  size: 'large',
  kind: 'Detector',
});

const rejected: ModelRow = { ...LARGE, state: 'Rejected' };
const superseded: ModelRow = { ...LARGE, state: 'Superseded' };

const WEIGHTS = 'Los pesos de MegaDetector v6 large';

// The year of the present decides whether a day names its year.
beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(new Date('2026-12-01T12:00:00'));
});
afterEach(() => {
  vi.useRealTimers();
});

describe('why a model is kept (UC-28 E9)', () => {
  it('says every use once, in one order, and that the model stays', () => {
    const uses = [
      use('BaseOfConfiguredRun'),
      use('Run'),
      use('Evaluation'),
      use('Evaluation'),
      use('Acceptance'),
    ];

    expect(keptText(uses, LARGE, ACT_MODELS)).toBe(
      'Se aceptó, se evaluó, se usó en una ejecución y es la base de un entrenamiento configurado el 3 de octubre. PACHA conserva el modelo.',
    );
  });

  it.each([
    [
      ['2026-10-03T10:01:00', '2026-11-05T08:00:00'],
      'entrenamientos configurados el 3 de octubre y el 5 de noviembre',
    ],
    [['2026-10-03T10:01:00', '2026-10-03T18:00:00'], 'entrenamientos configurados el 3 de octubre'],
    [['2025-10-03T10:01:00'], 'un entrenamiento configurado el 3 de octubre de 2025'],
  ])('names the runs configured at %j by their days', (days, runs) => {
    const uses = days.map((since) => use('BaseOfConfiguredRun', { since }));

    expect(keptText(uses, LARGE, ACT_MODELS)).toContain(`Es la base de ${runs}.`);
  });

  it('names the current classifier by its kind', () => {
    const classifier = actRow({ model: ACT_IDS.speciesV4, name: 'SpeciesNet', version: 'v4' });

    expect(keptText([use('CurrentModelOfJob')], classifier, ACT_MODELS)).toContain(
      'Es el clasificador actual.',
    );
  });

  it('names the classifiers that read the detector, and one it does not list', () => {
    const uses = [
      use('DetectorOfClassifier', { otherModel: ACT_IDS.speciesV4 }),
      use('DetectorOfClassifier', { otherModel: 'gone' }),
    ];

    expect(keptText(uses, LARGE, ACT_MODELS)).toContain(
      'SpeciesNet v4 lee sus cajas y otro clasificador lee sus cajas. PACHA conserva los modelos.',
    );
  });

  it('keeps a model whose use it cannot name', () => {
    expect(keptText([], LARGE, ACT_MODELS)).toContain('PACHA lo usa. PACHA conserva el modelo.');
  });

  it('says when the weights of a registered model may go', () => {
    expect(keptText([use('Evaluation')], LARGE, ACT_MODELS)).toBe(
      `Se evaluó. PACHA conserva el modelo. ${WEIGHTS} se pueden borrar cuando quede «Rechazado» o «Reemplazado».`,
    );
  });

  it.each([rejected, superseded])('lets the weights of a $state model go', (model) => {
    expect(keptText([use('Acceptance')], model, ACT_MODELS)).toBe(
      `Se aceptó. PACHA conserva el modelo. ${WEIGHTS} se pueden borrar.`,
    );
  });

  it.each(['Evaluation', 'Run'] as const)(
    'lets the weights of a model with a %s go only once its runs end',
    (kind) => {
      expect(keptText([use(kind)], rejected, ACT_MODELS)).toContain(
        `${WEIGHTS} se pueden borrar si ninguna ejecución ni evaluación sin terminar los necesita.`,
      );
    },
  );

  it.each([
    ['an accepted classifier', use('DetectorOfClassifier', { otherModel: ACT_IDS.speciesV4 })],
    ['the current classifier', use('DetectorOfClassifier', { otherModel: ACT_IDS.trained })],
    ['a classifier it does not list', use('DetectorOfClassifier', { otherModel: 'gone' })],
    ['a configured training run', use('BaseOfConfiguredRun')],
  ])('promises no removal of the weights while %s keeps them', (_holder, held) => {
    expect(keptText([held], superseded, ACT_MODELS)).not.toContain('pesos');
  });

  it('lets the weights of a detector go when only a registered classifier reads it', () => {
    const uses = [use('DetectorOfClassifier', { otherModel: ACT_IDS.labValle })];

    expect(keptText(uses, rejected, ACT_MODELS)).toBe(
      `Lab-Valle 1.2 lee sus cajas. PACHA conserva los dos modelos. ${WEIGHTS} se pueden borrar.`,
    );
  });

  it('says that retired weights are gone', () => {
    const retired = { ...rejected, weights_retired: true };

    expect(keptText([use('Evaluation')], retired, ACT_MODELS)).toMatch(
      /Los pesos de MegaDetector v6 large ya están retirados\.$/u,
    );
  });
});

describe('why the cloud store refused the deletion (UC-28 E10)', () => {
  it('says what the model did meanwhile, and the classifier that reads it', () => {
    const uses = [
      use('Evaluation'),
      use('DetectorOfClassifier', { otherModel: ACT_IDS.speciesV4 }),
    ];

    expect(refusedText(uses, LARGE, ACT_MODELS)).toBe(
      'MegaDetector v6 large se evaluó. SpeciesNet v4 lee las cajas de MegaDetector v6 large. Su registro y sus pesos se quedan en todas las computadoras.',
    );
  });

  it('names no model when only a classifier reads it', () => {
    const uses = [use('DetectorOfClassifier', { otherModel: ACT_IDS.speciesV4 })];

    expect(refusedText(uses, LARGE, ACT_MODELS)).toBe(
      'SpeciesNet v4 lee las cajas de MegaDetector v6 large. Su registro y sus pesos se quedan en todas las computadoras.',
    );
  });
});

describe('the size of the removed weights (UC-28 V1.2)', () => {
  it('is written as Spanish writes numbers', () => {
    const removal = {
      model_name: 'MegaDetector',
      model_version: 'v6',
      model_size: 'large',
      weights_size: 1234.56,
    };

    expect(DELETION_TEXTS.removed(removal)).toContain('sus 1234,6 MB de pesos');
  });
});
