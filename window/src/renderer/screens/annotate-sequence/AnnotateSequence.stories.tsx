/**
 * The states of the annotation canvas inside the application frame, with a fake core that
 * answers as UC-02's main scenario and its exceptions E1 and E14 do. The journeys of
 * `e2e/annotate-sequence.spec.ts` open these stories.
 */

import type { Meta, StoryObj } from '@storybook/react-vite';
import { type ReactNode, useState } from 'react';
import { expect, fn, userEvent, waitFor, within } from 'storybook/test';

import { CallOutcome } from '../../api/local-api.ts';
import { AvatarTone } from '../../components/Avatar.tsx';
import { Glyph } from '../../components/icons.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { ROUTES, RouteTable, ScreenGroup } from '../../shell/routes.tsx';
import { AnnotateSequence, type AnnotateSequenceProps } from './AnnotateSequence.tsx';
import {
  type AnnotationCore,
  ANNOTATOR,
  ASSIGNMENT,
  BATCH,
  contentOfDataAddress,
  fileOf,
  FIRST_PHOTO,
  MEDIA,
  SEQUENCE,
  sequenceCore,
} from './fixtures.ts';
import clipAddress from './fixtures/clip.webm?inline';
import dayAddress from './fixtures/day.png?inline';
import nightAddress from './fixtures/night.png?inline';

const DAY = contentOfDataAddress(dayAddress);
const NIGHT = contentOfDataAddress(nightAddress);
const CLIP = contentOfDataAddress(clipAddress);

// Each medium of the sequence with its own drawn file: two day photos, one night photo, a clip.
const CONTENTS: Readonly<Record<string, string>> = Object.fromEntries(
  MEDIA.map((view, index) => [view.medium, [DAY, DAY, NIGHT, CLIP][index] ?? DAY]),
);

interface StoryProps extends Omit<AnnotateSequenceProps, 'annotator' | 'assignment'> {
  /** The fake core of the story. */
  readonly api: AnnotationCore;
}

// The window's row «Anotar» opens the take-a-batch screen first and the canvas after a take, so
// the stories put a row that opens the canvas alone in its place: they show the canvas in its
// frame with no take before it.
const ANNOTATE_ID = screenId('anotar');

function AnnotateInFrame({ api, ...props }: StoryProps): ReactNode {
  const [routes] = useState(
    () =>
      new RouteTable([
        {
          id: ANNOTATE_ID,
          group: ScreenGroup.MyWork,
          label: 'Anotar',
          icon: <Glyph name="pencil" />,
          Screen: () => (
            <AnnotateSequence {...props} annotator={ANNOTATOR} assignment={ASSIGNMENT} />
          ),
        },
        ...ROUTES.filter((route) => route.id !== ANNOTATE_ID),
      ]),
  );
  return (
    <ApplicationFrame
      routes={routes}
      api={api}
      person={{ name: 'Nora Salcedo', roles: 'Anotadora', tone: AvatarTone.Leaf }}
    />
  );
}

const meta = {
  title: 'Screens/AnnotateSequence',
  component: AnnotateInFrame,
  parameters: { layout: 'fullscreen' },
  args: {
    api: sequenceCore(CONTENTS),
    batch: BATCH,
    fields: { answered: ['Especie', 'Cuántos'], missing: ['Qué hace'] },
    onDone: fn(),
    onDoubt: fn(),
    onBlank: fn(),
    onLater: fn(),
    onHandBack: fn(),
  },
  beforeEach: () => {
    window.location.hash = `#/${ANNOTATE_ID}`;
  },
} satisfies Meta<typeof AnnotateInFrame>;

export default meta;

type Story = StoryObj<typeof meta>;

/** The first photo of the next sequence, with the batch's progress and the footer (UC-02 step 2). */
export const Sequence: Story = {};

/**
 * The third photo, taken at night, as frame 47:2461 draws it: the card «Brillo y contraste» at
 * Brillo +24 and Contraste +10 with «Igualar las fotos de noche» on, and the magnifier's lens over
 * the photo.
 */
export const Brightness: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const next = await canvas.findByRole('button', { name: 'Foto o video siguiente' });
    await userEvent.click(next);
    await userEvent.click(next);
    const photo = await canvas.findByRole<HTMLImageElement>('img', { name: /^Foto 3 de 3/ });
    await waitFor(async () => {
      await expect(photo.naturalWidth).toBeGreaterThan(0);
    });
    await userEvent.click(canvas.getByRole('button', { name: 'Lupa' }));
    await userEvent.click(canvas.getByRole('button', { name: 'Brillo y contraste' }));
    const card = await within(document.body).findByRole('dialog', { name: 'Brillo y contraste' });
    within(card).getByRole('slider', { name: 'Brillo' }).focus();
    await userEvent.keyboard('{ArrowRight>24/}');
    within(card).getByRole('slider', { name: 'Contraste' }).focus();
    await userEvent.keyboard('{ArrowRight>10/}');
    await userEvent.click(within(card).getByRole('switch', { name: 'Igualar las fotos de noche' }));
    // The frame draws no focus ring, so the switch lets the focus go; the card stays open, since
    // it closes only when the focus moves to another control.
    if (document.activeElement instanceof HTMLElement) {
      document.activeElement.blur();
    }
    // The frame draws the lens over the upper right of the photo. The photo fits its box whole,
    // so the point is measured on the fitted photo, which leaves bands beside it or above it.
    const box = photo.getBoundingClientRect();
    const scale = Math.min(box.width / photo.naturalWidth, box.height / photo.naturalHeight);
    const width = photo.naturalWidth * scale;
    const height = photo.naturalHeight * scale;
    await userEvent.pointer({
      target: photo,
      coords: {
        clientX: box.left + (box.width - width) / 2 + width * 0.7,
        clientY: box.top + (box.height - height) / 2 + height * 0.3,
      },
    });
    await expect(within(card).getByText('+24')).toBeVisible();
    await expect(within(card).getByText('+10')).toBeVisible();
    await expect(within(card).getByRole('switch')).toBeChecked();
  },
};

/** The clip of the sequence, which plays in the window's own player (UC-02 V9). */
export const Clip: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const next = await canvas.findByRole('button', { name: 'Foto o video siguiente' });
    for (let press = 0; press < 3; press += 1) {
      await userEvent.click(next);
    }
    await expect(await canvas.findByRole('button', { name: 'Reproducir el video' })).toBeEnabled();
  },
};

/** The first photo does not open, even after PACHA fetched it again (UC-02 E1). */
export const DoesNotOpen: Story = {
  args: {
    api: sequenceCore(CONTENTS).file(FIRST_PHOTO.medium, {
      outcome: CallOutcome.Done,
      answer: fileOf(FIRST_PHOTO, DAY, false),
    }),
  },
};

/** The first photo is in the recycle bin, and its place says so (UC-02 E14). */
export const InTheBin: Story = {
  args: {
    api: sequenceCore(CONTENTS, {
      ...SEQUENCE,
      media: SEQUENCE.media.map((view, index) =>
        index === 0 ? { ...view, state: 'in the recycle bin' } : view,
      ),
    }),
  },
};

/** The first photo was erased, and the mark «borrado» stands in its place (UC-02 E14). */
export const Erased: Story = {
  args: {
    api: sequenceCore(CONTENTS, {
      ...SEQUENCE,
      media: SEQUENCE.media.map((view, index) =>
        index === 0 ? { ...view, state: 'erased' } : view,
      ),
    }),
  },
};

/** She has answered every sequence of her batch; the end question comes with UC-02 V12. */
export const NothingLeft: Story = {
  args: { api: sequenceCore(CONTENTS, null) },
};

/** The core does not answer yet, and the canvas offers to read again. */
export const CoreUnavailable: Story = {
  args: {
    api: sequenceCore(CONTENTS).answer('/annotation/get_next_sequence', {
      outcome: CallOutcome.CoreUnavailable,
    }),
  },
};
