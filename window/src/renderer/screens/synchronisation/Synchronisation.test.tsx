import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { ReactNode } from 'react';
import { describe, expect, it } from 'vitest';

import { CurrentPersonProvider } from '../../api/current-person.tsx';
import { FakeLocalApi } from '../../api/fake-local-api.ts';
import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import { Glyph } from '../../components/icons.tsx';
import { CallOutcome, type LocalApi } from '../../api/local-api.ts';
import type { Role } from '../../api/sign-in.tsx';
import { ShellList } from '../../../shared/api/shell-lists.ts';
import {
  AFTER_NEW_KEY,
  ANNOTATOR_ROLES,
  aReport,
  aStatus,
  COMPUTER_KEY,
  COORDINATOR_ROLES,
  ExchangeCore,
  FILE_MISSING,
  FULL,
  MEMBER,
  NEVER,
  NEVER_UNPLANNED,
  NEW_KEY,
  NOT_FITTED,
  NOW,
  OFFLINE,
  OFFLINE_AN_HOUR,
  OFFLINE_COORDINATOR,
  OTHER_KEY,
  refusedWith,
  STOPPED,
  succeedsInto,
  SYNCHRONISED,
  UNSTAMPED,
  WAITING,
} from './fixtures.ts';
import { SynchronisationTools } from './SynchronisationTools.tsx';

interface Setting {
  /** The person; null stands for a computer where nobody has entered with her account yet. */
  readonly person?: typeof MEMBER | null;
  /** The person's roles; an annotator by default. */
  readonly roles?: readonly Role[];
  /** The present; noon of the day of the fixtures' last success by default. */
  readonly now?: Date;
}

function withCore(
  api: LocalApi,
  { person = MEMBER, roles = ANNOTATOR_ROLES, now = NOW }: Setting = {},
): ReactNode {
  return (
    <LocalApiProvider api={api}>
      <CurrentPersonProvider person={person ?? undefined}>
        <SynchronisationTools roles={roles} now={now} />
      </CurrentPersonProvider>
    </LocalApiProvider>
  );
}

async function openDialog(api: LocalApi, setting: Setting = {}): Promise<HTMLElement> {
  render(withCore(api, setting));
  await userEvent.click(await screen.findByRole('button', { name: /Ver la sincronización/u }));
  return screen.findByRole('dialog');
}

// The async form of `act` runs the renders, the effects and the promises that the action sets
// going, so a test that asserts an absence holds every effect of the action, with no timer to
// wait for (the test strategy: no clock and no sleep).
async function flushAfter(action: () => void): Promise<void> {
  await act(async () => {
    action();
    await Promise.resolve();
  });
}

const SYNCHRONISE = '/synchronisation/synchronise';
const MAKE_KEY = '/synchronisation/make_computer_key';
const LIST_NOTICES = '/desktop_shell/list_notices';
const OUTBOX_SUMMARY = '/synchronisation/get_outbox_summary';
const OPEN_ASSIGNMENTS = '/annotation/list_open_assignments';
const QUERIES = [
  '/synchronisation/get_exchange_status',
  '/synchronisation/get_last_synchronisation',
  OUTBOX_SUMMARY,
  '/synchronisation/get_exchange_report',
];

// The refusals of the status read that are no 404, which alone says that no exchange has ended.
const STATUS_REFUSALS = [
  { status: 403, body: { exception: 'ActOutsideRole' } },
  { status: 500, body: { exception: 'CoreFault' } },
] as const;

function pathsOf(core: ExchangeCore): readonly string[] {
  return core.calls.map(({ path }) => path);
}

function statusReads(core: ExchangeCore): number {
  return pathsOf(core).filter((path) => path === '/synchronisation/get_exchange_status').length;
}

describe('the pill of the synchronisation', () => {
  it('reads the four queries for the person and says «Sincronizado» for a success', async () => {
    const core = new ExchangeCore(SYNCHRONISED);

    render(withCore(core));

    const pill = await screen.findByRole('button', { name: 'Sincronizado. Ver la sincronización' });
    expect(pill).toHaveClass('sync-pill--success');
    expect(core.calls.map(({ path }) => path).toSorted()).toEqual(QUERIES.toSorted());
    expect(
      core.calls.every(({ input }) => JSON.stringify(input) === JSON.stringify({ member: MEMBER })),
    ).toBe(true);
  });

  it('says what waits in the outbox and reads no plan after an exchange', async () => {
    const core = new ExchangeCore(WAITING);

    render(withCore(core));

    expect(
      await screen.findByRole('button', { name: 'Por enviar: 4. Ver la sincronización' }),
    ).toBeInTheDocument();
    expect(pathsOf(core)).not.toContain('/synchronisation/get_first_synchronisation_plan');
  });

  it('reads the plan of the first exchange only when none has ended (V2)', async () => {
    const core = new ExchangeCore(NEVER);

    render(withCore(core));

    expect(await screen.findByRole('button', { name: /^Sin sincronizar/u })).toBeInTheDocument();
    expect(pathsOf(core)).toContain('/synchronisation/get_first_synchronisation_plan');
  });

  it('says «Sin conexión» with the time offline and what waits (E1)', async () => {
    render(withCore(new ExchangeCore(OFFLINE_AN_HOUR)));

    const pill = await screen.findByRole('button', {
      name: 'Sin conexión · 1 h · 2 por enviar. Ver la sincronización',
    });
    expect(pill).toHaveClass('sync-pill--warning');
  });

  it('draws nothing and asks nothing before a person has entered', () => {
    const core = new ExchangeCore(SYNCHRONISED);

    render(withCore(core, { person: null }));

    expect(screen.queryByRole('button')).toBeNull();
    expect(core.calls).toEqual([]);
  });

  it.each(STATUS_REFUSALS)(
    'knows nothing when the core refuses the read of the status with $status, and claims no first exchange',
    async (refusal) => {
      const core = new ExchangeCore(SYNCHRONISED);
      core.refuseStatusWith(refusal);

      const dialog = await openDialog(core);

      expect(await within(dialog).findByText(/PACHA todavía no responde/u)).toBeInTheDocument();
      expect(
        screen.getByRole('button', { name: /^Sincronización\./u, hidden: true }),
      ).toBeInTheDocument();
      expect(pathsOf(core)).not.toContain('/synchronisation/get_first_synchronisation_plan');
    },
  );

  it('never asks a coordinator for the outbox summary, so no refused attempt reaches the log (D-190)', async () => {
    const core = new ExchangeCore(OFFLINE_COORDINATOR);

    render(withCore(core, { roles: COORDINATOR_ROLES }));

    expect(
      await screen.findByRole('button', {
        name: 'Sin conexión · 23 por enviar. Ver la sincronización',
      }),
    ).toBeInTheDocument();
    expect(pathsOf(core).toSorted()).toEqual(
      [...QUERIES.filter((path) => path !== OUTBOX_SUMMARY), LIST_NOTICES].toSorted(),
    );
  });

  it('asks a person who holds one admitted role among others, such as a coordinator who is an expert', async () => {
    const core = new ExchangeCore(OFFLINE_AN_HOUR);

    render(withCore(core, { roles: ['coordinator', 'expert'] }));

    expect(
      await screen.findByRole('button', { name: /^Sin conexión · 1 h · 2 por enviar/u }),
    ).toBeInTheDocument();
    expect(pathsOf(core)).toContain(OUTBOX_SUMMARY);
  });

  it('reads the outbox summary once the person holds a role that the core admits', async () => {
    const core = new ExchangeCore(OFFLINE_AN_HOUR);
    const { rerender } = render(withCore(core, { roles: COORDINATOR_ROLES }));
    await screen.findByRole('button', { name: /^Sin conexión · 2 por enviar/u });
    expect(pathsOf(core)).not.toContain(OUTBOX_SUMMARY);

    rerender(withCore(core, { roles: ANNOTATOR_ROLES }));

    expect(
      await screen.findByRole('button', { name: /^Sin conexión · 1 h · 2 por enviar/u }),
    ).toBeInTheDocument();
  });

  it('does not read again when the roles come as a new list that admits the same', async () => {
    const core = new ExchangeCore(SYNCHRONISED);
    const { rerender } = render(withCore(core, { roles: ['annotator'] }));
    await screen.findByRole('button', { name: /^Sincronizado\./u });
    const reads = core.calls.length;

    rerender(withCore(core, { roles: ['annotator', 'expert'] }));
    await flushAfter(() => undefined);

    expect(core.calls).toHaveLength(reads);
  });

  it('says only «Sincronización» while no core answers, and the dialog says why', async () => {
    const dialog = await openDialog(new FakeLocalApi());

    // The open dialog hides the page behind it from assistive technology.
    expect(screen.getByRole('button', { name: /^Sincronización\./u, hidden: true })).toHaveClass(
      'sync-pill--neutral',
    );
    expect(within(dialog).getByText(/PACHA todavía no responde/u)).toBeInTheDocument();
    expect(within(dialog).queryByRole('button', { name: 'Sincronizar ahora' })).toBeNull();
    expect(within(dialog).queryByRole('button', { name: 'Ver los seis pasos' })).toBeNull();
  });

  it('counts an answer that could not leave as soon as the core names the exchange', async () => {
    const core = new ExchangeCore(SYNCHRONISED);
    render(withCore(core));
    await screen.findByRole('button', { name: 'Sincronizado. Ver la sincronización' });

    core.moveTo({ ...SYNCHRONISED, status: aStatus('Succeeded', 1) });
    await flushAfter(() => {
      core.announce(ShellList.Exchange);
    });

    // The dialog stays closed, so only the announcement can have made the pill read again.
    expect(
      screen.getByRole('button', { name: 'Por enviar: 1. Ver la sincronización' }),
    ).toBeInTheDocument();
  });

  it('reads again when the core announces a change of the background work and not of another list', async () => {
    const core = new ExchangeCore(OFFLINE);
    render(withCore(core));
    await screen.findByRole('button', { name: /^Sin conexión/u });
    const reads = core.calls.length;

    core.moveTo(SYNCHRONISED);
    // `act` runs the renders, the effects and the promises that an announcement sets going, so
    // the counts below hold every read that a wrong rule would start, and no timer decides.
    await flushAfter(() => {
      core.announce(ShellList.Notices);
    });
    expect(core.calls).toHaveLength(reads);
    await flushAfter(() => {
      core.announce(ShellList.BackgroundTasks);
    });

    expect(await screen.findByRole('button', { name: /^Sincronizado\./u })).toBeInTheDocument();
    expect(core.calls).toHaveLength(reads + QUERIES.length);
  });

  it('drops a slow answer that arrives after a newer read, so an old state never replaces a new one', async () => {
    const core = new ExchangeCore(OFFLINE);
    const releases: (() => void)[] = [];
    let held = false;
    // The first read of the status ends late, with the answer that the core gave when it started.
    const slowFirstStatus: LocalApi = {
      call: async (path, input) => {
        const result = await core.call(path, input);
        if (path === '/synchronisation/get_exchange_status' && !held) {
          held = true;
          await new Promise<void>((resolve) => releases.push(resolve));
        }
        return result;
      },
      onListChanged: (listener) => core.onListChanged(listener),
    };
    render(withCore(slowFirstStatus));
    await waitFor(() => {
      expect(releases).toHaveLength(1);
    });
    core.moveTo(SYNCHRONISED);

    core.announce(ShellList.BackgroundTasks);
    expect(await screen.findByRole('button', { name: /^Sincronizado\./u })).toBeInTheDocument();
    await flushAfter(() => {
      releases[0]?.();
    });

    expect(screen.getByRole('button', { name: /^Sincronizado\./u })).toBeInTheDocument();
  });

  it('reads again when the person opens the dialog, so she reads fresh answers', async () => {
    const core = new ExchangeCore(OFFLINE);
    render(withCore(core));
    await screen.findByRole('button', { name: /^Sin conexión/u });
    core.moveTo(SYNCHRONISED);

    await userEvent.click(screen.getByRole('button', { name: /^Sin conexión/u }));

    expect(
      await screen.findByRole('heading', { name: /^Sincronizado a las 10:42/u }),
    ).toBeInTheDocument();
  });
});

describe('the dialog of the synchronisation', () => {
  it('opens with the report of the last exchange and returns the focus to the pill on Escape', async () => {
    const dialog = await openDialog(new ExchangeCore(SYNCHRONISED));

    expect(
      within(dialog).getByRole('heading', { name: 'Sincronizado a las 10:42' }),
    ).toBeInTheDocument();
    expect(within(dialog).getByText('3 registros')).toBeInTheDocument();
    expect(within(dialog).getByText('2 campos llegaron a Final')).toBeInTheDocument();
    await userEvent.keyboard('{Escape}');

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).toBeNull();
    });
    expect(screen.getByRole('button', { name: /Ver la sincronización/u })).toHaveFocus();
  });

  it('names the day in the title of a success of yesterday, so it never reads as today (E3.1)', async () => {
    const dialog = await openDialog(new ExchangeCore(SYNCHRONISED), {
      now: new Date(2026, 10, 17, 9, 0),
    });

    expect(
      within(dialog).getByRole('heading', { name: 'Sincronizado ayer a las 10:42' }),
    ).toBeInTheDocument();
  });

  it('names the date of the last success when the coordinator has worked offline for days (E1.1)', async () => {
    const dialog = await openDialog(new ExchangeCore(OFFLINE_COORDINATOR), {
      roles: COORDINATOR_ROLES,
      now: new Date(2026, 10, 18, 9, 0),
    });

    expect(within(dialog).getByText('el 16 de noviembre a las 8:12')).toBeInTheDocument();
    expect(within(dialog).queryByText(/desde hace/u)).toBeNull();
  });

  it('asks for an exchange of records and media, and shows the new report when it ends (main flow)', async () => {
    const core = new ExchangeCore(OFFLINE, succeedsInto(SYNCHRONISED));
    const dialog = await openDialog(core);
    expect(within(dialog).getByRole('heading', { name: 'Sin conexión' })).toBeInTheDocument();

    await userEvent.click(within(dialog).getByRole('button', { name: 'Sincronizar ahora' }));

    expect(
      await within(dialog).findByRole('heading', { name: 'Sincronizado a las 10:42' }),
    ).toBeInTheDocument();
    const [request] = core.calls.filter(({ path }) => path === SYNCHRONISE);
    expect(request?.input).toEqual({
      member: MEMBER,
      trigger: 'Request',
      scope: 'RecordsAndMedia',
    });
    expect(within(dialog).queryByRole('alert')).toBeNull();
  });

  it('sends records only when the switch is on (V3)', async () => {
    const core = new ExchangeCore(SYNCHRONISED, succeedsInto(SYNCHRONISED));
    const dialog = await openDialog(core);

    await userEvent.click(within(dialog).getByRole('switch', { name: /Solo registros ahora/u }));
    await userEvent.click(within(dialog).getByRole('button', { name: 'Sincronizar ahora' }));

    await waitFor(() => {
      expect(core.requestedScopes).toEqual(['RecordsOnly']);
    });
  });

  it('sends records and media when the switch stays off', async () => {
    const core = new ExchangeCore(SYNCHRONISED, succeedsInto(SYNCHRONISED));
    const dialog = await openDialog(core);
    expect(within(dialog).getByRole('switch', { name: /Solo registros ahora/u })).not.toBeChecked();

    await userEvent.click(within(dialog).getByRole('button', { name: 'Sincronizar ahora' }));

    await waitFor(() => {
      expect(core.requestedScopes).toEqual(['RecordsAndMedia']);
    });
  });

  it('forgets the switch once the store fills, since a failure offers none (V3, E3)', async () => {
    const core = new ExchangeCore(
      SYNCHRONISED,
      refusedWith(FULL, { status: 507, body: { exception: 'CloudNeeded', store: 'Full' } }),
    );
    const dialog = await openDialog(core);
    await userEvent.click(within(dialog).getByRole('switch', { name: /Solo registros ahora/u }));
    await userEvent.click(within(dialog).getByRole('button', { name: 'Sincronizar ahora' }));
    await within(dialog).findByRole('heading', { name: 'La nube está llena' });
    expect(within(dialog).queryByRole('switch')).toBeNull();

    await userEvent.click(within(dialog).getByRole('button', { name: 'Sincronizar ahora' }));

    await waitFor(() => {
      expect(core.requestedScopes).toEqual(['RecordsOnly', 'RecordsAndMedia']);
    });
  });

  it('shows that an exchange runs, keeps the button from sending twice and ends when the core answers', async () => {
    const core = new ExchangeCore(SYNCHRONISED, succeedsInto(SYNCHRONISED), true);
    const dialog = await openDialog(core);
    const request = within(dialog).getByRole('button', { name: 'Sincronizar ahora' });

    await userEvent.click(request);
    await userEvent.click(request);

    expect(await within(dialog).findByRole('status')).toHaveTextContent(
      /PACHA está sincronizando/u,
    );
    expect(request).toHaveAttribute('aria-busy', 'true');
    const pill = screen.getByRole('button', { name: /^Sincronizando…/u, hidden: true });
    expect(pill.querySelector('.sync-pill__icon--working')).not.toBeNull();
    expect(core.requestedScopes).toHaveLength(1);
    core.release();
    await waitFor(() => {
      expect(within(dialog).queryByRole('status')).toBeNull();
    });
    expect(request).not.toHaveAttribute('aria-busy');
  });

  it('says that the core refused the request and keeps what the core logged (E3, D-594)', async () => {
    const core = new ExchangeCore(
      SYNCHRONISED,
      refusedWith(FULL, { status: 507, body: { exception: 'CloudNeeded', store: 'Full' } }),
    );
    const dialog = await openDialog(core);

    await userEvent.click(within(dialog).getByRole('button', { name: 'Sincronizar ahora' }));

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      /El núcleo no aceptó la sincronización/u,
    );
    expect(within(dialog).getByRole('heading', { name: 'La nube está llena' })).toBeInTheDocument();
  });

  it('clears the band of a refused request when the next request starts', async () => {
    const core = new ExchangeCore(
      SYNCHRONISED,
      refusedWith(FULL, { status: 507, body: { exception: 'CloudNeeded', store: 'Full' } }),
    );
    const dialog = await openDialog(core);
    await userEvent.click(within(dialog).getByRole('button', { name: 'Sincronizar ahora' }));
    await within(dialog).findByRole('alert');
    core.answerRequestsWith(succeedsInto(SYNCHRONISED));

    await userEvent.click(within(dialog).getByRole('button', { name: 'Sincronizar ahora' }));

    await waitFor(() => {
      expect(within(dialog).queryByRole('alert')).toBeNull();
    });
    expect(
      within(dialog).getByRole('heading', { name: 'Sincronizado a las 10:42' }),
    ).toBeInTheDocument();
  });

  it('removes the band of the last request while the next one runs', async () => {
    const core = new ExchangeCore(
      SYNCHRONISED,
      refusedWith(FULL, { status: 507, body: { exception: 'CloudNeeded', store: 'Full' } }),
    );
    const dialog = await openDialog(core);
    await userEvent.click(within(dialog).getByRole('button', { name: 'Sincronizar ahora' }));
    await within(dialog).findByRole('alert');
    core.holdRequests();

    await userEvent.click(within(dialog).getByRole('button', { name: 'Sincronizar ahora' }));

    expect(await within(dialog).findByRole('status')).toBeInTheDocument();
    expect(within(dialog).queryByRole('alert')).toBeNull();
    core.release();
  });

  it('says that no answer came when the core does not answer the request', async () => {
    const core = new ExchangeCore(SYNCHRONISED);
    const dialog = await openDialog(core);

    await userEvent.click(within(dialog).getByRole('button', { name: 'Sincronizar ahora' }));

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      /No llegó respuesta del núcleo/u,
    );
  });

  it('offers no request while the core asks for a new key, only the new key (E12)', async () => {
    const core = new ExchangeCore(
      SYNCHRONISED,
      refusedWith(NEW_KEY, { status: 409, body: { exception: 'KeyFilesNotRemembered' } }),
    );
    const dialog = await openDialog(core);

    await userEvent.click(within(dialog).getByRole('button', { name: 'Sincronizar ahora' }));

    await within(dialog).findByRole('heading', {
      name: 'Esta computadora parece restaurada o clonada',
    });
    expect(within(dialog).queryByRole('button', { name: 'Sincronizar ahora' })).toBeNull();
    expect(
      within(dialog).getByRole('button', { name: 'Crear una llave nueva' }),
    ).toBeInTheDocument();
    expect(within(dialog).getByRole('button', { name: 'Cerrar' })).toBeInTheDocument();
  });

  it('makes the new key for the person, then asks for the exchange that uses it (E12)', async () => {
    const core = new ExchangeCore(NEW_KEY, succeedsInto(AFTER_NEW_KEY));
    const dialog = await openDialog(core);

    await userEvent.click(within(dialog).getByRole('button', { name: 'Crear una llave nueva' }));

    await within(dialog).findByText('Lo que la nube ya tenía no se envía otra vez.');
    const acts = core.calls.filter(({ path }) => path === MAKE_KEY || path === SYNCHRONISE);
    expect(acts).toEqual([
      { path: MAKE_KEY, input: { member: MEMBER } },
      {
        path: SYNCHRONISE,
        input: { member: MEMBER, trigger: 'Request', scope: 'RecordsAndMedia' },
      },
    ]);
    expect(within(dialog).getByRole('status')).toHaveTextContent(
      /^Llave nueva creada y registrada a tu nombre\./u,
    );
    expect(within(dialog).queryByRole('button', { name: 'Crear una llave nueva' })).toBeNull();
  });

  it.each([
    [
      'the core refuses it',
      { outcome: CallOutcome.Refused, refusal: { status: 500, body: { exception: 'CoreFault' } } },
      /^El núcleo no creó la llave nueva\./u,
    ],
    [
      'the secure store of the computer does not keep it',
      {
        outcome: CallOutcome.Refused,
        refusal: { status: 503, body: { exception: 'SecureStoreUnavailable' } },
      },
      /^El núcleo no creó la llave nueva\./u,
    ],
    [
      'no answer comes',
      { outcome: CallOutcome.CoreUnavailable },
      /^No llegó respuesta del núcleo\. PACHA no sabe si la llave nueva quedó creada\./u,
    ],
    [
      'the cloud store does not answer (E3.1)',
      {
        outcome: CallOutcome.Refused,
        refusal: { status: 503, body: { exception: 'CloudStoreUnavailable' } },
      },
      /^Crear la llave nueva necesita la nube\. No se guardó nada;/u,
    ],
    [
      'the cloud store takes no write (E3.1)',
      {
        outcome: CallOutcome.Refused,
        refusal: { status: 507, body: { exception: 'CloudNeeded', store: 'Full' } },
      },
      /^Crear la llave nueva necesita la nube, y la nube no recibe ahora/u,
    ],
  ] as const)(
    'sends no exchange and keeps the act of the new key when %s (E12)',
    async (_case, result, band) => {
      const core = new ExchangeCore(NEW_KEY, succeedsInto(AFTER_NEW_KEY));
      core.answerNewKeyWith(result);
      const dialog = await openDialog(core);
      const reads = statusReads(core);

      await userEvent.click(within(dialog).getByRole('button', { name: 'Crear una llave nueva' }));

      expect(await within(dialog).findByRole('alert')).toHaveTextContent(band);
      // The core may have made the key, so the window reads it again.
      await waitFor(() => {
        expect(statusReads(core)).toBe(reads + 1);
      });
      expect(pathsOf(core)).not.toContain(SYNCHRONISE);
      expect(within(dialog).queryByRole('status')).toBeNull();
      expect(
        within(dialog).getByRole('button', { name: 'Crear una llave nueva' }),
      ).toBeInTheDocument();
    },
  );

  it('removes the band of the last key while the next one is made (E12)', async () => {
    const core = new ExchangeCore(NEW_KEY);
    core.answerNewKeyWith({ outcome: CallOutcome.CoreUnavailable });
    const dialog = await openDialog(core);
    const makeKey = within(dialog).getByRole('button', { name: 'Crear una llave nueva' });
    await userEvent.click(makeKey);
    await within(dialog).findByRole('alert');
    core.holdRequests();

    await userEvent.click(makeKey);

    expect(within(dialog).queryByRole('alert')).toBeNull();
    await flushAfter(() => {
      core.release();
    });
  });

  it('offers a key again when the core asks for one after it stopped asking (E12)', async () => {
    const core = new ExchangeCore(NEW_KEY, succeedsInto(AFTER_NEW_KEY));
    const dialog = await openDialog(core);
    await userEvent.click(within(dialog).getByRole('button', { name: 'Crear una llave nueva' }));
    await within(dialog).findByText('Lo que la nube ya tenía no se envía otra vez.');

    await flushAfter(() => {
      core.moveTo(NEW_KEY);
      core.announce(ShellList.BackgroundTasks);
    });

    expect(
      await within(dialog).findByRole('button', { name: 'Crear una llave nueva' }),
    ).toBeInTheDocument();
    expect(within(dialog).queryByText(/^Llave nueva creada/u)).toBeNull();
  });

  it('offers no second key after a read of the status that the core refused (E12)', async () => {
    const core = new ExchangeCore(NEW_KEY);
    const dialog = await openDialog(core);
    await userEvent.click(within(dialog).getByRole('button', { name: 'Crear una llave nueva' }));
    await within(dialog).findByRole('alert');

    await flushAfter(() => {
      core.refuseStatusWith({ status: 500, body: { exception: 'CoreFault' } });
      core.announce(ShellList.BackgroundTasks);
    });
    await within(dialog).findByText(/PACHA todavía no responde/u);
    await flushAfter(() => {
      core.moveTo(NEW_KEY);
      core.announce(ShellList.BackgroundTasks);
    });

    await within(dialog).findByRole('button', { name: 'Sincronizar ahora' });
    expect(within(dialog).queryByRole('button', { name: 'Crear una llave nueva' })).toBeNull();
  });

  it('makes one key however often the person presses while the core makes it (E12)', async () => {
    const core = new ExchangeCore(NEW_KEY, succeedsInto(AFTER_NEW_KEY), true);
    const dialog = await openDialog(core);
    const makeKey = within(dialog).getByRole('button', { name: 'Crear una llave nueva' });

    await userEvent.click(makeKey);
    await userEvent.click(makeKey);

    expect(pathsOf(core).filter((path) => path === MAKE_KEY)).toHaveLength(1);
    await flushAfter(() => {
      core.release();
    });
  });

  it('offers no second key when the exchange that follows gets no answer, only a request (E12)', async () => {
    const core = new ExchangeCore(NEW_KEY);
    const dialog = await openDialog(core);

    await userEvent.click(within(dialog).getByRole('button', { name: 'Crear una llave nueva' }));

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      /^No llegó respuesta del núcleo\./u,
    );
    expect(within(dialog).queryByRole('button', { name: 'Crear una llave nueva' })).toBeNull();
    expect(within(dialog).getByRole('button', { name: 'Sincronizar ahora' })).toBeInTheDocument();
    await userEvent.keyboard('{Escape}');
    await userEvent.click(screen.getByRole('button', { name: /Ver la sincronización/u }));
    expect(
      within(await screen.findByRole('dialog')).queryByRole('button', {
        name: 'Crear una llave nueva',
      }),
    ).toBeNull();
  });

  it('draws the warning circle in the tile of a computer that asks for a key (E12)', async () => {
    const dialog = await openDialog(new ExchangeCore(NEW_KEY));
    const { container } = render(<Glyph name="warning-circle" />);

    expect(dialog.querySelector('.sync-dialog__icon')?.innerHTML).toBe(container.innerHTML);
  });

  it('asks a coordinator for her unread notices and says which file lacks its stamps (E11)', async () => {
    const core = new ExchangeCore(UNSTAMPED);

    const dialog = await openDialog(core, { roles: COORDINATOR_ROLES });

    await within(dialog).findByText(/^El archivo 0003 de la computadora 9c41ab07, que llegó ayer/u);
    expect(core.calls.find(({ path }) => path === LIST_NOTICES)?.input).toEqual({
      member: MEMBER,
      filter: 'Unread',
    });
  });

  it('asks for the notices of a coordinator whose first role is another one (E11)', async () => {
    const core = new ExchangeCore(UNSTAMPED);

    const dialog = await openDialog(core, { roles: ['annotator', 'coordinator'] });

    expect(await within(dialog).findByText('Sin sellos')).toBeInTheDocument();
  });

  it('keeps the report when the core refuses the list of notices (E11)', async () => {
    const core = new ExchangeCore(UNSTAMPED);
    core.refuseNotices();

    const dialog = await openDialog(core, { roles: COORDINATOR_ROLES });

    expect(await within(dialog).findByText('nada nuevo')).toBeInTheDocument();
    expect(within(dialog).queryByText('Sin sellos')).toBeNull();
  });

  it.each([
    ['an annotator the count of the outbox summary', ANNOTATOR_ROLES, '5 registros'],
    ['a coordinator the count of the status', COORDINATOR_ROLES, '3 registros'],
  ] as const)('tells %s after an exchange that stopped (E2)', async (_case, roles, waiting) => {
    const core = new ExchangeCore({
      ...STOPPED,
      offline: roles === COORDINATOR_ROLES ? undefined : 'PT0S',
      summaryWaiting: 5,
    });

    const dialog = await openDialog(core, { roles });

    expect(await within(dialog).findByText('Por enviar')).toBeInTheDocument();
    expect(within(dialog).getByText('Por enviar').closest('div')).toHaveTextContent(waiting);
  });

  it('never asks another role for the notices, which tell only coordinators of stamps (E11)', async () => {
    const core = new ExchangeCore(UNSTAMPED);

    const dialog = await openDialog(core, { roles: ANNOTATOR_ROLES });

    await within(dialog).findByText('nada nuevo');
    expect(pathsOf(core)).not.toContain(LIST_NOTICES);
    expect(within(dialog).queryByText('Sin sellos')).toBeNull();
  });

  it('lists each missing file of the report under one label (E14)', async () => {
    const dialog = await openDialog(
      new ExchangeCore({
        ...FILE_MISSING,
        report: aReport({
          files_missing: [
            { computer_key: OTHER_KEY, folder: 'shared', number: 3 },
            { computer_key: OTHER_KEY, folder: 'shared', number: 4 },
          ],
        }),
      }),
    );

    const row = (await within(dialog).findByText('Falta')).closest('div');

    expect(row).toHaveTextContent('El archivo 0003 de la computadora 9c41ab07');
    expect(row).toHaveTextContent('El archivo 0004 de la computadora 9c41ab07');
    expect(within(dialog).getAllByText('Falta')).toHaveLength(1);
  });

  it('names the batch whose photos did not fit from her open assignments (E7)', async () => {
    const core = new ExchangeCore(NOT_FITTED);

    const dialog = await openDialog(core);

    expect(
      await within(dialog).findByText(/^Las fotos del lote RIV25-1002-7f3a piden 2,3 GB/u),
    ).toBeVisible();
    expect(core.calls.find(({ path }) => path === OPEN_ASSIGNMENTS)?.input).toEqual({
      member: MEMBER,
      holder: MEMBER,
    });
  });

  it('keeps the report when the core refuses the list of open assignments (E7)', async () => {
    const core = new ExchangeCore(NOT_FITTED);
    core.refuseAssignments();

    const dialog = await openDialog(core);

    expect(await within(dialog).findByText(/^Las fotos de un lote piden/u)).toBeVisible();
  });

  it('never asks a role that the core refuses for the open assignments (E7)', async () => {
    const core = new ExchangeCore(NOT_FITTED);

    const dialog = await openDialog(core, { roles: ['ML practitioner'] });

    expect(await within(dialog).findByText(/^Las fotos de un lote piden/u)).toBeVisible();
    expect(pathsOf(core)).not.toContain(OPEN_ASSIGNMENTS);
  });

  it('draws «Sincronizar ahora» soft when the report tells of a missing file (E14)', async () => {
    const dialog = await openDialog(new ExchangeCore(FILE_MISSING));

    expect(within(dialog).getByRole('button', { name: 'Sincronizar ahora' })).toHaveClass(
      'button--soft',
    );
  });

  it('draws «Sincronizar ahora» amber after a success and soft in a failure', async () => {
    const dialog = await openDialog(new ExchangeCore(SYNCHRONISED));
    expect(within(dialog).getByRole('button', { name: 'Sincronizar ahora' })).toHaveClass(
      'button--primary',
    );
    cleanup();

    const failed = await openDialog(new ExchangeCore(FULL));

    expect(within(failed).getByRole('button', { name: 'Sincronizar ahora' })).toHaveClass(
      'button--soft',
    );
    expect(failed).toHaveClass('sync-dialog--failure');
    expect(dialog).not.toHaveClass('sync-dialog--failure');
  });

  it('shows the plan of a first exchange and asks the person to confirm it (V2)', async () => {
    const dialog = await openDialog(new ExchangeCore(NEVER));

    expect(
      within(dialog).getByRole('heading', { name: 'Primera sincronización de esta computadora' }),
    ).toBeInTheDocument();
    expect(within(dialog).getByText(COMPUTER_KEY)).toBeInTheDocument();
    expect(within(dialog).getByText('1,2 GB')).toBeInTheDocument();
    expect(within(dialog).getByRole('button', { name: 'Sincronizar ahora' })).toBeInTheDocument();
  });

  it('says that it does not know the plan when the core cannot read it (V2)', async () => {
    const dialog = await openDialog(new ExchangeCore(NEVER_UNPLANNED));

    expect(within(dialog).getByText('PACHA aún no sabe cuánto va a recibir.')).toBeInTheDocument();
  });

  it('says the six steps of an exchange in order and folds them again (D-583)', async () => {
    const dialog = await openDialog(new ExchangeCore(SYNCHRONISED));
    const toggle = within(dialog).getByRole('button', { name: 'Ver los seis pasos' });
    expect(toggle).toHaveAttribute('aria-expanded', 'false');
    expect(within(dialog).queryByRole('list')).toBeNull();

    await userEvent.click(toggle);

    const steps = within(
      within(dialog).getByRole('region', { name: 'Los seis pasos de un intercambio' }),
    ).getAllByRole('listitem');
    expect(steps.map((step) => step.querySelector('strong')?.textContent)).toEqual([
      'Empaquetar.',
      'Enviar.',
      'Mirar la nube.',
      'Bajar y comprobar.',
      'Aplicar.',
      'Informar.',
    ]);
    expect(toggle).toHaveAccessibleName('Ocultar los seis pasos');
    expect(toggle).toHaveAttribute('aria-expanded', 'true');
    expect(toggle).toHaveAttribute(
      'aria-controls',
      within(dialog).getByRole('region', { name: 'Los seis pasos de un intercambio' }).id,
    );
    await userEvent.click(toggle);
    expect(within(dialog).queryByRole('list')).toBeNull();
    expect(toggle).not.toHaveAttribute('aria-controls');
  });

  it('says that it reads while the first answer has not come', async () => {
    const waiting: LocalApi = {
      call: () => new Promise(() => undefined),
      onListChanged: () => () => undefined,
    };

    const dialog = await openDialog(waiting);

    expect(
      within(dialog).getByText('PACHA lee el estado de la sincronización.'),
    ).toBeInTheDocument();
    expect(within(dialog).queryByRole('button', { name: 'Sincronizar ahora' })).toBeNull();
  });

  it('folds the six steps and the request away when the core stops answering', async () => {
    const core = new ExchangeCore(SYNCHRONISED);
    const dialog = await openDialog(core);
    await userEvent.click(within(dialog).getByRole('button', { name: 'Ver los seis pasos' }));
    expect(within(dialog).getAllByRole('listitem')).toHaveLength(6);

    core.fallSilent();
    core.announce(ShellList.BackgroundTasks);

    expect(await within(dialog).findByText(/PACHA todavía no responde/u)).toBeInTheDocument();
    expect(within(dialog).queryByRole('listitem')).toBeNull();
    expect(within(dialog).queryByRole('button', { name: 'Sincronizar ahora' })).toBeNull();
  });

  it('starts each opening with the switch off and the six steps folded', async () => {
    const dialog = await openDialog(new ExchangeCore(SYNCHRONISED));
    await userEvent.click(within(dialog).getByRole('switch', { name: /Solo registros ahora/u }));
    await userEvent.click(within(dialog).getByRole('button', { name: 'Ver los seis pasos' }));

    await userEvent.click(within(dialog).getByRole('button', { name: 'Cerrar' }));
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).toBeNull();
    });
    await userEvent.click(screen.getByRole('button', { name: /Ver la sincronización/u }));

    const again = await screen.findByRole('dialog');
    expect(within(again).getByRole('switch', { name: /Solo registros ahora/u })).not.toBeChecked();
    expect(within(again).queryByRole('list')).toBeNull();
  });
});
