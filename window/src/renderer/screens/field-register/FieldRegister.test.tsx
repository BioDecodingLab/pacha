import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

import type { components } from '../../../shared/api/schema.ts';

import { FakeLocalApi } from '../../api/fake-local-api.ts';
import type { OperationPath, OperationResult } from '../../api/local-api.ts';
import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import { Campaigns } from '../deployments/CampaignsScreen.tsx';
import { DeploymentAccess } from '../deployments/deployment-view.ts';
import { FieldRegister } from './FieldRegister.tsx';
import {
  CAMERA_CHANGE,
  CHANGE,
  COLLEAGUE,
  CONNECTED,
  DETAIL,
  DISCONNECTED,
  FAR_DOUBT,
  ID,
  LONE_VISIT_DOUBT,
  MEMBER,
  MIXED_CHANGES,
  ok,
  PREVIEW,
  QUESTIONS,
  REBUILD,
  refused,
  registerApi,
  SUGGESTIONS,
  visit,
} from './fixtures.ts';
import { rememberedMapping, rememberMapping, rememberOffset } from './memory.ts';

// Radix Select asks for the pointer's capture, which jsdom does not implement.
const POINTER = ['hasPointerCapture', 'releasePointerCapture', 'scrollIntoView'];
beforeAll(() => {
  for (const name of POINTER) {
    Object.defineProperty(Element.prototype, name, { value: () => false, configurable: true });
  }
});
afterAll(() => {
  for (const name of POINTER) {
    Reflect.deleteProperty(Element.prototype, name);
  }
});
// Stored moments show in the computer's zone, so every test stands at UTC−5 and starts from it.
beforeEach(() => {
  vi.stubEnv('TZ', 'America/Guayaquil');
  rememberOffset(-300);
});
afterEach(() => {
  vi.unstubAllEnvs();
  window.localStorage.clear();
});

type Schemas = components['schemas'];
type Built = Schemas['BuiltDeployment'];
type User = ReturnType<typeof userEvent.setup>;

const UNAVAILABLE = 'PACHA no pudo llegar a un servicio que necesita';
const FAULT = 'PACHA no pudo completar la acción';
const EMPTY_PREVIEW = { deployments: [], cameras: [], stations: [], cards: [] };
const [CLEAN, FAR] = PREVIEW.deployments as [Built, Built];
const previewOf = (...deployments: Built[]) =>
  ok<'/field_register/get_import_preview'>({ ...PREVIEW, deployments });
const newQuestions = (...titles: string[]) =>
  ok<'/field_register/list_changed_questions'>(
    titles.map((question) => ({ question, change: 'New' as const })),
  );
const HELD = {
  camera: ID.cam22,
  code: 'D25-0001',
  deployment: ID.deployment,
  station: ID.st06,
  place: DETAIL.place,
  start: '2025-02-27T14:00:00Z',
  end: null,
  state: 'Active',
  trap_nights: 10,
} as const;
const SURVEYS = [
  { survey: ID.survey, name: 'Monitoreo 2025' },
  { survey: ID.other, name: 'Monitoreo 2026' },
] as never;

function inputsOf(api: FakeLocalApi, path: OperationPath): unknown[] {
  return api.calls.filter((call) => call.path === path).map((call) => call.input);
}

function open(api = registerApi()): { api: FakeLocalApi; user: User } {
  const user = userEvent.setup();
  render(
    <LocalApiProvider api={api}>
      <FieldRegister member={MEMBER} onPage={() => undefined} />
    </LocalApiProvider>,
  );
  return { api, user };
}

const button = (name: string | RegExp): Promise<HTMLElement> =>
  screen.findByRole('button', { name });

// A dialog that opens after a read is found before Radix turns its pointer on.
async function dialog(name: RegExp | string): Promise<HTMLElement> {
  const found = await screen.findByRole('dialog', { name });
  await waitFor(() => {
    expect(found.style.pointerEvents).not.toBe('none');
  });
  return found;
}

const previewDialog = (): Promise<HTMLElement> => dialog(/2 despliegues/);

async function press(user: User, scope: HTMLElement, name: string | RegExp): Promise<void> {
  await user.click(within(scope).getByRole('button', { name }));
}

async function choose(user: User, field: string | RegExp, option: string): Promise<void> {
  await user.click(await screen.findByRole('combobox', { name: field }));
  await user.click(await screen.findByRole('option', { name: option }));
}

const match = (user: User, question: string, meaning: string): Promise<void> =>
  choose(user, `Dato de PACHA: ${question}`, meaning);

async function matchNeeded(user: User): Promise<void> {
  await match(user, '1_Accion', 'Acción de la visita');
  await match(user, '2_Fecha_y_hora', 'Fecha y hora');
  await match(user, '3_Camara', 'Cámara');
}

async function readFile(user: User, path = ' /tmp/v.csv '): Promise<void> {
  await user.type(await screen.findByLabelText('Ruta del archivo exportado'), path);
  await user.click(await button('Leer el archivo'));
}

async function readPeriod(user: User): Promise<void> {
  await user.click(await button('Buscar entradas nuevas'));
  const form = await dialog('Importar desde Epicollect');
  await user.type(within(form).getByLabelText('Desde'), '2025-01-01');
  await user.type(within(form).getByLabelText('Hasta'), '2025-12-31');
  await press(user, form, 'Leer las entradas');
}

async function confirmClean(user: User): Promise<void> {
  await press(user, await previewDialog(), /no tienen dudas/);
}

const confirmations = (api: FakeLocalApi): Schemas['ImportConfirmation'][] =>
  inputsOf(api, '/field_register/confirm_import').map(
    (input) => (input as { confirmation: Schemas['ImportConfirmation'] }).confirmation,
  );

async function confirmed(api: FakeLocalApi): Promise<Schemas['ImportConfirmation'] | undefined> {
  await waitFor(() => {
    expect(confirmations(api)).not.toEqual([]);
  });
  return confirmations(api).at(-1);
}

// The fake gives one answer per operation, so this gives another one to the calls whose input fits.
function answerWhen<P extends OperationPath>(
  api: FakeLocalApi,
  path: P,
  fits: (input: Record<string, unknown>) => boolean,
  other: OperationResult<P>,
): FakeLocalApi {
  const call = api.call.bind(api);
  // Widened, so the compiler lets it be compared with the address of each call.
  const wanted: OperationPath = path;
  api.call = async (asked, input) => {
    const result = await call(asked, input);
    return asked === wanted && fits(input) ? (other as unknown as typeof result) : result;
  };
  return api;
}

const registration = (by: string): Schemas['ExistingRegistration'] => ({
  registered_visit: ID.visit,
  registered_by: by,
  registered_at: '2026-10-19T14:10:00Z',
  entry_not_registered: null,
});

// The walks of this file match the form's questions, type and go through dialogs. The longest takes
// 2.2 s alone, and the node's parallel checks cut it at vitest's default of 5 s. Rule 10 of
// docs/testing.md therefore gives each test up to 20 s, so the file's next walk has the limit too.
// A walk that hangs still fails (D-1119).
const WALK = { timeout: 20_000 };

describe('UC-13 V8, V13, E9: the Epicollect project', WALK, () => {
  it('connects, shows the form questions and saves a mapping only once it is complete', async () => {
    const api = registerApi()
      .answer('/field_register/get_epicollect_connection', ok(DISCONNECTED))
      .answer('/field_register/connect_epicollect_project', ok(undefined));
    const { user } = open(api);
    await user.type(await screen.findByLabelText('Nombre del proyecto'), ' visitas ');
    await user.type(screen.getByLabelText(/ID del cliente/), 'id-1');
    expect(await button('Conectar')).toBeDisabled();
    await user.type(screen.getByLabelText('Secreto del cliente'), 'clave');

    await user.click(await button('Conectar'));
    const save = await button('Guardar el emparejamiento');

    expect(inputsOf(api, '/field_register/connect_epicollect_project')).toEqual([
      { coordinator: MEMBER, project_name: 'visitas', client_id: 'id-1', client_secret: 'clave' },
    ]);
    expect(save).toBeDisabled();
    await matchNeeded(user);
    // The station's name goes to the coordinators' folder, which the row says (D-650, D-874).
    await match(user, '4_Nombre_de_la_estacion', 'Nombre de la estación');
    expect(screen.getByRole('row', { name: /4_Nombre/ })).toHaveTextContent('Solo coordinación');
    await user.click(save);
    expect(await screen.findByText('PACHA guardó el emparejamiento.')).toBeVisible();
    expect(rememberedMapping()).toHaveLength(4);
  });

  it('says so when Epicollect refuses the client app', async () => {
    const api = registerApi()
      .answer('/field_register/get_epicollect_connection', ok(DISCONNECTED))
      .answer('/field_register/connect_epicollect_project', refused(503));
    const { user } = open(api);
    await user.type(await screen.findByLabelText('Nombre del proyecto'), 'visitas');
    await user.type(screen.getByLabelText(/ID del cliente/), 'id-1');
    await user.type(screen.getByLabelText('Secreto del cliente'), 'mala');

    await user.click(await button('Conectar'));

    expect(await screen.findByRole('alert')).toHaveTextContent('no pudo entrar al proyecto');
  });

  it('shows why the last read failed and when PACHA last read', async () => {
    open(
      registerApi().answer(
        '/field_register/get_epicollect_connection',
        ok({ ...CONNECTED, failure: 'AccessRefused' }),
      ),
    );

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Epicollect rechaza el ID y el secreto del cliente. Última lectura: 19 oct 2026, 17:40.',
    );
    expect(screen.getAllByText(/Última lectura/)).toHaveLength(1);
  });

  it('says that PACHA never read the entries of a new connection', async () => {
    open(
      registerApi().answer(
        '/field_register/get_epicollect_connection',
        ok({ ...CONNECTED, last_read_at: null }),
      ),
    );

    expect(await screen.findByText(/todavía no lee las entradas/)).toBeVisible();
  });

  it('replaces the client app, forgets the typed secret and reads the card again', async () => {
    const api = registerApi().answer(
      '/field_register/replace_epicollect_client_app',
      ok(undefined),
    );
    const { user } = open(api);
    await user.click(await button('Cambiar el ID y el secreto del cliente'));
    const form = await dialog('Cambiar el cliente del proyecto');
    await user.type(within(form).getByLabelText(/ID del cliente/), 'id-2');
    await user.type(within(form).getByLabelText('Secreto del cliente'), 'nueva');

    await press(user, form, 'Guardar');

    expect(await screen.findByText(/borró el secreto anterior/)).toBeVisible();
    expect(inputsOf(api, '/field_register/replace_epicollect_client_app')).toEqual([
      { coordinator: MEMBER, client_id: 'id-2', client_secret: 'nueva' },
    ]);
    expect(inputsOf(api, '/field_register/get_epicollect_connection')).toHaveLength(2);
    await user.click(await button('Cambiar el ID y el secreto del cliente'));
    expect(screen.getByLabelText('Secreto del cliente')).toHaveValue('');
  });

  it('disconnects only after she confirms', async () => {
    const api = registerApi().answer(
      '/field_register/disconnect_epicollect_project',
      ok(undefined),
    );
    const { user } = open(api);
    await user.click(await button('Desconectar'));
    const ask = await dialog(/Desconectar/);
    expect(inputsOf(api, '/field_register/disconnect_epicollect_project')).toEqual([]);

    await press(user, ask, 'Desconectar');

    expect(await screen.findByText(/desconectó el proyecto/)).toBeVisible();
  });
});

describe('UC-13 V9 and V6: the preview and its confirmation', WALK, () => {
  it('reads a period from the project and confirms only what has no doubt', async () => {
    const { api, user } = open();
    await readPeriod(user);
    const preview = await dialog('3 entradas · 2 despliegues');

    await press(user, preview, 'Confirmar las que no tienen dudas');

    expect(await screen.findByText('PACHA registró 1 despliegue.')).toBeVisible();
    expect(inputsOf(api, '/field_register/confirm_import')).toMatchObject([
      {
        coordinator: MEMBER,
        confirmation: {
          request: { period: { start: '2025-01-01', end: '2025-12-31' }, register_file: null },
          confirmed_deployments: [ID.clean],
          doubt_resolutions: [],
          grouping_corrections: [],
        },
      },
    ]);
    expect(inputsOf(api, '/field_register/get_epicollect_connection')).toHaveLength(2);

    await readFile(user);

    expect(screen.queryByText('PACHA registró 1 despliegue.')).toBeNull();
  });

  it('reads in the zone and for the surveys that she chose', async () => {
    const api = registerApi().answer('/field_register/list_surveys', ok(SURVEYS));
    const { user } = open(api);
    await user.click(await screen.findByRole('checkbox', { name: 'Monitoreo 2025' }));
    await user.click(screen.getByRole('checkbox', { name: 'Monitoreo 2026' }));
    await choose(user, 'Zona horaria', 'UTC−3');

    await readFile(user);
    await confirmClean(user);

    expect((await confirmed(api))?.request).toMatchObject({
      surveys: [ID.survey, ID.other],
      utc_offset: '-PT3H',
    });
  });

  it('starts from the zone of the last import and lists each deployment’s visits', async () => {
    rememberOffset(-180);
    const { user } = open();
    expect(screen.getByRole('combobox', { name: 'Zona horaria' })).toHaveTextContent('UTC−3');

    await readFile(user, 'C:\\datos\\visitas.csv');

    const preview = await previewDialog();
    expect(preview).toHaveTextContent('Archivo visitas.csv, en UTC−3.');
    // The preview's moments are at UTC−5, so at the chosen zone they show two hours later.
    expect(preview).toHaveTextContent('Retiro · 2 jul 2025, 12:00');
  });

  it.each([
    ['Confirmar como nueva', true],
    ['Emparejar con una de las listas', false],
  ])('records her choice «%s» on a far station', async (choice, accepted) => {
    const { api, user } = open();
    await readFile(user);
    const preview = await previewDialog();
    await user.click(within(preview).getByRole('radio', { name: choice }));
    const help = within(preview).queryByText('Se une a la estación con ese nombre.');
    expect(help !== null).toBe(!accepted);

    await press(user, preview, 'Confirmar 2 despliegues');

    expect(await confirmed(api)).toMatchObject({
      request: { register_file: '/tmp/v.csv', period: null },
      confirmed_deployments: [ID.clean, ID.far],
      doubt_resolutions: [{ doubt: ID.doubt, accepted_fix: accepted }],
    });
  });

  it('joins a typed name to the listed camera or station she picks', async () => {
    const api = registerApi().answer(
      '/field_register/get_import_preview',
      previewOf(CLEAN, { ...FAR, station_label: 'Bosque Alto', doubts: [] }),
    );
    const { user } = open(api);
    await readFile(user);
    const preview = await previewDialog();
    await choose(user, 'CAM 40', 'CAM 31');
    await choose(user, 'Bosque Alto', 'ST06');

    await press(user, preview, /no tienen dudas/);

    expect((await confirmed(api))?.grouping_corrections).toMatchObject([
      { kind: 'Camera', typed_label: 'CAM 40', camera: ID.cam31, confirmed_as_new: false },
      { kind: 'Station', typed_label: 'Bosque Alto', station: ID.st06 },
    ]);
  });

  // «Sur» is listed. One «Norte» joins it from 20 m, and another, 2 km away, is new.
  const norte = (station: string | null, ...spellings: string[]) => ({
    station,
    proposed_new: station === null,
    spellings,
    labels: spellings,
    doubt: null,
  });
  const twoStations = async (
    ...stations: Schemas['StationGrouping'][]
  ): Promise<{ api: FakeLocalApi; user: User; preview: HTMLElement }> => {
    const place = { ...DETAIL.place, code: 'Sur' };
    const api = registerApi()
      .answer('/field_register/get_import_preview', ok({ ...PREVIEW, stations }))
      .answer(
        '/field_register/list_deployments',
        ok([HELD, { ...HELD, deployment: ID.other, station: ID.far, place }]),
      );
    const { user } = open(api);
    await readFile(user);
    const preview = await previewDialog();
    await user.click(within(preview).getByText('Ver y corregir cada agrupación'));
    return { api, user, preview };
  };

  it('moves together two groupings of one typed name, and shows both moved (UC-13 V9.3)', async () => {
    const { api, user, preview } = await twoStations(norte(ID.far, 'Norte'), norte(null, 'Norte'));
    const selects = within(preview).getAllByRole('combobox', { name: 'Norte' });
    const [proposed] = selects as [HTMLElement, HTMLElement];

    await user.click(proposed);
    await user.click(await screen.findByRole('option', { name: 'ST06' }));

    for (const select of selects) {
      expect(select).toHaveTextContent('ST06');
    }
    await press(user, preview, /no tienen dudas/);
    expect((await confirmed(api))?.grouping_corrections).toMatchObject([
      { typed_label: 'Norte', station: ID.st06 },
      { typed_label: 'Norte', station: ID.st06 },
    ]);
  });

  it('shows «new» in a grouping that takes it through a shared name', async () => {
    const { user, preview } = await twoStations(
      norte(ID.st06, 'Norte'),
      norte(ID.far, 'Norte', 'Sur'),
    );

    await choose(user, 'Norte', 'Confirmar como nueva');

    expect(within(preview).getByRole('combobox', { name: 'Norte, Sur' })).toHaveTextContent(
      'Confirmar como nueva',
    );
  });

  it('lets her move a camera that the preview joined to the wrong one', async () => {
    const api = registerApi().answer(
      '/field_register/get_import_preview',
      // «PE 7» is a spelling of CAM 22 that an earlier import kept, and «CAMCT22» reads as CAM 22.
      previewOf(CLEAN, { ...CLEAN, built_deployment: ID.far, camera_label: 'PE 7' }),
    );
    const { user } = open(api);
    await readFile(user);
    const preview = await previewDialog();
    await user.click(within(preview).getByText('Ver y corregir cada agrupación'));
    await choose(user, 'CAM 22, CAMCT22', 'CAM 31');

    await press(user, preview, /no tienen dudas/);

    expect((await confirmed(api))?.grouping_corrections).toMatchObject([
      { typed_label: 'CAM 22', camera: ID.cam31 },
      { typed_label: 'PE 7', camera: ID.cam31 },
    ]);
  });

  const offering = (): FakeLocalApi => {
    const offer = (camera: string, needsFix: boolean) => ({
      camera: { camera, identifier: 'CAM 40', deleted: true },
      needs_fix: needsFix,
    });
    return registerApi().answer(
      '/field_register/list_deleted_cameras',
      ok([offer(ID.visit, true), offer(ID.other, false)] as never),
    );
  };

  it.each([
    ['restores a deleted camera with its confirmed deployment', undefined, ID.other, true],
    ['restores nothing when she picks a listed camera instead', 'CAM 31', ID.cam31, false],
  ])('%s (D-789)', async (_, pick, camera, restored) => {
    const api = offering();
    const { user } = open(api);
    await readFile(user);
    const preview = await previewDialog();
    if (pick !== undefined) {
      await choose(user, 'CAM 40', pick);
    }
    await user.click(within(preview).getByRole('radio', { name: 'Confirmar como nueva' }));

    await press(user, preview, 'Confirmar 2 despliegues');

    expect((await confirmed(api))?.grouping_corrections).toMatchObject([
      { typed_label: 'CAM 40', camera, restore_deleted_camera: restored },
    ]);
  });

  it.each([
    ['waits on a doubt', false],
    ['she unticks', true],
  ])('restores no camera of a deployment that %s (D-363)', async (_, answered) => {
    const api = offering();
    const { user } = open(api);
    await readFile(user);
    const preview = await previewDialog();
    if (answered) {
      await user.click(within(preview).getByRole('radio', { name: 'Confirmar como nueva' }));
      await user.click(within(preview).getByRole('checkbox', { name: /Confirmar CAM 40/ }));
    }

    await press(user, preview, /no tienen dudas|1 despliegue/);

    expect((await confirmed(api))?.grouping_corrections).toEqual([]);
  });

  it('shows an entry without a label as lacking its camera and writes no spelling', async () => {
    const [clean] = PREVIEW.deployments;
    const api = registerApi().answer(
      '/field_register/get_import_preview',
      ok({
        ...PREVIEW,
        deployments: [{ ...clean, camera_label: '' } as Schemas['BuiltDeployment']],
        cameras: [{ camera: null, proposed_new: true, spellings: [''], labels: [''] }],
      }),
    );
    const { user } = open(api);
    await readFile(user);

    const preview = await dialog(/1 despliegue/);

    expect(preview).toHaveTextContent('sin cámara · Rio Claro');
    expect(within(preview).queryByRole('combobox', { name: '' })).toBeNull();
  });

  it('leaves out the deployment that she unticks', async () => {
    const { api, user } = open();
    await readFile(user);
    const preview = await previewDialog();
    await user.click(within(preview).getByRole('radio', { name: 'Confirmar como nueva' }));

    await user.click(within(preview).getByRole('checkbox', { name: /Confirmar CAM 22/ }));
    await press(user, preview, 'Confirmar 1 despliegue');

    expect((await confirmed(api))?.confirmed_deployments).toEqual([ID.far]);
  });

  it.each([
    ['/field_register/list_cameras'],
    ['/field_register/list_deployments'],
    ['/field_register/list_deleted_cameras'],
  ] as const)('says that a known name may show as new when %s fails', async (path) => {
    const { user } = open(registerApi().answer(path, refused(500)));

    await readFile(user);

    expect(await screen.findByText(/no pudo leer las listas/)).toBeVisible();
  });

  it('confirms nothing while every deployment waits for her answer', async () => {
    const api = registerApi().answer(
      '/field_register/get_import_preview',
      ok({ ...PREVIEW, deployments: PREVIEW.deployments.slice(1) }),
    );
    const { user } = open(api);
    await readFile(user);

    const preview = await dialog(/1 despliegue/);

    expect(within(preview).getByRole('button', { name: /^Confirmar (las|\d)/ })).toBeDisabled();
  });

  it('records nothing when she leaves it for later', async () => {
    const { api, user } = open();
    await readFile(user);

    await press(user, await previewDialog(), 'Después');

    expect(screen.queryByRole('dialog')).toBeNull();
    expect(inputsOf(api, '/field_register/confirm_import')).toEqual([]);
  });
});

describe('UC-13 E11: entries registered on another computer', WALK, () => {
  const conflicting = (): FakeLocalApi =>
    registerApi()
      .answer('/field_register/confirm_import', refused(409, 'EntryAlreadyRegistered'))
      .answer('/field_register/get_existing_registration', ok(registration(COLLEAGUE)))
      .answer(
        '/synchronisation/get_person',
        ok({ display_name: 'Nora S.', full_name: 'Nora Salcedo' } as never),
      );
  const conflictDialog = async (api: FakeLocalApi): Promise<{ user: User; shown: HTMLElement }> => {
    const { user } = open(api);
    await readFile(user);
    await confirmClean(user);
    return { user, shown: await dialog('Estas entradas ya están registradas') };
  };

  it('names the deployment, who registered it and when, and reads the lists again', async () => {
    const api = conflicting();

    const { shown } = await conflictDialog(api);

    expect(shown).toHaveTextContent(
      'CAM 22 · Rio Claro · 27 feb 2025: Nora S. las registró el 19 oct 2026, 09:10.',
    );
    expect(inputsOf(api, '/field_register/get_existing_registration')).toMatchObject([
      { camera: ID.cam22, station: ID.st06, day: '2025-02-27', action: 'placement' },
    ]);
    expect(inputsOf(api, '/field_register/list_deployments')).toHaveLength(2);
  });

  it('records the other deployments once she reads again', async () => {
    const api = conflicting();
    const { user, shown } = await conflictDialog(api);
    api.answer('/field_register/confirm_import', ok(undefined));

    await press(user, shown, 'Volver a leer');
    const preview = await previewDialog();
    expect(within(preview).getByRole('checkbox', { name: /CAM 22/ })).not.toBeChecked();
    await user.click(within(preview).getByRole('radio', { name: 'Confirmar como nueva' }));
    await press(user, preview, 'Confirmar 1 despliegue');

    expect(await screen.findByText('PACHA registró 1 despliegue.')).toBeVisible();
    expect(confirmations(api).at(-1)?.confirmed_deployments).toEqual([ID.far]);
  });

  it('names only the deployment that is held, by the camera that the register holds now', async () => {
    const api = conflicting().answer(
      '/field_register/get_import_preview',
      previewOf({ ...CLEAN, visits: [visit({ camera: ID.other })] }, { ...FAR, doubts: [] }),
    );

    const { user, shown } = await conflictDialog(api);

    expect(shown).toHaveTextContent('CAM 22 · Rio Claro');
    expect(shown).not.toHaveTextContent('Loma Verde');
    expect(shown).not.toHaveTextContent('desmarca');
    expect(inputsOf(api, '/field_register/get_existing_registration')).toContainEqual(
      expect.objectContaining({ camera: ID.cam22, station: ID.st06 }),
    );

    await press(user, shown, 'Volver a leer');
    const preview = await previewDialog();
    expect(within(preview).getByRole('checkbox', { name: /CAM 40/ })).toBeChecked();
  });

  it('says «tú» for the entries that she registered herself', async () => {
    const api = conflicting().answer(
      '/field_register/get_existing_registration',
      ok(registration(MEMBER)),
    );

    const { shown } = await conflictDialog(api);

    expect(shown).toHaveTextContent('Las registraste tú el 19 oct 2026, 09:10.');
  });

  it('names another coordinator when the name cannot be read', async () => {
    const { shown } = await conflictDialog(
      conflicting().answer('/synchronisation/get_person', refused(500)),
    );

    expect(shown).toHaveTextContent('Otra persona de coordinación las registró');
  });

  it('asks about every visit, since only the later one may be registered', async () => {
    const api = conflicting().answer('/field_register/get_existing_registration', ok(null));

    const { shown } = await conflictDialog(api);

    expect(shown).toHaveTextContent('CAM 22 · Rio Claro · 27 feb 2025: PACHA no pudo averiguar');
    expect(inputsOf(api, '/field_register/get_existing_registration')).toMatchObject([
      { action: 'placement' },
      { action: 'retrieval', day: '2025-07-02' },
    ]);
  });

  it.each([
    ['the project cannot be reached', 'Rio Claro'],
    ['the station is not in the register yet', 'Quebrada'],
  ])('still names each deployment when %s', async (_, station) => {
    const [clean] = PREVIEW.deployments;
    const api = conflicting()
      .answer(
        '/field_register/get_import_preview',
        ok({
          ...PREVIEW,
          deployments: [{ ...clean, station_label: station } as Schemas['BuiltDeployment']],
        }),
      )
      .answer('/field_register/get_existing_registration', refused(503));
    const { user } = open(api);
    await readFile(user);

    await press(user, await dialog(/1 despliegue/), /no tienen dudas/);

    const shown = await dialog('Estas entradas ya están registradas');
    expect(shown).toHaveTextContent(`CAM 22 · ${station} · 27 feb 2025: PACHA no pudo averiguar`);
  });

  it('reads each day and hour of a UTC moment at the import’s offset', async () => {
    // 23:00 of 27 February at UTC−3.
    const evening = '2025-02-28T02:00:00Z';
    const api = conflicting().answer(
      '/field_register/get_import_preview',
      previewOf({
        ...CLEAN,
        start: evening,
        end: '2025-07-03T02:00:00Z',
        visits: [visit({ action: 'placement', moment: evening })],
      }),
    );
    const { user } = open(api);
    await choose(user, 'Zona horaria', 'UTC−3');
    await readFile(user);
    const preview = await dialog(/1 despliegue/);
    expect(preview).toHaveTextContent('27 feb 2025 – 2 jul 2025');

    await press(user, preview, /no tienen dudas/);

    const shown = await dialog('Estas entradas ya están registradas');
    expect(shown).toHaveTextContent('27 feb 2025: Nora S. las registró el 19 oct 2026, 11:10.');
    expect(inputsOf(api, '/field_register/get_existing_registration')).toMatchObject([
      { day: '2025-02-27' },
    ]);
  });

  // The other computer may record the station under the first name typed, or number its code.
  it.each([
    ['another name', 'Rio Klaro', 'Rio Claro'],
    ['a numbered code', 'Rio Claro', 'Rio Claro-2'],
  ])('names a deployment that another computer recorded under %s', async (_, typed, code) => {
    const api = conflicting().answer(
      '/field_register/get_import_preview',
      previewOf({ ...CLEAN, camera_label: 'CAM 31', station_label: typed }),
    );
    const theirs = { ...HELD, camera: ID.cam31, station: ID.far, place: { ...DETAIL.place, code } };
    answerWhen(
      api,
      '/field_register/get_existing_registration',
      (input) => input['station'] !== ID.far,
      ok(null),
    );
    const { user } = open(api);
    await readFile(user);
    const preview = await dialog(/1 despliegue/);
    api.answer('/field_register/list_deployments', ok([HELD, theirs]));

    await press(user, preview, /no tienen dudas/);

    const shown = await dialog('Estas entradas ya están registradas');
    expect(shown).toHaveTextContent(`CAM 31 · ${typed} · 27 feb 2025: Nora S. las registró`);
  });

  it.each<[string, Partial<Built>, (api: FakeLocalApi) => unknown]>([
    [
      'its check fails',
      { camera_label: 'CAM 31' },
      (api) =>
        answerWhen(
          api.answer(
            '/field_register/list_deployments',
            ok([HELD, { ...HELD, deployment: ID.other, camera: ID.cam31 }]),
          ),
          '/field_register/get_existing_registration',
          (input) => input['camera'] === ID.cam31,
          refused(503),
        ),
    ],
    [
      'its camera is new and a list cannot be read again',
      { camera_label: 'CAM 40', visits: FAR.visits },
      (api) => api.answer('/field_register/list_cameras', refused(503)),
    ],
  ])('names beside a held deployment one that may be held, since %s', async (_, patch, fail) => {
    const api = conflicting().answer(
      '/field_register/get_import_preview',
      previewOf(CLEAN, { ...CLEAN, built_deployment: ID.far, ...patch }),
    );
    const { user } = open(api);
    await readFile(user);
    const preview = await previewDialog();
    fail(api);

    await press(user, preview, /no tienen dudas/);

    const shown = await dialog('Estas entradas ya están registradas');
    expect(shown).toHaveTextContent('CAM 22 · Rio Claro · 27 feb 2025: Nora S. las registró');
    const second = `${patch.camera_label ?? 'CAM 22'} · ${patch.station_label ?? 'Rio Claro'}`;
    expect(shown).toHaveTextContent(`${second} · 27 feb 2025: PACHA no pudo averiguar`);
  });

  it('keeps ticked a deployment whose registration it could not find', async () => {
    const api = conflicting().answer('/field_register/get_existing_registration', refused(503));
    const { user, shown } = await conflictDialog(api);
    expect(shown).toHaveTextContent('desmarca');

    await press(user, shown, 'Volver a leer');

    const preview = await previewDialog();
    expect(within(preview).getByRole('checkbox', { name: /CAM 22/ })).toBeChecked();
  });

  it('asks about no changed answer again when she reads once more', async () => {
    const api = conflicting().answer('/field_register/list_visit_answer_changes', ok([CHANGE]));
    const { user } = open(api);
    await readFile(user);
    await press(user, await dialog('Entradas que cambiaron en Epicollect'), 'Después');
    await confirmClean(user);
    const shown = await dialog('Estas entradas ya están registradas');

    await press(user, shown, 'Volver a leer');

    expect(await previewDialog()).toBeVisible();
  });
});

describe('a call that the core refuses says why and changes nothing', WALK, () => {
  it.each([
    [403, undefined, 'Solo una coordinadora puede hacer esto'],
    [500, undefined, FAULT],
    [503, undefined, UNAVAILABLE],
    [507, 'Full', 'La nube no tiene espacio'],
    [507, 'Refused', 'La nube rechaza lo que escribe este equipo'],
    [507, 'ReserveOnly', 'solo guarda lo urgente'],
  ])('words a confirmation refused with %i %s', async (status, store, words) => {
    const api = registerApi().answer('/field_register/confirm_import', {
      outcome: 'refused',
      refusal: { status, body: { exception: 'CloudNeeded', store } },
    } as never);
    const { user } = open(api);
    await readFile(user);

    await confirmClean(user);

    expect(await screen.findByRole('alert')).toHaveTextContent(words);
    expect(screen.getByRole('dialog', { name: /2 despliegues/ })).toBeVisible();
  });

  it('says that no core answers', async () => {
    const api = registerApi().answer('/field_register/confirm_import', {
      outcome: 'core-unavailable',
    });
    const { user } = open(api);
    await readFile(user);

    await confirmClean(user);

    expect(await screen.findByRole('alert')).toHaveTextContent('no pudo hablar con su núcleo');
  });

  it.each([
    ['/field_register/list_visits_deleted_in_epicollect'],
    ['/field_register/list_surveys'],
    ['/field_register/get_epicollect_connection'],
  ] as const)('says that %s failed', async (path) => {
    open(registerApi().answer(path, refused(500)));

    expect(await screen.findByRole('alert')).toHaveTextContent(FAULT);
  });

  it('says that the lists for the form failed', async () => {
    const { user } = open(registerApi().answer('/field_register/get_form_lists', refused(503)));

    await user.click(await button('Preparar las listas'));

    expect(await screen.findByText(new RegExp(UNAVAILABLE))).toBeVisible();
  });

  it('keeps the project connected when the disconnection is refused', async () => {
    const api = registerApi().answer('/field_register/disconnect_epicollect_project', refused(403));
    const { user } = open(api);
    await user.click(await button('Desconectar'));

    const ask = await dialog(/Desconectar/);
    await press(user, ask, 'Desconectar');

    expect(await screen.findByText(/Solo una coordinadora puede/)).toBeVisible();
    expect(screen.queryByText(/desconectó el proyecto/)).toBeNull();
  });

  it('keeps the matching page and remembers nothing when the save is refused', async () => {
    rememberOffset(-300);
    const api = registerApi()
      .answer('/field_register/get_epicollect_connection', ok(DISCONNECTED))
      .answer('/field_register/connect_epicollect_project', ok(undefined))
      .answer('/field_register/save_form_mapping', refused(403));
    const { user } = open(api);
    await user.type(await screen.findByLabelText('Nombre del proyecto'), 'visitas');
    await user.type(screen.getByLabelText(/ID del cliente/), 'id-1');
    await user.type(screen.getByLabelText('Secreto del cliente'), 'clave');
    await user.click(await button('Conectar'));
    await button('Guardar el emparejamiento');
    await matchNeeded(user);

    await user.click(await button('Guardar el emparejamiento'));

    expect(await screen.findByRole('alert')).toHaveTextContent('Solo una coordinadora');
    expect(rememberedMapping()).toEqual([]);
  });

  it.each([
    ['/field_register/list_visit_answer_changes'],
    ['/field_register/get_import_preview'],
  ] as const)('stops the import when %s fails', async (path) => {
    const { user } = open(registerApi().answer(path, refused(500)));

    await readFile(user);

    expect(await screen.findByRole('alert')).toHaveTextContent('PACHA no pudo leer el registro');
  });
});

describe('UC-13 E10 and E9: what cannot be read', WALK, () => {
  it.each([
    ['ExcelMatrix', 'no lee una matriz de Excel'],
    ['Damaged', 'está dañado'],
  ] as const)('says why a file cannot be read: %s', async (problem, words) => {
    const api = registerApi()
      .answer('/field_register/list_changed_questions', refused(500))
      .answer('/field_register/get_register_file_problem', ok(problem));
    const { user } = open(api);

    await readFile(user);

    expect(await screen.findByRole('alert')).toHaveTextContent(words);
    expect(inputsOf(api, '/field_register/get_import_preview')).toEqual([]);
  });

  it('gives the reason of an unanswered project and the last read', async () => {
    const api = registerApi().answer('/field_register/list_changed_questions', refused(503));
    const { user } = open(api);
    await user.click(await button('Buscar entradas nuevas'));
    const form = await dialog('Importar desde Epicollect');
    await user.type(within(form).getByLabelText('Desde'), '2025-01-01');
    await user.type(within(form).getByLabelText('Hasta'), '2025-12-31');
    act(() => {
      api.answer(
        '/field_register/get_epicollect_connection',
        ok({ ...CONNECTED, failure: 'Unreachable' }),
      );
    });

    await press(user, form, 'Leer las entradas');

    expect(await screen.findByText(/no pudo llegar a Epicollect\. Última lectura/)).toBeVisible();
  });
});

describe('UC-13 E8: questions that differ from the saved mapping', WALK, () => {
  const NEW = [{ question: '14_Observaciones', change: 'New' }] as const;
  const SAVED = [
    { question: '3_Accion', meaning: 'Action' },
    { question: '2_Fecha', meaning: 'DateAndTime' },
    { question: '4_Camara', meaning: 'Camera' },
  ] as const;
  const importButton = (): Promise<HTMLElement> => button('Importar los despliegues');
  const next = async (user: User, pick?: string): Promise<void> => {
    const asked = await dialog('Preguntas del formulario que cambiaron');
    if (pick !== undefined) {
      await user.click(within(asked).getByRole('radio', { name: pick }));
    }
    await press(user, asked, 'Seguir');
  };

  it('imports with a new question left unmatched, without saving a mapping', async () => {
    const api = registerApi().answer('/field_register/list_changed_questions', ok([...NEW]));
    const { user } = open(api);
    await readFile(user);
    const asked = await dialog('Preguntas del formulario que cambiaron');
    expect(asked).toHaveTextContent('Pregunta nueva');
    expect(asked).toHaveTextContent('La pregunta «14_Observaciones» es nueva');

    await press(user, asked, 'Seguir');

    expect(await previewDialog()).toBeVisible();
    expect(inputsOf(api, '/field_register/save_form_mapping')).toEqual([]);
  });

  it('shows the changed answers when a new question brings no new deployment', async () => {
    const api = registerApi()
      .answer('/field_register/list_changed_questions', ok([...NEW]))
      .answer('/field_register/get_import_preview', ok(EMPTY_PREVIEW))
      .answer('/field_register/list_visit_answer_changes', ok([CHANGE]));
    const { user } = open(api);
    await readFile(user);

    await next(user);

    expect(await dialog('Entradas que cambiaron en Epicollect')).toBeVisible();
  });

  it('keeps the saved matches when she replaces the missing action', async () => {
    rememberMapping([...SAVED, { question: '5_Estacion', meaning: 'StationName' }]);
    const api = registerApi()
      .answer(
        '/field_register/list_changed_questions',
        ok([
          { question: 'Que_hizo', change: 'New' },
          { question: '3_Accion', change: 'Missing' },
        ]),
      )
      .answer('/field_register/get_import_preview', refused(500));
    const { user } = open(api);
    await readFile(user);
    await next(user);
    expect(await screen.findByRole('alert')).toHaveTextContent('Falta una pregunta');
    api.answer('/field_register/get_import_preview', ok(PREVIEW));
    await match(user, 'Que_hizo', 'Acción de la visita');

    await user.click(await importButton());

    await previewDialog();
    expect(inputsOf(api, '/field_register/save_form_mapping')).toMatchObject([
      {
        matches: [
          { question: '2_Fecha', meaning: 'DateAndTime' },
          { question: '4_Camara', meaning: 'Camera' },
          { question: '5_Estacion', meaning: 'StationName' },
          { question: 'Que_hizo', meaning: 'Action' },
        ],
      },
    ]);
  });

  it('asks for a renamed needed question and drops its old title', async () => {
    rememberMapping(SAVED);
    const api = registerApi()
      .answer(
        '/field_register/list_changed_questions',
        ok([{ question: '3_Accion_realizada', change: 'Renamed' }]),
      )
      .answer('/field_register/get_import_preview', ok(EMPTY_PREVIEW));
    const { user } = open(api);
    await readFile(user);
    await next(user);
    expect(await importButton()).toBeDisabled();
    expect(screen.queryByRole('combobox', { name: 'Dato de PACHA: 3_Accion' })).toBeNull();
    api.answer('/field_register/get_import_preview', ok(PREVIEW));

    await match(user, '3_Accion_realizada', 'Acción de la visita');
    await user.click(await importButton());

    await previewDialog();
    expect(inputsOf(api, '/field_register/save_form_mapping')).toMatchObject([
      {
        matches: [
          { question: '2_Fecha' },
          { question: '4_Camara' },
          { question: '3_Accion_realizada', meaning: 'Action' },
        ],
      },
    ]);
  });

  it.each([
    ['changed answers', EMPTY_PREVIEW],
    ['deployments', PREVIEW],
  ])('asks for a renamed date before it shows the %s read without it', async (_, preview) => {
    rememberMapping(SAVED);
    const api = registerApi()
      .answer(
        '/field_register/list_changed_questions',
        ok([{ question: '2_Fecha_real', change: 'Renamed' }]),
      )
      .answer('/field_register/get_import_preview', ok(preview))
      .answer('/field_register/list_visit_answer_changes', ok([CHANGE]));
    const { user } = open(api);
    await readFile(user);

    await next(user);

    expect(await importButton()).toBeDisabled();
    expect(screen.getByRole('combobox', { name: 'Dato de PACHA: 2_Fecha_real' })).toBeVisible();
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('asks for a renamed time, although the date still fills its datum', async () => {
    rememberMapping([...SAVED, { question: '5_Hora', meaning: 'DateAndTime' }]);
    const api = registerApi()
      .answer(
        '/field_register/list_changed_questions',
        ok([{ question: '5_Hora_exacta', change: 'Renamed' }]),
      )
      .answer('/field_register/get_import_preview', ok(PREVIEW));
    const { user } = open(api);
    await readFile(user);
    await next(user);
    expect(await screen.findByRole('alert')).toHaveTextContent('Falta una pregunta');

    await match(user, '5_Hora_exacta', 'Fecha y hora');
    await user.click(await importButton());

    await previewDialog();
    expect(inputsOf(api, '/field_register/save_form_mapping')).toMatchObject([
      {
        matches: [
          { question: '3_Accion' },
          { question: '2_Fecha', meaning: 'DateAndTime' },
          { question: '4_Camara' },
          { question: '5_Hora_exacta', meaning: 'DateAndTime' },
        ],
      },
    ]);
  });

  it('drops the matches of the old form when the project asks another one (V13)', async () => {
    rememberMapping(SAVED);
    const api = registerApi()
      .answer(
        '/field_register/list_changed_questions',
        ok([
          ...QUESTIONS.map(({ title }) => ({ question: title, change: 'New' as const })),
          { question: '3_Accion', change: 'Missing' },
        ]),
      )
      .answer('/field_register/get_import_preview', refused(500));
    const { user } = open(api);
    await readPeriod(user);
    await next(user);
    await screen.findByRole('combobox', { name: 'Dato de PACHA: 1_Accion' });
    await matchNeeded(user);

    await user.click(await importButton());

    await waitFor(() => {
      expect(inputsOf(api, '/field_register/save_form_mapping')).toMatchObject([
        {
          matches: [
            { question: '1_Accion' },
            { question: '2_Fecha_y_hora' },
            { question: '3_Camara' },
          ],
        },
      ]);
    });
  });

  it.each([
    ['a mapped question is missing', [{ question: '3_Accion', change: 'Missing' as const }]],
    ['only new questions differ', [...NEW]],
  ])('refuses to save over a mapping it never saw when %s', async (_, changed) => {
    const api = registerApi().answer('/field_register/list_changed_questions', ok(changed));
    const { user } = open(api);
    await readFile(user);

    await next(user, 'Emparejar con otra pregunta');

    expect(await screen.findByText(/no guarda el emparejamiento anterior/)).toBeVisible();
    expect(await importButton()).toBeDisabled();
  });

  it('matches every question of the connected form again when it keeps no copy', async () => {
    const api = registerApi()
      .answer(
        '/field_register/list_changed_questions',
        ok([{ question: '3_Accion', change: 'Missing' }]),
      )
      .answer('/field_register/get_import_preview', refused(500));
    const { user } = open(api);
    await readPeriod(user);
    await next(user);

    await screen.findByRole('combobox', { name: 'Dato de PACHA: 4_Nombre_de_la_estacion' });
    await matchNeeded(user);

    expect(await importButton()).toBeEnabled();
  });

  it('opens the matching page at once on the first import (V6.1)', async () => {
    const api = registerApi()
      .answer('/field_register/list_deployments', ok([]))
      .answer('/field_register/list_surveys', ok(SURVEYS))
      .answer(
        '/field_register/list_changed_questions',
        ok(QUESTIONS.map(({ title }) => ({ question: title, change: 'New' as const }))),
      )
      .answer('/field_register/get_import_preview', ok(EMPTY_PREVIEW));
    const { user } = open(api);
    await user.click(await screen.findByRole('checkbox', { name: 'Monitoreo 2026' }));

    await readFile(user);

    expect(await importButton()).toBeDisabled();
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(screen.queryByText(/no guarda el emparejamiento anterior/)).toBeNull();
    expect(screen.getByText(/\(CSV\) · zona horaria UTC−5.*campaña Monitoreo 2026/)).toBeVisible();
    await match(user, '1_Accion', 'Tarjeta que sale');
    await match(user, '2_Fecha_y_hora', 'Altitud');
    await match(user, '3_Camara', 'Cámara');
    await match(user, '4_Nombre_de_la_estacion', 'Foto de control');
    for (const badge of ['Espera su tarjeta', 'Solo coordinación', 'Se agrupan', 'Para el reloj']) {
      expect(screen.getByText(badge)).toBeVisible();
    }
  });
});

describe('UC-13 V14: entries changed in Epicollect', WALK, () => {
  const changing = (changes: Schemas['VisitAnswerChange'][] = [CHANGE]): FakeLocalApi =>
    registerApi().answer('/field_register/list_visit_answer_changes', ok(changes));
  const openChanges = async (api: FakeLocalApi): Promise<{ user: User; shown: HTMLElement }> => {
    const { user } = open(api);
    await readFile(user);
    return { user, shown: await dialog('Entradas que cambiaron en Epicollect') };
  };
  const take = async (user: User, shown: HTMLElement, name: string): Promise<void> => {
    await user.click(within(shown).getByRole('radio', { name }));
  };
  const MISSING: Schemas['ImportDoubt'] = {
    ...FAR_DOUBT,
    kind: 'MissingRetrieval',
    built_deployment: ID.deployment,
    reason: 'Falta el retiro de CAM 40.',
  };

  it('shows each answer in the words of the screen and confirms her choice', async () => {
    const api = changing();
    const { user, shown } = await openChanges(api);
    expect(shown).toHaveTextContent('Fecha y hora');
    expect(shown).toHaveTextContent('7 may 2025, 11:53');
    expect(shown).toHaveTextContent('7 may 2025, 09:53');
    await take(user, shown, 'Tomar la de Epicollect');
    await within(shown).findByRole('table', { name: 'Así queda D25-0001 · ST06 si confirmas' });

    await press(user, shown, 'Confirmar');

    expect(await previewDialog()).toBeVisible();
    expect(inputsOf(api, '/field_register/confirm_visit_changes')).toMatchObject([
      {
        visit_changes: {
          answer_choices: [
            { visit: ID.visit, question: 'DateAndTime', chosen_source: 'Epicollect' },
          ],
          visit_deletions: [],
        },
      },
    ]);
  });

  it('words a yes or no, an empty answer and her correction, and waits for each choice', async () => {
    const api = changing(MIXED_CHANGES);
    const { user, shown } = await openChanges(api);
    expect(shown).toHaveTextContent('Encendida');
    expect(shown).toHaveTextContent('PACHA tieneSí');
    expect(shown).toHaveTextContent('Epicollect diceSin respuesta');
    expect(shown).toHaveTextContent('La corrección hecha en PACHACAM 24');
    expect(shown).toHaveTextContent('La corrección hecha en PACHASin respuesta');
    const [both, emptied, ...more] = within(shown).getAllByRole('radio', {
      name: 'Tomar la de Epicollect',
    }) as [HTMLElement, HTMLElement];
    expect(more).toEqual([]);

    await user.click(both);
    expect(inputsOf(api, '/field_register/list_deployment_rebuilds')).toEqual([]);
    await user.click(emptied);
    await user.click(await within(shown).findByRole('button', { name: 'Confirmar' }));

    expect(await previewDialog()).toBeVisible();
    const [sent] = inputsOf(api, '/field_register/confirm_visit_changes');
    expect(sent).toHaveProperty('visit_changes.answer_choices', [
      { visit: ID.visit, question: '3_Camara', chosen_source: 'Epicollect' },
      { visit: ID.visit, question: 'CameraOn', chosen_source: 'Epicollect' },
    ]);
  });

  it('offers no fix for a camera without a deployment to join, and says what to do', async () => {
    const api = changing([CAMERA_CHANGE]).answer(
      '/field_register/list_deployment_rebuilds',
      ok([{ ...REBUILD, doubts: [LONE_VISIT_DOUBT] }]),
    );
    const { user, shown } = await openChanges(api);

    await take(user, shown, 'Tomar la de Epicollect');

    expect(await within(shown).findByRole('button', { name: 'Confirmar' })).toBeDisabled();
    expect(shown).toHaveTextContent(
      'La cámara no tiene un despliegue abierto que empiece antes de la visita.',
    );
    expect(shown).toHaveTextContent('«Conservar la de PACHA», PACHA no vuelve a ofrecer');
    expect(shown).toHaveTextContent('elige «Después», registra ese despliegue e importa otra vez');
    expect(shown).not.toHaveTextContent(LONE_VISIT_DOUBT.proposed_fix);
    expect(shown).not.toHaveTextContent('Espera que nombres la cámara');
    // The two radios are the answer's, and the doubt adds none.
    expect(within(shown).getAllByRole('radio')).toHaveLength(2);
  });

  it.each([
    ['/field_register/list_deployment_rebuilds'],
    ['/field_register/confirm_visit_changes'],
  ] as const)('says why the core may refuse %s, and what to do', async (path) => {
    const api = changing([CAMERA_CHANGE]).answer(path, refused(422, 'InvalidInputError'));
    const { user, shown } = await openChanges(api);
    await take(user, shown, 'Tomar la de Epicollect');
    if (path === '/field_register/confirm_visit_changes') {
      await user.click(await within(shown).findByRole('button', { name: 'Confirmar' }));
    }

    const alert = await within(shown).findByRole('alert');

    expect(alert).toHaveTextContent('Puede que no tenga la cámara que da Epicollect');
    expect(alert).toHaveTextContent('en dos despliegues a la vez');
    expect(alert).toHaveTextContent('«Conservar la de PACHA», PACHA no vuelve a ofrecer');
    expect(alert).toHaveTextContent('elige «Después», registra lo que falta');
  });

  it('takes the camera that Epicollect gives, when she chooses it', async () => {
    const api = changing([CAMERA_CHANGE]);
    const { user, shown } = await openChanges(api);

    await take(user, shown, 'Tomar la de Epicollect');
    await within(shown).findByRole('table', { name: 'Así queda D25-0001 · ST06 si confirmas' });
    await press(user, shown, 'Confirmar');

    expect(await previewDialog()).toBeVisible();
    expect(inputsOf(api, '/field_register/confirm_visit_changes')).toMatchObject([
      {
        visit_changes: {
          answer_choices: [{ visit: ID.visit, question: '3_Camara', chosen_source: 'Epicollect' }],
        },
      },
    ]);
  });

  it('keeps her correction to an answer that Epicollect left as it was', async () => {
    const api = changing([
      CHANGE,
      { ...CAMERA_CHANGE, epicollect_answer: null, coordinator_answer: 'CAM 22' },
    ]);
    const { user, shown } = await openChanges(api);
    expect(shown).toHaveTextContent('Epicollect no la cambió');
    expect(within(shown).getAllByRole('radio')).toHaveLength(2);
    expect(within(shown).getAllByText('Epicollect dice')).toHaveLength(1);

    // The one answer that Epicollect changed is the one choice that the rebuild waits for.
    await take(user, shown, 'Tomar la de Epicollect');
    await within(shown).findByRole('table', { name: 'Así queda D25-0001 · ST06 si confirmas' });
    await press(user, shown, 'Confirmar');

    expect(await previewDialog()).toBeVisible();
    const [sent] = inputsOf(api, '/field_register/confirm_visit_changes');
    expect(sent).toHaveProperty('visit_changes.answer_choices', [
      { visit: ID.visit, question: 'DateAndTime', chosen_source: 'Epicollect' },
    ]);
  });

  it('leaves the changes for later without recording them', async () => {
    const api = changing();
    const { user, shown } = await openChanges(api);

    await press(user, shown, 'Después');

    expect(await previewDialog()).toBeVisible();
    expect(inputsOf(api, '/field_register/confirm_visit_changes')).toEqual([]);
  });

  it('asks about no rebuild until each changed answer has her choice', async () => {
    const api = changing([CHANGE, { ...CHANGE, question: 'Accion' }]);
    const { user, shown } = await openChanges(api);

    // Only the first of the two answers gets her choice.
    for (const first of within(shown)
      .getAllByRole('radio', { name: 'Tomar la de Epicollect' })
      .slice(0, 1)) {
      await user.click(first);
    }

    expect(inputsOf(api, '/field_register/list_deployment_rebuilds')).toEqual([]);
  });

  it('dates a rebuild in the zone of its deployment and marks what stays', async () => {
    rememberOffset(-180);
    const api = changing().answer(
      '/field_register/list_deployment_rebuilds',
      ok([
        { ...REBUILD, after: { ...REBUILD.after, end: '2026-10-19T01:00:00Z' }, doubts: [MISSING] },
      ]),
    );
    const { user, shown } = await openChanges(api);
    await take(user, shown, 'Tomar la de Epicollect');
    const confirm = await within(shown).findByRole('button', { name: 'Confirmar' });
    expect(confirm).toBeDisabled();
    expect(shown).toHaveTextContent('15 may 2026 – 18 oct 2026');
    expect(shown).toHaveTextContent('157, sin cambio');
    expect(shown).not.toHaveTextContent('en curso, sin cambio');

    await user.type(within(shown).getByLabelText('Fecha del retiro'), '2026-07-02');
    await user.click(confirm);

    await waitFor(() => {
      expect(inputsOf(api, '/field_register/confirm_visit_changes')).toMatchObject([
        {
          visit_changes: {
            doubt_resolutions: [
              { doubt: ID.doubt, accepted_fix: true, end_date: '2026-07-02T00:00:00-05:00' },
            ],
          },
        },
      ]);
    });
  });

  it('offers no confirmation of an earlier choice while the new rebuild loads', async () => {
    const api = changing();
    const { user, shown } = await openChanges(api);
    await take(user, shown, 'Tomar la de Epicollect');
    await within(shown).findByRole('button', { name: 'Confirmar' });
    api.answer('/field_register/list_deployment_rebuilds', new Promise(() => undefined) as never);

    await take(user, shown, 'Conservar la de PACHA');

    expect(within(shown).queryByRole('button', { name: 'Confirmar' })).toBeNull();
  });

  it.each([
    ['/field_register/list_deployment_rebuilds'],
    ['/field_register/confirm_visit_changes'],
  ] as const)('says that %s failed and keeps the changes', async (path) => {
    const { user, shown } = await openChanges(changing().answer(path, refused(500)));
    await take(user, shown, 'Tomar la de Epicollect');
    if (path === '/field_register/confirm_visit_changes') {
      await user.click(await within(shown).findByRole('button', { name: 'Confirmar' }));
    }

    expect(await within(shown).findByRole('alert')).toHaveTextContent(FAULT);
    expect(screen.queryByRole('dialog', { name: /2 despliegues/ })).toBeNull();
  });
});

describe('UC-13 V16: entries deleted in Epicollect', WALK, () => {
  const deleted = (): FakeLocalApi =>
    registerApi().answer('/field_register/list_visits_deleted_in_epicollect', ok(SUGGESTIONS));

  it('reads only the deployments that held the camera at the visit’s moment', async () => {
    const held = {
      camera: ID.cam22,
      code: 'D25-0001',
      station: ID.st06,
      place: DETAIL.place,
      start: '2025-02-27T14:00:00Z',
      end: null,
      state: 'Active',
      trap_nights: 10,
    } as const;
    const api = deleted().answer(
      '/field_register/list_deployments',
      ok([
        { ...held, deployment: ID.far, camera: ID.cam31 },
        { ...held, deployment: ID.clean, end: '2025-07-02T15:00:00Z', state: 'Ended' },
        { ...held, deployment: ID.deployment },
      ]),
    );
    open(api);

    await screen.findByRole('row', { name: /09:50/ });

    const read = inputsOf(api, '/field_register/get_deployment') as { deployment: string }[];
    expect(new Set(read.map((input) => input.deployment))).toEqual(new Set([ID.deployment]));
  });

  it('names each visit’s deployment, station and hour, and the hour of the one repeating it', async () => {
    open(deleted());

    const row = await screen.findByRole('row', { name: /09:50/ });

    expect(row).toHaveTextContent('Revisión del 18 oct 2026, 09:50');
    expect(row).toHaveTextContent(
      `D25-0001 · ST06 · Sendero norte · cámara CAM 22 · tarjeta ${ID.card}`,
    );
    expect(row).toHaveTextContent('la del 18 oct 2026, 10:05');
    expect(within(row).getByRole('radio', { name: `Mover ${ID.card} a las 10:05` })).toBeVisible();
    expect(screen.getByRole('row', { name: /10:40/ })).toHaveTextContent(
      'Si la borras, D25-0001 pierde esta visita.',
    );
  });

  it.each([
    [`Mover ${ID.card} a las 10:05`, true, ID.repeating],
    ['No moverla', false, null],
  ])('with «%s» records deletion %s and the card move', async (choice, erased, card) => {
    const api = deleted();
    const { user } = open(api);
    await user.click(await screen.findByRole('radio', { name: choice }));
    await user.click(await button('Aceptar: conservarla'));

    await user.click(await button('Confirmar'));

    await waitFor(() => {
      expect(inputsOf(api, '/field_register/confirm_visit_changes')).toMatchObject([
        {
          visit_changes: {
            visit_deletions: [
              { visit: ID.visit, delete: erased, move_card_to: card },
              { visit: ID.other, delete: false, move_card_to: null },
            ],
          },
        },
      ]);
    });
    await waitFor(() => {
      expect(inputsOf(api, '/field_register/list_visits_deleted_in_epicollect')).toHaveLength(2);
    });
  });

  it('names a visit without its deployment when none holds it', async () => {
    open(deleted().answer('/field_register/get_deployment', ok({ ...DETAIL, visits: [] })));

    const row = await screen.findByRole('row', { name: /09:50/ });

    expect(row).not.toHaveTextContent('D25-0001');
  });

  it('names the dates alone when the core refuses the deletions', async () => {
    const api = deleted().answer(
      '/field_register/list_deployment_rebuilds',
      refused(422, 'InvalidInputError'),
    );
    const { user } = open(api);

    await user.click(await screen.findByRole('radio', { name: /Mover/ }));
    await user.click(await button('Aceptar: conservarla'));

    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('en dos despliegues a la vez. Prueba con otra fecha.');
    expect(alert).not.toHaveTextContent('Epicollect');
  });

  it('changes nothing until every visit has her decision', async () => {
    const api = deleted();
    const { user } = open(api);

    await user.click(await button('Aceptar: borrarla'));

    expect(screen.queryByRole('button', { name: 'Confirmar' })).toBeNull();
    expect(inputsOf(api, '/field_register/list_deployment_rebuilds')).toEqual([]);
  });
});

describe('UC-13 V15: lists for the form', WALK, () => {
  it('shows the three lists, the other spellings and the proposed questions', async () => {
    const { user } = open();

    await user.click(await button('Preparar las listas'));

    const lists = await dialog('Listas para el formulario');
    expect(within(lists).getByLabelText('Cámaras · 2')).toHaveValue('CAM 22\nCAM 31');
    expect(lists).toHaveTextContent('st3r5');
    expect(lists).toHaveTextContent('El reloj estaba mal');
  });
});

describe('UC-13 E15 and QA-5: who reaches the register', WALK, () => {
  it('opens the search from the day of the entry that she was offered, to today', async () => {
    vi.useFakeTimers({ now: new Date('2026-10-21T12:00:00-05:00'), shouldAdvanceTime: true });
    render(
      <LocalApiProvider api={registerApi()}>
        <FieldRegister member={MEMBER} entryDay="2026-10-19" onPage={() => undefined} />
      </LocalApiProvider>,
    );

    const form = await dialog('Importar desde Epicollect');

    expect(within(form).getByLabelText('Desde')).toHaveValue('2026-10-19');
    expect(within(form).getByLabelText('Hasta')).toHaveValue('2026-10-21');
    vi.useRealTimers();
  });

  it.each([
    [DeploymentAccess.Coordinator, 1],
    [DeploymentAccess.Reader, 0],
  ])('shows the tab to a %s', (access, tabs) => {
    render(
      <LocalApiProvider api={registerApi()}>
        <Campaigns member={MEMBER} access={access} today="2026-10-19" />
      </LocalApiProvider>,
    );

    expect(screen.queryAllByRole('tab', { name: 'Registro de campo' })).toHaveLength(tabs);
  });

  it('reads no file without a path and no period that ends before it starts', async () => {
    const { user } = open();
    expect(await button('Leer el archivo')).toBeDisabled();
    await user.click(await button('Buscar entradas nuevas'));
    const form = await dialog('Importar desde Epicollect');
    await user.type(within(form).getByLabelText('Desde'), '2025-12-31');
    await user.type(within(form).getByLabelText('Hasta'), '2025-01-01');

    expect(within(form).getByRole('button', { name: 'Leer las entradas' })).toBeDisabled();
  });
});

describe('UC-13 V6.1 and E8: when the page of the mapping opens by itself', WALK, () => {
  const question = (change: 'New' | 'Renamed') => [{ question: '5_Observaciones', change }];
  const later = [{ question: '4_Nombre_de_la_estacion', meaning: 'StationName' as const }];

  it.each([
    ['a renamed question beside new deployments', 'Renamed', PREVIEW, [], [], /2 despliegues/],
    [
      'a renamed question beside a changed answer',
      'Renamed',
      EMPTY_PREVIEW,
      [CHANGE],
      [],
      'Entradas que cambiaron en Epicollect',
    ],
    ['a new question when nothing is new', 'New', EMPTY_PREVIEW, [], later, /0 despliegues/],
  ] as const)('stays closed for %s', async (_, change, preview, changes, memory, name) => {
    rememberMapping(memory);
    const api = registerApi()
      .answer('/field_register/list_changed_questions', ok(question(change)))
      .answer('/field_register/get_import_preview', ok(preview as never))
      .answer('/field_register/list_visit_answer_changes', ok([...changes]));
    const { user } = open(api);
    await readFile(user);

    await press(user, await dialog('Preguntas del formulario que cambiaron'), 'Seguir');

    expect(await dialog(name)).toBeVisible();
  });

  it('asks about a renamed question first, although nothing else is saved here', async () => {
    const api = registerApi()
      .answer(
        '/field_register/list_changed_questions',
        ok([{ question: '1_Accion_realizada', change: 'Renamed' }]),
      )
      .answer('/field_register/list_deployments', ok([]))
      .answer('/field_register/get_import_preview', ok(EMPTY_PREVIEW));
    const { user } = open(api);

    await readFile(user);

    expect(await dialog('Preguntas del formulario que cambiaron')).toBeVisible();
  });
});

describe('UC-13 V9, E9: a second search', WALK, () => {
  it('reads again after a read that failed', async () => {
    const api = registerApi().answer('/field_register/list_changed_questions', refused(503));
    const { user } = open(api);
    await readPeriod(user);
    await screen.findByText('PACHA no pudo leer el registro');
    api.answer('/field_register/list_changed_questions', ok([]));

    await user.click(await button('Buscar entradas nuevas'));
    await press(user, await dialog('Importar desde Epicollect'), 'Leer las entradas');

    expect(await previewDialog()).toBeVisible();
    expect(screen.queryByText('PACHA no pudo leer el registro')).toBeNull();
    expect(inputsOf(api, '/field_register/list_changed_questions')).toHaveLength(2);
  });

  it('starts from the zone of the last import, and so does the card of the file (V9.1)', async () => {
    const { user } = open(registerApi().answer('/field_register/list_surveys', ok(SURVEYS)));
    await choose(user, 'Zona horaria', 'UTC−3');
    await readFile(user);
    expect(screen.getByRole('button', { name: 'Leer el archivo', hidden: true })).toBeDisabled();
    await press(user, await previewDialog(), 'Después');
    await user.click(await button('Buscar entradas nuevas'));
    const form = await dialog('Importar desde Epicollect');
    expect(within(form).getByRole('combobox', { name: 'Zona horaria' })).toHaveTextContent('UTC−3');
    await choose(user, 'Zona horaria', 'UTC−4');
    await user.click(within(form).getByRole('checkbox', { name: 'Monitoreo 2025' }));
    await user.type(within(form).getByLabelText('Desde'), '2025-01-01');
    await user.type(within(form).getByLabelText('Hasta'), '2025-12-31');

    await press(user, form, 'Leer las entradas');
    await press(user, await previewDialog(), 'Después');

    expect(screen.getByRole('combobox', { name: 'Zona horaria' })).toHaveTextContent('UTC−4');
    await user.click(await button('Buscar entradas nuevas'));
    const again = await dialog('Importar desde Epicollect');
    expect(within(again).getByRole('checkbox', { name: 'Monitoreo 2025' })).toBeChecked();
  });

  it('clears the last notice at the next act on the project', async () => {
    const api = registerApi()
      .answer('/field_register/replace_epicollect_client_app', ok(undefined))
      .answer('/field_register/disconnect_epicollect_project', refused(403));
    const { user } = open(api);
    await user.click(await button('Cambiar el ID y el secreto del cliente'));
    const form = await dialog('Cambiar el cliente del proyecto');
    await user.type(within(form).getByLabelText(/ID del cliente/), 'id-2');
    await user.type(within(form).getByLabelText('Secreto del cliente'), 'nueva');
    await press(user, form, 'Guardar');
    await screen.findByText(/borró el secreto anterior/);
    await user.click(await button('Desconectar'));

    const ask = await dialog(/Desconectar/);
    await press(user, ask, 'Desconectar');

    await screen.findAllByText(/Solo una coordinadora puede/);
    expect(screen.queryByText(/borró el secreto anterior/)).toBeNull();
  });
});

describe('UC-13 V6.1, V8.3: what proves a first import', WALK, () => {
  const FIRST = ['1_Accion', '2_Fecha_y_hora', '3_Camara'];
  const asked = (): Promise<HTMLElement> => dialog('Preguntas del formulario que cambiaron');
  const unsaved = (titles = FIRST): FakeLocalApi =>
    registerApi()
      .answer('/field_register/list_changed_questions', newQuestions(...titles))
      .answer('/field_register/get_import_preview', ok(EMPTY_PREVIEW))
      .answer('/field_register/list_deployments', ok([]));
  const holding = (): FakeLocalApi =>
    unsaved().answer('/field_register/list_deployments', ok([HELD]));

  it.each<[string, () => FakeLocalApi]>([
    ['a matched question leaves a gap in the numbers', () => unsaved(['14_Observaciones'])],
    ['a registered visit was read from an entry', holding],
    [
      'the deployments cannot be read',
      () => unsaved().answer('/field_register/list_deployments', refused(500)),
    ],
    [
      'a deployment cannot be read',
      () => holding().answer('/field_register/get_deployment', refused(500)),
    ],
    [
      'the entries build a deployment',
      () => unsaved().answer('/field_register/get_import_preview', ok(PREVIEW)),
    ],
    [
      'the preview is refused',
      () => unsaved().answer('/field_register/get_import_preview', refused(503)),
    ],
    [
      'a later deployment holds a visit read from an entry',
      () => {
        const two = [HELD, { ...HELD, deployment: ID.other }];
        const typed = { ...DETAIL, visits: [visit({ added_by_hand: true })] };
        return answerWhen(
          unsaved().answer('/field_register/list_deployments', ok(two)),
          '/field_register/get_deployment',
          (input) => input['deployment'] === ID.deployment,
          ok(typed),
        );
      },
    ],
    [
      'this computer keeps a mapping',
      () => {
        rememberMapping([{ question: '4_Estacion', meaning: 'StationName' }]);
        return unsaved();
      },
    ],
  ])('takes a file for a repeated import when %s', async (_, arrange) => {
    const { user } = open(arrange());

    await readFile(user);

    expect(await asked()).toBeVisible();
  });

  it('opens the matching page when the register holds only visits typed by hand', async () => {
    const typed = { ...DETAIL, visits: [visit({ added_by_hand: true })] };
    const { user } = open(holding().answer('/field_register/get_deployment', ok(typed)));

    await readFile(user);

    expect(await button('Importar los despliegues')).toBeVisible();
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(screen.queryByText(/campaña Monitoreo|· campaña/)).toBeNull();
  });

  it('keeps the save closed when she matches three new questions of a file (D-650)', async () => {
    const { user } = open(unsaved(['7_Accion', '8_Fecha_y_hora', '9_Camara']));
    await readFile(user);
    const questions = await asked();
    await user.click(within(questions).getByRole('radio', { name: 'Emparejar con otra pregunta' }));
    await press(user, questions, 'Seguir');

    await match(user, '7_Accion', 'Acción de la visita');
    await match(user, '8_Fecha_y_hora', 'Fecha y hora');
    await match(user, '9_Camara', 'Cámara');

    expect(await button('Importar los despliegues')).toBeDisabled();
    expect(screen.getByText(/no guarda el emparejamiento anterior/)).toBeVisible();
  });

  const all = QUESTIONS.map(({ title }) => title);

  it.each<[string, () => FakeLocalApi]>([
    [
      'one question of the form is new',
      () =>
        registerApi().answer(
          '/field_register/list_changed_questions',
          newQuestions('4_Nombre_de_la_estacion'),
        ),
    ],
    [
      'the form cannot be read',
      () =>
        registerApi()
          .answer('/field_register/list_changed_questions', newQuestions(...all))
          .answer('/field_register/list_form_questions', refused(500)),
    ],
  ])('takes the project for a repeated import when %s', async (_, arrange) => {
    const { user } = open(arrange());

    await readPeriod(user);

    expect(await asked()).toBeVisible();
  });

  it('opens the matching page for a project whose every question is new', async () => {
    const { user } = open(
      registerApi().answer('/field_register/list_changed_questions', newQuestions(...all)),
    );

    await readPeriod(user);

    expect(await screen.findByRole('combobox', { name: 'Dato de PACHA: 1_Accion' })).toBeVisible();
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it.each([
    ['CardPutIn', 'Tarjeta que entra', 'Espera su tarjeta'],
    ['CameraBrought', 'Cámara que entra en un reemplazo', 'Se agrupan'],
    ['GpsReading', 'Lectura del GPS', 'Solo coordinación'],
    ['ClockFoundWrong', 'El reloj estaba mal', 'Para el reloj'],
    ['CameraTimeBeforeCorrection', 'Hora de la cámara antes de corregirla', 'Para el reloj'],
  ])('says beside %s what becomes of its answer', async (_, meaning, badge) => {
    const { user } = open(unsaved());
    await readFile(user);

    await match(user, '1_Accion', meaning);

    expect(screen.getByRole('row', { name: /1_Accion/ })).toHaveTextContent(badge);
  });

  const changedTo = (change: 'Renamed' | 'Missing') =>
    ok<'/field_register/list_changed_questions'>([{ question: '5_Sitio', change }]);
  const WHOLE_COPY = [
    { question: '1_Accion', meaning: 'Action' as const },
    { question: '2_Fecha', meaning: 'DateAndTime' as const },
    { question: '3_Camara', meaning: 'Camera' as const },
    { question: '5_Estacion', meaning: 'StationName' as const },
  ];

  it.each([
    ['says that entries may stay unread when it keeps no copy', [], 'Renamed', 0, true],
    [
      'says nothing more for a renamed question that no deployment needs',
      WHOLE_COPY,
      'Renamed',
      0,
      false,
    ],
    [
      'says nothing more for a missing question, which the core refuses if needed',
      [],
      'Missing',
      0,
      false,
    ],
    ['says nothing of unread entries above the deployments it read', [], 'Renamed', 2, false],
  ] as const)('after a changed question it %s (E8)', async (_, copy, change, read, warned) => {
    rememberMapping(copy);
    const { user } = open(
      unsaved()
        .answer('/field_register/list_changed_questions', changedTo(change))
        .answer('/field_register/get_import_preview', read === 0 ? ok(EMPTY_PREVIEW) : ok(PREVIEW)),
    );
    await readFile(user);

    await press(user, await asked(), 'Seguir');

    const preview = await dialog(new RegExp(`${String(read)} despliegues`));
    const warning = within(preview).queryByText(/Si la pregunta que cambió era/);
    expect(warning !== null).toBe(warned);
  });

  it.each([
    [403, 'Solo una coordinadora puede hacer esto'],
    [503, UNAVAILABLE],
  ])(
    'gives the reason of a preview refused with %i after changed questions',
    async (code, words) => {
      const api = registerApi()
        .answer('/field_register/list_changed_questions', newQuestions('14_Observaciones'))
        .answer('/field_register/get_import_preview', refused(code));
      const { user } = open(api);
      await readFile(user);

      await press(user, await asked(), 'Seguir');

      expect(await screen.findByRole('alert')).toHaveTextContent(words);
      expect(screen.queryByRole('button', { name: 'Importar los despliegues' })).toBeNull();
    },
  );
});

describe('UC-13 E14.1: a missing retrieval, and the fixes that PACHA can take', WALK, () => {
  const RETRIEVAL: Schemas['ImportDoubt'] = {
    ...FAR_DOUBT,
    kind: 'MissingRetrieval',
    built_deployment: ID.deployment,
    reason: 'Falta el retiro de CAM 22.',
  };
  const retrieving = (media: number): FakeLocalApi =>
    registerApi()
      .answer(
        '/field_register/get_import_preview',
        previewOf({ ...CLEAN, end: null, doubts: [RETRIEVAL] }),
      )
      .answer('/field_register/get_deployment', ok({ ...DETAIL, media_count: media }));
  const read = async (api: FakeLocalApi): Promise<{ user: User; preview: HTMLElement }> => {
    const { user } = open(api);
    await choose(user, 'Zona horaria', 'UTC−3');
    await readFile(user);
    return { user, preview: await dialog(/1 despliegue/) };
  };

  it.each([
    [500, 'Si ninguna foto del despliegue tiene hora confirmada'],
    [403, 'Solo una coordinadora puede hacer esto'],
  ])('ends a recorded deployment at its last photo, and words a %i', async (status, words) => {
    const api = retrieving(3).answer('/field_register/confirm_import', refused(status));
    const { user, preview } = await read(api);
    expect(preview).toHaveTextContent('en curso');
    expect(preview).toHaveTextContent('necesita una foto con hora confirmada');
    await user.click(within(preview).getByRole('radio', { name: /última foto/ }));

    await press(user, preview, 'Confirmar 1 despliegue');

    expect((await confirmed(api))?.doubt_resolutions).toMatchObject([
      { doubt: ID.doubt, accepted_fix: true, end_date: null },
    ]);
    expect(await within(preview).findByRole('alert')).toHaveTextContent(words);
  });

  it('ends it on the date she gives, at the import’s offset', async () => {
    const api = retrieving(3);
    const { user, preview } = await read(api);
    await user.click(within(preview).getByRole('radio', { name: 'Dar la fecha del retiro' }));

    await user.type(within(preview).getByLabelText('Fecha del retiro'), '2025-07-02');
    await press(user, preview, 'Confirmar 1 despliegue');

    expect((await confirmed(api))?.doubt_resolutions).toMatchObject([
      { end_date: '2025-07-02T00:00:00-03:00' },
    ]);
  });

  it.each<[string, () => FakeLocalApi]>([
    ['holds no media', () => retrieving(0)],
    ['cannot be read', () => retrieving(3).answer('/field_register/get_deployment', refused(500))],
    ['is not recorded yet', () => retrieving(3).answer('/field_register/list_deployments', ok([]))],
  ])('asks for the date when the deployment %s', async (_, arrange) => {
    const { preview } = await read(arrange());

    expect(within(preview).queryByRole('radio', { name: /última foto/ })).toBeNull();
    expect(within(preview).getByLabelText('Fecha del retiro')).toBeVisible();
  });

  it('offers no refusal of a needed fix, and no choice while a camera is unnamed', async () => {
    const { preview } = await read(
      registerApi().answer(
        '/field_register/get_import_preview',
        previewOf({
          ...FAR,
          doubts: [
            { ...FAR_DOUBT, kind: 'VisitWithoutDeployment' },
            { ...FAR_DOUBT, doubt: ID.other, kind: 'SameCameraAtTwoPlaces' },
          ],
        }),
      ),
    );

    expect(within(preview).getAllByRole('radio')).toHaveLength(1);
    expect(within(preview).getByRole('radio', { name: 'Aceptar el arreglo' })).toBeVisible();
    expect(preview).toHaveTextContent('Espera que nombres la cámara');
  });

  it('says nothing of a listed station under another refused fix', async () => {
    const move = { ...FAR_DOUBT, kind: 'MoveToNewStation' as const };
    const api = registerApi().answer(
      '/field_register/get_import_preview',
      previewOf(CLEAN, { ...FAR, doubts: [move] }),
    );
    const { user } = open(api);
    await readFile(user);
    const preview = await previewDialog();

    await user.click(within(preview).getByRole('radio', { name: 'No aceptar el arreglo' }));

    expect(within(preview).queryByText(/Se une a la estación con ese nombre/)).toBeNull();
  });

  it('says why the core keeps the camera of a recorded deployment', async () => {
    const api = registerApi()
      .answer(
        '/field_register/get_import_preview',
        previewOf({ ...CLEAN, built_deployment: ID.deployment }),
      )
      .answer('/field_register/confirm_import', refused(500));
    const { user, preview } = await read(api);
    await user.click(within(preview).getByText('Ver y corregir cada agrupación'));
    await choose(user, 'CAM 22, CAMCT22', 'CAM 31');

    await press(user, preview, /no tienen dudas/);

    expect(await within(preview).findByRole('alert')).toHaveTextContent(
      'no puede cambiar de cámara',
    );
  });

  it('blames no recorded deployment that she left out for a fault', async () => {
    const api = registerApi()
      .answer(
        '/field_register/get_import_preview',
        previewOf(
          { ...CLEAN, built_deployment: ID.deployment },
          { ...CLEAN, built_deployment: ID.far, station_label: 'Loma Verde' },
        ),
      )
      .answer('/field_register/confirm_import', refused(500));
    const { user } = open(api);
    await readFile(user);
    const preview = await previewDialog();
    await user.click(within(preview).getByRole('checkbox', { name: /Rio Claro/ }));
    await user.click(within(preview).getByText('Ver y corregir cada agrupación'));
    await choose(user, 'CAM 22, CAMCT22', 'CAM 31');

    await press(user, preview, 'Confirmar 1 despliegue');

    expect(await within(preview).findByRole('alert')).toHaveTextContent(FAULT);
  });
});

describe('UC-13 V14, V16: rebuilds and deleted entries at their deployment’s offset', WALK, () => {
  const EAST = { ...DETAIL, utc_offset: '-PT3H' };
  // 23:00 of 14 May at UTC−5, and 01:00 of 15 May at UTC−3.
  const night = { ...REBUILD.before, start: '2026-05-15T04:00:00Z' };
  const rebuild = (deployment: string, doubts: Schemas['ImportDoubt'][] = []) => ({
    deployment,
    before: night,
    after: night,
    doubts,
  });
  const RETRIEVAL: Schemas['ImportDoubt'] = { ...FAR_DOUBT, kind: 'MissingRetrieval' };
  const rebuilding = async (api: FakeLocalApi): Promise<{ user: User; shown: HTMLElement }> => {
    api.answer('/field_register/list_visit_answer_changes', ok([CHANGE]));
    const { user } = open(api);
    await readFile(user);
    const shown = await dialog('Entradas que cambiaron en Epicollect');
    await user.click(within(shown).getByRole('radio', { name: 'Tomar la de Epicollect' }));
    await within(shown).findByRole('button', { name: 'Confirmar' });
    return { user, shown };
  };

  it('writes the days and the date she gives at the deployment’s offset', async () => {
    const api = registerApi()
      .answer('/field_register/get_deployment', ok(EAST))
      .answer(
        '/field_register/list_deployment_rebuilds',
        ok([rebuild(ID.deployment, [RETRIEVAL])]),
      );
    const { user, shown } = await rebuilding(api);
    expect(shown).toHaveTextContent('15 may 2026 – en curso');
    await user.type(within(shown).getByLabelText('Fecha del retiro'), '2026-07-02');

    await press(user, shown, 'Confirmar');

    await waitFor(() => {
      expect(inputsOf(api, '/field_register/confirm_visit_changes')).toMatchObject([
        { visit_changes: { doubt_resolutions: [{ end_date: '2026-07-02T00:00:00-03:00' }] } },
      ]);
    });
  });

  it('writes days and her date at the computer’s offset for an unread deployment', async () => {
    vi.stubEnv('TZ', 'America/Argentina/Buenos_Aires');
    const api = registerApi()
      .answer('/field_register/get_deployment', refused(500))
      .answer(
        '/field_register/list_deployment_rebuilds',
        ok([rebuild(ID.deployment, [RETRIEVAL])]),
      );
    const { user, shown } = await rebuilding(api);
    expect(shown).toHaveTextContent('Así queda el despliegue si confirmas');
    expect(shown).toHaveTextContent('15 may 2026 – en curso');
    await user.type(within(shown).getByLabelText('Fecha del retiro'), '2026-07-02');

    await press(user, shown, 'Confirmar');

    await waitFor(() => {
      expect(inputsOf(api, '/field_register/confirm_visit_changes')).toMatchObject([
        { visit_changes: { doubt_resolutions: [{ end_date: '2026-07-02T00:00:00-03:00' }] } },
      ]);
    });
  });

  it('confirms the changes that rebuild no deployment', async () => {
    const api = registerApi().answer('/field_register/list_deployment_rebuilds', ok([]));
    const { user, shown } = await rebuilding(api);

    await press(user, shown, 'Confirmar');

    expect(await previewDialog()).toBeVisible();
    expect(inputsOf(api, '/field_register/confirm_visit_changes')).toHaveLength(1);
  });

  it('holds one «Confirmar» for every card until each doubt has its answer', async () => {
    const api = registerApi().answer(
      '/field_register/list_deployment_rebuilds',
      ok([rebuild(ID.clean), rebuild(ID.deployment, [RETRIEVAL])]),
    );

    const { shown } = await rebuilding(api);

    expect(within(shown).getAllByRole('table')).toHaveLength(2);
    expect(within(shown).getAllByRole('button', { name: 'Confirmar' })).toHaveLength(1);
    expect(within(shown).getByRole('button', { name: 'Confirmar' })).toBeDisabled();
  });

  const [repeated, kept] = SUGGESTIONS as [
    Schemas['DeletedEntrySuggestion'],
    Schemas['DeletedEntrySuggestion'],
  ];
  const deleted = (first = repeated): FakeLocalApi =>
    registerApi()
      .answer('/field_register/list_visits_deleted_in_epicollect', ok([first, kept]))
      .answer('/field_register/get_deployment', ok(EAST));

  it('shows the hour of a deleted visit at its deployment’s offset, with its cards', async () => {
    const visited = { ...repeated.visit, cards_in: [ID.far] };
    open(deleted({ ...repeated, visit: visited }));

    const row = await screen.findByRole('row', { name: /11:50/ });

    expect(row).toHaveTextContent(`tarjeta ${ID.card}, ${ID.far}`);
  });

  it('moves no card without one, and empties her choices after the act', async () => {
    const api = deleted({ ...repeated, card_to_move: null });
    const { user } = open(api);
    await user.click(await button('Aceptar: borrarla'));
    await user.click(await button('Aceptar: conservarla'));

    await user.click(await button('Confirmar'));

    await waitFor(() => {
      expect(inputsOf(api, '/field_register/list_visits_deleted_in_epicollect')).toHaveLength(2);
    });
    expect(inputsOf(api, '/field_register/confirm_visit_changes')).toMatchObject([
      { visit_changes: { visit_deletions: [{ delete: true, move_card_to: null }, {}] } },
    ]);
    expect(await button('Aceptar: borrarla')).toHaveAttribute('aria-pressed', 'false');
  });
});
