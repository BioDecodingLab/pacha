/**
 * The states of the review screen inside the application frame, with a fake core that answers as
 * UC-16's main scenario and its flows V5, V6, V11 and E5 do. The journeys of
 * `e2e/review-field.spec.ts` open these stories.
 */

import type { Meta, StoryObj } from '@storybook/react-vite';
import { type ReactNode, useState } from 'react';
import { expect, userEvent, within } from 'storybook/test';

import { CallOutcome } from '../../api/local-api.ts';
import { AvatarTone } from '../../components/Avatar.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable } from '../../shell/routes.tsx';
import { storyRows } from '../../shell/story-rows.ts';
import { contentOfDataAddress, MEDIA } from '../annotate-sequence/fixtures.ts';
import nightAddress from '../annotate-sequence/fixtures/night.png?inline';
import {
  ANIMALS,
  answeredOf,
  BOXED,
  COUNT_FIELD,
  COUNT_OF_ZERO,
  COUNT_WARNING,
  doubtfulField,
  EXPERT,
  fieldOf,
  MAIN,
  OTHER_FINAL,
  outcomeOf,
  type ReviewCore,
  reviewCore,
  SECOND,
  SHOWN,
  TWO_DOUBTS,
  under,
  UNKNOWN_STANDING,
  VALUES,
} from './fixtures.ts';
import { BOX_TEXTS, FLOW_TEXTS } from './flow-texts.ts';
import type { FieldOutcome } from './review-view.ts';
import { ReviewDoubtfulField } from './ReviewDoubtfulField.tsx';
import { CARD_TEXTS, END_REVIEW_TEXTS, REVIEW_TEXTS } from './review-texts.ts';

const NIGHT = contentOfDataAddress(nightAddress);

// Each photo of the sequence is the drawn night photo, as frame 50:1784 shows a night sequence.
const CONTENTS: Readonly<Record<string, string>> = Object.fromEntries(
  MEDIA.slice(0, 3).map((view) => [view.medium, NIGHT]),
);

// A core keeps the answers that it receives, so each story takes a core of its own.
const fresh = (): { readonly api: ReviewCore } => ({ api: reviewCore(CONTENTS) });

interface StoryProps {
  /** The fake core of the story. */
  readonly api: ReviewCore;
}

// The row «Revisar» of the window's route table keeps its place, and the story swaps only its
// screen for one that names the fake core's expert, so the sidebar marks «Revisar» as the window
// does.
const REVIEW_ID = screenId('revisar');

function ReviewInFrame({ api }: StoryProps): ReactNode {
  const [routes] = useState(
    () =>
      new RouteTable(
        storyRows(REVIEW_ID).map((route) =>
          route.id === REVIEW_ID
            ? {
                ...route,
                // The row «Revisar» hands every field of her batch a hand-back (UC-05 V2); the
                // footer draws it only while she is in a batch.
                Screen: () => <ReviewDoubtfulField member={EXPERT} onHandBack={() => undefined} />,
              }
            : route,
        ),
      ),
  );
  return (
    <ApplicationFrame
      routes={routes}
      api={api}
      person={{ name: 'Greta Ibarra', roles: 'Experto', tone: AvatarTone.Violet }}
    />
  );
}

const meta = {
  title: 'Screens/ReviewDoubtfulField',
  component: ReviewInFrame,
  parameters: { layout: 'fullscreen' },
  args: fresh(),
  beforeEach: () => {
    window.location.hash = `#/${REVIEW_ID}`;
  },
} satisfies Meta<typeof ReviewInFrame>;

export default meta;

type Story = StoryObj<typeof meta>;

const COUNT_FIELD_SEQUENCE = under(
  3,
  4,
  doubtfulField('0190f2a4-7c3e-7d1a-9b2c-3d4e5f6c0003', COUNT_FIELD),
);

async function blindField(canvasElement: HTMLElement): Promise<void> {
  await within(canvasElement).findByRole('region', { name: 'Campo con duda: especie' });
}

// Chooses margay and presses «Listo, siguiente», which saves the answer and reveals the field.
async function answerMargay(canvasElement: HTMLElement): Promise<void> {
  const canvas = within(canvasElement);
  await blindField(canvasElement);
  await userEvent.click(await canvas.findByRole('radio', { name: /margay/u }));
  await userEvent.click(canvas.getByRole('button', { name: /^Listo, siguiente/u }));
  await canvas.findByText(/Tu respuesta quedó guardada/u);
}

/** The field blind, as frame 50:1784 draws it (UC-16 steps 1 and 2). */
export const Blind: Story = {
  args: fresh(),
  play: async ({ canvasElement }) => {
    await blindField(canvasElement);
    await expect(within(canvasElement).getByText(/Su duda, las propuestas/u)).toBeVisible();
  },
};

/** She types in the species search and the list narrows to the matches. */
export const Searching: Story = {
  args: fresh(),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await blindField(canvasElement);
    await userEvent.type(canvas.getByRole('searchbox'), 'wiedii');
    await expect(await canvas.findByRole('radio', { name: /margay/u })).toBeVisible();
  },
};

/** She chose margay and has not saved it, so the footer says nothing is missing (UC-16 step 3). */
export const Chosen: Story = {
  args: fresh(),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await blindField(canvasElement);
    await userEvent.click(await canvas.findByRole('radio', { name: /margay/u }));
    // The list stays while the focus is in it. A click on the card leaves it, so the story shows
    // what frame 50:1784 draws: the box holding her choice, and no list.
    await userEvent.click(canvas.getByRole('heading', { name: 'Tu respuesta como experta' }));
    await expect(canvas.getByRole('searchbox')).toHaveValue('Leopardus wiedii · margay');
    await expect(canvas.queryByRole('radio', { name: /margay/u })).toBeNull();
  },
};

/** Her answer is saved, and the earlier answers and the rule appear, as frame 235:16388 draws them. */
export const Answered: Story = {
  args: fresh(),
  play: async ({ canvasElement }) => {
    await answerMargay(canvasElement);
    await expect(within(canvasElement).getByText('Respuesta bloqueada')).toBeVisible();
  },
};

/** The tab «Conversación» opens once she answered. */
export const Conversation: Story = {
  args: fresh(),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await answerMargay(canvasElement);
    await userEvent.click(canvas.getByRole('radio', { name: REVIEW_TEXTS.tabConversation }));
    await expect(await canvas.findByText(/Parece un tigrillo/u)).toBeVisible();
  },
};

/** She saves with no value chosen, and the band names what is missing (UC-16 step 3). */
export const MissingAnswer: Story = {
  args: fresh(),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await blindField(canvasElement);
    await userEvent.click(canvas.getByRole('button', { name: /^Listo, siguiente/u }));
    await expect(await canvas.findByText(/Falta responder Especie/u)).toBeVisible();
  },
};

/** A rule at the level Error blocks the save and the band names the rule and the field (UC-16 E5). */
export const Blocked: Story = {
  args: {
    api: reviewCore(CONTENTS, [COUNT_FIELD_SEQUENCE]).force(
      '/annotation/list_broken_consistency_rules',
      { outcome: CallOutcome.Done, answer: [COUNT_OF_ZERO] },
    ),
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.type(await canvas.findByRole('spinbutton'), '0');
    await userEvent.click(canvas.getByRole('button', { name: /^Listo, siguiente/u }));
    await expect(
      await canvas.findByText(/rompe la regla «un animal con cuenta cero»/u),
    ).toBeVisible();
  },
};

/** The core refuses her answer, and the footer says why (UC-16 V12). */
export const SaveFailed: Story = {
  args: {
    api: reviewCore(CONTENTS).force('/annotation/record_answer', {
      outcome: CallOutcome.Refused,
      refusal: { status: 409, body: { exception: 'AnswerLocked' } },
    }),
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await blindField(canvasElement);
    await userEvent.click(await canvas.findByRole('radio', { name: /margay/u }));
    await userEvent.click(canvas.getByRole('button', { name: /^Listo, siguiente/u }));
    await expect(await canvas.findByText(/ya está bloqueada/u)).toBeVisible();
  },
};

/** A count above the tracks asks for a second look, as frame 926:137802 draws it (UC-16 E5). */
export const SecondLook: Story = {
  args: {
    api: reviewCore(CONTENTS, [COUNT_FIELD_SEQUENCE]).force(
      '/annotation/list_broken_consistency_rules',
      { outcome: CallOutcome.Done, answer: [COUNT_WARNING] },
    ),
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.type(await canvas.findByRole('spinbutton'), '2');
    await userEvent.click(canvas.getByRole('button', { name: /^Listo, siguiente/u }));
    const dialog = await within(document.body).findByRole('dialog', {
      name: 'Mira otra vez la cuenta',
    });
    await expect(within(dialog).getByRole('button', { name: /^Revisar la cuenta/u })).toHaveFocus();
  },
};

/** The core does not answer, and the screen offers to read again. */
export const CoreUnavailable: Story = {
  args: {
    api: reviewCore(CONTENTS).force('/annotation/get_next_doubtful_field', {
      outcome: CallOutcome.CoreUnavailable,
    }),
  },
  play: async ({ canvasElement }) => {
    await expect(
      await within(canvasElement).findByRole('button', { name: REVIEW_TEXTS.retry }),
    ).toBeVisible();
  },
};

/** Her last field is answered, and the question asks whether she ends the batch (UC-16 V6). */
export const EndQuestion: Story = {
  args: { api: reviewCore(CONTENTS, [MAIN]) },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await answerMargay(canvasElement);
    await userEvent.click(canvas.getByRole('button', { name: /^Listo, siguiente/u }));
    const dialog = await within(document.body).findByRole('dialog', {
      name: END_REVIEW_TEXTS.question,
    });
    await expect(
      within(dialog).getByRole('button', { name: END_REVIEW_TEXTS.review }),
    ).toHaveFocus();
  },
};

/** She ended the batch, and the assignment is Complete, as frame 927:139341 draws it (V6). */
export const BatchEnded: Story = {
  args: { api: reviewCore(CONTENTS, [MAIN]) },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await answerMargay(canvasElement);
    await userEvent.click(canvas.getByRole('button', { name: /^Listo, siguiente/u }));
    const question = await within(document.body).findByRole('dialog', {
      name: END_REVIEW_TEXTS.question,
    });
    await userEvent.click(within(question).getByRole('button', { name: END_REVIEW_TEXTS.end }));
    await within(document.body).findByRole('dialog', { name: END_REVIEW_TEXTS.completedTitle });
  },
};

/** She moved the detector's box before she answers (UC-16 V1). */
export const BoxDrawn: Story = {
  args: { api: reviewCore(CONTENTS, [BOXED, SECOND]) },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const box = await canvas.findByRole('button', { name: /^Caja de Animal 1/u });
    box.focus();
    await userEvent.keyboard('{ArrowRight}{Enter}');
    await expect(await canvas.findByText(BOX_TEXTS.pending(1))).toBeVisible();
  },
};

/**
 * After her answer the core counts one person in the tracks and three photos that are not public
 * (UC-16 V8).
 */
export const PersonCounted: Story = {
  args: {
    api: reviewCore(CONTENTS).force('/annotation/get_people_and_vehicles', {
      outcome: CallOutcome.Done,
      answer: {
        people: 1,
        vehicles: 0,
        media_not_public: MEDIA.slice(0, 3).map((view) => view.medium),
      },
    }),
  },
  play: async ({ canvasElement }) => {
    await answerAndLock(canvasElement);
    await expect(
      await within(canvasElement).findByText(FLOW_TEXTS.people(1, 0)),
    ).toBeInTheDocument();
  },
};

/** Two of the three animals of the sequence have a flagged species (UC-16 V4). */
export const SeveralDoubts: Story = {
  args: { api: reviewCore(CONTENTS, [TWO_DOUBTS, SECOND]) },
  play: async ({ canvasElement }) => {
    await expect(
      await within(canvasElement).findByRole('button', { name: /Especie del Animal 3/u }),
    ).toBeVisible();
  },
};

/** Two doubts, the second on a field that was Final: her answer on it reopens it (UC-16 V10). */
export const OtherFieldFinal: Story = {
  args: { api: reviewCore(CONTENTS, [OTHER_FINAL, SECOND]) },
  play: async ({ canvasElement }) => {
    await expect(
      await within(canvasElement).findByRole('button', { name: /Especie del Animal 3/u }),
    ).toBeVisible();
  },
};

// A core whose reveal of the main field gives the outcome of one flow.
function revealing(extra: Partial<FieldOutcome>): ReviewCore {
  const { field } = fieldOf(MAIN);
  return reviewCore(CONTENTS).force('/annotation/get_answered_field', {
    outcome: CallOutcome.Done,
    answer: answeredOf(field, { outcome: outcomeOf(field, extra) }),
  });
}

// Answers margay and waits for the lock's note, which is the last read of the reveal.
async function answerAndLock(canvasElement: HTMLElement): Promise<void> {
  const canvas = within(canvasElement);
  await answerMargay(canvasElement);
  await canvas.findByRole('link', { name: FLOW_TEXTS.addComment });
  await expect(canvas.getByText(CARD_TEXTS.locked)).toBeInTheDocument();
}

const BASE = outcomeOf(ANIMALS.first).answer;

/** Her unknown counts as a vote, and the field waits for another expert (UC-16 V2). */
export const UnknownSaved: Story = {
  args: {
    api: revealing({
      answer: {
        ...BASE,
        kind: 'unknown',
        value: null,
        rank: null,
        comment: 'solo se ve una sombra',
      },
      standing: UNKNOWN_STANDING,
    }),
  },
  play: async ({ canvasElement }) => {
    await answerAndLock(canvasElement);
    await expect(within(canvasElement).getByText(FLOW_TEXTS.unknownCounts)).toBeInTheDocument();
  },
};

/** Her answer of the genus counts at that rank and above (UC-16 V3). */
export const CoarserRank: Story = {
  args: { api: revealing({ answer: { ...BASE, rank: 'genus', value: VALUES.leopardus } }) },
  play: async ({ canvasElement }) => {
    await answerAndLock(canvasElement);
    await expect(
      within(canvasElement).getByText(FLOW_TEXTS.coarserCounts(FLOW_TEXTS.ranks.genus)),
    ).toBeInTheDocument();
  },
};

/** Her answer reopened a field that was Final (UC-16 V10). */
export const Reopened: Story = {
  args: { api: revealing({ was_final_when_answered: true }) },
  play: async ({ canvasElement }) => {
    await answerAndLock(canvasElement);
    await expect(within(canvasElement).getByText(FLOW_TEXTS.reopenedTold)).toBeInTheDocument();
  },
};

/** She showed the answers and is the only active expert: marked not blind (UC-16 E9). */
export const ShownAlone: Story = {
  args: { api: reviewCore(CONTENTS, [SHOWN, SECOND]) },
  play: async ({ canvasElement }) => {
    await expect(await within(canvasElement).findByText(FLOW_TEXTS.notBlind)).toBeVisible();
  },
};

/** A field whose answers she showed, reached with the arrows, takes no answer (UC-16 E9). */
export const ShownForAnother: Story = {
  args: { api: reviewCore(CONTENTS, [SECOND, SHOWN]) },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await blindField(canvasElement);
    await userEvent.click(canvas.getByRole('button', { name: REVIEW_TEXTS.nextField }));
    await expect(await canvas.findByText(FLOW_TEXTS.shownOther)).toBeVisible();
  },
};
