import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { CallOutcome, type OperationInput, type OperationPath } from '../../api/local-api.ts';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable, ScreenGroup } from '../../shell/routes.tsx';
import { renderWithAnswers } from '../../testing/render-with-answers.ts';
import { MEDIA, required } from '../annotate-sequence/fixtures.ts';
import { TEXTS } from '../annotate-sequence/texts.ts';
import { TRACK_TEXTS } from '../annotate-sequence/track-texts.ts';
import { EscalationCore } from '../escalation/fixtures.ts';
import { ESCALATE_TEXTS } from '../escalation/texts.ts';
import {
  ANIMALS,
  answeredOf,
  BOXED,
  COUNT_WARNING,
  doubtfulField,
  EXPERT,
  fieldOf,
  MAIN,
  outcomeOf,
  PEOPLE,
  type ReviewCore,
  reviewCore,
  SECOND,
  SHOWN,
  SPECIES_FIELD,
  STAGE_FIELD,
  TWO_DOUBTS,
} from './fixtures.ts';
import { BOX_TEXTS, FLOW_TEXTS } from './flow-texts.ts';
import { ReviewDoubtfulField } from './ReviewDoubtfulField.tsx';
import { CARD_TEXTS, END_REVIEW_TEXTS, REVIEW_TEXTS } from './review-texts.ts';
import type { SequenceUnderReview } from './review-view.ts';

// Each medium's file is a few invented bytes; jsdom decodes no image, so any bytes serve.
const CONTENTS = Object.fromEntries(MEDIA.map((view) => [view.medium, 'AAEC']));

// Radix's controls need what jsdom lacks, as the canvas's own tests arrange.
class StillObserver {
  observe(): void {
    // jsdom draws nothing, so no size ever changes.
  }
  unobserve(): void {
    // Nothing is observed.
  }
  disconnect(): void {
    // Nothing is observed.
  }
}

const STAGE_NAME = /^Vista de la secuencia/u;

const POINTER = ['hasPointerCapture', 'releasePointerCapture', 'scrollIntoView'] as const;

beforeEach(() => {
  for (const name of POINTER) {
    Object.defineProperty(Element.prototype, name, { value: () => false, configurable: true });
  }
  vi.stubGlobal('innerWidth', 1440);
  vi.stubGlobal('ResizeObserver', StillObserver);
  vi.stubGlobal('URL', {
    ...URL,
    createObjectURL: () => 'blob:test/1',
    revokeObjectURL: () => undefined,
  });
});

afterEach(() => {
  cleanup();
  for (const name of POINTER) {
    Reflect.deleteProperty(Element.prototype, name);
  }
  vi.unstubAllGlobals();
});

async function arrange(
  fields: readonly SequenceUnderReview[] = [MAIN, SECOND],
  core: ReviewCore = reviewCore(CONTENTS, fields),
): Promise<ReviewCore> {
  const routes = new RouteTable([
    {
      id: screenId('revisar'),
      group: ScreenGroup.MyWork,
      label: 'Revisar',
      icon: null,
      Screen: () => <ReviewDoubtfulField member={EXPERT} />,
    },
  ]);
  await renderWithAnswers(() => {
    render(<ApplicationFrame routes={routes} api={core} />);
  });
  return core;
}

function inputs<P extends OperationPath>(core: ReviewCore, path: P): OperationInput<P>[] {
  return core.calls
    .filter((call) => call.path === path)
    .map((call) => call.input as OperationInput<P>);
}

const done = <T,>(answer: T) => ({ outcome: CallOutcome.Done, answer }) as const;

const picker = (): Promise<HTMLElement> => screen.findByRole('radio', { name: /margay/u });

const save = (): Promise<void> =>
  userEvent.click(screen.getByRole('button', { name: /^Listo, siguiente/u }));

async function answerMargay(): Promise<void> {
  await userEvent.click(await picker());
  await save();
}

const locked = (): Promise<HTMLElement> => screen.findByText(CARD_TEXTS.locked);

// Draws the box that the keyboard offers: N, Enter for the draft and Enter to place it.
async function drawBox(): Promise<void> {
  const stage = await screen.findByRole('region', { name: STAGE_NAME });
  await waitFor(() => {
    expect(within(stage).getByRole('img')).toBeInTheDocument();
  });
  stage.focus();
  await userEvent.keyboard('n');
  stage.focus();
  await userEvent.keyboard('{Enter}');
  const draft = await screen.findByRole('button', { name: TRACK_TEXTS.draftLabel });
  fireEvent.keyDown(draft, { key: 'Enter' });
}

const tracksSent = (core: ReviewCore) =>
  required(inputs(core, '/annotation/record_answer')[0]).answer.tracks;

describe('her boxes before she answers (UC-16 V1 and V8)', () => {
  it('sends a box that she drew on the animal with her answer', async () => {
    const core = await arrange();
    await picker();

    await drawBox();
    expect(screen.getByText(BOX_TEXTS.pending(1))).toBeInTheDocument();
    await answerMargay();

    await locked();
    expect(tracksSent(core)).toEqual([
      {
        track: ANIMALS.first,
        kind: 'animal',
        boxes: [expect.objectContaining({ media: MEDIA[0]?.medium, origin: 'PlacedByPerson' })],
      },
    ]);
    // The consistency rules read the same boxes.
    expect(inputs(core, '/annotation/list_broken_consistency_rules')[0]?.answer.tracks).toEqual(
      tracksSent(core),
    );
    expect(screen.queryByRole('region', { name: BOX_TEXTS.title })).not.toBeInTheDocument();
  });

  it('sends the detector’s box as she moved it', async () => {
    const core = await arrange([BOXED, SECOND]);
    const box = await screen.findByRole('button', { name: /^Caja de Animal 1/u });

    box.focus();
    fireEvent.keyDown(box, { key: 'ArrowRight' });
    fireEvent.keyDown(box, { key: 'Enter' });
    await screen.findByText(BOX_TEXTS.pending(1));
    await answerMargay();

    await locked();
    const [edit] = tracksSent(core);
    expect(edit?.track).toBe(ANIMALS.first);
    expect(edit?.boxes[0]?.bbox_x).toBeGreaterThan(0.3);
  });

  it('marks a box of a person with that kind and names no track', async () => {
    const core = await arrange();
    await picker();

    await userEvent.click(screen.getByRole('button', { name: /^Dibujar caja/u }));
    await userEvent.click(screen.getByRole('radio', { name: BOX_TEXTS.kinds.person }));
    await drawBox();
    await answerMargay();

    await locked();
    expect(tracksSent(core)).toEqual([expect.objectContaining({ track: null, kind: 'person' })]);
  });

  it('shows her boxes and offers no tool once her answer is saved', async () => {
    const core = await arrange();
    await picker();
    await drawBox();

    await answerMargay();
    await locked();

    expect(screen.queryByRole('button', { name: /^Dibujar caja/u })).not.toBeInTheDocument();
    const box = screen.getByRole('button', { name: /^Caja de Animal 1/u });
    const place = box.getAttribute('style');
    fireEvent.keyDown(box, { key: 'ArrowRight' });
    fireEvent.keyDown(box, { key: 'Enter' });
    expect(box.getAttribute('style')).toBe(place);
    // The drawing tool that she used is put away, and the pointer drags no box.
    const layer = required(document.querySelector<HTMLElement>('.annotate-layer') ?? undefined);
    layer.getBoundingClientRect = () => new DOMRect(0, 0, 100, 100);
    expect(layer).not.toHaveClass('annotate-layer--drawing');
    fireEvent.pointerDown(box, { clientX: 40, clientY: 40 });
    fireEvent.pointerMove(layer, { clientX: 60, clientY: 40 });
    expect(box.getAttribute('style')).toBe(place);
    expect(inputs(core, '/annotation/record_answer')).toHaveLength(1);
  });

  it('places no box from a draft that is still open while her answer saves', async () => {
    const core = await arrange();
    await picker();
    const stage = await screen.findByRole('region', { name: STAGE_NAME });
    await waitFor(() => {
      expect(within(stage).getByRole('img')).toBeInTheDocument();
    });
    stage.focus();
    await userEvent.keyboard('n');
    stage.focus();
    await userEvent.keyboard('{Enter}');
    const draft = await screen.findByRole('button', { name: TRACK_TEXTS.draftLabel });
    const release = core.hold('/annotation/record_answer');
    await answerMargay();

    fireEvent.keyDown(draft, { key: 'Enter' });

    release();
    await locked();
    expect(screen.queryByRole('button', { name: /^Caja de Animal 1/u })).not.toBeInTheDocument();
  });

  it('moves no box of another animal, which belongs to her answer on that animal', async () => {
    const own = required(BOXED.tracks[0]);
    const other = { ...own, track: ANIMALS.third, number: 3 };
    const core = await arrange([{ ...BOXED, tracks: [own, other] }, SECOND]);
    const box = await screen.findByRole('button', { name: /^Caja de Animal 3/u });

    fireEvent.focus(box);
    expect(box).toHaveAttribute('aria-pressed', 'true');
    expect(box.querySelector('.annotate-box__handle')).toBeNull();
    const place = box.getAttribute('style');
    fireEvent.keyDown(box, { key: 'ArrowRight' });
    const layer = required(document.querySelector<HTMLElement>('.annotate-layer') ?? undefined);
    layer.getBoundingClientRect = () => new DOMRect(0, 0, 100, 100);
    fireEvent.pointerDown(box, { clientX: 40, clientY: 40 });
    fireEvent.pointerMove(layer, { clientX: 60, clientY: 40 });
    expect(box.getAttribute('style')).toBe(place);
    fireEvent.pointerUp(layer);
    await answerMargay();

    await locked();
    expect(tracksSent(core)).toEqual([]);
  });

  it('draws only the detector’s boxes until her answer shows', async () => {
    const [track] = BOXED.tracks;
    const detected = required(track?.boxes[0]);
    const annotators = { ...detected, bbox_x: 0.7, origin: 'PlacedByPerson' } as const;
    const boxed = { ...required(track), boxes: [detected, annotators] };
    // No doubt is about the second animal, and its placed box is hidden all the same.
    const other = { ...boxed, track: ANIMALS.third, number: 3 };
    await arrange([{ ...BOXED, tracks: [boxed, other] }, SECOND]);
    const lefts = async (): Promise<string[]> => [
      (await screen.findByRole('button', { name: /^Caja de Animal 1/u })).style.left,
      (await screen.findByRole('button', { name: /^Caja de Animal 3/u })).style.left,
    ];

    expect(await lefts()).toEqual(['30%', '30%']);
    await answerMargay();
    await locked();
    expect(await lefts()).toEqual(['70%', '70%']);
  });

  it.each([
    ['its own animal', ANIMALS.third],
    ['no single animal', null],
  ])(
    'keeps a placed box hidden after another answer while a doubt about %s waits',
    async (_, animal) => {
      const detected = required(required(BOXED.tracks[0]).boxes[0]);
      const annotators = { ...detected, bbox_x: 0.7, origin: 'PlacedByPerson' } as const;
      const tracks = TWO_DOUBTS.tracks.map((track) => ({
        ...track,
        boxes: [detected, annotators],
      }));
      const fields = [fieldOf(TWO_DOUBTS), { ...required(TWO_DOUBTS.fields[1]), animal }];
      await arrange([{ ...TWO_DOUBTS, fields, tracks }, SECOND]);
      await picker();

      await answerMargay();

      await locked();
      expect(screen.getByRole('button', { name: /^Caja de Animal 3/u }).style.left).toBe('30%');
      // A doubt about no single animal hides the placed boxes of every animal.
      expect(screen.getByRole('button', { name: /^Caja de Animal 1/u }).style.left).toBe(
        animal === null ? '30%' : '70%',
      );
    },
  );

  it.each(['draws', 'moves'] as const)(
    'sends a box that she %s on a person’s track with that kind',
    async (act) => {
      const own = { ...required(BOXED.tracks[0]), kind: 'person' as const };
      const core = await arrange([{ ...BOXED, tracks: [own] }, SECOND]);
      const box = await screen.findByRole('button', { name: /^Caja de Persona 1/u });

      if (act === 'draws') {
        await drawBox();
      } else {
        box.focus();
        fireEvent.keyDown(box, { key: 'ArrowRight' });
        fireEvent.keyDown(box, { key: 'Enter' });
      }
      await screen.findByText(BOX_TEXTS.pending(1));
      await answerMargay();

      await locked();
      expect(tracksSent(core)).toEqual([
        expect.objectContaining({ track: ANIMALS.first, kind: 'person' }),
      ]);
    },
  );

  it('keeps her box on one photo when she draws on the next', async () => {
    const core = await arrange();
    await picker();
    await drawBox();

    await userEvent.click(screen.getByRole('button', { name: TEXTS.nextMedium }));
    await drawBox();

    expect(await screen.findByText(BOX_TEXTS.pending(2))).toBeInTheDocument();
    await answerMargay();
    await locked();
    expect(tracksSent(core)[0]?.boxes.map((box) => box.media)).toEqual([
      MEDIA[0]?.medium,
      MEDIA[1]?.medium,
    ]);
  });

  it('keeps the first person when she draws a second one on the same photo', async () => {
    const core = await arrange();
    await picker();
    await userEvent.click(screen.getByRole('button', { name: /^Dibujar caja/u }));
    await userEvent.click(screen.getByRole('radio', { name: BOX_TEXTS.kinds.person }));

    await drawBox();
    await drawBox();
    await answerMargay();

    await locked();
    expect(tracksSent(core).flatMap((edit) => edit.boxes)).toHaveLength(2);
  });

  it('starts a track for a box on a field that is about no animal', async () => {
    const field = doubtfulField(fieldOf(MAIN).field, SPECIES_FIELD, { animal: null });
    const core = await arrange([{ ...MAIN, fields: [field] }, SECOND]);
    await picker();

    await drawBox();
    await answerMargay();

    await locked();
    expect(tracksSent(core)).toEqual([expect.objectContaining({ track: null })]);
  });

  it('takes no box while her answer saves', async () => {
    const core = await arrange();
    await picker();
    const release = core.hold('/annotation/record_answer');

    await answerMargay();

    expect(screen.queryByRole('button', { name: /^Dibujar caja/u })).not.toBeInTheDocument();
    release();
    await locked();
  });

  it('keeps her boxes with the field that she sets aside', async () => {
    const core = await arrange();
    await picker();
    await drawBox();

    await userEvent.click(screen.getByRole('button', { name: /^Luego/u }));

    await waitFor(() => {
      expect(inputs(core, '/annotation/set_aside_field')[0]?.work.tracks).toHaveLength(1);
    });
  });

  it('shows the card of her boxes only while she draws', async () => {
    await arrange();
    await picker();
    expect(screen.queryByRole('region', { name: BOX_TEXTS.title })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: /^Dibujar caja/u }));

    expect(screen.getByRole('region', { name: BOX_TEXTS.title })).toBeInTheDocument();
  });

  it('puts the drawing tool away with V and with Escape', async () => {
    await arrange();
    await picker();
    const stage = await screen.findByRole('region', { name: STAGE_NAME });
    const card = (): HTMLElement | null => screen.queryByRole('region', { name: BOX_TEXTS.title });

    for (const key of ['v', '{Escape}']) {
      stage.focus();
      await userEvent.keyboard('n');
      expect(card()).toBeInTheDocument();
      stage.focus();
      await userEvent.keyboard(key);
      expect(card()).not.toBeInTheDocument();
    }
  });

  it('drops her boxes when she asks to', async () => {
    const core = await arrange();
    await picker();
    await drawBox();

    await userEvent.click(screen.getByRole('button', { name: BOX_TEXTS.discard }));
    await answerMargay();

    await locked();
    expect(tracksSent(core)).toEqual([]);
  });

  it('offers no box on a video', async () => {
    const clip = {
      ...MAIN,
      media: MAIN.media.map((medium) => ({ ...medium, kind: 'clip' as const })),
    };
    await arrange([clip]);
    await picker();

    expect(screen.queryByRole('button', { name: /^Dibujar caja/u })).not.toBeInTheDocument();
  });
});

describe('several doubts in one sequence (UC-16 V4)', () => {
  const items = async (): Promise<HTMLElement[]> =>
    within(await screen.findByRole('region', { name: FLOW_TEXTS.doubtsTitle })).findAllByRole(
      'button',
      { name: /Especie del Animal/u },
    );

  it('lists each doubt with who flagged it and answers each before the next sequence', async () => {
    const core = await arrange([TWO_DOUBTS, SECOND]);
    const [first, third] = await items();
    expect(first).toHaveTextContent(`Especie del Animal 1`);
    expect(first).toHaveTextContent(PEOPLE.flagger);
    expect(third).toHaveTextContent('Especie del Animal 3');
    expect(third).toHaveTextContent(PEOPLE.annotator);
    const reads = inputs(core, '/annotation/get_next_doubtful_field').length;

    await answerMargay();
    await locked();
    await save();

    // The second doubt waits, so no new sequence is read.
    await picker();
    expect(inputs(core, '/annotation/get_next_doubtful_field')).toHaveLength(reads);
    await answerMargay();
    await locked();
    expect(inputs(core, '/annotation/record_answer').map((one) => one.field_of_a_sequence)).toEqual(
      TWO_DOUBTS.fields.map((one) => one.field),
    );
    await save();
    await waitFor(() => {
      expect(inputs(core, '/annotation/get_next_doubtful_field')).toHaveLength(reads + 1);
    });
  });

  it('keeps the answer of a doubt that she comes back to', async () => {
    const core = await arrange([TWO_DOUBTS, SECOND]);
    await answerMargay();
    await locked();

    const [, third] = await items();
    await userEvent.click(required(third));
    await picker();
    // The doubt on screen keeps the focus, so her keys still work.
    const [first, current] = await items();
    expect(current).toHaveFocus();
    await userEvent.click(required(first));

    await locked();
    expect(inputs(core, '/annotation/record_answer')).toHaveLength(1);
  });

  it('leaves the cards of the sequence off the conversation tab', async () => {
    await arrange([TWO_DOUBTS, SECOND]);
    await answerMargay();
    await locked();

    await userEvent.click(screen.getByText(REVIEW_TEXTS.tabConversation));

    expect(screen.queryByRole('region', { name: FLOW_TEXTS.doubtsTitle })).not.toBeInTheDocument();
  });

  it('keeps the value that she chose while she looks at another doubt', async () => {
    await arrange([TWO_DOUBTS, SECOND]);
    await userEvent.click(await picker());

    const [, third] = await items();
    await userEvent.click(required(third));
    expect(await picker()).not.toBeChecked();
    const [first] = await items();
    await userEvent.click(required(first));

    // The search box shows the chosen value, and the rows close.
    expect(await screen.findByDisplayValue(/margay/u)).toBeInTheDocument();
  });

  it('takes her to no other doubt while her answer saves', async () => {
    const core = await arrange([TWO_DOUBTS, SECOND]);
    await items();
    await picker();
    const release = core.hold('/annotation/record_answer');

    await answerMargay();

    for (const item of await items()) {
      expect(item).toBeDisabled();
    }
    release();
    await locked();
  });

  it('asks for the next sequence when no other doubt takes an answer', async () => {
    const shownTwice = {
      ...TWO_DOUBTS,
      fields: TWO_DOUBTS.fields.map((field) => ({ ...field, not_blind: true })),
    };
    const core = await arrange([SECOND, shownTwice]);
    await picker();
    await userEvent.click(screen.getByRole('button', { name: REVIEW_TEXTS.nextField }));
    await screen.findByText(FLOW_TEXTS.shownOther);
    const reads = inputs(core, '/annotation/get_next_doubtful_field').length;

    await save();

    await waitFor(() => {
      expect(inputs(core, '/annotation/get_next_doubtful_field')).toHaveLength(reads + 1);
    });
  });

  it('calls a doubt «El campo» when the field’s name cannot be read', async () => {
    const core = reviewCore(CONTENTS, [TWO_DOUBTS]);
    core.force('/annotation/get_observation_field', { outcome: CallOutcome.CoreUnavailable });
    await arrange([TWO_DOUBTS], core);

    const list = await screen.findByRole('region', { name: FLOW_TEXTS.doubtsTitle });

    const first = await within(list).findByRole('button', { name: /^El campo del Animal 1/u });
    expect(first).toHaveTextContent('en el campo');
  });

  it('shows the doubt that the core gives after she set another one aside', async () => {
    const core = await arrange([TWO_DOUBTS, SECOND]);
    const [, third] = await items();
    await userEvent.click(required(third));
    await picker();
    const reads = inputs(core, '/annotation/get_next_doubtful_field').length;

    await userEvent.click(screen.getByRole('button', { name: /^Luego/u }));

    await waitFor(() => {
      expect(inputs(core, '/annotation/get_next_doubtful_field')).toHaveLength(reads + 1);
    });
    await waitFor(async () => {
      const [first] = await items();
      expect(first).toHaveAttribute('aria-current', 'true');
    });
  });

  it('shows the reveal of an answered doubt that the arrows bring back', async () => {
    const core = await arrange([TWO_DOUBTS, SECOND]);
    const [, third] = await items();
    await userEvent.click(required(third));
    await answerMargay();
    await locked();

    await userEvent.click(screen.getByRole('button', { name: REVIEW_TEXTS.nextField }));
    await waitFor(() => {
      expect(
        screen.queryByRole('region', { name: FLOW_TEXTS.doubtsTitle }),
      ).not.toBeInTheDocument();
    });
    await picker();
    await userEvent.click(screen.getByRole('button', { name: REVIEW_TEXTS.previousField }));
    const [, again] = await items();
    await userEvent.click(required(again));

    await locked();
    expect(inputs(core, '/annotation/record_answer')).toHaveLength(1);
  });

  it('moves with the arrows from the doubt on screen and shows the field that the core gives', async () => {
    const core = await arrange([TWO_DOUBTS, SECOND]);
    const [, third] = await items();
    await userEvent.click(required(third));
    await picker();

    await userEvent.click(screen.getByRole('button', { name: REVIEW_TEXTS.nextField }));

    await waitFor(() => {
      expect(
        screen.queryByRole('region', { name: FLOW_TEXTS.doubtsTitle }),
      ).not.toBeInTheDocument();
    });
    await picker();
    expect(inputs(core, '/annotation/get_adjacent_doubtful_field')[0]?.field_of_a_sequence).toBe(
      TWO_DOUBTS.fields[1]?.field,
    );
  });

  it('asks the reveal of each doubt of a sequence reached with the arrows', async () => {
    const core = await arrange([MAIN, TWO_DOUBTS]);
    await picker();

    await userEvent.click(screen.getByRole('button', { name: REVIEW_TEXTS.nextField }));

    await items();
    expect(
      inputs(core, '/annotation/get_answered_field').map((one) => one.field_of_a_sequence),
    ).toEqual(TWO_DOUBTS.fields.map((one) => one.field));
  });
});

// Answers the main field and gives the reveal that the test sets.
async function reveal(
  prepare: (core: ReviewCore) => void,
  fields?: readonly SequenceUnderReview[],
): Promise<ReviewCore> {
  const core = reviewCore(CONTENTS, fields);
  prepare(core);
  await arrange(fields, core);
  await answerMargay();
  await locked();
  return core;
}

const outcomeWith = (extra: Parameters<typeof outcomeOf>[1]) => (core: ReviewCore) => {
  const field = fieldOf(MAIN).field;
  core.force(
    '/annotation/get_answered_field',
    done(answeredOf(field, { outcome: outcomeOf(field, extra) })),
  );
};

describe('her work on each doubt of a sequence (UC-16 V4)', () => {
  const doubt = async (name: RegExp): Promise<HTMLElement> =>
    within(await screen.findByRole('region', { name: FLOW_TEXTS.doubtsTitle })).findByRole(
      'button',
      { name },
    );
  const pick = async (name: RegExp): Promise<void> => {
    await userEvent.click(await doubt(name));
    await picker();
  };
  const first = /Especie del Animal 1/u;
  const third = /Especie del Animal 3/u;

  it('sends and drops the boxes of each doubt apart', async () => {
    const core = await arrange([TWO_DOUBTS, SECOND]);
    await picker();
    await drawBox();

    await pick(third);
    await drawBox();
    await userEvent.click(screen.getByRole('button', { name: BOX_TEXTS.discard }));
    await answerMargay();

    await locked();
    expect(tracksSent(core)).toEqual([]);
    await pick(first);
    expect(screen.getByText(BOX_TEXTS.pending(1))).toBeInTheDocument();
  });

  it('keeps the comment that she wrote while she looks at another doubt', async () => {
    await arrange([TWO_DOUBTS, SECOND]);
    await picker();
    await userEvent.click(screen.getByRole('button', { name: FLOW_TEXTS.addComment }));
    await userEvent.type(screen.getByRole('textbox', { name: FLOW_TEXTS.commentLabel }), 'sombra');

    await pick(third);
    expect(
      screen.queryByRole('textbox', { name: FLOW_TEXTS.commentLabel }),
    ).not.toBeInTheDocument();
    await pick(first);

    expect(screen.getByRole('textbox', { name: FLOW_TEXTS.commentLabel })).toHaveValue('sombra');
  });

  it('takes no focus to the list when the screen opens', async () => {
    await arrange([TWO_DOUBTS, SECOND]);
    await picker();

    expect(await doubt(first)).not.toHaveFocus();
  });

  it('shows a doubt that the core says she answered, and the footer skips it', async () => {
    const core = await arrange([TWO_DOUBTS, SECOND]);
    await pick(third);
    await answerMargay();
    await locked();
    await userEvent.click(screen.getByRole('button', { name: REVIEW_TEXTS.nextField }));
    await waitFor(() => {
      expect(screen.queryByRole('region', { name: FLOW_TEXTS.doubtsTitle })).toBeNull();
    });
    await userEvent.click(screen.getByRole('button', { name: REVIEW_TEXTS.previousField }));
    expect(await doubt(third)).toHaveTextContent(FLOW_TEXTS.doubtAnswered);
    const reads = inputs(core, '/annotation/get_next_doubtful_field').length;

    await answerMargay();
    await locked();
    await save();

    await waitFor(() => {
      expect(inputs(core, '/annotation/get_next_doubtful_field')).toHaveLength(reads + 1);
    });
  });

  const twoTracks = (animal: string | null): SequenceUnderReview => ({
    ...TWO_DOUBTS,
    fields: [{ ...required(TWO_DOUBTS.fields[1]), animal }],
    tracks: TWO_DOUBTS.tracks.filter((track) => track.number !== 2),
  });

  it('lists both doubts of a sequence of one animal (UC-16 V10)', async () => {
    const stage = doubtfulField('0190f2a4-7c3e-7d1a-9b2c-3d4e5f6c0104', STAGE_FIELD, {
      animal: ANIMALS.first,
    });
    const tracks = TWO_DOUBTS.tracks.slice(0, 1);
    await arrange([{ ...TWO_DOUBTS, fields: [fieldOf(TWO_DOUBTS), stage], tracks }, SECOND]);
    await picker();

    const list = await screen.findByRole('region', { name: FLOW_TEXTS.doubtsTitle });
    expect(within(list).getAllByRole('button')).toHaveLength(2);
  });

  it('goes to a shown doubt that the core offered before it counts the people', async () => {
    const [blind, other] = TWO_DOUBTS.fields;
    const fields = [required(blind), { ...required(other), not_blind: true }];
    const core = await arrange([{ ...TWO_DOUBTS, fields }, SECOND]);

    await answerMargay();

    await locked();
    expect(inputs(core, '/annotation/get_people_and_vehicles')).toHaveLength(0);
    await save();
    expect(await screen.findByText(FLOW_TEXTS.shownAlone)).toBeInTheDocument();
  });

  it('names the animal of the one doubt in a sequence of several animals', async () => {
    await arrange([twoTracks(ANIMALS.third), SECOND]);
    await picker();

    expect(await doubt(third)).toHaveAttribute('aria-current', 'true');
  });

  it('lists no doubt for one field about no single animal', async () => {
    await arrange([twoTracks(null), SECOND]);
    await picker();

    expect(screen.queryByRole('region', { name: FLOW_TEXTS.doubtsTitle })).toBeNull();
  });

  it('leaves the focus on the list when a comment box comes back with its doubt', async () => {
    await arrange([TWO_DOUBTS, SECOND]);
    await picker();
    await userEvent.click(screen.getByRole('button', { name: FLOW_TEXTS.addComment }));
    await userEvent.type(screen.getByRole('textbox', { name: FLOW_TEXTS.commentLabel }), 'sombra');
    await pick(third);

    await pick(first);

    expect(screen.getByRole('textbox', { name: FLOW_TEXTS.commentLabel })).toBeInTheDocument();
    expect(await doubt(first)).toHaveFocus();
  });

  it('shows each answered doubt as answered when she goes back to her answers', async () => {
    const core = await arrange([TWO_DOUBTS, SECOND]);
    await answerMargay();
    await locked();
    await save();
    await picker();
    await answerMargay();
    await locked();
    await save();
    await waitFor(() => {
      expect(screen.queryByRole('region', { name: FLOW_TEXTS.doubtsTitle })).toBeNull();
    });
    core.force('/annotation/get_next_doubtful_field', done(null));
    await picker();
    await userEvent.click(screen.getByRole('button', { name: /^Luego/u }));

    await userEvent.click(await screen.findByRole('button', { name: END_REVIEW_TEXTS.review }));

    await locked();
    expect(await doubt(first)).toHaveTextContent(FLOW_TEXTS.doubtAnswered);
    expect(await doubt(third)).toHaveTextContent(FLOW_TEXTS.doubtAnswered);
  });

  it('names a person’s track as a person in the list and on the photo', async () => {
    const [box] = required(BOXED.tracks[0]).boxes;
    const tracks = TWO_DOUBTS.tracks.map((track) =>
      track.number === 3 ? { ...track, kind: 'person' as const, boxes: [required(box)] } : track,
    );
    await arrange([{ ...TWO_DOUBTS, tracks }, SECOND]);

    expect(await doubt(/Especie de la Persona 3/u)).toBeInTheDocument();
    expect(await screen.findByRole('button', { name: /^Caja de Persona 3/u })).toBeInTheDocument();
  });
});

describe('a doubt that she escalated, once she goes back to her answers (UC-16 V13)', () => {
  // She answers the first doubt of the sequence, escalates the second to Henrik, after which the
  // core gives no further field, and goes back from the end question to her answers.
  async function lookAfterEscalating(
    sequence: SequenceUnderReview = TWO_DOUBTS,
  ): Promise<EscalationCore> {
    const detected = required(required(BOXED.tracks[0]).boxes[0]);
    const annotators = { ...detected, bbox_x: 0.7, origin: 'PlacedByPerson' } as const;
    const tracks = sequence.tracks.map((track) => ({ ...track, boxes: [detected, annotators] }));
    const core = new EscalationCore([{ ...sequence, tracks }]);
    await arrange([], core);
    await answerMargay();
    await locked();
    await save();
    // The second doubt shows blind, so the note of the first answer leaves with its panel.
    await waitFor(() => {
      expect(screen.queryByText(CARD_TEXTS.locked)).toBeNull();
    });
    core.force('/annotation/get_next_doubtful_field', done(null));
    await userEvent.click(screen.getByRole('button', { name: ESCALATE_TEXTS.open }));
    const holder = await screen.findByRole('combobox', { name: ESCALATE_TEXTS.holder });
    await waitFor(() => {
      expect(holder).toBeEnabled();
    });
    await userEvent.click(holder);
    await userEvent.click(await screen.findByRole('option', { name: /^Henrik/u }));
    await userEvent.type(
      screen.getByRole('textbox', { name: ESCALATE_TEXTS.message }),
      'La cola está tapada.',
    );
    await userEvent.click(screen.getByRole('button', { name: ESCALATE_TEXTS.send }));
    await userEvent.click(await screen.findByRole('button', { name: ESCALATE_TEXTS.done }));
    await userEvent.click(await screen.findByRole('button', { name: END_REVIEW_TEXTS.review }));
    await locked();
    return core;
  }

  it('lists it no more, and the footer asks for the next field', async () => {
    const core = await lookAfterEscalating();
    const list = screen.getByRole('region', { name: FLOW_TEXTS.doubtsTitle });
    await within(list).findByRole('button', { name: /Especie del Animal 1/u });
    expect(within(list).getAllByRole('button')).toHaveLength(1);
    const reads = inputs(core, '/annotation/get_next_doubtful_field').length;

    await save();

    await waitFor(() => {
      expect(inputs(core, '/annotation/get_next_doubtful_field')).toHaveLength(reads + 1);
    });
  });

  it('lists no doubt when one stays about the only animal of the sequence', async () => {
    const stage = doubtfulField('0190f2a4-7c3e-7d1a-9b2c-3d4e5f6c0104', STAGE_FIELD, {
      animal: ANIMALS.first,
    });
    const tracks = TWO_DOUBTS.tracks.slice(0, 1);

    await lookAfterEscalating({ ...TWO_DOUBTS, fields: [fieldOf(TWO_DOUBTS), stage], tracks });

    expect(screen.queryByRole('region', { name: FLOW_TEXTS.doubtsTitle })).toBeNull();
  });

  it('keeps hidden its placed boxes and the count of people, since she did not answer', async () => {
    const core = await lookAfterEscalating();

    const box = await screen.findByRole('button', { name: /^Caja de Animal 3/u });
    expect(box.style.left).toBe('30%');
    expect(inputs(core, '/annotation/get_people_and_vehicles')).toHaveLength(0);
  });
});

describe('her comment (UC-16 V1 and V2, D-280)', () => {
  const write = async (words: string): Promise<void> => {
    await userEvent.click(screen.getByRole('button', { name: FLOW_TEXTS.addComment }));
    await userEvent.type(screen.getByRole('textbox', { name: FLOW_TEXTS.commentLabel }), words);
  };

  it.each([
    ['a value', 'radio', /margay/u, 'value', 'Leopardus wiedii · margay'],
    ['an unknown', 'button', CARD_TEXTS.unknown, 'unknown', CARD_TEXTS.ownUnknown],
  ] as const)('travels with %s and shows in the saved note', async (_, role, name, kind, own) => {
    const core = await arrange();
    await picker();

    await write('  solo se ve una sombra ');
    await userEvent.click(screen.getByRole(role, { name }));
    await save();

    await locked();
    expect(inputs(core, '/annotation/record_answer')[0]?.answer).toMatchObject({
      kind,
      comment: 'solo se ve una sombra',
    });
    expect(screen.getByText(CARD_TEXTS.saved(own))).toBeInTheDocument();
    expect(screen.getByText(FLOW_TEXTS.yourComment('solo se ve una sombra'))).toBeInTheDocument();
  });

  it('shows as the core saved it when the arrows bring the answered field back', async () => {
    await arrange();
    await picker();
    await write('sombra');
    await answerMargay();
    await locked();
    await userEvent.click(screen.getByRole('button', { name: REVIEW_TEXTS.nextField }));
    await waitFor(() => {
      expect(screen.queryByText(CARD_TEXTS.locked)).not.toBeInTheDocument();
    });
    await picker();

    await userEvent.click(screen.getByRole('button', { name: REVIEW_TEXTS.previousField }));

    await locked();
    expect(screen.getByText(FLOW_TEXTS.yourComment('sombra'))).toBeInTheDocument();
  });

  it('stays in the saved note with «No sé» when neither read of the outcome answers', async () => {
    const core = reviewCore(CONTENTS)
      .force('/annotation/get_answered_field', { outcome: CallOutcome.CoreUnavailable })
      .force('/annotation/get_field_outcome', { outcome: CallOutcome.CoreUnavailable });
    await arrange([MAIN, SECOND], core);
    await picker();

    await write('sombra');
    await userEvent.click(screen.getByRole('button', { name: CARD_TEXTS.unknown }));
    await save();

    await locked();
    expect(screen.getByText(CARD_TEXTS.saved(CARD_TEXTS.ownUnknown))).toBeInTheDocument();
    expect(screen.getByText(FLOW_TEXTS.yourComment('sombra'))).toBeInTheDocument();
  });

  it('takes no word while her answer saves', async () => {
    const core = reviewCore(CONTENTS);
    const release = core.hold('/annotation/list_broken_consistency_rules');
    await arrange([MAIN, SECOND], core);
    await picker();
    await write('sombra');

    await answerMargay();

    expect(screen.getByRole('textbox', { name: FLOW_TEXTS.commentLabel })).toBeDisabled();
    release();
    await locked();
  });

  it('offers no comment box while her answer saves', async () => {
    const core = reviewCore(CONTENTS);
    const release = core.hold('/annotation/list_broken_consistency_rules');
    await arrange([MAIN, SECOND], core);

    await answerMargay();

    expect(screen.getByRole('button', { name: FLOW_TEXTS.addComment })).toBeDisabled();
    release();
    await locked();
  });

  it('travels with the answer that she keeps after the second look', async () => {
    const core = reviewCore(CONTENTS).force(
      '/annotation/list_broken_consistency_rules',
      done([COUNT_WARNING]),
    );
    await arrange([MAIN, SECOND], core);
    await picker();

    await write('sombra');
    await answerMargay();
    const dialog = await screen.findByRole('dialog');
    await userEvent.click(within(dialog).getByRole('button', { name: /^Guardar/u }));

    await locked();
    expect(inputs(core, '/annotation/record_answer')[0]?.answer.comment).toBe('sombra');
  });

  it('is left out when she wrote only spaces', async () => {
    const core = await arrange();
    await picker();

    await write('   ');
    await answerMargay();

    await locked();
    expect(inputs(core, '/annotation/record_answer')[0]?.answer.comment).toBeNull();
  });
});

describe('what follows her answer (UC-16 V2, V3 and V10)', () => {
  it('says that an unknown counts and that the field waits for another expert', async () => {
    await reveal(
      outcomeWith({
        answer: { ...outcomeOf('x').answer, kind: 'unknown', value: null, rank: null },
      }),
    );

    expect(screen.getByText(FLOW_TEXTS.unknownCounts)).toBeInTheDocument();
    expect(screen.getByText(FLOW_TEXTS.unknownOpen)).toBeInTheDocument();
  });

  it('says at which rank a coarser answer counts', async () => {
    await reveal(outcomeWith({ answer: { ...outcomeOf('x').answer, rank: 'genus' } }));

    expect(screen.getByText(FLOW_TEXTS.coarserCounts('género'))).toBeInTheDocument();
  });

  it('says that her answer reopened a Final field', async () => {
    await reveal(outcomeWith({ was_final_when_answered: true }));

    expect(screen.getByText(FLOW_TEXTS.reopened('Especie'))).toBeInTheDocument();
    expect(screen.getByText(FLOW_TEXTS.reopenedTold)).toBeInTheDocument();
  });
});

describe('her locked answer (UC-16 V12)', () => {
  it('says why it is locked and offers a comment and the escalation', async () => {
    const core = reviewCore(CONTENTS);
    await arrange(undefined, core);
    await picker();
    // The lock exists only once her answer does, so the panel reads none before.
    expect(inputs(core, '/annotation/get_answer_lock')).toEqual([]);
    await answerMargay();
    await locked();

    expect(await screen.findByText(FLOW_TEXTS.offerBoth, { exact: false })).toHaveTextContent(
      FLOW_TEXTS.lockedIn('Especie'),
    );
    expect(screen.getByRole('link', { name: FLOW_TEXTS.addComment })).toHaveAttribute(
      'href',
      expect.stringContaining(MAIN.sequence),
    );
    expect(screen.getByRole('button', { name: ESCALATE_TEXTS.open })).toBeInTheDocument();
    expect(inputs(core, '/annotation/get_answer_lock')).toContainEqual({
      member: EXPERT,
      field_of_a_sequence: fieldOf(MAIN).field,
    });
  });

  it('offers only the comment when the core lets her escalate no more', async () => {
    await reveal((core) => {
      core.force(
        '/annotation/get_answer_lock',
        done({ locked: true, may_add_comment: true, may_escalate: false }),
      );
    });

    expect(await screen.findByText(FLOW_TEXTS.offerComment, { exact: false })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: ESCALATE_TEXTS.open })).not.toBeInTheDocument();
  });

  it.each([
    { isLocked: false, comments: true, notices: 0 },
    { isLocked: true, comments: false, notices: 1 },
  ])(
    'offers no comment when the lock says locked $isLocked and comment $comments',
    async ({ isLocked, comments, notices }) => {
      const core = await reveal((each) => {
        each.force(
          '/annotation/get_answer_lock',
          done({ locked: isLocked, may_add_comment: comments, may_escalate: false }),
        );
      });
      await waitFor(() => {
        expect(inputs(core, '/annotation/get_answer_lock')).not.toEqual([]);
      });

      expect(screen.queryByRole('link', { name: FLOW_TEXTS.addComment })).not.toBeInTheDocument();
      expect(screen.queryByText(FLOW_TEXTS.offerComment, { exact: false })).not.toBeInTheDocument();
      expect(screen.queryAllByText(FLOW_TEXTS.lockedIn('Especie'), { exact: false })).toHaveLength(
        notices,
      );
    },
  );

  it('reads the lock again after a failed read', async () => {
    const core = await reveal((each) => {
      each.force('/annotation/get_answer_lock', { outcome: CallOutcome.CoreUnavailable });
    });
    await screen.findByText(FLOW_TEXTS.lockUnread, { exact: false });
    const before = inputs(core, '/annotation/get_answer_lock').length;

    await userEvent.click(screen.getByRole('button', { name: REVIEW_TEXTS.retry }));

    expect(inputs(core, '/annotation/get_answer_lock').length).toBeGreaterThan(before);
  });
});

describe('people and vehicles (UC-16 V8)', () => {
  const ONE_PERSON = done({
    people: 1,
    vehicles: 0,
    media_not_public: MEDIA.map((one) => one.medium),
  });
  const counts = (core: ReviewCore): number =>
    inputs(core, '/annotation/get_people_and_vehicles').length;
  const card = (): HTMLElement | null =>
    screen.queryByRole('region', { name: FLOW_TEXTS.peopleTitle });

  it('counts and shows them only after her answer', async () => {
    const core = reviewCore(CONTENTS).force('/annotation/get_people_and_vehicles', ONE_PERSON);
    await arrange([MAIN, SECOND], core);
    await picker();
    expect(counts(core)).toBe(0);
    expect(card()).not.toBeInTheDocument();

    await answerMargay();

    expect(await screen.findByText(FLOW_TEXTS.people(1, 0))).toBeInTheDocument();
    expect(screen.getByText(FLOW_TEXTS.notPublic(MEDIA.length))).toBeInTheDocument();
  });

  it('counts nothing while another doubt of the sequence waits for her', async () => {
    const core = reviewCore(CONTENTS, [TWO_DOUBTS, SECOND]).force(
      '/annotation/get_people_and_vehicles',
      ONE_PERSON,
    );
    await arrange([TWO_DOUBTS, SECOND], core);
    await answerMargay();
    await locked();
    expect(counts(core)).toBe(0);
    expect(card()).not.toBeInTheDocument();

    await save();
    await picker();
    await answerMargay();

    expect(await screen.findByText(FLOW_TEXTS.people(1, 0))).toBeInTheDocument();
  });

  it('does not wait for a doubt that another expert answers', async () => {
    const [mine, theirs] = TWO_DOUBTS.fields;
    const shown = { ...required(theirs), not_blind: true };
    const fields = [SECOND, { ...TWO_DOUBTS, fields: [required(mine), shown] }];
    const core = reviewCore(CONTENTS, fields).force(
      '/annotation/get_people_and_vehicles',
      ONE_PERSON,
    );
    await arrange(fields, core);
    await picker();
    await userEvent.click(screen.getByRole('button', { name: REVIEW_TEXTS.nextField }));
    await screen.findByRole('region', { name: FLOW_TEXTS.doubtsTitle });

    await answerMargay();

    expect(await screen.findByText(FLOW_TEXTS.people(1, 0))).toBeInTheDocument();
  });

  it.each([
    ['only a vehicle', { people: 0, vehicles: 1, media_not_public: [] }],
    ['only media that are not public', { people: 0, vehicles: 0, media_not_public: ['m'] }],
  ])('draws the card for a sequence with %s', async (_, answer) => {
    await reveal((each) => {
      each.force('/annotation/get_people_and_vehicles', done(answer));
    });

    expect(await screen.findByRole('region', { name: FLOW_TEXTS.peopleTitle })).toBeInTheDocument();
  });

  it('says why it could not count them and reads again', async () => {
    const core = await reveal((each) => {
      each.force('/annotation/get_people_and_vehicles', {
        outcome: CallOutcome.CoreUnavailable,
      });
    });
    expect(await screen.findByRole('alert')).toHaveTextContent(FLOW_TEXTS.peopleUnread);
    const before = inputs(core, '/annotation/get_people_and_vehicles').length;

    await userEvent.click(screen.getByRole('button', { name: REVIEW_TEXTS.retry }));

    expect(inputs(core, '/annotation/get_people_and_vehicles')).toHaveLength(before + 1);
  });

  it('leaves the card off the conversation tab', async () => {
    await reveal((each) => {
      each.force(
        '/annotation/get_people_and_vehicles',
        done({ people: 1, vehicles: 0, media_not_public: [] }),
      );
    });
    await screen.findByRole('region', { name: FLOW_TEXTS.peopleTitle });

    await userEvent.click(screen.getByRole('radio', { name: REVIEW_TEXTS.tabConversation }));

    expect(screen.queryByRole('region', { name: FLOW_TEXTS.peopleTitle })).not.toBeInTheDocument();
  });

  it('draws no card for a sequence that shows neither', async () => {
    const core = await arrange();

    await answerMargay();

    await locked();
    await waitFor(() => {
      expect(inputs(core, '/annotation/get_people_and_vehicles')).toHaveLength(1);
    });
    expect(screen.queryByRole('region', { name: FLOW_TEXTS.peopleTitle })).not.toBeInTheDocument();
  });
});

describe('a field whose answers she showed (UC-16 E9)', () => {
  it('offers it marked not blind when the core gives it as her next field', async () => {
    const core = await arrange([SHOWN, SECOND]);

    expect(await screen.findByText(FLOW_TEXTS.shownAlone)).toBeInTheDocument();
    expect(screen.getByText(FLOW_TEXTS.notBlind)).toBeInTheDocument();
    await answerMargay();
    await locked();
    expect(inputs(core, '/annotation/record_answer')).toHaveLength(1);
    // Her saved answer keeps the mark, at the head of the column.
    const own = screen.getByRole('region', { name: CARD_TEXTS.yourAnswerTitle });
    expect(within(own).getByText(FLOW_TEXTS.notBlind)).toBeInTheDocument();
    expect(
      own.compareDocumentPosition(screen.getByText(CARD_TEXTS.whyTitle)) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).not.toBe(0);
  });

  it('keeps the field that the core offered when the arrows bring it back', async () => {
    await arrange([SHOWN, SECOND]);
    await screen.findByText(FLOW_TEXTS.shownAlone);
    await userEvent.click(screen.getByRole('button', { name: REVIEW_TEXTS.nextField }));
    await waitFor(() => {
      expect(screen.queryByText(FLOW_TEXTS.shownAlone)).not.toBeInTheDocument();
    });
    await picker();

    await userEvent.click(screen.getByRole('button', { name: REVIEW_TEXTS.previousField }));

    expect(await screen.findByText(FLOW_TEXTS.shownAlone)).toBeInTheDocument();
    expect(await picker()).toBeInTheDocument();
  });

  it('keeps a shown doubt that is not the first of the sequence that the core offered', async () => {
    const [blind, other] = TWO_DOUBTS.fields;
    const fields = [required(blind), { ...required(other), not_blind: true }];
    await arrange([{ ...TWO_DOUBTS, fields }, SECOND]);
    await picker();
    await userEvent.click(screen.getByRole('button', { name: REVIEW_TEXTS.nextField }));
    await waitFor(() => {
      expect(screen.queryByRole('region', { name: FLOW_TEXTS.doubtsTitle })).toBeNull();
    });
    await picker();
    await userEvent.click(screen.getByRole('button', { name: REVIEW_TEXTS.previousField }));

    const list = await screen.findByRole('region', { name: FLOW_TEXTS.doubtsTitle });
    await userEvent.click(
      await within(list).findByRole('button', { name: /Especie del Animal 3/u }),
    );

    expect(await screen.findByText(FLOW_TEXTS.shownAlone)).toBeInTheDocument();
  });

  it('takes no answer on one that she reached with the arrows', async () => {
    const core = await arrange([SECOND, SHOWN]);
    await picker();

    await userEvent.click(screen.getByRole('button', { name: REVIEW_TEXTS.nextField }));

    expect(await screen.findByText(FLOW_TEXTS.shownOther)).toBeInTheDocument();
    expect(screen.queryByRole('radio', { name: /margay/u })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Luego/u })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Dibujar caja/u })).not.toBeInTheDocument();
    // The footer asks for no field, since none takes an answer.
    expect(screen.queryByText(/^Falta:/u)).not.toBeInTheDocument();
    const reads = inputs(core, '/annotation/get_next_doubtful_field').length;
    await save();
    await waitFor(() => {
      expect(inputs(core, '/annotation/get_next_doubtful_field')).toHaveLength(reads + 1);
    });
    expect(inputs(core, '/annotation/record_answer')).toHaveLength(0);
    // She answered none here, so PACHA counts no person for her.
    expect(inputs(core, '/annotation/get_people_and_vehicles')).toHaveLength(0);
  });
});
