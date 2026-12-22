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
import { ROUTES, RouteTable } from '../../shell/routes.tsx';
import { MEMBER } from './fixtures.ts';
import { DETECTOR_SUMMARY, done, importApi, refusal } from './import-fixtures.ts';
import { IMPORT_TEXTS } from './import-texts.ts';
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
        ROUTES.map((route) =>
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
  args: {
    api: importApi().answer('/models/import_external_model', refusal(409, 'CategoryUnmapped')),
  },
  play: async () => {
    const dialog = await fillPublicDetector();
    await userEvent.click(within(dialog).getByRole('button', { name: IMPORT_TEXTS.submit }));
    await expect(await within(dialog).findByText(/PACHA no importó el modelo/u)).toBeVisible();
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
