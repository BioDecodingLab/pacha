/**
 * Component tests of the deployments screen against a fake core, one group for each flow of
 * UC-13 that the screen covers: main-list, main-retrieve, main-create, V1, V3, V4, E1, E2, E4 and
 * E5.
 */

import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from 'vitest';
import type { components } from '../../../shared/api/schema.ts';

import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import { CallOutcome, type OperationPath } from '../../api/local-api.ts';
import { CONNECTED } from '../field-register/fixtures.ts';
import { Campaigns, CampaignTab } from './CampaignsScreen.tsx';
import { Deployments, type DeploymentsProps } from './Deployments.tsx';
import {
  DeploymentAccess,
  type DeploymentDetail,
  type DeploymentSummary,
  emptyForm,
  type FormValues,
  NEW_STATION,
} from './deployment-view.ts';
import {
  CAMERA,
  conflict,
  DEPLOYMENT,
  type DeploymentsCore,
  deploymentsApi,
  done,
  MEMBER,
  STATION,
  SURVEY,
  TODAY,
} from './fixtures.ts';
import { FAILURE_TEXTS } from './texts.ts';

// Radix's select asks the browser for pointer capture and scrolls its options into view; jsdom
// lacks them, so the stand-ins exist only while these tests run.
const POINTER = ['hasPointerCapture', 'releasePointerCapture', 'scrollIntoView'] as const;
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
afterEach(() => {
  window.location.hash = '';
});

type Schemas = components['schemas'];

function arrange(
  api: DeploymentsCore = deploymentsApi(),
  props: Partial<DeploymentsProps> = {},
): DeploymentsCore {
  render(
    <LocalApiProvider api={api}>
      <Deployments member={MEMBER} access={DeploymentAccess.Coordinator} {...props} />
    </LocalApiProvider>,
  );
  return api;
}

function inputsOf(api: DeploymentsCore, path: OperationPath): unknown[] {
  return api.calls.filter((call) => call.path === path).map((call) => call.input);
}

// A deployment's page as the fake core gives it to a coordinator, for a test that changes one part.
async function detailOfDeployment(deployment: string): Promise<DeploymentDetail> {
  const result = await deploymentsApi().call('/field_register/get_deployment', {
    deployment,
    member: MEMBER,
  });
  if (result.outcome !== CallOutcome.Done) {
    throw new Error('The fixture must answer the deployment.');
  }
  return result.answer;
}

// The deployments as the fake core lists them for a coordinator, for a test that changes one.
async function listOfDeployments(): Promise<readonly DeploymentSummary[]> {
  const result = await deploymentsApi().call('/field_register/list_deployments', {
    member: MEMBER,
    filter: { survey: null, camera: null, state: null, period: null, purposes: [] },
  });
  if (result.outcome !== CallOutcome.Done) {
    throw new Error('The fixture must answer the list.');
  }
  return result.answer;
}

async function choose(select: string | RegExp, option: string | RegExp): Promise<void> {
  await userEvent.click(await screen.findByRole('combobox', { name: select }));
  await userEvent.click(await screen.findByRole('option', { name: option }));
}

function typeIn(label: string, value: string): void {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

async function openForm(api: DeploymentsCore = deploymentsApi()): Promise<DeploymentsCore> {
  arrange(api);
  await userEvent.click(await screen.findByRole('button', { name: 'Nuevo despliegue' }));
  await screen.findByRole('heading', { name: 'Nuevo despliegue' });
  return api;
}

// The fields that every deployment needs, for a camera and a station of the list. The start
// defaults to the day of UC-13's scenarios, inside Monitoreo 2026.
async function fillListed(
  camera: RegExp,
  station: RegExp,
  start = '2026-10-19T09:30',
): Promise<void> {
  await choose('Cámara', camera);
  await choose('Estación', station);
  typeIn('Inicio', start);
  await userEvent.click(screen.getByRole('checkbox', { name: /Monitoreo 2026/ }));
  typeIn('Retardo entre disparos (s)', '30');
  typeIn('Captura', '3 fotos y video de 15 s');
}

async function fillNewStation(
  latitude: string,
  longitude: string,
  camera = /RIV 205/,
): Promise<void> {
  await choose('Cámara', camera);
  await choose('Estación', 'Estación nueva…');
  typeIn('Código de la estación', 'ST22');
  typeIn('Nombre del lugar', 'Mirador del cóndor');
  typeIn('Latitud', latitude);
  typeIn('Longitud', longitude);
  typeIn('Inicio', '2026-10-19T09:30');
  await userEvent.click(screen.getByRole('checkbox', { name: /Monitoreo 2026/ }));
  typeIn('Retardo entre disparos (s)', '30');
  typeIn('Captura', '3 fotos y video de 15 s');
}

const save = async (): Promise<void> => {
  await userEvent.click(screen.getByRole('button', { name: 'Guardar el despliegue' }));
};

// The walks of this file fill the form of a new deployment and answer its warnings. The longest take
// 0.8 s alone, and the node's parallel checks cut one at vitest's default of 5 s. Rule 10 of
// docs/testing.md therefore gives each test up to 20 s, so the file's next walk has the limit too.
// The waits keep testing-library's 1 s, and a walk that hangs still fails (D-1119).
const WALK = { timeout: 20_000 };

describe('UC-13 main-list: the list of deployments', WALK, () => {
  it('shows a coordinator each deployment at its exact position, with the figures above', async () => {
    const api = arrange();

    const table = await screen.findByRole('table', { name: 'Despliegues' });
    expect(within(table).getAllByRole('row')).toHaveLength(6);
    expect(
      within(table).getAllByText('ST03 · Mirador alto', { exact: false }).length,
    ).toBeGreaterThan(0);
    expect(within(table).getAllByText('−0,4501 · −78,5502').length).toBeGreaterThan(0);
    expect(screen.getByRole('region', { name: 'Activos' })).toHaveTextContent('2');
    expect(screen.getByRole('region', { name: 'Noches-cámara' })).toHaveTextContent('697');
    expect(screen.getByRole('region', { name: 'Estaciones' })).toHaveTextContent('4');
    expect(screen.getByRole('button', { name: 'Nuevo despliegue' })).toBeVisible();
    expect(inputsOf(api, '/field_register/list_cameras')).toEqual([
      { member: MEMBER, owner: null, state: null },
    ]);
  });

  it('marks the deployment whose page shows, and writes an open period and unknown nights', async () => {
    const [first, open] = await listOfDeployments();
    if (first === undefined || open === undefined) {
      throw new Error('The fixture lists two deployments.');
    }
    const api = deploymentsApi().answer(
      '/field_register/list_deployments',
      done([first, { ...open, trap_nights: null }]),
    );
    arrange(api);

    const table = await screen.findByRole('table', { name: 'Despliegues' });
    const shown = within(table).getByRole('button', { name: /ST03 CAM 207 2026-02-02/ });
    const other = within(table).getByRole('button', { name: /ST03 CAM 201 2026-05-15/ });
    expect(shown).toHaveAttribute('aria-pressed', 'true');
    expect(other).toHaveAttribute('aria-pressed', 'false');
    const row = within(table).getByRole('row', { name: /ST03 CAM 201 2026-05-15/ });
    expect(row).toHaveTextContent('15 may 2026 – en curso');
    expect(row).toHaveTextContent('—');
    const ended = within(table).getByRole('row', { name: /ST03 CAM 207 2026-02-02/ });
    expect(ended).toHaveTextContent('2 feb 2026 – 30 abr 2026');
    expect(ended).toHaveTextContent('RIV 207');
  });

  it('offers the cameras that are not deleted in the filter «Cámara»', async () => {
    arrange();
    await screen.findByRole('table', { name: 'Despliegues' });

    await userEvent.click(screen.getByRole('combobox', { name: /^Cámara/ }));

    expect(await screen.findByRole('option', { name: 'RIV 201' })).toBeVisible();
    expect(screen.queryByRole('option', { name: 'RIV 299' })).toBeNull();
  });

  it('shows an expert the code and the generalised position, with no exact value and no act', async () => {
    arrange(deploymentsApi(true), { access: DeploymentAccess.Reader });

    const table = await screen.findByRole('table', { name: 'Despliegues' });
    expect(within(table).getAllByText('≈ −0,45 · −78,55').length).toBeGreaterThan(0);
    expect(screen.queryByText(/−0,4501/)).toBeNull();
    expect(screen.queryByText(/Mirador alto/)).toBeNull();
    expect(screen.queryByText(/Nora Salcedo/)).toBeNull();
    expect(screen.queryByRole('button', { name: 'Nuevo despliegue' })).toBeNull();
    expect(within(table).getByRole('columnheader', { name: 'Lugar generalizado' })).toBeVisible();
  });

  it('asks the core for the deployments that match the filter the person sets', async () => {
    const api = arrange();
    await screen.findByRole('table', { name: 'Despliegues' });

    await choose(/^Estado/, 'Ingestado');

    await waitFor(() => {
      expect(inputsOf(api, '/field_register/list_deployments').at(-1)).toMatchObject({
        filter: { state: 'Ingested', survey: null, camera: null, period: null },
      });
    });
    const table = screen.getByRole('table', { name: 'Despliegues' });
    await waitFor(() => {
      expect(within(table).getAllByRole('row')).toHaveLength(2);
    });
  });

  it('keeps the newest reading when an older reading of the list ends last', async () => {
    const api = arrange();
    await screen.findByRole('table', { name: 'Despliegues' });
    const releaseOlder = api.hold('/field_register/list_deployments');
    await choose('Estado', 'Activo');
    await waitFor(() => {
      expect(inputsOf(api, '/field_register/list_deployments')).toHaveLength(2);
    });
    const releaseNewer = api.hold('/field_register/list_deployments');
    await choose('Estado', 'Archivado');
    await waitFor(() => {
      expect(inputsOf(api, '/field_register/list_deployments')).toHaveLength(3);
    });
    releaseNewer();
    await screen.findByText('Mostrando 1 de 1');

    // The older reading names the two Active deployments and ends after the newer one.
    await act(async () => {
      releaseOlder();
      await Promise.resolve();
    });

    expect(screen.getByText('Mostrando 1 de 1')).toBeVisible();
  });

  it('sends a period only once both dates are typed', async () => {
    const api = arrange();
    await screen.findByRole('table', { name: 'Despliegues' });
    await choose(/^Periodo/, 'Entre dos fechas');

    typeIn('Desde', '2026-05-01');
    typeIn('Hasta', '2026-06-30');

    await waitFor(() => {
      expect(inputsOf(api, '/field_register/list_deployments').at(-1)).toMatchObject({
        filter: { period: { start: '2026-05-01', end: '2026-06-30' } },
      });
    });
  });

  it('says that no deployment matches a filter, and that none exists yet when the list is empty', async () => {
    const empty = deploymentsApi().answer('/field_register/list_deployments', done([]));
    arrange(empty);
    expect(await screen.findByText('Aún no hay despliegues.')).toBeVisible();
    expect(screen.queryByText('Ningún despliegue cumple estos filtros.')).toBeNull();
  });

  it('says that no deployment matches once a filter narrows the list to nothing', async () => {
    const api = deploymentsApi();
    arrange(api, { filters: { ...emptyFilters(), camera: CAMERA.r218 } });

    expect(
      await screen.findByRole('heading', { name: 'Ningún despliegue cumple estos filtros.' }),
    ).toBeVisible();
  });
});

function emptyFilters(): NonNullable<DeploymentsProps['filters']> {
  return { survey: 'any', camera: 'any', state: 'any', periodKind: 'any', from: '', to: '' };
}

describe('UC-13 main-list: what each role reads', WALK, () => {
  it('keeps the place of a station and its habitat from an expert even when an answer carries them', async () => {
    const reader = deploymentsApi(true);
    const exact = deploymentsApi();
    const list = await exact.call('/field_register/list_deployments', {
      member: MEMBER,
      filter: { survey: null, camera: null, state: null, period: null, purposes: [] },
    });
    const detail = await exact.call('/field_register/get_deployment', {
      deployment: DEPLOYMENT.d0302,
      member: MEMBER,
    });
    if (list.outcome !== 'done' || detail.outcome !== 'done') {
      throw new Error('The fixture must answer.');
    }
    reader
      .answer('/field_register/list_deployments', done(list.answer))
      .answer('/field_register/get_deployment', done(detail.answer));

    arrange(reader, { access: DeploymentAccess.Reader, selected: DEPLOYMENT.d0302 });

    // Both answers carry the exact position (−0,4501 · −78,5502) and the height of 3 412 m, so
    // the screen alone keeps them from the expert, who reads the generalised position (QA-0).
    const page = await screen.findByRole('region', { name: 'ST03' });
    const table = screen.getByRole('table', { name: 'Despliegues' });
    expect(within(page).getByText(/≈ −0,45 · −78,55/)).toBeVisible();
    expect(within(table).getAllByText('≈ −0,45 · −78,55').length).toBeGreaterThan(0);
    expect(screen.queryByText(/−0,4501/)).toBeNull();
    expect(screen.queryByText(/−78,5502/)).toBeNull();
    expect(screen.queryByText(/3 412/)).toBeNull();
    expect(within(page).queryByText('Bosque montano, borde de sendero')).toBeNull();
    expect(screen.queryByText(/Mirador alto/)).toBeNull();
    expect(within(page).queryByText('Nora Salcedo, Mateo Ibarra')).not.toBeNull();
  });

  it('offers an expert no form, whatever the story asks', async () => {
    arrange(deploymentsApi(true), { access: DeploymentAccess.Reader, form: {} });

    expect(await screen.findByRole('table', { name: 'Despliegues' })).toBeVisible();
    expect(screen.queryByRole('heading', { name: 'Nuevo despliegue' })).toBeNull();
  });
});

describe('UC-13 main-retrieve: the page of one deployment', WALK, () => {
  it('shows a coordinator the first deployment with its place, surveys, group and history', async () => {
    const api = arrange();

    const page = await screen.findByRole('region', { name: /ST03 · Mirador alto/ });
    expect(inputsOf(api, '/field_register/get_deployment')).toEqual([
      { deployment: DEPLOYMENT.d0301, member: MEMBER },
    ]);
    expect(within(page).getByText('Archivado')).toBeVisible();
    expect(within(page).getByText('RIV 207 · Reconyx HyperFire 2 (Registrada)')).toBeVisible();
    expect(within(page).getByText('−0,4501 · −78,5502 · 3 412 m')).toBeVisible();
    expect(within(page).getByText('solo coordinación')).toBeVisible();
    expect(within(page).getAllByText('2 feb 2026, 10:00').length).toBeGreaterThan(0);
    expect(within(page).getByText('Monitoreo 2026 · 87 noches')).toBeVisible();
    expect(within(page).getByText('Nora Salcedo, Mateo Ibarra')).toBeVisible();
    expect(within(page).getByText('UTC\u22125')).toBeVisible();
    expect(within(page).queryByText(/Solo una persona de coordinación registra/)).toBeNull();
    expect(within(page).queryByText('Sin esfuerzo')).toBeNull();
    const history = Array.from(
      page.querySelectorAll('.deployments__history > li'),
      (item) => item.textContent,
    );
    expect(history).toEqual([
      'Instalación de la cámara RIV 2072 feb 2026, 10:00',
      'Revisión: tarjeta ST03_R1 · cámara RIV 20717 mar 2026, 10:00' +
        'Encendida: sí · Reloj equivocado: noObservacionesHuellas frente a la cámara',
      'Retiro: tarjeta ST03_R2 · cámara RIV 20730 abr 2026, 10:00',
      'Fin30 abr 2026, 10:00',
    ]);
    expect(within(page).getByText('ST03_R1').tagName).toBe('STRONG');
    expect(page.querySelector('.deployments__figure-note')).toHaveTextContent(
      '87 noches, del inicio al fin',
    );
  });

  it('names the camera that each visit concerns, and leaves out one that the list lacks', async () => {
    const detail = await detailOfDeployment(DEPLOYMENT.d0301);
    const [placement, revision, retrieval] = detail.visits;
    if (placement === undefined || revision === undefined || retrieval === undefined) {
      throw new Error('The fixture holds three visits.');
    }
    const unknown = '11111111-2222-4333-8444-000000000777';
    const api = deploymentsApi().answer(
      '/field_register/get_deployment',
      done({
        ...detail,
        visits: [
          { ...placement, cards_in: ['ST03_R0'] },
          { ...revision, action: 'swap', camera: CAMERA.r201, cards_in: ['ST03_R5'] },
          { ...retrieval, camera: unknown },
        ],
      }),
    );
    arrange(api);

    const page = await screen.findByRole('region', { name: /ST03 · Mirador alto/ });
    const history = Array.from(
      page.querySelectorAll('.deployments__visit-text'),
      (item) => item.textContent,
    );
    expect(history).toEqual([
      'Instalación: tarjeta ST03_R0 · cámara RIV 207',
      'Cambio de cámara: tarjeta ST03_R1, tarjeta ST03_R5 · cámara RIV 201',
      'Retiro: tarjeta ST03_R2',
      'Fin',
    ]);
  });

  it('writes an installation of a camera that the list lacks without the camera', async () => {
    const detail = await detailOfDeployment(DEPLOYMENT.d0301);
    const [placement, ...later] = detail.visits;
    if (placement === undefined) {
      throw new Error('The fixture holds a placement.');
    }
    const unknown = '11111111-2222-4333-8444-000000000777';
    const api = deploymentsApi().answer(
      '/field_register/get_deployment',
      done({ ...detail, visits: [{ ...placement, camera: unknown }, ...later] }),
    );
    arrange(api);

    const page = await screen.findByRole('region', { name: /ST03 · Mirador alto/ });

    const [first] = Array.from(
      page.querySelectorAll('.deployments__visit-text'),
      (item) => item.textContent,
    );
    expect(first).toBe('Instalación');
  });

  it('draws no end line in the history of a deployment that is still open', async () => {
    arrange(deploymentsApi(), { selected: DEPLOYMENT.d0302 });

    const page = await screen.findByRole('region', { name: /ST03 · Mirador alto/ });

    const history = Array.from(
      page.querySelectorAll('.deployments__visit-text'),
      (item) => item.textContent,
    );
    expect(history).toEqual([
      'Instalación de la cámara RIV 201',
      'Revisión: tarjeta ST03_R1 · cámara RIV 201',
    ]);
    expect(within(page).getByText('Sin esfuerzo')).toBeVisible();
  });

  it('asks for no period check of a deployment that belongs to no survey', async () => {
    const detail = await detailOfDeployment(DEPLOYMENT.d0301);
    const api = deploymentsApi().answer(
      '/field_register/get_deployment',
      done({ ...detail, survey_efforts: [] }),
    );
    arrange(api);

    const page = await screen.findByRole('region', { name: /ST03 · Mirador alto/ });

    expect(within(page).getByText('Ninguna')).toBeVisible();
    expect(inputsOf(api, '/field_register/get_survey_period_check')).toEqual([]);
  });

  it('marks a visit that a person typed by hand and one that left Epicollect', async () => {
    const detail = await detailOfDeployment(DEPLOYMENT.d0301);
    const [placement, revision, retrieval] = detail.visits;
    if (placement === undefined || revision === undefined || retrieval === undefined) {
      throw new Error('The fixture holds three visits.');
    }
    const api = deploymentsApi().answer(
      '/field_register/get_deployment',
      done({
        ...detail,
        visits: [
          { ...placement, added_by_hand: true },
          { ...revision, no_longer_in_epicollect: true },
          retrieval,
        ],
      }),
    );
    arrange(api);

    const page = await screen.findByRole('region', { name: /ST03 · Mirador alto/ });
    const history = Array.from(
      page.querySelectorAll('.deployments__visit-text'),
      (item) => item.textContent,
    );
    expect(history).toEqual([
      'Instalación de la cámara RIV 207 (anotada a mano)',
      'Revisión: tarjeta ST03_R1 · cámara RIV 207 (ya no está en Epicollect)',
      'Retiro: tarjeta ST03_R2 · cámara RIV 207',
      'Fin',
    ]);
  });

  it('writes a revision that took and left no card as a revision, not as an installation', async () => {
    const detail = await detailOfDeployment(DEPLOYMENT.d0301);
    const [placement, revision] = detail.visits;
    if (placement === undefined || revision === undefined) {
      throw new Error('The fixture holds a placement and a revision.');
    }
    arrange(
      deploymentsApi().answer(
        '/field_register/get_deployment',
        done({ ...detail, visits: [placement, { ...revision, cards_out: [], cards_in: [] }] }),
      ),
    );

    const page = await screen.findByRole('region', { name: /ST03 · Mirador alto/ });

    const [, second] = Array.from(
      page.querySelectorAll('.deployments__visit-text'),
      (item) => item.textContent,
    );
    expect(second).toBe('Revisión · cámara RIV 207');
  });

  it('shows a coordinator the answers that the team typed, under the visit that holds them', async () => {
    const detail = await detailOfDeployment(DEPLOYMENT.d0301);
    const [placement, revision] = detail.visits;
    if (placement === undefined || revision === undefined) {
      throw new Error('The fixture holds a placement and a revision.');
    }
    const answers = [
      { question: 'Observaciones', answer: 'Lluvia', kept_as_written: true },
      { question: 'Observaciones', answer: 'Viento', kept_as_written: true },
    ];
    arrange(
      deploymentsApi().answer(
        '/field_register/get_deployment',
        done({
          ...detail,
          visits: [
            { ...placement, answers: [] },
            { ...revision, answers },
          ],
        }),
      ),
    );

    const page = await screen.findByRole('region', { name: /ST03 · Mirador alto/ });

    const [first, second] = Array.from(page.querySelectorAll('.deployments__history > li'));
    expect(first?.querySelector('dl')).toBeNull();
    expect(Array.from(second?.querySelectorAll('dt') ?? [], (item) => item.textContent)).toEqual([
      'Observaciones',
      'Observaciones',
    ]);
    expect(Array.from(second?.querySelectorAll('dd') ?? [], (item) => item.textContent)).toEqual([
      'Lluvia',
      'Viento',
    ]);
  });

  it('shows an expert the standard answers of a visit, and none kept as written', async () => {
    const detail = await detailOfDeployment(DEPLOYMENT.d0301);
    const [placement, revision] = detail.visits;
    if (placement === undefined || revision === undefined) {
      throw new Error('The fixture holds a placement and a revision.');
    }
    const typed = { question: 'Observaciones', answer: 'Lluvia', kept_as_written: true };
    const unanswered = {
      camera_on: null,
      clock_found_wrong: null,
      camera_time_before_correction: null,
      camera_brought: null,
    };
    const api = deploymentsApi(true).answer(
      '/field_register/get_deployment',
      done({
        ...detail,
        visits: [
          { ...placement, ...unanswered },
          {
            ...revision,
            camera_on: false,
            clock_found_wrong: true,
            camera_time_before_correction: '2026-03-17T14:13:00Z',
            camera_brought: CAMERA.r201,
            answers: [typed],
          },
        ],
      }),
    );
    arrange(api, { access: DeploymentAccess.Reader });

    const page = await screen.findByRole('region', { name: 'ST03' });

    expect(
      Array.from(page.querySelectorAll('.deployments__visit-fields'), (item) => item.textContent),
    ).toEqual([
      'Encendida: no · Reloj equivocado: sí · Antes de corregirlo marcaba 17 mar 2026, 09:13 · ' +
        'Cámara que trae: RIV 201',
    ]);
    expect(within(page).queryByText('Lluvia')).toBeNull();
  });

  it.each([
    { nights: 1250, value: /^1\s250$/, note: /^1\s250 noches, del inicio a hoy$/ },
    { nights: 1, value: /^1$/, note: /^1 noche, del inicio a hoy$/ },
  ])('counts $nights under the figure, as every other count', async ({ nights, value, note }) => {
    const detail = await detailOfDeployment(DEPLOYMENT.d0302);
    arrange(
      deploymentsApi().answer(
        '/field_register/get_deployment',
        done({ ...detail, trap_nights: nights }),
      ),
      {
        selected: DEPLOYMENT.d0302,
      },
    );

    const page = await screen.findByRole('region', { name: /ST03 · Mirador alto/ });

    expect(page.querySelector('.deployments__figure-value')).toHaveTextContent(value);
    expect(page.querySelector('.deployments__figure-note')).toHaveTextContent(note);
  });

  it('opens the page of the deployment that the person picks', async () => {
    const api = arrange();
    await screen.findByRole('region', { name: /ST03 · Mirador alto/ });

    await userEvent.click(screen.getByRole('button', { name: /ST04 · Quebrada seca/ }));

    expect(await screen.findByRole('region', { name: /ST04 · Quebrada seca/ })).toBeVisible();
    expect(inputsOf(api, '/field_register/get_deployment').at(-1)).toEqual({
      deployment: DEPLOYMENT.d0401,
      member: MEMBER,
    });
  });

  it('shows the settings, the geometry, the group and the periods left out of the effort', async () => {
    arrange(deploymentsApi(), { selected: DEPLOYMENT.d0302 });

    const page = await screen.findByRole('region', { name: /ST03 · Mirador alto/ });
    expect(within(page).getByText('Retardo 30 s · 3 fotos y video de 15 s')).toBeVisible();
    expect(
      within(page).getByText('altura 0,45 m · inclinación 10° · rumbo 270° · distancia 3 m'),
    ).toBeVisible();
    expect(
      within(page).getByText(
        'ST03 CAM 207 2026-02-02 + ST03 CAM 201 2026-05-15 · 244 noches-cámara juntas; la pausa de 15 días no cuenta',
      ),
    ).toBeVisible();
    expect(
      within(page).getByText('Periodo sin trabajar · 1 jun 2026 – 14 jun 2026 · batería agotada'),
    ).toBeVisible();
    expect(within(page).getByText('en curso')).toBeVisible();
    expect(within(page).getByText('664 medios · 212 secuencias')).toBeVisible();
    // The three chips read three different counts, so each one shows that of its own state.
    expect(within(page).getByText('61 completas')).toBeVisible();
    expect(within(page).getByText('21 abiertas')).toBeVisible();
    expect(within(page).getByText('130 sin anotar')).toBeVisible();
  });

  it('says how many nights count in no survey, as the core derives them (UC-13 E5, D-609)', async () => {
    const api = deploymentsApi().answer(
      '/field_register/get_survey_period_check',
      done({ nights_outside_all_surveys: 80, survey_periods: [] }),
    );
    arrange(api, { selected: DEPLOYMENT.d2001 });

    expect(
      await screen.findByText('80 noches quedan fuera de toda campaña y no cuentan en ninguna'),
    ).toBeVisible();
    expect(inputsOf(api, '/field_register/get_survey_period_check')).toEqual([
      {
        coordinator: MEMBER,
        start: '2025-10-20T15:00:00Z',
        end: '2026-01-20T15:00:00Z',
        surveys: [SURVEY.m25],
      },
    ]);
  });

  it('says nothing of nights outside the surveys when every night counts in one', async () => {
    const api = deploymentsApi().answer(
      '/field_register/get_survey_period_check',
      done({ nights_outside_all_surveys: 0, survey_periods: [] }),
    );
    const release = api.hold('/field_register/get_survey_period_check');
    arrange(api, { selected: DEPLOYMENT.d0301 });
    await screen.findByRole('region', { name: /ST03/ });
    await waitFor(() => {
      expect(inputsOf(api, '/field_register/get_survey_period_check')).toHaveLength(1);
    });

    // The act lets the held answer arrive and render before the check below reads the page.
    await act(async () => {
      release();
      await Promise.resolve();
    });

    expect(screen.queryByText(/fuera de toda campaña/)).toBeNull();
  });

  it('shows an expert the band of the height and the note that she reads only', async () => {
    const api = arrange(deploymentsApi(true), {
      access: DeploymentAccess.Reader,
      selected: DEPLOYMENT.d0302,
    });

    const page = await screen.findByRole('region', { name: 'ST03' });
    expect(within(page).getByText('≈ −0,45 · −78,55 · altura entre 3 000 y 3 500 m')).toBeVisible();
    expect(within(page).getByText(/Solo una persona de coordinación registra/)).toBeVisible();
    expect(within(page).queryByText('solo coordinación')).toBeNull();
    expect(inputsOf(api, '/field_register/get_survey_period_check')).toEqual([]);
  });

  it('words a deployment that the core no longer knows', async () => {
    const api = deploymentsApi().answer('/field_register/get_deployment', {
      outcome: 'refused',
      refusal: { status: 404, body: { exception: 'UnknownIdentifier' } },
    });
    arrange(api);

    expect(await screen.findByText(FAILURE_TEXTS.unknown)).toBeVisible();
  });
});

describe('UC-13: what the screen shows before it can list', WALK, () => {
  it('asks a person without an account to enter', () => {
    arrange(deploymentsApi(), { member: undefined });
    expect(screen.getByText('Entra con tu cuenta para ver los despliegues.')).toBeVisible();
  });

  it('tells an annotator that her role lists no deployments, and asks the core nothing', () => {
    const api = arrange(deploymentsApi(), { access: undefined });
    expect(screen.getByText(/Tu rol no ve los despliegues/)).toBeVisible();
    expect(api.calls).toEqual([]);
  });

  it('words a core that does not answer and reads again when the person asks', async () => {
    const api = deploymentsApi().answer('/field_register/list_deployments', {
      outcome: 'core-unavailable',
    });
    arrange(api);
    expect(await screen.findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.noCore);

    await userEvent.click(screen.getByRole('button', { name: 'Volver a intentarlo' }));

    await waitFor(() => {
      expect(inputsOf(api, '/field_register/list_deployments')).toHaveLength(2);
    });
  });
});

describe('UC-13 V3: she cancels before saving', WALK, () => {
  it('discards what she typed and sends no act', async () => {
    const api = await openForm();
    typeIn('Captura', '3 fotos');

    await userEvent.click(screen.getByRole('button', { name: 'Cancelar' }));

    expect(await screen.findByRole('table', { name: 'Despliegues' })).toBeVisible();
    expect(inputsOf(api, '/field_register/create_deployment')).toEqual([]);
    expect(inputsOf(api, '/field_register/list_date_conflicts')).toEqual([]);
    await userEvent.click(screen.getByRole('button', { name: 'Nuevo despliegue' }));
    expect(await screen.findByLabelText('Captura')).toHaveValue('');
  });
});

describe('UC-13 main-create: a new deployment', WALK, () => {
  it('checks the dates and the nights, creates the deployment and shows it Active', async () => {
    const api = await openForm();
    await fillListed(/RIV 205/, /ST04 · Quebrada seca/);
    typeIn('Instalada por', 'Nora Salcedo, Mateo Ibarra');
    const before = api.calls.length;

    await save();

    expect(
      await screen.findByText('El despliegue ST04 CAM 205 2026-10-19 quedó Activo.'),
    ).toBeVisible();
    // The page of the new deployment asks its own period check after the save, so only the calls
    // up to the deployment that the camera now has belong to the save.
    const paths = api.calls.slice(before).map(({ path }) => path);
    const saving = paths
      .slice(0, paths.indexOf('/field_register/get_active_deployment') + 1)
      .filter((path) => /conflicts|period|create_deployment|get_active/.test(path));
    expect(saving).toEqual([
      '/field_register/list_date_conflicts',
      '/field_register/get_survey_period_check',
      '/field_register/create_deployment',
      '/field_register/get_active_deployment',
    ]);
    const sent = inputsOf(api, '/field_register/create_deployment')[0] as {
      new_deployment: { start: string };
    };
    expect(sent).toMatchObject({
      coordinator: MEMBER,
      new_deployment: {
        camera: CAMERA.r205,
        station: STATION.st04,
        new_station: null,
        surveys: [SURVEY.m26],
        set_up_by: ['Nora Salcedo', 'Mateo Ibarra'],
        camera_settings: { camera_delay: 'PT30S', capture_setting: '3 fotos y video de 15 s' },
        detection_geometry: null,
        acknowledged_warnings: [],
      },
    });
    // The start carries the offset of the place, which the form defaults to the computer's.
    expect(sent.new_deployment.start).toMatch(/^2026-10-19T09:30:00[+-]\d\d:\d\d$/);
    expect(await screen.findByRole('region', { name: /ST04 · Quebrada seca/ })).toBeVisible();
    expect(screen.queryByRole('heading', { name: 'Nuevo despliegue' })).toBeNull();
    // The camera is Deployed now, so the cameras and the page read the core again.
    expect(inputsOf(api, '/field_register/list_cameras')).toHaveLength(2);
    expect(inputsOf(api, '/field_register/get_deployment').at(-1)).toMatchObject({
      deployment: DEPLOYMENT.created,
    });
  });

  it('names each field that fails its own check and sends nothing', async () => {
    const api = await openForm();

    await save();

    expect(await screen.findByText('Elige la cámara que colocas.')).toBeVisible();
    expect(screen.getByText('Elige la estación o crea una nueva.')).toBeVisible();
    expect(screen.getByText('Elige al menos una campaña.')).toBeVisible();
    expect(screen.getByText('Escribe la fecha y la hora de la instalación.')).toBeVisible();
    expect(screen.getByText('Escribe el retardo en segundos, desde cero.')).toBeVisible();
    expect(screen.getByText('Escribe el modo de captura de la cámara.')).toBeVisible();
    expect(inputsOf(api, '/field_register/list_date_conflicts')).toEqual([]);
  });

  it('asks for all four measures of the geometry or none', async () => {
    const api = await openForm();
    await fillListed(/RIV 205/, /ST04/);
    typeIn('Altura (m)', '0,45');

    await save();

    expect(await screen.findByText('Faltan medidas: da las cuatro o ninguna.')).toBeVisible();
    expect(inputsOf(api, '/field_register/create_deployment')).toEqual([]);
  });

  it('sends the whole geometry when the four measures are typed', async () => {
    const api = await openForm();
    await fillListed(/RIV 205/, /ST04/);
    typeIn('Altura (m)', '0,45');
    typeIn('Inclinación (°)', '10');
    typeIn('Rumbo (°)', '270');
    typeIn('Distancia (m)', '3');

    await save();

    await screen.findByRole('region', { name: /ST04/ });
    expect(inputsOf(api, '/field_register/create_deployment')[0]).toMatchObject({
      new_deployment: {
        detection_geometry: { height: 0.45, tilt: 10, heading: 270, distance: 3 },
      },
    });
  });

  it('offers the cameras that exist and leaves out a deleted one', async () => {
    await openForm();

    await userEvent.click(await screen.findByRole('combobox', { name: 'Cámara' }));

    const names = screen.getAllByRole('option').map((option) => option.textContent);
    expect(names).toContain('RIV 205 · Reconyx HyperFire 2 · Registrada');
    expect(names.some((name) => name.startsWith('RIV 299'))).toBe(false);
  });

  it('offers every station to the form, whatever filter narrows the list behind it', async () => {
    arrange();
    await screen.findByRole('table', { name: 'Despliegues' });
    await choose(/^Estado/, 'Ingestado');
    await waitFor(() => {
      expect(
        within(screen.getByRole('table', { name: 'Despliegues' })).getAllByRole('row'),
      ).toHaveLength(2);
    });

    await userEvent.click(screen.getByRole('button', { name: 'Nuevo despliegue' }));
    await userEvent.click(await screen.findByRole('combobox', { name: 'Estación' }));

    const stations = screen.getAllByRole('option').map((option) => option.textContent);
    expect(stations).toEqual([
      'ST03 · Mirador alto',
      'ST04 · Quebrada seca',
      'ST16 · Filo del páramo',
      'ST20 · Cascada escondida',
      'Estación nueva…',
    ]);
  });

  it('shows the coordinates of a station from the list and takes no edit of them', async () => {
    await openForm();

    await choose('Estación', /ST20 · Cascada escondida/);

    expect(screen.getByLabelText('Latitud')).toBeDisabled();
    expect(screen.getByLabelText('Latitud')).toHaveValue('-0.4766');
    expect(screen.getByLabelText('Longitud')).toHaveValue('-78.5649');
    expect(
      screen.getByText('Se agrupa con los despliegues anteriores de la estación.'),
    ).toBeVisible();
  });

  it('creates a new station with the coordinates she typed', async () => {
    const api = await openForm();
    await fillNewStation('-0,4291', '-78,5302');

    await save();

    await screen.findByRole('region', { name: /ST/ });
    expect(inputsOf(api, '/field_register/list_coordinate_problems')).toEqual([
      {
        coordinator: MEMBER,
        coordinates: { latitude: -0.4291, longitude: -78.5302 },
        surveys: [SURVEY.m26],
      },
    ]);
    expect(inputsOf(api, '/field_register/create_deployment')[0]).toMatchObject({
      new_deployment: {
        station: null,
        new_station: {
          code: 'ST22',
          location_name: 'Mirador del cóndor',
          coordinates: { latitude: -0.4291, longitude: -78.5302 },
        },
      },
    });
  });

  it('refuses a deployment that another computer registered meanwhile', async () => {
    const api = deploymentsApi().answer(
      '/field_register/create_deployment',
      conflict('DeploymentAlreadyRegistered'),
    );
    await openForm(api);
    await fillListed(/RIV 205/, /ST04/);

    await save();

    expect(await screen.findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.alreadyRegistered);
    // The refusal names no rule that the queries could show again, so no second pass runs.
    expect(inputsOf(api, '/field_register/create_deployment')).toHaveLength(1);
    expect(inputsOf(api, '/field_register/list_date_conflicts')).toHaveLength(1);
  });

  it('asks the queries once more after a refusal they did not foresee, and then says why', async () => {
    const api = deploymentsApi().answer(
      '/field_register/create_deployment',
      conflict('WarningNotConfirmed'),
    );
    await openForm(api);
    await fillListed(/RIV 205/, /ST04/);

    await save();

    expect(await screen.findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.warningNotConfirmed);
    expect(inputsOf(api, '/field_register/create_deployment')).toHaveLength(2);
    expect(inputsOf(api, '/field_register/list_date_conflicts')).toHaveLength(2);
  });

  it('asks her to confirm a warning again when the core refuses a save that she confirmed', async () => {
    const api = deploymentsApi().answer(
      '/field_register/create_deployment',
      conflict('WarningNotConfirmed'),
    );
    await openForm(api);
    await fillNewStation('-0,3203', '78,1945');
    await save();
    await userEvent.click(await screen.findByRole('button', { name: 'Guardar así' }));

    // The save of her confirmation reads the queries once and is refused; the retry reads them a
    // third time, and she confirms what stands now. Nothing is sent in her name after the refusal.
    await waitFor(() => {
      expect(inputsOf(api, '/field_register/list_coordinate_problems')).toHaveLength(3);
    });
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Hay una coordenada lejos de las demás.',
    );
    expect(inputsOf(api, '/field_register/create_deployment')).toHaveLength(1);
  });

  it('sends one save when the form submits twice while the first still checks', async () => {
    const api = deploymentsApi();
    const release = api.hold('/field_register/list_date_conflicts');
    await openForm(api);
    await fillListed(/RIV 205/, /ST04/);
    // The save button sits outside the form, so a jsdom key press does not submit it; the
    // submit event is what the browser raises when she presses Enter in a field.
    const form = screen.getByLabelText('Captura').closest('form');
    if (form === null) {
      throw new Error('The capture field sits in the form.');
    }

    fireEvent.submit(form);
    // A field that she edits while the save runs does not free the form for a second save.
    typeIn('Retardo entre disparos (s)', '45');
    fireEvent.submit(form);

    expect(inputsOf(api, '/field_register/list_date_conflicts')).toHaveLength(1);
    release();
    await screen.findByRole('region', { name: /ST04/ });
    expect(inputsOf(api, '/field_register/create_deployment')).toHaveLength(1);
  });

  it('words a refusal of the role and keeps the form', async () => {
    const api = deploymentsApi().answer('/field_register/create_deployment', {
      outcome: 'refused',
      refusal: { status: 403, body: { exception: 'ActOutsideRole' } },
    });
    await openForm(api);
    await fillListed(/RIV 205/, /ST04/);

    await save();

    expect(await screen.findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.role);
    expect(screen.getByLabelText('Captura')).toHaveValue('3 fotos y video de 15 s');
  });
});

describe('UC-13 V1: a camera placed where the last deployment ended', WALK, () => {
  it('proposes the deployment that ended last and joins the two in one group', async () => {
    const listed = await deploymentsApi().call('/field_register/list_deployments', {
      member: MEMBER,
      filter: { survey: null, camera: null, state: null, period: null, purposes: [] },
    });
    const last =
      listed.outcome === CallOutcome.Done
        ? listed.answer.find((summary) => summary.deployment === DEPLOYMENT.d1601)
        : undefined;
    if (last === undefined) {
      throw new Error('The fixture lists the deployment of ST16.');
    }
    const older = {
      ...last,
      deployment: '77777777-8888-4999-8aaa-000000001600',
      code: 'ST16 CAM 207 2025-03-04',
    };
    // The core lists a station's deployments by start, so the one it proposes comes after an
    // older one (FRQ3-7).
    const api = deploymentsApi()
      .answer(
        '/field_register/get_proposed_previous_deployment',
        done({
          new_deployment: DEPLOYMENT.created,
          proposed: last,
          station_deployments: [older, last],
        }),
      )
      // Epicollect cannot be asked, which the message after the dialog still says (V11).
      .answer('/field_register/get_existing_registration', {
        outcome: CallOutcome.Refused,
        refusal: { status: 503, body: { exception: 'EpicollectRefused' } },
      } as never);
    await openForm(api);
    await fillListed(/RIV 205/, /ST16 · Filo del páramo/);

    await save();

    const dialog = await screen.findByRole('dialog', { name: 'Despliegue anterior' });
    expect(within(dialog).getByRole('combobox')).toHaveTextContent(
      'ST16 CAM 212 2026-02-04 · RIV 212 · terminó el 27 ago 2026',
    );
    const asked = inputsOf(api, '/field_register/get_proposed_previous_deployment') as {
      start: string;
    }[];
    expect(asked).toHaveLength(1);
    expect(asked[0]).toMatchObject({
      coordinator: MEMBER,
      camera: CAMERA.r205,
      station: STATION.st16,
    });
    expect(asked[0]?.start).toMatch(/^2026-10-19T09:30:00/);

    await userEvent.click(within(dialog).getByRole('button', { name: 'Unir al grupo' }));

    expect(
      await screen.findByText(
        /quedó Activo\. PACHA no pudo buscar en Epicollect.* Los dos despliegues quedaron en el mismo grupo: 204 noches-cámara juntas; los 53 días entre ellos no cuentan\./,
      ),
    ).toBeVisible();
    expect(inputsOf(api, '/field_register/join_deployment_group')).toEqual([
      { coordinator: MEMBER, deployment: DEPLOYMENT.created, previous: DEPLOYMENT.d1601 },
    ]);
    expect(inputsOf(api, '/field_register/get_deployment_group')).toEqual([
      { coordinator: MEMBER, deployment: DEPLOYMENT.created },
    ]);
  });

  it('leaves the deployment alone when she names no previous one', async () => {
    const api = await openForm();
    await fillListed(/RIV 205/, /ST16/);
    await save();
    const dialog = await screen.findByRole('dialog', { name: 'Despliegue anterior' });

    await userEvent.click(within(dialog).getByRole('button', { name: 'No unir' }));

    expect(
      await screen.findByText(/El despliegue quedó solo, sin despliegue anterior\./),
    ).toBeVisible();
    expect(inputsOf(api, '/field_register/join_deployment_group')).toEqual([]);
  });

  it('lets her name another deployment of the station', async () => {
    const api = await openForm();
    await fillListed(/RIV 205/, /ST03/);
    await save();
    const dialog = await screen.findByRole('dialog', { name: 'Despliegue anterior' });

    // The core proposes ST03 CAM 207, which ended last; she names the station's other deployment.
    await choose('Propuesto', /ST03 CAM 201 2026-05-15/);
    await userEvent.click(within(dialog).getByRole('button', { name: 'Unir al grupo' }));

    await waitFor(() => {
      expect(inputsOf(api, '/field_register/join_deployment_group')).toEqual([
        { coordinator: MEMBER, deployment: DEPLOYMENT.created, previous: DEPLOYMENT.d0302 },
      ]);
    });
  });

  it('keeps the dialog open and says why when the join is refused', async () => {
    const api = deploymentsApi().answer('/field_register/join_deployment_group', {
      outcome: 'refused',
      refusal: { status: 403, body: { exception: 'ActOutsideRole' } },
    });
    await openForm(api);
    await fillListed(/RIV 205/, /ST16/);
    await save();
    const dialog = await screen.findByRole('dialog', { name: 'Despliegue anterior' });

    await userEvent.click(within(dialog).getByRole('button', { name: 'Unir al grupo' }));

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.role);
  });

  it('asks for no previous deployment at a new station, which holds none', async () => {
    const api = await openForm();
    await fillNewStation('-0,4291', '-78,5302');

    await save();

    await screen.findByRole('region', { name: /ST/ });
    expect(inputsOf(api, '/field_register/get_proposed_previous_deployment')).toEqual([]);
  });
});

describe('UC-13 V4: the camera is not registered yet', WALK, () => {
  it('opens the screen of the cameras', async () => {
    await openForm();

    await userEvent.click(screen.getByRole('button', { name: 'Ir a Cámaras' }));

    expect(window.location.hash).toBe('#/camaras');
  });

  it('opens the registration of a camera without leaving the form', async () => {
    await openForm();
    typeIn('Captura', '3 fotos');

    await userEvent.click(screen.getByRole('button', { name: 'Registrarla aquí' }));

    expect(await screen.findByRole('dialog')).toBeVisible();
    expect(screen.getByLabelText('Captura')).toHaveValue('3 fotos');
  });

  it('reads the cameras again once she registers the missing one, and keeps the form', async () => {
    const api = deploymentsApi()
      .answer('/field_register/get_camera_holding_identifier', done(null))
      .answer('/field_register/create_camera', done(undefined));
    await openForm(api);
    typeIn('Captura', '3 fotos');
    await userEvent.click(screen.getByRole('button', { name: 'Registrarla aquí' }));
    const dialog = await screen.findByRole('dialog');
    await userEvent.type(within(dialog).getByRole('textbox', { name: 'Identificador' }), 'RIV 214');

    await userEvent.click(within(dialog).getByRole('button', { name: 'Registrar la cámara' }));

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).toBeNull();
    });
    expect(inputsOf(api, '/field_register/list_cameras')).toHaveLength(2);
    expect(screen.getByLabelText('Captura')).toHaveValue('3 fotos');
  });
});

describe('UC-13 E1: the camera is not available', WALK, () => {
  it('says the state and the station of a camera that is deployed elsewhere', async () => {
    await openForm();

    await choose('Cámara', /RIV 202/);

    expect(
      await screen.findByText(
        'RIV 202 está Desplegada en ST04 desde el 15 may 2026. Elige otra cámara.',
      ),
    ).toBeVisible();
  });

  it('sends nothing while the chosen camera is not Registered', async () => {
    const api = await openForm();
    await fillListed(/RIV 202/, /ST04/);
    await screen.findByText(/Elige otra cámara\./);

    await save();

    expect(inputsOf(api, '/field_register/create_deployment')).toEqual([]);
    expect(inputsOf(api, '/field_register/list_date_conflicts')).toEqual([]);
  });

  it('leaves the choice to the core when it cannot say the state of the camera', async () => {
    const api = deploymentsApi().answer('/field_register/get_camera_status', {
      outcome: 'core-unavailable',
    });
    await openForm(api);
    await fillListed(/RIV 212/, /ST16/);

    await save();

    // The core still judges the camera, which is Lost, so its refusal is the note that appears.
    expect(await screen.findByText(FAILURE_TEXTS.cameraNotAvailable)).toBeVisible();
    expect(inputsOf(api, '/field_register/create_deployment')).toHaveLength(1);
    expect(screen.queryByText(/está Perdida/)).toBeNull();
  });

  it('clears the note once she picks a camera that is Registered', async () => {
    await openForm();
    await choose('Cámara', /RIV 212/);
    await screen.findByText(/RIV 212 está Perdida\. Elige otra cámara\./);

    await choose('Cámara', /RIV 205/);

    await waitFor(() => {
      expect(screen.queryByText(/Elige otra cámara\./)).toBeNull();
    });
  });

  it('words the refusal of a camera that stopped being Registered after she chose it', async () => {
    const api = deploymentsApi().answer(
      '/field_register/create_deployment',
      conflict('CameraNotAvailable'),
    );
    await openForm(api);
    await fillListed(/RIV 205/, /ST04/);

    await save();

    // Another pass cannot make the camera Registered again, so the refusal ends the save at once,
    // with its words under the camera field, where she chooses another camera (E1.2).
    const note = await screen.findByText(FAILURE_TEXTS.cameraNotAvailable);
    expect(note.closest('.deployments__choice')).toContainElement(
      screen.getByRole('combobox', { name: 'Cámara' }),
    );
    expect(inputsOf(api, '/field_register/create_deployment')).toHaveLength(1);
    expect(inputsOf(api, '/field_register/list_date_conflicts')).toHaveLength(1);

    // The same camera sends nothing more; another camera lets her save again.
    await save();
    expect(inputsOf(api, '/field_register/create_deployment')).toHaveLength(1);
    expect(inputsOf(api, '/field_register/list_date_conflicts')).toHaveLength(1);
    await choose('Cámara', /RIV 207/);
    await waitFor(() => {
      expect(screen.queryByText(FAILURE_TEXTS.cameraNotAvailable)).toBeNull();
    });
    await save();
    await waitFor(() => {
      expect(inputsOf(api, '/field_register/create_deployment')).toHaveLength(2);
    });
    expect(inputsOf(api, '/field_register/create_deployment')[1]).toMatchObject({
      new_deployment: { camera: CAMERA.r207 },
    });
  });
});

describe('UC-13 E2: the dates conflict', WALK, () => {
  it('names the deployment that the period overlaps and gives the form back', async () => {
    const api = await openForm();
    await fillListed(/RIV 207/, /ST03/, '2026-03-10T09:30');

    await save();

    const dialog = await screen.findByRole('dialog', { name: 'Las fechas chocan' });
    expect(
      within(dialog).getByText(/El periodo se cruza con otro despliegue de la cámara\./),
    ).toBeVisible();
    expect(
      within(dialog).getByText(/ST03 CAM 207 2026-02-02 · RIV 207 \(2 feb 2026 – 30 abr 2026\)/),
    ).toBeVisible();
    expect(inputsOf(api, '/field_register/create_deployment')).toEqual([]);

    await userEvent.click(within(dialog).getByRole('button', { name: 'Volver al formulario' }));

    expect(screen.queryByRole('dialog')).toBeNull();
    expect(screen.getByLabelText('Inicio')).toHaveValue('2026-03-10T09:30');
  });

  it('writes the period of an open deployment that the dates overlap as «en curso»', async () => {
    const [, open] = await listOfDeployments();
    if (open === undefined) {
      throw new Error('The fixture lists an open deployment.');
    }
    const api = deploymentsApi().answer(
      '/field_register/list_date_conflicts',
      done([{ kind: 'OverlapsOtherDeployment', conflicting_deployment: open }]),
    );
    await openForm(api);
    await fillListed(/RIV 205/, /ST04/);

    await save();

    const dialog = await screen.findByRole('dialog', { name: 'Las fechas chocan' });
    expect(
      within(dialog).getByText(/ST03 CAM 201 2026-05-15 · RIV 201 \(15 may 2026 – en curso\)/),
    ).toBeVisible();
  });

  it('says that a start later than today clashes', async () => {
    await openForm();
    await fillListed(/RIV 205/, /ST04/, '2026-12-01T09:30');

    await save();

    const dialog = await screen.findByRole('dialog', { name: 'Las fechas chocan' });
    expect(within(dialog).getByText('Una fecha es posterior a hoy.')).toBeVisible();
  });

  it('words a failed check of the dates and creates nothing', async () => {
    const api = deploymentsApi().answer('/field_register/list_date_conflicts', {
      outcome: 'core-unavailable',
    });
    await openForm(api);
    await fillListed(/RIV 205/, /ST04/);

    await save();

    expect(await screen.findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.noCore);
    expect(inputsOf(api, '/field_register/create_deployment')).toEqual([]);
  });
});

describe('UC-13 E4: the coordinates are missing, invalid or far', WALK, () => {
  it('names a longitude that the core calls invalid, and creates nothing', async () => {
    const api = await openForm();
    await fillNewStation('-0,4291', '300');

    await save();

    expect(
      await screen.findByText('Estas coordenadas no existen: revisa la latitud y la longitud.'),
    ).toBeVisible();
    // The core names no wrong value, so the longitude carries its sentence (frame 54:3587) and
    // the latitude only asks for a second look.
    expect(screen.getByLabelText('Longitud')).toHaveAccessibleDescription(
      'Estas coordenadas no existen: revisa la latitud y la longitud.',
    );
    expect(screen.getByLabelText('Latitud')).toHaveAccessibleDescription(
      'Revisa también este valor.',
    );
    expect(inputsOf(api, '/field_register/create_deployment')).toEqual([]);
  });

  it('stops the save for any problem of the coordinates but a far value, such as one the core calls missing', async () => {
    const api = deploymentsApi().answer(
      '/field_register/list_coordinate_problems',
      done([{ kind: 'Missing', distance: null }]),
    );
    await openForm(api);
    await fillNewStation('-0,4291', '-78,5649');

    await save();

    expect(await screen.findByLabelText('Longitud')).toHaveAccessibleDescription(
      'Estas coordenadas no existen: revisa la latitud y la longitud.',
    );
    expect(inputsOf(api, '/field_register/create_deployment')).toEqual([]);
  });

  it('asks for the coordinates that she left empty, before any call', async () => {
    const api = await openForm();
    await fillNewStation('', '');

    await save();

    expect(await screen.findByText('Escribe la latitud.')).toBeVisible();
    expect(screen.getByText('Escribe la longitud.')).toBeVisible();
    expect(screen.getByLabelText('Latitud')).toHaveAccessibleDescription('Escribe la latitud.');
    expect(screen.getByLabelText('Longitud')).toHaveAccessibleDescription('Escribe la longitud.');
    expect(inputsOf(api, '/field_register/list_date_conflicts')).toEqual([]);
  });

  it('warns of a far longitude with its distance, and creates only after she confirms it', async () => {
    const api = await openForm();
    await fillNewStation('-0,3203', '78,1945');

    await save();

    const warning = await screen.findByRole('alert');
    expect(warning).toHaveTextContent('Hay una coordenada lejos de las demás.');
    expect(warning).toHaveTextContent('Queda a 17 424 km de los otros despliegues de sus campañas');
    expect(inputsOf(api, '/field_register/create_deployment')).toEqual([]);
    expect(screen.queryByRole('button', { name: 'Guardar el despliegue' })).toBeNull();

    await userEvent.click(within(warning).getByRole('button', { name: 'Guardar así' }));

    await screen.findByRole('region', { name: /ST/ });
    expect(inputsOf(api, '/field_register/create_deployment')[0]).toMatchObject({
      new_deployment: { acknowledged_warnings: ['FarCoordinates'] },
    });
  });

  it('gives the form back when she corrects the far value instead', async () => {
    const api = await openForm();
    await fillNewStation('-0,3203', '78,1945');
    await save();
    const warning = await screen.findByRole('alert');

    await userEvent.click(within(warning).getByRole('button', { name: 'Corregir' }));

    expect(screen.queryByText('Hay una coordenada lejos de las demás.')).toBeNull();
    expect(screen.getByRole('button', { name: 'Guardar el despliegue' })).toBeVisible();
    expect(screen.getByLabelText('Longitud')).toHaveValue('78,1945');
    expect(inputsOf(api, '/field_register/create_deployment')).toEqual([]);
  });

  it('drops the warning when she edits a field without choosing «Corregir»', async () => {
    const api = await openForm();
    await fillNewStation('-0,3203', '78,1945');
    await save();
    await screen.findByText('Hay una coordenada lejos de las demás.');

    typeIn('Longitud', '-78,5302');

    expect(screen.queryByText('Hay una coordenada lejos de las demás.')).toBeNull();
    expect(screen.getByRole('button', { name: 'Guardar el despliegue' })).toBeVisible();
    expect(inputsOf(api, '/field_register/create_deployment')).toEqual([]);
  });

  it('keeps the confirmation of an earlier warning out of a save with other values', async () => {
    const api = await openForm();
    await fillNewStation('-0,3203', '78,1945');
    await save();
    await userEvent.click(await screen.findByRole('button', { name: 'Corregir' }));

    typeIn('Longitud', '-78,5302');
    await save();

    await screen.findByRole('region', { name: /ST/ });
    expect(inputsOf(api, '/field_register/create_deployment')[0]).toMatchObject({
      new_deployment: { acknowledged_warnings: [] },
    });
  });
});

describe('UC-13 E5: the dates fall outside the periods of the surveys', WALK, () => {
  it('warns how many nights count in no survey and creates only after she confirms', async () => {
    const api = await openForm();
    await fillListed(/RIV 218/, /ST04/, '2026-01-08T10:00');

    await save();

    const warning = await screen.findByRole('alert');
    expect(warning).toHaveTextContent('Hay noches fuera de sus campañas.');
    expect(warning).toHaveTextContent('Monitoreo 2026 va del 12 ene 2026 al 15 dic 2026');
    expect(warning).toHaveTextContent('este despliegue, 8 ene 2026 en adelante.');
    expect(warning).toHaveTextContent(
      '4 noches quedan fuera de todas sus campañas y no cuentan en ninguna',
    );
    expect(inputsOf(api, '/field_register/create_deployment')).toEqual([]);

    await userEvent.click(within(warning).getByRole('button', { name: 'Guardar así' }));

    await screen.findByRole('region', { name: /ST04/ });
    expect(inputsOf(api, '/field_register/create_deployment')[0]).toMatchObject({
      new_deployment: { acknowledged_warnings: ['DatesOutsideSurveyPeriods'] },
    });
  });

  it('asks for both confirmations at once when a far station also starts outside', async () => {
    const api = await openForm();
    await fillNewStation('-0,3203', '78,1945', /RIV 218/);
    typeIn('Inicio', '2026-01-08T10:00');

    await save();

    const warning = await screen.findByRole('alert');
    expect(warning).toHaveTextContent('Hay una coordenada lejos de las demás.');
    expect(warning).toHaveTextContent('Hay noches fuera de sus campañas.');
    await userEvent.click(within(warning).getByRole('button', { name: 'Guardar así' }));
    await screen.findByRole('region', { name: /ST/ });
    expect(inputsOf(api, '/field_register/create_deployment')[0]).toMatchObject({
      new_deployment: { acknowledged_warnings: ['FarCoordinates', 'DatesOutsideSurveyPeriods'] },
    });
  });

  it('creates at once when every night falls inside a survey', async () => {
    const api = await openForm();
    await fillListed(/RIV 218/, /ST04/, '2026-02-01T10:00');

    await save();

    await screen.findByRole('region', { name: /ST04/ });
    expect(screen.queryByText('Hay noches fuera de sus campañas.')).toBeNull();
    expect(inputsOf(api, '/field_register/create_deployment')[0]).toMatchObject({
      new_deployment: { acknowledged_warnings: [] },
    });
  });
});

describe('«Campañas y despliegues»: the tabs', WALK, () => {
  function arrangeTabs(tab: (typeof CampaignTab)[keyof typeof CampaignTab]): DeploymentsCore {
    const api = deploymentsApi();
    render(
      <LocalApiProvider api={api}>
        <Campaigns member={MEMBER} access={DeploymentAccess.Coordinator} today={TODAY} tab={tab} />
      </LocalApiProvider>,
    );
    return api;
  }

  it('opens on the surveys and moves to the deployments with the keyboard', async () => {
    arrangeTabs(CampaignTab.Surveys);
    const surveys = await screen.findByRole('tab', { name: 'Campañas' });
    expect(surveys).toHaveAttribute('aria-selected', 'true');

    surveys.focus();
    await userEvent.keyboard('{ArrowRight}');

    const deployments = screen.getByRole('tab', { name: 'Despliegues' });
    expect(deployments).toHaveAttribute('aria-selected', 'true');
    expect(await screen.findByRole('table', { name: 'Despliegues' })).toBeVisible();
    expect(screen.getByRole('heading', { level: 1, name: 'Campañas y despliegues' })).toBeVisible();
  });

  it('hides the header and the tabs while the form of a new deployment shows', async () => {
    arrangeTabs(CampaignTab.Deployments);
    await userEvent.click(await screen.findByRole('button', { name: 'Nuevo despliegue' }));

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Nuevo despliegue' }),
    ).toBeVisible();
    expect(screen.queryByRole('tablist')).toBeNull();
    expect(screen.queryByRole('heading', { name: 'Campañas y despliegues' })).toBeNull();

    await userEvent.click(screen.getByRole('button', { name: 'Cancelar' }));

    expect(await screen.findByRole('tablist')).toBeVisible();
    expect(screen.getByRole('tab', { name: 'Despliegues' })).toHaveAttribute(
      'aria-selected',
      'true',
    );
  });
});

describe('UC-13 E15: a placement that is registered or waits in Epicollect', WALK, () => {
  const COLLEAGUE = '10000000-0000-4000-8000-000000000002';

  // A placement typed by hand at a station that holds deployments, since a new one holds no visit.
  const typed: FormValues = {
    ...emptyForm(-300),
    camera: CAMERA.r205,
    station: STATION.st04,
    start: '2026-10-19T09:30',
    delay: '30',
    capture: '3 fotos',
    surveys: [SURVEY.m26],
  };

  function answering(registration: Partial<Schemas['ExistingRegistration']>): DeploymentsCore {
    const api = deploymentsApi();
    api.answer(
      '/field_register/get_existing_registration',
      done({
        registered_visit: null,
        registered_by: null,
        registered_at: null,
        entry_not_registered: null,
        ...registration,
      }),
    );
    return api;
  }

  it('saves nothing twice when the placement is registered', async () => {
    const api = arrange(answering({ registered_visit: DEPLOYMENT.d0302 }), { form: typed });
    await screen.findByRole('button', { name: 'Guardar el despliegue' });

    await save();

    expect(await screen.findByRole('alert')).toHaveTextContent('Ese despliegue ya está registrado');
    expect(inputsOf(api, '/field_register/create_deployment')).toEqual([]);
  });

  it('offers the entry of that day instead of saving', async () => {
    const onRegisterEntry = vi.fn();
    const api = arrange(answering({ entry_not_registered: 'e-1' }), {
      form: typed,
      onRegisterEntry,
    });
    await screen.findByRole('button', { name: 'Guardar el despliegue' });
    await save();

    await userEvent.click(await screen.findByRole('button', { name: 'Registrar la entrada' }));

    expect(onRegisterEntry).toHaveBeenCalledExactlyOnceWith('2026-10-19');
    expect(inputsOf(api, '/field_register/create_deployment')).toEqual([]);
    expect(inputsOf(api, '/field_register/get_existing_registration')).toMatchObject([
      { camera: CAMERA.r205, station: STATION.st04, day: '2026-10-19', action: 'placement' },
    ]);
  });

  it('asks about no visit for a new station, which holds none', async () => {
    const api = arrange(answering({}), {
      form: {
        ...typed,
        station: NEW_STATION,
        stationCode: 'ST22',
        locationName: 'Mirador',
        latitude: '-0,4291',
        longitude: '-78,5302',
      },
    });
    await screen.findByRole('button', { name: 'Guardar el despliegue' });

    await save();

    await waitFor(() => {
      expect(inputsOf(api, '/field_register/list_date_conflicts')).toHaveLength(1);
    });
    expect(inputsOf(api, '/field_register/get_existing_registration')).toEqual([]);
  });

  it('keeps what she typed after «Corregir», and saves nothing', async () => {
    const api = arrange(answering({ entry_not_registered: 'e-1' }), { form: typed });
    await screen.findByRole('button', { name: 'Guardar el despliegue' });
    await save();
    const offer = await screen.findByRole('dialog', {
      name: 'Esta instalación ya está en Epicollect',
    });
    expect(offer).toHaveAccessibleDescription(
      'Una entrada de Epicollect que aún no registraste tiene una instalación de RIV 205 en Quebrada seca el 19 oct 2026. ¿Quieres registrar esa entrada en su lugar?',
    );

    await userEvent.click(within(offer).getByRole('button', { name: 'Corregir' }));

    expect(screen.queryByRole('dialog')).toBeNull();
    expect(screen.getByLabelText('Inicio')).toHaveValue('2026-10-19T09:30');
    expect(inputsOf(api, '/field_register/create_deployment')).toEqual([]);
  });

  it.each([
    ['a colleague', COLLEAGUE, 'Nora lo registró el 19 oct 2026, 09:10.'],
    ['herself', MEMBER, 'Lo registraste tú el 19 oct 2026, 09:10.'],
    ['a visit typed by hand', null, 'Su visita se escribió a mano.'],
  ])('says who registered the placement and when: %s', async (_, by, words) => {
    const api = answering({
      registered_visit: DEPLOYMENT.d0302,
      registered_by: by,
      registered_at: by === null ? null : '2026-10-19T14:10:00Z',
    });
    api.answer(
      '/synchronisation/get_person',
      done({ display_name: 'Nora', full_name: 'Nora Salcedo' } as never),
    );
    arrange(api, { form: typed });
    await screen.findByRole('button', { name: 'Guardar el despliegue' });

    await save();

    expect(await screen.findByRole('alert')).toHaveTextContent(`el mismo día. ${words}`);
  });

  it('names another coordinator when the name of who registered it cannot be read', async () => {
    const api = answering({
      registered_visit: DEPLOYMENT.d0302,
      registered_by: COLLEAGUE,
      registered_at: '2026-10-19T14:10:00Z',
    });
    api.answer('/synchronisation/get_person', { outcome: CallOutcome.CoreUnavailable });
    arrange(api, { form: typed });
    await screen.findByRole('button', { name: 'Guardar el despliegue' });

    await save();

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Otra persona de coordinación lo registró el 19 oct 2026, 09:10.',
    );
  });

  it('records by hand when Epicollect cannot be asked, and says so', async () => {
    const api = deploymentsApi();
    api.answer('/field_register/get_existing_registration', {
      outcome: CallOutcome.Refused,
      refusal: { status: 503, body: { exception: 'EpicollectRefused' } },
    } as never);
    arrange(api, { form: typed });
    await screen.findByRole('button', { name: 'Guardar el despliegue' });

    await save();

    expect(await screen.findByText(/no pudo buscar en Epicollect/)).toBeVisible();
    expect(inputsOf(api, '/field_register/create_deployment')).toHaveLength(1);
  });

  it.each([
    ['no core answers', { outcome: CallOutcome.CoreUnavailable }],
    [
      'the core refuses the role',
      { outcome: CallOutcome.Refused, refusal: { status: 403, body: {} } },
    ],
  ])('saves nothing when the check of the placement fails as %s', async (_, failure) => {
    const api = deploymentsApi();
    api.answer('/field_register/get_existing_registration', failure as never);
    arrange(api, { form: typed });
    await screen.findByRole('button', { name: 'Guardar el despliegue' });

    await save();

    expect(await screen.findByRole('alert')).toBeVisible();
    expect(inputsOf(api, '/field_register/create_deployment')).toEqual([]);
  });

  it('offers an entry that arrives while a warning waits, instead of saving', async () => {
    const api = answering({});
    api.answer(
      '/field_register/get_survey_period_check',
      done({ nights_outside_all_surveys: 80, survey_periods: [] }),
    );
    arrange(api, { form: typed });
    await screen.findByRole('button', { name: 'Guardar el despliegue' });
    await save();
    await screen.findByRole('button', { name: 'Guardar así' });
    api.answer(
      '/field_register/get_existing_registration',
      done({
        registered_visit: null,
        registered_by: null,
        registered_at: null,
        entry_not_registered: 'e-1',
      }),
    );

    await userEvent.click(screen.getByRole('button', { name: 'Guardar así' }));

    expect(await screen.findByRole('dialog')).toHaveTextContent(
      'nunca guarda una visita dos veces',
    );
    expect(inputsOf(api, '/field_register/create_deployment')).toEqual([]);
  });

  it('offers the entry again at a second save, so no save gets past it', async () => {
    const api = arrange(answering({ entry_not_registered: 'e-1' }), { form: typed });
    await screen.findByRole('button', { name: 'Guardar el despliegue' });
    await save();
    await userEvent.click(await screen.findByRole('button', { name: 'Corregir' }));

    await save();

    expect(await screen.findByRole('button', { name: 'Registrar la entrada' })).toBeVisible();
    expect(inputsOf(api, '/field_register/create_deployment')).toEqual([]);
  });

  it('opens the register’s search for the entry’s day once, from the offer', async () => {
    const api = answering({ entry_not_registered: 'e-1' });
    api.answer('/field_register/get_epicollect_connection', done(CONNECTED as never));
    render(
      <LocalApiProvider api={api}>
        <Campaigns
          member={MEMBER}
          access={DeploymentAccess.Coordinator}
          today={TODAY}
          tab={CampaignTab.Deployments}
          deployments={{ form: typed }}
        />
      </LocalApiProvider>,
    );
    await screen.findByRole('button', { name: 'Guardar el despliegue' });
    await save();

    await userEvent.click(await screen.findByRole('button', { name: 'Registrar la entrada' }));

    const search = await screen.findByRole('dialog', { name: 'Importar desde Epicollect' });
    expect(within(search).getByLabelText('Desde')).toHaveValue('2026-10-19');
    await userEvent.keyboard('{Escape}');
    await userEvent.click(screen.getByRole('tab', { name: 'Campañas' }));
    await userEvent.click(screen.getByRole('tab', { name: 'Registro de campo' }));
    await screen.findByRole('button', { name: 'Buscar entradas nuevas' });
    expect(screen.queryByRole('dialog')).toBeNull();
  });
});
