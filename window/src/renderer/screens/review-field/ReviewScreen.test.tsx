/**
 * The row «Revisar»: what it shows when a field waits for her, when none does and after she ends
 * a batch (UC-01 V1 and E1; UC-16 main flow and V6), read through the calls that it sends.
 */

import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { SignInProvider } from '../../api/sign-in.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable, ScreenGroup } from '../../shell/routes.tsx';
import { renderWithAnswers } from '../../testing/render-with-answers.ts';
import { MEDIA } from '../annotate-sequence/fixtures.ts';
import { ASSIGNMENT_ID, REVIEW_NOBODY } from '../take-a-batch/fixtures.ts';
import { EXCEPTIONS, REVIEW, TRAIL_CRUMB } from '../take-a-batch/texts.ts';
import { EXPERT, MAIN, OPEN_REVIEW, REVIEW_ASSIGNMENT } from './fixtures.ts';
import { END_REVIEW_TEXTS, REVIEW_TEXTS, ROUTE_TEXTS } from './review-texts.ts';
import { ReviewScreen } from './ReviewScreen.tsx';
import { ESCALATE_TEXTS } from '../escalation/texts.ts';
import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import { answeringHandBack, handBackCore, PREVIEW } from '../hand-back/fixtures.ts';
import { ESCALATED, ReviewRowCore, type ReviewRowSetup } from './row-fixtures.ts';

// Each medium's file is a few invented bytes; jsdom decodes no image, so any bytes serve.
const CONTENTS = Object.fromEntries(MEDIA.map((view) => [view.medium, 'AAEC']));

// Radix's select and slider need what jsdom lacks, as the canvas's own tests arrange.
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
  for (const name of POINTER) {
    Reflect.deleteProperty(Element.prototype, name);
  }
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

// The route table's screen takes no waits, so the take of the test gives 0 to both.
function RowOfTheTest(): React.ReactNode {
  return <ReviewScreen settleMs={0} retryMs={0} />;
}

// Mounts the row as the window does, with the sign-in that names the person around the frame. The
// opening ends with the core's answers on screen, because the first opening of the canvas took
// longer than 1 s on the loaded node, and a wait then had 1 s (rule 12 of docs/testing.md, D-1119).
// The first test reads the field without a wait, so it fails if a timed opening returns here.
async function arrange(setup: ReviewRowSetup = {}, hand?: FakeLocalApi): Promise<ReviewRowCore> {
  const core = new ReviewRowCore({ contents: CONTENTS, ...setup });
  const routes = new RouteTable([
    {
      id: screenId('revisar'),
      group: ScreenGroup.MyWork,
      label: ROUTE_TEXTS.label,
      icon: null,
      Screen: RowOfTheTest,
    },
  ]);
  const api = hand === undefined ? core : answeringHandBack(core, hand);
  await renderWithAnswers(() => {
    render(
      <SignInProvider api={api}>
        <ApplicationFrame routes={routes} api={api} />
      </SignInProvider>,
    );
  });
  return core;
}

const nextRead = (assignment: string | null): object => ({
  member: EXPERT,
  assignment,
  local_media_only: false,
});

const MAIN_FIELD = { name: 'Campo con duda: especie' } as const;

const field = (): Promise<HTMLElement> => screen.findByRole('region', MAIN_FIELD);

const offers = (): Promise<HTMLElement> =>
  screen.findByRole('radiogroup', { name: REVIEW.listName });

const title = (): HTMLElement => screen.getByRole('heading', { level: 1, name: REVIEW.title });

const done = (): HTMLElement => screen.getByRole('button', { name: /^Listo, siguiente/u });

// Answers the field on screen with margay and waits for the reveal.
async function answer(): Promise<void> {
  await field();
  await userEvent.click(await screen.findByRole('radio', { name: /^margay/u }));
  await userEvent.click(done());
  await screen.findByText('Tu respuesta quedó guardada: Leopardus wiedii · margay');
}

const question = (): Promise<HTMLElement> =>
  screen.findByRole('dialog', { name: END_REVIEW_TEXTS.question });

describe('a field waits for her (UC-16 step 1)', () => {
  it('opens the canvas on a field of her review batch and reads no offer', async () => {
    const core = await arrange({ waiting: [MAIN] });

    expect(screen.getByRole('region', MAIN_FIELD)).toBeVisible();
    expect(core.inputsOf('/annotation/get_next_doubtful_field')).toEqual([nextRead(null)]);
    expect(core.inputsOf('/annotation/list_offered_review_batches')).toEqual([]);
    expect(core.inputsOf('/annotation/get_open_assignment')).toEqual([]);
  });

  it('opens a field escalated to her with no batch, reads no offer, and after her answer asks for all her work again', async () => {
    const core = await arrange({ waiting: [ESCALATED] });
    await field();
    expect(core.inputsOf('/annotation/list_offered_review_batches')).toEqual([]);
    await answer();

    await userEvent.click(done());

    // The escalation is no batch to end, so the second read names no assignment, and it finds
    // nothing, which opens the offers.
    await offers();
    expect(core.inputsOf('/annotation/get_next_doubtful_field')).toEqual([
      nextRead(null),
      nextRead(null),
    ]);
    expect(core.inputsOf('/annotation/list_offered_review_batches')).toEqual([
      { expert: EXPERT, local_media_only: false },
    ]);
    await waitFor(() => {
      expect(title()).toHaveFocus();
    });
  });

  it('names the batch of the field after an escalated one, and keeps it when she goes back to her answers', async () => {
    const core = await arrange({ waiting: [ESCALATED, MAIN] });
    await answer();
    await userEvent.click(done());
    await answer();
    await userEvent.click(done());
    await userEvent.click(
      within(await question()).getByRole('button', { name: END_REVIEW_TEXTS.review }),
    );
    await screen.findByText('Duda 12 de 62');

    await userEvent.click(done());

    await question();
    expect(core.inputsOf('/annotation/get_next_doubtful_field')).toEqual([
      nextRead(null),
      nextRead(null),
      nextRead(REVIEW_ASSIGNMENT),
      nextRead(REVIEW_ASSIGNMENT),
    ]);
  });
});

describe('no field waits for her (UC-01 V1)', () => {
  it('offers an expert the review batches, and opens the canvas on the batch that she takes', async () => {
    // A person may hold several roles (D-413), and the expert one among them is enough.
    const core = await arrange({ roles: ['specialist', 'expert'], taken: [MAIN] });

    await offers();

    // The first visit leaves the focus where it was.
    expect(title()).not.toHaveFocus();
    const trail = screen.getByRole('navigation', { name: 'Migas de pan' });
    expect(within(trail).getByText(TRAIL_CRUMB)).toBeVisible();
    expect(core.inputsOf('/annotation/list_offered_review_batches')).toEqual([
      { expert: EXPERT, local_media_only: false },
    ]);
    await userEvent.click(screen.getByRole('button', { name: 'Tomar este lote' }));
    await userEvent.click(await screen.findByRole('button', { name: REVIEW.start }));

    await field();
    expect(core.inputsOf('/annotation/take_batch')).toEqual([
      { holder: EXPERT, batch: REVIEW_NOBODY.batch },
    ]);
    expect(core.inputsOf('/annotation/get_open_assignment')).toEqual([
      { holder: EXPERT, kind: 'review' },
    ]);
    expect(core.inputsOf('/annotation/get_next_doubtful_field')).toEqual([
      nextRead(null),
      nextRead(ASSIGNMENT_ID),
    ]);
    // The button that she pressed left with the offers, so the canvas takes the focus.
    await waitFor(() => {
      expect(screen.getByRole('region', { name: REVIEW_TEXTS.screenLabel })).toHaveFocus();
    });
  });

  it('asks whether she ends the batch that holds no field for her, and offers batches again once she closes the card', async () => {
    const core = await arrange({
      offers: (setup) => {
        setup.openReview = OPEN_REVIEW;
      },
    });
    const mine = await screen.findByRole('dialog', { name: EXCEPTIONS.openTitle });
    await userEvent.click(within(mine).getByRole('button', { name: EXCEPTIONS.goToMine }));
    const asked = await question();
    await userEvent.click(within(asked).getByRole('button', { name: END_REVIEW_TEXTS.end }));
    const ended = await screen.findByRole('dialog', { name: END_REVIEW_TEXTS.completedTitle });

    await userEvent.click(within(ended).getByRole('button', { name: END_REVIEW_TEXTS.close }));

    await offers();
    expect(core.inputsOf('/annotation/get_next_doubtful_field')).toEqual([
      nextRead(null),
      nextRead(REVIEW_ASSIGNMENT),
      nextRead(null),
    ]);
    expect(core.inputsOf('/annotation/get_open_assignment')).toEqual([
      { holder: EXPERT, kind: 'review' },
    ]);
    expect(core.inputsOf('/annotation/get_review_progress')).toEqual([
      { member: EXPERT, assignment: REVIEW_ASSIGNMENT },
    ]);
    expect(core.inputsOf('/annotation/end_batch')).toEqual([
      { holder: EXPERT, assignment: REVIEW_ASSIGNMENT },
    ]);
    expect(core.inputsOf('/annotation/get_assignment')).toContainEqual({
      holder: EXPERT,
      assignment: REVIEW_ASSIGNMENT,
    });
    expect(core.inputsOf('/annotation/list_offered_review_batches')).toHaveLength(2);
    await waitFor(() => {
      expect(title()).toHaveFocus();
    });
  });

  it.each([
    { who: 'a specialist', roles: ['specialist'] },
    { who: 'an annotator who coordinates', roles: ['annotator', 'coordinator'] },
  ] as const)('keeps the sentence for $who, and never reads the offers', async ({ roles }) => {
    const core = await arrange({ roles });

    expect(await screen.findByText(REVIEW_TEXTS.nothingLeft)).toBeVisible();

    expect(core.inputsOf('/annotation/get_next_doubtful_field')).toEqual([nextRead(null)]);
    expect(core.inputsOf('/annotation/list_offered_review_batches')).toEqual([]);
    expect(core.inputsOf('/annotation/get_open_assignment')).toEqual([]);
  });

  it('keeps the failure of the first read with its retry, and offers no batch until a read answers', async () => {
    const core = await arrange({ failingReads: 1 });
    const retry = await screen.findByRole('button', { name: REVIEW_TEXTS.retry });
    expect(core.inputsOf('/annotation/list_offered_review_batches')).toEqual([]);

    await userEvent.click(retry);

    await offers();
    expect(core.inputsOf('/annotation/get_next_doubtful_field')).toEqual([
      nextRead(null),
      nextRead(null),
    ]);
    await waitFor(() => {
      expect(title()).toHaveFocus();
    });
  });

  it('asks who she is on a computer with no person, and reads nothing of her review', async () => {
    const core = await arrange({ nobody: true });

    expect(await screen.findByRole('heading', { name: ROUTE_TEXTS.noPersonTitle })).toBeVisible();

    expect(core.inputsOf('/annotation/get_next_doubtful_field')).toEqual([]);
  });
});

describe('«Devolver el lote» opens the hand-back of the review batch (UC-05 V2)', () => {
  const button = (): Promise<HTMLElement> =>
    screen.findByRole('button', { name: 'Devolver el lote' });

  async function openDialog(): Promise<HTMLElement> {
    await userEvent.click(await button());
    // The batch code comes from the review screen's facts.
    return screen.findByRole('dialog', { name: `Devolver ${OPEN_REVIEW.code ?? ''}` });
  }

  async function handBackIn(dialog: HTMLElement): Promise<void> {
    await userEvent.click(await within(dialog).findByRole('radio', { name: 'No tengo tiempo' }));
    await userEvent.click(within(dialog).getByRole('button', { name: 'Devolver el lote' }));
  }

  it('says that the field on screen is lost, and offers review batches once handed back', async () => {
    const hand = handBackCore();
    await arrange({ waiting: [MAIN] }, hand);
    await field();
    const dialog = await openDialog();
    expect(await within(dialog).findByText(/^El campo que tienes abierto/u)).toBeVisible();

    await handBackIn(dialog);
    await userEvent.click(await screen.findByRole('button', { name: 'Elegir otro lote' }));

    expect(await offers()).toBeVisible();
    expect(hand.calls[0]?.input).toEqual({ holder: EXPERT, assignment: REVIEW_ASSIGNMENT });
  });

  it('keeps the field as she left it when she goes on with the batch (V3)', async () => {
    const core = await arrange({ waiting: [MAIN] }, handBackCore());
    await field();
    await userEvent.click(await screen.findByRole('radio', { name: /^margay/u }));
    const reads = core.inputsOf('/annotation/get_next_doubtful_field').length;
    const dialog = await openDialog();

    await userEvent.click(
      await within(dialog).findByRole('button', { name: 'Seguir con el lote' }),
    );

    expect(screen.queryByRole('dialog')).toBeNull();
    // The box holds her choice, and the list is closed because the focus left it.
    expect(screen.getByRole('searchbox')).toHaveValue('Leopardus wiedii · margay');
    expect(core.inputsOf('/annotation/get_next_doubtful_field')).toHaveLength(reads);
  });

  it('loses nothing on a field whose answer is saved', async () => {
    await arrange({ waiting: [MAIN] }, handBackCore({ preview: { ...PREVIEW, set_aside: [] } }));
    await answer();

    const dialog = await openDialog();

    expect(await within(dialog).findByText(/^Nada:/u)).toBeVisible();
  });

  it('starts the canvas again for a specialist, who takes no batch', async () => {
    const core = await arrange({ roles: ['specialist'], waiting: [MAIN] }, handBackCore());
    await field();
    await handBackIn(await openDialog());
    const reads = core.inputsOf('/annotation/get_next_doubtful_field').length;

    await userEvent.click(await screen.findByRole('button', { name: 'Entendido' }));

    await waitFor(() => {
      expect(core.inputsOf('/annotation/get_next_doubtful_field').length).toBeGreaterThan(reads);
    });
    expect(screen.queryByRole('radiogroup', { name: REVIEW.listName })).toBeNull();
  });

  it('shows no «Devolver el lote» on a field escalated to her with no batch', async () => {
    await arrange({ waiting: [ESCALATED] }, handBackCore());

    await field();

    expect(screen.queryByRole('button', { name: 'Devolver el lote' })).toBeNull();
  });
});

describe('the role in which the row reviews', () => {
  it.each([
    [['expert'], 1],
    [['expert', 'specialist'], 1],
    [['specialist'], 0],
  ] as const)('offers the roles %j %i ways to escalate by button', async (roles, offers) => {
    await arrange({ roles, waiting: [MAIN] });
    await screen.findByRole('button', { name: /^Listo, siguiente/u });

    expect(screen.queryAllByRole('button', { name: ESCALATE_TEXTS.open })).toHaveLength(offers);
  });
});
