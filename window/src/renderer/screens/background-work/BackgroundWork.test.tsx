import { cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { ReactNode } from 'react';
import { describe, expect, it, vi } from 'vitest';

import { CurrentPersonProvider, type PersonId } from '../../api/current-person.tsx';
import { FakeLocalApi } from '../../api/fake-local-api.ts';
import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import { SIGNED_IN_PATH } from '../../api/sign-in-fixtures.ts';
import { SignInProvider } from '../../api/sign-in.tsx';
import { ShellList } from '../../../shared/api/shell-lists.ts';
import { BackgroundWorkTools } from './BackgroundWorkTools.tsx';
import {
  aNotice,
  aTask,
  CANCEL_TASKS,
  FAILED_TASKS,
  MAIN_TASKS,
  MEMBER,
  NOTICES,
  NOW,
  nth,
} from './fixtures.ts';
import { NoticesScreen } from './NoticesScreen.tsx';
import type { BackgroundTask } from './task-view.ts';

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

// The calls of the screen itself: the sign-in's read of the person is the frame's.
function screenCalls(api: FakeLocalApi): FakeLocalApi['calls'] {
  return api.calls.filter((call) => call.path !== SIGNED_IN_PATH);
}

async function openDialog(api: FakeLocalApi): Promise<HTMLElement> {
  render(withCore(api, <BackgroundWorkTools now={NOW} />));
  await userEvent.click(
    await screen.findByRole('button', { name: /Ejecutando el modelo|Nada|Importando|Descarga/u }),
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

  it('offers no act that the core did not offer, such as starting an upload again (UC-50 V5)', async () => {
    const dialog = await openDialog(listing(FAILED_TASKS));
    const upload = nth(within(dialog).getAllByRole('listitem'), 2);

    expect(within(upload).queryByRole('button')).not.toBeInTheDocument();
    expect(within(upload).getByText('Cancelada')).toBeInTheDocument();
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
