import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { CallOutcome, type OperationPath } from '../../api/local-api.ts';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable, ScreenGroup } from '../../shell/routes.tsx';
import { renderWithAnswers } from '../../testing/render-with-answers.ts';
import { AnnotateSequence, type AnnotateSequenceProps } from './AnnotateSequence.tsx';
import { END_TEXTS } from './end-texts.ts';
import {
  ANNOTATOR,
  ASSIGNMENT,
  ANSWER_COUNTS,
  type AnnotationCore,
  endingCore,
  FINISHED_BATCH,
  FREED_BYTES,
  MEDIA,
  OPEN_ASSIGNMENT,
  savingCore,
  sequenceCore,
} from './fixtures.ts';
import { FAILURE_TEXTS, SAVE_TEXTS, TEXTS } from './texts.ts';

// Each medium's file is a few invented bytes; jsdom decodes no image, so any bytes serve.
const CONTENTS = Object.fromEntries(MEDIA.map((view) => [view.medium, 'AAEC']));

// Radix's slider and select need what jsdom lacks, as the canvas's own tests arrange.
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

// With three runs to a processor, a timed wait for the first photo ran past its 1 s. The opening
// therefore ends once the fake core's answers are on screen, however long the renders take (rule 12
// of docs/testing.md, D-1119).
async function arrange(
  api: AnnotationCore = endingCore(CONTENTS),
  props: Partial<AnnotateSequenceProps> = {},
): Promise<AnnotationCore> {
  const routes = new RouteTable([
    {
      id: screenId('anotar'),
      group: ScreenGroup.MyWork,
      label: 'Anotar',
      icon: null,
      Screen: () => (
        <AnnotateSequence
          annotator={ANNOTATOR}
          assignment={ASSIGNMENT}
          batch={FINISHED_BATCH}
          {...props}
        />
      ),
    },
  ]);
  await renderWithAnswers(() => {
    render(<ApplicationFrame routes={routes} api={api} />);
  });
  return api;
}

const BY_ASSIGNMENT = { annotator: ANNOTATOR, assignment: ASSIGNMENT };
const BY_HOLDER = { holder: ANNOTATOR, assignment: ASSIGNMENT };

function callsTo(
  core: AnnotationCore,
  path: OperationPath,
): readonly { readonly input: unknown }[] {
  return core.calls.filter((call) => call.path === path);
}

const question = (): Promise<HTMLElement> =>
  screen.findByRole('dialog', { name: END_TEXTS.question });

const ended = (): Promise<HTMLElement> => screen.findByRole('dialog', { name: END_TEXTS.ended });

// The screen stays in the page behind the dialog, which Radix hides from the accessibility tree.
const button = (dialog: HTMLElement, name: string): HTMLElement =>
  within(dialog).getByRole('button', { name });

// Holds the answer of one operation until the test releases it.
function holdCall(core: AnnotationCore, held: OperationPath): () => void {
  let release: () => void = () => undefined;
  const answered = new Promise<void>((resolve) => {
    release = resolve;
  });
  const original = core.call.bind(core);
  vi.spyOn(core, 'call').mockImplementation(async (path, input) => {
    if (path === held) {
      await answered;
    }
    return original(path, input);
  });
  return release;
}

const OFFLINE = {
  outcome: CallOutcome.Refused,
  refusal: { status: 503, body: { exception: 'CloudStoreUnavailable' } },
} as const;

describe('the question comes when every sequence has an answer (UC-02 V12 step 1)', () => {
  it('asks with her counts, and reads them with the inputs that the contracts name', async () => {
    const core = await arrange();

    const dialog = screen.getByRole('dialog', { name: END_TEXTS.question });

    const tiles = within(dialog).getAllByRole('listitem');
    expect(tiles.map((tile) => tile.textContent)).toEqual(['37respondidas', '2con duda', '1vacía']);
    expect(dialog).toHaveTextContent(
      'Revisa los conteos. Hasta que lo termines puedes volver a tus respuestas.',
    );
    expect(dialog).toHaveTextContent(
      'Respondiste las 40 secuencias del lote KUY26-0516-5b02. Después de terminar ya no puedes cambiar estas respuestas, y las fotos y videos del lote salen de tu computadora; la nube los guarda. Enter no termina el lote.',
    );
    expect(callsTo(core, '/annotation/get_answer_counts').map((call) => call.input)).toEqual([
      BY_ASSIGNMENT,
    ]);
    expect(callsTo(core, '/annotation/get_assignment').map((call) => call.input)).toEqual([
      BY_HOLDER,
    ]);
    expect(callsTo(core, '/annotation/get_space_freed').map((call) => call.input)).toEqual([
      BY_ASSIGNMENT,
    ]);
    expect(callsTo(core, '/annotation/end_batch')).toHaveLength(0);
  });

  it('follows the dialog «Guardada» of the last sequence (UC-02 step 4)', async () => {
    const core = savingCore(CONTENTS)
      .afterSave('/annotation/get_next_sequence', { outcome: CallOutcome.Done, answer: null })
      .afterSave('/annotation/count_sequences_left', { outcome: CallOutcome.Done, answer: 0 })
      .answer('/annotation/get_answer_counts', { outcome: CallOutcome.Done, answer: ANSWER_COUNTS })
      .answer('/annotation/get_assignment', { outcome: CallOutcome.Done, answer: OPEN_ASSIGNMENT })
      .answer('/annotation/get_space_freed', { outcome: CallOutcome.Done, answer: FREED_BYTES });
    await arrange(core);
    const user = userEvent.setup();
    await user.click(
      await screen.findByRole('button', { name: new RegExp(`^${TEXTS.blank}`, 'u') }),
    );
    const saved = await screen.findByRole('dialog', { name: SAVE_TEXTS.saved });
    expect(saved).toHaveTextContent(SAVE_TEXTS.left(0, '0'));
    expect(callsTo(core, '/annotation/get_answer_counts')).toHaveLength(0);

    await user.click(button(saved, SAVE_TEXTS.next));

    expect(await question()).toHaveTextContent('Respondiste las 40 secuencias');
  });

  it('asks nothing while a sequence waits, such as the one that she set aside (V11)', async () => {
    const core = await arrange(sequenceCore(CONTENTS));

    expect(screen.getByRole('img', { name: /^Foto 1/u })).toBeVisible();
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(callsTo(core, '/annotation/get_answer_counts')).toHaveLength(0);
    expect(callsTo(core, '/annotation/end_batch')).toHaveLength(0);
  });

  it('asks nothing of an assignment that other answers already completed (V19)', async () => {
    const core = await arrange(
      endingCore(CONTENTS).answer('/annotation/get_assignment', {
        outcome: CallOutcome.Done,
        answer: { ...OPEN_ASSIGNMENT, state: 'Complete' },
      }),
    );

    expect(await screen.findByRole('heading', { name: TEXTS.nothingLeft })).toBeVisible();

    await waitFor(() => {
      expect(callsTo(core, '/annotation/get_space_freed')).toHaveLength(1);
    });
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(screen.queryByRole('button', { name: END_TEXTS.askAgain })).toBeNull();
  });

  it('puts the focus on «Revisar mis respuestas», so Enter never ends the batch', async () => {
    const core = await arrange();
    const user = userEvent.setup();
    const dialog = await question();

    expect(button(dialog, END_TEXTS.review)).toHaveFocus();
    await user.keyboard('{Enter}');

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).toBeNull();
    });
    expect(callsTo(core, '/annotation/end_batch')).toHaveLength(0);
  });

  it('stays open when she clicks the veil, since that could pass over the question', async () => {
    const core = await arrange();
    const dialog = await question();

    // Radix starts to listen for a click outside one task after the dialog opens.
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 0));
    });
    // A click is three events, and Radix dismisses on the last one. The veil is the dialog's
    // parent; the body stands in for it only if the markup changes.
    const veil = dialog.parentElement ?? document.body;
    fireEvent.pointerDown(veil);
    fireEvent.pointerUp(veil);
    fireEvent.click(veil);

    expect(screen.getByRole('dialog', { name: END_TEXTS.question })).toBeVisible();
    expect(callsTo(core, '/annotation/end_batch')).toHaveLength(0);
  });

  it.each([['/annotation/get_answer_counts' as const], ['/annotation/get_assignment' as const]])(
    'says that it could not count her answers when %s fails, and reads again',
    async (path) => {
      const core = await arrange(
        endingCore(CONTENTS).answer(path, { outcome: CallOutcome.CoreUnavailable }),
      );
      const user = userEvent.setup();
      const dialog = await question();
      expect(dialog).toHaveTextContent(`${END_TEXTS.readFailed} ${FAILURE_TEXTS.noCore}`);
      expect(within(dialog).queryByRole('button', { name: END_TEXTS.end })).toBeNull();
      // The core answers again, so the retry shows the question.
      core
        .answer('/annotation/get_answer_counts', {
          outcome: CallOutcome.Done,
          answer: ANSWER_COUNTS,
        })
        .answer('/annotation/get_assignment', {
          outcome: CallOutcome.Done,
          answer: OPEN_ASSIGNMENT,
        });

      await user.click(button(dialog, END_TEXTS.retry));

      const again = await screen.findByRole('dialog', { name: END_TEXTS.question });
      expect(within(again).getByRole('button', { name: END_TEXTS.end })).toBeVisible();
      expect(callsTo(core, path)).toHaveLength(2);
    },
  );

  it('opens the question when only the space freed cannot be read, since the figure feeds the last sentence alone', async () => {
    await arrange(
      endingCore(CONTENTS).answer('/annotation/get_space_freed', {
        outcome: CallOutcome.CoreUnavailable,
      }),
    );

    const dialog = await question();

    expect(dialog).toHaveTextContent('Respondiste las 40 secuencias del lote KUY26-0516-5b02.');
    expect(dialog).not.toHaveTextContent(END_TEXTS.readFailed);
    expect(button(dialog, END_TEXTS.end)).toBeVisible();
  });

  it('words the question without the batch when the core leaves its code and size unknown', async () => {
    await arrange(
      endingCore(CONTENTS).answer('/annotation/get_assignment', {
        outcome: CallOutcome.Done,
        answer: { ...OPEN_ASSIGNMENT, code: null, sequence_count: null },
      }),
    );

    expect(await question()).toHaveTextContent('Respondiste todas las secuencias de tu lote.');
  });
});

describe('«Terminar el lote» ends the batch (UC-02 V12 steps 2 and 3)', () => {
  it('calls end_batch once, reads the assignment, and shows «Lote terminado»', async () => {
    const core = await arrange();
    const dialog = await question();

    // Two clicks in one batch of events, as a key held down sends them: the button has not drawn
    // its busy state yet, so only the screen's own guard stops the second call.
    act(() => {
      button(dialog, END_TEXTS.end).click();
      button(dialog, END_TEXTS.end).click();
    });

    const done = await ended();
    // Radix hides the question from the accessibility tree while «Lote terminado» is open, so the
    // query asks for hidden elements to see whether the question still stands.
    expect(screen.queryByRole('dialog', { name: END_TEXTS.question, hidden: true })).toBeNull();
    // The canvas behind the dialog offers no button that asks the question of an ended batch.
    expect(screen.queryByRole('button', { name: END_TEXTS.askAgain, hidden: true })).toBeNull();
    expect(callsTo(core, '/annotation/end_batch').map((call) => call.input)).toEqual([BY_HOLDER]);
    expect(
      within(done)
        .getAllByRole('listitem')
        .map((tile) => tile.textContent),
    ).toEqual(['37respondidas', '2con duda', '1vacía']);
    // The size keeps a no-break space before its unit, which toHaveTextContent folds into a space.
    expect(done.textContent).toContain(
      'Tu asignación de KUY26-0516-5b02 quedó Completada. Tus 2 dudas ya están con los expertos. PACHA liberó 1,8\u00a0GB de tu computadora; la nube guarda las fotos y videos.',
    );
    // The space comes from the read before the end, since the end sends the media away; the
    // assignment is read again after it, to see it Complete.
    const order = core.calls
      .map((call) => call.path)
      .filter((path) => path === '/annotation/end_batch' || path === '/annotation/get_assignment');
    expect(order).toEqual([
      '/annotation/get_assignment',
      '/annotation/end_batch',
      '/annotation/get_assignment',
    ]);
    expect(callsTo(core, '/annotation/get_space_freed')).toHaveLength(1);
  });

  it('says nothing of the assignment when the read after the end fails, since the end happened', async () => {
    const core = await arrange(
      endingCore(CONTENTS).afterEnd('/annotation/get_assignment', {
        outcome: CallOutcome.CoreUnavailable,
      }),
    );
    const user = userEvent.setup();

    await user.click(button(await question(), END_TEXTS.end));

    const done = await ended();
    expect(done).not.toHaveTextContent('Completada');
    expect(done.textContent).toContain('PACHA liberó 1,8\u00a0GB de tu computadora');
    expect(callsTo(core, '/annotation/end_batch')).toHaveLength(1);
  });

  it('says nothing of a Complete assignment while the core still gives it open after the end', async () => {
    const core = await arrange(
      endingCore(CONTENTS).afterEnd('/annotation/get_assignment', {
        outcome: CallOutcome.Done,
        answer: OPEN_ASSIGNMENT,
      }),
    );
    const user = userEvent.setup();

    await user.click(button(await question(), END_TEXTS.end));

    const done = await ended();
    expect(done).not.toHaveTextContent('Completada');
    expect(done.textContent).toContain('PACHA liberó 1,8\u00a0GB de tu computadora');
    expect(callsTo(core, '/annotation/end_batch')).toHaveLength(1);
  });

  it('ends the batch and leaves out the space freed when the read of it failed', async () => {
    const core = await arrange(
      endingCore(CONTENTS).answer('/annotation/get_space_freed', {
        outcome: CallOutcome.CoreUnavailable,
      }),
    );
    const user = userEvent.setup();

    await user.click(button(await question(), END_TEXTS.end));

    const done = await ended();
    expect(done.textContent).toContain(
      'Tu asignación de KUY26-0516-5b02 quedó Completada. Tus 2 dudas ya están con los expertos.',
    );
    expect(done).not.toHaveTextContent('liberó');
    expect(done).not.toHaveTextContent(END_TEXTS.nothingToFree);
    expect(callsTo(core, '/annotation/end_batch')).toHaveLength(1);
  });

  it('shows the busy button and keeps the question open while the core ends the batch', async () => {
    const core = await arrange();
    const release = holdCall(core, '/annotation/end_batch');
    const user = userEvent.setup();
    const dialog = await question();

    await user.click(button(dialog, END_TEXTS.end));
    await user.keyboard('{Escape}');

    expect(button(dialog, END_TEXTS.end)).toHaveAttribute('aria-busy', 'true');
    expect(button(dialog, END_TEXTS.review)).toBeDisabled();
    expect(screen.getByRole('dialog', { name: END_TEXTS.question })).toBeVisible();
    release();
    await ended();
  });

  it('says that ending needs a connection, ends nothing, and ends once the connection returns', async () => {
    const core = await arrange(endingCore(CONTENTS).answer('/annotation/end_batch', OFFLINE));
    const user = userEvent.setup();
    const dialog = await question();

    await user.click(button(dialog, END_TEXTS.end));

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(END_TEXTS.needsConnection);
    expect(screen.queryByRole('dialog', { name: END_TEXTS.ended })).toBeNull();
    expect(callsTo(core, '/annotation/get_assignment')).toHaveLength(1);
    expect(button(dialog, END_TEXTS.end)).not.toHaveAttribute('aria-busy');
    // The connection returns, and the same button ends the batch.
    core.answer('/annotation/end_batch', { outcome: CallOutcome.Done, answer: undefined });

    await user.click(button(dialog, END_TEXTS.end));

    await ended();
    expect(callsTo(core, '/annotation/end_batch')).toHaveLength(2);
  });

  it('shows a refusal of the end that no text names with the canvas words', async () => {
    await arrange(
      endingCore(CONTENTS).answer('/annotation/end_batch', {
        outcome: CallOutcome.Refused,
        refusal: { status: 403, body: { exception: 'ActOutsideRole' } },
      }),
    );
    const user = userEvent.setup();
    const dialog = await question();

    await user.click(button(dialog, END_TEXTS.end));

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      `${END_TEXTS.notEnded} ${FAILURE_TEXTS.role}`,
    );
  });
});

describe('«Revisar mis respuestas» closes the question without ending (UC-02 V12 step 2)', () => {
  it('leaves the canvas with the button that asks again, and ends nothing', async () => {
    const core = await arrange();
    const user = userEvent.setup();

    await user.click(button(await question(), END_TEXTS.review));

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).toBeNull();
    });
    expect(screen.getByRole('heading', { name: TEXTS.nothingLeft })).toBeVisible();
    expect(callsTo(core, '/annotation/end_batch')).toHaveLength(0);
    await waitFor(() => {
      expect(screen.getByRole('button', { name: END_TEXTS.askAgain })).toHaveFocus();
    });
  });

  it('asks again with her counts as they are then', async () => {
    const core = await arrange();
    const user = userEvent.setup();
    await user.click(button(await question(), END_TEXTS.review));
    core.answer('/annotation/get_answer_counts', {
      outcome: CallOutcome.Done,
      answer: { answered: 38, flagged: 2, blank: 0 },
    });

    await user.click(await screen.findByRole('button', { name: END_TEXTS.askAgain }));

    const again = await question();
    expect(
      within(again)
        .getAllByRole('listitem')
        .map((tile) => tile.textContent),
    ).toEqual(['38respondidas', '2con duda', '0vacías']);
    expect(callsTo(core, '/annotation/get_answer_counts')).toHaveLength(2);
    expect(callsTo(core, '/annotation/end_batch')).toHaveLength(0);
  });

  it('keeps the button on the canvas, busy and focused, while the next question reads her counts', async () => {
    const core = await arrange();
    const user = userEvent.setup();
    await user.click(button(await question(), END_TEXTS.review));
    const release = holdCall(core, '/annotation/get_answer_counts');

    await user.click(await screen.findByRole('button', { name: END_TEXTS.askAgain }));

    const asking = screen.getByRole('button', { name: END_TEXTS.askAgain });
    expect(asking).toHaveAttribute('aria-busy', 'true');
    await waitFor(() => {
      expect(asking).toHaveFocus();
    });
    // A click while the read runs starts no second read.
    await user.click(asking);
    release();
    await question();
    expect(callsTo(core, '/annotation/get_answer_counts')).toHaveLength(2);
    // The question's own «Terminar el lote» is the only one left: the canvas's button has left.
    expect(screen.getAllByRole('button', { name: END_TEXTS.askAgain, hidden: true })).toHaveLength(
      1,
    );
  });

  it('frees the button on the canvas once the next read of her counts fails', async () => {
    const core = await arrange();
    const user = userEvent.setup();
    await user.click(button(await question(), END_TEXTS.review));
    core.answer('/annotation/get_answer_counts', { outcome: CallOutcome.CoreUnavailable });

    await user.click(await screen.findByRole('button', { name: END_TEXTS.askAgain }));
    await user.click(button(await question(), END_TEXTS.review));

    // A busy button ignores clicks, so a button left busy would keep her from asking again.
    const asking = await screen.findByRole('button', { name: END_TEXTS.askAgain });
    expect(asking).not.toHaveAttribute('aria-busy');
  });

  it('takes the button off the canvas once the next read finds the assignment Complete (V19)', async () => {
    const core = await arrange();
    const user = userEvent.setup();
    await user.click(button(await question(), END_TEXTS.review));
    core.answer('/annotation/get_assignment', {
      outcome: CallOutcome.Done,
      answer: { ...OPEN_ASSIGNMENT, state: 'Complete' },
    });

    await user.click(await screen.findByRole('button', { name: END_TEXTS.askAgain }));

    await waitFor(() => {
      expect(screen.queryByRole('button', { name: END_TEXTS.askAgain, hidden: true })).toBeNull();
    });
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('keeps the focus on the canvas while «Volver a intentarlo» reads her counts again', async () => {
    const core = await arrange(
      endingCore(CONTENTS).answer('/annotation/get_answer_counts', {
        outcome: CallOutcome.CoreUnavailable,
      }),
    );
    const user = userEvent.setup();
    const dialog = await question();
    core.answer('/annotation/get_answer_counts', {
      outcome: CallOutcome.Done,
      answer: ANSWER_COUNTS,
    });
    const release = holdCall(core, '/annotation/get_answer_counts');

    await user.click(button(dialog, END_TEXTS.retry));

    const asking = await screen.findByRole('button', { name: END_TEXTS.askAgain });
    expect(asking).toHaveAttribute('aria-busy', 'true');
    await waitFor(() => {
      expect(asking).toHaveFocus();
    });
    release();
    expect(await question()).toHaveTextContent('Respondiste las 40 secuencias');
  });

  it('shows no button on the canvas while the first question reads her counts, since she asked nothing', async () => {
    const core = endingCore(CONTENTS);
    const release = holdCall(core, '/annotation/get_answer_counts');
    await arrange(core);

    expect(await screen.findByRole('heading', { name: TEXTS.nothingLeft })).toBeVisible();

    expect(screen.queryByRole('button', { name: END_TEXTS.askAgain })).toBeNull();
    release();
    await question();
  });

  it('closes with Escape as well', async () => {
    const core = await arrange();
    const user = userEvent.setup();
    await question();

    await user.keyboard('{Escape}');

    expect(await screen.findByRole('button', { name: END_TEXTS.askAgain })).toBeVisible();
    expect(callsTo(core, '/annotation/end_batch')).toHaveLength(0);
  });
});

describe('«Lote terminado» leaves by its buttons (UC-02 V12 step 3, Figma frame 512:91681)', () => {
  async function endTheBatch(props: Partial<AnnotateSequenceProps>): Promise<HTMLElement> {
    await arrange(endingCore(CONTENTS), props);
    const user = userEvent.setup();
    await user.click(button(await question(), END_TEXTS.end));
    return ended();
  }

  it('shows «Tomar otro lote» and «Volver al inicio» only for the handlers that the window gives', async () => {
    const takeAnother = vi.fn();
    const home = vi.fn();
    const done = await endTheBatch({ onTakeAnother: takeAnother, onHome: home });
    const user = userEvent.setup();

    expect(button(done, END_TEXTS.takeAnother)).toHaveFocus();
    await user.click(button(done, END_TEXTS.home));
    await user.click(button(done, END_TEXTS.takeAnother));

    expect(home).toHaveBeenCalledTimes(1);
    expect(takeAnother).toHaveBeenCalledTimes(1);
  });

  it('shows no button that leads nowhere, and Escape does not close it', async () => {
    const done = await endTheBatch({});
    const user = userEvent.setup();

    await user.keyboard('{Escape}');

    expect(within(done).queryByRole('button')).toBeNull();
    expect(screen.getByRole('dialog', { name: END_TEXTS.ended })).toBeVisible();
    // With no button to hold the focus, the dialog holds it, so the keyboard stays inside.
    expect(done).toHaveFocus();
  });

  it('shows no «Volver al inicio» when the window gives only «Tomar otro lote»', async () => {
    const done = await endTheBatch({ onTakeAnother: vi.fn() });

    expect(button(done, END_TEXTS.takeAnother)).toBeVisible();
    expect(within(done).queryByRole('button', { name: END_TEXTS.home })).toBeNull();
  });

  it('puts the focus on «Volver al inicio» when it is the only way forward', async () => {
    const done = await endTheBatch({ onHome: vi.fn() });

    expect(within(done).queryByRole('button', { name: END_TEXTS.takeAnother })).toBeNull();
    expect(button(done, END_TEXTS.home)).toHaveFocus();
  });
});
