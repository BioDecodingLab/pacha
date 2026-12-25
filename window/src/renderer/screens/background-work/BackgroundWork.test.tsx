import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { ReactNode } from 'react';
import { describe, expect, it, vi } from 'vitest';

import { CurrentPersonProvider, type PersonId, personId } from '../../api/current-person.tsx';
import { FakeLocalApi } from '../../api/fake-local-api.ts';
import type { OperationInput, OperationPath, OperationResult } from '../../api/local-api.ts';
import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import { SIGNED_IN_PATH } from '../../api/sign-in-fixtures.ts';
import { SignInProvider } from '../../api/sign-in.tsx';
import { ShellList } from '../../../shared/api/shell-lists.ts';
import { BackgroundWorkTools } from './BackgroundWorkTools.tsx';
import {
  aNotice,
  aTask,
  CANCEL_TASKS,
  CANCELLED_UPLOAD,
  FAILED_TASKS,
  MAIN_TASKS,
  MEMBER,
  NOTICES,
  NOW,
  nth,
  WAITING_TASKS,
} from './fixtures.ts';
import { NoticesScreen } from './NoticesScreen.tsx';
import type { BackgroundTask } from './task-view.ts';

const OTHER_PERSON = '0190f2a4-7c3e-7d1a-9b2c-3d4e5f607199';

const DONE_NOTHING = { outcome: 'done', answer: undefined } as const;

// A null person stands for a computer where nobody has entered with her account yet.
function withCore(
  api: FakeLocalApi,
  children: ReactNode,
  person: PersonId | null = MEMBER,
): ReactNode {
  return (
    <LocalApiProvider api={api}>
      <SignInProvider api={api}>
        <CurrentPersonProvider person={person ?? undefined}>{children}</CurrentPersonProvider>
      </SignInProvider>
    </LocalApiProvider>
  );
}

function listing(tasks: readonly BackgroundTask[]): FakeLocalApi {
  return new FakeLocalApi().answer('/desktop_shell/list_background_tasks', {
    outcome: 'done',
    answer: [...tasks],
  });
}

// A core that never answers the calls of one path, which the test sets.
class HoldingLocalApi extends FakeLocalApi {
  holds: OperationPath | undefined = undefined;

  override call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    const answered = super.call(path, input);
    return path === this.holds ? new Promise(() => undefined) : answered;
  }
}

// The calls of the screen itself: the sign-in's read of the person is the frame's.
function screenCalls(api: FakeLocalApi): FakeLocalApi['calls'] {
  return api.calls.filter((call) => call.path !== SIGNED_IN_PATH);
}

// Holds each read of the task list until the test lets it through, in the order of the reads, as
// while a run reports. The sign-in's read of the person answers at once, so it takes no place.
function heldListReads(api: FakeLocalApi): (() => void)[] {
  const answers: (() => void)[] = [];
  const call = api.call.bind(api);
  vi.spyOn(api, 'call').mockImplementation(async (path, input) => {
    const answer = call(path, input);
    if (path !== '/desktop_shell/list_background_tasks') {
      return answer;
    }
    return new Promise((resolve) => {
      answers.push(() => {
        resolve(answer);
      });
    });
  });
  return answers;
}

async function openDialog(api: FakeLocalApi): Promise<HTMLElement> {
  render(withCore(api, <BackgroundWorkTools now={NOW} />));
  await userEvent.click(
    await screen.findByRole('button', {
      name: /Ejecutando el modelo|Nada|Importando|Descarga|En cola/u,
    }),
  );
  return screen.findByRole('dialog', { name: 'Lo que PACHA está haciendo' });
}

describe('the pill of the background work', () => {
  it('says what PACHA does at a glance and reads the list for the person', async () => {
    const api = listing(MAIN_TASKS);

    render(withCore(api, <BackgroundWorkTools now={NOW} />));

    expect(
      await screen.findByRole('button', { name: /Ejecutando el modelo · 66 % · 1 más/u }),
    ).toBeInTheDocument();
    expect(api.calls[0]).toEqual({
      path: '/desktop_shell/list_background_tasks',
      input: { member: MEMBER },
    });
  });

  it('reads the list again when the core announces it, so a new task shows at once (QA-9)', async () => {
    const api = listing([]);
    render(withCore(api, <BackgroundWorkTools now={NOW} />));
    await screen.findByRole('button', { name: /Nada en segundo plano/u });

    api.answer('/desktop_shell/list_background_tasks', {
      outcome: 'done',
      answer: [...MAIN_TASKS],
    });
    api.announce(ShellList.Notices);
    api.announce(ShellList.BackgroundTasks);

    expect(
      await screen.findByRole('button', { name: /Ejecutando el modelo/u }),
    ).toBeInTheDocument();
    expect(
      api.calls.filter((call) => call.path === '/desktop_shell/list_background_tasks'),
    ).toHaveLength(2);
  });

  it('reads one list at a time, and once more for the changes heard meanwhile (QA-9)', async () => {
    const api = listing(MAIN_TASKS);
    const answers = heldListReads(api);
    render(withCore(api, <BackgroundWorkTools now={NOW} />));
    api.announce(ShellList.BackgroundTasks);
    api.announce(ShellList.BackgroundTasks);
    expect(screenCalls(api)).toHaveLength(1);

    nth(answers, 0)();

    // The first answer shows although changes were heard after its read began.
    expect(await screen.findByText(/Ejecutando el modelo/u)).toBeInTheDocument();
    expect(screenCalls(api)).toHaveLength(2);
  });

  it('drops the answer of a read that another person began (D-569)', async () => {
    const api = listing(MAIN_TASKS);
    const answers = heldListReads(api);
    const { rerender } = render(withCore(api, <BackgroundWorkTools now={NOW} />));
    api.answer('/desktop_shell/list_background_tasks', {
      outcome: 'done',
      answer: [...WAITING_TASKS],
    });
    rerender(withCore(api, <BackgroundWorkTools now={NOW} />, personId(OTHER_PERSON)));

    // The other person's list arrives first, then the late answer of the first person.
    await act(async () => {
      nth(answers, 1)();
      await Promise.resolve();
      nth(answers, 0)();
    });

    expect(await screen.findByRole('button', { name: /En cola · 1 más/u })).toBeVisible();
    expect(screen.queryByText(/Ejecutando el modelo/u)).toBeNull();
  });

  it('reads no list in the name of a person who left', async () => {
    const api = listing(MAIN_TASKS);
    const { rerender } = render(withCore(api, <BackgroundWorkTools now={NOW} />));
    await screen.findByRole('button', { name: /Ejecutando el modelo/u });
    rerender(withCore(api, <BackgroundWorkTools now={NOW} />, null));

    act(() => {
      api.announce(ShellList.BackgroundTasks);
    });

    expect(screenCalls(api)).toHaveLength(1);
  });

  it.each([
    ['works', MAIN_TASKS, /Ejecutando el modelo/u, 'work-pill__ring--working'],
    ['waits', WAITING_TASKS, /En cola · 1 más/u, 'work-pill__ring--waiting'],
    ['has nothing to do', [], /Nada en segundo plano/u, 'work-pill__ring--idle'],
  ])(
    'turns the ring only while PACHA works: the ring when PACHA %s (QA-1)',
    async (_case, tasks, name, ring) => {
      render(withCore(listing(tasks), <BackgroundWorkTools now={NOW} />));

      const pill = await screen.findByRole('button', { name });

      expect(pill.querySelector('.work-pill__ring')).toHaveClass(ring);
    },
  );

  it('shows the next person none of the earlier one’s tasks before her own list (UC-50 main.2)', async () => {
    const api = new HoldingLocalApi().answer('/desktop_shell/list_background_tasks', {
      outcome: 'done',
      answer: [...MAIN_TASKS],
    });
    const { rerender } = render(withCore(api, <BackgroundWorkTools now={NOW} />));
    await screen.findByRole('button', { name: /Ejecutando el modelo/u });

    api.holds = '/desktop_shell/list_background_tasks';
    rerender(withCore(api, <BackgroundWorkTools now={NOW} />, personId(OTHER_PERSON)));

    expect(screen.queryByRole('button', { name: /Ejecutando el modelo/u })).toBeNull();
    expect(screen.getByRole('button', { name: /Nada en segundo plano/u })).toBeInTheDocument();
  });

  it('tells the window once while heavy work runs and once when it ends (S8 of D-1061)', async () => {
    const heard = vi.fn<(runs: boolean) => void>();
    const api = listing(MAIN_TASKS);
    render(withCore(api, <BackgroundWorkTools now={NOW} onHeavyWorkChange={heard} />));
    await waitFor(() => {
      expect(heard).toHaveBeenCalledWith(true);
    });

    api.answer('/desktop_shell/list_background_tasks', {
      outcome: 'done',
      answer: [nth(MAIN_TASKS, 0)],
    });
    api.announce(ShellList.BackgroundTasks);

    await waitFor(() => {
      expect(heard.mock.calls).toEqual([[true], [false]]);
    });
  });

  it('tells the window once, though the application hands a new listener at each render', async () => {
    const heard = vi.fn<(runs: boolean) => void>();
    const api = listing(MAIN_TASKS);
    // App writes the listener inline, so each render of the frame gives a new function.
    const tools = (): ReactNode =>
      withCore(
        api,
        <BackgroundWorkTools
          now={NOW}
          onHeavyWorkChange={(runs) => {
            heard(runs);
          }}
        />,
      );
    const { rerender } = render(tools());
    await waitFor(() => {
      expect(heard).toHaveBeenCalledWith(true);
    });

    rerender(tools());
    rerender(tools());
    api.announce(ShellList.BackgroundTasks);
    await waitFor(() => {
      expect(
        api.calls.filter((call) => call.path === '/desktop_shell/list_background_tasks'),
      ).toHaveLength(2);
    });

    expect(heard.mock.calls).toEqual([[true]]);
  });

  it('shows only the bell before a person has entered with her account', () => {
    const api = new FakeLocalApi();

    render(withCore(api, <BackgroundWorkTools />, null));

    expect(screen.queryByRole('button')).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Avisos' })).toHaveAttribute('href', '#/avisos');
    expect(screenCalls(api)).toEqual([]);
  });
});

describe('the dialog «Lo que PACHA está haciendo»', () => {
  it('lists every task with its state and its progress, and filters them by the chips', async () => {
    const dialog = await openDialog(listing(MAIN_TASKS));

    expect(within(dialog).getAllByRole('listitem')).toHaveLength(4);
    expect(
      within(dialog).getByRole('progressbar', { name: 'Subida de fotos' }),
    ).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole('radio', { name: 'Terminadas 2' }));

    const titles = within(dialog)
      .getAllByRole('heading', { level: 3 })
      .map((h) => h.textContent);
    expect(titles).toEqual(['Importación de una tarjeta', 'Sincronización']);
  });

  it('gives no line of a running task the role of a status, so no report of progress is spoken (WCAG 2.2)', async () => {
    const dialog = await openDialog(listing(MAIN_TASKS));

    expect(within(dialog).queryByRole('status')).toBeNull();
  });

  it('draws no bar under a task discarded whole, and keeps the bar of a cancelled download', async () => {
    const dismissedImport = aTask('00000000-0000-4000-8000-000000000053', {
      state: 'Cancelled',
      units_done: 211,
      units_total: 400,
      kept: '211',
    });
    const download = aTask('00000000-0000-4000-8000-000000000054', {
      kind: 'Download',
      state: 'Cancelled',
      units_done: 40,
      units_total: 120,
      kept: '40',
    });
    const dialog = await openDialog(listing([dismissedImport, download]));

    expect(within(dialog).getAllByRole('listitem')).toHaveLength(2);
    expect(within(dialog).getAllByRole('progressbar')).toHaveLength(1);
    expect(
      within(dialog).getByRole('progressbar', { name: 'Descarga de fotos' }),
    ).toBeInTheDocument();
  });

  it('keeps its filter when the person clicks the chosen chip again', async () => {
    const dialog = await openDialog(listing(MAIN_TASKS));
    const all = within(dialog).getByRole('radio', { name: 'Todas 4' });

    await userEvent.click(all);

    expect(all).toHaveAttribute('aria-checked', 'true');
    expect(within(dialog).getAllByRole('listitem')).toHaveLength(4);
  });

  it('cancels a task without a warning when the cancel throws nothing away (UC-50 V1)', async () => {
    const api = listing(MAIN_TASKS)
      .answer('/desktop_shell/get_cancel_warning', { outcome: 'done', answer: null })
      .answer('/desktop_shell/cancel_task', DONE_NOTHING);
    const dialog = await openDialog(api);

    await userEvent.click(
      within(dialog).getByRole('button', { name: 'Cancelar: Subida de fotos' }),
    );

    await waitFor(() => {
      expect(api.calls.map((call) => call.path)).toContain('/desktop_shell/cancel_task');
    });
    expect(api.calls.find((call) => call.path === '/desktop_shell/cancel_task')?.input).toEqual({
      member: MEMBER,
      task: MAIN_TASKS[2]?.task,
    });
    await waitFor(() => {
      expect(
        api.calls.filter((call) => call.path === '/desktop_shell/list_background_tasks'),
      ).toHaveLength(2);
    });
  });

  it('warns of the hours an evaluation throws away, and cancels only on the second word', async () => {
    const api = listing(CANCEL_TASKS)
      .answer('/desktop_shell/get_cancel_warning', {
        outcome: 'done',
        answer: { hours_thrown_away: 'PT14H' },
      })
      .answer('/desktop_shell/cancel_task', DONE_NOTHING);
    const dialog = await openDialog(api);

    await userEvent.click(within(dialog).getByRole('button', { name: 'Cancelar: Evaluación' }));
    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      'Si la cancelas, se pierden 14 horas de ejecuciones ya terminadas.',
    );
    // While the warning shows, only its two buttons decide, as case frame 398:88275 draws them.
    expect(
      within(dialog).queryByRole('button', { name: 'Cancelar: Evaluación' }),
    ).not.toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole('button', { name: 'Seguir con la evaluación' }));
    expect(within(dialog).queryByRole('alert')).not.toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole('button', { name: 'Cancelar: Evaluación' }));
    await userEvent.click(
      await within(dialog).findByRole('button', { name: 'Cancelar la evaluación' }),
    );

    await waitFor(() => {
      expect(api.calls.filter((call) => call.path === '/desktop_shell/cancel_task')).toHaveLength(
        1,
      );
    });
    // The warning leaves with the second word, so neither it nor its buttons stay behind.
    expect(within(dialog).queryByRole('alert')).not.toBeInTheDocument();
    expect(
      within(dialog).queryByRole('button', { name: 'Cancelar la evaluación' }),
    ).not.toBeInTheDocument();
  });

  it('cancels nothing when PACHA cannot read the warning of an evaluation (UC-50 V1.1)', async () => {
    for (const failure of [
      { outcome: 'core-unavailable' },
      { outcome: 'refused', refusal: { status: 404, body: { exception: 'UnknownIdentifier' } } },
    ] as const) {
      const api = listing(CANCEL_TASKS)
        .answer('/desktop_shell/get_cancel_warning', failure)
        .answer('/desktop_shell/cancel_task', DONE_NOTHING);
      const dialog = await openDialog(api);

      await userEvent.click(within(dialog).getByRole('button', { name: 'Cancelar: Evaluación' }));

      expect(await within(dialog).findByRole('alert')).toHaveTextContent(
        'PACHA no pudo hacerlo: no supo cuánto trabajo terminado se pierde, así que no canceló la tarea.',
      );
      expect(api.calls.map((call) => call.path)).not.toContain('/desktop_shell/cancel_task');
      expect(
        within(dialog).getByRole('button', { name: 'Cancelar: Evaluación' }),
      ).toBeInTheDocument();
      await waitFor(() => {
        expect(
          api.calls.filter((call) => call.path === '/desktop_shell/list_background_tasks'),
        ).toHaveLength(2);
      });
      cleanup();
    }
  });

  it('retries and dismisses a failed task, each through its own operation (UC-50 V2, V4)', async () => {
    const api = listing(FAILED_TASKS)
      .answer('/desktop_shell/retry_task', DONE_NOTHING)
      .answer('/desktop_shell/dismiss_task', DONE_NOTHING);
    const dialog = await openDialog(api);
    const download = nth(within(dialog).getAllByRole('listitem'), 0);

    await userEvent.click(
      within(download).getByRole('button', { name: 'Reintentar: Descarga de fotos' }),
    );
    await userEvent.click(
      within(download).getByRole('button', { name: 'Descartar: Descarga de fotos' }),
    );

    await waitFor(() => {
      expect(api.calls.map((call) => call.path)).toEqual(
        expect.arrayContaining(['/desktop_shell/retry_task', '/desktop_shell/dismiss_task']),
      );
    });
  });

  it('says that the act failed, with no cause the window cannot know, and clears it after an act that works', async () => {
    const api = listing(FAILED_TASKS).answer('/desktop_shell/retry_task', {
      outcome: 'refused',
      refusal: { status: 404, body: { exception: 'UnknownIdentifier' } },
    });
    const dialog = await openDialog(api);
    const retry = within(dialog).getByRole('button', {
      name: 'Reintentar: Importación de una tarjeta',
    });

    await userEvent.click(retry);
    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      'PACHA no pudo hacerlo. La lista muestra la tarea como está ahora.',
    );

    api.answer('/desktop_shell/retry_task', { outcome: 'core-unavailable' });
    await userEvent.click(retry);
    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      'PACHA no pudo hacerlo, porque no obtuvo respuesta. Inténtalo otra vez en un momento.',
    );

    api.answer('/desktop_shell/retry_task', DONE_NOTHING);
    await userEvent.click(retry);
    await waitFor(() => {
      expect(within(dialog).queryByRole('alert')).not.toBeInTheDocument();
    });
  });

  it('offers no act that the core did not offer (UC-50 V5)', async () => {
    const dialog = await openDialog(listing([{ ...CANCELLED_UPLOAD, offered: [] }]));
    const upload = nth(within(dialog).getAllByRole('listitem'), 0);

    expect(within(upload).queryByRole('button')).not.toBeInTheDocument();
    expect(within(upload).getByText('Cancelada')).toBeInTheDocument();
  });

  it('says that an accepted restart goes on with the next synchronisation, while the list still shows it cancelled (UC-50 V5.1)', async () => {
    const api = listing([CANCELLED_UPLOAD]).answer('/media/restart_photo_transfer', DONE_NOTHING);
    const dialog = await openDialog(api);

    await userEvent.click(
      within(dialog).getByRole('button', { name: 'Empezar otra vez: Subida de fotos' }),
    );

    expect(api.calls.find(({ path }) => path === '/media/restart_photo_transfer')?.input).toEqual({
      member: MEMBER,
      task: CANCELLED_UPLOAD.task,
    });
    // The core's next list is the same as before, as until the record of the restart arrives.
    await waitFor(() => {
      expect(
        api.calls.filter(({ path }) => path === '/desktop_shell/list_background_tasks'),
      ).toHaveLength(2);
    });
    expect(within(dialog).getByRole('status')).toHaveTextContent(
      /^Reserva Los Robles · sigue con la próxima sincronización · 2 de 6 completas$/u,
    );
    expect(within(dialog).queryByRole('button', { name: /Empezar otra vez/u })).toBeNull();
  });

  it.each([
    ['Cancel', 'Cancelar: Subida de fotos', '/desktop_shell/cancel_task'],
    ['Dismiss', 'Descartar: Subida de fotos', '/desktop_shell/dismiss_task'],
  ] as const)(
    'does not say that an upload goes on after «%s», and offers its restart (UC-50 V1.2, V4.2)',
    async (offered, button, path) => {
      const before: BackgroundTask = {
        ...CANCELLED_UPLOAD,
        state: offered === 'Cancel' ? 'Running' : 'Failed',
        daily_reminder: false,
        offered: [offered],
      };
      const api = listing([before])
        .answer('/desktop_shell/get_cancel_warning', { outcome: 'done', answer: null })
        .answer(path, DONE_NOTHING);
      const dialog = await openDialog(api);
      api.answer('/desktop_shell/list_background_tasks', {
        outcome: 'done',
        answer: [CANCELLED_UPLOAD],
      });

      await userEvent.click(within(dialog).getByRole('button', { name: button }));

      expect(
        await within(dialog).findByRole('button', { name: 'Empezar otra vez: Subida de fotos' }),
      ).toBeInTheDocument();
      expect(within(dialog).queryByText(/próxima sincronización/u)).toBeNull();
    },
  );

  it('keeps each accepted restart while it waits, so a second one brings back no button (UC-50 V5.1)', async () => {
    const second: BackgroundTask = {
      ...CANCELLED_UPLOAD,
      task: '00000000-0000-4000-8000-000000000052',
    };
    const api = listing([CANCELLED_UPLOAD, second]).answer(
      '/media/restart_photo_transfer',
      DONE_NOTHING,
    );
    const dialog = await openDialog(api);
    const restarts = (): HTMLElement[] =>
      within(dialog).queryAllByRole('button', { name: /Empezar otra vez/u });

    for (const left of [1, 0]) {
      await userEvent.click(nth(restarts(), 0));
      await waitFor(() => {
        expect(restarts()).toHaveLength(left);
      });
    }

    expect(within(dialog).getAllByText(/sigue con la próxima sincronización/u)).toHaveLength(2);
  });

  it('offers the restart again once the transfer ran and was cancelled a second time (UC-50 V5.1)', async () => {
    const api = listing([CANCELLED_UPLOAD]).answer('/media/restart_photo_transfer', DONE_NOTHING);
    const dialog = await openDialog(api);
    await userEvent.click(within(dialog).getByRole('button', { name: /Empezar otra vez/u }));

    api.answer('/desktop_shell/list_background_tasks', {
      outcome: 'done',
      answer: [{ ...CANCELLED_UPLOAD, state: 'Running', daily_reminder: false, offered: [] }],
    });
    act(() => {
      api.announce(ShellList.BackgroundTasks);
    });
    const upload = nth(within(dialog).getAllByRole('listitem'), 0);
    expect(await within(upload).findByText('En curso')).toBeInTheDocument();
    api.answer('/desktop_shell/list_background_tasks', {
      outcome: 'done',
      answer: [CANCELLED_UPLOAD],
    });
    act(() => {
      api.announce(ShellList.BackgroundTasks);
    });

    expect(
      await within(dialog).findByRole('button', { name: /Empezar otra vez/u }),
    ).toBeInTheDocument();
    expect(within(dialog).queryByText(/próxima sincronización/u)).toBeNull();
  });

  it('sends the restart once while the core has not answered it', async () => {
    const api = new HoldingLocalApi().answer('/desktop_shell/list_background_tasks', {
      outcome: 'done',
      answer: [CANCELLED_UPLOAD],
    });
    api.holds = '/media/restart_photo_transfer';
    const dialog = await openDialog(api);
    const startAgain = within(dialog).getByRole('button', { name: /Empezar otra vez/u });

    await userEvent.click(startAgain);
    await userEvent.click(startAgain);

    expect(startAgain).toHaveAttribute('aria-busy', 'true');
    expect(api.calls.filter(({ path }) => path === '/media/restart_photo_transfer')).toHaveLength(
      1,
    );
  });

  it('shows the band of a failed act when the core refuses to start a transfer again', async () => {
    const api = listing([CANCELLED_UPLOAD]).answer('/media/restart_photo_transfer', {
      outcome: 'refused',
      refusal: { status: 404, body: { exception: 'UnknownIdentifier' } },
    });
    const dialog = await openDialog(api);

    await userEvent.click(within(dialog).getByRole('button', { name: /Empezar otra vez/u }));

    expect(await within(dialog).findByRole('alert')).toHaveTextContent('PACHA no pudo hacerlo.');
    expect(within(dialog).getByRole('button', { name: /Empezar otra vez/u })).toBeInTheDocument();
    expect(within(dialog).queryByText(/próxima sincronización/u)).toBeNull();
  });

  it('draws a cancelled task grey and without a dot, work under way amber, a finished one green', async () => {
    const dialog = await openDialog(listing([...CANCEL_TASKS, ...MAIN_TASKS]));
    const badgeOf = (index: number): HTMLElement => {
      const badge = nth(within(dialog).getAllByRole('listitem'), index).querySelector('.badge');
      if (!(badge instanceof HTMLElement)) {
        throw new Error('The task has no badge.');
      }
      return badge;
    };

    for (const cancelled of [0, 2, 4]) {
      expect(badgeOf(cancelled)).toHaveClass('badge--neutral');
      expect(badgeOf(cancelled).querySelector('.badge__dot')).toBeNull();
    }
    expect(badgeOf(1)).toHaveClass('badge--warning');
    expect(badgeOf(5)).toHaveClass('badge--success');
  });

  it('says that the core does not answer yet, and closes with «Cerrar»', async () => {
    const dialog = await openDialog(new FakeLocalApi());

    expect(within(dialog).getByText(/PACHA todavía no responde/u)).toBeInTheDocument();
    await userEvent.click(nth(within(dialog).getAllByRole('button', { name: 'Cerrar' }), 0));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Nada en segundo plano/u })).toHaveFocus();
  });

  it('says that the list is empty under a chip without tasks', async () => {
    const dialog = await openDialog(listing(MAIN_TASKS));

    await userEvent.click(within(dialog).getByRole('radio', { name: 'Fallidas 0' }));

    expect(within(dialog).getByText('No hay tareas en esta lista.')).toBeInTheDocument();
  });
});

describe('the notices screen', () => {
  function notices(): FakeLocalApi {
    return new FakeLocalApi()
      .answer('/desktop_shell/list_notices', { outcome: 'done', answer: [...NOTICES] })
      .answer('/desktop_shell/mark_notices_read', DONE_NOTHING);
  }

  it('shows the unread notices first and asks the core for them alone (UC-51 V2)', async () => {
    const api = notices();

    render(withCore(api, <NoticesScreen now={NOW} />));

    expect(await screen.findByRole('heading', { level: 2, name: 'Hoy' })).toBeInTheDocument();
    expect(screenCalls(api)[0]?.input).toEqual({ member: MEMBER, filter: 'Unread' });
    expect(screen.getByRole('radio', { name: 'Solo sin leer' })).toHaveAttribute(
      'aria-checked',
      'true',
    );
  });

  it('words a notice of the check of the cloud store in Spanish (UC-10 E24)', async () => {
    const planted = {
      ...aNotice('00000000-0000-4000-8000-000000000301', 'x', NOW),
      kind: 'UnimportedFile' as const,
      text: '{"folder":"SharedFolder","name":"puma.jpg","problem":"Planted"}',
    };
    const api = new FakeLocalApi().answer('/desktop_shell/list_notices', {
      outcome: 'done',
      answer: [planted],
    });
    const words =
      'Ninguna importación nombra el archivo puma.jpg, que está en la carpeta compartida. PACHA lo ignora y lo deja allí.';

    render(withCore(api, <NoticesScreen now={NOW} />));

    expect(await screen.findByText(words)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: `Marcar como leído: ${words}` })).toBeInTheDocument();
  });

  it('marks one notice read through the core, and reads the list again', async () => {
    const api = notices();
    render(withCore(api, <NoticesScreen now={NOW} />));

    await userEvent.click(
      await screen.findByRole('button', { name: /Marcar como leído: Las fotos de tu lote/u }),
    );

    await waitFor(() => {
      expect(
        api.calls.find((call) => call.path === '/desktop_shell/mark_notices_read')?.input,
      ).toEqual({
        member: MEMBER,
        notices: [NOTICES[0]?.notice],
      });
    });
    await waitFor(() => {
      expect(api.calls.filter((call) => call.path === '/desktop_shell/list_notices')).toHaveLength(
        2,
      );
    });
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('marks every unread notice with one button, and only the unread ones', async () => {
    const api = notices();
    render(withCore(api, <NoticesScreen now={NOW} />));

    await userEvent.click(await screen.findByRole('button', { name: 'Marcar todo como leído' }));

    await waitFor(() => {
      expect(
        api.calls.find((call) => call.path === '/desktop_shell/mark_notices_read')?.input,
      ).toEqual({
        member: MEMBER,
        notices: [NOTICES[0]?.notice, NOTICES[1]?.notice],
      });
    });
  });

  it('asks for every notice under «Todos» and shows a read one as read', async () => {
    const api = notices();
    render(withCore(api, <NoticesScreen now={NOW} />));

    await userEvent.click(await screen.findByRole('radio', { name: 'Todos' }));

    await waitFor(() => {
      expect(screenCalls(api).at(-1)?.input).toEqual({ member: MEMBER, filter: 'All' });
    });
    expect(screen.getByText('Leído')).toBeInTheDocument();
  });

  it('says when the mark fails, clears it after a mark that works, and says when nothing waits or no core answers', async () => {
    const refusing = new FakeLocalApi()
      .answer('/desktop_shell/list_notices', { outcome: 'done', answer: [...NOTICES] })
      .answer('/desktop_shell/mark_notices_read', { outcome: 'core-unavailable' });
    const { unmount } = render(withCore(refusing, <NoticesScreen now={NOW} />));
    const markAll = await screen.findByRole('button', { name: 'Marcar todo como leído' });
    await userEvent.click(markAll);
    expect(await screen.findByRole('alert')).toHaveTextContent('PACHA no pudo marcar los avisos.');
    refusing.answer('/desktop_shell/mark_notices_read', DONE_NOTHING);
    await userEvent.click(markAll);
    await waitFor(() => {
      expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    });
    unmount();

    const empty = new FakeLocalApi().answer('/desktop_shell/list_notices', {
      outcome: 'done',
      answer: [],
    });
    const second = render(withCore(empty, <NoticesScreen now={NOW} />));
    expect(await screen.findByText('No tienes avisos sin leer.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Marcar todo como leído' })).toBeDisabled();
    second.unmount();

    render(withCore(new FakeLocalApi(), <NoticesScreen now={NOW} />));
    expect(await screen.findByText(/Tus avisos aparecen en cuanto el núcleo/u)).toBeInTheDocument();
  });

  it('asks the person to enter with her account before it reads anything', () => {
    const api = new FakeLocalApi();

    render(withCore(api, <NoticesScreen now={NOW} />, null));

    expect(screen.getByText(/cuando entres con tu cuenta/u)).toBeInTheDocument();
    expect(screenCalls(api)).toEqual([]);
  });

  it('reads the notices again when the core announces new ones', async () => {
    const api = notices();
    render(withCore(api, <NoticesScreen now={NOW} />));
    await screen.findByRole('heading', { level: 2, name: 'Hoy' });

    api.announce(ShellList.Notices);

    await waitFor(() => {
      expect(api.calls.filter((call) => call.path === '/desktop_shell/list_notices')).toHaveLength(
        2,
      );
    });
  });
});
