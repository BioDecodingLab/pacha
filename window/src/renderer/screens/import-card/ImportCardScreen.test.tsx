import { act, cleanup, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { ShellList } from '../../../shared/api/shell-lists.ts';
import { CurrentPersonProvider } from '../../api/current-person.tsx';
import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import {
  CallOutcome,
  type LocalApi,
  type OperationInput,
  type OperationPath,
  type OperationRefusal,
  type OperationResult,
} from '../../api/local-api.ts';
import {
  anotherVisitPreview,
  COORDINATOR,
  HoldingLocalApi,
  CUT_RESULT,
  done,
  FAILED_CLOCK,
  FOLDER,
  importTaskOf,
  mainFlowApi,
  mappingApi,
  NEXT_REVISION,
  OUTSIDE_FILES,
  previewOf,
  resultOf,
  RETRIEVAL,
  ST03_STATION,
  STATION_DEPLOYMENTS,
  ST9_STATION,
  UNMATCHED_FOLDER,
} from './fixtures.ts';
import { ImportCardScreen } from './ImportCardScreen.tsx';
import { ResultCards } from './ImportStep.tsx';
import { PAGE } from './texts.ts';

// Radix's switch measures its hidden input inside a form with ResizeObserver, which jsdom
// lacks; a stand-in that never reports keeps the switch's own behaviour.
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

function show(api: LocalApi, signedIn = true): ReturnType<typeof userEvent.setup> {
  render(
    <CurrentPersonProvider person={signedIn ? COORDINATOR : undefined}>
      <LocalApiProvider api={api}>
        <ImportCardScreen />
      </LocalApiProvider>
    </CurrentPersonProvider>,
  );
  return userEvent.setup();
}

async function readTheCard(
  user: ReturnType<typeof userEvent.setup>,
  timeLapse = false,
): Promise<void> {
  await user.type(screen.getByRole('textbox', { name: 'Carpeta de la tarjeta' }), FOLDER);
  if (timeLapse) {
    await user.click(screen.getByRole('switch', { name: 'Son fotos de intervalo fijo' }));
  }
  await user.click(screen.getByRole('button', { name: 'Leer la tarjeta' }));
  await screen.findByRole('heading', { name: 'Lo que PACHA leyó antes de copiar' });
}

function inputsOf(api: FakeLocalApi, path: string): unknown[] {
  return api.calls.filter((call) => call.path === path).map((call) => call.input);
}

// A core that holds import_card as HoldingLocalApi does, and also holds its first reading of the
// import's figures until the test lets it end, as a slow answer does.
class SlowFirstReading implements LocalApi {
  readonly #copying: HoldingLocalApi;
  #held: (() => void) | undefined;
  #readings = 0;

  constructor(copying: HoldingLocalApi) {
    this.#copying = copying;
  }

  call<P extends OperationPath>(path: P, input: OperationInput<P>): Promise<OperationResult<P>> {
    const answer = this.#copying.call(path, input);
    if (path !== '/media/get_card_import_result') {
      return answer;
    }
    this.#readings += 1;
    if (this.#readings > 1) {
      return answer;
    }
    return new Promise((resolve) => {
      this.#held = () => {
        resolve(answer);
      };
    });
  }

  onListChanged(listener: (list: ShellList) => void): () => void {
    return this.#copying.onListChanged(listener);
  }

  releaseFirstReading(): void {
    this.#held?.();
  }
}

const VISIT = previewOf().visit;

describe('ImportCardScreen, step 1 and step 2 (UC-14 main.1 and main.2)', () => {
  it('reads the card with its folder and the 30 seconds of D-260, and shows what PACHA read', async () => {
    const api = mainFlowApi();
    const user = show(api);

    await readTheCard(user);

    expect(inputsOf(api, '/media/get_card_import_preview')).toEqual([
      {
        coordinator: COORDINATOR,
        request: expect.objectContaining({
          card_folder: FOLDER,
          grouping_interval: 'PT30S',
          time_lapse: false,
          folder_station: ST03_STATION,
          deployment: null,
        }) as unknown,
      },
    ]);
    expect(inputsOf(api, '/media/get_clock_check')).toEqual([
      { coordinator: COORDINATOR, card: FOLDER },
    ]);
    expect(screen.getByText('2 412')).toBeVisible();
    expect(screen.getByText('14,2 GB')).toBeVisible();
    expect(screen.getByText('2 sep 2025 08:14')).toBeVisible();
    expect(
      screen.getByText('La tarjeta salió en la visita del 31 oct 2025: una recogida.'),
    ).toBeVisible();
    expect(screen.getByRole('img', { name: /702 secuencias con 30\u00a0s/u })).toBeVisible();
    expect(screen.getByText('60 s · 641 secuencias')).toBeVisible();
    expect(screen.getByRole('listitem', { current: 'step' })).toHaveTextContent(
      'Revisar lo que leyó',
    );
  });

  it('asks for the folder and calls nothing while the folder is empty', async () => {
    const api = mainFlowApi();
    const user = show(api);

    await user.click(screen.getByRole('button', { name: 'Leer la tarjeta' }));

    expect(screen.getByText('Escribe la carpeta de la tarjeta.')).toBeVisible();
    expect(api.calls).toEqual([]);
  });

  it('reads time-lapse photos without an interval, each photo a sequence of its own (V4)', async () => {
    const api = mainFlowApi(previewOf({ interval_chart: [], suggested_interval: null }));
    const user = show(api);

    await readTheCard(user, true);

    expect(inputsOf(api, '/media/get_card_import_preview')).toEqual([
      expect.objectContaining({
        request: expect.objectContaining({ time_lapse: true, grouping_interval: null }) as unknown,
      }),
    ]);
    expect(screen.getByRole('heading', { name: 'Fotos de intervalo fijo' })).toBeVisible();
    expect(
      screen.queryByRole('textbox', { name: 'Intervalo de agrupación (segundos)' }),
    ).toBeNull();
  });

  it('reads the card again with the interval that PACHA suggests', async () => {
    const api = mainFlowApi();
    const user = show(api);
    await readTheCard(user);

    await user.click(screen.getByRole('button', { name: 'Usar 60\u00a0s' }));

    await screen.findByRole('textbox', { name: 'Intervalo de agrupación (segundos)' });
    expect(inputsOf(api, '/media/get_card_import_preview').at(-1)).toEqual(
      expect.objectContaining({
        request: expect.objectContaining({ grouping_interval: 'PT60S' }) as unknown,
      }),
    );
  });

  it('words what the core says of an interval of 0 seconds and reads no card again (E9)', async () => {
    const api = mainFlowApi().answer(
      '/media/get_grouping_interval_check',
      done({ valid: false, minimum_exclusive: 'PT0S' }),
    );
    const user = show(api);
    await readTheCard(user);
    const field = screen.getByRole('textbox', { name: 'Intervalo de agrupación (segundos)' });

    await user.clear(field);
    await user.type(field, '0{Enter}');

    expect(await screen.findByText('El intervalo debe ser mayor que 0 segundos.')).toBeVisible();
    expect(screen.getByText('Escribe otro valor, como 30.')).toBeVisible();
    expect(inputsOf(api, '/media/get_grouping_interval_check')).toEqual([
      { coordinator: COORDINATOR, grouping_interval: 'PT0S' },
    ]);
    expect(inputsOf(api, '/media/get_card_import_preview')).toHaveLength(1);
  });

  it('shows the core refusing the reading and stays at step 1', async () => {
    const api = mainFlowApi().answer('/media/get_card_import_preview', {
      outcome: CallOutcome.Refused,
      refusal: { status: 403, body: { exception: 'ActOutsideRole' } },
    } as never);
    const user = show(api);

    await user.type(screen.getByRole('textbox', { name: 'Carpeta de la tarjeta' }), FOLDER);
    await user.click(screen.getByRole('button', { name: 'Leer la tarjeta' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Solo una persona coordinadora puede importar tarjetas.',
    );
    expect(screen.getByRole('listitem', { current: 'step' })).toHaveTextContent(
      'Elegir la tarjeta',
    );
  });

  it('says it cannot act and calls nothing while nobody has signed in', () => {
    const api = mainFlowApi();

    show(api, false);

    expect(screen.getByRole('heading', { name: 'Falta saber quién eres' })).toBeVisible();
    expect(screen.queryByRole('textbox')).toBeNull();
    expect(api.calls).toEqual([]);
  });
});

describe('ImportCardScreen, the questions before the import (UC-14 E2 and E4)', () => {
  it('imports the files outside the period only once she places them in this deployment', async () => {
    const api = mainFlowApi(previewOf({ files_outside_period: 2 }));
    const user = show(api);
    await readTheCard(user);
    const importButton = screen.getByRole('button', { name: 'Importar y verificar' });
    expect(importButton).toBeDisabled();
    expect(importButton).toHaveAccessibleDescription(
      'Antes de importar, di arriba a qué despliegue pertenecen los archivos fuera del periodo.',
    );

    await user.click(screen.getByRole('button', { name: 'Este despliegue (corregir sus fechas)' }));
    await user.click(await screen.findByRole('button', { name: 'Importar y verificar' }));

    const placements = OUTSIDE_FILES.map(({ file }) => ({ deployment: VISIT.deployment, file }));
    expect(inputsOf(api, '/media/list_files_outside_period').at(0)).toEqual({
      coordinator: COORDINATOR,
      card_folder: FOLDER,
      deployment: VISIT.deployment,
    });
    expect(inputsOf(api, '/media/get_card_import_preview').at(-1)).toEqual(
      expect.objectContaining({
        request: expect.objectContaining({ file_placements: placements }) as unknown,
      }),
    );
    expect(inputsOf(api, '/media/import_card')).toEqual([
      expect.objectContaining({
        confirmation: expect.objectContaining({ file_placements: placements }) as unknown,
      }),
    ]);
  });

  it('corrects the clock with the real times she gives before it lets her import (E4)', async () => {
    const api = mainFlowApi(previewOf(), FAILED_CLOCK);
    const user = show(api);
    await readTheCard(user);
    expect(screen.getByRole('button', { name: 'Importar y verificar' })).toBeDisabled();

    const field = screen.getByLabelText('Hora real (formulario de campo), 05050001.JPG');
    await user.type(field, '2026-05-05T10:00');
    const [, secondPhotoUnknown] = screen.getAllByRole('button', { name: 'No se sabe' });
    if (secondPhotoUnknown === undefined) {
      throw new Error('The clock card offers two control photos.');
    }
    await user.click(secondPhotoUnknown);
    await user.click(screen.getByRole('button', { name: 'Corregir las horas' }));

    expect(await screen.findByText(/Horas corregidas con las fotos de control/u)).toBeVisible();
    expect(inputsOf(api, '/media/get_card_import_preview').at(-1)).toEqual(
      expect.objectContaining({
        request: expect.objectContaining({
          control_photo_times: [
            {
              control_photo: 'E:\\DCIM\\ST03_R4\\05050001.JPG',
              real_time: '2026-05-05T10:00:00-05:00',
            },
            { control_photo: 'E:\\DCIM\\ST03_R4\\02150771.JPG', real_time: null },
          ],
        }) as unknown,
      }),
    );
    expect(screen.getByRole('button', { name: 'Importar y verificar' })).toBeEnabled();
  });

  it('imports the card at the visit she chose in the same deployment (main.3)', async () => {
    const api = mainFlowApi(anotherVisitPreview());
    const user = show(api);
    await readTheCard(user);
    expect(screen.getByRole('button', { name: /^26 sep 2025 Revisión/u })).toHaveAttribute(
      'aria-pressed',
      'true',
    );

    await user.click(screen.getByRole('button', { name: /^31 oct 2025 Recogida/u }));
    await screen.findByText('La tarjeta salió en la visita del 31 oct 2025: una recogida.');
    await user.click(screen.getByRole('button', { name: 'Importar y verificar' }));
    await screen.findByRole('heading', { level: 1, name: 'Tarjeta ST03_R4 importada' });

    expect(inputsOf(api, '/media/get_card_import_preview').at(-1)).toEqual(
      expect.objectContaining({
        request: expect.objectContaining({ deployment: RETRIEVAL.deployment }) as unknown,
      }),
    );
    expect(inputsOf(api, '/media/import_card')).toEqual([
      expect.objectContaining({
        confirmation: expect.objectContaining({ visit: RETRIEVAL.visit }) as unknown,
      }),
    ]);
    expect(inputsOf(api, '/media/get_card_import_result')).toEqual([
      { coordinator: COORDINATOR, card_label: FOLDER, visit: RETRIEVAL.visit },
    ]);
  });

  it('asks again where the files outside belong once she takes a visit of another deployment', async () => {
    const api = mainFlowApi(anotherVisitPreview({ files_outside_period: 2 }));
    const user = show(api);
    await readTheCard(user);
    await user.click(screen.getByRole('button', { name: 'Este despliegue (corregir sus fechas)' }));
    await screen.findByText(/^Se importan en este despliegue/u);
    // A reading for a chosen deployment lists only that deployment's visits, as the core does.
    api.answer(
      '/media/get_card_import_preview',
      done(previewOf({ files_outside_period: 2, visit: NEXT_REVISION })),
    );

    await user.click(screen.getByRole('button', { name: /^5 dic 2025 Revisión/u }));

    expect(
      await screen.findByRole('button', { name: /^5 dic 2025 Revisión.*Visita elegida$/u }),
    ).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('button', { name: /^26 sep 2025 Revisión/u })).toHaveAttribute(
      'aria-pressed',
      'false',
    );
    expect(inputsOf(api, '/media/get_card_import_preview').at(-1)).toEqual(
      expect.objectContaining({
        request: expect.objectContaining({
          deployment: NEXT_REVISION.deployment,
          file_placements: [],
        }) as unknown,
      }),
    );
    expect(inputsOf(api, '/media/list_files_outside_period').at(-1)).toEqual(
      expect.objectContaining({ deployment: NEXT_REVISION.deployment }),
    );
    expect(screen.getByRole('button', { name: 'Importar y verificar' })).toBeDisabled();
  });

  it('forgets the card when she cancels before the copy (V6)', async () => {
    const api = mainFlowApi();
    const user = show(api);
    await readTheCard(user);

    await user.click(screen.getByRole('button', { name: 'Cancelar la importación' }));

    expect(screen.getByRole('textbox', { name: 'Carpeta de la tarjeta' })).toHaveValue('');
    expect(inputsOf(api, '/media/import_card')).toEqual([]);
  });
});

describe('ImportCardScreen, step 3 (UC-14 main.3, main.4 and E3)', () => {
  it.each([
    ['retrieval', 'La visita de la tarjeta es una recogida.'],
    ['revision', 'La visita de la tarjeta es una revisión.'],
  ] as const)('says on a line of its own that the visit is a %s', (action, sentence) => {
    const result = resultOf({ visit: { ...resultOf().visit, action } });

    render(<ResultCards result={result} card="ST03_R4" carriesGps={false} />);

    expect(screen.getByText(sentence).tagName).toBe('P');
    expect(screen.getByText('Ingestado').parentElement).not.toHaveTextContent(sentence);
  });

  it('confirms the visit and the interval she saw, then shows the result and the models', async () => {
    const api = mainFlowApi();
    const user = show(api);
    await readTheCard(user);
    // PACHA has copied nothing at step 2, and has copied every file at step 4 (UC-14).
    expect(screen.queryByText(PAGE.background)).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Importar y verificar' }));

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Tarjeta ST03_R4 importada' }),
    ).toHaveFocus();
    expect(screen.queryByText(PAGE.background)).not.toBeInTheDocument();
    expect(inputsOf(api, '/media/import_card')).toEqual([
      {
        coordinator: COORDINATOR,
        confirmation: expect.objectContaining({
          card_folder: FOLDER,
          visit: previewOf().visit.visit,
          grouping_interval: 'PT30S',
        }) as unknown,
      },
    ]);
    expect(inputsOf(api, '/media/get_card_import_result')).toEqual([
      { coordinator: COORDINATOR, card_label: FOLDER, visit: VISIT.visit },
    ]);
    expect(screen.getByText('Ingestado')).toBeVisible();
    expect(screen.getByText(/^38 %\. PACHA mide su parte/u)).toBeVisible();
    const models = screen.getByRole('region', {
      name: 'Los modelos clasifican las secuencias en esta computadora',
    });
    expect(within(models).getByText('sin probar')).toBeVisible();
    expect(inputsOf(api, '/desktop_shell/get_background_task')).toEqual([]);
  });

  it('follows the copy at each change of the background work and cancels it through its task', async () => {
    const fake = mainFlowApi();
    const api = new HoldingLocalApi(fake);
    const user = show(api);
    await readTheCard(user);
    fake.answer(
      '/media/get_card_import_result',
      done(resultOf({ media_recorded: 1206, media_copied: 1150 })),
    );

    await user.click(screen.getByRole('button', { name: 'Importar y verificar' }));
    expect(screen.getByText(PAGE.background)).toBeVisible();
    expect(screen.getByRole('button', { name: 'Cancelar la importación' })).toBeDisabled();
    act(() => {
      fake.announce(ShellList.BackgroundTasks);
    });

    expect(await screen.findByText('1 206 / 2 412')).toBeVisible();
    expect(screen.getByRole('progressbar', { name: 'Verificar huellas' })).toHaveAttribute(
      'aria-valuenow',
      '48',
    );
    await user.click(screen.getByRole('button', { name: 'Cancelar la importación' }));
    fake.answer('/desktop_shell/get_background_task', done(importTaskOf('Cancelled')));
    await act(async () => {
      api.release();
      await Promise.resolve();
    });

    expect(
      await screen.findByRole('heading', { name: 'Importación de ST03_R4 cancelada' }),
    ).toHaveFocus();
    expect(screen.getByText('Cancelada en el archivo 1 150 de 2 412.')).toBeVisible();
    expect(screen.getByText(/PACHA quitó los 1 150 archivos copiados/)).toBeVisible();
    expect(screen.getByText(/El despliegue de ST03 y sus visitas/)).toBeVisible();
    expect(inputsOf(fake, '/desktop_shell/cancel_task')).toEqual([
      { member: COORDINATOR, task: resultOf().import_task },
    ]);
  });

  it('keeps following the copy when the core refuses the cancel, and shows the imported card', async () => {
    const fake = mainFlowApi();
    const api = new HoldingLocalApi(fake);
    const user = show(api);
    await readTheCard(user);
    // cancel_task fails when BC7 cannot save the task's change (B1) or when the copy ended just
    // before the cancel arrived (P3); either way the card stays imported (UC-14 main.4).
    fake
      .answer(
        '/media/get_card_import_result',
        done(resultOf({ media_recorded: 1206, media_copied: 1150 })),
      )
      .answer('/desktop_shell/cancel_task', {
        outcome: CallOutcome.Refused,
        refusal: { status: 500, body: { exception: 'CoreFault' } },
      });
    await user.click(screen.getByRole('button', { name: 'Importar y verificar' }));
    act(() => {
      fake.announce(ShellList.BackgroundTasks);
    });
    await screen.findByText('1 206 / 2 412');

    await user.click(screen.getByRole('button', { name: 'Cancelar la importación' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'PACHA no pudo cancelar la tarea. Vuelve a intentarlo.',
    );
    fake.answer('/media/get_card_import_result', done(resultOf()));
    await act(async () => {
      api.release();
      await Promise.resolve();
    });
    expect(
      await screen.findByRole('heading', { level: 1, name: 'Tarjeta ST03_R4 importada' }),
    ).toBeVisible();
    expect(screen.queryByText(/cancelada/u)).toBeNull();
  });

  it('drops a reading of the figures that ends after the screen moved to another copy', async () => {
    const fake = mainFlowApi();
    const copying = new HoldingLocalApi(fake);
    const api = new SlowFirstReading(copying);
    const user = show(api);
    await readTheCard(user);
    fake.answer('/media/get_card_import_result', done(resultOf({ media_recorded: 1206 })));
    await user.click(screen.getByRole('button', { name: 'Importar y verificar' }));
    act(() => {
      fake.announce(ShellList.BackgroundTasks);
    });
    fake.answer('/media/get_card_import_result', done(resultOf()));
    await act(async () => {
      copying.release();
      await Promise.resolve();
    });
    await user.click(await screen.findByRole('button', { name: 'Importar otra tarjeta' }));
    await readTheCard(user);
    await user.click(screen.getByRole('button', { name: 'Importar y verificar' }));

    await act(async () => {
      api.releaseFirstReading();
      await Promise.resolve();
    });

    expect(screen.getByRole('heading', { level: 1, name: 'Importando ST03_R4' })).toBeVisible();
    expect(screen.queryByText('1 206 / 2 412')).toBeNull();
    expect(screen.getAllByText('0 / 2 412')).toHaveLength(2);
  });

  it('keeps following a copy whose answer was lost until its task ends (UC-50)', async () => {
    const api = mainFlowApi()
      .answer('/media/import_card', { outcome: CallOutcome.CoreUnavailable })
      .answer('/media/get_card_import_result', done(resultOf({ media_recorded: 1206 })));
    const user = show(api);
    await readTheCard(user);

    await user.click(screen.getByRole('button', { name: 'Importar y verificar' }));

    expect(await screen.findByText('1 206 / 2 412')).toBeVisible();
    expect(screen.getByRole('heading', { level: 1, name: 'Importando ST03_R4' })).toBeVisible();
    expect(screen.getByRole('button', { name: 'Cancelar la importación' })).toBeEnabled();
    expect(inputsOf(api, '/desktop_shell/get_background_task')).toEqual([
      { member: COORDINATOR, task: resultOf().import_task },
    ]);
    api
      .answer('/media/get_card_import_result', done(resultOf()))
      .answer('/desktop_shell/get_background_task', done(importTaskOf('Finished')));
    act(() => {
      api.announce(ShellList.BackgroundTasks);
    });
    expect(
      await screen.findByRole('heading', { level: 1, name: 'Tarjeta ST03_R4 importada' }),
    ).toBeVisible();
  });

  it('shows what arrived before the cut once the task of a lost answer failed (E3)', async () => {
    const api = mainFlowApi()
      .answer('/media/import_card', { outcome: CallOutcome.CoreUnavailable })
      .answer('/media/get_card_import_result', done(CUT_RESULT))
      .answer('/desktop_shell/get_background_task', done(importTaskOf('Failed')));
    const user = show(api);
    await readTheCard(user);

    await user.click(screen.getByRole('button', { name: 'Importar y verificar' }));

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Se cortó la copia de ST03_R4' }),
    ).toBeVisible();
    expect(screen.getByText('1 150')).toBeVisible();
    expect(screen.getByText('56')).toBeVisible();
    expect(screen.getByText('930')).toBeVisible();
    expect(
      screen.getByText('Si das la tarjeta otra vez, PACHA copia solo los 56 y los 930.'),
    ).toBeVisible();
  });

  it('shows the cut when the core answers with a fault after the last file arrived unchecked (E3)', async () => {
    const [unchecked] = OUTSIDE_FILES;
    const api = mainFlowApi()
      .answer('/media/import_card', {
        outcome: CallOutcome.Refused,
        refusal: { status: 500, body: { exception: 'CoreFault' } },
      })
      .answer(
        '/media/get_card_import_result',
        done(resultOf({ media_copied: 2411, unverified_files: unchecked ? [unchecked] : [] })),
      );
    const user = show(api);
    await readTheCard(user);

    await user.click(screen.getByRole('button', { name: 'Importar y verificar' }));

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Se cortó la copia de ST03_R4' }),
    ).toBeVisible();
    expect(screen.getByText('2 411')).toBeVisible();
    expect(screen.getByText('1')).toBeVisible();
  });

  it('returns to step 2 with a fault when the core fails and no file is left behind', async () => {
    const api = mainFlowApi().answer('/media/import_card', {
      outcome: CallOutcome.Refused,
      refusal: { status: 500, body: { exception: 'CoreFault' } },
    });
    const user = show(api);
    await readTheCard(user);

    await user.click(screen.getByRole('button', { name: 'Importar y verificar' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'PACHA tuvo un fallo interno al leer la tarjeta. Vuelve a intentarlo.',
    );
  });

  it('says the import was cancelled once the task of a lost answer was cancelled (V15)', async () => {
    const api = mainFlowApi()
      .answer('/media/import_card', { outcome: CallOutcome.CoreUnavailable })
      .answer('/desktop_shell/get_background_task', done(importTaskOf('Cancelled')));
    const user = show(api);
    await readTheCard(user);

    await user.click(screen.getByRole('button', { name: 'Importar y verificar' }));

    expect(
      await screen.findByRole('heading', { name: 'PACHA descartó la tarjeta entera' }),
    ).toBeVisible();
  });

  it('cancels a copy whose answer was lost through the task it last read (V15)', async () => {
    const api = mainFlowApi()
      .answer('/media/import_card', { outcome: CallOutcome.CoreUnavailable })
      .answer('/media/get_card_import_result', done(resultOf({ media_recorded: 1206 })));
    const user = show(api);
    await readTheCard(user);
    await user.click(screen.getByRole('button', { name: 'Importar y verificar' }));
    await screen.findByText('1 206 / 2 412');
    // The core discards the cancelled card whole (UC-14 V15.2), so its result read then fails,
    // and only the progress read before the cancel still names the import's task.
    api
      .answer('/media/get_card_import_result', {
        outcome: CallOutcome.Refused,
        refusal: { status: 500, body: { exception: 'CoreFault' } },
      })
      .answer('/desktop_shell/get_background_task', done(importTaskOf('Cancelled')));

    await user.click(screen.getByRole('button', { name: 'Cancelar la importación' }));
    act(() => {
      api.announce(ShellList.BackgroundTasks);
    });

    expect(
      await screen.findByRole('heading', { name: 'Importación de ST03_R4 cancelada' }),
    ).toBeVisible();
    expect(screen.getByText('Cancelada en el archivo 2 412 de 2 412.')).toBeVisible();
    expect(inputsOf(api, '/desktop_shell/cancel_task')).toEqual([
      { member: COORDINATOR, task: resultOf().import_task },
    ]);
    expect(inputsOf(api, '/desktop_shell/get_background_task').at(-1)).toEqual({
      member: COORDINATOR,
      task: resultOf().import_task,
    });
  });

  it.each<{ why: string; refusal: OperationRefusal<'/media/import_card'>; text: string }>([
    {
      why: 'for lack of room (E8)',
      refusal: { status: 409, body: { exception: 'NoRoomForCard' } },
      text: 'No hay espacio en esta computadora para la tarjeta: deben quedar 2 GB libres.',
    },
    {
      why: 'because the cloud store has not confirmed the visit',
      refusal: { status: 503, body: { exception: 'CloudStoreUnavailable' } },
      text: 'La nube no responde o todavía no confirma tu último cambio, así que PACHA no guardó nada. Vuelve a intentarlo en unos minutos.',
    },
  ])('returns to step 2 with the reason when the core refuses $why', async ({ refusal, text }) => {
    const api = mainFlowApi().answer('/media/import_card', {
      outcome: CallOutcome.Refused,
      refusal,
    });
    const user = show(api);
    await readTheCard(user);

    await user.click(screen.getByRole('button', { name: 'Importar y verificar' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(text);
    expect(inputsOf(api, '/media/get_card_import_result')).toEqual([]);
  });
});

// Gives a folder whose name matches no station and reads it, up to the choice of its station.
async function reachTheStationChoice(
  user: ReturnType<typeof userEvent.setup>,
  timeLapse = false,
): Promise<void> {
  await user.type(screen.getByRole('textbox', { name: 'Carpeta de la tarjeta' }), UNMATCHED_FOLDER);
  if (timeLapse) {
    await user.click(screen.getByRole('switch', { name: 'Son fotos de intervalo fijo' }));
  }
  await user.click(screen.getByRole('button', { name: 'Leer la tarjeta' }));
  await screen.findByRole('button', { name: 'Cambiar de carpeta' });
}

async function pickStation(
  user: ReturnType<typeof userEvent.setup>,
  option: string,
): Promise<void> {
  await user.click(screen.getByRole('combobox', { name: 'Estación' }));
  await user.click(await screen.findByRole('option', { name: option }));
}

const SAVE = '/media/save_folder_mapping';
const PREVIEW = '/media/get_card_import_preview';

function confirmButton(): HTMLButtonElement {
  return screen.getByRole<HTMLButtonElement>('button', { name: 'Usar esta estación' });
}

describe("ImportCardScreen, the folder's station (UC-14 main.1, V4.1)", () => {
  beforeEach(() => {
    // Radix's list scrolls its selected option into view and captures the pointer, which jsdom
    // does not do.
    Element.prototype.scrollIntoView = vi.fn();
    Element.prototype.hasPointerCapture = vi.fn(() => false);
    Element.prototype.releasePointerCapture = vi.fn();
  });

  it('leaves the focus where it was when the screen opens', () => {
    show(mappingApi());

    expect(document.activeElement).toBe(document.body);
  });

  it('holds step 1 while it looks for the station of her folder', async () => {
    const user = show(new HoldingLocalApi(mappingApi(), '/media/get_folder_station'));
    const folder = screen.getByRole<HTMLInputElement>('textbox', { name: 'Carpeta de la tarjeta' });
    await user.type(folder, UNMATCHED_FOLDER);

    await user.click(screen.getByRole('button', { name: 'Leer la tarjeta' }));

    expect(
      screen.getByRole<HTMLButtonElement>('button', { name: 'Leyendo la tarjeta…' }).disabled,
    ).toBe(true);
    expect(folder.disabled).toBe(true);
  });

  it('asks the core for the station of her folder, and asks her nothing when it names one', async () => {
    const api = mainFlowApi();
    const user = show(api);

    await readTheCard(user);

    expect(inputsOf(api, '/media/get_folder_station')).toEqual([
      { coordinator: COORDINATOR, card_folder: FOLDER },
    ]);
    expect(inputsOf(api, '/field_register/list_deployments')).toEqual([]);
    expect(inputsOf(api, SAVE)).toEqual([]);
  });

  it('asks for the station before any preview, lists each once by its code, and keeps her pick', async () => {
    const api = mappingApi();
    const user = show(api);

    await reachTheStationChoice(user);

    expect(inputsOf(api, '/field_register/list_deployments')).toEqual([
      {
        member: COORDINATOR,
        filter: { survey: null, camera: null, state: null, period: null, purposes: [] },
      },
    ]);
    expect(inputsOf(api, PREVIEW)).toEqual([]);
    const folder = screen.getByRole<HTMLInputElement>('textbox', { name: 'Carpeta de la tarjeta' });
    expect(folder.value).toBe(UNMATCHED_FOLDER);
    expect(folder.readOnly).toBe(true);
    expect(screen.getByText(/cuya carpeta lleve el nombre «CAM22»/u)).toBeVisible();
    expect(confirmButton().disabled).toBe(true);

    await user.click(screen.getByRole('combobox', { name: 'Estación' }));
    const options = await screen.findAllByRole('option');
    expect(options.map((option) => option.textContent)).toEqual([
      'ST03',
      'ST9 · Sendero del mirador',
      'ST10 · Quebrada honda',
    ]);
    await user.click(screen.getByRole('option', { name: 'ST9 · Sendero del mirador' }));
    await user.click(confirmButton());

    await screen.findByRole('heading', { name: 'Lo que PACHA leyó antes de copiar' });
    expect(inputsOf(api, SAVE)).toEqual([
      { coordinator: COORDINATOR, folder_name: 'CAM22', station: ST9_STATION },
    ]);
    expect(inputsOf(api, PREVIEW)).toEqual([
      {
        coordinator: COORDINATOR,
        request: expect.objectContaining({
          card_folder: UNMATCHED_FOLDER,
          folder_station: ST9_STATION,
        }) as unknown,
      },
    ]);
  });

  it('keeps the station in every later preview and in the question on an arrival photo', async () => {
    const asking = previewOf({
      clock_errors_on_arrival: [{ visit: VISIT.visit, source: 'ArrivalPhoto', error: null }],
    });
    const api = mappingApi().answer(PREVIEW, done(asking));
    const user = show(api);
    await reachTheStationChoice(user);
    await pickStation(user, 'ST03');
    await user.click(confirmButton());
    await screen.findByRole('heading', { name: 'Lo que PACHA leyó antes de copiar' });

    await user.click(screen.getByRole('button', { name: 'Usar 60\u00a0s' }));

    await screen.findByRole('heading', { name: 'Lo que PACHA leyó antes de copiar' });
    const stations = ['/media/get_card_import_preview', '/media/get_arrival_photo_question'].map(
      (path) =>
        inputsOf(api, path).map(
          (input) => (input as { request: { folder_station: unknown } }).request.folder_station,
        ),
    );
    expect(stations).toEqual([
      [ST03_STATION, ST03_STATION],
      [ST03_STATION, ST03_STATION],
    ]);
    expect(inputsOf(api, '/media/get_folder_station')).toHaveLength(1);
  });

  it('takes the same path for a time-lapse card (UC-14 V4.1)', async () => {
    const api = mappingApi();
    const user = show(api);
    await reachTheStationChoice(user, true);
    await pickStation(user, 'ST03');
    await user.click(confirmButton());
    await screen.findByRole('heading', { name: 'Lo que PACHA leyó antes de copiar' });

    expect(inputsOf(api, PREVIEW)).toEqual([
      {
        coordinator: COORDINATOR,
        request: expect.objectContaining({
          time_lapse: true,
          folder_station: ST03_STATION,
        }) as unknown,
      },
    ]);
  });

  it.each(['/media/get_folder_station', '/field_register/list_deployments'] as const)(
    'keeps her folder and reads nothing when %s fails, and tries again',
    async (path) => {
      const api = mappingApi().answer(path, {
        outcome: CallOutcome.CoreUnavailable,
      });
      const user = show(api);
      await user.type(
        screen.getByRole('textbox', { name: 'Carpeta de la tarjeta' }),
        UNMATCHED_FOLDER,
      );
      await user.click(screen.getByRole('button', { name: 'Leer la tarjeta' }));

      expect((await screen.findByRole('alert')).textContent).toContain('PACHA no responde');
      expect(inputsOf(api, PREVIEW)).toEqual([]);
      expect(
        screen.getByRole<HTMLInputElement>('textbox', { name: 'Carpeta de la tarjeta' }).value,
      ).toBe(UNMATCHED_FOLDER);

      api.answer(path, mappingApiAnswer(path));
      await user.click(screen.getByRole('button', { name: 'Leer la tarjeta' }));
      await screen.findByRole('combobox', { name: 'Estación' });
    },
  );

  it('keeps her pick and reads nothing when the save fails, and saves again', async () => {
    const api = mappingApi().answer(SAVE, {
      outcome: CallOutcome.CoreUnavailable,
    });
    const user = show(api);
    await reachTheStationChoice(user);
    await pickStation(user, 'ST9 · Sendero del mirador');

    await user.click(confirmButton());

    expect((await screen.findByRole('alert')).textContent).toContain('PACHA no responde');
    expect(inputsOf(api, PREVIEW)).toEqual([]);
    expect(screen.getByRole('combobox', { name: 'Estación' }).textContent).toContain('ST9');

    api.answer(SAVE, done(undefined));
    await user.click(confirmButton());

    await screen.findByRole('heading', { name: 'Lo que PACHA leyó antes de copiar' });
    expect(screen.queryByRole('alert')).toBeNull();
    expect(inputsOf(api, SAVE)).toHaveLength(2);
  });

  it('says that the cloud store takes no writes when it refuses the save', async () => {
    const api = mappingApi().answer(SAVE, {
      outcome: CallOutcome.Refused,
      refusal: { status: 507, body: { exception: 'CloudNeeded', store: 'Full' } },
    });
    const user = show(api);
    await reachTheStationChoice(user);
    await pickStation(user, 'ST03');

    await user.click(confirmButton());

    expect((await screen.findByRole('alert')).textContent).toContain(
      'La nube no admite escrituras o está llena.',
    );
  });

  it('holds the choice and the way back while a new try saves, without the old failure', async () => {
    const core = new HoldingLocalApi(
      mappingApi().answer(SAVE, { outcome: CallOutcome.CoreUnavailable }),
      SAVE,
    );
    const user = show(core);
    await reachTheStationChoice(user);
    await pickStation(user, 'ST03');
    await user.click(confirmButton());
    act(() => {
      core.release();
    });
    await screen.findByRole('alert');

    await user.click(confirmButton());

    expect(screen.queryByRole('alert')).toBeNull();
    // The busy button ignores clicks and stays in the keyboard order, so she keeps her place.
    const saving = screen.getByRole<HTMLButtonElement>('button', {
      name: 'Guardando la estación…',
    });
    expect(saving.getAttribute('aria-disabled')).toBe('true');
    expect(saving.disabled).toBe(false);
    expect(screen.getByRole<HTMLButtonElement>('combobox', { name: 'Estación' }).disabled).toBe(
      true,
    );
    expect(
      screen.getByRole<HTMLButtonElement>('button', { name: 'Cambiar de carpeta' }).disabled,
    ).toBe(true);
  });

  it('says that PACHA has no station when no deployment exists, and offers no choice', async () => {
    const api = mappingApi().answer('/field_register/list_deployments', done([]));
    const user = show(api);

    await reachTheStationChoice(user);

    expect(screen.getByText(/todavía no tiene estaciones/u)).toBeVisible();
    expect(screen.queryByRole('combobox')).toBeNull();
    expect(screen.queryByRole('button', { name: 'Usar esta estación' })).toBeNull();
    await user.click(screen.getByRole('button', { name: 'Cambiar de carpeta' }));
    expect(
      screen.getByRole<HTMLInputElement>('textbox', { name: 'Carpeta de la tarjeta' }).value,
    ).toBe(UNMATCHED_FOLDER);
    expect(inputsOf(api, PREVIEW)).toEqual([]);
  });
});

// The answer that the fake of a folder without a station gives for one operation.
function mappingApiAnswer<P extends OperationPath>(path: P): OperationResult<P> {
  return done<P>(
    path === '/media/get_folder_station'
      ? { station: null, folder_name: 'CAM22' }
      : STATION_DEPLOYMENTS,
  );
}
