/**
 * What the import screen counts and when it lets the coordinator import.
 *
 * The confirmation counts the files that this import copies, the result of a repeated import
 * counts what that import copied, and the button waits for the interval's preview (UC-14 main.3,
 * V1, V2 and E9). The arbiter decided these rules on 25 December 2026, reopenable (D-1114).
 */

import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { ShellList } from '../../../shared/api/shell-lists.ts';
import type { components } from '../../../shared/api/schema.ts';
import { CurrentPersonProvider } from '../../api/current-person.tsx';
import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import {
  CallOutcome,
  type LocalApi,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import {
  anotherVisitPreview,
  COORDINATOR,
  done,
  FOLDER,
  IN_OTHER_DEPLOYMENT,
  mainFlowApi,
  NEXT_REVISION,
  OUTSIDE_FILES,
  previewOf,
  resultOf,
  RETRIEVAL,
  WITHOUT_TIME_FILES,
} from './fixtures.ts';
import { ImportCardScreen } from './ImportCardScreen.tsx';
import { AGAIN, CONFIRM, INTERVAL, OTHER_DEPLOYMENT, WITHOUT_TIME } from './texts.ts';

type Schemas = components['schemas'];

// Radix's switch measures its hidden input inside a form with ResizeObserver, which jsdom lacks.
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

async function readTheCard(api: LocalApi, timeLapse = false): Promise<User> {
  render(
    <CurrentPersonProvider person={COORDINATOR}>
      <LocalApiProvider api={api}>
        <ImportCardScreen />
      </LocalApiProvider>
    </CurrentPersonProvider>,
  );
  const user = userEvent.setup();
  await user.type(screen.getByRole('textbox', { name: 'Carpeta de la tarjeta' }), FOLDER);
  if (timeLapse) {
    await user.click(screen.getByRole('switch', { name: 'Son fotos de intervalo fijo' }));
  }
  await user.click(screen.getByRole('button', { name: 'Leer la tarjeta' }));
  await screen.findByRole('heading', { name: 'Lo que PACHA leyó antes de copiar' });
  return user;
}

const importButton = (): HTMLElement =>
  screen.getByRole('button', { name: 'Importar y verificar' });

const confirmation = (): HTMLElement =>
  screen.getByRole('region', { name: 'Confirmar la importación' });

const intervalField = (): HTMLElement =>
  screen.getByRole('textbox', { name: 'Intervalo de agrupación (segundos)' });

// A card of six files, which the core reads as it reads any card.
const SIX = previewOf({ file_count: 6, sequence_count: 3 });

// Five files of the card already sit under the deployment that takes it, as after a cut copy.
const RECORDED: readonly Schemas['FileInOtherDeployment'][] = IN_OTHER_DEPLOYMENT.slice(0, 5).map(
  (row) => ({ ...row, deployment: RETRIEVAL.deployment }),
);

function toCopy(
  problem: Schemas['CopyProblem'],
  files: readonly Schemas['FileView'][],
): Schemas['FileToCopy'][] {
  return files.map((file) => ({ file, problem }));
}

// A core that reads a card given again, with the files that it lists to copy again.
function givenAgainApi(files: readonly Schemas['FileToCopy'][]): FakeLocalApi {
  return mainFlowApi(SIX)
    .answer('/media/list_files_in_other_deployment', done(RECORDED))
    .answer('/media/list_files_to_copy_again', done(files));
}

async function importAndReadTheResult(user: User): Promise<void> {
  await user.click(importButton());
  await screen.findByRole('heading', { level: 1, name: /^Tarjeta ST03_R4 importada/u });
}

describe('the count of a card given again (UC-14 V1 and V2)', () => {
  it.each([
    ['added', 'NeverCopied', { added_files: 1, media_copied: 6 }, AGAIN.subtitle(0, 1)],
    ['replaced', 'FailedCheck', { replaced_files: 1, media_copied: 6 }, AGAIN.subtitle(1, 0)],
    ['failed again', 'FailedCheck', { media_copied: 5 }, AGAIN.subtitle(0, 0)],
    [
      'failed on a new file',
      'NeverCopied',
      { added_files: 1, media_copied: 5, unverified_files: OUTSIDE_FILES.slice(0, 1) },
      AGAIN.subtitle(0, 0),
    ],
  ] as const)(
    'counts one file to copy and, in the result, what this import copied: %s',
    async (_, problem, changes, subtitle) => {
      const api = givenAgainApi(toCopy(problem, OUTSIDE_FILES.slice(0, 1))).answer(
        '/media/get_card_import_result',
        done(resultOf({ media_recorded: 6, ...changes })),
      );
      const user = await readTheCard(api);

      expect(confirmation()).toHaveTextContent(CONFIRM.summaryAgain(1));
      await importAndReadTheResult(user);

      expect(screen.getByText(subtitle)).toBeVisible();
    },
  );

  // No file was added or replaced, so only the media that the card holds tell a repeated import,
  // and no sequence changed.
  it('keeps the view of a repeated import when every copy fails again, with no changed sequences', async () => {
    const api = givenAgainApi(toCopy('FailedCheck', OUTSIDE_FILES.slice(0, 1))).answer(
      '/media/get_card_import_result',
      done(resultOf({ media_recorded: 6, media_copied: 5 })),
    );
    const user = await readTheCard(api);

    await importAndReadTheResult(user);

    const title = { level: 1, name: AGAIN.title('ST03_R4') };
    expect(screen.getByRole('heading', title)).toBeVisible();
    expect(api.calls.map(({ path }) => path)).not.toContain('/media/list_changed_sequences');
  });

  // The fake's preview keeps the visit that PACHA found, so only her choice names the deployment
  // whose files are recorded (UC-14 main.3).
  it.each([
    [
      'the new file passes and the recorded one fails again',
      { media_copied: 5, added_files: 1, unverified_files: OUTSIDE_FILES.slice(0, 1) },
      AGAIN.subtitle(0, 1),
    ],
    [
      'both copies fail',
      { media_copied: 4, unverified_files: OUTSIDE_FILES.slice(0, 2) },
      AGAIN.subtitle(0, 0),
    ],
  ])('counts for the visit that she chose: %s', async (_, changes, subtitle) => {
    const api = mainFlowApi(anotherVisitPreview())
      .answer(
        '/media/list_files_in_other_deployment',
        done(RECORDED.map((row) => ({ ...row, deployment: NEXT_REVISION.deployment }))),
      )
      .answer(
        '/media/list_files_to_copy_again',
        done([
          ...toCopy('FailedCheck', OUTSIDE_FILES.slice(0, 1)),
          ...toCopy('NeverCopied', OUTSIDE_FILES.slice(1, 2)),
        ]),
      )
      .answer('/media/get_card_import_result', done(resultOf({ media_recorded: 6, ...changes })));
    const user = await readTheCard(api);

    await user.click(screen.getByRole('button', { name: /^5 dic 2025 Revisión/u }));

    expect(await screen.findByText(CONFIRM.summaryAgain(2))).toBeVisible();
    await importAndReadTheResult(user);
    expect(screen.getByText(subtitle)).toBeVisible();
  });

  it('counts the new file that it copied when a recorded file fails again', async () => {
    const failedBefore = OUTSIDE_FILES.slice(0, 1);
    const api = givenAgainApi([
      ...toCopy('FailedCheck', failedBefore),
      ...toCopy('NeverCopied', OUTSIDE_FILES.slice(1, 2)),
    ]).answer(
      '/media/get_card_import_result',
      done(
        resultOf({
          media_recorded: 7,
          media_copied: 6,
          added_files: 1,
          unverified_files: failedBefore,
        }),
      ),
    );
    const user = await readTheCard(api);

    await importAndReadTheResult(user);

    expect(screen.getByText(AGAIN.subtitle(0, 1))).toBeVisible();
  });

  // The screen keeps the list across a change of visit, so it must judge the card by each visit.
  it('shows the files to copy again only under the deployment that holds the card', async () => {
    const api = mainFlowApi(anotherVisitPreview())
      .answer(
        '/media/list_files_in_other_deployment',
        done(RECORDED.map((row) => ({ ...row, deployment: NEXT_REVISION.deployment }))),
      )
      .answer(
        '/media/list_files_to_copy_again',
        done(toCopy('NeverCopied', OUTSIDE_FILES.slice(0, 1))),
      );
    const user = await readTheCard(api);
    const card = { name: AGAIN.card };
    expect(screen.queryByRole('region', card)).toBeNull();
    await user.click(screen.getByRole('button', { name: /^5 dic 2025 Revisión/u }));
    expect(await screen.findByRole('region', card)).toBeVisible();

    await user.click(screen.getByRole('button', { name: /^31 oct 2025 Recogida/u }));

    await waitFor(() => {
      expect(screen.queryByRole('region', card)).toBeNull();
    });
  });

  it.each([
    [
      1,
      false,
      'PACHA copia 1 archivo que falta o falló, lo comprueba con su huella y no duplica ningún registro.',
    ],
    [
      2,
      true,
      'PACHA copia 2 archivos que faltan o fallaron, comprueba cada uno con su huella y no duplica ningún registro.',
    ],
  ])(
    'writes the files left to copy and no count of sequences: %i, time-lapse %s',
    async (files, timeLapse, summary) => {
      await readTheCard(
        givenAgainApi(toCopy('NeverCopied', OUTSIDE_FILES.slice(0, files))),
        timeLapse,
      );

      expect(confirmation()).toHaveTextContent(summary);
    },
  );

  // A file held under the deployment that takes the card stays to copy when she answers E11.
  it('leaves out only the files of another deployment, once she answers (E11.2)', async () => {
    const [here] = OUTSIDE_FILES;
    const [recorded] = RECORDED;
    const [elsewhere] = IN_OTHER_DEPLOYMENT.slice(5);
    if (here === undefined || recorded === undefined || elsewhere === undefined) {
      throw new Error('the fixtures hold too few files');
    }
    const api = givenAgainApi(toCopy('FailedCheck', [here, elsewhere.file])).answer(
      '/media/list_files_in_other_deployment',
      done([{ ...recorded, file: here }, elsewhere]),
    );
    const user = await readTheCard(api);
    expect(confirmation()).toHaveTextContent(CONFIRM.summaryAgain(2));

    await user.click(screen.getByRole('button', { name: OTHER_DEPLOYMENT.leaveOut }));

    expect(confirmation()).toHaveTextContent(CONFIRM.summaryAgain(1));
  });

  it('says that every file is recorded and holds the button, with the other ways out open', async () => {
    const api = givenAgainApi([]);
    const user = await readTheCard(api);

    expect(confirmation()).toHaveTextContent(CONFIRM.allRecorded);
    expect(importButton()).toBeDisabled();
    expect(importButton()).toHaveAccessibleDescription(CONFIRM.allRecorded);
    expect(screen.getByRole('button', { name: 'Cancelar la importación' })).toBeEnabled();
    expect(screen.getByRole('button', { name: 'Volver al paso 1' })).toBeEnabled();

    // A list with nothing left to copy is read too, so a later reading keeps it.
    await user.click(screen.getByRole('button', { name: 'Usar 60\u00a0s' }));
    await screen.findByText('secuencias con 60 s');
    expect(api.calls.filter(({ path }) => path === '/media/list_files_to_copy_again')).toHaveLength(
      1,
    );
  });

  it('leaves out of the count a file of the list that she leaves on the card', async () => {
    const files = [...WITHOUT_TIME_FILES.slice(0, 1), ...OUTSIDE_FILES.slice(0, 1)];
    const api = givenAgainApi(toCopy('NeverCopied', files)).answer(
      '/media/list_files_without_time',
      done(WITHOUT_TIME_FILES.slice(0, 1)),
    );
    const user = await readTheCard(api);
    expect(confirmation()).toHaveTextContent(CONFIRM.summaryAgain(2));
    await user.click(screen.getByRole('button', { name: WITHOUT_TIME.importThem }));
    expect(confirmation()).toHaveTextContent(CONFIRM.summaryAgain(2));

    await user.click(screen.getByRole('button', { name: WITHOUT_TIME.leaveOut }));

    expect(confirmation()).toHaveTextContent(CONFIRM.summaryAgain(1));
  });

  // A core whose import another computer's change of the deployment stops (UC-14 E17).
  function stoppedByAChange(api: FakeLocalApi): FakeLocalApi {
    return api
      .answer('/media/import_card', {
        outcome: CallOutcome.Refused,
        refusal: { status: 409, body: { exception: 'DeploymentChangedMeanwhile' } },
      } as never)
      .answer(
        '/field_register/get_deployment_status',
        done({ deployment: RETRIEVAL.deployment, deleted: true, start: null, end: null }),
      );
  }

  async function importUntilStopped(user: User): Promise<void> {
    await user.click(importButton());
    await screen.findByRole('button', { name: 'Restaurar el despliegue' });
  }

  const asked = (api: FakeLocalApi, list: OperationPath): number =>
    api.calls.filter(({ path }) => path === list).length;

  it.each([
    ['a new card', () => mainFlowApi(SIX), 1],
    [
      'a card given again',
      () => givenAgainApi(toCopy('NeverCopied', OUTSIDE_FILES.slice(0, 2))),
      2,
    ],
  ])(
    'asks again what PACHA holds after a copy that a change of the deployment stopped: %s',
    async (_, core, listsToCopy) => {
      const api = stoppedByAChange(core());
      const user = await readTheCard(api);
      await importUntilStopped(user);
      // The stopped copy left one file of the card to copy.
      api
        .answer('/media/list_files_in_other_deployment', done(RECORDED))
        .answer(
          '/media/list_files_to_copy_again',
          done(toCopy('NeverCopied', OUTSIDE_FILES.slice(0, 1))),
        );

      await user.click(screen.getByRole('button', { name: 'Restaurar el despliegue' }));

      expect(await screen.findByText(CONFIRM.summaryAgain(1))).toBeVisible();
      await user.click(screen.getByRole('button', { name: 'Usar 60\u00a0s' }));
      await screen.findByText('secuencias con 60 s');
      // A later reading of the same card keeps the lists, which no copy changed since.
      expect(asked(api, '/media/list_files_in_other_deployment')).toBe(2);
      expect(asked(api, '/media/list_files_to_copy_again')).toBe(listsToCopy);
    },
  );

  it('asks again what PACHA holds when the first reading after a stopped copy fails', async () => {
    const api = stoppedByAChange(mainFlowApi(SIX));
    const user = await readTheCard(api);
    await importUntilStopped(user);
    api.answer('/media/list_files_in_other_deployment', { outcome: CallOutcome.CoreUnavailable });
    await user.click(screen.getByRole('button', { name: 'Restaurar el despliegue' }));
    await screen.findByRole('alert');
    api
      .answer('/media/list_files_in_other_deployment', done(RECORDED))
      .answer(
        '/media/list_files_to_copy_again',
        done(toCopy('NeverCopied', OUTSIDE_FILES.slice(0, 1))),
      );

    await user.click(screen.getByRole('button', { name: 'Usar 60\u00a0s' }));

    expect(await screen.findByText(CONFIRM.summaryAgain(1))).toBeVisible();
  });
});

describe('the count of a card that no import recorded', () => {
  it('counts every file, and its result keeps the count of the files copied', async () => {
    const api = mainFlowApi(SIX).answer(
      '/media/get_card_import_result',
      done(
        resultOf({
          media_recorded: 6,
          media_copied: 5,
          unverified_files: OUTSIDE_FILES.slice(0, 1),
        }),
      ),
    );
    const user = await readTheCard(api);
    expect(confirmation()).toHaveTextContent(CONFIRM.summary(6, 3));

    await importAndReadTheResult(user);

    expect(screen.getByText('5 archivos copiados y verificados.')).toBeVisible();
    // The core would name every file of a new card as never copied, so the screen asks nothing.
    expect(api.calls.map(({ path }) => path)).not.toContain('/media/list_files_to_copy_again');
  });

  // Another computer copied the file that she left out, while this one copied the card.
  it('keeps the count of the files copied when another computer recorded more (E16)', async () => {
    const api = mainFlowApi(SIX)
      .answer('/media/list_files_without_time', done(WITHOUT_TIME_FILES.slice(0, 1)))
      .answer(
        '/media/get_card_import_result',
        done(
          resultOf({
            media_recorded: 6,
            media_copied: 6,
            files_left_out: WITHOUT_TIME_FILES.slice(0, 1),
          }),
        ),
      );
    const user = await readTheCard(api);
    await user.click(screen.getByRole('button', { name: WITHOUT_TIME.leaveOut }));

    await importAndReadTheResult(user);

    expect(screen.getByText('6 archivos copiados y verificados · 1 dejado fuera.')).toBeVisible();
  });

  // Another computer began the card before this one, after the preview found none of it.
  it.each([
    ['it added four files', { added_files: 4 }, AGAIN.subtitle(0, 4)],
    ['it replaced two and added none', { replaced_files: 2 }, AGAIN.subtitle(2, 0)],
  ])(
    'counts what this import copied when the core finds files of an earlier one (E16): %s',
    async (_, changes, subtitle) => {
      const api = mainFlowApi(SIX).answer(
        '/media/get_card_import_result',
        done(resultOf({ media_recorded: 6, media_copied: 6, ...changes })),
      );
      const user = await readTheCard(api);

      await importAndReadTheResult(user);

      expect(screen.getByText(subtitle)).toBeVisible();
    },
  );

  it.each([
    ['one of its four files failed', 4, 0, 1, AGAIN.subtitle(0, 3)],
    ['another computer recorded a failed file first', 1, 0, 2, AGAIN.subtitle(0, 0)],
    ['it replaced one file and another failed', 0, 1, 1, AGAIN.subtitle(1, 0)],
  ])(
    'leaves out of that count the files whose copy failed (E16): %s',
    async (_, added, replaced, unverified, subtitle) => {
      const api = mainFlowApi(SIX).answer(
        '/media/get_card_import_result',
        done(
          resultOf({
            media_recorded: 6,
            media_copied: 4,
            added_files: added,
            replaced_files: replaced,
            unverified_files: OUTSIDE_FILES.slice(0, unverified),
          }),
        ),
      );
      const user = await readTheCard(api);

      await importAndReadTheResult(user);

      expect(screen.getByText(subtitle)).toBeVisible();
    },
  );

  // An earlier card of the same deployment holds photos that this card kept, so the files held
  // under the deployment do not make this card's import a repeated one.
  it('keeps the count of a new card that holds photos of an earlier card', async () => {
    const api = givenAgainApi(toCopy('NeverCopied', OUTSIDE_FILES.slice(0, 2))).answer(
      '/media/get_card_import_result',
      done(resultOf({ media_recorded: 2, media_copied: 2 })),
    );
    const user = await readTheCard(api);

    await importAndReadTheResult(user);

    expect(screen.getByText('2 archivos copiados y verificados.')).toBeVisible();
  });

  it('counts once a file that she leaves out for two reasons', async () => {
    const [first] = WITHOUT_TIME_FILES;
    const [second, third] = IN_OTHER_DEPLOYMENT;
    if (first === undefined || second === undefined || third === undefined) {
      throw new Error('the fixtures hold too few files');
    }
    const api = mainFlowApi(SIX)
      .answer('/media/list_files_without_time', done([first]))
      .answer('/media/list_files_in_other_deployment', done([{ ...second, file: first }, third]));
    const user = await readTheCard(api);

    await user.click(screen.getByRole('button', { name: WITHOUT_TIME.leaveOut }));
    await user.click(screen.getByRole('button', { name: OTHER_DEPLOYMENT.leaveOut }));

    expect(confirmation()).toHaveTextContent(CONFIRM.summary(4, 3));
  });

  it.each([
    [false, 'PACHA copia 1 archivo, lo comprueba con su huella y arma 1 secuencia.'],
    [true, 'PACHA copia 1 archivo y lo comprueba con su huella; cada foto es una secuencia.'],
  ])('writes one file in the singular, time-lapse %s', async (timeLapse, summary) => {
    await readTheCard(mainFlowApi(previewOf({ file_count: 1, sequence_count: 1 })), timeLapse);

    expect(confirmation()).toHaveTextContent(summary);
  });

  it('writes one copied file in the singular in the result', async () => {
    const api = mainFlowApi(previewOf({ file_count: 1, sequence_count: 1 })).answer(
      '/media/get_card_import_result',
      done(resultOf({ media_recorded: 1, media_copied: 1 })),
    );
    const user = await readTheCard(api);

    await importAndReadTheResult(user);

    expect(screen.getByText('1 archivo copiado y verificado.')).toBeVisible();
  });

  it.each([
    [
      'she leaves out the rest',
      '/media/list_files_without_time',
      done(WITHOUT_TIME_FILES.slice(0, 2)),
      WITHOUT_TIME.leaveOut,
      CONFIRM.allLeftOut,
    ],
    [
      'another deployment holds them',
      '/media/list_files_in_other_deployment',
      done(IN_OTHER_DEPLOYMENT.slice(0, 2)),
      OTHER_DEPLOYMENT.leaveOut,
      CONFIRM.allRecorded,
    ],
  ] as const)(
    'holds the button once no file is left to copy, when %s',
    async (_, path, answer, leaveOut, text) => {
      const api = mainFlowApi(previewOf({ file_count: 2 })).answer(path, answer as never);
      const user = await readTheCard(api);

      await user.click(screen.getByRole('button', { name: leaveOut }));

      expect(confirmation()).toHaveTextContent(text);
      expect(importButton()).toBeDisabled();
    },
  );
});

// A core that holds each preview after the first until the test lets it end.
class HeldPreviews implements LocalApi {
  readonly #fake: FakeLocalApi;
  #previews = 0;
  #held: (() => void) | undefined;

  constructor(fake: FakeLocalApi) {
    this.#fake = fake;
  }

  call<P extends OperationPath>(path: P, input: OperationInput<P>): Promise<OperationResult<P>> {
    const answer = this.#fake.call(path, input);
    if (path !== '/media/get_card_import_preview') {
      return answer;
    }
    this.#previews += 1;
    if (this.#previews === 1) {
      return answer;
    }
    return new Promise((resolve) => {
      this.#held = () => {
        resolve(answer);
      };
    });
  }

  onListChanged(listener: (list: ShellList) => void): () => void {
    return this.#fake.onListChanged(listener);
  }

  release(): void {
    this.#held?.();
  }
}

describe('the import and the interval (UC-14 E9)', () => {
  it('holds the button while the field shows 0, and says why with the field’s message', async () => {
    const user = await readTheCard(mainFlowApi());

    await user.clear(intervalField());
    await user.type(intervalField(), '0');

    expect(importButton()).toBeDisabled();
    expect(importButton()).toHaveAccessibleDescription(INTERVAL.invalid);
    await user.clear(intervalField());
    await user.type(intervalField(), '30');
    expect(importButton()).toBeEnabled();
    expect(importButton()).not.toHaveAccessibleDescription();
  });

  it('holds the button until the preview of another interval comes back', async () => {
    const api = new HeldPreviews(mainFlowApi());
    const user = await readTheCard(api);

    await user.clear(intervalField());
    await user.type(intervalField(), '45');
    expect(importButton()).toHaveAccessibleDescription(INTERVAL.unread);
    // «Escribe otro valor» belongs to a refused value only (UC-14 E9).
    expect(screen.queryByText(INTERVAL.another)).toBeNull();
    await user.keyboard('{Enter}');
    // A long reading keeps the button disabled, and the field says why.
    expect(importButton()).toBeDisabled();
    expect(importButton()).toHaveAccessibleDescription(INTERVAL.reading);

    api.release();

    await waitFor(() => {
      expect(importButton()).toBeEnabled();
    });
  });

  it('holds the button while PACHA reads the card for another visit', async () => {
    const api = new HeldPreviews(mainFlowApi(anotherVisitPreview()));
    const user = await readTheCard(api);

    await user.click(screen.getByRole('button', { name: /^31 oct 2025 Recogida/u }));

    expect(importButton()).toBeDisabled();
    api.release();
    await waitFor(() => {
      expect(importButton()).toBeEnabled();
    });
  });

  it('lets her import once PACHA reads the interval that it suggests', async () => {
    const user = await readTheCard(mainFlowApi());

    await user.click(screen.getByRole('button', { name: 'Usar 60\u00a0s' }));

    await screen.findByText('secuencias con 60 s');
    expect(intervalField()).toHaveValue('60');
    expect(importButton()).toBeEnabled();
  });

  it('keeps the button held when the preview of another interval fails', async () => {
    const api = mainFlowApi();
    const user = await readTheCard(api);
    api.answer('/media/get_card_import_preview', { outcome: CallOutcome.CoreUnavailable });

    await user.clear(intervalField());
    await user.type(intervalField(), '45{Enter}');
    await screen.findByRole('alert');

    expect(importButton()).toBeDisabled();
    expect(importButton()).toHaveAccessibleDescription(INTERVAL.unread);
  });

  it('lets the keyboard alone reach the field, hear its message and import', async () => {
    const api = mainFlowApi();
    const user = await readTheCard(api);
    for (let steps = 0; steps < 30 && document.activeElement !== intervalField(); steps += 1) {
      await user.tab();
    }
    expect(intervalField()).toHaveFocus();
    await user.keyboard('{Control>}a{/Control}0');

    expect(intervalField()).toHaveAccessibleDescription(INTERVAL.invalid);
    expect(importButton()).toBeDisabled();
    await user.keyboard('{Control>}a{/Control}30');
    for (let steps = 0; steps < 30 && document.activeElement !== importButton(); steps += 1) {
      await user.tab();
    }
    expect(importButton()).toHaveFocus();
    await user.keyboard('{Enter}');

    await screen.findByRole('heading', { level: 1, name: 'Tarjeta ST03_R4 importada' });
    expect(screen.getByText('Ingestado')).toBeVisible();
  });
});
