/**
 * Component tests of the screen «Conjuntos de datos» against a fake core, one group for each flow
 * of UC-38 and UC-08 that the screen serves.
 */

import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent, { type UserEvent } from '@testing-library/user-event';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';

import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { renderWithAnswers } from '../../testing/render-with-answers.ts';
import { DatasetVersions, type DatasetVersionsProps, viewerOf } from './DatasetVersions.tsx';
import { ListPage } from './ListPage.tsx';
import {
  FIRST_VERSION,
  IDS,
  MEMBER,
  OLD_VERSION,
  PREVIEW,
  PROPOSALS,
  SAVED,
  SECOND_VERSION,
  versionsApi,
} from './fixtures.ts';
import { FAILURE_TEXTS, ROLE_TEXTS, TEXTS } from './texts.ts';
import { CAP, type Decision, EMPTY_DRAFT, MERGE } from './version-view.ts';

// Radix's menus and selects ask the browser for pointer capture and scroll their options into
// view; jsdom lacks both, so the stand-ins exist only while these tests run.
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

async function arrange(
  api: FakeLocalApi = versionsApi(),
  props: Partial<DatasetVersionsProps> = {},
): Promise<{ api: FakeLocalApi; user: UserEvent }> {
  await renderWithAnswers(() => {
    render(
      <LocalApiProvider api={api}>
        <DatasetVersions member={MEMBER} coordinator practitioner={false} {...props} />
      </LocalApiProvider>,
    );
  });
  return { api, user: userEvent.setup() };
}

function inputsOf(api: FakeLocalApi, path: string): unknown[] {
  return api.calls.filter((call) => call.path === path).map((call) => call.input);
}

function refusedWith(status: number, body: object = {}) {
  return { outcome: CallOutcome.Refused, refusal: { status, body } } as never;
}

// Names the survey in the sentence; the species field comes chosen.
async function chooseSurvey(user: UserEvent): Promise<void> {
  await user.click(await screen.findByRole('button', { name: TEXTS.surveys }));
  await user.click(await screen.findByRole('menuitemcheckbox', { name: 'Monitoreo 2026' }));
  await user.keyboard('{Escape}');
}

async function openPreview(user: UserEvent): Promise<void> {
  await chooseSurvey(user);
  await user.click(screen.getByRole('button', { name: TEXTS.generate }));
  await screen.findByRole('heading', { level: 1, name: /^Vista previa: 3 categorías/u });
}

// From this call on, the core answers the read of a field's values only when the test releases
// it, so that the test sees a page between its data and their names.
function holdValues(api: FakeLocalApi): () => void {
  let release = (): void => undefined;
  const held = new Promise<void>((resolve) => {
    release = resolve;
  });
  const call = api.call.bind(api);
  api.call = (path, input) => {
    const result = call(path, input);
    return path === '/annotation/get_observation_field' ? held.then(() => result) : result;
  };
  return () => {
    release();
  };
}

async function save(user: UserEvent, line: string): Promise<void> {
  await user.click(screen.getByRole('button', { name: TEXTS.confirm }));
  const dialog = screen.getByRole('dialog', { name: TEXTS.lineTitle });
  if (line !== '') {
    await user.type(within(dialog).getByRole('textbox', { name: TEXTS.lineLabel }), line);
  }
  await user.click(within(dialog).getByRole('button', { name: TEXTS.save }));
}

// The walk that narrows the list types two dates and chooses from two menus. It takes about 0.7 s
// alone, and vitest's default of 5 s cut it in each of eight runs that shared one processor. Rule 10
// of docs/testing.md therefore gives each test of this group up to 20 s. The waits keep
// testing-library's 1 s, and a walk that hangs still fails (D-1119).
const WALK = { timeout: 20_000 };

describe('the list of versions (UC-38 main, V3, E1)', WALK, () => {
  it('shows each version with its scope, categories, test places and use', async () => {
    await arrange();

    // The first answers that this file reads: they show at once, or the opening ended too early.
    const header = screen.getByRole('rowheader', { name: /selva-2025-v1/u });
    const row = header.closest('tr');
    expect(row).not.toBeNull();
    const cells = within(row as HTMLElement)
      .getAllByRole('cell')
      .map((cell) => cell.textContent);
    expect(cells[0]).toBe('Monitoreo 2026');
    expect(cells[1]).toContain('2 · 2\u202F450 fotos');
    expect(cells[2]).toBe('PAR02 y RIV03');
    expect(cells[3]).toBe('1 entrenamiento · 1 evaluación');
    expect(header.textContent).toContain('12 etiquetas cambiaron desde que se guardó');
  });

  it('says what changed from the parent of the newest version', async () => {
    await arrange();

    const changes = await screen.findByRole('region', {
      name: 'Qué cambió de selva-2025-v1 a selva-2026-v2',
    });
    expect(changes.textContent).toContain('Categorías2→ 3 · se añadió Pava andina');
    expect(changes.textContent).toContain('Pistas en total122→ 159');
  });

  it('opens the report of a version with its categories named and its split notes', async () => {
    const { user } = await arrange();

    await user.click(await screen.findByRole('button', { name: 'Ver informe de selva-2026-v2' }));
    const report = await screen.findByRole('region', { name: 'Informe de selva-2026-v2' });

    await waitFor(() => {
      expect(report.textContent).toContain('Se añadió Pava andina');
    });
    expect(report.textContent).toContain('PAR03 tiene el 60\u00A0% de las pistas de prueba');
  });

  it('shows the versions no longer in use only when asked, newest first and marked (V3)', async () => {
    const { api, user } = await arrange();
    await screen.findByRole('rowheader', { name: /selva-2025-v1/u });
    expect(inputsOf(api, '/models/list_dataset_versions_no_longer_in_use')).toEqual([]);

    await user.click(screen.getByRole('button', { name: 'Mostrar las antiguas (1)' }));

    await screen.findByRole('rowheader', { name: /selva-2024-v1.*ya no se usa/u });
    expect(
      screen
        .getAllByRole('rowheader', { name: /^Ver informe|^selva/u })
        .map((h) => h.textContent.slice(0, 13)),
    ).toEqual(['selva-2026-v2', 'selva-2025-v1', 'selva-2024-v1']);
    expect(screen.queryByRole('button', { name: /Mostrar las antiguas/u })).toBeNull();
  });

  it('lists a hidden version at its own date among those in use (V3)', async () => {
    const between = { ...OLD_VERSION, generated_on: '2026-01-15' };
    const { user } = await arrange(
      versionsApi().answer('/models/list_dataset_versions_no_longer_in_use', {
        outcome: CallOutcome.Done,
        answer: [between],
      }),
    );
    await screen.findByRole('rowheader', { name: /selva-2025-v1/u });

    await user.click(screen.getByRole('button', { name: 'Mostrar las antiguas (1)' }));

    await screen.findByRole('rowheader', { name: /selva-2024-v1/u });
    expect(
      screen
        .getAllByRole('rowheader', { name: /^selva|^Ver informe/u })
        .map((header) => header.textContent.slice(0, 13)),
    ).toEqual(['selva-2026-v2', 'selva-2024-v1', 'selva-2025-v1']);
  });

  it('narrows the list by survey and by a whole period only', async () => {
    const { api, user } = await arrange();
    await screen.findByRole('rowheader', { name: /selva-2025-v1/u });

    await user.type(screen.getByLabelText('Periodo desde'), '2026-01-01');
    await user.type(screen.getByLabelText('Periodo hasta'), '2026-12-31');
    await user.click(screen.getByRole('combobox', { name: TEXTS.filterField }));
    await user.click(await screen.findByRole('option', { name: 'Especie' }));
    await user.click(screen.getByRole('combobox', { name: TEXTS.filterSurvey }));
    await user.click(await screen.findByRole('option', { name: 'Monitoreo 2026' }));

    await waitFor(() => {
      expect(inputsOf(api, '/models/get_dataset_version_listing').at(-1)).toEqual({
        member: MEMBER,
        survey: IDS.survey,
        target_field: IDS.species,
        period: { start: '2026-01-01', end: '2026-12-31' },
      });
    });
  });

  it('filters by no period while it ends before it starts', async () => {
    const { api, user } = await arrange();
    await screen.findByRole('rowheader', { name: /selva-2025-v1/u });

    await user.type(screen.getByLabelText('Periodo desde'), '2026-12-31');
    await user.type(screen.getByLabelText('Periodo hasta'), '2026-01-01');

    expect(inputsOf(api, '/models/get_dataset_version_listing').at(-1)).toMatchObject({
      period: null,
    });
    expect(screen.getByText(TEXTS.backwardPeriod)).toBeVisible();
  });

  it('searches a version by its name', async () => {
    const { user } = await arrange();
    await screen.findByRole('rowheader', { name: /selva-2025-v1/u });

    await user.type(screen.getByRole('searchbox', { name: TEXTS.search }), '2026');

    expect(screen.queryByRole('rowheader', { name: /selva-2025-v1/u })).toBeNull();
    expect(screen.getByRole('rowheader', { name: /selva-2026-v2/u })).toBeVisible();
  });

  it.each([
    [0, TEXTS.noneMatch],
    [2, TEXTS.noneInUse],
  ])('says so when nothing matches and %s versions are left out (E1)', async (leftOut, text) => {
    await arrange(
      versionsApi().answer('/models/get_dataset_version_listing', {
        outcome: CallOutcome.Done,
        answer: { versions: [], versions_left_out: leftOut },
      }),
    );

    expect(await screen.findByText(text)).toBeVisible();
  });

  it('says that no version matches at all once the old ones are shown (E1, V3)', async () => {
    const { user } = await arrange();
    await screen.findByRole('rowheader', { name: /selva-2025-v1/u });
    await user.click(screen.getByRole('button', { name: 'Mostrar las antiguas (1)' }));
    await screen.findByRole('rowheader', { name: /selva-2024-v1/u });

    await user.type(screen.getByRole('searchbox', { name: TEXTS.search }), 'páramo');

    expect(screen.getByText(TEXTS.noneMatch)).toBeVisible();
  });

  it.each([
    [true, '/annotation/list_observation_fields' as const],
    [false, '/annotation/list_target_fields' as const],
  ])(
    'says why no version can be asked for when the fields cannot be read (coordinator %s)',
    async (coordinator, path) => {
      await arrange(versionsApi().answer(path, refusedWith(501)), { coordinator });

      // The same failed read brings a second alert, on the names that the list cannot show.
      expect(screen.getAllByRole('alert').map((alert) => alert.textContent)).toContain(
        FAILURE_TEXTS.notBuilt,
      );
      expect(screen.getByRole('button', { name: TEXTS.generate })).toBeDisabled();
    },
  );

  it('words a refusal of the role and lets the person try again', async () => {
    const api = versionsApi().answer('/models/get_dataset_version_listing', refusedWith(403));
    const { user } = await arrange(api);
    expect(await screen.findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.role);

    api.answer('/models/get_dataset_version_listing', {
      outcome: CallOutcome.Done,
      answer: { versions: [FIRST_VERSION], versions_left_out: 0 },
    });
    await user.click(screen.getByRole('button', { name: TEXTS.retry }));

    expect(await screen.findByRole('rowheader', { name: /selva-2025-v1/u })).toBeVisible();
  });

  it('asks a person to identify herself and reads nothing', async () => {
    const { api } = await arrange(versionsApi(), { member: undefined });

    expect(screen.getByText(TEXTS.noMember)).toBeVisible();
    expect(api.calls).toEqual([]);
  });
});

describe('the sentence and the preview (UC-08 main 1 and 2)', () => {
  it('keeps the sentence and says what it lacks until a scope is chosen', async () => {
    const { api, user } = await arrange();
    await screen.findByRole('rowheader', { name: /selva-2025-v1/u });

    await user.click(screen.getByRole('button', { name: TEXTS.generate }));

    expect(screen.getByRole('alert')).toHaveTextContent(TEXTS.noScope);
    expect(screen.getByRole('button', { name: TEXTS.surveys })).toHaveFocus();
    expect(inputsOf(api, '/models/get_dataset_preview')).toEqual([]);
  });

  it('asks the coordination its own reads and names categories, fields and stations', async () => {
    const { api, user } = await arrange();

    await openPreview(user);

    expect(
      await screen.findByRole('rowheader', { name: /Margay.*Leopardus wiedii/u }),
    ).toBeVisible();
    expect(inputsOf(api, '/models/get_dataset_preview')[0]).toMatchObject({
      request: { target_fields: [IDS.species], scope: { surveys: [IDS.survey] } },
    });
    const split = screen.getByRole('region', { name: TEXTS.split });
    expect(split.textContent).toContain('Prueba en 2 de 8 lugares');
    expect(
      within(within(split).getByRole('list', { name: TEXTS.testPlaces }))
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual(['PAR02', 'RIV03']);
    expect(split.textContent).toContain(TEXTS.localitiesNote);
    expect(split.textContent).toContain('Pasó el sorteo n.º 3.');
    expect(inputsOf(api, '/annotation/list_job_values')).toEqual([]);
    expect(screen.getByRole('region', { name: TEXTS.agreement }).textContent).toContain(
      'α Especie 0,84',
    );
  });

  it('asks an ML practitioner her own reads and numbers the stations', async () => {
    const { api, user } = await arrange(versionsApi(), { coordinator: false });

    await openPreview(user);

    expect(await screen.findByRole('rowheader', { name: /Margay/u })).toBeVisible();
    const split = screen.getByRole('region', { name: TEXTS.split });
    expect(
      within(within(split).getByRole('list', { name: TEXTS.testPlaces }))
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual(['estación 1', 'estación 2']);
    expect(inputsOf(api, '/field_register/list_deployments')).toEqual([]);
    expect(inputsOf(api, '/annotation/get_observation_field')).toEqual([]);
    expect(inputsOf(api, '/annotation/list_job_values')[0]).toEqual({
      ml_practitioner: MEMBER,
      job: IDS.species,
    });
  });

  it('shows how PACHA drew the stations on request', async () => {
    const { user } = await arrange();
    await openPreview(user);
    expect(screen.queryByRole('dialog')).toBeNull();

    await user.click(screen.getByRole('button', { name: TEXTS.howDrawn }));

    const dialog = screen.getByRole('dialog', { name: TEXTS.howTitle });
    const items = (list: HTMLElement): (string | null)[] =>
      within(list)
        .getAllByRole('listitem')
        .map((item) => item.textContent);
    expect(items(within(dialog).getByRole('list', { name: 'Estaciones de localidad 2' }))).toEqual([
      'PAR01valida',
      'PAR02prueba',
      'PAR03entrena',
      'PAR04entrena',
    ]);
    expect(dialog.textContent).toContain('localidad 2 · bosque montano');
    expect(items(first(within(dialog).getAllByRole('list')))[0]).toBe('RIV03prueba');

    // The dialog only explains, so it asks for no decision.
    expect(
      within(dialog)
        .getAllByRole('button')
        .map((button) => button.textContent),
    ).toEqual([TEXTS.back, '']);
    await user.keyboard('{Escape}');

    expect(screen.getByRole('button', { name: TEXTS.howDrawn })).toHaveFocus();
  });

  it('lists near-identical media and the warning of no agreement (E4, E5)', async () => {
    const { user } = await arrange(
      versionsApi().answer('/models/get_dataset_preview', {
        outcome: CallOutcome.Done,
        answer: {
          ...PREVIEW,
          near_identical_groups: [
            { media: everyMedium(800), stations: IDS.stations.slice(0, 2), tracks: 1 },
          ],
          label_quality: { ...PREVIEW.label_quality, agreement: [] },
        },
      }),
    );

    await openPreview(user);

    expect(screen.getByText(TEXTS.noAgreement)).toBeVisible();
    expect(screen.getByRole('region', { name: TEXTS.nearIdentical }).textContent).toContain(
      '1 pista en total',
    );
  });

  it.each([
    ['OnlyModelsAnalysedScope', TEXTS.onlyModels],
    ['NoFieldMeetsEvidenceLevel', TEXTS.noneMeets],
  ] as const)(
    'says why nothing can be trained on for %s and forbids saving (E1)',
    async (reason, words) => {
      const { user } = await arrange(
        versionsApi().answer('/models/get_dataset_preview', {
          outcome: CallOutcome.Done,
          answer: { ...PREVIEW, categories: [], nothing_to_train_on: reason },
        }),
      );
      await chooseSurvey(user);

      await user.click(screen.getByRole('button', { name: TEXTS.generate }));

      expect(await screen.findByRole('alert')).toHaveTextContent(words);
      expect(screen.getByRole('button', { name: TEXTS.confirm })).toBeDisabled();
    },
  );

  it('forbids saving a preview that holds no category', async () => {
    const { user } = await arrange(
      versionsApi().answer('/models/get_dataset_preview', {
        outcome: CallOutcome.Done,
        answer: { ...PREVIEW, categories: [] },
      }),
    );
    await chooseSurvey(user);

    await user.click(screen.getByRole('button', { name: TEXTS.generate }));

    expect(await screen.findByRole('button', { name: TEXTS.confirm })).toBeDisabled();
  });

  it('words a preview that fails and reads it again on request', async () => {
    const api = versionsApi().answer('/models/get_dataset_preview', refusedWith(501));
    const { user } = await arrange(api);
    await chooseSurvey(user);
    await user.click(screen.getByRole('button', { name: TEXTS.generate }));
    expect(await screen.findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.notBuilt);

    api.answer('/models/get_dataset_preview', { outcome: CallOutcome.Done, answer: PREVIEW });
    await user.click(screen.getByRole('button', { name: TEXTS.retry }));

    expect(await screen.findByRole('heading', { level: 1, name: /^Vista previa/u })).toBeVisible();
  });
});

function everyMedium(count: number): string[] {
  return Array.from({ length: count }, (_, at) => `medium-${String(at)}`);
}

function first(elements: readonly HTMLElement[]): HTMLElement {
  const [element] = elements;
  if (element === undefined) {
    throw new Error('Nothing matched.');
  }
  return element;
}

describe('the fixes of the preview (UC-08 V2, E2, E7)', () => {
  it('sends the confirmed proposals and draws the preview again (V2)', async () => {
    const { api, user } = await arrange();
    await openPreview(user);

    await user.click(await screen.findByRole('button', { name: TEXTS.review }));
    await user.click(screen.getByRole('button', { name: TEXTS.apply }));

    await waitFor(() => {
      expect(inputsOf(api, '/models/get_dataset_preview')).toHaveLength(2);
    });
    const merge = { action: 'merge into coarser rank', training_crop_cap: null };
    expect(inputsOf(api, '/models/get_dataset_preview')[1]).toMatchObject({
      request: {
        decisions: [
          { ...merge, category: PROPOSALS[0]?.category },
          // The core merges only what carries a decision, so the tigrillo goes too (V2.1).
          { ...merge, category: { value: IDS.oncilla } },
        ],
      },
    });
  });

  it('asks for a whole number before it caps the larger categories (V2)', async () => {
    const { api, user } = await arrange();
    await openPreview(user);
    await user.click(await screen.findByRole('button', { name: TEXTS.adjust }));
    await user.click(first(screen.getAllByRole('radio', { name: new RegExp(TEXTS.cap, 'u') })));

    await user.click(screen.getByRole('button', { name: TEXTS.apply }));
    expect(screen.getByText(TEXTS.capRequired)).toBeVisible();
    expect(inputsOf(api, '/models/get_dataset_preview')).toHaveLength(1);

    await user.type(screen.getByRole('textbox', { name: /Recortes de entrenamiento/u }), '200');
    await user.click(screen.getByRole('button', { name: TEXTS.apply }));

    await waitFor(() => {
      expect(inputsOf(api, '/models/get_dataset_preview')[1]).toMatchObject({
        request: { decisions: [{ action: 'cap training crops', training_crop_cap: 200 }] },
      });
    });
  });

  it('shows the earlier cap of a category and takes it back when left as it is', async () => {
    const { api, user } = await arrange();
    await openPreview(user);
    const reopen = async (): Promise<void> => {
      await user.click(await screen.findByRole('button', { name: TEXTS.adjust }));
    };
    await reopen();
    await user.click(first(screen.getAllByRole('radio', { name: new RegExp(TEXTS.cap, 'u') })));
    await user.type(screen.getByRole('textbox', { name: /Recortes de entrenamiento/u }), '200');
    await user.click(screen.getByRole('button', { name: TEXTS.apply }));

    await reopen();
    expect(screen.getByRole('textbox', { name: /Recortes de entrenamiento/u })).toHaveValue('200');
    await user.click(first(screen.getAllByRole('radio', { name: new RegExp(TEXTS.leave, 'u') })));
    await user.click(screen.getByRole('button', { name: TEXTS.apply }));

    await waitFor(() => {
      expect(inputsOf(api, '/models/get_dataset_preview')[2]).toMatchObject({
        request: { decisions: [] },
      });
    });
  });

  it('proposes no more for a category that she capped (V2)', async () => {
    const { user } = await arrange();
    await openPreview(user);
    await user.click(await screen.findByRole('button', { name: TEXTS.review }));
    await user.click(screen.getByRole('radio', { name: new RegExp(TEXTS.cap, 'u') }));
    await user.type(screen.getByRole('textbox', { name: /Recortes de entrenamiento/u }), '200');

    await user.click(screen.getByRole('button', { name: TEXTS.apply }));

    await screen.findByRole('heading', { level: 1, name: /^Vista previa: 3 categorías/u });
    expect(screen.queryByRole('button', { name: TEXTS.review })).toBeNull();
  });

  it('keeps a category with no test place, or drops it, naming its stations (E2)', async () => {
    const { api, user } = await arrange();
    await openPreview(user);
    await user.click(screen.getByRole('button', { name: 'Revisar las categorías' }));
    const dialog = screen.getByRole('dialog', { name: TEXTS.noPlaceTitle });
    expect(dialog.textContent).toContain('Registrada en PAR03 y PAR04.');

    await user.click(within(dialog).getByRole('radio', { name: new RegExp(TEXTS.drop, 'u') }));
    await user.click(within(dialog).getByRole('button', { name: TEXTS.apply }));

    await waitFor(() => {
      expect(inputsOf(api, '/models/get_dataset_preview')[1]).toMatchObject({
        request: { decisions: [{ action: 'drop', category: { value: IDS.pava } }] },
      });
    });
  });

  it('keeps an earlier decision when she confirms a proposal (V2, E2)', async () => {
    const { api, user } = await arrange();
    await openPreview(user);
    await user.click(screen.getByRole('button', { name: 'Revisar las categorías' }));
    await user.click(screen.getByRole('radio', { name: new RegExp(TEXTS.drop, 'u') }));
    await user.click(screen.getByRole('button', { name: TEXTS.apply }));

    await user.click(await screen.findByRole('button', { name: TEXTS.review }));
    await user.click(screen.getByRole('button', { name: TEXTS.apply }));

    await waitFor(() => {
      expect(inputsOf(api, '/models/get_dataset_preview')[2]).toMatchObject({
        request: {
          decisions: [
            { action: 'drop', category: { value: IDS.pava } },
            { action: 'merge into coarser rank', category: { value: IDS.margay } },
            { action: 'merge into coarser rank', category: { value: IDS.oncilla } },
          ],
        },
      });
    });
  });

  it('counts the other proposals beyond the first (V2)', async () => {
    const [first] = PROPOSALS;
    const second = { ...first, category: { field: IDS.species, value: IDS.oncilla } };
    const { user } = await arrange(
      versionsApi().answer('/models/list_category_proposals', {
        outcome: CallOutcome.Done,
        answer: [...PROPOSALS, second] as never,
      }),
    );
    await openPreview(user);

    expect(await screen.findByText(/en Leopardus\. Y 1 más\./u)).toBeVisible();
  });

  it('words a failed read of the proposals instead of a preview without them (V2)', async () => {
    const { user } = await arrange(
      versionsApi().answer('/models/list_category_proposals', refusedWith(503)),
    );
    await chooseSurvey(user);

    await user.click(screen.getByRole('button', { name: TEXTS.generate }));

    expect(await screen.findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.unavailable);
    expect(screen.queryByRole('heading', { level: 1, name: /^Vista previa: 3/u })).toBeNull();
  });

  it('asks for a whole number above zero to cap the categories (V2)', async () => {
    const { user } = await arrange();
    await openPreview(user);
    await user.click(await screen.findByRole('button', { name: TEXTS.review }));
    await user.click(screen.getByRole('radio', { name: new RegExp(TEXTS.cap, 'u') }));
    await user.type(screen.getByRole('textbox', { name: /Recortes de entrenamiento/u }), '0');

    await user.click(screen.getByRole('button', { name: TEXTS.apply }));

    expect(screen.getByText(TEXTS.capRequired)).toBeVisible();
  });

  it('keeps the category and sends no decision for it (E2)', async () => {
    const { api, user } = await arrange();
    await openPreview(user);
    await user.click(screen.getByRole('button', { name: 'Revisar las categorías' }));

    await user.click(screen.getByRole('button', { name: TEXTS.apply }));

    expect(screen.queryByRole('dialog')).toBeNull();
    expect(inputsOf(api, '/models/get_dataset_preview')).toHaveLength(1);
  });

  it('says how many draws failed when none passes (E7)', async () => {
    const { user } = await arrange(
      versionsApi().answer('/models/get_dataset_preview', {
        outcome: CallOutcome.Done,
        answer: {
          ...PREVIEW,
          split: { ...PREVIEW.split, draws_made: 100000 },
          failed_checks: [
            { check: 'EveryCategoryAtHeldBackStation', station: null, test_share: null },
          ],
        },
      }),
    );
    await openPreview(user);
    const split = screen.getByRole('region', { name: TEXTS.split });
    expect(split.textContent).toContain('PACHA hizo 100\u202F000 sorteos y ninguno pasa');
    expect(split.textContent).not.toContain('Pasó el sorteo');

    await user.click(screen.getByRole('button', { name: 'Revisar las categorías' }));

    expect(
      screen.getByRole('dialog', { name: 'Ningún reparto pasa tras 100\u202F000 sorteos' }),
    ).toBeVisible();
  });
});

describe('a page whose names are still being read', () => {
  it('keeps back the report and the changes of the list', async () => {
    const api = versionsApi();
    const release = holdValues(api);
    const { user } = await arrange(api);

    await user.click(await screen.findByRole('button', { name: 'Ver informe de selva-2026-v2' }));

    expect(screen.queryByRole('region', { name: 'Informe de selva-2026-v2' })).toBeNull();
    expect(screen.queryByRole('region', { name: /^Qué cambió/u })).toBeNull();
    expect(screen.getByText(TEXTS.loading)).toBeVisible();
    release();
    expect(await screen.findByRole('region', { name: 'Informe de selva-2026-v2' })).toBeVisible();
    expect(screen.getByRole('region', { name: /^Qué cambió/u })).toBeVisible();
  });

  it('keeps back the preview', async () => {
    const { api, user } = await arrange();
    await chooseSurvey(user);
    const release = holdValues(api);

    await user.click(screen.getByRole('button', { name: TEXTS.generate }));
    // The list read the deployments once, so the second read says that the preview has arrived.
    await waitFor(() => {
      expect(inputsOf(api, '/field_register/list_deployments')).toHaveLength(2);
    });

    expect(screen.queryByRole('heading', { level: 1, name: /^Vista previa/u })).toBeNull();
    expect(screen.getByText(TEXTS.loading)).toBeVisible();
    release();
    expect(
      await screen.findByRole('rowheader', { name: /Margay.*Leopardus wiedii/u }),
    ).toBeVisible();
  });

  it('keeps back the details of the saved version', async () => {
    const { api, user } = await arrange();
    await openPreview(user);
    const release = holdValues(api);

    await save(user, 'selva-2026');
    // The list and the preview read the deployments once each, so the third read says that the
    // saved version has arrived.
    await waitFor(() => {
      expect(inputsOf(api, '/field_register/list_deployments')).toHaveLength(3);
    });

    expect(screen.queryByRole('region', { name: TEXTS.details })).toBeNull();
    expect(screen.getByText(TEXTS.loading)).toBeVisible();
    release();
    expect(await screen.findByRole('region', { name: TEXTS.details })).toBeVisible();
  });
});

describe('what the screen says when something is missing', () => {
  const previewWith = (changes: object): FakeLocalApi =>
    versionsApi().answer('/models/get_dataset_preview', {
      outcome: CallOutcome.Done,
      answer: { ...PREVIEW, ...changes },
    });

  it('says that the split sets no station apart and fails its share (E3)', async () => {
    const { user } = await arrange(
      previewWith({ split: { ...PREVIEW.split, held_back_stations: [] } }),
    );

    await openPreview(user);

    expect(screen.getByText(/Ningún lugar se aparta/u)).toBeVisible();
  });

  it('says that too few test places miss the minimum', async () => {
    const { user } = await arrange(
      previewWith({
        failed_checks: [{ check: 'MinimumHeldBackStations', station: null, test_share: null }],
      }),
    );

    await openPreview(user);

    expect(screen.getByText(/no llega al mínimo/u)).toBeVisible();
  });

  it('counts the photos of people and compares categories only when there are two', async () => {
    const { user } = await arrange(previewWith({ categories: PREVIEW.categories.slice(0, 1) }));
    await chooseSurvey(user);

    await user.click(screen.getByRole('button', { name: TEXTS.generate }));

    expect(await screen.findByText(/46 con personas, fuera del conjunto/u)).toBeVisible();
    expect(screen.queryByText(/Desbalance/u)).toBeNull();
  });

  it('asks for no proposals when no category is thin', async () => {
    const { api, user } = await arrange(
      previewWith({
        categories: PREVIEW.categories.map((found) => ({ ...found, warnings: [] })),
      }),
    );

    await openPreview(user);

    expect(inputsOf(api, '/models/list_category_proposals')).toEqual([]);
  });

  it('words a saved version that has no groups, draw, agreement or exclusions', async () => {
    const { user } = await arrange(
      versionsApi().answer('/models/get_last_dataset_version', {
        outcome: CallOutcome.Done,
        answer: {
          ...SAVED,
          parent_version: IDS.saved,
          author: IDS.tapir,
          split: { ...SAVED.split, groups: [], random_order: [] },
          agreement: [],
          media_excluded: [],
        },
      }),
      { signature: 'Nora Salcedo, coordinación' },
    );
    await openPreview(user);

    await user.click(screen.getByRole('button', { name: TEXTS.confirm }));
    await user.type(screen.getByRole('textbox', { name: TEXTS.lineLabel }), 'selva-2026');
    await user.click(screen.getByRole('button', { name: TEXTS.save }));

    // The details come after the names of their fields and stations, later than the header.
    expect(await screen.findByText(/^prueba en PAR02 y RIV03/u)).toBeVisible();
    expect(screen.getByText(/otra persona · hash/u)).toBeVisible();
    expect(screen.queryByText(/primera de la línea/u)).toBeNull();
    expect(screen.getByText('sin grupos: la versión no tiene reparto justo')).toBeVisible();
    expect(screen.getByText('sin sorteo')).toBeVisible();
    expect(screen.getByText(TEXTS.noTargetAgreement)).toBeVisible();
    expect(screen.getByText('ninguna')).toBeVisible();
  });

  it('says that a version without a new place has no test there, and counts its frames', async () => {
    const { user } = await arrange(
      versionsApi().answer('/models/get_last_dataset_version', {
        outcome: CallOutcome.Done,
        answer: { ...SAVED, no_test_at_new_place: true, frames_per_second: 2 },
      }),
    );
    await openPreview(user);

    await save(user, 'selva-2026');

    const details = await screen.findByRole('region', { name: TEXTS.details });
    expect(details.textContent).toContain('ningún lugar apartado');
    expect(details.textContent).toContain('2 cuadros por segundo de video');
  });

  it('forgets the decisions of a scope when the scope changes', async () => {
    const { api, user } = await arrange();
    await openPreview(user);
    await user.click(screen.getByRole('button', { name: 'Revisar las categorías' }));
    await user.click(first(screen.getAllByRole('radio', { name: new RegExp(TEXTS.drop, 'u') })));
    await user.click(screen.getByRole('button', { name: TEXTS.apply }));
    await user.click(await screen.findByRole('button', { name: TEXTS.abandon }));
    await screen.findByRole('rowheader', { name: /selva-2025-v1/u });

    await user.click(screen.getByRole('button', { name: TEXTS.generate }));

    // The abandoned scope and its decisions are gone, so the sentence asks for a survey again.
    expect(screen.getByRole('alert')).toHaveTextContent(TEXTS.noScope);
    expect(inputsOf(api, '/models/get_dataset_preview')).toHaveLength(2);
  });

  it('signs as the person who entered and reads as the coordination only with that role', () => {
    const trainer = { displayName: 'Tadeo Ruales', roles: ['ML practitioner'] };
    const nora = { displayName: 'Nora Salcedo', roles: ['coordinator'] };

    expect(viewerOf(trainer as never)).toEqual({
      coordinator: false,
      practitioner: true,
      signature: `Tadeo Ruales, ${ROLE_TEXTS['ML practitioner']}`,
    });
    expect(viewerOf(nora as never)).toMatchObject({ coordinator: true, practitioner: false });
    expect(viewerOf(undefined)).toEqual({
      coordinator: false,
      practitioner: false,
      signature: undefined,
    });
  });
});

describe('saving, abandoning and exporting (UC-08 main 4 and 5, E3, V3, V5)', () => {
  it('saves the version under a new line and shows it with its export', async () => {
    const { api, user } = await arrange(versionsApi(), { signature: 'Nora Salcedo, coordinación' });
    await openPreview(user);

    await save(user, ' selva-2026 ');

    expect(await screen.findByRole('heading', { level: 1, name: 'selva-2026-v1' })).toBeVisible();
    expect(inputsOf(api, '/models/generate_dataset_version')[0]).toMatchObject({
      line_name: 'selva-2026',
      request: { confirmed_without_fair_split: false },
    });
    const details = await screen.findByRole('region', { name: TEXTS.details });
    await waitFor(() => {
      expect(details.textContent).toContain('prueba en PAR02 y RIV03');
    });
    expect(details.textContent).not.toContain('sorteo n.º');
    expect(details.textContent).toContain('1 foto con personas');
    expect(details.textContent).toContain('1 cuadro por segundo de video');
    expect(
      screen.getByText('Versión guardada. Nora Salcedo, coordinación · hash 9f2c41e0'),
    ).toBeVisible();

    await user.click(screen.getByRole('button', { name: TEXTS.exportButton }));

    expect(await screen.findByRole('status')).toHaveTextContent(
      'dataset-versions/9f2c41e0. Lleva anotaciones COCO Camera Traps y sumas de control.',
    );
    expect(inputsOf(api, '/models/get_dataset_export')).toEqual([
      { member: MEMBER, dataset_version: SAVED.version, for_publication: false },
    ]);
  });

  it('warns of no fair split and confirms it with the save (E3)', async () => {
    const { api, user } = await arrange(
      versionsApi().answer('/models/get_dataset_preview', {
        outcome: CallOutcome.Done,
        answer: {
          ...PREVIEW,
          split: { ...PREVIEW.split, held_back_stations: [], groups: [] },
          fair_split_warning: {
            reason: 'TooFewStationsToHoldBack',
            stations_in_scope: 2,
            minimum_stations: 3,
          },
        },
      }),
    );
    await openPreview(user);
    expect(screen.getByText(/El alcance tiene 2 estaciones y hacen falta 3/u)).toBeVisible();

    await save(user, 'selva-2026');

    expect(inputsOf(api, '/models/generate_dataset_version')[0]).toMatchObject({
      request: { confirmed_without_fair_split: true },
    });
  });

  it('sends one save while the first is under way', async () => {
    const api = versionsApi();
    const call = api.call.bind(api);
    // The save never answers, so the dialog stays open for a second click.
    api.call = (path, input) => {
      const result = call(path, input);
      return path === '/models/generate_dataset_version' ? new Promise(() => undefined) : result;
    };
    const { user } = await arrange(api);
    await openPreview(user);
    await save(user, 'selva-2026');

    await user.click(screen.getByRole('button', { name: TEXTS.save }));

    expect(inputsOf(api, '/models/generate_dataset_version')).toHaveLength(1);
  });

  it('asks for a line name and reports one that is taken', async () => {
    const { api, user } = await arrange(
      versionsApi().answer(
        '/models/generate_dataset_version',
        refusedWith(409, { exception: 'LineNameTaken' }),
      ),
    );
    await openPreview(user);

    await save(user, '');
    expect(screen.getByText(TEXTS.lineRequired)).toBeVisible();
    expect(inputsOf(api, '/models/generate_dataset_version')).toEqual([]);
    await user.type(screen.getByRole('textbox', { name: TEXTS.lineLabel }), 'selva-2025');
    await user.click(screen.getByRole('button', { name: TEXTS.save }));

    expect(await screen.findByText(TEXTS.lineTaken)).toBeVisible();
    expect(screen.getByRole('dialog', { name: TEXTS.lineTitle })).toBeVisible();
  });

  it('forgets the taken name when the dialog opens again', async () => {
    const { user } = await arrange(
      versionsApi().answer(
        '/models/generate_dataset_version',
        refusedWith(409, { exception: 'LineNameTaken' }),
      ),
    );
    await openPreview(user);
    await save(user, 'selva-2025');
    await screen.findByText(TEXTS.lineTaken);
    await user.click(screen.getByRole('button', { name: TEXTS.back }));

    await user.click(screen.getByRole('button', { name: TEXTS.confirm }));

    expect(screen.queryByText(TEXTS.lineTaken)).toBeNull();
  });

  it('words another conflict above the preview, not as a taken name', async () => {
    const { user } = await arrange(
      versionsApi().answer(
        '/models/generate_dataset_version',
        refusedWith(409, { exception: 'Another' }),
      ),
    );
    await openPreview(user);

    await save(user, 'selva-2026');

    expect(await screen.findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.fault);
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('sends one export while the first is under way (V5)', async () => {
    const api = versionsApi();
    const call = api.call.bind(api);
    api.call = (path, input) => {
      const result = call(path, input);
      return path === '/models/get_dataset_export' ? new Promise(() => undefined) : result;
    };
    const { user } = await arrange(api);
    await openPreview(user);
    await save(user, 'selva-2026');
    const exportButton = await screen.findByRole('button', { name: TEXTS.exportButton });

    await user.click(exportButton);
    await user.click(exportButton);

    expect(inputsOf(api, '/models/get_dataset_export')).toHaveLength(1);
  });

  it('closes the dialog and words any other refusal of the save', async () => {
    const { user } = await arrange(
      versionsApi().answer('/models/generate_dataset_version', refusedWith(503)),
    );
    await openPreview(user);

    await save(user, 'selva-2026');

    expect(await screen.findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.unavailable);
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('abandons the version, saying that none was saved (V3)', async () => {
    const { api, user } = await arrange();
    await openPreview(user);

    await user.click(screen.getByRole('button', { name: TEXTS.abandon }));

    expect(await screen.findByRole('heading', { level: 1, name: TEXTS.title })).toBeVisible();
    expect(screen.getAllByText(TEXTS.abandoned).length).toBeGreaterThan(0);
    expect(inputsOf(api, '/models/abandon_dataset_version')).toEqual([
      { member: MEMBER, parent: null, retraining_request: null },
    ]);
    expect(inputsOf(api, '/models/generate_dataset_version')).toEqual([]);
  });

  it('keeps the preview when the abandon fails', async () => {
    const { user } = await arrange(
      versionsApi().answer('/models/abandon_dataset_version', refusedWith(503)),
    );
    await openPreview(user);

    await user.click(screen.getByRole('button', { name: TEXTS.abandon }));

    expect(await screen.findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.unavailable);
    expect(screen.getByRole('heading', { level: 1, name: /^Vista previa/u })).toBeVisible();
  });

  it('words a failed export under the report (V5)', async () => {
    const { user } = await arrange(
      versionsApi().answer('/models/get_dataset_export', refusedWith(404)),
    );
    await user.click(await screen.findByRole('button', { name: 'Ver informe de selva-2025-v1' }));

    await user.click(await screen.findByRole('button', { name: TEXTS.exportButton }));

    expect(await screen.findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.unknown);
  });
});

// The fake core with a preview that differs in what one case needs.
function previewing(change: Partial<typeof PREVIEW>, api = versionsApi()): FakeLocalApi {
  return api.answer('/models/get_dataset_preview', {
    outcome: CallOutcome.Done,
    answer: { ...PREVIEW, ...change },
  });
}

// The sentence's two choices of more than one, ticked by name.
async function tick(user: UserEvent, menu: string, item: string): Promise<void> {
  await user.click(await screen.findByRole('button', { name: menu }));
  await user.click(await screen.findByRole('menuitemcheckbox', { name: item }));
  await user.keyboard('{Escape}');
}

describe('the sentence (UC-08 main 1)', () => {
  it('sends a deployment, several fields, a period and the evidence level', async () => {
    const { api, user } = await arrange();

    await tick(user, TEXTS.deployments, 'RIV02_R1');
    await tick(user, 'Especie · 1', 'Comportamiento');
    await user.type(screen.getByLabelText(TEXTS.periodFrom), '2026-02-01');
    await user.type(screen.getByLabelText(TEXTS.periodTo), '2026-06-30');
    await user.click(screen.getByRole('combobox', { name: TEXTS.evidence }));
    expect(screen.getAllByRole('option')).toHaveLength(3);
    await user.click(screen.getByRole('option', { name: 'toda respuesta humana' }));
    await user.click(screen.getByRole('button', { name: TEXTS.generate }));

    await screen.findByRole('heading', { level: 1, name: /^Vista previa/u });
    expect(inputsOf(api, '/models/get_dataset_preview')[0]).toMatchObject({
      request: {
        scope: {
          surveys: [],
          deployments: ['88888888-0000-4000-8000-000000000002'],
          period: { start: '2026-02-01', end: '2026-06-30' },
        },
        target_fields: [IDS.species, IDS.behaviour],
        evidence_level: 'every human answer',
      },
    });
    expect(
      screen.getByText(/^1 despliegue · 1 feb 2026 a 30 jun 2026 · aprende Especie y/u),
    ).toHaveTextContent('toda respuesta humana');
  });

  it('keeps the field that she chose over the default of the species', async () => {
    const chosen = { ...EMPTY_DRAFT, fields: [IDS.behaviour] };
    const changes: ((current: typeof EMPTY_DRAFT) => typeof EMPTY_DRAFT)[] = [];
    render(
      <LocalApiProvider api={versionsApi()}>
        <ListPage
          reader={{ member: MEMBER, coordinator: true, practitioner: false }}
          draft={chosen}
          onDraftChange={(change) => {
            changes.push(change as (typeof changes)[number]);
          }}
          onPreview={() => undefined}
        />
      </LocalApiProvider>,
    );
    await screen.findByRole('rowheader', { name: /selva-2025-v1/u });

    await waitFor(() => {
      expect(changes).not.toHaveLength(0);
    });

    expect(changes.map((change) => change(chosen).fields)).toEqual([[IDS.behaviour]]);
  });

  it('offers an ML practitioner no deployment, which she cannot read', async () => {
    await arrange(versionsApi(), { coordinator: false, practitioner: true });

    await screen.findByRole('button', { name: 'Especie · 1' });

    expect(screen.queryByRole('button', { name: TEXTS.deployments })).toBeNull();
  });
});

describe('the facts of the list (UC-38 main 2, V3)', () => {
  it('gives each row its author, date and target field, and counts the hidden', async () => {
    const { user } = await arrange();

    const header = await screen.findByRole('rowheader', { name: /selva-2025-v1/u });

    expect(header.textContent).toContain('12 sep 2025 · Nora Salcedo');
    expect(header.closest('tr')?.textContent).toContain('aprende Especie');
    expect(screen.getByText('1 versión que ya no se usa oculta')).toBeVisible();
    await user.type(screen.getByRole('searchbox', { name: TEXTS.search }), 'SELVA-2026');
    expect(screen.queryByRole('rowheader', { name: /selva-2025-v1/u })).toBeNull();
    expect(screen.getByRole('rowheader', { name: /selva-2026-v2/u })).toBeVisible();
  });

  it('compares the newest version that has a parent with that parent', async () => {
    const newer = { ...FIRST_VERSION, version: IDS.saved, name: 'selva-2027-v1' };
    await arrange(
      versionsApi().answer('/models/get_dataset_version_listing', {
        outcome: CallOutcome.Done,
        answer: { versions: [newer, SECOND_VERSION, FIRST_VERSION], versions_left_out: 0 },
      }),
    );

    const changes = await screen.findByRole('region', {
      name: 'Qué cambió de selva-2025-v1 a selva-2026-v2',
    });

    expect(changes.textContent).toContain('PAR02 y RIV03→ PAR02, PAR03 y RIV03');
    expect(changes.textContent).toContain('Respuestas usadas—→ 3\u202F118');
    expect(screen.queryByRole('button', { name: /^Mostrar las antiguas/u })).toBeNull();
  });

  it('gives the parent its answers used and marks the versions in use', async () => {
    const child = { ...SECOND_VERSION, version: IDS.saved, name: 'selva-2027-v3' };
    const changes = SECOND_VERSION.changes_from_parent && {
      ...SECOND_VERSION.changes_from_parent,
      answers_used: 4000,
    };
    await arrange(
      versionsApi().answer('/models/get_dataset_version_listing', {
        outcome: CallOutcome.Done,
        answer: {
          versions: [
            {
              ...child,
              parent: SECOND_VERSION.name,
              changes_from_parent: changes,
            },
            SECOND_VERSION,
            FIRST_VERSION,
          ],
          versions_left_out: 0,
        },
      }),
    );

    const card = await screen.findByRole('region', {
      name: 'Qué cambió de selva-2026-v2 a selva-2027-v3',
    });

    expect(card.textContent).toContain('3\u202F118→ 4\u202F000');
    expect(screen.getByText('1 entrenamiento · 1 evaluación')).toHaveClass('versions-tag--fine');
    expect(screen.getAllByText(TEXTS.noUse)[0]).not.toHaveClass('versions-tag--fine');
  });

  it('words a version with no test place', async () => {
    await arrange(
      versionsApi().answer('/models/get_dataset_version_listing', {
        outcome: CallOutcome.Done,
        answer: { versions: [OLD_VERSION], versions_left_out: 0 },
      }),
    );

    const header = await screen.findByRole('rowheader', { name: /selva-2024-v1/u });

    expect(header.closest('tr')?.textContent).toContain(TEXTS.noTestPlaces);
  });
});

describe('the figures of the preview (UC-08 main 2)', () => {
  it('gives each category its counts, test stations and night', async () => {
    const { user } = await arrange();
    await openPreview(user);

    const row = (await screen.findByRole('rowheader', { name: /Margay/u })).closest('tr');

    expect(
      within(row as HTMLElement)
        .getAllByRole('cell')
        .map((cell) => cell.textContent),
    ).toEqual([
      '120',
      // Training, validation and test tracks, then all the crops and those that test.
      '6 · 4 · 2',
      '94 · 19',
      '14',
      '4',
      '3prueba: RIV03',
      '85\u00A0%12 sin hora',
      ' menos de 150 recortes y pocos ejemplos',
    ]);
  });

  it('gives the figures of the whole scope under the table', async () => {
    const { user } = await arrange();
    await openPreview(user);

    const page = document.body.textContent;

    expect(page).toContain('Vista previa: 3 categorías, 1\u202F670 fotos');
    expect(page).toContain('Monitoreo 2026 · aprende Especie · solo campos Final');
    expect(page).toContain('7\u00A0% de fotos vacías · 46 con personas, fuera del conjunto');
    expect(page).toContain('11,7 veces');
    expect(page).toContain('Cada pista da de 3 a 40 recortes.');
    expect(page).toContain('Un detector dibujó las cajas de 412 secuencias, con umbral 0,2.');
    expect(screen.getByRole('region', { name: TEXTS.agreement }).textContent).toContain(
      '62\u00A0% Final · 38\u00A0% de una experta · 0\u00A0% de otras respuestas · ' +
        '1\u202F000 (20\u00A0%) aceptan sin cambios',
    );
    const carried = within(screen.getByRole('list', { name: TEXTS.carried }))
      .getAllByRole('listitem')
      .map((item) => item.textContent);
    expect(carried).toEqual([
      ' Especie comprobado por el reparto',
      'Comportamiento caminando y comiendo: sin comprobar',
    ]);
    const split = screen.getByRole('region', { name: TEXTS.split }).textContent;
    expect(split).toContain(
      'El grupo 2 (2 lugares) valida y entrenan los grupos 3 a 5 (4 lugares)',
    );
    expect(split).toContain('No pasa:Pava andina queda sin prueba');
    expect(screen.getByText(/^Pava andina: sin lugar de prueba\./u)).toBeVisible();
    expect(screen.queryByText(TEXTS.detectorsTitle, { exact: false })).toBeNull();
  });

  it('reads the values of each carried field', async () => {
    const { api, user } = await arrange();

    await openPreview(user);

    await screen.findByRole('rowheader', { name: /Margay/u });
    expect(inputsOf(api, '/annotation/get_observation_field')).toContainEqual({
      member: MEMBER,
      field: IDS.behaviour,
    });
  });

  it('warns of several detectors and names them to an ML practitioner (D-965)', async () => {
    const [detector] = PREVIEW.detectors as [(typeof PREVIEW.detectors)[number]];
    const api = previewing({
      detectors: [detector, { ...detector, detector: IDS.saved, sequences_drawn: 1 }],
    });
    const { user } = await arrange(api, { coordinator: false, practitioner: true });

    await openPreview(user);

    expect(document.body.textContent).toContain(`${TEXTS.detectorsTitle}: 2`);
    expect(
      await screen.findByText(/Detector de invención v2 dibujó las cajas de 412/u),
    ).toBeVisible();
  });

  it('asks a coordinator for no model, which her role cannot list', async () => {
    const { api, user } = await arrange();

    await openPreview(user);

    await screen.findByRole('rowheader', { name: /Margay/u });
    expect(inputsOf(api, '/models/list_registered_models')).toEqual([]);
  });

  it.each([
    [503, true],
    [403, false],
  ])('blames a failed read of names with status %i: %s', async (status, failed) => {
    const api = versionsApi().answer('/annotation/get_observation_field', refusedWith(status));
    const { user } = await arrange(api);

    await openPreview(user);

    const name = failed ? TEXTS.unreadName : TEXTS.unnamedValue;
    expect(await screen.findAllByRole('rowheader', { name: new RegExp(name, 'u') })).toHaveLength(
      3,
    );
    expect(screen.queryByText(TEXTS.unreadNames, { exact: false }) !== null).toBe(failed);
  });

  it('names the stations and tracks of a near-identical group, never its media (E5)', async () => {
    // The core lists every medium of the grouped stations, however few of them match.
    const stations = IDS.stations.slice(0, 2);
    const group = { media: everyMedium(1240), stations, tracks: 140 };
    const { user } = await arrange(previewing({ near_identical_groups: [group] }));

    await openPreview(user);

    expect(await screen.findByText('RIV01 y RIV02 · 140 pistas en total')).toBeVisible();
    expect(screen.getByRole('region', { name: TEXTS.nearIdentical }).textContent).not.toMatch(
      /medios|1 240/u,
    );
  });

  it.each([
    [[40], 'Cada pista da 40 recortes.'],
    [[], undefined],
  ])('words the crops of each track when they are %j', async (crops, sentence) => {
    const figures = { ...PREVIEW.box_figures, crops_per_track: crops };
    const { user } = await arrange(previewing({ box_figures: figures }));

    await openPreview(user);

    const page = document.body.textContent;
    expect(page).not.toContain('Infinity');
    expect(page.includes('Cada pista da')).toBe(sentence !== undefined);
    expect(page).toContain(sentence ?? TEXTS.photos);
  });

  it('says that saving a scope without a fair split gives no test at a new place (E3)', async () => {
    const api = previewing({
      split: { ...PREVIEW.split, held_back_stations: [], groups: [] },
      fair_split_warning: {
        reason: 'OneStationHoldsEverySequence',
        stations_in_scope: 4,
        minimum_stations: 3,
      },
    });
    const { user } = await arrange(api);

    await openPreview(user);

    expect(screen.getByText(TEXTS.unfairConsequence, { exact: false })).toBeVisible();
  });
});

describe('the decisions on categories (UC-08 main 4, V2)', () => {
  it('shows what PACHA knows of a thin category and returns the focus on «Volver»', async () => {
    const { user } = await arrange();
    await openPreview(user);
    const review = await screen.findByRole('button', { name: TEXTS.review });

    await user.click(review);

    const dialog = screen.getByRole('dialog', { name: TEXTS.thinTitle });
    expect(dialog.textContent).toContain('94 recortes para entrenar en los grupos 3 a 5.');
    expect(
      within(dialog).getByRole('radio', { name: /el género Leopardus.*Propuesta de PACHA/u }),
    ).toBeChecked();
    await user.click(within(dialog).getByRole('button', { name: TEXTS.back }));
    expect(review).toHaveFocus();
  });

  it('asks for one cap for the whole version (Q17)', async () => {
    const { api, user } = await arrange();
    await openPreview(user);
    await user.click(await screen.findByRole('button', { name: TEXTS.adjust }));
    const [tapir, margay] = screen.getAllByRole('radio', { name: new RegExp(TEXTS.cap, 'u') }) as [
      HTMLElement,
      HTMLElement,
    ];
    await user.click(tapir);
    await user.click(margay);
    const box = screen.getByRole('textbox', { name: TEXTS.capLabel });
    await user.type(box, '300');

    await user.click(screen.getByRole('button', { name: TEXTS.apply }));

    await waitFor(() => {
      expect(inputsOf(api, '/models/get_dataset_preview')[1]).toMatchObject({
        request: { decisions: [{ training_crop_cap: 300 }, { training_crop_cap: 300 }] },
      });
    });
  });

  it('names a dropped category whose field has no category left', async () => {
    const api = versionsApi();
    const call = api.call.bind(api);
    api.call = ((path, input) => {
      const result = call(path, input);
      const dropped =
        path === '/models/get_dataset_preview' &&
        (input as { request: { decisions: unknown[] } }).request.decisions.length > 0;
      return dropped
        ? Promise.resolve({
            outcome: CallOutcome.Done,
            answer: { ...PREVIEW, categories: [], unplaced_categories: [], carried_fields: [] },
          })
        : result;
    }) as typeof api.call;
    const { user } = await arrange(api);
    await openPreview(user);
    await user.click(screen.getByRole('button', { name: 'Revisar las categorías' }));
    await user.click(screen.getByRole('radio', { name: new RegExp(TEXTS.drop, 'u') }));
    await user.click(screen.getByRole('button', { name: TEXTS.apply }));
    await screen.findByRole('heading', { level: 1, name: /^Vista previa: 0 categorías/u });

    await user.click(await screen.findByRole('button', { name: TEXTS.adjust }));

    expect(screen.getByRole('dialog', { name: TEXTS.adjust }).textContent).toContain('Pava andina');
  });

  it('lists a dropped category and takes the drop back', async () => {
    const api = versionsApi();
    const call = api.call.bind(api);
    // With the drop applied, the preview holds the category no more, as the core answers.
    api.call = ((path, input) => {
      const result = call(path, input);
      const dropped =
        path === '/models/get_dataset_preview' &&
        (input as { request: { decisions: unknown[] } }).request.decisions.length > 0;
      return dropped
        ? Promise.resolve({
            outcome: CallOutcome.Done,
            answer: {
              ...PREVIEW,
              categories: PREVIEW.categories.slice(0, 2),
              unplaced_categories: [],
            },
          })
        : result;
    }) as typeof api.call;
    const { user } = await arrange(api);
    await openPreview(user);
    await user.click(screen.getByRole('button', { name: 'Revisar las categorías' }));
    await user.click(screen.getByRole('radio', { name: new RegExp(TEXTS.drop, 'u') }));
    await user.click(screen.getByRole('button', { name: TEXTS.apply }));
    await screen.findByRole('heading', { level: 1, name: /^Vista previa: 2 categorías/u });

    await user.click(await screen.findByRole('button', { name: TEXTS.adjust }));
    const dialog = screen.getByRole('dialog', { name: TEXTS.adjust });
    expect(dialog.textContent).toContain(`Pava andina${TEXTS.droppedNote}`);
    await user.click(within(dialog).getByRole('radio', { name: new RegExp(TEXTS.undo, 'u') }));
    await user.click(within(dialog).getByRole('button', { name: TEXTS.apply }));

    await screen.findByRole('heading', { level: 1, name: /^Vista previa: 3 categorías/u });
    expect(inputsOf(api, '/models/get_dataset_preview').at(-1)).toMatchObject({
      request: { decisions: [] },
    });
  });
});

describe('the saved version and its export (UC-08 main 5, V5)', () => {
  const saved = {
    ...SAVED,
    number: 3,
    media_excluded: [
      { media: 'a', reason: 'shows people' as const },
      { media: 'b', reason: 'near-identical copy' as const },
      { media: 'c', reason: 'near-identical copy' as const },
    ],
  };
  const answering = (): FakeLocalApi =>
    versionsApi().answer('/models/get_last_dataset_version', {
      outcome: CallOutcome.Done,
      answer: saved,
    });

  it('shows the figures, groups and exclusions of the version', async () => {
    const { user } = await arrange(answering());
    await openPreview(user);

    await save(user, 'selva-2026');

    const details = await screen.findByRole('region', { name: TEXTS.details });
    for (const words of [
      'grupo 1: RIV03 y PAR02',
      'grupo 3: RIV02',
      'RIV03, PAR02, RIV01, PAR01, RIV02, RIV04, PAR03, PAR04',
      'localidad 1 y localidad 2',
      '1 foto con personas · 2 copias casi iguales',
      'dibujó 412 secuencias con umbral 0,2',
      'solo campos Final',
    ]) {
      expect(details.textContent).toContain(words);
    }
    expect(screen.getByRole('heading', { level: 1, name: 'selva-2026-v3' })).toBeVisible();
    expect(document.body.textContent).toContain('2 categorías');
    // The target field's agreement, although the carried field comes first.
    expect(document.body.textContent).toContain('Acuerdo α especie0,84');
    expect(document.body.textContent).not.toContain('0,31');
    const row = screen.getByRole('rowheader', { name: /Pava andina/u }).closest('tr');
    // 150 photos, 9 tracks, 150 crops and 4 stations.
    expect(row?.textContent).toContain('15091504');
  });

  it('reads an ML practitioner the rank of each category', async () => {
    const { user } = await arrange(answering(), { coordinator: false, practitioner: true });
    await openPreview(user);

    await save(user, 'selva-2026');

    const categories = await screen.findByRole('region', { name: TEXTS.byCategory });
    expect(categories.textContent).toContain('Tapirus pinchaque · especie');
    expect(screen.getByRole('region', { name: TEXTS.details }).textContent).toContain(
      'Detector de invención v2: dibujó 412 secuencias',
    );
  });

  it('names each restricted field that the export drops (V5.2)', async () => {
    const api = answering().answer('/models/get_dataset_export', {
      outcome: CallOutcome.Done,
      answer: {
        folder: 'dataset-versions/x',
        parts: ['CocoAnnotations', 'Checksums', 'Manifest'],
        media_left_out: 4,
        dropped_fields: [IDS.behaviour, IDS.saved],
      },
    });
    const { user } = await arrange(api);
    await openPreview(user);
    await save(user, 'selva-2026');

    await user.click(await screen.findByRole('button', { name: TEXTS.exportButton }));

    expect(await screen.findByRole('status')).toHaveTextContent(
      'Lleva anotaciones COCO Camera Traps, sumas de control y manifiesto. 4 medios quedan fuera. ' +
        `2 campos restringidos no salen: Comportamiento y ${TEXTS.unnamedField}.`,
    );
  });
});

// A core that applies the decisions as `_decided` does (src/pacha/models/previews.py): a merged
// species counts under its genus, a dropped one leaves, and no proposal names the genus.
function applyingDecisions(
  genusWarnings: (typeof PREVIEW.categories)[number]['warnings'] = [],
): FakeLocalApi {
  const api = versionsApi().answer('/models/list_category_proposals', {
    outcome: CallOutcome.Done,
    answer: [],
  });
  const [listed] = PREVIEW.categories as [(typeof PREVIEW.categories)[number]];
  const category = (value: string, rank: 'species' | 'genus') => ({
    ...listed,
    category: { field: IDS.species, value },
    rank,
  });
  const call = api.call.bind(api);
  api.call = ((path, input) => {
    const result = call(path, input);
    if (path !== '/models/get_dataset_preview') {
      return result;
    }
    const gone = new Map(
      (input as Asked).request.decisions
        .filter((decision) => decision.action !== CAP)
        .map((decision) => [decision.category.value, decision.action]),
    );
    const species = [IDS.tapir, IDS.margay, IDS.oncilla]
      .filter((value) => !gone.has(value))
      .map((value) => category(value, 'species'));
    const merged = [...gone.values()].includes(MERGE);
    const genus = merged ? [{ ...category(IDS.leopardus, 'genus'), warnings: genusWarnings }] : [];
    return Promise.resolve({
      outcome: CallOutcome.Done,
      answer: { ...PREVIEW, categories: [...species, ...genus], unplaced_categories: [] },
    });
  }) as typeof api.call;
  return api;
}

interface Asked {
  readonly request: { readonly decisions: readonly Decision[] };
}

// The value, action and cap of each decision of the last preview that the screen asked for.
function sentDecisions(api: FakeLocalApi): unknown[] {
  const last = inputsOf(api, '/models/get_dataset_preview').at(-1) as Asked;
  return last.request.decisions.map((decision) => [
    decision.category.value,
    decision.action,
    decision.training_crop_cap,
  ]);
}

// Opens «Unir, quitar o limitar» and gives the group of radios of one category.
async function choicesOf(user: UserEvent, name: string): Promise<HTMLElement> {
  if (screen.queryByRole('dialog') === null) {
    await user.click(await screen.findByRole('button', { name: TEXTS.adjust }));
  }
  return screen.getByRole('group', { name: `${TEXTS.whatToDo} ${name}` });
}

async function choose(user: UserEvent, name: string, choice: string): Promise<void> {
  const radios = within(await choicesOf(user, name));
  await user.click(radios.getByRole('radio', { name: new RegExp(`^${choice}`, 'u') }));
}

async function applyChoices(user: UserEvent, categories: number): Promise<void> {
  await user.click(screen.getByRole('button', { name: TEXTS.apply }));
  await screen.findByRole('heading', {
    level: 1,
    name: new RegExp(`^Vista previa: ${String(categories)} categoría`, 'u'),
  });
}

describe('merges with a core that applies the decisions (UC-08 V2.1)', () => {
  it('merges a capped species, keeps the cap and gives it back with the merge', async () => {
    const api = applyingDecisions();
    const { user } = await arrange(api);
    await openPreview(user);

    await choose(user, 'Tigrillo', TEXTS.cap);
    await user.type(screen.getByRole('textbox', { name: TEXTS.capLabel }), '500');
    await applyChoices(user, 3);
    await choose(user, 'Margay', TEXTS.merge);
    const radios = within(await choicesOf(user, 'Margay'));
    expect(radios.getByRole('radio', { name: /PACHA une también Tigrillo/u })).toBeChecked();
    await applyChoices(user, 2);

    expect(sentDecisions(api)).toEqual([
      [IDS.margay, MERGE, null],
      [IDS.oncilla, MERGE, null],
      [IDS.leopardus, CAP, 500],
    ]);

    // A later decision on another category leaves the merge, which she can still take back.
    await choose(user, 'Tapir de montaña', TEXTS.drop);
    await applyChoices(user, 1);
    expect(sentDecisions(api)).toContainEqual([IDS.oncilla, MERGE, null]);
    const gone = within(await choicesOf(user, 'Margay'));
    expect(screen.getByRole('dialog').textContent).toContain(TEXTS.mergedNote);
    expect(gone.getAllByRole('radio')).toHaveLength(2);
    await choose(user, 'Margay', TEXTS.undo);
    await applyChoices(user, 2);

    expect(sentDecisions(api)).toEqual([
      [IDS.tapir, 'drop', null],
      [IDS.oncilla, CAP, 500],
    ]);
  });

  it('shows a passed cap on the coarser category, where she changes and removes it', async () => {
    const api = applyingDecisions();
    const { user } = await arrange(api);
    await openPreview(user);
    await choose(user, 'Tigrillo', TEXTS.cap);
    await user.type(screen.getByRole('textbox', { name: TEXTS.capLabel }), '500');
    await applyChoices(user, 3);
    await choose(user, 'Margay', TEXTS.merge);
    await applyChoices(user, 2);

    const genus = within(await choicesOf(user, 'Leopardus'));
    expect(genus.getByRole('radio', { name: new RegExp(`^${TEXTS.cap}`, 'u') })).toBeChecked();
    const field = genus.getByRole('textbox', { name: TEXTS.capLabel });
    expect(field).toHaveValue('500');
    await user.clear(field);
    await user.type(field, '300');
    await applyChoices(user, 2);
    expect(sentDecisions(api)).toContainEqual([IDS.leopardus, CAP, 300]);
    await choose(user, 'Leopardus', TEXTS.leave);
    await applyChoices(user, 2);

    expect(sentDecisions(api)).toEqual([
      [IDS.margay, MERGE, null],
      [IDS.oncilla, MERGE, null],
    ]);
  });

  it('proposes a fix for a thin category under a passed cap until she answers (V2.2)', async () => {
    const api = applyingDecisions(['FewTrainingCrops']).answer('/models/list_category_proposals', {
      outcome: CallOutcome.Done,
      answer: [
        {
          category: { field: IDS.species, value: IDS.leopardus },
          training_crops: 90,
          proposed_action: 'drop',
          coarser_category: null,
          merged_with: [],
        },
      ],
    });
    const { user } = await arrange(api);
    await openPreview(user);
    await choose(user, 'Tigrillo', TEXTS.cap);
    await user.type(screen.getByRole('textbox', { name: TEXTS.capLabel }), '500');
    await applyChoices(user, 3);
    await choose(user, 'Margay', TEXTS.merge);
    await applyChoices(user, 2);

    expect(await screen.findByText(/Leopardus tiene 90 recortes/u)).toBeVisible();

    // The cap that she chooses in the dialog of the proposals is her own answer (V2.2).
    await user.click(screen.getByRole('button', { name: TEXTS.review }));
    await user.click(screen.getByRole('radio', { name: new RegExp(`^${TEXTS.cap}`, 'u') }));
    const field = screen.getByRole('textbox', { name: TEXTS.capLabel });
    await user.clear(field);
    await user.type(field, '300');
    await applyChoices(user, 2);
    expect(screen.queryByText(/Leopardus tiene 90 recortes/u)).not.toBeInTheDocument();
    expect(sentDecisions(api)).toContainEqual([IDS.leopardus, CAP, 300]);

    await choose(user, 'Margay', TEXTS.undo);
    await applyChoices(user, 3);

    expect(sentDecisions(api)).toEqual([
      [IDS.leopardus, CAP, 300],
      [IDS.oncilla, CAP, 300],
    ]);
  });

  it('merges a dropped species that comes back after its genus was merged', async () => {
    const api = applyingDecisions();
    const { user } = await arrange(api);
    await openPreview(user);

    await choose(user, 'Tigrillo', TEXTS.drop);
    await applyChoices(user, 2);
    await choose(user, 'Margay', TEXTS.merge);
    await applyChoices(user, 2);
    const radios = within(await choicesOf(user, 'Tigrillo'));
    expect(radios.getByRole('radio', { name: new RegExp(TEXTS.undoJoinsText, 'u') })).toBeVisible();
    await choose(user, 'Tigrillo', TEXTS.undo);
    await applyChoices(user, 2);

    expect(sentDecisions(api)).toEqual([
      [IDS.margay, MERGE, null],
      [IDS.oncilla, MERGE, null],
    ]);
  });

  it('keeps an earlier cap when she keeps a category in the dialog of E2', async () => {
    const { api, user } = await arrange();
    await openPreview(user);
    await choose(user, 'Pava andina', TEXTS.cap);
    await user.type(screen.getByRole('textbox', { name: TEXTS.capLabel }), '200');
    await user.click(screen.getByRole('button', { name: TEXTS.apply }));

    await user.click(await screen.findByRole('button', { name: 'Revisar las categorías' }));
    await user.click(screen.getByRole('button', { name: TEXTS.apply }));

    await waitFor(() => {
      expect(inputsOf(api, '/models/get_dataset_preview')).toHaveLength(2);
    });
    expect(sentDecisions(api)).toEqual([[IDS.pava, CAP, 200]]);
  });
});

describe('what a page says when a read of names fails (D-955)', () => {
  const coordinator = { coordinator: true, practitioner: false };
  const practitioner = { coordinator: false, practitioner: true };
  const reads = [
    ['/annotation/list_observation_fields', coordinator],
    ['/field_register/list_deployments', coordinator],
    ['/models/list_registered_models', practitioner],
  ] as const;

  it('warns on the list that the fields are unread', async () => {
    await arrange(versionsApi().answer('/annotation/list_observation_fields', refusedWith(503)));

    expect(await screen.findByText(TEXTS.unreadNames, { exact: false })).toBeVisible();
  });

  it.each(reads)('warns on the saved page that %s failed', async (path, roles) => {
    // The read fails only from the save on: without its fields the sentence offers no version.
    const failing = versionsApi().answer(path, refusedWith(503));
    const api = versionsApi();
    const call = api.call.bind(api);
    let saved = false;
    api.call = (asked, input) => {
      saved ||= asked === '/models/generate_dataset_version';
      return saved && asked === path ? failing.call(asked, input) : call(asked, input);
    };
    const { user } = await arrange(api, roles);
    await openPreview(user);

    await save(user, 'selva-2026');

    await screen.findByRole('region', { name: TEXTS.details });
    expect(screen.getByText(TEXTS.unreadNames, { exact: false })).toBeVisible();
  });

  it('warns that the deployments are unread and keeps surveys usable (UC-08 main 1)', async () => {
    const api = versionsApi().answer('/field_register/list_deployments', refusedWith(503));
    const { user } = await arrange(api);

    expect(await screen.findByText(TEXTS.unreadDeployments, { exact: false })).toBeVisible();
    expect(screen.queryByRole('button', { name: TEXTS.deployments })).toBeNull();
    await openPreview(user);
  });

  it('names a dropped field as unread, never as hidden from her role (V5.2)', async () => {
    const api = versionsApi()
      .answer('/annotation/list_observation_fields', refusedWith(503))
      .answer('/models/get_dataset_export', {
        outcome: CallOutcome.Done,
        answer: {
          folder: 'dataset-versions/9f2c41e0',
          parts: ['Checksums'],
          media_left_out: 0,
          dropped_fields: [IDS.behaviour],
        },
      });
    const { user } = await arrange(api);
    await user.click(
      await screen.findByRole('button', { name: `${TEXTS.showReport} ${SECOND_VERSION.name}` }),
    );

    await user.click(await screen.findByRole('button', { name: TEXTS.exportButton }));

    expect(await screen.findByRole('status')).toHaveTextContent(`: ${TEXTS.unreadName}.`);
  });
});

describe('the figures of the list and of a saved version', () => {
  it('shows the deployments and the period of a version under «Alcance»', async () => {
    const scope = {
      surveys: [IDS.survey],
      deployments: ['a', 'b'],
      period: { start: '2026-02-01', end: '2026-06-30' },
    };
    await arrange(
      versionsApi().answer('/models/get_dataset_version_listing', {
        outcome: CallOutcome.Done,
        answer: { versions: [{ ...SECOND_VERSION, scope }], versions_left_out: 0 },
      }),
    );

    expect(
      await screen.findByRole('cell', {
        name: /^Monitoreo 2026 · 2 despliegues · .*2026 a .*2026$/u,
      }),
    ).toBeVisible();
  });

  it('writes the categories and a second target field’s α as neutral facts', async () => {
    const { user } = await arrange(
      versionsApi().answer('/models/get_last_dataset_version', {
        outcome: CallOutcome.Done,
        answer: {
          ...SAVED,
          target_fields: [IDS.species, IDS.behaviour],
          agreement: [
            { field: IDS.species, alpha: 0.84 },
            { field: IDS.behaviour, alpha: 0.31 },
          ],
        },
      }),
    );
    await openPreview(user);

    await save(user, 'selva-2026');

    const alpha = await screen.findByRole('region', { name: `${TEXTS.alpha} comportamiento` });
    expect(alpha.querySelector('.stat-card__detail')).toHaveTextContent('especie 0,84');
    const photos = screen.getByRole('region', { name: TEXTS.photos });
    expect(photos.querySelector('.stat-card__detail')).toHaveTextContent(/categorías?$/u);
    expect(document.querySelector('.stat-card__note')).toBeNull();
  });
});
