/**
 * Component tests of the export screen against a fake core, one group per flow of UC-11: the main
 * flow (steps 1 to 4), V4 (the default licences), E3 (the validation fails), E4 (the metadata
 * are incomplete) and the cases that the main flow meets on its way.
 */

import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent, { type UserEvent } from '@testing-library/user-event';
import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest';

import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import type { OperationInput, OperationResult } from '../../api/local-api.ts';
import { CurrentPersonProvider } from '../../api/current-person.tsx';
import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import { CallOutcome, type OperationPath } from '../../api/local-api.ts';
import { ShellList } from '../../../shared/api/shell-lists.ts';
import { type ScreenBar, ScreenBarHost } from '../../shell/screen-bar.tsx';
import { ExportPackage, ExportPackageScreen } from './ExportPackage.tsx';
import type { ExportProblem } from './problems.ts';
import type { ExportedPackage, ExportPreview } from './result-view.ts';
import {
  done,
  EARLIER,
  ExportCore,
  exportApi,
  exportTask,
  IDS,
  MEMBER,
  PREVIEW,
  refused,
  WRITTEN,
} from './fixtures.ts';
import {
  DESIGN_LABELS,
  FAILURE_TEXTS,
  PROBLEM_TEXTS,
  READY_TEXTS,
  TEXTS,
  WRITING_TEXTS,
} from './texts.ts';

// Radix's menus ask the browser for pointer capture, scroll their options into view and measure
// themselves with ResizeObserver; jsdom has none of them, so the stand-ins exist only while these
// tests run.
class StillObserver {
  observe(): void {
    // jsdom draws nothing, so no size ever changes.
  }
  unobserve(): void {
    // Nothing is observed.
  }
  disconnect(): void {
    // Nothing is observed.
  }
}

const POINTER = ['hasPointerCapture', 'releasePointerCapture', 'scrollIntoView'] as const;
beforeAll(() => {
  for (const name of POINTER) {
    Object.defineProperty(Element.prototype, name, { value: () => false, configurable: true });
  }
  vi.stubGlobal('ResizeObserver', StillObserver);
});
afterAll(() => {
  for (const name of POINTER) {
    Reflect.deleteProperty(Element.prototype, name);
  }
  vi.unstubAllGlobals();
});

// A fake core that holds the call of one operation until the test opens the gate, so a test
// sees the screen while the core has not answered.
class GatedCore extends ExportCore {
  #open: () => void = () => undefined;
  readonly #gate = new Promise<void>((resolve) => {
    this.#open = resolve;
  });
  readonly #held: OperationPath;

  constructor(held: OperationPath) {
    super();
    this.#held = held;
  }

  open(): void {
    this.#open();
  }

  override async call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    if (path === this.#held) {
      await this.#gate;
    }
    return super.call(path, input);
  }
}

function arrange(
  api: FakeLocalApi = exportApi(),
  onBar: (bar: ScreenBar | undefined) => void = () => undefined,
): { api: FakeLocalApi; user: UserEvent } {
  render(
    <ScreenBarHost onBar={onBar}>
      <LocalApiProvider api={api}>
        <ExportPackage member={MEMBER} />
      </LocalApiProvider>
    </ScreenBarHost>,
  );
  return { api, user: userEvent.setup() };
}

function inputsOf(api: FakeLocalApi, path: OperationPath): unknown[] {
  return api.calls.filter((call) => call.path === path).map((call) => call.input);
}

async function chooseSurveys(user: UserEvent, ...labels: string[]): Promise<void> {
  await user.click(await screen.findByRole('button', { name: TEXTS.scope }));
  for (const label of labels) {
    await user.click(await screen.findByRole('menuitemcheckbox', { name: label }));
  }
  await user.keyboard('{Escape}');
}

async function chooseLicence(user: UserEvent, field: string, option: string): Promise<void> {
  await user.click(screen.getByRole('combobox', { name: field }));
  await user.click(await screen.findByRole('option', { name: option }));
}

async function typeInto(user: UserEvent, field: string, text: string): Promise<void> {
  await user.type(screen.getByRole('textbox', { name: field }), text);
}

// A password field has no role of its own, so the test finds it by its label.
async function typePassword(user: UserEvent, text: string): Promise<void> {
  await user.type(screen.getByLabelText(TEXTS.password), text);
}

// A form that holds every choice that step 1 asks for: Monitoreo 2025, a title, the photos'
// licence and a destination. The data licence comes from the organisation's default.
async function fillTheForm(user: UserEvent): Promise<void> {
  await chooseSurveys(user, 'Monitoreo 2025 · feb–jun 2025');
  await typeInto(user, TEXTS.title, 'Cámaras del sendero norte, 2025');
  await chooseLicence(user, TEXTS.mediaLicence, 'CC BY-NC 4.0');
  await typeInto(user, TEXTS.destination, '/exportes');
}

async function produce(user: UserEvent): Promise<void> {
  await user.click(screen.getByRole('button', { name: TEXTS.produce }));
}

// Fills the form and presses the button, which opens the dialog of step 2.
async function askForTheDialog(user: UserEvent): Promise<HTMLElement> {
  await fillTheForm(user);
  await produce(user);
  return screen.findByRole('dialog', { name: 'Antes de escribir el paquete' });
}

async function confirm(user: UserEvent): Promise<void> {
  const dialog = await screen.findByRole('dialog');
  await user.click(within(dialog).getByRole('button', { name: 'Producir el paquete' }));
}

function announceTasks(api: FakeLocalApi): void {
  act(() => {
    api.announce(ShellList.BackgroundTasks);
  });
}

function problem(
  kind: ExportProblem['kind'],
  field: string | null,
  message = 'the cause',
  file: string | null = null,
): ExportProblem {
  return { kind, file, field, message };
}

// Most tests of this file walk the export: they fill its form and open its dialog. The longest
// walk takes about 1 s alone. Rule 10 of docs/testing.md gives a longer limit to a walk of 0.8 s
// or more alone, because the node's parallel checks can slow it past vitest's default of 5 s. Each
// test of this file may therefore run for up to 20 s, so the file's next walk has the limit too.
// The waits keep testing-library's 1 s, and a walk that hangs still fails (D-1119).
const WALK = { timeout: 20_000 };

describe('the screen of the route table', WALK, () => {
  it('reads the person from the provider and asks for the surveys and the licences', async () => {
    const api = exportApi();
    render(
      <LocalApiProvider api={api}>
        <CurrentPersonProvider person={MEMBER}>
          <ExportPackageScreen />
        </CurrentPersonProvider>
      </LocalApiProvider>,
    );

    await screen.findByRole('button', { name: TEXTS.produce });
    expect(screen.getByRole('heading', { name: TEXTS.screenTitle })).toBeVisible();
    expect(inputsOf(api, '/field_register/list_surveys')).toEqual([{ member: MEMBER }]);
    expect(inputsOf(api, '/publication/get_default_licences')).toEqual([{ coordinator: MEMBER }]);
  });

  it('asks the person to enter before it reads anything', () => {
    const api = exportApi();
    render(
      <LocalApiProvider api={api}>
        <CurrentPersonProvider person={undefined}>
          <ExportPackageScreen />
        </CurrentPersonProvider>
      </LocalApiProvider>,
    );

    expect(screen.getByText(TEXTS.noMember)).toBeVisible();
    expect(api.calls).toEqual([]);
  });

  it('tells a coordinator whose organisation has no survey where to create one', async () => {
    arrange(exportApi().answer('/field_register/list_surveys', done([])));

    expect(await screen.findByText(TEXTS.noSurveys)).toBeVisible();
  });

  it('says why a read failed and reads again when she asks', async () => {
    const api = exportApi().answer('/field_register/list_surveys', refused(403));
    const { user } = arrange(api);

    expect(await screen.findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.role);
    api.answer('/field_register/list_surveys', done([]));
    await user.click(screen.getByRole('button', { name: TEXTS.retry }));

    expect(await screen.findByRole('button', { name: TEXTS.produce })).toBeVisible();
  });

  it('words a refusal of the licences read as the licences’ own failure', async () => {
    arrange(exportApi().answer('/publication/get_default_licences', refused(503)));

    expect(await screen.findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.unavailable);
  });
});

describe('UC-11 main step 1: the coordinator gives the scope and the metadata', WALK, () => {
  it('draws the form of frame 58:5368 with the organisation’s default data licence', async () => {
    arrange();

    await screen.findByRole('button', { name: TEXTS.produce });
    expect(screen.getByRole('heading', { name: TEXTS.screenTitle })).toBeVisible();
    expect(screen.getByRole('heading', { name: TEXTS.includesTitle })).toBeVisible();
    expect(screen.getByRole('heading', { name: TEXTS.excludesTitle })).toBeVisible();
    expect(screen.getByRole('heading', { name: TEXTS.contentTitle })).toBeVisible();
    expect(screen.getByRole('heading', { name: TEXTS.metadataTitle })).toBeVisible();
    expect(screen.getByRole('combobox', { name: TEXTS.dataLicence })).toHaveTextContent(
      'CC BY 4.0 · por defecto de la organización',
    );
    expect(screen.getByRole('combobox', { name: TEXTS.mediaLicence })).toHaveTextContent(
      TEXTS.licencePlaceholder,
    );
    expect(screen.getByRole('switch', { name: TEXTS.files })).toBeChecked();
    expect(screen.getByRole('switch', { name: TEXTS.peopleFiles })).not.toBeChecked();
    expect(screen.getByRole('switch', { name: TEXTS.exactPlaces })).not.toBeChecked();
    expect(screen.getByRole('radio', { name: 'Final' })).toBeChecked();
  });

  it('shows the authors and the design that the chosen survey holds, read-only', async () => {
    const { api, user } = arrange();

    await chooseSurveys(user, 'Monitoreo 2025 · feb–jun 2025');

    const authors = await screen.findByDisplayValue(
      'Nora Salcedo (coordinadora); Instituto Andino de Fauna (editora)',
    );
    expect(authors).toHaveAttribute('readonly');
    expect(screen.getByRole('textbox', { name: TEXTS.design })).toHaveValue('El de Monitoreo 2025');
    expect(screen.getByRole('textbox', { name: TEXTS.design })).toHaveAttribute('readonly');
    expect(inputsOf(api, '/field_register/get_survey')).toEqual([
      { member: MEMBER, survey: IDS.monitoreo },
    ]);
  });

  it('names the scope by its survey for one, a count for some and «Todas» for all', async () => {
    const { user } = arrange();
    const field = await screen.findByRole('button', { name: TEXTS.scope });

    await chooseSurveys(user, 'Monitoreo 2025 · feb–jun 2025');
    expect(field).toHaveAccessibleDescription(/Monitoreo 2025 · feb–jun 2025/u);
    await chooseSurveys(user, 'Cobertura 2025 · jul 2025');
    expect(field).toHaveAccessibleDescription(/2 campañas/u);
    await chooseSurveys(user, TEXTS.scopeAll);
    expect(field).toHaveAccessibleDescription(/Todas las campañas/u);
  });

  it('writes the authors of two surveys once each and says that each survey sets its design', async () => {
    const { user } = arrange();

    await chooseSurveys(user, 'Monitoreo 2025 · feb–jun 2025', 'Cobertura 2025 · jul 2025');

    expect(
      await screen.findByDisplayValue(
        'Nora Salcedo (coordinadora); Instituto Andino de Fauna (editora); Fermín Olaizola (técnico)',
      ),
    ).toBeVisible();
    expect(screen.getByRole('textbox', { name: TEXTS.design })).toHaveValue(TEXTS.designOfEach);
  });

  it('asks the core for the level of each of the four options, in their order', async () => {
    const { api, user } = arrange();
    await fillTheForm(user);
    const options = within(screen.getByRole('radiogroup', { name: TEXTS.evidence }));
    const labels = options.getAllByRole('radio').map((radio) => radio.textContent);

    for (const label of ['+ expertas', 'Humano', 'Modelo', 'Final']) {
      await user.click(options.getByRole('radio', { name: label }));
      await produce(user);
      await user.click(
        within(await screen.findByRole('dialog')).getByRole('button', { name: 'Cancelar' }),
      );
    }

    expect(labels).toEqual(['Final', '+ expertas', 'Humano', 'Modelo']);
    expect(
      inputsOf(api, '/publication/get_export_preview').map(
        (input) =>
          (input as OperationInput<'/publication/get_export_preview'>).request.evidence_level,
      ),
    ).toEqual([
      'Final fields and expert answers',
      'every human answer',
      'models only',
      'Final fields',
    ]);
  });

  it('asks for a password only while a switch locks the package', async () => {
    const { user } = arrange();
    await screen.findByRole('button', { name: TEXTS.scope });

    expect(screen.queryByLabelText(TEXTS.password)).toBeNull();
    await user.click(screen.getByRole('switch', { name: TEXTS.exactPlaces }));
    expect(screen.getByLabelText(TEXTS.password)).toHaveAttribute('type', 'password');
    await user.click(screen.getByRole('switch', { name: TEXTS.peopleFiles }));
    await user.click(screen.getByRole('switch', { name: TEXTS.exactPlaces }));
    expect(screen.getByLabelText(TEXTS.password)).toBeVisible();
    await user.click(screen.getByRole('switch', { name: TEXTS.peopleFiles }));
    expect(screen.queryByLabelText(TEXTS.password)).toBeNull();
  });
});

describe('UC-11 main step 2: the screen shows what will go in and what will stay out', WALK, () => {
  it('asks the core about the problems and then about the preview, for one request', async () => {
    const { api, user } = arrange();
    await fillTheForm(user);
    await user.click(screen.getByRole('radio', { name: 'Humano' }));
    await user.click(screen.getByRole('switch', { name: TEXTS.files }));

    await produce(user);

    await screen.findByRole('dialog');
    const request = {
      scope: { surveys: [IDS.monitoreo], deployments: [], period: null },
      evidence_level: 'every human answer',
      media_content: 'ReferencesOnly',
      people_files: false,
      exact_places: false,
      password: null,
      title: 'Cámaras del sendero norte, 2025',
      data_licence: 'CC BY 4.0',
      media_licence: 'CC BY-NC 4.0',
      destination: '/exportes',
      purpose: 'Internal',
      earlier_package: null,
      version: null,
    };
    expect(inputsOf(api, '/publication/list_export_problems')).toEqual([
      { coordinator: MEMBER, request },
    ]);
    expect(inputsOf(api, '/publication/get_export_preview')).toEqual([
      { coordinator: MEMBER, request },
    ]);
  });

  it('shows what goes in and what stays out, as frame 959:174266 words them', async () => {
    const { user } = arrange();

    const dialog = await askForTheDialog(user);

    expect(dialog).toHaveAccessibleDescription('Monitoreo 2025 · paquete interno · a /exportes');
    expect(within(dialog).getByRole('heading', { name: 'Va en el paquete' })).toBeVisible();
    expect(
      within(dialog).getByText(
        '6 despliegues, 4 812 fotos y videos, 1 307 observaciones y 12 individuos identificados',
      ),
    ).toBeVisible();
    const out = within(
      within(dialog).getByRole('heading', { name: 'Queda fuera' })
        .nextElementSibling as HTMLElement,
    );
    expect(out.getAllByRole('listitem').map((item) => item.textContent)).toEqual([
      'Los archivos de las 96 fotos con personas',
      'Las coordenadas exactas: cada estación sale a 0,1 grado (unos 11 km), con la incertidumbre anotada',
      'Los campos por debajo del nivel elegido, en 318 secuencias',
      'Un campo marcado restringido',
      '1\u00A0200 fotos y videos en la «Papelera» o marcados «borrado»',
    ]);
    expect(within(dialog).queryByText(/bloquea el paquete entero/u)).toBeNull();
  });

  it('names the mark and the lock when the package leaves PACHA locked', async () => {
    const api = exportApi().answer(
      '/publication/get_export_preview',
      done({ ...PREVIEW, package_marks: ['InternalPeople', 'InternalExactCoordinates'] }),
    );
    const { user } = arrange(api);
    await screen.findByRole('button', { name: TEXTS.scope });
    await user.click(screen.getByRole('switch', { name: TEXTS.peopleFiles }));
    await typePassword(user, 'clave larga');

    const dialog = await askForTheDialog(user);

    expect(
      within(dialog).getByText(
        'PACHA bloquea el paquete entero con tu contraseña y lo marca «interno: personas» y «interno: coordenadas exactas».',
      ),
    ).toBeVisible();
    expect(
      (inputsOf(api, '/publication/get_export_preview')[0] as { request: { password: string } })
        .request.password,
    ).toBe('clave larga');
  });

  it('says that nothing stays out when the core counts nothing', async () => {
    const api = exportApi().answer(
      '/publication/get_export_preview',
      done({ ...PREVIEW, left_out: [{ reason: 'ClipSound', count: 0 }] }),
    );
    const { user } = arrange(api);

    const dialog = await askForTheDialog(user);

    expect(within(dialog).getByText('Nada queda fuera.')).toBeVisible();
  });

  it('names each package by its design when the scope holds several designs', async () => {
    const second = { ...PREVIEW.packages[0], design: 'targeted' as const, deployments: 4 };
    const api = exportApi().answer(
      '/publication/get_export_preview',
      done({ ...PREVIEW, packages: [...PREVIEW.packages, second] } as typeof PREVIEW),
    );
    const { user } = arrange(api);

    const dialog = await askForTheDialog(user);

    expect(within(dialog).getByText(/^Diseño aleatorio sistemático: 6 despliegues/u)).toBeVisible();
    expect(within(dialog).getByText(/^Diseño dirigido: 4 despliegues/u)).toBeVisible();
  });

  it('asks the core once when Enter comes twice, since the busy button blocks the second ask', async () => {
    const gated = new GatedCore('/publication/list_export_problems');
    const { api, user } = arrange(exportApi(gated));
    await fillTheForm(user);

    await user.keyboard('{Enter}');
    await user.keyboard('{Enter}');
    act(() => {
      gated.open();
    });

    await screen.findByRole('dialog');
    expect(inputsOf(api, '/publication/list_export_problems')).toHaveLength(1);
    expect(inputsOf(api, '/publication/get_export_preview')).toHaveLength(1);
  });

  it('names in the dialog the scope that it checked, whatever she ticks meanwhile', async () => {
    const gated = new GatedCore('/publication/get_export_preview');
    const { user } = arrange(exportApi(gated));
    await fillTheForm(user);
    await produce(user);

    await chooseSurveys(user, 'Cobertura 2025 · jul 2025');
    act(() => {
      gated.open();
    });

    expect(await screen.findByRole('dialog')).toHaveAccessibleDescription(
      'Monitoreo 2025 · paquete interno · a /exportes',
    );
  });

  it('says in the dialog that only the references of the photos and videos go in', async () => {
    const api = exportApi().answer(
      '/publication/get_export_preview',
      done({ ...PREVIEW, left_out: [] }),
    );
    const { user } = arrange(api);
    await fillTheForm(user);
    await user.click(screen.getByRole('switch', { name: TEXTS.files }));

    await produce(user);

    const dialog = within(await screen.findByRole('dialog'));
    expect(dialog.getAllByRole('listitem').map((line) => line.textContent)).toEqual([
      '6 despliegues, 4\u00A0812 referencias de fotos y videos, 1\u00A0307 observaciones y 12 individuos identificados',
      'Los archivos de las fotos y videos: van solo sus referencias',
    ]);
  });

  it('says that nothing reaches the evidence level, and opens no dialog (E1)', async () => {
    const api = exportApi().answer(
      '/publication/get_export_preview',
      done({ ...PREVIEW, packages: [] }),
    );
    const { user } = arrange(api);
    await fillTheForm(user);

    await produce(user);

    expect(await screen.findByRole('status')).toHaveTextContent(TEXTS.noPackages);
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('keeps the choices and writes nothing when she cancels the dialog', async () => {
    const { api, user } = arrange();
    const dialog = await askForTheDialog(user);

    await user.click(within(dialog).getByRole('button', { name: 'Cancelar' }));

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).toBeNull();
    });
    expect(screen.getByRole('textbox', { name: TEXTS.title })).toHaveValue(
      'Cámaras del sendero norte, 2025',
    );
    expect(inputsOf(api, '/publication/export_package')).toEqual([]);
  });

  it('closes the dialog with Escape and writes nothing', async () => {
    const { api, user } = arrange();
    await askForTheDialog(user);

    await user.keyboard('{Escape}');

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).toBeNull();
    });
    expect(inputsOf(api, '/publication/export_package')).toEqual([]);
  });

  it('words a refusal of the preview and leaves the form as it was', async () => {
    const api = exportApi().answer('/publication/get_export_preview', refused(404));
    const { user } = arrange(api);
    await fillTheForm(user);

    await produce(user);

    expect(await screen.findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.unknown);
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('words a refusal of the problems’ read and asks for no preview', async () => {
    const api = exportApi().answer('/publication/list_export_problems', refused(403));
    const { user } = arrange(api);
    await fillTheForm(user);

    await produce(user);

    expect(await screen.findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.role);
    expect(inputsOf(api, '/publication/get_export_preview')).toEqual([]);
  });
});

describe('UC-11 E4: the metadata are incomplete', WALK, () => {
  it('names the licence of the photos under its field and asks for no preview, as frame 58:5368 draws', async () => {
    const api = exportApi().answer(
      '/publication/list_export_problems',
      done([problem('MetadataIncomplete', 'media licence', 'the package has no media licence')]),
    );
    const { user } = arrange(api);
    await chooseSurveys(user, 'Monitoreo 2025 · feb–jun 2025');
    await typeInto(user, TEXTS.title, 'Cámaras del sendero norte, 2025');
    await typeInto(user, TEXTS.destination, '/exportes');

    await produce(user);

    const field = await screen.findByRole('combobox', { name: TEXTS.mediaLicence });
    await waitFor(() => {
      expect(field).toHaveAttribute('aria-invalid', 'true');
    });
    expect(field).toHaveAccessibleDescription('Falta la licencia de las fotos.');
    expect(field).toHaveFocus();
    expect(inputsOf(api, '/publication/get_export_preview')).toEqual([]);
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('asks for the scope and the destination before the core can judge them', async () => {
    const { api, user } = arrange();
    await screen.findByRole('button', { name: TEXTS.scope });

    await produce(user);

    expect(await screen.findByRole('button', { name: TEXTS.scope })).toHaveAccessibleDescription(
      /Elige al menos una campaña\./u,
    );
    expect(screen.getByRole('textbox', { name: TEXTS.destination })).toHaveAccessibleDescription(
      /Escribe la carpeta o la unidad de destino\./u,
    );
    expect(inputsOf(api, '/publication/get_export_preview')).toEqual([]);
  });

  it.each([
    ['title', TEXTS.title, 'textbox', PROBLEM_TEXTS.fields.title],
    ['data licence', TEXTS.dataLicence, 'combobox', PROBLEM_TEXTS.fields.dataLicence],
    ['password', TEXTS.password, 'textbox', PROBLEM_TEXTS.fields.password],
    ['sampling design', TEXTS.design, 'textbox', PROBLEM_TEXTS.fields.design],
    ['contributors', TEXTS.authors, 'textbox', PROBLEM_TEXTS.fields.authors],
  ] as const)('puts the problem of «%s» under «%s»', async (name, label, role, text) => {
    const api = exportApi().answer(
      '/publication/list_export_problems',
      done([problem('MetadataIncomplete', name)]),
    );
    const { user } = arrange(api);
    await fillTheForm(user);
    if (name === 'password') {
      await user.click(screen.getByRole('switch', { name: TEXTS.exactPlaces }));
    }

    await produce(user);

    const field = await screen.findByLabelText(label, {
      selector: role === 'combobox' ? '[role="combobox"]' : 'input',
    });
    await waitFor(() => {
      expect(field).toHaveAccessibleDescription(expect.stringContaining(text));
    });
  });

  it('says that the organisation did not allow the files of people, under their switch', async () => {
    const api = exportApi().answer(
      '/publication/list_export_problems',
      done([problem('MetadataIncomplete', 'people files')]),
    );
    const { user } = arrange(api);
    await fillTheForm(user);
    await user.click(screen.getByRole('switch', { name: TEXTS.peopleFiles }));
    await typePassword(user, 'clave');

    await produce(user);

    expect(await screen.findByRole('alert')).toHaveTextContent(PROBLEM_TEXTS.fields.peopleFiles);
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('puts the focus on the first error in the order of the page, ahead of the band', async () => {
    const api = exportApi().answer(
      '/publication/list_export_problems',
      done([
        problem('MetadataIncomplete', 'title'),
        problem('MetadataIncomplete', 'people files'),
        problem('MetadataIncomplete', 'version'),
      ]),
    );
    const { user } = arrange(api);
    await fillTheForm(user);
    await user.click(screen.getByRole('switch', { name: TEXTS.peopleFiles }));
    await typePassword(user, 'clave');

    await produce(user);

    // The refusal under the people switch stands above «Título», so it is the page's first error.
    const refusal = await screen.findByText(PROBLEM_TEXTS.fields.peopleFiles);
    await waitFor(() => {
      expect(refusal).toHaveFocus();
    });
  });

  it('lists a problem that no field holds in the band, with the core’s message and place', async () => {
    const api = exportApi().answer(
      '/publication/list_export_problems',
      done([problem('MetadataIncomplete', 'version', 'the version is no number')]),
    );
    const { user } = arrange(api);
    await fillTheForm(user);

    await produce(user);

    const band = await screen.findByRole('alert');
    expect(band).toHaveTextContent(PROBLEM_TEXTS.title);
    expect(band).toHaveTextContent('Faltan metadatos. the version is no number (campo version)');
  });

  it('does not stop a request for what the last run met, so a retry after a full disk starts', async () => {
    const api = exportApi().answer(
      '/publication/list_export_problems',
      done([
        problem('DestinationLacksRoom', null, 'the destination has 1,2 GB free and needs 2,1 GB'),
        problem('ExportStopped', null),
      ]),
    );
    const { user } = arrange(api);

    await askForTheDialog(user);

    expect(inputsOf(api, '/publication/get_export_preview')).toHaveLength(1);
  });

  it('clears the errors when she corrects the form and asks again', async () => {
    const api = exportApi().answer(
      '/publication/list_export_problems',
      done([problem('MetadataIncomplete', 'title')]),
    );
    const { user } = arrange(api);
    await fillTheForm(user);
    await produce(user);
    await waitFor(() => {
      expect(screen.getByLabelText(TEXTS.title)).toHaveAttribute('aria-invalid', 'true');
    });

    api.answer('/publication/list_export_problems', done([]));
    await produce(user);

    await screen.findByRole('dialog');
    // The dialog hides the page from the accessibility tree, so the label finds the field.
    expect(screen.getByLabelText(TEXTS.title)).not.toHaveAttribute('aria-invalid');
  });
});

describe('UC-11 main steps 3 and 4: she confirms and PACHA writes the package', WALK, () => {
  it('notes the tasks and the packages before it writes, then calls export_package with the request', async () => {
    const api = exportApi().answer('/publication/list_exported_packages', done([EARLIER]));
    const { user } = arrange(api);
    await askForTheDialog(user);
    const request = (inputsOf(api, '/publication/get_export_preview')[0] as { request: unknown })
      .request;

    await confirm(user);

    expect(await screen.findByRole('heading', { name: WRITING_TEXTS.title })).toBeVisible();
    expect(inputsOf(api, '/publication/export_package')).toEqual([
      { coordinator: MEMBER, request },
    ]);
    expect(inputsOf(api, '/publication/list_exported_packages')).toEqual([
      { coordinator: MEMBER, destination: '/exportes' },
    ]);
    const order = api.calls.map((call) => call.path);
    expect(order.indexOf('/publication/export_package')).toBeGreaterThan(
      order.lastIndexOf('/publication/list_exported_packages'),
    );
    expect(order.indexOf('/publication/export_package')).toBeGreaterThan(
      order.indexOf('/desktop_shell/list_background_tasks'),
    );
  });

  it('keeps the dialog open and the choices frozen while the core takes the call', async () => {
    const gated = new GatedCore('/publication/export_package');
    const api = exportApi(gated);
    const { user } = arrange(api);
    await askForTheDialog(user);

    await confirm(user);

    const dialog = screen.getByRole('dialog');
    expect(within(dialog).getByRole('button', { name: 'Cancelar' })).toBeDisabled();
    expect(within(dialog).getByRole('button', { name: 'Cerrar' })).toBeDisabled();
    await user.keyboard('{Escape}');
    expect(screen.getByRole('dialog')).toBeVisible();
    act(() => {
      gated.open();
    });
    expect(await screen.findByRole('heading', { name: WRITING_TEXTS.title })).toBeVisible();
  });

  it('moves the focus to the heading of each page that replaces the form', async () => {
    const api = exportApi();
    const { user } = arrange(api);
    await askForTheDialog(user);
    await confirm(user);

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: WRITING_TEXTS.title })).toHaveFocus();
    });
    api.answer('/publication/list_exported_packages', done([WRITTEN]));
    api.answer(
      '/desktop_shell/list_background_tasks',
      done([exportTask('77777777-8888-4999-8aaa-00000000000a', 'Finished')]),
    );
    announceTasks(api);

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Paquete listo' })).toHaveFocus();
    });
  });

  it('shows the progress of the task and then the package that the destination holds', async () => {
    const api = exportApi().answer('/publication/list_exported_packages', done([EARLIER]));
    const { user } = arrange(api);
    await askForTheDialog(user);
    await confirm(user);
    expect(await screen.findByText(WRITING_TEXTS.waiting)).toBeVisible();

    api.answer(
      '/desktop_shell/list_background_tasks',
      done([
        exportTask('77777777-8888-4999-8aaa-000000000001', 'Running', {
          units_done: 3,
          units_total: 12,
        }),
      ]),
    );
    announceTasks(api);
    expect(await screen.findByText(WRITING_TEXTS.running)).toBeVisible();
    expect(screen.getByRole('progressbar', { name: WRITING_TEXTS.progress })).toHaveAttribute(
      'aria-valuenow',
      '25',
    );

    api.answer('/publication/list_exported_packages', done([EARLIER, WRITTEN]));
    api.answer(
      '/desktop_shell/list_background_tasks',
      done([exportTask('77777777-8888-4999-8aaa-000000000001', 'Finished')]),
    );
    announceTasks(api);

    expect(await screen.findByRole('heading', { name: 'Paquete listo' })).toBeVisible();
    expect(screen.getByText(`${WRITTEN.name} · válido según Camtrap DP 1.0.2`)).toBeVisible();
    expect(screen.queryByText(new RegExp(EARLIER.name, 'u'))).toBeNull();
  });

  it('ignores an export task that finished before this export started', async () => {
    const api = exportApi().answer(
      '/desktop_shell/list_background_tasks',
      done([exportTask('77777777-8888-4999-8aaa-0000000000aa', 'Finished')]),
    );
    const { user } = arrange(api);
    await askForTheDialog(user);

    await confirm(user);

    expect(await screen.findByText(WRITING_TEXTS.waiting)).toBeVisible();
    expect(screen.queryByRole('heading', { name: 'Paquete listo' })).toBeNull();
  });

  it('shows the figures, the level, the species and the scan, as frame 58:5621 does', async () => {
    const api = exportApi();
    const { user } = arrange(api);
    await askForTheDialog(user);
    await confirm(user);
    api.answer('/publication/list_exported_packages', done([WRITTEN]));
    api.answer(
      '/desktop_shell/list_background_tasks',
      done([exportTask('77777777-8888-4999-8aaa-000000000002', 'Finished')]),
    );
    announceTasks(api);

    await screen.findByRole('heading', { name: 'Paquete listo' });

    for (const [label, value] of [
      ['Despliegues', '6'],
      ['Fotos y videos', '4 812'],
      ['Observaciones', '1 307'],
      ['Individuos identificados', '12'],
    ] as const) {
      expect(within(screen.getByRole('region', { name: label })).getByText(value)).toBeVisible();
    }
    const know = screen.getByRole('region', { name: READY_TEXTS.knowTitle });
    expect(within(know).getByText('solo campos Final, escrito en el paquete')).toBeVisible();
    expect(
      within(know).getByText(
        '4 especies, cada una al rango en que llegó a Final: Tapirus pinchaque, Puma concolor, Mazama rufina, Pecari tajacu',
      ),
    ).toBeVisible();
    expect(within(know).getByText(READY_TEXTS.tagsValue(1))).toBeVisible();
    expect(within(know).getByText(READY_TEXTS.reviewScanned)).toBeVisible();
    expect(within(know).getByText(READY_TEXTS.recordValue)).toBeVisible();
    expect(within(know).getByText('96 fotos con personas')).toBeVisible();
    expect(within(know).queryByText(READY_TEXTS.lock)).toBeNull();
  });

  it.each([
    [
      '+ expertas',
      'Final fields and expert answers',
      'campos Final y de expertas, escrito en el paquete',
      '4 especies, de campos Final o de la respuesta que la regla de consenso pone delante donde respondió una experta o un especialista: ',
    ],
    [
      'Humano',
      'every human answer',
      'todas las respuestas humanas, escrito en el paquete',
      '4 especies, de campos Final o de la respuesta que la regla de consenso pone delante donde respondió una persona: ',
    ],
    [
      'Modelo',
      'models only',
      'solo modelos, escrito en el paquete',
      '4 especies, según los modelos, en las categorías que su evaluación automatizó: ',
    ],
    [
      'Final',
      'Final fields',
      'solo campos Final, escrito en el paquete',
      '4 especies, cada una al rango en que llegó a Final: ',
    ],
  ] as const)(
    'says on the result how the level «%s» settled the evidence and the species',
    async (_, level, evidence, species) => {
      const api = exportApi().answer(
        '/publication/get_export_preview',
        done({ ...PREVIEW, evidence_level: level }),
      );
      await waitForTheTask(api);

      await finish(api, [WRITTEN]);

      expect(screen.getByText(evidence)).toBeVisible();
      expect(
        screen.getByText(
          `${species}Tapirus pinchaque, Puma concolor, Mazama rufina, Pecari tajacu`,
        ),
      ).toBeVisible();
    },
  );

  it('says on the result that only the references went in, and names no file as written', async () => {
    const api = exportApi().answer(
      '/publication/get_export_preview',
      done({ ...PREVIEW, left_out: [] }),
    );
    const { user } = arrange(api);
    await fillTheForm(user);
    await user.click(screen.getByRole('switch', { name: TEXTS.files }));
    await produce(user);
    await confirm(user);
    await screen.findByText(WRITING_TEXTS.waiting);

    await finish(api, [WRITTEN]);

    expect(
      within(screen.getByRole('region', { name: 'Referencias de fotos y videos' })).getByText(
        '4 812',
      ),
    ).toBeVisible();
    expect(
      screen.getByText('Los archivos de las fotos y videos: van solo sus referencias'),
    ).toBeVisible();
  });

  it('leaves out the row of what stayed out when nothing did', async () => {
    const api = exportApi().answer(
      '/publication/get_export_preview',
      done({ ...PREVIEW, left_out: [] }),
    );
    await waitForTheTask(api);

    await finish(api, [WRITTEN]);

    expect(screen.queryByText(READY_TEXTS.leftOut)).toBeNull();
  });

  it('says that PACHA scanned the files of a package that is locked only for people', async () => {
    const api = exportApi().answer(
      '/publication/get_export_preview',
      done({ ...PREVIEW, package_marks: ['InternalPeople'] }),
    );
    await waitForTheTask(api);

    await finish(api, [{ ...WRITTEN, locked: true }]);

    expect(screen.getByText(READY_TEXTS.reviewScanned)).toBeVisible();
    expect(screen.getByText(READY_TEXTS.lockValue('interno: personas'))).toBeVisible();
  });

  it('says that the scan was skipped for the exact places that she asked for, and names the lock', async () => {
    const api = exportApi().answer(
      '/publication/get_export_preview',
      done({ ...PREVIEW, package_marks: ['InternalExactCoordinates'] }),
    );
    const { user } = arrange(api);
    await screen.findByRole('button', { name: TEXTS.scope });
    await user.click(screen.getByRole('switch', { name: TEXTS.exactPlaces }));
    await typePassword(user, 'clave');
    await askForTheDialog(user);
    await confirm(user);
    api.answer('/publication/list_exported_packages', done([{ ...WRITTEN, locked: true }]));
    api.answer(
      '/desktop_shell/list_background_tasks',
      done([exportTask('77777777-8888-4999-8aaa-000000000003', 'Finished')]),
    );
    announceTasks(api);

    await screen.findByRole('heading', { name: 'Paquete listo' });

    expect(screen.getByText(READY_TEXTS.reviewExact)).toBeVisible();
    expect(screen.getByText(READY_TEXTS.lockValue('interno: coordenadas exactas'))).toBeVisible();
    expect(
      screen.getByText(/válido según Camtrap DP 1\.0\.2 · bloqueado con contraseña$/u),
    ).toBeVisible();
  });

  it('hands the top bar the level «Paquete listo» only once the package is written', async () => {
    const onBar = vi.fn<(bar: ScreenBar | undefined) => void>();
    const { api, user } = arrange(exportApi(), onBar);
    await askForTheDialog(user);
    await confirm(user);
    expect(onBar).not.toHaveBeenCalled();
    api.answer('/publication/list_exported_packages', done([WRITTEN]));
    api.answer(
      '/desktop_shell/list_background_tasks',
      done([exportTask('77777777-8888-4999-8aaa-000000000006', 'Finished')]),
    );
    announceTasks(api);

    await screen.findByRole('heading', { name: 'Paquete listo' });

    expect(onBar).toHaveBeenLastCalledWith({ crumbs: [{ label: 'Paquete listo' }] });
  });

  it('says that the package was written when the destination cannot be read afterwards', async () => {
    const api = exportApi();
    const { user } = arrange(api);
    await askForTheDialog(user);
    await confirm(user);
    api.answer('/publication/list_exported_packages', refused(503));
    api.answer(
      '/desktop_shell/list_background_tasks',
      done([exportTask('77777777-8888-4999-8aaa-000000000004', 'Finished')]),
    );
    announceTasks(api);

    expect(await screen.findByRole('heading', { name: 'Paquete listo' })).toBeVisible();
    expect(screen.getByRole('status')).toHaveTextContent(READY_TEXTS.unread(1));
  });

  it('starts another export from the page, with the default licences and nothing else', async () => {
    const api = exportApi();
    const { user } = arrange(api);
    await askForTheDialog(user);
    await confirm(user);
    api.answer('/publication/list_exported_packages', done([WRITTEN]));
    api.answer(
      '/desktop_shell/list_background_tasks',
      done([exportTask('77777777-8888-4999-8aaa-000000000005', 'Finished')]),
    );
    announceTasks(api);
    await screen.findByRole('heading', { name: 'Paquete listo' });

    await user.click(screen.getByRole('button', { name: READY_TEXTS.another }));

    expect(await screen.findByRole('textbox', { name: TEXTS.title })).toHaveValue('');
    expect(screen.getByRole('textbox', { name: TEXTS.destination })).toHaveValue('');
    expect(screen.getByRole('combobox', { name: TEXTS.dataLicence })).toHaveTextContent(
      'CC BY 4.0',
    );
    expect(screen.getByRole('combobox', { name: TEXTS.mediaLicence })).toHaveTextContent(
      TEXTS.licencePlaceholder,
    );
  });

  it('words a refusal of the call and returns to the form with the choices kept', async () => {
    const api = exportApi().answer('/publication/export_package', refused(422));
    const { user } = arrange(api);
    await askForTheDialog(user);

    await confirm(user);

    expect(await screen.findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.invalid);
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(screen.getByRole('textbox', { name: TEXTS.destination })).toHaveValue('/exportes');
  });

  it('writes nothing and says why when the tasks cannot be read before the call', async () => {
    const api = exportApi();
    const { user } = arrange(api);
    await askForTheDialog(user);
    api.answer('/desktop_shell/list_background_tasks', refused(503));

    await confirm(user);

    expect(await screen.findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.unavailable);
    expect(inputsOf(api, '/publication/export_package')).toEqual([]);
  });

  it('writes nothing and says why when the packages cannot be read before the call', async () => {
    const api = exportApi();
    const { user } = arrange(api);
    await askForTheDialog(user);
    api.answer('/publication/list_exported_packages', refused(403));

    await confirm(user);

    expect(await screen.findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.role);
    expect(inputsOf(api, '/publication/export_package')).toEqual([]);
  });

  it('says that the page cannot follow the work when the list of tasks fails meanwhile', async () => {
    const api = exportApi();
    const { user } = arrange(api);
    await askForTheDialog(user);
    await confirm(user);
    await screen.findByText(WRITING_TEXTS.waiting);

    api.answer('/desktop_shell/list_background_tasks', refused(503));
    announceTasks(api);

    expect(await screen.findByRole('alert')).toHaveTextContent(WRITING_TEXTS.readFailed);
  });

  it('reads the tasks again when she asks, after the last announcement met a failed read', async () => {
    const api = exportApi();
    const { user } = arrange(api);
    await askForTheDialog(user);
    await confirm(user);
    await screen.findByText(WRITING_TEXTS.waiting);
    api.answer('/desktop_shell/list_background_tasks', refused(503));
    announceTasks(api);
    await screen.findByRole('alert');
    api.answer('/publication/list_exported_packages', done([WRITTEN]));
    api.answer(
      '/desktop_shell/list_background_tasks',
      done([exportTask('77777777-8888-4999-8aaa-000000000009', 'Finished')]),
    );

    await user.click(screen.getByRole('button', { name: TEXTS.retry }));

    expect(await screen.findByRole('heading', { name: 'Paquete listo' })).toBeVisible();
  });
});

describe('UC-11 E3: the package fails the validation of Camtrap DP', WALK, () => {
  const LISTED = [
    problem(
      'ValidationError',
      'deploymentID',
      'the value is no unique identifier',
      'deployments.csv',
    ),
    problem('ValidationError', null, 'the table has no row', 'media.csv'),
  ];

  it('lists the errors and says that nothing reached the destination, when the task fails', async () => {
    const api = exportApi();
    const { user } = arrange(api);
    await askForTheDialog(user);
    await confirm(user);
    await screen.findByText(WRITING_TEXTS.waiting);
    api.answer('/publication/list_export_problems', done(LISTED));
    api.answer(
      '/desktop_shell/list_background_tasks',
      done([
        exportTask('77777777-8888-4999-8aaa-000000000006', 'Failed', { failure: 'validation' }),
      ]),
    );
    announceTasks(api);

    const band = await screen.findByRole('alert');

    expect(band).toHaveTextContent(PROBLEM_TEXTS.title);
    expect(band).toHaveTextContent(PROBLEM_TEXTS.description);
    const rows = within(band)
      .getAllByRole('listitem')
      .map((row) => row.textContent);
    expect(rows).toEqual([
      'No pasó la validación de Camtrap DP. the value is no unique identifier (archivo deployments.csv, campo deploymentID)',
      'No pasó la validación de Camtrap DP. the table has no row (archivo media.csv)',
    ]);
    expect(screen.getByRole('textbox', { name: TEXTS.destination })).toHaveValue('/exportes');
    expect(screen.queryByRole('heading', { name: 'Paquete listo' })).toBeNull();
    // No field is in error, so the keyboard lands on the band.
    expect(band.parentElement).toHaveFocus();
  });

  it('lists the errors when the call itself refuses with a failed validation', async () => {
    const api = exportApi().answer(
      '/publication/export_package',
      refused(409, { exception: 'PackageFailsValidation' }),
    );
    const { user } = arrange(api);
    await askForTheDialog(user);
    api.answer('/publication/list_export_problems', done(LISTED));

    await confirm(user);

    const band = await screen.findByRole('alert');
    expect(band).toHaveTextContent(PROBLEM_TEXTS.title);
    expect(screen.queryByRole('dialog')).toBeNull();
    // Radix hands the focus back one timer after the dialog left, so the check waits for it.
    await act(() => new Promise((resolve) => setTimeout(resolve, 0)));
    expect(band.parentElement).toHaveFocus();
  });

  it('says that the causes cannot be read when the task failed and the core names none', async () => {
    const api = exportApi();
    const { user } = arrange(api);
    await askForTheDialog(user);
    await confirm(user);
    await screen.findByText(WRITING_TEXTS.waiting);
    api.answer(
      '/desktop_shell/list_background_tasks',
      done([exportTask('77777777-8888-4999-8aaa-000000000007', 'Failed')]),
    );
    announceTasks(api);

    expect(await screen.findByRole('alert')).toHaveTextContent(WRITING_TEXTS.failedUnread);
  });

  it('lets her ask for the package again once the form is back', async () => {
    const api = exportApi();
    const { user } = arrange(api);
    await askForTheDialog(user);
    await confirm(user);
    await screen.findByText(WRITING_TEXTS.waiting);
    api.answer('/publication/list_export_problems', done(LISTED));
    api.answer(
      '/desktop_shell/list_background_tasks',
      done([exportTask('77777777-8888-4999-8aaa-000000000008', 'Failed')]),
    );
    announceTasks(api);
    await screen.findByRole('alert');

    await produce(user);

    expect(
      await screen.findByRole('dialog', { name: 'Antes de escribir el paquete' }),
    ).toBeVisible();
  });

  it.each(['Cancelled', 'Interrupted'] as const)(
    'says that nothing reached the destination when the task ends as %s',
    async (state) => {
      const api = exportApi();
      const { user } = arrange(api);
      await askForTheDialog(user);
      await confirm(user);
      await screen.findByText(WRITING_TEXTS.waiting);
      api.answer(
        '/desktop_shell/list_background_tasks',
        done([exportTask('77777777-8888-4999-8aaa-000000000009', state)]),
      );
      announceTasks(api);

      expect(await screen.findByText(WRITING_TEXTS.stopped)).toBeVisible();
      expect(screen.getByRole('textbox', { name: TEXTS.title })).toHaveValue(
        'Cámaras del sendero norte, 2025',
      );
    },
  );
});

describe('UC-11 V4: she sets the organisation’s default licences', WALK, () => {
  it('keeps «Usar estas licencias por defecto» off until both licences are chosen and one changed', async () => {
    const { user } = arrange();
    const save = await screen.findByRole('button', { name: TEXTS.saveDefaults });

    expect(save).toBeDisabled();
    await chooseLicence(user, TEXTS.mediaLicence, 'CC BY-NC 4.0');
    expect(save).toBeEnabled();
  });

  it('turns «Usar estas licencias por defecto» off again once both licences equal the defaults', async () => {
    const api = exportApi().answer(
      '/publication/get_default_licences',
      done({ data_licence: 'CC BY 4.0', media_licence: 'CC BY-NC 4.0' }),
    );
    const { user } = arrange(api);
    const save = await screen.findByRole('button', { name: TEXTS.saveDefaults });
    await chooseLicence(user, TEXTS.mediaLicence, 'CC0');
    expect(save).toBeEnabled();

    await chooseLicence(user, TEXTS.mediaLicence, `CC BY-NC 4.0 · ${TEXTS.byDefault}`);

    expect(save).toBeDisabled();
  });

  it('saves both licences, reads them again and marks the new default', async () => {
    const api = exportApi();
    const { user } = arrange(api);
    await screen.findByRole('button', { name: TEXTS.saveDefaults });
    await chooseLicence(user, TEXTS.dataLicence, 'CC0');
    await chooseLicence(user, TEXTS.mediaLicence, 'CC BY-NC 4.0');
    api.answer(
      '/publication/get_default_licences',
      done({ data_licence: 'CC0', media_licence: 'CC BY-NC 4.0' }),
    );

    await user.click(screen.getByRole('button', { name: TEXTS.saveDefaults }));

    expect(
      await screen.findByText(
        'Las licencias por defecto de la organización quedaron guardadas, firmadas por ti.',
      ),
    ).toBeVisible();
    expect(inputsOf(api, '/publication/set_default_licences')).toEqual([
      { coordinator: MEMBER, default_data_licence: 'CC0', default_media_licence: 'CC BY-NC 4.0' },
    ]);
    await waitFor(() => {
      expect(screen.getByRole('combobox', { name: TEXTS.dataLicence })).toHaveTextContent(
        'CC0 · por defecto de la organización',
      );
    });
    expect(screen.getByRole('combobox', { name: TEXTS.mediaLicence })).toHaveTextContent(
      'CC BY-NC 4.0 · por defecto de la organización',
    );
    expect(screen.getByRole('button', { name: TEXTS.saveDefaults })).toBeDisabled();
  });

  it('changes the licences of a single package without touching the defaults', async () => {
    const { api, user } = arrange();
    await fillTheForm(user);
    await chooseLicence(user, TEXTS.dataLicence, 'CC0');

    await produce(user);

    await screen.findByRole('dialog');
    expect(inputsOf(api, '/publication/set_default_licences')).toEqual([]);
    const sent = inputsOf(api, '/publication/get_export_preview')[0] as {
      request: { data_licence: string };
    };
    expect(sent.request.data_licence).toBe('CC0');
  });

  it('words a refusal of the save and keeps the old defaults', async () => {
    const api = exportApi().answer('/publication/set_default_licences', refused(403));
    const { user } = arrange(api);
    await screen.findByRole('button', { name: TEXTS.saveDefaults });
    await chooseLicence(user, TEXTS.mediaLicence, 'CC0');

    await user.click(screen.getByRole('button', { name: TEXTS.saveDefaults }));

    expect(await screen.findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.role);
    expect(screen.queryByText(TEXTS.defaultsSaved)).toBeNull();
    expect(screen.getByRole('combobox', { name: TEXTS.dataLicence })).toHaveTextContent(
      'CC BY 4.0 · por defecto de la organización',
    );
  });
});

// Answers a later read before an earlier one: while `held` is on, the next read of the
// background work keeps the answer of the moment it was asked until the test releases it.
class LateAnswer extends ExportCore {
  held = false;
  release: () => void = () => undefined;

  override async call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    const result = await super.call(path, input);
    if (path === '/desktop_shell/list_background_tasks' && this.held) {
      this.held = false;
      await new Promise<void>((resolve) => {
        this.release = resolve;
      });
    }
    return result;
  }
}

// A core that no longer knows the surveys that the list offers, as after another computer
// removed one.
class UnknownSurvey extends ExportCore {
  override call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    if (path === '/field_register/get_survey') {
      return Promise.resolve(refused(404));
    }
    return super.call(path, input);
  }
}

type PackagePreview = ExportPreview['packages'][number];

const TASK = '77777777-8888-4999-8aaa-00000000000b';

// The screen up to the page that waits for the task.
async function waitForTheTask(api: FakeLocalApi = exportApi()): Promise<{ user: UserEvent }> {
  const { user } = arrange(api);
  await askForTheDialog(user);
  await confirm(user);
  await screen.findByText(WRITING_TEXTS.waiting);
  return { user };
}

function listTasks(api: FakeLocalApi, ...parts: Parameters<typeof exportTask>[]): void {
  api.answer(
    '/desktop_shell/list_background_tasks',
    done(parts.map((args) => exportTask(...args))),
  );
  announceTasks(api);
}

async function finish(api: FakeLocalApi, packages: ExportedPackage[]): Promise<void> {
  api.answer('/publication/list_exported_packages', done(packages));
  listTasks(api, [TASK, 'Finished']);
  await screen.findByRole('button', { name: READY_TEXTS.another });
}

describe('the page that waits follows the newest word of the core', WALK, () => {
  it('drops an older read that answers after a newer one', async () => {
    const api = exportApi(new LateAnswer());
    await waitForTheTask(api);
    api.held = true;
    listTasks(api, [TASK, 'Running']);
    listTasks(api, [TASK, 'Queued']);
    expect(await screen.findByText(WRITING_TEXTS.queued)).toBeVisible();

    await act(async () => {
      api.release();
      await Promise.resolve();
    });

    expect(screen.getByText(WRITING_TEXTS.queued)).toBeVisible();
  });

  it('says that a task which stops is stopping', async () => {
    const api = exportApi();
    await waitForTheTask(api);

    listTasks(api, [TASK, 'Stopping']);

    expect(await screen.findByText(WRITING_TEXTS.stopping)).toBeVisible();
  });

  it('draws the progress bar only once the core counts units of work', async () => {
    const api = exportApi();
    await waitForTheTask(api);

    listTasks(api, [TASK, 'Running', { units_total: 0, units_done: 0 }]);
    await screen.findByText(WRITING_TEXTS.running);
    expect(screen.queryByRole('progressbar')).toBeNull();

    listTasks(api, [TASK, 'Running', { units_total: 40, units_done: 10 }]);
    expect(await screen.findByRole('progressbar')).toBeVisible();
  });

  it('keeps the last state of the task when a later read fails', async () => {
    const api = exportApi();
    await waitForTheTask(api);
    listTasks(api, [TASK, 'Running']);
    await screen.findByText(WRITING_TEXTS.running);

    api.answer('/desktop_shell/list_background_tasks', refused(500));
    announceTasks(api);

    expect(await screen.findByRole('alert')).toHaveTextContent(WRITING_TEXTS.readFailed);
    expect(screen.getByText(WRITING_TEXTS.running)).toBeVisible();
  });

  it('drops the failure once a read answers, and gives the heading the focus that its button held', async () => {
    const api = exportApi();
    const { user } = await waitForTheTask(api);
    api.answer('/desktop_shell/list_background_tasks', refused(503));
    announceTasks(api);
    const retry = await screen.findByRole('button', { name: TEXTS.retry });
    api.answer('/desktop_shell/list_background_tasks', done([exportTask(TASK, 'Running')]));

    await user.click(retry);

    await waitFor(() => {
      expect(screen.queryByRole('alert')).toBeNull();
    });
    expect(screen.queryByRole('button', { name: TEXTS.retry })).toBeNull();
    expect(screen.getByRole('heading', { name: WRITING_TEXTS.title })).toHaveFocus();
  });

  it('leaves the focus where she put it when a read answers again', async () => {
    const api = exportApi();
    await waitForTheTask(api);
    api.answer('/desktop_shell/list_background_tasks', refused(503));
    announceTasks(api);
    await screen.findByRole('alert');
    // A control outside the screen, as a row of the sidebar is.
    const elsewhere = document.body.appendChild(document.createElement('button'));
    elsewhere.focus();

    listTasks(api, [TASK, 'Running']);

    await waitFor(() => {
      expect(screen.queryByRole('alert')).toBeNull();
    });
    expect(elsewhere).toHaveFocus();
    elsewhere.remove();
  });
});

describe('the page «Paquete listo» says what this export wrote', WALK, () => {
  it('names every package that is new, in the plural, and the lock of any of them', async () => {
    const api = exportApi();
    await waitForTheTask(api);
    const locked: ExportedPackage = { ...WRITTEN, name: 'segundo-paquete', locked: true };

    await finish(api, [WRITTEN, locked]);

    expect(screen.getByRole('heading', { name: READY_TEXTS.title(2) })).toBeVisible();
    expect(
      screen.getByText(
        `${WRITTEN.name}, segundo-paquete · válido según Camtrap DP 1.0.2 · ${READY_TEXTS.locked}`,
      ),
    ).toBeVisible();
  });

  it('shows no earlier package as this one when the folder holds none that is new', async () => {
    const api = exportApi().answer('/publication/list_exported_packages', done([WRITTEN, EARLIER]));
    await waitForTheTask(api);

    await finish(api, [WRITTEN, EARLIER]);

    expect(screen.getByRole('heading', { name: 'Paquete listo' })).toBeVisible();
    expect(screen.getByRole('status')).toHaveTextContent(READY_TEXTS.unread(1));
    expect(screen.queryByText(new RegExp(WRITTEN.name, 'u'))).toBeNull();
  });

  it('heads each group of figures with its design when the export holds two', async () => {
    const [first] = PREVIEW.packages as [PackagePreview];
    const api = exportApi().answer(
      '/publication/get_export_preview',
      done({ ...PREVIEW, packages: [first, { ...first, design: 'simpleRandom' }] }),
    );
    await waitForTheTask(api);

    await finish(api, [WRITTEN, { ...WRITTEN, name: 'otro', design: 'simpleRandom' }]);

    for (const design of ['systematicRandom', 'simpleRandom'] as const) {
      expect(screen.getByRole('heading', { name: DESIGN_LABELS[design] })).toBeVisible();
    }
  });

  it('speaks of two packages when the export holds two and PACHA reads no name', async () => {
    const [first] = PREVIEW.packages as [PackagePreview];
    const api = exportApi().answer(
      '/publication/get_export_preview',
      done({ ...PREVIEW, packages: [first, { ...first, design: 'simpleRandom' }] }),
    );
    await waitForTheTask(api);

    await finish(api, []);

    expect(screen.getByRole('heading', { name: READY_TEXTS.title(2) })).toBeVisible();
    expect(screen.getByRole('status')).toHaveTextContent(READY_TEXTS.unread(2));
  });

  it('leaves out the row of tags when no field travels as a tag', async () => {
    const api = exportApi().answer(
      '/publication/get_export_preview',
      done({ ...PREVIEW, observation_tags: [] }),
    );
    await waitForTheTask(api);

    await finish(api, [WRITTEN]);

    expect(screen.queryByText(READY_TEXTS.tags)).toBeNull();
  });

  it('starts the next export with the licences that she had just set as defaults (V4)', async () => {
    const api = exportApi();
    const { user } = arrange(api);
    await fillTheForm(user);
    api.answer(
      '/publication/get_default_licences',
      done({ data_licence: 'CC BY 4.0', media_licence: 'CC BY-NC 4.0' }),
    );
    await user.click(screen.getByRole('button', { name: TEXTS.saveDefaults }));
    await screen.findByText(TEXTS.defaultsSaved);
    await produce(user);
    await confirm(user);
    await screen.findByText(WRITING_TEXTS.waiting);
    await finish(api, [WRITTEN]);

    await user.click(screen.getByRole('button', { name: READY_TEXTS.another }));

    expect(await screen.findByRole('combobox', { name: TEXTS.mediaLicence })).toHaveTextContent(
      'CC BY-NC 4.0 · por defecto de la organización',
    );
  });
});

describe('the form and the dialog keep the keyboard and the single ask', WALK, () => {
  it('says that the core does not answer when the check of the metadata cannot reach it', async () => {
    const api = exportApi().answer('/publication/list_export_problems', {
      outcome: CallOutcome.CoreUnavailable,
    });
    const { user } = arrange(api);
    await fillTheForm(user);

    await produce(user);

    expect(await screen.findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.noCore);
    expect(inputsOf(api, '/publication/get_export_preview')).toEqual([]);
  });

  it('shows why the surveys cannot be read, under the authors', async () => {
    const { user } = arrange(exportApi(new UnknownSurvey()));

    await chooseSurveys(user, 'Monitoreo 2025 · feb–jun 2025');

    expect(await screen.findByText(FAILURE_TEXTS.unknown)).toBeVisible();
    expect(screen.getByRole('textbox', { name: TEXTS.authors })).toHaveAttribute(
      'aria-invalid',
      'true',
    );
  });

  it('cancels the browser’s own submit of the form, which would reload the window', async () => {
    arrange();
    const form = (await screen.findByRole('button', { name: TEXTS.produce })).closest('form');
    if (form === null) {
      throw new Error('the button stands outside the form');
    }

    expect(fireEvent.submit(form)).toBe(false);
  });

  it('moves the focus to the refusal under the switch when it is the one field in error', async () => {
    const api = exportApi().answer(
      '/publication/list_export_problems',
      done([
        {
          kind: 'MetadataIncomplete',
          field: 'people files',
          message: 'the organisation allows no files of people',
          file: null,
        },
      ]),
    );
    const { user } = arrange(api);
    await fillTheForm(user);

    await produce(user);

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveFocus();
    });
  });

  it('marks the scope as wrong and moves the focus to it when she asks without one', async () => {
    const { user } = arrange();
    await screen.findByRole('button', { name: TEXTS.scope });

    await produce(user);

    const scope = screen.getByRole('button', { name: TEXTS.scope });
    await waitFor(() => {
      expect(scope).toHaveFocus();
    });
    expect(scope).toHaveAttribute('aria-invalid', 'true');
  });

  it('ticks «Todas las campañas» once every survey is ticked', async () => {
    const { user } = arrange();
    await chooseSurveys(user, TEXTS.scopeAll);

    await user.click(screen.getByRole('button', { name: TEXTS.scope }));

    expect(await screen.findByRole('menuitemcheckbox', { name: TEXTS.scopeAll })).toBeChecked();
  });

  it('writes once when she presses «Producir el paquete» twice in the dialog', async () => {
    const gated = new GatedCore('/desktop_shell/list_background_tasks');
    const api = exportApi(gated);
    const { user } = arrange(api);
    await askForTheDialog(user);

    await confirm(user);
    await confirm(user);
    act(() => {
      gated.open();
    });

    await screen.findByRole('heading', { name: WRITING_TEXTS.title });
    expect(inputsOf(api, '/publication/export_package')).toHaveLength(1);
  });

  it('gives the focus back to «Producir el paquete» when she cancels the dialog', async () => {
    const { user } = arrange();
    const dialog = await askForTheDialog(user);

    await user.click(within(dialog).getByRole('button', { name: 'Cancelar' }));

    await waitFor(() => {
      expect(screen.getByRole('button', { name: TEXTS.produce })).toHaveFocus();
    });
  });
});
