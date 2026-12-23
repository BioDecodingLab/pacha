/**
 * Component tests of the refusals and warnings of the import of an external model against a fake
 * core, one group for each of the exceptions E1, E3 to E7 and E11 of UC-28.
 */

import { screen, waitFor, within } from '@testing-library/react';
import type { UserEvent } from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import {
  done,
  FIELDS,
  GPU_LACKING,
  importApi,
  JOB_VALUES,
  PROPOSALS,
  PUBLIC_MODELS,
  refusal,
  TYPE_FIELD,
  VALUES,
} from './import-fixtures.ts';
import {
  arrange,
  callsOf,
  declarationsSent,
  fillPublicDetector,
  holdRead,
  openDialog,
  pick,
  send,
  SPECIES_OPTION,
  installBrowserStandIns,
} from '../../testing/import-harness.tsx';
import {
  CHECK_FAILURES,
  IMPORT_FAILURES,
  IMPORT_TEXTS,
  REFUSAL_TEXTS,
  WARNING_FAILURES,
} from './import-texts.ts';

installBrowserStandIns();

const IMPORT = '/models/import_external_model';
const NC = 'CC BY-NC 4.0';
const LABEL = 'MegaDetector v6 · compacto';
// The title of the registered model leaves out the size, as frame 885:114890 draws it.
const REGISTERED = 'MegaDetector v6 está registrado';
const HARDWARE_SENTENCE =
  'MegaDetector v6 · compacto está pensado para una GPU, que esta computadora no tiene. En esta computadora tardaría unas 3 veces lo que tarda MegaDetector v6 compacto en 1 000 archivos.';

const restricted = (api: FakeLocalApi = importApi()): FakeLocalApi =>
  api.answer('/models/get_licence_restriction', done(['ForbidsCommercialUse']));

const lackingGpu = (api: FakeLocalApi = importApi()): FakeLocalApi =>
  api.answer('/models/get_hardware_need', done(GPU_LACKING));

async function sendFilled(
  api: FakeLocalApi,
  licence = 'MIT',
): Promise<{ api: FakeLocalApi; user: UserEvent; dialog: HTMLElement }> {
  const { user } = arrange(api);
  const dialog = await openDialog(user);
  await fillPublicDetector(user, dialog, licence);
  await send(user, dialog);
  return { api, user, dialog };
}

const licenceField = (dialog: HTMLElement): HTMLElement =>
  within(dialog).getByRole('textbox', { name: IMPORT_TEXTS.licence });

const button = (dialog: HTMLElement, name: string): HTMLElement =>
  within(dialog).getByRole('button', { name });

// What each import carried about the warnings.
function sent(api: FakeLocalApi): { warning_confirmed: boolean; accepted: string[] }[] {
  return callsOf(api, IMPORT).map((input) => {
    const call = input as {
      warning_confirmed: boolean;
      declaration: { accepted_warnings: string[] };
    };
    return {
      warning_confirmed: call.warning_confirmed,
      accepted: call.declaration.accepted_warnings,
    };
  });
}

// Most tests of this file walk the import: they fill its dialog and send it. The longest walk
// takes about 0.9 s alone. Rule 10 of docs/testing.md gives a longer limit to a walk of 0.8 s or
// more alone, because the node's parallel checks can slow it past vitest's default of 5 s. Each
// test of this file may therefore run for up to 20 s, so the file's next walk has the limit too.
// The waits keep testing-library's 1 s, and a walk that hangs still fails (D-1119).
const WALK = { timeout: 20_000 };

describe('a restrictive or unknown licence (UC-28 E3)', WALK, () => {
  it('warns, shows the licence and sends nothing until she confirms', async () => {
    const { api, dialog } = await sendFilled(restricted(), NC);

    expect(await within(dialog).findByText(IMPORT_TEXTS.licenceWarning)).toBeVisible();
    expect(within(dialog).getByRole('alert')).toHaveTextContent(IMPORT_TEXTS.licenceWarning);
    expect(licenceField(dialog)).toHaveValue(NC);
    expect(licenceField(dialog)).toHaveAccessibleDescription(
      'La licencia prohíbe el uso comercial.',
    );
    expect(button(dialog, IMPORT_TEXTS.submitLocal)).toBeVisible();
    expect(within(dialog).getByRole('group', { name: IMPORT_TEXTS.warningsLabel })).toHaveFocus();
    expect(callsOf(api, IMPORT)).toEqual([]);
    expect(callsOf(api, '/models/get_licence_restriction')).toEqual([
      expect.objectContaining({ licence: NC }),
    ]);
  });

  it.each([
    [['Unknown'], 'PACHA no conoce esta licencia.'],
    [
      ['ForbidsRedistribution', 'ForbidsCommercialUse'],
      'La licencia prohíbe redistribuirlo y prohíbe el uso comercial.',
    ],
  ] as const)('words the answer %j of the core', async (restrictions, sentence) => {
    const { dialog } = await sendFilled(
      importApi().answer('/models/get_licence_restriction', done([...restrictions])),
    );

    await within(dialog).findByText(IMPORT_TEXTS.licenceWarning);

    expect(licenceField(dialog)).toHaveAccessibleDescription(sentence);
  });

  it('registers for local use only when she presses the button again', async () => {
    const { api, user, dialog } = await sendFilled(restricted(), NC);
    await within(dialog).findByText(IMPORT_TEXTS.licenceWarning);

    await send(user, dialog, IMPORT_TEXTS.submitLocal);
    await screen.findByRole('dialog', { name: REGISTERED });
    expect(sent(api)).toEqual([{ warning_confirmed: true, accepted: ['LicenceRestricted'] }]);
    expect(callsOf(api, '/models/get_licence_restriction')).toHaveLength(1);
  });

  it('withdraws the warning when she changes the licence, and reads the new one', async () => {
    const { api, user, dialog } = await sendFilled(restricted(), NC);
    await within(dialog).findByText(IMPORT_TEXTS.licenceWarning);

    await user.type(licenceField(dialog), ' ');
    expect(within(dialog).queryByText(IMPORT_TEXTS.licenceWarning)).not.toBeNull();
    await user.type(licenceField(dialog), 'x');

    expect(within(dialog).queryByText(IMPORT_TEXTS.licenceWarning)).toBeNull();
    await send(user, dialog);
    await within(dialog).findByText(IMPORT_TEXTS.licenceWarning);
    expect(callsOf(api, '/models/get_licence_restriction')).toHaveLength(2);
    expect(callsOf(api, IMPORT)).toEqual([]);
  });

  it('leaves the focus in the field when she types the old licence again', async () => {
    const { user, dialog } = await sendFilled(restricted(), NC);
    await within(dialog).findByText(IMPORT_TEXTS.licenceWarning);

    await user.type(licenceField(dialog), 'x{Backspace}');

    expect(within(dialog).queryByText(IMPORT_TEXTS.licenceWarning)).toBeNull();
    expect(licenceField(dialog)).toHaveFocus();
  });

  it('asks again for a licence that she typed while the old one was read', async () => {
    const api = restricted();
    const release = holdRead(api, '/models/get_licence_restriction', () => true);
    const { user, dialog } = await sendFilled(api, NC);

    await user.type(licenceField(dialog), ' SA');
    release();
    await waitFor(() => {
      expect(button(dialog, IMPORT_TEXTS.submit)).not.toHaveAttribute('aria-busy');
    });

    expect(within(dialog).queryByText(IMPORT_TEXTS.licenceWarning)).toBeNull();
    await send(user, dialog);
    await within(dialog).findByText(IMPORT_TEXTS.licenceWarning);
    expect(callsOf(api, '/models/get_licence_restriction')).toEqual([
      expect.objectContaining({ licence: NC }),
      expect.objectContaining({ licence: `${NC} SA` }),
    ]);
    expect(callsOf(api, IMPORT)).toEqual([]);
  });

  it('keeps the warning when she changes a line of the mapping', async () => {
    const { user, dialog } = await sendFilled(restricted(), NC);
    await within(dialog).findByText(IMPORT_TEXTS.licenceWarning);

    await pick(user, dialog, IMPORT_TEXTS.mappingLabel('person'), 'animal, sin especie');

    expect(button(dialog, IMPORT_TEXTS.submitLocal)).toBeVisible();
  });

  it('does not confirm with the second click of a double click', async () => {
    const { api, user } = arrange(restricted());
    const dialog = await openDialog(user);
    await fillPublicDetector(user, dialog, NC);

    await user.dblClick(button(dialog, IMPORT_TEXTS.submit));

    await within(dialog).findByText(IMPORT_TEXTS.licenceWarning);
    expect(callsOf(api, IMPORT)).toEqual([]);
  });

  it('keeps «Cancelar» off and sends no second read while the warnings are read', async () => {
    const api = restricted();
    const release = holdRead(api, '/models/get_hardware_need', () => true);
    const { user, dialog } = await sendFilled(api, NC);

    expect(button(dialog, IMPORT_TEXTS.cancel)).toBeDisabled();
    await send(user, dialog);
    release();

    await within(dialog).findByText(IMPORT_TEXTS.licenceWarning);
    expect(callsOf(api, '/models/get_licence_restriction')).toHaveLength(1);
  });
});

describe('hardware that this computer lacks (UC-28 E4)', WALK, () => {
  it('says what the model needs and how slowly it would run, then waits', async () => {
    const { api, dialog } = await sendFilled(lackingGpu());

    expect(await within(dialog).findByText(HARDWARE_SENTENCE)).toBeVisible();
    expect(within(dialog).getByRole('alert')).toHaveTextContent(HARDWARE_SENTENCE);
    expect(callsOf(api, '/models/get_hardware_need')).toEqual([
      expect.objectContaining({ model_to_import: PUBLIC_MODELS[0] }),
    ]);
    expect(within(dialog).queryByText(IMPORT_TEXTS.licenceWarning)).toBeNull();
    expect(licenceField(dialog)).not.toHaveAccessibleDescription();
    expect(button(dialog, IMPORT_TEXTS.submitConfirmed)).toBeVisible();
    expect(callsOf(api, IMPORT)).toEqual([]);
  });

  it('continues the import once she confirms', async () => {
    const { api, user, dialog } = await sendFilled(lackingGpu());
    await within(dialog).findByText(HARDWARE_SENTENCE);

    await send(user, dialog, IMPORT_TEXTS.submitConfirmed);

    await screen.findByRole('dialog', { name: REGISTERED });
    expect(sent(api)).toEqual([{ warning_confirmed: true, accepted: ['HardwareLacking'] }]);
  });

  it('sends both confirmations for a model with both warnings', async () => {
    const { api, user, dialog } = await sendFilled(lackingGpu(restricted()), NC);
    await within(dialog).findByText(HARDWARE_SENTENCE);

    await send(user, dialog, IMPORT_TEXTS.submitLocal);

    await screen.findByRole('dialog', { name: REGISTERED });
    expect(sent(api)).toEqual([
      { warning_confirmed: true, accepted: ['LicenceRestricted', 'HardwareLacking'] },
    ]);
  });

  it('withdraws the warning when she chooses another model', async () => {
    const { user, dialog } = await sendFilled(lackingGpu());
    await within(dialog).findByText(HARDWARE_SENTENCE);

    await pick(user, dialog, IMPORT_TEXTS.publicSource, SPECIES_OPTION);

    expect(within(dialog).queryByText(HARDWARE_SENTENCE)).toBeNull();
    expect(button(dialog, IMPORT_TEXTS.submit)).toBeVisible();
  });
});

describe('a warning that PACHA cannot read (UC-28 E3 and E4)', WALK, () => {
  it.each([
    ['/models/get_licence_restriction', 503, WARNING_FAILURES.unavailable],
    ['/models/get_hardware_need', 501, WARNING_FAILURES.notBuilt],
  ] as const)('stops the import when %s answers %i', async (path, status, words) => {
    const { api, dialog } = await sendFilled(importApi().answer(path, refusal(status)));

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(words);
    expect(callsOf(api, IMPORT)).toEqual([]);
  });
});

describe('declining a warning (UC-28 E11)', WALK, () => {
  it('registers nothing and sends nothing that would keep weights', async () => {
    const { api, user, dialog } = await sendFilled(lackingGpu(restricted()), NC);
    await within(dialog).findByText(HARDWARE_SENTENCE);

    await user.click(button(dialog, IMPORT_TEXTS.cancel));

    expect(screen.queryByRole('dialog')).toBeNull();
    expect(callsOf(api, IMPORT)).toEqual([]);
  });
});

describe('a model that PACHA cannot run or a category unmapped (UC-28 E1)', WALK, () => {
  const refusedAs = (
    exception: string,
    failures: { reason: string; model_category: string | null }[],
  ): FakeLocalApi =>
    importApi()
      .answer(IMPORT, refusal(409, exception))
      .answer('/models/list_validation_failures', done(failures as never));

  it('says that it is no model PACHA can run, and returns to step 1 with the draft', async () => {
    const { api, user } = await sendFilled(
      refusedAs('ModelNotRunnable', [{ reason: 'NotRunnableModel', model_category: null }]),
    );

    const notice = await screen.findByRole('dialog', { name: REFUSAL_TEXTS.notRunnable });
    expect(within(notice).getByText(REFUSAL_TEXTS.notRunnableText(LABEL))).toBeVisible();
    expect(button(notice, REFUSAL_TEXTS.back)).toHaveFocus();
    expect(within(notice).queryByRole('button', { name: IMPORT_TEXTS.close })).toBeNull();
    expect(callsOf(api, '/models/list_validation_failures')).toEqual([
      expect.objectContaining({ declaration: declarationsSent(api)[0] }),
    ]);

    await user.click(button(notice, REFUSAL_TEXTS.back));

    const form = await screen.findByRole('dialog', { name: IMPORT_TEXTS.title });
    expect(licenceField(form)).toHaveValue('MIT');
    expect(within(form).getByRole('radio', { name: IMPORT_TEXTS.sourcePublic })).toHaveFocus();
  });

  const noList = [
    ['names no failure', done<'/models/list_validation_failures'>([])],
    ['cannot be read', refusal<'/models/list_validation_failures'>(503)],
  ] as const;

  it.each(noList)('says that the model cannot run when the list %s', async (_case, answer) => {
    await sendFilled(
      importApi()
        .answer(IMPORT, refusal(409, 'ModelNotRunnable'))
        .answer('/models/list_validation_failures', answer),
    );

    const notice = await screen.findByRole('dialog', { name: REFUSAL_TEXTS.notRunnable });
    expect(within(notice).getByText(REFUSAL_TEXTS.notRunnableText(LABEL))).toBeVisible();
  });

  it.each(noList)('says that categories are unmapped when the list %s', async (_case, answer) => {
    await sendFilled(
      importApi()
        .answer(IMPORT, refusal(409, 'CategoryUnmapped'))
        .answer('/models/list_validation_failures', answer),
    );

    const notice = await screen.findByRole('dialog', { name: REFUSAL_TEXTS.severalUnmapped });
    expect(within(notice).getByText(REFUSAL_TEXTS.unreadText)).toBeVisible();
  });

  it('asks the core nothing while the categories could not be read', async () => {
    const api = importApi().answer('/models/list_proposed_category_mappings', refusal(501));
    const { user } = arrange(api);
    const dialog = await openDialog(user);
    await pick(user, dialog, IMPORT_TEXTS.publicSource, /MegaDetector/u);
    await user.type(licenceField(dialog), 'MIT');

    await send(user, dialog);

    expect(
      await within(dialog).findByText('Falta completar: las categorías del modelo.'),
    ).toBeVisible();
    expect(callsOf(api, '/models/list_validation_failures')).toEqual([]);
  });

  it.each([
    [['person'], REFUSAL_TEXTS.oneUnmapped],
    [['person', 'vehicle'], REFUSAL_TEXTS.severalUnmapped],
  ])('lists the categories %j without a value', async (categories, title) => {
    await sendFilled(
      refusedAs(
        'CategoryUnmapped',
        categories.map((name) => ({ reason: 'CategoryUnmapped', model_category: name })),
      ),
    );

    const notice = await screen.findByRole('dialog', { name: title });
    expect(
      within(notice)
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual(categories);
    expect(within(notice).getByText(REFUSAL_TEXTS.unmappedText)).toBeVisible();
  });

  async function sendFileWithoutCategories(
    api: FakeLocalApi,
    path = 'D:\\fotos\\fotos.zip',
  ): Promise<{ dialog: HTMLElement; user: UserEvent }> {
    api
      .answer('/models/list_proposed_category_mappings', done([]))
      .answer('/models/list_unmatched_categories', done([]));
    const { user } = arrange(api);
    const dialog = await openDialog(user);
    await user.click(within(dialog).getByRole('radio', { name: IMPORT_TEXTS.sourceFile }));
    await user.type(
      within(dialog).getByRole('textbox', { name: IMPORT_TEXTS.file }),
      `${path}{Enter}`,
    );
    for (const [label, text] of [
      [IMPORT_TEXTS.name, 'Lab'],
      [IMPORT_TEXTS.version, '1'],
      [IMPORT_TEXTS.size, 'base'],
      [IMPORT_TEXTS.provenance, 'Laboratorio'],
      [IMPORT_TEXTS.licence, 'MIT'],
    ] as const) {
      await user.type(within(dialog).getByRole('textbox', { name: label }), text);
    }
    await within(dialog).findByText(IMPORT_TEXTS.noLines);
    await send(user, dialog);
    return { dialog, user };
  }

  it.each(['D:\\fotos\\fotos.zip', '/home/demo/fotos.zip'])(
    'asks the core why %s gives no category, and names the file',
    async (path) => {
      const api = importApi().answer(
        '/models/list_validation_failures',
        done([{ reason: 'NotRunnableModel', model_category: null }]),
      );

      await sendFileWithoutCategories(api, path);

      const notice = await screen.findByRole('dialog', { name: REFUSAL_TEXTS.notRunnable });
      expect(within(notice).getByText(REFUSAL_TEXTS.notRunnableText('fotos.zip'))).toBeVisible();
      expect(callsOf(api, IMPORT)).toEqual([]);
      expect(callsOf(api, '/models/list_validation_failures')).toEqual([
        expect.objectContaining({
          declaration: expect.objectContaining({ mapping: [] }) as unknown,
        }),
      ]);
    },
  );

  it('keeps «Cancelar» off while the core checks a model without categories', async () => {
    const api = importApi().answer('/models/list_validation_failures', done([]));
    const release = holdRead(api, '/models/list_validation_failures', () => true);

    const { dialog } = await sendFileWithoutCategories(api);

    expect(button(dialog, IMPORT_TEXTS.cancel)).toBeDisabled();
    release();
    expect(await within(dialog).findByText(IMPORT_FAILURES.noCategories)).toBeVisible();
  });

  it('keeps the form and says why when the check of a file without categories fails', async () => {
    const api = importApi().answer('/models/list_validation_failures', refusal(503));

    const { dialog } = await sendFileWithoutCategories(api);

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(CHECK_FAILURES.unavailable);
    expect(screen.getByRole('dialog')).toHaveAccessibleName(IMPORT_TEXTS.title);
    expect(callsOf(api, IMPORT)).toEqual([]);
  });

  it('keeps the form when the core finds nothing wrong with a model without categories', async () => {
    const api = importApi().answer('/models/list_validation_failures', done([]));

    const { dialog } = await sendFileWithoutCategories(api);

    expect(await within(dialog).findByText(IMPORT_FAILURES.noCategories)).toBeVisible();
    expect(callsOf(api, IMPORT)).toEqual([]);
  });
});

describe('a category that names a value the organisation lacks (UC-28 E5)', WALK, () => {
  const withUnmatched = (): FakeLocalApi =>
    importApi().answer('/models/list_unmatched_categories', done(['Pudu mephistophiles']));
  const PUDU = IMPORT_TEXTS.mappingLabel('Pudu mephistophiles');

  it('lists it with an empty line, and imports with the value she maps it to', async () => {
    const api = withUnmatched();
    const { user } = await sendFilled(api);

    const notice = await screen.findByRole('dialog', { name: REFUSAL_TEXTS.missingSpecies });
    expect(within(notice).getByText('Pudu mephistophiles')).toBeVisible();
    expect(within(notice).getByText(REFUSAL_TEXTS.unmatchedText(TYPE_FIELD.name))).toBeVisible();
    expect(within(notice).getByText(REFUSAL_TEXTS.addValue)).toBeVisible();
    expect(callsOf(api, IMPORT)).toEqual([]);

    await user.click(button(notice, REFUSAL_TEXTS.back));
    const form = await screen.findByRole('dialog', { name: IMPORT_TEXTS.title });
    await waitFor(() => {
      expect(within(form).getByRole('combobox', { name: PUDU })).toBeVisible();
    });
    await pick(user, form, PUDU, 'animal, sin especie');
    await send(user, form);

    await screen.findByRole('dialog', { name: REGISTERED });
    expect(declarationsSent(api)[0]?.mapping).toEqual([
      ...PROPOSALS,
      { model_category: 'Pudu mephistophiles', mapped_value: VALUES.noSpecies },
    ]);
    expect(callsOf(api, '/models/list_unmatched_categories')[0]).toEqual(
      expect.objectContaining({ job: FIELDS.observationType }),
    );
  });

  it('speaks of a value when the field holds no species', async () => {
    const values = JOB_VALUES.filter((value) => value.scientific_name === null);

    await sendFilled(withUnmatched().answer('/annotation/list_job_values', done([...values])));

    expect(await screen.findByRole('dialog', { name: REFUSAL_TEXTS.missingValue })).toBeVisible();
  });

  it.each([
    [
      'the licence',
      async (user: UserEvent, dialog: HTMLElement) => {
        await user.clear(licenceField(dialog));
      },
      'Falta completar: la licencia y el valor de cada categoría.',
    ],
    [
      'the dataset version',
      async (user: UserEvent, dialog: HTMLElement) => {
        await user.click(within(dialog).getByRole('radio', { name: IMPORT_TEXTS.learnedYes }));
      },
      'Falta completar: el valor de cada categoría y la versión del conjunto.',
    ],
  ] as const)(
    'names what is missing instead while %s is missing too',
    async (_case, leaveOut, sentence) => {
      const { user } = arrange(withUnmatched());
      const dialog = await openDialog(user);
      await fillPublicDetector(user, dialog);
      await leaveOut(user, dialog);

      await send(user, dialog);

      expect(await within(dialog).findByText(sentence)).toBeVisible();
      expect(screen.getByRole('dialog')).toHaveAccessibleName(IMPORT_TEXTS.title);
    },
  );

  it('lists no category that she has mapped when another line is still empty', async () => {
    const api = withUnmatched().answer(
      '/models/list_proposed_category_mappings',
      done([{ model_category: 'ciervo', mapped_value: VALUES.retired }]),
    );
    const { user } = arrange(api);
    const dialog = await openDialog(user);
    await pick(user, dialog, IMPORT_TEXTS.publicSource, /MegaDetector/u);
    await user.type(licenceField(dialog), 'MIT');
    await pick(user, dialog, PUDU, 'animal, sin especie');

    await send(user, dialog);

    expect(
      await within(dialog).findByText('Falta completar: el valor de cada categoría.'),
    ).toBeVisible();
    expect(screen.getByRole('dialog')).toHaveAccessibleName(IMPORT_TEXTS.title);
  });

  it('fails the read of the categories when the unmatched ones cannot be read', async () => {
    const { user } = arrange(importApi().answer('/models/list_unmatched_categories', refusal(501)));
    const dialog = await openDialog(user);
    await pick(user, dialog, IMPORT_TEXTS.publicSource, /MegaDetector/u);

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      'todavía no está construida',
    );
    expect(within(dialog).queryByRole('combobox', { name: PUDU })).toBeNull();
  });
});

describe('a store without room for the weights (UC-28 E6)', WALK, () => {
  const full = (): FakeLocalApi =>
    importApi().answer(IMPORT, refusal(409, 'NoRoomForModelWeights'));

  it('says the size and the free room, registers nothing and ends the import', async () => {
    const { api, user } = await sendFilled(
      full().answer('/models/get_weights_room', done({ weights_size: 224.2, free_room: 224.1 })),
    );

    const notice = await screen.findByRole('dialog', { name: REFUSAL_TEXTS.noRoom });
    expect(
      within(notice).getByText(
        `Los pesos de ${LABEL} ocupan 225 MB y esta computadora tiene 224 MB libres. PACHA no registró nada.`,
      ),
    ).toBeVisible();
    expect(callsOf(api, '/models/get_weights_room')).toEqual([
      expect.objectContaining({ model_to_import: PUBLIC_MODELS[0] }),
    ]);
    expect(button(notice, REFUSAL_TEXTS.understood)).toHaveFocus();
    await user.click(button(notice, REFUSAL_TEXTS.understood));
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('says that the model does not fit when the sizes cannot be read', async () => {
    await sendFilled(full().answer('/models/get_weights_room', refusal(501)));

    const notice = await screen.findByRole('dialog', { name: REFUSAL_TEXTS.noRoom });
    expect(
      within(notice).getByText(`${LABEL} no cabe en esta computadora. PACHA no registró nada.`),
    ).toBeVisible();
  });
});

describe('a download that fails or arrives damaged (UC-28 E7)', WALK, () => {
  const TITLE = REFUSAL_TEXTS.downloadTitle('MegaDetector v6');
  const stopped = (
    fault: 'DownloadFailed' | 'FileDamaged' = 'DownloadFailed',
    api: FakeLocalApi = importApi(),
  ): FakeLocalApi =>
    api
      .answer(IMPORT, refusal(503, 'ModelSourceUnavailable'))
      .answer(
        '/models/get_download_outcome',
        done({ download_fault: fault, received: 140_000_000, expected: 224_000_000 }),
      );

  it.each([
    ['DownloadFailed', 'La descarga se detuvo en 140 MB de 224 MB.'],
    ['FileDamaged', 'El archivo llegó dañado: llegaron 140 MB de 224 MB.'],
  ] as const)('says how much arrived after %s', async (fault, words) => {
    const { api } = await sendFilled(stopped(fault));

    const notice = await screen.findByRole('dialog', { name: TITLE });
    expect(callsOf(api, '/models/get_download_outcome')).toEqual([
      expect.objectContaining({ model_to_import: PUBLIC_MODELS[0] }),
    ]);
    expect(
      within(notice).getByText(`${words} PACHA no registró nada. Puedes importarlo otra vez.`),
    ).toBeVisible();
    expect(button(notice, REFUSAL_TEXTS.again)).toHaveFocus();
  });

  it('imports again with the same declaration and the same confirmations', async () => {
    const api = stopped('DownloadFailed', restricted());
    const { user, dialog } = await sendFilled(api, NC);
    await within(dialog).findByText(IMPORT_TEXTS.licenceWarning);
    await send(user, dialog, IMPORT_TEXTS.submitLocal);
    const notice = await screen.findByRole('dialog', { name: TITLE });
    api.answer(IMPORT, done(undefined));

    await user.click(button(notice, REFUSAL_TEXTS.again));

    await screen.findByRole('dialog', { name: REGISTERED });
    expect(declarationsSent(api)[1]).toEqual(declarationsSent(api)[0]);
    expect(sent(api)[1]).toEqual({ warning_confirmed: true, accepted: ['LicenceRestricted'] });
    expect(callsOf(api, '/models/get_licence_restriction')).toHaveLength(1);
  });

  it('sends one retry and keeps «Cancelar» off while it runs', async () => {
    const api = stopped();
    const { user } = await sendFilled(api);
    const notice = await screen.findByRole('dialog', { name: TITLE });
    api.answer(IMPORT, done(undefined));
    const release = holdRead(api, IMPORT, () => true);

    await user.click(button(notice, REFUSAL_TEXTS.again));
    await user.click(button(notice, REFUSAL_TEXTS.again));

    expect(button(notice, REFUSAL_TEXTS.cancel)).toBeDisabled();
    release();
    await screen.findByRole('dialog', { name: REGISTERED });
    expect(callsOf(api, IMPORT)).toHaveLength(2);
  });

  it('returns to the form with the reason when the next try fails otherwise', async () => {
    const api = stopped();
    const { user } = await sendFilled(api);
    const notice = await screen.findByRole('dialog', { name: TITLE });
    api.answer(IMPORT, refusal(507));

    await user.click(button(notice, REFUSAL_TEXTS.again));

    const form = await screen.findByRole('dialog', { name: IMPORT_TEXTS.title });
    expect(await within(form).findByRole('alert')).toHaveTextContent(IMPORT_FAILURES.cloud);
    expect(licenceField(form)).toHaveValue('MIT');
    expect(within(form).getByRole('radio', { name: IMPORT_TEXTS.sourcePublic })).toHaveFocus();
  });

  it('returns to the form when the next try finds a warning to confirm', async () => {
    const api = stopped();
    const { user } = await sendFilled(api);
    const notice = await screen.findByRole('dialog', { name: TITLE });
    restricted(api);

    await user.click(button(notice, REFUSAL_TEXTS.again));

    const form = await screen.findByRole('dialog', { name: IMPORT_TEXTS.title });
    expect(await within(form).findByText(IMPORT_TEXTS.licenceWarning)).toBeVisible();
    expect(within(form).getByRole('group', { name: IMPORT_TEXTS.warningsLabel })).toHaveFocus();
    expect(callsOf(api, IMPORT)).toHaveLength(1);
  });

  it('ends the import with «Cancelar», and says what happened without the figures', async () => {
    const api = stopped().answer('/models/get_download_outcome', refusal(404));
    const { user } = await sendFilled(api);
    const notice = await screen.findByRole('dialog', { name: TITLE });
    expect(within(notice).getByText(REFUSAL_TEXTS.downloadUnknown)).toBeVisible();

    await user.click(button(notice, REFUSAL_TEXTS.cancel));

    expect(screen.queryByRole('dialog')).toBeNull();
    expect(callsOf(api, IMPORT)).toHaveLength(1);
  });
});
