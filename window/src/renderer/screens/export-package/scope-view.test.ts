/**
 * Unit tests of how the form words the scope, the authors and the sampling design.
 */

import { describe, expect, it } from 'vitest';

import { type SurveyId, type SurveyItem, surveyId } from './export-form.ts';
import {
  authorsText,
  canSaveDefaults,
  designText,
  licenceOptions,
  periodLabel,
  scopeValue,
  surveyLabel,
  tickAll,
  tickSurvey,
  type SurveyFacts,
} from './scope-view.ts';

function item(id: string, name: string, start: string, end: string): SurveyItem {
  return { survey: id, name, code: 'XX', deployments_count: 1, period: { start, end } };
}

const MONITOREO = item(
  '11111111-2222-4333-8444-555555555501',
  'Monitoreo 2025',
  '2025-02-10',
  '2025-06-30',
);
const CANOPY = item(
  '11111111-2222-4333-8444-555555555502',
  'Cobertura 2025',
  '2025-07-01',
  '2025-07-31',
);
const ALL = [MONITOREO, CANOPY];

function facts(name: string, contributors: readonly [string, string][]): SurveyFacts {
  return {
    survey: 'x',
    name,
    code: 'X',
    contributors: contributors.map(([who, role]) => ({
      name: who,
      role,
      kind: 'person' as const,
      is_account: false,
      member: null,
    })),
  } as unknown as SurveyFacts;
}

describe('periodLabel', () => {
  it.each([
    ['2025-02-10', '2025-06-30', 'feb–jun 2025'],
    ['2025-11-01', '2026-02-28', 'nov 2025–feb 2026'],
    ['2025-03-02', '2025-03-30', 'mar 2025'],
    ['2025-01-01', '2025-12-31', 'ene–dic 2025'],
  ])('writes %s to %s as «%s»', (start, end, label) => {
    expect(periodLabel({ start, end })).toBe(label);
  });
});

describe('surveyLabel', () => {
  it('joins the name and the period, as frame 58:5368 writes the scope', () => {
    expect(surveyLabel(MONITOREO)).toBe('Monitoreo 2025 · feb–jun 2025');
  });
});

describe('scopeValue', () => {
  const ids = (...list: SurveyItem[]): SurveyId[] => list.map((one) => surveyId(one.survey));

  it('shows nothing while no survey is chosen, so the field shows its example', () => {
    expect(scopeValue([], ALL)).toBeUndefined();
  });

  it('shows the survey and its period for one', () => {
    expect(scopeValue(ids(CANOPY), ALL)).toBe('Cobertura 2025 · jul 2025');
  });

  it('writes the one survey as the caller asks, so the dialog can name it without its period', () => {
    expect(scopeValue(ids(CANOPY), ALL, (survey) => survey.name)).toBe('Cobertura 2025');
  });

  it('shows «Todas las campañas» when every survey is chosen', () => {
    expect(scopeValue(ids(MONITOREO, CANOPY), ALL)).toBe('Todas las campañas');
  });

  it('counts the surveys when some but not all are chosen', () => {
    const third = item(
      '11111111-2222-4333-8444-555555555503',
      'Piloto',
      '2024-01-01',
      '2024-02-01',
    );

    expect(scopeValue(ids(MONITOREO, CANOPY), [...ALL, third])).toBe('2 campañas');
  });

  it('forgets an identifier that the list no longer holds', () => {
    expect(scopeValue([surveyId('99999999-2222-4333-8444-555555555599')], ALL)).toBeUndefined();
  });
});

describe('authorsText', () => {
  it('writes each contributor with her role, joined by «; » as frame 58:5368 does', () => {
    const survey = facts('Monitoreo 2025', [
      ['Nora Salcedo', 'coordinadora'],
      ['Instituto Andino de Fauna', 'editora'],
    ]);

    expect(authorsText([survey])).toBe(
      'Nora Salcedo (coordinadora); Instituto Andino de Fauna (editora)',
    );
  });

  it('names a contributor of two surveys once', () => {
    const first = facts('Monitoreo 2025', [['Nora Salcedo', 'coordinadora']]);
    const second = facts('Cobertura 2025', [
      ['Nora Salcedo', 'coordinadora'],
      ['Fermín Olaizola', 'técnico'],
    ]);

    expect(authorsText([first, second])).toBe(
      'Nora Salcedo (coordinadora); Fermín Olaizola (técnico)',
    );
  });

  it('keeps the same person in two roles', () => {
    const survey = facts('Monitoreo 2025', [
      ['Nora Salcedo', 'coordinadora'],
      ['Nora Salcedo', 'editora'],
    ]);

    expect(authorsText([survey])).toBe('Nora Salcedo (coordinadora); Nora Salcedo (editora)');
  });

  it('writes nothing for no survey', () => {
    expect(authorsText([])).toBe('');
  });
});

describe('designText', () => {
  it('names the survey that sets the design, as frame 58:5368 does', () => {
    expect(designText([facts('Monitoreo 2025', [])])).toBe('El de Monitoreo 2025');
  });

  it('says that each survey sets its own for several', () => {
    expect(designText([facts('A', []), facts('B', [])])).toBe('El de cada campaña');
  });

  it('writes nothing for no survey', () => {
    expect(designText([])).toBe('');
  });
});

describe('tickSurvey', () => {
  const first = surveyId(MONITOREO.survey);
  const second = surveyId(CANOPY.survey);

  it('adds a ticked survey and keeps the order of the list', () => {
    expect(tickSurvey(ALL, [second], first, true)).toEqual([first, second]);
  });

  it('removes an unticked survey and keeps the others', () => {
    expect(tickSurvey(ALL, [first, second], first, false)).toEqual([second]);
  });

  it('keeps a survey ticked twice once', () => {
    expect(tickSurvey(ALL, [first], first, true)).toEqual([first]);
  });
});

describe('tickAll', () => {
  it('chooses every survey, or none', () => {
    expect(tickAll(ALL, true)).toEqual([surveyId(MONITOREO.survey), surveyId(CANOPY.survey)]);
    expect(tickAll(ALL, false)).toEqual([]);
  });
});

describe('licenceOptions', () => {
  it('offers the three licences that GBIF accepts and marks the organisation’s default', () => {
    expect(licenceOptions('', 'CC BY 4.0')).toEqual([
      { value: 'CC0', label: 'CC0' },
      { value: 'CC BY 4.0', label: 'CC BY 4.0 · por defecto de la organización' },
      { value: 'CC BY-NC 4.0', label: 'CC BY-NC 4.0' },
    ]);
  });

  it('marks nothing while the organisation set no default', () => {
    expect(licenceOptions('', '').map((option) => option.label)).toEqual([
      'CC0',
      'CC BY 4.0',
      'CC BY-NC 4.0',
    ]);
  });

  it('adds a default or a choice outside the three, so the field never shows a missing value', () => {
    const options = licenceOptions('CC BY-SA 4.0', 'Licencia propia');

    expect(options.map((option) => option.value)).toEqual([
      'CC0',
      'CC BY 4.0',
      'CC BY-NC 4.0',
      'Licencia propia',
      'CC BY-SA 4.0',
    ]);
    expect(options[3]?.label).toBe('Licencia propia · por defecto de la organización');
  });
});

describe('canSaveDefaults', () => {
  const defaults = { data_licence: 'CC BY 4.0', media_licence: 'CC BY-NC 4.0' };

  it.each([
    ['CC BY 4.0', 'CC BY-NC 4.0', false],
    ['CC0', 'CC BY-NC 4.0', true],
    ['CC BY 4.0', 'CC0', true],
    ['', 'CC0', false],
    ['CC0', '', false],
  ])('is %s for the data licence «%s» and the media licence «%s»', (data, media, can) => {
    expect(canSaveDefaults(data, media, defaults)).toBe(can);
  });

  it('allows the first defaults of an organisation that set none', () => {
    expect(canSaveDefaults('CC0', 'CC0', { data_licence: '', media_licence: '' })).toBe(true);
  });
});
