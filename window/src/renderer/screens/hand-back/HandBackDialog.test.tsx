import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import { CallOutcome } from '../../api/local-api.ts';
import {
  ASSIGNMENT,
  CLOSING,
  CODE,
  handBackCore,
  HOLDER,
  OPEN_NUMBER,
  OPEN_SEQUENCE,
  PREVIEW,
  RESULT,
} from './fixtures.ts';
import { HandBackDialog, type HandBackDialogProps } from './HandBackDialog.tsx';

function open(api: FakeLocalApi, extra: Partial<HandBackDialogProps> = {}) {
  const onWithdraw = vi.fn();
  const onLeave = vi.fn();
  render(
    <LocalApiProvider api={api}>
      <HandBackDialog
        holder={HOLDER}
        assignment={ASSIGNMENT}
        code={CODE}
        kind="annotation"
        open={{ kind: 'sequence', sequence: OPEN_SEQUENCE, number: OPEN_NUMBER }}
        onWithdraw={onWithdraw}
        onLeave={onLeave}
        {...extra}
      />
    </LocalApiProvider>,
  );
  return { onWithdraw, onLeave, user: userEvent.setup() };
}

const paths = (api: FakeLocalApi): readonly string[] => api.calls.map((call) => call.path);

async function confirm(user: ReturnType<typeof userEvent.setup>, reason: string): Promise<void> {
  await user.click(await screen.findByRole('radio', { name: reason }));
  await user.click(screen.getByRole('button', { name: 'Devolver el lote' }));
}

const refused = (status: number, body: Record<string, string>) =>
  ({ outcome: CallOutcome.Refused, refusal: { status, body } }) as never;

const NEVER = new Promise<never>(() => undefined);

// Gives the nth call of one operation another result; every other call reaches the fake.
function swapCall(api: FakeLocalApi, path: string, nth: number, result: Promise<never>): void {
  const call = api.call.bind(api);
  let seen = 0;
  vi.spyOn(api, 'call').mockImplementation((asked, input) => {
    seen += asked === path ? 1 : 0;
    return asked === path && seen === nth ? result : call(asked, input);
  });
}

// The notice of a closed assignment writes parts of its sentence in bold, so its text is read
// from the whole region.
const notice = (text: string | RegExp): Promise<void> =>
  waitFor(() => {
    expect(screen.getByRole('status')).toHaveTextContent(text);
  });

// The dialog moves the focus in an effect, which may run after the step's text shows.
const takesFocus = (element: HTMLElement): Promise<void> =>
  waitFor(() => {
    expect(element).toHaveFocus();
  });

const EXCHANGE = { member: HOLDER, trigger: 'Request', scope: 'RecordsOnly' };

describe('HandBackDialog', () => {
  it('shows what stays, what is lost and the six reasons that the person may give', async () => {
    const api = handBackCore({
      preview: { ...PREVIEW, reasons: [...PREVIEW.reasons, 'her time ran out'] },
    });

    open(api);

    expect(await screen.findByText('31 respuestas')).toBeVisible();
    expect(screen.getByRole('dialog')).toHaveAccessibleDescription(/salvo si el motivo/u);
    expect(screen.getByText('Cuentan para el acuerdo, y su historial se guarda.')).toBeVisible();
    expect(
      screen.getByText(
        'La secuencia 21, que tienes abierta, y 2 secuencias que dejaste para luego.',
      ),
    ).toBeVisible();
    expect(screen.getByText(/Si otra computadora tuya tiene respuestas/u)).toBeVisible();
    expect(screen.queryByText(/todavía no confirma/u)).toBeNull();
    expect(screen.getAllByRole('radio').map((radio) => radio.textContent)).toEqual([
      'No tengo tiempo',
      'Es muy difícil para mí',
      'Un problema con las fotos o videos',
      'PACHA va lento en mi computadora',
      'Dejo el proyecto',
      'Otro motivo',
    ]);
    expect(api.calls[0]).toEqual({
      path: '/annotation/get_hand_back_preview',
      input: { holder: HOLDER, assignment: ASSIGNMENT },
    });
  });

  it('exchanges first, hands back with the reason and the note, and shows the result', async () => {
    const api = handBackCore();
    const { user, onLeave } = open(api);
    await user.type(await screen.findByLabelText(/^Nota/u), '  off to the field  ');

    await confirm(user, 'No tengo tiempo');

    expect(await screen.findByText(/liberaron 0,6 GB/u)).toBeVisible();
    expect(screen.getByText(/si vuelves a tomarlo/u)).toBeVisible();
    // The number of the form, the sequences she answered, and not the count of every answer.
    expect(screen.getByText('31')).toBeVisible();
    expect(screen.queryByText(String(RESULT.answers_kept))).toBeNull();
    expect(screen.getByText('Devuelta')).toBeVisible();
    expect(paths(api).slice(1)).toEqual([
      '/synchronisation/synchronise',
      '/synchronisation/get_exchange_status',
      '/annotation/hand_back_assignment',
      '/synchronisation/synchronise',
      '/annotation/get_hand_back_result',
    ]);
    expect(api.calls.slice(1).map((call) => call.input)).toEqual([
      EXCHANGE,
      { member: HOLDER },
      { holder: HOLDER, assignment: ASSIGNMENT, reason: 'no time', note: 'off to the field' },
      EXCHANGE,
      { holder: HOLDER, assignment: ASSIGNMENT },
    ]);
    const next = screen.getByRole('button', { name: 'Elegir otro lote' });
    await takesFocus(next);
    await user.click(next);
    expect(onLeave).toHaveBeenCalledOnce();
  });

  it('sends no note when she wrote only spaces', async () => {
    const api = handBackCore();
    const { user } = open(api);
    await user.type(await screen.findByLabelText(/^Nota/u), '   ');

    await confirm(user, 'Dejo el proyecto');

    await screen.findByText(/liberaron/u);
    expect(api.calls[3]?.input).toMatchObject({ note: null });
  });

  it('leaves through the close button once the batch is handed back', async () => {
    const { user, onLeave, onWithdraw } = open(handBackCore());
    await confirm(user, 'No tengo tiempo');
    await screen.findByText(/liberaron/u);

    await user.click(screen.getByRole('button', { name: 'Cerrar' }));

    expect(onLeave).toHaveBeenCalledOnce();
    expect(onWithdraw).not.toHaveBeenCalled();
  });

  it.each([
    ['nothing chosen', undefined],
    ['another reason with no note', 'Otro motivo'],
  ])('hands nothing back with %s (E3)', async (_case, reason) => {
    const api = handBackCore();
    const { user } = open(api);
    await screen.findByRole('radio', { name: 'Otro motivo' });

    if (reason !== undefined) {
      await user.click(screen.getByRole('radio', { name: reason }));
    }
    await user.click(screen.getByRole('button', { name: 'Devolver el lote' }));

    expect(screen.getByRole('alert')).toHaveTextContent('Devolver siempre lleva su motivo');
    expect(paths(api)).toEqual(['/annotation/get_hand_back_preview']);
  });

  it.each(['Seguir con el lote', 'Terminarlas primero', 'Cerrar', 'Escape'])(
    'records nothing when she leaves with «%s» (V3)',
    async (name) => {
      const api = handBackCore();
      const { user, onWithdraw, onLeave } = open(api);
      await screen.findByText('31 respuestas');

      if (name === 'Escape') {
        await user.keyboard('{Escape}');
      } else {
        await user.click(screen.getByRole('button', { name }));
      }

      expect(onWithdraw).toHaveBeenCalledOnce();
      expect(onLeave).not.toHaveBeenCalled();
      expect(paths(api)).toEqual(['/annotation/get_hand_back_preview']);
    },
  );

  it('says that a hand-back needs the cloud and records nothing offline (V1)', async () => {
    const api = handBackCore({ exchange: 'NotConnected' });
    const { user, onWithdraw } = open(api);

    await confirm(user, 'No tengo tiempo');

    expect(await screen.findByText(/el lote sigue siendo tuyo/u)).toBeVisible();
    expect(paths(api)).not.toContain('/annotation/hand_back_assignment');
    await takesFocus(screen.getByRole('button', { name: 'Entendido' }));
    await user.click(screen.getByRole('button', { name: 'Entendido' }));
    expect(onWithdraw).toHaveBeenCalledOnce();
  });

  it('reads an unreachable store on the exchange as offline', async () => {
    const api = handBackCore().answer(
      '/synchronisation/synchronise',
      refused(503, { exception: 'CloudStoreUnavailable' }),
    );
    const { user } = open(api);

    await confirm(user, 'No tengo tiempo');

    expect(await screen.findByText(/el lote sigue siendo tuyo/u)).toBeVisible();
    expect(paths(api)).not.toContain('/annotation/hand_back_assignment');
  });

  it('reads an exchange that stopped halfway as offline', async () => {
    const api = handBackCore({ exchange: 'StoppedHalfway' });
    const { user } = open(api);

    await confirm(user, 'No tengo tiempo');

    expect(await screen.findByText(/el lote sigue siendo tuyo/u)).toBeVisible();
    expect(paths(api)).not.toContain('/annotation/hand_back_assignment');
  });

  it('reads an unreachable store on the hand-back itself as offline', async () => {
    const api = handBackCore().answer(
      '/annotation/hand_back_assignment',
      refused(503, { exception: 'CloudStoreUnavailable' }),
    );
    const { user } = open(api);

    await confirm(user, 'No tengo tiempo');

    expect(await screen.findByText(/el lote sigue siendo tuyo/u)).toBeVisible();
  });

  it('hands nothing back when the outcome of the exchange cannot be read', async () => {
    const api = handBackCore().answer('/synchronisation/get_exchange_status', {
      outcome: CallOutcome.CoreUnavailable,
    });
    const { user } = open(api);

    await confirm(user, 'No tengo tiempo');

    expect(await screen.findByRole('alert')).toHaveTextContent(/PACHA no responde/u);
    expect(paths(api)).not.toContain('/annotation/hand_back_assignment');
  });

  it.each([
    [{ outcome: CallOutcome.CoreUnavailable } as never, /PACHA no responde/u],
    [refused(409, { exception: 'KeyFilesNotRemembered' }), /algo falló en PACHA/u],
  ])('trusts no earlier status after a failed exchange', async (answer, problem) => {
    const api = handBackCore().answer('/synchronisation/synchronise', answer);
    const { user } = open(api);

    await confirm(user, 'No tengo tiempo');

    expect(await screen.findByRole('alert')).toHaveTextContent(problem);
    expect(paths(api)).not.toContain('/annotation/hand_back_assignment');
  });

  it.each([
    ['StoreRefused', /la nube no acepta cambios/u],
    ['StoreFull', /la nube no acepta cambios/u],
    ['NewKeyNeeded', /algo falló en PACHA/u],
  ] as const)('hands nothing back after an exchange ends %s', async (exchange, problem) => {
    const api = handBackCore({ exchange });
    const { user } = open(api);

    await confirm(user, 'No tengo tiempo');

    expect(await screen.findByRole('alert')).toHaveTextContent(problem);
    expect(paths(api)).not.toContain('/annotation/hand_back_assignment');
  });

  it.each([
    [refused(507, { exception: 'CloudNeeded' }), /la nube no acepta cambios/u],
    [{ outcome: CallOutcome.CoreUnavailable } as never, /PACHA no responde/u],
    [refused(500, {}), /algo falló en PACHA/u],
  ])('keeps the form and says why the core did not hand back', async (answer, problem) => {
    const api = handBackCore().answer('/annotation/hand_back_assignment', answer);
    const { user } = open(api);

    await confirm(user, 'No tengo tiempo');

    expect(await screen.findByRole('alert')).toHaveTextContent(problem);
    expect(screen.getByRole('button', { name: 'Devolver el lote' })).toBeEnabled();
  });

  it('says that a Complete assignment cannot be handed back (E1)', async () => {
    const { user, onWithdraw } = open(
      handBackCore({ previewRefused: 'AssignmentAlreadyComplete' }),
    );

    expect(await screen.findByText(/No hay nada que devolver/u)).toBeVisible();
    await takesFocus(screen.getByRole('button', { name: 'Entendido' }));
    await user.click(screen.getByRole('button', { name: 'Entendido' }));
    expect(onWithdraw).toHaveBeenCalledOnce();
  });

  it.each(['Entendido', 'Cerrar', 'Ver los lotes que puedes tomar'])(
    'says how an assignment already closed, and «%s» leaves the batch (E2)',
    async (name) => {
      const api = handBackCore({ previewRefused: 'AssignmentNoLongerOpen' });
      const { user, onLeave, onWithdraw } = open(api);

      await notice(/se cerró como Reasignada/u);
      expect(screen.getByText('Si quieres otro lote, puedes tomar uno.')).toBeVisible();
      expect(api.calls[1]).toEqual({
        path: '/annotation/get_assignment_closing',
        input: { holder: HOLDER, assignment: ASSIGNMENT },
      });
      await takesFocus(screen.getByRole('button', { name: 'Ver los lotes que puedes tomar' }));
      await user.click(screen.getByRole('button', { name }));

      expect(onLeave).toHaveBeenCalledOnce();
      expect(onWithdraw).not.toHaveBeenCalled();
    },
  );

  it('gives a person who takes no batch only «Entendido» after her limit passed (V4)', async () => {
    const api = handBackCore({
      previewRefused: 'AssignmentNoLongerOpen',
      closing: { ...CLOSING, state: 'Handed back', reason: 'her time ran out' },
    });

    const { user, onLeave } = open(api, { kind: 'review', mayChoose: false });

    await notice(/porque pasó tu plazo/u);
    expect(screen.queryByRole('button', { name: /Ver los lotes/u })).toBeNull();
    expect(screen.queryByText(/puedes tomar uno/u)).toBeNull();
    const understood = screen.getByRole('button', { name: 'Entendido' });
    await takesFocus(understood);
    await user.click(understood);
    expect(onLeave).toHaveBeenCalledOnce();
  });

  it.each([
    ['Cancelled', /se cerró como Cancelada/u],
    ['Complete', /No hay nada que devolver/u],
  ] as const)(
    'asks how it closed when the core refuses the hand-back of a %s assignment',
    async (state, text) => {
      const api = handBackCore({ closing: { ...CLOSING, state } }).answer(
        '/annotation/hand_back_assignment',
        refused(409, { exception: 'AssignmentNoLongerOpen' }),
      );
      const { user } = open(api);

      await confirm(user, 'No tengo tiempo');

      await waitFor(() => {
        expect(document.body).toHaveTextContent(text);
      });
    },
  );

  it.each([
    ['Cancelled', /se cerró como Cancelada/u],
    ['Reassigned', /se cerró como Reasignada/u],
    ['Complete', /No hay nada que devolver/u],
  ] as const)('says how it closed when %s reached the cloud first (E2)', async (state, text) => {
    const api = handBackCore({
      result: { ...RESULT, state },
      closing: { ...CLOSING, state },
    });
    const { user } = open(api);

    await confirm(user, 'No tengo tiempo');

    await waitFor(() => {
      expect(screen.getByRole('dialog')).toHaveTextContent(text);
    });
    expect(screen.queryByText(/Devolviste|Tu devolución quedó guardada/u)).toBeNull();
  });

  it('says so when the closing cannot be read', async () => {
    const api = handBackCore({ previewRefused: 'AssignmentNoLongerOpen' }).answer(
      '/annotation/get_assignment_closing',
      { outcome: CallOutcome.CoreUnavailable },
    );

    open(api);

    expect(await screen.findByText('Tu asignación ya está cerrada. Nada cambia.')).toBeVisible();
  });

  // The exchange that carries the hand-back fails, so the record stays in the outbox and the
  // assignment stays open until it arrives (B1 of get_hand_back_result).
  it.each(['Issued', 'Being worked'] as const)(
    'says that a hand-back still on its way waits, while the assignment is %s',
    async (state) => {
      const api = handBackCore({ result: { ...RESULT, state } });
      swapCall(
        api,
        '/synchronisation/synchronise',
        2,
        Promise.resolve(refused(503, { exception: 'CloudStoreUnavailable' })),
      );
      const { user, onWithdraw, onLeave } = open(api);

      await confirm(user, 'No tengo tiempo');

      expect(await screen.findByText(/todavía no confirma que llegó a la nube/u)).toBeVisible();
      expect(screen.queryByText(/Devolviste|cerrada/u)).toBeNull();
      expect(paths(api)).not.toContain('/annotation/get_assignment_closing');
      const understood = screen.getByRole('button', { name: 'Entendido' });
      await takesFocus(understood);
      await user.click(understood);
      expect(onWithdraw).toHaveBeenCalledOnce();
      expect(onLeave).not.toHaveBeenCalled();
    },
  );

  it('claims no hand-back when its result cannot be read', async () => {
    const api = handBackCore().answer('/annotation/get_hand_back_result', {
      outcome: CallOutcome.CoreUnavailable,
    });
    const { user } = open(api);

    await confirm(user, 'No tengo tiempo');

    expect(await screen.findByText('Tu devolución quedó guardada')).toBeVisible();
    expect(screen.queryByText(/Devolviste/u)).toBeNull();
  });

  describe.each(['/synchronisation/synchronise', '/annotation/hand_back_assignment'] as const)(
    'a 503 of %s',
    (path) => {
      it.each([
        ['TrustedTimeUnknown', /no pudo comprobar la hora de confianza/u],
        ['SecureStoreUnavailable', /el almacén seguro del sistema no dio la clave/u],
        ['CoreNotStarted', /PACHA no responde/u],
      ])('names why the core cannot act: %s', async (exception, problem) => {
        const api = handBackCore().answer(path, refused(503, { exception }));
        const { user } = open(api);

        await confirm(user, 'No tengo tiempo');

        expect(await screen.findByRole('alert')).toHaveTextContent(problem);
      });
    },
  );

  it('says that a review batch off the offer stays off (V2)', async () => {
    const { user } = open(handBackCore({ result: { ...RESULT, batch_on_offer: false } }), {
      kind: 'review',
      open: { kind: 'none' },
    });

    await confirm(user, 'No tengo tiempo');

    expect(
      await screen.findByText(/no vuelve a la oferta por ahora\. PACHA avisó a la coordinación/u),
    ).toBeVisible();
  });

  it('tells of the media problem and of an annotation batch that stays off (V5)', async () => {
    const { user } = open(handBackCore({ result: { ...RESULT, batch_on_offer: false } }));

    await confirm(user, 'Un problema con las fotos o videos');

    expect(await screen.findByText(/El lote no vuelve a la oferta por ahora/u)).toBeVisible();
    expect(screen.getByText(/avisamos a la coordinación, y el lote queda fuera/u)).toBeVisible();
  });

  it('tells that a second hand-back as too hard reaches the coordinators (V5)', async () => {
    const { user } = open(handBackCore());

    await confirm(user, 'Es muy difícil para mí');

    expect(await screen.findByText(/Si es la segunda vez/u)).toBeVisible();
  });

  it('tells an expert that her review batch goes to the experts (V2)', async () => {
    const { user } = open(handBackCore(), { kind: 'review', open: { kind: 'none' } });
    await screen.findByText('31 respuestas');
    expect(screen.getByText(/Cuentan con el peso de una experta/u)).toBeVisible();
    expect(screen.getByRole('dialog')).toHaveAccessibleDescription(/oferta de las expertas/u);

    await confirm(user, 'Un problema con las fotos o videos');

    expect(await screen.findByText(/está en la oferta de las expertas/u)).toBeVisible();
    expect(screen.queryByText(/queda fuera de la oferta/u)).toBeNull();
  });

  it('keeps the words on too hard to annotation batches (V5)', async () => {
    const { user } = open(handBackCore(), { kind: 'review', open: { kind: 'none' } });

    await confirm(user, 'Es muy difícil para mí');

    await screen.findByText(/está en la oferta de las expertas/u);
    expect(screen.queryByText(/Si es la segunda vez/u)).toBeNull();
  });

  it('says that some of her answers have no confirmed arrival', async () => {
    open(handBackCore({ preview: { ...PREVIEW, outbox_warning: true } }));

    expect(await screen.findByText(/todavía no confirma la llegada/u)).toBeVisible();
  });

  it.each([
    ['a core that does not answer', { outcome: CallOutcome.CoreUnavailable } as never],
    ['a fault of the core', refused(500, {})],
  ])('reads the preview again after %s', async (_case, failure) => {
    const api = handBackCore().answer('/annotation/get_hand_back_preview', failure);
    const { user } = open(api);
    await screen.findByRole('button', { name: 'Reintentar' });
    api.answer('/annotation/get_hand_back_preview', {
      outcome: CallOutcome.Done,
      answer: PREVIEW,
    });

    await user.click(screen.getByRole('button', { name: 'Reintentar' }));

    expect(await screen.findByText('31 respuestas')).toBeVisible();
  });

  it.each([
    ['the hand-back', '/annotation/hand_back_assignment', 1],
    ['the exchange after it', '/synchronisation/synchronise', 2],
  ])('opens no way out while %s is on its way', async (_call, path, nth) => {
    const api = handBackCore();
    swapCall(api, path, nth, NEVER);
    const { user, onWithdraw, onLeave } = open(api);

    await confirm(user, 'No tengo tiempo');
    await waitFor(() => {
      expect(screen.getByText('Devolviendo el lote…')).toBeVisible();
    });
    await user.click(screen.getByRole('button', { name: /^Devolver el lote/u }));
    await user.click(screen.getByRole('button', { name: 'Cerrar' }));
    await user.keyboard('{Escape}');

    expect(screen.getByRole('button', { name: 'Seguir con el lote' })).toBeDisabled();
    expect(screen.queryByRole('button', { name: 'Elegir otro lote' })).toBeNull();
    expect(onWithdraw).not.toHaveBeenCalled();
    expect(onLeave).not.toHaveBeenCalled();
    expect(api.calls.filter((c) => c.path === '/synchronisation/synchronise')).toHaveLength(1);
  });

  // «Entendido» and «Seguir con el lote» call onWithdraw at once; the close button and Escape
  // choose by the step.
  it.each([
    ['offline', () => handBackCore({ exchange: 'NotConnected' }), /el lote sigue siendo tuyo/u],
    [
      'waiting',
      () => handBackCore({ result: { ...RESULT, state: 'Being worked' } }),
      /quedó guardada/u,
    ],
    [
      'Complete',
      () => handBackCore({ previewRefused: 'AssignmentAlreadyComplete' }),
      /No hay nada que devolver/u,
    ],
  ])('leaves the canvas as it was on closing the %s step', async (step, core, shown) => {
    const { user, onWithdraw, onLeave } = open(core());
    if (step !== 'Complete') {
      await confirm(user, 'No tengo tiempo');
    }
    await screen.findByText(shown);

    await user.click(screen.getByRole('button', { name: 'Cerrar' }));

    expect(onWithdraw).toHaveBeenCalledOnce();
    expect(onLeave).not.toHaveBeenCalled();
  });

  it.each([
    ['while it reads', NEVER, /Buscando lo que se queda/u],
    [
      'after the read failed',
      Promise.resolve({ outcome: CallOutcome.CoreUnavailable } as never),
      /PACHA no pudo leer/u,
    ],
  ])('goes on with the batch %s', async (_case, preview, shown) => {
    const api = handBackCore();
    swapCall(api, '/annotation/get_hand_back_preview', 1, preview);
    const { user, onWithdraw, onLeave } = open(api);
    await screen.findByText(shown);

    await user.click(screen.getByRole('button', { name: 'Seguir con el lote' }));
    await user.click(screen.getByRole('button', { name: 'Cerrar' }));

    expect(onWithdraw).toHaveBeenCalledTimes(2);
    expect(onLeave).not.toHaveBeenCalled();
  });

  it('says that it reads while the retry is on its way', async () => {
    const api = handBackCore().answer('/annotation/get_hand_back_preview', refused(500, {}));
    const { user } = open(api);
    const retry = await screen.findByRole('button', { name: 'Reintentar' });
    swapCall(api, '/annotation/get_hand_back_preview', 1, NEVER);

    await user.click(retry);

    expect(screen.getByText(/Buscando lo que se queda/u)).toBeVisible();
  });
});
