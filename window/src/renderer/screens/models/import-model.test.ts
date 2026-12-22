/**
 * Tests of the rules of the import of an external model: the lines of the mapping, what the dialog
 * still lacks, and the declaration that leaves the window (UC-28 main step 1, V2 and V3).
 */

import { describe, expect, it } from 'vitest';

import {
  DATASET_VERSIONS,
  FIELDS,
  JOB_VALUES,
  PROPOSALS,
  PUBLIC_MODELS,
  STATIONS,
  VALUES,
  VERSION_IDS,
} from './import-fixtures.ts';
import {
  declarationOf,
  detectorsOf,
  EMPTY_DRAFT,
  type ImportDraft,
  ImportSource,
  mappingLines,
  Missing,
  missingItems,
  modelLabel,
  modelToImport,
  modelToRead,
  proposalsKey,
  provenanceOf,
  publicKey,
  valueLabel,
  warningsOf,
} from './import-model.ts';
import { RANK_LABELS } from './import-texts.ts';
import { IDS, MODELS } from './fixtures.ts';

const MEGA = PUBLIC_MODELS[0];
if (MEGA === undefined) {
  throw new Error('The fixtures hold no public model.');
}

// A public detector chosen, licence typed, and the field taken: nothing is missing.
const COMPLETE: ImportDraft = {
  ...EMPTY_DRAFT,
  publicChoice: MEGA,
  licence: 'MIT',
  job: FIELDS.observationType,
};

const FILE: ImportDraft = {
  ...EMPTY_DRAFT,
  source: ImportSource.File,
  file: ' D:\\modelos\\lab.onnx ',
  fileRead: 'D:\\modelos\\lab.onnx',
  name: 'Lab',
  version: '1.2',
  size: 'único',
  provenance: 'Laboratorio de prueba',
  licence: 'CC BY-NC 4.0',
  job: FIELDS.species,
};

const CATEGORIES = { proposed: PROPOSALS, unmatched: [] };
const KEPT = mappingLines(CATEGORIES, {}, JOB_VALUES);

describe('mappingLines', () => {
  it('keeps each proposal whose value the field offers', () => {
    expect(KEPT).toEqual([
      { category: 'animal', value: VALUES.animal },
      { category: 'person', value: VALUES.person },
      { category: 'vehicle', value: VALUES.vehicle },
    ]);
  });

  it('lets her choice win over the proposal', () => {
    const lines = mappingLines(CATEGORIES, { person: VALUES.noSpecies }, JOB_VALUES);

    expect(lines[1]).toEqual({ category: 'person', value: VALUES.noSpecies });
  });

  it('leaves a line with no value when the proposal names a retired value', () => {
    const retired = [{ model_category: 'ciervo', mapped_value: VALUES.retired }];
    const lines = mappingLines({ proposed: retired, unmatched: [] }, {}, JOB_VALUES);

    expect(lines).toEqual([{ category: 'ciervo', value: undefined }]);
  });

  it('leaves a line with no value while the field offers none', () => {
    expect(mappingLines(CATEGORIES, {}, []).every((line) => line.value === undefined)).toBe(true);
  });
});

describe('missingItems', () => {
  it('finds nothing missing in a complete public import', () => {
    expect(missingItems(COMPLETE, FIELDS.observationType, KEPT, [])).toEqual([]);
  });

  it('asks for a public model, a licence and a field first of all', () => {
    expect(missingItems(EMPTY_DRAFT, undefined, [], [])).toEqual([
      Missing.PublicModel,
      Missing.Provenance,
      Missing.Licence,
      Missing.Job,
      Missing.Categories,
    ]);
  });

  it('counts a licence of spaces as no licence', () => {
    expect(missingItems({ ...COMPLETE, licence: '   ' }, FIELDS.observationType, KEPT, [])).toEqual(
      [Missing.Licence],
    );
  });

  it('takes the public source as the provenance until she types another', () => {
    expect(provenanceOf(COMPLETE)).toBe('Microsoft AI for Good');
    expect(provenanceOf({ ...COMPLETE, provenance: 'Otra' })).toBe('Otra');
    expect(
      missingItems({ ...COMPLETE, provenance: '  ' }, FIELDS.observationType, KEPT, []),
    ).toEqual([Missing.Provenance]);
    expect(provenanceOf({ ...COMPLETE, provenance: '' })).toBe('');
  });

  it('gives a file no provenance of a public model that she chose before', () => {
    const afterPublic: ImportDraft = { ...FILE, provenance: undefined, publicChoice: MEGA };

    expect(provenanceOf(afterPublic)).toBe('');
    expect(missingItems(afterPublic, FIELDS.species, KEPT, [])).toEqual([Missing.Provenance]);
    expect(declarationOf(afterPublic, FIELDS.species, KEPT, [])).toBe(undefined);
  });

  it('finds nothing missing in a complete file', () => {
    expect(missingItems(FILE, FIELDS.species, KEPT, [])).toEqual([]);
  });

  it('asks a file for its names, and for a read of the path that she typed last', () => {
    const lacking = {
      ...FILE,
      file: 'D:\\modelos\\otro.onnx',
      name: ' ',
      version: ' ',
      size: '  ',
    };

    expect(missingItems(lacking, FIELDS.species, KEPT, [])).toEqual([
      Missing.FileRead,
      Missing.Name,
      Missing.Version,
      Missing.Size,
    ]);
    expect(missingItems({ ...FILE, file: ' ' }, FIELDS.species, KEPT, [])).toContain(Missing.File);
  });

  it('asks a classifier for its detector, and a detector for none', () => {
    const classifier = { ...COMPLETE, kind: 'Classifier' as const };

    expect(missingItems(classifier, FIELDS.species, KEPT, [])).toEqual([Missing.Detector]);
    expect(
      missingItems({ ...classifier, detector: IDS.detectorV6 }, FIELDS.species, KEPT, []),
    ).toEqual([]);
  });

  it('tells a model with no proposal from a line with no value', () => {
    expect(missingItems(COMPLETE, FIELDS.observationType, [], [])).toEqual([Missing.Categories]);
    expect(
      missingItems(
        COMPLETE,
        FIELDS.observationType,
        [...KEPT, { category: 'ciervo', value: undefined }],
        [],
      ),
    ).toEqual([Missing.Mapping]);
  });

  it('asks «Sí» for a dataset version that the listing holds', () => {
    const learned = { ...COMPLETE, training: 'LearnedFromOrganisationPhotos' as const };

    expect(missingItems(learned, FIELDS.observationType, KEPT, DATASET_VERSIONS)).toEqual([
      Missing.DatasetVersion,
    ]);
    expect(
      missingItems(
        { ...learned, datasetVersion: 'sin-listar' },
        FIELDS.observationType,
        KEPT,
        DATASET_VERSIONS,
      ),
    ).toEqual([Missing.DatasetVersion]);
    expect(
      missingItems(
        { ...learned, datasetVersion: VERSION_IDS.valle2025 },
        FIELDS.observationType,
        KEPT,
        DATASET_VERSIONS,
      ),
    ).toEqual([]);
  });
});

describe('declarationOf', () => {
  it('gives the declaration of a public detector with «No» chosen, and no warning accepted', () => {
    expect(declarationOf(COMPLETE, FIELDS.observationType, KEPT, [])).toEqual({
      model_to_import: MEGA,
      provenance: 'Microsoft AI for Good',
      licence: 'MIT',
      job: FIELDS.observationType,
      model_kind: 'Detector',
      detector: null,
      mapping: [
        { model_category: 'animal', mapped_value: VALUES.animal },
        { model_category: 'person', mapped_value: VALUES.person },
        { model_category: 'vehicle', mapped_value: VALUES.vehicle },
      ],
      declared_training: { training_answer: 'DidNotLearn', dataset_version: null, stations: [] },
      accepted_warnings: [],
    });
  });

  it('gives a file as the typed path and names, with no public source (D-920)', () => {
    const declaration = declarationOf(FILE, FIELDS.species, KEPT, []);

    expect(declaration?.model_to_import).toEqual({
      public_source: null,
      weights_file: 'D:\\modelos\\lab.onnx',
      model_name: 'Lab',
      model_version: '1.2',
      model_size: 'único',
    });
    expect(declaration?.provenance).toBe('Laboratorio de prueba');
  });

  it('trims the path, the names, the provenance and the licence, so a padded name finds the model that exists (UC-28 E2)', () => {
    const padded: ImportDraft = {
      ...FILE,
      file: '  D:\\modelos\\lab.onnx  ',
      name: '  Lab  ',
      version: '  1.2  ',
      size: '  único  ',
      provenance: '  Laboratorio de prueba  ',
      licence: '  CC BY-NC 4.0  ',
    };
    const file = {
      public_source: null,
      weights_file: 'D:\\modelos\\lab.onnx',
      model_name: 'Lab',
      model_version: '1.2',
      model_size: 'único',
    };

    const declaration = declarationOf(padded, FIELDS.species, KEPT, []);

    expect(declaration?.model_to_import).toEqual(file);
    expect(declaration?.provenance).toBe('Laboratorio de prueba');
    expect(declaration?.licence).toBe('CC BY-NC 4.0');
    expect(modelToRead(padded)).toEqual(file);
  });

  it('names the detector of a classifier and only of a classifier', () => {
    const detector = IDS.detectorV6;
    const classifier = declarationOf(
      { ...COMPLETE, kind: 'Classifier', detector },
      FIELDS.species,
      KEPT,
      [],
    );
    const stale = declarationOf({ ...COMPLETE, detector }, FIELDS.species, KEPT, []);

    expect(classifier?.model_kind).toBe('Classifier');
    expect(classifier?.detector).toBe(detector);
    expect(stale?.detector).toBeNull();
  });

  it('names the version and no station when she learned from it (UC-28 V3.1)', () => {
    // The listing types its stations `str`, and the declaration takes station identifiers, so the
    // version lists training stations and the declaration still names none.
    const learned: ImportDraft = {
      ...COMPLETE,
      training: 'LearnedFromOrganisationPhotos',
      datasetVersion: VERSION_IDS.valle2025,
    };

    expect(
      DATASET_VERSIONS.find((version) => version.version === VERSION_IDS.valle2025)?.stations,
    ).toContainEqual({ station: STATIONS.taughtOne, locality: null, part: 'Taught' });
    expect(
      declarationOf(learned, FIELDS.observationType, KEPT, DATASET_VERSIONS)?.declared_training,
    ).toEqual({
      training_answer: 'LearnedFromOrganisationPhotos',
      dataset_version: VERSION_IDS.valle2025,
      stations: [],
    });
  });

  it('keeps no version when the answer is not «Sí», whatever she chose before', () => {
    const abandoned: ImportDraft = {
      ...COMPLETE,
      training: 'NobodyKnows',
      datasetVersion: VERSION_IDS.valle2025,
    };

    expect(
      declarationOf(abandoned, FIELDS.observationType, KEPT, DATASET_VERSIONS)?.declared_training,
    ).toEqual({ training_answer: 'NobodyKnows', dataset_version: null, stations: [] });
  });

  it('gives no declaration while something is missing', () => {
    expect(declarationOf({ ...COMPLETE, licence: '' }, FIELDS.observationType, KEPT, [])).toBe(
      undefined,
    );
    expect(declarationOf(COMPLETE, undefined, KEPT, [])).toBe(undefined);
    expect(declarationOf(EMPTY_DRAFT, FIELDS.observationType, KEPT, [])).toBe(undefined);
  });
});

describe('the model that the dialog names', () => {
  it('reads a file only from the path that the core was asked to read', () => {
    expect(modelToRead(FILE)?.weights_file).toBe('D:\\modelos\\lab.onnx');
    expect(modelToRead({ ...FILE, fileRead: undefined })).toBe(undefined);
    expect(modelToRead(COMPLETE)).toBe(MEGA);
    expect(modelToImport({ ...FILE, file: '  ' })).toBe(undefined);
  });

  it('names the proposals by the model and the field, and by no typed name of a file', () => {
    const renamed = { ...FILE, name: 'Otro nombre' };

    expect(proposalsKey(FILE, FIELDS.species)).toBe(proposalsKey(renamed, FIELDS.species));
    expect(proposalsKey(FILE, FIELDS.species)).not.toBe(proposalsKey(FILE, FIELDS.observationType));
    expect(proposalsKey(COMPLETE, FIELDS.species)).toContain(publicKey(MEGA));
    expect(proposalsKey(EMPTY_DRAFT, FIELDS.species)).toBe(undefined);
    expect(proposalsKey(COMPLETE, undefined)).toBe(undefined);
  });
});

describe('what the dialog writes about a model and a value', () => {
  it('writes the size after the version, since each size is a model of its own (D-818)', () => {
    expect(modelLabel('MegaDetector', 'v6', 'compacto')).toBe('MegaDetector v6 · compacto');
    expect(modelLabel('SpeciesNet', 'v4', null)).toBe('SpeciesNet v4');
    expect(modelLabel('SpeciesNet', 'v4', '')).toBe('SpeciesNet v4');
  });

  it('writes a species as text with its common name, scientific name and rank', () => {
    const tapir = JOB_VALUES.find((candidate) => candidate.value === VALUES.tapir);

    expect(tapir === undefined ? '' : valueLabel(tapir, RANK_LABELS)).toBe(
      'Danta de montaña · Tapirus pinchaque · especie',
    );
    const animal = JOB_VALUES.find((candidate) => candidate.value === VALUES.animal);

    expect(animal === undefined ? '' : valueLabel(animal, RANK_LABELS)).toBe('animal');
    if (tapir === undefined) {
      throw new Error('The fixtures hold no species.');
    }
    expect(valueLabel({ ...tapir, rank: null }, RANK_LABELS)).toBe('Danta de montaña');
    expect(valueLabel({ ...tapir, scientific_name: null }, RANK_LABELS)).toBe('Danta de montaña');
  });

  it('tells two public rows apart that differ only in their size (D-818)', () => {
    expect(publicKey({ ...MEGA, model_size: 'grande' })).not.toBe(publicKey(MEGA));
  });

  it('lists the detectors of the organisation, which a classifier may read', () => {
    expect(detectorsOf(MODELS).map((model) => model.model_name)).toEqual(['MegaDetector']);
  });
});

describe('warningsOf (UC-28 E4)', () => {
  // The core gives a slowdown of 1 when the computer has the hardware (P5 of the import).
  it.each([
    [1, false],
    [1.01, true],
  ])('takes a slowdown of %s as hardware that is lacking: %s', (slowdown, lacking) => {
    const need = { hardware: 'Processor', slowdown } as const;

    expect(warningsOf([], need)).toEqual(lacking ? { restrictions: [], lacking: need } : undefined);
  });
});
