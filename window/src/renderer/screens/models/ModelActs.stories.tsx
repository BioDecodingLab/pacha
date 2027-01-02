/**
 * The stories of the two acts on a model's row, one per state: the deletion of UC-28 V1, E9 and
 * E10 and the change of a mapping of V4 (frames 880:113885, 881:114010, 881:115051 and
 * 881:115398). Every name is invented or public (D-1082).
 */

import type { Meta, StoryObj } from '@storybook/react-vite';
import { expect, userEvent, waitFor, within } from 'storybook/test';

import { refusal } from './import-fixtures.ts';
import {
  ACT_IDS,
  actsApi,
  answered,
  deletingApi,
  notRemovedYet,
  use,
  VALUE_IDS,
} from './act-fixtures.ts';
import { DELETION_TEXTS, MAPPING_TEXTS } from './act-texts.ts';
import { MEMBER } from './fixtures.ts';
import type { CategoryMapping } from './import-model.ts';
import { MODELS_ID, ModelsInFrame } from './models-frame.tsx';

const meta = {
  title: 'Screens/Models/Acts',
  component: ModelsInFrame,
  parameters: { layout: 'fullscreen' },
  args: { api: actsApi(), member: MEMBER },
  // The frame opens the screen that the address names, so each story addresses the models
  // screen and gives the address back when it ends.
  beforeEach: () => {
    window.location.hash = `#/${MODELS_ID}`;
    return () => {
      window.location.hash = '';
    };
  },
} satisfies Meta<typeof ModelsInFrame>;

export default meta;

type Story = StoryObj<typeof meta>;

// A dialog of Radix renders in the document's body, outside the story's canvas.
const page = () => within(document.body);

const LARGE = 'MegaDetector v6 large';
const LAB = 'Lab-Valle 1.2';

async function askToDelete(label: string): Promise<void> {
  await userEvent.click(
    await page().findByRole('button', { name: DELETION_TEXTS.rowLabel(label) }),
  );
  await expect(
    page().getByRole('dialog', { name: DELETION_TEXTS.confirmTitle(label) }),
  ).toBeVisible();
}

async function confirmDeletion(label: string): Promise<void> {
  await askToDelete(label);
  await userEvent.click(page().getByRole('button', { name: DELETION_TEXTS.confirmLabel }));
}

async function openMapping(label: string): Promise<void> {
  await userEvent.click(await page().findByRole('button', { name: MAPPING_TEXTS.rowLabel(label) }));
  await expect(page().getByRole('dialog', { name: MAPPING_TEXTS.title(label) })).toBeVisible();
}

async function changePudu(): Promise<void> {
  await openMapping(LAB);
  await userEvent.click(
    await page().findByRole('combobox', {
      name: MAPPING_TEXTS.selectLabel('Pudu mephistophiles'),
    }),
  );
  await userEvent.click(
    page().getByRole('option', { name: 'pudú del norte · Pudu mephistophiles · especie' }),
  );
}

// The list before any act, on a core that removes the large detector, for the journey that
// deletes it.
export const BeforeDeletion: Story = {
  args: { api: deletingApi(ACT_IDS.detectorLarge) },
};

export const AskToDelete: Story = { play: () => askToDelete(LARGE) };

export const Waiting: Story = {
  args: { api: actsApi().answer('/models/get_model_removal', notRemovedYet()) },
  play: async () => {
    await confirmDeletion(LARGE);
    await expect(await page().findByText(DELETION_TEXTS.waiting(LARGE))).toBeVisible();
  },
};

export const Removed: Story = {
  args: { api: deletingApi(ACT_IDS.detectorLarge) },
  play: async () => {
    await confirmDeletion(LARGE);
    await expect(await page().findByText(/se borró/u)).toBeVisible();
  },
};

export const InUse: Story = {
  args: {
    api: actsApi()
      .answer('/models/delete_model', refusal(409, 'ModelInUse'))
      .answer(
        '/models/list_model_uses',
        answered([
          use('CurrentModelOfJob'),
          use('DetectorOfClassifier', { otherModel: ACT_IDS.speciesV4 }),
        ]),
      ),
  },
  play: async () => {
    await confirmDeletion('MegaDetector v6');
    await expect(
      await page().findByRole('dialog', {
        name: DELETION_TEXTS.keptTitle('MegaDetector v6'),
      }),
    ).toBeVisible();
  },
};

export const RefusedOnArrival: Story = {
  args: {
    api: actsApi()
      .answer('/models/get_model_removal', notRemovedYet())
      .answer('/models/list_model_uses', answered([use('CurrentModelOfJob')])),
  },
  play: async () => {
    await confirmDeletion(LARGE);
    await expect(
      await page().findByRole('dialog', { name: DELETION_TEXTS.refusedTitle }),
    ).toBeVisible();
  },
};

export const DeletionFailed: Story = {
  args: { api: actsApi().answer('/models/delete_model', refusal(403)) },
  play: async () => {
    await confirmDeletion(LARGE);
    await expect(await page().findByRole('alert')).toBeVisible();
  },
};

export const Mapping: Story = { play: () => openMapping(LAB) };

export const MappingChanged: Story = { play: changePudu };

const SAVED: readonly CategoryMapping[] = [
  { model_category: 'Pudu mephistophiles', mapped_value: VALUE_IDS.pudu },
  { model_category: 'Puma concolor', mapped_value: VALUE_IDS.puma },
];

export const MappingSaved: Story = {
  play: async ({ args }) => {
    await changePudu();
    args.api.answer('/models/list_category_mappings', answered(SAVED));
    await userEvent.click(page().getByRole('button', { name: MAPPING_TEXTS.save }));
    await expect(await page().findByText(MAPPING_TEXTS.saved)).toBeVisible();
  },
  args: { api: actsApi() },
};

export const MappingUnchanged: Story = {
  play: async () => {
    await openMapping(LAB);
    const save = await page().findByRole('button', { name: MAPPING_TEXTS.save });
    // The button stays disabled until the saved mappings and the values arrive, so an earlier
    // press would do nothing (D-1119).
    await waitFor(() => expect(save).toBeEnabled());
    await userEvent.click(save);
    await expect(await page().findByRole('alert')).toBeVisible();
  },
};

const MANY: readonly CategoryMapping[] = Array.from({ length: 24 }, (_, index) => ({
  model_category: `categoría de ejemplo ${String(index + 1).padStart(2, '0')}`,
  mapped_value: VALUE_IDS.animal,
}));

export const MappingManyCategories: Story = {
  args: { api: actsApi().answer('/models/list_category_mappings', answered(MANY)) },
  play: () => openMapping(LAB),
};

export const MappingFailed: Story = {
  args: {
    api: actsApi().answer('/models/list_category_mappings', { outcome: 'core-unavailable' }),
  },
  play: async () => {
    await openMapping(LAB);
    await expect(await page().findByRole('alert')).toBeVisible();
  },
};
