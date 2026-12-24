/** The verdicts on the acts, the warnings and the change of a batch (UC-06 V2, V8 to V10). */

import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it } from 'vitest';

import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import type { OperationInput, OperationPath } from '../../api/local-api.ts';
import type { components } from '../../../shared/api/schema.ts';
import { Batches } from './Batches.tsx';
import { assignmentOf, batchOf, FollowCore } from './follow-fixtures.ts';
import {
  COORDINATOR,
  done,
  HOLDER,
  must,
  refused,
  SPECIES,
  STATION_4,
  STILL,
  uuid,
} from './fixtures.ts';
import { hourOf } from './locks.ts';

type Schemas = components['schemas'];

afterEach(() => {
  window.location.hash = '';
});

// A lock that the screen marks often enough for a test to see it judge a waiting act.
const SOON = { heartbeatMs: 25, clock: STILL.clock };

function show(core: FollowCore, timing = STILL) {
  render(
    <LocalApiProvider api={core}>
      <Batches coordinator={COORDINATOR} timing={timing} />
    </LocalApiProvider>,
  );
  return core;
}

const inputsOf = <P extends OperationPath>(core: FollowCore, path: P): OperationInput<P>[] =>
  core.inner.calls
    .filter((call) => call.path === path)
    .map((call) => call.input as OperationInput<P>);

const codeOf = (number: number): string => `MON25-1002-${String(number).padStart(4, '0')}`;

async function open(number: number, item: string | RegExp): Promise<void> {
  await userEvent.click(
    await screen.findByRole('button', { name: `Acciones de ${codeOf(number)}` }),
  );
  await userEvent.click(await screen.findByRole('menuitem', { name: item }));
}

async function confirm(name: string): Promise<void> {
  await userEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name }));
}

const rowOf = async (number: number): Promise<HTMLElement> =>
  must(
    (await screen.findByText(codeOf(number), { selector: '.batch-list__code > span' })).closest(
      'tr',
    ),
  );

// Lets the screen read the result of a batch twice more, so that what it says of its act has had
// the chance to change.
async function readsAgain(core: FollowCore, number: number): Promise<void> {
  const reads = (): number =>
    inputsOf(core, '/annotation/get_batch_change_result').filter(
      (input) => input.batch === batchOf(number).batch,
    ).length;
  const seen = reads();
  await waitFor(() => {
    expect(reads()).toBeGreaterThan(seen + 1);
  });
}

const cancelledElsewhere = (): Partial<Schemas['BatchChangeResult']> => ({
  batches: [batchOf(3, { state: 'Cancelled' })],
});

// The walks of this file open the menu of a batch, confirm an act and wait for its result. The
// longest takes 1.0 s alone, and the node's parallel checks can slow it past vitest's default of
// 5 s. Rule 10 of docs/testing.md therefore gives each test up to 20 s, so the file's next walk has
// the limit too. The waits keep testing-library's 1 s, and a walk that hangs still fails (D-1119).
const WALK = { timeout: 20_000 };

describe('an act that waits for its stamp (UC-06 V2.2, V6.2, V8.2, V9.4)', WALK, () => {
  const deleteBatch = async (core: FollowCore): Promise<void> => {
    core.result = { counted: false };
    show(core, SOON);
    await open(3, 'Borrar');
    await confirm('Borrar el lote');
  };

  it('says that it waits, and then that it counts, without any other request', async () => {
    const core = new FollowCore();
    await deleteBatch(core);
    expect(await screen.findByText(/Contará cuando tenga su sello de tiempo/)).toBeInTheDocument();
    expect(screen.queryByText(/no hizo el cambio/)).not.toBeInTheDocument();
    const reads = inputsOf(core, '/annotation/list_batches_to_distribute').length;

    core.result = {};

    expect(await screen.findByText(new RegExp(`${codeOf(3)} borrado`))).toBeInTheDocument();
    await waitFor(() => {
      expect(inputsOf(core, '/annotation/list_batches_to_distribute').length).toBeGreaterThan(
        reads,
      );
    });
    expect(screen.queryByText(/sello de tiempo/)).not.toBeInTheDocument();
  });

  it('says which act came first once the core names it', async () => {
    const core = new FollowCore();
    await deleteBatch(core);
    await screen.findByText(/sello de tiempo/);

    core.result = { counted: false, earlier_act: 'cancel' };

    expect(await screen.findByRole('alert')).toHaveTextContent('antes llegó una cancelación');
  });

  it('speaks once of a batch, with its latest act', async () => {
    const core = new FollowCore();
    core.result = { counted: false };
    show(core, SOON);
    const deleteAgain = async (): Promise<void> => {
      await open(3, 'Borrar');
      await confirm('Borrar el lote');
      await screen.findByText(/sello de tiempo/);
    };
    await deleteAgain();
    await deleteAgain();

    expect(screen.getAllByText(/sello de tiempo/)).toHaveLength(1);
  });

  it('says that the act did not go when somebody took the other batch of a merge first', async () => {
    const core = new FollowCore();
    core.result = { counted: false };
    show(core, SOON);
    await open(3, 'Cambiar');
    await userEvent.click(await screen.findByRole('radio', { name: /Unirlo/ }));
    const apply = screen.getByRole('button', { name: 'Aplicar el cambio' });
    await waitFor(() => {
      expect(apply).toBeEnabled();
    });
    await userEvent.click(apply);
    await screen.findByText(/sello de tiempo/);

    core.assignments = [assignmentOf(batchOf(4), { state: 'Issued' })];

    expect(await screen.findByRole('alert')).toHaveTextContent('PACHA no hizo el cambio');
  });

  it('keeps waiting through a read that fails, and tells the verdict after it', async () => {
    const core = new FollowCore();
    core.result = { counted: false };
    show(core, SOON);
    await open(3, 'Borrar');
    core.failingOnceActed.add('/annotation/get_batch_change_result');
    await confirm('Borrar el lote');
    expect(await screen.findByText(/no pudo leer su resultado/)).toBeInTheDocument();

    core.failingOnceActed.clear();
    core.result = {};
    // The list is read with the same operation, so the page shows its failure until that read
    // answers again.
    await waitFor(() => {
      expect(screen.getByText(new RegExp(`${codeOf(3)} borrado`))).toBeInTheDocument();
      expect(screen.getByRole('table')).toBeInTheDocument();
    });
  });

  // Sends the deletion of batch 3 and then that of batch 4, which both wait.
  const deleteTwo = async (core: FollowCore): Promise<void> => {
    await deleteBatch(core);
    await screen.findByText(/sello de tiempo/);
    await open(4, 'Borrar');
    await confirm('Borrar el lote');
    await waitFor(() => {
      expect(screen.getAllByText(/sello de tiempo/)).toHaveLength(2);
    });
  };

  it('stops speaking of an act once she closes its banner', async () => {
    const core = new FollowCore();
    await deleteTwo(core);

    await userEvent.click(
      must(screen.getAllByRole('button', { name: 'Cerrar el aviso' })[0] ?? null),
    );
    core.result = {};

    // Batch 3 is read before batch 4 in each round, so its verdict would show by now.
    expect(await screen.findByText(new RegExp(`${codeOf(4)} borrado`))).toBeInTheDocument();
    expect(screen.queryByText(new RegExp(`${codeOf(3)} borrado`))).not.toBeInTheDocument();
  });

  it('gives a verdict only to the act that it judges', async () => {
    const core = new FollowCore();
    await deleteTwo(core);

    core.results.set(batchOf(4).batch, { counted: true });

    expect(await screen.findByText(new RegExp(`${codeOf(4)} borrado`))).toBeInTheDocument();
    expect(screen.getByText(/sello de tiempo/)).toHaveTextContent(codeOf(3));
  });

  it('refuses a deletion once the batch reads cancelled, and then names the act', async () => {
    const core = new FollowCore();
    await deleteBatch(core);
    await screen.findByText(/sello de tiempo/);

    core.result = { ...cancelledElsewhere(), counted: true };
    expect(await screen.findByRole('alert')).toHaveTextContent(
      `${codeOf(3)}: el lote ya no está abierto`,
    );
    core.result = { ...cancelledElsewhere(), counted: false, earlier_act: 'cancel' };

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('antes llegó una cancelación');
    });
  });

  // Each case gives what the core answers before her cancellation, and then while it waits, with
  // the words that the banner then holds.
  it.each<
    [string, Partial<Schemas['BatchChangeResult']>, Partial<Schemas['BatchChangeResult']>, string]
  >([
    [
      'a hand-back after her freeing lost',
      { counted: false, earlier_act: 'free' },
      { counted: false, earlier_act: 'free', batches: [batchOf(3, { share_complete: 0.25 })] },
      'sello de tiempo',
    ],
    [
      'the loss of the freeing that she sent before it',
      { counted: false },
      { counted: false, earlier_act: 'free' },
      'antes llegó una liberación',
    ],
  ])('says that her cancellation counts after %s', async (_case, before, waiting, words) => {
    const core = new FollowCore();
    core.before = before;
    core.result = waiting;
    show(core, SOON);
    await open(3, 'Cancelar…');
    await userEvent.type(screen.getByLabelText('Motivo'), 'Mal cortado');
    await confirm('Cancelar el lote');
    await readsAgain(core, 3);
    expect(screen.getByText(new RegExp(words))).toBeInTheDocument();

    core.result = { ...cancelledElsewhere(), counted: true };

    expect(await screen.findByText(new RegExp(`${codeOf(3)} cancelado`))).toBeInTheDocument();
    expect(screen.queryByText(new RegExp(words))).not.toBeInTheDocument();
  });

  it.each<[string, Partial<Schemas['BatchChangeResult']>, string]>([
    [
      'lost',
      { counted: false, earlier_act: 'change' },
      'PACHA no hizo el cambio en MON25-1002-0003: antes llegó un cambio.',
    ],
    [
      'counted',
      { batches: [batchOf(3, { sequences: 3, state: 'Cancelled' })], sequences_freed: 2 },
      'MON25-1002-0003 cancelado. Sus 3 secuencias quedan libres.',
    ],
  ])(
    'waits for its own verdict on a second act on a batch, which %s',
    async (_case, judged, words) => {
      const core = new FollowCore([batchOf(3, { sequences: 3 }), batchOf(4)]);
      // Her take-out of 2 sequences counted, and the core answers for it until the next record.
      core.before = { sequences_freed: 2 };
      core.result = { batches: [batchOf(3, { sequences: 3 })], sequences_freed: 2 };
      show(core, SOON);
      await open(3, 'Cancelar…');
      await userEvent.type(screen.getByLabelText('Motivo'), 'Mal cortado');
      await confirm('Cancelar el lote');
      await screen.findByText(/sello de tiempo/);
      await readsAgain(core, 3);
      expect(screen.getByText(/sello de tiempo/)).toBeInTheDocument();

      core.result = judged;

      expect(await screen.findByText(words)).toBeInTheDocument();
    },
  );

  it('lets a later refusal take the place of an act that it showed as done', async () => {
    const core = new FollowCore();
    show(core, SOON);
    await open(3, 'Borrar');
    // The deletion of another coordinator reads like hers until her record arrives.
    await confirm('Borrar el lote');
    await screen.findByText(new RegExp(`${codeOf(3)} borrado`));

    core.result = { counted: false, earlier_act: 'delete' };

    expect(await screen.findByRole('alert')).toHaveTextContent('antes llegó un borrado');
    expect(screen.queryByText(new RegExp(`${codeOf(3)} borrado`))).not.toBeInTheDocument();
  });

  it('keeps the words of a done freeing through later answers', async () => {
    const core = new FollowCore();
    core.result = { sequences_freed: 2 };
    show(core, SOON);
    await open(3, 'Cancelar…');
    await userEvent.click(await screen.findByRole('radio', { name: /nadie ha respondido/ }));
    await userEvent.type(screen.getByLabelText('Motivo'), 'Viaja');
    await confirm('Liberar');
    await screen.findByText(/2 secuencias quedan libres/);

    // Another freeing that counts, and then an answer that says nothing of hers.
    for (const later of [{ sequences_freed: 3 }, { counted: false }]) {
      core.result = later;
      await readsAgain(core, 3);
      expect(screen.getByText(/2 secuencias quedan libres/)).toBeInTheDocument();
    }
  });

  it('keeps the word of a done split once the batches that it made end', async () => {
    const core = new FollowCore();
    show(core, SOON);
    await open(3, 'Cambiar');
    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Aplicar el cambio' })).toBeEnabled();
    });
    await confirm('Aplicar el cambio');
    await screen.findByText('Cambio hecho: LOTE-1, LOTE-2.');

    core.result = { batches: [batchOf(3, { state: 'Deleted' })] };
    await readsAgain(core, 3);

    expect(screen.getByText('Cambio hecho: LOTE-1, LOTE-2.')).toBeInTheDocument();
  });

  it('keeps the word of one act when she sends another', async () => {
    const core = new FollowCore();
    await deleteBatch(core);
    await screen.findByText(/sello de tiempo/);

    await open(4, 'Borrar');
    await confirm('Borrar el lote');

    await waitFor(() => {
      expect(screen.getAllByText(/sello de tiempo/)).toHaveLength(2);
    });
  });
});

describe('the warning of a late answer (UC-06 V8.1)', WALK, () => {
  const free = async (core: FollowCore): Promise<void> => {
    show(core);
    await open(1, 'Cancelar…');
    await userEvent.click(await screen.findByRole('radio', { name: /nadie ha respondido/ }));
    await userEvent.type(screen.getByLabelText('Motivo'), 'Viaja');
  };
  const answered = (over: Partial<Schemas['AssignmentRow']>): FollowCore => {
    const core = new FollowCore();
    core.assignments = [assignmentOf(batchOf(1), { last_answer_on: '2025-06-01', ...over })];
    return core;
  };
  const sentWarnings = (core: FollowCore): boolean[] =>
    inputsOf(core, '/annotation/free_unanswered_sequences').map((i) => i.warning_confirmed);

  it('does not warn when the last answer is older than the notice', async () => {
    const core = answered({ past_notice: true });
    await free(core);
    expect(screen.queryByText(/respondió en este lote hace poco/)).not.toBeInTheDocument();

    await confirm('Liberar');

    expect(sentWarnings(core)).toEqual([false]);
  });

  it('reads the late answers of her batch alone', async () => {
    const core = new FollowCore();
    core.assignments = [assignmentOf(batchOf(2), { last_answer_on: '2025-06-01' })];
    await free(core);

    await confirm('Liberar');

    expect(sentWarnings(core)).toEqual([false]);
  });

  it.each([403, 503])('does not warn of a late answer after a refusal %d', async (status) => {
    const core = answered({ state: 'Reassigned' });
    core.inner.answer('/annotation/free_unanswered_sequences', refused(status));
    await free(core);

    await confirm('Liberar');

    await waitFor(() => {
      expect(within(screen.getByRole('dialog')).getByRole('alert')).toBeInTheDocument();
    });
    expect(screen.queryByText(/hace poco/)).not.toBeInTheDocument();
  });

  it('warns first when somebody answered lately, and only for a freeing', async () => {
    const core = answered({});
    await free(core);
    expect(await screen.findByRole('alert')).toHaveTextContent('respondió en este lote hace poco');

    await userEvent.click(screen.getByRole('radio', { name: /Todo el lote/ }));
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('radio', { name: /nadie ha respondido/ }));
    await confirm('Liberar');

    expect(sentWarnings(core)).toEqual([true]);
  });

  it('warns after the core refuses when only an assignment that is over was answered', async () => {
    const core = answered({ state: 'Reassigned' });
    core.inner.answer('/annotation/free_unanswered_sequences', refused(500));
    await free(core);
    expect(screen.queryByText(/hace poco/)).not.toBeInTheDocument();
    await confirm('Liberar');
    expect(await screen.findByText(/respondió en este lote hace poco/)).toBeInTheDocument();

    core.inner.answer('/annotation/free_unanswered_sequences', done(null));
    await confirm('Liberar');

    expect(sentWarnings(core)).toEqual([false, true]);
  });

  it('waits for the assignments before it frees', async () => {
    const core = new FollowCore();
    show(core);
    await rowOf(1);
    core.stalled.add('/annotation/list_assignments');
    await open(1, 'Cancelar…');
    await userEvent.type(screen.getByLabelText('Motivo'), 'Viaja');
    expect(screen.getByRole('button', { name: 'Cancelar el lote' })).toBeEnabled();

    await userEvent.click(screen.getByRole('radio', { name: /nadie ha respondido/ }));

    expect(screen.getByRole('button', { name: 'Liberar' })).toBeDisabled();
  });

  it('warns after the refusal of the core when it cannot read the assignments', async () => {
    const core = new FollowCore();
    core.failing.add('/annotation/list_assignments');
    core.inner.answer('/annotation/free_unanswered_sequences', refused(500));
    await free(core);

    await userEvent.click(screen.getByRole('button', { name: 'Liberar' }));

    expect(await screen.findByText(/Alguien respondió en este lote/)).toBeInTheDocument();
  });
});

const apply = (): HTMLElement => screen.getByRole('button', { name: 'Aplicar el cambio' });

// Two batches whose days lie apart, and a third that may take or give sequences too.
function apart(
  over: Partial<Schemas['BatchSummary']> = {},
  partner: Partial<Schemas['BatchSummary']> = {},
): FollowCore {
  return new FollowCore([
    batchOf(3, { period: { start: '2025-05-01', end: '2025-05-04' }, ...over }),
    batchOf(4, { period: { start: '2025-05-20', end: '2025-05-31' }, ...partner }),
    batchOf(7, { period: { start: '2025-05-20', end: '2025-05-31' } }),
  ]);
}

async function chooseMove(core: FollowCore, sequences: readonly number[]): Promise<void> {
  show(core);
  await open(3, 'Cambiar');
  await userEvent.click(screen.getByRole('radio', { name: /Mover/ }));
  for (const number of sequences) {
    await userEvent.click(
      await screen.findByRole('checkbox', { name: new RegExp(`RIV03_R1-00${String(number)}`) }),
    );
  }
}

async function send(core: FollowCore): Promise<Schemas['BatchChange']> {
  await waitFor(() => {
    expect(apply()).toBeEnabled();
  });
  await userEvent.click(apply());
  await waitFor(() => {
    expect(inputsOf(core, '/annotation/change_batch')).toHaveLength(1);
  });
  return must(inputsOf(core, '/annotation/change_batch')[0]).change;
}

describe('a move between batches (UC-06 V9)', WALK, () => {
  it('sends the marked sequences from the batch to the one she chose, with her reason', async () => {
    const core = apart();
    await chooseMove(core, [1, 2]);
    await userEvent.selectOptions(screen.getByLabelText('El otro lote'), batchOf(7).batch);
    expect(apply()).toBeDisabled();
    await userEvent.type(screen.getByLabelText('Motivo'), '  Se mezclaron  ');
    const after = await screen.findByRole('region', { name: 'Así quedan' });
    expect(after).toHaveTextContent(`${codeOf(3)}2 secuencias`);
    expect(after).toHaveTextContent(`${codeOf(7)}6 secuencias`);

    const change = await send(core);

    expect(change).toEqual({
      kind: 'Move',
      batches: [batchOf(3).batch, batchOf(7).batch],
      parts: [],
      sequences: [uuid(120, 1), uuid(120, 2)],
      reason: 'Se mezclaron',
      warning_confirmed: false,
    });
    const lock = must(inputsOf(core, '/annotation/lock_partition').at(-1));
    expect(lock.scope.batches).toEqual([batchOf(3).batch, batchOf(7).batch].sort());
    expect(await screen.findByRole('status')).toHaveTextContent('Cambio hecho');
  });

  it('never empties the batch, and needs a reason', async () => {
    const core = apart();
    await chooseMove(core, [1, 2, 3, 4]);
    await userEvent.type(screen.getByLabelText('Motivo'), 'Todas');

    expect(apply()).toBeDisabled();
    expect(screen.queryByRole('region', { name: 'Así quedan' })).not.toBeInTheDocument();
  });

  const crossing = [
    { start: '2025-05-02', end: '2025-05-04' },
    { start: '2025-05-01', end: '2025-05-31' },
  ];

  it('warns first when it makes the days cross, and sends her confirmation', async () => {
    const core = apart();
    core.movedPeriods = crossing;
    await chooseMove(core, [1]);
    await userEvent.type(screen.getByLabelText('Motivo'), 'Es de allá');
    expect(await screen.findByRole('alert')).toHaveTextContent('Las fechas se cruzarán.');

    const change = await send(core);

    expect(change.warning_confirmed).toBe(true);
  });

  it.each([
    ['the days stay apart', {}, {}, []],
    ['the batch was cut by rank', { priority: 2 }, {}, crossing],
    ['the other batch was cut by rank', {}, { priority: 2 }, crossing],
    [
      'the days crossed before',
      { period: { start: '2025-05-01', end: '2025-05-25' } },
      {},
      crossing,
    ],
  ] as const)('does not warn when %s', async (_case, over, partner, moved) => {
    const core = apart(over, partner);
    core.movedPeriods = moved;
    await chooseMove(core, [1]);
    await userEvent.type(screen.getByLabelText('Motivo'), 'Es de allá');

    const change = await send(core);

    expect(change.warning_confirmed).toBe(false);
  });

  it('lists the sequences of the batch in the order of the camera, in its own survey', async () => {
    const core = apart();
    await chooseMove(core, []);

    const listing = must(inputsOf(core, '/annotation/get_sequence_listing')[0]);
    expect(listing.order).toBe('CameraOrder');
    expect(listing.scope.surveys).toEqual([batchOf(3).survey]);
    expect(listing.filters.batch).toBe(batchOf(3).batch);
  });

  it('filters by day or night, and forgets the start of a stretch with the tab', async () => {
    const core = apart();
    await chooseMove(core, [1]);
    expect(screen.getByRole('radio', { name: 'De día · 1' })).toBeInTheDocument();

    await userEvent.click(screen.getByRole('radio', { name: 'De noche · 3' }));
    expect(screen.queryByRole('checkbox', { name: /RIV03_R1-004/ })).not.toBeInTheDocument();
    const user = userEvent.setup();
    await user.keyboard('{Shift>}');
    await user.click(screen.getByRole('checkbox', { name: /RIV03_R1-003/ }));
    await user.keyboard('{/Shift}');

    expect(screen.getByRole('checkbox', { name: /RIV03_R1-002/ })).not.toBeChecked();
    await userEvent.click(screen.getByRole('checkbox', { name: 'Marcar las 3' }));
    expect(screen.getByText('3 marcadas')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('checkbox', { name: 'Marcar las 3' }));
    expect(screen.getByText('0 marcadas')).toBeInTheDocument();
  });

  it('says that it could not read the sequences', async () => {
    const core = apart();
    core.failing.add('/annotation/get_sequence_listing');
    core.inner.answer('/annotation/get_sequence_listing', refused(500));
    await chooseMove(core, []);

    expect(await screen.findByRole('alert')).toHaveTextContent('no pudo leer las secuencias');
  });
});

describe('the other changes of a batch (UC-06 V9)', WALK, () => {
  it('keeps waiting on a split when somebody takes another batch', async () => {
    const core = new FollowCore();
    core.result = { counted: false };
    show(core, SOON);
    await open(3, 'Cambiar');
    await waitFor(() => {
      expect(apply()).toBeEnabled();
    });
    await userEvent.click(apply());
    await screen.findByText(/sello de tiempo/);

    core.assignments = [assignmentOf(batchOf(4), { state: 'Issued' })];
    await readsAgain(core, 3);

    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('splits into two parts in the order of the camera, with no reason', async () => {
    const core = apart();
    show(core);
    await open(3, 'Cambiar');

    const change = await send(core);

    expect(change.parts).toEqual([
      { sequences: [uuid(120, 1), uuid(120, 2)] },
      { sequences: [uuid(120, 3), uuid(120, 4)] },
    ]);
    expect(change.reason).toBeNull();
  });

  it('forgets the marked sequences when she picks another change', async () => {
    await chooseMove(apart(), [1]);

    await userEvent.click(screen.getByRole('radio', { name: /Dividirlo/ }));
    await userEvent.click(screen.getByRole('radio', { name: /Mover/ }));

    expect(screen.getByText('0 marcadas')).toBeInTheDocument();
  });

  it('holds a review batch with a lock of its kind', async () => {
    const review = batchOf(5, { kind: 'Review' });
    const core = new FollowCore([review]);
    show(core);

    await open(5, 'Cambiar');

    await waitFor(() => {
      expect(inputsOf(core, '/annotation/lock_partition')[0]?.scope.kind).toBe('Review');
    });
  });

  it('gives the focus back to the menu when she leaves', async () => {
    show(apart());
    await open(3, 'Cambiar');

    await confirm('Dejarlo como está');

    await waitFor(() => {
      expect(screen.getByRole('button', { name: `Acciones de ${codeOf(3)}` })).toHaveFocus();
    });
  });

  it('says whose lock it is, since when, what was asked and what both share (E3)', async () => {
    const core = apart();
    const asked: Schemas['PartitionScope'] = {
      kind: 'Annotation',
      level: 'Batches',
      batches: [batchOf(3).batch],
      survey: null,
      stations: [],
      deployments: [],
      prioritised_set: null,
    };
    core.inner.answer('/annotation/lock_partition', refused(409, 'LevelLocked')).answer(
      '/annotation/get_lock_conflict',
      done({
        holder: HOLDER,
        since: '2026-11-02T14:00:00Z',
        asked_for: { ...asked, batches: [batchOf(3).batch, batchOf(4).batch] },
        shared_levels: [asked],
        asked_fields: [SPECIES],
      }),
    );
    show(core);

    await open(3, 'Cambiar');

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(
        `Pilar Rivas tiene reservado lo que compartes: el lote ${codeOf(3)}. Pidió los lotes ${codeOf(3)} y ${codeOf(4)} desde las ${hourOf('2026-11-02T14:00:00Z')}.`,
      );
    });
  });

  it('words a lock over stations by their codes (E3)', async () => {
    const core = apart();
    const level: Schemas['PartitionScope'] = {
      kind: 'Annotation',
      level: 'Stations',
      batches: [],
      survey: null,
      stations: [STATION_4],
      deployments: [],
      prioritised_set: null,
    };
    core.inner.answer('/annotation/lock_partition', refused(409, 'LevelLocked')).answer(
      '/annotation/get_lock_conflict',
      done({
        holder: HOLDER,
        since: '2026-11-02T14:00:00Z',
        asked_for: level,
        shared_levels: [level],
        asked_fields: [],
      }),
    );
    show(core);

    await open(3, 'Cambiar');

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(
        'compartes: la estación RIV04. Pidió la estación RIV04 desde',
      );
    });
  });

  it.each([
    ['the lock', '/annotation/lock_partition', 'no pudo reservar las secuencias'],
    ['the preview', '/annotation/list_batches_after_change', 'no pudo completar el pedido'],
  ] as const)('says that %s failed, and applies nothing', async (_case, path, words) => {
    const core = apart();
    core.failing.add(path);
    core.inner.answer(path, refused(500));
    show(core);

    await open(3, 'Cambiar');

    expect(await screen.findByRole('alert')).toHaveTextContent(words);
    expect(apply()).toBeDisabled();
  });

  it.each([
    [403, 'Solo la coordinación cambia, borra o cancela lotes.'],
    [404, 'El lote ya no existe.'],
    [501, 'PACHA todavía no puede hacer este cambio.'],
    [500, 'puede que alguien ya haya tomado el lote'],
    [503, 'no pudo escribir en el almacén'],
  ])('words a refusal %d of the change for the act', async (status, words) => {
    const core = apart();
    core.inner.answer('/annotation/change_batch', refused(status));
    show(core);
    await open(3, 'Cambiar');
    await waitFor(() => {
      expect(apply()).toBeEnabled();
    });

    await userEvent.click(apply());

    expect(await screen.findByRole('alert')).toHaveTextContent(words);
    expect(apply()).not.toHaveAttribute('aria-busy');
  });

  it('does not say that somebody took the batch when the core does not answer', async () => {
    const core = apart();
    core.inner.answer('/annotation/change_batch', { outcome: 'core-unavailable' });
    show(core);
    await open(3, 'Cambiar');
    await waitFor(() => {
      expect(apply()).toBeEnabled();
    });

    await userEvent.click(apply());

    expect(await screen.findByRole('alert')).toHaveTextContent('El núcleo de PACHA no responde');
    expect(screen.getByRole('alert')).not.toHaveTextContent('alguien');
  });
});

describe('who holds a batch (frame 52:2737)', WALK, () => {
  it('shows the count of one holder and the state of each of two', async () => {
    show(new FollowCore());

    expect(await rowOf(2)).toHaveTextContent('Pilar Rivas · 2 de 4Asignación en curso');
    expect(await rowOf(1)).toHaveTextContent(
      'Pilar Rivas y Teo LaraPilar Rivas en curso · Teo Lara emitida',
    );
    expect(await rowOf(3)).toHaveTextContent('Nadie lo tieneSin respuestas todavía');
  });

  it('still names the holder of a batch when the core cannot list the assignments', async () => {
    const core = new FollowCore();
    core.inner.answer('/annotation/list_assignments', refused(500));
    core.failing.add('/annotation/list_assignments');
    show(core);

    expect(await rowOf(2)).toHaveTextContent('Pilar Rivas');
    expect(await rowOf(2)).not.toHaveTextContent('Nadie lo tiene');
  });

  it('calls an assignment that is only issued «emitida»', async () => {
    const core = new FollowCore();
    core.assignments = [assignmentOf(batchOf(3, { holders: [HOLDER] }), { state: 'Issued' })];
    show(core);

    expect(await rowOf(3)).toHaveTextContent('Asignación emitida');
  });

  it('greys out the change and the deletion of a batch that an assignment answered', async () => {
    const core = new FollowCore();
    core.assignments = [
      assignmentOf(batchOf(3), { state: 'Handed back', progress: { answered: 1, total: 4 } }),
    ];
    show(core);
    expect(await rowOf(3)).not.toHaveTextContent('Sin respuestas todavía');
    // A closed assignment holds nothing.
    expect(await rowOf(3)).toHaveTextContent('Nadie lo tiene');

    await userEvent.click(screen.getByRole('button', { name: `Acciones de ${codeOf(3)}` }));

    expect(screen.getByRole('menuitem', { name: /^Borrar/ })).toHaveAttribute('data-disabled');
    expect(screen.getByRole('menuitem', { name: /^Cambiar/ })).toHaveAttribute('data-disabled');
  });
});

describe('the rows of the list (UC-06 main.4)', WALK, () => {
  it('shows the rank, several cameras, a batch without boxes and a mostly night one', async () => {
    const cameras = [uuid(5, 3), uuid(5, 4)];
    show(
      new FollowCore([
        batchOf(1, { priority: 12, cameras, carries_proposals: false, night_share: 0.91 }),
        batchOf(2, { night_share: 0.5 }),
      ]),
    );

    const row = await rowOf(1);
    expect(within(row).getByText('rango 12').tagName).toBe('STRONG');
    expect(row).toHaveTextContent('Varias');
    expect(row).toHaveTextContent('Sin cajas');
    expect(within(row).getByText('91 % noche').closest('.badge')).toHaveClass('badge--violet');
    expect((await screen.findByText('50 % noche')).closest('.badge')).toHaveClass('badge--info');
    expect(screen.getByText(/^Monitoreo 2025 · 2 lotes/)).toBeInTheDocument();
  });

  it('names no survey when its batches come from several', async () => {
    show(new FollowCore([batchOf(1), batchOf(2, { survey: uuid(2, 9) })]));

    expect(await screen.findByText(/^2 lotes:/)).toBeInTheDocument();
  });

  it.each([
    ['Campaña', 'Monitoreo 2025', '1–1 de 1 lote'],
    ['Dificultad', 'Media', '1–1 de 1 lote'],
    ['Quién lo tiene', 'Teo Lara', '1–1 de 1 lote'],
  ])('narrows the rows by the filter «%s»', async (filter, option, count) => {
    show(
      new FollowCore([
        batchOf(1, { difficulty: 0.5, holders: [uuid(1, 3)] }),
        batchOf(2, { survey: uuid(2, 9) }),
      ]),
    );
    await rowOf(1);

    await userEvent.click(screen.getByRole('button', { name: new RegExp(`^${filter}`) }));
    await userEvent.click(
      await screen.findByRole('menuitemcheckbox', { name: new RegExp(option) }),
    );

    expect(screen.getByText(count)).toBeInTheDocument();
  });

  it('keeps the rows while it reads them again', async () => {
    const core = new FollowCore();
    show(core);
    await open(3, 'Borrar');
    core.stalled.add('/annotation/list_batches_to_distribute');

    await confirm('Borrar el lote');

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    });
    expect(await rowOf(1)).toBeInTheDocument();
  });

  it('sends an act once on a second press', async () => {
    const core = new FollowCore();
    core.stalled.add('/annotation/delete_batch');
    show(core);
    await open(3, 'Borrar');

    await userEvent.dblClick(
      within(screen.getByRole('dialog')).getByRole('button', { name: 'Borrar el lote' }),
    );

    expect(inputsOf(core, '/annotation/delete_batch')).toHaveLength(1);
  });

  it('keeps the rows it could read and counts the one it could not', async () => {
    const core = new FollowCore([batchOf(1)]);
    const listed = core.call.bind(core);
    core.batches = [batchOf(1), batchOf(2)];
    core.call = async (path, input) =>
      path === '/annotation/get_batch_change_result' &&
      'batch' in input &&
      input.batch === batchOf(2).batch
        ? refused(500)
        : listed(path, input);
    show(core);

    expect(await rowOf(1)).toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent('no pudo leer 1 lote');
  });

  it('says that more than 50 doubts wait, when that is why it reminds her (V5.1)', async () => {
    const core = new FollowCore();
    core.inner.answer(
      '/annotation/get_review_reminder',
      done({ fields_waiting: 59, longest_wait: 'P1D' }),
    );
    show(core);

    await userEvent.click(await screen.findByRole('button', { name: 'Hacer lotes de revisión' }));

    expect(await screen.findByText(/PACHA te lo recordó: 59 campos/)).toHaveTextContent(
      'más de 50',
    );
  });

  it('forgets the sentence of a reminder once she is back from it', async () => {
    const core = new FollowCore();
    core.inner.answer(
      '/annotation/get_review_reminder',
      done({ fields_waiting: 12, longest_wait: 'P4D' }),
    );
    show(core);
    await userEvent.click(await screen.findByRole('button', { name: 'Hacer lotes de revisión' }));
    expect(await screen.findByText(/PACHA te lo recordó: 12 campos/)).not.toHaveTextContent(
      'más de 50',
    );
    await userEvent.click(screen.getByRole('button', { name: 'Abandonar' }));

    await userEvent.click(await screen.findByRole('button', { name: 'Partir en lotes' }));

    expect(await screen.findByRole('radio', { name: 'De anotación' })).toBeChecked();
    expect(screen.queryByText(/PACHA te lo recordó/)).not.toBeInTheDocument();
  });

  it('says when the reminder of reopened fields cannot be read', async () => {
    const core = new FollowCore();
    core.inner.answer('/annotation/get_reopened_fields_reminder', refused(500));
    show(core);

    expect(await screen.findByText('PACHA no pudo leer los recordatorios.')).toBeInTheDocument();
  });

  it('tells one holder alone that a cancellation reaches them', async () => {
    show(new FollowCore());

    await open(2, 'Cancelar…');

    expect(await screen.findByRole('dialog')).toHaveTextContent('Pilar Rivas lo sabrá al momento');
  });
});
