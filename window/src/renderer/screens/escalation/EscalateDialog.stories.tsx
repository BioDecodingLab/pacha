/**
 * Every state of escalating a field (UC-19) and of a specialist's escalated field (UC-16 V9),
 * answered by a fake core with invented people (D-1082).
 */
import type { Meta, StoryObj } from '@storybook/react-vite';
import { type ReactNode, useState } from 'react';
import { expect, screen, userEvent, waitFor, within } from 'storybook/test';

import { AvatarTone } from '../../components/Avatar.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable } from '../../shell/routes.tsx';
import { storyRows } from '../../shell/story-rows.ts';
import { contentOfDataAddress, fileOf, MEDIA } from '../annotate-sequence/fixtures.ts';
import nightAddress from '../annotate-sequence/fixtures/night.png?inline';
import { EXPERT } from '../review-field/fixtures.ts';
import { ReviewDoubtfulField } from '../review-field/ReviewDoubtfulField.tsx';
import { Reviewer } from '../review-field/ReviewPanel.tsx';
import {
  done,
  ESCALATED_TO_HER,
  EscalationCore,
  HISTORY,
  refused,
  SPECIES_ID,
} from './fixtures.ts';
import { ESCALATE_TEXTS, GIVE_BACK_TEXTS, SPECIALIST_TEXTS } from './texts.ts';

const REVIEW_ID = screenId('revisar');
const NIGHT = contentOfDataAddress(nightAddress);

// A core keeps what it receives, so each story takes a core of its own, with drawn photos.
function withPhotos(core: EscalationCore): EscalationCore {
  for (const view of MEDIA.slice(0, 3)) {
    core.file(view.medium, done(fileOf(view, NIGHT)));
  }
  return core;
}

interface StoryProps {
  readonly api: EscalationCore;
  readonly reviewer: Reviewer;
}

function EscalationInFrame({ api, reviewer }: StoryProps): ReactNode {
  const [routes] = useState(
    () =>
      new RouteTable(
        storyRows(REVIEW_ID).map((route) =>
          route.id === REVIEW_ID
            ? {
                ...route,
                Screen: () => <ReviewDoubtfulField member={EXPERT} reviewer={reviewer} />,
              }
            : route,
        ),
      ),
  );
  const person =
    reviewer === Reviewer.Expert
      ? { name: 'Greta Ibarra', roles: 'Experta', tone: AvatarTone.Violet }
      : { name: 'Wanda Ruiz', roles: 'Especialista invitada', tone: AvatarTone.Violet };
  return <ApplicationFrame routes={routes} api={api} person={person} />;
}

const meta = {
  title: 'Screens/Escalation',
  component: EscalationInFrame,
  parameters: { layout: 'fullscreen' },
  args: { api: withPhotos(new EscalationCore()), reviewer: Reviewer.Expert },
  beforeEach: () => {
    window.location.hash = `#/${REVIEW_ID}`;
  },
} satisfies Meta<typeof EscalationInFrame>;

export default meta;

type Story = StoryObj<typeof meta>;

const WAIT = { timeout: 5000 };

async function openDialog(canvasElement: HTMLElement): Promise<void> {
  const canvas = within(canvasElement);
  await userEvent.click(await canvas.findByRole('button', { name: ESCALATE_TEXTS.open }, WAIT));
  await screen.findByRole('dialog', undefined, WAIT);
}

async function choose(name: RegExp): Promise<void> {
  const select = await screen.findByRole('combobox', { name: ESCALATE_TEXTS.holder }, WAIT);
  await waitFor(() => expect(select).toBeEnabled(), WAIT);
  await userEvent.click(select);
  await userEvent.click(await screen.findByRole('option', { name }, WAIT));
}

async function write(): Promise<void> {
  await userEvent.type(
    screen.getByRole('textbox', { name: ESCALATE_TEXTS.message }),
    '¿Margay o tigrillo? La cola parece larga.',
  );
}

async function sendTo(canvasElement: HTMLElement, name: RegExp): Promise<void> {
  await openDialog(canvasElement);
  await choose(name);
  await write();
  await userEvent.click(screen.getByRole('button', { name: ESCALATE_TEXTS.send }));
}

/** The dialog as it opens. */
export const Form: Story = {
  args: { api: withPhotos(new EscalationCore()) },
  play: async ({ canvasElement }) => {
    await openDialog(canvasElement);
  },
};

/** A person, a doubt and both fields of the sequence (UC-19 main flow and V2). */
export const Chosen: Story = {
  args: { api: withPhotos(new EscalationCore()) },
  play: async ({ canvasElement }) => {
    await openDialog(canvasElement);
    await choose(/^Wanda/u);
    await write();
    await userEvent.click(screen.getByRole('switch'));
  },
};

/** The chosen person already answered (UC-19 E6). */
export const Refused: Story = {
  args: {
    api: withPhotos(
      new EscalationCore().reply(
        '/annotation/list_refused_fields',
        done([{ field: SPECIES_ID, reason: 'AlreadyAnswered' }]),
      ),
    ),
  },
  play: async ({ canvasElement }) => {
    await openDialog(canvasElement);
    await choose(/^Henrik/u);
    await write();
    await screen.findByRole('alert', undefined, WAIT);
  },
};

/** Nobody else can receive the field by name (UC-19 E2 and V4). */
export const NobodyCan: Story = {
  args: {
    api: withPhotos(new EscalationCore().reply('/annotation/list_escalation_candidates', done([]))),
  },
  play: async ({ canvasElement }) => {
    await openDialog(canvasElement);
    await screen.findByText(ESCALATE_TEXTS.noCandidate(1, false), undefined, WAIT);
  },
};

/** The field would go back to its sender (UC-19 E3). */
export const Sender: Story = {
  args: {
    api: withPhotos(new EscalationCore([ESCALATED_TO_HER]).escalatedBy(SPECIES_ID, HISTORY)),
  },
  play: async ({ canvasElement }) => {
    await sendTo(canvasElement, /^Henrik/u);
    await screen.findByRole('button', { name: ESCALATE_TEXTS.sendAnyway }, WAIT);
  },
};

/** Where the escalated field went (UC-19 step 2). */
export const Done: Story = {
  args: { api: withPhotos(new EscalationCore()) },
  play: async ({ canvasElement }) => {
    await sendTo(canvasElement, /^Henrik/u);
    await screen.findByRole('button', { name: ESCALATE_TEXTS.done }, WAIT);
  },
};

/** The cloud store is out of reach, so nothing is saved (UC-19 E9). */
export const Offline: Story = {
  args: {
    api: withPhotos(new EscalationCore().reply('/annotation/escalate_fields', refused(503))),
  },
  play: async ({ canvasElement }) => {
    await sendTo(canvasElement, /^Henrik/u);
    await screen.findByText(ESCALATE_TEXTS.offline, undefined, WAIT);
  },
};

/** She no longer holds the field (UC-19 E4). */
export const Lost: Story = {
  args: {
    api: withPhotos(new EscalationCore().reply('/annotation/escalate_fields', refused(409))),
  },
  play: async ({ canvasElement }) => {
    await sendTo(canvasElement, /^Henrik/u);
    await screen.findByRole('dialog', { name: ESCALATE_TEXTS.lostTitle }, WAIT);
  },
};

/** A specialist's escalated field, with its sender and time limit (UC-16 V9). */
export const Specialist: Story = {
  args: { api: withPhotos(new EscalationCore([ESCALATED_TO_HER])), reviewer: Reviewer.Specialist },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await canvas.findByText(SPECIALIST_TEXTS.limit('30 nov 2025'), undefined, WAIT);
    await canvas.findByRole('button', { name: GIVE_BACK_TEXTS.act }, WAIT);
  },
};

/** The core gives a specialist no names, so she answers «Tampoco sé» or gives back. */
export const Nameless: Story = {
  args: {
    api: withPhotos(
      new EscalationCore([ESCALATED_TO_HER]).force(
        '/annotation/get_observation_field',
        refused(403),
      ),
    ),
    reviewer: Reviewer.Specialist,
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await canvas.findByText(SPECIALIST_TEXTS.unread, undefined, WAIT);
  },
};
