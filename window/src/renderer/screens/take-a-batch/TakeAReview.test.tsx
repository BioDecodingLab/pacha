import { cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { CurrentPersonProvider } from '../../api/current-person.tsx';
import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import {
  CallOutcome,
  type LocalApi,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import {
  ANNOTATOR,
  BatchesCore,
  mainFlowSetup,
  REVIEW_HELD,
  REVIEW_NOBODY,
  REVIEW_OFFERS,
  reviewAssignmentOf,
  reviewOfferOf,
} from './fixtures.ts';
import { TakeABatch, type TakeABatchProps } from './TakeABatch.tsx';

class SilentResizeObserver {
  observe = vi.fn();
  unobserve = vi.fn();
  disconnect = vi.fn();
}

beforeEach(() => {
  vi.stubGlobal('ResizeObserver', SilentResizeObserver);
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const NOBODY_CODE = 'RIV25-2001-c4d1';

// An expert opens the review variant. The waits of the real screen are 3 s and 10 s; a test gives
// 0 so each step runs at once.
function show(
  api: LocalApi,
  props: TakeABatchProps = { settleMs: 0, retryMs: 0 },
): ReturnType<typeof userEvent.setup> {
  render(
    <CurrentPersonProvider person={ANNOTATOR}>
      <LocalApiProvider api={api}>
        <TakeABatch kind="review" {...props} />
      </LocalApiProvider>
    </CurrentPersonProvider>,
  );
  return userEvent.setup();
}

// The loading page carries the same title as the list, so the title is read after the list shows.
async function listShown(): Promise<void> {
  await screen.findByRole('radiogroup', { name: 'Lotes de revisión que puedes tomar' });
  expect(
    screen.getByRole('heading', { level: 1, name: 'Elige tu próximo lote de revisión' }),
  ).toBeInTheDocument();
}

function rowOf(code: string): HTMLElement {
  return screen.getByRole('radio', { name: new RegExp(code, 'u') });
}

async function take(user: ReturnType<typeof userEvent.setup>): Promise<void> {
  await user.click(screen.getByRole('button', { name: 'Tomar este lote' }));
}

function paths(core: BatchesCore): readonly string[] {
  return core.calls.map((call) => call.path);
}

describe('the list of review batches (UC-01 V1, steps 1 and 2)', () => {
  it('asks the core for the review batches of the expert, whose media need not be here yet', async () => {
    const core = new BatchesCore();
    show(core);
    await listShown();

    expect(core.calls[0]).toStrictEqual({
      path: '/annotation/list_offered_review_batches',
      input: { expert: ANNOTATOR, local_media_only: false },
    });
    // No annotation read belongs to the expert's list: no chips, no counts and no room.
    expect(paths(core)).not.toContain('/annotation/list_offered_batches');
    expect(paths(core)).not.toContain('/annotation/get_offer_counts');
    expect(paths(core)).not.toContain('/annotation/get_room_check');
  });

  it('puts the batch that nobody holds first, then the batches that others hold', async () => {
    show(new BatchesCore());
    await listShown();

    const rows = within(
      screen.getByRole('radiogroup', { name: 'Lotes de revisión que puedes tomar' }),
    ).getAllByRole('radio');

    // The fake core lists its held batches first; the screen applies D-503 itself.
    expect(REVIEW_OFFERS[0]).toBe(REVIEW_HELD);
    expect(rows.map((row) => row.textContent)).toStrictEqual([
      expect.stringContaining(NOBODY_CODE),
      expect.stringContaining('RIV25-2002-9e0a'),
      expect.stringContaining('RIV25-2003-77b2'),
    ]);
  });

  it('writes each row with its survey, its period, its doubtful fields and who holds it', async () => {
    show(new BatchesCore());
    await listShown();

    expect(rowOf(NOBODY_CODE)).toHaveTextContent(
      `${NOBODY_CODE}Monitoreo 2025 · 1–20 jul62 campos con duda`,
    );
    expect(rowOf(NOBODY_CODE)).toHaveTextContent('Nadie lo tiene aún');
    expect(rowOf('RIV25-2002-9e0a')).toHaveTextContent('3 campos con duda');
    expect(rowOf('RIV25-2002-9e0a')).toHaveTextContent('Lo tiene 1 persona');
    expect(rowOf('RIV25-2003-77b2')).toHaveTextContent('1 campo con duda');
    expect(rowOf('RIV25-2003-77b2')).toHaveTextContent('Lo tienen 2 personas');
  });

  it('says how many fields still need how many answers, for the batch she chose', async () => {
    const user = show(new BatchesCore());
    await listShown();

    const detail = screen.getByRole('region', { name: 'Detalle del lote de revisión' });
    expect(
      within(detail).getByRole('heading', { level: 2, name: NOBODY_CODE }),
    ).toBeInTheDocument();
    expect(
      within(within(detail).getByRole('list'))
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toStrictEqual(['40 campos piden 1 respuesta más', '22 campos piden 2 respuestas más']);
    expect(within(detail).getByText('Campos con duda').closest('div')).toHaveTextContent(
      /^Campos con duda62$/u,
    );
    expect(within(detail).getByText('Nadie aún')).toBeInTheDocument();
    expect(
      within(detail).getByText(
        /las respuestas que la regla de consenso de tu organización aún pide/u,
      ),
    ).toBeInTheDocument();
    expect(
      within(detail).getByText(
        'Sus fotos y videos llegan a esta computadora para que trabajes rápido.',
      ),
    ).toBeInTheDocument();

    await user.click(rowOf('RIV25-2002-9e0a'));

    expect(
      within(within(detail).getByRole('list'))
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toStrictEqual(['2 campos piden 1 respuesta más', '1 campo pide 2 respuestas más']);
    expect(within(detail).getByText('Campos con duda').closest('div')).toHaveTextContent(
      /^Campos con duda3$/u,
    );
    expect(within(detail).getByText('1 persona')).toBeInTheDocument();

    await user.click(rowOf('RIV25-2003-77b2'));

    expect(
      within(within(detail).getByRole('list'))
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toStrictEqual(['1 campo no pide más respuestas']);
    expect(within(detail).getByText('Campos con duda').closest('div')).toHaveTextContent(
      /^Campos con duda1$/u,
    );
    expect(within(detail).getByText('2 personas')).toBeInTheDocument();
  });

  it('marks the row that the detail shows, the first one until she chooses another', async () => {
    const user = show(new BatchesCore());
    await listShown();

    expect(rowOf(NOBODY_CODE)).toBeChecked();
    expect(rowOf('RIV25-2002-9e0a')).not.toBeChecked();

    await user.click(rowOf('RIV25-2002-9e0a'));

    expect(rowOf('RIV25-2002-9e0a')).toBeChecked();
    expect(rowOf(NOBODY_CODE)).not.toBeChecked();
  });

  it('offers neither a recommendation nor the chips of the annotation list', async () => {
    show(new BatchesCore());
    await listShown();

    expect(screen.queryByRole('radiogroup', { name: 'Filtrar los lotes' })).toBeNull();
    expect(screen.queryByText('Recomendado para ti')).toBeNull();
    expect(screen.queryByText('Por qué te lo recomendamos')).toBeNull();
    expect(
      screen.getByText(
        'Hay 3 lotes de revisión con campos con duda que aún no respondiste. Puedes tener uno a la vez.',
      ),
    ).toBeInTheDocument();
  });

  it('names a batch that the core left without a code by the start of its identifier', async () => {
    const setup = mainFlowSetup();
    setup.reviewOffers = [{ ...reviewOfferOf('x', 4, [1]), code: null }];
    show(new BatchesCore(setup));
    await listShown();

    expect(screen.getByRole('radio', { name: /^dddddddd/u })).toBeInTheDocument();
    expect(screen.queryByText(/null/u)).toBeNull();
  });

  it('names a batch without a code in a banner by the start of its identifier', async () => {
    const setup = mainFlowSetup();
    setup.reviewOffers = [{ ...reviewOfferOf('x', 4, [1]), code: null }];
    setup.takeRefusal = 'BatchNoLongerOnOffer';
    const user = show(new BatchesCore(setup));
    await listShown();

    await take(user);

    expect(await screen.findByRole('status')).toHaveTextContent(
      /^dddddddd ya no está en la oferta/u,
    );
    expect(screen.queryByText(/null/u)).toBeNull();
  });

  it('keeps the batch she chose when the list is read again after a refusal', async () => {
    const core = new BatchesCore();
    core.setup.takeRefusal = 'BatchNoLongerOnOffer';
    const user = show(core);
    await listShown();
    await user.click(rowOf('RIV25-2002-9e0a'));

    await take(user);

    await screen.findByText(/ya no está en la oferta/u);
    expect(screen.getByRole('heading', { level: 2, name: NOBODY_CODE })).toBeInTheDocument();
  });
});

describe('the pages that replace the list keep the title of the review list', () => {
  const TITLE = 'Elige tu próximo lote de revisión';

  it('shows the title while the review batches load', () => {
    const waitsForever: LocalApi = {
      call: () => new Promise(() => undefined),
      onListChanged: () => () => undefined,
    };
    show(waitsForever);

    expect(screen.getByRole('heading', { level: 1, name: TITLE })).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent('Buscando los lotes que puedes tomar…');
  });

  it('shows the title behind the dialog of an unfinished review assignment', async () => {
    const setup = mainFlowSetup();
    setup.openReview = reviewAssignmentOf(REVIEW_HELD);
    show(new BatchesCore(setup));

    await screen.findByRole('dialog', { name: 'Ya tienes un lote abierto' });

    // The dialog hides the page from a screen reader, so the query includes hidden elements.
    expect(
      screen.getByRole('heading', { level: 1, name: TITLE, hidden: true }),
    ).toBeInTheDocument();
  });

  it('shows the title over the page of a failure', async () => {
    const setup = mainFlowSetup();
    setup.cloudDown = true;
    show(new BatchesCore(setup));

    await screen.findByRole('heading', { level: 2, name: 'Tomar un lote necesita la nube' });

    expect(screen.getByRole('heading', { level: 1, name: TITLE })).toBeInTheDocument();
  });
});

describe('V2: she takes no review batch', () => {
  it('issues no assignment: no take is made and nothing is read about one', async () => {
    const core = new BatchesCore();
    show(core);
    await listShown();
    await userEvent.click(rowOf('RIV25-2002-9e0a'));

    cleanup();

    expect(paths(core)).not.toContain('/annotation/take_batch');
    expect(paths(core)).not.toContain('/annotation/get_take_result');
    expect(paths(core)).not.toContain('/annotation/get_open_assignment');
  });
});

describe('taking a review batch (UC-01 V1, steps 3 and 4)', () => {
  it('gives the title the focus when the list arrives, and leaves it on the take button while the take runs', async () => {
    const core = new BatchesCore();
    const held: LocalApi = {
      call: <P extends OperationPath>(path: P, input: OperationInput<P>) =>
        path === '/annotation/take_batch'
          ? new Promise<OperationResult<P>>(() => undefined)
          : core.call(path, input),
      onListChanged: () => () => undefined,
    };
    const user = show(held, { takeFocus: true });
    await listShown();
    await waitFor(() => {
      expect(screen.getByRole('heading', { level: 1 })).toHaveFocus();
    });

    await take(user);

    expect(screen.getByRole('button', { name: 'Tomar este lote' })).toHaveFocus();
  });

  it('takes the batch that nobody holds, reads its result and shows her new assignment', async () => {
    const core = new BatchesCore();
    const user = show(core);
    await listShown();

    await take(user);

    expect(
      await screen.findByRole('heading', { level: 1, name: `El lote ${NOBODY_CODE} es tuyo` }),
    ).toHaveFocus();
    expect(screen.getByText('Asignación emitida')).toBeInTheDocument();
    expect(
      screen.getByText(
        '62 campos con duda te esperan. Las fotos y videos de sus secuencias ya están llegando a esta computadora para que trabajes rápido.',
      ),
    ).toBeInTheDocument();
    expect(screen.getByText('A tu nombre: la revisas tú y la emitiste tú.')).toBeInTheDocument();
    expect(
      core.calls.filter((call) => call.path === '/annotation/take_batch').map((call) => call.input),
    ).toStrictEqual([{ holder: ANNOTATOR, batch: REVIEW_NOBODY.batch }]);
    expect(
      core.calls
        .filter((call) => call.path === '/annotation/get_take_result')
        .map((call) => call.input),
    ).toStrictEqual([{ holder: ANNOTATOR, batch: REVIEW_NOBODY.batch }]);
    // Her assignment is a review assignment, and an annotation batch counts apart (E1).
    expect(
      core.calls
        .filter((call) => call.path === '/annotation/get_open_assignment')
        .map((call) => call.input),
    ).toStrictEqual([{ holder: ANNOTATOR, kind: 'review' }]);
  });

  it('takes the batch she chose and not the first one', async () => {
    const core = new BatchesCore();
    const user = show(core);
    await listShown();
    await user.click(rowOf('RIV25-2002-9e0a'));

    await take(user);

    await screen.findByRole('heading', { level: 1, name: 'El lote RIV25-2002-9e0a es tuyo' });
    expect(core.calls.find((call) => call.path === '/annotation/take_batch')?.input).toStrictEqual({
      holder: ANNOTATOR,
      batch: REVIEW_HELD.batch,
    });
    expect(screen.getByText(/^3 campos con duda te esperan\./u)).toBeInTheDocument();
  });

  it('says «1 campo con duda te espera» for a single field', async () => {
    const user = show(new BatchesCore());
    await listShown();
    await user.click(rowOf('RIV25-2003-77b2'));

    await take(user);

    await screen.findByRole('heading', { level: 1, name: /es tuyo/u });
    expect(screen.getByText(/^1 campo con duda te espera\./u)).toBeInTheDocument();
  });

  it('shows no media bar and reads no media, because only the annotator may read them', async () => {
    const core = new BatchesCore();
    const user = show(core);
    await listShown();

    await take(user);

    await screen.findByRole('heading', { level: 1, name: /es tuyo/u });
    expect(screen.queryByRole('progressbar')).toBeNull();
    expect(screen.queryByText(/Descargando/u)).toBeNull();
    expect(core.callsTo('/media/get_media_wait')).toBe(0);
  });

  it('offers «Empezar a revisar» with her assignment only when a screen can start the review', async () => {
    const onStart = vi.fn();
    const user = show(new BatchesCore(), { settleMs: 0, retryMs: 0, onStart });
    await listShown();
    await take(user);
    await screen.findByRole('heading', { level: 1, name: /es tuyo/u });

    await user.click(screen.getByRole('button', { name: 'Empezar a revisar' }));

    expect(onStart).toHaveBeenCalledTimes(1);
    expect(onStart).toHaveBeenCalledWith(reviewAssignmentOf(REVIEW_NOBODY));
    expect(screen.queryByRole('button', { name: 'Empezar a anotar' })).toBeNull();
  });

  it('shows no start button while no screen can start the review', async () => {
    const user = show(new BatchesCore());
    await listShown();
    await take(user);
    await screen.findByRole('heading', { level: 1, name: /es tuyo/u });

    expect(screen.queryByRole('button', { name: 'Empezar a revisar' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Volver al inicio' })).toBeNull();
  });

  it('shows no start button when the core could not read her assignment', async () => {
    const onStart = vi.fn();
    const core = new BatchesCore();
    const real = core.call.bind(core);
    const api: LocalApi = {
      call: (path, input) =>
        path === '/annotation/get_open_assignment'
          ? Promise.resolve({ outcome: CallOutcome.CoreUnavailable } as never)
          : real(path, input),
      onListChanged: (listener) => core.onListChanged(listener),
    };
    const user = show(api, { settleMs: 0, retryMs: 0, onStart });
    await listShown();
    await take(user);

    expect(
      await screen.findByRole('heading', { level: 1, name: `El lote ${NOBODY_CODE} es tuyo` }),
    ).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Empezar a revisar' })).toBeNull();
  });
});

describe('the exceptions of a review take', () => {
  it('E1: names her unfinished review assignment, reading the review kind', async () => {
    const setup = mainFlowSetup();
    setup.openReview = reviewAssignmentOf(REVIEW_HELD);
    const core = new BatchesCore(setup);
    const onStart = vi.fn();
    const user = show(core, { settleMs: 0, retryMs: 0, onStart });

    const dialog = await screen.findByRole('dialog', { name: 'Ya tienes un lote abierto' });

    expect(
      within(dialog).getByText(
        'Te espera el lote de revisión RIV25-2002-9e0a. Puedes tener un lote de revisión a la vez: termínalo o devuélvelo.',
      ),
    ).toBeInTheDocument();
    expect(paths(core)).toStrictEqual([
      '/annotation/list_offered_review_batches',
      '/annotation/get_open_assignment',
    ]);
    expect(core.calls[1]?.input).toStrictEqual({ holder: ANNOTATOR, kind: 'review' });
    await user.click(within(dialog).getByRole('button', { name: 'Ir a mi lote' }));
    expect(onStart).toHaveBeenCalledWith(reviewAssignmentOf(REVIEW_HELD));
  });

  it('E1: says it without the batch when the core could not read her review assignment', async () => {
    const setup = mainFlowSetup();
    setup.openReview = reviewAssignmentOf(REVIEW_HELD);
    const core = new BatchesCore(setup);
    const real = core.call.bind(core);
    const api: LocalApi = {
      call: (path, input) =>
        path === '/annotation/get_open_assignment'
          ? Promise.resolve({ outcome: CallOutcome.CoreUnavailable } as never)
          : real(path, input),
      onListChanged: (listener) => core.onListChanged(listener),
    };
    show(api);

    const dialog = await screen.findByRole('dialog', { name: 'Ya tienes un lote abierto' });

    expect(
      within(dialog).getByText(
        'Tienes un lote de revisión sin terminar. Puedes tener un lote de revisión a la vez: termínalo o devuélvelo.',
      ),
    ).toBeInTheDocument();
  });

  it('E3: says that no review batch is left and offers no list', async () => {
    const setup = mainFlowSetup();
    setup.reviewOffers = [];
    show(new BatchesCore(setup));

    expect(
      await screen.findByRole('heading', { level: 2, name: 'No hay lotes para tomar' }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Ningún lote de revisión tiene un campo con duda que te quede/u),
    ).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Tomar este lote' })).toBeNull();
  });

  it('E5: reads the room and says it when the media of the review batch do not fit', async () => {
    const core = new BatchesCore();
    core.setup.takeRefusal = 'NoRoomForBatchMedia';
    core.setup.freeAboveFloor = 0;
    const user = show(core);
    await listShown();

    await take(user);

    const dialog = await screen.findByRole('dialog', { name: 'Falta espacio en esta computadora' });
    expect(within(dialog).getByText(/no queda espacio libre sobre los 2 GB/u)).toBeInTheDocument();
    expect(
      core.calls.find((call) => call.path === '/annotation/get_room_check')?.input,
    ).toStrictEqual({
      annotator: ANNOTATOR,
      batch: REVIEW_NOBODY.batch,
    });
  });

  it('E7: says the batch left the offer and shows the review list again', async () => {
    const core = new BatchesCore();
    core.setup.takeRefusal = 'BatchNoLongerOnOffer';
    const user = show(core);
    await listShown();

    await take(user);

    expect(await screen.findByText(`${NOBODY_CODE} ya no está en la oferta:`)).toHaveClass(
      'take-notice__lead',
    );
    expect(screen.getByRole('status')).toHaveTextContent(
      `${NOBODY_CODE} ya no está en la oferta: la coordinación lo borró, canceló o cambió, o lo está cambiando. Esta es la lista otra vez.`,
    );
    expect(core.callsTo('/annotation/list_offered_review_batches')).toBe(2);
    expect(
      screen.getByRole('radiogroup', { name: 'Lotes de revisión que puedes tomar' }),
    ).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: /es tuyo/u })).toBeNull();
  });

  it('E7: says the same when the core does not know the batch', async () => {
    const core = new BatchesCore();
    const real = core.call.bind(core);
    const api: LocalApi = {
      call: (path, input) =>
        path === '/annotation/take_batch'
          ? Promise.resolve({
              outcome: CallOutcome.Refused,
              refusal: { status: 404, body: { exception: 'UnknownIdentifier' } },
            } as never)
          : real(path, input),
      onListChanged: (listener) => core.onListChanged(listener),
    };
    const user = show(api);
    await listShown();

    await take(user);

    expect(await screen.findByText(`${NOBODY_CODE} ya no está en la oferta:`)).toBeInTheDocument();
  });

  it('E8: tells her that another expert’s take came first and issues her nothing', async () => {
    const core = new BatchesCore();
    core.setup.takeResults = ['AnotherTakeCameFirst'];
    const user = show(core);
    await listShown();

    await take(user);

    expect(
      await screen.findByText(
        `${NOBODY_CODE} ya tiene las personas que su regla de consenso necesita:`,
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent(
      `${NOBODY_CODE} ya tiene las personas que su regla de consenso necesita: la toma de otra persona llegó antes a la nube. No se emitió ninguna asignación y no llegó ninguna foto a esta computadora. Esta es la lista otra vez.`,
    );
    expect(screen.queryByRole('heading', { name: /es tuyo/u })).toBeNull();
    expect(core.callsTo('/annotation/list_offered_review_batches')).toBe(2);
    expect(core.callsTo('/annotation/get_open_assignment')).toBe(0);
  });

  it('E9: says that PACHA cannot yet tell, then shows her review assignment once the store confirms', async () => {
    const core = new BatchesCore();
    core.setup.takeResults = ['NeverReachedCloudStore', 'Counted'];
    const release = core.holdLastTakeResult();
    const user = show(core);
    await listShown();

    await take(user);
    // From here the screen waits for the held answer, so nothing removes the banner.
    await waitFor(() => {
      expect(core.callsTo('/annotation/get_take_result')).toBe(2);
    });

    expect(
      await screen.findByText(`Aún no sabemos si tu toma de ${NOBODY_CODE} contó.`),
    ).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent(
      `Aún no sabemos si tu toma de ${NOBODY_CODE} contó. Se cortó tu conexión. No te emitimos nada ni te enviamos fotos todavía. Cuando vuelva la conexión, PACHA lo revisa.`,
    );
    expect(screen.getByRole('button', { name: 'Tomar este lote' })).toHaveAttribute(
      'aria-busy',
      'true',
    );

    release();

    await screen.findByRole('heading', { level: 1, name: `El lote ${NOBODY_CODE} es tuyo` });
    expect(core.callsTo('/annotation/get_take_result')).toBe(2);
    expect(
      core.calls
        .filter((call) => call.path === '/annotation/get_open_assignment')
        .map((call) => call.input),
    ).toStrictEqual([{ holder: ANNOTATOR, kind: 'review' }]);
  });

  it('E9: shows why the take did not count when another expert’s take came first', async () => {
    const core = new BatchesCore();
    core.setup.takeResults = ['NeverReachedCloudStore', 'AnotherTakeCameFirst'];
    const user = show(core, { settleMs: 0, retryMs: 5 });
    await listShown();

    await take(user);

    await waitFor(() => {
      expect(screen.getByRole('status')).toHaveTextContent(
        /ya tiene las personas que su regla de consenso necesita/u,
      );
    });
    expect(screen.queryByText(/Aún no sabemos si tu toma/u)).toBeNull();
    expect(screen.getByRole('button', { name: 'Tomar este lote' })).not.toHaveAttribute(
      'aria-busy',
    );
  });
});

describe('the review list needs a person', () => {
  it('asks who she is before anybody signs in and calls nothing', () => {
    const core = new BatchesCore();
    render(
      <CurrentPersonProvider person={undefined}>
        <LocalApiProvider api={core}>
          <TakeABatch kind="review" />
        </LocalApiProvider>
      </CurrentPersonProvider>,
    );

    expect(
      screen.getByRole('heading', { level: 1, name: 'Elige tu próximo lote de revisión' }),
    ).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Falta saber quién eres' })).toBeInTheDocument();
    expect(core.calls).toStrictEqual([]);
  });
});
