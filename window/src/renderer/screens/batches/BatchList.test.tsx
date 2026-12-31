import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it } from 'vitest';

import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import type { OperationInput, OperationPath } from '../../api/local-api.ts';
import { UUID_VERSION_7 } from '../../testing/uuid-version-7.ts';
import { Batches } from './Batches.tsx';
import { assignmentOf, batchOf, FollowCore, FOLLOWED } from './follow-fixtures.ts';
import {
  BEHAVIOUR,
  COORDINATOR,
  COUNT,
  done,
  HOLDER,
  must,
  NEST,
  refused,
  SPECIES,
  STATION_4,
  STILL,
  SURVEY,
  uuid,
} from './fixtures.ts';
import { LANDING } from './texts.ts';

afterEach(() => {
  window.location.hash = '';
});

function show(core: FollowCore = new FollowCore()) {
  render(
    <LocalApiProvider api={core}>
      <Batches coordinator={COORDINATOR} timing={STILL} />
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

const rowOf = async (number: number): Promise<HTMLElement> => {
  const code = await screen.findByText(codeOf(number), {
    exact: false,
    selector: '.batch-list__code > span',
  });
  return must(code.closest('tr'));
};

describe('the list of batches (UC-06 main.4)', () => {
  it('shows each batch with its progress, its holders and what is missing', async () => {
    show();

    const held = await rowOf(1);
    expect(held).toHaveTextContent('2 de 4');
    expect(held).toHaveTextContent('8 respuestas');
    expect(held).toHaveTextContent('unos 12 min');
    expect(held).toHaveTextContent('1–31 may 2025');
    expect(await rowOf(3)).toHaveTextContent('Nadie lo tiene');
    const review = await rowOf(5);
    expect(review).toHaveTextContent('2 dudas en 2 secuencias');
    expect(review).toHaveTextContent('Especie2 dudas');
    expect(review).toHaveTextContent('—');
    const complete = await rowOf(6);
    expect(complete).toHaveTextContent('Completo');
    expect(complete).toHaveTextContent('Nada');
  });

  it('says why a held batch cannot be changed or deleted, and offers only to cancel it', async () => {
    show();

    await userEvent.click(await screen.findByRole('button', { name: `Acciones de ${codeOf(2)}` }));

    const change = await screen.findByRole('menuitem', { name: /^Cambiar/ });
    expect(change).toHaveAttribute('data-disabled');
    expect(change).toHaveTextContent('para rehacerlo, cancélalo');
    expect(screen.getByRole('menuitem', { name: /^Borrar/ })).toHaveAttribute('data-disabled');
    expect(screen.getByRole('menuitem', { name: 'Cancelar…' })).not.toHaveAttribute(
      'data-disabled',
    );
  });

  it('narrows the rows by the search and says when none passes', async () => {
    show();
    await rowOf(1);

    await userEvent.type(screen.getByRole('searchbox'), codeOf(3));
    expect(screen.getByText('1–1 de 1 lote')).toBeInTheDocument();

    await userEvent.type(screen.getByRole('searchbox'), 'x');
    expect(screen.getByText('Ningún lote cumple los filtros.')).toBeInTheDocument();
  });

  it('keeps only the rows that need her with the attention filter', async () => {
    const core = new FollowCore();
    core.figures.set(FOLLOWED[1]?.batch ?? '', {
      silent_assignments: [{ assignment: 'a', batch: 'b', person: HOLDER, since: '2026-09-28' }],
    });
    show(core);
    await rowOf(1);

    await userEvent.click(screen.getByRole('button', { name: 'Necesitan atención' }));

    expect(screen.getByText('1–1 de 1 lote')).toBeInTheDocument();
    expect(await rowOf(2)).toHaveTextContent('Pilar Rivas sin responder desde el 28 sep 2026');
  });

  it('counts as needing her a held-off batch and one with a field that stays open', async () => {
    const core = new FollowCore();
    core.figures.set(FOLLOWED[2]?.batch ?? '', { open_fields: [SPECIES] });
    core.figures.set(FOLLOWED[3]?.batch ?? '', {
      held_off: { by: HOLDER, note: null } as never,
    });
    show(core);
    await rowOf(1);

    await userEvent.click(screen.getByRole('button', { name: 'Necesitan atención' }));

    expect(screen.getByText('1–2 de 2 lotes')).toBeInTheDocument();
    expect(await rowOf(3)).toHaveTextContent('1 campo espera a otra persona');
  });

  it('opens what is missing of a batch', async () => {
    const core = show();

    await open(1, /Ver el avance/);

    expect(await screen.findByRole('dialog')).toHaveTextContent(`Lo que falta de ${codeOf(1)}`);
    expect(inputsOf(core, '/annotation/list_waiting_sequences')).toHaveLength(1);
  });
});

describe('the pages of a long list', () => {
  it('goes back to the first page when she changes a filter', async () => {
    const core = new FollowCore(Array.from({ length: 25 }, (_, index) => batchOf(index + 1)));
    show(core);
    await userEvent.click(await screen.findByRole('button', { name: 'Página 2' }));
    expect(screen.getByText('11–20 de 25 lotes')).toBeInTheDocument();

    await userEvent.type(screen.getByRole('searchbox', { name: 'Buscar lote o cámara' }), 'MON');

    expect(screen.getByText('1–10 de 25 lotes')).toBeInTheDocument();
  });
});

describe('deleting a batch (UC-06 V2)', () => {
  it('deletes it, says its sequences are free and reads the list again', async () => {
    const core = show();
    await open(3, 'Borrar');
    const before = inputsOf(core, '/annotation/list_batches_to_distribute').length;

    await userEvent.click(await screen.findByRole('button', { name: 'Borrar el lote' }));

    expect(await screen.findByRole('status', { name: '' })).toHaveTextContent(
      `${codeOf(3)} borrado. Sus 4 secuencias quedan libres.`,
    );
    expect(inputsOf(core, '/annotation/delete_batch')).toEqual([
      { coordinator: COORDINATOR, batch: FOLLOWED[2]?.batch },
    ]);
    await waitFor(() => {
      expect(inputsOf(core, '/annotation/list_batches_to_distribute').length).toBeGreaterThan(
        before,
      );
    });
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('keeps the word of the act when the act leaves no open batch', async () => {
    const core = show(new FollowCore([batchOf(3)]));
    await open(3, 'Borrar');
    // The core stops listing the batch once the deletion reaches it, and still gives it deleted.
    core.result = { batches: [batchOf(3, { state: 'Deleted' })] };
    const answer = core.call.bind(core);
    core.call = async (path, input) => {
      const answered = await answer(path, input);
      if (path === '/annotation/delete_batch') {
        core.batches = [];
      }
      return answered;
    };

    await userEvent.click(await screen.findByRole('button', { name: 'Borrar el lote' }));

    expect(
      await screen.findByRole('heading', { name: 'Todavía no hay lotes' }),
    ).toBeInTheDocument();
    expect(screen.getByRole('status', { name: '' })).toHaveTextContent(`${codeOf(3)} borrado.`);
  });

  it('says that the result of the act is unknown when the core cannot give it', async () => {
    const core = show();
    await open(3, 'Borrar');
    core.failingOnceActed.add('/annotation/get_batch_change_result');

    await userEvent.click(await screen.findByRole('button', { name: 'Borrar el lote' }));

    expect(await screen.findByRole('button', { name: 'Volver a intentar' })).toBeInTheDocument();
    expect(screen.getByText(/no pudo leer su resultado/)).toHaveTextContent(codeOf(3));
    expect(screen.queryByRole('heading', { name: 'Todavía no hay lotes' })).not.toBeInTheDocument();
  });

  it('words one sequence in the singular', async () => {
    show(new FollowCore([batchOf(3, { sequences: 1 }), batchOf(4)]));

    await open(3, 'Borrar');

    expect(await screen.findByRole('dialog')).toHaveTextContent('Su secuencia queda libre');
    await userEvent.click(screen.getByRole('button', { name: 'Borrar el lote' }));
    expect(await screen.findByRole('status', { name: '' })).toHaveTextContent(
      `${codeOf(3)} borrado. Su secuencia queda libre.`,
    );
  });

  it('says which act came first when hers did not count (V2.2)', async () => {
    const core = new FollowCore();
    core.result = { counted: false, earlier_act: 'cancel' };
    show(core);
    await open(3, 'Borrar');

    await userEvent.click(await screen.findByRole('button', { name: 'Borrar el lote' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('antes llegó una cancelación');
  });

  it('sends no act when the core cannot give the batch as it stands before it', async () => {
    const core = show();
    await open(3, 'Borrar');
    core.failing.add('/annotation/get_batch_change_result');
    core.inner.answer('/annotation/get_batch_change_result', { outcome: 'core-unavailable' });

    await userEvent.click(await screen.findByRole('button', { name: 'Borrar el lote' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('El núcleo de PACHA no responde');
    expect(inputsOf(core, '/annotation/delete_batch')).toEqual([]);
  });

  it('keeps the dialog open with the reason when the core refuses', async () => {
    const core = new FollowCore();
    core.inner.answer('/annotation/delete_batch', refused(500));
    show(core);
    await open(3, 'Borrar');

    await userEvent.click(await screen.findByRole('button', { name: 'Borrar el lote' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('puede que alguien ya haya tomado');
    expect(screen.getByRole('dialog')).toBeInTheDocument();
  });

  it('leaves the batch with «Volver» and gives the focus back to the menu', async () => {
    const core = show();
    await open(3, 'Borrar');

    await userEvent.click(must((await screen.findAllByRole('button', { name: 'Volver' }))[0]));

    expect(inputsOf(core, '/annotation/delete_batch')).toEqual([]);
    expect(screen.getByRole('button', { name: `Acciones de ${codeOf(3)}` })).toHaveFocus();
  });
});

describe('cancelling a batch (UC-06 V6, V8)', () => {
  it('keeps the answers unless she discards them, and asks for a reason first', async () => {
    const core = new FollowCore();
    core.result = { answers_discarded: 5, fields_reopened: 2 };
    show(core);
    await open(1, 'Cancelar…');
    const confirm = await screen.findByRole('button', { name: 'Cancelar el lote' });
    expect(confirm).toBeDisabled();
    expect(screen.getByRole('dialog')).toHaveTextContent('Pilar Rivas y Teo Lara lo sabrán');
    expect(screen.getByRole('radio', { name: /Conservarlas/ })).toBeChecked();

    await userEvent.click(screen.getByRole('radio', { name: /Descartarlas/ }));
    await userEvent.type(screen.getByLabelText('Motivo'), ' Cámara mal ');
    await userEvent.click(confirm);

    expect(await screen.findByRole('status', { name: '' })).toHaveTextContent(
      `${codeOf(1)} cancelado. Sus 4 secuencias quedan libres. 5 respuestas descartadas; 2 campos vuelven a abrirse.`,
    );
    expect(inputsOf(core, '/annotation/cancel_batch')).toEqual([
      {
        coordinator: COORDINATOR,
        batch: FOLLOWED[0]?.batch,
        answers: 'Discard',
        reason: 'Cámara mal',
      },
    ]);
  });

  it('frees only the unanswered sequences, with its warning and no question on the answers', async () => {
    const core = new FollowCore();
    // She took 2 sequences out of the batch before, and the core counts them in its total.
    core.before = { sequences_freed: 2 };
    core.result = { sequences_freed: 4 };
    core.assignments = [assignmentOf(must(FOLLOWED[0]), { last_answer_on: '2025-06-01' })];
    show(core);
    await open(1, 'Cancelar…');

    await userEvent.click(await screen.findByRole('radio', { name: /nadie ha respondido/ }));
    expect(screen.queryByRole('radio', { name: /Conservarlas/ })).not.toBeInTheDocument();
    expect(await screen.findByRole('alert')).toHaveTextContent('Lo que llegue tarde');
    await userEvent.type(screen.getByLabelText('Motivo'), 'Viaja');
    await userEvent.click(screen.getByRole('button', { name: 'Liberar' }));

    expect(await screen.findByRole('status', { name: '' })).toHaveTextContent(
      `2 secuencias quedan libres. ${codeOf(1)} sigue abierto`,
    );
    expect(inputsOf(core, '/annotation/free_unanswered_sequences')).toEqual([
      {
        coordinator: COORDINATOR,
        batch: FOLLOWED[0]?.batch,
        reason: 'Viaja',
        warning_confirmed: true,
      },
    ]);
  });

  it('says that the batch is cancelled when nobody had answered any sequence (V8.2)', async () => {
    const core = show();
    await open(3, 'Cancelar…');
    core.result = { batches: [batchOf(3, { state: 'Cancelled' })] };
    await userEvent.click(await screen.findByRole('radio', { name: /nadie ha respondido/ }));
    await userEvent.type(screen.getByLabelText('Motivo'), 'Viaja');

    await userEvent.click(screen.getByRole('button', { name: 'Liberar' }));

    expect(await screen.findByRole('status', { name: '' })).toHaveTextContent(
      'Nadie había respondido ninguna secuencia',
    );
  });

  it('cancels a review batch whole, since only annotation batches free sequences', async () => {
    show();

    await open(5, 'Cancelar…');

    expect(await screen.findByRole('dialog')).toHaveTextContent('Nadie lo tiene ahora.');
    expect(screen.queryByRole('radio', { name: /nadie ha respondido/ })).not.toBeInTheDocument();
  });
});

describe('discarding the answers of a complete batch (UC-06 V10)', () => {
  it('discards them with her reason and says what reopened', async () => {
    const core = new FollowCore();
    core.result = { answers_discarded: 8, fields_reopened: 4 };
    show(core);
    await open(6, 'Descartar las respuestas…');
    expect(await screen.findByRole('button', { name: 'Descartar las respuestas' })).toBeDisabled();

    await userEvent.type(screen.getByLabelText('Motivo'), 'Mal uso');
    await userEvent.click(screen.getByRole('button', { name: 'Descartar las respuestas' }));

    const word = await screen.findByRole('status', { name: '' });
    expect(word).toHaveTextContent('8 respuestas descartadas; 4 campos vuelven a abrirse.');
    expect(word).not.toHaveTextContent('libre');
    expect(inputsOf(core, '/annotation/discard_batch_answers')).toEqual([
      { coordinator: COORDINATOR, batch: FOLLOWED[5]?.batch, reason: 'Mal uso' },
    ]);
  });
});

describe('changing a batch that nobody holds (UC-06 V9)', () => {
  const apply = () => screen.getByRole('button', { name: 'Aplicar el cambio' });

  it('holds the batch, previews the split and applies it in camera order', async () => {
    const core = show();
    await open(3, 'Cambiar');

    expect(await screen.findByText('Lote nuevo 1 · RIV03_R1')).toBeInTheDocument();
    await waitFor(() => {
      expect(apply()).toBeEnabled();
    });
    await userEvent.click(apply());

    const [lock] = inputsOf(core, '/annotation/lock_partition');
    expect(lock?.scope).toMatchObject({ level: 'Batches', batches: [FOLLOWED[2]?.batch] });
    const [sent] = inputsOf(core, '/annotation/change_batch');
    expect(sent?.lock).toBe(lock?.lock);
    expect(sent?.change.kind).toBe('Split');
    const listing = inputsOf(core, '/annotation/get_sequence_listing')[0];
    expect(listing?.filters.batch).toBe(FOLLOWED[2]?.batch);
    const [first, second] = sent?.change.parts ?? [];
    expect((first?.sequences.length ?? 0) - (second?.sequences.length ?? 0)).toBeLessThanOrEqual(1);
    expect(await screen.findByRole('status', { name: '' })).toHaveTextContent('Cambio hecho');
    await waitFor(() => {
      expect(inputsOf(core, '/annotation/abandon_partition')).toEqual([
        { coordinator: COORDINATOR, lock: lock?.lock },
      ]);
    });
  });

  it('names the lock of a change with a UUID version 7 too (D-580)', async () => {
    const core = show();
    await open(3, 'Cambiar');

    await waitFor(() => {
      expect(inputsOf(core, '/annotation/lock_partition')[0]?.lock).toMatch(UUID_VERSION_7);
    });
  });

  it('merges with another unheld batch and holds both', async () => {
    const core = show();
    await open(3, 'Cambiar');

    await userEvent.click(await screen.findByRole('radio', { name: /Unirlo/ }));
    await waitFor(() => {
      expect(apply()).toBeEnabled();
    });
    await userEvent.click(apply());

    expect(inputsOf(core, '/annotation/change_batch')[0]?.change).toMatchObject({
      kind: 'Merge',
      batches: [FOLLOWED[2]?.batch, FOLLOWED[3]?.batch],
      parts: [],
    });
    expect(inputsOf(core, '/annotation/lock_partition').at(-1)?.scope.batches).toEqual(
      [FOLLOWED[2]?.batch, FOLLOWED[3]?.batch].sort(),
    );
  });

  // The first checkbox marks every sequence shown, and the others mark one each.
  async function openTakeOut(core: FollowCore = new FollowCore()): Promise<HTMLElement[]> {
    show(core);
    await open(3, 'Cambiar');
    await userEvent.click(await screen.findByRole('radio', { name: /Sacar secuencias/ }));
    await userEvent.click(screen.getByRole('button', { name: 'Elegir las secuencias' }));
    return screen.findAllByRole('checkbox');
  }

  it('takes out marked sequences with a reason, never all of them', async () => {
    const core = new FollowCore();
    const boxes = await openTakeOut(core);
    const confirm = () => screen.getByRole('button', { name: /^Sacar \d+ secuencia/ });

    await userEvent.click(must(boxes[1]));
    expect(confirm()).toBeDisabled();
    await userEvent.type(screen.getByLabelText('Motivo'), 'Repetidas');
    await waitFor(() => {
      expect(confirm()).toBeEnabled();
    });
    await userEvent.click(screen.getByRole('checkbox', { name: 'Marcar las 4' }));
    expect(confirm()).toBeDisabled();
    await userEvent.click(must(boxes[2]));
    await waitFor(() => {
      expect(confirm()).toBeEnabled();
    });
    await userEvent.click(confirm());

    const [sent] = inputsOf(core, '/annotation/change_batch');
    expect(sent?.change).toMatchObject({ kind: 'TakeOut', reason: 'Repetidas' });
    expect(sent?.change.sequences.length).toBe(boxes.length - 2);
  });

  it('marks a stretch with the shift key', async () => {
    const boxes = await openTakeOut();
    const user = userEvent.setup();

    await user.click(must(boxes[2]));
    await user.keyboard('{Shift>}');
    await user.click(must(boxes[4]));
    await user.keyboard('{/Shift}');

    expect(screen.getByRole('status', { name: '' })).toHaveTextContent('3 marcadas');
  });

  it('shows each sequence with its light and what a model proposed', async () => {
    await openTakeOut();

    const lines = screen.getAllByRole('listitem').map((line) => line.textContent);
    expect(lines).toContain('RIV03_R1-0022 may · de nocheoso andino 0,91');
    expect(lines).toContain('RIV03_R1-0044 may · de díaoso andino 0,91');
    expect(screen.getByRole('radio', { name: 'De noche · 3' })).toBeInTheDocument();
  });

  it('calls no sequence by day or night when the core cannot list the nights', async () => {
    const core = new FollowCore();
    core.nightsUnknown = true;

    await openTakeOut(core);

    expect(screen.queryByRole('radio', { name: /^De noche/ })).not.toBeInTheDocument();
    expect(screen.getByRole('dialog')).not.toHaveTextContent('de día');
  });

  it('goes back from the sequences to the choices with «Volver»', async () => {
    await openTakeOut();

    await userEvent.click(screen.getByRole('button', { name: 'Volver' }));

    expect(screen.getByRole('radio', { name: /Sacar secuencias/ })).toBeChecked();
    expect(screen.queryByRole('checkbox')).not.toBeInTheDocument();
  });

  it('names both batches that a merge ends', async () => {
    show();
    await open(3, 'Cambiar');

    await userEvent.click(await screen.findByRole('radio', { name: /Unirlo/ }));

    expect(
      await screen.findByText(`${codeOf(3)} y ${codeOf(4)} terminan`, { exact: false }),
    ).toBeInTheDocument();
  });

  it('says who holds the sequences and keeps the change from being applied (E3)', async () => {
    const core = new FollowCore();
    core.inner.answer(
      '/annotation/lock_partition',
      refused(409, 'LevelLockedByAnotherCoordinator'),
    );
    show(core);

    await open(3, 'Cambiar');

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Otra coordinadora tiene estas secuencias reservadas.',
    );
    expect(apply()).toBeDisabled();
  });

  it('says that nothing changed when her lock lapsed before she applied (E6)', async () => {
    const core = new FollowCore();
    core.inner.answer('/annotation/change_batch', refused(409, 'PartitionLockLapsed'));
    show(core);
    await open(3, 'Cambiar');
    await waitFor(() => {
      expect(apply()).toBeEnabled();
    });

    await userEvent.click(apply());

    expect(await screen.findByRole('alert')).toHaveTextContent('Tu reserva venció');
    expect(screen.getByRole('dialog')).toBeInTheDocument();
  });

  it('offers only to split or merge a review batch', async () => {
    const review = must(FOLLOWED[4]);
    const other = batchOf(7);
    show(new FollowCore([review, { ...review, batch: other.batch, code: other.code }]));

    await open(5, 'Cambiar');

    expect(await screen.findByRole('radio', { name: /Unirlo/ })).toBeEnabled();
    expect(screen.getByRole('radio', { name: /Mover/ })).toBeDisabled();
    expect(screen.getByRole('radio', { name: /Sacar secuencias/ })).toBeDisabled();
  });

  it('keeps a change from being applied until the core previews that change', async () => {
    const core = show();
    await open(3, 'Cambiar');
    await waitFor(() => {
      expect(apply()).toBeEnabled();
    });
    await userEvent.click(screen.getByRole('radio', { name: /Sacar secuencias/ }));
    await userEvent.click(screen.getByRole('button', { name: 'Elegir las secuencias' }));
    const boxes = await screen.findAllByRole('checkbox');
    await userEvent.click(must(boxes[1]));
    await userEvent.type(screen.getByRole('textbox', { name: 'Motivo' }), 'Repetidas');
    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Sacar 1 secuencia' })).toBeEnabled();
    });
    core.stalled.add('/annotation/list_batches_after_change');

    await userEvent.click(must(boxes[2]));

    expect(screen.getByRole('button', { name: 'Sacar 2 secuencias' })).toBeDisabled();
  });

  it('offers no split of a batch of one sequence', async () => {
    show(new FollowCore([batchOf(3, { sequences: 1 }), batchOf(4)]));

    await open(3, 'Cambiar');

    expect(await screen.findByRole('radio', { name: /Dividirlo/ })).toBeDisabled();
  });

  it('marks its lock alive while the dialog stays open', async () => {
    const core = new FollowCore();
    render(
      <LocalApiProvider api={core}>
        <Batches coordinator={COORDINATOR} timing={{ ...STILL, heartbeatMs: 20 }} />
      </LocalApiProvider>,
    );

    await open(3, 'Cambiar');

    await waitFor(() => {
      expect(inputsOf(core, '/annotation/lock_partition').length).toBeGreaterThan(2);
    });
    const locks = new Set(inputsOf(core, '/annotation/lock_partition').map((call) => call.lock));
    expect(locks.size).toBe(1);
  });

  it('never applies under the lock that a change of choice released', async () => {
    const core = show();
    await open(3, 'Cambiar');
    await waitFor(() => {
      expect(apply()).toBeEnabled();
    });
    core.stalled.add('/annotation/lock_partition');

    await userEvent.click(screen.getByRole('radio', { name: /Unirlo/ }));
    await userEvent.click(screen.getByRole('radio', { name: /Dividirlo/ }));

    expect(await screen.findByRole('region', { name: 'Así quedan' })).toBeInTheDocument();
    expect(apply()).toBeDisabled();
  });

  it('offers no merge without a partner of the same fields', async () => {
    show(new FollowCore([batchOf(3), batchOf(4, { fields: ['other'] })]));

    await open(3, 'Cambiar');

    expect(await screen.findByRole('radio', { name: /Unirlo/ })).toBeDisabled();
    expect(screen.getByRole('radio', { name: /Mover/ })).toBeDisabled();
  });
});

describe('the reminders (UC-06 V5, V11)', () => {
  it('reminds her on a page with no open batch too', async () => {
    const core = new FollowCore([]);
    core.inner.answer(
      '/annotation/get_review_reminder',
      done({ fields_waiting: 59, longest_wait: 'P3DT23H' }),
    );
    show(core);

    // A wait of three days and some hours is already longer than three days (UC-06 V5.1).
    expect(await screen.findByText(/59 campos dudosos esperan/)).toHaveTextContent(
      'el más antiguo desde hace más de 3 días',
    );
    expect(screen.getByRole('heading', { name: 'Todavía no hay lotes' })).toBeInTheDocument();
  });

  it('reminds her of doubtful fields and opens the review partition', async () => {
    const core = new FollowCore();
    core.inner.answer(
      '/annotation/get_review_reminder',
      done({ fields_waiting: 59, longest_wait: 'P4DT1H' }),
    );
    show(core);
    expect(await screen.findByText(/59 campos dudosos esperan/)).toHaveTextContent(
      'el más antiguo desde hace 4 días',
    );

    await userEvent.click(screen.getByRole('button', { name: 'Hacer lotes de revisión' }));

    expect(await screen.findByText(/PACHA te lo recordó: 59 campos/)).toBeInTheDocument();
    expect(screen.getByRole('radio', { name: 'De revisión' })).toBeChecked();
    await userEvent.click(screen.getByRole('radio', { name: 'De anotación' }));
    expect(screen.queryByText(/PACHA te lo recordó/)).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('radio', { name: 'De revisión' }));
    // The review queue counts its own last size, 30 the first time, apart from annotation's.
    await waitFor(() => {
      const [asked] = inputsOf(core, '/annotation/get_partition_proposal');
      expect(asked?.request.batch_size).toBe(30);
    });
  });

  it('reminds her of reopened fields and opens the partition of their survey (V11)', async () => {
    const core = new FollowCore();
    const survey = (id: string, name: string) => ({
      survey: id,
      name,
      code: name,
      period: { start: '2025-05-01', end: '2025-06-30' },
      deployments_count: 1,
    });
    core.inner
      .answer(
        '/field_register/list_surveys',
        done([survey('other', 'Muestreo 2024'), survey(SURVEY, 'Monitoreo 2025')]),
      )
      .answer(
        '/annotation/get_reopened_fields_reminder',
        done({ cards: [], surveys: [SURVEY], cause: 'AnswersDiscarded', fields_waiting: 120 }),
      );
    show(core);
    expect(await screen.findByText(/120 campos dejaron de ser Final/)).toHaveTextContent(
      'en Monitoreo 2025. Se reabrieron porque se descartaron respuestas.',
    );

    await userEvent.click(screen.getByRole('button', { name: 'Partir estos campos' }));

    expect(await screen.findByRole('heading', { name: 'Partir en lotes' })).toBeInTheDocument();
    expect(await screen.findByRole('button', { name: 'Campaña: Monitoreo 2025' })).toBeVisible();
  });

  it('says when a reminder cannot be read, and still shows the list', async () => {
    const core = new FollowCore();
    core.inner.answer('/annotation/get_review_reminder', refused(403));
    show(core);

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'PACHA no pudo leer los recordatorios.',
    );
    expect(await rowOf(1)).toBeInTheDocument();
  });
});

describe('a review partition (UC-06 V5)', () => {
  it('asks for review batches of 30 doubts by species group, by the reasons she chose', async () => {
    const core = new FollowCore();
    core.inner
      .answer('/annotation/accept_partition', done(null))
      .answer(
        '/annotation/list_created_batches',
        done([
          batchOf(40, {
            kind: 'Review',
            species_group: null,
            card_or_station: 'RIV03_R1',
            doubtful_fields: [
              { sequence: 's1', field: SPECIES, reason: 'flag' },
              { sequence: 's2', field: SPECIES, reason: 'sensitive species' },
            ],
          }),
          batchOf(41, { kind: 'Review', species_group: 'Aves' }),
        ]),
      )
      .answer(
        '/annotation/get_partition_proposal',
        done({
          batches: [
            {
              key: 'b1',
              kind: 'Review',
              blind: false,
              cameras: [],
              card_or_station: null,
              carries_proposals: false,
              difficulty: 0.5,
              difficulty_reasons: [],
              doubtful_fields: [
                { sequence: 's1', field: SPECIES, reason: 'flag' },
                { sequence: 's1', field: COUNT, reason: 'flag' },
                { sequence: 's2', field: SPECIES, reason: 'sensitive species' },
              ],
              fields: [],
              night_share: 0,
              period: { start: '2025-05-01', end: '2025-05-02' },
              priority: null,
              sequences: ['s1', 's2'],
              species_group: null,
              survey: SURVEY,
            },
          ],
          left_out: [{ reason: 'OnCoordinatorsList', count: 2 }],
          model_unproven: false,
          sequences_entering: 2,
        }),
      );
    show(core);
    await userEvent.click(await screen.findByRole('button', { name: 'Partir en lotes' }));
    await userEvent.click(await screen.findByRole('radio', { name: 'De revisión' }));

    expect(await screen.findByText('3 dudas entran')).toBeInTheDocument();
    expect(screen.getByRole('table')).toHaveTextContent('Varios grupos o ninguno');
    expect(screen.getByRole('table')).toHaveTextContent('Bandera 2 · Especie sensible 1');
    // The doubts that wait are the 3 that enter and the 2 on the coordinators' list.
    expect(screen.getByText('5')).toBeInTheDocument();
    expect(screen.getByText('En «necesita otro experto o un especialista»')).toBeInTheDocument();
    expect(document.body).toHaveTextContent(
      '2 dudas esperan en «necesita otro experto o un especialista»',
    );
    expect(screen.queryByText(/última vez/)).not.toBeInTheDocument();
    const [asked] = inputsOf(core, '/annotation/get_partition_proposal');
    expect(asked?.request).toMatchObject({
      criterion: 'BySpeciesGroup',
      batch_size: 30,
      fields: [],
      doubt_reasons: [],
      filters: null,
    });
    expect(asked?.request.scope.kind).toBe('Review');
    expect(document.body).toHaveTextContent('Las dudas de Monitoreo 2025 quedan');
    expect(document.body).toHaveTextContent('Propuesta: 1 lote de revisión, 3 dudas');

    await userEvent.click(screen.getByRole('button', { name: /Motivo de la duda/ }));
    await userEvent.click(
      within(screen.getByRole('group', { name: 'Motivo de la duda' })).getByRole('checkbox', {
        name: 'Bandera',
      }),
    );

    await waitFor(() => {
      expect(
        inputsOf(core, '/annotation/get_partition_proposal').at(-1)?.request.doubt_reasons,
      ).toEqual(['flag']);
    });

    await userEvent.click(await screen.findByRole('button', { name: 'Aceptar la partición' }));
    const created = await screen.findByRole('table');
    expect(created).toHaveTextContent('Monitoreo 2025');
    expect(created).not.toHaveTextContent('RIV03_R1');
    expect(created).toHaveTextContent('Aves');
    expect(created).toHaveTextContent('Especie 2');
    expect(created).toHaveTextContent('Bandera 1 · Especie sensible 1');
  });

  async function openReview(core: FollowCore): Promise<void> {
    show(core);
    await userEvent.click(await screen.findByRole('button', { name: 'Partir en lotes' }));
    await userEvent.click(await screen.findByRole('radio', { name: 'De revisión' }));
  }

  const asked = (core: FollowCore) =>
    inputsOf(core, '/annotation/get_partition_proposal').at(-1)?.request;

  it('offers a field that is Final everywhere, and no restricted one (V5.2, V5.4)', async () => {
    const core = new FollowCore();
    core.inner.answer(
      '/annotation/list_askable_fields',
      done([
        { field: BEHAVIOUR, final_in: 40, refusal: 'FinalEverywhere' },
        { field: NEST, final_in: 0, refusal: 'Restricted' },
      ]),
    );
    await openReview(core);

    await userEvent.click(await screen.findByRole('button', { name: /Campo de la duda/ }));
    const offered = await screen.findByRole('group', { name: 'Campo de la duda' });
    expect(within(offered).queryByRole('checkbox', { name: 'Nido' })).not.toBeInTheDocument();
    await userEvent.click(within(offered).getByRole('checkbox', { name: 'Comportamiento' }));

    await waitFor(() => {
      expect(asked(core)?.fields).toEqual([BEHAVIOUR]);
    });
    expect(
      screen.getByRole('button', { name: 'Campo de la duda: Comportamiento', hidden: true }),
    ).toBeInTheDocument();
  });

  it('cuts by survey when she chooses that criterion (V5.2)', async () => {
    const core = new FollowCore();
    await openReview(core);

    await userEvent.click(await screen.findByRole('button', { name: /^Criterio/ }));
    await userEvent.click(await screen.findByRole('radio', { name: 'campaña' }));

    await waitFor(() => {
      expect(asked(core)?.criterion).toBe('BySurvey');
    });
    expect(screen.getByText('Cada campaña da sus lotes.')).toBeInTheDocument();
  });

  it('reads the locks of the kind she partitions, and words each one whole (E3.1)', async () => {
    const core = new FollowCore();
    core.inner.answer(
      '/annotation/list_scope_locks',
      done([
        {
          holder: HOLDER,
          since: '2026-11-02T15:00:00Z',
          asked_fields: [],
          asked_for: {
            kind: 'Review',
            level: 'Stations',
            survey: null,
            stations: [STATION_4],
            deployments: [],
            prioritised_set: null,
            batches: [],
          },
          shared_levels: [
            {
              kind: 'Review',
              level: 'Stations',
              survey: null,
              stations: [STATION_4],
              deployments: [],
              prioritised_set: null,
              batches: [],
            },
          ],
        },
      ]),
    );
    await openReview(core);

    await waitFor(() => {
      expect(inputsOf(core, '/annotation/list_scope_locks').at(-1)?.scope.kind).toBe('Review');
    });
    expect(await screen.findByText(/Pilar Rivas reservó .*RIV04 desde las/)).toBeInTheDocument();
  });

  // Another coordinator's lock on one station, of the kind of request given.
  const stationLock = (kind: 'Annotation' | 'Review') => {
    const level = {
      kind,
      level: 'Stations' as const,
      survey: null,
      stations: [STATION_4],
      deployments: [],
      prioritised_set: null,
      batches: [],
    };
    return {
      holder: HOLDER,
      since: '2026-11-02T15:00:00Z',
      asked_fields: [],
      asked_for: level,
      shared_levels: [level],
    };
  };

  const lockedReview = async (): Promise<void> => {
    const core = new FollowCore();
    const lock = stationLock('Review');
    core.inner
      .answer('/annotation/list_scope_locks', done([lock]))
      .answer('/annotation/get_lock_conflict', done(lock))
      .answer('/annotation/lock_partition', refused(409, 'LevelLockedByAnotherCoordinator'));
    await openReview(core);
  };

  it('shows in the sentence the narrower scope that she takes (E3)', async () => {
    await lockedReview();

    await userEvent.click(await screen.findByRole('button', { name: /^Pedir solo/ }));

    expect(await screen.findByRole('button', { name: /^Alcance/ })).toHaveAccessibleName(
      /RIV03-D1.*RIV05-D1/,
    );
  });

  it('clears the reasons and the fields when they leave every doubt out (E1.1)', async () => {
    const core = new FollowCore();
    core.inner.answer(
      '/annotation/get_partition_proposal',
      done({
        batches: [],
        left_out: [{ reason: 'FiltersLeaveOut', count: 4 }],
        model_unproven: false,
        sequences_entering: 0,
      }),
    );
    await openReview(core);
    await userEvent.click(await screen.findByRole('button', { name: /Motivo de la duda/ }));
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Bandera' }));
    await userEvent.keyboard('{Escape}');
    await userEvent.click(await screen.findByRole('button', { name: /Campo de la duda/ }));
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Especie' }));
    await userEvent.keyboard('{Escape}');
    expect(await screen.findByRole('heading', { name: 'Ninguna duda entra' })).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Quitar los filtros' }));

    await waitFor(() => {
      expect(asked(core)).toMatchObject({ doubt_reasons: [], fields: [] });
    });
  });

  it('shows no lock of the other kind while the new read is on its way (D-516)', async () => {
    const core = new FollowCore();
    core.inner.answer('/annotation/list_scope_locks', done([stationLock('Annotation')]));
    show(core);
    await userEvent.click(await screen.findByRole('button', { name: 'Partir en lotes' }));
    expect(await screen.findByText(/Pilar Rivas reservó/)).toBeInTheDocument();
    core.stalled.add('/annotation/list_scope_locks');

    await userEvent.click(screen.getByRole('radio', { name: 'De revisión' }));

    expect(await screen.findByText('Quiero lotes de revisión de')).toBeInTheDocument();
    expect(screen.queryByText(/Pilar Rivas reservó/)).not.toBeInTheDocument();
  });

  it('narrows a review request by the period that she gives (V5.2)', async () => {
    const core = new FollowCore();
    await openReview(core);
    await userEvent.click(await screen.findByRole('button', { name: /^Periodo/ }));
    fireEvent.change(screen.getByLabelText('Desde'), { target: { value: '2025-05-01' } });
    fireEvent.change(screen.getByLabelText('Hasta'), { target: { value: '2025-06-30' } });

    await userEvent.click(screen.getByRole('button', { name: 'Usar este periodo' }));

    await waitFor(() => {
      expect(asked(core)?.period).toEqual({ start: '2025-05-01', end: '2025-06-30' });
    });
  });

  it('drops the chosen fields of the doubt and the stations when she changes the survey', async () => {
    const core = new FollowCore();
    const survey = (id: string, name: string) => ({
      survey: id,
      name,
      code: name,
      period: { start: '2025-05-01', end: '2025-06-30' },
      deployments_count: 1,
    });
    core.inner.answer(
      '/field_register/list_surveys',
      done([survey(SURVEY, 'Monitoreo 2025'), survey('other', 'Monitoreo 2026')]),
    );
    await openReview(core);
    await userEvent.click(await screen.findByRole('button', { name: /^Campaña/ }));
    await userEvent.click(await screen.findByRole('radio', { name: 'Monitoreo 2025' }));
    await userEvent.click(await screen.findByRole('button', { name: /Campo de la duda/ }));
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Especie' }));
    await userEvent.keyboard('{Escape}');

    await userEvent.click(screen.getByRole('button', { name: /^Alcance/ }));
    await userEvent.click(await screen.findByRole('radio', { name: 'Estaciones' }));
    await userEvent.click(await screen.findByRole('checkbox', { name: 'RIV04' }));
    await userEvent.keyboard('{Escape}');

    await userEvent.click(screen.getByRole('button', { name: /^Campaña/ }));
    await userEvent.click(await screen.findByRole('radio', { name: 'Monitoreo 2026' }));

    // The level of some stations is left with none, which asks nothing until she picks one.
    expect(screen.getByRole('button', { name: /^Alcance/ })).not.toHaveAccessibleName(/RIV04/);
    await userEvent.click(screen.getByRole('button', { name: /^Alcance/ }));
    await userEvent.click(await screen.findByRole('radio', { name: /toda la campaña/i }));
    await waitFor(() => {
      expect(asked(core)).toMatchObject({ scope: { survey: 'other' }, fields: [] });
    });
  });

  it('says the range of a review size in doubts (E4)', async () => {
    const core = new FollowCore();
    core.inner.answer('/annotation/get_batch_size_range', done({ min: 1, max: 20 }));
    show(core);
    await userEvent.click(await screen.findByRole('button', { name: 'Partir en lotes' }));
    await userEvent.click(await screen.findByRole('radio', { name: 'De revisión' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('entre 1 y 20, las dudas');
    expect(await screen.findByText(/· corrige el tamaño/)).toBeInTheDocument();
  });
});

describe('the batch that «Secuencias» asks to see (UC-52 V6)', () => {
  it('searches the list for the code of the batch in the address', async () => {
    window.location.hash = `#/lotes/${batchOf(3).batch}`;

    show();

    await rowOf(3);
    expect(screen.getByRole('searchbox')).toHaveValue(codeOf(3));
    expect(screen.queryByText(LANDING.goneBatch)).not.toBeInTheDocument();
  });

  it('says that the batch in the address is no longer open', async () => {
    window.location.hash = `#/lotes/${uuid(9, 99)}`;

    show();

    expect(await screen.findByText(LANDING.goneBatch)).toBeInTheDocument();
    expect(screen.getByRole('searchbox')).toHaveValue('');
  });

  it('says so as well when no batch is open', async () => {
    window.location.hash = `#/lotes/${uuid(9, 99)}`;
    const core = new FollowCore();
    core.batches = [];

    show(core);

    expect(await screen.findByText(LANDING.goneBatch)).toBeInTheDocument();
    expect(screen.getByText(LANDING.emptyTitle)).toBeInTheDocument();
  });
});
