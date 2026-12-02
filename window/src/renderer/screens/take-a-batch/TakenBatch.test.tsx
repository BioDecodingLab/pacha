import { cleanup, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';

import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import { ANNOTATOR, ASSIGNMENT_ID, assignmentOf, BatchesCore, RECOMMENDED } from './fixtures.ts';
import { TakenBatch } from './TakenBatch.tsx';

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
