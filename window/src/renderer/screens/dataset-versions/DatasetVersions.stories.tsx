/**
 * The states of the screen «Conjuntos de datos» inside the application frame, with a fake core
 * that answers for an invented organisation. The journeys of `e2e/dataset-versions.spec.ts` open
 * these stories.
 */

import type { Meta, StoryObj } from '@storybook/react-vite';
import { expect, userEvent, waitFor, within } from 'storybook/test';
import { type ReactNode, useState } from 'react';

import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { AvatarTone } from '../../components/Avatar.tsx';
import type { PersonCardProps } from '../../components/PersonCard.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable } from '../../shell/routes.tsx';
import { storyRows } from '../../shell/story-rows.ts';
import { DatasetVersions, type DatasetVersionsProps } from './DatasetVersions.tsx';
import { MEMBER, PREVIEW, versionsApi } from './fixtures.ts';
import { TEXTS } from './texts.ts';

interface StoryProps extends DatasetVersionsProps {
  /** The fake core of the story. */
  readonly api: FakeLocalApi;
}

const SCREEN = screenId('conjuntos');

// The sidebar's person card shows an invented coordinator (D-1082).
const COORDINATOR: PersonCardProps = {
  name: 'Nora Salcedo',
  roles: 'Coordinadora',
  tone: AvatarTone.Amber,
};

function VersionsInFrame({ api, ...props }: StoryProps): ReactNode {
  // Made once, so the screen keeps its state across renders.
  const [routes] = useState(
    () =>
      new RouteTable(
        storyRows(SCREEN).map((route) =>
          route.id === SCREEN ? { ...route, Screen: () => <DatasetVersions {...props} /> } : route,
        ),
      ),
  );
  return <ApplicationFrame routes={routes} api={api} person={COORDINATOR} />;
}

const meta = {
  title: 'Screens/Dataset versions',
  component: VersionsInFrame,
  parameters: { layout: 'fullscreen' },
  args: {
    api: versionsApi(),
    member: MEMBER,
    coordinator: true,
    practitioner: false,
    signature: 'Nora Salcedo, coordinación',
  },
  beforeEach: () => {
    window.location.hash = `#/${SCREEN}`;
    return () => {
      window.location.hash = '';
    };
  },
} satisfies Meta<typeof VersionsInFrame>;

export default meta;

type Story = StoryObj<typeof meta>;

function page(canvas: HTMLElement) {
  return within(canvas.ownerDocument.body);
}

/** The versions, what changed and the sentence of a new one (UC-38 main 2, UC-08 main 1). */
export const List: Story = {
  play: async ({ canvasElement }) => {
    // A card replaces the row below 1024 px, so the story waits for the version's button.
    await expect(
      await page(canvasElement).findByRole('button', { name: 'Ver informe de selva-2025-v1' }),
    ).toBeVisible();
  },
};

/** The report of one version (UC-38 main 2). */
export const Report: Story = {
  play: async ({ canvasElement }) => {
    const body = page(canvasElement);
    await userEvent.click(
      await body.findByRole('button', { name: 'Ver informe de selva-2026-v2' }),
    );
    await expect(await body.findByText(/Se añadió Pava andina/u)).toBeVisible();
  },
};

/** The versions no longer in use, each marked (UC-38 V3, V2). */
export const Older: Story = {
  play: async ({ canvasElement }) => {
    const body = page(canvasElement);
    await userEvent.click(await body.findByRole('button', { name: 'Mostrar las antiguas (1)' }));
    await userEvent.click(
      await body.findByRole('button', { name: 'Ver informe de selva-2024-v1' }),
    );
    await expect((await body.findAllByText(/nunca se podrá repetir/u))[0]).toBeVisible();
  },
};

/** No version matches (UC-38 E1). */
export const Empty: Story = {
  args: {
    api: versionsApi().answer('/models/get_dataset_version_listing', {
      outcome: CallOutcome.Done,
      answer: { versions: [], versions_left_out: 0 },
    }),
  },
  play: async ({ canvasElement }) => {
    await expect(await page(canvasElement).findByText(TEXTS.noneMatch)).toBeVisible();
  },
};

/** A person whose role the core refuses. */
export const Refused: Story = {
  args: {
    api: versionsApi().answer('/models/get_dataset_version_listing', {
      outcome: CallOutcome.Refused,
      refusal: { status: 403, body: {} },
    } as never),
  },
  play: async ({ canvasElement }) => {
    await expect(await page(canvasElement).findByRole('alert')).toBeVisible();
  },
};

async function openPreview(canvas: HTMLElement): Promise<void> {
  const body = page(canvas);
  await userEvent.click(await body.findByRole('button', { name: TEXTS.surveys }));
  await userEvent.click(await body.findByRole('menuitemcheckbox', { name: 'Monitoreo 2026' }));
  await userEvent.keyboard('{Escape}');
  await waitFor(() => expect(body.queryByRole('menu')).toBeNull());
  await userEvent.click(body.getByRole('button', { name: TEXTS.generate }));
  await body.findByRole('button', { name: TEXTS.review }, { timeout: 5000 });
}

/** The preview with a thin category and one with no test place (UC-08 main 2, V2, E2). */
export const Preview: Story = {
  play: async ({ canvasElement }) => {
    await openPreview(canvasElement);
    await expect(
      await page(canvasElement).findByRole('button', { name: TEXTS.review }),
    ).toBeVisible();
  },
};

/** How PACHA drew the held-back stations (D-627). */
export const HowDrawn: Story = {
  play: async ({ canvasElement }) => {
    await openPreview(canvasElement);
    const body = page(canvasElement);
    await userEvent.click(body.getByRole('button', { name: TEXTS.howDrawn }));
    await expect(body.getByRole('heading', { name: TEXTS.howTitle })).toBeVisible();
  },
};

/** The dialog of the thin categories (UC-08 V2). */
export const ThinCategories: Story = {
  play: async ({ canvasElement }) => {
    await openPreview(canvasElement);
    const body = page(canvasElement);
    await userEvent.click(await body.findByRole('button', { name: TEXTS.review }));
    await expect(await body.findByRole('dialog', { name: TEXTS.thinTitle })).toBeVisible();
  },
};

/** The dialog of a category with no held-back station (UC-08 E2). */
export const NoTestPlace: Story = {
  play: async ({ canvasElement }) => {
    await openPreview(canvasElement);
    const body = page(canvasElement);
    await userEvent.click(body.getByRole('button', { name: 'Revisar las categorías' }));
    await expect(await body.findByRole('dialog', { name: TEXTS.noPlaceTitle })).toBeVisible();
  },
};

/** No draw passes after every draw (UC-08 E7). */
export const NoDrawPasses: Story = {
  args: {
    api: versionsApi().answer('/models/get_dataset_preview', {
      outcome: CallOutcome.Done,
      answer: {
        ...PREVIEW,
        split: { ...PREVIEW.split, draws_made: 100_000 },
        failed_checks: [
          { check: 'EveryCategoryAtHeldBackStation', station: null, test_share: null },
        ],
      },
    }),
  },
  play: async ({ canvasElement }) => {
    await openPreview(canvasElement);
    const body = page(canvasElement);
    await userEvent.click(body.getByRole('button', { name: 'Revisar las categorías' }));
    await expect(await body.findByRole('dialog', { name: /Ningún reparto pasa/u })).toBeVisible();
  },
};

/** No fair split, near-identical media and no agreement figure (UC-08 E3, E4, E5). */
export const Warnings: Story = {
  args: {
    api: versionsApi().answer('/models/get_dataset_preview', {
      outcome: CallOutcome.Done,
      answer: {
        ...PREVIEW,
        split: { ...PREVIEW.split, held_back_stations: [], groups: [], draws_made: 0 },
        unplaced_categories: [],
        fair_split_warning: {
          reason: 'TooFewStationsToHoldBack',
          stations_in_scope: 2,
          minimum_stations: 3,
        },
        near_identical_groups: [
          { media: ['a', 'b'], stations: PREVIEW.split.random_order.slice(0, 2), tracks: 3 },
        ],
        label_quality: { ...PREVIEW.label_quality, agreement: [] },
      },
    }),
  },
  play: async ({ canvasElement }) => {
    await openPreview(canvasElement);
    await expect(page(canvasElement).getByText(TEXTS.noAgreement)).toBeVisible();
  },
};

/** The saved version with its export (UC-08 main 5, V5). */
export const Saved: Story = {
  play: async ({ canvasElement }) => {
    await openPreview(canvasElement);
    const body = page(canvasElement);
    await userEvent.click(body.getByRole('button', { name: TEXTS.confirm }));
    await userEvent.type(await body.findByRole('textbox', { name: TEXTS.lineLabel }), 'selva-2026');
    await userEvent.click(body.getByRole('button', { name: TEXTS.save }));
    await expect(await body.findByRole('region', { name: TEXTS.details })).toBeVisible();
  },
};
