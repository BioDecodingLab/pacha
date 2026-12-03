/**
 * Component tests of the cameras screen against a fake core, one group per flow of UC-12.
 */

import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';

import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import type { OperationPath } from '../../api/local-api.ts';
import { Cameras, type CamerasProps } from './Cameras.tsx';
import { CameraAccess } from './camera-view.ts';
import {
  CAMERAS,
  type CamerasCore,
  camerasApi,
  checkedTwice,
  conflict,
  DELETED,
  done,
  DRAFTS_205,
  DRAFTS_210,
  historyOf,
  IDS,
  MEMBER,
  PROFILE_205,
  PROFILE_210,
  READER_205,
  REFUSAL_205,
  REPAIRED_AGAIN,
  TODAY,
  UNDO_205,
  UNDO_210,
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

function arrange(api: CamerasCore = camerasApi(), props: Partial<CamerasProps> = {}): CamerasCore {
  render(
    <LocalApiProvider api={api}>
      <Cameras member={MEMBER} access={CameraAccess.Coordinator} today={TODAY} {...props} />
    </LocalApiProvider>,
  );
  return api;
}

function inputsOf(api: CamerasCore, path: OperationPath): unknown[] {
  return api.calls.filter((call) => call.path === path).map((call) => call.input);
}

async function openDialog(name: string): Promise<HTMLElement> {
  await userEvent.click(await screen.findByRole('button', { name }));
  return screen.findByRole('dialog');
}

// The value of one of the history's facts, such as «Estado»; the list's headers are no `dt`.
function factOf(label: string): Element | null {
  return screen.getByText(label, { selector: 'dt' }).nextElementSibling;
}

// RIV 209's events: registered, then not found on 2 June.
const LOST_DRAFTS = [
  ...DRAFTS_205.slice(0, 1),
  { kind: 'not found at a visit' as const, date: '2026-06-02' },
];

// RIV 209, not found on 2 June at the end of its second deployment, which stood at another
// station than its first, so «Dónde» shows which deployment it names.
const LOST_209 = {
  ...PROFILE_205,
  identifier: 'RIV 209',
  state: 'Lost' as const,
  events: historyOf(LOST_DRAFTS),
  deployments: PROFILE_205.deployments.map((deployment, index) =>
    index === 0
      ? {
          ...deployment,
          code: 'RIV04',
          place: {
            code: 'RIV04',
            location_name: 'Bosque nuboso',
            exact_coordinates: null,
            generalised_position: null,
            habitat: null,
            height: null,
            height_band: null,
          },
        }
      : deployment,
  ),
};

// Each test renders the whole screen, and most walk its dialogs through user-event. Under the
// node's parallel checks, the register walk took 5.1 s against vitest's default limit of 5 s.
// Vitest then started the next test while the cut walk still typed, and its keys broke that test
// too. These tests get 20 s, as the founding and survey walks do; a walk that hangs still fails
// (D-1119).
const WALK = { timeout: 20_000 };

describe('the list and a camera (UC-12 Listing, Retrieve)', WALK, () => {
  it('counts the cameras by state and shows the first camera history', async () => {
    arrange();

    expect(await screen.findByText('8 cámaras · 4 desplegadas')).toBeVisible();
    const stats = screen.getByRole('region', { name: 'Estados de las cámaras' });
    expect(within(stats).getByText('Dañada 1')).toBeVisible();
    expect(within(stats).getByText('Perdida 1')).toBeVisible();
    expect(within(stats).getByText('Desplegadas 4')).toBeVisible();
    expect(within(stats).getByText('De baja 0')).toBeVisible();
    expect(await screen.findByRole('heading', { name: 'RIV 201', level: 2 })).toBeVisible();
    expect(screen.getByText('RIV03 · Sendero norte')).toBeVisible();
    expect(screen.getByText('RIV03 · Sendero norte, desde el 15 may 2026')).toBeVisible();
  });

  it('dates a Deployed camera from its deployment, since no event deploys it', async () => {
    arrange();

    expect(await screen.findByText('Desplegada desde el 15 may 2026')).toBeVisible();
    expect(screen.queryByText('Desplegada desde el 3 oct 2024')).toBeNull();
  });

  it('lists each deployment start among the events, and the registration without an arrow', async () => {
    arrange(undefined, { selected: IDS.r205 });

    const events = await screen.findByRole('list', { name: 'Eventos' });
    expect(within(events).getByText('Retiro con falla → Dañada')).toBeVisible();
    expect(within(events).getAllByText('Desplegada en RIV07 · Pajonal alto')).toHaveLength(2);
    expect(within(events).getByText('Registrada')).toBeVisible();
    expect(within(events).queryByText(/Registrada →/)).toBeNull();
  });

  it('writes where a Faulty camera stands as the event that left it so (frame 693:95465)', async () => {
    arrange(undefined, { selected: IDS.r205 });

    expect(await screen.findByText('Dañada desde el 2 jun 2026')).toBeVisible();
    expect(screen.getByText('retiro con falla el 2 jun 2026')).toBeVisible();
    expect(screen.queryByText('dañada desde el 2 jun 2026')).toBeNull();
  });

  it('writes the place of the latest deployment, where a Lost camera went missing (frame 691:94529)', async () => {
    arrange(camerasApi().answerFor('/field_register/get_camera', IDS.r209, done(LOST_209)), {
      selected: IDS.r209,
    });

    expect(await screen.findByText('Perdida desde el 2 jun 2026')).toBeVisible();
    expect(screen.getByText('RIV07 · Pajonal alto, no estaba el 2 jun 2026')).toBeVisible();
    expect(screen.queryByText(/RIV04 · Bosque nuboso, no estaba/)).toBeNull();
  });

  it('dates the state from the retrieval after two undos in a row, and names each undone event (V5)', async () => {
    // Retrieved with a failure on 2 June, repaired on 10 June, failed a check on 12 June, then
    // the check undone on 15 June and the repair on 16 June: Faulty since 2 June.
    const undone = {
      ...PROFILE_205,
      events: historyOf([
        ...DRAFTS_205,
        { kind: 'repaired', date: '2026-06-10' },
        { kind: 'fails a check before going out', date: '2026-06-12' },
        { kind: 'correction', date: '2026-06-15', undoes: 3 },
        { kind: 'correction', date: '2026-06-16', undoes: 2 },
      ]),
    };
    arrange(camerasApi().answerFor('/field_register/get_camera', IDS.r205, done(undone)), {
      selected: IDS.r205,
    });

    const events = await screen.findByRole('list', { name: 'Eventos' });
    expect(
      within(events).getByText('Deshizo "Falla en la revisión" del 12 jun 2026'),
    ).toBeVisible();
    expect(within(events).getByText('Deshizo "Reparada" del 10 jun 2026')).toBeVisible();
    expect(within(events).queryByText('Corrección')).toBeNull();
    expect(factOf('Estado')).toHaveTextContent(/^Dañada desde el 2 jun 2026$/);
    expect(factOf('Dónde')).toHaveTextContent(/^retiro con falla el 2 jun 2026$/);
  });

  it('dates a repair recorded again on an earlier day, not the undone one after it (E4)', async () => {
    const repaired = { ...PROFILE_205, state: 'Registered' as const, events: REPAIRED_AGAIN };
    arrange(camerasApi().answerFor('/field_register/get_camera', IDS.r205, done(repaired)), {
      selected: IDS.r205,
    });

    expect(await screen.findByText('Deshizo "Reparada" del 10 jun 2026')).toBeVisible();
    expect(factOf('Estado')).toHaveTextContent(/^Registrada desde el 5 jun 2026$/);
    expect(factOf('Dónde')).toHaveTextContent(/^lista para desplegar$/);
  });

  it.each([
    { undone: 4 as const, day: '11 jun 2026', other: '12 jun 2026' },
    { undone: 3 as const, day: '12 jun 2026', other: '11 jun 2026' },
  ])(
    'dates a Faulty camera from the check of $day that stands, whichever check sorts last (E4)',
    async ({ undone, day, other }) => {
      const checked = { ...PROFILE_205, events: checkedTwice(undone) };
      arrange(camerasApi().answerFor('/field_register/get_camera', IDS.r205, done(checked)), {
        selected: IDS.r205,
      });

      expect(await screen.findByText(`Deshizo "Falla en la revisión" del ${other}`)).toBeVisible();
      expect(factOf('Estado')).toHaveTextContent(new RegExp(`^Dañada desde el ${day}$`));
      expect(factOf('Dónde')).toHaveTextContent(new RegExp(`^falla en la revisión el ${day}$`));
    },
  );

  it('dates a Lost camera from its loss after two undos, at its latest place (V5)', async () => {
    // Not found on 2 June, recovered on 10 June, failed a check on 12 June, then both undone.
    const undone = {
      ...LOST_209,
      events: historyOf([
        ...LOST_DRAFTS,
        { kind: 'recovered', date: '2026-06-10' },
        { kind: 'fails a check before going out', date: '2026-06-12' },
        { kind: 'correction', date: '2026-06-15', undoes: 3 },
        { kind: 'correction', date: '2026-06-16', undoes: 2 },
      ]),
    };
    arrange(camerasApi().answerFor('/field_register/get_camera', IDS.r209, done(undone)), {
      selected: IDS.r209,
    });

    expect(await screen.findByText('Encontrada → Registrada')).toBeVisible();
    expect(factOf('Estado')).toHaveTextContent(/^Perdida desde el 2 jun 2026$/);
    expect(factOf('Dónde')).toHaveTextContent(/^RIV07 · Pajonal alto, no estaba el 2 jun 2026$/);
  });

  it('writes a Retired camera as «de baja desde», as frame 688:93313 does', async () => {
    const retired = {
      ...PROFILE_205,
      state: 'Retired' as const,
      events: historyOf([...DRAFTS_205, { kind: 'written off', date: TODAY }]),
    };
    arrange(camerasApi().answerFor('/field_register/get_camera', IDS.r205, done(retired)), {
      selected: IDS.r205,
    });

    expect(await screen.findByText('De baja desde el 19 oct 2026')).toBeVisible();
    expect(screen.getByText('de baja desde el 19 oct 2026')).toBeVisible();
  });

  it('pages the list five cameras at a time, as frame 54:4113 does', async () => {
    arrange();

    expect(await screen.findByText('1–5 de 8')).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Ver la historia de RIV 209' })).toBeNull();
    await userEvent.click(screen.getByRole('button', { name: 'Página 2' }));

    expect(screen.getByText('6–8 de 8')).toBeVisible();
    expect(screen.getByRole('button', { name: 'Ver la historia de RIV 209' })).toBeVisible();
  });

  it('opens another camera from the list', async () => {
    const api = arrange();

    await userEvent.click(
      await screen.findByRole('button', { name: 'Ver la historia de RIV 205' }),
    );

    expect(await screen.findByRole('heading', { name: 'RIV 205', level: 2 })).toBeVisible();
    expect(screen.getByText('Retiro con falla → Dañada')).toBeVisible();
    expect(inputsOf(api, '/field_register/get_camera')).toContainEqual({
      member: MEMBER,
      camera: IDS.r205,
    });
  });

  it('shows another role neither the owner nor the comment nor any act (D-635)', async () => {
    const api = camerasApi().answer('/field_register/get_camera', done(READER_205));
    arrange(api, { access: CameraAccess.Reader, selected: IDS.r205 });

    expect(await screen.findByRole('heading', { name: 'RIV 205', level: 2 })).toBeVisible();
    expect(screen.queryByRole('columnheader', { name: 'Dueño' })).toBeNull();
    expect(screen.queryByText('Comentario')).toBeNull();
    expect(screen.queryByRole('button', { name: 'Registrar cámara' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Deshacer el último evento' })).toBeNull();
  });

  it('narrows the list by the typed text', async () => {
    arrange();

    await userEvent.type(
      await screen.findByRole('searchbox', { name: 'Buscar cámara' }),
      'browning',
    );

    expect(screen.getByRole('button', { name: 'Ver la historia de RIV 209' })).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Ver la historia de RIV 201' })).toBeNull();
  });

  it('says so when no core answers, and reads again on request', async () => {
    const api = camerasApi().answer('/field_register/list_cameras', {
      outcome: 'core-unavailable',
    });
    arrange(api);

    expect(await screen.findByText(FAILURE_TEXTS.noCore)).toBeVisible();
    api.answer('/field_register/list_cameras', done([...CAMERAS]));
    await userEvent.click(screen.getByRole('button', { name: 'Volver a intentarlo' }));

    expect(await screen.findByText('8 cámaras · 4 desplegadas')).toBeVisible();
  });
});

describe('register a camera (Create, E1, E6)', WALK, () => {
  it('names the camera that holds the identifier and registers once it is free', async () => {
    const api = camerasApi().answer(
      '/field_register/get_camera_holding_identifier',
      done(CAMERAS[3] ?? null),
    );
    arrange(api);
    const dialog = await openDialog('Registrar cámara');
    const identifier = within(dialog).getByRole('textbox', { name: 'Identificador' });

    await userEvent.type(identifier, 'RIV 205');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Registrar la cámara' }));

    expect(
      await within(dialog).findByText(
        'Ya existe: RIV 205 es la Browning Recon Force Elite HP5, Dañada.',
      ),
    ).toBeVisible();
    expect(inputsOf(api, '/field_register/create_camera')).toEqual([]);
    api.answer('/field_register/get_camera_holding_identifier', done(null));
    await userEvent.clear(identifier);
    await userEvent.type(identifier, 'RIV 214');
    await userEvent.type(
      within(dialog).getByRole('textbox', { name: /Comentario/ }),
      'Comprada en octubre',
    );
    await userEvent.click(within(dialog).getByRole('button', { name: 'Registrar la cámara' }));

    await waitFor(() => {
      expect(inputsOf(api, '/field_register/create_camera')).toEqual([
        {
          coordinator: MEMBER,
          details: {
            identifier: 'RIV 214',
            camera_make: null,
            camera_model: null,
            owner: null,
            serial_number: null,
            comment: 'Comprada en octubre',
          },
        },
      ]);
    });
    expect(await screen.findByText('RIV 214 quedó Registrada.')).toBeVisible();
  });

  it('proposes restoring a deleted camera of the same owner, or keeping its identifier', async () => {
    const offer = DELETED[1];
    if (offer === undefined) {
      throw new Error('The fixtures lost the deleted camera RIV 211.');
    }
    const holder = { ...offer.camera, owner: null };
    const api = camerasApi().answer('/field_register/get_camera_holding_identifier', done(holder));
    arrange(api);
    const dialog = await openDialog('Registrar cámara');

    await userEvent.type(within(dialog).getByRole('textbox', { name: 'Identificador' }), 'RIV 211');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Registrar la cámara' }));
    await userEvent.click(
      await within(dialog).findByRole('button', { name: 'Usar RIV 211 para la nueva' }),
    );
    await userEvent.click(within(dialog).getByRole('button', { name: 'Registrar la cámara' }));

    await waitFor(() => {
      expect(inputsOf(api, '/field_register/create_camera')).toHaveLength(1);
    });
  });

  it('asks which make she means when a new one resembles a recorded one (E6)', async () => {
    const api = camerasApi().answer('/field_register/get_close_recorded_name', done('Reconyx'));
    arrange(api);
    const dialog = await openDialog('Registrar cámara');

    await userEvent.type(within(dialog).getByRole('textbox', { name: 'Identificador' }), 'RIV 217');
    await userEvent.click(within(dialog).getByRole('combobox', { name: /Marca/ }));
    await userEvent.click(await screen.findByRole('option', { name: 'Añadir…' }));
    await userEvent.type(within(dialog).getByRole('textbox', { name: 'Marca nueva' }), 'Reconix');
    await userEvent.tab();
    await userEvent.click(await within(dialog).findByRole('button', { name: 'Usar «Reconyx»' }));
    await userEvent.click(within(dialog).getByRole('button', { name: 'Registrar la cámara' }));

    await waitFor(() => {
      expect(inputsOf(api, '/field_register/create_camera')).toMatchObject([
        { details: { identifier: 'RIV 217', camera_make: 'Reconyx' } },
      ]);
    });
    expect(inputsOf(api, '/field_register/get_close_recorded_name')).toContainEqual({
      coordinator: MEMBER,
      kind: 'Make',
      name: 'Reconix',
    });
  });

  it('shows the camera as it is now when someone changed it meanwhile (E5)', async () => {
    const api = camerasApi().answer(
      '/field_register/update_camera',
      conflict('CameraEditedMeanwhile'),
    );
    arrange(api, { selected: IDS.r205 });
    const dialog = await openDialog('Corregir datos');

    await userEvent.click(within(dialog).getByRole('button', { name: 'Guardar los cambios' }));

    expect(await within(dialog).findByText(/Otra persona cambió RIV 205/)).toBeVisible();
  });
});

describe('record an event (Update, E2, E4, E10)', WALK, () => {
  it('names the events that fit the state and refuses a date outside the allowed ones', async () => {
    const api = arrange(undefined, { selected: IDS.r205 });
    const dialog = await openDialog('Registrar un evento');

    expect(
      await within(dialog).findByText(
        'RIV 205 está Dañada: desde ahí caben «Reparada» y «Dada de baja».',
      ),
    ).toBeVisible();
    expect(within(dialog).getByRole('radio', { name: /Sale de uso/ })).toBeDisabled();
    await userEvent.click(within(dialog).getByRole('radio', { name: /Reparada/ }));
    const date = within(dialog).getByLabelText('Fecha');
    await userEvent.clear(date);
    await userEvent.type(date, '2026-05-20');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Guardar el evento' }));

    expect(within(dialog).getByText(/Las fechas permitidas van del 2 jun 2026/)).toBeVisible();
    expect(inputsOf(api, '/field_register/record_camera_event')).toEqual([]);
    await userEvent.clear(date);
    await userEvent.type(date, TODAY);
    await userEvent.click(within(dialog).getByRole('button', { name: 'Guardar el evento' }));

    await waitFor(() => {
      expect(inputsOf(api, '/field_register/record_camera_event')).toEqual([
        {
          coordinator: MEMBER,
          camera: IDS.r205,
          event: { kind: 'repaired', date: TODAY, last_verified_working: null, reason: null },
        },
      ]);
    });
  });

  it('sends a retrieval to the visits form and asks a loss for its last working day', async () => {
    const api = arrange();
    const dialog = await openDialog('Registrar un evento de RIV 201');

    await userEvent.click(await within(dialog).findByRole('radio', { name: /Retiro, funciona/ }));
    expect(
      within(dialog).getByRole('button', { name: 'Ir a Campañas y despliegues' }),
    ).toBeVisible();
    expect(within(dialog).queryByRole('button', { name: 'Guardar el evento' })).toBeNull();
    await userEvent.click(within(dialog).getByRole('radio', { name: /Robada/ }));
    await userEvent.type(within(dialog).getByLabelText('Último día que funcionó'), '2026-07-10');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Guardar el evento' }));

    expect(within(dialog).getByText(/No antes del 12 jul 2026/)).toBeVisible();
    expect(inputsOf(api, '/field_register/record_camera_event')).toEqual([]);
  });

  it('reads the choices again when the state changed meanwhile (E2)', async () => {
    const api = camerasApi().answer(
      '/field_register/record_camera_event',
      conflict('CameraEventNotAllowedFromState'),
    );
    arrange(api, { selected: IDS.r205 });
    const dialog = await openDialog('Registrar un evento');

    await userEvent.click(await within(dialog).findByRole('radio', { name: /Dada de baja/ }));
    await userEvent.click(within(dialog).getByRole('button', { name: 'Guardar el evento' }));

    expect(await within(dialog).findByText(/Ese evento ya no cabe/)).toBeVisible();
    await waitFor(() => {
      expect(inputsOf(api, '/field_register/list_possible_camera_events')).toHaveLength(2);
    });
  });
});

describe('undo and change a result (V5, V7, V8, E5, E8)', WALK, () => {
  it('says what the undo changes and undoes the named event', async () => {
    const api = arrange(undefined, { selected: IDS.r205 });
    const dialog = await openDialog('Deshacer el último evento');

    expect(
      await within(dialog).findByText(
        'RIV 205 vuelve a Desplegada, como estaba antes de «Retiro con falla».',
      ),
    ).toBeVisible();
    expect(within(dialog).getByText('9 noches vuelven al esfuerzo.')).toBeVisible();
    await userEvent.click(within(dialog).getByRole('button', { name: 'Deshacer el evento' }));

    await waitFor(() => {
      expect(inputsOf(api, '/field_register/undo_last_camera_event')).toEqual([
        { coordinator: MEMBER, camera: IDS.r205, event: '99999999-0000-4000-8000-000000000205' },
      ]);
    });
  });

  it('offers no undo while only the registration stands', async () => {
    const api = arrange(undefined, { selected: IDS.r201 });

    expect(await screen.findByRole('heading', { name: 'RIV 201', level: 2 })).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Deshacer el último evento' })).toBeNull();
    expect(inputsOf(api, '/field_register/get_undo_preview')).toEqual([]);
  });

  it('offers the undo without the change when the core says the change does not fit (V8.1)', async () => {
    const repaired = { ...UNDO_205, event_kind: 'repaired' as const, offers_result_change: false };
    arrange(camerasApi().answer('/field_register/get_undo_preview', done(repaired)), {
      selected: IDS.r205,
    });

    expect(await screen.findByRole('button', { name: 'Deshacer el último evento' })).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Cambiar el resultado del retiro' })).toBeNull();
    const dialog = await openDialog('Deshacer el último evento');
    expect(await within(dialog).findByRole('button', { name: 'Deshacer el evento' })).toBeVisible();
    expect(within(dialog).queryByText('¿El error fue solo el resultado del retiro?')).toBeNull();
    expect(
      within(dialog).queryByRole('button', { name: 'Cambiar el resultado del retiro' }),
    ).toBeNull();
  });

  it('keeps the change beside the undo when E8 refuses the undo and the change fits', async () => {
    arrange(
      camerasApi().answer(
        '/field_register/get_undo_preview',
        conflict('NewerDeploymentHoldsMedia'),
      ),
      { selected: IDS.r205 },
    );

    expect(
      await screen.findByRole('button', { name: 'Cambiar el resultado del retiro' }),
    ).toBeVisible();
    expect(screen.getByRole('button', { name: 'Deshacer el último evento' })).toBeVisible();
  });

  it('offers nothing else when E8 refuses the undo of an event that is no retrieval', async () => {
    arrange(
      camerasApi()
        .answer('/field_register/get_undo_preview', conflict('NewerDeploymentHoldsMedia'))
        .answer(
          '/field_register/get_undo_refusal',
          done({ ...REFUSAL_205, offers_result_change: false }),
        ),
      { selected: IDS.r205 },
    );

    expect(await screen.findByRole('button', { name: 'Deshacer el último evento' })).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Cambiar el resultado del retiro' })).toBeNull();
    const dialog = await openDialog('Deshacer el último evento');
    expect(await within(dialog).findByText(/ya tiene fotos o videos/)).toBeVisible();
    expect(
      within(dialog).queryByRole('button', { name: 'Cambiar el resultado del retiro' }),
    ).toBeNull();
  });

  it('keeps both acts after a change of result, whose correction closes the history (V8)', async () => {
    // The change corrected the retrieval of 14 October and added the other result on that day.
    const failed = '99999999-0000-4000-8000-000000002101';
    const changed = {
      ...PROFILE_210,
      state: 'Faulty' as const,
      events: historyOf([
        ...DRAFTS_210,
        { kind: 'retrieved and failed', date: '2026-10-14', id: failed },
        { kind: 'correction', date: TODAY, undoes: 1 },
      ]),
    };
    const api = camerasApi()
      .answerFor('/field_register/get_camera', IDS.r210, done(changed))
      .answerFor(
        '/field_register/get_undo_preview',
        IDS.r210,
        done({ ...UNDO_210, event: failed, event_kind: 'retrieved and failed' }),
      );
    arrange(api, { selected: IDS.r210 });

    expect(
      await screen.findByRole('button', { name: 'Cambiar el resultado del retiro' }),
    ).toBeVisible();
    const dialog = await openDialog('Deshacer el último evento');
    expect(
      await within(dialog).findByRole('heading', {
        name: '¿Deshacer «Retiro con falla» de RIV 210?',
      }),
    ).toBeVisible();
    expect(within(dialog).getByText('Solo el último evento, del 14 oct 2026.')).toBeVisible();
    expect(
      within(dialog).getByText(/^RIV 210 se retiró el 14 oct 2026 con «Retiro con falla»\. Si /),
    ).toBeVisible();
  });

  it('dates the undo from the event it names, though an undone event of its kind follows (V5)', async () => {
    const [, , again] = REPAIRED_AGAIN;
    const repaired = { ...PROFILE_205, state: 'Registered' as const, events: REPAIRED_AGAIN };
    const preview = {
      ...UNDO_205,
      event: again?.event ?? '',
      event_kind: 'repaired' as const,
      returns_to_state: 'Faulty' as const,
      reopens_deployment: false,
      nights_returned_to_effort: null,
      offers_result_change: false,
    };
    arrange(
      camerasApi()
        .answerFor('/field_register/get_camera', IDS.r205, done(repaired))
        .answer('/field_register/get_undo_preview', done(preview)),
      { selected: IDS.r205 },
    );
    const dialog = await openDialog('Deshacer el último evento');

    expect(
      await within(dialog).findByRole('heading', { name: '¿Deshacer «Reparada» de RIV 205?' }),
    ).toBeVisible();
    expect(within(dialog).getByText('Solo el último evento, del 5 jun 2026.')).toBeVisible();
  });

  it('names no day while the undone event has not reached this computer (V5, V8)', async () => {
    const missing = { ...UNDO_205, event: '99999999-0000-4000-8000-000000000999' };
    arrange(camerasApi().answer('/field_register/get_undo_preview', done(missing)), {
      selected: IDS.r205,
    });
    const dialog = await openDialog('Deshacer el último evento');

    expect(
      await within(dialog).findByRole('heading', {
        name: '¿Deshacer «Retiro con falla» de RIV 205?',
      }),
    ).toBeVisible();
    expect(within(dialog).getByText('Solo el último evento que sigue en pie.')).toBeVisible();
    expect(
      within(dialog).getByText(/^Si el resultado quedó mal escrito, cámbialo en lugar de deshacer/),
    ).toBeVisible();
    expect(within(dialog).queryByText(/se retiró el/)).toBeNull();
  });

  it('names the later deployment when the undo meets it on its way (E9)', async () => {
    const later = { ...REFUSAL_205, reason: 'LaterDeployment' as const };
    const api = arrange(
      camerasApi().answer(
        '/field_register/undo_last_camera_event',
        conflict('CameraHasLaterDeployment'),
      ),
      { selected: IDS.r205 },
    );
    const dialog = await openDialog('Deshacer el último evento');
    api.answer('/field_register/get_undo_refusal', done(later));
    await userEvent.click(
      await within(dialog).findByRole('button', { name: 'Deshacer el evento' }),
    );

    expect(
      await within(dialog).findByText(/RIV 205 tiene un despliegue posterior al evento, en RIV07/),
    ).toBeVisible();
    expect(
      within(dialog).getByText(
        'Deshacerlo dejaría dos despliegues activos. Si hay que corregir los despliegues, se hace en «Campañas y despliegues».',
      ),
    ).toBeVisible();
    expect(within(dialog).queryByText(/Prueban que el evento/)).toBeNull();
    expect(within(dialog).queryByText(/Otra persona registró/)).toBeNull();
    expect(within(dialog).queryByRole('button', { name: 'Deshacer el evento' })).toBeNull();
  });

  it('names the newer deployment when its photos arrive before the undo (E8)', async () => {
    const api = arrange(
      camerasApi().answer(
        '/field_register/undo_last_camera_event',
        conflict('NewerDeploymentHoldsMedia'),
      ),
      { selected: IDS.r205 },
    );
    const dialog = await openDialog('Deshacer el último evento');
    await userEvent.click(
      await within(dialog).findByRole('button', { name: 'Deshacer el evento' }),
    );

    expect(await within(dialog).findByText(/ya tiene fotos o videos/)).toBeVisible();
    expect(within(dialog).queryByText(/Otra persona registró/)).toBeNull();
    expect(inputsOf(api, '/field_register/get_undo_refusal')).toContainEqual({
      coordinator: MEMBER,
      camera: IDS.r205,
    });
  });

  it('names the later deployment when the change of result meets it on its way (E9)', async () => {
    const later = { ...REFUSAL_205, reason: 'LaterDeployment' as const };
    arrange(
      camerasApi()
        .answer('/field_register/change_retrieval_result', conflict('CameraHasLaterDeployment'))
        .answer('/field_register/get_undo_refusal', done(later)),
      { selected: IDS.r210 },
    );
    const dialog = await openDialog('Cambiar el resultado del retiro');
    await userEvent.click(
      await within(dialog).findByRole('button', { name: 'Cambiar el resultado' }),
    );

    expect(
      await within(dialog).findByText(
        /^No se puede cambiar el resultado: RIV 210 tiene un despliegue posterior al evento, en RIV07/,
      ),
    ).toBeVisible();
    expect(within(dialog).queryByText(/Deshacerlo dejaría/)).toBeNull();
    expect(within(dialog).queryByText(/Otra persona registró/)).toBeNull();
  });

  it('names the newer deployment that the undo deletes (V7)', async () => {
    arrange(undefined, { selected: IDS.r210 });
    const dialog = await openDialog('Deshacer el último evento');

    expect(
      await within(dialog).findByText(/El despliegue más nuevo en RIV13 · Laguna baja/),
    ).toBeVisible();
  });

  it('refuses the undo when the newer deployment holds photos, and offers a new result (E8)', async () => {
    const api = camerasApi().answer(
      '/field_register/get_undo_preview',
      conflict('NewerDeploymentHoldsMedia'),
    );
    arrange(api, { selected: IDS.r205 });
    const dialog = await openDialog('Deshacer el último evento');

    expect(
      await within(dialog).findByText(
        'No se puede deshacer: el despliegue en RIV07 · Pajonal alto, desde el 2 jun 2026, ya tiene fotos o videos.',
      ),
    ).toBeVisible();
    expect(
      within(dialog).getByText(
        'Prueban que el evento sí pasó. Si hay que corregir los despliegues, se hace en «Campañas y despliegues».',
      ),
    ).toBeVisible();
    expect(within(dialog).queryByText(/Deshacerlo dejaría/)).toBeNull();
    expect(
      within(dialog).getByRole('heading', { name: '¿Deshacer «Retiro con falla» de RIV 205?' }),
    ).toBeVisible();
    expect(within(dialog).getByText('Solo el último evento, del 2 jun 2026.')).toBeVisible();
    expect(within(dialog).getByText('¿El error fue el resultado del retiro?')).toBeVisible();
    expect(
      within(dialog).getByText(/^RIV 205 se retiró el 2 jun 2026 con «Retiro con falla»\. Si /),
    ).toBeVisible();
    expect(within(dialog).getByText('Cerrar')).toBeVisible();
    expect(within(dialog).queryByRole('button', { name: 'Deshacer el evento' })).toBeNull();
    await userEvent.click(
      within(dialog).getByRole('button', { name: 'Cambiar el resultado del retiro' }),
    );

    expect(
      await screen.findByRole('heading', { name: '¿Cambiar el resultado del retiro de RIV 205?' }),
    ).toBeVisible();
  });

  it('names the event that stands in a refused undo after the undo of a later repair (E8)', async () => {
    const undone = {
      ...PROFILE_205,
      events: historyOf([
        ...DRAFTS_205,
        { kind: 'repaired', date: '2026-09-01' },
        { kind: 'correction', date: TODAY, undoes: 2 },
      ]),
    };
    arrange(
      camerasApi()
        .answerFor('/field_register/get_camera', IDS.r205, done(undone))
        .answer('/field_register/get_undo_preview', conflict('NewerDeploymentHoldsMedia')),
      { selected: IDS.r205 },
    );
    const dialog = await openDialog('Deshacer el último evento');

    expect(
      await within(dialog).findByRole('heading', {
        name: '¿Deshacer «Retiro con falla» de RIV 205?',
      }),
    ).toBeVisible();
    expect(within(dialog).getByText('Solo el último evento, del 2 jun 2026.')).toBeVisible();
  });

  it('leads a refused undo to «Campañas y despliegues», where deployments are corrected', async () => {
    arrange(
      camerasApi().answer(
        '/field_register/get_undo_preview',
        conflict('NewerDeploymentHoldsMedia'),
      ),
      { selected: IDS.r205 },
    );
    const dialog = await openDialog('Deshacer el último evento');

    await userEvent.click(
      await within(dialog).findByRole('button', { name: 'Ir a Campañas y despliegues' }),
    );

    expect(window.location.hash).toBe('#/campanas');
    window.location.hash = '';
  });

  it('changes the retrieval result, and refuses when the last event changed meanwhile', async () => {
    const api = arrange(undefined, { selected: IDS.r210 });
    const dialog = await openDialog('Cambiar el resultado del retiro');

    expect(await within(dialog).findByText('RIV 210 pasa de Registrada a Dañada.')).toBeVisible();
    expect(within(dialog).getByText('6 noches salen del esfuerzo de su despliegue.')).toBeVisible();
    api.answer('/field_register/change_retrieval_result', conflict('LastEventChanged'));
    await userEvent.click(within(dialog).getByRole('button', { name: 'Cambiar el resultado' }));

    expect(
      await within(dialog).findByText(/Otra persona registró un evento de RIV 210/),
    ).toBeVisible();
    expect(inputsOf(api, '/field_register/change_retrieval_result')).toEqual([
      {
        coordinator: MEMBER,
        camera: IDS.r210,
        event: '99999999-0000-4000-8000-000000000210',
        result: 'RetrievedFailed',
      },
    ]);
  });
});

describe('delete and restore (Delete, E3, V4)', WALK, () => {
  it('warns which deployments name the camera before it deletes it', async () => {
    const api = arrange(undefined, { selected: IDS.r205 });
    const dialog = await openDialog('Borrar');

    expect(await within(dialog).findByText(/2 despliegues la nombran/)).toBeVisible();
    expect(within(dialog).getByText('Ninguno sigue abierto.')).toBeVisible();
    await userEvent.click(within(dialog).getByRole('button', { name: 'Borrar la cámara' }));

    await waitFor(() => {
      expect(inputsOf(api, '/field_register/delete_camera')).toEqual([
        { coordinator: MEMBER, camera: IDS.r205, warning_confirmed: true },
      ]);
    });
  });

  it('restores under the identifier she accepts, then undoes the restore', async () => {
    const api = arrange(undefined, { showDeleted: true });
    await userEvent.click(await screen.findByRole('button', { name: 'Página 2' }));
    await userEvent.click(await screen.findByRole('button', { name: 'Restaurar RIV 211' }));
    const dialog = await screen.findByRole('dialog');
    const field = await within(dialog).findByRole('textbox', { name: 'Identificador nuevo' });

    await userEvent.clear(field);
    await userEvent.type(field, 'RIV 211-c');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Restaurar la cámara' }));
    // The notice's «Deshacer» shows while the closing dialog's layer still sets pointer-events to
    // none on the page, so the click waits for the button's own style, as user-event reads it.
    const undoButton = await screen.findByRole('button', { name: 'Deshacer' });
    await waitFor(() => {
      expect(getComputedStyle(undoButton).pointerEvents).not.toBe('none');
    });
    await userEvent.click(undoButton);
    const undo = await screen.findByRole('dialog');
    expect(await within(undo).findByText('RIV 211-c vuelve a estar borrada.')).toBeVisible();
    await userEvent.click(within(undo).getByRole('button', { name: 'Deshacer la restauración' }));

    await waitFor(() => {
      expect(inputsOf(api, '/field_register/undo_camera_restore')).toHaveLength(1);
    });
    expect(inputsOf(api, '/field_register/restore_camera')).toEqual([
      {
        coordinator: MEMBER,
        camera: IDS.r211,
        fixes: [{ kind: 'AnotherIdentifier', new_identifier: 'RIV 211-c' }],
      },
    ]);
  });
});

describe('many cameras, photos and the register (V3, V6, V9)', WALK, () => {
  it('says what it will do with each row and registers the rows she keeps', async () => {
    const api = camerasApi().answer(
      '/field_register/list_registration_outcomes',
      done([
        { identifier: 'RIV 214', outcome: 'Registered', holder: null },
        { identifier: 'RIV 205', outcome: 'Refused', holder: CAMERAS[3] ?? null },
      ]),
    );
    arrange(api);
    const dialog = await openDialog('Registrar varias desde una lista');

    await userEvent.type(
      within(dialog).getByRole('textbox', { name: 'Filas de la hoja' }),
      'RIV 214;Bushnell;119938C{enter}RIV 205',
    );
    await userEvent.click(within(dialog).getByRole('button', { name: 'Revisar las filas' }));
    expect(await within(dialog).findByText(/Ya existe: es la Browning/)).toBeVisible();
    await userEvent.click(within(dialog).getByRole('button', { name: 'Registrar 1 cámara' }));

    await waitFor(() => {
      expect(inputsOf(api, '/field_register/create_cameras')).toEqual([
        {
          coordinator: MEMBER,
          rows: [
            {
              identifier: 'RIV 214',
              camera_make: 'Bushnell',
              camera_model: '119938C',
              owner: null,
            },
          ],
        },
      ]);
    });
  });

  it('saves the make and model that the photos propose (V6)', async () => {
    const api = arrange(undefined, { selected: IDS.r213 });

    expect(
      await screen.findByText('Las fotos de la tarjeta RIV11_R2 dicen la marca'),
    ).toBeVisible();
    await userEvent.click(screen.getByRole('button', { name: 'Usar estos datos' }));

    await waitFor(() => {
      expect(inputsOf(api, '/field_register/update_camera')).toMatchObject([
        { camera: IDS.r213, details: { camera_make: 'Bushnell', camera_model: '119938C' } },
      ]);
    });
  });

  it('warns when the photos name another model (E7)', async () => {
    arrange(undefined, { selected: IDS.r204 });

    expect(await screen.findByText(/está registrada como Reconyx HyperFire 2/)).toBeVisible();
  });

  it('moves a spelling of the register to the camera (V9)', async () => {
    const api = arrange(undefined, { selected: IDS.r205 });
    const dialog = await openDialog('Corregir la agrupación del registro');

    await userEvent.type(within(dialog).getByRole('textbox'), 'RIV CT 205');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Mover sus visitas' }));

    await waitFor(() => {
      expect(inputsOf(api, '/field_register/correct_register_camera_grouping')).toEqual([
        { coordinator: MEMBER, camera: IDS.r205, spelling: 'RIV CT 205' },
      ]);
    });
  });
});
