import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { CurrentPersonProvider } from '../../api/current-person.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { ROUTES, RouteTable, ScreenGroup } from '../../shell/routes.tsx';
import { endingCore } from '../annotate-sequence/fixtures.ts';
import { OLDER, withEarlierAnswers } from '../annotate-sequence/revise-fixtures.ts';
import { REVISE_TEXTS } from '../annotate-sequence/revise-texts.ts';
import { TEXTS } from '../annotate-sequence/texts.ts';
import {
  ANNOTATOR,
  ASSIGNMENT_ID,
  assignmentOf,
  mainFlowSetup,
  offerOf,
  RECOMMENDED,
} from '../take-a-batch/fixtures.ts';
import { PLAIN_CONTENTS, StartCore } from './fixtures.ts';
import type { LocalApi } from '../../api/local-api.ts';
import { renderWithAnswers } from '../../testing/render-with-answers.ts';
import { answeringHandBack, handBackCore } from '../hand-back/fixtures.ts';
import { batchOf, StartToAnnotate } from './StartToAnnotate.tsx';
import {
  assignmentIn,
  exchangeOf,
  notice,
  OTHER_BATCH,
  waitOf,
} from '../annotate-sequence/changes-fixtures.ts';
import { NOTICE_TEXTS } from '../annotate-sequence/changes-texts.ts';
import { ShellList } from '../../../shared/api/shell-lists.ts';

// Radix's slider, which the canvas holds, measures itself with ResizeObserver, which jsdom lacks.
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

// Radix's select captures the pointer and scrolls its list, and jsdom has neither.
const POINTER = ['hasPointerCapture', 'releasePointerCapture', 'scrollIntoView'] as const;

beforeEach(() => {
  for (const name of POINTER) {
    Object.defineProperty(Element.prototype, name, { value: () => false, configurable: true });
  }
  vi.stubGlobal('innerWidth', 1440);
  vi.stubGlobal('ResizeObserver', StillObserver);
  // jsdom has no blob: addresses, so the stage gets stand-ins.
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

const GIB = 1024 ** 3;

// The screen of the row inside the application frame, as the window shows it. The row keeps its
// place in the real table, so a change of the row's screen shows here; only the waits of the take
// change, because the real ones take 3 s.
//
// With five runs to a processor, a timed wait for what the row shows first took up to 1.1 s, and
// Testing Library gives it 1 s. The opening therefore ends once the fake core's answers are on
// screen, however long the renders take, and a test then reads the row without a wait (rule 12 of
// docs/testing.md, D-1119).
async function showRow(
  core: StartCore,
  instant: boolean,
  api: LocalApi = core,
  address = '#/anotar',
  screens?: RouteTable,
): Promise<ReturnType<typeof userEvent.setup>> {
  const built = instant
    ? new RouteTable([
        {
          id: screenId('anotar'),
          group: ScreenGroup.MyWork,
          label: 'Anotar',
          icon: null,
          Screen: () => <StartToAnnotate settleMs={0} retryMs={0} />,
        },
      ])
    : new RouteTable(ROUTES);
  const table = screens ?? built;
  window.location.hash = address;
  await renderWithAnswers(() => {
    render(
      <CurrentPersonProvider person={ANNOTATOR}>
        <ApplicationFrame routes={table} api={api} />
      </CurrentPersonProvider>,
    );
  });
  return userEvent.setup();
}

// The address `#/seguir`, which «Seguir anotando» of the home opens.
async function followHome(core: StartCore): Promise<void> {
  await showRow(core, false, core, '#/seguir');
}

function canvas(): HTMLElement {
  return screen.getByRole('region', { name: TEXTS.screenLabel });
}

const OPEN = {
  ...assignmentOf(offerOf('RIV25-1003-5b02', { sequences_left: 106 })),
  assignment: 'eeeeeeee-0000-4000-8000-0000000000b2',
  sequences_left: 106,
  sequence_count: 120,
};

function coreWithOpenBatch(): StartCore {
  return new StartCore(
    PLAIN_CONTENTS,
    (setup) => {
      setup.open = OPEN;
    },
    106,
  );
}

async function takeAndStart(user: ReturnType<typeof userEvent.setup>): Promise<void> {
  await user.click(await screen.findByRole('button', { name: 'Tomar este lote' }));
  await screen.findByRole('heading', { level: 1, name: `El lote ${RECOMMENDED.code} es tuyo` });
  await user.click(await screen.findByRole('button', { name: 'Empezar a anotar' }));
}

// She takes the recommended batch and presses «Empezar a anotar», which opens the canvas.
async function start(
  core: StartCore,
  table?: RouteTable,
): Promise<ReturnType<typeof userEvent.setup>> {
  const user = await showRow(core, true, core, '#/anotar', table);
  await takeAndStart(user);
  return user;
}

const PREVIEW_PATH = '/annotation/get_hand_back_preview';

describe('batchOf', () => {
  it('gives the code and the size that the canvas shows in the top bar', () => {
    expect(batchOf({ ...OPEN, code: 'RIV25-1003-5b02', sequence_count: 120 })).toStrictEqual({
      code: 'RIV25-1003-5b02',
      size: 120,
      mediaSize: OPEN.media_size,
    });
  });

  it('gives no batch when the core left the code unknown', () => {
    expect(batchOf({ ...OPEN, code: null })).toBeUndefined();
  });

  it('gives no batch when the core left the count of sequences unknown', () => {
    expect(batchOf({ ...OPEN, sequence_count: null })).toBeUndefined();
  });

  it('keeps a batch of no sequences, which is still a count', () => {
    expect(batchOf({ ...OPEN, sequence_count: 0 })).toStrictEqual({
      code: 'RIV25-1003-5b02',
      size: 0,
      mediaSize: OPEN.media_size,
    });
  });
});

describe('«Seguir anotando» opens the batch that she holds (UC-51 V1)', () => {
  it('reads her annotation batch and shows its canvas under the entry «Anotar»', async () => {
    const core = coreWithOpenBatch();
    const read = vi.spyOn(core, 'call');

    await followHome(core);

    expect(screen.getByRole('region', { name: TEXTS.screenLabel })).toBeInTheDocument();
    expect(read).toHaveBeenCalledWith('/annotation/get_open_assignment', {
      holder: ANNOTATOR,
      kind: 'annotation',
    });
    // The canvas's answer panel has radio groups of its own, so the offer is named.
    expect(
      screen.queryByRole('radiogroup', { name: 'Lotes que puedes tomar' }),
    ).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Anotar' })).toHaveAttribute('aria-current', 'page');
  });

  it('says that it opens her batch, and offers none, while the core answers', async () => {
    const core = coreWithOpenBatch();
    const answered = core.call.bind(core);
    // The read of her batch never ends; every other call answers as usual.
    vi.spyOn(core, 'call').mockImplementation(async (path, input) => {
      if (path === '/annotation/get_open_assignment') {
        await new Promise(() => undefined);
      }
      return answered(path, input);
    });

    await followHome(core);

    expect(screen.getByText('Abriendo tu lote…')).toBeInTheDocument();
    expect(screen.queryByRole('radiogroup')).not.toBeInTheDocument();
  });

  it('offers her a batch when she holds none', async () => {
    await followHome(new StartCore(PLAIN_CONTENTS));

    expect(screen.getByRole('radiogroup', { name: 'Lotes que puedes tomar' })).toBeInTheDocument();
  });
});

describe('«Empezar a anotar» opens the canvas on her new assignment (UC-01 main.4)', () => {
  it('shows the canvas in the place of the page, without a second address', async () => {
    const core = new StartCore(PLAIN_CONTENTS);

    await start(core);

    expect(canvas()).toBeInTheDocument();
    expect(screen.queryByRole('heading', { level: 1, name: /es tuyo/u })).toBeNull();
    expect(window.location.hash).toBe('#/anotar');
  });

  it('asks the canvas for the next sequence of the assignment that the take issued', async () => {
    const core = new StartCore(PLAIN_CONTENTS);

    const user = await showRow(core, true);
    await screen.findByRole('radiogroup', { name: 'Lotes que puedes tomar' });
    await user.click(screen.getByRole('button', { name: 'Tomar este lote' }));
    await screen.findByRole('img', { name: 'Primera foto de la secuencia con la que empiezas' });
    // The page has read the next sequence for its photo, so only the calls from here on count.
    const before = core.canvas.calls.length;
    const opened = () => core.canvas.calls.slice(before);

    await user.click(screen.getByRole('button', { name: 'Empezar a anotar' }));

    await waitFor(() => {
      expect(opened().map((call) => call.path)).toContain('/annotation/get_next_sequence');
    });
    const next = opened().find((call) => call.path === '/annotation/get_next_sequence');
    expect(next?.input).toStrictEqual({ annotator: ANNOTATOR, assignment: ASSIGNMENT_ID });
    const left = opened().find((call) => call.path === '/annotation/count_sequences_left');
    expect(left?.input).toStrictEqual({ holder: ANNOTATOR, assignment: ASSIGNMENT_ID });
  });

  it('mounts no canvas before she starts, though «Lote tomado» reads the next sequence', async () => {
    const core = new StartCore(PLAIN_CONTENTS);
    const user = await showRow(core, true);
    await user.click(screen.getByRole('button', { name: 'Tomar este lote' }));
    await screen.findByRole('button', { name: 'Empezar a anotar' });

    // The page reads the next sequence for its photo; only the canvas counts the sequences left.
    expect(core.canvas.calls.map((call) => call.path)).not.toContain(
      '/annotation/count_sequences_left',
    );
    expect(screen.queryByRole('region', { name: TEXTS.screenLabel })).toBeNull();
  });

  it('hands the top bar the batch and the sequence, as the frame draws the trail', async () => {
    await start(new StartCore(PLAIN_CONTENTS));

    const trail = await screen.findByRole('navigation', { name: 'Migas de pan' });
    await waitFor(() => {
      expect(
        within(trail)
          .getAllByRole('listitem')
          .map((item) => item.textContent),
      ).toStrictEqual(['Anotar', `Lote ${RECOMMENDED.code}`, 'Secuencia 1 de 24']);
    });
  });

  it('moves the focus to the canvas, where the page that held the button has gone', async () => {
    await start(new StartCore(PLAIN_CONTENTS));

    await waitFor(() => {
      expect(canvas()).toHaveFocus();
    });
  });

  it('starts while media still arrive', async () => {
    const core = new StartCore(PLAIN_CONTENTS, (setup) => {
      setup.mediaToCome = { sequences: 24, bytes: Math.round(0.6 * GIB) };
    });

    await start(core);

    expect(canvas()).toBeInTheDocument();
  });
});

describe('«Tomar otro lote» brings her back to the choice of a batch (UC-02 V12 step 3)', () => {
  it('shows «Elige tu próximo lote» again once she ended the batch', async () => {
    const core = new StartCore(PLAIN_CONTENTS, undefined, 0, endingCore(PLAIN_CONTENTS));
    const user = await start(core);
    const question = await screen.findByRole('dialog', { name: '¿Quieres terminar el lote?' });

    await user.click(within(question).getByRole('button', { name: 'Terminar el lote' }));
    const ended = await screen.findByRole('dialog', { name: '¡Terminaste tu lote!' });
    await user.click(within(ended).getByRole('button', { name: 'Tomar otro lote' }));

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Elige tu próximo lote' }),
    ).toBeVisible();
    expect(screen.queryByRole('region', { name: TEXTS.screenLabel })).toBeNull();
    expect(
      core.canvas.calls.find((call) => call.path === '/annotation/end_batch')?.input,
    ).toStrictEqual({ holder: ANNOTATOR, assignment: ASSIGNMENT_ID });
  });
});

describe('«Ir a mi lote» opens the canvas on the batch that she already holds (UC-01 E1)', () => {
  it('opens the assignment that get_open_assignment returns', async () => {
    const core = coreWithOpenBatch();
    const user = await showRow(core, true);
    const dialog = screen.getByRole('dialog', { name: 'Ya tienes un lote abierto' });

    await user.click(within(dialog).getByRole('button', { name: 'Ir a mi lote' }));

    await waitFor(() => {
      expect(core.canvas.calls.map((call) => call.path)).toContain('/annotation/get_next_sequence');
    });
    expect(
      core.canvas.calls.find((call) => call.path === '/annotation/get_next_sequence')?.input,
    ).toStrictEqual({ annotator: ANNOTATOR, assignment: OPEN.assignment });
    expect(canvas()).toBeInTheDocument();
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(screen.queryByRole('heading', { name: 'Ya tienes un lote abierto' })).toBeNull();
  });

  it('leaves the window clickable and readable once the dialog goes away with the page', async () => {
    const user = await showRow(coreWithOpenBatch(), true);
    const dialog = screen.getByRole('dialog', { name: 'Ya tienes un lote abierto' });
    expect(document.body.style.pointerEvents).toBe('none');

    await user.click(within(dialog).getByRole('button', { name: 'Ir a mi lote' }));

    await screen.findByRole('region', { name: TEXTS.screenLabel });
    expect(document.body.style.pointerEvents).not.toBe('none');
    expect(document.querySelectorAll('[data-aria-hidden]')).toHaveLength(0);
  });

  it('shows the batch with its size in the trail and the paws', async () => {
    const user = await showRow(coreWithOpenBatch(), true);
    const dialog = screen.getByRole('dialog', { name: 'Ya tienes un lote abierto' });

    await user.click(within(dialog).getByRole('button', { name: 'Ir a mi lote' }));

    const trail = await screen.findByRole('navigation', { name: 'Migas de pan' });
    await waitFor(() => {
      expect(
        within(trail)
          .getAllByRole('listitem')
          .map((item) => item.textContent),
      ).toStrictEqual(['Anotar', 'Lote RIV25-1003-5b02', 'Secuencia 15 de 120']);
    });
  });

  it('goes the same way from the row of the real route table', async () => {
    const core = coreWithOpenBatch();
    const user = await showRow(core, false);
    const dialog = screen.getByRole('dialog', { name: 'Ya tienes un lote abierto' });

    await user.click(within(dialog).getByRole('button', { name: 'Ir a mi lote' }));

    expect(await screen.findByRole('region', { name: TEXTS.screenLabel })).toBeInTheDocument();
  });

  it('keeps the page and the dialog when she closes the dialog without going', async () => {
    const core = coreWithOpenBatch();
    const user = await showRow(core, true);
    const dialog = screen.getByRole('dialog', { name: 'Ya tienes un lote abierto' });

    await user.click(within(dialog).getByRole('button', { name: 'Cerrar' }));

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).toBeNull();
    });
    expect(screen.queryByRole('region', { name: TEXTS.screenLabel })).toBeNull();
    expect(core.canvas.calls).toStrictEqual([]);
  });
});

// The row «Anotar» reached through an address that names the older sequence.
const named = new RouteTable([
  {
    id: screenId('anotar'),
    group: ScreenGroup.MyWork,
    label: 'Anotar',
    icon: null,
    Screen: () => <StartToAnnotate addressed={OLDER} settleMs={0} retryMs={0} />,
  },
]);

describe('the address `#/seguir/<sequence>` opens her earlier answer (UC-51 V3)', () => {
  it('opens the view of the sequence that the address names, on her held batch', async () => {
    const core = new StartCore(PLAIN_CONTENTS, (setup) => {
      Object.assign(setup, mainFlowSetup(), { open: OPEN });
    });
    withEarlierAnswers(core.canvas);

    await showRow(core, false, core, `#/seguir/${OLDER}`);

    expect(await screen.findByRole('heading', { name: REVISE_TEXTS.heading })).toBeVisible();
    expect(screen.getByText(REVISE_TEXTS.position(2, 2))).toBeVisible();
  });

  it('opens the view when the address changes while her canvas is up', async () => {
    const core = new StartCore(PLAIN_CONTENTS, (setup) => {
      Object.assign(setup, mainFlowSetup(), { open: OPEN });
    });
    withEarlierAnswers(core.canvas);
    await followHome(core);
    expect(screen.queryByRole('heading', { name: REVISE_TEXTS.heading })).toBeNull();

    await renderWithAnswers(() => {
      window.location.hash = `#/seguir/${OLDER}`;
      window.dispatchEvent(new HashChangeEvent('hashchange'));
    });

    expect(await screen.findByText(REVISE_TEXTS.position(2, 2))).toBeVisible();
  });

  it('opens no view on the batch that she takes after the named one', async () => {
    const core = new StartCore(PLAIN_CONTENTS, undefined, 0, endingCore(PLAIN_CONTENTS));
    withEarlierAnswers(core.canvas);
    const user = await start(core, named);
    await user.click(await screen.findByRole('button', { name: REVISE_TEXTS.back }));
    const question = await screen.findByRole('dialog', { name: '¿Quieres terminar el lote?' });
    await user.click(within(question).getByRole('button', { name: 'Terminar el lote' }));
    const ended = await screen.findByRole('dialog', { name: '¡Terminaste tu lote!' });

    await user.click(within(ended).getByRole('button', { name: 'Tomar otro lote' }));
    await takeAndStart(user);

    // The next canvas shows its own batch, which has nothing left in the fake core.
    expect(await screen.findByText(TEXTS.nothingLeft, undefined, { timeout: 5000 })).toBeVisible();
    expect(screen.queryByRole('heading', { name: REVISE_TEXTS.heading, hidden: true })).toBeNull();
    expect(
      screen.queryByRole('heading', { name: REVISE_TEXTS.notInBatch, hidden: true }),
    ).toBeNull();
  });

  it('opens no view on the batch that she takes after she handed the named one back', async () => {
    let held: { open?: unknown } = {};
    const core = new StartCore(
      PLAIN_CONTENTS,
      (setup) => {
        setup.open = OPEN;
        held = setup;
      },
      106,
    );
    withEarlierAnswers(core.canvas);
    const user = await showRow(
      core,
      true,
      answeringHandBack(core, handBackCore()),
      '#/anotar',
      named,
    );
    const open = screen.getByRole('dialog', { name: 'Ya tienes un lote abierto' });
    await user.click(within(open).getByRole('button', { name: 'Ir a mi lote' }));
    await user.click(await screen.findByRole('button', { name: REVISE_TEXTS.back }));
    await user.click(await screen.findByRole('button', { name: 'Devolver el lote' }));
    const dialog = await screen.findByRole('dialog', { name: `Devolver ${OPEN.code ?? ''}` });
    await user.click(await within(dialog).findByRole('radio', { name: 'No tengo tiempo' }));
    await user.click(within(dialog).getByRole('button', { name: 'Devolver el lote' }));
    const done = await screen.findByRole('dialog', { name: `Devolviste ${OPEN.code ?? ''}` });
    delete held.open;
    await user.click(await within(done).findByRole('button', { name: 'Elegir otro lote' }));

    await takeAndStart(user);

    expect(await screen.findByRole('button', { name: REVISE_TEXTS.openLabel })).toBeVisible();
    expect(screen.queryByRole('heading', { name: REVISE_TEXTS.heading, hidden: true })).toBeNull();
  });
});

describe('the row «Anotar» asks who she is before anything else', () => {
  it.each(['#/anotar', '#/seguir'])(
    'shows no canvas at %s while nobody has signed in',
    async (address) => {
      const core = new StartCore(PLAIN_CONTENTS, (setup) => {
        Object.assign(setup, mainFlowSetup());
      });
      window.location.hash = address;
      render(<ApplicationFrame routes={new RouteTable(ROUTES)} api={core} />);

      expect(await screen.findByRole('heading', { name: 'Falta saber quién eres' })).toBeVisible();
      expect(screen.queryByRole('button', { name: 'Empezar a anotar' })).toBeNull();
      expect(core.calls).toStrictEqual([]);
    },
  );
});

describe('«Devolver el lote» on the canvas opens the hand-back (UC-05 step 1)', () => {
  // She goes to her open batch, then asks to hand it back.
  async function askToHandBack() {
    let held: { open?: unknown } = {};
    const core = new StartCore(
      PLAIN_CONTENTS,
      (setup) => {
        setup.open = OPEN;
        held = setup;
      },
      106,
    );
    const hand = handBackCore();
    const user = await showRow(core, true, answeringHandBack(core, hand));
    const open = screen.getByRole('dialog', { name: 'Ya tienes un lote abierto' });
    await user.click(within(open).getByRole('button', { name: 'Ir a mi lote' }));
    await user.click(await screen.findByRole('button', { name: 'Devolver el lote' }));
    const dialog = await screen.findByRole('dialog', { name: `Devolver ${OPEN.code ?? ''}` });
    // The core holds no open assignment for her once she handed the batch back.
    const closeAssignment = (): void => {
      delete held.open;
    };
    return { core, user, hand, dialog, closeAssignment };
  }

  it('keeps the notice of a hand-back to itself only while she hands the batch back here', async () => {
    const { core, user, dialog } = await askToHandBack();
    core.canvas
      .answer('/annotation/get_assignment_notice', {
        outcome: 'done',
        answer: notice({ kind: 'HandedBackElsewhere' }),
      })
      .answer('/annotation/get_assignment', assignmentIn('Handed back'));
    const title = { name: NOTICE_TEXTS.handedBackTitle, hidden: true };

    act(() => {
      core.batches.announce(ShellList.Notices);
    });

    await expect(screen.findByRole('dialog', title, { timeout: 200 })).rejects.toThrow();
    await user.click(within(dialog).getByRole('button', { name: 'Seguir con el lote' }));
    expect(await screen.findByRole('dialog', title)).toBeInTheDocument();
  });

  it('names the sequence on the canvas by its place in the batch', async () => {
    const { dialog, hand } = await askToHandBack();

    expect(await within(dialog).findByText(/^La secuencia 15, que tienes abierta/u)).toBeVisible();
    expect(hand.calls.find((call) => call.path === PREVIEW_PATH)?.input).toEqual({
      holder: ANNOTATOR,
      assignment: OPEN.assignment,
    });
  });

  it('keeps the canvas as it was when she goes on with the batch (V3)', async () => {
    const { user, dialog, hand } = await askToHandBack();
    await within(dialog).findByText('31 respuestas');

    await user.click(within(dialog).getByRole('button', { name: 'Seguir con el lote' }));

    expect(screen.queryByRole('dialog')).toBeNull();
    expect(canvas()).toBeVisible();
    // The canvas reads the connection through the same operation as the hand-back dialog.
    expect(
      hand.calls
        .map((call) => call.path)
        .filter((path) => path !== '/synchronisation/get_exchange_status'),
    ).toEqual([PREVIEW_PATH]);
  });

  it('brings her to the choice of a batch once she handed it back', async () => {
    const { user, dialog, closeAssignment } = await askToHandBack();
    await user.click(await within(dialog).findByRole('radio', { name: 'No tengo tiempo' }));
    await user.click(within(dialog).getByRole('button', { name: 'Devolver el lote' }));
    const done = await screen.findByRole('dialog', { name: `Devolviste ${OPEN.code ?? ''}` });

    closeAssignment();

    await user.click(await within(done).findByRole('button', { name: 'Elegir otro lote' }));

    expect(screen.queryByRole('region', { name: TEXTS.screenLabel })).toBeNull();
    expect(screen.queryByRole('dialog', { name: /Devolviste/u })).toBeNull();
    await waitFor(() => {
      expect(screen.getByRole('heading', { level: 1 })).toHaveFocus();
    });
  });
});

describe('«Seguir con …» opens her other batch (UC-02 E3 step 2)', () => {
  it.each([
    ['from her batch', undefined],
    ['from an address that names a sequence', named],
  ])(
    'shows the canvas of the other batch, with nothing of the first one on it, %s',
    async (_, screens) => {
      const core = new StartCore(PLAIN_CONTENTS, (setup) => {
        setup.open = OPEN;
      });
      const asked: string[] = [];
      let repaired = false;
      // The first photo of the first sequence is broken. Once it went to repair, the next one is
      // not on this computer, which has no connection.
      const api: LocalApi = {
        call: async (path, input) => {
          const { assignment, medium } = input as {
            readonly assignment?: string;
            readonly medium?: string;
          };
          const answer = (value: unknown) => ({ outcome: 'done', answer: value }) as never;
          if (path === '/media/get_medium') {
            return answer({
              medium,
              kind: 'still',
              content: repaired ? null : 'AAEC',
              opens: false,
            });
          }
          if (path === '/media/send_sequence_to_repair') {
            repaired = true;
            return answer(undefined);
          }
          if (path === '/synchronisation/get_exchange_status' && repaired) {
            return exchangeOf('NotConnected') as never;
          }
          if (path === '/media/get_media_wait') {
            return waitOf(assignment === OTHER_BATCH.assignment ? 0 : 12) as never;
          }
          if (path === '/annotation/list_open_assignments') {
            return answer([OTHER_BATCH]);
          }
          if (path === '/annotation/get_next_sequence') {
            asked.push(assignment ?? '');
            const next = await core.call(path, input);
            return repaired && next.outcome === 'done'
              ? answer({
                  ...(next.answer as unknown as Record<string, unknown>),
                  sequence: OTHER_BATCH.batch,
                })
              : next;
          }
          return core.call(path, input);
        },
        onListChanged: (listener) => core.onListChanged(listener),
      };
      if (screens !== undefined) {
        withEarlierAnswers(core.canvas);
      }
      const user = await showRow(core, true, api, '#/anotar', screens);
      const open = screen.getByRole('dialog', { name: 'Ya tienes un lote abierto' });
      // The canvas shows the broken photo, sends it to repair and reads the next sequence, with a
      // render at each answer. A timed wait for the last render ran past its 1 s on the node's loaded
      // checks (rule 12 of docs/testing.md, D-1119).
      await renderWithAnswers(() => {
        fireEvent.click(within(open).getByRole('button', { name: 'Ir a mi lote' }));
      });
      const other = screen.getByRole('button', { name: `Seguir con ${OTHER_BATCH.code}` });
      expect(screen.getByText(/fue a reparación/u)).toBeVisible();

      await user.click(other);

      await waitFor(() => {
        expect(asked.at(-1)).toBe(OTHER_BATCH.assignment);
      });
      expect(screen.queryByText(/fue a reparación/u)).toBeNull();
      // The other batch opens on its own next sequence, never on the one of the address.
      expect(
        screen.queryByRole('heading', { name: REVISE_TEXTS.heading, hidden: true }),
      ).toBeNull();
      expect(
        screen.queryByRole('heading', { name: REVISE_TEXTS.notInBatch, hidden: true }),
      ).toBeNull();
    },
  );
});
