/**
 * Unit tests of what the dialog and the page «Paquete listo» say of a preview and of the packages
 * of a destination.
 */

import { describe, expect, it } from 'vitest';

import {
  type ExportedPackage,
  type ExportPreview,
  leftOutLines,
  marksText,
  packagesOfThisExport,
  reachesNothing,
  speciesOf,
} from './result-view.ts';
import { LeftOutPlace } from './texts.ts';

function preview(parts: Partial<ExportPreview> = {}): ExportPreview {
  return {
    evidence_level: 'Final fields',
    packages: [
      {
        design: 'systematicRandom',
        deployments: 6,
        media: 4812,
        observations: 1307,
        species: ['Tapirus pinchaque', 'Puma concolor'],
        individuals: 12,
      },
    ],
    left_out: [],
    observation_tags: [],
    package_marks: [],
    ...parts,
  };
}

function exported(name: string, design: ExportedPackage['design']): ExportedPackage {
  return {
    name,
    design,
    destination: '/exportes',
    validated_against: 'Camtrap DP 1.0.2',
    locked: false,
  };
}

describe('reachesNothing', () => {
  it('is true for a preview without a package, and false for one with a package', () => {
    expect(reachesNothing(preview({ packages: [] }))).toBe(true);
    expect(reachesNothing(preview())).toBe(false);
  });
});

describe('leftOutLines', () => {
  it('lists the reasons in the order of frame 959:174266, whatever order the core gave', () => {
    const lines = leftOutLines(
      preview({
        left_out: [
          { reason: 'MediumInPapeleraOrErased', count: 1200 },
          { reason: 'RestrictedField', count: 1 },
          { reason: 'FieldBelowEvidenceLevel', count: 318 },
          { reason: 'ExactCoordinates', count: 6 },
          { reason: 'MediaShowingPeople', count: 96 },
        ],
      }),
      'Files',
      LeftOutPlace.Dialog,
    );

    expect(lines).toEqual([
      'Los archivos de las 96 fotos con personas',
      'Las coordenadas exactas: cada estación sale a 0,1 grado (unos 11 km), con la incertidumbre anotada',
      'Los campos por debajo del nivel elegido, en 318 secuencias',
      'Un campo marcado restringido',
      '1\u00A0200 fotos y videos en la «Papelera» o marcados «borrado»',
    ]);
  });

  it('puts the line of the references first and keeps the other reasons after it', () => {
    const lines = leftOutLines(
      preview({ left_out: [{ reason: 'ExactCoordinates', count: 6 }] }),
      'ReferencesOnly',
      LeftOutPlace.Dialog,
    );

    expect(lines).toEqual([
      'Los archivos de las fotos y videos: van solo sus referencias',
      'Las coordenadas exactas: cada estación sale a 0,1 grado (unos 11 km), con la incertidumbre anotada',
    ]);
  });

  it('drops a reason that counted nothing', () => {
    const lines = leftOutLines(
      preview({ left_out: [{ reason: 'ClipSound', count: 0 }] }),
      'Files',
      LeftOutPlace.Dialog,
    );

    expect(lines).toEqual([]);
  });

  it('words a count of one in the singular', () => {
    const lines = leftOutLines(
      preview({
        left_out: [
          { reason: 'MediaShowingPeople', count: 1 },
          { reason: 'FieldBelowEvidenceLevel', count: 1 },
        ],
      }),
      'Files',
      LeftOutPlace.Dialog,
    );

    expect(lines).toEqual([
      'El archivo de la foto con personas',
      'Los campos por debajo del nivel elegido, en 1 secuencia',
    ]);
  });
});

describe('marksText', () => {
  it('names no mark for a package that needs no lock', () => {
    expect(marksText(preview())).toBeUndefined();
  });

  it('names the mark of people and the mark of exact places, people first', () => {
    const both = preview({ package_marks: ['InternalExactCoordinates', 'InternalPeople'] });

    expect(marksText(both)).toBe('interno: personas» y «interno: coordenadas exactas');
    expect(marksText(preview({ package_marks: ['InternalExactCoordinates'] }))).toBe(
      'interno: coordenadas exactas',
    );
  });
});

describe('speciesOf', () => {
  it('lists a species that two packages hold once, in the order given', () => {
    const [first] = preview().packages;
    if (first === undefined) {
      throw new Error('The fixture holds a package.');
    }
    const second = {
      ...first,
      design: 'targeted' as const,
      species: ['Puma concolor', 'Mazama rufina'],
    };

    expect(speciesOf(preview({ packages: [first, second] }))).toEqual([
      'Tapirus pinchaque',
      'Puma concolor',
      'Mazama rufina',
    ]);
  });
});

describe('packagesOfThisExport', () => {
  it('keeps the packages whose names are new since before the export', () => {
    const old = exported('earlier-aleatorio', 'systematicRandom');
    const fresh = exported('sendero-norte-sistematico', 'systematicRandom');

    expect(packagesOfThisExport([old], [old, fresh])).toEqual([fresh]);
  });
});
