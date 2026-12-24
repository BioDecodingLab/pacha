import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent, { type UserEvent } from '@testing-library/user-event';
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest';

import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import { ScreenBarHost } from '../../shell/screen-bar.tsx';
import { installBrowserStandIns } from '../../testing/import-harness.tsx';
import { takePartition, waitingPartition } from '../batches/handover.ts';
import {
  batchOf,
  BATCH,
  BATCH_CODE,
  CAMERA,
  CARD,
  COORDINATOR,
  COUNT,
  COUNT_ROW,
  DEPLOYMENT,
  EXPERT,
  idOf,
  lineOf,
  PHOTO,
  SPECIES,
  done,
  FIRST,
  FIRST_CODE,
  listingOf,
  PHOTOS,
  refused,
  SECOND,
  SECOND_CODE,
  sequencesCore,
  type SequencesCore,
  SPECIES_ROW,
  speciesView,
  STATION,
  SURVEY,
  unansweredView,
  viewOf,
  ANNOTATOR,
} from './fixtures.ts';
import { Sequences } from './Sequences.tsx';

// jsdom lacks the pointer and scroll methods that the Radix select calls.
beforeAll(() => {
  installBrowserStandIns();
  for (const name of ['hasPointerCapture', 'releasePointerCapture', 'scrollIntoView']) {
    Object.defineProperty(Element.prototype, name, { value: () => false, configurable: true });
  }
});
afterEach(() => {
  vi.unstubAllEnvs();
  window.location.hash = '';
  takePartition();
});

function open(core: SequencesCore = sequencesCore()): { core: SequencesCore; user: UserEvent } {
  window.location.hash = '#/secuencias';
  render(
    <LocalApiProvider api={core}>
      <ScreenBarHost onBar={() => undefined}>
        <Sequences coordinator={COORDINATOR} now={Date.parse('2026-05-27T12:00:00Z')} />
      </ScreenBarHost>
    </LocalApiProvider>,
  );
  return { core, user: userEvent.setup() };
}

async function openFirst(core?: SequencesCore) {
  const opened = open(core);
  await opened.user.click(await screen.findByRole('button', { name: `Abrir ${FIRST_CODE}` }));
  await screen.findByRole('heading', { name: FIRST_CODE });
  return opened;
}

const LISTING = '/annotation/get_sequence_listing';

describe('the list of sequences (UC-52 main flow, V1 to V5, E1)', () => {
  it('lists the sequences of the latest survey with their figures', async () => {
    // A zone ahead of UTC, where converting the camera's evening would give the next day.
    vi.stubEnv('TZ', 'Europe/Madrid');
    const { core, user } = open();

    const table = await screen.findByRole('region', { name: '2 secuencias' });

    expect(within(table).getByText('1 con propuesta')).toBeVisible();
    expect(within(table).getByText('1 en un lote abierto')).toBeVisible();
    expect(within(table).getByText('1 con dudas en la cola de revisión')).toBeVisible();
    expect(within(table).getByText('Muy insegura · 0,38')).toBeVisible();
    expect(within(table).getByText(BATCH_CODE)).toBeVisible();
    expect(screen.getByText(/^Muestreo 2026 · Busca/u)).toBeVisible();
    // The camera's clock, although this computer's day of the evening shot is the next one.
    expect(within(table).getByText('20 feb 2026')).toBeVisible();
    expect(within(table).getByText('21:12')).toBeVisible();
    expect(core.inputsOf(LISTING)[0]).toMatchObject({
      coordinator: COORDINATOR,
      scope: { surveys: [SURVEY] },
      order: 'CameraOrder',
    });
    await user.click(screen.getByRole('button', { name: `Abrir ${SECOND_CODE}` }));
    expect(await screen.findByText(/000112 · 20 feb 2026, 21:12$/u)).toBeVisible();
    expect(screen.getByText(/20 feb 2026, 21:12:05/u)).toBeVisible();
  });

  it('sends the order she chooses (V4)', async () => {
    const { core, user } = open();

    await user.click(await screen.findByRole('combobox', { name: 'Orden' }));
    await user.click(await screen.findByRole('option', { name: /la menor primero/u }));

    await waitFor(() => {
      expect(core.inputsOf(LISTING).at(-1)).toMatchObject({
        order: 'ModelConfidenceLowestFirst',
      });
    });
  });

  it('names the filter that leaves out the most and reads again without it (E1)', async () => {
    const core = sequencesCore().on(LISTING, ({ filters }) =>
      done(
        filters.partition_filters.difficulty === null
          ? listingOf()
          : listingOf({
              lines: [],
              match_count: 0,
              nothing_matches: {
                filter_leaving_out_most: 'difficulty',
                matches_without_it: 23,
              },
            }),
      ),
    );
    const { user } = open(core);
    await user.click(await screen.findByRole('button', { name: 'Más filtros' }));
    await user.click(screen.getByRole('combobox', { name: 'Dificultad' }));
    await user.click(await screen.findByRole('option', { name: 'Fácil' }));

    expect(await screen.findByText(/sin él entrarían 23 secuencias/u)).toBeVisible();
    const nothing = screen.getByRole('region', { name: '0 secuencias' });
    await user.click(within(nothing).getByRole('button', { name: 'Quitar «Dificultad: Fácil»' }));

    expect(await screen.findByRole('region', { name: '2 secuencias' })).toBeVisible();
  });

  it('shows the cards of the survey and opens the sequences of one (V1)', async () => {
    const { core, user } = open();
    await user.click(await screen.findByRole('radio', { name: 'Importaciones' }));
    const cards = await screen.findByRole('region', { name: '1 tarjeta' });
    expect(within(cards).getByText('7 secuencias')).toBeVisible();
    expect(within(cards).getByText('Tras importarla')).toBeVisible();

    await user.click(within(cards).getByRole('button', { name: 'Ver las secuencias de EST03_R1' }));

    await waitFor(() => {
      expect(core.inputsOf(LISTING).at(-1)).toMatchObject({ filters: { card: CARD } });
    });
    expect(screen.getByRole('radio', { name: 'Todas' })).toBeChecked();
  });

  it('lists the doubtful fields of the queue and marks the one she opens (V2)', async () => {
    const { user } = open();
    await user.click(await screen.findByRole('radio', { name: 'Cola de revisión' }));
    const queue = await screen.findByRole('region', { name: '1 campo dudoso' });
    expect(within(queue).getByText('Respuestas en desacuerdo')).toBeVisible();
    expect(within(queue).getByText('24 may 2026')).toBeVisible();
    expect(within(queue).getByText('Fuera de un lote de revisión')).toBeVisible();

    await user.click(screen.getByRole('button', { name: `Abrir ${FIRST_CODE}, Especie` }));

    expect(await screen.findByText('El campo que abriste desde la cola')).toBeVisible();
  });

  it('cuts what it lists into a partition that says what it cannot carry (V3)', async () => {
    const core = sequencesCore().answer(
      '/annotation/list_uncarried_filters',
      done(['answered_by']),
    );
    const { user } = open(core);
    await user.click(await screen.findByRole('button', { name: 'Más filtros' }));
    await choose(user, 'Quién respondió', 'Lorena Castillo');
    await user.click(await screen.findByRole('button', { name: 'Partir estas secuencias' }));
    const dialog = await screen.findByRole('dialog', { name: 'Partir estas secuencias' });

    expect(
      await within(dialog).findByText(
        'Quién respondió: Lorena Castillo. La partición no filtra por quién respondió.',
      ),
    ).toBeVisible();
    await user.click(within(dialog).getByRole('button', { name: 'Abrir la partición' }));

    expect(window.location.hash).toBe('#/lotes');
    expect(waitingPartition()).toMatchObject({ survey: SURVEY, kind: 'Annotation' });
  });

  it('says what stopped a read', async () => {
    open(sequencesCore().answer(LISTING, refused(503)));

    expect(await screen.findByRole('alert')).toHaveTextContent(/\S/u);
  });

  it('asks her to sign in before reading anything', () => {
    const core = sequencesCore();
    render(
      <LocalApiProvider api={core}>
        <Sequences coordinator={undefined} />
      </LocalApiProvider>,
    );

    expect(screen.getByText(/Entra con tu cuenta/u)).toBeVisible();
    expect(core.calls).toHaveLength(0);
  });
});

describe('one sequence (UC-52 step 4, V5 to V9, E2, E3)', () => {
  it('shows its media, place, fields, batch, doubts and history', async () => {
    await openFirst();

    expect(screen.getByRole('img', { name: 'Foto 1' })).toBeVisible();
    expect(screen.getByText(/· 19 feb 2026, 03:16$/u)).toBeVisible();
    expect(screen.getByText('Foto 1 de 3 · 19 feb 2026, 03:16:14')).toBeVisible();
    expect(screen.getByText('Trailcam 000112 · tarjeta EST03_R1')).toBeVisible();
    expect(
      screen.getByText('Valeria Montes (coordinación) importó la tarjeta EST03_R1.'),
    ).toBeVisible();
    expect(screen.getByText(/Lo tienen: Lorena Castillo y Martín Paredes\./u)).toBeVisible();
    expect(screen.getByText('0,3203° S · 78,1945° O')).toBeVisible();
    expect(screen.getByText(/3 en 3 medios; 1 pista/u)).toBeVisible();
    const fields = screen.getByRole('region', { name: 'Campos y respuestas' });
    expect(within(fields).getByText('Tigrillo')).toBeVisible();
    expect(within(fields).getByText('Margay')).toBeVisible();
    expect(screen.getByText(new RegExp(`${BATCH_CODE}, lote de anotación`, 'u'))).toBeVisible();
    expect(screen.getByText('La cámara tomó la secuencia: 3 medios.')).toBeVisible();
    expect(screen.getByText(`Entró en el lote ${BATCH_CODE}.`)).toBeVisible();
    expect(screen.getByRole('link', { name: `Ver en «Lotes» ${BATCH_CODE}` })).toHaveAttribute(
      'href',
      `#/lotes/${BATCH}`,
    );
  });

  it('moves to the next sequence of the list and back (V5)', async () => {
    const { user } = await openFirst();
    expect(screen.getByRole('button', { name: 'Anterior' })).toBeDisabled();

    await user.click(screen.getByRole('button', { name: 'Siguiente' }));

    expect(await screen.findByRole('heading', { name: SECOND_CODE })).toBeVisible();
    expect(window.location.hash).toBe(`#/secuencias/${SECOND}`);
    expect(screen.getByText('2 de 2')).toBeVisible();
    expect(screen.getByRole('button', { name: 'Siguiente' })).toBeDisabled();
    await user.click(screen.getByRole('button', { name: 'Anterior' }));
    expect(await screen.findByRole('heading', { name: FIRST_CODE })).toBeVisible();
  });

  it('says why a sequence has no proposal and who runs the model (V9)', async () => {
    const { user } = await openFirst();

    await user.click(screen.getByRole('button', { name: 'Siguiente' }));

    expect(await screen.findByText(/antes de que PACHA ejecutara los modelos/u)).toBeVisible();
    expect(
      screen.getByText(/^Ningún modelo se ha ejecutado sobre esta secuencia: lo ejecuta/u),
    ).toBeVisible();
    expect(screen.getByText('Sin cajas del detector en esta secuencia.')).toBeVisible();
    // The fields that nobody has answered read as one line.
    expect(screen.getByRole('region', { name: 'Especie y cuántos' })).toBeVisible();
  });

  it('reads the conversation of a doubt, oldest first (V7)', async () => {
    const { user, core } = await openFirst();

    await user.click(screen.getByRole('button', { name: 'Leer la conversación de Especie' }));

    const talk = await screen.findByRole('region', {
      name: 'Conversación de la duda · Especie',
    });
    await within(talk).findByText('Parece el mismo animal.');
    expect(within(talk).getAllByRole('listitem')[0]).toHaveTextContent('No distingo');
    expect(within(talk).getByRole('link', { name: 'Abrir en Conversaciones' })).toHaveAttribute(
      'href',
      `#/conversaciones/${FIRST}`,
    );
    expect(core.inputsOf('/annotation/list_conversation_messages')).toEqual([
      { coordinator: COORDINATOR, field_of_a_sequence: SPECIES_ROW },
    ]);
  });

  it('keeps the conversation closed while the answers are hidden (V7, D-744)', async () => {
    const hidden = viewOf({ fields: [speciesView({ answers: null, answers_agree: null })] });
    const { user, core } = await openFirst(
      sequencesCore().on('/annotation/get_sequence_view', () => done(hidden)),
    );

    await user.click(screen.getByRole('button', { name: 'Leer la conversación de Especie' }));

    expect(screen.getByText(/La conversación queda oculta/u)).toBeVisible();
    expect(core.inputsOf('/annotation/list_conversation_messages')).toHaveLength(0);
  });

  it.each([
    {
      case: 'an expert without the batch',
      roles: ['coordinator', 'expert'] as const,
      summaries: [batchOf({ holders: [ANNOTATOR] })],
      path: '/annotation/open_field_answers',
      input: { coordinator: COORDINATOR, fields_of_a_sequence: [SPECIES_ROW] },
      warning: /sale de tu trabajo de revisión y lo responde/u,
    },
    {
      case: 'an expert who reviews the sequence in a review batch of hers',
      roles: ['coordinator', 'expert'] as const,
      summaries: [batchOf({ kind: 'Review', holders: [COORDINATOR] })],
      path: '/annotation/open_field_answers',
      input: { coordinator: COORDINATOR, fields_of_a_sequence: [SPECIES_ROW] },
      warning: /sale de tu trabajo de revisión y lo responde/u,
    },
    {
      case: 'a coordinator who still has to answer',
      roles: ['coordinator'] as const,
      summaries: [batchOf({ holders: [COORDINATOR] })],
      path: '/annotation/open_sequence_answers',
      input: { coordinator: COORDINATOR, sequence: FIRST },
      // The sentence ends there, since no review work of hers is at stake.
      warning: /tus respuestas en esta secuencia se cierran y las demás personas la responden\.$/u,
    },
    {
      case: 'an expert who holds the annotation batch',
      roles: ['coordinator', 'expert'] as const,
      summaries: [batchOf({ holders: [COORDINATOR] })],
      path: '/annotation/open_sequence_answers',
      input: { coordinator: COORDINATOR, sequence: FIRST },
      warning: /responden\. Además, todos sus campos salen de tu trabajo de revisión\./u,
    },
    {
      // Opening one field alone would leave her answers open, if the batch were hers.
      case: 'an expert whose screen could not read the batch',
      roles: ['coordinator', 'expert'] as const,
      summaries: [],
      path: '/annotation/open_sequence_answers',
      input: { coordinator: COORDINATOR, sequence: FIRST },
      warning: /tus respuestas en esta secuencia se cierran/u,
    },
  ] as const)(
    'shows hidden answers to $case only after a warning (D-744, D-1018)',
    async ({ roles, summaries, path, input, warning }) => {
      let shown = false;
      const hidden = speciesView({ answers: null, answers_agree: null });
      const core = sequencesCore({ roles: [...roles] })
        .on('/annotation/get_batch_change_result', () =>
          done({
            batches: [...summaries],
            assignments_closed: [],
            sequences_freed: 0,
            answers_discarded: 0,
            fields_reopened: 0,
            counted: false,
            earlier_act: null,
          }),
        )
        .on('/annotation/get_sequence_view', () =>
          done(viewOf({ fields: [shown ? speciesView() : hidden] })),
        )
        .on(path as '/annotation/open_field_answers', () => {
          shown = true;
          return done(undefined);
        });
      const { user } = await openFirst(core);
      expect(screen.getByText(/2 respuestas\. Quién respondió qué está oculto/u)).toBeVisible();
      expect(screen.queryByText('Margay')).not.toBeInTheDocument();

      await user.click(screen.getByRole('button', { name: 'Mostrar las respuestas de Especie' }));
      expect(core.inputsOf(path)).toHaveLength(0);
      const dialog = screen.getByRole('dialog');
      expect(within(dialog).getByText(warning)).toBeVisible();
      await user.click(within(dialog).getByRole('button', { name: 'Mostrar' }));

      expect(await screen.findByText('Margay')).toBeVisible();
      expect(core.inputsOf(path)).toEqual([input]);
    },
  );

  it('keeps a Final field closed to an expert until she opens it (D-782)', async () => {
    const final = viewOf({ fields: [speciesView({ state: 'Final' })] });
    const core = sequencesCore({ roles: ['coordinator', 'expert'] }).on(
      '/annotation/get_sequence_view',
      () => done(final),
    );
    const { user } = await openFirst(core);
    expect(screen.queryByText('Margay')).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Ver las respuestas de Especie' }));
    const dialog = screen.getByRole('dialog');
    expect(within(dialog).getByText(/no se sortea para tus comprobaciones/u)).toBeVisible();
    await user.click(within(dialog).getByRole('button', { name: 'Mostrar' }));

    expect(await screen.findByText('Margay')).toBeVisible();
    expect(core.inputsOf('/annotation/open_field_answers')).toHaveLength(1);
  });

  it('shows a Final field at once to a coordinator who is no expert', async () => {
    const final = viewOf({ fields: [speciesView({ state: 'Final' })] });

    await openFirst(sequencesCore().on('/annotation/get_sequence_view', () => done(final)));

    expect(screen.getByText('Margay')).toBeVisible();
  });

  it('keeps the answers hidden when the core does not show them', async () => {
    const hidden = viewOf({ fields: [speciesView({ answers: null })] });
    const core = sequencesCore()
      .on('/annotation/get_sequence_view', () => done(hidden))
      .answer('/annotation/open_sequence_answers', refused(403));
    const { user } = await openFirst(core);

    await user.click(screen.getByRole('button', { name: 'Mostrar las respuestas de Especie' }));
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Mostrar' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('No se pudieron abrir');
  });

  it('names a medium that fails and the way to repair it (E2)', async () => {
    const core = failing(PHOTOS[1]);

    const { user } = await openFirst(core);

    expect(screen.getByText('Un medio no se puede leer')).toBeVisible();
    expect(screen.getByText(/hasta que Foto 2 se restaure desde/u)).toBeVisible();
    expect(core.inputsOf('/media/get_medium')).toHaveLength(3);
    await user.click(screen.getByRole('button', { name: 'Ir a Importar medios' }));
    expect(window.location.hash).toBe('#/tarjetas');
  });

  it('names every medium that fails (E2)', async () => {
    await openFirst(failing(PHOTOS[1], PHOTOS[2]));

    expect(screen.getByText('2 medios no se pueden leer')).toBeVisible();
    expect(screen.getByText(/hasta que Foto 2 y Foto 3 se restauren/u)).toBeVisible();
  });

  it('keeps the fields and history while the cloud store is unreachable (E3)', async () => {
    const away = failing(...PHOTOS)
      .on('/annotation/get_sequence_view', () => done(viewOf({ media_unavailable: true })))
      .on('/media/list_sequence_media', () =>
        done(
          PHOTOS.map((medium) => ({
            medium,
            kind: 'still',
            status: 'NotOnThisComputer',
            duration: null,
            taken_at: null,
          })),
        ),
      );

    await openFirst(away);

    expect(screen.getByText(/Sin conexión con la nube/u)).toBeVisible();
    expect(screen.getByText('Margay')).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Ir a Importar medios' })).not.toBeInTheDocument();
  });

  it('reads one person’s answers, the differing ones first (V8)', async () => {
    const core = sequencesCore().answer(
      '/annotation/list_person_answers',
      done([
        {
          answer: 'a',
          answer_value: 'Tapir de montaña',
          differs: true,
          final_value: null,
          leading_answer: 'Oso andino',
          sequence_field: SPECIES_ROW,
        },
      ]),
    );
    const { user } = open(core);
    await user.click(await screen.findByRole('button', { name: 'Más filtros' }));
    await user.click(screen.getByRole('combobox', { name: 'Quién respondió' }));
    await user.click(await screen.findByRole('option', { name: 'Lorena Castillo' }));

    await user.click(
      await screen.findByRole('button', {
        name: 'Leer las respuestas de Lorena Castillo una por una',
      }),
    );

    expect(await screen.findByRole('heading', { name: FIRST_CODE })).toBeVisible();
    expect(screen.getByText(/primero 1 secuencia en que difiere/u)).toBeVisible();
    const beside = screen.getByRole('region', {
      name: 'Respuestas de Lorena Castillo, junto a las demás',
    });
    expect(within(beside).getByText('Difiere')).toBeVisible();
    expect(within(beside).getByText('Oso andino')).toBeVisible();
    expect(within(beside).getByText('Aún no')).toBeVisible();
    expect(screen.getByText('Difiere en especie')).toBeVisible();
    expect(core.inputsOf(LISTING).at(-1)).toMatchObject({
      filters: { answered_by: ANNOTATOR },
    });

    await user.click(screen.getByRole('button', { name: 'Dejar de leer sus respuestas' }));

    expect(window.location.hash).toBe('#/secuencias');
  });
});

// Answers the listing as given, whatever the screen asks.
function listed(over: Parameters<typeof listingOf>[0]): SequencesCore {
  return sequencesCore().on(LISTING, () => done(listingOf(over)));
}

function viewing(over: Parameters<typeof viewOf>[0], roles?: ('coordinator' | 'expert')[]) {
  const core = sequencesCore(roles === undefined ? {} : { roles });
  return core.on('/annotation/get_sequence_view', () => done(viewOf(over)));
}

// The media whose files answer without content and do not open.
function failing(...broken: string[]): SequencesCore {
  return sequencesCore().on('/media/get_medium', ({ medium }) =>
    broken.includes(medium)
      ? done({ medium, kind: 'still', content: null, opens: false })
      : done({ medium, kind: 'still', content: PHOTO, opens: true }),
  );
}

function holding(...batches: ReturnType<typeof batchOf>[]) {
  return () =>
    done({
      batches,
      assignments_closed: [],
      sequences_freed: 0,
      answers_discarded: 0,
      fields_reopened: 0,
      counted: false,
      earlier_act: null,
    });
}

async function choose(user: UserEvent, box: string, option: string | RegExp): Promise<void> {
  await user.click(screen.getByRole('combobox', { name: box }));
  await user.click(await screen.findByRole('option', { name: option }));
}

async function tick(user: UserEvent, menu: string | RegExp, item: string | RegExp): Promise<void> {
  await user.click(screen.getByRole('button', { name: menu }));
  await user.click(await screen.findByRole('menuitemcheckbox', { name: item }));
  await user.keyboard('{Escape}');
}

function lastListing(core: SequencesCore) {
  return core.inputsOf(LISTING).at(-1);
}

describe('the filters and tabs of the list (UC-52 main.1, V1 to V3, E1)', () => {
  it('names a public model that nobody has tested beside its proposals (D-851)', async () => {
    open(listed({ current_model_untested: true }));

    expect(await screen.findByText('sin probar')).toBeVisible();
  });

  it('keeps one value of a filter, shown once (main.1)', async () => {
    const { core, user } = open();
    await screen.findByRole('region', { name: '2 secuencias' });

    // The later choice stands last in the menu, so keeping the first tick would not pass.
    await tick(user, /^Confianza del modelo/u, /^Insegura/u);
    await tick(user, /^Confianza del modelo/u, /^Muy insegura/u);

    await waitFor(() => {
      expect(lastListing(core)).toMatchObject({
        filters: { partition_filters: { confidence_band: 'VeryUnsure' } },
      });
    });
    expect(screen.queryByRole('button', { name: /^Quitar «Confianza/u })).not.toBeInTheDocument();
    // The label names the choice, so it carries no count of ticks.
    expect(
      screen.getByRole('button', { name: 'Confianza del modelo: Muy insegura' }),
    ).toBeVisible();
  });

  it('asks for some deployments in place of the stations (main.1)', async () => {
    const { core, user } = open();
    await screen.findByRole('region', { name: '2 secuencias' });
    await tick(user, /^Estaciones/u, 'EST03');
    await user.click(screen.getByRole('button', { name: 'Más filtros' }));

    await tick(user, /^Despliegues/u, 'EST03_R1');

    await waitFor(() => {
      expect(lastListing(core)).toMatchObject({
        scope: { stations: [], deployments: [DEPLOYMENT] },
      });
    });
    await user.click(screen.getByRole('button', { name: 'Partir estas secuencias' }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText('Los despliegues EST03_R1')).toBeVisible();
    await user.click(within(dialog).getByRole('button', { name: 'Volver' }));
    await user.click(screen.getByRole('button', { name: 'Quitar «Despliegues: EST03_R1»' }));
    await waitFor(() => {
      expect(lastListing(core)).toMatchObject({ scope: { deployments: [] } });
    });
  });

  it('lets the queue drop the deployments that narrow it', async () => {
    const { core, user } = open();
    await screen.findByRole('region', { name: '2 secuencias' });
    await user.click(screen.getByRole('button', { name: 'Más filtros' }));
    await tick(user, /^Despliegues/u, 'EST03_R1');
    await user.click(screen.getByRole('radio', { name: 'Cola de revisión' }));

    await user.click(
      await screen.findByRole('button', { name: 'Quitar los despliegues elegidos' }),
    );

    await waitFor(() => {
      expect(core.inputsOf('/annotation/get_review_queue').at(-1)).toMatchObject({
        scope: { deployments: [] },
      });
    });
  });

  it('forgets the card when she moves to another survey', async () => {
    const { core, user } = open();
    await user.click(await screen.findByRole('radio', { name: 'Importaciones' }));
    await user.click(await screen.findByRole('button', { name: 'Ver las secuencias de EST03_R1' }));
    await user.click(screen.getByRole('button', { name: 'Más filtros' }));

    await choose(user, 'Campaña', 'Muestreo 2025');

    await waitFor(() => {
      expect(lastListing(core)).toMatchObject({
        scope: { surveys: [idOf(2)] },
        filters: { card: null },
      });
    });
  });

  it('forgets the card when she picks a survey among the imports', async () => {
    const { core, user } = open();
    await user.click(await screen.findByRole('radio', { name: 'Importaciones' }));
    await user.click(await screen.findByRole('button', { name: 'Ver las secuencias de EST03_R1' }));
    await user.click(screen.getByRole('radio', { name: 'Importaciones' }));

    await choose(user, 'Campaña', /Muestreo 2025/u);
    await user.click(screen.getByRole('radio', { name: 'Todas' }));

    await waitFor(() => {
      expect(lastListing(core)).toMatchObject({
        scope: { surveys: [idOf(2)] },
        filters: { card: null },
      });
    });
  });

  it('words the batch that leaves out every sequence (E1)', async () => {
    const core = sequencesCore().on(LISTING, ({ filters }) =>
      done(
        filters.batch === null
          ? listingOf()
          : listingOf({
              lines: [],
              match_count: 0,
              nothing_matches: { filter_leaving_out_most: 'batch', matches_without_it: 2 },
            }),
      ),
    );
    const { user } = open(core);
    await screen.findByRole('region', { name: '2 secuencias' });

    await tick(user, /^Lote/u, BATCH_CODE);

    expect(
      await screen.findByRole('button', { name: `Quitar «Lote: ${BATCH_CODE}»` }),
    ).toBeVisible();
  });

  it('goes back to the first page when the list changes', async () => {
    const lines = Array.from({ length: 51 }, (_, index) =>
      lineOf(idOf(300 + index), `EST03_R1-${String(index + 1).padStart(4, '0')}`),
    );
    const { user } = open(listed({ lines, match_count: 51 }));
    await user.click(await screen.findByRole('button', { name: 'Página 2' }));
    expect(screen.queryByText('EST03_R1-0001')).not.toBeInTheDocument();

    await user.type(screen.getByRole('searchbox', { name: 'Buscar por código' }), 'E');

    expect(await screen.findByText('EST03_R1-0001')).toBeVisible();
    await user.click(await screen.findByRole('button', { name: 'Página 2' }));
    await choose(user, 'Orden', /las más recientes primero/u);
    expect(await screen.findByText('EST03_R1-0001')).toBeVisible();
  });

  it('offers no partition while nothing is listed', async () => {
    open(listed({ lines: [], match_count: 0 }));

    await screen.findByRole('region', { name: '0 secuencias' });
    expect(screen.getByRole('button', { name: 'Partir estas secuencias' })).toBeDisabled();
  });

  it('says that a person has no answers to read, until she changes the list (V8)', async () => {
    const core = sequencesCore()
      .answer('/annotation/list_person_answers', done([]))
      .on(LISTING, ({ filters }) =>
        done(filters.answered_by === null ? listingOf() : listingOf({ lines: [] })),
      );
    const { user } = open(core);
    await user.click(await screen.findByRole('button', { name: 'Más filtros' }));
    await choose(user, 'Quién respondió', 'Lorena Castillo');
    await user.click(
      await screen.findByRole('button', {
        name: 'Leer las respuestas de Lorena Castillo una por una',
      }),
    );
    expect(await screen.findByRole('alert')).toHaveTextContent('No hay respuestas suyas');

    await user.type(screen.getByRole('searchbox', { name: 'Buscar por código' }), 'E');

    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('counts the fields outside a batch and names the batch that holds one (V2)', async () => {
    const waiting = {
      sequence_field: SPECIES_ROW,
      reason: 'answers disagree',
      waiting_for: 'P3D',
      holding: 'WaitingOutsideBatch',
      review_batch: null,
    } as const;
    const held = {
      ...waiting,
      sequence_field: COUNT_ROW,
      holding: 'HeldByOpenReviewBatch',
      review_batch: BATCH,
    } as const;
    const core = sequencesCore().answer(
      '/annotation/get_review_queue',
      done({ lines: [waiting, held], nothing_matches: null }),
    );
    const { user } = open(core);

    await user.click(await screen.findByRole('radio', { name: 'Cola de revisión' }));

    const queue = await screen.findByRole('region', { name: '2 campos dudosos' });
    expect(within(queue).getByText(/^1 /u)).toBeVisible();
    expect(within(queue).getByText(`En el lote de revisión ${BATCH_CODE}`)).toBeVisible();
  });

  it('narrows the queue by one reason and one field, and cuts it as it is (V2, V3)', async () => {
    const { core, user } = open();
    await user.click(await screen.findByRole('radio', { name: 'Cola de revisión' }));
    await screen.findByRole('region', { name: '1 campo dudoso' });

    await tick(user, /^Motivo/u, 'Bandera');
    await tick(user, /^Motivo/u, 'Respuestas en desacuerdo');
    await tick(user, /^Campo/u, 'Especie');
    await tick(user, /^Campo/u, 'Cuántos');

    expect(
      screen.getByRole('button', { name: 'Motivo: Respuestas en desacuerdo' }),
    ).toHaveAttribute('data-set');
    expect(screen.getByRole('button', { name: 'Campo: Cuántos' })).toBeVisible();
    await waitFor(() => {
      expect(core.inputsOf('/annotation/get_review_queue').at(-1)).toMatchObject({
        reason: 'answers disagree',
        field: COUNT,
      });
    });
    await user.click(
      screen.getByRole('button', { name: 'Hacer lotes de revisión con estos campos' }),
    );
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText('Respuestas en desacuerdo · Cuántos')).toBeVisible();
    await user.click(within(dialog).getByRole('button', { name: 'Abrir la partición' }));
    expect(waitingPartition()).toMatchObject({
      kind: 'Review',
      reasons: ['answers disagree'],
      fields: [COUNT],
    });
    expect(core.inputsOf('/annotation/list_uncarried_filters')).toMatchObject([
      { partition_kind: 'ReviewBatches', filters: { code: null } },
    ]);
  });

  it('names the queue’s code search, which a review partition cannot carry (V3)', async () => {
    const core = sequencesCore().on('/annotation/list_uncarried_filters', ({ filters }) =>
      done(filters.code === null ? [] : ['code']),
    );
    const { user } = await moreFilters(core);
    await choose(user, 'Día o noche', 'De noche');
    await user.click(screen.getByRole('radio', { name: 'Cola de revisión' }));
    await user.type(await screen.findByRole('searchbox', { name: 'Buscar por código' }), '04');

    await user.click(
      await screen.findByRole('button', { name: 'Hacer lotes de revisión con estos campos' }),
    );

    const dialog = await screen.findByRole('dialog');
    expect(
      await within(dialog).findByText(/Buscar por código: 04\b.*no filtra por código/u),
    ).toBeVisible();
    expect(core.inputsOf('/annotation/list_uncarried_filters')).toMatchObject([
      { filters: { code: '04', partition_filters: { day_or_night: null } } },
    ]);
  });

  it('lets the queue drop the period that narrows it', async () => {
    const { core, user } = open();
    await user.click(await screen.findByRole('button', { name: 'Periodo' }));
    await user.type(screen.getByLabelText('Desde'), '2026-02-01');
    await user.click(screen.getByRole('radio', { name: 'Cola de revisión' }));

    await user.click(await screen.findByRole('button', { name: 'Quitar el periodo elegido' }));

    await waitFor(() => {
      expect(core.inputsOf('/annotation/get_review_queue').at(-1)).toMatchObject({
        scope: { period_start: null, period_end: null },
      });
    });
  });

  it('offers no review partition while the queue is empty', async () => {
    const core = sequencesCore().answer(
      '/annotation/get_review_queue',
      done({ lines: [], nothing_matches: null }),
    );
    const { user } = open(core);

    await user.click(await screen.findByRole('radio', { name: 'Cola de revisión' }));

    await screen.findByRole('region', { name: '0 campos dudosos' });
    expect(
      screen.getByRole('button', { name: 'Hacer lotes de revisión con estos campos' }),
    ).toBeDisabled();
  });

  it('leaves out of the partition’s words a filter that it cannot carry (V3)', async () => {
    const core = sequencesCore().answer('/annotation/list_uncarried_filters', done(['code']));
    const { user } = open(core);
    await user.type(await screen.findByRole('searchbox', { name: 'Buscar por código' }), '04');

    await user.click(await screen.findByRole('button', { name: 'Partir estas secuencias' }));

    const dialog = await screen.findByRole('dialog');
    // The value that stays behind stands under «No pasa», and nothing stands under «Pasa».
    expect(
      await within(dialog).findByText(/^Buscar por código: 04\. La partición no filtra/u),
    ).toBeVisible();
    expect(within(dialog).getByText('Ningún filtro')).toBeVisible();
  });

  it('opens no partition while it cannot say what it leaves out (V3)', async () => {
    const core = sequencesCore().answer('/annotation/list_uncarried_filters', refused(403));
    const { user } = open(core);

    await user.click(await screen.findByRole('button', { name: 'Partir estas secuencias' }));

    const dialog = await screen.findByRole('dialog');
    await within(dialog).findByRole('alert');
    expect(within(dialog).getByRole('button', { name: 'Abrir la partición' })).toBeDisabled();
    expect(within(dialog).getAllByText('PACHA no pudo averiguarlo.')).toHaveLength(2);
  });

  it('says neither what passes nor what stays behind while it reads them (V3)', async () => {
    const core = sequencesCore().on(
      '/annotation/list_uncarried_filters',
      () => new Promise(() => undefined) as never,
    );
    const { user } = open(core);

    await user.click(await screen.findByRole('button', { name: 'Partir estas secuencias' }));

    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getAllByText('Leyendo…')).toHaveLength(2);
  });
});

describe('what one sequence says about itself (UC-52 step 4, V7 to V9, E2)', () => {
  it('asks for no file of an erased medium and says why it is gone', async () => {
    const media = viewOf().media.map((each, index) =>
      index === 0
        ? { ...each, file_state: 'erased' as const, erase_reason: 'una foto de una persona' }
        : each,
    );

    const { core } = await openFirst(viewing({ media }));

    expect(screen.getByText('Archivo borrado: una foto de una persona')).toBeVisible();
    expect(core.inputsOf('/media/get_medium')).toHaveLength(2);
  });

  it.each([
    ['in the recycle bin', 'En la Papelera', 'Foto 1 · en la Papelera'],
    ['lost', 'Perdida', 'Foto 1 · sin ninguna copia'],
  ] as const)(
    'says why a medium that is %s has no file, and calls it no failure (E2)',
    async (file_state, mark, title) => {
      const media = viewOf().media.map((each) => ({ ...each, file_state }));

      await openFirst(
        failing(...PHOTOS).on('/annotation/get_sequence_view', () => done(viewOf({ media }))),
      );

      expect(screen.getByText(mark)).toBeVisible();
      expect(screen.getByText(title)).toBeVisible();
      expect(screen.queryByText(/no se pueden? leer/u)).not.toBeInTheDocument();
      expect(screen.queryByText(/no entra en ningún lote/u)).not.toBeInTheDocument();
    },
  );

  it('opens on the medium that fails to open (E2)', async () => {
    const core = sequencesCore().on('/media/get_medium', ({ medium }) =>
      done({
        medium,
        kind: 'still',
        content: medium === PHOTOS[1] ? null : PHOTO,
        opens: medium !== PHOTOS[1],
      }),
    );

    await openFirst(core);

    expect(screen.getByRole('region', { name: 'Foto 2' })).toBeVisible();
  });

  it.each([
    // This computer lacks the file and the core cannot say that the cloud holds it.
    {
      unavailable: true,
      status: 'NotOnThisComputer',
      badge: 'Sin conexión: las fotos esperan la nube',
    },
    { unavailable: false, status: 'NotOnThisComputer', badge: '3 medios no se pueden leer' },
    { unavailable: true, status: null, badge: '3 medios no se pueden leer' },
  ] as const)(
    'tells a file that waits for the cloud from one that fails (E2, E3): $status, $unavailable',
    async ({ unavailable, status, badge }) => {
      const core = viewing({ media_unavailable: unavailable })
        .on('/media/list_sequence_media', () =>
          done(
            PHOTOS.map((medium) => ({
              medium,
              kind: 'still',
              status,
              duration: null,
              taken_at: null,
            })),
          ),
        )
        .on('/media/get_medium', ({ medium }) =>
          done({ medium, kind: 'still', content: null, opens: false }),
        );

      await openFirst(core);

      expect(screen.getByText(badge)).toBeVisible();
    },
  );

  it('shows a Final field’s answers at once when she has none to open (D-782)', async () => {
    const unanswered = speciesView({ state: 'Final', answers: [], answer_count: 0 });

    await openFirst(viewing({ fields: [unanswered] }, ['coordinator', 'expert']));

    expect(screen.queryByRole('button', { name: /^Ver las respuestas/u })).not.toBeInTheDocument();
  });

  it('keeps a Final field closed when none of its answers counts (D-782)', async () => {
    const answers = speciesView().answers?.map((each) => ({ ...each, counted: false })) ?? [];
    const final = speciesView({ state: 'Final', answers, answer_count: 0 });

    await openFirst(viewing({ fields: [final] }, ['coordinator', 'expert']));

    expect(screen.getByRole('button', { name: 'Ver las respuestas de Especie' })).toBeVisible();
    expect(screen.getByText('Ninguna respuesta que cuente.')).toBeVisible();
  });

  it('shows an open field’s answers to an expert who has shown them', async () => {
    await openFirst(viewing({}, ['coordinator', 'expert']));

    expect(screen.getByText('Margay')).toBeVisible();
  });

  it('opens one Final field alone for an expert who holds the batch (D-782)', async () => {
    const core = viewing({ fields: [speciesView({ state: 'Final' })] }, [
      'coordinator',
      'expert',
    ]).on('/annotation/get_batch_change_result', holding(batchOf({ holders: [COORDINATOR] })));
    const { user } = await openFirst(core);

    await user.click(screen.getByRole('button', { name: 'Ver las respuestas de Especie' }));
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Mostrar' }));

    await screen.findByText('Margay');
    expect(core.inputsOf('/annotation/open_field_answers')).toHaveLength(1);
    expect(core.inputsOf('/annotation/open_sequence_answers')).toHaveLength(0);
  });

  it('opens one field for an expert whose annotation batch no longer holds it (D-744)', async () => {
    const hidden = speciesView({ answers: null, answers_agree: null });
    const core = viewing({ fields: [hidden], batches: [{ batch: BATCH, holds_now: false }] }, [
      'coordinator',
      'expert',
    ]).on('/annotation/get_batch_change_result', holding(batchOf({ holders: [COORDINATOR] })));
    const { user } = await openFirst(core);

    await user.click(screen.getByRole('button', { name: 'Mostrar las respuestas de Especie' }));
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Mostrar' }));

    await waitFor(() => {
      expect(core.inputsOf('/annotation/open_field_answers')).toHaveLength(1);
    });
  });

  it('says why an answer does not count, on the field and in the history (IFR-5)', async () => {
    const answers = speciesView().answers?.map((each) => ({
      ...each,
      counted: false,
      not_counted_reason: 'discarded by a coordinator',
    }));
    const history = [
      {
        at: '2026-05-20T10:00:00Z',
        event: 'AnswerArrived',
        person: ANNOTATOR,
        batch: null,
        not_counted_reason: 'given after her answers closed',
      } as const,
    ];

    await openFirst(viewing({ fields: [speciesView({ answers: answers ?? [] })], history }));

    expect(screen.getAllByText('No cuenta: quien coordina la descartó.')).toHaveLength(2);
    expect(screen.getByText(/No cuenta: llegó después de que sus respuestas/u)).toBeVisible();
  });

  it('writes the reason of a doubt in lower case in a sentence', async () => {
    await openFirst();

    expect(screen.getByText('En la cola de revisión: respuestas en desacuerdo')).toBeVisible();
    expect(screen.getByText(/^Especie · respuestas en desacuerdo\./u)).toBeVisible();
    expect(screen.getByText('1 en la cola de revisión')).toBeVisible();
  });

  it.each([
    {
      case: 'none ever held it',
      batches: [],
      said: ['Ningún lote abierto la tiene.', 'Ningún lote la ha tenido.'],
    },
    {
      case: 'one holds it now',
      batches: [{ batch: BATCH, holds_now: true }],
      said: ['Ningún otro lote la tuvo.'],
    },
    {
      case: 'one held it before',
      batches: [{ batch: BATCH, holds_now: false }],
      said: ['Ningún lote abierto la tiene.'],
    },
  ])('says which batches held it when $case (V6)', async ({ batches, said }) => {
    await openFirst(viewing({ batches }));

    const card = screen.getByRole('region', { name: 'Lotes' });
    for (const text of said) {
      expect(within(card).getByText(text)).toBeVisible();
    }
  });

  it('says that nobody has tested the current model (D-851)', async () => {
    await openFirst(viewing({ current_model_untested: true }));

    expect(screen.getByText('El modelo actual está marcado «sin probar».')).toBeVisible();
  });

  it('shows who escalated a doubt and a message that was erased (V7, D-957)', async () => {
    const core = sequencesCore().answer(
      '/annotation/list_conversation_messages',
      done([
        {
          author: ANNOTATOR,
          role: 'annotator',
          sent_at: '2026-05-24T10:00:00Z',
          field: SPECIES,
          instant: null,
          text: 'Un texto que se borró.',
          erased: true,
          escalated_from: ANNOTATOR,
          holder: EXPERT,
        },
      ]),
    );
    const { user } = await openFirst(core);

    await user.click(screen.getByRole('button', { name: 'Leer la conversación de Especie' }));

    expect(await screen.findByText('mensaje eliminado')).toBeVisible();
    expect(screen.queryByText('Un texto que se borró.')).not.toBeInTheDocument();
    expect(screen.getByText(/Irene Vásquez/u)).toBeVisible();
  });

  it('sets her comparison beside the answers once she shows them (V8, D-744)', async () => {
    let shown = false;
    const comparison = {
      answer: 'a',
      answer_value: 'Tapir de montaña',
      differs: true,
      final_value: null,
      leading_answer: 'Oso andino',
      sequence_field: SPECIES_ROW,
    };
    const hidden = speciesView({ answers: null, answers_agree: null });
    const core = sequencesCore({ roles: ['coordinator', 'expert'] })
      .on('/annotation/get_sequence_view', () =>
        done(viewOf({ fields: [shown ? speciesView() : hidden], batches: [] })),
      )
      .on('/annotation/list_person_answers', () => done(shown ? [comparison] : []))
      .on('/annotation/open_field_answers', () => {
        shown = true;
        return done(undefined);
      });
    const { user } = open(core);
    await user.click(await screen.findByRole('button', { name: 'Más filtros' }));
    await choose(user, 'Quién respondió', 'Lorena Castillo');
    await user.click(
      await screen.findByRole('button', {
        name: 'Leer las respuestas de Lorena Castillo una por una',
      }),
    );
    await screen.findByText(/están ocultas hasta que muestres/u);

    await user.click(screen.getByRole('button', { name: 'Mostrar las respuestas de Especie' }));
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Mostrar' }));

    expect(await screen.findByText('Difiere')).toBeVisible();
  });

  it('gives the role a message was written under, not the author’s role today (V7)', async () => {
    const core = sequencesCore().answer(
      '/annotation/list_conversation_messages',
      done([
        {
          author: EXPERT,
          role: 'coordinator',
          sent_at: '2026-05-24T10:00:00Z',
          field: SPECIES,
          instant: null,
          text: 'La revisaré.',
          erased: false,
          escalated_from: null,
          holder: null,
        },
      ]),
    );
    const { user } = await openFirst(core);

    await user.click(screen.getByRole('button', { name: 'Leer la conversación de Especie' }));

    expect(await screen.findByText('Irene Vásquez (coordinación)')).toBeVisible();
  });

  it('says what stopped the read of the comparison (V8)', async () => {
    let reads = 0;
    const core = sequencesCore().on('/annotation/list_person_answers', () => {
      reads += 1;
      return reads === 1 ? done([]) : refused(503);
    });
    const { user } = open(core);
    await user.click(await screen.findByRole('button', { name: 'Más filtros' }));
    await choose(user, 'Quién respondió', 'Lorena Castillo');

    await user.click(
      await screen.findByRole('button', {
        name: 'Leer las respuestas de Lorena Castillo una por una',
      }),
    );

    expect(await screen.findByRole('alert')).toHaveTextContent(/\S/u);
  });

  it('says that the person’s answers on a sequence are hidden (V8)', async () => {
    const core = sequencesCore().answer('/annotation/list_person_answers', done([]));
    const { user } = open(core);
    await user.click(await screen.findByRole('button', { name: 'Más filtros' }));
    await choose(user, 'Quién respondió', 'Lorena Castillo');

    await user.click(
      await screen.findByRole('button', {
        name: 'Leer las respuestas de Lorena Castillo una por una',
      }),
    );

    expect(await screen.findByText(/están ocultas hasta que muestres/u)).toBeVisible();
  });

  it('offers no previous or next to a sequence opened by its address', async () => {
    window.location.hash = `#/secuencias/${FIRST}`;
    render(
      <LocalApiProvider api={sequencesCore()}>
        <ScreenBarHost onBar={() => undefined}>
          <Sequences coordinator={COORDINATOR} />
        </ScreenBarHost>
      </LocalApiProvider>,
    );

    await screen.findByRole('heading', { name: FIRST_CODE });

    expect(screen.queryByRole('button', { name: 'Anterior' })).not.toBeInTheDocument();
  });
});

// The doubtful species of the second sequence, then the one of the first.
function queueOfTwo(): SequencesCore {
  const line = {
    reason: 'answers disagree',
    waiting_for: 'P3D',
    holding: 'WaitingOutsideBatch',
    review_batch: null,
  } as const;
  return sequencesCore().answer(
    '/annotation/get_review_queue',
    done({
      lines: [
        { ...line, sequence_field: idOf(72) },
        { ...line, sequence_field: SPECIES_ROW },
      ],
      nothing_matches: null,
    }),
  );
}

async function openQueue(core: SequencesCore = sequencesCore()) {
  const opened = open(core);
  await opened.user.click(await screen.findByRole('radio', { name: 'Cola de revisión' }));
  return opened;
}

async function moreFilters(core?: SequencesCore) {
  const opened = open(core);
  await opened.user.click(await screen.findByRole('button', { name: 'Más filtros' }));
  return opened;
}

async function readAnswersOfLorena(core: SequencesCore) {
  const opened = await moreFilters(core);
  await choose(opened.user, 'Quién respondió', 'Lorena Castillo');
  await opened.user.click(
    await screen.findByRole('button', {
      name: 'Leer las respuestas de Lorena Castillo una por una',
    }),
  );
  return opened;
}

function comparisonOf(row: string, over: Record<string, unknown> = {}) {
  return {
    answer: row,
    answer_value: 'Tapir de montaña',
    differs: true,
    final_value: null,
    leading_answer: 'Oso andino',
    sequence_field: row,
    ...over,
  };
}

describe('the chips, the pages and the searches of the list (UC-52 main.1, V1 to V3, E1)', () => {
  it.each([
    ['Cámara', 'Trailcam 000112', { camera: CAMERA }, { camera: null }],
    ['Día o noche', 'De noche', { day_or_night: 'Night' }, { day_or_night: null }],
    ['Estado de los campos', 'Aún falta', { field_state: 'StillMissing' }, { field_state: null }],
    ['Especie o tipo', 'Vehículos', { observation_type: 'vehicle' }, { observation_type: null }],
    [
      'Especies con individuos',
      'Solo las especies que se identifican por individuo',
      { individually_identified: true },
      { individually_identified: null },
    ],
  ])(
    'sends «%s» as she chooses it and takes it off by its chip',
    async (box, option, set, unset) => {
      const { core, user } = await moreFilters();

      await choose(user, box, option);

      await waitFor(() => {
        expect(lastListing(core)).toMatchObject({ filters: { partition_filters: set } });
      });
      await user.click(screen.getByRole('button', { name: `Quitar «${box}: ${option}»` }));
      await waitFor(() => {
        expect(lastListing(core)).toMatchObject({ filters: { partition_filters: unset } });
      });
    },
  );

  it.each([
    ['Dónde está', 'Con un medio sin verificar', { where: 'WithMediumUnverified' }],
    ['Tarjeta', 'EST03_R1', { card: CARD }],
  ])('sends «%s» and words it on a chip', async (box, option, set) => {
    const { core, user } = await moreFilters();

    await choose(user, box, option);

    await waitFor(() => {
      expect(lastListing(core)).toMatchObject({ filters: set });
    });
    expect(screen.getByRole('button', { name: `Quitar «${box}: ${option}»` })).toBeVisible();
  });

  it('names a set period on its chip and in the scope of a partition (V3)', async () => {
    const { core, user } = open();
    await user.click(await screen.findByRole('button', { name: 'Periodo' }));

    await user.type(screen.getByLabelText('Desde'), '2026-02-01');
    await user.type(screen.getByLabelText('Hasta'), '2026-02-10');

    const chip = screen.getByRole('button', { name: 'Periodo: del 1 feb 2026 al 10 feb 2026' });
    expect(chip).toHaveAttribute('data-set');
    await waitFor(() => {
      expect(lastListing(core)).toMatchObject({
        scope: { period_start: '2026-02-01', period_end: '2026-02-10' },
      });
    });
    await user.click(await screen.findByRole('button', { name: 'Partir estas secuencias' }));
    const dialog = await screen.findByRole('dialog');
    expect(
      within(dialog).getByText('Toda la campaña, del 1 feb 2026 al 10 feb 2026'),
    ).toBeVisible();
  });

  it('fills a set chip dark and carries its stations into the partition (V3)', async () => {
    const { user } = open();
    await screen.findByRole('region', { name: '2 secuencias' });
    expect(screen.getByRole('button', { name: 'Estaciones' })).not.toHaveAttribute('data-set');

    await tick(user, /^Estaciones/u, 'EST03');

    expect(screen.getByRole('button', { name: 'Estaciones: EST03' })).toHaveAttribute('data-set');
    await user.click(await screen.findByRole('button', { name: 'Partir estas secuencias' }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText('Estaciones EST03')).toBeVisible();
    expect(await within(dialog).findByText('Todo lo que filtras pasa.')).toBeVisible();
  });

  it('says that the scope holds nothing when no filter can be named (E1)', async () => {
    open(
      listed({
        lines: [],
        match_count: 0,
        nothing_matches: { filter_leaving_out_most: 'scope', matches_without_it: 0 },
      }),
    );

    expect(await screen.findByText(/^No hay nada en este alcance/u)).toBeVisible();
    expect(screen.queryByRole('button', { name: /^Quitar/u })).not.toBeInTheDocument();
  });

  it('writes one match in the singular (E1)', async () => {
    const core = sequencesCore().on(LISTING, ({ filters }) =>
      done(
        listingOf(
          filters.code === null
            ? {}
            : {
                lines: [],
                match_count: 0,
                nothing_matches: { filter_leaving_out_most: 'code', matches_without_it: 1 },
              },
        ),
      ),
    );
    const { user } = open(core);

    await user.type(await screen.findByRole('searchbox', { name: 'Buscar por código' }), '9');

    expect(await screen.findByText(/sin él entraría 1 secuencia\.$/u)).toBeVisible();
  });

  it('lists a card’s sequences without the filters that she had set (V1)', async () => {
    const { core, user } = open();
    await user.type(await screen.findByRole('searchbox', { name: 'Buscar por código' }), '04');
    await tick(user, /^Estaciones/u, 'EST03');
    await user.click(screen.getByRole('radio', { name: 'Importaciones' }));

    await user.click(await screen.findByRole('button', { name: 'Ver las secuencias de EST03_R1' }));

    await waitFor(() => {
      expect(lastListing(core)).toMatchObject({
        scope: { surveys: [SURVEY], stations: [] },
        filters: { card: CARD, code: null },
      });
    });
  });

  it('shows where each card came from and that no model ran on it (V1)', async () => {
    const card = {
      card: CARD,
      deployment: DEPLOYMENT,
      period_start: '2026-01-10',
      period_end: '2026-03-06',
      imported_at: '2026-03-08T12:00:00Z',
      imported_by: COORDINATOR,
      computer: 'la computadora del campamento',
      sequences: 212,
      media_unverified: 0,
      model_run: null,
    };
    // A zone behind UTC, where converting a date without a clock would give the day before.
    vi.stubEnv('TZ', 'America/Guayaquil');
    const { user } = open(sequencesCore().answer('/media/list_imports', done([card])));

    await user.click(await screen.findByRole('radio', { name: 'Importaciones' }));

    const cards = await screen.findByRole('region', { name: '1 tarjeta' });
    expect(within(cards).getByText('EST03 · sendero norte')).toBeVisible();
    expect(within(cards).getByText('10 ene 2026 – 6 mar 2026')).toBeVisible();
    expect(within(cards).getByText('Sin ejecutar')).toBeVisible();
    expect(within(cards).getByText('1–1 de 1 tarjeta')).toBeVisible();
  });

  it('draws the cards one page at a time', async () => {
    const cards = Array.from({ length: 51 }, (_, index) => ({
      card: idOf(400 + index),
      deployment: DEPLOYMENT,
      period_start: '2026-01-10',
      period_end: '2026-03-06',
      imported_at: '2026-03-08T12:00:00Z',
      imported_by: COORDINATOR,
      computer: 'la computadora del campamento',
      sequences: 1,
      media_unverified: 0,
      model_run: null,
    }));
    const { user } = open(sequencesCore().answer('/media/list_imports', done(cards)));
    await user.click(await screen.findByRole('radio', { name: 'Importaciones' }));
    expect(await screen.findByText('1–50 de 51 tarjetas')).toBeVisible();

    await user.click(screen.getByRole('button', { name: 'Página 2' }));

    expect(screen.getByText('51–51 de 51 tarjetas')).toBeVisible();
    expect(screen.getAllByRole('button', { name: /^Ver las secuencias de/u })).toHaveLength(1);
  });

  it('names her search when no card matches it, and clears it (E1)', async () => {
    const { user } = open();
    await user.click(await screen.findByRole('radio', { name: 'Importaciones' }));
    const box = await screen.findByRole('searchbox', { name: 'Buscar una tarjeta' });

    await user.type(box, 'zzz');

    expect(screen.getByText('Sin «Buscar una tarjeta: zzz» habría 1 tarjeta.')).toBeVisible();
    await user.click(screen.getByRole('button', { name: 'Quitar «Buscar una tarjeta: zzz»' }));
    expect(screen.getByRole('region', { name: '1 tarjeta' })).toBeVisible();
  });
});

describe('the review queue (UC-52 V2, E1)', () => {
  it('words a field that waits for another expert or in a batch without a code', async () => {
    const line = { reason: 'answers disagree', waiting_for: 'P3D' } as const;
    await openQueue(
      sequencesCore().answer(
        '/annotation/get_review_queue',
        done({
          lines: [
            {
              ...line,
              sequence_field: SPECIES_ROW,
              holding: 'NeedsAnotherExpert',
              review_batch: null,
            },
            {
              ...line,
              sequence_field: COUNT_ROW,
              holding: 'HeldByOpenReviewBatch',
              review_batch: idOf(91),
            },
          ],
          nothing_matches: null,
        }),
      ),
    );

    expect(await screen.findByText('Espera otra experta o un especialista')).toBeVisible();
    expect(screen.getByText('En un lote de revisión')).toBeVisible();
    expect(screen.getByText('0 esperan fuera de un lote de revisión')).toBeVisible();
  });

  it('finds the sequences of its lines without the filters of the list', async () => {
    const { core, user } = open();
    await screen.findByRole('region', { name: '2 secuencias' });
    await tick(user, /^Confianza del modelo/u, /^Muy insegura/u);

    await user.click(screen.getByRole('radio', { name: 'Cola de revisión' }));

    await screen.findByRole('region', { name: '1 campo dudoso' });
    expect(lastListing(core)).toMatchObject({
      filters: {
        where: 'WithDoubtfulFields',
        partition_filters: { confidence_band: null },
      },
    });
  });

  it('narrows by a station that she chooses there, and names it on the chip', async () => {
    const { core, user } = await openQueue();
    await screen.findByRole('region', { name: '1 campo dudoso' });

    await tick(user, /^Estaciones/u, 'EST03');

    expect(await screen.findByRole('button', { name: 'Estaciones: EST03' })).toBeVisible();
    await waitFor(() => {
      expect(core.inputsOf('/annotation/get_review_queue').at(-1)).toMatchObject({
        scope: { stations: [STATION] },
      });
    });
  });

  it('names the filter that leaves out every field, and takes it off (E1)', async () => {
    const full = {
      sequence_field: SPECIES_ROW,
      reason: 'answers disagree',
      waiting_for: 'P3D',
      holding: 'WaitingOutsideBatch',
      review_batch: null,
    } as const;
    const core = sequencesCore().on('/annotation/get_review_queue', ({ reason }) =>
      done(
        reason === null
          ? { lines: [full], nothing_matches: null }
          : {
              lines: [],
              nothing_matches: { filter_leaving_out_most: 'reason', matches_without_it: 1 },
            },
      ),
    );
    const { user } = await openQueue(core);
    await screen.findByRole('region', { name: '1 campo dudoso' });
    await tick(user, /^Motivo/u, 'Bandera');
    expect(await screen.findByText('Sin «Motivo» habría 1 campo dudoso.')).toBeVisible();

    await user.click(screen.getByRole('button', { name: 'Quitar «Motivo»' }));

    expect(await screen.findByRole('region', { name: '1 campo dudoso' })).toBeVisible();
  });

  it('names her code search when it leaves out every field, and clears it (E1)', async () => {
    const { user } = await openQueue();
    const box = await screen.findByRole('searchbox', { name: 'Buscar por código' });
    await screen.findByRole('region', { name: '1 campo dudoso' });
    await user.type(box, '0415');
    expect(screen.getByRole('region', { name: '1 campo dudoso' })).toBeVisible();

    await user.type(box, '9');

    expect(screen.getByText('Sin «Buscar por código: 04159» habría 1 campo dudoso.')).toBeVisible();
    await user.click(screen.getByRole('button', { name: 'Quitar «Buscar por código: 04159»' }));
    expect(screen.getByRole('region', { name: '1 campo dudoso' })).toBeVisible();
  });

  it('walks in the order of its lines and marks the field in that sequence only', async () => {
    const { user } = await openQueue(queueOfTwo());

    await user.click(await screen.findByRole('button', { name: `Abrir ${SECOND_CODE}, Especie` }));
    expect(await screen.findByText('El campo que abriste desde la cola')).toBeVisible();
    expect(screen.getByText('1 de 2')).toBeVisible();
    await user.click(screen.getByRole('button', { name: 'Siguiente' }));

    expect(await screen.findByRole('heading', { name: FIRST_CODE })).toBeVisible();
    expect(screen.queryByText('El campo que abriste desde la cola')).not.toBeInTheDocument();
  });

  it('draws one page at a time', async () => {
    const rows = Array.from({ length: 51 }, (_, index) => idOf(500 + index));
    const line = {
      reason: 'answers disagree',
      waiting_for: 'P3D',
      holding: 'WaitingOutsideBatch',
      review_batch: null,
    } as const;
    const core = sequencesCore()
      .on('/annotation/get_sequence_view', () =>
        done(viewOf({ fields: [speciesView({ fields_of_a_sequence: rows })] })),
      )
      .answer(
        '/annotation/get_review_queue',
        done({
          lines: rows.map((row) => ({ ...line, sequence_field: row })),
          nothing_matches: null,
        }),
      );
    const { user } = await openQueue(core);
    expect(await screen.findByText('1–50 de 51 campos dudosos')).toBeVisible();

    await user.click(screen.getByRole('button', { name: 'Página 2' }));

    expect(screen.getByText('51–51 de 51 campos dudosos')).toBeVisible();
    expect(screen.getAllByRole('button', { name: /^Abrir /u })).toHaveLength(1);
  });

  it('asks for a few views at a time', async () => {
    let asking = 0;
    let most = 0;
    const lines = Array.from({ length: 20 }, (_, index) =>
      lineOf(idOf(600 + index), `EST03_R1-${String(index)}`),
    );
    const core = listed({ lines }).on('/annotation/get_sequence_view', () => {
      asking += 1;
      most = Math.max(most, asking);
      return new Promise((resolve) => {
        setTimeout(() => {
          asking -= 1;
          resolve(done(viewOf()));
        }, 0);
      }) as never;
    });

    await openQueue(core);

    await screen.findByRole('region', { name: '1 campo dudoso' });
    expect(most).toBe(8);
    expect(core.inputsOf('/annotation/get_sequence_view')).toHaveLength(20);
  });
});

describe('the fields, history and media of one sequence (UC-52 step 4, IFR-5)', () => {
  it.each([
    [true, 'que coinciden'],
    [false, 'que no coinciden'],
  ])('says of hidden answers that agree = %s: «%s» (D-1018)', async (answers_agree, words) => {
    await openFirst(viewing({ fields: [speciesView({ answers: null, answers_agree })] }));

    expect(
      screen.getByText(`2 respuestas, ${words}. Quién respondió qué está oculto.`),
    ).toBeVisible();
  });

  it.each([
    [0, 'Ninguna respuesta que cuente. Si hay alguna, está oculta.'],
    [1, '1 respuesta. Quién respondió qué está oculto.'],
  ])('words a hidden field with %i counted answers: «%s» (D-967)', async (answer_count, words) => {
    const hidden = speciesView({ answers: null, answers_agree: null, answer_count });

    await openFirst(viewing({ fields: [hidden] }));

    expect(screen.getByText(words)).toBeVisible();
  });

  it('marks a restricted field and an answer that was not blind', async () => {
    const answers = speciesView().answers?.map((each) => ({ ...each, not_blind: true })) ?? [];

    await openFirst(viewing({ fields: [speciesView({ restricted: true, answers })] }));

    expect(screen.getByText('Campo restringido')).toBeVisible();
    expect(screen.getAllByText('No ciega')).toHaveLength(2);
  });

  it('keeps apart a field without answers that is restricted or waits for an expert', async () => {
    const fields = [
      { ...unansweredView(SPECIES, SPECIES_ROW), restricted: true },
      { ...unansweredView(COUNT, COUNT_ROW), reasons: ['flag' as const] },
    ];

    await openFirst(viewing({ fields }));

    // The one line of the bare fields would carry neither mark.
    expect(screen.getByText('Campo restringido')).toBeVisible();
    expect(screen.getByText('En la cola de revisión: bandera')).toBeVisible();
  });

  it('shows the first proposal, the best one, in the header', async () => {
    const proposals = [
      { model: idOf(99), value: 'Tigrillo', confidence: 0.38 },
      { model: idOf(99), value: 'Margay', confidence: 0.12 },
    ];

    await openFirst(viewing({ proposals }));

    expect(screen.getByText('Muy insegura · 0,38')).toBeVisible();
  });

  it('words a run of a model, an opened reply and a batch that it cannot read', async () => {
    // A zone ahead of UTC, where converting the camera's evening would give the next day.
    vi.stubEnv('TZ', 'Europe/Madrid');
    const event = { at: '2026-05-20T10:00:00Z', batch: null, not_counted_reason: null };
    const history = [
      // An evening shot, which is already the next day in UTC.
      { ...event, event: 'CameraTookIt', person: null, at: '2026-02-19T23:16:00-05:00' },
      { ...event, event: 'ModelRan', person: null },
      { ...event, event: 'EnteredBatch', person: null, batch: idOf(91) },
      { ...event, event: 'AnnotatorOpenedReply', person: ANNOTATOR },
    ] as const;

    await openFirst(viewing({ history: [...history] }));

    const card = screen.getByRole('region', { name: 'Historial' });
    expect(within(card).getByText('19 feb 2026')).toBeVisible();
    expect(within(card).getByText('PACHA ejecutó un modelo sobre la secuencia.')).toBeVisible();
    expect(within(card).getByText('Entró en un lote cuyo código no se pudo leer.')).toBeVisible();
    expect(within(card).getByText(/abrió la respuesta de las expertas/u)).toBeVisible();
  });

  it.each([
    {
      case: 'a review batch with one holder',
      batches: [batchOf({ kind: 'Review', holders: [ANNOTATOR] })],
      words: /lote de revisión\. Lo tiene: Lorena Castillo\./u,
    },
    { case: 'a batch it cannot read', batches: [], words: /Un lote que no se pudo leer\./u },
    { case: 'a batch that nobody holds', batches: [batchOf({ holders: [] })], words: /Nadie lo/u },
  ])('words $case (V6)', async ({ batches, words }) => {
    await openFirst(sequencesCore().on('/annotation/get_batch_change_result', holding(...batches)));

    const card = screen.getByRole('region', { name: 'Lotes' });
    expect(within(card).getByText(words)).toBeVisible();
  });

  it('plays a clip, and shows the medium whose thumbnail she picks', async () => {
    const core = sequencesCore().on('/media/list_sequence_media', () =>
      done(
        PHOTOS.map((medium, index) => ({
          medium,
          kind: index === 0 ? 'clip' : 'still',
          status: null,
          duration: null,
          taken_at: null,
        })),
      ),
    );

    const { user } = await openFirst(core);

    const stage = screen.getByRole('region', { name: 'Vídeo 1' });
    expect(stage.querySelector('video')).toHaveAttribute('aria-label', 'Vídeo 1');
    await user.click(screen.getByRole('button', { name: 'Foto 2' }));
    expect(screen.getByRole('img', { name: 'Foto 2' })).toBeVisible();
  });
});

describe('one person’s answers beside the others (UC-52 V8, D-549, D-782)', () => {
  it('says agreement only where one answer leads, with the Final value', async () => {
    const comparisons = [
      comparisonOf(SPECIES_ROW, {
        differs: false,
        leading_answer: 'Tapir de montaña',
        final_value: 'Puma',
      }),
      comparisonOf(COUNT_ROW, { differs: false, leading_answer: null }),
    ];

    await readAnswersOfLorena(
      sequencesCore().answer('/annotation/list_person_answers', done(comparisons)),
    );

    const beside = await screen.findByRole('region', { name: /^Respuestas de Lorena/u });
    expect(within(beside).getAllByText('Coincide')).toHaveLength(1);
    expect(within(beside).getByText('Ninguna respuesta va primero')).toBeVisible();
    expect(within(beside).getByText('Puma')).toBeVisible();
    expect(screen.getByText(/ninguna difiere de lo que más respondieron/u)).toBeVisible();
    expect(screen.queryByText(/^Difiere en/u)).not.toBeInTheDocument();
  });

  it('starts with the sequence that differs, in the order of the list', async () => {
    const core = sequencesCore().answer(
      '/annotation/list_person_answers',
      done([comparisonOf(idOf(72))]),
    );

    const { user } = await readAnswersOfLorena(core);

    expect(await screen.findByRole('heading', { name: SECOND_CODE })).toBeVisible();
    expect(lastListing(core)).toMatchObject({ order: 'CameraOrder' });
    await user.click(screen.getByRole('button', { name: 'Siguiente' }));
    expect(await screen.findByRole('heading', { name: FIRST_CODE })).toBeVisible();
  });

  it('forgets her walk once she stops reading', async () => {
    const core = sequencesCore().answer(
      '/annotation/list_person_answers',
      done([comparisonOf(SPECIES_ROW)]),
    );
    const { user } = await readAnswersOfLorena(core);
    await user.click(await screen.findByRole('button', { name: 'Dejar de leer sus respuestas' }));

    window.location.hash = `#/secuencias/${FIRST}`;

    await screen.findByRole('heading', { name: FIRST_CODE });
    expect(screen.queryByText(/^Lees las respuestas/u)).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Anterior' })).not.toBeInTheDocument();
  });

  it('keeps a Final field closed to an expert in the comparison and the conversation', async () => {
    const core = sequencesCore({ roles: ['coordinator', 'expert'] })
      .on('/annotation/get_sequence_view', () =>
        done(viewOf({ fields: [speciesView({ state: 'Final' })], batches: [] })),
      )
      .answer('/annotation/list_person_answers', done([comparisonOf(SPECIES_ROW)]));
    const { user } = await readAnswersOfLorena(core);
    const beside = await screen.findByRole('region', { name: /^Respuestas de Lorena/u });
    expect(within(beside).getByText(/están ocultas hasta que muestres/u)).toBeVisible();
    expect(screen.queryByText('Oso andino')).not.toBeInTheDocument();
    expect(screen.queryByText('Difiere')).not.toBeInTheDocument();
    expect(screen.queryByText('Difiere en especie')).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Leer la conversación de Especie' }));
    expect(screen.getByText(/La conversación queda oculta/u)).toBeVisible();
    expect(core.inputsOf('/annotation/open_field_answers')).toHaveLength(0);

    await user.click(screen.getByRole('button', { name: 'Ver las respuestas de Especie' }));
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Mostrar' }));

    expect(await screen.findByText('Oso andino')).toBeVisible();
  });
});

// The species of the first sequence, open with one answer that arrived at a given instant.
function answeredAt(arrived_at: string): ReturnType<typeof speciesView> {
  const answers = speciesView().answers?.slice(0, 1) ?? [];
  return speciesView({ answers: answers.map((each) => ({ ...each, arrived_at })) });
}

// Fifty-one sequences, each with one doubtful species, which the list and the queue both hold.
function fiftyOneSequences(): SequencesCore {
  const indexes = Array.from({ length: 51 }, (_, index) => index);
  const codeOf = new Map(indexes.map((i) => [idOf(600 + i), `EST03_R1-${String(i)}`]));
  const lines = [...codeOf].map(([sequence, code]) => lineOf(sequence, code));
  return listed({ lines })
    .on('/annotation/get_sequence_view', ({ sequence }) => {
      const row = idOf(700 + [...codeOf.keys()].indexOf(sequence));
      const fields = [speciesView({ fields_of_a_sequence: [row] })];
      return done(viewOf({ sequence, code: codeOf.get(sequence) ?? '', fields }));
    })
    .answer(
      '/annotation/get_review_queue',
      done({
        lines: indexes.map((i) => ({
          sequence_field: idOf(700 + i),
          reason: 'answers disagree' as const,
          waiting_for: 'P3D',
          holding: 'WaitingOutsideBatch' as const,
          review_batch: null,
        })),
        nothing_matches: null,
      }),
    );
}

describe('what stays apart or out of sight (UC-52 step 4, V2, D-782, D-967)', () => {
  it('keeps a field apart while it may hold an answer that does not count', async () => {
    const discarded = speciesView().answers?.slice(0, 1) ?? [];
    const fields = [
      {
        ...unansweredView(SPECIES, SPECIES_ROW),
        answers: discarded.map((each) => ({
          ...each,
          counted: false,
          not_counted_reason: 'discarded by a coordinator',
        })),
      },
      // Hidden answers, among which a discarded one may wait.
      { ...unansweredView(COUNT, COUNT_ROW), answers: null },
    ];

    await openFirst(viewing({ fields }));

    expect(screen.getByText('Tigrillo', { selector: '.seq-answer__value' })).toBeVisible();
    expect(screen.getByText(/^No cuenta:/u)).toBeVisible();
    expect(screen.getByRole('button', { name: 'Mostrar las respuestas de Cuántos' })).toBeVisible();
  });

  it('opens one Final field and keeps the other closed to an expert', async () => {
    const fields = [
      speciesView({ state: 'Final' }),
      speciesView({ field: COUNT, fields_of_a_sequence: [COUNT_ROW], state: 'Final' }),
    ];
    const { user } = await openFirst(viewing({ fields }, ['coordinator', 'expert']));

    await user.click(screen.getByRole('button', { name: 'Ver las respuestas de Especie' }));
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Mostrar' }));

    expect(await screen.findByText('Margay')).toBeVisible();
    expect(screen.getByRole('button', { name: 'Ver las respuestas de Cuántos' })).toBeVisible();
  });

  it('keeps one row for each waiting entry of a field through a search (D-1014)', async () => {
    const line = {
      waiting_for: 'P3D',
      holding: 'WaitingOutsideBatch',
      review_batch: null,
    } as const;
    // Two experts who doubt one field leave two entries that read the same.
    const doubted = {
      ...line,
      sequence_field: SPECIES_ROW,
      reason: 'doubted in an analysis' as const,
    };
    const lines = [
      { ...line, sequence_field: SPECIES_ROW, reason: 'flag' as const },
      doubted,
      doubted,
      { ...line, sequence_field: idOf(72), reason: 'flag' as const },
    ];
    const { user } = await openQueue(
      sequencesCore().answer(
        '/annotation/get_review_queue',
        done({ lines, nothing_matches: null }),
      ),
    );
    await screen.findByRole('region', { name: '4 campos dudosos' });

    await user.type(screen.getByRole('searchbox', { name: 'Buscar por código' }), SECOND_CODE);

    expect(screen.getAllByRole('button', { name: /^Abrir /u })).toHaveLength(1);
    expect(screen.getByRole('button', { name: `Abrir ${SECOND_CODE}, Especie` })).toBeVisible();
  });

  it('keeps the other filters when it reads one person’s answers (V8)', async () => {
    const { core, user } = await moreFilters();
    await choose(user, 'Día o noche', 'De noche');
    await choose(user, 'Quién respondió', 'Lorena Castillo');

    await user.click(
      await screen.findByRole('button', {
        name: 'Leer las respuestas de Lorena Castillo una por una',
      }),
    );

    await waitFor(() => {
      expect(lastListing(core)).toMatchObject({
        filters: { answered_by: ANNOTATOR, partition_filters: { day_or_night: 'Night' } },
      });
    });
  });

  it('names the batch that it filters by on the chip', async () => {
    const { user } = open();
    await screen.findByRole('region', { name: '2 secuencias' });

    await tick(user, /^Lote/u, BATCH_CODE);

    expect(screen.getByRole('button', { name: `Lote: ${BATCH_CODE}` })).toBeVisible();
  });
});

describe('the clocks of the screen (UC-52 step 4, V1, V2)', () => {
  // Every act below is an evening in UTC and already the next day in this zone.
  const ahead = 'Europe/Madrid';

  it('dates the wait of the queue and an import in this computer’s time', async () => {
    vi.stubEnv('TZ', ahead);
    const card = {
      card: CARD,
      deployment: DEPLOYMENT,
      period_start: '2026-01-10',
      period_end: '2026-03-06',
      imported_at: '2026-03-08T23:30:00Z',
      imported_by: COORDINATOR,
      computer: 'la computadora del campamento',
      sequences: 212,
      media_unverified: 0,
      model_run: null,
    };
    // Thirteen hours before the noon of 27 May is the evening of 26 May in UTC.
    const line = {
      sequence_field: SPECIES_ROW,
      reason: 'flag' as const,
      waiting_for: 'PT13H',
      holding: 'WaitingOutsideBatch' as const,
      review_batch: null,
    };
    const { user } = await openQueue(
      sequencesCore()
        .answer('/annotation/get_review_queue', done({ lines: [line], nothing_matches: null }))
        .answer('/media/list_imports', done([card])),
    );
    expect(await screen.findByText('27 may 2026')).toBeVisible();

    await user.click(screen.getByRole('radio', { name: 'Importaciones' }));

    expect(await screen.findByText(/^9 mar 2026 · /u)).toBeVisible();
  });

  it('dates an answer, a message and an act of the history in this computer’s time', async () => {
    vi.stubEnv('TZ', ahead);
    const history = [
      {
        at: '2026-05-18T23:00:00Z',
        event: 'CardImported' as const,
        person: COORDINATOR,
        batch: null,
        not_counted_reason: null,
      },
    ];
    const core = viewing({ fields: [answeredAt('2026-05-20T23:00:00Z')], history }).answer(
      '/annotation/list_conversation_messages',
      done([
        {
          author: EXPERT,
          role: 'expert',
          sent_at: '2026-05-24T23:00:00Z',
          field: SPECIES,
          instant: null,
          text: 'Parece el mismo animal.',
          erased: false,
          escalated_from: null,
          holder: null,
        },
      ]),
    );
    const { user } = await openFirst(core);

    await user.click(screen.getByRole('button', { name: 'Leer la conversación de Especie' }));

    expect(screen.getByText('21 may 2026')).toBeVisible();
    expect(screen.getByText('19 may 2026')).toBeVisible();
    expect(await screen.findByText(/25 may 2026/u)).toBeVisible();
  });

  it('writes a height of thousands in groups of three', async () => {
    const { deployment } = viewOf();

    await openFirst(viewing({ deployment: { ...deployment, height: 3399.6 } }));

    expect(screen.getByText('3 400 m')).toBeVisible();
  });
});

describe('the pages and walks of the list (UC-52 V1, V2, V5)', () => {
  it.each([
    ['a code', (user: UserEvent) => user.type(screen.getByRole('searchbox'), 'EST')],
    ['a reason', (user: UserEvent) => tick(user, /^Motivo/u, 'Bandera')],
    ['a field', (user: UserEvent) => tick(user, /^Campo/u, 'Especie')],
    ['a station', (user: UserEvent) => tick(user, /^Estaciones/u, 'EST03')],
  ])('returns the queue to its first page when she asks for %s', async (_, ask) => {
    const { user } = await openQueue(fiftyOneSequences());
    await user.click(await screen.findByRole('button', { name: 'Página 2' }));

    await ask(user);

    expect(await screen.findByText('1–50 de 51 campos dudosos')).toBeVisible();
  });

  it.each([
    ['a search', (user: UserEvent) => user.type(screen.getByRole('searchbox'), 'EST')],
    ['another survey', (user: UserEvent) => choose(user, 'Campaña', /Muestreo 2025/u)],
  ])('returns the cards to their first page after %s', async (_, ask) => {
    const cards = Array.from({ length: 51 }, (__, index) => ({
      card: idOf(400 + index),
      deployment: DEPLOYMENT,
      period_start: '2026-01-10',
      period_end: '2026-03-06',
      imported_at: '2026-03-08T12:00:00Z',
      imported_by: COORDINATOR,
      computer: 'la computadora del campamento',
      sequences: 1,
      media_unverified: 0,
      model_run: null,
    }));
    const { user } = open(sequencesCore().answer('/media/list_imports', done(cards)));
    await user.click(await screen.findByRole('radio', { name: 'Importaciones' }));
    await user.click(await screen.findByRole('button', { name: 'Página 2' }));

    await ask(user);

    expect(await screen.findByText('1–50 de 51 tarjetas')).toBeVisible();
  });

  it.each([
    ['Todas', 'Abrir EST03_R1-50'],
    ['Cola de revisión', 'Abrir EST03_R1-50, Especie'],
  ])('walks the whole list of the tab «%s» from its second page', async (tab, last) => {
    const { user } = open(fiftyOneSequences());
    await user.click(await screen.findByRole('radio', { name: tab }));
    await user.click(await screen.findByRole('button', { name: 'Página 2' }));

    await user.click(screen.getByRole('button', { name: last }));

    expect(await screen.findByText('51 de 51')).toBeVisible();
  });
});
