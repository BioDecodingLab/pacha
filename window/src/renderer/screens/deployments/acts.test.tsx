import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent, { type UserEvent } from '@testing-library/user-event';
import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest';

import type { components } from '../../../shared/api/schema.ts';
import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import { CallOutcome, type OperationPath } from '../../api/local-api.ts';
import { renderWithAnswers } from '../../testing/render-with-answers.ts';
import { Deployments, type DeploymentsProps } from './Deployments.tsx';
import { DeploymentAccess, type DeploymentSummary, NO_FILTERS } from './deployment-view.ts';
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
} from './fixtures.ts';

const POINTER = ['hasPointerCapture', 'releasePointerCapture', 'scrollIntoView'] as const;
// The radios of the segmented control measure their hidden input, which jsdom cannot do.
class SilentResizeObserver {
  observe = vi.fn();
  unobserve = vi.fn();
  disconnect = vi.fn();
}
beforeAll(() => {
  vi.stubGlobal('ResizeObserver', SilentResizeObserver);
  for (const name of POINTER) {
    Object.defineProperty(Element.prototype, name, { value: () => false, configurable: true });
  }
});
afterAll(() => {
  vi.unstubAllGlobals();
  for (const name of POINTER) {
    Reflect.deleteProperty(Element.prototype, name);
  }
});

type Schemas = components['schemas'];

const ACTIVE = DEPLOYMENT.d0401;

// Opens the page with the core's answers on it, because its first opening took longer than a
// wait's 1 s on the loaded node (rule 12 of docs/testing.md, D-1119). The first test reads the page
// without a wait, so it fails if a timed opening returns here.
async function arrange(
  api: DeploymentsCore = deploymentsApi(),
  props: Partial<DeploymentsProps> = {},
): Promise<{ api: DeploymentsCore; user: UserEvent }> {
  await renderWithAnswers(() => {
    render(
      <LocalApiProvider api={api}>
        <Deployments
          member={MEMBER}
          access={DeploymentAccess.Coordinator}
          selected={ACTIVE}
          {...props}
        />
      </LocalApiProvider>,
    );
  });
  return { api, user: userEvent.setup() };
}

function inputsOf(api: DeploymentsCore, path: OperationPath): Record<string, unknown>[] {
  return api.calls
    .filter((call) => call.path === path)
    .map((call) => call.input as Record<string, unknown>);
}

const acts = (): Promise<HTMLElement> =>
  screen.findByRole('group', { name: 'Acciones del despliegue' });

async function openAct(user: UserEvent, name: string): Promise<HTMLElement> {
  await user.click(await within(await acts()).findByRole('button', { name }));
  return screen.findByRole('dialog');
}

async function press(user: UserEvent, dialog: HTMLElement, name: string): Promise<void> {
  await user.click(within(dialog).getByRole('button', { name }));
}

function write(dialog: HTMLElement, label: RegExp | string, value: string): void {
  fireEvent.change(within(dialog).getByLabelText(label), { target: { value } });
}

async function choose(
  user: UserEvent,
  dialog: HTMLElement,
  label: RegExp,
  option: string | RegExp,
): Promise<void> {
  await user.click(within(dialog).getByRole('combobox', { name: label }));
  await user.click(await screen.findByRole('option', { name: option }));
}

const gone = (): Promise<void> =>
  waitFor(() => {
    expect(screen.queryByRole('dialog')).toBeNull();
  });

const REFUSED = (exception: string) => conflict<'/field_register/update_deployment'>(exception);

// A survey check that leaves 3 nights outside the survey of 2026.
const OUTSIDE = {
  nights_outside_all_surveys: 3,
  survey_periods: [
    {
      survey: SURVEY.m26,
      survey_name: 'Monitoreo 2026',
      period: { start: '2026-02-01', end: '2026-10-01' },
    },
  ],
};

// The walks of this file open an act of a deployment, fill its dialog and save it. The longest takes
// 0.6 s alone, and on 24 December 2026 the node's parallel checks cut one of 0.4 s at vitest's
// default of 5 s. Rule 10 of docs/testing.md therefore gives each test up to 20 s, so the file's
// next walk has the limit too. The waits keep testing-library's 1 s, and a walk that hangs still
// fails (D-1119).
const WALK = { timeout: 20_000 };

describe('UC-13 Retrieve: who may act', WALK, () => {
  it('draws no act and no list of deleted deployments for an expert', async () => {
    await arrange(deploymentsApi(true), { access: DeploymentAccess.Reader });

    expect(screen.getByRole('heading', { level: 2 })).toBeVisible();
    expect(screen.queryByRole('group', { name: 'Acciones del despliegue' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Ver borrados' })).toBeNull();
  });
});

describe('UC-13 E1: the stations that a filtered list still names', WALK, () => {
  it('offers every station in a relocation while a filter hides it', async () => {
    const { user } = await arrange(deploymentsApi(), {
      filters: { ...NO_FILTERS, camera: CAMERA.r202 },
    });
    const dialog = await openAct(user, 'Añadir una visita');
    await choose(user, dialog, /Acción/, 'Reubicación');

    await user.click(within(dialog).getByRole('combobox', { name: /Estación nueva/ }));

    expect(await screen.findByRole('option', { name: 'ST03' })).toBeVisible();
  });
});

describe('UC-13 V5: why an ended deployment has no media', WALK, () => {
  it('records the reason from its page and then shows it', async () => {
    const api = deploymentsApi().endedOn(ACTIVE, '2026-10-01T15:00:00Z').withoutMedia(ACTIVE);
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Anotar por qué no hay medios');
    await press(user, dialog, 'Anotar el motivo');
    expect(within(dialog).getByText('Escribe el motivo.')).toBeVisible();
    write(dialog, 'Motivo', ' Se cayó al río ');

    await press(user, dialog, 'Anotar el motivo');

    await gone();
    expect(await screen.findByText('Se cayó al río')).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Anotar por qué no hay medios' })).toBeNull();
    expect(inputsOf(api, '/field_register/record_deployment_without_media')[0]?.['reason']).toBe(
      'Se cayó al río',
    );
  });
});

describe('UC-13 Update: ending a deployment', WALK, () => {
  it('sends the end at the offset of the place with its result, and says what changed', async () => {
    const api = deploymentsApi().stoppedBetween(ACTIVE, { start: '2026-06-01', end: '2026-06-04' });
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Terminar');

    write(dialog, 'Fin', '2026-10-19T10:40');
    await user.click(within(dialog).getByRole('radio', { name: 'Retiro con falla' }));
    await press(user, dialog, 'Terminar');

    await gone();
    expect(inputsOf(api, '/field_register/update_deployment')).toEqual([
      expect.objectContaining({
        deployment: ACTIVE,
        change: expect.objectContaining({
          end: '2026-10-19T10:40:00-05:00',
          retrieval_result: 'RetrievedFailed',
          acknowledged_warnings: [],
          start: null,
        }) as unknown,
      }),
    ]);
    const result = screen.getByRole('status', { name: '' });
    expect(result).toHaveTextContent(/terminado\. Resultado/);
    for (const line of [
      'Cámara RIV 202: Dañada desde el 19 oct 2026 (retiro con falla).',
      'Despliegue ST04 CAM 202 2026-05-15: termina el 19 oct 2026, 10:40.',
      'Periodo sin trabajar: del 8 oct 2026 al 19 oct 2026 (11 noches), fuera del esfuerzo.',
      'Noches-cámara: 157 hasta hoy → 146 hasta el fin, sin 11 noches sin trabajar.',
      'PACHA cuenta las noches desde la instalación hasta el fin, menos los periodos sin trabajar, las noches trabajadas sin datos y las de una tarjeta que se fue con la cámara.',
    ]) {
      expect(within(result).getByText(line)).toBeVisible();
    }
    expect(within(result).queryByText(/del 1 jun 2026/)).toBeNull();
    await user.click(screen.getByRole('button', { name: 'Cerrar el resultado' }));
    expect(screen.queryByText(/terminado\. Resultado/)).toBeNull();
  });

  it('asks for the end before it sends anything', async () => {
    const { api, user } = await arrange();
    const dialog = await openAct(user, 'Terminar');

    write(dialog, 'Fin', '');
    await press(user, dialog, 'Terminar');

    expect(within(dialog).getByText('Escribe la fecha y la hora del fin.')).toBeVisible();
    expect(inputsOf(api, '/field_register/update_deployment')).toEqual([]);
  });

  it('states the last confirmed photo that refuses an early end (E6)', async () => {
    const api = deploymentsApi()
      .answer('/field_register/update_deployment', REFUSED('DatesExcludeImportedMedia'))
      .answer(
        '/media/get_media_time_bounds',
        done({
          first_medium_time: null,
          last_confirmed_medium_time: '2026-10-08T04:51:00Z',
          card: 'ST04_R3',
        }),
      );
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Terminar');

    await press(user, dialog, 'Terminar');

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      'Hay fotos con hora comprobada en la tarjeta ST04_R3 hasta el 7 oct 2026, 23:51.',
    );
    await user.click(within(dialog).getByRole('radio', { name: 'Cámara perdida o robada' }));
    expect(within(dialog).queryByRole('alert')).toBeNull();
  });

  it('gives the nights outside the surveys, and confirms only that warning (E5)', async () => {
    const api = deploymentsApi()
      .answer('/field_register/update_deployment', REFUSED('WarningNotConfirmed'))
      .answer('/field_register/get_survey_period_check', done(OUTSIDE));
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Terminar');

    await press(user, dialog, 'Terminar');

    expect(await within(dialog).findByText(/3 noches quedan fuera/)).toBeVisible();
    expect(
      within(dialog).getByText('Monitoreo 2026 va del 1 feb 2026 al 1 oct 2026.'),
    ).toBeVisible();
    // A new end, and another way to end, each withdraw the warning that she read.
    write(dialog, 'Fin', '2026-10-18T10:00');
    expect(within(dialog).queryByRole('button', { name: 'Guardar así' })).toBeNull();
    await press(user, dialog, 'Terminar');
    await within(dialog).findByRole('button', { name: 'Guardar así' });
    await user.click(within(dialog).getByRole('radio', { name: 'Cámara perdida o robada' }));
    expect(within(dialog).queryByText(/noches quedan fuera/)).toBeNull();
    await user.click(within(dialog).getByRole('radio', { name: 'Tarjeta retirada' }));
    await press(user, dialog, 'Terminar');
    api.answer('/field_register/update_deployment', done(undefined as never));
    await within(dialog).findByRole('button', { name: 'Guardar así' });
    await press(user, dialog, 'Guardar así');

    await gone();
    const sent = inputsOf(api, '/field_register/update_deployment');
    expect(sent[0]?.['change']).toMatchObject({ acknowledged_warnings: [] });
    expect(sent.at(-1)?.['change']).toMatchObject({
      acknowledged_warnings: ['DatesOutsideSurveyPeriods'],
    });
  });

  it('proposes the present moment as the end, and dates a loss today', async () => {
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(new Date('2026-10-19T15:20:00Z'));
    try {
      const { api, user } = await arrange();
      const dialog = await openAct(user, 'Terminar');
      expect(within(dialog).getByLabelText('Fin')).toHaveValue('2026-10-19T10:20');
      await user.click(within(dialog).getByRole('radio', { name: 'Cámara perdida o robada' }));
      write(dialog, 'Última fecha verificada funcionando', '2026-10-01');

      await press(user, dialog, 'Terminar');

      await gone();
      expect(inputsOf(api, '/field_register/record_camera_event')[0]?.['event']).toMatchObject({
        date: '2026-10-19',
        last_verified_working: '2026-10-01',
      });
    } finally {
      vi.useRealTimers();
    }
  });

  it('shows the deployment as it is now after someone else saved it (E7)', async () => {
    const api = deploymentsApi().answer(
      '/field_register/update_deployment',
      REFUSED('DeploymentEditedMeanwhile'),
    );
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Terminar');
    const reads = inputsOf(api, '/field_register/get_deployment').length;

    await press(user, dialog, 'Terminar');

    expect(await screen.findByText(/Otra persona cambió este despliegue/)).toBeVisible();
    await waitFor(() => {
      expect(inputsOf(api, '/field_register/get_deployment').length).toBeGreaterThan(reads);
    });
  });

  it('records why an ended deployment has no media, and reloads if she gives up (V5)', async () => {
    const api = deploymentsApi().answer(
      '/field_register/record_deployment_without_media',
      conflict<'/field_register/record_deployment_without_media'>('Other'),
    );
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Terminar');
    await user.click(within(dialog).getByRole('radio', { name: 'Tarjeta perdida o ilegible' }));
    await press(user, dialog, 'Terminar');
    expect(within(dialog).getByText('Escribe el motivo.')).toBeVisible();
    write(dialog, /Motivo/, ' No se puede leer ');

    await press(user, dialog, 'Terminar');
    await within(dialog).findByText(/El despliegue terminó, pero PACHA no guardó el motivo/);
    // The end is recorded, so she can change neither it, nor the way to end, nor the result.
    expect(within(dialog).queryByRole('radio')).toBeNull();
    expect(within(dialog).getByLabelText('Fin')).toBeDisabled();
    api.answer('/field_register/record_deployment_without_media', done(undefined as never));
    await press(user, dialog, 'Terminar');

    await gone();
    expect(inputsOf(api, '/field_register/update_deployment')).toHaveLength(1);
    expect(inputsOf(api, '/field_register/record_deployment_without_media').at(-1)).toMatchObject({
      reason: 'No se puede leer',
    });
  });

  it('reads the page again when she gives up on the reason of an end already saved', async () => {
    const api = deploymentsApi()
      .answer('/field_register/update_deployment', REFUSED('WarningNotConfirmed'))
      .answer('/field_register/get_survey_period_check', done(OUTSIDE))
      .answer(
        '/field_register/record_deployment_without_media',
        conflict<'/field_register/record_deployment_without_media'>('Other'),
      );
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Terminar');
    await user.click(within(dialog).getByRole('radio', { name: 'Tarjeta perdida o ilegible' }));
    write(dialog, /Motivo/, 'No abre');
    await press(user, dialog, 'Terminar');
    await within(dialog).findByRole('button', { name: 'Guardar así' });
    api.answer('/field_register/update_deployment', done(undefined as never));
    await press(user, dialog, 'Guardar así');
    await within(dialog).findByText(/pero PACHA no guardó el motivo/);
    expect(within(dialog).queryByRole('button', { name: 'Guardar así' })).toBeNull();
    expect(within(dialog).queryByText(/noches quedan fuera/)).toBeNull();
    const reads = inputsOf(api, '/field_register/get_deployment').length;

    await press(user, dialog, 'Cancelar');

    await waitFor(() => {
      expect(inputsOf(api, '/field_register/get_deployment').length).toBeGreaterThan(reads);
    });
  });

  it('records a stolen camera with the last date verified working (V2)', async () => {
    const { api, user } = await arrange();
    const dialog = await openAct(user, 'Se perdió o la robaron');
    await press(user, dialog, 'Terminar');
    expect(within(dialog).getByText('Escribe la última fecha verificada.')).toBeVisible();

    write(dialog, 'Última fecha verificada funcionando', '2026-08-27');
    await user.click(within(dialog).getByRole('radio', { name: 'La robaron' }));
    await press(user, dialog, 'Terminar');

    await gone();
    expect(inputsOf(api, '/field_register/record_camera_event')).toEqual([
      expect.objectContaining({
        camera: CAMERA.r202,
        event: expect.objectContaining({
          kind: 'stolen',
          last_verified_working: '2026-08-27',
        }) as unknown,
      }),
    ]);
    expect(inputsOf(api, '/field_register/update_deployment')).toEqual([]);
  });

  it('says which nights a loss took out of the effort (V2)', async () => {
    const { api, user } = await arrange();
    const dialog = await openAct(user, 'Se perdió o la robaron');
    const page = await api.call('/field_register/get_deployment', {
      deployment: ACTIVE,
      member: MEMBER,
    });
    if (page.outcome !== 'done') {
      throw new Error('the fixture holds the deployment');
    }
    api.answer(
      '/field_register/get_deployment',
      done({
        ...page.answer,
        end: '2026-08-27T15:00:00Z',
        trap_nights: 99,
        effort_exclusions: [
          {
            kind: 'PeriodWithoutWork',
            period: { start: '2026-06-01', end: '2026-06-03' },
            reason: null,
          },
          {
            kind: 'NightsWorkedWithoutData',
            period: { start: '2026-07-02', end: '2026-08-27' },
            reason: null,
          },
        ],
      }),
    );
    write(dialog, 'Última fecha verificada funcionando', '2026-08-27');

    await press(user, dialog, 'Terminar');

    await gone();
    const result = screen.getByRole('status', { name: '' });
    for (const line of [
      'Noches trabajadas sin datos: del 2 jul 2026 al 27 ago 2026 (56 noches), fuera del esfuerzo de las tasas de detección y de la ocupación.',
      'Noches-cámara: 157 hasta hoy → 99 hasta el fin, sin 2 noches sin trabajar.',
    ]) {
      expect(within(result).getByText(line)).toBeVisible();
    }
    expect(inputsOf(api, '/field_register/record_camera_event')[0]).toMatchObject({
      event: { kind: 'lost' },
    });
  });
});

describe('UC-13 Update: correcting and changing surveys', WALK, () => {
  it('sends only what she changed', async () => {
    const { api, user } = await arrange();
    const dialog = await openAct(user, 'Corregir');
    await press(user, dialog, 'Guardar los cambios');
    expect(within(dialog).getByText('No cambiaste nada.')).toBeVisible();
    write(dialog, 'Retardo en segundos', 'diez');
    await press(user, dialog, 'Guardar los cambios');
    expect(within(dialog).getByText(/Escribe los segundos/)).toBeVisible();

    write(dialog, 'Retardo en segundos', '10');
    await press(user, dialog, 'Guardar los cambios');

    await gone();
    const [sent] = inputsOf(api, '/field_register/update_deployment');
    expect(sent?.['change']).toMatchObject({
      camera_settings: expect.objectContaining({
        camera_delay: 'PT10S',
        capture_setting: '3 fotos y video de 15 s',
      }) as unknown,
      start: null,
      end: null,
      surveys: null,
      utc_offset: null,
      set_up_by: null,
    });
    expect(screen.queryByText(/corregido\. Resultado/)).toBeNull();
  });

  it('sends the surveys that she ticked, and asks with each one that she adds', async () => {
    const api = deploymentsApi()
      .answer('/field_register/update_deployment', REFUSED('WarningNotConfirmed'))
      .answer('/field_register/get_trap_nights_change', done({ before: 83, after: 240 }));
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Cambiar sus campañas');
    const boxes = within(dialog).getAllByRole('checkbox');
    const unticked = boxes.find((box) => !(box as HTMLInputElement).checked);
    if (unticked === undefined) {
      throw new Error('the fixture ticks every survey');
    }

    await user.click(unticked);
    await press(user, dialog, 'Guardar los cambios');
    await within(dialog).findByText(/pasa de 83 a 240 noches-cámara/);
    api.answer('/field_register/update_deployment', done(undefined as never));
    await press(user, dialog, 'Guardar así');

    await gone();
    expect(inputsOf(api, '/field_register/get_trap_nights_change')[0]).toMatchObject({
      survey: SURVEY.m25,
      changes: { deployments_to_add: [ACTIVE], deployments_to_remove: [] },
    });
    const sent = inputsOf(api, '/field_register/update_deployment').at(-1);
    expect((sent?.['change'] as { surveys: string[] }).surveys).toEqual([SURVEY.m25, SURVEY.m26]);
  });
});

describe('UC-13 V2 and E6: a loss dated too early', WALK, () => {
  it('states the last confirmed photo that refuses the last date verified working', async () => {
    const api = deploymentsApi()
      .answer(
        '/field_register/record_camera_event',
        conflict<'/field_register/record_camera_event'>('LastVerifiedWorkingTooEarly'),
      )
      .answer(
        '/media/get_media_time_bounds',
        done({
          first_medium_time: null,
          last_confirmed_medium_time: '2026-10-08T04:51:00Z',
          card: null,
        }),
      );
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Se perdió o la robaron');
    write(dialog, 'Última fecha verificada funcionando', '2026-05-16');

    await press(user, dialog, 'Terminar');

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(/hasta el 7 oct 2026/);
  });
});

describe('UC-13 V11: what the visit offers', WALK, () => {
  it('offers Registered cameras to a swap, and drops the choice when the action changes', async () => {
    const { api, user } = await arrange();
    const dialog = await openAct(user, 'Añadir una visita');
    write(dialog, 'Fecha y hora', '2026-06-16T10:00');
    await choose(user, dialog, /Acción/, 'Cambio de cámara');
    await user.click(within(dialog).getByRole('combobox', { name: /La cámara que trae/ }));
    expect(screen.queryByRole('option', { name: 'RIV 201' })).toBeNull();
    await user.click(screen.getByRole('option', { name: 'RIV 205' }));
    await choose(user, dialog, /Acción/, 'Revisión de cámara');

    await press(user, dialog, 'Anotar la visita');

    await gone();
    expect(inputsOf(api, '/field_register/add_visit_by_hand')[0]?.['visit']).toMatchObject({
      camera_brought: null,
      station: null,
    });
  });

  it('offers a relocation every station but its own, and drops the choice afterwards', async () => {
    const { api, user } = await arrange();
    const dialog = await openAct(user, 'Añadir una visita');
    write(dialog, 'Fecha y hora', '2026-06-16T10:00');
    await choose(user, dialog, /Acción/, 'Reubicación');
    await user.click(within(dialog).getByRole('combobox', { name: /Estación nueva/ }));
    expect(screen.queryByRole('option', { name: 'ST04' })).toBeNull();
    await user.click(screen.getByRole('option', { name: 'ST03' }));
    await choose(user, dialog, /Acción/, 'Retiro de cámara');

    await press(user, dialog, 'Anotar la visita');

    await gone();
    expect(inputsOf(api, '/field_register/add_visit_by_hand')[0]?.['visit']).toMatchObject({
      action: 'retrieval',
      station: null,
    });
  });
});

describe('UC-13 Update: the refusals of a correction', WALK, () => {
  const save = async (api: DeploymentsCore): Promise<{ user: UserEvent; dialog: HTMLElement }> => {
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Corregir');
    write(dialog, 'Retardo en segundos', '10');
    await press(user, dialog, 'Guardar los cambios');
    return { user, dialog };
  };

  it('states the media times that refuse a new start (E6)', async () => {
    const api = deploymentsApi()
      .answer('/field_register/update_deployment', REFUSED('DatesExcludeImportedMedia'))
      .answer(
        '/media/get_media_time_bounds',
        done({
          first_medium_time: '2026-05-16T15:00:00Z',
          last_confirmed_medium_time: null,
          card: null,
        }),
      );

    const { user, dialog } = await save(api);
    await within(dialog).findByRole('alert');
    await choose(user, dialog, /Zona horaria/, 'UTC−4');

    await press(user, dialog, 'Guardar los cambios');

    // The media times show at the offset that she is about to save.
    expect(
      await within(dialog).findByText(
        /dejan fuera medios importados\. El primer medio es del 16 may 2026, 11:00\./,
      ),
    ).toBeVisible();
  });

  it('reads the page again and fills the fields with the values of now (E7)', async () => {
    const api = deploymentsApi().answer(
      '/field_register/update_deployment',
      REFUSED('DeploymentEditedMeanwhile'),
    );
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Corregir');
    const read = await api.call('/field_register/get_deployment', {
      deployment: ACTIVE,
      member: MEMBER,
    });
    if (read.outcome !== 'done') {
      throw new Error('the fixture holds the deployment');
    }
    api.answer(
      '/field_register/get_deployment',
      done({ ...read.answer, start: '2026-05-14T15:00:00Z' }),
    );
    write(dialog, 'Retardo en segundos', '10');

    await press(user, dialog, 'Guardar los cambios');

    await waitFor(() => {
      expect(screen.getByLabelText('Inicio')).toHaveValue('2026-05-14T10:00');
      expect(screen.getByText(/Otra persona cambió este despliegue/)).toBeVisible();
    });
  });

  it('gives the nights outside the surveys for a new end, and forgets it on a new edit', async () => {
    const api = deploymentsApi()
      .endedOn(ACTIVE, '2026-10-01T15:00:00Z')
      .answer('/field_register/update_deployment', REFUSED('WarningNotConfirmed'))
      .answer('/field_register/get_survey_period_check', done(OUTSIDE));
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Corregir');
    write(dialog, 'Fin', '2026-10-02T10:00');
    await press(user, dialog, 'Guardar los cambios');
    await within(dialog).findByText(/3 noches quedan fuera/);

    write(dialog, 'Fin', '2026-10-03T10:00');
    expect(within(dialog).queryByRole('button', { name: 'Guardar así' })).toBeNull();
    await press(user, dialog, 'Guardar los cambios');
    await within(dialog).findByRole('button', { name: 'Guardar así' });
    api.answer('/field_register/update_deployment', done(undefined as never));
    await press(user, dialog, 'Guardar así');

    await gone();
    // The core counts nights in the place's days, so the dates go at the place's offset.
    expect(inputsOf(api, '/field_register/get_survey_period_check').at(-1)).toMatchObject({
      start: expect.stringMatching(/-05:00$/) as unknown,
      end: '2026-10-03T10:00:00-05:00',
    });
    expect(inputsOf(api, '/field_register/update_deployment').at(-1)?.['change']).toMatchObject({
      end: '2026-10-03T10:00:00-05:00',
      acknowledged_warnings: ['DatesOutsideSurveyPeriods'],
    });
    expect(inputsOf(api, '/field_register/get_survey_period_check').at(-1)).toMatchObject({
      surveys: [SURVEY.m26],
    });
  });

  it('gives the trap-nights of a survey before and after it leaves it (UC-35 E3)', async () => {
    const api = deploymentsApi()
      .answer('/field_register/update_deployment', REFUSED('WarningNotConfirmed'))
      .answer('/field_register/get_trap_nights_change', done({ before: 240, after: 83 }));
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Cambiar sus campañas');
    await user.click(within(dialog).getByRole('checkbox', { name: 'Monitoreo 2026' }));

    await press(user, dialog, 'Guardar los cambios');

    expect(
      await within(dialog).findByText('Monitoreo 2026 pasa de 240 a 83 noches-cámara.'),
    ).toBeVisible();
    expect(within(dialog).getByText(/Los informes ya hechos conservan sus cifras/)).toBeVisible();
    expect(inputsOf(api, '/field_register/get_trap_nights_change')[0]).toMatchObject({
      survey: SURVEY.m26,
      changes: { deployments_to_add: [], deployments_to_remove: [ACTIVE] },
    });
    api.answer('/field_register/update_deployment', done(undefined as never));
    await press(user, dialog, 'Guardar así');
    await gone();
    expect(inputsOf(api, '/field_register/update_deployment').at(-1)?.['change']).toMatchObject({
      surveys: [],
      acknowledged_warnings: ['SurveyTrapNightsChange'],
    });
  });

  it('gives the distance of a far station, and confirms it (E4)', async () => {
    const api = deploymentsApi()
      .answer('/field_register/update_deployment', REFUSED('WarningNotConfirmed'))
      .answer(
        '/field_register/list_coordinate_problems',
        done([{ kind: 'FarFromOtherDeployments', distance: 40 }]),
      );
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Corregir');
    await choose(user, dialog, /Estación/, 'ST03');

    await press(user, dialog, 'Guardar los cambios');

    expect(await within(dialog).findByText(/Queda a 40 km/)).toBeVisible();
    expect(inputsOf(api, '/field_register/list_coordinate_problems')[0]).toMatchObject({
      coordinates: { latitude: -0.4501, longitude: -78.5502 },
      surveys: [SURVEY.m26],
    });
    api.answer('/field_register/update_deployment', done(undefined as never));
    await press(user, dialog, 'Guardar así');
    await gone();
    expect(inputsOf(api, '/field_register/update_deployment').at(-1)?.['change']).toMatchObject({
      station: STATION.st03,
      acknowledged_warnings: ['FarCoordinates'],
    });
  });

  it('confirms nothing that it cannot show', async () => {
    const api = deploymentsApi().answer(
      '/field_register/update_deployment',
      REFUSED('WarningNotConfirmed'),
    );

    const { dialog } = await save(api);

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(/pide que confirmes/);
    expect(within(dialog).queryByRole('button', { name: 'Guardar así' })).toBeNull();
  });

  // A warning needs figures to show: a read that fails, or figures that change nothing, leave
  // nothing to confirm (D-792).
  it.each<[string, (dialog: HTMLElement, user: UserEvent) => Promise<void>, DeploymentsCore]>([
    [
      'the read of the distance fails',
      async (dialog, user) => choose(user, dialog, /Estación/, 'ST03'),
      deploymentsApi().answer(
        '/field_register/list_coordinate_problems',
        conflict<'/field_register/list_coordinate_problems'>('Other'),
      ),
    ],
    [
      'the check of the survey periods fails',
      async (dialog) => {
        write(dialog, 'Inicio', '2026-05-16T08:00');
        await Promise.resolve();
      },
      deploymentsApi().answer(
        '/field_register/get_survey_period_check',
        conflict<'/field_register/get_survey_period_check'>('Other'),
      ),
    ],
    [
      'no night falls outside the surveys',
      async (dialog) => {
        write(dialog, 'Inicio', '2026-05-16T08:00');
        await Promise.resolve();
      },
      deploymentsApi().answer(
        '/field_register/get_survey_period_check',
        done({ ...OUTSIDE, nights_outside_all_surveys: 0 }),
      ),
    ],
  ])('offers no confirmation when %s', async (_why, change, core) => {
    const api = core.answer('/field_register/update_deployment', REFUSED('WarningNotConfirmed'));
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Corregir');
    await change(dialog, user);

    await press(user, dialog, 'Guardar los cambios');

    await within(dialog).findByRole('alert');
    expect(within(dialog).queryByRole('button', { name: 'Guardar así' })).toBeNull();
    expect(within(dialog).queryByText(/noches quedan fuera|Queda a/)).toBeNull();
  });

  it.each([
    ['cannot be read', conflict<'/field_register/get_trap_nights_change'>('Other')],
    ['stay the same', done<'/field_register/get_trap_nights_change'>({ before: 83, after: 83 })],
  ])('offers no confirmation when the trap-nights of a survey %s', async (_why, answer) => {
    const api = deploymentsApi()
      .answer('/field_register/update_deployment', REFUSED('WarningNotConfirmed'))
      .answer('/field_register/get_trap_nights_change', answer);
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Cambiar sus campañas');
    await user.click(within(dialog).getByRole('checkbox', { name: 'Monitoreo 2026' }));

    await press(user, dialog, 'Guardar los cambios');

    await within(dialog).findByRole('alert');
    expect(within(dialog).queryByRole('button', { name: 'Guardar así' })).toBeNull();
    expect(within(dialog).queryByText(/pasa de/)).toBeNull();
  });

  it('names the camera that cannot go out, with its state and station (E1)', async () => {
    const api = deploymentsApi()
      .answer('/field_register/update_deployment', REFUSED('CameraNotAvailable'))
      .answer(
        '/field_register/get_camera_status',
        done({ camera: CAMERA.r201, state: 'Deployed', station: 'ST03', since: '2026-05-15' }),
      );
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Corregir');
    await choose(user, dialog, /^Cámara/, 'RIV 201');

    await press(user, dialog, 'Guardar los cambios');

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      'RIV 201 está Desplegada en ST03 desde el 15 may 2026.',
    );
    expect(inputsOf(api, '/field_register/update_deployment')[0]?.['change']).toMatchObject({
      camera: CAMERA.r201,
      station: null,
    });
  });

  it('says which dates clash and with what (E2)', async () => {
    const api = deploymentsApi()
      .answer('/field_register/update_deployment', REFUSED('DatesConflict'))
      .answer(
        '/field_register/list_date_conflicts',
        done([{ kind: 'DateInFuture', conflicting_deployment: null }]),
      );
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Corregir');
    write(dialog, 'Inicio', '2027-01-01T08:00');

    await press(user, dialog, 'Guardar los cambios');

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      'Una fecha es posterior a hoy.',
    );
    expect(inputsOf(api, '/field_register/list_date_conflicts')[0]?.['dates']).toMatchObject({
      deployment: ACTIVE,
      start: '2027-01-01T08:00:00-05:00',
      end: null,
      visit_moment: null,
    });
  });

  it('checks the dates with the values that she left as the deployment holds them', async () => {
    const api = deploymentsApi()
      .endedOn(ACTIVE, '2026-10-19T15:00:00Z')
      .answer('/field_register/update_deployment', REFUSED('DatesConflict'));
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Corregir');
    await choose(user, dialog, /^Cámara/, 'RIV 205');
    await press(user, dialog, 'Guardar los cambios');
    await within(dialog).findByRole('alert');

    await choose(user, dialog, /^Cámara/, 'RIV 202');
    write(dialog, 'Fin', '2026-10-18T10:00');
    await press(user, dialog, 'Guardar los cambios');

    await waitFor(() => {
      expect(inputsOf(api, '/field_register/list_date_conflicts')).toHaveLength(2);
    });
    const [moved, shortened] = inputsOf(api, '/field_register/list_date_conflicts');
    expect(moved?.['dates']).toMatchObject({
      camera: CAMERA.r205,
      start: '2026-05-15T15:00:00Z',
      end: '2026-10-19T15:00:00Z',
    });
    expect(shortened?.['dates']).toMatchObject({
      camera: CAMERA.r202,
      start: '2026-05-15T15:00:00Z',
      end: '2026-10-18T10:00:00-05:00',
    });
  });

  it('saves the start and the end that the fields show when only the zone changes', async () => {
    const api = deploymentsApi().endedOn(ACTIVE, '2026-10-19T15:00:00Z');
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Corregir');
    await choose(user, dialog, /Zona horaria/, 'UTC−4');

    await press(user, dialog, 'Guardar los cambios');

    await gone();
    expect(inputsOf(api, '/field_register/update_deployment')[0]?.['change']).toMatchObject({
      start: '2026-05-15T10:00:00-04:00',
      end: '2026-10-19T10:00:00-04:00',
      utc_offset: '-PT4H',
    });
  });

  it('refuses an emptied end, which the core would take as the end that it holds', async () => {
    const api = deploymentsApi().endedOn(ACTIVE, '2026-10-19T15:00:00Z');
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Corregir');
    write(dialog, 'Fin', '');

    await press(user, dialog, 'Guardar los cambios');

    expect(within(dialog).getByText('Escribe la fecha y la hora del fin.')).toBeVisible();
    expect(inputsOf(api, '/field_register/update_deployment')).toEqual([]);
  });

  // The stations fill a field of each of these dialogs.
  it.each(['Corregir', 'Añadir una visita'])(
    'says in «%s» that the stations could not be read',
    async (name) => {
      const { api, user } = await arrange();
      await acts();
      api.answer(
        '/field_register/list_deployments',
        conflict<'/field_register/list_deployments'>('Other'),
      );

      const dialog = await openAct(user, name);

      expect(await within(dialog).findByRole('alert')).toBeVisible();
    },
  );

  it.each([
    [146, '11 noches salen del esfuerzo: quedan 146 noches-cámara.'],
    [168, '11 noches vuelven al esfuerzo: quedan 168 noches-cámara.'],
    [157, 'Las noches-cámara no cambian: 157.'],
  ])('says what a corrected result leaves of %d nights (D-784)', async (nights, sentence) => {
    const api = deploymentsApi().endedOn(ACTIVE, '2026-10-19T15:00:00Z');
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Corregir');
    await user.click(within(dialog).getByRole('radio', { name: 'Retiro con falla' }));
    api.answer('/field_register/update_deployment', done(undefined as never));
    const page = await api.call('/field_register/get_deployment', {
      deployment: ACTIVE,
      member: MEMBER,
    });
    if (page.outcome !== 'done') {
      throw new Error('the fixture holds the deployment');
    }
    api.answer('/field_register/get_deployment', done({ ...page.answer, trap_nights: nights }));

    await press(user, dialog, 'Guardar los cambios');

    await gone();
    expect(await screen.findByText(sentence)).toBeVisible();
    expect(inputsOf(api, '/field_register/update_deployment')[0]?.['change']).toMatchObject({
      retrieval_result: 'RetrievedFailed',
      end: null,
    });
  });

  it('sends the whole detection geometry, and refuses a part of it (V7.1)', async () => {
    const { api, user } = await arrange();
    const dialog = await openAct(user, 'Corregir');
    write(dialog, /Distancia de detección/, '3');
    await press(user, dialog, 'Guardar los cambios');
    expect(within(dialog).getByText(/Escribe distancia, altura/)).toBeVisible();
    write(dialog, /Altura de la cámara/, '0,45');
    write(dialog, /Inclinación/, '10');
    write(dialog, /Rumbo/, '270');
    write(dialog, /Ángulo de visión/, '40');

    await press(user, dialog, 'Guardar los cambios');

    await gone();
    expect(inputsOf(api, '/field_register/update_deployment')[0]?.['change']).toMatchObject({
      detection_geometry: {
        distance: 3,
        height: 0.45,
        tilt: 10,
        heading: 270,
        angle_of_view_degrees: 40,
        marked_area_square_metres: null,
      },
    });
  });

  it('sends a new start, offset, capture and team, and asks for a start', async () => {
    const { api, user } = await arrange();
    const dialog = await openAct(user, 'Corregir');
    write(dialog, 'Inicio', '');
    await press(user, dialog, 'Guardar los cambios');
    expect(within(dialog).getByText('Escribe la fecha y la hora del inicio.')).toBeVisible();
    write(dialog, 'Inicio', '2026-05-16T08:00');
    await choose(user, dialog, /Zona horaria/, 'UTC−4');
    write(dialog, 'Captura', ' video ');
    write(dialog, /Instalada por/, 'Nora Salcedo');

    await press(user, dialog, 'Guardar los cambios');

    await gone();
    const [sent] = inputsOf(api, '/field_register/update_deployment');
    expect(sent?.['change']).toMatchObject({
      start: '2026-05-16T08:00:00-04:00',
      utc_offset: '-PT4H',
      camera_settings: { camera_delay: 'PT30S', capture_setting: 'video' },
      set_up_by: ['Nora Salcedo'],
      end: null,
    });
  });

  it('takes a deployment out of a survey that she unticks', async () => {
    const { api, user } = await arrange();
    const dialog = await openAct(user, 'Cambiar sus campañas');
    const boxes = within(dialog).getAllByRole('checkbox');
    const ticked = boxes.find((box) => (box as HTMLInputElement).checked);
    if (ticked === undefined) {
      throw new Error('the fixture ticks a survey');
    }

    await user.click(ticked);
    await press(user, dialog, 'Guardar los cambios');

    await gone();
    const [sent] = inputsOf(api, '/field_register/update_deployment');
    expect(sent?.['change']).toMatchObject({ surveys: [], camera_settings: null });
  });
});

describe('UC-13 V7 and E12: the habitat and the periods without work', WALK, () => {
  it('records the habitat alone, on the station', async () => {
    const { api, user } = await arrange();
    const dialog = await openAct(user, 'Periodo sin trabajar');

    write(dialog, /Hábitat del sitio/, 'bosque montano');
    await press(user, dialog, 'Registrar');

    await gone();
    expect(inputsOf(api, '/field_register/record_habitat')).toEqual([
      expect.objectContaining({ station: STATION.st04, habitat: 'bosque montano' }),
    ]);
    expect(inputsOf(api, '/field_register/record_period_without_work')).toEqual([]);
  });

  it('asks for both dates, in order, and records nothing without a change', async () => {
    const { api, user } = await arrange();
    const dialog = await openAct(user, 'Periodo sin trabajar');
    const problem = async (text: RegExp): Promise<void> => {
      await press(user, dialog, 'Registrar');
      expect(within(dialog).getByText(text)).toBeVisible();
    };

    await problem(/Escribe un periodo o cambia el hábitat/);
    write(dialog, /No funcionó desde/, '2026-07-13');
    await problem(/Escribe las dos fechas/);
    write(dialog, /Hasta/, '2026-07-06');
    await problem(/va después de la primera/);
    expect(inputsOf(api, '/field_register/get_period_without_work_check')).toEqual([]);
  });

  it('refuses a period outside the deployment and saves nothing, the habitat neither', async () => {
    const api = deploymentsApi().answer(
      '/field_register/get_period_without_work_check',
      done({
        outside_deployment: true,
        overlapping_deployment: null,
        photo_count: 0,
        video_count: 0,
        nights_left_out: 2,
      }),
    );
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Periodo sin trabajar');
    write(dialog, /No funcionó desde/, '2026-07-06');
    write(dialog, /Hasta/, '2026-07-13');
    write(dialog, /Hábitat del sitio/, 'páramo');

    await press(user, dialog, 'Registrar');

    expect(await within(dialog).findByText('El periodo cae fuera del despliegue.')).toBeVisible();
    expect(inputsOf(api, '/field_register/record_habitat')).toEqual([]);
    expect(inputsOf(api, '/field_register/record_period_without_work')).toEqual([]);
  });

  it('warns of the media inside a period and keeps it with its reason', async () => {
    const api = deploymentsApi().answer(
      '/field_register/get_period_without_work_check',
      done({
        outside_deployment: false,
        overlapping_deployment: null,
        photo_count: 58,
        video_count: 1,
        nights_left_out: 7,
      }),
    );
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Periodo sin trabajar');
    write(dialog, /No funcionó desde/, '2026-07-06');
    write(dialog, /Hasta/, '2026-07-13');
    await press(user, dialog, 'Registrar');
    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      /cubre 59 medios ya importados, en 7 noches/,
    );
    write(dialog, /Hasta/, '2026-07-14');
    expect(within(dialog).queryByRole('button', { name: 'Registrar así' })).toBeNull();
    write(dialog, /Hasta/, '2026-07-13');
    await press(user, dialog, 'Registrar');
    await within(dialog).findByRole('button', { name: 'Registrar así' });
    await press(user, dialog, 'Registrar así');
    expect(within(dialog).getByText(/Escribe por qué/)).toBeVisible();
    expect(inputsOf(api, '/field_register/record_period_without_work')).toEqual([]);

    write(dialog, /Por qué/, 'La cámara se cayó');
    await press(user, dialog, 'Registrar así');

    await gone();
    expect(inputsOf(api, '/field_register/record_period_without_work')).toEqual([
      expect.objectContaining({
        period: { start: '2026-07-06', end: '2026-07-13' },
        reason: 'La cámara se cayó',
        warning_confirmed: true,
      }),
    ]);
  });

  it('names the deployment that a period overlaps, and goes back to the dates on request', async () => {
    const check = {
      outside_deployment: false,
      overlapping_deployment: { code: 'ST04 B' } as never,
      photo_count: 2,
      video_count: 0,
      nights_left_out: 2,
    };
    const api = deploymentsApi().answer(
      '/field_register/get_period_without_work_check',
      done(check),
    );
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Periodo sin trabajar');
    write(dialog, /No funcionó desde/, '2026-07-06');
    write(dialog, /Hasta/, '2026-07-07');
    await press(user, dialog, 'Registrar');
    expect(await within(dialog).findByText(/otro despliegue de la cámara: ST04 B/)).toBeVisible();
    api.answer(
      '/field_register/get_period_without_work_check',
      done({ ...check, overlapping_deployment: null }),
    );
    await press(user, dialog, 'Registrar');
    await within(dialog).findByRole('button', { name: 'Registrar así' });

    await press(user, dialog, 'Cambiar el periodo');

    expect(within(dialog).getByLabelText(/No funcionó desde/)).toHaveValue('');
    expect(within(dialog).getByRole('button', { name: 'Registrar' })).toBeVisible();
    expect(inputsOf(api, '/field_register/record_period_without_work')).toEqual([]);
  });

  it('saves no habitat with a refused period, and checks it again', async () => {
    const api = deploymentsApi()
      .answer(
        '/field_register/get_period_without_work_check',
        done({
          nights_left_out: 1,
          outside_deployment: false,
          overlapping_deployment: null,
          photo_count: 3,
          video_count: 0,
        }),
      )
      .answer(
        '/field_register/record_period_without_work',
        conflict<'/field_register/record_period_without_work'>('PeriodWithoutWorkNotAllowed'),
      );
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Periodo sin trabajar');
    write(dialog, /No funcionó desde/, '2026-07-06');
    write(dialog, /Hasta/, '2026-07-07');
    write(dialog, /Hábitat del sitio/, 'páramo');
    await press(user, dialog, 'Registrar');
    await within(dialog).findByText(/Este periodo cubre 3 medios/);
    write(dialog, /Por qué/, 'lluvia');

    await press(user, dialog, 'Registrar así');
    expect(await within(dialog).findByText(/se cruza con otro periodo/)).toBeVisible();
    // The warning was read before the refusal, so the next try reads the media again.
    await press(user, dialog, 'Registrar');

    await waitFor(() => {
      expect(inputsOf(api, '/field_register/get_period_without_work_check')).toHaveLength(2);
    });
    expect(inputsOf(api, '/field_register/record_habitat')).toEqual([]);
  });

  it('keeps a recorded period when the habitat fails, and retries only the habitat', async () => {
    const api = deploymentsApi()
      .answer(
        '/field_register/get_period_without_work_check',
        done({
          outside_deployment: false,
          overlapping_deployment: null,
          photo_count: 2,
          video_count: 0,
          nights_left_out: 1,
        }),
      )
      .answer(
        '/field_register/record_habitat',
        conflict<'/field_register/record_habitat'>('Other'),
      );
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Periodo sin trabajar');
    write(dialog, /No funcionó desde/, '2026-07-06');
    write(dialog, /Hasta/, '2026-07-07');
    write(dialog, /Hábitat del sitio/, 'páramo');
    write(dialog, /Por qué/, 'La cámara se cayó');
    await press(user, dialog, 'Registrar');
    await within(dialog).findByRole('button', { name: 'Registrar así' });
    await press(user, dialog, 'Registrar así');
    expect(await within(dialog).findByText(/registró el periodo, pero no guardó/)).toBeVisible();
    expect(within(dialog).queryByText(/ya importados/)).toBeNull();
    expect(within(dialog).getByLabelText(/No funcionó desde/)).toBeDisabled();
    await press(user, dialog, 'Registrar');
    await within(dialog).findByText(/registró el periodo, pero no guardó/);
    expect(inputsOf(api, '/field_register/record_period_without_work')).toHaveLength(1);
    const reads = inputsOf(api, '/field_register/get_deployment').length;
    await user.click(within(dialog).getByRole('button', { name: 'Cerrar' }));

    await waitFor(() => {
      expect(inputsOf(api, '/field_register/get_deployment').length).toBeGreaterThan(reads);
    });
  });

  it('refuses a period of one day, which covers no night', async () => {
    const { api, user } = await arrange();
    const dialog = await openAct(user, 'Periodo sin trabajar');
    write(dialog, /No funcionó desde/, '2026-07-06');
    write(dialog, /Hasta/, '2026-07-06');

    await press(user, dialog, 'Registrar');

    expect(within(dialog).getByText(/cubre al menos una noche/)).toBeVisible();
    expect(inputsOf(api, '/field_register/get_period_without_work_check')).toEqual([]);
  });

  it('records a period without media unconfirmed and without a reason', async () => {
    const { api, user } = await arrange();
    const dialog = await openAct(user, 'Periodo sin trabajar');
    write(dialog, /No funcionó desde/, '2026-07-06');
    write(dialog, /Hasta/, '2026-07-13');

    await press(user, dialog, 'Registrar');

    await gone();
    expect(inputsOf(api, '/field_register/record_period_without_work')).toEqual([
      expect.objectContaining({ reason: null, warning_confirmed: false }),
    ]);
    expect(inputsOf(api, '/field_register/record_habitat')).toEqual([]);
  });
});

describe('UC-13 V11: a visit added by hand', WALK, () => {
  it('sends the answers, with each typed card by its identifier', async () => {
    const { api, user } = await arrange();
    const dialog = await openAct(user, 'Añadir una visita');
    await press(user, dialog, 'Anotar la visita');
    expect(within(dialog).getByText(/Escribe la fecha y la hora de la visita/)).toBeVisible();

    write(dialog, 'Fecha y hora', '2026-06-16T10:00');
    write(dialog, 'Tarjeta retirada', ' ST04_R4 ');
    await press(user, dialog, 'Anotar la visita');

    await gone();
    const [sent] = inputsOf(api, '/field_register/add_visit_by_hand');
    expect(sent?.['visit']).toEqual({
      action: 'revision',
      moment: '2026-06-16T10:00:00-05:00',
      camera_on: true,
      card_out: 'd77860f5-c324-5a4d-8a3c-526d478afac6',
      card_in: null,
      camera_brought: null,
      station: null,
      new_station: null,
      clock_found_wrong: null,
      camera_time_before_correction: null,
    });
  });

  it('sends the time the clock showed only while the answer is that it was wrong', async () => {
    const { api, user } = await arrange();
    const dialog = await openAct(user, 'Añadir una visita');
    write(dialog, 'Fecha y hora', '2026-06-16T10:00');
    const answer = (name: string): HTMLElement => {
      const group = within(dialog).getByRole('radiogroup', { name: '¿Estaba mal el reloj?' });
      return within(group).getByRole('radio', { name });
    };
    await user.click(answer('Sí'));
    write(dialog, 'Hora que mostraba el reloj', '2026-06-16T09:00');
    await user.click(answer('No'));

    await press(user, dialog, 'Anotar la visita');

    await gone();
    expect(inputsOf(api, '/field_register/add_visit_by_hand')[0]?.['visit']).toMatchObject({
      clock_found_wrong: false,
      camera_time_before_correction: null,
    });
  });

  it('sends a camera found off, the card put in and the time a wrong clock showed', async () => {
    const { api, user } = await arrange();
    const dialog = await openAct(user, 'Añadir una visita');
    write(dialog, 'Fecha y hora', '2026-06-16T10:00');
    const radio = (group: string, name: string): HTMLElement =>
      within(within(dialog).getByRole('radiogroup', { name: group })).getByRole('radio', { name });
    await user.click(radio('Encendida', 'No'));
    await user.click(radio('¿Estaba mal el reloj?', 'Sí'));
    write(dialog, 'Tarjeta colocada', 'ST04_R4');
    write(dialog, 'Hora que mostraba el reloj', '2026-06-16T09:00');

    await press(user, dialog, 'Anotar la visita');

    await gone();
    expect(inputsOf(api, '/field_register/add_visit_by_hand')[0]?.['visit']).toMatchObject({
      camera_on: false,
      card_in: 'd77860f5-c324-5a4d-8a3c-526d478afac6',
      clock_found_wrong: true,
      camera_time_before_correction: '2026-06-16T09:00:00-05:00',
    });
  });

  it('says that a visit falls before the placement (E2)', async () => {
    const api = deploymentsApi()
      .answer(
        '/field_register/add_visit_by_hand',
        conflict<'/field_register/add_visit_by_hand'>('DatesConflict'),
      )
      .answer(
        '/field_register/list_date_conflicts',
        done([{ kind: 'VisitBeforePlacement', conflicting_deployment: null }]),
      );
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Añadir una visita');
    write(dialog, 'Fecha y hora', '2026-01-16T10:00');

    await press(user, dialog, 'Anotar la visita');

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      'Una visita queda antes de la instalación.',
    );
    expect(inputsOf(api, '/field_register/list_date_conflicts')[0]?.['dates']).toMatchObject({
      visit_moment: '2026-01-16T10:00:00-05:00',
      deployment: ACTIVE,
    });
  });

  it('takes only a missed revision on an ended deployment', async () => {
    const api = deploymentsApi().endedOn(ACTIVE, '2026-10-01T15:00:00Z');
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Añadir una visita');

    await user.click(within(dialog).getByRole('combobox', { name: /Acción/ }));

    expect((await screen.findAllByRole('option')).map((item) => item.textContent)).toEqual([
      'Revisión de cámara',
    ]);
    await user.keyboard('{Escape}');
    expect(within(dialog).getByText(/la revisión queda en su historia/)).toBeVisible();
  });

  it('says that a registered visit saves nothing (E15)', async () => {
    const api = deploymentsApi().answer(
      '/field_register/add_visit_by_hand',
      conflict<'/field_register/add_visit_by_hand'>('VisitAlreadyRegistered'),
    );
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Añadir una visita');
    write(dialog, 'Fecha y hora', '2026-05-06T10:00');

    await press(user, dialog, 'Anotar la visita');

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(/ya está registrada/);
  });

  it('asks for the camera of a swap and names the state of one that cannot go out (E1)', async () => {
    const api = deploymentsApi()
      .answer(
        '/field_register/add_visit_by_hand',
        conflict<'/field_register/add_visit_by_hand'>('CameraNotAvailable'),
      )
      .answer(
        '/field_register/get_camera_status',
        done({ camera: CAMERA.r205, state: 'Deployed', station: 'ST03', since: '2026-05-15' }),
      );
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Añadir una visita');
    write(dialog, 'Fecha y hora', '2026-06-16T10:00');
    await choose(user, dialog, /Acción/, 'Cambio de cámara');
    await press(user, dialog, 'Anotar la visita');
    expect(within(dialog).getByText('Elige la cámara que trae el equipo.')).toBeVisible();

    await choose(user, dialog, /La cámara que trae/, 'RIV 205');
    await press(user, dialog, 'Anotar la visita');

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      'RIV 205 está Desplegada en ST03 desde el 15 may 2026.',
    );
    expect(inputsOf(api, '/field_register/add_visit_by_hand')[0]?.['visit']).toMatchObject({
      action: 'swap',
      camera_brought: CAMERA.r205,
    });
  });

  it('takes a new station for a relocation, with its coordinates', async () => {
    const { api, user } = await arrange();
    const dialog = await openAct(user, 'Añadir una visita');
    write(dialog, 'Fecha y hora', '2026-06-16T10:00');
    await choose(user, dialog, /Acción/, 'Reubicación');
    await press(user, dialog, 'Anotar la visita');
    expect(within(dialog).getByText('Elige la estación nueva.')).toBeVisible();
    await choose(user, dialog, /Estación nueva/, 'Una que no está en la lista');
    write(dialog, 'Código de la estación', 'ST30');
    write(dialog, 'Nombre del lugar', 'Loma');
    write(dialog, 'Latitud', '-0,45');
    await press(user, dialog, 'Anotar la visita');
    expect(within(dialog).getByText(/las dos coordenadas/)).toBeVisible();

    write(dialog, 'Longitud', '-78,55');
    await press(user, dialog, 'Anotar la visita');

    await gone();
    expect(inputsOf(api, '/field_register/add_visit_by_hand')[0]?.['visit']).toMatchObject({
      station: null,
      new_station: {
        code: 'ST30',
        location_name: 'Loma',
        coordinates: { latitude: -0.45, longitude: -78.55 },
      },
    });
  });
});

describe('UC-13 E15: a visit that is registered or waits in Epicollect', WALK, () => {
  const COLLEAGUE = '10000000-0000-4000-8000-000000000002';

  type Found = Partial<Schemas['ExistingRegistration']>;

  const holding = (found: Found, api: DeploymentsCore = deploymentsApi()): DeploymentsCore =>
    api.answer(
      '/field_register/get_existing_registration',
      done({
        registered_visit: null,
        registered_by: null,
        registered_at: null,
        entry_not_registered: null,
        ...found,
      }),
    );

  const added = (api: DeploymentsCore) => inputsOf(api, '/field_register/add_visit_by_hand');

  async function typeVisit(user: UserEvent, moment = '2026-06-16T10:00'): Promise<HTMLElement> {
    const dialog = await openAct(user, 'Añadir una visita');
    write(dialog, 'Fecha y hora', moment);
    return dialog;
  }

  it('asks with the camera, the station, the day as typed and the action', async () => {
    const { api, user } = await arrange();
    const dialog = await typeVisit(user, '2026-06-16T21:00');
    await choose(user, dialog, /Acción/, 'Retiro de cámara');

    await press(user, dialog, 'Anotar la visita');

    await gone();
    expect(inputsOf(api, '/field_register/get_existing_registration')).toEqual([
      {
        coordinator: MEMBER,
        camera: CAMERA.r202,
        station: STATION.st04,
        day: '2026-06-16',
        action: 'retrieval',
      },
    ]);
    expect(added(api)).toHaveLength(1);
    // PACHA did look the visit up, so no notice says that it could not.
    expect(screen.queryAllByText(/no pudo buscar en Epicollect/)).toEqual([]);
  });

  it('asks about a relocation at the new station, and offers its entry there', async () => {
    const api = holding({ entry_not_registered: 'e-1' });
    const { user } = await arrange(api);
    const dialog = await typeVisit(user);
    await choose(user, dialog, /Acción/, 'Reubicación');
    await choose(user, dialog, /Estación nueva/, 'ST03');

    await press(user, dialog, 'Anotar la visita');

    expect(
      await screen.findByRole('dialog', { name: 'Esta visita ya está en Epicollect' }),
    ).toHaveAccessibleDescription(/una reubicación de RIV 202 en Mirador alto el 16 jun 2026/);
    expect(inputsOf(api, '/field_register/get_existing_registration')).toMatchObject([
      { station: STATION.st03, action: 'relocation' },
    ]);
    expect(added(api)).toEqual([]);
  });

  it('asks nothing about a relocation to a new station, which holds no visit', async () => {
    const api = holding({ entry_not_registered: 'e-1' });
    const { user } = await arrange(api);
    const dialog = await typeVisit(user);
    await choose(user, dialog, /Acción/, 'Reubicación');
    await choose(user, dialog, /Estación nueva/, 'Una que no está en la lista');
    write(dialog, 'Código de la estación', 'ST30');
    write(dialog, 'Nombre del lugar', 'Loma');
    write(dialog, 'Latitud', '-0,45');
    write(dialog, 'Longitud', '-78,55');

    await press(user, dialog, 'Anotar la visita');

    await gone();
    expect(inputsOf(api, '/field_register/get_existing_registration')).toEqual([]);
    expect(added(api)).toHaveLength(1);
  });

  it('offers the entry that waits, and opens the import from the day of the visit', async () => {
    const onRegisterEntry = vi.fn();
    const api = holding({ entry_not_registered: 'e-1' });
    const { user } = await arrange(api, { onRegisterEntry });
    await acts();
    // The list of stations does not arrive, so the offer names the deployment's own station.
    api.hold('/field_register/list_deployments');
    await press(user, await typeVisit(user), 'Anotar la visita');
    const offer = await screen.findByRole('dialog', { name: 'Esta visita ya está en Epicollect' });
    expect(offer).toHaveAccessibleDescription(
      'Una entrada de Epicollect que aún no registraste tiene una revisión de RIV 202 en Quebrada seca el 16 jun 2026. ¿Quieres registrar esa entrada en su lugar?',
    );

    await press(user, offer, 'Registrar la entrada');

    await gone();
    expect(onRegisterEntry).toHaveBeenCalledExactlyOnceWith('2026-06-16');
    expect(added(api)).toEqual([]);
  });

  it('brings back what she typed with «Corregir», and saves the corrected visit', async () => {
    const api = holding({ entry_not_registered: 'e-1' });
    const { user } = await arrange(api);
    const dialog = await typeVisit(user);
    write(dialog, 'Tarjeta retirada', 'ST04_R4');
    await press(user, dialog, 'Anotar la visita');
    await press(user, await screen.findByRole('dialog', { name: /en Epicollect/ }), 'Corregir');

    const form = screen.getByRole('dialog', { name: 'Añadir una visita' });
    expect(within(form).getByLabelText('Fecha y hora')).toHaveValue('2026-06-16T10:00');
    expect(within(form).getByLabelText('Tarjeta retirada')).toHaveValue('ST04_R4');
    expect(added(api)).toEqual([]);
    holding({}, api);
    write(form, 'Fecha y hora', '2026-06-17T10:00');
    await press(user, form, 'Anotar la visita');

    await gone();
    expect(added(api)).toMatchObject([{ visit: { moment: '2026-06-17T10:00:00-05:00' } }]);
  });

  it('corrects at Escape too, and then gives the focus back to the button of the visit', async () => {
    const { user } = await arrange(holding({ entry_not_registered: 'e-1' }));
    await press(user, await typeVisit(user), 'Anotar la visita');
    await screen.findByRole('dialog', { name: /en Epicollect/ });
    await user.keyboard('{Escape}');

    await press(user, screen.getByRole('dialog', { name: 'Añadir una visita' }), 'Cancelar');

    await waitFor(async () => {
      expect(within(await acts()).getByRole('button', { name: 'Añadir una visita' })).toHaveFocus();
    });
  });

  it.each([
    ['a colleague', COLLEAGUE, 'Nora la registró el 16 jun 2026, 10:10.'],
    ['herself', MEMBER, 'La registraste tú el 16 jun 2026, 10:10.'],
    ['a visit typed by hand', null, 'Se escribió a mano.'],
  ])('saves nothing and says who registered the visit: %s', async (_, by, words) => {
    const api = holding({
      registered_visit: DEPLOYMENT.d0401,
      registered_by: by,
      registered_at: by === null ? null : '2026-06-16T15:10:00Z',
      // A registered visit counts first, although an entry that waits holds it too.
      entry_not_registered: 'e-1',
    }).answer(
      '/synchronisation/get_person',
      done({ display_name: 'Nora', full_name: 'Nora Salcedo' } as never),
    );
    const { user } = await arrange(api);
    const dialog = await typeVisit(user);

    await press(user, dialog, 'Anotar la visita');

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      `Esa visita ya está registrada: la misma acción, con la misma cámara, en la misma estación y el mismo día. ${words}`,
    );
    expect(added(api)).toEqual([]);
  });

  it('saves when Epicollect cannot be asked, and says so', async () => {
    const api = deploymentsApi().answer('/field_register/get_existing_registration', {
      outcome: CallOutcome.Refused,
      refusal: { status: 503, body: { exception: 'EpicollectRefused' } },
    } as never);
    const { user } = await arrange(api);

    await press(user, await typeVisit(user), 'Anotar la visita');

    await gone();
    expect(added(api)).toHaveLength(1);
    expect(
      await screen.findAllByText(
        /no pudo buscar en Epicollect si una entrada ya tiene esta visita/,
      ),
    ).not.toEqual([]);
  });

  it('saves nothing when the question fails otherwise, and says why', async () => {
    const api = deploymentsApi().answer('/field_register/get_existing_registration', {
      outcome: CallOutcome.CoreUnavailable,
    });
    const { user } = await arrange(api);
    const dialog = await typeVisit(user);

    await press(user, dialog, 'Anotar la visita');

    expect(await within(dialog).findByRole('alert')).toHaveTextContent('PACHA todavía no responde');
    expect(added(api)).toEqual([]);
  });
});

describe('UC-13 Delete, E3 and V17', WALK, () => {
  const replaced = {
    deployment: DEPLOYMENT.d0302,
    camera: CAMERA.r201,
    code: 'ST03 CAM 201',
    station: STATION.st04,
    end: '2026-05-15T14:00:00Z',
  } as unknown as DeploymentSummary;

  it('warns what stops counting before it deletes, and names the batches', async () => {
    const api = deploymentsApi().answer(
      '/field_register/get_deployment_deletion_warning',
      done({
        photo_count: 1200,
        video_count: 30,
        answer_count: 2460,
        open_batch_holds: [
          { batch: 'B26-1', sequence_count: 21 },
          { batch: 'B26-2', sequence_count: 14 },
        ],
      }),
    );
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Borrar');

    expect(await within(dialog).findByText(/1.230 fotos y videos/)).toBeVisible();
    expect(within(dialog).getByText(/B26-1 y B26-2 tienen 21 y 14/)).toBeVisible();
    await press(user, dialog, 'Borrar igual');

    await gone();
    expect(inputsOf(api, '/field_register/delete_deployment')).toEqual([
      expect.objectContaining({ warning_confirmed: true, reopen_replaced_deployment: false }),
    ]);
  });

  it('reads the warning again when media arrived before she confirmed', async () => {
    const withOffer = (core: DeploymentsCore, offer_available: boolean): DeploymentsCore =>
      core.answer(
        '/field_register/get_reopen_offer',
        done({ offer_available, replaced_deployment: replaced, replaced_camera_status: null }),
      );
    const api = withOffer(deploymentsApi(), true).answer(
      '/field_register/delete_deployment',
      conflict<'/field_register/delete_deployment'>('WarningNotConfirmed'),
    );
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Borrar');
    await user.click(await within(dialog).findByRole('checkbox'));
    // What arrived also withdraws the reopening that she had ticked.
    withOffer(api, false);

    await press(user, dialog, 'Borrar');
    await waitFor(() => {
      expect(inputsOf(api, '/field_register/get_deployment_deletion_warning')).toHaveLength(2);
      expect(within(dialog).queryByText('Leyendo…')).toBeNull();
    });
    api.answer('/field_register/delete_deployment', done(undefined as never));
    await press(user, dialog, 'Borrar');

    await gone();
    expect(inputsOf(api, '/field_register/delete_deployment')).toEqual([
      expect.objectContaining({ warning_confirmed: false, reopen_replaced_deployment: true }),
      expect.objectContaining({ reopen_replaced_deployment: false }),
    ]);
  });

  it('offers to reopen the deployment that this one replaced', async () => {
    const api = deploymentsApi().answer(
      '/field_register/get_reopen_offer',
      done({ offer_available: true, replaced_deployment: replaced, replaced_camera_status: null }),
    );
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Borrar');

    await user.click(
      await within(dialog).findByRole('checkbox', { name: /ST03 CAM 201 de RIV 201/ }),
    );
    await press(user, dialog, 'Borrar');

    await gone();
    expect(inputsOf(api, '/field_register/delete_deployment')[0]).toMatchObject({
      reopen_replaced_deployment: true,
    });
  });

  const offering = (
    state: 'Registered' | 'Deployed',
    of: DeploymentSummary = replaced,
  ): DeploymentsCore =>
    deploymentsApi().answer(
      '/field_register/get_reopen_offer',
      done({
        offer_available: false,
        replaced_deployment: of,
        replaced_camera_status: {
          camera: CAMERA.r201,
          state,
          station: state === 'Deployed' ? 'ST03' : null,
          since: null,
        },
      }),
    );

  it.each([
    ['Registered', 'RIV 201 está Registrada. Por eso PACHA no ofrece reabrir'],
    ['Deployed', 'RIV 201 está Desplegada en ST03. Por eso PACHA no ofrece reabrir'],
  ] as const)('says the state of a %s camera when it offers no reopening', async (state, text) => {
    const { user } = await arrange(offering(state));
    const dialog = await openAct(user, 'Borrar');

    expect(await within(dialog).findByText(new RegExp(text))).toBeVisible();
    expect(within(dialog).queryByRole('checkbox')).toBeNull();
  });

  it.each([
    ['another station', offering('Deployed', { ...replaced, station: STATION.st03 })],
    [
      'media of its own',
      offering('Deployed').answer(
        '/field_register/get_deployment_deletion_warning',
        done({ photo_count: 1, video_count: 0, answer_count: 0, open_batch_holds: [] }),
      ),
    ],
  ])('says nothing of a reopening for a deployment with %s', async (_why, api) => {
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Borrar');

    await within(dialog).findByText(/Restaurarlo|restaurarlo/);

    expect(within(dialog).queryByText(/no ofrece reabrir/)).toBeNull();
  });

  it('says why a refused deletion did not go through', async () => {
    const api = deploymentsApi().answer(
      '/field_register/delete_deployment',
      conflict<'/field_register/delete_deployment'>('DeploymentEditedMeanwhile'),
    );
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Borrar');
    await within(dialog).findByText(/Sale de las listas/);

    await press(user, dialog, 'Borrar');

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(/Otra persona cambió/);
  });

  it('shows the first deployment of the list once the chosen one is deleted', async () => {
    const { user } = await arrange();
    const dialog = await openAct(user, 'Borrar');
    await within(dialog).findByText(/Sale de las listas/);

    await press(user, dialog, 'Borrar');

    await gone();
    expect(await screen.findByRole('heading', { level: 2, name: /Mirador alto/ })).toBeVisible();
    // For a moment the toast writes its text twice: on the screen and for the screen reader.
    expect(screen.getAllByText(/PACHA borró ST04 · RIV 202/)[0]).toBeVisible();
  });

  it('offers no undo on a deployment that no restore brought back', async () => {
    const { api } = await arrange();

    await acts();
    await waitFor(() => {
      expect(inputsOf(api, '/field_register/get_restore_outcome')).not.toEqual([]);
    });

    expect(screen.queryByRole('button', { name: 'Deshacer la restauración' })).toBeNull();
  });
});

describe('UC-13 V5 to V12: the card that was lost', WALK, () => {
  it('records the problem of the chosen card with its reason (V12)', async () => {
    const { api, user } = await arrange();
    const dialog = await openAct(user, 'Tarjeta perdida o ilegible');
    await press(user, dialog, 'Registrar');
    expect(within(dialog).getByText('Elige la tarjeta.')).toBeVisible();
    await choose(user, dialog, /La tarjeta/, /Salió el 2 jul 2026/);
    await press(user, dialog, 'Registrar');
    expect(within(dialog).getByText('Escribe el motivo.')).toBeVisible();

    write(dialog, 'Motivo', ' No abre ');
    await press(user, dialog, 'Registrar');

    await gone();
    expect(inputsOf(api, '/media/record_card_problem')).toEqual([
      expect.objectContaining({ problem: 'unreadable', reason: 'No abre' }),
    ]);
  });

  it('sends the card that she chose, as lost', async () => {
    const api = deploymentsApi();
    const read = await api.call('/field_register/get_deployment', {
      deployment: ACTIVE,
      member: MEMBER,
    });
    const taken =
      read.outcome === 'done'
        ? read.answer.visits.find((visit) => visit.cards_out.length > 0)
        : undefined;
    if (read.outcome !== 'done' || taken === undefined) {
      throw new Error('the fixture holds a deployment with a card taken out');
    }
    const later = 'cccccccc-0000-4111-8222-000000000099';
    api.answer(
      '/field_register/get_deployment',
      done({
        ...read.answer,
        visits: [
          ...read.answer.visits,
          { ...taken, visit: later, moment: '2026-08-10T15:00:00Z', cards_out: [later] },
        ],
      }),
    );
    const { user } = await arrange(api);
    const dialog = await openAct(user, 'Tarjeta perdida o ilegible');
    await choose(user, dialog, /La tarjeta/, /Salió el 10 ago 2026/);
    await user.click(within(dialog).getByRole('radio', { name: 'Se perdió' }));
    write(dialog, 'Motivo', 'Se cayó');

    await press(user, dialog, 'Registrar');

    await gone();
    expect(inputsOf(api, '/media/record_card_problem')[0]).toMatchObject({
      card: later,
      problem: 'lost',
    });
  });
});

describe('UC-13 V10 and E13: restoring a deleted deployment', WALK, () => {
  const deleted = {
    deployment: DEPLOYMENT.d0302,
    camera: CAMERA.r201,
    code: 'ST03 CAM 201',
    end: null,
    place: { code: 'ST03' },
    start: '2026-05-15T15:00:00Z',
  } as unknown as DeploymentSummary;

  const coreWith = (needsFix: boolean): DeploymentsCore =>
    deploymentsApi()
      .answer(
        '/field_register/list_deleted_deployments',
        done([{ deployment: deleted, needs_fix: needsFix }]),
      )
      .answer(
        '/field_register/get_restore_outcome',
        done({
          deployment: {
            deployment: DEPLOYMENT.d0302,
            camera: CAMERA.r201,
            end: '2026-10-06T20:00:00Z',
            media_count: 1884,
            trap_nights: 271,
          } as never,
          undo_available: true,
          undo_blocked_by: [],
          undo_changes: [
            'deleted_again',
            'end_returns_open',
            'end_returns:2026-10-06',
            'code_returns:ST03 A',
            'unheard_of',
          ],
        }),
      );

  async function openRestore(user: UserEvent): Promise<HTMLElement> {
    await user.click(await screen.findByRole('button', { name: 'Ver borrados' }));
    await user.click(await screen.findByRole('button', { name: 'Restaurar ST03 · RIV 201' }));
    return screen.findByRole('dialog');
  }

  it('restores without fixes, says what counts again and offers the undo', async () => {
    const api = coreWith(false).answer(
      '/field_register/get_camera_status',
      done({ camera: CAMERA.r201, state: 'Deployed', station: 'ST04', since: '2026-10-10' }),
    );
    const { user } = await arrange(api);
    const dialog = await openRestore(user);

    await press(user, dialog, 'Restaurar');

    await gone();
    expect(inputsOf(api, '/field_register/restore_deployment')).toEqual([
      expect.objectContaining({ deployment: DEPLOYMENT.d0302, fixes: null }),
    ]);
    expect(screen.getByText(/Sus 1.884 medios/)).toBeVisible();
    // The core stores the end in UTC, and the banner writes it at the place's offset (QA-7).
    expect(screen.getByText('Termina el 6 oct 2026, 15:00.')).toBeVisible();
    expect(screen.getByText('Noches-cámara: 271 hasta el 6 oct 2026.')).toBeVisible();
    expect(
      screen.getByText('Cámara RIV 201: Desplegada en ST04 desde el 10 oct 2026.'),
    ).toBeVisible();
    await user.click(screen.getByRole('button', { name: 'Deshacer' }));
    const undo = await screen.findByRole('dialog');
    expect(await within(undo).findByText('Vuelve a quedar sin fin.')).toBeVisible();
    expect(within(undo).getByText('Recupera el identificador ST03 A.')).toBeVisible();
    expect(within(undo).getByText('Recupera el fin del 6 oct 2026.')).toBeVisible();
    expect(within(undo).getByText(/no sabe nombrar/)).toBeVisible();
    expect(within(undo).queryByText(/unheard_of/)).toBeNull();
    api.answer(
      '/field_register/undo_deployment_restore',
      conflict<'/field_register/undo_deployment_restore'>('RestoreUndoBlocked'),
    );
    await press(user, undo, 'Deshacer la restauración');
    expect(await within(undo).findByRole('alert')).toHaveTextContent(/ya no se puede deshacer/);
    api.answer('/field_register/undo_deployment_restore', done(undefined as never));
    await press(user, undo, 'Deshacer la restauración');
    await gone();
    expect(inputsOf(api, '/field_register/undo_deployment_restore')).toHaveLength(2);
    expect(screen.queryByText(/restaurado\. Resultado/)).toBeNull();
  });

  it('draws no undo in the banner when something already depends on the restore', async () => {
    const api = coreWith(false).answer(
      '/field_register/get_restore_outcome',
      done({
        deployment: { end: null, media_count: 1, trap_nights: 3, camera: CAMERA.r201 } as never,
        undo_available: false,
        undo_blocked_by: ['PeriodWithoutWorkRecorded'],
        undo_changes: ['deleted_again'],
      }),
    );
    const { user } = await arrange(api);
    const dialog = await openRestore(user);

    await press(user, dialog, 'Restaurar');

    expect(await screen.findByText(/Activo como estaba/)).toBeVisible();
    expect(screen.getByText(/^Su medio y sus observaciones/)).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Deshacer' })).toBeNull();
    expect(
      await screen.findByRole('heading', { level: 2, name: /ST03 · Mirador alto/ }),
    ).toBeVisible();
    // A later act replaces the banner of the restore.
    const period = await openAct(user, 'Periodo sin trabajar');
    write(period, /Hábitat del sitio/, 'bosque');
    await press(user, period, 'Registrar');
    await gone();
    expect(screen.queryByText(/Activo como estaba/)).toBeNull();
  });

  it('says what blocks the undo and offers no confirmation', async () => {
    const api = deploymentsApi().answer(
      '/field_register/get_restore_outcome',
      done({
        deployment: {} as never,
        undo_available: false,
        undo_blocked_by: ['PeriodWithoutWorkRecorded'],
        undo_changes: ['deleted_again'],
      }),
    );
    const { user } = await arrange(api);

    const dialog = await openAct(user, 'Deshacer la restauración');

    expect(await within(dialog).findByText(/Un registro posterior depende/)).toBeVisible();
    expect(within(dialog).queryByRole('button', { name: 'Deshacer la restauración' })).toBeNull();
  });

  const unavailable = {
    kind: 'CameraUnavailable',
    camera_status: {
      camera: CAMERA.r201,
      state: 'Deployed',
      station: 'ST04',
      since: '2026-10-10',
    },
    conflicting_deployment: null,
    proposed_fix: {
      ended_at: '2026-10-06T20:00:00Z',
      new_readable_code: null,
      retrieval_result: null,
    },
  } as const;

  it('proposes an end at the place time and restores with what she types (E13)', async () => {
    const api = coreWith(true)
      .answer('/field_register/list_deployment_restore_conflicts', done([unavailable]))
      .answer(
        '/media/get_media_time_bounds',
        done({
          first_medium_time: null,
          last_confirmed_medium_time: '2026-08-20T11:15:00Z',
          card: 'ST03_R4',
        }),
      );
    const { user } = await arrange(api);
    const dialog = await openRestore(user);
    expect(
      await within(dialog).findByText(/Desplegada en ST04 desde el 10 oct 2026/),
    ).toBeVisible();
    expect(within(dialog).getByText(/terminarlo el 6 oct 2026, 15:00/)).toBeVisible();
    expect(within(dialog).getByText(/del 20 ago 2026, 06:15 al 6 oct 2026, 15:00/)).toBeVisible();
    const end = within(dialog).getByLabelText('Fin de ST03 · RIV 201');
    expect(end).toHaveValue('2026-10-06T15:00');
    fireEvent.change(end, { target: { value: '2026-10-06T14:00' } });
    await user.click(within(dialog).getByRole('radio', { name: 'Retiro con falla' }));
    api.answer(
      '/field_register/restore_deployment',
      conflict<'/field_register/restore_deployment'>('WarningNotConfirmed'),
    );
    await press(user, dialog, 'Restaurar y terminarlo');
    expect(await within(dialog).findByText(/pide que confirmes/)).toBeVisible();
    api.answer('/field_register/restore_deployment', done(undefined as never));

    await press(user, dialog, 'Restaurar y terminarlo');

    await gone();
    expect(inputsOf(api, '/field_register/restore_deployment').at(-1)?.['fixes']).toEqual({
      ended_at: '2026-10-06T14:00:00-05:00',
      retrieval_result: 'RetrievedFailed',
      new_readable_code: null,
    });
  });

  it('reads the conflicts after a refusal that the list did not foresee', async () => {
    const api = coreWith(false)
      .answer(
        '/field_register/restore_deployment',
        conflict<'/field_register/restore_deployment'>('RestoreConflictUnresolved'),
      )
      .answer(
        '/field_register/list_deployment_restore_conflicts',
        done([
          {
            kind: 'PeriodOverlap',
            camera_status: null,
            conflicting_deployment: {
              code: 'ST04 B',
              start: '2026-10-10T14:15:00Z',
            } as unknown as DeploymentSummary,
            proposed_fix: unavailable.proposed_fix,
          },
        ]),
      );
    const { user } = await arrange(api);
    const dialog = await openRestore(user);

    await press(user, dialog, 'Restaurar');

    expect(
      await within(dialog).findByText(/Se cruza con ST04 B, que empieza el 10 oct 2026, 09:15\./),
    ).toBeVisible();
    expect(within(dialog).getByRole('button', { name: 'Restaurar y terminarlo' })).toBeVisible();
    expect(within(dialog).getByRole('alert')).toHaveTextContent(/Revisa los arreglos/);
    expect(within(dialog).getByText(/Desde que se borró/)).toBeVisible();
    // Without a confirmed photo, the end can go back as far as the start.
    expect(within(dialog).getByText(/del 15 may 2026, 10:00 al 6 oct 2026, 15:00/)).toBeVisible();
  });

  it('accepts another identifier, and restores nothing when no fix exists', async () => {
    const taken = (proposed: string | null) =>
      done<'/field_register/list_deployment_restore_conflicts'>([
        {
          kind: 'IdentifierTaken',
          camera_status: null,
          conflicting_deployment: null,
          proposed_fix:
            proposed === null
              ? null
              : { ended_at: null, new_readable_code: proposed, retrieval_result: null },
        },
      ]);
    const api = coreWith(true).answer(
      '/field_register/list_deployment_restore_conflicts',
      taken('ST03 B'),
    );
    const { user } = await arrange(api);
    const dialog = await openRestore(user);
    await within(dialog).findByText(/usar el identificador ST03 B/);
    write(dialog, 'Identificador nuevo', ' ');
    await press(user, dialog, 'Restaurar');
    expect(within(dialog).getByText('Escribe el identificador nuevo.')).toBeVisible();
    write(dialog, 'Identificador nuevo', 'ST03 C');

    await press(user, dialog, 'Restaurar');

    await gone();
    expect(inputsOf(api, '/field_register/restore_deployment')[0]?.['fixes']).toMatchObject({
      new_readable_code: 'ST03 C',
      ended_at: null,
    });

    api.answer('/field_register/list_deployment_restore_conflicts', taken(null));
    await user.click(await screen.findByRole('button', { name: 'Restaurar ST03 · RIV 201' }));
    const blocked = await screen.findByRole('dialog');
    expect(await within(blocked).findByText(/no tiene arreglo/)).toBeVisible();
    expect(within(blocked).queryByRole('button', { name: /^Restaurar/ })).toBeNull();
    fireEvent.submit(blocked.querySelector('form') ?? blocked);
    expect(inputsOf(api, '/field_register/restore_deployment')).toHaveLength(1);
  });
});
