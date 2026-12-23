/**
 * The two ways from «Elige tu próximo lote» to the annotation canvas, inside the application
 * frame with a fake core that answers both screens: a taken batch and the dialog of E1. Each
 * story stops where the person's first step begins, so the journeys of
 * `e2e/start-to-annotate.spec.ts` walk the rest by keyboard.
 */

import type { Meta, StoryObj } from '@storybook/react-vite';
import { type ReactNode, useState } from 'react';
import { expect, within } from 'storybook/test';

import { CurrentPersonProvider } from '../../api/current-person.tsx';
import { AvatarTone } from '../../components/Avatar.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable } from '../../shell/routes.tsx';
import { storyRows } from '../../shell/story-rows.ts';
import { contentOfDataAddress, MEDIA } from '../annotate-sequence/fixtures.ts';
import clipAddress from '../annotate-sequence/fixtures/clip.webm?inline';
import dayAddress from '../annotate-sequence/fixtures/day.png?inline';
import nightAddress from '../annotate-sequence/fixtures/night.png?inline';
import { ANNOTATOR, assignmentOf, offerOf } from '../take-a-batch/fixtures.ts';
import { StartCore } from './fixtures.ts';
import { StartToAnnotate } from './StartToAnnotate.tsx';

const DAY = contentOfDataAddress(dayAddress);
const NIGHT = contentOfDataAddress(nightAddress);
const CLIP = contentOfDataAddress(clipAddress);

// Each medium of the sequence with its own drawn file: two day photos, one night photo, a clip.
const CONTENTS: Readonly<Record<string, string>> = Object.fromEntries(
  MEDIA.map((view, index) => [view.medium, [DAY, DAY, NIGHT, CLIP][index] ?? DAY]),
);

const ANNOTATE_ID = screenId('anotar');

// The row «Anotar» takes no waits from the window, so the stories give the take none.
function InstantRow(): ReactNode {
  return <StartToAnnotate settleMs={0} retryMs={0} />;
}

interface StoryProps {
  /** Makes the fake core behind the screens, once for each time the story mounts. */
  readonly makeApi: () => StartCore;
}

function JourneyInFrame({ makeApi }: StoryProps): ReactNode {
  // A take changes what the core holds, so every mount of a story starts with a core of its own.
  const [api] = useState(makeApi);
  const [routes] = useState(
    () =>
      new RouteTable(
        storyRows(ANNOTATE_ID).map((route) =>
          route.id === ANNOTATE_ID ? { ...route, Screen: InstantRow } : route,
        ),
      ),
  );
  return (
    <CurrentPersonProvider person={ANNOTATOR}>
      <ApplicationFrame
        routes={routes}
        api={api}
        person={{ name: 'Nora Salcedo', roles: 'Anotadora voluntaria', tone: AvatarTone.Amber }}
      />
    </CurrentPersonProvider>
  );
}

const meta = {
  title: 'Screens/Start to annotate',
  component: JourneyInFrame,
  args: { makeApi: () => new StartCore(CONTENTS) },
  beforeEach: () => {
    window.location.hash = '#/anotar';
    return () => {
      window.location.hash = '';
    };
  },
} satisfies Meta<typeof JourneyInFrame>;

export default meta;
type Story = StoryObj<typeof meta>;

/** The list of batches, where the journey of a new take starts (UC-01 main flow). */
export const TakeAndStart: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await canvas.findByRole('radiogroup', { name: 'Lotes que puedes tomar' });
    await canvas.findByText(/Quedan .* libres sobre los 2 GB reservados/u);
  },
};

/** The dialog of E1, where the journey of a person with an open batch starts. */
export const GoToMyBatch: Story = {
  args: {
    makeApi: () =>
      new StartCore(
        CONTENTS,
        (setup) => {
          setup.open = {
            ...assignmentOf(offerOf('RIV25-1003-5b02', { sequences_left: 106 })),
            sequences_left: 106,
            sequence_count: 120,
          };
        },
        106,
      ),
  },
  play: async ({ canvasElement }) => {
    const dialog = await within(canvasElement.ownerDocument.body).findByRole('dialog', {
      name: 'Ya tienes un lote abierto',
    });
    await expect(within(dialog).getByRole('button', { name: 'Ir a mi lote' })).toBeVisible();
  },
};
