/**
 * Tests of the sentences that the import writes: what the dialog lacks, the notice of a model
 * registered already, and the rows of the registered model (UC-28 step 2 and E2).
 */

import { describe, expect, it } from 'vitest';

import { ImportRefusal, Missing } from './import-model.ts';
import {
  alreadyText,
  categoriesText,
  downloadText,
  hardwareText,
  invalidText,
  licenceText,
  missingText,
  photosText,
  REFUSAL_TEXTS,
  shortDay,
  thresholdText,
  trainingText,
} from './import-texts.ts';

describe('missingText', () => {
  it('names one thing, two things and many things in order', () => {
    expect(missingText([Missing.Licence])).toBe('Falta completar: la licencia.');
    expect(missingText([Missing.Name, Missing.Licence])).toBe(
      'Falta completar: el nombre y la licencia.',
    );
    expect(missingText([Missing.Name, Missing.Version, Missing.Mapping])).toBe(
      'Falta completar: el nombre, la versión y el valor de cada categoría.',
    );
  });
});

describe('the notice of a model registered already', () => {
  it('writes the day with three letters of the month, as frame 237:60482 does', () => {
    expect(shortDay('2026-09-28')).toBe('28 sep');
    expect(shortDay('2026-01-05')).toBe('5 ene');
    expect(shortDay('2026-12-31')).toBe('31 dic');
    expect(shortDay('hoy')).toBe('hoy');
    expect(shortDay('2026-13-01')).toBe('2026-13-01');
  });

  it('names the day and the state, and says that another size is a model of its own (D-818)', () => {
    expect(alreadyText('SpeciesNet v4', { day: '2026-09-28', state: 'Aceptado' })).toBe(
      'SpeciesNet v4 ya está registrado desde el 28 sep y está Aceptado: no se importa nada. Otro tamaño de un modelo es un modelo aparte.',
    );
  });

  it('leaves out the day and the state when the core did not give them', () => {
    expect(alreadyText('SpeciesNet v4', undefined)).toBe(
      'SpeciesNet v4 ya está registrado: no se importa nada. Otro tamaño de un modelo es un modelo aparte.',
    );
  });
});

describe('the rows of the registered model', () => {
  it('writes each category with the value that the core keeps, and a dash for an unknown value', () => {
    const names = new Map([['v1', 'animal']]);

    expect(
      categoriesText(
        [
          { model_category: 'animal', mapped_value: 'v1' },
          { model_category: 'person', mapped_value: 'v2' },
        ],
        names,
      ),
    ).toBe('animal → animal · person → —');
  });

  it('writes the three answers about the organisation’s photos', () => {
    const base = { dataset_version: null, stations: [] };

    expect(photosText({ ...base, training_answer: 'DidNotLearn' }, undefined)).toBe(
      'No aprendió de las fotos de la organización.',
    );
    expect(photosText({ ...base, training_answer: 'NobodyKnows' }, undefined)).toBe(
      'No se sabe si aprendió de las fotos de la organización.',
    );
  });

  it('writes the version and the part that it learned from (UC-28 V3)', () => {
    const learned = { training_answer: 'LearnedFromOrganisationPhotos' } as const;

    expect(photosText({ ...learned, dataset_version: 'v', stations: ['s'] }, 'valle-2025-v2')).toBe(
      'Aprendió de las fotos de la organización: valle-2025-v2, estaciones de entrenamiento.',
    );
    expect(photosText({ ...learned, dataset_version: 'v', stations: [] }, undefined)).toBe(
      'Aprendió de las fotos de la organización: una versión del conjunto, todas las estaciones.',
    );
  });

  it('says why no training starts from a detector and from a classifier without architecture', () => {
    expect(trainingText(true, 'Classifier')).toBe('Un entrenamiento puede partir de él.');
    expect(trainingText(false, 'Detector')).toBe(
      'Ningún entrenamiento parte de él: PACHA no entrena detectores en la versión 1.',
    );
    expect(trainingText(false, 'Classifier')).toBe(
      'Ningún entrenamiento parte de él: PACHA no trae su arquitectura.',
    );
  });

  it('writes the threshold with a decimal comma, and says that an expert types a missing one', () => {
    expect(thresholdText(0.2)).toBe(
      '0,2, el valor por defecto. Lo cambia una experta cuando elige el modelo actual.',
    );
    expect(thresholdText(null)).toBe('Ninguno por ahora. Lo escribe una experta.');
  });

  it('marks a model that works only on the organisation’s computers', () => {
    expect(licenceText('CC BY-NC 4.0', true)).toBe('CC BY-NC 4.0 · solo para uso local');
    expect(licenceText('MIT', false)).toBe('MIT');
  });
});

describe('hardwareText (UC-28 E4)', () => {
  it.each([
    ['Gpu', 2.9, 'una GPU, que esta computadora no tiene', '2,9'],
    ['Processor', 1.01, 'un procesador más rápido que el de esta computadora', '1,1'],
    ['Hpc', 12, 'una computadora de alto rendimiento (HPC)', '12'],
  ] as const)('names what the model needs: %s at %s', (hardware, slowdown, need, times) => {
    expect(hardwareText('Lab 1 · base', { hardware, slowdown })).toBe(
      `Lab 1 · base está pensado para ${need}. En esta computadora tardaría unas ${times} veces lo que tarda MegaDetector v6 compacto en 1 000 archivos.`,
    );
  });
});

describe('downloadText (UC-28 E7)', () => {
  it.each([
    ['DownloadFailed', 223_900_000, 'La descarga se detuvo en 223 MB de 225 MB.'],
    ['FileDamaged', 224_200_000, 'El archivo llegó dañado: llegaron 225 MB de 225 MB.'],
  ] as const)('never writes a part that arrived as the whole: %s', (fault, received, words) => {
    expect(downloadText({ download_fault: fault, received, expected: 224_200_000 })).toContain(
      words,
    );
  });
});

describe('invalidText (UC-28 E1)', () => {
  // The file may change between the refusal and the read of the list, which is the later word.
  it('follows the list when it says that the file is no model, whatever the refusal named', () => {
    const list = [{ reason: 'NotRunnableModel', model_category: null }] as const;

    expect(invalidText(list, 'Lab 1', ImportRefusal.Unmapped).title).toBe(
      REFUSAL_TEXTS.notRunnable,
    );
  });
});
