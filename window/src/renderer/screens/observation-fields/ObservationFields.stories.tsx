/**
 * Each state of the two pages of UC-43, answered by a fake core with invented fields (D-1082,
 * D-1106).
 */

import type { Meta, StoryObj } from '@storybook/react-vite';
import { expect, userEvent, waitFor, within } from 'storybook/test';

import { addressPage, FieldsInFrame, type FieldsStoryProps } from './FieldsInFrame.tsx';
import {
  ANNOTATOR,
  answered,
  COORDINATOR,
  EXPERT,
  FieldsCore,
  refused,
  SPECIES,
} from './fixtures.ts';
import { FIELDS_TEXTS as TEXTS } from './texts.ts';

const EMPTY = { ...SPECIES, values: [] };

// A fake core that takes a table of species and says what it added.
const takingTables = (): FieldsCore =>
  new FieldsCore().answer('/annotation/add_field_values', answered(undefined)).answer(
    '/annotation/get_value_import_result',
    answered({
      added: ['Puma'],
      refused: ['Oso andino'],
      threat_proposals: [
        { scientific_name: 'Puma concolor', iucn_category: 'Endangered', national_category: null },
      ],
    }),
  );

const meta = {
  title: 'Screens/Observation fields',
  component: FieldsInFrame,
  parameters: { layout: 'fullscreen' },
  args: { api: new FieldsCore(), member: COORDINATOR, page: 'fields' },
  beforeEach: ({ args }) => addressPage(args.page),
} satisfies Meta<typeof FieldsInFrame>;

export default meta;

type Story = StoryObj<typeof meta>;

const species: Partial<FieldsStoryProps> = { page: 'species' };

async function press(root: HTMLElement, name: string): Promise<void> {
  await userEvent.click(await within(root).findByRole('button', { name }));
}

// A dialog is drawn outside the story's root, so it is sought in the whole document.
const dialog = (): Promise<HTMLElement> => within(document.body).findByRole('dialog');

async function type(label: string, text: string): Promise<void> {
  const box = within(await dialog()).getByRole('textbox', { name: label });
  await userEvent.type(box, text);
}

async function openTable(root: HTMLElement, text: string): Promise<void> {
  await press(root, TEXTS.importButton);
  await type(TEXTS.pasted, text);
  await userEvent.click(within(await dialog()).getByRole('button', { name: TEXTS.importRows }));
}

export const List: Story = {
  play: async ({ canvasElement }) => {
    await expect(await within(canvasElement).findByText('40 respuestas lo usan')).toBeVisible();
  },
};

export const ExpertOnly: Story = { args: { member: EXPERT } };

export const NoRole: Story = { args: { member: ANNOTATOR } };

export const Unavailable: Story = {
  args: { api: new FieldsCore().answer('/annotation/list_observation_fields', refused('x', 503)) },
};

export const Unsaved: Story = {
  args: {
    api: new FieldsCore().answer(
      '/annotation/get_field_as_asked',
      answered({
        name: 'Qué hace',
        values: [
          { name: 'Camina', definition: null },
          { name: 'Se revuelca', definition: null },
        ],
      }),
    ),
  },
  play: async ({ canvasElement }) => {
    await press(canvasElement, TEXTS.addValue);
    await type(TEXTS.name, 'Se revuelca');
    await userEvent.click(within(await dialog()).getByRole('button', { name: TEXTS.addValue }));
    await expect(await within(canvasElement).findByText(/sin guardar/u)).toBeVisible();
  },
};

export const NameHeld: Story = {
  args: {
    api: new FieldsCore()
      .answer('/annotation/get_field_as_asked', refused('NameAlreadyHeld'))
      .answer(
        '/annotation/get_name_holder',
        answered({ field: 'Qué hace', value: 'Come', retired: false }),
      ),
  },
  play: async ({ canvasElement }) => {
    await press(canvasElement, TEXTS.addValue);
    await type(TEXTS.name, 'come');
    await userEvent.click(within(await dialog()).getByRole('button', { name: TEXTS.addValue }));
    await expect(await within(canvasElement).findByText(/ya lo tiene el valor/u)).toBeVisible();
  },
};

export const NewField: Story = {
  play: async ({ canvasElement }) => {
    await press(canvasElement, TEXTS.newField);
    await type(TEXTS.name, 'Largo de la oreja');
    await userEvent.click(within(await dialog()).getByRole('radio', { name: /^Número/u }));
    await expect(within(await dialog()).getByText(TEXTS.firstSetting)).toBeVisible();
  },
};

export const Restrict: Story = {
  args: {
    api: new FieldsCore().answer(
      '/annotation/get_restriction_impact',
      answered({ answers: 7, dataset_versions: ['Riachuelo v1'], packages: [] }),
    ),
  },
  play: async ({ canvasElement }) => {
    await press(canvasElement, TEXTS.restrict);
    await expect(await within(await dialog()).findByText(/ya tiene 7/u)).toBeVisible();
  },
};

export const Readers: Story = {
  args: {
    api: new FieldsCore().answer(
      '/annotation/get_answers_to_move',
      answered({ answers: 2, to: 'coordinators, experts and specialists' }),
    ),
  },
  play: async ({ canvasElement }) => {
    await press(canvasElement, 'Lugar de la madriguera lista · restringido');
    await press(canvasElement, TEXTS.changeReaders);
    await expect(await within(await dialog()).findByText(/2 respuestas pasarían/u)).toBeVisible();
  },
};

export const Species: Story = {
  args: { ...species, api: takingTables() },
  play: async ({ canvasElement }) => {
    await expect(await within(canvasElement).findByText('Lycalopex culpaeus')).toBeVisible();
  },
};

export const SpeciesEmpty: Story = {
  args: { ...species, api: new FieldsCore([EMPTY]) },
  play: async ({ canvasElement }) => {
    await expect(await within(canvasElement).findByText(TEXTS.noValues)).toBeVisible();
  },
};

export const Table: Story = {
  args: species,
  play: async ({ canvasElement }) => {
    await press(canvasElement, TEXTS.importButton);
    await expect(await within(await dialog()).findByText(TEXTS.tableColumns)).toBeVisible();
  },
};

export const TableResult: Story = {
  args: { ...species, api: takingTables() },
  play: async ({ canvasElement }) => {
    await openTable(
      canvasElement,
      'nombre;nombre científico{enter}Puma;Puma concolor{enter}Oso andino;Tremarctos ornatus',
    );
    await waitFor(() => expect(within(document.body).getByText(TEXTS.importRefused)).toBeVisible());
  },
};

export const TableLacksColumn: Story = {
  args: {
    ...species,
    api: new FieldsCore().answer(
      '/annotation/add_field_values',
      refused('ValueTableLacksColumn', 422),
    ),
  },
  play: async ({ canvasElement }) => {
    await openTable(canvasElement, 'nombre{enter}Puma');
    await expect(
      await within(document.body).findByText(TEXTS.lacksColumn('scientific name')),
    ).toBeVisible();
  },
};

export const Split: Story = {
  args: species,
  play: async ({ canvasElement }) => {
    await press(canvasElement, TEXTS.split);
    await expect(await dialog()).toBeVisible();
  },
};

// A fake core whose catalogue keeps four individuals of each species.
const keepingIndividuals = (): FieldsCore =>
  new FieldsCore().answer('/annotation/list_individuals', answered([{}, {}, {}, {}]));

async function openSpecies(root: HTMLElement, scientific: string): Promise<HTMLElement> {
  await userEvent.click(
    await within(root).findByRole('button', { name: new RegExp(`^${scientific}`, 'u') }),
  );
  return within(await dialog()).findByRole('switch', { name: TEXTS.identified });
}

export const SpeciesOffTheList: Story = {
  args: species,
  play: async ({ canvasElement }) => {
    await expect(await openSpecies(canvasElement, 'Tapirus pinchaque')).not.toBeChecked();
  },
};

export const SpeciesOnTheList: Story = {
  args: species,
  play: async ({ canvasElement }) => {
    await expect(await openSpecies(canvasElement, 'Tremarctos ornatus')).toBeChecked();
  },
};

export const SpeciesLeavingTheList: Story = {
  args: { ...species, api: keepingIndividuals() },
  play: async ({ canvasElement }) => {
    await userEvent.click(await openSpecies(canvasElement, 'Tremarctos ornatus'));
    await waitFor(async () => {
      await expect(within(await dialog()).getByText(TEXTS.leaveCounted(4))).toBeVisible();
    });
  },
};
