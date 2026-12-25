import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest';

import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import type { OperationInput, OperationPath, OperationResult } from '../../api/local-api.ts';
import { ANSWERS, AssignCore, SUMMARY } from '../assign-batches/fixtures.ts';
import { Batches } from '../batches/Batches.tsx';
import { COORDINATOR, done, must, refused, STILL } from '../batches/fixtures.ts';
import { ROUTES, trailOf } from '../../shell/routes.tsx';
import { REPORT_SCREEN } from './address.ts';
import { ACT, IDLE, PEOPLE } from '../assign-batches/texts.ts';
import { AssignmentsReport } from './AssignmentsReport.tsx';
import {
  ALBA,
  BATCH_A,
  BATCH_B,
  BATCH_C,
  ESCALATION_ROW,
  HISTORY_A,
  HUGO,
  HUGO_ROW,
  IKER,
  IKER_ROW,
  IRENE,
  LOOSE_ESCALATION_ROW,
  PERSON,
  ReportCore,
  rowOf,
  SARA_ROW,
  TODAY,
} from './fixtures.ts';

beforeAll(() => {
  for (const name of ['hasPointerCapture', 'releasePointerCapture', 'scrollIntoView']) {
    Object.defineProperty(Element.prototype, name, { value: () => false, configurable: true });
  }
});

afterEach(() => {
  window.location.hash = '';
  vi.unstubAllEnvs();
});

async function open(core = new ReportCore()): Promise<ReportCore> {
  render(
    <LocalApiProvider api={core}>
      <AssignmentsReport person={PERSON} today={TODAY} />
    </LocalApiProvider>,
  );
  await screen.findByRole('table');
  return core;
}

const sent = <P extends OperationPath>(core: ReportCore, path: P): OperationInput<P>[] =>
  core.calls.filter((call) => call.path === path).map((call) => call.input as OperationInput<P>);

const rowOfText = (text: string): HTMLElement => {
  const found = screen.getAllByRole('row').find((row) => row.textContent.includes(text));
  if (found === undefined) {
    throw new Error(`no row holds ${text}`);
  }
  return found;
};

const choose = async (filter: RegExp, option: string): Promise<void> => {
  const user = userEvent.setup();
  await user.click(screen.getByRole('button', { name: filter }));
  await user.click(await screen.findByRole('menuitemradio', { name: option }));
};

describe('the report (UC-42 main)', () => {
  it('shows each assignment with its kind, state, progress, issuer and last answer', async () => {
    await open();

    const alba = rowOfText('Alba Ríos');
    expect(within(alba).getByText('RIO26-0518-3c9e')).toBeVisible();
    expect(within(alba).getByText('lote de anotación')).toBeVisible();
    expect(within(alba).getByText('anotador')).toBeVisible();
    expect(within(alba).getByText('Anotar')).toBeVisible();
    expect(within(alba).getByText('En curso')).toBeVisible();
    expect(within(alba).getByText('31 de 88 secuencias')).toBeVisible();
    // She took it from the offer, so no coordinator is named.
    expect(within(alba).getByText('De la oferta · 3 oct')).toBeVisible();
    expect(within(alba).getByText('20 oct')).toBeVisible();
    expect(within(alba).queryByText('sin respuesta')).toBeNull();
    const hugo = rowOfText('18 de 40 secuencias');
    expect(within(hugo).getByText('Celia Mora · 2 oct')).toBeVisible();
    expect(within(hugo).getByText('sin respuesta')).toBeVisible();
    expect(within(hugo).getByText('desde el 6 oct')).toBeVisible();
  });

  it('counts the unit of each kind and a specialist’s days left', async () => {
    await open();

    const review = rowOfText('5 de 24 dudas');
    expect(within(review).getByText('Revisión · 24 dudas')).toBeVisible();
    expect(within(review).getByText('20 oct')).toBeVisible();
    expect(within(review).getByText('le quedan 4 días')).toBeVisible();
    expect(within(review).getByText('de su tiempo límite')).toBeVisible();
    expect(within(review).getByText('especialista')).toBeVisible();
    const escalation = rowOfText('1 de 2 campos');
    // The review batch that its fields left names the row (D-174).
    expect(within(escalation).getByText('RIO26-0410-9d2b')).toBeVisible();
    expect(within(escalation).getByText('escalación de 2 campos')).toBeVisible();
    expect(within(escalation).getByText('Irene Soto · 27 oct')).toBeVisible();
    expect(within(escalation).getByText('hoy')).toBeVisible();
  });

  it('says only that a time limit ran out, once it has', async () => {
    const core = new ReportCore();
    core.rows = [{ ...SARA_ROW, last_answer_on: null, time_left: 'PT0S' }];

    await open(core);

    const row = rowOfText('5 de 24');
    expect(within(row).getByText('se acabó su plazo')).toBeVisible();
    expect(within(row).queryByText('de su tiempo límite')).toBeNull();
    expect(within(row).queryByText('—')).toBeNull();
  });

  it('names a reviewer by the role that reviews, though she also annotates', async () => {
    const core = new ReportCore();
    core.rows = [{ ...SARA_ROW, holder: IRENE, person: 'Irene Soto' }];

    await open(core);

    expect(within(rowOfText('5 de 24')).getByText('experto')).toBeVisible();
  });

  it('reads «Campos escalados» for an escalation without a review batch', async () => {
    const core = new ReportCore();
    core.rows = [LOOSE_ESCALATION_ROW];

    await open(core);

    expect(within(rowOfText('1 de 2')).getByText('Campos escalados')).toBeVisible();
  });

  it('draws a dash for an assignment with no answer and no time limit', async () => {
    const core = new ReportCore();
    core.rows = [rowOf(1, { last_answer_on: null })];

    await open(core);

    expect(within(rowOfText('31 de 88')).getByText('—')).toBeVisible();
    expect(screen.queryByRole('button', { name: /^Sin respuesta/u })).toBeNull();
  });

  it('names no role for two people of one name', async () => {
    const core = new ReportCore();
    core.histories = [{ ...HISTORY_A, hand_backs: [], people_replaced: ['Alba Ríos'] }];
    core.answer(
      '/synchronisation/get_people_listing',
      done({
        coordinators_folder_holders: 1,
        only_active_coordinator: true,
        people: [ALBA, HUGO].map((person) => ({
          person,
          full_name: 'Alba Ríos',
          roles: ['annotator'],
          specialist_access_end: null,
          status: 'active',
          has_key: true,
        })),
      }),
    );

    await open(core);

    expect(screen.getByText('Reemplazaron a Alba Ríos en este lote')).toBeVisible();
  });

  it('shows ten lines a page and returns to the first page when she narrows', async () => {
    const user = userEvent.setup();
    const core = new ReportCore();
    core.rows = Array.from({ length: 25 }, (_, index) =>
      rowOf(100 + index, { person: index < 11 ? 'Alba Ríos' : 'Hugo Paz' }),
    );
    await open(core);
    expect(screen.getByText('1–10 de 25')).toBeVisible();

    await user.click(screen.getByRole('button', { name: 'Página siguiente' }));
    expect(screen.getByText('11–20 de 25')).toBeVisible();
    await user.type(screen.getByRole('searchbox'), 'alba');

    expect(screen.getByText('1–10 de 11')).toBeVisible();
  });

  it('returns to the first page after a filter and after the silent chip', async () => {
    const user = userEvent.setup();
    const core = new ReportCore();
    core.rows = Array.from({ length: 25 }, (_, index) =>
      rowOf(100 + index, { past_notice: index < 11 }),
    );
    await open(core);

    await user.click(screen.getByRole('button', { name: 'Página siguiente' }));
    await choose(/^Estado/u, 'En curso');
    expect(await screen.findByText('1–10 de 25')).toBeVisible();

    await user.click(screen.getByRole('button', { name: 'Página siguiente' }));
    await user.click(screen.getByRole('button', { name: 'Sin respuesta · 11' }));
    expect(screen.getByText('1–10 de 11')).toBeVisible();
  });

  it.each([
    [/^Persona/u, 'Hugo Paz (anotador)', 'Iker Luna (anotador)'],
    [/^Estado/u, 'En curso', 'Iker Luna (anotador)'],
    [/^Lote/u, BATCH_B.code, 'Iker Luna (anotador)'],
    [/^Periodo/u, 'septiembre', 'Hugo Paz (anotador)'],
  ])('keeps everyone in the menus after she filters by %s', async (filter, option, left) => {
    const user = userEvent.setup();
    const core = await open();
    await choose(filter, option);
    await waitFor(() => {
      expect(sent(core, '/annotation/list_assignments').length).toBeGreaterThan(2);
    });
    await screen.findByRole('table');

    await user.click(screen.getByRole('button', { name: /^Persona/u }));

    expect(await screen.findByRole('menuitemradio', { name: left })).toBeVisible();
    expect(screen.getByRole('menuitemradio', { name: 'Todas las personas' })).toBeVisible();
  });

  it('offers each month back to the oldest assignment, whatever she filters', async () => {
    const user = userEvent.setup();
    const core = new ReportCore();
    core.rows = [rowOf(1), rowOf(7, { issued_on: '2024-08-15' })];
    await open(core);
    await choose(/^Periodo/u, 'octubre');
    await waitFor(() => {
      expect(screen.getByText('1 fila')).toBeVisible();
    });

    await user.click(screen.getByRole('button', { name: /^Periodo/u }));

    expect(await screen.findByRole('menuitemradio', { name: 'agosto de 2024' })).toBeVisible();
  });

  it('lists the hand-backs of a batch under its rows, with the reason and the note', async () => {
    await open();

    expect(
      screen.getByText(
        'Noa Vidal (anotador) devolvió este lote el 1 oct · Motivo: demasiado difícil para esta persona · Nota: «me cuesta distinguir las especies de noche»',
      ),
    ).toBeVisible();
  });

  it('keeps a batch of the history that has no row, under its code', async () => {
    const core = new ReportCore();
    core.histories = [
      {
        batch: 'RIO24-0101-0000',
        hand_backs: [],
        people_replaced: ['Iker Luna'],
        escalations: [],
      },
    ];

    await open(core);

    expect(
      screen.getByText('En RIO24-0101-0000: Reemplazaron a Iker Luna (anotador) en este lote'),
    ).toBeVisible();
    expect(screen.getByText('RIO24-0101-0000')).toBeVisible();
    // The title and the foot count the same lines, the one of the history among them.
    expect(screen.getByText('6 filas')).toBeVisible();
    expect(screen.getByText('1–6 de 6')).toBeVisible();
  });

  it('reads by person without histories, with the same filter', async () => {
    const user = userEvent.setup();
    const core = await open();

    await user.click(screen.getByRole('radio', { name: 'Por persona' }));

    await waitFor(() => {
      expect(sent(core, '/annotation/list_assignments').at(-1)?.filter.read_by).toBe('Person');
    });
    await waitFor(() => {
      expect(screen.queryByText(/devolvió este lote/u)).toBeNull();
    });
    expect(sent(core, '/annotation/list_batch_histories')).toHaveLength(1);
  });

  it('sends the person, the state, the batch and the month that she chose', async () => {
    const core = await open();

    await choose(/^Persona/u, 'Hugo Paz (anotador)');
    await choose(/^Estado/u, 'En curso');
    await choose(/^Lote/u, BATCH_B.code);
    await choose(/^Periodo/u, 'octubre');

    await waitFor(() => {
      expect(
        sent(core, '/annotation/list_assignments').map((input) => input.filter),
      ).toContainEqual({
        read_by: 'Batch',
        person: HUGO,
        state: 'Being worked',
        batch: BATCH_B.batch,
        period: { start: '2025-10-01', end: '2025-10-31' },
      });
    });
    await waitFor(() => {
      expect(screen.getByText('1 fila')).toBeVisible();
    });
    expect(
      screen.getByRole('button', { name: /^Persona:\s*Hugo Paz \(anotador\)$/u }),
    ).toBeVisible();
  });

  it('takes a filter back with the choice of everything', async () => {
    const core = await open();
    await choose(/^Persona/u, 'Hugo Paz (anotador)');
    await waitFor(() => {
      expect(screen.getByText('1 fila')).toBeVisible();
    });

    await choose(/^Persona/u, 'Todas las personas');

    await waitFor(() => {
      expect(screen.getByText('5 filas')).toBeVisible();
    });
    expect(sent(core, '/annotation/list_assignments').at(-1)?.filter.person).toBeNull();
  });

  it('narrows by the search and by the silent chip', async () => {
    const user = userEvent.setup();
    await open();

    await user.type(screen.getByRole('searchbox', { name: 'Persona o lote' }), '0625');
    expect(screen.getByText('1 fila')).toBeVisible();
    expect(screen.queryByText(/devolvió este lote/u)).toBeNull();

    await user.clear(screen.getByRole('searchbox', { name: 'Persona o lote' }));
    await user.click(screen.getByRole('button', { name: 'Sin respuesta · 1' }));
    expect(screen.getByText('1 fila')).toBeVisible();
    expect(screen.queryByText('31 de 88 secuencias')).toBeNull();
    // A batch's history stays only with a row of the batch while she narrows.
    expect(screen.queryByText(/devolvió este lote/u)).toBeNull();
  });

  it('keeps the pressed chip while a filter leaves no silent row', async () => {
    const user = userEvent.setup();
    await open();
    await user.click(screen.getByRole('button', { name: 'Sin respuesta · 1' }));

    await choose(/^Persona/u, 'Alba Ríos (anotador)');

    expect(await screen.findByRole('button', { name: 'Sin respuesta · 0' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
  });
});

describe('the acts from the report (UC-42 V2)', () => {
  const withBatch = (): ReportCore => {
    const core = new ReportCore();
    core.answer(
      '/annotation/get_batch_change_result',
      done({ batches: [BATCH_B], freed_sequences: 0 }),
    );
    return core;
  };

  it('starts the replacement from the row, and records nothing by itself', async () => {
    const user = userEvent.setup();
    const core = await open(withBatch());

    await user.click(
      screen.getByRole('button', { name: `Acciones de Hugo Paz en ${BATCH_B.code}` }),
    );
    await user.click(await screen.findByRole('menuitem', { name: 'Reemplazar a Hugo Paz…' }));

    expect(await screen.findByRole('dialog')).toBeVisible();
    expect(sent(core, '/annotation/get_answer_summary')[0]?.assignment).toBe(HUGO_ROW.assignment);
    expect(core.calls.map((call) => call.path)).not.toContain('/annotation/reassign_assignment');
  });

  it('offers the same acts on an Issued assignment', async () => {
    const user = userEvent.setup();
    const core = new ReportCore();
    core.rows = [rowOf(1, { state: 'Issued' })];
    await open(core);

    await user.click(
      screen.getByRole('button', { name: `Acciones de Alba Ríos en ${BATCH_A.code}` }),
    );

    expect(await screen.findByRole('menuitem', { name: /^Reemplazar/u })).toBeVisible();
    expect(screen.getByRole('menuitem', { name: 'Cancelar su asignación…' })).toBeVisible();
    expect(screen.getByRole('separator')).toBeInTheDocument();
    expect(screen.getByText(/la asignación sigue igual hasta que confirmes/u)).toBeVisible();
  });

  it('starts the replacement from the band of the longest silence', async () => {
    const user = userEvent.setup();
    const core = withBatch();
    core.rows = [rowOf(9, { past_notice: true, last_answer_on: '2025-10-10' }), HUGO_ROW];
    // The batch asked for comes second, so taking the first one of the answer would show.
    core.answer(
      '/annotation/get_batch_change_result',
      done({ batches: [BATCH_A, BATCH_B], freed_sequences: 0 }),
    );
    await open(core);

    await user.click(screen.getByRole('button', { name: 'Reemplazar a Hugo Paz' }));

    expect(await screen.findByRole('dialog')).toBeVisible();
    expect(sent(core, '/annotation/get_batch_change_result')[0]?.batch).toBe(BATCH_B.batch);
    await waitFor(() => {
      expect(sent(core, '/annotation/list_assignable_people')[0]?.batches).toEqual([BATCH_B.batch]);
    });
  });

  it('draws no band for a silent escalation without a batch, which no dialog can open', async () => {
    const core = new ReportCore();
    core.rows = [{ ...LOOSE_ESCALATION_ROW, past_notice: true }];

    await open(core);

    expect(screen.queryByRole('button', { name: /^Reemplazar a/u })).toBeNull();
  });

  it('offers the discard only for a Complete assignment, and no act on a closed one', async () => {
    const user = userEvent.setup();
    const core = new ReportCore();
    core.rows = [
      IKER_ROW,
      rowOf(8, { state: 'Cancelled' }),
      rowOf(9, { state: 'Handed back' }),
      rowOf(10, { state: 'Reassigned' }),
    ];
    await open(core);
    expect(screen.getAllByRole('button', { name: /^Acciones de/u })).toHaveLength(1);

    await user.click(screen.getByRole('button', { name: /^Acciones de Iker Luna/u }));

    expect(
      await screen.findByRole('menuitem', { name: 'Descartar sus respuestas…' }),
    ).toBeVisible();
    expect(screen.queryByRole('menuitem', { name: /Reemplazar/u })).toBeNull();
    expect(screen.queryByRole('menuitem', { name: /Cancelar/u })).toBeNull();
    expect(screen.getByText(/sus respuestas siguen contando hasta que confirmes/u)).toBeVisible();
  });

  it('keeps an escalation without a batch off the menu, and a Complete escalation off the discard', async () => {
    const user = userEvent.setup();
    const core = new ReportCore();
    core.rows = [
      LOOSE_ESCALATION_ROW,
      rowOf(6, {
        ...SARA_ROW,
        assignment: ESCALATION_ROW.assignment.replace('4', '7'),
        state: 'Complete',
        kind: 'escalation',
      }),
    ];
    await open(core);

    const menus = screen.getAllByRole('button', { name: /^Acciones de Sara/u });
    expect(menus).toHaveLength(1);
    await user.click(must(menus[0]));

    expect(await screen.findByRole('menuitem', { name: /^Ver el lote/u })).toBeVisible();
    expect(screen.queryByRole('menuitem', { name: /Descartar/u })).toBeNull();
    // With no act to take, the menu has no line and no note.
    expect(screen.queryByRole('separator')).toBeNull();
    expect(screen.queryByText(/no se guarda nada/u)).toBeNull();
  });

  it('leaves the holders of the batch out of the successors', async () => {
    const user = userEvent.setup();
    const core = withBatch();
    core
      .answer('/annotation/get_answer_summary', done(SUMMARY))
      .answer('/annotation/list_person_answers', done(ANSWERS))
      .answer(
        '/annotation/get_last_answer',
        done({ answered_at: '2025-10-06T12:00:00Z', within_notice_days: false }),
      )
      .answer(
        '/annotation/list_assignable_people',
        done(
          [HUGO, IKER].map((person) => ({
            person,
            roles: ['annotator'],
            open_load: 0,
            access_end: null,
            specialties: [],
          })),
        ),
      )
      .answer('/annotation/list_observation_fields', done([]));
    await open(core);
    await user.click(
      screen.getByRole('button', { name: `Acciones de Hugo Paz en ${BATCH_B.code}` }),
    );
    await user.click(await screen.findByRole('menuitem', { name: 'Reemplazar a Hugo Paz…' }));
    const dialog = await screen.findByRole('dialog');

    await user.click(await within(dialog).findByRole('combobox', { name: ACT.by }));

    expect(await screen.findByRole('option', { name: /Iker Luna/u })).toBeVisible();
    expect(screen.queryByRole('option', { name: /Hugo Paz/u })).toBeNull();
  });

  it('gives the focus back to the band’s button when she backs out', async () => {
    const user = userEvent.setup();
    await open(withBatch());
    const replace = screen.getByRole('button', { name: 'Reemplazar a Hugo Paz' });

    // A click that gives no focus, as on some systems, so only the named opener gets it back.
    fireEvent.click(replace);
    await screen.findByRole('dialog');
    await user.keyboard('{Escape}');

    await waitFor(() => {
      expect(replace).toHaveFocus();
    });
  });

  it('goes to the batch from the menu', async () => {
    const user = userEvent.setup();
    await open();

    await user.click(
      screen.getByRole('button', { name: `Acciones de Alba Ríos en ${BATCH_A.code}` }),
    );
    await user.click(await screen.findByRole('menuitem', { name: `Ver el lote ${BATCH_A.code}` }));

    expect(window.location.hash).toBe(`#/lotes/${BATCH_A.batch}`);
  });

  it('says why an act cannot start when the batch cannot be read', async () => {
    const user = userEvent.setup();
    const core = new ReportCore();
    core.answer('/annotation/get_batch_change_result', done({ batches: [], freed_sequences: 0 }));
    await open(core);

    await user.click(
      screen.getByRole('button', { name: `Acciones de Alba Ríos en ${BATCH_A.code}` }),
    );
    await user.click(await screen.findByRole('menuitem', { name: 'Cancelar su asignación…' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Ese lote ya no está disponible.');
    await user.click(screen.getByRole('button', { name: 'Cerrar' }));
    expect(screen.queryByRole('alert')).toBeNull();
  });
});

describe('what an act leaves behind', () => {
  const answering = (): ReportCore => {
    const core = new ReportCore();
    core
      .answer(
        '/annotation/get_batch_change_result',
        done({ batches: [BATCH_A], freed_sequences: 0 }),
      )
      .answer('/annotation/get_answer_summary', done({ answer_count: 0, fields: [] }))
      .answer('/annotation/list_person_answers', done([]))
      .answer('/annotation/list_observation_fields', done([]))
      .answer('/annotation/cancel_assignment', done(null))
      .answer('/annotation/discard_assignment_answers', done(null));
    return core;
  };

  it('says the act waits for its record and reads the report again', async () => {
    const user = userEvent.setup();
    const core = await open(answering());
    const reads = (): number => sent(core, '/annotation/list_assignments').length;
    const before = reads();

    await user.click(
      screen.getByRole('button', { name: `Acciones de Alba Ríos en ${BATCH_A.code}` }),
    );
    await user.click(await screen.findByRole('menuitem', { name: 'Cancelar su asignación…' }));
    const dialog = await screen.findByRole('dialog');
    await user.type(
      await within(dialog).findByRole('textbox', { name: ACT.reason }),
      'No responde.',
    );
    await user.click(within(dialog).getByRole('button', { name: ACT.cancel }));

    expect(await screen.findByText(PEOPLE.recorded)).toBeVisible();
    expect(screen.queryByRole('dialog')).toBeNull();
    await waitFor(() => {
      expect(reads()).toBeGreaterThan(before);
    });
  });

  it('discards the answers of a Complete assignment and says what stays', async () => {
    const user = userEvent.setup();
    const core = answering();
    core
      .answer(
        '/annotation/get_batch_change_result',
        done({ batches: [BATCH_C], freed_sequences: 0 }),
      )
      .answer('/annotation/get_answer_summary', done(SUMMARY))
      .answer('/annotation/list_person_answers', done(ANSWERS));
    await open(core);
    await user.click(screen.getByRole('button', { name: /^Acciones de Iker Luna/u }));
    await user.click(await screen.findByRole('menuitem', { name: 'Descartar sus respuestas…' }));
    const dialog = await screen.findByRole('dialog');

    await user.click(must((await within(dialog).findAllByRole('radio', { name: ACT.drop }))[0]));
    await user.type(within(dialog).getByRole('textbox', { name: ACT.reason }), 'Dudosas.');
    await user.click(within(dialog).getByRole('button', { name: ACT.discardAll }));

    expect(await screen.findByText(PEOPLE.discardRecorded)).toBeVisible();
    expect(sent(core, '/annotation/discard_assignment_answers')).toMatchObject([
      { assignment: IKER_ROW.assignment, discarded_fields: [SUMMARY.fields[0]?.field] },
    ]);
  });

  it('takes the notice of the last act away when she starts another', async () => {
    const user = userEvent.setup();
    await open(answering());
    const cancelAlba = async (): Promise<HTMLElement> => {
      await user.click(
        screen.getByRole('button', { name: `Acciones de Alba Ríos en ${BATCH_A.code}` }),
      );
      await user.click(await screen.findByRole('menuitem', { name: 'Cancelar su asignación…' }));
      return screen.findByRole('dialog');
    };
    const dialog = await cancelAlba();
    await user.type(await within(dialog).findByRole('textbox', { name: ACT.reason }), 'No está.');
    await user.click(within(dialog).getByRole('button', { name: ACT.cancel }));
    await screen.findByText(PEOPLE.recorded);
    await screen.findByRole('table');

    await cancelAlba();

    expect(screen.queryByText(PEOPLE.recorded)).toBeNull();
  });

  it('gives the focus back to the row’s menu when she backs out', async () => {
    const user = userEvent.setup();
    await open(answering());
    const more = screen.getByRole('button', { name: `Acciones de Alba Ríos en ${BATCH_A.code}` });

    await user.click(more);
    await user.click(await screen.findByRole('menuitem', { name: 'Cancelar su asignación…' }));
    await screen.findByRole('dialog');
    await user.keyboard('{Escape}');

    expect(screen.queryByRole('dialog')).toBeNull();
    await waitFor(() => {
      expect(more).toHaveFocus();
    });
  });

  it('closes the dialog of the notice without saving', async () => {
    const user = userEvent.setup();
    await open();
    await user.click(screen.getByRole('button', { name: IDLE.open }));
    await screen.findByRole('dialog');

    await user.keyboard('{Escape}');

    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('opens the dialog of the notice and reads again once saved', async () => {
    const user = userEvent.setup();
    const core = new ReportCore();
    core.answer('/annotation/set_assignment_idle_days', done(null));
    await open(core);
    const before = sent(core, '/annotation/list_assignments').length;

    await user.click(screen.getByRole('button', { name: IDLE.open }));
    const dialog = await screen.findByRole('dialog');
    await user.type(within(dialog).getByRole('textbox'), '10');
    await user.click(within(dialog).getByRole('button', { name: IDLE.save }));

    expect(await screen.findByText(IDLE.saved)).toBeVisible();
    await waitFor(() => {
      expect(sent(core, '/annotation/list_assignments').length).toBeGreaterThan(before);
    });
  });
});

describe('the empty list and the offline computer (UC-42 E1, E2)', () => {
  it('shows an empty list when nothing matches the person, state and period', async () => {
    const core = await open();
    core.reached.set(IKER_ROW.assignment, '2025-10-03');

    await choose(/^Persona/u, 'Iker Luna (anotador)');
    await choose(/^Estado/u, 'Completada');
    await choose(/^Periodo/u, 'septiembre');

    expect(await screen.findByText('Ninguna fila coincide con lo que pediste.')).toBeVisible();
    // The title and the foot, under the names of the columns that stay.
    expect(screen.getAllByText('0 filas')).toHaveLength(2);
    expect(screen.getByRole('columnheader', { name: 'Persona' })).toBeVisible();
    expect(screen.queryByText(/devolvió este lote/u)).toBeNull();
  });

  const lastAt = new Date(2025, 9, 28, 7, 40).toISOString();
  const offline = (core: ReportCore, outOfDate: boolean): ReportCore => {
    core
      .answer(
        '/synchronisation/get_last_synchronisation',
        done({ last_synchronised_at: lastAt, figures_may_be_out_of_date: outOfDate }),
      )
      .answer('/synchronisation/get_last_synchronisation_time', done(lastAt));
    return core;
  };

  it('says when this computer last synchronised while it works offline', async () => {
    const core = await open(offline(new ReportCore(), true));

    expect(
      await screen.findByText(
        'Ves el trabajo como lo recibió esta computadora a las 07:40. Los estados y el avance pueden haber cambiado desde entonces.',
      ),
    ).toBeVisible();
    expect(sent(core, '/synchronisation/get_last_synchronisation_time')[0]?.this_computer).toBe(
      'computer-1',
    );
  });

  it('names the day when the last exchange was before today', async () => {
    const core = offline(new ReportCore(), true);
    core.answer(
      '/synchronisation/get_last_synchronisation_time',
      done(new Date(2025, 9, 3, 7, 40).toISOString()),
    );
    await open(core);

    expect(await screen.findByText(/el 3 oct a las 07:40/u)).toBeVisible();
  });

  it('names the day of this computer’s clock for an evening exchange', async () => {
    // Five hours behind UTC, so 01:30 UTC of 4 October is 20:30 of the day before.
    vi.stubEnv('TZ', 'America/Guayaquil');
    const core = offline(new ReportCore(), true);
    core.answer('/synchronisation/get_last_synchronisation_time', done('2025-10-04T01:30:00Z'));
    await open(core);

    expect(await screen.findByText(/el 3 oct a las 20:30/u)).toBeVisible();
  });

  it('takes the moment of the state when the read of the time fails', async () => {
    const core = offline(new ReportCore(), true);
    core.answer('/synchronisation/get_last_synchronisation_time', refused(403));
    await open(core);

    expect(await screen.findByText(/a las 07:40/u)).toBeVisible();
  });

  it('claims nothing about the computer when the read of its state is refused', async () => {
    const core = offline(new ReportCore(), true);
    core.answer('/synchronisation/get_last_synchronisation', refused(403));

    await open(core);

    await waitFor(() => {
      expect(sent(core, '/synchronisation/get_last_synchronisation')).toHaveLength(1);
    });
    expect(screen.queryByText(/esta computadora/iu)).toBeNull();
  });

  it('gives no warning while the computer is up to date', async () => {
    await open(offline(new ReportCore(), false));

    expect(screen.queryByText(/como lo recibió esta computadora/u)).toBeNull();
  });

  it('warns that nothing has arrived on a computer that never synchronised', async () => {
    const core = new ReportCore();
    core
      .answer('/synchronisation/get_last_synchronisation', refused(404))
      .answer('/synchronisation/get_last_synchronisation_time', done(null));
    await open(core);

    expect(await screen.findByText(/todavía no ha sincronizado/u)).toBeVisible();
  });
});

// The core that refuses the reads that `failing` picks.
class FailingCore extends ReportCore {
  failing: (path: OperationPath, input: unknown) => boolean = () => false;

  override call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    return this.failing(path, input) ? Promise.resolve(refused<P>(403)) : super.call(path, input);
  }
}

describe('the reads that fail', () => {
  it.each(['/annotation/list_assignments', '/annotation/list_batch_histories'] as const)(
    'shows the failure of %s and reads again when she asks',
    async (failed) => {
      const user = userEvent.setup();
      const core = new FailingCore();
      core.failing = (path) => path === failed;
      render(
        <LocalApiProvider api={core}>
          <AssignmentsReport person={PERSON} today={TODAY} />
        </LocalApiProvider>,
      );
      expect(await screen.findByRole('alert')).toBeVisible();
      expect(screen.queryByRole('table')).toBeNull();

      core.failing = () => false;
      await user.click(screen.getByRole('button', { name: 'Reintentar' }));

      expect(await screen.findByRole('table')).toBeVisible();
    },
  );

  it('shows the failure of the read behind the menus while she filters', async () => {
    const core = new FailingCore();
    await open(core);
    core.failing = (path, input) =>
      path === '/annotation/list_assignments' &&
      (input as OperationInput<'/annotation/list_assignments'>).filter.state === null;

    await choose(/^Estado/u, 'Completada');

    expect(await screen.findByRole('alert')).toBeVisible();
  });
});

describe('the way to the report', () => {
  it('opens from the list of batches and keeps «Lotes» marked', async () => {
    const user = userEvent.setup();
    render(
      <LocalApiProvider api={new AssignCore()}>
        <Batches coordinator={COORDINATOR} timing={STILL} />
      </LocalApiProvider>,
    );

    await user.click(await screen.findByRole('button', { name: 'Seguimiento del trabajo' }));

    expect(window.location.hash).toBe('#/seguimiento');
    const route = must(ROUTES.find((each) => each.id === REPORT_SCREEN));
    expect(route.listed).toBe(false);
    expect(route.shownUnder).toBe('lotes');
    expect(trailOf(route).map((crumb) => crumb.label)).toEqual([
      'Coordinar',
      'Lotes',
      'Seguimiento del trabajo',
    ]);
  });
});

describe('before she enters', () => {
  it('asks her to enter and reads nothing', () => {
    const core = new ReportCore();
    render(
      <LocalApiProvider api={core}>
        <AssignmentsReport person={undefined} />
      </LocalApiProvider>,
    );

    expect(
      screen.getByText('Entra con tu cuenta para ver el trabajo de las personas.'),
    ).toBeVisible();
    expect(core.calls).toHaveLength(0);
  });
});
