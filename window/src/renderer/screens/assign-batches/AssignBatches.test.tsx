import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeAll, describe, expect, it } from 'vitest';

import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import type { OperationInput, OperationPath } from '../../api/local-api.ts';
import { Batches } from '../batches/Batches.tsx';
import { hourOf } from '../batches/locks.ts';
import { assignmentOf, batchOf, figuresOf } from '../batches/follow-fixtures.ts';
import { COORDINATOR, done, must, refused, SPECIES, STILL, uuid } from '../batches/fixtures.ts';
import {
  ANSWERS,
  ASSIGNABLE,
  AssignCore,
  assignmentSummary,
  BATCH,
  HELD,
  IRIS,
  NINA,
  PILAR,
  REVIEW,
  SARA,
  TEO,
} from './fixtures.ts';

// Radix's select captures the pointer and scrolls its list to the chosen option, and jsdom has
// neither.
beforeAll(() => {
  for (const name of ['hasPointerCapture', 'releasePointerCapture', 'scrollIntoView']) {
    Object.defineProperty(Element.prototype, name, { value: () => false, configurable: true });
  }
});

afterEach(() => {
  window.location.hash = '';
});

const CODE = batchOf(3).code;
const REVIEW_CODE = batchOf(5).code;
const HELD_CODE = batchOf(1).code;

function show(core: AssignCore = new AssignCore()) {
  render(
    <LocalApiProvider api={core}>
      <Batches coordinator={COORDINATOR} timing={STILL} />
    </LocalApiProvider>,
  );
  return core;
}

const inputsOf = <P extends OperationPath>(core: AssignCore, path: P): OperationInput<P>[] =>
  core.inner.calls
    .filter((call) => call.path === path)
    .map((call) => call.input as OperationInput<P>);

// Chooses the batches in the column «Elegir» and opens «Asignar personas».
async function distribute(...codes: string[]): Promise<HTMLElement> {
  for (const code of codes) {
    await userEvent.click(await screen.findByRole('checkbox', { name: `Elegir ${code}` }));
  }
  await userEvent.click(screen.getByRole('button', { name: 'Asignar personas' }));
  return screen.findByRole('dialog', { name: 'Asignar personas' });
}

const section = (dialog: HTMLElement, code: string): Promise<HTMLElement> =>
  within(dialog).findByRole('region', { name: code });

const person = (scope: HTMLElement, name: string): HTMLElement =>
  within(scope).getByRole('checkbox', { name: new RegExp(`^${name}`) });

const confirmButton = (dialog: HTMLElement): HTMLElement =>
  within(dialog).getByRole('button', { name: 'Asignar' });

describe('giving batches to people (UC-07 main flow)', () => {
  it('asks for the batches first', async () => {
    show();

    await userEvent.click(await screen.findByRole('button', { name: 'Asignar personas' }));

    expect(screen.getByText(/Elige primero los lotes/)).toBeInTheDocument();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('names people, says who gets the batch and shows the assignments issued', async () => {
    const core = show();
    // The batch already has another person's assignment, which this confirmation did not issue.
    core.atWork = [assignmentSummary(9, { batch: BATCH, holder: IRIS, state: 'Issued' })];
    const dialog = await distribute(CODE);
    const batch = await section(dialog, CODE);
    expect(batch).toHaveTextContent('Le faltan 8 respuestas');
    expect(batch).toHaveTextContent('admite 3 personas más');
    expect(confirmButton(dialog)).toBeDisabled();

    await userEvent.click(person(batch, 'Teo Lara'));

    expect(dialog).toHaveTextContent(
      `${CODE} para Teo Lara: 1 asignación, Emitida. El lote sigue en la oferta de anotación, para 2 más.`,
    );
    expect(dialog).toHaveTextContent('Cada persona recibe un aviso al momento');
    await waitFor(() => {
      expect(confirmButton(dialog)).toBeEnabled();
    });
    await userEvent.click(confirmButton(dialog));

    const issued = await screen.findByRole('dialog', { name: 'Asignaciones emitidas' });
    expect(issued).toHaveTextContent(`${CODE} · Teo Lara · 4 secuencias`);
    expect(issued).not.toHaveTextContent('todavía registra');
    expect(within(issued).getAllByRole('listitem')).toHaveLength(1);
    expect(inputsOf(core, '/annotation/list_finality_warnings')).toEqual([]);
    expect(within(issued).getByRole('button', { name: 'Volver a los lotes' })).toHaveFocus();
    expect(inputsOf(core, '/annotation/assign_batch')).toEqual([
      {
        coordinator: COORDINATOR,
        namings: [{ batch: BATCH, people: [{ person: TEO, time_limit: null }] }],
      },
    ]);
  });

  it('says that an assignment still arrives when the core does not list it yet', async () => {
    const core = show();
    core.arrives = false;
    const dialog = await distribute(CODE);
    await userEvent.click(person(await section(dialog, CODE), 'Teo Lara'));
    await waitFor(() => {
      expect(confirmButton(dialog)).toBeEnabled();
    });

    await userEvent.click(confirmButton(dialog));

    expect(await screen.findByText(/todavía registra/)).toBeInTheDocument();
  });

  it('records nothing when she abandons before confirming (V4)', async () => {
    const core = show();
    const dialog = await distribute(CODE);
    await userEvent.click(person(await section(dialog, CODE), 'Teo Lara'));

    await userEvent.click(within(dialog).getByRole('button', { name: 'Abandonar' }));

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(inputsOf(core, '/annotation/assign_batch')).toEqual([]);
  });

  it('takes back a person she unchecks and leaves a complete batch out', async () => {
    show();
    const dialog = await distribute(CODE);
    const batch = await section(dialog, CODE);
    await userEvent.click(person(batch, 'Teo Lara'));
    await waitFor(() => {
      expect(confirmButton(dialog)).toBeEnabled();
    });

    await userEvent.click(person(batch, 'Teo Lara'));

    expect(confirmButton(dialog)).toBeDisabled();
    await userEvent.click(within(dialog).getByRole('button', { name: 'Abandonar' }));
    expect(screen.getByRole('checkbox', { name: `Elegir ${batchOf(6).code}` })).toBeDisabled();
  });

  it('drops the people of a batch that the core excludes after a refusal (E5)', async () => {
    const core = show();
    core.inner.answer('/annotation/assign_batch', refused(409, 'BatchNoLongerOnOffer'));
    const dialog = await distribute(CODE);
    await userEvent.click(person(await section(dialog, CODE), 'Teo Lara'));
    await waitFor(() => {
      expect(confirmButton(dialog)).toBeEnabled();
    });
    core.inner.answer(
      '/annotation/list_excluded_batches',
      done([{ batch: BATCH, reason: 'BatchCancelled', changed_by: null, since: null }]),
    );

    await userEvent.click(confirmButton(dialog));

    expect(await within(dialog).findByText(/porque se canceló/)).toBeInTheDocument();
    expect(dialog).not.toHaveTextContent(`${CODE} para Teo Lara`);
    expect(confirmButton(dialog)).toBeDisabled();
  });

  it('keeps the button off until the core has checked the people on the screen', async () => {
    const core = show();
    core.stalled.add('/annotation/list_refused_people');
    const dialog = await distribute(CODE);

    await userEvent.click(person(await section(dialog, CODE), 'Teo Lara'));

    expect(confirmButton(dialog)).toBeDisabled();
  });

  it.each([
    ['RuleNeedsNoMorePeople', 'Teo Lara queda fuera'],
    ['AlreadyHoldsBatch', 'Teo Lara ya tiene este lote'],
    ['PersonInactive', 'La cuenta de Teo Lara está inactiva'],
    ['NothingLeftToAnswer', 'A Teo Lara no le queda nada'],
    ['RoleMissing', 'no tiene el rol'],
    ['AccessEnded', 'El acceso de Teo Lara terminó'],
    ['FieldNotVisible', 'no puede ver el campo «Especie»'],
  ] as const)('refuses a named person, %s (E2, E3, E6, E7)', async (reason, words) => {
    const core = show();
    core.inner.answer(
      '/annotation/list_refused_people',
      done([{ batch: BATCH, person: TEO, reason, restricted_field: SPECIES }]),
    );
    const dialog = await distribute(CODE);
    const batch = await section(dialog, CODE);

    await userEvent.click(person(batch, 'Teo Lara'));

    expect(await within(batch).findByText(new RegExp(words))).toBeInTheDocument();
    expect(confirmButton(dialog)).toBeDisabled();
  });

  it('words a refusal of the act and checks the people again', async () => {
    const core = show();
    core.inner.answer('/annotation/assign_batch', refused(409, 'BatchNoLongerOnOffer'));
    const dialog = await distribute(CODE);
    await userEvent.click(person(await section(dialog, CODE), 'Teo Lara'));
    await waitFor(() => {
      expect(confirmButton(dialog)).toBeEnabled();
    });
    const before = inputsOf(core, '/annotation/list_refused_people').length;

    await userEvent.click(confirmButton(dialog));

    expect(await within(dialog).findByText(/ya no está en oferta/)).toBeInTheDocument();
    await waitFor(() => {
      expect(inputsOf(core, '/annotation/list_refused_people').length).toBeGreaterThan(before);
    });
  });

  it('warns without blocking of a computer that lacks room', async () => {
    const core = show();
    core.inner.answer(
      '/annotation/list_room_warnings',
      done([
        {
          batch: BATCH,
          person: TEO,
          free_room: 3_221_225_472,
          media_size: 1_932_735_283,
          room_above_floor: 1_073_741_824,
        },
        // Under 0,1 GB the size reads in megabytes, and free room is never rounded up.
        {
          batch: BATCH,
          person: IRIS,
          free_room: 2_199_912_448,
          media_size: 62_914_560,
          room_above_floor: 53_100_000,
        },
      ]),
    );
    const dialog = await distribute(CODE);

    await userEvent.click(person(await section(dialog, CODE), 'Teo Lara'));

    expect(
      await within(dialog).findByText(/le quedan 1,0 GB libres.*ocupan 1,8 GB/),
    ).toBeInTheDocument();
    expect(dialog).toHaveTextContent('Iris Mora le quedan 50 MB libres');
    expect(dialog).toHaveTextContent('ocupan 60 MB');
    await waitFor(() => {
      expect(confirmButton(dialog)).toBeEnabled();
    });
  });

  it('says that nobody can take the batches (E1)', async () => {
    const core = show();
    core.inner.answer('/annotation/list_assignable_people', refused(409, 'NobodyCanTakeBatches'));

    const dialog = await distribute(CODE);

    expect(await within(dialog).findByText(/Nadie activo/)).toBeInTheDocument();
  });

  it.each([
    ['BatchDeleted', null, 'se borró (el 2 jun 2025)'],
    [
      'BatchBeingChanged',
      TEO,
      `se está cambiando (Teo Lara, desde las ${hourOf('2025-06-02T10:05:00Z')})`,
    ],
  ] as const)(
    'drops a batch that changed meanwhile, %s, saying since when (E5)',
    async (reason, who, words) => {
      const core = show();
      core.inner.answer(
        '/annotation/list_excluded_batches',
        done([{ batch: BATCH, reason, changed_by: who, since: '2025-06-02T10:05:00Z' }]),
      );

      const dialog = await distribute(CODE);

      await waitFor(() => {
        expect(dialog).toHaveTextContent(`${CODE} sale del reparto porque ${words}.`);
      });
      expect(within(dialog).queryByRole('region', { name: CODE })).not.toBeInTheDocument();
    },
  );

  it('drops a review batch with nothing left to review (E4)', async () => {
    const core = show();
    core.inner.answer('/annotation/list_batch_field_needs', refused(409, 'ReviewBatchNothingLeft'));

    const dialog = await distribute(REVIEW_CODE);

    expect(await within(dialog).findByText(/no queda nada por revisar/)).toBeInTheDocument();
  });
});

describe('a review batch for experts and a specialist (UC-07 V3)', () => {
  it('warns when the people named cannot make every field Final (D-505)', async () => {
    show();
    const dialog = await distribute(REVIEW_CODE);
    const batch = await section(dialog, REVIEW_CODE);

    await userEvent.click(person(batch, 'Nina Vidal'));

    expect(within(batch).getByText(/1 campo no puede hacerse Final/)).toBeInTheDocument();
    expect(batch).not.toHaveTextContent('necesita otro experto');
    await userEvent.click(person(batch, 'Sara Soto'));
    expect(within(batch).queryByText(/no puede hacerse Final/)).not.toBeInTheDocument();
  });

  it('counts the people who already hold the batch towards a Final field', async () => {
    const held = batchOf(5, { kind: 'Review', holders: [SARA] });
    const core = new AssignCore([held]);
    core.atWork = [assignmentSummary(4, { batch: REVIEW, holder: SARA })];
    show(core);
    const dialog = await distribute(REVIEW_CODE);
    const batch = await section(dialog, REVIEW_CODE);

    await userEvent.click(person(batch, 'Nina Vidal'));

    expect(within(batch).queryByText(/no puede hacerse Final/)).not.toBeInTheDocument();
    expect(batch).toHaveTextContent('Ya lo tiene Sara Soto (en curso).');
  });

  it('counts the fields apart by the agreeing answers they need (V3.2)', async () => {
    const core = show();
    core.inner.answer(
      '/annotation/list_batch_field_needs',
      done(
        [1, 1, 2, 0].map((needed, index) => ({
          sequence_field: uuid(32, index),
          agreeing_answers_needed: needed,
        })),
      ),
    );

    const dialog = await distribute(REVIEW_CODE);

    const batch = await section(dialog, REVIEW_CODE);
    const lines = within(batch)
      .getAllByRole('listitem')
      .map((line) => line.textContent);
    expect(lines).toEqual([
      '2 campos piden 1 respuesta que coincida.',
      '1 campo pide 2 respuestas que coincidan.',
    ]);
  });

  it('says that a field waits for another expert when not even everyone offered can do (D-941)', async () => {
    const core = show();
    core.inner.answer(
      '/annotation/list_batch_field_needs',
      done([{ sequence_field: uuid(32, 9), agreeing_answers_needed: 3 }]),
    );
    const dialog = await distribute(REVIEW_CODE);
    const batch = await section(dialog, REVIEW_CODE);

    await userEvent.click(person(batch, 'Nina Vidal'));

    expect(batch).toHaveTextContent('1 campo quedará en «necesita otro experto o un especialista»');
  });

  it('sends the time limit she types for a specialist and none for an expert', async () => {
    const core = show();
    const dialog = await distribute(REVIEW_CODE);
    const batch = await section(dialog, REVIEW_CODE);
    await userEvent.click(person(batch, 'Nina Vidal'));
    await userEvent.click(person(batch, 'Sara Soto'));
    expect(batch).toHaveTextContent('tiempo límite 3 días');

    await userEvent.type(
      within(batch).getByRole('textbox', { name: /Tiempo límite de Sara Soto/ }),
      '2',
    );
    await waitFor(() => {
      expect(confirmButton(dialog)).toBeEnabled();
    });
    await userEvent.click(confirmButton(dialog));

    expect(inputsOf(core, '/annotation/assign_batch')[0]?.namings).toEqual([
      {
        batch: REVIEW,
        people: [
          { person: NINA, time_limit: null },
          { person: SARA, time_limit: 'P2D' },
        ],
      },
    ]);
  });

  it('says which fields are already Final for the people named', async () => {
    const core = show();
    core.inner.answer(
      '/annotation/list_finality_warnings',
      done([{ sequence_field: uuid(32, 1), waits_on_coordinators_list: true }]),
    );
    const dialog = await distribute(REVIEW_CODE);

    await userEvent.click(person(await section(dialog, REVIEW_CODE), 'Nina Vidal'));

    expect(await within(dialog).findByText(/1 campo que ya es Final/)).toHaveTextContent(
      '1 campo espera',
    );
  });
});

describe('what a review batch says before she confirms', () => {
  it('names the offer of review while the batch stays on it and once it leaves it', async () => {
    const core = show();
    core.inner.answer(
      '/annotation/list_batch_needs',
      done([{ batch: REVIEW, answers_needed: 8, more_people_allowed: 2 }]),
    );
    const dialog = await distribute(REVIEW_CODE);
    const batch = await section(dialog, REVIEW_CODE);

    await userEvent.click(person(batch, 'Nina Vidal'));

    expect(dialog).toHaveTextContent('El lote sigue en la oferta de revisión, para 1 más.');
    await userEvent.click(person(batch, 'Sara Soto'));
    expect(dialog).toHaveTextContent('El lote sale de la oferta de revisión, y vuelve');
  });

  it('counts the holders beside the people offered before it asks for another expert', async () => {
    const third = uuid(1, 7);
    const core = new AssignCore([batchOf(5, { kind: 'Review', holders: [third] })]);
    core.inner.answer(
      '/annotation/list_batch_field_needs',
      done([{ sequence_field: uuid(32, 9), agreeing_answers_needed: 3 }]),
    );
    show(core);
    const dialog = await distribute(REVIEW_CODE);
    const batch = await section(dialog, REVIEW_CODE);

    await userEvent.click(person(batch, 'Nina Vidal'));

    expect(batch).toHaveTextContent('1 campo no puede hacerse Final');
    expect(batch).not.toHaveTextContent('necesita otro experto');
  });

  it('counts no person whom the core refuses towards a Final field', async () => {
    const core = show();
    core.inner.answer(
      '/annotation/list_refused_people',
      done([{ batch: REVIEW, person: SARA, reason: 'AccessEnded', restricted_field: null }]),
    );
    const dialog = await distribute(REVIEW_CODE);
    const batch = await section(dialog, REVIEW_CODE);
    await userEvent.click(person(batch, 'Nina Vidal'));

    await userEvent.click(person(batch, 'Sara Soto'));

    await within(batch).findByText(/El acceso de Sara Soto terminó/);
    expect(batch).toHaveTextContent('1 campo no puede hacerse Final');
  });

  it('counts a holder she names again as a person who still works the batch (E3, V3.2)', async () => {
    const core = new AssignCore([batchOf(5, { kind: 'Review', holders: [NINA] })]);
    core.inner
      .answer(
        '/annotation/list_batch_field_needs',
        done([{ sequence_field: uuid(32, 9), agreeing_answers_needed: 1 }]),
      )
      .answer(
        '/annotation/list_refused_people',
        done([
          { batch: REVIEW, person: NINA, reason: 'AlreadyHoldsBatch', restricted_field: null },
        ]),
      );
    show(core);
    const dialog = await distribute(REVIEW_CODE);
    const batch = await section(dialog, REVIEW_CODE);

    await userEvent.click(person(batch, 'Nina Vidal'));

    await within(batch).findByText(/Nina Vidal ya tiene este lote/);
    expect(batch).not.toHaveTextContent('no puede hacerse Final');
  });

  it('keeps a person refused on one batch as a receiver of the other (E7)', async () => {
    const core = show();
    core.inner.answer(
      '/annotation/list_refused_people',
      done([{ batch: BATCH, person: TEO, reason: 'PersonInactive', restricted_field: null }]),
    );
    const dialog = await distribute(CODE, HELD_CODE);
    const refusing = await section(dialog, CODE);

    await userEvent.click(person(await section(dialog, HELD_CODE), 'Teo Lara'));
    await userEvent.click(person(refusing, 'Teo Lara'));

    await within(refusing).findByRole('alert');
    expect(dialog).toHaveTextContent(`${HELD_CODE} para Teo Lara`);
    expect(dialog).not.toHaveTextContent(`${CODE} para`);
  });

  it('keeps the warning on Final fields under the batch it belongs to', async () => {
    const core = new AssignCore([batchOf(5, { kind: 'Review' }), batchOf(2, { kind: 'Review' })]);
    core.finality.set(REVIEW, [{ sequence_field: uuid(32, 1), waits_on_coordinators_list: false }]);
    show(core);
    const dialog = await distribute(REVIEW_CODE, batchOf(2).code);
    const first = await section(dialog, REVIEW_CODE);
    const second = await section(dialog, batchOf(2).code);

    await userEvent.click(person(second, 'Nina Vidal'));
    await userEvent.click(person(first, 'Nina Vidal'));

    expect(await within(first).findByText(/1 campo que ya es Final/)).toBeInTheDocument();
    expect(second).not.toHaveTextContent('ya es Final');
  });

  it.each([
    ['Review', 'from several cards', 'De revisión · Dudas de aves', null, 'Dudas de aves'],
    ['Review', 'from one card', 'De revisión · Dudas de aves', 'MPC01_R3', 'Dudas de aves'],
    ['Review', 'without a species group', 'De revisión · Monitoreo 2025', null, null],
    ['Annotation', 'from several cards', 'De anotación · Varias tarjetas', null, null],
  ] as const)('heads a %s batch %s by «%s»', async (kind, _, words, card, group) => {
    show(new AssignCore([batchOf(5, { kind, card_or_station: card, species_group: group })]));

    const dialog = await distribute(REVIEW_CODE);

    const batch = await section(dialog, REVIEW_CODE);
    expect(within(batch).getByRole('heading')).toHaveTextContent(`${REVIEW_CODE} · ${words}`);
  });
});

describe('what the dialog of the names keeps apart', () => {
  it('forgets the refusal of the act once she changes the names', async () => {
    const core = show();
    core.inner.answer('/annotation/assign_batch', refused(409, 'BatchNoLongerOnOffer'));
    const dialog = await distribute(CODE);
    const batch = await section(dialog, CODE);
    await userEvent.click(person(batch, 'Teo Lara'));
    await waitFor(() => {
      expect(confirmButton(dialog)).toBeEnabled();
    });
    await userEvent.click(confirmButton(dialog));
    await within(dialog).findByText(/ya no está en oferta/);

    await userEvent.click(person(batch, 'Teo Lara'));

    expect(within(dialog).queryByText(/ya no está en oferta/)).not.toBeInTheDocument();
  });

  it('sends one confirmation while the core takes its time', async () => {
    const core = show();
    core.stalled.add('/annotation/assign_batch');
    const dialog = await distribute(CODE);
    await userEvent.click(person(await section(dialog, CODE), 'Teo Lara'));
    await waitFor(() => {
      expect(confirmButton(dialog)).toBeEnabled();
    });

    await userEvent.click(confirmButton(dialog));

    expect(confirmButton(dialog)).toBeDisabled();
  });

  it('warns of no unfinishable field before she names anybody', async () => {
    show();

    const dialog = await distribute(REVIEW_CODE);

    const batch = await section(dialog, REVIEW_CODE);
    expect(batch).not.toHaveTextContent('no puede hacerse Final');
  });

  it('asks a time limit of a specialist on a review batch only', async () => {
    const core = show();
    // Sara also annotates here, so the annotation batch offers her too.
    core.inner.answer(
      '/annotation/list_assignable_people',
      done(
        ASSIGNABLE.map((each) =>
          each.person === SARA ? { ...each, roles: ['annotator', 'specialist'] } : each,
        ),
      ),
    );
    const dialog = await distribute(CODE, REVIEW_CODE);
    const review = await section(dialog, REVIEW_CODE);

    await userEvent.click(person(review, 'Nina Vidal'));
    await userEvent.click(person(await section(dialog, CODE), 'Sara Soto'));

    expect(within(dialog).queryByRole('textbox')).not.toBeInTheDocument();
  });

  it('keeps the limit typed on one review batch away from another', async () => {
    const other = batchOf(7, { kind: 'Review' });
    show(new AssignCore([batchOf(5, { kind: 'Review' }), other]));
    const dialog = await distribute(REVIEW_CODE, other.code);
    const first = await section(dialog, REVIEW_CODE);
    await userEvent.click(person(first, 'Sara Soto'));
    await userEvent.type(within(first).getByRole('textbox'), '2');
    const second = await section(dialog, other.code);

    await userEvent.click(person(second, 'Sara Soto'));

    expect(within(second).getByRole('textbox')).toHaveValue('');
  });

  it('keeps the button off while a time limit is not a whole number of days', async () => {
    show();
    const dialog = await distribute(REVIEW_CODE);
    const batch = await section(dialog, REVIEW_CODE);
    await userEvent.click(person(batch, 'Sara Soto'));
    await waitFor(() => {
      expect(confirmButton(dialog)).toBeEnabled();
    });

    await userEvent.type(within(batch).getByRole('textbox'), '-');

    expect(within(batch).getByText(/número entero de días desde 1/)).toBeInTheDocument();
    expect(confirmButton(dialog)).toBeDisabled();
  });

  it('counts apart the Final fields that wait on the list of the coordinators', async () => {
    const core = show();
    core.inner.answer(
      '/annotation/list_finality_warnings',
      done([
        { sequence_field: uuid(32, 1), waits_on_coordinators_list: true },
        { sequence_field: uuid(32, 2), waits_on_coordinators_list: false },
      ]),
    );
    const dialog = await distribute(REVIEW_CODE);

    await userEvent.click(person(await section(dialog, REVIEW_CODE), 'Nina Vidal'));

    expect(await within(dialog).findByText(/2 campos que ya son Final/)).toHaveTextContent(
      '1 campo espera',
    );
  });

  it('leaves out a chosen batch that became complete', async () => {
    const core = show();
    const dialog = await distribute(CODE);
    core.batches = [batchOf(3, { state: 'Complete' })];

    await userEvent.click(within(dialog).getByRole('button', { name: 'Abandonar' }));

    await waitFor(() => {
      expect(screen.getByRole('checkbox', { name: `Elegir ${CODE}` })).toBeDisabled();
    });
    await userEvent.click(screen.getByRole('button', { name: 'Asignar personas' }));
    expect(screen.getByText(/Elige primero los lotes/)).toBeInTheDocument();
  });
});

describe('the people offered and what each batch says (UC-07 main.1, main.2, E1, E7)', () => {
  it('offers each batch the people of its kind, with what she decides by', async () => {
    const core = show();

    const dialog = await distribute(CODE, REVIEW_CODE);

    const annotation = await section(dialog, CODE);
    const review = await section(dialog, REVIEW_CODE);
    const names = (scope: HTMLElement): string[] =>
      within(scope)
        .getAllByRole('checkbox')
        .map((box) => box.closest('label')?.querySelector('strong')?.textContent ?? '');
    expect(names(annotation)).toEqual(['Pilar Rivas', 'Teo Lara', 'Iris Mora']);
    expect(names(review)).toEqual(['Nina Vidal', 'Sara Soto']);
    expect(annotation).toHaveTextContent('carga abierta: 2');
    expect(review).toHaveTextContent('especialidad: mamíferos');
    expect(review).toHaveTextContent('acceso hasta el 31 oct 2025');
    expect(
      inputsOf(core, '/annotation/list_assignable_people').map((each) => each.batches),
    ).toEqual([[BATCH], [REVIEW]]);
    expect(screen.getByText('2 lotes elegidos')).toBeInTheDocument();
  });

  it('says E1 on the batch whose kind nobody can take, and offers the other', async () => {
    const core = show();
    core.inner.answer(
      '/annotation/list_assignable_people',
      done(ASSIGNABLE.filter((each) => each.roles.includes('annotator'))),
    );

    const dialog = await distribute(CODE, REVIEW_CODE);

    const review = await section(dialog, REVIEW_CODE);
    expect(review).toHaveTextContent('Nadie activo tiene el rol que pide este lote');
    const annotation = await section(dialog, CODE);
    expect(annotation).not.toHaveTextContent('Nadie activo');
    expect(person(annotation, 'Teo Lara')).toBeInTheDocument();
  });

  it('keeps what one batch says off the other', async () => {
    const core = new AssignCore();
    core.figures.set(HELD, { held_off: { person: TEO, note: 'vídeos rotos' } });
    core.inner
      .answer(
        '/annotation/list_batches_with_open_fields',
        done([{ batch: HELD, open_fields: [SPECIES], people: [PILAR] }]),
      )
      .answer(
        '/annotation/list_refused_people',
        done([{ batch: BATCH, person: TEO, reason: 'PersonInactive', restricted_field: null }]),
      )
      .answer(
        '/annotation/list_room_warnings',
        done([{ batch: BATCH, person: TEO, free_room: 1, media_size: 1, room_above_floor: 1 }]),
      );
    show(core);
    const dialog = await distribute(CODE, HELD_CODE);
    const held = await section(dialog, HELD_CODE);
    const free = await section(dialog, CODE);

    await userEvent.click(person(free, 'Teo Lara'));
    await userEvent.click(person(held, 'Iris Mora'));

    await waitFor(() => {
      expect(free).toHaveTextContent('está inactiva');
    });
    expect(free).toHaveTextContent('Aviso, no bloquea');
    expect(held).not.toHaveTextContent('está inactiva');
    expect(held).not.toHaveTextContent('Aviso, no bloquea');
    expect(held).toHaveTextContent('Ya lo tienen Pilar Rivas (en curso) y Teo Lara (emitida).');
    expect(held).toHaveTextContent('Fuera de la oferta: Teo Lara lo devolvió');
    expect(held).toHaveTextContent('queda 1 campo abierto');
    expect(free).not.toHaveTextContent('Ya lo tiene');
    expect(free).not.toHaveTextContent('Fuera de la oferta');
    expect(free).not.toHaveTextContent('campo abierto');
    expect(dialog).toHaveTextContent('El lote sigue fuera de la oferta por el problema');
  });

  it('says that a batch leaves the offer once nobody else fits, and counts its assignments', async () => {
    const core = show();
    core.inner.answer(
      '/annotation/list_batch_needs',
      done([{ batch: BATCH, answers_needed: 1, more_people_allowed: 2 }]),
    );
    const dialog = await distribute(CODE);
    const batch = await section(dialog, CODE);
    expect(batch).toHaveTextContent('Le falta 1 respuesta');
    expect(batch).toHaveTextContent('admite 2 personas más');

    await userEvent.click(person(batch, 'Teo Lara'));
    await userEvent.click(person(batch, 'Iris Mora'));

    expect(dialog).toHaveTextContent(
      '2 asignaciones, cada una Emitida. El lote sale de la oferta de anotación, y vuelve',
    );
  });

  it('names those who work the batch when it refuses one person too many (E7)', async () => {
    const core = show();
    core.inner.answer(
      '/annotation/list_refused_people',
      done([
        { batch: BATCH, person: IRIS, reason: 'RuleNeedsNoMorePeople', restricted_field: null },
      ]),
    );
    const dialog = await distribute(CODE);
    const batch = await section(dialog, CODE);

    await userEvent.click(person(batch, 'Teo Lara'));
    await userEvent.click(person(batch, 'Iris Mora'));

    expect(await within(batch).findByText(/Con Teo Lara, el lote ya tiene/)).toHaveTextContent(
      'Iris Mora queda fuera',
    );
    expect(dialog).toHaveTextContent(
      `${CODE} para Teo Lara: 1 asignación, Emitida. El lote sigue en la oferta de anotación, para 2 más.`,
    );
  });

  it('lists no receiver when the core refuses everyone she names', async () => {
    const core = show();
    core.inner.answer(
      '/annotation/list_refused_people',
      done([{ batch: BATCH, person: TEO, reason: 'PersonInactive', restricted_field: null }]),
    );
    const dialog = await distribute(CODE);
    const batch = await section(dialog, CODE);

    await userEvent.click(person(batch, 'Teo Lara'));

    await within(batch).findByRole('alert');
    expect(dialog).toHaveTextContent('Nombra al menos a una persona.');
    expect(dialog).not.toHaveTextContent(`${CODE} para`);
  });

  it('names the holders of the batch when it refuses one person too many (E7)', async () => {
    const core = new AssignCore([batchOf(3, { holders: [IRIS] })]);
    core.inner.answer(
      '/annotation/list_refused_people',
      done([
        { batch: BATCH, person: TEO, reason: 'RuleNeedsNoMorePeople', restricted_field: null },
      ]),
    );
    show(core);
    const dialog = await distribute(CODE);
    const batch = await section(dialog, CODE);

    await userEvent.click(person(batch, 'Teo Lara'));

    expect(await within(batch).findByText(/Con Iris Mora, el lote ya tiene/)).toBeInTheDocument();
  });

  it('gives the minutes as the time of the whole batch', async () => {
    const core = new AssignCore();
    core.figures.set(BATCH, { expected_minutes: 'PT12M' });
    show(core);

    const dialog = await distribute(CODE);

    expect(await section(dialog, CODE)).toHaveTextContent('unos 12 min en total.');
  });

  it('takes a batch out of the choice on the second click', async () => {
    show();
    const box = await screen.findByRole('checkbox', { name: `Elegir ${CODE}` });
    await userEvent.click(box);

    await userEvent.click(box);

    await userEvent.click(screen.getByRole('button', { name: 'Asignar personas' }));
    expect(screen.getByText(/Elige primero los lotes/)).toBeInTheDocument();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('keeps her choice when she abandons, and clears it once the assignments are issued', async () => {
    show();
    const first = await distribute(CODE);
    await userEvent.click(person(await section(first, CODE), 'Teo Lara'));
    await userEvent.click(within(first).getByRole('button', { name: 'Abandonar' }));
    const box = screen.getByRole('checkbox', { name: `Elegir ${CODE}` });
    expect(box).toBeChecked();

    await userEvent.click(screen.getByRole('button', { name: 'Asignar personas' }));
    const dialog = await screen.findByRole('dialog', { name: 'Asignar personas' });
    await userEvent.click(person(await section(dialog, CODE), 'Teo Lara'));
    await waitFor(() => {
      expect(confirmButton(dialog)).toBeEnabled();
    });
    await userEvent.click(confirmButton(dialog));
    await userEvent.click(await screen.findByRole('button', { name: 'Volver a los lotes' }));

    await waitFor(() => {
      expect(screen.getByRole('checkbox', { name: `Elegir ${CODE}` })).not.toBeChecked();
    });
  });

  it('keeps her choice when she abandons after the core refused the act', async () => {
    const core = show();
    core.inner.answer('/annotation/assign_batch', refused(409, 'BatchNoLongerOnOffer'));
    const dialog = await distribute(CODE);
    await userEvent.click(person(await section(dialog, CODE), 'Teo Lara'));
    await waitFor(() => {
      expect(confirmButton(dialog)).toBeEnabled();
    });
    await userEvent.click(confirmButton(dialog));
    await within(dialog).findByText(/ya no está en oferta/);

    await userEvent.click(within(dialog).getByRole('button', { name: 'Abandonar' }));

    expect(screen.getByRole('checkbox', { name: `Elegir ${CODE}` })).toBeChecked();
  });

  it.each([
    ['after', false],
    ['before', true],
  ])(
    'keeps a batch that got nobody chosen, when she leaves %s PACHA lists them',
    async (_, waiting) => {
      const core = show();
      if (waiting) {
        core.stalled.add('/annotation/list_issued_assignments');
      }
      const dialog = await distribute(CODE, HELD_CODE, REVIEW_CODE);
      await userEvent.click(person(await section(dialog, CODE), 'Teo Lara'));
      await userEvent.click(person(await section(dialog, HELD_CODE), 'Iris Mora'));
      await waitFor(() => {
        expect(confirmButton(dialog)).toBeEnabled();
      });
      await userEvent.click(confirmButton(dialog));
      await waitFor(() => {
        expect(inputsOf(core, '/annotation/assign_batch')).toHaveLength(1);
      });
      if (!waiting) {
        await screen.findByRole('dialog', { name: 'Asignaciones emitidas' });
      }

      await userEvent.keyboard('{Escape}');

      await waitFor(() => {
        expect(screen.getByRole('checkbox', { name: `Elegir ${CODE}` })).not.toBeChecked();
      });
      expect(screen.getByRole('checkbox', { name: `Elegir ${HELD_CODE}` })).not.toBeChecked();
      expect(screen.getByRole('checkbox', { name: `Elegir ${REVIEW_CODE}` })).toBeChecked();
    },
  );

  it('still distributes a chosen batch that a search hides', async () => {
    show();
    await userEvent.click(await screen.findByRole('checkbox', { name: `Elegir ${CODE}` }));

    await userEvent.type(screen.getByRole('searchbox'), 'ninguno');

    expect(screen.queryByRole('checkbox', { name: `Elegir ${CODE}` })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Asignar personas' }));
    const dialog = await screen.findByRole('dialog', { name: 'Asignar personas' });
    expect(await section(dialog, CODE)).toBeInTheDocument();
  });

  it('never blocks «Asignar» when it cannot read the room on the computers', async () => {
    const core = show();
    core.inner.answer('/annotation/list_room_warnings', refused(503, 'Unavailable'));
    const dialog = await distribute(CODE);

    await userEvent.click(person(await section(dialog, CODE), 'Teo Lara'));

    await waitFor(() => {
      expect(confirmButton(dialog)).toBeEnabled();
    });
  });

  it.each([
    '/annotation/list_assignable_people',
    '/annotation/list_batch_needs',
    '/annotation/list_excluded_batches',
    '/annotation/list_batch_field_needs',
  ] as const)('shows the failure of %s and no batch', async (path) => {
    const core = show();
    core.inner.answer(path, refused(503, 'Unavailable'));

    const dialog = await distribute(REVIEW_CODE);

    expect(await within(dialog).findByRole('alert')).toBeInTheDocument();
    expect(within(dialog).queryByRole('region', { name: REVIEW_CODE })).not.toBeInTheDocument();
  });

  it('says that the check of the names failed, and keeps the button off', async () => {
    const core = show();
    core.inner.answer('/annotation/list_refused_people', refused(503, 'Unavailable'));
    const dialog = await distribute(CODE);

    await userEvent.click(person(await section(dialog, CODE), 'Teo Lara'));

    expect(await within(dialog).findByRole('alert')).toBeInTheDocument();
    expect(confirmButton(dialog)).toBeDisabled();
  });

  it('drops the notice of the empty choice once she chooses a batch', async () => {
    show();
    await userEvent.click(await screen.findByRole('button', { name: 'Asignar personas' }));

    await userEvent.click(screen.getByRole('checkbox', { name: `Elegir ${CODE}` }));

    expect(screen.queryByText(/Elige primero los lotes/)).not.toBeInTheDocument();
  });
});

describe('where the focus goes when a dialog closes', () => {
  it('returns to «Asignar personas» after the assignments were issued', async () => {
    show();
    const dialog = await distribute(CODE);
    await userEvent.click(person(await section(dialog, CODE), 'Teo Lara'));
    await waitFor(() => {
      expect(confirmButton(dialog)).toBeEnabled();
    });
    await userEvent.click(confirmButton(dialog));

    await userEvent.click(await screen.findByRole('button', { name: 'Volver a los lotes' }));

    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Asignar personas' })).toHaveFocus();
    });
  });

  it('returns to the menu of the row after the people of a batch', async () => {
    show();
    const dialog = await openPeople();

    await userEvent.click(within(dialog).getByRole('button', { name: 'Volver a los lotes' }));

    await waitFor(() => {
      expect(screen.getByRole('button', { name: `Acciones de ${HELD_CODE}` })).toHaveFocus();
    });
  });
});

describe('the list of batches', () => {
  it('marks only the batch held off the offer, with the person and her note (V9)', async () => {
    const core = new AssignCore();
    core.figures.set(HELD, { held_off: { person: TEO, note: 'vídeos rotos' } });
    show(core);

    const row = (await screen.findByRole('checkbox', { name: `Elegir ${HELD_CODE}` })).closest(
      'tr',
    );

    expect(row).toHaveTextContent(
      'Fuera de la oferta: Teo Lara lo devolvió por un problema con los medios. «vídeos rotos»',
    );
    const free = screen.getByRole('checkbox', { name: `Elegir ${CODE}` }).closest('tr');
    expect(free).not.toHaveTextContent('Fuera de la oferta');
  });
});

// Opens the assignments of the held batch from its row's menu.
async function openPeople(): Promise<HTMLElement> {
  await userEvent.click(await screen.findByRole('button', { name: `Acciones de ${HELD_CODE}` }));
  await userEvent.click(await screen.findByRole('menuitem', { name: /Personas y respuestas/ }));
  const dialog = await screen.findByRole('dialog', { name: `Personas de ${HELD_CODE}` });
  await within(dialog).findByText('Pilar Rivas');
  return dialog;
}

async function act(name: string): Promise<HTMLElement> {
  const dialog = await openPeople();
  await userEvent.click(within(dialog).getByRole('button', { name }));
  const next = await screen.findByRole('dialog', { name });
  await within(next).findByRole('textbox', { name: 'Motivo' });
  return next;
}

async function successor(dialog: HTMLElement, name: RegExp): Promise<void> {
  await userEvent.click(within(dialog).getByRole('combobox', { name: 'Por' }));
  await userEvent.click(await screen.findByRole('option', { name }));
}

const reason = (dialog: HTMLElement): Promise<void> =>
  userEvent.type(within(dialog).getByRole('textbox', { name: 'Motivo' }), 'No responde.');

const drop = (dialog: HTMLElement, field: string): Promise<void> =>
  userEvent.click(
    within(within(dialog).getByRole('group', { name: field })).getByRole('radio', {
      name: 'Descartarlas',
    }),
  );

describe('replacing a person (UC-07 V1)', () => {
  it('warns of a late answer and sends the successor, the reason and the fields dropped', async () => {
    const core = show();
    const dialog = await act('Reemplazar a Pilar Rivas');
    expect(dialog).toHaveTextContent('respondió hace poco, el 28 sep 2025');
    expect(dialog).toHaveTextContent(`Respondió por última vez el 28 sep 2025, en ${HELD_CODE}.`);
    const confirm = within(dialog).getByRole('button', { name: 'Reemplazar' });
    await reason(dialog);
    expect(confirm).toBeDisabled();

    await successor(dialog, /Iris Mora/);
    await drop(dialog, 'Especie');
    await waitFor(() => {
      expect(confirm).toBeEnabled();
    });
    await userEvent.click(confirm);

    expect(inputsOf(core, '/annotation/reassign_assignment')).toEqual([
      {
        coordinator: COORDINATOR,
        assignment: assignmentSummary(1).assignment,
        new_holder: IRIS,
        reason: 'No responde.',
        discarded_fields: [SPECIES],
      },
    ]);
  });

  it('says that nobody can take the batch when it looks for a successor (E1)', async () => {
    const core = show();
    core.inner.answer('/annotation/list_assignable_people', refused(409, 'NobodyCanTakeBatches'));
    const dialog = await openPeople();

    await userEvent.click(within(dialog).getByRole('button', { name: 'Reemplazar a Pilar Rivas' }));

    expect(await screen.findByText(/Nadie activo/)).toBeInTheDocument();
  });

  it('keeps the button off until the core has checked the successor', async () => {
    const core = show();
    core.stalled.add('/annotation/list_refused_people');
    const dialog = await act('Reemplazar a Pilar Rivas');
    await reason(dialog);

    await successor(dialog, /Iris Mora/);

    expect(within(dialog).getByRole('button', { name: 'Reemplazar' })).toBeDisabled();
  });

  it('warns of no late answer for a person who has been silent', async () => {
    const core = show();
    core.inner.answer(
      '/annotation/get_last_answer',
      done({ answered_at: '2025-05-01T12:00:00Z', within_notice_days: false }),
    );

    const dialog = await act('Reemplazar a Pilar Rivas');

    expect(dialog).toHaveTextContent('Respondió por última vez el 1 may 2025');
    expect(dialog).not.toHaveTextContent('respondió hace poco');
  });

  it('says that the person has not answered yet', async () => {
    const core = show();
    core.inner.answer(
      '/annotation/get_last_answer',
      done({ answered_at: null, within_notice_days: false }),
    );

    const dialog = await act('Reemplazar a Pilar Rivas');

    expect(dialog).toHaveTextContent('No ha respondido todavía.');
  });

  it('offers nobody who still works the batch', async () => {
    show();
    const dialog = await act('Reemplazar a Pilar Rivas');

    await userEvent.click(within(dialog).getByRole('combobox', { name: 'Por' }));

    expect(screen.queryByRole('option', { name: /Pilar Rivas|Teo Lara/ })).not.toBeInTheDocument();
    expect(screen.getByRole('option', { name: /Iris Mora/ })).toBeInTheDocument();
  });

  it.each([
    ['FieldNotVisible', 'no puede ver el campo «Especie»'],
    ['RuleNeedsNoMorePeople', 'Con Teo Lara, el lote ya tiene'],
  ] as const)(
    'keeps the button off when the core refuses the successor, %s',
    async (why, words) => {
      const core = show();
      core.inner.answer(
        '/annotation/list_refused_people',
        done([{ batch: HELD, person: IRIS, reason: why, restricted_field: SPECIES }]),
      );
      const dialog = await act('Reemplazar a Pilar Rivas');
      await reason(dialog);

      await successor(dialog, /Iris Mora/);

      expect(await within(dialog).findByText(new RegExp(words))).toBeInTheDocument();
      expect(within(dialog).getByRole('button', { name: 'Reemplazar' })).toBeDisabled();
      expect(inputsOf(core, '/annotation/list_refused_people')[0]?.replaced_assignment).toBe(
        assignmentSummary(1).assignment,
      );
    },
  );

  it('says that the check of the successor failed', async () => {
    const core = show();
    core.inner.answer('/annotation/list_refused_people', refused(503, 'Unavailable'));
    const dialog = await act('Reemplazar a Pilar Rivas');
    await reason(dialog);

    await successor(dialog, /Iris Mora/);

    expect(await within(dialog).findByRole('alert')).toBeInTheDocument();
    expect(within(dialog).getByRole('button', { name: 'Reemplazar' })).toBeDisabled();
  });

  it('words the refusal of the replacement', async () => {
    const core = show();
    core.inner.answer('/annotation/reassign_assignment', refused(409, 'PersonAlreadyHoldsBatch'));
    const dialog = await act('Reemplazar a Pilar Rivas');
    await reason(dialog);
    await successor(dialog, /Iris Mora/);
    const confirm = within(dialog).getByRole('button', { name: 'Reemplazar' });
    await waitFor(() => {
      expect(confirm).toBeEnabled();
    });

    await userEvent.click(confirm);

    expect(await within(dialog).findByText('Una persona ya tiene este lote.')).toBeInTheDocument();
  });
});

describe('cancelling an assignment (UC-07 V2)', () => {
  it('cancels with a reason, keeps every answer and warns of no recent answer', async () => {
    const core = show();
    const dialog = await act('Cancelar la asignación de Pilar Rivas');
    const confirm = within(dialog).getByRole('button', { name: 'Cancelar la asignación' });
    expect(confirm).toBeDisabled();
    expect(dialog).not.toHaveTextContent('respondió hace poco');
    expect(dialog).toHaveTextContent('quien coordina puede volver a contarlas');
    expect(inputsOf(core, '/annotation/get_last_answer')).toEqual([]);
    expect(inputsOf(core, '/annotation/list_person_answers')[0]).toEqual({
      coordinator: COORDINATOR,
      person: PILAR,
      assignment: assignmentSummary(1).assignment,
    });
    await reason(dialog);
    // A field that she drops and keeps again is kept.
    await drop(dialog, 'Especie');
    await userEvent.click(
      within(within(dialog).getByRole('group', { name: 'Especie' })).getByRole('radio', {
        name: 'Conservarlas',
      }),
    );

    await userEvent.click(confirm);

    expect(inputsOf(core, '/annotation/cancel_assignment')[0]?.discarded_fields).toEqual([]);
  });

  it('cancels a person who has answered nothing', async () => {
    const core = show();
    core.inner
      .answer('/annotation/get_answer_summary', done({ answer_count: 0, fields: [] }))
      .answer('/annotation/list_person_answers', done([]));
    const dialog = await act('Cancelar la asignación de Pilar Rivas');
    await reason(dialog);

    await userEvent.click(within(dialog).getByRole('button', { name: 'Cancelar la asignación' }));

    expect(inputsOf(core, '/annotation/cancel_assignment')).toHaveLength(1);
  });

  it('shows how the answers compare, with the suggestion of each field', async () => {
    const core = show();
    core.inner.answer(
      '/annotation/list_person_answers',
      done([{ ...ANSWERS[0], final_value: 'venado' }, ...ANSWERS.slice(1)]),
    );
    const dialog = await act('Cancelar la asignación de Pilar Rivas');

    expect(dialog).toHaveTextContent('88 %las demás entre sí: 91 %');
    expect(dialog).toHaveTextContent('58 %no se puede juzgar todavía');
    expect(dialog).toHaveTextContent('sugiere conservarlas');
    expect(dialog).toHaveTextContent('no sugiere nada');
    expect(dialog).not.toHaveTextContent('Las demás son de campos');
    await userEvent.click(within(dialog).getByRole('button', { name: /Ver sus 3 respuestas/ }));
    const rows = within(dialog)
      .getAllByRole('row')
      .map((row) => [...row.children].map((cell) => cell.textContent));
    expect(rows).toEqual([
      ['Su respuesta', 'Delante', 'Final'],
      ['oso andino', 'tapir', 'venado'],
      ['tapir', 'tapir', '—'],
      ['tapir', 'tapir', '—'],
    ]);
  });

  it('gives only the true reason of a hidden answer when she cannot open it', async () => {
    const core = show();
    core.inner.answer('/annotation/get_answer_summary', done({ answer_count: 5, fields: [] }));

    const dialog = await act('Cancelar la asignación de Pilar Rivas');

    expect(dialog).toHaveTextContent('Las demás son de campos que aún no son Final.');
    expect(dialog).not.toHaveTextContent('puedes abrir');
  });

  it('opens a hidden sequence only after her warning', async () => {
    const held = batchOf(1, { holders: [COORDINATOR, PILAR] });
    const core = new AssignCore([held]);
    core.inner
      .answer('/annotation/get_answer_summary', done({ answer_count: 5, fields: [] }))
      .answer(
        '/annotation/list_waiting_sequences',
        done([{ sequence: uuid(101, 0), waiting_fields: [SPECIES] }]),
      );
    show(core);
    const dialog = await act('Cancelar la asignación de Pilar Rivas');
    expect(dialog).toHaveTextContent('muestra 3 de sus 5 respuestas');
    expect(dialog).toHaveTextContent('que puedes abrir a propósito');

    await userEvent.click(
      within(dialog).getByRole('button', { name: 'Mostrar las respuestas de la secuencia 1' }),
    );
    expect(inputsOf(core, '/annotation/open_sequence_answers')).toEqual([]);
    await userEvent.click(within(dialog).getByRole('button', { name: 'Mostrar de todos modos' }));

    expect(inputsOf(core, '/annotation/open_sequence_answers')).toEqual([
      { coordinator: COORDINATOR, sequence: uuid(101, 0) },
    ]);
  });

  it('opens a field of a review batch that she holds, and words a refusal', async () => {
    const held = batchOf(1, { kind: 'Review', holders: [COORDINATOR, PILAR] });
    const core = new AssignCore([held]);
    core.inner
      .answer('/annotation/get_answer_summary', done({ answer_count: 5, fields: [] }))
      .answer('/annotation/open_field_answers', refused(503, 'Unavailable'));
    show(core);
    const dialog = await act('Cancelar la asignación de Pilar Rivas');

    await userEvent.click(within(dialog).getByRole('button', { name: 'Mostrar el campo 1' }));
    await userEvent.click(within(dialog).getByRole('button', { name: 'Mostrar de todos modos' }));

    expect(inputsOf(core, '/annotation/open_field_answers')).toEqual([
      { coordinator: COORDINATOR, fields_of_a_sequence: [uuid(32, 9)] },
    ]);
    expect(inputsOf(core, '/annotation/list_waiting_sequences')).toEqual([]);
    expect(await within(dialog).findByRole('alert')).toBeInTheDocument();
  });

  it('words the refusal of the cancellation', async () => {
    const core = show();
    core.inner.answer('/annotation/cancel_assignment', refused(409, 'PersonMayNotHoldBatch'));
    const dialog = await act('Cancelar la asignación de Pilar Rivas');
    await reason(dialog);

    await userEvent.click(within(dialog).getByRole('button', { name: 'Cancelar la asignación' }));

    expect(
      await within(dialog).findByText('Una persona no puede tener este lote.'),
    ).toBeInTheDocument();
  });
});

// Teo Lara's Complete assignment on the held batch.
const FINISHED = uuid(30, 9);

// A row of the report on the held batch, Complete unless a test says otherwise.
const finishedRow = (
  over: Partial<Parameters<typeof assignmentOf>[1]> = {},
): ReturnType<typeof assignmentOf> =>
  assignmentOf(batchOf(1), {
    assignment: FINISHED,
    holder: TEO,
    person: 'Teo Lara',
    state: 'Complete',
    progress: { answered: 4, total: 4 },
    ...over,
  });

// Teo Lara has finished the held batch, which Pilar Rivas still works.
function finished(core = new AssignCore()): AssignCore {
  core.atWork = [assignmentSummary(1)];
  core.assignments = [finishedRow()];
  return core;
}

// Opens the discard from the row of Teo Lara, as the coordinator does.
async function openDiscard(): Promise<HTMLElement> {
  const name = 'Descartar las respuestas de Teo Lara';
  const list = await openPeople();
  await userEvent.click(within(list).getByRole('button', { name }));
  return screen.findByRole('dialog', { name });
}

// The same dialog once it has read what it compares.
async function discardPicture(): Promise<HTMLElement> {
  const dialog = await openDiscard();
  await within(dialog).findByRole('textbox', { name: 'Motivo' });
  return dialog;
}

const discardButton = (dialog: HTMLElement): HTMLElement =>
  within(dialog).getByRole('button', { name: 'Descartar sus respuestas' });

describe('discarding the answers of a Complete assignment (UC-07 V5)', () => {
  it('offers the discard on the Complete rows of the batch, and on none of an escalation', async () => {
    const core = show(finished());
    core.assignments = [
      finishedRow(),
      finishedRow({
        assignment: uuid(30, 10),
        holder: SARA,
        person: 'Sara Soto',
        kind: 'escalation',
      }),
    ];

    const list = await openPeople();

    const [pilar, teo, ...more] = within(list).getAllByRole('listitem');
    expect(more).toEqual([]);
    expect(within(must(pilar)).queryByRole('button', { name: /Descartar/ })).toBeNull();
    expect(teo).toHaveTextContent('Teo LaraCompletada');
    expect(within(must(teo)).getAllByRole('button')).toHaveLength(1);
    expect(
      inputsOf(core, '/annotation/list_assignments').map((input) => input.filter),
    ).toContainEqual({
      batch: HELD,
      person: null,
      state: 'Complete',
      period: null,
      read_by: 'Batch',
    });
  });

  it.each([
    ['says that nobody has a batch with no assignment at work or Complete', [], 1],
    ['says nothing of the kind when somebody has finished the batch', [finishedRow()], 0],
  ])('%s', async (_, rows, shown) => {
    const core = show(finished());
    core.atWork = [];
    core.assignments = rows;
    await userEvent.click(await screen.findByRole('button', { name: `Acciones de ${HELD_CODE}` }));

    await userEvent.click(await screen.findByRole('menuitem', { name: /Personas y respuestas/ }));

    const list = await screen.findByRole('dialog', { name: `Personas de ${HELD_CODE}` });
    await within(list).findByRole('list');
    expect(within(list).queryAllByText('Nadie tiene este lote.')).toHaveLength(shown);
  });

  it('discards only once she drops a field, and keeping sends nothing', async () => {
    const core = show(finished());
    const dialog = await discardPicture();
    await reason(dialog);
    expect(discardButton(dialog)).toBeDisabled();

    await userEvent.click(within(dialog).getByRole('button', { name: 'Conservarlas' }));

    expect(inputsOf(core, '/annotation/discard_assignment_answers')).toEqual([]);
    expect(
      await screen.findByRole('dialog', { name: `Personas de ${HELD_CODE}` }),
    ).not.toHaveTextContent('PACHA guardó');
  });

  it('discards the fields she chose and says that the assignment stays Complete', async () => {
    const core = show(finished());
    const dialog = await discardPicture();
    await reason(dialog);
    await drop(dialog, 'Especie');

    await userEvent.click(discardButton(dialog));

    const about = { coordinator: COORDINATOR, assignment: FINISHED };
    expect(inputsOf(core, '/annotation/get_answer_summary')).toEqual([about]);
    expect(inputsOf(core, '/annotation/list_person_answers')).toEqual([{ ...about, person: TEO }]);
    expect(inputsOf(core, '/annotation/discard_assignment_answers')).toEqual([
      { ...about, reason: 'No responde.', discarded_fields: [SPECIES] },
    ]);
    const list = await screen.findByRole('dialog', { name: `Personas de ${HELD_CODE}` });
    expect(list).toHaveTextContent('La asignación sigue Completada');
    expect(list).toHaveTextContent('dejan de contar cuando llegue su registro');
    expect(list).not.toHaveTextContent('La lista la mostrará');
  });

  it('says that none of its answers counts once every field is discarded', async () => {
    const core = finished();
    core.inner
      .answer('/annotation/get_answer_summary', done({ answer_count: 0, fields: [] }))
      .answer('/annotation/list_person_answers', done([]));
    show(core);

    const dialog = await openDiscard();

    expect(
      await within(dialog).findByText(/No queda ninguna respuesta suya que cuente/),
    ).toBeInTheDocument();
    expect(discardButton(dialog)).toBeDisabled();
    expect(within(dialog).queryByRole('textbox')).not.toBeInTheDocument();
    expect(dialog).not.toHaveTextContent('vuelve a la oferta');
    expect(within(dialog).queryByRole('button', { name: 'Conservarlas' })).not.toBeInTheDocument();
    expect(within(dialog).getByRole('button', { name: 'Volver' })).toBeInTheDocument();
  });

  it('shows the answers that differ, what a discard changes and what PACHA suggests', async () => {
    const core = finished();
    core.inner.answer(
      '/annotation/get_answer_summary',
      done({
        answer_count: 3,
        fields: [{ field: SPECIES, person_match: 0.58, others_match: 0.92, suggestion: 'Discard' }],
      }),
    );
    show(core);

    const dialog = await discardPicture();

    expect(dialog).toHaveTextContent('cómo se comparan sus 3 respuestas');
    expect(dialog).toHaveTextContent('sugiere descartarlas');
    expect(dialog).toHaveTextContent('vuelve a la oferta mientras le falten personas');
    expect(dialog).toHaveTextContent('Teo Lara puede recibir de nuevo este lote');
    expect(dialog).not.toHaveTextContent('¿Qué haces con');
    const differing = within(dialog).getByRole('table', { name: 'Las primeras que no coinciden' });
    expect(within(differing).getAllByRole('row')).toHaveLength(2);
    expect(differing).toHaveTextContent('oso andino');
  });
});

describe('what an act sends and what the screen reads again', () => {
  const readsOfTheList = (core: AssignCore): number =>
    inputsOf(core, '/annotation/list_batches_to_distribute').length;

  const cancelButton = (dialog: HTMLElement): HTMLElement =>
    within(dialog).getByRole('button', { name: 'Cancelar la asignación' });

  it('sends the reason without the spaces around it, then reads both lists again', async () => {
    const core = show();
    const dialog = await act('Cancelar la asignación de Pilar Rivas');
    await userEvent.type(within(dialog).getByRole('textbox', { name: 'Motivo' }), '  Se mudó.  ');
    const list = readsOfTheList(core);
    const holdings = inputsOf(core, '/annotation/list_open_assignments').length;

    await userEvent.click(cancelButton(dialog));

    expect(inputsOf(core, '/annotation/cancel_assignment')[0]?.reason).toBe('Se mudó.');
    await waitFor(() => {
      expect(readsOfTheList(core)).toBeGreaterThan(list);
    });
    expect(inputsOf(core, '/annotation/list_open_assignments').length).toBeGreaterThan(holdings);
    // The record has not arrived, so the list still shows the assignment, and she is told why.
    const back = await screen.findByRole('dialog', { name: `Personas de ${HELD_CODE}` });
    expect(back).toHaveTextContent('cuando llegue su registro, así que no la repitas');
  });

  it('sends an act once while the core takes its time', async () => {
    const core = show();
    core.stalled.add('/annotation/cancel_assignment');
    const dialog = await act('Cancelar la asignación de Pilar Rivas');
    await reason(dialog);

    await userEvent.click(cancelButton(dialog));

    expect(cancelButton(dialog)).toBeDisabled();
  });

  it('stops at the failure when her last answer cannot be read (V1)', async () => {
    const core = show();
    core.inner.answer('/annotation/get_last_answer', refused(503, 'Unavailable'));
    const dialog = await openPeople();

    await userEvent.click(within(dialog).getByRole('button', { name: 'Reemplazar a Pilar Rivas' }));

    const next = await screen.findByRole('dialog', { name: 'Reemplazar a Pilar Rivas' });
    expect(await within(next).findByRole('alert')).toBeInTheDocument();
    expect(within(next).queryByRole('textbox')).not.toBeInTheDocument();
  });

  it('reads the answers again after it opens a sequence and closes the warning', async () => {
    const held = batchOf(1, { holders: [COORDINATOR, PILAR] });
    const core = new AssignCore([held]);
    core.inner
      .answer('/annotation/get_answer_summary', done({ answer_count: 5, fields: [] }))
      .answer(
        '/annotation/list_waiting_sequences',
        done([{ sequence: uuid(101, 0), waiting_fields: [SPECIES] }]),
      );
    show(core);
    const dialog = await act('Cancelar la asignación de Pilar Rivas');
    const reads = inputsOf(core, '/annotation/list_person_answers').length;
    await userEvent.click(
      within(dialog).getByRole('button', { name: 'Mostrar las respuestas de la secuencia 1' }),
    );

    await userEvent.click(within(dialog).getByRole('button', { name: 'Mostrar de todos modos' }));

    await waitFor(() => {
      expect(inputsOf(core, '/annotation/list_person_answers').length).toBeGreaterThan(reads);
    });
    expect(
      within(dialog).queryByRole('button', { name: 'Mostrar de todos modos' }),
    ).not.toBeInTheDocument();
  });

  it('asks for no hidden sequence or field of an annotation batch she does not hold', async () => {
    const core = show();

    await act('Cancelar la asignación de Pilar Rivas');

    expect(inputsOf(core, '/annotation/list_waiting_sequences')).toEqual([]);
    expect(inputsOf(core, '/annotation/list_batch_field_needs')).toEqual([]);
  });

  it('says that a released batch is still held, and reads the list again', async () => {
    const core = show();
    core.inner.answer(
      '/annotation/get_batch_to_distribute',
      done(figuresOf(batchOf(1), { held_off: { person: TEO, note: 'vídeos rotos' } })),
    );
    const dialog = await openPeople();
    const list = readsOfTheList(core);

    await userEvent.click(within(dialog).getByRole('button', { name: 'Volver a ofrecer el lote' }));

    expect(await within(dialog).findByText(/sigue fuera de la oferta/i)).toBeInTheDocument();
    await waitFor(() => {
      expect(readsOfTheList(core)).toBeGreaterThan(list);
    });
  });

  it('releases a batch once while the core takes its time', async () => {
    const core = show();
    core.stalled.add('/annotation/release_batch');
    core.inner.answer(
      '/annotation/get_batch_to_distribute',
      done(figuresOf(batchOf(1), { held_off: { person: TEO, note: 'vídeos rotos' } })),
    );
    const dialog = await openPeople();
    const release = within(dialog).getByRole('button', { name: 'Volver a ofrecer el lote' });

    await userEvent.click(release);

    expect(release).toBeDisabled();
  });

  it('reads the list of batches again when she leaves the dialog of the names', async () => {
    const core = show();
    const dialog = await distribute(CODE);
    const list = readsOfTheList(core);

    await userEvent.click(within(dialog).getByRole('button', { name: 'Abandonar' }));

    await waitFor(() => {
      expect(readsOfTheList(core)).toBeGreaterThan(list);
    });
  });
});

describe('a held batch and what the batch needs (UC-07 V8, V9, E8)', () => {
  it('lists the assignments at work of the batch, asked for each holder', async () => {
    const core = show();
    core.atWork = [
      assignmentSummary(1, { sequences_left: 1 }),
      assignmentSummary(2, { holder: TEO, state: 'Issued' }),
      assignmentSummary(3, { batch: BATCH }),
    ];
    core.inner.answer(
      '/annotation/get_batch_to_distribute',
      done(
        figuresOf(batchOf(1), {
          silent_assignments: [
            {
              assignment: assignmentSummary(1).assignment,
              batch: HELD,
              person: PILAR,
              since: '2025-09-28',
            },
          ],
        }),
      ),
    );

    const dialog = await openPeople();

    const [pilar, teo, ...more] = within(dialog).getAllByRole('listitem');
    expect(more).toEqual([]);
    expect(dialog).not.toHaveTextContent('Nadie tiene este lote');
    expect(pilar).toHaveTextContent('En curso · falta 1 secuencia · sin responder desde el 28 sep');
    expect(teo).toHaveTextContent('Emitida · faltan 2 secuencias');
    expect(teo).not.toHaveTextContent('sin responder');
    expect(within(dialog).queryByRole('button', { name: /Descartar/ })).not.toBeInTheDocument();
    expect(inputsOf(core, '/annotation/list_open_assignments')).toEqual([
      { member: COORDINATOR, holder: PILAR },
      { member: COORDINATOR, holder: TEO },
    ]);
  });

  it.each([
    '/annotation/list_open_assignments',
    '/annotation/list_assignments',
    '/annotation/get_batch_to_distribute',
  ] as const)('shows the failure of %s', async (path) => {
    const core = show();
    core.failing.add(path);
    core.inner.answer(path, refused(503, 'Unavailable'));
    await userEvent.click(await screen.findByRole('button', { name: `Acciones de ${HELD_CODE}` }));

    await userEvent.click(await screen.findByRole('menuitem', { name: /Personas y respuestas/ }));

    expect(await screen.findByRole('alert')).toBeInTheDocument();
  });

  it('shows nothing of another batch', async () => {
    const core = show();
    core.inner
      .answer(
        '/annotation/list_batches_with_open_fields',
        done([{ batch: BATCH, open_fields: [SPECIES], people: [PILAR] }]),
      )
      .answer(
        '/media/list_media_shortfalls',
        done([
          {
            batch: BATCH,
            person: PILAR,
            room_needed: 1,
            room_free_above_floor: 0,
            sequences_waiting: 1,
          },
        ]),
      );

    const dialog = await openPeople();

    expect(dialog).not.toHaveTextContent('campo abierto');
    expect(dialog).not.toHaveTextContent('los medios piden');
  });

  it('releases a batch held off the offer and says that it is back', async () => {
    const core = show();
    core.inner.answer(
      '/annotation/get_batch_to_distribute',
      done(figuresOf(batchOf(1), { held_off: { person: TEO, note: 'vídeos rotos' } })),
    );
    const dialog = await openPeople();
    expect(dialog).toHaveTextContent(
      'Fuera de la oferta: Teo Lara lo devolvió por un problema con los medios. «vídeos rotos»',
    );
    core.inner.answer('/annotation/get_batch_to_distribute', done(figuresOf(batchOf(1))));

    await userEvent.click(within(dialog).getByRole('button', { name: 'Volver a ofrecer el lote' }));

    expect(inputsOf(core, '/annotation/release_batch')).toEqual([
      { coordinator: COORDINATOR, batch: HELD },
    ]);
    expect(await within(dialog).findByText('El lote vuelve a la oferta.')).toBeInTheDocument();
  });

  it('words the refusal of a release', async () => {
    const core = show();
    core.inner
      .answer(
        '/annotation/get_batch_to_distribute',
        done(figuresOf(batchOf(1), { held_off: { person: TEO, note: 'vídeos rotos' } })),
      )
      .answer('/annotation/release_batch', refused(503, 'Unavailable'));
    const dialog = await openPeople();

    await userEvent.click(within(dialog).getByRole('button', { name: 'Volver a ofrecer el lote' }));

    expect(await within(dialog).findByRole('alert')).toBeInTheDocument();
  });

  it('marks the silent person, the open fields and the computer without room', async () => {
    const core = show();
    core.inner
      .answer(
        '/annotation/get_batch_to_distribute',
        done(
          figuresOf(batchOf(1), {
            silent_assignments: [
              {
                assignment: assignmentSummary(1).assignment,
                batch: HELD,
                person: PILAR,
                since: '2025-09-28',
              },
            ],
          }),
        ),
      )
      .answer(
        '/annotation/list_batches_with_open_fields',
        done([{ batch: HELD, open_fields: [SPECIES], people: [PILAR] }]),
      )
      .answer(
        '/media/list_media_shortfalls',
        done([
          {
            batch: HELD,
            person: PILAR,
            room_needed: 1_932_735_283,
            room_free_above_floor: 0,
            sequences_waiting: 2,
          },
        ]),
      );

    const dialog = await openPeople();

    expect(dialog).toHaveTextContent('sin responder desde el 28 sep 2025');
    expect(dialog).toHaveTextContent('1 campo abierto');
    expect(dialog).toHaveTextContent('2 secuencias esperan: los medios piden 1,8 GB');
  });
});

describe('the days of the notice (UC-07 V7, E9)', () => {
  async function idle(): Promise<HTMLElement> {
    await userEvent.click(await screen.findByRole('button', { name: 'Aviso sin respuesta' }));
    return screen.findByRole('dialog', { name: 'Aviso de asignaciones sin respuesta' });
  }

  it('refuses a number under one and sends nothing', async () => {
    const core = show();
    const dialog = await idle();
    await userEvent.type(within(dialog).getByRole('textbox'), '0');

    await userEvent.click(within(dialog).getByRole('button', { name: 'Guardar' }));

    expect(dialog).toHaveTextContent('un número entero desde 1');
    expect(inputsOf(core, '/annotation/set_assignment_idle_days')).toEqual([]);
  });

  it('never steps under one day', async () => {
    const core = show();
    const dialog = await idle();
    await userEvent.type(within(dialog).getByRole('textbox'), '1');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Un día menos' }));

    await userEvent.click(within(dialog).getByRole('button', { name: 'Guardar' }));

    expect(inputsOf(core, '/annotation/set_assignment_idle_days')[0]?.assignment_idle_days).toBe(1);
  });

  it('words the refusal of the days', async () => {
    const core = show();
    core.inner.answer('/annotation/set_assignment_idle_days', refused(409, 'IdleDaysBelowOne'));
    const dialog = await idle();
    await userEvent.click(within(dialog).getByRole('button', { name: 'Un día más' }));

    await userEvent.click(within(dialog).getByRole('button', { name: 'Guardar' }));

    expect(await within(dialog).findByRole('alert')).toHaveTextContent('número entero desde 1');
  });

  it('saves the days for the organisation', async () => {
    const core = show();
    const dialog = await idle();
    await userEvent.click(within(dialog).getByRole('button', { name: 'Un día más' }));
    const list = inputsOf(core, '/annotation/list_batches_to_distribute').length;

    await userEvent.click(within(dialog).getByRole('button', { name: 'Guardar' }));

    expect(inputsOf(core, '/annotation/set_assignment_idle_days')).toEqual([
      { coordinator: COORDINATOR, assignment_idle_days: 15 },
    ]);
    expect(await screen.findByText('El plazo del aviso se guardó.')).toBeInTheDocument();
    await waitFor(() => {
      expect(inputsOf(core, '/annotation/list_batches_to_distribute').length).toBeGreaterThan(list);
    });
  });
});

describe('the doors that stay shut in the dialog of an act', () => {
  const held = (): AssignCore => {
    const core = new AssignCore([batchOf(1, { holders: [COORDINATOR, PILAR] })]);
    core.inner
      .answer('/annotation/get_answer_summary', done({ answer_count: 5, fields: [] }))
      .answer(
        '/annotation/list_waiting_sequences',
        done([{ sequence: uuid(101, 0), waiting_fields: [SPECIES] }]),
      );
    return core;
  };

  it('opens nothing when she chooses «No mostrar»', async () => {
    const core = held();
    show(core);
    const dialog = await act('Cancelar la asignación de Pilar Rivas');
    await userEvent.click(
      within(dialog).getByRole('button', { name: 'Mostrar las respuestas de la secuencia 1' }),
    );

    await userEvent.click(within(dialog).getByRole('button', { name: 'No mostrar' }));

    expect(dialog).not.toHaveTextContent('¿Mostrar?');
    expect(inputsOf(core, '/annotation/open_sequence_answers')).toEqual([]);
  });

  // A review batch with three doubtful fields: one Final, one whose answer shows and one hidden.
  const reviewed = (needs: readonly (readonly [number, number])[]): AssignCore => {
    const core = new AssignCore([batchOf(1, { kind: 'Review', holders: [PILAR] })]);
    core.inner
      .answer('/annotation/get_answer_summary', done({ answer_count: 5, fields: [] }))
      .answer(
        '/annotation/list_batch_field_needs',
        done(
          needs.map(([field, needed]) => ({
            sequence_field: uuid(32, field),
            agreeing_answers_needed: needed,
          })),
        ),
      );
    return core;
  };

  it('offers to open only the fields still hidden, also on a batch she does not hold', async () => {
    const core = reviewed([
      [7, 0],
      [1, 1],
      [9, 2],
    ]);
    show(core);
    const dialog = await act('Cancelar la asignación de Pilar Rivas');
    expect(dialog).toHaveTextContent('que puedes abrir a propósito');
    expect(within(dialog).getAllByRole('button', { name: /^Mostrar el campo/ })).toHaveLength(1);

    await userEvent.click(within(dialog).getByRole('button', { name: 'Mostrar el campo 1' }));
    await userEvent.click(within(dialog).getByRole('button', { name: 'Mostrar de todos modos' }));

    expect(inputsOf(core, '/annotation/open_field_answers')).toEqual([
      { coordinator: COORDINATOR, fields_of_a_sequence: [uuid(32, 9)] },
    ]);
  });

  it('offers to open nothing when every field is Final or already shows', async () => {
    show(
      reviewed([
        [7, 0],
        [1, 1],
      ]),
    );

    const dialog = await act('Cancelar la asignación de Pilar Rivas');

    expect(dialog).toHaveTextContent('Las demás son de campos que aún no son Final.');
    expect(within(dialog).queryByRole('button', { name: /^Mostrar/ })).not.toBeInTheDocument();
  });

  it('keeps the discard off until she gives a reason (V5)', async () => {
    finished(show());
    const dialog = await discardPicture();

    await drop(dialog, 'Especie');

    expect(discardButton(dialog)).toBeDisabled();
    await reason(dialog);
    expect(discardButton(dialog)).toBeEnabled();
  });

  it('takes a reason of spaces only as no reason', async () => {
    show();
    const dialog = await act('Cancelar la asignación de Pilar Rivas');

    await userEvent.type(within(dialog).getByRole('textbox', { name: 'Motivo' }), '   ');

    expect(within(dialog).getByRole('button', { name: 'Cancelar la asignación' })).toBeDisabled();
  });

  it('gives the open load of each person she may choose', async () => {
    show();
    const dialog = await act('Reemplazar a Pilar Rivas');

    await userEvent.click(within(dialog).getByRole('combobox', { name: 'Por' }));

    expect(screen.getByRole('option', { name: /Iris Mora/ })).toHaveTextContent(
      'Iris Mora · anotador · 2 lotes abiertos',
    );
  });

  it.each([
    '/annotation/get_answer_summary',
    '/annotation/list_person_answers',
    '/annotation/list_assignable_people',
  ] as const)('shows the failure of %s and no act', async (path) => {
    const core = show();
    core.inner.answer(path, refused(503, 'Unavailable'));
    const list = await openPeople();

    await userEvent.click(within(list).getByRole('button', { name: 'Reemplazar a Pilar Rivas' }));

    const dialog = await screen.findByRole('dialog', { name: 'Reemplazar a Pilar Rivas' });
    expect(await within(dialog).findByRole('alert')).toBeInTheDocument();
    expect(within(dialog).queryByRole('textbox', { name: 'Motivo' })).not.toBeInTheDocument();
  });

  it('shows at most three of the answers that differ', async () => {
    const core = finished(show());
    core.inner.answer(
      '/annotation/list_person_answers',
      done(
        [1, 2, 3, 4].map((number) => ({
          ...must(ANSWERS[0]),
          answer: uuid(31, number),
          sequence_field: uuid(32, number),
        })),
      ),
    );

    const dialog = await discardPicture();

    const table = within(dialog).getByRole('table', { name: 'Las primeras que no coinciden' });
    expect(within(table).getAllByRole('row')).toHaveLength(4);
  });
});

describe('a silent assignment in the list (UC-07 V6)', () => {
  // Pilar Rivas has been silent since September, and Teo Lara since October, on another batch.
  const silent = (): AssignCore => {
    const core = new AssignCore([batchOf(1, { holders: [PILAR] }), batchOf(3, { holders: [TEO] })]);
    core.atWork = [assignmentSummary(1), assignmentSummary(2, { holder: TEO })];
    core.figures.set(HELD, {
      silent_assignments: [
        {
          assignment: assignmentSummary(1).assignment,
          batch: HELD,
          person: PILAR,
          since: '2025-09-28',
        },
      ],
    });
    core.figures.set(BATCH, {
      silent_assignments: [
        {
          assignment: assignmentSummary(2).assignment,
          batch: BATCH,
          person: TEO,
          since: '2025-10-02',
        },
      ],
    });
    return core;
  };

  it('marks each batch with the person and the date of her silence', async () => {
    show(silent());

    const row = (await screen.findByRole('checkbox', { name: `Elegir ${CODE}` })).closest('tr');

    expect(row).toHaveTextContent('Teo Lara sin responder desde el 2 oct 2025');
    expect(row).not.toHaveTextContent('Pilar Rivas sin responder');
  });

  it('names every silent person of a batch in its row (V6.1)', async () => {
    const core = silent();
    core.figures.set(BATCH, {
      silent_assignments: [
        {
          assignment: assignmentSummary(2).assignment,
          batch: BATCH,
          person: TEO,
          since: '2025-10-02',
        },
        {
          assignment: assignmentSummary(3).assignment,
          batch: BATCH,
          person: IRIS,
          since: '2025-10-05',
        },
      ],
    });
    show(core);

    const row = (await screen.findByRole('checkbox', { name: `Elegir ${CODE}` })).closest('tr');

    expect(row).toHaveTextContent('Teo Lara sin responder desde el 2 oct 2025');
    expect(row).toHaveTextContent('Iris Mora sin responder desde el 5 oct 2025');
  });

  it('reads the count of the band again each time the list is read', async () => {
    const core = show(silent());
    await screen.findByText(/Tiene 2 secuencias del lote sin responder/);
    core.atWork = [assignmentSummary(1, { sequences_left: 1 })];
    const dialog = await distribute(CODE);

    await userEvent.click(within(dialog).getByRole('button', { name: 'Abandonar' }));

    expect(await screen.findByText(/Tiene 1 secuencia del lote sin responder/)).toBeInTheDocument();
  });

  it('shows no count of the earlier silence while the next count loads', async () => {
    const core = show(silent());
    await screen.findByText(/Tiene 2 secuencias del lote sin responder/);
    // Pilar Rivas answers, so the silence of Teo Lara is now the longest.
    core.figures.delete(HELD);
    core.stalled.add('/annotation/list_open_assignments');
    const dialog = await distribute(CODE);

    await userEvent.click(within(dialog).getByRole('button', { name: 'Abandonar' }));

    const title = await screen.findByText(`Teo Lara no responde en ${CODE} desde el 2 oct 2025`);
    expect(title.parentElement).not.toHaveTextContent('del lote sin responder');
  });

  it('marks a silent batch whose assignments the report does not list', async () => {
    const core = silent();
    core.assignments = [];
    show(core);

    const row = (await screen.findByRole('checkbox', { name: `Elegir ${CODE}` })).closest('tr');

    expect(row).toHaveTextContent('Teo Lara sin responder desde el 2 oct 2025');
  });

  it('names the longest silence above the list, with what that person still lacks', async () => {
    const core = silent();
    // Another open assignment of the same person, listed first, whose count is not the silent one's.
    core.atWork = [assignmentSummary(5, { sequences_left: 9 }), ...core.atWork];
    show(core);

    expect(
      await screen.findByText(`Pilar Rivas no responde en ${HELD_CODE} desde el 28 sep 2025`),
    ).toBeInTheDocument();

    expect(await screen.findByText(/Tiene 2 secuencias del lote sin responder/)).toHaveTextContent(
      'PACHA no hace nada por sí solo',
    );
    expect(screen.queryByText(/Teo Lara no responde/)).not.toBeInTheDocument();
  });

  it('opens the replacement of the silent person from the band', async () => {
    const core = silent();
    // The longest silence is on the second row, so the band must open that batch.
    core.figures.set(BATCH, {
      silent_assignments: [
        {
          assignment: assignmentSummary(2).assignment,
          batch: BATCH,
          person: TEO,
          since: '2025-08-01',
        },
      ],
    });
    show(core);

    await userEvent.click(await screen.findByRole('button', { name: 'Reemplazar a Teo Lara' }));

    const dialog = await screen.findByRole('dialog', { name: 'Reemplazar a Teo Lara' });
    await reason(dialog);
    await successor(dialog, /Iris Mora/);
    await waitFor(() => {
      expect(within(dialog).getByRole('button', { name: 'Reemplazar' })).toBeEnabled();
    });
    await userEvent.click(within(dialog).getByRole('button', { name: 'Reemplazar' }));
    expect(inputsOf(core, '/annotation/reassign_assignment')[0]?.assignment).toBe(
      assignmentSummary(2).assignment,
    );
    expect(inputsOf(core, '/annotation/list_refused_people')[0]?.namings[0]?.batch).toBe(BATCH);
  });

  it('gives the focus back to the band once she leaves the batch', async () => {
    show(silent());
    const band = await screen.findByRole('button', { name: 'Reemplazar a Pilar Rivas' });
    await userEvent.click(band);
    const dialog = await screen.findByRole('dialog', { name: 'Reemplazar a Pilar Rivas' });

    await userEvent.click(within(dialog).getByRole('button', { name: 'Volver' }));
    await userEvent.click(await screen.findByRole('button', { name: 'Volver a los lotes' }));

    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Reemplazar a Pilar Rivas' })).toHaveFocus();
    });
  });

  it('keeps the band without the count when it cannot read the assignments', async () => {
    const core = silent();
    core.inner.answer('/annotation/list_open_assignments', refused(503, 'Unavailable'));
    show(core);

    const note = await screen.findByText(/PACHA no hace nada por sí solo/);

    expect(note).toHaveTextContent(`Pilar Rivas no responde en ${HELD_CODE}`);
    expect(note).not.toHaveTextContent('del lote sin responder');
  });

  it('draws no band when nobody is silent', async () => {
    show();

    await screen.findByRole('checkbox', { name: `Elegir ${CODE}` });

    expect(screen.queryByText(/PACHA no hace nada por sí solo/)).not.toBeInTheDocument();
  });
});
