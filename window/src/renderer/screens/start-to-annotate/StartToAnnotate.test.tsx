import { cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { CurrentPersonProvider } from '../../api/current-person.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { ROUTES, RouteTable, ScreenGroup } from '../../shell/routes.tsx';
import { endingCore } from '../annotate-sequence/fixtures.ts';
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
import { batchOf, StartToAnnotate } from './StartToAnnotate.tsx';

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
function showRow(core: StartCore, instant: boolean): ReturnType<typeof userEvent.setup> {
  const table = instant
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
  window.location.hash = '#/anotar';
  render(
    <CurrentPersonProvider person={ANNOTATOR}>
      <ApplicationFrame routes={table} api={core} />
    </CurrentPersonProvider>,
  );
  return userEvent.setup();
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

// She takes the recommended batch and presses «Empezar a anotar», which opens the canvas.
async function start(core: StartCore): Promise<ReturnType<typeof userEvent.setup>> {
  const user = showRow(core, true);
  await screen.findByRole('radiogroup', { name: 'Lotes que puedes tomar' });
  await user.click(screen.getByRole('button', { name: 'Tomar este lote' }));
  await screen.findByRole('heading', { level: 1, name: `El lote ${RECOMMENDED.code} es tuyo` });
  await user.click(await screen.findByRole('button', { name: 'Empezar a anotar' }));
  return user;
}

describe('batchOf', () => {
  it('gives the code and the size that the canvas shows in the top bar', () => {
    expect(batchOf({ ...OPEN, code: 'RIV25-1003-5b02', sequence_count: 120 })).toStrictEqual({
      code: 'RIV25-1003-5b02',
      size: 120,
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
    });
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

    await start(core);

    await waitFor(() => {
      expect(core.canvas.calls.map((call) => call.path)).toContain('/annotation/get_next_sequence');
    });
    const next = core.canvas.calls.find((call) => call.path === '/annotation/get_next_sequence');
    expect(next?.input).toStrictEqual({ annotator: ANNOTATOR, assignment: ASSIGNMENT_ID });
    const left = core.canvas.calls.find((call) => call.path === '/annotation/count_sequences_left');
    expect(left?.input).toStrictEqual({ holder: ANNOTATOR, assignment: ASSIGNMENT_ID });
  });

  it('calls no operation of the canvas before she starts', async () => {
    const core = new StartCore(PLAIN_CONTENTS);
    const user = showRow(core, true);
    await screen.findByRole('radiogroup', { name: 'Lotes que puedes tomar' });
    await user.click(screen.getByRole('button', { name: 'Tomar este lote' }));
    await screen.findByRole('button', { name: 'Empezar a anotar' });

    expect(core.canvas.calls).toStrictEqual([]);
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
    const user = showRow(core, true);
    const dialog = await screen.findByRole('dialog', { name: 'Ya tienes un lote abierto' });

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
    const user = showRow(coreWithOpenBatch(), true);
    const dialog = await screen.findByRole('dialog', { name: 'Ya tienes un lote abierto' });
    expect(document.body.style.pointerEvents).toBe('none');

    await user.click(within(dialog).getByRole('button', { name: 'Ir a mi lote' }));

    await screen.findByRole('region', { name: TEXTS.screenLabel });
    expect(document.body.style.pointerEvents).not.toBe('none');
    expect(document.querySelectorAll('[data-aria-hidden]')).toHaveLength(0);
  });

  it('shows the batch with its size in the trail and the paws', async () => {
    const user = showRow(coreWithOpenBatch(), true);
    const dialog = await screen.findByRole('dialog', { name: 'Ya tienes un lote abierto' });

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
    const user = showRow(core, false);
    const dialog = await screen.findByRole('dialog', { name: 'Ya tienes un lote abierto' });

    await user.click(within(dialog).getByRole('button', { name: 'Ir a mi lote' }));

    expect(await screen.findByRole('region', { name: TEXTS.screenLabel })).toBeInTheDocument();
  });

  it('keeps the page and the dialog when she closes the dialog without going', async () => {
    const core = coreWithOpenBatch();
    const user = showRow(core, true);
    const dialog = await screen.findByRole('dialog', { name: 'Ya tienes un lote abierto' });

    await user.click(within(dialog).getByRole('button', { name: 'Cerrar' }));

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).toBeNull();
    });
    expect(screen.queryByRole('region', { name: TEXTS.screenLabel })).toBeNull();
    expect(core.canvas.calls).toStrictEqual([]);
  });
});

describe('the row «Anotar» asks who she is before anything else', () => {
  it('shows no start and no canvas while nobody has signed in', async () => {
    const core = new StartCore(PLAIN_CONTENTS, (setup) => {
      Object.assign(setup, mainFlowSetup());
    });
    window.location.hash = '#/anotar';
    render(<ApplicationFrame routes={new RouteTable(ROUTES)} api={core} />);

    expect(await screen.findByRole('heading', { name: 'Falta saber quién eres' })).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Empezar a anotar' })).toBeNull();
    expect(core.calls).toStrictEqual([]);
  });
});
