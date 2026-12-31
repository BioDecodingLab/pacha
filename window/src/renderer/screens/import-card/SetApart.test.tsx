import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react';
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
  type OperationResult,
} from '../../api/local-api.ts';
import {
  anotherVisitPreview,
  ARRIVAL_QUESTION,
  COORDINATOR,
  HoldingLocalApi,
  DELETED_DEPLOYMENT,
  done,
  FOLDER,
  FOUND_REVISION,
  IN_OTHER_DEPLOYMENT,
  mainFlowApi,
  NEXT_REVISION,
  OUTSIDE_FILES,
  OTHER_CAMERA_FILES,
  previewOf,
  RECORDED_ELSEWHERE,
  resultOf,
  RETRIEVAL,
  SAME_NAME_FILES,
  SECOND_CAMERA_REVISION,
  WITHOUT_TIME_FILES,
} from './fixtures.ts';
import { Recorder, recordedElsewhere } from './import-flow.ts';
import { ImportCardScreen } from './ImportCardScreen.tsx';
import { ElsewhereCards } from './SetApartCards.tsx';
import { CONFIRM, ELSEWHERE, OTHER_CAMERA, OTHER_DEPLOYMENT, OUTSIDE, SAME_NAME } from './texts.ts';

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

function show(api: LocalApi): ReturnType<typeof userEvent.setup> {
  render(
    <CurrentPersonProvider person={COORDINATOR}>
      <LocalApiProvider api={api}>
        <ImportCardScreen />
      </LocalApiProvider>
    </CurrentPersonProvider>,
  );
  return userEvent.setup();
}

async function readTheCard(user: ReturnType<typeof userEvent.setup>): Promise<void> {
  await user.type(screen.getByRole('textbox', { name: 'Carpeta de la tarjeta' }), FOLDER);
  await user.click(screen.getByRole('button', { name: 'Leer la tarjeta' }));
  await screen.findByRole('heading', { name: 'Lo que PACHA leyó antes de copiar' });
}

function inputsOf(api: FakeLocalApi, path: string): unknown[] {
  return api.calls.filter((call) => call.path === path).map((call) => call.input);
}

function importButton(): HTMLElement {
  return screen.getByRole('button', { name: 'Importar y verificar' });
}

// The tile of the revision of 5 dic 2025, a visit of the station's next deployment.
function visitOf5Dec(): HTMLElement {
  return screen.getByRole('button', { name: /^5 dic 2025 Revisión/u });
}

// Step 2 keeps the old reading on screen until the new one ends, and only the new one marks the
// visit as chosen.
async function chooseTheVisitOf5Dec(user: ReturnType<typeof userEvent.setup>): Promise<void> {
  await user.click(visitOf5Dec());
  await screen.findByRole('button', { name: /^5 dic 2025 Revisión.*Visita elegida$/u });
}

// A core that answers the first reading of the card at once and holds every later preview until
// the test lets it end, as a core under load answers late.
class SlowLaterPreviews implements LocalApi {
  readonly fake: FakeLocalApi;
  readonly #held: (() => void)[] = [];
  #previews = 0;

  constructor(fake: FakeLocalApi) {
    this.fake = fake;
  }

  call<P extends OperationPath>(path: P, input: OperationInput<P>): Promise<OperationResult<P>> {
    const answer = this.fake.call(path, input);
    if (path !== '/media/get_card_import_preview') {
      return answer;
    }
    this.#previews += 1;
    if (this.#previews === 1) {
      return answer;
    }
    return new Promise((resolve) => {
      this.#held.push(() => {
        resolve(answer);
      });
    });
  }

  onListChanged(listener: (list: ShellList) => void): () => void {
    return this.fake.onListChanged(listener);
  }

  release(): void {
    for (const resolve of this.#held.splice(0)) {
      resolve();
    }
  }
}

function intervalField(): HTMLElement {
  return screen.getByRole('textbox', { name: 'Intervalo de agrupación (segundos)' });
}

// A preview that leaves the error on arrival empty for a visit whose arrival photo lies beyond
// the tolerance, so PACHA asks about the photo (UC-14 E19.1).
const ASKING_ARRIVAL = previewOf({
  clock_errors_on_arrival: [{ visit: FOUND_REVISION.visit, source: 'ArrivalPhoto', error: null }],
});

const CHANGED_MEANWHILE = {
  outcome: CallOutcome.Refused,
  refusal: { status: 409, body: { exception: 'DeploymentChangedMeanwhile' } },
} as const;

describe('the lists of step 2', () => {
  it('reads each list once for the card folder and keeps them when she changes the interval', async () => {
    const api = mainFlowApi();
    const user = show(api);
    await readTheCard(user);
    await user.clear(intervalField());
    await user.type(intervalField(), '45{Enter}');
    // The heading stays on screen during the reading, so the count of the new interval tells
    // that the reading ended.
    await screen.findByText('secuencias con 45 s');

    const folder = { coordinator: COORDINATOR, card_folder: FOLDER };
    expect(inputsOf(api, '/media/list_files_without_time')).toEqual([folder]);
    expect(inputsOf(api, '/media/list_same_name_files')).toEqual([folder]);
    expect(inputsOf(api, '/media/list_files_in_other_deployment')).toEqual([folder]);
    expect(inputsOf(api, '/media/list_files_of_other_camera')).toEqual([
      { ...folder, deployment: RETRIEVAL.deployment },
    ]);
    expect(inputsOf(api, '/media/get_card_import_preview').at(-1)).toEqual(
      expect.objectContaining({
        request: expect.objectContaining({ grouping_interval: 'PT45S' }) as unknown,
      }),
    );
    expect(inputsOf(api, '/media/get_arrival_photo_question')).toEqual([]);
  });

  // Enter starts the reading, and the reading disables the field, which then loses its focus while
  // the choices still hold 30 s. The held preview keeps the field disabled until that blur fires.
  it('reads the card once for one interval, though the field loses its focus during the reading', async () => {
    const slow = new SlowLaterPreviews(mainFlowApi());
    const user = show(slow);
    await readTheCard(user);
    const field = intervalField();
    await user.clear(field);
    await user.type(field, '45{Enter}');
    await waitFor(() => {
      expect(field).not.toHaveFocus();
    });

    slow.release();
    await screen.findByText('secuencias con 45 s');

    expect(inputsOf(slow.fake, '/media/get_card_import_preview')).toHaveLength(2);
  });

  // get_arrival_photo_question runs only for a preview that asks about an arrival photo.
  it.each([
    ['/media/list_files_without_time', previewOf()],
    ['/media/list_files_of_other_camera', previewOf()],
    ['/media/list_same_name_files', previewOf()],
    ['/media/list_files_in_other_deployment', previewOf()],
    ['/media/get_arrival_photo_question', ASKING_ARRIVAL],
    ['/media/list_files_to_copy_again', previewOf()],
  ] as const)(
    'stays at step 1 with the reason when %s fails, since every file needs her answer',
    async (path, preview) => {
      // Only a card given again asks for the files to copy again (UC-14 V1.1).
      const recorded = IN_OTHER_DEPLOYMENT.slice(0, 1).map((row) => ({
        ...row,
        deployment: RETRIEVAL.deployment,
      }));
      const api = mainFlowApi(preview)
        .answer('/media/list_files_in_other_deployment', done(recorded))
        .answer(path, { outcome: CallOutcome.CoreUnavailable });
      const user = show(api);

      await user.type(screen.getByRole('textbox', { name: 'Carpeta de la tarjeta' }), FOLDER);
      await user.click(screen.getByRole('button', { name: 'Leer la tarjeta' }));

      expect(await screen.findByRole('alert')).toHaveTextContent(
        'PACHA no responde en esta computadora.',
      );
      expect(
        screen.queryByRole('heading', { name: 'Lo que PACHA leyó antes de copiar' }),
      ).not.toBeInTheDocument();
    },
  );
});

describe('files without a readable time (E5)', () => {
  it('lists the six files and imports only after she chooses, with her choice', async () => {
    const api = mainFlowApi().answer('/media/list_files_without_time', done(WITHOUT_TIME_FILES));
    const user = show(api);
    await readTheCard(user);
    const card = screen.getByRole('region', { name: 'Archivos sin hora legible' });

    expect(within(card).getAllByRole('listitem')).toHaveLength(6);
    expect(within(card).getByText('6 archivos de ST03_R4')).toBeInTheDocument();
    expect(importButton()).toBeDisabled();
    expect(
      screen.getByText(
        'Antes de importar, di arriba qué hace PACHA con los archivos sin hora legible.',
      ),
    ).toBeInTheDocument();

    await user.click(within(card).getByRole('button', { name: 'Dejar fuera' }));
    expect(within(card).getByRole('button', { name: 'Dejar fuera' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    await user.click(importButton());
    await screen.findByRole('heading', { level: 1, name: 'Tarjeta ST03_R4 importada' });

    expect(inputsOf(api, '/media/import_card')).toEqual([
      expect.objectContaining({
        confirmation: expect.objectContaining({ files_without_time: 'LeaveOut' }) as unknown,
      }),
    ]);
  });

  it('sends the file system date when she imports them that way', async () => {
    const api = mainFlowApi().answer('/media/list_files_without_time', done(WITHOUT_TIME_FILES));
    const user = show(api);
    await readTheCard(user);

    await user.click(screen.getByRole('button', { name: 'Importar con la fecha del archivo' }));
    await user.click(importButton());
    await screen.findByRole('heading', { level: 1, name: 'Tarjeta ST03_R4 importada' });

    expect(inputsOf(api, '/media/import_card')).toEqual([
      expect.objectContaining({
        confirmation: expect.objectContaining({
          files_without_time: 'ImportWithFileSystemDate',
        }) as unknown,
      }),
    ]);
  });
});

describe('a file that cannot be read (E6)', () => {
  it('marks the one video unreadable in the result, says why and that PACHA keeps it', async () => {
    const api = mainFlowApi().answer(
      '/media/get_card_import_result',
      done(
        resultOf({
          unreadable_videos: [{ file_name: '09210007.AVI', reason: 'EndsBeforeLastFrame' }],
        }),
      ),
    );
    const user = show(api);
    await readTheCard(user);

    await user.click(importButton());

    expect(
      await screen.findByText('09210007.AVI: el video termina antes de su último cuadro'),
    ).toBeInTheDocument();
    expect(screen.getByText('1 archivo que no se puede leer')).toBeInTheDocument();
    expect(screen.getByText(/^PACHA lo guarda como medio del despliegue/u)).toBeInTheDocument();
  });
});

describe('files of another camera (E7)', () => {
  // Each answer names the deployment of a visit of another camera by that visit's day.
  const SECOND_CAMERA_OPTION = OTHER_CAMERA.option('ST03', SECOND_CAMERA_REVISION.moment);
  const FIRST_CAMERA_OPTION = OTHER_CAMERA.option('ST03', RETRIEVAL.moment);

  it('places the files in the second camera’s deployment and reads the card again', async () => {
    const api = mainFlowApi(previewOf({ other_visit_candidates: [SECOND_CAMERA_REVISION] })).answer(
      '/media/list_files_of_other_camera',
      done(OTHER_CAMERA_FILES),
    );
    const user = show(api);
    await readTheCard(user);
    const card = screen.getByRole('region', { name: 'Fotos de otra cámara' });
    expect(within(card).getByText('y 200 más')).toBeInTheDocument();
    expect(importButton()).toBeDisabled();

    await user.click(within(card).getByRole('button', { name: SECOND_CAMERA_OPTION }));
    await screen.findByText('PACHA lee la tarjeta otra vez con estos archivos en ese despliegue.');

    const placements = OTHER_CAMERA_FILES.map(({ file }) => ({
      deployment: SECOND_CAMERA_REVISION.deployment,
      file,
    }));
    const [, again] = inputsOf(api, '/media/get_card_import_preview');
    expect(again).toEqual(
      expect.objectContaining({
        request: expect.objectContaining({ file_placements: placements }) as unknown,
      }),
    );
    expect(screen.getByRole('button', { name: SECOND_CAMERA_OPTION })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    expect(importButton()).toBeEnabled();
  });

  // The list depends on the camera of the taking deployment, so the visit of the second camera
  // turns the first camera's files into the files of another camera (UC-14 E7.1, D-683).
  it('reads the list again and asks again once she takes the second camera’s visit', async () => {
    const firstCameraFiles = OTHER_CAMERA_FILES.slice(0, 4);
    const api = mainFlowApi(previewOf({ other_visit_candidates: [SECOND_CAMERA_REVISION] })).answer(
      '/media/list_files_of_other_camera',
      done(OTHER_CAMERA_FILES),
    );
    const user = show(api);
    await readTheCard(user);
    await user.click(screen.getByRole('button', { name: SECOND_CAMERA_OPTION }));
    await waitFor(() => {
      expect(importButton()).toBeEnabled();
    });

    api.answer('/media/list_files_of_other_camera', done(firstCameraFiles));
    await user.click(screen.getByRole('button', { name: /^26 sep 2025 Revisión/u }));
    await screen.findByRole('button', { name: /^26 sep 2025 Revisión.*Visita elegida$/u });

    const folder = { coordinator: COORDINATOR, card_folder: FOLDER };
    expect(inputsOf(api, '/media/list_files_of_other_camera')).toEqual([
      { ...folder, deployment: RETRIEVAL.deployment },
      { ...folder, deployment: SECOND_CAMERA_REVISION.deployment },
    ]);
    const card = screen.getByRole('region', { name: OTHER_CAMERA.title });
    expect(within(card).getByText(OTHER_CAMERA.subtitle(4))).toBeInTheDocument();
    expect(within(card).queryByRole('button', { name: SECOND_CAMERA_OPTION })).toBeNull();
    const firstCameraOption = within(card).getByRole('button', { name: FIRST_CAMERA_OPTION });
    expect(firstCameraOption).toHaveAttribute('aria-pressed', 'false');
    expect(importButton()).toBeDisabled();

    await user.click(firstCameraOption);
    await waitFor(() => {
      expect(importButton()).toBeEnabled();
    });
    await user.click(importButton());
    await screen.findByRole('heading', { level: 1, name: 'Tarjeta ST03_R4 importada' });

    expect(inputsOf(api, '/media/import_card')).toEqual([
      expect.objectContaining({
        confirmation: expect.objectContaining({
          visit: SECOND_CAMERA_REVISION.visit,
          file_placements: firstCameraFiles.map(({ file }) => ({
            deployment: RETRIEVAL.deployment,
            file,
          })),
        }) as unknown,
      }),
    ]);
  });

  it('says so and keeps the import stopped when no visit belongs to another camera', async () => {
    const api = mainFlowApi().answer('/media/list_files_of_other_camera', done(OTHER_CAMERA_FILES));
    const user = show(api);
    await readTheCard(user);

    expect(
      screen.getByText(/^Ninguna visita de esta tarjeta es de otra cámara/u),
    ).toBeInTheDocument();
    expect(importButton()).toBeDisabled();
  });
});

describe('two files with one name (E10)', () => {
  it('shows both by their time and size and lets her import', async () => {
    const api = mainFlowApi().answer('/media/list_same_name_files', done(SAME_NAME_FILES));
    const user = show(api);
    await readTheCard(user);
    const card = screen.getByRole('region', { name: 'Mismo nombre, distinto contenido' });

    expect(within(card).getByText('06120001.JPG')).toBeInTheDocument();
    // The lines carry the screen's own spaces, so the test compares them with its texts.
    expect([...card.querySelectorAll('dd')].map((line) => line.textContent)).toEqual([
      SAME_NAME.file('2025-09-03T07:12:00-05:00', 4_310_000),
      SAME_NAME.file('2025-10-02T18:40:00-05:00', 4_020_000),
    ]);
    expect(importButton()).toBeEnabled();
  });
});

describe('files already under another deployment (E11)', () => {
  it('shows them with their deployment and imports once she leaves them out', async () => {
    const api = mainFlowApi().answer(
      '/media/list_files_in_other_deployment',
      done(IN_OTHER_DEPLOYMENT),
    );
    const user = show(api);
    await readTheCard(user);
    const card = screen.getByRole('region', { name: 'Fotos ya registradas en otro despliegue' });

    expect(
      within(card).getByRole('heading', { name: '120 archivos en ST04 · Campaña de prueba 2026' }),
    ).toBeInTheDocument();
    expect(importButton()).toBeDisabled();

    await user.click(within(card).getByRole('button', { name: 'Dejarlas fuera' }));

    expect(within(card).getByRole('button', { name: 'Dejarlas fuera' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    expect(importButton()).toBeEnabled();
    expect(inputsOf(api, '/media/get_card_import_preview')).toHaveLength(1);
  });

  // A card given again after a cut copy holds files that PACHA already keeps under the deployment
  // that takes it (UC-14 V1), and the query lists them with that deployment.
  const takingFiles = IN_OTHER_DEPLOYMENT.slice(0, 3).map((row) => ({
    ...row,
    deployment: RETRIEVAL.deployment,
    code: 'ST03',
    survey_name: null,
  }));

  it('shows no card and lets her import when every file sits under the taking deployment', async () => {
    const api = mainFlowApi()
      .answer('/media/list_files_in_other_deployment', done(takingFiles))
      // The copy was cut, so one file still waits for its copy.
      .answer(
        '/media/list_files_to_copy_again',
        done(OUTSIDE_FILES.slice(0, 1).map((file) => ({ file, problem: 'NeverCopied' }))),
      );
    const user = show(api);
    await readTheCard(user);

    expect(
      screen.queryByRole('region', { name: 'Fotos ya registradas en otro despliegue' }),
    ).not.toBeInTheDocument();
    expect(screen.queryByText(CONFIRM.otherDeploymentFirst)).not.toBeInTheDocument();
    expect(importButton()).toBeEnabled();
  });

  it('lists only the files of other deployments when the taking deployment holds some', async () => {
    const api = mainFlowApi().answer(
      '/media/list_files_in_other_deployment',
      done([...takingFiles, ...IN_OTHER_DEPLOYMENT]),
    );
    const user = show(api);
    await readTheCard(user);
    const card = screen.getByRole('region', { name: 'Fotos ya registradas en otro despliegue' });

    expect(within(card).getByText(OTHER_DEPLOYMENT.subtitle(120))).toBeInTheDocument();
    expect(within(card).getAllByRole('heading', { level: 3 })).toHaveLength(1);
    expect(within(card).queryByText(/archivos en ST03/u)).not.toBeInTheDocument();
  });

  it('judges the files by the visit she chose and drops the card once it takes them', async () => {
    const api = mainFlowApi(anotherVisitPreview())
      .answer(
        '/media/list_files_in_other_deployment',
        done(IN_OTHER_DEPLOYMENT.map((row) => ({ ...row, deployment: NEXT_REVISION.deployment }))),
      )
      // Once the visit takes them, the card is given again, with a file that still waits.
      .answer(
        '/media/list_files_to_copy_again',
        done(OUTSIDE_FILES.slice(0, 1).map((file) => ({ file, problem: 'NeverCopied' }))),
      );
    const user = show(api);
    await readTheCard(user);
    expect(importButton()).toBeDisabled();

    await user.click(screen.getByRole('button', { name: /^5 dic 2025 Revisión/u }));
    await screen.findByRole('button', { name: /^5 dic 2025 Revisión.*Visita elegida$/u });

    expect(
      screen.queryByRole('region', { name: 'Fotos ya registradas en otro despliegue' }),
    ).not.toBeInTheDocument();
    await waitFor(() => {
      expect(importButton()).toBeEnabled();
    });
  });
});

describe('the question on an arrival photo (E19)', () => {
  const asking = ASKING_ARRIVAL;

  const yes = {
    visit: ARRIVAL_QUESTION.visit,
    arrival_photo: ARRIVAL_QUESTION.arrival_photo,
    shows_team_arriving: true,
  };

  it('asks with the preview’s request and reads the card again with her answer', async () => {
    const api = mainFlowApi(asking);
    const user = show(api);
    await readTheCard(user);
    const card = screen.getByRole('region', { name: '¿Esta foto muestra al equipo llegando?' });
    expect(within(card).getByText('09260412.JPG')).toBeInTheDocument();
    expect(within(card).getByText('26 sep 2025 06:40')).toBeInTheDocument();
    expect(within(card).getByText('26 sep 2025 11:40')).toBeInTheDocument();
    expect(importButton()).toBeDisabled();
    const [first] = inputsOf(api, '/media/get_card_import_preview') as {
      request: unknown;
    }[];
    expect(inputsOf(api, '/media/get_arrival_photo_question')).toEqual([
      { coordinator: COORDINATOR, request: first?.request },
    ]);

    api.answer('/media/get_card_import_preview', done(previewOf()));
    await user.click(within(card).getByRole('button', { name: 'Sí, muestra la llegada' }));
    // Step 2 shows the old reading, with its question, until the new one ends.
    await waitFor(() => {
      expect(importButton()).toBeEnabled();
    });

    const [, again] = inputsOf(api, '/media/get_card_import_preview');
    expect(again).toEqual(
      expect.objectContaining({
        request: expect.objectContaining({ arrival_photo_answers: [yes] }) as unknown,
      }),
    );
    expect(
      screen.queryByRole('region', { name: '¿Esta foto muestra al equipo llegando?' }),
    ).not.toBeInTheDocument();
    expect(importButton()).toBeEnabled();
  });

  // import_card reads her answer from its confirmation, never from the preview, and corrects the
  // times by the error that the photo gives only after «Sí» (UC-14 E19.3).
  it('sends her «Sí» to the import, which corrects the times by that photo', async () => {
    const api = mainFlowApi(asking);
    const user = show(api);
    await readTheCard(user);
    api.answer('/media/get_card_import_preview', done(previewOf()));
    await user.click(screen.getByRole('button', { name: 'Sí, muestra la llegada' }));
    await waitFor(() => {
      expect(importButton()).toBeEnabled();
    });

    await user.click(importButton());
    await screen.findByRole('heading', { level: 1, name: 'Tarjeta ST03_R4 importada' });

    expect(inputsOf(api, '/media/import_card')).toEqual([
      expect.objectContaining({
        confirmation: expect.objectContaining({ arrival_photo_answers: [yes] }) as unknown,
      }),
    ]);
  });

  // After «No», PACHA has no evidence of the clock on arrival and asks about that photo no more,
  // even though the preview still leaves the error empty (UC-14 E19.3).
  it('sends «No» with the next reading and never asks about that photo again', async () => {
    const api = mainFlowApi(asking);
    const user = show(api);
    await readTheCard(user);
    const card = screen.getByRole('region', { name: '¿Esta foto muestra al equipo llegando?' });

    await user.click(within(card).getByRole('button', { name: 'No' }));
    await waitFor(() => {
      expect(importButton()).toBeEnabled();
    });

    const [, again] = inputsOf(api, '/media/get_card_import_preview');
    expect(again).toEqual(
      expect.objectContaining({
        request: expect.objectContaining({
          arrival_photo_answers: [
            {
              visit: ARRIVAL_QUESTION.visit,
              arrival_photo: ARRIVAL_QUESTION.arrival_photo,
              shows_team_arriving: false,
            },
          ],
        }) as unknown,
      }),
    );
    expect(inputsOf(api, '/media/get_arrival_photo_question')).toHaveLength(1);
    expect(
      screen.queryByRole('region', { name: '¿Esta foto muestra al equipo llegando?' }),
    ).not.toBeInTheDocument();
  });
});

const ELSEWHERE_PATH = '/media/list_files_recorded_by_other_import';

// The band of the 1 200 files of the fixture, which the coordinator recorded on another computer.
// Testing Library turns the screen's no-break spaces into plain ones before it compares.
const BAND_OF_1200 = ELSEWHERE.band(
  1200,
  2412,
  'ST03_R4',
  Recorder.Self,
  RECORDED_ELSEWHERE[0]?.imported_at ?? '',
  RECORDED_ELSEWHERE.at(-1)?.imported_at ?? '',
).replaceAll(' ', ' ');

// The values of the card «Archivos ya registrados»: files, who, from where and when.
function factsOfElsewhere(): (string | null)[] {
  const card = screen.getByRole('region', { name: 'Archivos ya registrados' });
  return [...card.querySelectorAll('dd')].map((value) => value.textContent);
}

function expectNoElsewhereCards(): void {
  expect(screen.queryByRole('region', { name: 'Archivos ya registrados' })).not.toBeInTheDocument();
  expect(screen.queryByRole('region', { name: 'Qué hace PACHA' })).not.toBeInTheDocument();
  expect(screen.queryByText(/desde otra computadora/u)).not.toBeInTheDocument();
  expect(screen.queryByText(ELSEWHERE.announce)).not.toBeInTheDocument();
}

// A copy that holds the answer of the first question about another computer's files until the
// test lets it end, as a core under load answers late.
class LateFirstElsewhere implements LocalApi {
  readonly #copying: HoldingLocalApi;
  #first: Promise<unknown> | undefined;
  #release: (() => void) | undefined;

  constructor(copying: HoldingLocalApi) {
    this.#copying = copying;
  }

  get fake(): FakeLocalApi {
    return this.#copying.fake;
  }

  call<P extends OperationPath>(path: P, input: OperationInput<P>): Promise<OperationResult<P>> {
    const answer = this.#copying.call(path, input);
    if (path !== ELSEWHERE_PATH || this.#first !== undefined) {
      return answer;
    }
    const late = new Promise<OperationResult<P>>((resolve) => {
      this.#release = () => {
        resolve(answer);
      };
    });
    this.#first = late;
    return late;
  }

  onListChanged(listener: (list: ShellList) => void): () => void {
    return this.fake.onListChanged(listener);
  }

  // Lets the first answer arrive and waits until the screen has read it.
  async releaseFirst(): Promise<void> {
    this.#release?.();
    await this.#first;
  }
}

describe('the card imported meanwhile from another computer (E16)', () => {
  it('names the files the other import recorded, by whom and between which times', () => {
    const files = RECORDED_ELSEWHERE.map((file) => ({ ...file, imported_by: 'another-person' }));
    const summary = recordedElsewhere(files, COORDINATOR);
    if (summary === undefined) {
      throw new Error('The fixture holds 1 200 files, so the summary exists.');
    }

    render(<ElsewhereCards summary={summary} total={2412} card="ST03_R4" />);

    expect(
      screen.getByText(
        '1 200 de los 2 412 archivos de ST03_R4 ya los registró otra persona coordinadora desde otra computadora, entre las 10:02 y las 10:15.',
      ),
    ).toBeInTheDocument();
    const card = screen.getByRole('region', { name: 'Archivos ya registrados' });
    // The count carries the screen's own spaces, so the test takes it from the texts.
    expect([...card.querySelectorAll('dd')].map((value) => value.textContent)).toEqual([
      ELSEWHERE.filesValue(1200, 2412),
      'Otra persona coordinadora',
      'Otra computadora',
      'Entre las 10:02 y las 10:15',
    ]);
  });

  it('asks for the card in hand at each change of the background work and with the result', async () => {
    const copying = new HoldingLocalApi(mainFlowApi());
    const user = show(copying);
    await readTheCard(user);
    await user.click(importButton());
    expect(inputsOf(copying.fake, ELSEWHERE_PATH)).toEqual([]);

    copying.fake.announce(ShellList.BackgroundTasks);
    await waitFor(() => {
      expect(inputsOf(copying.fake, ELSEWHERE_PATH)).toHaveLength(1);
    });
    copying.fake.announce(ShellList.BackgroundTasks);
    await waitFor(() => {
      expect(inputsOf(copying.fake, ELSEWHERE_PATH)).toHaveLength(2);
    });
    copying.release();
    await screen.findByRole('heading', { level: 1, name: 'Tarjeta ST03_R4 importada' });

    const asked = { coordinator: COORDINATOR, card_label: previewOf().card_label };
    expect(inputsOf(copying.fake, ELSEWHERE_PATH)).toEqual([asked, asked, asked]);
  });

  // An ordinary import meets no file of another computer, so it reads as main.4 describes.
  it('shows no band and no card while the answer is empty', async () => {
    const copying = new HoldingLocalApi(mainFlowApi());
    const user = show(copying);
    await readTheCard(user);
    await user.click(importButton());
    copying.fake.announce(ShellList.BackgroundTasks);
    await waitFor(() => {
      expect(inputsOf(copying.fake, ELSEWHERE_PATH)).toHaveLength(1);
    });

    expectNoElsewhereCards();

    copying.release();
    await screen.findByRole('heading', { level: 1, name: 'Tarjeta ST03_R4 importada' });

    expectNoElsewhereCards();
  });

  it('shows the cards during the copy once the answer holds files, and again with the result', async () => {
    const copying = new HoldingLocalApi(
      mainFlowApi().answer(ELSEWHERE_PATH, done(RECORDED_ELSEWHERE)),
    );
    const user = show(copying);
    await readTheCard(user);
    await user.click(importButton());
    expectNoElsewhereCards();

    copying.fake.announce(ShellList.BackgroundTasks);

    expect(await screen.findByText(BAND_OF_1200)).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 1, name: 'Importando ST03_R4' })).toBeVisible();
    expect(factsOfElsewhere()).toEqual([
      ELSEWHERE.filesValue(1200, 2412),
      'Tú',
      'Otra computadora',
      'Entre las 10:02 y las 10:15',
    ]);
    expect(screen.getByText(ELSEWHERE.announce)).toHaveAttribute('role', 'status');

    copying.release();
    await screen.findByRole('heading', { level: 1, name: 'Tarjeta ST03_R4 importada' });

    expect(screen.getByText(BAND_OF_1200)).toBeInTheDocument();
    expect(factsOfElsewhere()[0]).toBe(ELSEWHERE.filesValue(1200, 2412));
  });

  // When the other import is cancelled, its files leave the answer (V15), and the cards follow.
  it('follows a second answer that holds fewer files, then one that holds none', async () => {
    const copying = new HoldingLocalApi(
      mainFlowApi().answer(ELSEWHERE_PATH, done(RECORDED_ELSEWHERE)),
    );
    const user = show(copying);
    await readTheCard(user);
    await user.click(importButton());
    copying.fake.announce(ShellList.BackgroundTasks);
    await screen.findByText(BAND_OF_1200);

    copying.fake.answer(ELSEWHERE_PATH, done(RECORDED_ELSEWHERE.slice(0, 400)));
    copying.fake.announce(ShellList.BackgroundTasks);

    await waitFor(() => {
      expect(factsOfElsewhere()[0]).toBe(ELSEWHERE.filesValue(400, 2412));
    });
    expect(screen.queryByText(BAND_OF_1200)).not.toBeInTheDocument();

    copying.fake.answer(ELSEWHERE_PATH, done([]));
    copying.fake.announce(ShellList.BackgroundTasks);

    await waitFor(() => {
      expectNoElsewhereCards();
    });
    copying.release();
    await screen.findByRole('heading', { level: 1, name: 'Tarjeta ST03_R4 importada' });
    expectNoElsewhereCards();
  });

  // A failed question says nothing new about the other import.
  it('keeps the last answer when a later question fails', async () => {
    const copying = new HoldingLocalApi(
      mainFlowApi().answer(ELSEWHERE_PATH, done(RECORDED_ELSEWHERE)),
    );
    const user = show(copying);
    await readTheCard(user);
    await user.click(importButton());
    copying.fake.announce(ShellList.BackgroundTasks);
    await screen.findByText(BAND_OF_1200);

    copying.fake.answer(ELSEWHERE_PATH, { outcome: CallOutcome.CoreUnavailable });
    copying.release();
    await screen.findByRole('heading', { level: 1, name: 'Tarjeta ST03_R4 importada' });

    expect(inputsOf(copying.fake, ELSEWHERE_PATH)).toHaveLength(2);
    expect(screen.getByText(BAND_OF_1200)).toBeInTheDocument();
  });

  it('lets a late answer give way to the newer one', async () => {
    const api = new LateFirstElsewhere(
      new HoldingLocalApi(mainFlowApi().answer(ELSEWHERE_PATH, done(RECORDED_ELSEWHERE))),
    );
    const user = show(api);
    await readTheCard(user);
    await user.click(importButton());
    api.fake.announce(ShellList.BackgroundTasks);
    await waitFor(() => {
      expect(inputsOf(api.fake, ELSEWHERE_PATH)).toHaveLength(1);
    });
    api.fake.answer(ELSEWHERE_PATH, done(RECORDED_ELSEWHERE.slice(0, 400)));
    api.fake.announce(ShellList.BackgroundTasks);
    await waitFor(() => {
      expect(factsOfElsewhere()[0]).toBe(ELSEWHERE.filesValue(400, 2412));
    });

    await act(async () => {
      await api.releaseFirst();
    });

    expect(factsOfElsewhere()[0]).toBe(ELSEWHERE.filesValue(400, 2412));
    expect(screen.queryByText(BAND_OF_1200)).not.toBeInTheDocument();
  });

  it('starts the copy of another card without the files of the card before', async () => {
    const copying = new HoldingLocalApi(
      mainFlowApi().answer(ELSEWHERE_PATH, done(RECORDED_ELSEWHERE)),
    );
    const user = show(copying);
    await readTheCard(user);
    await user.click(importButton());
    copying.fake.announce(ShellList.BackgroundTasks);
    copying.release();
    await screen.findByRole('heading', { level: 1, name: 'Tarjeta ST03_R4 importada' });
    expect(screen.getByText(BAND_OF_1200)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Importar otra tarjeta' }));
    await readTheCard(user);
    await user.click(importButton());

    await screen.findByRole('heading', { level: 1, name: 'Importando ST03_R4' });
    expectNoElsewhereCards();
  });
});

describe('the deployment changed meanwhile (E17)', () => {
  // She chose the visit of 5 dic 2025, so the screen reads, restores and reads again the
  // deployment of that visit, and the files already recorded go with it (UC-14 E17.2).
  it('shows the deleted deployment of her visit, restores it and returns to step 2 with it', async () => {
    const deleted = { ...DELETED_DEPLOYMENT, deployment: NEXT_REVISION.deployment };
    const api = mainFlowApi(anotherVisitPreview())
      .answer('/media/import_card', CHANGED_MEANWHILE)
      .answer('/field_register/get_deployment_status', done(deleted));
    const user = show(api);
    await readTheCard(user);
    await chooseTheVisitOf5Dec(user);
    await waitFor(() => {
      expect(importButton()).toBeEnabled();
    });
    await user.click(importButton());

    expect(
      await screen.findByText(
        'El despliegue ST03 está borrado: se borró desde otra computadora mientras importabas ST03_R4.',
      ),
    ).toBeInTheDocument();
    expect(inputsOf(api, '/field_register/get_deployment_status')).toEqual([
      { member: COORDINATOR, deployment: NEXT_REVISION.deployment },
    ]);

    await user.click(screen.getByRole('button', { name: 'Restaurar el despliegue' }));
    // Step 2 shows the old reading while the new one runs, so the enabled import tells its end.
    await waitFor(() => {
      expect(importButton()).toBeEnabled();
    });

    expect(visitOf5Dec()).toHaveAttribute('aria-pressed', 'true');
    expect(inputsOf(api, '/field_register/restore_deployment')).toEqual([
      { coordinator: COORDINATOR, deployment: NEXT_REVISION.deployment, fixes: null },
    ]);
    expect(inputsOf(api, '/media/get_card_import_preview').at(-1)).toEqual(
      expect.objectContaining({
        request: expect.objectContaining({ deployment: NEXT_REVISION.deployment }) as unknown,
      }),
    );
  });

  it('keeps the deployment shown with the reason when the restore meets a conflict', async () => {
    const api = mainFlowApi()
      .answer('/media/import_card', CHANGED_MEANWHILE)
      .answer('/field_register/restore_deployment', {
        outcome: CallOutcome.Refused,
        refusal: { status: 409, body: { exception: 'RestoreConflictUnresolved' } },
      });
    const user = show(api);
    await readTheCard(user);
    await user.click(importButton());

    await user.click(await screen.findByRole('button', { name: 'Restaurar el despliegue' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'PACHA no puede restaurar el despliegue: otro despliegue ocupa ahora sus fechas o su código.',
    );
  });

  // Her visit and her answers on the files outside the period (E2.2) and of another camera (E7.2)
  // belonged to the changed deployment, so another deployment starts without them (E17.2).
  it('shows the new dates, and another deployment reads the card without her visit or answers', async () => {
    const secondCameraOption = OTHER_CAMERA.option('ST03', SECOND_CAMERA_REVISION.moment);
    const preview = anotherVisitPreview({
      files_outside_period: 2,
      other_visit_candidates: [RETRIEVAL, NEXT_REVISION, SECOND_CAMERA_REVISION],
    });
    const changed = {
      ...DELETED_DEPLOYMENT,
      deployment: NEXT_REVISION.deployment,
      deleted: false,
      end: '2025-09-30T17:00:00-05:00',
    };
    const api = mainFlowApi(preview)
      .answer('/media/list_files_of_other_camera', done(OTHER_CAMERA_FILES))
      .answer('/media/import_card', CHANGED_MEANWHILE)
      .answer('/field_register/get_deployment_status', done(changed));
    const user = show(api);
    await readTheCard(user);
    await chooseTheVisitOf5Dec(user);
    await user.click(screen.getByRole('button', { name: OUTSIDE.here }));
    await screen.findByText(OUTSIDE.hereChosen);
    await user.click(screen.getByRole('button', { name: secondCameraOption }));
    await waitFor(() => {
      expect(importButton()).toBeEnabled();
    });
    await user.click(importButton());

    expect(
      await screen.findByText(
        'Las fechas del despliegue ST03 cambiaron desde otra computadora: ahora va del 1 sep 2025 al 30 sep 2025 y ya no contiene ST03_R4.',
      ),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: 'Restaurar el despliegue' }),
    ).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Elegir otro despliegue' }));
    // Step 2 shows the old reading, with her visit, until the new one ends.
    await waitFor(() => {
      expect(visitOf5Dec()).toHaveAttribute('aria-pressed', 'false');
    });

    expect(inputsOf(api, '/media/get_card_import_preview').at(-1)).toEqual(
      expect.objectContaining({
        request: expect.objectContaining({ deployment: null, file_placements: [] }) as unknown,
      }),
    );
    expect(screen.getByRole('button', { name: OUTSIDE.here })).toHaveAttribute(
      'aria-pressed',
      'false',
    );
    expect(screen.getByRole('button', { name: secondCameraOption })).toHaveAttribute(
      'aria-pressed',
      'false',
    );
    expect(importButton()).toBeDisabled();
  });

  // Another deployment may hold other files of the card, so her answer on them starts again.
  it('asks again about the files under another deployment once she chooses another one', async () => {
    const api = mainFlowApi()
      .answer('/media/list_files_in_other_deployment', done(IN_OTHER_DEPLOYMENT))
      .answer('/media/import_card', CHANGED_MEANWHILE);
    const user = show(api);
    await readTheCard(user);
    await user.click(screen.getByRole('button', { name: 'Dejarlas fuera' }));
    await user.click(importButton());
    await user.click(await screen.findByRole('button', { name: 'Elegir otro despliegue' }));
    // Step 2 shows the old reading, with her answer, until the new one ends.
    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Dejarlas fuera' })).toHaveAttribute(
        'aria-pressed',
        'false',
      );
    });

    expect(importButton()).toBeDisabled();
  });

  it('reads the card again with the same choices once she corrected the dates', async () => {
    const api = mainFlowApi(anotherVisitPreview())
      .answer('/media/import_card', CHANGED_MEANWHILE)
      .answer(
        '/field_register/get_deployment_status',
        done({ ...DELETED_DEPLOYMENT, deployment: NEXT_REVISION.deployment, deleted: false }),
      );
    const user = show(api);
    await readTheCard(user);
    await chooseTheVisitOf5Dec(user);
    await waitFor(() => {
      expect(importButton()).toBeEnabled();
    });
    await user.click(importButton());

    await user.click(await screen.findByRole('button', { name: 'Volver a leer la tarjeta' }));
    await screen.findByRole('button', { name: /^5 dic 2025 Revisión.*Visita elegida$/u });

    expect(inputsOf(api, '/field_register/get_deployment_status')).toEqual([
      { member: COORDINATOR, deployment: NEXT_REVISION.deployment },
    ]);
    // A deployment whose dates changed is not deleted, and restore_deployment needs a deleted one.
    expect(inputsOf(api, '/field_register/restore_deployment')).toEqual([]);
    const [, chosen, again] = inputsOf(api, '/media/get_card_import_preview');
    expect(chosen).toEqual(
      expect.objectContaining({
        request: expect.objectContaining({ deployment: NEXT_REVISION.deployment }) as unknown,
      }),
    );
    expect(again).toEqual(chosen);
  });

  it('returns to step 2 with the reason when the deployment cannot be read', async () => {
    const api = mainFlowApi()
      .answer('/media/import_card', CHANGED_MEANWHILE)
      .answer('/field_register/get_deployment_status', { outcome: CallOutcome.CoreUnavailable });
    const user = show(api);
    await readTheCard(user);

    await user.click(importButton());

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'El despliegue cambió en otra computadora mientras importabas',
    );
  });
});
