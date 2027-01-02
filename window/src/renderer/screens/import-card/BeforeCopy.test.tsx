/**
 * What the import screen tells the coordinator before it copies, against a fake core: the card
 * already imported, the revision, the visits that PACHA lacks, the other deployment of the files
 * outside the period, and each thing that stops the import.
 */

import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { CurrentPersonProvider } from '../../api/current-person.tsx';
import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import type { OperationInput, OperationPath } from '../../api/local-api.ts';
import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import {
  entryPeriod,
  EntrySetProblem,
  entrySetProblem,
  lacksRoom,
  takingOutEntry,
  withLocalOffset,
} from './before-copy.ts';
import {
  alreadyImportedApi,
  CARD_ENTRIES,
  FIRST_PHOTO,
  HOLLOW_CREEK,
  missingVisitsApi,
  NO_ROOM,
  refusal,
  refusedStorageApi,
  STATION_DEPLOYMENTS,
  NO_VISIT,
  unreadableCardApi,
} from './before-copy-fixtures.ts';
import {
  anotherVisitPreview,
  COORDINATOR,
  done,
  FOLDER,
  mainFlowApi,
  OUTSIDE_FILES,
  previewOf,
  REPEATED_RESULT,
  resultOf,
  RETRIEVAL,
} from './fixtures.ts';
import { chooseVisit, firstChoices } from './import-flow.ts';
import { ImportCardScreen } from './ImportCardScreen.tsx';

// Radix's switch and select measure themselves with ResizeObserver, and the select scrolls its
// options into view, none of which jsdom has.
class SilentResizeObserver {
  observe = vi.fn();
  unobserve = vi.fn();
  disconnect = vi.fn();
}

beforeEach(() => {
  vi.stubGlobal('ResizeObserver', SilentResizeObserver);
  Element.prototype.scrollIntoView = vi.fn();
  Element.prototype.hasPointerCapture = vi.fn(() => false);
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
  vi.useRealTimers();
});

type User = ReturnType<typeof userEvent.setup>;
type CardState = ReturnType<typeof resultOf>['deployment_state'];

async function give(api: FakeLocalApi): Promise<User> {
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
  return user;
}

function inputsOf(api: FakeLocalApi, path: string): unknown[] {
  return api.calls.filter((call) => call.path === path).map((call) => call.input);
}

// Holds the answer of one operation until the test releases it, so a test sets which of two
// calls answers first.
function holding(api: FakeLocalApi, held: OperationPath): () => void {
  const gate = Promise.withResolvers<undefined>();
  const call = api.call.bind(api);
  api.call = async <P extends OperationPath>(path: P, input: OperationInput<P>) => {
    const answer = await call(path, input);
    if (path === held) {
      await gate.promise;
    }
    return answer;
  };
  return () => {
    gate.resolve(undefined);
  };
}

// The state of UC-14 V2 also shows what PACHA read, so only the import button proves step 2.
function reviewShown(): Promise<HTMLElement> {
  return screen.findByRole('button', { name: 'Importar y verificar' });
}

describe('a card already imported in full (UC-14 V2)', () => {
  const imported = (unverified: boolean): FakeLocalApi =>
    alreadyImportedApi().answer(
      '/media/get_card_import_result',
      done(resultOf(unverified ? { unverified_files: [...OUTSIDE_FILES] } : {})),
    );

  it('says every file is recorded and only lets her leave, importing nothing', async () => {
    const api = imported(false);
    const user = await give(api);

    expect(
      await screen.findByRole('heading', { name: 'La tarjeta ya estaba importada' }),
    ).toBeVisible();
    expect(screen.getByText(/Todo está registrado: 2\s412 archivos/)).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Importar y verificar' })).toBeNull();
    expect(inputsOf(api, '/media/count_files_already_imported')).toEqual([
      { coordinator: COORDINATOR, card_folder: FOLDER },
    ]);

    await user.click(screen.getByRole('button', { name: 'Entendido' }));

    expect(screen.getByRole('button', { name: 'Leer la tarjeta' })).toBeVisible();
    expect(inputsOf(api, '/media/import_card')).toEqual([]);
  });

  it('says it is imported while the result of that import cannot be read', async () => {
    await give(alreadyImportedApi().answer('/media/get_card_import_result', refusal(503, {})));

    expect(
      await screen.findByRole('heading', { name: 'La tarjeta ya estaba importada' }),
    ).toBeVisible();
  });

  it('goes on to step 2 when a copy cut on the last file left it unverified (V1)', async () => {
    const api = imported(true);
    await give(api);

    expect(await reviewShown()).toBeVisible();
  });

  it('goes on to step 2 while one file is not recorded, whatever the room for all', async () => {
    // get_free_space_check counts every file, the recorded ones too, so it cannot stop a card
    // whose copy only needs the missing file.
    const api = mainFlowApi(previewOf({ files_already_imported: 2411 }))
      .answer('/media/count_files_already_imported', done(2411))
      .answer(
        '/media/get_free_space_check',
        done({ card_size: 9, free_space: 1, minimum_free: 1 }),
      );
    await give(api);

    expect(await reviewShown()).toBeVisible();
    expect(inputsOf(api, '/media/get_free_space_check')).toEqual([]);
  });
});

describe('a card that would leave less than the minimum free (UC-14 E8)', () => {
  it('says the size, the free space and the minimum, and offers no import', async () => {
    const api = mainFlowApi().answer('/media/get_free_space_check', done(NO_ROOM));
    const user = await give(api);

    expect(await screen.findByRole('alert')).toHaveTextContent(
      /ST03_R4 pesa 58,4\sGB y tu computadora tiene 21,7\sGB libres\..*menos de 2\sGB/,
    );
    expect(screen.queryByRole('button', { name: 'Importar y verificar' })).toBeNull();
    expect(inputsOf(api, '/media/get_free_space_check')).toEqual([
      { coordinator: COORDINATOR, card_folder: FOLDER },
    ]);
    // The free space is the figure that stops the import, so it alone is marked.
    expect(screen.getByText(/^21,7\sGB$/)).toHaveClass('import-figure__value--alert');
    expect(screen.getByText(/^58,4\sGB$/)).not.toHaveClass('import-figure__value--alert');

    await user.click(screen.getByRole('button', { name: 'Entendido' }));

    expect(screen.getByRole('button', { name: 'Leer la tarjeta' })).toBeVisible();
  });

  it('shows the sizes when the core refuses the copy for lack of room', async () => {
    const room = { ...NO_ROOM, free_space: 90_000_000_000 };
    const api = mainFlowApi()
      .answer('/media/get_free_space_check', done(room))
      .answer('/media/import_card', refusal(409, { exception: 'NoRoomForCard' }));
    const user = await give(api);
    await reviewShown();

    api.answer('/media/get_free_space_check', done(NO_ROOM));
    await user.click(screen.getByRole('button', { name: 'Importar y verificar' }));

    expect(
      await screen.findByRole('heading', { name: 'No hay espacio para ST03_R4' }),
    ).toBeVisible();
  });

  it.each([
    [2 ** 31 + 100, false],
    [2 ** 31 + 99, true],
  ])('leaves %i bytes free for a card of 100 bytes: too little is %s', (free_space, lacking) => {
    expect(lacksRoom({ card_size: 100, free_space, minimum_free: 2 ** 31 })).toBe(lacking);
  });
});

describe('a folder that cannot be read (UC-14 E14 and E18)', () => {
  it.each([
    ['SignInExpired', 'Tu sesión en el almacenamiento venció', /Vuelve a iniciar sesión/],
    ['StorageUnreachable', 'PACHA no puede llegar al almacenamiento', /a intentarlo más tarde/],
  ] as const)('words the refusal %s of the storage (E14)', async (reason, title, sentence) => {
    await give(refusedStorageApi().answer('/media/get_storage_problem', done(reason)));

    expect(await screen.findByRole('heading', { name: title })).toBeVisible();
    expect(screen.getByText(sentence)).toBeVisible();
  });

  it('says that PACHA does not find a lost card (E18)', async () => {
    await give(
      unreadableCardApi().answer(
        '/media/get_card_reading_problem',
        done({ card_folder: FOLDER, reason: 'lost' }),
      ),
    );

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'PACHA no encuentra la tarjeta ST03_R4. Prueba con otro lector.',
    );
  });

  it('says at step 1 why it cannot tell what is wrong with the card', async () => {
    await give(unreadableCardApi().answer('/media/get_card_reading_problem', refusal(503, {})));

    expect(await screen.findByRole('alert')).toBeVisible();
    expect(screen.getByRole('button', { name: 'Leer la tarjeta' })).toBeVisible();
  });

  it('words why the storage refuses the folder (E14)', async () => {
    const api = refusedStorageApi();
    const user = await give(api);

    expect(
      await screen.findByRole('heading', { name: 'El almacenamiento rechaza el acceso' }),
    ).toBeVisible();
    expect(screen.getByText(/no están compartidas con tu cuenta/)).toBeVisible();
    expect(inputsOf(api, '/media/get_storage_problem')).toEqual([
      { coordinator: COORDINATOR, source: { location: 'this computer', top_folder: FOLDER } },
    ]);

    await user.click(screen.getByRole('button', { name: 'Volver al paso 1' }));

    expect(screen.getByRole('textbox', { name: 'Carpeta de la tarjeta' })).toHaveValue(FOLDER);
  });

  it('says the card cannot be read when no storage answers for it (E18)', async () => {
    const api = unreadableCardApi();
    const user = await give(api);

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'No se puede leer la tarjeta ST03_R4. Prueba con otro lector.',
    );
    expect(screen.getByText(/termina el despliegue sin medios/)).toBeVisible();
    expect(inputsOf(api, '/media/get_card_reading_problem')).toEqual([
      { coordinator: COORDINATOR, card_folder: FOLDER },
    ]);

    await user.click(screen.getByRole('button', { name: 'Entendido' }));

    expect(screen.getByRole('textbox', { name: 'Carpeta de la tarjeta' })).toHaveValue(FOLDER);
  });

  it('keeps another refused input at step 1 as before', async () => {
    const api = mainFlowApi().answer(
      '/media/get_card_import_preview',
      refusal(422, { problems: [{ message: 'the folder has no name of its own' }] }),
    );
    await give(api);

    expect(await screen.findByRole('alert')).toBeVisible();
    expect(inputsOf(api, '/media/get_storage_problem')).toEqual([]);
  });
});

describe('a negative grouping interval (UC-14 E9)', () => {
  it('asks the core about it and shows its limit until she types another value', async () => {
    const api = mainFlowApi().answer(
      '/media/get_grouping_interval_check',
      done({ valid: false, minimum_exclusive: 'PT1S' }),
    );
    const user = await give(api);
    await reviewShown();
    const field = screen.getByRole('textbox', { name: 'Intervalo de agrupación (segundos)' });

    await user.clear(field);
    await user.type(field, '-5{Enter}');

    expect(inputsOf(api, '/media/get_grouping_interval_check')).toEqual([
      { coordinator: COORDINATOR, grouping_interval: '-PT5S' },
    ]);
    expect(await screen.findByText('El intervalo debe ser mayor que 1 s.')).toBeVisible();

    await user.clear(field);
    await user.type(field, '45');

    expect(screen.queryByText('El intervalo debe ser mayor que 1 s.')).toBeNull();
  });
});

describe('a card whose visits are not in PACHA yet (UC-14 V11)', () => {
  async function propose(user: User): Promise<void> {
    await user.type(await screen.findByLabelText('Fecha y hora de la primera foto'), FIRST_PHOTO);
    await user.click(screen.getByRole('button', { name: 'Proponer el despliegue' }));
    await screen.findByRole('button', { name: 'Quitar Revisión · 28 mar 2025 · CAM 7' });
  }

  it('proposes the deployment, marks the card’s visit and registers what she keeps', async () => {
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(new Date(2025, 8, 10, 12));
    const api = missingVisitsApi().answer(
      '/field_register/register_deployment_from_entries',
      done(null),
    );
    const user = await give(api);
    await propose(user);

    expect(screen.getByText(/en HC01 · Hollow Creek está en PACHA/)).toBeVisible();
    const revision = screen.getByText('Revisión · 28 mar 2025 · CAM 7').closest('li');
    expect(revision).toHaveTextContent('visita de ST03_R4');
    expect(screen.queryByText(/Ninguna entrada de la lista sacó/)).toBeNull();
    expect(inputsOf(api, '/field_register/list_card_entries')).toEqual([
      {
        coordinator: COORDINATOR,
        station: HOLLOW_CREEK,
        first_photo_time: withLocalOffset(FIRST_PHOTO),
      },
    ]);
    expect(inputsOf(api, '/field_register/list_unregistered_entries')).toEqual([
      {
        coordinator: COORDINATOR,
        station: HOLLOW_CREEK,
        period: { start: '2024-03-01', end: '2025-09-10' },
      },
    ]);
    expect(screen.getByText('CAM 7 · HC01 · Hollow Creek')).toBeVisible();

    // The card moves to the next visit while its own is removed, and back when she adds it again.
    await user.click(screen.getByRole('button', { name: 'Quitar Revisión · 28 mar 2025 · CAM 7' }));
    expect(screen.getByText('Revisión · 7 may 2025 · CAM 7').closest('li')).toHaveTextContent(
      'visita de',
    );
    await user.click(screen.getByRole('button', { name: 'Añadir otra entrada de esta estación' }));
    await user.click(screen.getByRole('button', { name: 'Añadir Revisión · 28 mar 2025 · CAM 7' }));
    await user.click(screen.getByRole('button', { name: 'Quitar Revisión · 7 may 2025 · CAM 7' }));
    await user.click(screen.getByRole('button', { name: /^Quitar Recogida .* 2 jul 2025/ }));
    await user.click(screen.getByRole('button', { name: 'Añadir Recogida · 4 ago 2025 · CAM 7' }));
    expect(screen.queryByRole('button', { name: /^Añadir Instalación/ })).toBeNull();
    await user.click(screen.getByRole('button', { name: 'Confirmar el despliegue' }));

    expect(await reviewShown()).toBeVisible();
    expect(inputsOf(api, '/field_register/register_deployment_from_entries')).toEqual([
      {
        coordinator: COORDINATOR,
        station: HOLLOW_CREEK,
        entries: ['placed', 'revised-march', 'retrieved-august'],
      },
    ]);
  });

  it('names the station by the folder while no deployment stands there', async () => {
    await give(missingVisitsApi().answer('/field_register/list_deployments', done([])));

    expect(await screen.findByText(/visita de esta tarjeta en ST03_R4 está/)).toBeVisible();
  });

  it.each([
    '/field_register/list_card_entries',
    '/field_register/list_unregistered_entries',
  ] as const)('says why it proposes nothing when %s fails', async (query) => {
    const api = missingVisitsApi().answer(query, refusal(503, {}));
    const user = await give(api);
    await user.type(await screen.findByLabelText('Fecha y hora de la primera foto'), FIRST_PHOTO);

    await user.click(screen.getByRole('button', { name: 'Proponer el despliegue' }));

    expect(await screen.findByRole('alert')).toBeVisible();
    expect(screen.queryByRole('button', { name: /^Quitar/ })).toBeNull();
  });

  it('marks an entry that PACHA already holds, which she neither removes nor registers', async () => {
    const [placement, march, may, july] = CARD_ENTRIES;
    const api = missingVisitsApi()
      .answer(
        '/field_register/list_card_entries',
        done([placement, { ...march, registered: true }, may, july]),
      )
      .answer('/field_register/register_deployment_from_entries', done(null));
    const user = await give(api);
    await user.type(await screen.findByLabelText('Fecha y hora de la primera foto'), FIRST_PHOTO);
    await user.click(screen.getByRole('button', { name: 'Proponer el despliegue' }));

    expect(await screen.findByText('Ya está en PACHA')).toBeVisible();
    expect(screen.queryByRole('button', { name: /^Quitar Revisión · 28 mar/ })).toBeNull();
    await user.click(screen.getByRole('button', { name: 'Confirmar el despliegue' }));

    expect(inputsOf(api, '/field_register/register_deployment_from_entries')).toMatchObject([
      { entries: ['placed', 'revised-may', 'retrieved-july'] },
    ]);
  });

  it('marks the entry that another computer registered and keeps what she trimmed', async () => {
    const [placement, march, may, july] = CARD_ENTRIES;
    const api = missingVisitsApi().answer(
      '/field_register/register_deployment_from_entries',
      refusal(409, { exception: 'EntryAlreadyRegistered' }),
    );
    const user = await give(api);
    await propose(user);
    await user.click(screen.getByRole('button', { name: 'Quitar Recogida · 2 jul 2025 · CAM 7' }));
    await user.click(screen.getByRole('button', { name: 'Añadir otra entrada de esta estación' }));
    await user.click(screen.getByRole('button', { name: 'Añadir Recogida · 4 ago 2025 · CAM 7' }));
    // The other computer registered the second revision and the entry she added, and left the
    // card's own visit.
    api
      .answer(
        '/field_register/list_card_entries',
        done([placement, march, { ...may, registered: true }, july]),
      )
      .answer('/field_register/list_unregistered_entries', done([]));
    api.answer('/media/get_card_import_preview', NO_VISIT);

    await user.click(screen.getByRole('button', { name: 'Confirmar el despliegue' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('ya está en PACHA');
    expect(screen.getByText('Ya está en PACHA')).toBeVisible();
    expect(screen.queryByText('Recogida · 4 ago 2025 · CAM 7')).toBeNull();
    expect(screen.queryByText('Recogida · 2 jul 2025 · CAM 7')).toBeNull();
    expect(screen.getByRole('button', { name: 'Confirmar el despliegue' })).toBeEnabled();
  });

  it('returns to step 2 once another computer registered the card’s visit', async () => {
    const [placement, march] = CARD_ENTRIES;
    const api = missingVisitsApi().answer(
      '/field_register/register_deployment_from_entries',
      refusal(409, { exception: 'EntryAlreadyRegistered' }),
    );
    const user = await give(api);
    await propose(user);
    api.answer(
      '/field_register/list_card_entries',
      done([
        { ...placement, registered: true },
        { ...march, registered: true },
      ]),
    );

    await user.click(screen.getByRole('button', { name: 'Confirmar el despliegue' }));

    expect(await reviewShown()).toBeVisible();
  });

  it('tells the cameras of a station apart and registers the entries of one', async () => {
    const others = ['CAM 9', 'CAM 11'].flatMap((camera_label) =>
      CARD_ENTRIES.map((entry) => ({
        ...entry,
        camera_label,
        entry: `${entry.entry}-${camera_label}`,
      })),
    );
    const api = missingVisitsApi().answer(
      '/field_register/list_card_entries',
      done([...CARD_ENTRIES, ...others]),
    );
    const user = await give(api);
    await propose(user);

    expect(screen.getByText('CAM 7, CAM 9 y CAM 11 · HC01 · Hollow Creek')).toBeVisible();
    const confirm = screen.getByRole('button', { name: 'Confirmar el despliegue' });
    expect(confirm).toBeDisabled();
    expect(screen.getByText(/Quedan entradas de más de una cámara/)).toBeVisible();
    for (const button of screen.getAllByRole('button', { name: /^Quitar .* CAM (9|11)$/ })) {
      await user.click(button);
    }
    await user.click(confirm);

    expect(inputsOf(api, '/field_register/register_deployment_from_entries')).toMatchObject([
      { entries: CARD_ENTRIES.map(({ entry }) => entry) },
    ]);
  });

  it('forgets her removals and additions when she proposes for another first photo', async () => {
    const user = await give(missingVisitsApi());
    await propose(user);
    await user.click(screen.getByRole('button', { name: /^Quitar Recogida .* 2 jul 2025/ }));
    await user.click(screen.getByRole('button', { name: 'Añadir otra entrada de esta estación' }));
    await user.click(screen.getByRole('button', { name: /^Añadir Recogida .* 4 ago 2025/ }));
    const photo = screen.getByLabelText('Fecha y hora de la primera foto');
    await user.clear(photo);
    await user.type(photo, '2025-03-02T08:14');

    await user.click(screen.getByRole('button', { name: 'Proponer el despliegue' }));

    expect(await screen.findByText(/^Recogida .* 2 jul 2025 · CAM 7$/)).toBeVisible();
    expect(screen.queryByText(/^Recogida .* 4 ago 2025 · CAM 7$/)).toBeNull();
  });

  it('places an entry she adds by its date, which may give the card to it', async () => {
    const early = { ...CARD_ENTRIES[1], entry: 'early', moment: '2025-03-10T10:00:00-05:00' };
    const api = missingVisitsApi().answer(
      '/field_register/list_unregistered_entries',
      done([early]),
    );
    const user = await give(api);
    await propose(user);
    await user.click(screen.getByRole('button', { name: 'Añadir otra entrada de esta estación' }));

    await user.click(screen.getByRole('button', { name: /^Añadir Revisión · 10 mar 2025/ }));

    const rows = screen.getAllByRole('listitem').map((row) => row.textContent);
    expect(rows[1]).toContain('10 mar 2025 · CAM 7visita de ST03_R4');
  });

  it('says that Epicollect has no entry, and registers nothing', async () => {
    const api = missingVisitsApi().answer('/field_register/list_card_entries', done([]));
    const user = await give(api);
    const field = await screen.findByLabelText('Fecha y hora de la primera foto');
    // No time, or half of one, gives the register no moment to search from.
    expect(screen.getByRole('button', { name: 'Proponer el despliegue' })).toBeDisabled();
    await user.type(field, FIRST_PHOTO);

    await user.click(screen.getByRole('button', { name: 'Proponer el despliegue' }));

    expect(await screen.findByText(/Epicollect no tiene entradas para esa fecha/)).toBeVisible();
    expect(screen.queryByText(/Ninguna entrada de la lista sacó/)).toBeNull();
    expect(screen.getByRole('button', { name: 'Confirmar el despliegue' })).toBeDisabled();
  });

  it('keeps the focus on the next button once a press removes the one she used', async () => {
    const user = await give(missingVisitsApi());
    await propose(user);

    screen.getByRole('button', { name: /^Quitar Revisión · 7 may/ }).focus();
    await user.keyboard('{Enter}');

    expect(screen.getByRole('button', { name: /^Quitar Recogida .* 2 jul/ })).toHaveFocus();

    await user.keyboard('{Enter}');
    const more = screen.getByRole('button', { name: 'Añadir otra entrada de esta estación' });

    expect(more).toHaveFocus();

    await user.keyboard('{Enter}');
    screen.getByRole('button', { name: /^Añadir Revisión · 7 may/ }).focus();
    await user.keyboard('{Enter}');

    expect(screen.getByRole('button', { name: /^Añadir Recogida .* 2 jul/ })).toHaveFocus();
  });

  it.each([
    ['/field_register/list_card_entries', 'Proponer el despliegue', ['Cancelar']],
    [
      '/field_register/register_deployment_from_entries',
      'Confirmar el despliegue',
      ['Cancelar', 'Proponer el despliegue'],
    ],
  ] as const)(
    'keeps the pressed button in the keyboard order and holds the rest while %s runs',
    async (path, name, held) => {
      const api = missingVisitsApi();
      const release = holding(api, path);
      const user = await give(api);
      await user.type(await screen.findByLabelText('Fecha y hora de la primera foto'), FIRST_PHOTO);
      await user.click(screen.getByRole('button', { name: 'Proponer el despliegue' }));
      if (name === 'Confirmar el despliegue') {
        await user.click(await screen.findByRole('button', { name }));
      }

      const button = screen.getByRole('button', { name });
      expect(button).toHaveAttribute('aria-busy', 'true');
      expect(button).toBeEnabled();
      for (const other of held) {
        expect(screen.getByRole('button', { name: other })).toBeDisabled();
      }
      const field = screen.getByLabelText('Fecha y hora de la primera foto');
      expect(field).toHaveAttribute('readonly');
      // Enter in the field submits its form, which starts no second proposal meanwhile.
      fireEvent.submit(field.closest('form') ?? field);
      expect(inputsOf(api, '/field_register/list_card_entries')).toHaveLength(1);
      release();
    },
  );

  it('holds the confirmation while PACHA proposes again', async () => {
    const api = missingVisitsApi();
    const user = await give(api);
    await propose(user);
    const release = holding(api, '/field_register/list_card_entries');

    await user.click(screen.getByRole('button', { name: 'Proponer el despliegue' }));

    expect(screen.getByRole('button', { name: 'Confirmar el despliegue' })).toBeDisabled();
    release();
  });

  it('seeks the card’s visit without the entries she removed once a registration fails', async () => {
    const [placement, march, may] = CARD_ENTRIES;
    const other = { ...march, entry: 'revised-by-9', camera_label: 'CAM 9' };
    const held = { ...other, moment: '2025-03-20T10:00:00-05:00' };
    const api = missingVisitsApi()
      .answer('/field_register/list_card_entries', done([placement, held, march, may]))
      .answer(
        '/field_register/register_deployment_from_entries',
        refusal(409, { exception: 'EntryAlreadyRegistered' }),
      );
    const user = await give(api);
    await propose(user);
    await user.click(screen.getByRole('button', { name: /^Quitar .* CAM 9$/ }));
    // Another computer registered the visit of the other camera, which she had removed.
    api.answer(
      '/field_register/list_card_entries',
      done([placement, { ...held, registered: true }, march, may]),
    );

    await user.click(screen.getByRole('button', { name: 'Confirmar el despliegue' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('ya está en PACHA');
  });

  it.each([
    [
      'a camera swap',
      [CARD_ENTRIES[0], { ...CARD_ENTRIES[1], action: 'swap' }],
      /PACHA no registra desde aquí un cambio de cámara/,
    ],
    [
      'a second placement',
      [CARD_ENTRIES[0], { ...CARD_ENTRIES[1], action: 'placement' }],
      /Hay una instalación después de otra visita/,
    ],
    [
      'a visit after the retrieval',
      [CARD_ENTRIES[0], { ...CARD_ENTRIES[1], action: 'retrieval' }, CARD_ENTRIES[2]],
      /Hay una visita después de la recogida/,
    ],
    [
      'no placement',
      [CARD_ENTRIES[1]],
      /Falta la instalación.*Si no está ahí, registra el despliegue/,
    ],
    [
      'a placement that PACHA holds',
      [{ ...CARD_ENTRIES[0], registered: true }, CARD_ENTRIES[1]],
      /La instalación de este despliegue ya está en PACHA/,
    ],
  ])('says why she cannot confirm %s', async (_, entries, sentence) => {
    const api = missingVisitsApi().answer('/field_register/list_card_entries', done(entries));
    const user = await give(api);
    await user.type(await screen.findByLabelText('Fecha y hora de la primera foto'), FIRST_PHOTO);

    await user.click(screen.getByRole('button', { name: 'Proponer el despliegue' }));

    expect(await screen.findByText(sentence)).toBeVisible();
    expect(screen.getByRole('button', { name: 'Confirmar el despliegue' })).toBeDisabled();
  });

  it('registers nothing once she removes every entry, and cancels without an act', async () => {
    const api = missingVisitsApi().answer(
      '/field_register/list_card_entries',
      done([CARD_ENTRIES[0]]),
    );
    const user = await give(api);
    await user.type(await screen.findByLabelText('Fecha y hora de la primera foto'), FIRST_PHOTO);
    await user.click(screen.getByRole('button', { name: 'Proponer el despliegue' }));

    await user.click(await screen.findByRole('button', { name: /^Quitar Instalación/ }));

    expect(screen.getByRole('button', { name: 'Confirmar el despliegue' })).toBeDisabled();
    expect(screen.getByText(/Ninguna entrada de la lista sacó ST03_R4/)).toBeVisible();
    await user.click(screen.getByRole('button', { name: 'Cancelar' }));
    expect(screen.getByRole('button', { name: 'Leer la tarjeta' })).toBeVisible();
    expect(inputsOf(api, '/field_register/register_deployment_from_entries')).toEqual([]);
  });
});

describe('the rules of the proposed entries (UC-14 V11)', () => {
  it('gives the card to the first visit after its first photo that took a card out', () => {
    const [placement, march] = CARD_ENTRIES;

    // A visit before the first photo, or a placement after it, takes no card out (D-664, D-683).
    expect(takingOutEntry(CARD_ENTRIES, '2025-03-01T08:00:00-05:00')).toBe(march?.entry);
    expect(takingOutEntry(CARD_ENTRIES, '2025-03-29T08:00:00-05:00')).toBe('revised-may');
    expect(takingOutEntry(placement === undefined ? [] : [placement], '2025-01-01T00:00Z')).toBe(
      undefined,
    );
  });

  it('gives the typed time the offset of this computer, and none to a half-typed one', () => {
    vi.stubEnv('TZ', 'America/Guayaquil');

    expect(withLocalOffset('2025-03-01T08:14')).toBe('2025-03-01T08:14:00-05:00');
    expect(withLocalOffset('')).toBeUndefined();
  });

  it('looks for other entries from a year before the first photo until today, by local day', () => {
    vi.stubEnv('TZ', 'America/Guayaquil');

    // 02:00 of 10 September in UTC is still 9 September in this computer's zone.
    expect(entryPeriod('2025-03-01T23:00:00-05:00', new Date('2025-09-10T02:00:00Z'))).toEqual({
      start: '2024-03-01',
      end: '2025-09-09',
    });
  });

  const [placement, march, may, july] = CARD_ENTRIES;
  const swap = { ...march, entry: 'swapped', action: 'swap' as const };
  const relocation = { ...march, entry: 'moved', action: 'relocation' as const };

  it.each([
    ['a placement, revisions and the retrieval', CARD_ENTRIES, undefined],
    ['no entry', [], undefined],
    ['two cameras', [placement, { ...march, camera_label: 'CAM 9' }], EntrySetProblem.TwoCameras],
    ['a camera swap', [placement, swap], EntrySetProblem.SwapOrRelocation],
    ['a relocation', [placement, relocation], EntrySetProblem.SwapOrRelocation],
    [
      'a second placement',
      [placement, { ...placement, entry: 'again' }],
      EntrySetProblem.SecondPlacement,
    ],
    ['a visit after the retrieval', [placement, july, may], EntrySetProblem.AfterRetrieval],
    ['no placement', [march, may], EntrySetProblem.NoPlacement],
    [
      'a placement that PACHA holds',
      [{ ...placement, registered: true }, march],
      EntrySetProblem.PartlyRegistered,
    ],
    [
      'a placement of another camera that PACHA holds',
      [{ ...placement, camera_label: 'CAM 9', registered: true }, march],
      EntrySetProblem.PartlyRegistered,
    ],
    [
      'no placement beside a visit that PACHA holds',
      [{ ...march, registered: true }, may],
      EntrySetProblem.NoPlacement,
    ],
  ])('says what the core would refuse in %s (D-652)', (_, entries, problem) => {
    expect(entrySetProblem(entries as Parameters<typeof entrySetProblem>[0])).toBe(problem);
  });
});

describe('the files outside the period in another deployment (UC-14 E2.2)', () => {
  it('places them in the deployment she picks, in the reading and in the import', async () => {
    const api = mainFlowApi(previewOf({ files_outside_period: 2 })).answer(
      '/field_register/list_deployments',
      done(STATION_DEPLOYMENTS),
    );
    const user = await give(api);
    await reviewShown();

    await user.click(screen.getByRole('button', { name: 'Otro despliegue' }));
    await user.click(await screen.findByRole('combobox', { name: 'Despliegue' }));
    // The preview no longer counts the files once they sit elsewhere.
    api.answer('/media/get_card_import_preview', done(previewOf()));
    await user.click(screen.getByRole('option', { name: /DEP-HC-1/ }));
    await screen.findByText('Se importan en el despliegue elegido.');
    await user.click(screen.getByRole('button', { name: 'Importar y verificar' }));

    const placed = OUTSIDE_FILES.map(({ file }) => ({
      deployment: STATION_DEPLOYMENTS[0]?.deployment,
      file,
    }));
    expect(inputsOf(api, '/media/get_card_import_preview').at(-1)).toMatchObject({
      request: { file_placements: placed },
    });
    expect(inputsOf(api, '/media/import_card')).toMatchObject([
      { confirmation: { file_placements: placed } },
    ]);
  });

  it('lets her import once the files have a deployment, while the preview counts them', async () => {
    const api = mainFlowApi(previewOf({ files_outside_period: 2 })).answer(
      '/field_register/list_deployments',
      done(STATION_DEPLOYMENTS),
    );
    const user = await give(api);
    await reviewShown();

    await user.click(screen.getByRole('button', { name: 'Otro despliegue' }));
    await user.click(await screen.findByRole('combobox', { name: 'Despliegue' }));
    await user.click(screen.getByRole('option', { name: /DEP-HC-1/ }));
    await screen.findByText('Se importan en el despliegue elegido.');

    expect(screen.getByRole('button', { name: 'Importar y verificar' })).toBeEnabled();
  });

  it('takes back «Este despliegue» when she asks for another one', async () => {
    const api = mainFlowApi(previewOf({ files_outside_period: 2 })).answer(
      '/field_register/list_deployments',
      done(STATION_DEPLOYMENTS),
    );
    const user = await give(api);
    await reviewShown();
    const here = screen.getByRole('button', { name: 'Este despliegue (corregir sus fechas)' });
    await user.click(here);

    await user.click(screen.getByRole('button', { name: 'Otro despliegue' }));

    expect(here).toHaveAttribute('aria-pressed', 'false');
    expect(screen.getByRole('button', { name: 'Importar y verificar' })).toBeDisabled();
  });

  it('says at step 2 why it offers no deployment when the list cannot be read', async () => {
    const api = mainFlowApi(previewOf({ files_outside_period: 2 })).answer(
      '/field_register/list_deployments',
      refusal(503, {}),
    );
    const user = await give(api);
    await reviewShown();

    await user.click(screen.getByRole('button', { name: 'Otro despliegue' }));

    expect(await screen.findByRole('alert')).toBeVisible();

    api.answer('/field_register/list_deployments', done(STATION_DEPLOYMENTS));
    await user.click(screen.getByRole('button', { name: 'Otro despliegue' }));

    expect(await screen.findByRole('combobox', { name: 'Despliegue' })).toBeVisible();
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it.each(['/field_register/list_deployments', '/media/get_card_import_preview'] as const)(
    'keeps «Este despliegue» taken back and says why the list failed, when %s answers last',
    async (last) => {
      const api = mainFlowApi(previewOf({ files_outside_period: 2 })).answer(
        '/field_register/list_deployments',
        refusal(503, {}),
      );
      const user = await give(api);
      await reviewShown();
      const here = screen.getByRole('button', { name: 'Este despliegue (corregir sus fechas)' });
      await user.click(here);
      const release = holding(api, last);

      await user.click(screen.getByRole('button', { name: 'Otro despliegue' }));
      await act(async () => {
        release();
        await Promise.resolve();
      });

      expect(await screen.findByRole('alert')).toBeVisible();
      expect(here).toHaveAttribute('aria-pressed', 'false');
      expect(screen.getByRole('button', { name: 'Importar y verificar' })).toBeDisabled();
    },
  );

  // Step 2 of a card whose list of deployments failed, with its alert on screen.
  async function failTheList(): Promise<User> {
    const api = mainFlowApi(previewOf({ files_outside_period: 2 })).answer(
      '/field_register/list_deployments',
      refusal(503, {}),
    );
    const user = await give(api);
    await reviewShown();
    await user.click(screen.getByRole('button', { name: 'Otro despliegue' }));
    await screen.findByRole('alert');
    return user;
  }

  it('takes the alert of the list away once she answers «Este despliegue»', async () => {
    const user = await failTheList();

    await user.click(screen.getByRole('button', { name: 'Este despliegue (corregir sus fechas)' }));

    await screen.findByText(/^Se importan en este despliegue\./);
    expect(screen.queryByRole('alert')).toBeNull();
    // Taking the answer back asks the question again, without the old failure.
    await user.click(screen.getByRole('button', { name: 'Este despliegue (corregir sus fechas)' }));
    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Importar y verificar' })).toBeDisabled();
    });
    expect(screen.queryByRole('alert')).toBeNull();
  });

  // Step 2 with the list of deployments on screen, for a card with files outside the period.
  async function showTheList(): Promise<{ api: FakeLocalApi; user: User }> {
    const api = mainFlowApi(previewOf({ files_outside_period: 2 })).answer(
      '/field_register/list_deployments',
      done(STATION_DEPLOYMENTS),
    );
    const user = await give(api);
    await reviewShown();
    await user.click(screen.getByRole('button', { name: 'Otro despliegue' }));
    await screen.findByRole('combobox', { name: 'Despliegue' });
    return { api, user };
  }

  async function pickTheDeployment(user: User): Promise<void> {
    await user.click(screen.getByRole('combobox', { name: 'Despliegue' }));
    await user.click(screen.getByRole('option', { name: /DEP-HC-1/ }));
  }

  it('takes the alert of the list away once she picks from the earlier list', async () => {
    const { api, user } = await showTheList();
    api.answer('/field_register/list_deployments', refusal(503, {}));
    await user.click(screen.getByRole('button', { name: 'Otro despliegue' }));
    await screen.findByRole('alert');

    await pickTheDeployment(user);

    await screen.findByText('Se importan en el despliegue elegido.');
    expect(screen.queryByRole('alert')).toBeNull();
    expect(screen.getByRole('button', { name: 'Importar y verificar' })).toBeEnabled();
  });

  it('forgets the failed list once she picks, although the card cannot be read then', async () => {
    const { api, user } = await showTheList();
    api.answer('/field_register/list_deployments', refusal(503, {}));
    await user.click(screen.getByRole('button', { name: 'Otro despliegue' }));
    await screen.findByRole('alert');
    api.answer('/media/get_card_import_preview', refusal(503, {}));
    await pickTheDeployment(user);
    api.answer(
      '/media/get_card_import_preview',
      done(previewOf({ files_outside_period: 2, sequence_count: 7 })),
    );

    const field = screen.getByRole('textbox', { name: 'Intervalo de agrupación (segundos)' });
    await user.clear(field);
    await user.type(field, '45{Enter}');

    // The pick was not kept, so step 2 asks again, without the old failure.
    await screen.findByText('secuencias con 45 s');
    expect(screen.getByRole('button', { name: 'Importar y verificar' })).toBeDisabled();
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('says nothing of a list that fails once the files have a deployment', async () => {
    const { api, user } = await showTheList();
    await pickTheDeployment(user);
    await screen.findByText('Se importan en el despliegue elegido.');
    api.answer('/field_register/list_deployments', refusal(503, {}));

    await user.click(screen.getByRole('button', { name: 'Otro despliegue' }));

    expect(screen.queryByRole('alert')).toBeNull();
    expect(screen.getByRole('button', { name: 'Importar y verificar' })).toBeEnabled();
  });

  it('drops the failed list when she takes a visit whose deployment covers every file', async () => {
    const api = mainFlowApi(anotherVisitPreview({ files_outside_period: 2 })).answer(
      '/field_register/list_deployments',
      refusal(503, {}),
    );
    const user = await give(api);
    await reviewShown();
    await user.click(screen.getByRole('button', { name: 'Otro despliegue' }));
    await screen.findByRole('alert');

    api.answer('/media/get_card_import_preview', done(anotherVisitPreview()));
    await user.click(screen.getByRole('button', { name: /^31 oct 2025 Recogida/u }));

    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Importar y verificar' })).toBeEnabled();
    });
    expect(screen.queryByRole('alert')).toBeNull();

    // Back at the first visit step 2 asks again, without the old failure.
    api.answer(
      '/media/get_card_import_preview',
      done(anotherVisitPreview({ files_outside_period: 2 })),
    );
    await user.click(screen.getByRole('button', { name: /^26 sep 2025 Revisión/u }));

    await screen.findByRole('heading', { name: /archivos fuera del periodo/ });
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('shows the alert of the list at step 2 only, and not on the next reading', async () => {
    const user = await failTheList();

    await user.click(screen.getByRole('button', { name: 'Volver al paso 1' }));
    expect(screen.queryByRole('alert')).toBeNull();
    await user.click(screen.getByRole('button', { name: 'Leer la tarjeta' }));

    await reviewShown();
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it.each([
    [
      'answers «Este despliegue» and takes it back',
      ['Este despliegue (corregir sus fechas)', 'Este despliegue (corregir sus fechas)'],
    ],
    ['reads a card again', ['Volver al paso 1', 'Leer la tarjeta']],
  ])('drops a failure of the list that arrives after she %s', async (_, presses) => {
    const api = mainFlowApi(previewOf({ files_outside_period: 2 })).answer(
      '/field_register/list_deployments',
      refusal(503, {}),
    );
    const user = await give(api);
    await reviewShown();
    const release = holding(api, '/field_register/list_deployments');
    await user.click(screen.getByRole('button', { name: 'Otro despliegue' }));

    for (const name of presses) {
      await user.click(screen.getByRole('button', { name }));
    }
    await reviewShown();
    await act(async () => {
      release();
      await Promise.resolve();
    });

    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('names each deployment with its station and first day, and takes it back', async () => {
    const api = mainFlowApi(previewOf({ files_outside_period: 2 })).answer(
      '/field_register/list_deployments',
      done(STATION_DEPLOYMENTS),
    );
    const user = await give(api);
    await reviewShown();
    await user.click(screen.getByRole('button', { name: 'Otro despliegue' }));
    await user.click(await screen.findByRole('combobox', { name: 'Despliegue' }));
    api.answer('/media/get_card_import_preview', done(previewOf()));
    await user.click(screen.getByRole('option', { name: 'DEP-HC-1 · Hollow Creek · 10 feb 2021' }));
    await screen.findByText('Se importan en el despliegue elegido.');

    expect(screen.getByRole('heading', { name: /^2\s+archivos fuera del periodo/ })).toBeVisible();

    await user.click(screen.getByRole('button', { name: 'Este despliegue (corregir sus fechas)' }));

    expect(screen.queryByText('Se importan en el despliegue elegido.')).toBeNull();
    expect(inputsOf(api, '/media/get_card_import_preview').at(-1)).toMatchObject({
      request: {
        file_placements: OUTSIDE_FILES.map(({ file }) => ({
          deployment: RETRIEVAL.deployment,
          file,
        })),
      },
    });
  });

  it('says that PACHA holds no other deployment', async () => {
    const own = { ...STATION_DEPLOYMENTS[0], deployment: RETRIEVAL.deployment };
    const api = mainFlowApi(previewOf({ files_outside_period: 2 })).answer(
      '/field_register/list_deployments',
      done([own]),
    );
    const user = await give(api);
    await reviewShown();

    await user.click(screen.getByRole('button', { name: 'Otro despliegue' }));

    expect(await screen.findByText('No hay otro despliegue en PACHA.')).toBeVisible();
  });

  it('does not offer the deployment that takes the card', async () => {
    const own = { ...STATION_DEPLOYMENTS[0], deployment: RETRIEVAL.deployment, code: 'OWN' };
    const api = mainFlowApi(previewOf({ files_outside_period: 2 })).answer(
      '/field_register/list_deployments',
      done([own, ...STATION_DEPLOYMENTS]),
    );
    const user = await give(api);
    await reviewShown();

    await user.click(screen.getByRole('button', { name: 'Otro despliegue' }));
    await user.click(await screen.findByRole('combobox', { name: 'Despliegue' }));

    expect(screen.queryByRole('option', { name: /OWN/ })).toBeNull();
    expect(screen.getByRole('option', { name: /DEP-HC-1/ })).toBeVisible();
  });
});

describe('a visit of another deployment', () => {
  it('takes back the deployment of the files outside the period, which step 2 asks again', () => {
    const chosen = { ...firstChoices(FOLDER, false), outsideDeployment: 'other' };
    const visit = { ...RETRIEVAL, deployment: 'another' };

    expect(chooseVisit(chosen, previewOf(), visit).outsideDeployment).toBeUndefined();
    expect(chooseVisit(chosen, previewOf(), RETRIEVAL).outsideDeployment).toBe('other');
  });
});

describe('the card of a revision (UC-14 V7)', () => {
  async function importedAt(
    action: 'revision' | 'retrieval',
    state: string,
  ): Promise<FakeLocalApi> {
    const api = mainFlowApi()
      .answer(
        '/field_register/get_card_visit',
        done({ ...RETRIEVAL, action, deployment_state: state }),
      )
      .answer(
        '/media/get_card_import_result',
        done(
          resultOf({
            deployment_state: state as CardState,
          }),
        ),
      );
    const user = await give(api);
    await reviewShown();
    await user.click(screen.getByRole('button', { name: 'Importar y verificar' }));
    await screen.findByRole('heading', { name: 'Tarjeta ST03_R4 importada' });
    return api;
  }

  it.each([
    [
      'Active',
      'Activo',
      'el despliegue sigue Activo y la próxima tarjeta se suma a él.',
      'Se importa al despliegue Activo, que sigue grabando; si la tarjeta de la recogida entró antes, el despliegue ya está Ingestado y sigue así.',
    ],
    [
      'Ended',
      'Terminado',
      'el despliegue sigue Terminado; pasa a Ingestado solo con la tarjeta de una recogida.',
      'Se importa al despliegue Terminado, que pasa a Ingestado solo si entra la tarjeta de una recogida.',
    ],
    [
      'Ingested',
      'Ingestado',
      'el despliegue ya estaba Ingestado y sigue así.',
      'Se importa al despliegue Ingestado: la tarjeta de la recogida entró antes, y el despliegue sigue así.',
    ],
    [
      'Archived',
      'Archivado',
      'el despliegue sigue Archivado.',
      'Se importa al despliegue Archivado, que sigue así.',
    ],
  ])('says that a deployment %s after a revision stays so', async (state, label, text, note) => {
    const api = await importedAt('revision', state);

    expect(await screen.findByRole('heading', { name: 'Tarjeta de una revisión' })).toBeVisible();
    expect(screen.getByText(new RegExp(`Visita de revisión del .*: ${text}`))).toBeVisible();
    expect(screen.getByText(note)).toBeVisible();
    // The chip of the card «Tarjeta importada» reads the same state.
    expect(screen.getByText(label)).toBeVisible();
    expect(inputsOf(api, '/field_register/get_card_visit')).toEqual([
      { coordinator: COORDINATOR, card_folder: FOLDER },
    ]);
  });

  it.each([
    ['Active', 'ST03 sigue Activo al importar la tarjeta, y la próxima tarjeta se suma a él.'],
    ['Ended', 'ST03 sigue Terminado; pasa a Ingestado solo con la tarjeta de una recogida.'],
    ['Ingested', 'ST03 ya está Ingestado y sigue así.'],
    ['Archived', 'ST03 sigue Archivado.'],
  ] as const)('says at step 2 what a revision leaves of a deployment %s', async (state, text) => {
    const visit = { ...RETRIEVAL, action: 'revision' as const, deployment_state: state };
    await give(mainFlowApi(previewOf({ visit })));
    await reviewShown();

    expect(screen.getByText(new RegExp(text))).toBeVisible();
  });

  it('says at step 2 that the card of a retrieval makes the deployment Ingested', async () => {
    await give(mainFlowApi());
    await reviewShown();

    expect(screen.getByText(/ST03 queda Ingestado al importar la tarjeta\./)).toBeVisible();
  });

  it('does not carry a revision into the result of the next card', async () => {
    const api = await importedAt('revision', 'Active');
    await screen.findByRole('heading', { name: 'Tarjeta de una revisión' });
    api.answer(
      '/field_register/get_card_visit',
      done({ ...RETRIEVAL, action: 'retrieval', deployment_state: 'Ingested' }),
    );
    const user = userEvent.setup();

    await user.click(screen.getByRole('button', { name: 'Importar otra tarjeta' }));
    await user.type(screen.getByRole('textbox', { name: 'Carpeta de la tarjeta' }), FOLDER);
    await user.click(screen.getByRole('button', { name: 'Leer la tarjeta' }));
    await user.click(await reviewShown());
    await screen.findByRole('heading', { name: 'Tarjeta ST03_R4 importada' });

    expect(screen.queryByRole('heading', { name: 'Tarjeta de una revisión' })).toBeNull();
  });

  it('says nothing of a revision after a retrieval', async () => {
    await importedAt('retrieval', 'Ingested');

    expect(screen.queryByRole('heading', { name: 'Tarjeta de una revisión' })).toBeNull();
  });

  it('counts the files of a repeated import and keeps the card of the revision', async () => {
    const api = mainFlowApi()
      .answer('/media/get_card_import_result', done(REPEATED_RESULT))
      .answer(
        '/field_register/get_card_visit',
        done({ ...RETRIEVAL, action: 'revision', deployment_state: 'Active' }),
      );
    const user = await give(api);

    await user.click(await reviewShown());

    expect(await screen.findByRole('heading', { name: 'Tarjeta de una revisión' })).toBeVisible();
    expect(screen.getByText(/37 archivos reemplazados y 12 añadidos/)).toBeVisible();
    expect(screen.queryByText(/Visita de revisión del/)).toBeNull();
  });
});
