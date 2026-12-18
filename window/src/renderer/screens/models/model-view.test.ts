/**
 * Unit tests of the rules of the models screen: the search, the two filters and the origin of a
 * model.
 */

import { describe, expect, it } from 'vitest';

import { IDS, MODELS } from './fixtures.ts';
import { filterModels, type ModelFilter, type ModelRow, originOf } from './model-view.ts';

const NO_FILTER: ModelFilter = { text: '', kinds: [], states: [] };

function modelOf(id: string): ModelRow {
  const model = MODELS.find((candidate) => candidate.model === id);
  if (model === undefined) {
    throw new Error(`No fixture has the identifier ${id}.`);
  }
  return model;
}

function namesOf(filter: Partial<ModelFilter>): string[] {
  return filterModels(MODELS, { ...NO_FILTER, ...filter }).map(
    (model) => `${model.model_name} ${model.model_version}`,
  );
}

describe('filterModels', () => {
  it('keeps every model, in the core’s order, when nothing is typed or ticked', () => {
    expect(namesOf({})).toEqual([
      'Selvanet v3',
      'SpeciesNet v4',
      'Cuencas v1',
      'MegaDetector v6',
      'Selvanet v2',
      'Selvanet v4b',
    ]);
  });

  it('finds a model by the words of its name and version, without capitals', () => {
    expect(namesOf({ text: 'selvanet V3' })).toEqual(['Selvanet v3']);
  });

  it('finds a model by the dataset version that trained it', () => {
    expect(namesOf({ text: 'selva-2024' })).toEqual(['Selvanet v2']);
  });

  it('finds a model by its public source and by its size', () => {
    expect(namesOf({ text: 'google' })).toEqual(['SpeciesNet v4']);
    expect(namesOf({ text: 'compacto' })).toEqual(['MegaDetector v6']);
  });

  it('finds a name whatever the accents of the name and of the typed text', () => {
    const accented = [{ ...modelOf(IDS.selvaV3), model_name: 'Águila' }];

    expect(filterModels(accented, { ...NO_FILTER, text: 'aguila' })).toHaveLength(1);
    expect(filterModels(accented, { ...NO_FILTER, text: 'ÁGUILA' })).toHaveLength(1);
  });

  it('ignores the blanks around the typed text', () => {
    expect(namesOf({ text: '  cuencas  ' })).toEqual(['Cuencas v1']);
  });

  it('keeps the models of the ticked kinds', () => {
    expect(namesOf({ kinds: ['Detector'] })).toEqual(['MegaDetector v6']);
  });

  it('keeps the models of any ticked state', () => {
    expect(namesOf({ states: ['Superseded', 'Rejected'] })).toEqual([
      'Selvanet v2',
      'Selvanet v4b',
    ]);
  });

  it('keeps only the models that pass the search and both filters together', () => {
    expect(namesOf({ text: 'selvanet', kinds: ['Classifier'], states: ['Current'] })).toEqual([
      'Selvanet v3',
    ]);
    expect(namesOf({ text: 'selvanet', kinds: ['Detector'] })).toEqual([]);
  });
});

describe('originOf', () => {
  it('says a model trained here with the name of its dataset version', () => {
    expect(originOf(modelOf(IDS.selvaV3))).toEqual({
      kind: 'trained here',
      datasetVersion: 'selva-2025-v2',
    });
  });

  it('says a model trained here whose dataset version is unknown', () => {
    expect(originOf(modelOf(IDS.selvaV4b))).toEqual({ kind: 'trained here', datasetVersion: null });
  });

  it('says a public model with its source', () => {
    expect(originOf(modelOf(IDS.speciesV4))).toEqual({ kind: 'public', source: 'Google' });
  });

  it('says a model of a file when no run made it and no source names it', () => {
    expect(originOf(modelOf(IDS.cuencasV1))).toEqual({ kind: 'file' });
  });

  it('prefers the run that made a model over a public source', () => {
    const both = { ...modelOf(IDS.speciesV4), trained_here: true };

    expect(originOf(both)).toEqual({ kind: 'trained here', datasetVersion: null });
  });
});
