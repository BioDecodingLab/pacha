/**
 * The row «Revisar» when no doubtful field waits, inside the application frame with a fake core:
 * the review batches of an expert (UC-01 V1) and the sentence of a specialist (D-413). The journey
 * of `e2e/start-to-review.spec.ts` walks from the offers to the canvas in the first story.
 */

import type { Meta, StoryObj } from '@storybook/react-vite';
import { type ReactNode, useState } from 'react';
import { expect, within } from 'storybook/test';

import { SignInProvider } from '../../api/sign-in.tsx';
import { AvatarTone } from '../../components/Avatar.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable } from '../../shell/routes.tsx';
import { storyRows } from '../../shell/story-rows.ts';
import { contentOfDataAddress, MEDIA } from '../annotate-sequence/fixtures.ts';
import nightAddress from '../annotate-sequence/fixtures/night.png?inline';
import { REVIEW } from '../take-a-batch/texts.ts';
import { MAIN } from './fixtures.ts';
import { REVIEW_TEXTS } from './review-texts.ts';
import { ReviewScreen } from './ReviewScreen.tsx';
import { ReviewRowCore } from './row-fixtures.ts';

const NIGHT = contentOfDataAddress(nightAddress);

// Each photo of the sequence is the drawn night photo, as frame 50:1784 shows a night sequence.
const CONTENTS: Readonly<Record<string, string>> = Object.fromEntries(
  MEDIA.slice(0, 3).map((view) => [view.medium, NIGHT]),
);

const REVIEW_ID = screenId('revisar');

// The row takes no waits from the window, so the stories give the take none.
function InstantRow(): ReactNode {
  return <ReviewScreen settleMs={0} retryMs={0} />;
}

interface StoryProps {
  /** Makes the fake core behind the row, once for each time the story mounts. */
  readonly makeApi: () => ReviewRowCore;
  /** The role that the sidebar names under her name. */
  readonly roleName: string;
}

function RowInFrame({ makeApi, roleName }: StoryProps): ReactNode {
  // A take changes what the core holds, so every mount of a story starts with a core of its own.
  const [api] = useState(makeApi);
  const [routes] = useState(
    () =>
      new RouteTable(
        storyRows(REVIEW_ID).map((route) =>
          route.id === REVIEW_ID ? { ...route, Screen: InstantRow } : route,
        ),
      ),
  );
  return (
    <SignInProvider api={api}>
      <ApplicationFrame
        routes={routes}
        api={api}
        person={{ name: 'Greta Ibarra', roles: roleName, tone: AvatarTone.Violet }}
      />
    </SignInProvider>
  );
}

const meta = {
  title: 'Screens/Review row',
  component: RowInFrame,
  parameters: { layout: 'fullscreen' },
  args: {
    makeApi: () => new ReviewRowCore({ contents: CONTENTS, taken: [MAIN] }),
    roleName: 'Experta',
  },
  beforeEach: () => {
    window.location.hash = '#/revisar';
    return () => {
      window.location.hash = '';
    };
  },
} satisfies Meta<typeof RowInFrame>;

export default meta;
type Story = StoryObj<typeof meta>;

/** No field waits for an expert, so she sees the review batches on offer. */
export const ExpertWithNoFieldWaiting: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await canvas.findByRole('radiogroup', { name: REVIEW.listName });
    await expect(canvas.getByRole('heading', { level: 1, name: REVIEW.title })).toBeVisible();
  },
};

/** No field waits for a specialist, who takes no batch. */
export const SpecialistWithNoFieldWaiting: Story = {
  args: {
    makeApi: () => new ReviewRowCore({ roles: ['specialist'] }),
    roleName: 'Especialista',
  },
  play: async ({ canvasElement }) => {
    await expect(await within(canvasElement).findByText(REVIEW_TEXTS.nothingLeft)).toBeVisible();
  },
};
