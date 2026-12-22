/**
 * Component tests of the import of an external model against a fake core, one group per flow of
 * UC-28 that the screen covers: the main flow, V2, V3 and E2 (frames 61:6711, 885:114890,
 * 237:60080 and 237:60482). The refusals and warnings E1 and E3 to E7 belong to the task
 * WS35-CHECKS.
 */

import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent, { type UserEvent } from '@testing-library/user-event';
import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest';

import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import { IDS, MEMBER, MODELS } from './fixtures.ts';
import {
  DATASET_VERSIONS,
  DETECTOR_SUMMARY,
  done,
  FIELDS,
  importApi,
  PROPOSALS,
  PUBLIC_MODELS,
  refusal,
  STATION_ID,
  TARGET_FIELDS,
  VALUES,
  VERSION_IDS,
} from './import-fixtures.ts';
import type { ModelImportDeclaration } from './import-model.ts';
import { IMPORT_FAILURES, IMPORT_TEXTS, REGISTERED_TEXTS } from './import-texts.ts';
import { Models } from './Models.tsx';

// Radix's select asks the browser for pointer capture and scrolling, and its radio group measures
// each option with a ResizeObserver; jsdom lacks them, so the stand-ins exist only while these
// tests run.
const POINTER = ['hasPointerCapture', 'releasePointerCapture', 'scrollIntoView'] as const;
class SilentResizeObserver {
  observe = vi.fn();
  unobserve = vi.fn();
  disconnect = vi.fn();
}
beforeAll(() => {
  for (const name of POINTER) {
    Object.defineProperty(Element.prototype, name, { value: () => false, configurable: true });
  }
  vi.stubGlobal('ResizeObserver', SilentResizeObserver);
});
afterAll(() => {
  for (const name of POINTER) {
    Reflect.deleteProperty(Element.prototype, name);
  }
  vi.unstubAllGlobals();
});

const MEGA_OPTION = 'Microsoft AI for Good · MegaDetector v6 · compacto';
const SPECIES_OPTION = 'Google · SpeciesNet v4 · estándar';

function arrange(api: FakeLocalApi = importApi()): { api: FakeLocalApi; user: UserEvent } {
  render(
    <LocalApiProvider api={api}>
      <Models member={MEMBER} />
    </LocalApiProvider>,
  );
  return { api, user: userEvent.setup() };
}

async function openDialog(user: UserEvent): Promise<HTMLElement> {
  await user.click(await screen.findByRole('button', { name: IMPORT_TEXTS.openHeader }));
  return screen.findByRole('dialog', { name: IMPORT_TEXTS.title });
}

async function pick(
  user: UserEvent,
  dialog: HTMLElement,
  label: string | RegExp,
  option: string | RegExp,
): Promise<void> {
  await user.click(within(dialog).getByRole('combobox', { name: label }));
  await user.click(await screen.findByRole('option', { name: option }));
}

// Chooses the public detector and types its licence, which leaves the dialog complete.
async function fillPublicDetector(user: UserEvent, dialog: HTMLElement): Promise<void> {
  await pick(user, dialog, IMPORT_TEXTS.publicSource, MEGA_OPTION);
  await user.type(within(dialog).getByRole('textbox', { name: IMPORT_TEXTS.licence }), 'MIT');
  await within(dialog).findByRole('combobox', { name: IMPORT_TEXTS.mappingLabel('animal') });
}

async function send(user: UserEvent, dialog: HTMLElement): Promise<void> {
  await user.click(within(dialog).getByRole('button', { name: IMPORT_TEXTS.submit }));
}

function declarationsSent(api: FakeLocalApi): ModelImportDeclaration[] {
  return api.calls
    .filter((call) => call.path === '/models/import_external_model')
    .map((call) => (call.input as { declaration: ModelImportDeclaration }).declaration);
}

// Keeps the answer of one read back until the returned function runs, for the inputs that
// `matches` names, so a test sees the dialog while that read is still open.
function holdRead(
  api: FakeLocalApi,
  path: string,
  matches: (input: unknown) => boolean,
): () => void {
  let release: () => void = () => undefined;
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  const call = api.call.bind(api);
  api.call = (async (called: string, input: unknown) => {
    if (called === path && matches(input)) {
      await gate;
    }
    return call(called as never, input as never);
  }) as typeof api.call;
  return release;
}

function callsOf(api: FakeLocalApi, path: string): unknown[] {
  return api.calls.filter((call) => call.path === path).map((call) => call.input);
}

describe('opening the import (UC-28 main step 1)', () => {
  it('opens from the header button, and gives the focus back to it when she cancels', async () => {
    const { user } = arrange();

    const dialog = await openDialog(user);
    await user.click(within(dialog).getByRole('button', { name: IMPORT_TEXTS.cancel }));

    expect(screen.queryByRole('dialog')).toBeNull();
    expect(screen.getByRole('button', { name: IMPORT_TEXTS.openHeader })).toHaveFocus();
  });

  it('opens from the button of the empty card, which frame 136:13650 draws', async () => {
    const { user } = arrange(importApi().answer('/models/list_registered_models', done([])));

    const empty = await screen.findByRole('button', { name: IMPORT_TEXTS.openEmpty });
    expect(screen.queryByRole('button', { name: IMPORT_TEXTS.openHeader })).toBeNull();
    await user.click(empty);

    expect(await screen.findByRole('dialog', { name: IMPORT_TEXTS.title })).toBeVisible();
  });

  it('offers no import before the list is read, when the read failed or nobody entered', async () => {
    arrange(importApi().answer('/models/list_registered_models', { outcome: 'core-unavailable' }));

    await screen.findByRole('alert');

    expect(screen.queryByRole('button', { name: IMPORT_TEXTS.openHeader })).toBeNull();
    expect(screen.queryByRole('button', { name: IMPORT_TEXTS.openEmpty })).toBeNull();
  });

  it('opens no dialog when nobody entered, even if the import starts open', () => {
    render(
      <LocalApiProvider api={importApi()}>
        <Models member={undefined} importing />
      </LocalApiProvider>,
    );

    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('asks her to choose a model before it shows any category', async () => {
    const { user } = arrange();
    const dialog = await openDialog(user);

    expect(within(dialog).getByText(IMPORT_TEXTS.needModel)).toBeVisible();
  });

  it('stays open when she clicks the veil, since a stray click would discard the form', async () => {
    const { user } = arrange();
    const dialog = await openDialog(user);
    const veil = dialog.parentElement;
    if (veil === null) {
      throw new Error('The dialog stands in no veil.');
    }

    await user.click(veil);

    expect(screen.getByRole('dialog', { name: IMPORT_TEXTS.title })).toBeVisible();
  });

  it('closes with Escape and leaves nothing typed for the next opening', async () => {
    const { user } = arrange();
    const dialog = await openDialog(user);
    await user.type(within(dialog).getByRole('textbox', { name: IMPORT_TEXTS.licence }), 'MIT');

    await user.keyboard('{Escape}');
    const second = await openDialog(user);

    expect(within(second).getByRole('textbox', { name: IMPORT_TEXTS.licence })).toHaveValue('');
  });
});

describe('the first model of an organisation', () => {
  it('gives the focus to the header button, which appears when the list reads the new model', async () => {
    const api = importApi().answer('/models/list_registered_models', done([]));
    const { user } = arrange(api);
    await user.click(await screen.findByRole('button', { name: IMPORT_TEXTS.openEmpty }));
    const dialog = await screen.findByRole('dialog', { name: IMPORT_TEXTS.title });
    await fillPublicDetector(user, dialog);
    api.answer('/models/list_registered_models', done([...MODELS]));
    await send(user, dialog);
    const registered = await screen.findByRole('dialog', {
      name: 'MegaDetector v6 está registrado',
    });
    await screen.findByRole('button', { name: IMPORT_TEXTS.openHeader, hidden: true });

    await user.click(within(registered).getByRole('button', { name: REGISTERED_TEXTS.understood }));

    expect(screen.getByRole('button', { name: IMPORT_TEXTS.openHeader })).toHaveFocus();
  });
});

describe('importing a public detector (UC-28 main flow)', () => {
  it('fills the model from the table, proposes each category, and sends the declaration', async () => {
    const { api, user } = arrange();
    const dialog = await openDialog(user);

    await pick(user, dialog, IMPORT_TEXTS.publicSource, MEGA_OPTION);

    expect(within(dialog).getByRole('textbox', { name: IMPORT_TEXTS.name })).toHaveValue(
      'MegaDetector',
    );
    expect(within(dialog).getByRole('textbox', { name: IMPORT_TEXTS.version })).toHaveValue('v6');
    expect(within(dialog).getByRole('textbox', { name: IMPORT_TEXTS.size })).toHaveValue(
      'compacto',
    );
    for (const name of [IMPORT_TEXTS.name, IMPORT_TEXTS.version, IMPORT_TEXTS.size]) {
      expect(within(dialog).getByRole('textbox', { name })).toHaveAttribute('readonly');
    }
    expect(within(dialog).getByRole('textbox', { name: IMPORT_TEXTS.provenance })).toHaveValue(
      'Microsoft AI for Good',
    );
    expect(
      await within(dialog).findByRole('combobox', { name: IMPORT_TEXTS.mappingLabel('person') }),
    ).toHaveTextContent('persona');
    expect(callsOf(api, '/models/list_proposed_category_mappings')).toEqual([
      { ml_practitioner: MEMBER, model_to_import: PUBLIC_MODELS[0], job: FIELDS.observationType },
    ]);
    expect(callsOf(api, '/annotation/list_job_values')).toEqual([
      { ml_practitioner: MEMBER, job: FIELDS.observationType },
    ]);

    await user.type(within(dialog).getByRole('textbox', { name: IMPORT_TEXTS.licence }), 'MIT');
    await send(user, dialog);

    await screen.findByRole('dialog', { name: 'MegaDetector v6 está registrado' });
    expect(callsOf(api, '/models/import_external_model')).toEqual([
      {
        ml_practitioner: MEMBER,
        warning_confirmed: false,
        declaration: {
          model_to_import: PUBLIC_MODELS[0],
          provenance: 'Microsoft AI for Good',
          licence: 'MIT',
          job: FIELDS.observationType,
          model_kind: 'Detector',
          detector: null,
          mapping: PROPOSALS,
          declared_training: {
            training_answer: 'DidNotLearn',
            dataset_version: null,
            stations: [],
          },
          accepted_warnings: [],
        },
      },
    ]);
  });

  it('shows what the core keeps once the model is registered (UC-28 step 2)', async () => {
    const { api, user } = arrange();
    const dialog = await openDialog(user);
    await fillPublicDetector(user, dialog);

    await send(user, dialog);

    const registered = await screen.findByRole('dialog', {
      name: 'MegaDetector v6 está registrado',
    });
    const rows = within(registered)
      .getAllByRole('term')
      .map((term) => [term.textContent, term.nextElementSibling?.textContent]);
    expect(rows).toEqual([
      ['Estado', 'Registrado'],
      ['Identificador', 'MegaDetector v6 · compacto'],
      ['Tamaño', 'compacto'],
      ['Categorías', 'animal → animal · person → persona · vehicle → vehículo'],
      ['Procedencia', 'Microsoft AI for Good'],
      ['Licencia', 'MIT'],
      ['Fotos de la organización', 'No aprendió de las fotos de la organización.'],
      [
        'Entrenamiento',
        'Ningún entrenamiento parte de él: PACHA no entrena detectores en la versión 1.',
      ],
      [
        'Umbral de detección',
        '0,2, el valor por defecto. Lo cambia una experta cuando elige el modelo actual.',
      ],
    ]);
    expect(callsOf(api, '/models/get_model_summary')).toEqual([
      {
        ml_practitioner: MEMBER,
        model_name: 'MegaDetector',
        model_version: 'v6',
        model_size: 'compacto',
      },
    ]);
  });

  it('writes a species on the registered model with its common name, scientific name and rank', async () => {
    const { user } = arrange(
      importApi().answer(
        '/models/get_model_summary',
        done({
          ...DETECTOR_SUMMARY,
          mapping: [
            { model_category: 'tapir', mapped_value: VALUES.tapir },
            { model_category: 'person', mapped_value: VALUES.person },
          ],
        }),
      ),
    );
    const dialog = await openDialog(user);
    await fillPublicDetector(user, dialog);

    await send(user, dialog);

    const registered = await screen.findByRole('dialog', {
      name: 'MegaDetector v6 está registrado',
    });
    expect(
      await within(registered).findByText(
        'tapir → Danta de montaña · Tapirus pinchaque · especie · person → persona',
      ),
    ).toBeVisible();
  });

  it('lets her clear the provenance that the public source gave, and then asks for it', async () => {
    const { user } = arrange();
    const dialog = await openDialog(user);
    await fillPublicDetector(user, dialog);
    const provenance = within(dialog).getByRole('textbox', { name: IMPORT_TEXTS.provenance });

    await user.clear(provenance);
    await send(user, dialog);

    expect(provenance).toHaveValue('');
    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      'Falta completar: la procedencia.',
    );
  });

  it('reads the list of models again once the model is registered, and not before', async () => {
    const { api, user } = arrange();
    const dialog = await openDialog(user);
    await fillPublicDetector(user, dialog);
    expect(callsOf(api, '/models/list_registered_models')).toHaveLength(1);

    await send(user, dialog);

    await screen.findByRole('dialog', { name: 'MegaDetector v6 está registrado' });
    await waitFor(() => {
      expect(callsOf(api, '/models/list_registered_models')).toHaveLength(2);
    });
  });

  it('says that it reads the registered model while the core answers', async () => {
    const api = importApi();
    const release = holdRead(api, '/models/get_model_summary', () => true);
    const { user } = arrange(api);
    const dialog = await openDialog(user);
    await fillPublicDetector(user, dialog);

    await send(user, dialog);

    const registered = await screen.findByRole('dialog', {
      name: 'MegaDetector v6 está registrado',
    });
    expect(within(registered).getByText(REGISTERED_TEXTS.loading)).toBeVisible();
    release();
    expect(await within(registered).findByText('Registrado')).toBeVisible();
    expect(within(registered).queryByText(REGISTERED_TEXTS.loading)).toBeNull();
  });

  it('closes with «Entendido» and gives the focus back to the button that opens the import', async () => {
    const { user } = arrange();
    const dialog = await openDialog(user);
    await fillPublicDetector(user, dialog);
    await send(user, dialog);
    const registered = await screen.findByRole('dialog', {
      name: 'MegaDetector v6 está registrado',
    });

    await user.click(within(registered).getByRole('button', { name: REGISTERED_TEXTS.understood }));

    expect(screen.queryByRole('dialog')).toBeNull();
    expect(screen.getByRole('button', { name: IMPORT_TEXTS.openHeader })).toHaveFocus();
  });

  it('shows the missing items and sends nothing while the form is incomplete', async () => {
    const { api, user } = arrange();
    const dialog = await openDialog(user);
    await pick(user, dialog, IMPORT_TEXTS.publicSource, MEGA_OPTION);
    await within(dialog).findByRole('combobox', { name: IMPORT_TEXTS.mappingLabel('animal') });

    await send(user, dialog);

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      'Falta completar: la licencia.',
    );
    expect(declarationsSent(api)).toEqual([]);
  });

  it('lets her correct a line of the mapping before the import (UC-28 main step 1)', async () => {
    const { api, user } = arrange();
    const dialog = await openDialog(user);
    await fillPublicDetector(user, dialog);

    await pick(user, dialog, IMPORT_TEXTS.mappingLabel('vehicle'), 'animal, sin especie');
    await send(user, dialog);

    await screen.findByRole('dialog', { name: 'MegaDetector v6 está registrado' });
    expect(declarationsSent(api)[0]?.mapping).toEqual([
      { model_category: 'animal', mapped_value: VALUES.animal },
      { model_category: 'person', mapped_value: VALUES.person },
      { model_category: 'vehicle', mapped_value: VALUES.noSpecies },
    ]);
  });

  it('forgets her corrections when she chooses another model', async () => {
    const { user } = arrange();
    const dialog = await openDialog(user);
    await fillPublicDetector(user, dialog);
    await pick(user, dialog, IMPORT_TEXTS.mappingLabel('vehicle'), 'animal, sin especie');

    await pick(user, dialog, IMPORT_TEXTS.publicSource, SPECIES_OPTION);

    expect(
      await within(dialog).findByRole('combobox', { name: IMPORT_TEXTS.mappingLabel('vehicle') }),
    ).toHaveTextContent('vehículo');
  });

  it('forgets her corrections when she changes the source and comes back', async () => {
    const { user } = arrange();
    const dialog = await openDialog(user);
    await fillPublicDetector(user, dialog);
    await pick(user, dialog, IMPORT_TEXTS.mappingLabel('vehicle'), 'animal, sin especie');

    await user.click(within(dialog).getByRole('radio', { name: IMPORT_TEXTS.sourceFile }));
    await user.click(within(dialog).getByRole('radio', { name: IMPORT_TEXTS.sourcePublic }));

    expect(
      await within(dialog).findByRole('combobox', { name: IMPORT_TEXTS.mappingLabel('vehicle') }),
    ).toHaveTextContent('vehículo');
  });

  it('offers the current values only, and shows a species as text with its scientific name and rank', async () => {
    const { user } = arrange();
    const dialog = await openDialog(user);
    await fillPublicDetector(user, dialog);

    await user.click(
      within(dialog).getByRole('combobox', { name: IMPORT_TEXTS.mappingLabel('animal') }),
    );

    const names = screen.getAllByRole('option').map((option) => option.textContent);
    expect(names).toEqual([
      'animal',
      'persona',
      'vehículo',
      'animal, sin especie',
      'Danta de montaña · Tapirus pinchaque · especie',
    ]);
  });

  it('leaves a line with no value when the proposal names a retired value, and asks for one', async () => {
    const { api, user } = arrange(
      importApi().answer(
        '/models/list_proposed_category_mappings',
        done([
          { model_category: 'animal', mapped_value: VALUES.animal },
          { model_category: 'ciervo', mapped_value: VALUES.retired },
        ]),
      ),
    );
    const dialog = await openDialog(user);
    await fillPublicDetector(user, dialog);

    expect(
      within(dialog).getByRole('combobox', { name: IMPORT_TEXTS.mappingLabel('ciervo') }),
    ).toHaveTextContent(IMPORT_TEXTS.valuePlaceholder);
    await send(user, dialog);

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      'Falta completar: el valor de cada categoría.',
    );
    expect(declarationsSent(api)).toEqual([]);
  });
});

describe('the field that the model fills', () => {
  it('takes the only field that the organisation offers', async () => {
    const { user } = arrange();
    const dialog = await openDialog(user);

    expect(
      await within(dialog).findByRole('combobox', { name: IMPORT_TEXTS.job }),
    ).toHaveTextContent('Tipo de observación');
  });

  it('asks her to choose when several fields exist, and reads the values of the one she chose', async () => {
    const { api, user } = arrange(importApi(TARGET_FIELDS));
    const dialog = await openDialog(user);
    await pick(user, dialog, IMPORT_TEXTS.publicSource, SPECIES_OPTION);

    expect(within(dialog).getByText(IMPORT_TEXTS.needJob)).toBeVisible();
    expect(callsOf(api, '/annotation/list_job_values')).toEqual([]);
    await pick(user, dialog, IMPORT_TEXTS.job, 'Especie');

    await within(dialog).findByRole('combobox', { name: IMPORT_TEXTS.mappingLabel('animal') });
    expect(callsOf(api, '/annotation/list_job_values')).toEqual([
      { ml_practitioner: MEMBER, job: FIELDS.species },
    ]);
    expect(callsOf(api, '/models/list_proposed_category_mappings')).toEqual([
      { ml_practitioner: MEMBER, model_to_import: PUBLIC_MODELS[1], job: FIELDS.species },
    ]);
  });
});

describe('a change of field', () => {
  it('forgets her corrections, since the values belong to the field', async () => {
    const { user } = arrange(importApi(TARGET_FIELDS));
    const dialog = await openDialog(user);
    await pick(user, dialog, IMPORT_TEXTS.publicSource, MEGA_OPTION);
    await pick(user, dialog, IMPORT_TEXTS.job, 'Tipo de observación');
    await within(dialog).findByRole('combobox', { name: IMPORT_TEXTS.mappingLabel('vehicle') });
    await pick(user, dialog, IMPORT_TEXTS.mappingLabel('vehicle'), 'animal, sin especie');

    await pick(user, dialog, IMPORT_TEXTS.job, 'Especie');

    expect(
      await within(dialog).findByRole('combobox', { name: IMPORT_TEXTS.mappingLabel('vehicle') }),
    ).toHaveTextContent('vehículo');
  });
});

describe('a read that her new choice starts', () => {
  it('shows no line of the earlier field while the values of the new field are read', async () => {
    const api = importApi(TARGET_FIELDS);
    const release = holdRead(
      api,
      '/annotation/list_job_values',
      (input) => (input as { job: string }).job === FIELDS.species,
    );
    const { user } = arrange(api);
    const dialog = await openDialog(user);
    await pick(user, dialog, IMPORT_TEXTS.publicSource, MEGA_OPTION);
    await pick(user, dialog, IMPORT_TEXTS.job, 'Tipo de observación');
    await within(dialog).findByRole('combobox', { name: IMPORT_TEXTS.mappingLabel('animal') });

    await pick(user, dialog, IMPORT_TEXTS.job, 'Especie');

    expect(within(dialog).getByText(IMPORT_TEXTS.reading)).toBeVisible();
    expect(
      within(dialog).queryByRole('combobox', { name: IMPORT_TEXTS.mappingLabel('animal') }),
    ).toBeNull();
    release();
    expect(
      await within(dialog).findByRole('combobox', { name: IMPORT_TEXTS.mappingLabel('animal') }),
    ).toBeVisible();
  });

  it('ignores the late answer of a read that she has left behind', async () => {
    const api = importApi(TARGET_FIELDS);
    const release = holdRead(
      api,
      '/annotation/list_job_values',
      (input) => (input as { job: string }).job === FIELDS.observationType,
    );
    const { user } = arrange(api);
    const dialog = await openDialog(user);
    await pick(user, dialog, IMPORT_TEXTS.publicSource, MEGA_OPTION);
    await pick(user, dialog, IMPORT_TEXTS.job, 'Tipo de observación');
    await pick(user, dialog, IMPORT_TEXTS.job, 'Especie');
    await within(dialog).findByRole('combobox', { name: IMPORT_TEXTS.mappingLabel('animal') });

    release();
    await act(async () => {
      await Promise.resolve();
    });

    expect(
      within(dialog).getByRole('combobox', { name: IMPORT_TEXTS.mappingLabel('animal') }),
    ).toBeVisible();
  });

  it('shows no line of the earlier model while the proposals of the new model are read', async () => {
    const api = importApi();
    const release = holdRead(
      api,
      '/models/list_proposed_category_mappings',
      (input) =>
        (input as { model_to_import: { model_name: string } }).model_to_import.model_name ===
        'SpeciesNet',
    );
    const { user } = arrange(api);
    const dialog = await openDialog(user);
    await pick(user, dialog, IMPORT_TEXTS.publicSource, MEGA_OPTION);
    await within(dialog).findByRole('combobox', { name: IMPORT_TEXTS.mappingLabel('animal') });

    await pick(user, dialog, IMPORT_TEXTS.publicSource, SPECIES_OPTION);

    expect(within(dialog).getByText(IMPORT_TEXTS.reading)).toBeVisible();
    expect(
      within(dialog).queryByRole('combobox', { name: IMPORT_TEXTS.mappingLabel('animal') }),
    ).toBeNull();
    release();
    expect(
      await within(dialog).findByRole('combobox', { name: IMPORT_TEXTS.mappingLabel('animal') }),
    ).toBeVisible();
  });
});

describe('a classifier that names its detector (UC-28 V2)', () => {
  it('lists the registered detectors only, and sends the classifier with the detector it reads', async () => {
    const { api, user } = arrange();
    const dialog = await openDialog(user);
    await fillPublicDetector(user, dialog);

    await user.click(within(dialog).getByRole('radio', { name: IMPORT_TEXTS.kindClassifier }));
    expect(within(dialog).getByText(IMPORT_TEXTS.classifierNote)).toBeVisible();
    await user.click(within(dialog).getByRole('combobox', { name: IMPORT_TEXTS.detector }));
    expect(screen.getAllByRole('option').map((option) => option.textContent)).toEqual([
      'MegaDetector v6 · compacto',
    ]);
    await user.click(screen.getByRole('option', { name: 'MegaDetector v6 · compacto' }));
    await send(user, dialog);

    await screen.findByRole('dialog', { name: 'MegaDetector v6 está registrado' });
    const [declaration] = declarationsSent(api);
    expect(declaration?.model_kind).toBe('Classifier');
    expect(declaration?.detector).toBe(IDS.detectorV6);
  });

  it('asks a classifier for its detector before it sends', async () => {
    const { api, user } = arrange();
    const dialog = await openDialog(user);
    await fillPublicDetector(user, dialog);
    await user.click(within(dialog).getByRole('radio', { name: IMPORT_TEXTS.kindClassifier }));

    await send(user, dialog);

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      'Falta completar: el detector cuyas cajas lee.',
    );
    expect(declarationsSent(api)).toEqual([]);
  });

  it('forgets the detector when she goes back to a detector, so a detector names none', async () => {
    const { api, user } = arrange();
    const dialog = await openDialog(user);
    await fillPublicDetector(user, dialog);
    await user.click(within(dialog).getByRole('radio', { name: IMPORT_TEXTS.kindClassifier }));
    await pick(user, dialog, IMPORT_TEXTS.detector, 'MegaDetector v6 · compacto');

    await user.click(within(dialog).getByRole('radio', { name: IMPORT_TEXTS.kindDetector }));
    await send(user, dialog);

    await screen.findByRole('dialog', { name: 'MegaDetector v6 está registrado' });
    expect(declarationsSent(api)[0]?.detector).toBeNull();
  });

  it('asks for the detector again after she goes back and forth between the kinds', async () => {
    const { user } = arrange();
    const dialog = await openDialog(user);
    await fillPublicDetector(user, dialog);
    await user.click(within(dialog).getByRole('radio', { name: IMPORT_TEXTS.kindClassifier }));
    await pick(user, dialog, IMPORT_TEXTS.detector, 'MegaDetector v6 · compacto');

    await user.click(within(dialog).getByRole('radio', { name: IMPORT_TEXTS.kindDetector }));
    await user.click(within(dialog).getByRole('radio', { name: IMPORT_TEXTS.kindClassifier }));

    expect(within(dialog).getByRole('combobox', { name: IMPORT_TEXTS.detector })).toHaveTextContent(
      IMPORT_TEXTS.detectorPlaceholder,
    );
  });

  it('says that no detector exists yet when the organisation has none', async () => {
    const { user } = arrange(
      importApi().answer(
        '/models/list_registered_models',
        done(MODELS.filter((model) => model.model_kind === 'Classifier')),
      ),
    );
    const dialog = await openDialog(user);

    await user.click(within(dialog).getByRole('radio', { name: IMPORT_TEXTS.kindClassifier }));

    expect(within(dialog).getByText(IMPORT_TEXTS.noDetector)).toBeVisible();
    expect(within(dialog).queryByRole('combobox', { name: IMPORT_TEXTS.detector })).toBeNull();
  });

  it('marks a model that works on the organisation’s computers only, beside its licence', async () => {
    const { user } = arrange(
      importApi().answer(
        '/models/get_model_summary',
        done({ ...DETECTOR_SUMMARY, licence: 'CC BY-NC 4.0', local_use_only: true }),
      ),
    );
    const dialog = await openDialog(user);
    await fillPublicDetector(user, dialog);

    await send(user, dialog);

    const registered = await screen.findByRole('dialog', {
      name: 'MegaDetector v6 está registrado',
    });
    expect(await within(registered).findByText('CC BY-NC 4.0 · solo para uso local')).toBeVisible();
  });

  it('shows a classifier’s row on the registered model without a threshold', async () => {
    const { user } = arrange(
      importApi().answer(
        '/models/get_model_summary',
        done({ ...DETECTOR_SUMMARY, detection_threshold: null, training_can_start: true }),
      ),
    );
    const dialog = await openDialog(user);
    await fillPublicDetector(user, dialog);
    await user.click(within(dialog).getByRole('radio', { name: IMPORT_TEXTS.kindClassifier }));
    await pick(user, dialog, IMPORT_TEXTS.detector, 'MegaDetector v6 · compacto');
    await send(user, dialog);

    const registered = await screen.findByRole('dialog', {
      name: 'MegaDetector v6 está registrado',
    });

    expect(within(registered).queryByText('Umbral de detección')).toBeNull();
    expect(within(registered).getByText('Un entrenamiento puede partir de él.')).toBeVisible();
  });
});

describe('what the model learned from the organisation’s photos (UC-28 V3)', () => {
  it('starts with «No» chosen, as frame 61:6711 draws it, and reads no dataset version', async () => {
    const { api, user } = arrange();
    const dialog = await openDialog(user);

    expect(within(dialog).getByRole('radio', { name: IMPORT_TEXTS.learnedNo })).toBeChecked();
    expect(callsOf(api, '/models/get_dataset_version_listing')).toEqual([]);
  });

  it('names the version, sends no station, and says that the declaration covers the whole version', async () => {
    const { api, user } = arrange();
    const dialog = await openDialog(user);
    await fillPublicDetector(user, dialog);
    expect(within(dialog).queryByText(IMPORT_TEXTS.versionScope)).toBeNull();

    await user.click(within(dialog).getByRole('radio', { name: IMPORT_TEXTS.learnedYes }));
    await pick(user, dialog, IMPORT_TEXTS.datasetVersion, 'valle-2025-v2');
    expect(within(dialog).getByText(IMPORT_TEXTS.versionScope)).toBeVisible();
    await send(user, dialog);

    const registered = await screen.findByRole('dialog', {
      name: 'MegaDetector v6 está registrado',
    });
    expect(declarationsSent(api)[0]?.declared_training).toEqual({
      training_answer: 'LearnedFromOrganisationPhotos',
      dataset_version: VERSION_IDS.valle2025,
      stations: [],
    });
    expect(callsOf(api, '/models/get_dataset_version_listing')).toEqual([
      { member: MEMBER, survey: null, period: null, target_field: null },
    ]);
    expect(registered).toBeVisible();
  });

  it('writes the version and the part that the core keeps on the registered model', async () => {
    const { user } = arrange(
      importApi().answer(
        '/models/get_model_summary',
        done({
          ...DETECTOR_SUMMARY,
          declared_training: {
            training_answer: 'LearnedFromOrganisationPhotos',
            dataset_version: VERSION_IDS.valle2025,
            stations: [STATION_ID],
          },
        }),
      ),
    );
    const dialog = await openDialog(user);
    await fillPublicDetector(user, dialog);
    await user.click(within(dialog).getByRole('radio', { name: IMPORT_TEXTS.learnedYes }));
    await pick(user, dialog, IMPORT_TEXTS.datasetVersion, 'valle-2025-v2');
    await send(user, dialog);

    const registered = await screen.findByRole('dialog', {
      name: 'MegaDetector v6 está registrado',
    });

    expect(
      within(registered).getByText(
        'Aprendió de las fotos de la organización: valle-2025-v2, estaciones de entrenamiento.',
      ),
    ).toBeVisible();
  });

  it('asks «Sí» for a version, and lets «no se sabe» go with none', async () => {
    const { api, user } = arrange();
    const dialog = await openDialog(user);
    await fillPublicDetector(user, dialog);
    await user.click(within(dialog).getByRole('radio', { name: IMPORT_TEXTS.learnedYes }));
    await within(dialog).findByRole('combobox', { name: IMPORT_TEXTS.datasetVersion });

    await send(user, dialog);
    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      'Falta completar: la versión del conjunto.',
    );
    await user.click(within(dialog).getByRole('radio', { name: IMPORT_TEXTS.learnedUnknown }));
    await send(user, dialog);

    await screen.findByRole('dialog', { name: 'MegaDetector v6 está registrado' });
    expect(declarationsSent(api)).toHaveLength(1);
    expect(declarationsSent(api)[0]?.declared_training).toEqual({
      training_answer: 'NobodyKnows',
      dataset_version: null,
      stations: [],
    });
  });

  it('says that it reads the versions while the core answers', async () => {
    const api = importApi();
    const release = holdRead(api, '/models/get_dataset_version_listing', () => true);
    const { user } = arrange(api);
    const dialog = await openDialog(user);

    await user.click(within(dialog).getByRole('radio', { name: IMPORT_TEXTS.learnedYes }));

    expect(within(dialog).getByText(IMPORT_TEXTS.versionsLoading)).toBeVisible();
    release();
    expect(
      await within(dialog).findByRole('combobox', { name: IMPORT_TEXTS.datasetVersion }),
    ).toBeVisible();
    expect(within(dialog).queryByText(IMPORT_TEXTS.versionsLoading)).toBeNull();
  });

  it('says that the organisation has no dataset version when the listing is empty', async () => {
    const api = importApi().answer(
      '/models/get_dataset_version_listing',
      done({ versions: [], versions_left_out: 0 }),
    );
    const { user } = arrange(api);
    const dialog = await openDialog(user);

    await user.click(within(dialog).getByRole('radio', { name: IMPORT_TEXTS.learnedYes }));

    expect(await within(dialog).findByText(IMPORT_TEXTS.noVersions)).toBeVisible();
    expect(
      within(dialog).queryByRole('combobox', { name: IMPORT_TEXTS.datasetVersion }),
    ).toBeNull();
  });

  it('words a failed read of the versions and reads again when she asks', async () => {
    const api = importApi().answer('/models/get_dataset_version_listing', refusal(501));
    const { user } = arrange(api);
    const dialog = await openDialog(user);
    await user.click(within(dialog).getByRole('radio', { name: IMPORT_TEXTS.learnedYes }));
    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      'Esta parte de PACHA todavía no está construida.',
    );

    api.answer(
      '/models/get_dataset_version_listing',
      done({ versions: [...DATASET_VERSIONS], versions_left_out: 0 }),
    );
    await user.click(within(dialog).getByRole('button', { name: IMPORT_TEXTS.retry }));

    expect(
      await within(dialog).findByRole('combobox', { name: IMPORT_TEXTS.datasetVersion }),
    ).toBeVisible();
  });
});

describe('a model registered already (UC-28 E2)', () => {
  it('names the model, the day and the state, and changes nothing', async () => {
    const { api, user } = arrange(
      importApi()
        .answer('/models/import_external_model', refusal(409, 'ModelAlreadyRegistered'))
        .answer(
          '/models/get_model_summary',
          done({
            ...DETECTOR_SUMMARY,
            model_name: 'SpeciesNet',
            model_version: 'v4',
            model_size: 'estándar',
            state: 'Accepted',
            registered_on: '2026-09-28',
          }),
        ),
    );
    const dialog = await openDialog(user);
    await pick(user, dialog, IMPORT_TEXTS.publicSource, SPECIES_OPTION);
    await user.type(
      within(dialog).getByRole('textbox', { name: IMPORT_TEXTS.licence }),
      'Apache-2.0',
    );
    await within(dialog).findByRole('combobox', { name: IMPORT_TEXTS.mappingLabel('animal') });

    await send(user, dialog);

    const notice = await screen.findByRole('dialog', { name: 'Ya está registrado' });
    expect(
      await within(notice).findByText(
        'SpeciesNet v4 · estándar ya está registrado desde el 28 sep y está Aceptado: no se importa nada. Otro tamaño de un modelo es un modelo aparte.',
      ),
    ).toBeVisible();
    expect(callsOf(api, '/models/get_model_summary')).toEqual([
      {
        ml_practitioner: MEMBER,
        model_name: 'SpeciesNet',
        model_version: 'v4',
        model_size: 'estándar',
      },
    ]);
    expect(callsOf(api, '/models/list_registered_models')).toHaveLength(1);
    expect(within(notice).queryByRole('button', { name: IMPORT_TEXTS.close })).toBeNull();
    await user.click(within(notice).getByRole('button', { name: 'Entendido' }));
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('waits for the summary before it words the notice', async () => {
    const api = importApi().answer(
      '/models/import_external_model',
      refusal(409, 'ModelAlreadyRegistered'),
    );
    const release = holdRead(api, '/models/get_model_summary', () => true);
    const { user } = arrange(api);
    const dialog = await openDialog(user);
    await fillPublicDetector(user, dialog);

    await send(user, dialog);

    const notice = await screen.findByRole('dialog', { name: 'Ya está registrado' });
    expect(within(notice).getByText(REGISTERED_TEXTS.loading)).toBeVisible();
    release();
    expect(
      await within(notice).findByText(
        /MegaDetector v6 · compacto ya está registrado desde el 28 sep/u,
      ),
    ).toBeVisible();
  });

  it('leaves out the day and the state when the summary cannot be read', async () => {
    const { user } = arrange(
      importApi()
        .answer('/models/import_external_model', refusal(409, 'ModelAlreadyRegistered'))
        .answer('/models/get_model_summary', refusal(503)),
    );
    const dialog = await openDialog(user);
    await fillPublicDetector(user, dialog);

    await send(user, dialog);

    const notice = await screen.findByRole('dialog', { name: 'Ya está registrado' });
    expect(
      await within(notice).findByText(
        'MegaDetector v6 · compacto ya está registrado: no se importa nada. Otro tamaño de un modelo es un modelo aparte.',
      ),
    ).toBeVisible();
  });

  it('keeps the other refusals of the contract in the form, with what she typed', async () => {
    const { api, user } = arrange(
      importApi().answer('/models/import_external_model', refusal(409, 'CategoryUnmapped')),
    );
    const dialog = await openDialog(user);
    await fillPublicDetector(user, dialog);

    await send(user, dialog);

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(IMPORT_FAILURES.refused);
    expect(within(dialog).getByRole('textbox', { name: IMPORT_TEXTS.licence })).toHaveValue('MIT');
    expect(callsOf(api, '/models/list_registered_models')).toHaveLength(1);
  });

  it('names the missing items for the send that found them, and not while she edits after a complete send', async () => {
    const { user } = arrange(
      importApi().answer('/models/import_external_model', refusal(409, 'CategoryUnmapped')),
    );
    const dialog = await openDialog(user);
    await pick(user, dialog, IMPORT_TEXTS.publicSource, MEGA_OPTION);
    await within(dialog).findByRole('combobox', { name: IMPORT_TEXTS.mappingLabel('animal') });
    await send(user, dialog);
    await within(dialog).findByText('Falta completar: la licencia.');
    const licence = within(dialog).getByRole('textbox', { name: IMPORT_TEXTS.licence });
    await user.type(licence, 'MIT');
    await send(user, dialog);
    await within(dialog).findByText(IMPORT_FAILURES.refused);

    await user.clear(licence);

    expect(within(dialog).queryByText('Falta completar: la licencia.')).toBeNull();
  });

  it('drops the refusal of an earlier send when the next send lacks something', async () => {
    const { user } = arrange(
      importApi().answer('/models/import_external_model', refusal(409, 'CategoryUnmapped')),
    );
    const dialog = await openDialog(user);
    await fillPublicDetector(user, dialog);
    await send(user, dialog);
    await within(dialog).findByText(IMPORT_FAILURES.refused);

    await user.clear(within(dialog).getByRole('textbox', { name: IMPORT_TEXTS.licence }));
    await send(user, dialog);

    expect(await within(dialog).findByText('Falta completar: la licencia.')).toBeVisible();
    expect(within(dialog).queryByText(IMPORT_FAILURES.refused)).toBeNull();
  });
});

describe('a file of weights (UC-28 main step 1, D-920)', () => {
  async function readFile(user: UserEvent, dialog: HTMLElement, path: string): Promise<void> {
    await user.click(within(dialog).getByRole('radio', { name: IMPORT_TEXTS.sourceFile }));
    await user.type(within(dialog).getByRole('textbox', { name: IMPORT_TEXTS.file }), path);
    await user.click(within(dialog).getByRole('button', { name: IMPORT_TEXTS.readFile }));
  }

  it('reads the categories of the typed path, and sends the file with no public source', async () => {
    const { api, user } = arrange();
    const dialog = await openDialog(user);

    await readFile(user, dialog, 'D:\\modelos\\lab.onnx ');
    await within(dialog).findByRole('combobox', { name: IMPORT_TEXTS.mappingLabel('animal') });
    expect(within(dialog).getByRole('textbox', { name: IMPORT_TEXTS.name })).not.toHaveAttribute(
      'readonly',
    );
    await user.type(within(dialog).getByRole('textbox', { name: IMPORT_TEXTS.name }), 'Lab');
    await user.type(within(dialog).getByRole('textbox', { name: IMPORT_TEXTS.version }), '1.2');
    await user.type(within(dialog).getByRole('textbox', { name: IMPORT_TEXTS.size }), 'único');
    await user.type(
      within(dialog).getByRole('textbox', { name: IMPORT_TEXTS.provenance }),
      'Un laboratorio',
    );
    await user.type(within(dialog).getByRole('textbox', { name: IMPORT_TEXTS.licence }), 'MIT');
    await send(user, dialog);

    await screen.findByRole('dialog', { name: 'Lab 1.2 está registrado' });
    const file = {
      public_source: null,
      weights_file: 'D:\\modelos\\lab.onnx',
      model_name: 'Lab',
      model_version: '1.2',
      model_size: 'único',
    };
    expect(declarationsSent(api)[0]?.model_to_import).toEqual(file);
    expect(callsOf(api, '/models/list_proposed_category_mappings')).toEqual([
      {
        ml_practitioner: MEMBER,
        model_to_import: { ...file, model_name: '', model_version: '', model_size: '' },
        job: FIELDS.observationType,
      },
    ]);
  });

  it('waits for «Leer categorías», and reads with the Enter key without sending the form', async () => {
    const { api, user } = arrange();
    const dialog = await openDialog(user);
    await user.click(within(dialog).getByRole('radio', { name: IMPORT_TEXTS.sourceFile }));
    expect(within(dialog).getByText(IMPORT_TEXTS.needFile)).toBeVisible();

    await user.type(
      within(dialog).getByRole('textbox', { name: IMPORT_TEXTS.file }),
      'D:\\modelos\\lab.onnx {Enter}',
    );

    await within(dialog).findByRole('combobox', { name: IMPORT_TEXTS.mappingLabel('animal') });
    expect(declarationsSent(api)).toEqual([]);
    expect(within(dialog).queryByRole('alert')).toBeNull();
    expect(callsOf(api, '/models/list_proposed_category_mappings')).toEqual([
      {
        ml_practitioner: MEMBER,
        model_to_import: {
          public_source: null,
          weights_file: 'D:\\modelos\\lab.onnx',
          model_name: '',
          model_version: '',
          model_size: '',
        },
        job: FIELDS.observationType,
      },
    ]);
  });

  it('reads nothing when she presses Enter in an empty path', async () => {
    const { api, user } = arrange();
    const dialog = await openDialog(user);
    await user.click(within(dialog).getByRole('radio', { name: IMPORT_TEXTS.sourceFile }));

    await user.type(within(dialog).getByRole('textbox', { name: IMPORT_TEXTS.file }), '  {Enter}');

    expect(within(dialog).getByText(IMPORT_TEXTS.needFile)).toBeVisible();
    expect(callsOf(api, '/models/list_proposed_category_mappings')).toEqual([]);
  });

  it('counts a path that the Enter key read as read, whatever spaces she typed around it', async () => {
    const { user } = arrange();
    const dialog = await openDialog(user);
    await user.click(within(dialog).getByRole('radio', { name: IMPORT_TEXTS.sourceFile }));
    await user.type(
      within(dialog).getByRole('textbox', { name: IMPORT_TEXTS.file }),
      'D:\\modelos\\lab.onnx {Enter}',
    );
    await within(dialog).findByRole('combobox', { name: IMPORT_TEXTS.mappingLabel('animal') });

    await send(user, dialog);

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      'Falta completar: el nombre, la versión, el tamaño, la procedencia y la licencia.',
    );
  });

  it('drops the lines when she edits the path, and asks her to read the new one', async () => {
    const { api, user } = arrange();
    const dialog = await openDialog(user);
    await readFile(user, dialog, 'D:\\modelos\\lab.onnx');
    await within(dialog).findByRole('combobox', { name: IMPORT_TEXTS.mappingLabel('animal') });

    await user.type(within(dialog).getByRole('textbox', { name: IMPORT_TEXTS.file }), 'x');

    expect(
      within(dialog).queryByRole('combobox', { name: IMPORT_TEXTS.mappingLabel('animal') }),
    ).toBeNull();
    expect(within(dialog).getByText(IMPORT_TEXTS.needFile)).toBeVisible();
    await send(user, dialog);
    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      'la lectura de las categorías del archivo',
    );
    expect(declarationsSent(api)).toEqual([]);
  });

  it('forgets her corrections when she reads another path', async () => {
    const { user } = arrange();
    const dialog = await openDialog(user);
    await readFile(user, dialog, 'D:\\modelos\\lab.onnx');
    await within(dialog).findByRole('combobox', { name: IMPORT_TEXTS.mappingLabel('vehicle') });
    await pick(user, dialog, IMPORT_TEXTS.mappingLabel('vehicle'), 'animal, sin especie');

    await user.type(within(dialog).getByRole('textbox', { name: IMPORT_TEXTS.file }), 'x');
    await user.click(within(dialog).getByRole('button', { name: IMPORT_TEXTS.readFile }));

    expect(
      await within(dialog).findByRole('combobox', { name: IMPORT_TEXTS.mappingLabel('vehicle') }),
    ).toHaveTextContent('vehículo');
  });

  it('keeps «Leer categorías» off while no path is typed, and never mixes a file with a public model', async () => {
    const { user } = arrange();
    const dialog = await openDialog(user);
    await pick(user, dialog, IMPORT_TEXTS.publicSource, MEGA_OPTION);

    await user.click(within(dialog).getByRole('radio', { name: IMPORT_TEXTS.sourceFile }));

    expect(within(dialog).getByRole('button', { name: IMPORT_TEXTS.readFile })).toBeDisabled();
    expect(within(dialog).getByRole('textbox', { name: IMPORT_TEXTS.name })).toHaveValue('');
    expect(within(dialog).queryByRole('combobox', { name: IMPORT_TEXTS.publicSource })).toBeNull();
  });
});

describe('reads that fail and refusals of the import', () => {
  it('words a failed read of the fields and reads again when she asks', async () => {
    const api = importApi().answer('/annotation/list_target_fields', refusal(403));
    const { user } = arrange(api);
    const dialog = await openDialog(user);
    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      'Tu rol no permite importar modelos',
    );

    api.answer('/annotation/list_target_fields', done([...TARGET_FIELDS]));
    await user.click(within(dialog).getByRole('button', { name: IMPORT_TEXTS.retry }));

    expect(await within(dialog).findByRole('combobox', { name: IMPORT_TEXTS.job })).toBeVisible();
  });

  it('says so when the model has no category that PACHA can propose a value for', async () => {
    const { user } = arrange(
      importApi().answer('/models/list_proposed_category_mappings', done([])),
    );
    const dialog = await openDialog(user);

    await pick(user, dialog, IMPORT_TEXTS.publicSource, MEGA_OPTION);

    expect(await within(dialog).findByText(IMPORT_TEXTS.noLines)).toBeVisible();
  });

  it('says that the table holds no public model, and offers the file', async () => {
    const { user } = arrange(importApi().answer('/models/list_public_models', done([])));
    const dialog = await openDialog(user);

    expect(await within(dialog).findByText(IMPORT_TEXTS.publicNone)).toBeVisible();
    expect(within(dialog).getByRole('radio', { name: IMPORT_TEXTS.sourceFile })).toBeVisible();
  });

  it('words a failed read of the proposals and of the values', async () => {
    const { user } = arrange(
      importApi().answer('/models/list_proposed_category_mappings', refusal(503)),
    );
    const dialog = await openDialog(user);

    await pick(user, dialog, IMPORT_TEXTS.publicSource, MEGA_OPTION);

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      'PACHA no puede leer esto ahora.',
    );
  });

  it.each([
    [403, IMPORT_FAILURES.role],
    [404, IMPORT_FAILURES.unknown],
    [422, IMPORT_FAILURES.input],
    [503, IMPORT_FAILURES.unavailable],
    [507, IMPORT_FAILURES.cloud],
  ])('keeps the form open and words an import refused with %i', async (status, text) => {
    const { user } = arrange(importApi().answer('/models/import_external_model', refusal(status)));
    const dialog = await openDialog(user);
    await fillPublicDetector(user, dialog);

    await send(user, dialog);

    expect(await within(dialog).findByText(text)).toBeVisible();
    expect(screen.getByRole('dialog', { name: IMPORT_TEXTS.title })).toBeVisible();
  });

  it('words a refusal that names a registered model but carries another status as a refusal', async () => {
    const { user } = arrange(
      importApi().answer('/models/import_external_model', refusal(503, 'ModelAlreadyRegistered')),
    );
    const dialog = await openDialog(user);
    await fillPublicDetector(user, dialog);

    await send(user, dialog);

    expect(await within(dialog).findByText(IMPORT_FAILURES.unavailable)).toBeVisible();
    expect(screen.queryByRole('dialog', { name: 'Ya está registrado' })).toBeNull();
  });

  it('words an import that no core received', async () => {
    const { user } = arrange(
      importApi().answer('/models/import_external_model', { outcome: 'core-unavailable' }),
    );
    const dialog = await openDialog(user);
    await fillPublicDetector(user, dialog);

    await send(user, dialog);

    expect(await within(dialog).findByText(IMPORT_FAILURES.noCore)).toBeVisible();
  });

  it('says that the model is registered when only the summary cannot be read, and reads it again', async () => {
    const api = importApi().answer('/models/get_model_summary', refusal(503));
    const { user } = arrange(api);
    const dialog = await openDialog(user);
    await fillPublicDetector(user, dialog);
    await send(user, dialog);

    const registered = await screen.findByRole('dialog', {
      name: 'MegaDetector v6 está registrado',
    });
    expect(await within(registered).findByText(REGISTERED_TEXTS.failed)).toBeVisible();
    api.answer('/models/get_model_summary', done(DETECTOR_SUMMARY));
    await user.click(within(registered).getByRole('button', { name: REGISTERED_TEXTS.retry }));

    expect(await within(registered).findByText('Registrado')).toBeVisible();
  });
});

describe('while the import runs', () => {
  it('sends once, keeps the dialog open and turns off «Cancelar» until the core answers', async () => {
    const api = importApi();
    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    const call = api.call.bind(api);
    api.call = (async (path: string, input: unknown) => {
      if (path === '/models/import_external_model') {
        await gate;
      }
      return call(path as never, input as never);
    }) as typeof api.call;
    const { user } = arrange(api);
    const dialog = await openDialog(user);
    await fillPublicDetector(user, dialog);

    await send(user, dialog);
    await send(user, dialog);
    await user.type(within(dialog).getByRole('textbox', { name: IMPORT_TEXTS.licence }), '{Enter}');
    await user.keyboard('{Escape}');

    expect(within(dialog).getByRole('button', { name: IMPORT_TEXTS.cancel })).toBeDisabled();
    expect(screen.getByRole('dialog', { name: IMPORT_TEXTS.title })).toBeVisible();
    release();
    await screen.findByRole('dialog', { name: 'MegaDetector v6 está registrado' });
    expect(declarationsSent(api)).toHaveLength(1);
  });
});

describe('an organisation without a field for a model', () => {
  it('says that no field exists, and still lets her cancel', async () => {
    const { user } = arrange(importApi().answer('/annotation/list_target_fields', done([])));
    const dialog = await openDialog(user);

    expect(await within(dialog).findByText(IMPORT_TEXTS.noJobs)).toBeVisible();
    await user.click(within(dialog).getByRole('button', { name: IMPORT_TEXTS.cancel }));

    expect(screen.queryByRole('dialog')).toBeNull();
  });
});
