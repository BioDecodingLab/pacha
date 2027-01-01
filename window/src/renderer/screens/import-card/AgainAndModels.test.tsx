import { act, cleanup, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { ShellList } from '../../../shared/api/shell-lists.ts';
import { CurrentPersonProvider } from '../../api/current-person.tsx';
import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import {
  CallOutcome,
  type LocalApi,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import {
  anotherVisitPreview,
  AUTHOR,
  CHANGED_SEQUENCES,
  COORDINATOR,
  HoldingLocalApi,
  done,
  FOLDER,
  IN_OTHER_DEPLOYMENT,
  importTaskOf,
  mainFlowApi,
  MODEL_RESULT,
  NEXT_REVISION,
  previewOf,
  RECORDED_ELSEWHERE,
  RECORDED_HERE,
  REPEATED_RESULT,
  resultOf,
} from './fixtures.ts';
import { ImportCardScreen } from './ImportCardScreen.tsx';
import { EveryPart } from '../../testing/every-part.tsx';
import { tabStops } from '../../testing/tab-stops.ts';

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

type User = ReturnType<typeof userEvent.setup>;

async function readTheCard(api: LocalApi, { everyPart = true } = {}): Promise<User> {
  render(
    <CurrentPersonProvider person={COORDINATOR}>
      <LocalApiProvider api={api}>
        <ImportCardScreen />
      </LocalApiProvider>
    </CurrentPersonProvider>,
    everyPart ? { wrapper: EveryPart } : undefined,
  );
  const user = userEvent.setup();
  await user.type(screen.getByRole('textbox', { name: 'Carpeta de la tarjeta' }), FOLDER);
  await user.click(screen.getByRole('button', { name: 'Leer la tarjeta' }));
  await screen.findByRole('heading', { name: 'Lo que PACHA leyó antes de copiar' });
  return user;
}

async function importTheCard(api: LocalApi, options = {}): Promise<User> {
  const user = await readTheCard(api, options);
  await user.click(screen.getByRole('button', { name: 'Importar y verificar' }));
  await screen.findByRole('button', { name: 'Importar otra tarjeta' });
  return user;
}

async function readWithModels(api: FakeLocalApi): Promise<User> {
  const user = await importTheCard(api);
  await user.click(screen.getByRole('button', { name: 'Analizar solo con los modelos' }));
  return user;
}

function inputsOf(api: FakeLocalApi, path: string): unknown[] {
  return api.calls.filter((call) => call.path === path).map((call) => call.input);
}

const TASK = resultOf().classification.task;

// Starts the copy of the card in hand and lets one reading name its task, which the cancel needs.
async function startTheCopy(user: User, api: HoldingLocalApi): Promise<void> {
  await user.click(screen.getByRole('button', { name: 'Importar y verificar' }));
  act(() => {
    api.fake.announce(ShellList.BackgroundTasks);
  });
  await vi.waitFor(() => {
    expect(screen.getByRole('button', { name: 'Cancelar la importación' })).toBeEnabled();
  });
}

async function letTheCopyAnswer(api: HoldingLocalApi): Promise<void> {
  await act(async () => {
    api.release();
    await Promise.resolve();
  });
}

// Cancels the copy of the card in hand and lets import_card answer. The task then ends cancelled,
// and `atCancel` changes what the core answers from the cancel on.
async function cancelTheCopy(
  user: User,
  api: HoldingLocalApi,
  atCancel: () => void = () => undefined,
): Promise<void> {
  await startTheCopy(user, api);
  await user.click(screen.getByRole('button', { name: 'Cancelar la importación' }));
  api.fake.answer('/desktop_shell/get_background_task', done(importTaskOf('Cancelled')));
  atCancel();
  await letTheCopyAnswer(api);
}

// A core that cannot read the name of any person but the author of the fixtures.
class OneNameUnread implements LocalApi {
  readonly #fake: FakeLocalApi;

  constructor(fake: FakeLocalApi) {
    this.#fake = fake;
  }

  call<P extends OperationPath>(path: P, input: OperationInput<P>): Promise<OperationResult<P>> {
    const answer = this.#fake.call(path, input);
    const unread =
      path === '/synchronisation/get_person' && (input as { person: string }).person !== AUTHOR;
    return unread ? Promise.resolve({ outcome: CallOutcome.CoreUnavailable }) : answer;
  }

  onListChanged(listener: Parameters<LocalApi['onListChanged']>[0]): () => void {
    return this.#fake.onListChanged(listener);
  }
}

// A core whose copy it holds, which also holds one reading of the figures until the test lets it
// end, as a slow answer does.
class HeldReading implements LocalApi {
  holdsNext = false;
  readonly #core: HoldingLocalApi;
  #held: (() => void) | undefined;

  constructor(core: HoldingLocalApi) {
    this.#core = core;
  }

  call<P extends OperationPath>(path: P, input: OperationInput<P>): Promise<OperationResult<P>> {
    const answer = this.#core.call(path, input);
    if (path !== '/media/get_card_import_result' || !this.holdsNext) {
      return answer;
    }
    this.holdsNext = false;
    return new Promise((resolve) => {
      this.#held = () => {
        resolve(answer);
      };
    });
  }

  onListChanged(listener: Parameters<LocalApi['onListChanged']>[0]): () => void {
    return this.#core.onListChanged(listener);
  }

  release(): void {
    this.#held?.();
  }
}

// A card that PACHA holds in part: 2 363 of its files are recorded already.
const known = (): FakeLocalApi =>
  mainFlowApi(previewOf({ files_already_imported: 2363 })).answer(
    '/media/list_files_in_other_deployment',
    done(RECORDED_HERE),
  );

const refused = (status: number) =>
  ({
    outcome: CallOutcome.Refused,
    refusal: { status, body: { exception: 'CoreFault' } },
  }) as never;

describe('a card given again (UC-14 V1)', () => {
  it('lists at step 2 the files that PACHA copies again, with how each copy ended', async () => {
    const api = known();

    await readTheCard(api);

    const card = screen.getByRole('region', { name: 'Archivos que fallaron o faltan' });
    expect(within(card).getByText('ST03_R4 · 7 archivos')).toBeVisible();
    expect(card).toHaveTextContent('Fallaron su verificación2');
    expect(card).toHaveTextContent('Nunca se copiaron5');
    expect(within(card).getByText('06000005.JPG')).toBeVisible();
    expect(within(card).queryByText('06000006.JPG')).toBeNull();
    expect(within(card).getByText('y 2 más')).toBeVisible();
    expect(screen.getByText(/PACHA copia 7 archivos que faltan o fallaron/)).toBeVisible();
    expect(inputsOf(api, '/media/list_files_to_copy_again')).toEqual([
      { coordinator: COORDINATOR, card_folder: FOLDER },
    ]);
  });

  it('keeps the list when it reads the same card again', async () => {
    const api = known();
    const user = await readTheCard(api);

    await user.click(screen.getByRole('button', { name: 'Usar 60\u00a0s' }));
    await vi.waitFor(() => {
      expect(inputsOf(api, '/media/get_card_import_preview')).toHaveLength(2);
      expect(screen.getByRole('button', { name: 'Importar y verificar' })).toBeEnabled();
    });

    expect(inputsOf(api, '/media/list_files_to_copy_again')).toHaveLength(1);
    expect(screen.getByRole('region', { name: 'Archivos que fallaron o faltan' })).toBeVisible();
  });

  it('takes no card whose recorded files sit in another deployment as given again (E11)', async () => {
    const api = mainFlowApi(previewOf({ files_already_imported: 120 })).answer(
      '/media/list_files_in_other_deployment',
      done(IN_OTHER_DEPLOYMENT),
    );
    const copying = new HoldingLocalApi(api);
    const user = await readTheCard(copying);

    expect(inputsOf(api, '/media/list_files_to_copy_again')).toEqual([]);
    await user.click(screen.getByRole('button', { name: 'Dejarlas fuera' }));
    await user.click(screen.getByRole('button', { name: 'Importar y verificar' }));
    act(() => {
      api.announce(ShellList.BackgroundTasks);
    });
    await vi.waitFor(() => {
      expect(screen.getByRole('button', { name: 'Cancelar la importación' })).toBeEnabled();
    });
    await user.click(screen.getByRole('button', { name: 'Cancelar la importación' }));
    api.answer('/desktop_shell/get_background_task', done(importTaskOf('Cancelled')));
    await act(async () => {
      copying.release();
      await Promise.resolve();
    });

    expect(
      await screen.findByRole('heading', { name: 'PACHA descartó la tarjeta entera' }),
    ).toBeVisible();
  });

  it('reads the list once she chooses the visit under whose deployment the card sits', async () => {
    const api = mainFlowApi(anotherVisitPreview({ files_already_imported: 1 })).answer(
      '/media/list_files_in_other_deployment',
      done(RECORDED_HERE.map((file) => ({ ...file, deployment: NEXT_REVISION.deployment }))),
    );
    const user = await readTheCard(api);
    expect(inputsOf(api, '/media/list_files_to_copy_again')).toEqual([]);

    await user.click(screen.getByRole('button', { name: /^5 dic 2025 Revisión/u }));

    expect(
      await screen.findByRole('region', { name: 'Archivos que fallaron o faltan' }),
    ).toBeVisible();
  });

  it('asks for no list on a card that PACHA holds nothing of', async () => {
    const api = mainFlowApi();

    await readTheCard(api);

    expect(inputsOf(api, '/media/list_files_to_copy_again')).toEqual([]);
    expect(screen.queryByRole('region', { name: 'Archivos que fallaron o faltan' })).toBeNull();
  });

  it('stays at step 1 with the reason when the list cannot be read', async () => {
    const api = known().answer('/media/list_files_to_copy_again', refused(403));
    render(
      <CurrentPersonProvider person={COORDINATOR}>
        <LocalApiProvider api={api}>
          <ImportCardScreen />
        </LocalApiProvider>
      </CurrentPersonProvider>,
    );
    const user = userEvent.setup();

    await user.type(screen.getByRole('textbox', { name: 'Carpeta de la tarjeta' }), FOLDER);
    await user.click(screen.getByRole('button', { name: 'Leer la tarjeta' }));

    expect(await screen.findByRole('alert')).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Importar y verificar' })).toBeNull();
  });

  it('says what the second import replaced and names the sequences it changed', async () => {
    const api = known().answer('/media/get_card_import_result', done(REPEATED_RESULT));

    await importTheCard(api);

    expect(
      screen.getByRole('heading', { name: 'Tarjeta ST03_R4 importada otra vez' }),
    ).toBeVisible();
    expect(
      screen.getByText('37 archivos reemplazados y 12 añadidos; ningún registro se duplicó.'),
    ).toBeVisible();
    const card = await screen.findByRole('region', { name: 'Secuencias que cambiaron' });
    expect(card).toHaveTextContent('Los modelos vuelven a clasificar 3 secuencias');
    expect(card).toHaveTextContent('2 secuencias ganaron o cambiaron fotos y 1 es nueva.');
    expect(await within(card).findByText(/avisa a quien respondió \(Nadia\) y a la/)).toBeVisible();
    // The run that the result names covers one part of the card, so its card gives no count.
    const models = screen.getByRole('region', {
      name: 'Los modelos vuelven a clasificar las secuencias que cambiaron',
    });
    expect(models).not.toHaveTextContent('702');
    expect(card).toHaveTextContent('La que tiene respuestas pasa a las personas expertas');
    const items = within(card).getAllByRole('listitem');
    expect(items.map((item) => item.textContent)).toEqual([
      'Secuencia 1 · ganó o cambió fotos · con respuestas',
      'Secuencia 2 · ganó o cambió fotos',
      'Secuencia 3 · nueva',
    ]);
    expect(within(card).getByRole('link', { name: 'Secuencia 3' })).toHaveAttribute(
      'href',
      '#/secuencias/33333333-3333-4333-8333-333333333333',
    );
    expect(inputsOf(api, '/media/list_changed_sequences')).toEqual([
      { coordinator: COORDINATOR, card_label: FOLDER, visit: resultOf().visit.visit },
    ]);
    expect(inputsOf(api, '/synchronisation/get_person')).toEqual([
      { coordinator: COORDINATOR, person: AUTHOR },
    ]);
  });

  it('writes one file in the singular and names no author before the name arrives', async () => {
    const api = known()
      .answer(
        '/media/get_card_import_result',
        done(resultOf({ replaced_files: 1, added_files: 1 })),
      )
      .answer('/synchronisation/get_person', refused(403));

    await importTheCard(api);

    expect(
      screen.getByText('1 archivo reemplazado y 1 añadido; ningún registro se duplicó.'),
    ).toBeVisible();
    expect(await screen.findByText(/avisa a quien respondió y a la coordinación/)).toBeVisible();
  });

  it('names no author while one of two names cannot be read', async () => {
    const [answered, ...others] = CHANGED_SEQUENCES as [
      (typeof CHANGED_SEQUENCES)[number],
      ...typeof CHANGED_SEQUENCES,
    ];
    const api = known()
      .answer('/media/get_card_import_result', done(REPEATED_RESULT))
      .answer(
        '/media/list_changed_sequences',
        done([{ ...answered, authors: [AUTHOR, 'another-author'] }, ...others]),
      );

    await importTheCard(new OneNameUnread(api));
    await vi.waitFor(() => {
      expect(inputsOf(api, '/synchronisation/get_person')).toContainEqual({
        coordinator: COORDINATOR,
        person: 'another-author',
      });
    });
    await act(() => new Promise((resolve) => setTimeout(resolve, 0)));

    expect(screen.getByText(/avisa a sus autores y a la coordinación/)).toBeVisible();
  });

  it('speaks of no expert when no changed sequence carries answers', async () => {
    const api = known()
      .answer('/media/get_card_import_result', done(REPEATED_RESULT))
      .answer(
        '/media/list_changed_sequences',
        done(CHANGED_SEQUENCES.filter((sequence) => !sequence.carries_answers)),
      );

    await importTheCard(api);

    const card = await screen.findByRole('region', { name: 'Secuencias que cambiaron' });
    expect(card).not.toHaveTextContent('personas expertas');
  });

  it('names no run of the models where the organisation has none', async () => {
    const { classification } = resultOf();
    const api = known().answer(
      '/media/get_card_import_result',
      done({ ...REPEATED_RESULT, classification: { ...classification, models: [] } }),
    );

    await importTheCard(api);

    await screen.findByRole('region', { name: 'Secuencias que cambiaron' });
    expect(document.body).not.toHaveTextContent('vuelven a clasificar');
  });

  it('says that it could not read the changed sequences', async () => {
    const api = known()
      .answer('/media/get_card_import_result', done(REPEATED_RESULT))
      .answer('/media/list_changed_sequences', refused(500));

    await importTheCard(api);

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'PACHA no pudo leer las secuencias que cambiaron.',
    );
  });

  it('reads no changed sequences after a first import', async () => {
    const api = mainFlowApi();

    await importTheCard(api);

    expect(screen.getByRole('heading', { name: 'Tarjeta ST03_R4 importada' })).toBeVisible();
    expect(inputsOf(api, '/media/list_changed_sequences')).toEqual([]);
  });
});

describe('the cancel of a copy (UC-14 V15)', () => {
  it.each([
    [
      'while it copied the new files',
      done(resultOf()),
      'no conserva ningún archivo nuevo.*anteriores se quedan\\.$',
    ],
    [
      'while it copied the failed files again',
      done(REPEATED_RESULT),
      'conserva 12 archivos.*anteriores se quedan, también los que PACHA volvió a copiar ahora',
    ],
    [
      'with a result that cannot be read',
      refused(500),
      'no pudo comprobar.*anteriores se quedan\\.$',
    ],
  ])('says what a second import kept when she cancelled %s', async (_, result, kept) => {
    const fake = known();
    const api = new HoldingLocalApi(fake);
    const user = await readTheCard(api);

    await cancelTheCopy(user, api, () => {
      fake.answer('/media/get_card_import_result', result);
    });

    expect(
      await screen.findByRole('heading', { name: 'PACHA conserva lo importado antes' }),
    ).toBeVisible();
    expect(screen.getByText(new RegExp(kept, 'u'))).toBeVisible();
    expect(screen.getByText(/copia lo que falte o haya fallado/)).toBeVisible();
    expect(screen.getByText('Cancelada durante la copia.')).toBeVisible();
    expect(screen.queryByRole('progressbar')).toBeNull();
  });

  it.each([
    ['recorded files of the card', done(RECORDED_ELSEWHERE)],
    ['cannot be asked about', refused(500)],
  ])('discards no card whole when another computer %s (E16.1)', async (_, elsewhere) => {
    const fake = mainFlowApi()
      .answer('/media/get_card_import_result', done(resultOf({ media_copied: 1206 })))
      .answer('/media/list_files_recorded_by_other_import', elsewhere);
    const api = new HoldingLocalApi(fake);
    const user = await readTheCard(api);

    await cancelTheCopy(user, api);

    expect(
      await screen.findByRole('heading', { name: 'PACHA quitó lo que copió esta computadora' }),
    ).toBeVisible();
    expect(
      screen.getByText(/otra computadora haya registrado de la tarjeta se queda/),
    ).toBeVisible();
    expect(screen.getByText(/copia lo que falte o haya fallado/)).toBeVisible();
    expect(screen.getByText('Cancelada durante la copia.')).toBeVisible();
    expect(screen.queryByRole('progressbar')).toBeNull();
  });

  it('waits for the task to end when the answer of a cancelled copy is lost', async () => {
    const fake = mainFlowApi().answer('/media/import_card', {
      outcome: CallOutcome.CoreUnavailable,
    });
    const api = new HoldingLocalApi(fake);
    const user = await readTheCard(api);
    const discarded = { name: 'PACHA descartó la tarjeta entera' };

    await cancelTheCopy(user, api, () => {
      fake.answer('/desktop_shell/get_background_task', done(importTaskOf('Stopping')));
    });
    expect(screen.queryByRole('heading', discarded)).toBeNull();
    fake.answer('/desktop_shell/get_background_task', done(importTaskOf('Cancelled')));
    act(() => {
      fake.announce(ShellList.BackgroundTasks);
    });

    expect(await screen.findByRole('heading', discarded)).toBeVisible();
  });

  it('keeps the earlier files of the deployment she chose, not of the one PACHA found', async () => {
    const fake = mainFlowApi(anotherVisitPreview({ files_already_imported: 1 })).answer(
      '/media/list_files_in_other_deployment',
      done(RECORDED_HERE.map((file) => ({ ...file, deployment: NEXT_REVISION.deployment }))),
    );
    const api = new HoldingLocalApi(fake);
    const user = await readTheCard(api);
    await user.click(screen.getByRole('button', { name: /^5 dic 2025 Revisión/u }));
    await screen.findByRole('region', { name: 'Archivos que fallaron o faltan' });

    await cancelTheCopy(user, api);

    expect(
      await screen.findByRole('heading', { name: 'PACHA conserva lo importado antes' }),
    ).toBeVisible();
  });

  it('shows the imported card when her cancel arrived after the last file', async () => {
    const api = new HoldingLocalApi(mainFlowApi());
    const user = await readTheCard(api);

    await cancelTheCopy(user, api, () => {
      api.fake.answer('/desktop_shell/get_background_task', done(importTaskOf('Finished')));
    });

    expect(await screen.findByRole('heading', { name: 'Tarjeta ST03_R4 importada' })).toBeVisible();
  });

  it('says that the copy was cancelled when she cancels it in the background work', async () => {
    const api = new HoldingLocalApi(mainFlowApi());
    const user = await readTheCard(api);
    await startTheCopy(user, api);
    api.fake.answer('/desktop_shell/get_background_task', done(importTaskOf('Cancelled')));

    await letTheCopyAnswer(api);

    expect(
      await screen.findByRole('heading', { name: 'PACHA descartó la tarjeta entera' }),
    ).toBeVisible();
  });

  it('says that the copy was cancelled when its answer is lost after the discard', async () => {
    const fake = mainFlowApi().answer('/media/import_card', {
      outcome: CallOutcome.CoreUnavailable,
    });
    const api = new HoldingLocalApi(fake);
    const user = await readTheCard(api);
    await startTheCopy(user, api);
    // The core discards the card before the answer is lost, so no reading gives its figures.
    fake
      .answer('/media/get_card_import_result', refused(404))
      .answer('/desktop_shell/get_background_task', done(importTaskOf('Cancelled')));

    await letTheCopyAnswer(api);

    expect(
      await screen.findByRole('heading', { name: 'PACHA descartó la tarjeta entera' }),
    ).toBeVisible();
  });

  it('lets a late reading of a cancelled copy change nothing of the next one', async () => {
    const fake = mainFlowApi()
      .answer('/media/import_card', { outcome: CallOutcome.CoreUnavailable })
      .answer(
        '/media/get_card_import_result',
        done(resultOf({ media_recorded: 1206, media_copied: 1150 })),
      );
    const core = new HoldingLocalApi(fake);
    const api = new HeldReading(core);
    const user = await readTheCard(api);
    await user.click(screen.getByRole('button', { name: 'Importar y verificar' }));
    await letTheCopyAnswer(core);
    await screen.findByText('1 206 / 2 412');
    fake.answer('/desktop_shell/get_background_task', done(importTaskOf('Cancelled')));
    // Two changes of the background work start two readings, and the first one answers late.
    api.holdsNext = true;
    act(() => {
      fake.announce(ShellList.BackgroundTasks);
      fake.announce(ShellList.BackgroundTasks);
    });
    await user.click(await screen.findByRole('button', { name: 'Importar otra tarjeta' }));
    fake.answer('/media/import_card', done(undefined));
    await user.type(screen.getByRole('textbox', { name: 'Carpeta de la tarjeta' }), FOLDER);
    await user.click(screen.getByRole('button', { name: 'Leer la tarjeta' }));
    await user.click(await screen.findByRole('button', { name: 'Importar y verificar' }));

    await act(async () => {
      api.release();
      await new Promise((resolve) => setTimeout(resolve));
    });

    expect(screen.getByRole('heading', { name: 'Importando ST03_R4' })).toBeVisible();
    await letTheCopyAnswer(core);
    expect(await screen.findByRole('heading', { name: 'Tarjeta ST03_R4 importada' })).toBeVisible();
  });

  it('counts the files of the reading before the cancel, then returns to the cards', async () => {
    const fake = mainFlowApi().answer(
      '/media/get_card_import_result',
      done(resultOf({ media_copied: 900 })),
    );
    const api = new HoldingLocalApi(fake);
    const user = await readTheCard(api);
    await user.click(screen.getByRole('button', { name: 'Importar y verificar' }));
    act(() => {
      fake.announce(ShellList.BackgroundTasks);
    });
    await screen.findByText('900 / 2 412');
    await user.click(screen.getByRole('button', { name: 'Cancelar la importación' }));
    // A reading after the cancel, of a card the core already discards, says nothing.
    fake
      .answer('/media/get_card_import_result', done(resultOf({ media_copied: 0 })))
      .answer('/desktop_shell/get_background_task', done(importTaskOf('Cancelled')));
    await act(async () => {
      fake.announce(ShellList.BackgroundTasks);
      await Promise.resolve();
    });
    await act(async () => {
      api.release();
      await Promise.resolve();
    });

    expect(await screen.findByText('Cancelada en el archivo 900 de 2 412.')).toBeVisible();
    await user.click(screen.getByRole('button', { name: 'Importar otra tarjeta' }));
    expect(screen.getByRole('textbox', { name: 'Carpeta de la tarjeta' })).toHaveValue('');
  });
});

describe('the count of the next card (UC-14 V15)', () => {
  it('carries no count over from the copy before', async () => {
    const fake = mainFlowApi().answer(
      '/media/get_card_import_result',
      done(resultOf({ media_copied: 900 })),
    );
    const api = new HoldingLocalApi(fake);
    const user = await readTheCard(api);
    const cancelTheCopy = async (): Promise<void> => {
      await user.click(screen.getByRole('button', { name: 'Importar y verificar' }));
      act(() => {
        fake.announce(ShellList.BackgroundTasks);
      });
      await vi.waitFor(() => {
        expect(screen.getByRole('button', { name: 'Cancelar la importación' })).toBeEnabled();
      });
      await user.click(screen.getByRole('button', { name: 'Cancelar la importación' }));
      fake.answer('/desktop_shell/get_background_task', done(importTaskOf('Cancelled')));
      await act(async () => {
        api.release();
        await Promise.resolve();
      });
      await screen.findByRole('button', { name: 'Importar otra tarjeta' });
    };
    await cancelTheCopy();
    await user.click(screen.getByRole('button', { name: 'Importar otra tarjeta' }));
    await user.type(screen.getByRole('textbox', { name: 'Carpeta de la tarjeta' }), FOLDER);
    await user.click(screen.getByRole('button', { name: 'Leer la tarjeta' }));
    await screen.findByRole('heading', { name: 'Lo que PACHA leyó antes de copiar' });
    // The next card's readings name its task but no file yet.
    fake.answer('/media/get_card_import_result', done(resultOf({ media_copied: 0 })));

    await cancelTheCopy();

    expect(screen.getByText('Cancelada durante la copia.')).toBeVisible();
  });

  it('asks nothing about the task of the copy before', async () => {
    const api = new HoldingLocalApi(mainFlowApi());
    const user = await readTheCard(api);
    await cancelTheCopy(user, api);
    await user.click(await screen.findByRole('button', { name: 'Importar otra tarjeta' }));
    await user.type(screen.getByRole('textbox', { name: 'Carpeta de la tarjeta' }), FOLDER);
    await user.click(screen.getByRole('button', { name: 'Leer la tarjeta' }));
    // No reading names the next card's task, and the task before it ended cancelled.
    await user.click(await screen.findByRole('button', { name: 'Importar y verificar' }));

    await letTheCopyAnswer(api);

    expect(await screen.findByRole('heading', { name: 'Tarjeta ST03_R4 importada' })).toBeVisible();
  });
});

describe('a card that nobody will annotate (UC-14 V13)', () => {
  const running = (): FakeLocalApi =>
    mainFlowApi().answer('/desktop_shell/get_background_task', done(importTaskOf('Running')));
  const ended = (state: 'Finished' | 'Cancelled' | 'Failed'): FakeLocalApi =>
    mainFlowApi().answer('/desktop_shell/get_background_task', done(importTaskOf(state)));

  it('names no models, and offers none alone, when no model classifies the card', async () => {
    const { classification } = resultOf();
    const api = mainFlowApi().answer(
      '/media/get_card_import_result',
      done(resultOf({ classification: { ...classification, models: [], sequence_count: 0 } })),
    );

    await importTheCard(api);

    expect(screen.queryByRole('button', { name: 'Analizar solo con los modelos' })).toBeNull();
    expect(screen.queryByRole('region', { name: /^Los modelos/u })).toBeNull();
  });

  it('draws no button to read the card with the models alone until version 0.2.0', async () => {
    const user = await importTheCard(mainFlowApi(), { everyPart: false });

    expect(screen.queryByRole('button', { name: 'Analizar solo con los modelos' })).toBeNull();
    const stops = await tabStops(user);
    expect(stops).toContain('Importar otra tarjeta');
    expect(stops).not.toContain('Analizar solo con los modelos');
  });

  it('follows the run, reads no proposal before it ends, and cancels it through its task', async () => {
    const api = running();
    const user = await readWithModels(api);

    expect(
      await screen.findByRole('heading', { name: 'Los modelos clasifican la tarjeta' }),
    ).toBeVisible();
    expect(
      screen.getByText(/Detector público v6 y Modelo de especies v3 clasifican 702 secuencias/),
    ).toBeVisible();
    expect(screen.getByText('sin probar')).toBeVisible();
    expect(inputsOf(api, '/models/get_card_model_result')).toEqual([]);
    await user.click(screen.getByRole('button', { name: 'Cancelar la ejecución' }));
    expect(inputsOf(api, '/desktop_shell/cancel_task')).toEqual([
      { member: COORDINATOR, task: TASK },
    ]);
    api.answer('/desktop_shell/get_background_task', done(importTaskOf('Cancelled')));
    act(() => {
      api.announce(ShellList.BackgroundTasks);
    });

    expect(await screen.findByText(/se canceló y no escribió ningún resultado/)).toBeVisible();
    expect(inputsOf(api, '/desktop_shell/get_background_task').at(-1)).toEqual({
      member: COORDINATOR,
      task: TASK,
    });
    expect(inputsOf(api, '/models/get_card_model_result')).toEqual([
      { member: COORDINATOR, card: resultOf().card },
    ]);
  });

  it('moves the focus to the heading of the view that opens', async () => {
    await readWithModels(ended('Finished'));

    expect(screen.getByRole('heading', { level: 1 })).toHaveFocus();
  });

  it.each(['Queued', 'WaitingForDailyLimit'] as const)(
    'reads no proposal of a run that is %s',
    async (state) => {
      const api = mainFlowApi().answer(
        '/desktop_shell/get_background_task',
        done({ ...importTaskOf('Running'), state }),
      );

      await readWithModels(api);

      expect(
        await screen.findByRole('button', { name: 'Cancelar la ejecución' }),
      ).toBeInTheDocument();
      expect(inputsOf(api, '/models/get_card_model_result')).toEqual([]);
    },
  );

  it('lists under «Cuentan solas» the labels that a model automates (V13.1)', async () => {
    const automated = MODEL_RESULT.listed_apart.map((label) => ({ ...label, automated: true }));
    const api = ended('Finished').answer(
      '/models/get_card_model_result',
      done({ ...MODEL_RESULT, labelled_sequences: automated, listed_apart: [] }),
    );

    await readWithModels(api);

    const table = await screen.findByRole('table', { name: 'Cuentan solas' });
    expect(table).toHaveTextContent('Tapirus pinchaque');
    expect(screen.getByText('Ninguna etiqueta queda aparte.')).toBeVisible();
    expect(screen.getByText(/Estas etiquetas las propusieron/)).toBeVisible();
  });

  it('names no method where the run wrote no label', async () => {
    const api = ended('Cancelled').answer(
      '/models/get_card_model_result',
      done({ ...MODEL_RESULT, listed_apart: [] }),
    );

    await readWithModels(api);

    expect(await screen.findByText('Solo modelos')).toBeVisible();
    expect(screen.queryByText(/Estas etiquetas/)).toBeNull();
  });

  it('offers no cancel while the run already stops', async () => {
    const api = mainFlowApi().answer(
      '/desktop_shell/get_background_task',
      done(importTaskOf('Stopping')),
    );

    await readWithModels(api);

    expect(await screen.findByRole('button', { name: 'Cancelar la ejecución' })).toBeDisabled();
  });

  it('says so when the core refuses the cancel of the run', async () => {
    const api = running().answer('/desktop_shell/cancel_task', refused(403));
    const user = await readWithModels(api);

    await user.click(await screen.findByRole('button', { name: 'Cancelar la ejecución' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'PACHA no pudo cancelar la ejecución.',
    );
  });

  it('lists the proposals as the models alone made them, with what waits for a person', async () => {
    const api = ended('Finished');

    await readWithModels(api);

    expect(await screen.findByText('Solo modelos')).toBeVisible();
    expect(
      screen.getByText(/las propusieron Detector público v6 y Modelo de especies v3 solo a partir/),
    ).toBeVisible();
    expect(screen.getByText('Ninguna etiqueta cuenta sola.')).toBeVisible();
    const row = screen.getByRole('row', { name: /Tapirus pinchaque/ });
    expect(row).toHaveTextContent('Modelo de especies v3');
    expect(row).toHaveTextContent('92 %');
    expect(screen.getByText(/^2 secuencias donde el detector no encontró nada/)).toBeVisible();
    expect(screen.getByText('1 secuencia sin resultado del modelo.')).toBeVisible();
    expect(screen.getByRole('link', { name: 'Ver la secuencia 4' })).toHaveAttribute(
      'href',
      '#/secuencias/66666666-6666-4666-8666-666666666666',
    );
    expect(screen.queryByRole('status')).toBeNull();
  });

  it('takes a run that the list no longer holds as ended', async () => {
    const api = mainFlowApi().answer('/desktop_shell/get_background_task', refused(404));

    await readWithModels(api);

    expect(await screen.findByText('Solo modelos')).toBeVisible();
  });

  it('says that the run did not finish when it failed', async () => {
    await readWithModels(ended('Failed'));

    expect(await screen.findByRole('status')).toHaveTextContent('La ejecución no terminó');
  });

  it.each([
    ['the run', '/desktop_shell/get_background_task', 'PACHA no pudo leer cómo va'],
    ['the proposals', '/models/get_card_model_result', 'PACHA no pudo leer lo que propusieron'],
  ] as const)('says that it could not read %s', async (_, path, message) => {
    const api = ended('Finished').answer(path, refused(501));

    await readWithModels(api);

    expect(await screen.findByRole('alert')).toHaveTextContent(message);
  });

  it('names a model that the run does not list without its identifier', async () => {
    const api = ended('Finished').answer(
      '/models/get_card_model_result',
      done({
        ...MODEL_RESULT,
        listed_apart: MODEL_RESULT.listed_apart.map((label) => ({ ...label, model: 'other' })),
      }),
    );

    await readWithModels(api);

    const row = await screen.findByRole('row', { name: /Tapirus pinchaque/ });
    expect(row).toHaveTextContent('Modelo de la ejecución');
  });

  it('offers the proposals of an interrupted run', async () => {
    const api = mainFlowApi().answer(
      '/desktop_shell/get_background_task',
      done({ ...importTaskOf('Running'), state: 'Interrupted' }),
    );

    await readWithModels(api);

    expect(await screen.findByRole('status')).toHaveTextContent('La ejecución no terminó');
  });

  it('returns to the result of the import', async () => {
    const user = await readWithModels(ended('Finished'));

    await user.click(screen.getByRole('button', { name: 'Volver al resultado' }));

    expect(screen.getByRole('button', { name: 'Importar otra tarjeta' })).toBeVisible();
    expect(screen.queryByText('Solo modelos')).toBeNull();
  });
});
