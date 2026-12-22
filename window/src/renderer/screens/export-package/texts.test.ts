/**
 * Unit tests of the wording helpers of the export screen.
 */

import { describe, expect, it } from 'vitest';

import {
  countText,
  holdsLine,
  LeftOutPlace,
  leftOutLine,
  PROBLEM_TEXTS,
  READY_TEXTS,
} from './texts.ts';

describe('countText', () => {
  it.each([
    [0, '0'],
    [12, '12'],
    [999, '999'],
    [1307, '1 307'],
    [4812, '4 812'],
    [1282000, '1 282 000'],
  ])('writes %d as «%s»', (count, text) => {
    expect(countText(count)).toBe(text);
  });
});

describe('holdsLine', () => {
  it('writes the four counts as frame 959:174266 does', () => {
    expect(
      holdsLine({ deployments: 6, media: 4812, observations: 1307, individuals: 12 }, 'Files'),
    ).toBe(
      '6 despliegues, 4 812 fotos y videos, 1 307 observaciones y 12 individuos identificados',
    );
  });

  it('writes a count of one in the singular', () => {
    expect(holdsLine({ deployments: 1, media: 1, observations: 1, individuals: 1 }, 'Files')).toBe(
      '1 despliegue, 1 foto o video, 1 observación y 1 individuo identificado',
    );
  });

  it('writes one reference in the singular', () => {
    expect(
      holdsLine({ deployments: 1, media: 1, observations: 1, individuals: 1 }, 'ReferencesOnly'),
    ).toContain(' 1 referencia de foto o video,');
  });
});

const ROUNDED = 'a 0,1 grado (unos 11 km), con la incertidumbre anotada';

// Each row gives a reason, a count, the line of the dialog (frame 959:174266) and the line of the
// result (frame 58:5621).
describe('leftOutLine', () => {
  it.each([
    [
      'MediaShowingPeople',
      96,
      'Los archivos de las 96 fotos con personas',
      '96 fotos con personas',
    ],
    ['MediaShowingPeople', 1, 'El archivo de la foto con personas', '1 foto con personas'],
    [
      'ExactCoordinates',
      6,
      `Las coordenadas exactas: cada estación sale ${ROUNDED}`,
      `Las coordenadas exactas: las 6 estaciones salen ${ROUNDED}`,
    ],
    [
      'ExactCoordinates',
      1,
      `Las coordenadas exactas: la estación sale ${ROUNDED}`,
      `Las coordenadas exactas: la estación sale ${ROUNDED}`,
    ],
    [
      'FieldBelowEvidenceLevel',
      318,
      'Los campos por debajo del nivel elegido, en 318 secuencias',
      '318 secuencias con campos por debajo del nivel',
    ],
    [
      'FieldBelowEvidenceLevel',
      1,
      'Los campos por debajo del nivel elegido, en 1 secuencia',
      '1 secuencia con campos por debajo del nivel',
    ],
    ['RestrictedField', 1, 'Un campo marcado restringido'],
    ['RestrictedField', 3, '3 campos marcados restringidos'],
    ['MediumInPapeleraOrErased', 1, '1 foto o video en la «Papelera» o marcado «borrado»'],
    ['MediumInPapeleraOrErased', 2, '2 fotos y videos en la «Papelera» o marcados «borrado»'],
    ['UnclassifiedSequence', 1, '1 secuencia que sale sin clasificar'],
    ['UnclassifiedSequence', 40, '40 secuencias que salen sin clasificar'],
    ['NoPersonAnswer', 1, 'El archivo de 1 foto que ninguna persona respondió'],
    ['NoPersonAnswer', 2, 'Los archivos de 2 fotos que ninguna persona respondió'],
    [
      'PersonOrVehicleInAnswerOrProposal',
      1,
      'El archivo de 1 foto o video con una persona o un vehículo en una respuesta o una propuesta',
    ],
    [
      'PersonOrVehicleInAnswerOrProposal',
      2,
      'Los archivos de 2 fotos y videos con una persona o un vehículo en una respuesta o una propuesta',
    ],
    ['ProtectedStation', 1, 'El archivo de 1 foto de una estación protegida'],
    ['ProtectedStation', 2, 'Los archivos de 2 fotos de estaciones protegidas'],
    ['ClipSound', 1, 'El sonido de 1 clip'],
    ['ClipSound', 2, 'El sonido de 2 clips'],
  ] as const)(
    'writes %s counted %d as its frame words it',
    (reason, count, dialog, result: string = dialog) => {
      expect(leftOutLine(reason, count, LeftOutPlace.Dialog)).toBe(dialog);
      expect(leftOutLine(reason, count, LeftOutPlace.Result)).toBe(result);
    },
  );
});

describe('the rows of the result', () => {
  it.each([
    ['Final fields', '1 especie, al rango en que llegó a Final: Puma concolor'],
    [
      'models only',
      '1 especie, según los modelos, en las categorías que su evaluación automatizó: Puma concolor',
    ],
  ] as const)('words one species at «%s» in the singular', (level, line) => {
    expect(READY_TEXTS.speciesValue(level, ['Puma concolor'])).toBe(line);
  });

  it('says that no species goes in, as for a package of blanks', () => {
    expect(READY_TEXTS.speciesValue('Final fields', [])).toBe('Ninguna va en el paquete.');
  });

  it('speaks of one package or of several when PACHA could not read the names', () => {
    expect(READY_TEXTS.unread(1)).toBe(
      'El paquete se escribió, pero PACHA no pudo leer su nombre en la carpeta de destino.',
    );
    expect(READY_TEXTS.unread(2)).toBe(
      'Los paquetes se escribieron, pero PACHA no pudo leer sus nombres en la carpeta de destino.',
    );
  });

  it('counts several tags in the plural', () => {
    expect(READY_TEXTS.tagsValue(2)).toBe(
      '2 campos de las observaciones, porque Camtrap DP no tiene columna para ellos',
    );
  });
});

describe('PROBLEM_TEXTS', () => {
  it('names each kind of problem of the core in its own words', () => {
    expect(PROBLEM_TEXTS.kinds).toEqual({
      ValidationError: 'No pasó la validación de Camtrap DP',
      MetadataIncomplete: 'Faltan metadatos',
      LicenceNotAccepted: 'Licencia no aceptada',
      DestinationLacksRoom: 'El destino no tiene espacio',
      ExportStopped: 'La exportación se detuvo',
      CloudStoreUnreachable: 'No hay conexión con la nube',
      ExactCoordinateFound: 'Hay una coordenada exacta',
    });
  });
});
