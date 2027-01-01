import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';

import { ShellList } from '../../../shared/api/shell-lists.ts';

import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import {
  ANNOTATOR,
  ASSIGNMENT_ID,
  assignmentOf,
  BatchesCore,
  mediumOf,
  RECOMMENDED,
} from './fixtures.ts';
import { TakenBatch } from './TakenBatch.tsx';
import { TAKEN } from './texts.ts';

afterEach(cleanup);

function page(core: BatchesCore, assignment: ReturnType<typeof assignmentOf>): React.ReactNode {
  return (
    <LocalApiProvider api={core}>
      <TakenBatch person={ANNOTATOR} offer={RECOMMENDED} assignment={assignment} />
    </LocalApiProvider>
  );
}

describe('«Lote tomado» follows the assignment that it shows', () => {
  it('reads the media again, and drops the old figures, when another assignment replaces it', async () => {
    const core = new BatchesCore();
    const { rerender } = render(page(core, assignmentOf(RECOMMENDED)));
    await screen.findByText('Descargando 0,4 de 0,6 GB');

    // The fake core knows one assignment, so a read for another one fails, as the real core's
    // read does for an assignment that the person does not hold.
    rerender(page(core, { ...assignmentOf(RECOMMENDED), assignment: 'another-assignment' }));

    expect(screen.queryByText(/Descargando/u)).toBeNull();
    await waitFor(() => {
      expect(core.callsTo('/media/get_media_wait')).toBe(2);
    });
    expect(
      core.calls.filter((call) => call.path === '/media/get_media_wait').at(-1)?.input,
    ).toStrictEqual({
      annotator: ANNOTATOR,
      assignment: 'another-assignment',
    });
    expect(ASSIGNMENT_ID).not.toBe('another-assignment');
  });

  it('shows a full bar for a batch whose media weigh nothing once they have all arrived', async () => {
    const core = new BatchesCore();
    core.setup.mediaToCome = { sequences: 0, bytes: 0 };

    render(page(core, assignmentOf(RECOMMENDED, 0)));

    await screen.findByText('Llegaron los 0 MB de fotos y videos');
    expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '100');
  });

  it('shows an empty bar for a batch whose media weigh nothing while a sequence still waits', async () => {
    const core = new BatchesCore();
    core.setup.mediaToCome = { sequences: 3, bytes: 0 };

    render(page(core, assignmentOf(RECOMMENDED, 0)));

    await screen.findByText('Descargando 0 de 0 MB');
    expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '0');
  });
});

function shown(core: BatchesCore): HTMLElement {
  return render(page(core, assignmentOf(RECOMMENDED))).container;
}

// The background work announces each step of the copy of the media.
function copyMoves(core: BatchesCore): void {
  act(() => {
    core.announce(ShellList.BackgroundTasks);
  });
}

const photo = (): Promise<HTMLElement> => screen.findByRole('img', { name: TAKEN.photo });

async function reads(
  core: BatchesCore,
  path: Parameters<BatchesCore['callsTo']>[0],
  times: number,
) {
  await waitFor(() => {
    expect(core.callsTo(path)).toBe(times);
  });
}

describe('the large photo of «Lote tomado» (frame 48:2109)', () => {
  it('shows the first photo of the sequence that «Empezar a anotar» opens', async () => {
    const core = new BatchesCore();
    core.setup.sequenceMedia = [mediumOf(1, 'clip'), mediumOf(2), mediumOf(3)];

    shown(core);

    expect(await photo()).toHaveAttribute('src', expect.stringMatching(/^blob:/u));
    expect(core.calls.find((call) => call.path === '/annotation/get_next_sequence')?.input).toEqual(
      { annotator: ANNOTATOR, assignment: ASSIGNMENT_ID },
    );
    expect(core.calls.find((call) => call.path === '/media/get_medium')?.input).toEqual({
      member: ANNOTATOR,
      medium: mediumOf(2).medium,
    });
  });

  it('keeps the tile until the photo arrives, which the next change of the work brings', async () => {
    const core = new BatchesCore();
    const arrived = core.setup.photo;
    core.setup.photo = null;
    const container = shown(core);
    await reads(core, '/media/get_medium', 1);
    expect(screen.queryByRole('img')).toBeNull();
    expect(container.querySelector('.taken__tile')).toHaveAttribute('aria-hidden', 'true');

    core.setup.photo = arrived;
    copyMoves(core);

    expect(await photo()).toBeInTheDocument();
  });

  it('reads the photo no more once it shows, and follows the sequence that the canvas would open', async () => {
    const core = new BatchesCore();
    shown(core);
    await photo();

    copyMoves(core);
    await reads(core, '/annotation/get_next_sequence', 2);

    expect(core.callsTo('/media/get_medium')).toBe(1);

    core.setup.sequenceMedia = [mediumOf(4)];
    copyMoves(core);

    await reads(core, '/media/get_medium', 2);
    expect(core.calls.at(-1)?.input).toEqual({ member: ANNOTATOR, medium: mediumOf(4).medium });
  });

  it.each(['in the recycle bin', 'erased'] as const)(
    'shows the next photo when the first one is %s, and never asks for that one (UC-02 E14)',
    async (state) => {
      const core = new BatchesCore();
      core.setup.sequenceMedia = [{ ...mediumOf(1), state }, mediumOf(2)];

      shown(core);
      await photo();

      expect(core.calls.filter((call) => call.path === '/media/get_medium')).toStrictEqual([
        { path: '/media/get_medium', input: { member: ANNOTATOR, medium: mediumOf(2).medium } },
      ]);
    },
  );

  it('waits for a slow read before it reads the photo once more, whatever changes come', async () => {
    const core = new BatchesCore();
    core.setup.photo = null;
    const release = core.holdFirst('/media/get_medium');
    shown(core);
    await reads(core, '/media/get_medium', 1);
    copyMoves(core);
    copyMoves(core);
    await reads(core, '/annotation/get_next_sequence', 3);
    expect(core.callsTo('/media/get_medium')).toBe(1);

    release();

    await reads(core, '/media/get_medium', 2);
  });

  it('reads a photo that does not open once more at the next change of the work', async () => {
    const core = new BatchesCore();
    core.setup.photoOpens = false;
    shown(core);
    // The page asks for such a file twice before it gives up (UC-02 E1 step 1).
    await reads(core, '/media/get_medium', 2);

    copyMoves(core);

    await reads(core, '/media/get_medium', 4);
  });

  it('reads the photo of the assignment that replaces another one at once', async () => {
    const core = new BatchesCore();
    const { rerender } = render(page(core, assignmentOf(RECOMMENDED)));
    await photo();

    rerender(page(core, { ...assignmentOf(RECOMMENDED), assignment: 'another-assignment' }));

    await reads(core, '/annotation/get_next_sequence', 2);
    expect(
      core.calls.filter((call) => call.path === '/annotation/get_next_sequence').at(-1)?.input,
    ).toStrictEqual({ annotator: ANNOTATOR, assignment: 'another-assignment' });
  });

  it('keeps the tile for a sequence of clips only, and asks for no file', async () => {
    const core = new BatchesCore();
    core.setup.sequenceMedia = [mediumOf(1, 'clip')];

    const container = shown(core);
    await reads(core, '/annotation/get_next_sequence', 1);

    expect(screen.queryByRole('img')).toBeNull();
    expect(container.querySelector('.taken__tile')).not.toBeNull();
    expect(core.callsTo('/media/get_medium')).toBe(0);
  });

  it('keeps the photo when a later read of the sequence fails', async () => {
    const core = new BatchesCore();
    shown(core);
    await photo();

    core.setup.nextSequenceFails = true;
    copyMoves(core);
    await reads(core, '/annotation/get_next_sequence', 2);

    expect(screen.getByRole('img', { name: TAKEN.photo })).toBeInTheDocument();
  });

  it('keeps the newer sequence when the read of an earlier one ends late', async () => {
    const core = new BatchesCore();
    const release = core.holdFirst('/annotation/get_next_sequence');
    shown(core);
    await reads(core, '/annotation/get_next_sequence', 1);
    core.setup.sequenceMedia = [mediumOf(4)];
    copyMoves(core);
    await photo();

    core.setup.sequenceMedia = [mediumOf(5)];
    release();
    await act(async () => {
      await Promise.resolve();
    });

    expect(core.callsTo('/media/get_medium')).toBe(1);
    expect(core.calls.find((call) => call.path === '/media/get_medium')?.input).toEqual({
      member: ANNOTATOR,
      medium: mediumOf(4).medium,
    });
  });

  it('draws the next photo after one that the page could not draw', async () => {
    const core = new BatchesCore();
    shown(core);
    fireEvent.error(await photo());

    core.setup.sequenceMedia = [mediumOf(4)];
    copyMoves(core);

    expect(await photo()).toBeInTheDocument();
  });

  it('keeps the tile, and reads nothing, while the assignment is unknown', () => {
    const core = new BatchesCore();

    const { container } = render(
      <LocalApiProvider api={core}>
        <TakenBatch person={ANNOTATOR} offer={RECOMMENDED} assignment={undefined} />
      </LocalApiProvider>,
    );

    expect(container.querySelector('.taken__tile')).not.toBeNull();
    expect(core.calls).toHaveLength(0);
  });

  it('puts the tile back when the page cannot draw the bytes', async () => {
    const core = new BatchesCore();
    const container = shown(core);

    fireEvent.error(await photo());

    expect(screen.queryByRole('img')).toBeNull();
    expect(container.querySelector('.taken__tile')).not.toBeNull();
  });
});

describe('the fields that «Lote tomado» asks (frame 48:2109)', () => {
  it('shows one chip for each field of the new assignment', async () => {
    const core = new BatchesCore();

    shown(core);

    const chips = await screen.findByRole('list', { name: TAKEN.asks });
    expect(Array.from(chips.children, (chip) => chip.textContent)).toStrictEqual([
      'Especie',
      'Cuántos',
      'Qué hace',
    ]);
    expect(
      core.calls.find((call) => call.path === '/annotation/list_fields_to_answer')?.input,
    ).toEqual({ annotator: ANNOTATOR, assignment: ASSIGNMENT_ID });
  });

  it('keeps the chips of the new assignment when the read of the earlier one ends late', async () => {
    const core = new BatchesCore();
    const release = core.holdFirst('/annotation/list_fields_to_answer');
    const { rerender } = render(page(core, assignmentOf(RECOMMENDED)));
    rerender(page(core, { ...assignmentOf(RECOMMENDED), assignment: 'another-assignment' }));
    await screen.findByRole('list', { name: TAKEN.asks });

    release();
    await act(async () => {
      await Promise.resolve();
    });

    expect(screen.getByRole('list', { name: TAKEN.asks })).toBeInTheDocument();
  });

  it('drops the chips of the assignment that another one replaces', async () => {
    const core = new BatchesCore();
    const { rerender } = render(page(core, assignmentOf(RECOMMENDED)));
    await screen.findByRole('list', { name: TAKEN.asks });
    core.setup.askedFields = [];

    rerender(page(core, { ...assignmentOf(RECOMMENDED), assignment: 'another-assignment' }));

    expect(screen.queryByRole('list', { name: TAKEN.asks })).toBeNull();
    await reads(core, '/annotation/list_fields_to_answer', 2);
  });
});
