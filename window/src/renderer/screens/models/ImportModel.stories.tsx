/**
 * The states of the import of an external model inside the models screen, with a fake core that
 * answers every read of the dialog. The journeys of `e2e/import-model.spec.ts` open these stories.
 *
 * Each story arranges its state through the dialog's own controls, as a person would, so the
 * baseline shows what the dialog draws after those acts. The dialog sits in a portal at the end of
 * the page, so the acts search the whole document.
 */

import type { Meta, StoryObj } from '@storybook/react-vite';
import { expect, screen, userEvent, within } from 'storybook/test';
import { type ReactNode, useState } from 'react';

import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import { AvatarTone } from '../../components/Avatar.tsx';
import type { PersonCardProps } from '../../components/PersonCard.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable } from '../../shell/routes.tsx';
import { storyRows } from '../../shell/story-rows.ts';
import { MEMBER } from './fixtures.ts';
import {
  DETECTOR_SUMMARY,
  done,
  FIELDS,
  GPU_LACKING,
  importApi,
  LARGE_DETECTOR,
  PUBLIC_MODELS,
  refusal,
} from './import-fixtures.ts';
import { IMPORT_TEXTS, REFUSAL_TEXTS } from './import-texts.ts';
import { Models, type ModelsProps } from './Models.tsx';

interface StoryProps extends ModelsProps {
  /** The fake core of the story. */
  readonly api: FakeLocalApi;
}

// The address of the models screen in the sidebar's group «Modelos».
const MODELS_ID = screenId('modelos');

// The sidebar's person card shows an invented ML practitioner (D-1082).
const PRACTITIONER: PersonCardProps = {
  name: 'Mario Ibarra',
  roles: 'Practicante de ML',
  tone: AvatarTone.Amber,
};

function ImportInFrame({ api, ...props }: StoryProps): ReactNode {
  // The models row draws the screen with the story's state, made once so the screen keeps its
  // state across renders; the other rows keep their own screens.
  const [routes] = useState(
    () =>
      new RouteTable(
        storyRows(MODELS_ID).map((route) =>
          route.id === MODELS_ID ? { ...route, Screen: () => <Models {...props} /> } : route,
        ),
      ),
  );
  return <ApplicationFrame routes={routes} api={api} person={PRACTITIONER} />;
}

const meta = {
  title: 'Screens/Models/Import',
  component: ImportInFrame,
  parameters: { layout: 'fullscreen' },
  args: { api: importApi(), member: MEMBER, importing: true },
  // The frame opens the screen that the address names, so each story addresses the models
  // screen and gives the address back when it ends.
  beforeEach: () => {
    window.location.hash = `#/${MODELS_ID}`;
    return () => {
      window.location.hash = '';
    };
  },
} satisfies Meta<typeof ImportInFrame>;

export default meta;

type Story = StoryObj<typeof meta>;

const MEGA_OPTION = 'Microsoft AI for Good · MegaDetector v6 · compacto';
const SPECIES_OPTION = 'Google · SpeciesNet v4 · estándar';
const LARGE_OPTION = 'Microsoft AI for Good · MegaDetector v6 · grande';
const SPECIES_FIELD = { field: FIELDS.species, name: 'Especie' };

// A public classifier that the list behind the dialog does not hold yet, so UC-28 E2 does not
// refuse it.
const CLASSIFIER_OPTION = 'Laboratorio Abierto · BosqueNet v2 · base';

// The dialog, once it is on the page.
async function theDialog(): Promise<HTMLElement> {
  return screen.findByRole('dialog', { name: IMPORT_TEXTS.title });
}

async function choose(dialog: HTMLElement, label: string, option: string): Promise<void> {
  await userEvent.click(await within(dialog).findByRole('combobox', { name: label }));
  await userEvent.click(await within(document.body).findByRole('option', { name: option }));
}

// Chooses a public model and types its licence, as frame 61:6711 shows it for the detector.
async function fillPublicModel(option: string): Promise<HTMLElement> {
  const dialog = await theDialog();
  await choose(dialog, IMPORT_TEXTS.publicSource, option);
  await userEvent.type(within(dialog).getByRole('textbox', { name: IMPORT_TEXTS.licence }), 'MIT');
  await within(dialog).findByRole('combobox', { name: IMPORT_TEXTS.mappingLabel('animal') });
  return dialog;
}

async function fillPublicDetector(): Promise<HTMLElement> {
  return fillPublicModel(MEGA_OPTION);
}

async function sendDialog(dialog: HTMLElement): Promise<void> {
  await userEvent.click(within(dialog).getByRole('button', { name: IMPORT_TEXTS.submit }));
}

// Types the file of frame 881:114357 and its data, with an invented name and a restrictive
// licence (D-1082), and reads its categories.
async function fillWeightsFile(path: string, licence: string): Promise<HTMLElement> {
  const dialog = await theDialog();
  await userEvent.click(within(dialog).getByRole('radio', { name: IMPORT_TEXTS.sourceFile }));
  await userEvent.type(
    within(dialog).getByRole('textbox', { name: IMPORT_TEXTS.file }),
    `${path}{Enter}`,
  );
  for (const [label, text] of [
    [IMPORT_TEXTS.name, 'BosqueNet'],
    [IMPORT_TEXTS.version, '1.2'],
    [IMPORT_TEXTS.size, 'base'],
    [IMPORT_TEXTS.provenance, 'Laboratorio Abierto'],
    [IMPORT_TEXTS.licence, licence],
  ] as const) {
    await userEvent.type(within(dialog).getByRole('textbox', { name: label }), text);
  }
  return dialog;
}

// A core that fails the import with the given refusal.
function refusing(status: number, exception: string): FakeLocalApi {
  return importApi().answer('/models/import_external_model', refusal(status, exception));
}

/** The models screen with the import closed, which a person opens with the button. */
export const Closed: Story = { args: { importing: false } };

/** The dialog at its start: «Público» chosen, and no model yet. */
export const Start: Story = {
  play: async () => {
    await expect(await theDialog()).toBeVisible();
  },
};

/** The public detector of frame 61:6711, with its categories mapped and its licence typed. */
export const Filled: Story = {
  play: async () => {
    await fillPublicDetector();
  },
};

/** The registered model of frame 885:114890. */
export const Registered: Story = {
  play: async () => {
    const dialog = await fillPublicDetector();
    await userEvent.click(within(dialog).getByRole('button', { name: IMPORT_TEXTS.submit }));
    await expect(
      await screen.findByRole('dialog', { name: 'MegaDetector v6 está registrado' }),
    ).toBeVisible();
  },
};

/** A classifier that names the detector whose boxes it reads (UC-28 V2). */
export const Classifier: Story = {
  play: async () => {
    const dialog = await fillPublicModel(CLASSIFIER_OPTION);
    await userEvent.click(within(dialog).getByRole('radio', { name: IMPORT_TEXTS.kindClassifier }));
    await choose(dialog, IMPORT_TEXTS.detector, 'MegaDetector v6 · compacto');
  },
};

/** The model learned from the organisation's photos, with the version that it names (UC-28 V3). */
export const LearnedFromPhotos: Story = {
  play: async () => {
    const dialog = await fillPublicDetector();
    await userEvent.click(within(dialog).getByRole('radio', { name: IMPORT_TEXTS.learnedYes }));
    await choose(dialog, IMPORT_TEXTS.datasetVersion, 'valle-2025-v2');
  },
};

/** A weights file, whose categories PACHA read from the path that she typed. */
export const WeightsFile: Story = {
  play: async () => {
    const dialog = await theDialog();
    await userEvent.click(within(dialog).getByRole('radio', { name: IMPORT_TEXTS.sourceFile }));
    await userEvent.type(
      within(dialog).getByRole('textbox', { name: IMPORT_TEXTS.file }),
      'D:\\modelos\\modelo-de-prueba.onnx{Enter}',
    );
    await within(dialog).findByRole('combobox', { name: IMPORT_TEXTS.mappingLabel('animal') });
  },
};

/** The model and its size are registered already (UC-28 E2). */
export const AlreadyRegistered: Story = {
  args: {
    api: importApi()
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
  },
  play: async () => {
    const dialog = await theDialog();
    await choose(dialog, IMPORT_TEXTS.publicSource, 'Google · SpeciesNet v4 · estándar');
    await userEvent.type(
      within(dialog).getByRole('textbox', { name: IMPORT_TEXTS.licence }),
      'Apache-2.0',
    );
    await within(dialog).findByRole('combobox', { name: IMPORT_TEXTS.mappingLabel('animal') });
    await userEvent.click(within(dialog).getByRole('button', { name: IMPORT_TEXTS.submit }));
    await expect(await screen.findByRole('dialog', { name: 'Ya está registrado' })).toBeVisible();
    await expect(await screen.findByText(/ya está registrado desde el 28 sep/u)).toBeVisible();
  },
};

/** She sent the form with items missing, and the dialog names them. */
export const Missing: Story = {
  play: async () => {
    const dialog = await theDialog();
    await userEvent.click(within(dialog).getByRole('button', { name: IMPORT_TEXTS.submit }));
    await expect(await within(dialog).findByRole('alert')).toBeVisible();
  },
};

/** The core refused the import, and the dialog stays open with its reason. */
export const Refused: Story = {
  args: { api: importApi().answer('/models/import_external_model', refusal(507)) },
  play: async () => {
    const dialog = await fillPublicDetector();
    await userEvent.click(within(dialog).getByRole('button', { name: IMPORT_TEXTS.submit }));
    await expect(
      await within(dialog).findByText(/La nube de la organización no está disponible/u),
    ).toBeVisible();
  },
};

/** The core cannot list the fields, which it has not built yet, and the dialog says so. */
export const FieldsNotBuilt: Story = {
  args: { api: importApi().answer('/annotation/list_target_fields', refusal(501)) },
  play: async () => {
    const dialog = await theDialog();
    await expect(await within(dialog).findByText(/todavía no está construida/u)).toBeVisible();
  },
};

/** A licence that keeps the model local, which she must confirm (UC-28 E3, frame 881:114357). */
export const LicenceWarning: Story = {
  args: {
    api: importApi().answer('/models/get_licence_restriction', done(['ForbidsCommercialUse'])),
  },
  play: async () => {
    const dialog = await fillWeightsFile('D:\\modelos\\bosquenet_1.2.onnx', 'CC BY-NC 4.0');
    await within(dialog).findByRole('combobox', { name: IMPORT_TEXTS.mappingLabel('animal') });
    await sendDialog(dialog);
    await expect(await within(dialog).findByText(IMPORT_TEXTS.licenceWarning)).toBeVisible();
  },
};

/** The large detector is meant for hardware that this computer lacks (UC-28 E4). */
export const HardwareWarning: Story = {
  args: {
    api: importApi()
      .answer('/models/list_public_models', done([LARGE_DETECTOR, ...PUBLIC_MODELS]))
      .answer('/models/get_hardware_need', done(GPU_LACKING))
      .answer('/models/get_model_summary', done({ ...DETECTOR_SUMMARY, model_size: 'grande' })),
  },
  play: async () => {
    const dialog = await fillPublicModel(LARGE_OPTION);
    await sendDialog(dialog);
    await expect(await within(dialog).findByText(/está pensado para una GPU/u)).toBeVisible();
  },
};

/** The file is no model that PACHA can run (UC-28 E1, frame 237:60348). */
export const NotRunnable: Story = {
  args: {
    api: importApi()
      .answer('/models/list_proposed_category_mappings', done([]))
      .answer(
        '/models/list_validation_failures',
        done([{ reason: 'NotRunnableModel', model_category: null }]),
      ),
  },
  play: async () => {
    const dialog = await fillWeightsFile('D:\\fotos\\fotos_ladera.zip', 'MIT');
    await within(dialog).findByText(IMPORT_TEXTS.noLines);
    await sendDialog(dialog);
    await expect(
      await screen.findByRole('dialog', { name: REFUSAL_TEXTS.notRunnable }),
    ).toBeVisible();
  },
};

/** A category names a species that the organisation lacks (UC-28 E5, frame 237:60616). */
export const UnmatchedSpecies: Story = {
  args: {
    api: importApi([SPECIES_FIELD]).answer(
      '/models/list_unmatched_categories',
      done(['Pudu mephistophiles']),
    ),
  },
  play: async () => {
    const dialog = await fillPublicDetector();
    await sendDialog(dialog);
    await expect(
      await screen.findByRole('dialog', { name: REFUSAL_TEXTS.missingSpecies }),
    ).toBeVisible();
  },
};

/** The weights do not fit on this computer (UC-28 E6, frame 237:60750). */
export const NoRoom: Story = {
  args: {
    api: refusing(409, 'NoRoomForModelWeights').answer(
      '/models/get_weights_room',
      done({ weights_size: 224, free_room: 150 }),
    ),
  },
  play: async () => {
    const dialog = await fillPublicModel(SPECIES_OPTION);
    await sendDialog(dialog);
    await expect(await screen.findByRole('dialog', { name: REFUSAL_TEXTS.noRoom })).toBeVisible();
  },
};

const IMPORT = '/models/import_external_model';

// A core whose first import stops and whose next one registers the model (UC-28 E7).
function stoppingOnce(): FakeLocalApi {
  const api = refusing(503, 'ModelSourceUnavailable')
    .answer(
      '/models/get_download_outcome',
      done({ download_fault: 'DownloadFailed', received: 140_000_000, expected: 224_000_000 }),
    )
    .answer(
      '/models/get_model_summary',
      done({
        ...DETECTOR_SUMMARY,
        model_name: 'SpeciesNet',
        model_version: 'v4',
        model_size: 'estándar',
      }),
    );
  const call = api.call.bind(api);
  api.call = (path, input) => {
    const result = call(path, input);
    if (path === IMPORT) {
      api.answer(IMPORT, done(undefined));
    }
    return result;
  };
  return api;
}

/** The download stopped before the end (UC-28 E7, frame 881:114704). */
export const DownloadStopped: Story = {
  args: { api: stoppingOnce() },
  // The story may run again in one page, and its first import stops each time.
  beforeEach: ({ args }) => {
    args.api.answer(IMPORT, refusal(503, 'ModelSourceUnavailable'));
  },
  play: async () => {
    const dialog = await fillPublicModel(SPECIES_OPTION);
    await sendDialog(dialog);
    await expect(
      await screen.findByRole('dialog', {
        name: REFUSAL_TEXTS.downloadTitle('SpeciesNet v4'),
      }),
    ).toBeVisible();
  },
};
