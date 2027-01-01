/**
 * The flows of UC-51 on the home, against the fake core.
 */

import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { CurrentPersonProvider, personId } from '../../api/current-person.tsx';
import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import { CallOutcome, type LocalApi } from '../../api/local-api.ts';
import { SignInProvider } from '../../api/sign-in.tsx';
import { done, SIGNED_IN_PATH } from '../../api/sign-in-fixtures.ts';
import type { components } from '../../../shared/api/schema.ts';
import { ShellList } from '../../../shared/api/shell-lists.ts';
import {
  ANNOTATOR_WORK,
  COORDINATOR_WORK,
  SPECIALIST,
  EXPERT_WORK,
  homeCore,
  EXPERT,
  heldAssignment,
  item,
  MARIO,
  nextThing,
  NORA,
  NOW,
  pendingWork,
  PRACTITIONER_WORK,
  SPECIALIST_WORK,
  PRACTITIONER,
  WAITING,
} from './fixtures.ts';
import {
  ACCESS,
  ADDED,
  aKindNotice,
  aTask,
  AWAITING_ROLE,
  COPIES_LOST,
  FORGED_FILE,
  ITEMS,
  KEPT,
  NEW_KEY,
  REFUSED_KEY,
  SILENCE,
  TANIA,
} from '../background-work/fixtures.ts';
import { NoticesScreen } from '../background-work/NoticesScreen.tsx';
import { noticeTitle } from '../background-work/notice-view.ts';
import { COMMITMENT_TEXTS } from '../founding/texts.ts';
import { answeringHandBack, ASSIGNMENT, handBackCore } from '../hand-back/fixtures.ts';
import { HoldingLocalApi } from '../import-card/fixtures.ts';
import { TEXTS as HAND_BACK } from '../hand-back/texts.ts';
import { HomeScreen } from './Home.tsx';

type Schemas = components['schemas'];

afterEach(() => {
  window.location.hash = '';
});

async function openHome(api: LocalApi, greeting: RegExp): Promise<void> {
  render(
    <SignInProvider api={api}>
      <LocalApiProvider api={api}>
        <HomeScreen now={NOW} />
      </LocalApiProvider>
    </SignInProvider>,
  );
  await screen.findByRole('heading', { level: 1, name: greeting });
}

const card = (name: string): HTMLElement => screen.getByRole('region', { name });
const button = (name: string | RegExp): HTMLElement => screen.getByRole('button', { name });
const calls = (api: FakeLocalApi, path: string): unknown[] =>
  api.calls.filter((call) => call.path === path).map((call) => call.input);
const notice = (kind: string, text: string) => ({
  assignment: null,
  field: null,
  kind,
  notice: text,
  raised_at: null,
  read: false,
  reason: null,
  text,
});

// Each notice that the window words, with the title that both screens give it. The text of each
// is the one that the core writes for its kind, JSON or a number.
const WORDED_NOTICES: readonly (readonly [string, Schemas['Notice'], string])[] = [
  ['a computer added', ADDED, 'Computadora nueva'],
  ['a new key', NEW_KEY, 'Llave nueva'],
  ['a rejected file', FORGED_FILE, 'Archivo rechazado'],
  ['a refused registration', REFUSED_KEY, 'Registro de llave rechazado'],
  ['items left in the cloud', ITEMS, 'Quedan pocos elementos en la nube'],
  ['lost copies', COPIES_LOST, 'Se perdió un lugar de respaldo'],
  ['silent coordinators', SILENCE, 'Ninguna computadora de coordinación sincronizó en tres días'],
  ['an access removed', ACCESS, 'PACHA quitó un acceso que no debería existir'],
  [
    'a role that ended',
    aKindNotice('451', 'FolderAccess', { role: 'annotator' }),
    'Tu rol de anotador terminó',
  ],
  ['members who wait for a role', AWAITING_ROLE, 'Alguien sin invitación espera un rol'],
  ['kept acts', KEPT, 'Actos guardados que no cuentan'],
];

// A brace or an identifier would show that a screen printed the core's text instead of words.
const RAW_TEXT = /[{}]|[0-9a-f]{8}-[0-9a-f]{4}-/u;

describe('the notices of the home and of «Avisos» (UC-10 E10, UC-44 E2)', () => {
  function listing(...notices: Schemas['Notice'][]): FakeLocalApi {
    return homeCore(NORA, COORDINATOR_WORK).answer('/desktop_shell/list_notices', {
      outcome: CallOutcome.Done,
      answer: notices,
    });
  }

  it.each(WORDED_NOTICES)('word %s in the same way', async (_name, notice, title) => {
    const api = listing(notice);

    await openHome(api, /^Hola, Nora$/u);

    const home = card('Avisos · 1 sin leer');
    expect(await within(home).findByText(title)).toBeVisible();
    expect(home.textContent).not.toMatch(RAW_TEXT);
    cleanup();

    render(
      <LocalApiProvider api={api}>
        <SignInProvider api={api}>
          <CurrentPersonProvider person={personId(NORA.person)}>
            <NoticesScreen now={NOW} />
          </CurrentPersonProvider>
        </SignInProvider>
      </LocalApiProvider>,
    );

    expect(await screen.findByText(title)).toBeVisible();
    expect(document.body.textContent).not.toMatch(RAW_TEXT);
  });

  it('asks the names that the shown notices need, once each, for a coordinator alone', async () => {
    // The home shows the first two notices, both about Tania, so the third, about Bruno, asks
    // for no name.
    const alsoTania = aKindNotice('453', 'MemberAwaitingRole', { members: [TANIA] });
    const api = listing(AWAITING_ROLE, alsoTania, NEW_KEY);

    await openHome(api, /^Hola, Nora$/u);

    await waitFor(() => {
      expect(calls(api, '/synchronisation/get_person')).toEqual([
        { coordinator: NORA.person, person: TANIA },
      ]);
    });
  });

  it('asks no name for a person who is no coordinator', async () => {
    const api = homeCore(EXPERT, EXPERT_WORK).answer('/desktop_shell/list_notices', {
      outcome: CallOutcome.Done,
      answer: [AWAITING_ROLE],
    });

    await openHome(api, /^Buenos días, Celia$/u);

    await screen.findByText('Alguien sin invitación espera un rol');
    expect(calls(api, '/synchronisation/get_person')).toEqual([]);
  });

  it('keeps the core’s text for a kind without words', async () => {
    const api = listing(aKindNotice('452', 'Completed', 'Las fotos de tu lote llegaron'));

    await openHome(api, /^Hola, Nora$/u);

    expect(await screen.findByText('Las fotos de tu lote llegaron')).toBeVisible();
  });
});

describe('the coordinator’s home (UC-51 main)', () => {
  it('shows the next thing of each role, the stages, the steps left and the pending items', async () => {
    const api = homeCore(NORA, COORDINATOR_WORK);

    await openHome(api, /^Hola, Nora$/u);

    // Nobody here holds a batch to annotate, so the home asks for no assignment.
    expect(calls(api, '/annotation/get_open_assignment')).toEqual([]);

    const next = within(card('Lo siguiente, por rol'));
    expect(next.getByText('Coordinador')).toBeVisible();
    expect(
      next.getByText('Asignación sin respuesta desde hace 19 días: es lo que más esperó.'),
    ).toBeVisible();
    expect(next.getByText('Dudas que esperan tu revisión: 62.')).toBeVisible();
    const stages = within(screen.getByRole('list', { name: 'Trabajo por etapa' }));
    expect(stages.getByText('1.284')).toBeVisible();
    // The core names a stage by its identifier, and the window writes it in Spanish.
    for (const name of ['Lotes abiertos', 'Dudas en revisión', 'Campos Final']) {
      expect(stages.getByText(name)).toBeVisible();
    }
    expect(within(card('Prepara tu organización')).getByText('Faltan 2 pasos')).toBeVisible();
    const pending = within(card('Pendientes'));
    expect(pending.getByText('Pasaste los 80.')).toBeVisible();
    // Frame 52:2415 draws one row for the idle assignments, which names one of them.
    const idle = pending.getByRole('button', { name: /Asignaciones sin respuesta/u });
    expect(idle).toHaveTextContent(
      '2Asignaciones sin respuestaEntre ellas, Mario, EST26-0601-b2d4 · hace 19 días.',
    );
    expect(pending.queryByText(/Sara/u)).not.toBeInTheDocument();
    // The core sends the reminder with the count 1, and the home counts the days to the expiry.
    expect(pending.getByRole('button', { name: /secreto del cliente/u })).toHaveTextContent(
      '60Días para que venza el secreto del clienteVence el 4 de diciembre de 2026.',
    );
    // The card of «Lo siguiente» already names the doubts of the review batch.
    expect(pending.queryByText('Dudas que esperan tu revisión')).not.toBeInTheDocument();
    expect(pending.getByText('Miembro que espera un rol')).toBeVisible();
    expect(pending.getByText(/marcado «sin probar»/u)).toBeVisible();
    // The stages, the steps and the yearly line have their own places.
    expect(pending.queryByText('Trabajo por etapa')).not.toBeInTheDocument();
    expect(
      pending.queryByText('La pregunta del año sobre las notas y los audios'),
    ).not.toBeInTheDocument();
    expect(pending.queryByText('Conectar Epicollect.')).not.toBeInTheDocument();
  });

  it('adds the counts of the steps left and draws no stage without its name', async () => {
    const work = pendingWork([
      {
        role: 'coordinator',
        next_thing: nextThing('FoundingStepsLeft', 'ConnectEpicollect'),
        items: [
          item('FoundingStepsLeft', { subject: 'InvitePeople', count: 2 }),
          item('FoundingStepsLeft', { subject: 'ConnectEpicollect' }),
          item('WorkByStage', { count: 4 }),
        ],
      },
    ]);

    await openHome(homeCore(NORA, work), /^Hola, Nora$/u);

    const steps = within(card('Prepara tu organización'));
    expect(steps.getByText('Faltan 3 pasos')).toBeVisible();
    // The core names a step by its key, and both cards write its name in Spanish.
    expect(steps.getByText('Invitar personas')).toBeVisible();
    expect(steps.getByText('Conectar Epicollect')).toBeVisible();
    const next = within(card('Lo siguiente, por rol'));
    expect(next.getByText('Conectar Epicollect')).toBeVisible();
    expect(next.getByText('Paso que falta para preparar la organización.')).toBeVisible();
    expect(screen.queryByRole('list', { name: 'Trabajo por etapa' })).not.toBeInTheDocument();
  });

  it('draws the week and the activity that the core sends a coordinator (UC-51 main.2)', async () => {
    const work = pendingWork([], {
      week_figures: [{ measure: 'AnswersGiven', count: 1 }],
      recent_activity: [{ at: NOW.toISOString(), what: 'Ana respondió', subject: 'EST03' }],
    });

    await openHome(homeCore(NORA, work), /^Hola, Nora$/u);

    expect(within(card('Esta semana')).getByText('respondida')).toBeVisible();
    expect(within(card('Actividad')).getByText('Ana respondió EST03')).toBeVisible();
  });

  it('lists the end of the access for a coordinator who is also a specialist', async () => {
    const work = pendingWork([
      {
        role: 'specialist',
        next_thing: null,
        items: [item('AccessEnding', { time_limit: new Date(2026, 11, 31, 12).toISOString() })],
      },
    ]);

    await openHome(homeCore({ ...NORA, roles: ['coordinator', 'specialist'] }, work), /Nora$/u);

    expect(within(card('Pendientes')).getByText('Tu acceso termina')).toBeVisible();
  });

  it('opens a pending item in the screen of its use case, and only one that has a screen (V1)', async () => {
    const user = userEvent.setup();
    await openHome(homeCore(NORA, COORDINATOR_WORK), /^Hola, Nora$/u);

    const pending = within(card('Pendientes'));
    expect(pending.queryByRole('button', { name: /Respuestas tardías/u })).not.toBeInTheDocument();
    await user.click(pending.getByRole('button', { name: /secreto del cliente/u }));

    expect(window.location.hash).toBe('#/reemplazar-cliente');
  });

  it.each([
    [/^Abrir: Mario, EST26/u, '#/lotes'],
    [/^Abrir: Lote de revisión/u, '#/revisar'],
    ['Importar una tarjeta', '#/tarjetas'],
    ['Partir en lotes', '#/lotes'],
  ])('leads «%s» to %s', async (name, hash) => {
    const user = userEvent.setup();
    await openHome(homeCore(NORA, COORDINATOR_WORK), /^Hola, Nora$/u);

    await user.click(button(name));

    expect(window.location.hash).toBe(hash);
  });
});

describe('the other homes (UC-51 main)', () => {
  it('tells an annotator the batch they hold, the time it takes and what else waits', async () => {
    const api = homeCore(MARIO, ANNOTATOR_WORK);

    await openHome(api, /^Buenos días, Mario$/u);

    expect(
      screen.getByText(
        'Te quedan 57 en tu lote EST25-1002-c4d2: unos 5 minutos, según tu mediana.',
      ),
    ).toBeVisible();
    const batch = within(card('Tu lote'));
    expect(batch.getByRole('heading', { name: 'Lote EST25-1002-c4d2' })).toBeVisible();
    expect(
      batch.getByText('Quedan 57 secuencias · unos 5 minutos, según tu mediana'),
    ).toBeVisible();
    expect(within(card('Respuestas de esta semana')).getByText('96')).toBeVisible();
    expect(
      within(card('Respuestas a tus dudas')).getByText('EST03_R1-0412 · hace 2 días.'),
    ).toBeVisible();
    expect(
      within(card('Respuestas a tus dudas')).getByText('Los expertos contestaron'),
    ).toBeVisible();
    // Frame 48:1489 draws one button under the answers, and none beside each.
    expect(within(card('Respuestas a tus dudas')).getAllByRole('button')).toHaveLength(1);
    // The main scenario: the species of the sequence he doubted became Final.
    expect(
      within(card('Actividad')).getByText('Se volvió Final la especie de EST03_R1-0412'),
    ).toBeVisible();
    expect(within(card('Avisos')).getByText('2 sin leer, primero los sin leer')).toBeVisible();
    expect(card('Lo que PACHA está haciendo')).toBeVisible();
    // The answers and the batch have their own places, so no other item is left to list.
    expect(screen.queryByRole('region', { name: 'Pendientes' })).not.toBeInTheDocument();
    // The annotator holds a batch, so the home does not ask what they may start.
    expect(calls(api, '/annotation/get_what_to_start')).toEqual([]);
    expect(calls(api, '/desktop_shell/get_pending_work')).toEqual([{ member: MARIO.person }]);
    expect(calls(api, '/synchronisation/get_last_synchronisation')).toEqual([
      { member: MARIO.person },
    ]);
  });

  it.each([0, 1])('opens the held batch from «Seguir anotando» number %i (V1)', async (which) => {
    const user = userEvent.setup();
    await openHome(homeCore(MARIO, ANNOTATOR_WORK), /^Buenos días, Mario$/u);

    const goOn = screen.getAllByRole('button', { name: 'Seguir anotando' });
    expect(goOn).toHaveLength(2);
    await user.click(goOn[which] ?? document.body);

    expect(window.location.hash).toBe('#/seguir');
  });

  it('names a next thing that is no batch, and offers to take one (UC-51 main.2)', async () => {
    const user = userEvent.setup();
    const work = pendingWork([
      {
        role: 'annotator',
        next_thing: nextThing('AnswerToDoubt', 'EST03_R1-0412'),
        items: [
          item('AnswerToDoubt', { subject: 'EST03_R1-0412' }),
          item('ConversationNamingHer', { subject: 'Sobre un zorro' }),
        ],
      },
    ]);
    await openHome(homeCore(MARIO, work), /^Buenos días, Mario$/u);

    expect(
      screen.getByText('Lo siguiente, en «Respuesta a tus dudas»: EST03_R1-0412.'),
    ).toBeVisible();
    expect(screen.queryByRole('region', { name: 'Tu lote' })).not.toBeInTheDocument();
    const pending = within(card('Pendientes'));
    expect(pending.getByText('Mensaje que te nombra')).toBeVisible();
    expect(pending.queryByText('Respuesta a tus dudas')).not.toBeInTheDocument();
    await user.click(button('Tomar un lote'));
    expect(window.location.hash).toBe('#/anotar');
  });

  it('writes one sequence and one minute in the singular', async () => {
    const work = pendingWork([
      {
        role: 'annotator',
        next_thing: {
          ...nextThing('BatchSequencesLeft', 'EST25-1002-c4d2', 1),
          estimated_time: 'PT20S',
        },
        items: [item('BatchSequencesLeft', { subject: 'EST25-1002-c4d2' })],
      },
    ]);

    await openHome(homeCore(MARIO, work), /^Buenos días, Mario$/u);

    expect(
      screen.getByText(/Te queda 1 en tu lote EST25-1002-c4d2: cerca de 1 minuto/u),
    ).toBeVisible();
    expect(within(card('Tu lote')).getByText(/^Queda 1 secuencia ·/u)).toBeVisible();
  });

  it('names the held batch alone when the core sends no count of what is left', async () => {
    const work = pendingWork([
      {
        role: 'annotator',
        next_thing: { ...nextThing('BatchSequencesLeft', 'EST25-1002-c4d2'), remaining: null },
        items: [],
      },
    ]);

    await openHome(homeCore(MARIO, work), /^Buenos días, Mario$/u);

    expect(screen.getByText('Lo siguiente: el lote EST25-1002-c4d2.')).toBeVisible();
  });

  it('shows an expert the next review first, their items, their week and the monthly reminder', async () => {
    await openHome(homeCore(EXPERT, EXPERT_WORK), /^Buenos días, Celia$/u);

    expect(screen.getByRole('heading', { name: '62 dudas esperan tu revisión' })).toBeVisible();
    expect(
      screen.getByText('Lote de revisión EST25-0930-9d1c · unos 45 minutos, según tu mediana'),
    ).toBeVisible();
    expect(
      screen.getByRole('button', { name: 'Decidir: Modelo esperando tu aceptación' }),
    ).toBeVisible();
    expect(screen.getByText(/Recordatorio del mes: Detector público v4.*3 meses/u)).toBeVisible();
    expect(within(card('Actividad')).getByText('hace 12 min')).toBeVisible();
    expect(within(card('Esta semana')).getByText('48')).toBeVisible();
  });

  it('tells a specialist the review batch with a limit first, and the end of the access', async () => {
    await openHome(homeCore(SPECIALIST, SPECIALIST_WORK), /^Buenos días, Elisa$/u);

    expect(screen.getByRole('heading', { name: 'Lote de revisión EST25-1010-rev2' })).toBeVisible();
    expect(
      screen.getByText(
        'Lote de revisión EST25-1010-rev2 · vence el 14 de octubre de 2026 · hace 1 día.',
      ),
    ).toBeVisible();
    // The count is of the doubts left in one batch, and the words say so.
    const today = within(card('Para ti hoy'));
    expect(today.getByText('Dudas de un lote a tu nombre')).toBeVisible();
    expect(today.getByText('12')).toBeVisible();
    expect(
      screen.getByText('Dudas de un lote a tu nombre', { selector: '.home-hero p' }),
    ).toBeVisible();
    expect(today.getByText('EST03_R1-0377 · hoy.')).toBeVisible();
    expect(
      screen.getByRole('heading', {
        name: 'Especialista invitado hasta el 31 de diciembre de 2026',
      }),
    ).toBeVisible();
  });

  it('gives each of two reviewing roles its card and count, with one amber button', async () => {
    const user = userEvent.setup();
    // The core sends a person's escalations and conversations under both reviewing roles.
    const underBoth = [
      item('EscalatedSequence', { subject: 'EST03_R1-0377' }),
      item('EscalatedSequence', { subject: 'EST03_R1-0381' }),
      item('ConversationNamingHer', { subject: 'EST03_R1-0409' }),
    ];
    const work = pendingWork([
      {
        role: 'expert',
        next_thing: nextThing('ReviewBatchDoubts', 'EST25', 5),
        items: [item('ReviewBatchDoubts', { subject: 'EST25', count: 5 }), ...underBoth],
      },
      {
        role: 'specialist',
        next_thing: nextThing('EscalatedSequence', 'EST03_R1-0377'),
        items: underBoth,
      },
    ]);
    await openHome(
      homeCore({ ...EXPERT, roles: ['specialist', 'expert'] }, work),
      /^Buenos días, Celia$/u,
    );

    expect(screen.getByRole('heading', { name: '5 dudas esperan tu revisión' })).toBeVisible();
    expect(screen.getByRole('heading', { name: '2 secuencias escaladas a ti' })).toBeVisible();
    expect(screen.getByText(/como experto\.$/u)).toBeVisible();
    const expert = within(card('Lo siguiente: Experto'));
    const specialist = within(card('Lo siguiente: Especialista'));
    expect(expert.getByRole('button')).toHaveClass('button--primary');
    expect(specialist.getByRole('button')).not.toHaveClass('button--primary');
    await user.click(specialist.getByRole('button', { name: 'Abrir la primera' }));
    expect(window.location.hash).toBe('#/revisar');
  });

  it('shows a practitioner their run and what waits for a retry', async () => {
    const user = userEvent.setup();
    await openHome(homeCore(PRACTITIONER, PRACTITIONER_WORK), /^Buenos días, Teo$/u);

    await user.click(button('Seguir la ejecución'));

    expect(window.location.hash).toBe('#/modelos');
    expect(button('Reintentar: Ejecución o evaluación interrumpida')).toBeVisible();
  });
});

describe('an item of «Para ti hoy» and a next thing (UC-51 V1)', () => {
  it.each([
    [MARIO, ANNOTATOR_WORK, /Mario$/u, 'Ver la conversación', '#/conversaciones'],
    [SPECIALIST, SPECIALIST_WORK, /Elisa$/u, 'Revisar: Escalada a ti', '#/revisar'],
    [EXPERT, EXPERT_WORK, /Celia$/u, 'Leer: Mensajes que te nombran', '#/conversaciones'],
    [
      PRACTITIONER,
      PRACTITIONER_WORK,
      /Teo$/u,
      'Reintentar: Ejecución o evaluación interrumpida',
      '#/modelos',
    ],
  ])('leads the button of an item to its screen «%#»', async (who, work, greeting, name, hash) => {
    const user = userEvent.setup();
    await openHome(homeCore(who, work), greeting);

    await user.click(button(name));

    expect(window.location.hash).toBe(hash);
  });

  it.each([
    [
      EXPERT,
      'expert' as const,
      'SequencesToPrioritise' as const,
      /Celia$/u,
      'Lo siguiente: Experto',
      'Para ti hoy',
    ],
    [
      NORA,
      'coordinator' as const,
      'LateActsGroup' as const,
      /Nora$/u,
      'Lo siguiente, por rol',
      'Pendientes',
    ],
  ])(
    'gives a next thing and an item without a screen no button, for the home «%#»',
    async (who, role, kind, greeting, next, list) => {
      const work = pendingWork([
        {
          role,
          next_thing: nextThing(kind, 'un zorro'),
          items: [item(kind, { subject: 'un zorro' })],
        },
      ]);

      await openHome(homeCore(who, work), greeting);

      expect(within(card(next)).queryByRole('button')).not.toBeInTheDocument();
      expect(within(card(list)).queryByRole('button')).not.toBeInTheDocument();
    },
  );
});

describe('the last day of a specialist’s access (D-371)', () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.resetModules();
  });

  it('is the day in UTC on a computer east of it, where its last instant is the next day', async () => {
    // The home takes the zone when it loads, so the test loads it again after the change.
    vi.stubEnv('TZ', 'Pacific/Auckland');
    vi.resetModules();
    const [home, signIn, localApi] = await Promise.all([
      import('./Home.tsx'),
      import('../../api/sign-in.tsx'),
      import('../../api/LocalApiContext.tsx'),
    ]);
    const api = homeCore(
      SPECIALIST,
      pendingWork([
        {
          role: 'specialist',
          next_thing: null,
          items: [item('AccessEnding', { time_limit: '2026-12-31T23:59:59.999999Z' })],
        },
      ]),
    );

    render(
      <signIn.SignInProvider api={api}>
        <localApi.LocalApiProvider api={api}>
          <home.HomeScreen now={NOW} />
        </localApi.LocalApiProvider>
      </signIn.SignInProvider>,
    );

    expect(
      await screen.findByRole('heading', {
        name: 'Especialista invitado hasta el 31 de diciembre de 2026',
      }),
    ).toBeVisible();
  });
});

describe('what each card leaves out', () => {
  it('names the doubts and the run only on the dark card, and the sequence in both', async () => {
    await openHome(homeCore(EXPERT, EXPERT_WORK), /^Buenos días, Celia$/u);
    const today = within(card('Para ti hoy'));

    expect(today.queryByText('Dudas que esperan tu revisión')).not.toBeInTheDocument();
    expect(today.getByText('Mensajes que te nombran')).toBeVisible();
    expect(today.queryByText(/sin probar/u)).not.toBeInTheDocument();
  });

  it('keeps the escalated sequence in the list and the access date out of it', async () => {
    await openHome(homeCore(SPECIALIST, SPECIALIST_WORK), /^Buenos días, Elisa$/u);
    const today = within(card('Para ti hoy'));

    expect(today.getByText('Escalada a ti')).toBeVisible();
    expect(today.queryByText('Tu acceso termina')).not.toBeInTheDocument();
  });

  it('lists the doubts while no dark card names them', async () => {
    const work = pendingWork([
      { role: 'expert', next_thing: null, items: [item('ReviewBatchDoubts', { count: 4 })] },
    ]);

    await openHome(homeCore(EXPERT, work), /^Buenos días, Celia$/u);

    expect(within(card('Para ti hoy')).getByText('Dudas que esperan tu revisión')).toBeVisible();
  });

  it.each([
    [MARIO, /^Buenos días, Mario$/u, 'Seguir anotando', '#/seguir'],
    [PRACTITIONER, /^Buenos días, Teo$/u, 'Ver los modelos', '#/modelos'],
    [
      { ...PRACTITIONER, roles: ['ML practitioner' as const, 'expert' as const] },
      /Teo$/u,
      'Revisar',
      '#/revisar',
    ],
  ])('leads «%#» to its screen while no work shows', async (who, greeting, name, hash) => {
    const user = userEvent.setup();
    await openHome(homeCore(who), greeting);

    await user.click(button(name));

    expect(window.location.hash).toBe(hash);
  });

  it('says that nothing is left once the card names the only item', async () => {
    const work = pendingWork([
      {
        role: 'expert',
        next_thing: nextThing('ReviewBatchDoubts', 'Lote EST25', 2),
        items: [item('ReviewBatchDoubts', { subject: 'Lote EST25', count: 2 })],
      },
    ]);

    await openHome(homeCore(EXPERT, work), /^Buenos días, Celia$/u);

    expect(within(card('Para ti hoy')).getByText('No tienes pendientes.')).toBeVisible();
  });

  it('keeps the run of a practitioner on the dark card', async () => {
    await openHome(homeCore(PRACTITIONER, PRACTITIONER_WORK), /^Buenos días, Teo$/u);

    expect(within(card('Para ti hoy')).queryByText('Ejecución en curso')).not.toBeInTheDocument();
  });

  it('draws no week and no activity while the core counts none, and two notices at most', async () => {
    const api = homeCore(SPECIALIST, SPECIALIST_WORK);
    api.answer('/desktop_shell/list_notices', {
      outcome: CallOutcome.Done,
      answer: ['uno', 'dos', 'tres'].map((text) => ({
        assignment: null,
        field: null,
        kind: 'Completed',
        notice: text,
        raised_at: null,
        read: false,
        reason: null,
        text,
      })),
    });

    await openHome(api, /^Buenos días, Elisa$/u);

    expect(screen.queryByRole('region', { name: 'Esta semana' })).not.toBeInTheDocument();
    expect(screen.queryByRole('region', { name: 'Actividad' })).not.toBeInTheDocument();
    const notices = within(card('Avisos · 3 sin leer'));
    expect(notices.getByText('dos')).toBeVisible();
    expect(notices.queryByText('tres')).not.toBeInTheDocument();
  });

  it('words a finding of the cloud store, and hides the card from an expert with none unread', async () => {
    const finding = notice(
      'MediumMissingOrAltered',
      '{"problem":"Altered","folder":"SharedFolder","name":"3f2a","file":"IMG_0003.JPG"}',
    );
    const api = homeCore(NORA, COORDINATOR_WORK).answer('/desktop_shell/list_notices', {
      outcome: CallOutcome.Done,
      answer: [finding] as never,
    });

    await openHome(api, /^Hola, Nora$/u);

    expect(screen.getByText(noticeTitle(finding as never))).toBeVisible();
    expect(screen.queryByText(finding.text)).not.toBeInTheDocument();
    api.answer('/desktop_shell/list_notices', { outcome: CallOutcome.Done, answer: [] });
    api.answer('/synchronisation/get_signed_in_person', done(EXPERT));
    api.answer('/desktop_shell/get_pending_work', {
      outcome: CallOutcome.Done,
      answer: EXPERT_WORK,
    });
    cleanup();
    await openHome(api, /^Buenos días, Celia$/u);
    expect(screen.queryByRole('region', { name: 'Avisos' })).not.toBeInTheDocument();
  });

  it('says that the notices cannot be read', async () => {
    const api = homeCore(NORA, COORDINATOR_WORK).answer('/desktop_shell/list_notices', {
      outcome: CallOutcome.CoreUnavailable,
    });

    await openHome(api, /^Hola, Nora$/u);

    expect(screen.getByText('PACHA todavía no puede mostrar tus avisos.')).toBeVisible();
    expect(screen.queryByText('Sin avisos nuevos.')).not.toBeInTheDocument();
  });

  it('shows the annotator only the tasks that run, and reads the work again when one ends', async () => {
    const api = homeCore(MARIO, ANNOTATOR_WORK).answer('/desktop_shell/list_background_tasks', {
      outcome: CallOutcome.Done,
      answer: [
        aTask('t1', { kind: 'Import', state: 'Running', units_done: 1, units_total: 4 }),
        aTask('t2', { kind: 'Upload', state: 'Finished' }),
      ],
    });
    await openHome(api, /^Buenos días, Mario$/u);
    const working = within(card('Lo que PACHA está haciendo'));

    expect(await working.findByRole('progressbar', { name: 'Importando' })).toHaveAttribute(
      'aria-valuenow',
      '25',
    );
    expect(working.queryByText('Subiendo fotos')).not.toBeInTheDocument();
    expect(working.queryByText('Nada en curso.')).not.toBeInTheDocument();
    await userEvent.setup().click(working.getByRole('button', { name: 'Ver todo' }));
    expect(await screen.findByRole('dialog')).toBeVisible();
    act(() => {
      api.announce(ShellList.BackgroundTasks);
    });
    await waitFor(() => {
      expect(calls(api, '/desktop_shell/get_pending_work')).toHaveLength(2);
    });
  });
});

describe('a person with nothing or no role', () => {
  it.each([
    [null, 'Puedes tomar un lote: hay 3 en oferta.'],
    ['b1', 'Puedes tomar un lote: hay 3 en oferta, y «Anotar» marca el que PACHA te recomienda.'],
  ])(
    'names what an annotator may start, with the recommendation %s (V4)',
    async (recommended, words) => {
      const user = userEvent.setup();
      const api = homeCore(
        MARIO,
        pendingWork([{ role: 'annotator', next_thing: null, items: [] }]),
      );
      api.answer('/annotation/get_what_to_start', {
        outcome: CallOutcome.Done,
        answer: { batches_on_offer: 3, recommended },
      });

      await openHome(api, /^Buenos días, Mario$/u);

      expect(await screen.findByText(words)).toBeVisible();
      expect(screen.getByRole('heading', { name: 'No te espera nada' })).toBeVisible();
      expect(screen.getByText('No tienes trabajo pendiente.')).toBeVisible();
      expect(calls(api, '/annotation/get_what_to_start')).toEqual([{ member: MARIO.person }]);
      // The header and the card both lead to the batches on offer.
      const takes = screen.getAllByRole('button', { name: 'Tomar un lote' });
      expect(takes).toHaveLength(2);
      for (const take of takes) {
        window.location.hash = '';
        await user.click(take);
        expect(window.location.hash).toBe('#/anotar');
      }
    },
  );

  it('leads an expert with nothing pending to the review batches on offer (V4)', async () => {
    const user = userEvent.setup();
    const api = homeCore(EXPERT, pendingWork([{ role: 'expert', next_thing: null, items: [] }]));
    api.answer('/annotation/get_what_to_start', {
      outcome: CallOutcome.Done,
      answer: { batches_on_offer: 1, recommended: null },
    });
    await openHome(api, /^Buenos días, Celia$/u);

    expect(await screen.findByText('Puedes tomar un lote: hay 1 en oferta.')).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Tomar un lote' })).not.toBeInTheDocument();
    await user.click(button('Revisar'));

    expect(window.location.hash).toBe('#/revisar');
  });

  it('says that no batch is on offer, and shows the coordinator no next thing (V4)', async () => {
    const api = homeCore(
      { ...NORA, roles: ['coordinator', 'annotator'] },
      pendingWork([
        { role: 'coordinator', next_thing: null, items: [item('WorkByStage', { subject: 'x' })] },
      ]),
    ).answer('/annotation/get_what_to_start', {
      outcome: CallOutcome.Done,
      answer: { batches_on_offer: 0, recommended: null },
    });

    await openHome(api, /^Hola, Nora$/u);

    expect(await screen.findByText('Ahora no hay lotes en oferta.')).toBeVisible();
    expect(screen.queryByRole('region', { name: 'Lo siguiente, por rol' })).not.toBeInTheDocument();
  });

  it('asks no batch on offer for a person who takes none (V4)', async () => {
    const api = homeCore(
      SPECIALIST,
      pendingWork([{ role: 'specialist', next_thing: null, items: [] }]),
    );

    await openHome(api, /^Buenos días, Elisa$/u);

    expect(screen.getByRole('heading', { name: 'No te espera nada' })).toBeVisible();
    expect(screen.queryByRole('region', { name: 'Para ti hoy' })).not.toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: /Tomar un lote|Revisar/u }),
    ).not.toBeInTheDocument();
    expect(calls(api, '/annotation/get_what_to_start')).toEqual([]);
  });

  it('tells a member without a role to wait, and reads none of the work (V5)', async () => {
    const api = homeCore(WAITING, COORDINATOR_WORK);

    await openHome(api, /^Buenos días, Darío$/u);

    expect(
      screen.getByRole('heading', { name: 'Eres un miembro que espera un rol' }),
    ).toBeVisible();
    expect(screen.getByText('Grupo Bosque Nublado')).toBeVisible();
    expect(api.calls.map((call) => call.path)).toEqual(['/synchronisation/get_signed_in_person']);
  });

  it('offers the work of a role that arrives while the home is open (V5; UC-36 Update)', async () => {
    const api = homeCore(
      WAITING,
      pendingWork([{ role: 'annotator', next_thing: null, items: [] }]),
    ).answer('/annotation/get_what_to_start', {
      outcome: CallOutcome.Done,
      answer: { batches_on_offer: 3, recommended: null },
    });
    await openHome(api, /^Buenos días, Darío$/u);

    api.answer(SIGNED_IN_PATH, done({ ...WAITING, roles: ['annotator'] }));
    act(() => {
      api.announce(ShellList.BackgroundTasks);
    });

    expect(await screen.findAllByRole('button', { name: 'Tomar un lote' })).not.toHaveLength(0);
    expect(
      screen.queryByRole('heading', { name: 'Eres un miembro que espera un rol' }),
    ).not.toBeInTheDocument();
  });
});

describe('the notices (UC-51 V2)', () => {
  it('places the unread notices, reads them again on news and leads to their screen', async () => {
    const user = userEvent.setup();
    const api = homeCore(NORA, COORDINATOR_WORK);
    await openHome(api, /^Hola, Nora$/u);

    const notices = within(card('Avisos · 2 sin leer'));
    expect(notices.getByText('Las fotos de tu lote están en tu computadora')).toBeVisible();
    expect(calls(api, '/desktop_shell/list_notices')).toEqual([
      { member: NORA.person, filter: 'Unread' },
    ]);
    api.answer('/desktop_shell/list_notices', { outcome: CallOutcome.Done, answer: [] });
    act(() => {
      api.announce(ShellList.Notices);
    });
    expect(await screen.findByText('Sin avisos nuevos.')).toBeVisible();
    await user.click(button('Ver todos los avisos'));
    expect(window.location.hash).toBe('#/avisos');
  });
});

describe('the notices of an annotator', () => {
  it('counts no unread notice under the title while none is unread', async () => {
    const api = homeCore(MARIO, ANNOTATOR_WORK).answer('/desktop_shell/list_notices', {
      outcome: CallOutcome.Done,
      answer: [],
    });

    await openHome(api, /^Buenos días, Mario$/u);

    const notices = within(card('Avisos'));
    expect(notices.getByText('Sin avisos nuevos.')).toBeVisible();
    expect(notices.queryByText(/sin leer/u)).not.toBeInTheDocument();
  });
});

describe('a computer offline or a core without the views', () => {
  it('warns that the counts may be out of date, with the last synchronisation (E1)', async () => {
    const api = homeCore(EXPERT, EXPERT_WORK).answer('/synchronisation/get_last_synchronisation', {
      outcome: CallOutcome.Done,
      answer: {
        figures_may_be_out_of_date: true,
        last_synchronised_at: new Date(2026, 9, 4, 18, 0).toISOString(),
      },
    });

    await openHome(api, /^Buenos días, Celia$/u);

    expect(
      await screen.findByText(/el 4 de octubre de 2026 a las 18:00; las cifras/u),
    ).toBeVisible();
    // The person keeps their work on view, as step 2 does.
    expect(screen.getByRole('heading', { name: '62 dudas esperan tu revisión' })).toBeVisible();
  });

  it('warns of nothing while the figures are up to date', async () => {
    await openHome(homeCore(EXPERT, EXPERT_WORK), /^Buenos días, Celia$/u);

    expect(screen.queryByText('Trabajas sin conexión.')).not.toBeInTheDocument();
  });

  it.each([
    [NORA, /^Hola, Nora$/u, 'Partir en lotes'],
    [MARIO, /^Buenos días, Mario$/u, 'Seguir anotando'],
    [EXPERT, /^Buenos días, Celia$/u, 'Revisar'],
    [PRACTITIONER, /^Buenos días, Teo$/u, 'Ver los modelos'],
  ])(
    'keeps a way to work and the notices while the core shows no pending work',
    async (who, greeting, start) => {
      await openHome(homeCore(who), greeting);

      expect(screen.getByText('PACHA todavía no puede mostrar lo que te espera.')).toBeVisible();
      // The window does not know whether anything waits, so no greeting denies it.
      expect(screen.queryByText('No tienes trabajo pendiente.')).not.toBeInTheDocument();
      expect(button(start)).toBeVisible();
      expect(screen.queryByText('No te espera nada')).not.toBeInTheDocument();
    },
  );
});

describe('the yearly line of the field register (UC-51 V6)', () => {
  const ANSWER = '/field_register/answer_register_notes_line';
  const PREVIEW = '/field_register/get_register_erasure_preview';

  function registerCore(): FakeLocalApi {
    return homeCore(NORA, COORDINATOR_WORK)
      .answer(ANSWER, { outcome: CallOutcome.Done, answer: undefined })
      .answer(PREVIEW, {
        outcome: CallOutcome.Done,
        answer: { visits: 120, typed_notes: 45, recordings: 14 },
      });
  }

  it('records «Sí» signed by the coordinator, says so and reads the work again', async () => {
    const user = userEvent.setup();
    const api = registerCore();
    await openHome(api, /^Hola, Nora$/u);
    api.answer('/desktop_shell/get_pending_work', {
      outcome: CallOutcome.Done,
      answer: pendingWork([{ role: 'coordinator', next_thing: null, items: [] }]),
    });

    await user.click(button('Sí'));

    const result = await screen.findByText(/las notas y los audios siguen/u);
    expect(result).toHaveFocus();
    expect(calls(api, ANSWER)).toEqual([{ coordinator: NORA.person, answer: 'StillNeeded' }]);
    await waitFor(() => {
      expect(screen.queryByRole('button', { name: 'Sí' })).not.toBeInTheDocument();
    });
    expect(calls(api, '/desktop_shell/get_pending_work')).toHaveLength(2);
    expect(result).toBeVisible();
  });

  it('shows what a «no» takes before anything goes, and «Cancelar» records nothing', async () => {
    const user = userEvent.setup();
    const api = registerCore();
    await openHome(api, /^Hola, Nora$/u);

    await user.click(button('No'));
    const dialog = within(await screen.findByRole('dialog'));
    expect(calls(api, PREVIEW)).toEqual([{ coordinator: NORA.person }]);
    expect(
      dialog.getByText(/marcados «borrado».*Respondes con tu firma: Nora .*\(coordinador\)\.$/u),
    ).toBeVisible();
    expect(dialog.getByText('45 notas escritas de las visitas')).toBeVisible();
    expect(dialog.getByText('14 audios grabados de las visitas')).toBeVisible();
    expect(dialog.getByText('De 120 visitas.')).toBeVisible();
    expect(dialog.getByText('Cada respaldo también los quita en su próxima copia.')).toBeVisible();
    await user.click(dialog.getByRole('button', { name: 'Cancelar' }));

    expect(calls(api, ANSWER)).toEqual([]);
    await waitFor(() => {
      expect(button('No')).toHaveFocus();
    });
  });

  it('erases on «Confirmar» and leaves the focus on what happened', async () => {
    const user = userEvent.setup();
    const api = registerCore();
    await openHome(api, /^Hola, Nora$/u);

    await user.click(button('No'));
    await user.click(await screen.findByRole('button', { name: 'Confirmar' }));

    const result = await screen.findByText(/^Las notas escritas y los 14 audios de las visitas/u);
    expect(
      screen.getByText(/salió del inicio de todas las coordinadoras.*el 5 de octubre de 2027\./u),
    ).toBeVisible();
    expect(calls(api, ANSWER)).toEqual([{ coordinator: NORA.person, answer: 'Erase' }]);
    await waitFor(() => {
      expect(result).toHaveFocus();
    });
  });

  it.each([
    ['CloudNeeded', /necesita la nube/u],
    ['CoreFault', /no pudo guardar tu respuesta/u],
  ])('keeps the question after a refusal %s', async (exception, message) => {
    const user = userEvent.setup();
    const api = registerCore().answer(ANSWER, {
      outcome: CallOutcome.Refused,
      refusal: { status: 503, body: { exception } as never },
    });
    await openHome(api, /^Hola, Nora$/u);

    await user.click(button('Sí'));

    expect(await screen.findByRole('alert')).toHaveTextContent(message);
    expect(button('Sí')).toBeVisible();
  });

  it('stays busy while the answer is on its way, and keeps the question once refused', async () => {
    const user = userEvent.setup();
    const api = registerCore();
    const answered = api.call.bind(api);
    let refuse = (): void => undefined;
    vi.spyOn(api, 'call').mockImplementation((path, input) =>
      path === ANSWER
        ? new Promise((resolve) => {
            refuse = () => {
              resolve({ outcome: CallOutcome.CoreUnavailable });
            };
          })
        : answered(path, input),
    );
    await openHome(api, /^Hola, Nora$/u);
    await user.click(button('No'));
    const confirm = await screen.findByRole('button', { name: 'Confirmar' });

    await user.click(confirm);
    expect(confirm).toHaveAttribute('aria-busy', 'true');
    act(() => {
      refuse();
    });

    expect(await screen.findByRole('alert')).toHaveTextContent(/no pudo guardar/u);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(button('No')).toBeVisible();
    expect(button('Sí')).not.toHaveAttribute('aria-busy');
    await user.click(button('Sí'));
    expect(button('Sí')).toHaveAttribute('aria-busy', 'true');
    expect(button('No')).toHaveAttribute('aria-busy', 'true');
  });

  it('clears an old failure once a new preview arrives', async () => {
    const user = userEvent.setup();
    const api = registerCore().answer(PREVIEW, { outcome: CallOutcome.CoreUnavailable });
    await openHome(api, /^Hola, Nora$/u);
    await user.click(button('No'));
    await screen.findByRole('alert');
    api.answer(PREVIEW, {
      outcome: CallOutcome.Done,
      answer: { visits: 1, typed_notes: 1, recordings: 1 },
    });

    await user.click(button('No'));

    expect(await screen.findByRole('dialog')).toBeVisible();
    expect(screen.queryByRole('alert', { hidden: true })).not.toBeInTheDocument();
  });

  it('opens no dialog when the preview cannot be computed', async () => {
    const user = userEvent.setup();
    const api = registerCore().answer(PREVIEW, { outcome: CallOutcome.CoreUnavailable });
    await openHome(api, /^Hola, Nora$/u);

    await user.click(button('No'));

    expect(await screen.findByRole('alert')).toHaveTextContent(/no pudo calcular/u);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('asks nothing when no yearly line is open', async () => {
    await openHome(
      homeCore(
        NORA,
        pendingWork([{ role: 'coordinator', next_thing: null, items: [item('IdleAssignment')] }]),
      ),
      /^Hola, Nora$/u,
    );

    expect(screen.queryByRole('button', { name: 'Sí' })).not.toBeInTheDocument();
  });
});

describe('«Devolver el lote» on the annotator’s home (UC-05 step 1; frame 48:1489)', () => {
  const OPEN_ASSIGNMENT = '/annotation/get_open_assignment';
  const answered = <A,>(answer: A) => ({ outcome: CallOutcome.Done, answer });
  const CODE = 'EST25-1002-c4d2';
  const holding = (): FakeLocalApi =>
    homeCore(MARIO, ANNOTATOR_WORK).answer(OPEN_ASSIGNMENT, heldAssignment(ASSIGNMENT));
  const workWithoutBatch = pendingWork([{ role: 'annotator', next_thing: null, items: [] }]);

  async function askToHandBack() {
    const core = holding();
    const hand = handBackCore();
    const user = userEvent.setup();
    await openHome(answeringHandBack(core, hand), /^Buenos días, Mario$/u);
    await user.click(await screen.findByRole('button', { name: 'Devolver el lote' }));
    const dialog = await screen.findByRole('dialog', { name: `Devolver ${CODE}` });
    return { core, hand, user, dialog };
  }

  it('opens the hand-back of the held assignment, and closes back onto the home (V3)', async () => {
    const { core, hand, user, dialog } = await askToHandBack();

    expect(calls(core, OPEN_ASSIGNMENT)).toEqual([{ holder: MARIO.person, kind: 'annotation' }]);
    expect(within(dialog).getByText(HAND_BACK.annotationOffer)).toBeVisible();
    await within(dialog).findByText('31 respuestas');
    expect(hand.calls[0]?.input).toEqual({ holder: MARIO.person, assignment: ASSIGNMENT });
    await user.click(within(dialog).getByRole('button', { name: 'Seguir con el lote' }));

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(window.location.hash).toBe('');
  });

  it('shows no button while the core names no open assignment', async () => {
    const api = homeCore(MARIO, ANNOTATOR_WORK).answer(OPEN_ASSIGNMENT, answered(null));

    await openHome(api, /^Buenos días, Mario$/u);

    await waitFor(() => {
      expect(calls(api, OPEN_ASSIGNMENT)).toHaveLength(1);
    });
    expect(screen.queryByRole('button', { name: /Devolver/u })).not.toBeInTheDocument();
  });

  it('keeps the result while the home reads again, then leads to the choice of a batch', async () => {
    const { core, user, dialog } = await askToHandBack();
    await user.click(await within(dialog).findByRole('radio', { name: 'No tengo tiempo' }));
    await user.click(within(dialog).getByRole('button', { name: 'Devolver el lote' }));
    const result = await screen.findByRole('dialog', { name: `Devolviste ${CODE}` });

    core.answer('/desktop_shell/get_pending_work', answered(workWithoutBatch));
    act(() => {
      core.announce(ShellList.BackgroundTasks);
    });
    await waitFor(() => {
      expect(screen.queryByRole('region', { name: 'Tu lote', hidden: true })).toBeNull();
    });

    await user.click(within(result).getByRole('button', { name: 'Elegir otro lote' }));
    expect(window.location.hash).toBe('#/anotar');
  });

  it('reads the assignment again when the count of its batch changes', async () => {
    const core = holding();
    await openHome(core, /^Buenos días, Mario$/u);
    await screen.findByRole('button', { name: 'Devolver el lote' });
    const fewer = heldAssignment(ASSIGNMENT);

    core.answer(
      '/desktop_shell/get_pending_work',
      answered(
        pendingWork([
          {
            role: 'annotator',
            next_thing: nextThing('BatchSequencesLeft', CODE, 40),
            items: [item('BatchSequencesLeft', { subject: CODE, count: 40 })],
          },
        ]),
      ),
    );
    core.answer(OPEN_ASSIGNMENT, { ...fewer, answer: { ...fewer.answer, sequences_left: 40 } });
    act(() => {
      core.announce(ShellList.BackgroundTasks);
    });

    await waitFor(() => {
      expect(calls(core, OPEN_ASSIGNMENT)).toHaveLength(2);
    });
    expect(within(card('Tu lote')).getByText(/^Quedan 40 secuencias/u)).toBeVisible();
  });

  it('hands back the batch that they hold now, after the home reads another one', async () => {
    const core = holding();
    const hand = handBackCore();
    const user = userEvent.setup();
    await openHome(answeringHandBack(core, hand), /^Buenos días, Mario$/u);
    await screen.findByRole('button', { name: 'Devolver el lote' });
    const nextCode = 'EST25-1008-9f0a';
    const next = 'e0000000-0000-4000-8000-000000000002';

    core.answer(
      '/desktop_shell/get_pending_work',
      answered(
        pendingWork([
          {
            role: 'annotator',
            // The same count as the former batch, so only the code tells them apart.
            next_thing: nextThing('BatchSequencesLeft', nextCode, 57),
            items: [item('BatchSequencesLeft', { subject: nextCode, count: 57 })],
          },
        ]),
      ),
    );
    core.answer(OPEN_ASSIGNMENT, heldAssignment(next, nextCode));
    const passOn = core.call.bind(core);
    let arrive = (): void => undefined;
    vi.spyOn(core, 'call').mockImplementation((path, input) => {
      const reply = passOn(path, input);
      return path === OPEN_ASSIGNMENT
        ? new Promise((resolve) => {
            arrive = () => {
              resolve(reply);
            };
          })
        : reply;
    });
    act(() => {
      core.announce(ShellList.BackgroundTasks);
    });
    await screen.findByRole('heading', { name: `Lote ${nextCode}` });
    await waitFor(() => {
      expect(calls(core, OPEN_ASSIGNMENT)).toHaveLength(2);
    });
    // Until the core names the new assignment, no button offers to hand back the former one.
    expect(screen.queryByRole('button', { name: 'Devolver el lote' })).not.toBeInTheDocument();
    act(() => {
      arrive();
    });
    await user.click(await screen.findByRole('button', { name: 'Devolver el lote' }));

    expect(await screen.findByRole('dialog', { name: `Devolver ${nextCode}` })).toBeVisible();
    await waitFor(() => {
      expect(hand.calls[0]?.input).toEqual({ holder: MARIO.person, assignment: next });
    });
  });
});

describe('a person who holds two batches (UC-07 main.3)', () => {
  const OPEN_ASSIGNMENT = '/annotation/get_open_assignment';
  const OLDEST = 'EST25-1002-c4d2';
  const NEWEST = 'EST25-1008-9f0a';
  // The core ranks the batch that waited longest first, and «Seguir anotando» opens the oldest
  // assignment, which here is the other one.
  const two = (role: 'annotator' | 'expert' | 'coordinator') =>
    pendingWork([
      {
        role: 'annotator',
        next_thing: {
          ...nextThing('BatchSequencesLeft', NEWEST, 30),
          estimated_time: 'PT9M',
        },
        items: [
          item('BatchSequencesLeft', { subject: OLDEST, count: 57, waited_days: 0 }),
          item('BatchSequencesLeft', { subject: NEWEST, count: 30, waited_days: 3 }),
        ],
      },
      ...(role === 'annotator' ? [] : [{ role, next_thing: null, items: [] }]),
    ]);
  const holdingTwo = (who: typeof MARIO, role: 'annotator' | 'expert' | 'coordinator') =>
    homeCore(who, two(role)).answer(OPEN_ASSIGNMENT, heldAssignment(ASSIGNMENT, OLDEST));

  it('draws the batch that its buttons open, and lists the other one without a button', async () => {
    const user = userEvent.setup();
    const hand = handBackCore();
    await openHome(
      answeringHandBack(holdingTwo(MARIO, 'annotator'), hand),
      /^Buenos días, Mario$/u,
    );

    const batch = within(card('Tu lote'));
    expect(await batch.findByRole('heading', { name: `Lote ${OLDEST}` })).toBeVisible();
    // The estimate of the other batch does not move to this one.
    expect(batch.getByText('Quedan 57 secuencias')).toBeVisible();
    expect(screen.getByText(`Te quedan 57 en tu lote ${OLDEST}.`)).toBeVisible();
    const pending = within(card('Pendientes'));
    expect(pending.getByText(`Lote ${NEWEST} · hace 3 días.`)).toBeVisible();
    expect(pending.queryByText(new RegExp(OLDEST, 'u'))).not.toBeInTheDocument();
    expect(pending.queryByRole('button')).not.toBeInTheDocument();
    await user.click(batch.getByRole('button', { name: 'Devolver el lote' }));
    expect(await screen.findByRole('dialog', { name: `Devolver ${OLDEST}` })).toBeVisible();
  });

  it.each([
    [
      'expert' as const,
      EXPERT,
      /Celia$/u,
      'Lo siguiente: Anotador',
      'Quedan 57 secuencias',
      'Para ti hoy',
    ],
    [
      'coordinator' as const,
      NORA,
      /Nora$/u,
      'Lo siguiente, por rol',
      'Secuencias que te quedan: 57.',
      'Pendientes',
    ],
  ])(
    'names the batch that opens on the card of a person who is also %s',
    async (role, who, greeting, next, left, list) => {
      await openHome(holdingTwo({ ...who, roles: ['annotator', role] }, role), greeting);

      const lead = within(card(next));
      expect(await lead.findByText(`Lote ${OLDEST}`)).toBeVisible();
      expect(lead.getByText(left)).toBeVisible();
      // Only the row of the batch that «Seguir anotando» opens has a control.
      const rows = within(card(list));
      const opens = rows.getByRole('button', { name: /Secuencias que te quedan/u });
      expect(opens.closest('li')).toHaveTextContent(OLDEST);
      expect(rows.getByText(`Lote ${NEWEST} · hace 3 días.`)).toBeVisible();
    },
  );
});

describe('the founding steps left on the home (UC-46 main.4, UC-51)', () => {
  const COMMITMENT = 'Escribir el compromiso de confidencialidad';
  const ALL_STEPS = [
    'WriteConfidentialityCommitment',
    'InvitePeople',
    'GiveSpeciesTable',
    'ImportCameraRegister',
    'ConnectEpicollect',
    'ImportCardArchive',
    'ReviewConsensusRule',
  ];

  // The core ranks the first step left as the next thing.
  function stepsWork(...steps: readonly string[]): Schemas['PendingWork'] {
    return pendingWork([
      {
        role: 'coordinator',
        next_thing: nextThing('FoundingStepsLeft', steps[0] ?? ''),
        items: steps.map((step) => item('FoundingStepsLeft', { subject: step })),
      },
    ]);
  }

  const stepCard = () => within(card('Prepara tu organización'));
  const nextCard = () => within(card('Lo siguiente, por rol'));

  async function saveCommitment(
    api: FakeLocalApi,
    user: ReturnType<typeof userEvent.setup>,
    after: Schemas['PendingWork'],
  ): Promise<void> {
    const dialog = within(screen.getByRole('dialog', { name: COMMITMENT_TEXTS.title }));
    api.answer('/desktop_shell/get_pending_work', { outcome: CallOutcome.Done, answer: after });
    await user.type(dialog.getByRole('textbox'), 'No compartimos las coordenadas.');
    await user.click(dialog.getByRole('button', { name: COMMITMENT_TEXTS.save }));
  }

  const committingCore = (work: Schemas['PendingWork']): FakeLocalApi =>
    homeCore(NORA, work).answer('/synchronisation/write_confidentiality_commitment', {
      outcome: CallOutcome.Done,
      answer: undefined,
    });

  it.each([
    ['Invitar personas', '#/personas'],
    ['Dar la tabla de especies', '#/especies'],
    ['Importar el registro de cámaras', '#/camaras'],
    ['Conectar Epicollect', '#/campanas'],
    ['Importar el archivo de tarjetas', '#/tarjetas'],
    ['Revisar la regla de consenso', '#/regla'],
  ])('opens «%s» at %s', async (step, hash) => {
    await openHome(homeCore(NORA, stepsWork(...ALL_STEPS)), /^Hola, Nora$/u);

    await userEvent.click(stepCard().getByRole('button', { name: step }));

    expect(window.location.hash).toBe(hash);
  });

  it('keeps a step whose key the window does not know as text', async () => {
    await openHome(homeCore(NORA, stepsWork('PrintPosters')), /^Hola, Nora$/u);

    expect(stepCard().getByText('PrintPosters')).toBeVisible();
    expect(stepCard().queryByRole('button')).not.toBeInTheDocument();
    expect(nextCard().queryByRole('button')).not.toBeInTheDocument();
  });

  it('writes the commitment over the home, then reads the pending work again', async () => {
    const api = committingCore(stepsWork('WriteConfidentialityCommitment', 'InvitePeople'));
    await openHome(api, /^Hola, Nora$/u);
    const user = userEvent.setup();

    await user.click(stepCard().getByRole('button', { name: COMMITMENT }));
    await saveCommitment(api, user, stepsWork('InvitePeople'));

    await waitFor(() => {
      expect(stepCard().queryByText(COMMITMENT)).not.toBeInTheDocument();
    });
    expect(calls(api, '/synchronisation/write_confidentiality_commitment')).toEqual([
      { coordinator: NORA.person, text: 'No compartimos las coordenadas.' },
    ]);
    expect(calls(api, '/desktop_shell/get_pending_work')).toHaveLength(2);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Prepara tu organización' })).toHaveFocus();
    expect(window.location.hash).toBe('');
  });

  it('gives the focus to the greeting once the commitment was the last step left', async () => {
    const api = committingCore(stepsWork('WriteConfidentialityCommitment'));
    await openHome(api, /^Hola, Nora$/u);
    const user = userEvent.setup();

    await user.click(stepCard().getByRole('button', { name: COMMITMENT }));
    await saveCommitment(api, user, pendingWork([]));

    await waitFor(() => {
      expect(screen.getByRole('heading', { level: 1 })).toHaveFocus();
    });
  });

  it('leaves the focus on the button of «Lo siguiente», which stays after the save', async () => {
    const api = new HoldingLocalApi(
      committingCore(stepsWork('WriteConfidentialityCommitment', 'InvitePeople')),
      '/desktop_shell/get_pending_work',
    );
    render(
      <SignInProvider api={api}>
        <LocalApiProvider api={api}>
          <HomeScreen now={NOW} />
        </LocalApiProvider>
      </SignInProvider>,
    );
    await waitFor(() => {
      api.release();
      expect(screen.getByRole('region', { name: 'Lo siguiente, por rol' })).toBeVisible();
    });
    const user = userEvent.setup();
    const next = nextCard().getByRole('button');

    await user.click(next);
    await saveCommitment(api.fake, user, stepsWork('InvitePeople'));
    // The dialog gives the focus back before the new read arrives, as with a slow core.
    await waitFor(() => {
      expect(next).toHaveFocus();
    });
    act(() => {
      api.release();
    });

    await waitFor(() => {
      expect(stepCard().queryByText(COMMITMENT)).not.toBeInTheDocument();
    });
    expect(next).toHaveFocus();
  });

  it('gives the focus back to the step when the founder cancels the dialog', async () => {
    await openHome(homeCore(NORA, stepsWork(...ALL_STEPS)), /^Hola, Nora$/u);
    const user = userEvent.setup();
    const step = stepCard().getByRole('button', { name: COMMITMENT });

    await user.click(step);
    await user.click(screen.getByRole('button', { name: COMMITMENT_TEXTS.cancel }));

    await waitFor(() => {
      expect(step).toHaveFocus();
    });
  });

  it('opens the commitment from «Lo siguiente, por rol» too', async () => {
    await openHome(homeCore(NORA, stepsWork(...ALL_STEPS)), /^Hola, Nora$/u);

    await userEvent.click(nextCard().getByRole('button', { name: /Escribir el compromiso/u }));

    expect(screen.getByRole('dialog', { name: COMMITMENT_TEXTS.title })).toBeVisible();
  });

  it('opens from «Lo siguiente» the screen of the step that the core ranks first', async () => {
    const work = stepsWork('ConnectEpicollect', 'ReviewConsensusRule');
    await openHome(homeCore(NORA, work), /^Hola, Nora$/u);

    // Opening the home moves no focus, even with no commitment left to write.
    expect(document.body).toHaveFocus();
    await userEvent.click(nextCard().getByRole('button', { name: /Conectar Epicollect/u }));
    expect(window.location.hash).toBe('#/campanas');
  });
});
