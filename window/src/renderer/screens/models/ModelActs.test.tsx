/**
 * Component tests of the two acts on a model's row against a fake core: the deletion of UC-28
 * V1, E9 and E10, and the change of a mapping of V4.
 */

import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent, { type UserEvent } from '@testing-library/user-event';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import { CallOutcome, type OperationPath } from '../../api/local-api.ts';
import {
  ACT_IDS,
  actRow,
  actsApi,
  answered,
  deletingApi,
  JOBS,
  MAPPING,
  notRemovedYet,
  REMOVAL,
  SPECIES_VALUES,
  use,
  VALUE_IDS,
} from './act-fixtures.ts';
import { ACT_FAILURES, DELETION_TEXTS, MAPPING_TEXTS } from './act-texts.ts';
import { MEMBER } from './fixtures.ts';
import { refusal } from './import-fixtures.ts';
import type { CategoryMapping } from './import-model.ts';
import { Models } from './Models.tsx';
import { TEXTS } from './texts.ts';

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

// The page's two seconds between two questions about a removal, written out so that a longer wait
// fails these tests.
const CHECK_MS = 2000;

let user: UserEvent;
beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  user = userEvent.setup({ advanceTimers: (ms) => vi.advanceTimersByTime(ms) });
});
afterEach(() => {
  vi.useRealTimers();
});

const LARGE = 'MegaDetector v6 large';
const LAB = 'Lab-Valle 1.2';

function arrange(api: FakeLocalApi) {
  return render(
    <LocalApiProvider api={api}>
      <Models member={MEMBER} />
    </LocalApiProvider>,
  );
}

const paths = (api: FakeLocalApi): string[] => api.calls.map((call) => call.path);

const inputOf = (api: FakeLocalApi, path: string): unknown =>
  api.calls.find((call) => call.path === path)?.input;

async function pass(times = 1): Promise<void> {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(CHECK_MS * times);
  });
}

async function askToDelete(label: string): Promise<void> {
  await user.click(await screen.findByRole('button', { name: DELETION_TEXTS.rowLabel(label) }));
}

async function confirmDeletion(label: string): Promise<void> {
  await askToDelete(label);
  const dialog = screen.getByRole('dialog', { name: DELETION_TEXTS.confirmTitle(label) });
  await user.click(within(dialog).getByRole('button', { name: DELETION_TEXTS.confirmLabel }));
}

describe('the deletion of a model imported by mistake (UC-28 V1)', () => {
  it('offers the deletion on imported models only', async () => {
    arrange(actsApi());

    await screen.findByRole('button', { name: DELETION_TEXTS.rowLabel(LARGE) });

    expect(
      screen.queryByRole('button', { name: DELETION_TEXTS.rowLabel('Selvanet v3') }),
    ).not.toBeInTheDocument();
  });

  it('asks before it deletes, and deletes nothing when she cancels', async () => {
    const api = actsApi();
    arrange(api);
    await askToDelete(LARGE);

    await user.click(screen.getByRole('button', { name: 'Cancelar' }));

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(paths(api)).not.toContain('/models/delete_model');
  });

  it('shows the model removed with its weights once the cloud store accepts', async () => {
    const api = actsApi().answer('/models/get_model_removal', notRemovedYet());
    arrange(api);
    await confirmDeletion(LARGE);
    await screen.findByText(DELETION_TEXTS.waiting(LARGE));
    api.answer('/models/get_model_removal', { outcome: CallOutcome.Done, answer: REMOVAL });

    await pass();

    expect(
      await screen.findByText(
        'MegaDetector v6 large se borró: PACHA quitó su registro y sus 610 MB de pesos. Las otras computadoras quitan sus copias en su siguiente sincronización.',
      ),
    ).toBeVisible();
    expect(screen.queryByText(DELETION_TEXTS.waiting(LARGE))).not.toBeInTheDocument();
    expect(inputOf(api, '/models/delete_model')).toEqual({
      ml_practitioner: MEMBER,
      model: ACT_IDS.detectorLarge,
    });
    // The list is read again, so the model leaves it.
    expect(paths(api).filter((path) => path === '/models/list_registered_models')).toHaveLength(2);
  });

  it('asks the core again while the removal does not count and no core answers', async () => {
    const api = actsApi().answer('/models/get_model_removal', {
      outcome: CallOutcome.CoreUnavailable,
    });
    arrange(api);
    await confirmDeletion(LARGE);

    await pass(3);

    expect(
      paths(api).filter((path) => path === '/models/get_model_removal').length,
    ).toBeGreaterThan(2);
    expect(screen.getByText(DELETION_TEXTS.waiting(LARGE))).toBeVisible();
    expect(paths(api)).not.toContain('/models/list_model_uses');
  });

  it('keeps one flow while a deletion of the same model waits', async () => {
    const api = actsApi().answer('/models/get_model_removal', notRemovedYet());
    arrange(api);
    await confirmDeletion(LARGE);
    await screen.findByText(DELETION_TEXTS.waiting(LARGE));

    await askToDelete(LARGE);

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(screen.getAllByText(DELETION_TEXTS.waiting(LARGE))).toHaveLength(1);
  });

  it('keeps the question open while the core works and takes no second press', async () => {
    const api = actsApi().answer('/models/get_model_removal', notRemovedYet());
    const release = hold(api, '/models/delete_model');
    arrange(api);
    await confirmDeletion(LARGE);

    await user.keyboard('{Escape}');
    const dialog = screen.getByRole('dialog', { name: DELETION_TEXTS.confirmTitle(LARGE) });
    await user.click(within(dialog).getByRole('button', { name: DELETION_TEXTS.confirmLabel }));

    expect(dialog).toBeVisible();
    expect(paths(api).filter((path) => path === '/models/delete_model')).toHaveLength(1);
    await release();
    expect(await screen.findByText(DELETION_TEXTS.waiting(LARGE))).toBeVisible();
  });

  it('waits for two deletions at once and ends one while the other waits', async () => {
    const api = actsApi();
    const counted = new Set<string>();
    const call = api.call.bind(api);
    api.call = (async (path, input) => {
      const answer = await call(path, input);
      if (path !== '/models/get_model_removal') {
        return answer;
      }
      return counted.has((input as { model: string }).model) ? answer : notRemovedYet();
    }) as typeof api.call;
    arrange(api);
    await confirmDeletion(LARGE);
    await confirmDeletion(LAB);
    expect(screen.getByText(DELETION_TEXTS.waiting(LARGE))).toBeVisible();
    expect(screen.getByText(DELETION_TEXTS.waiting(LAB))).toBeVisible();

    counted.add(ACT_IDS.detectorLarge);
    await pass();

    expect(await screen.findByText(/se borró/)).toBeVisible();
    expect(screen.queryByText(DELETION_TEXTS.waiting(LARGE))).not.toBeInTheDocument();
    expect(screen.getByText(DELETION_TEXTS.waiting(LAB))).toBeVisible();
  });

  it('keeps the line of one deletion when another one fails', async () => {
    const api = actsApi().answer('/models/get_model_removal', notRemovedYet());
    arrange(api);
    await confirmDeletion(LARGE);
    await screen.findByText(DELETION_TEXTS.waiting(LARGE));
    api.answer('/models/delete_model', refusal(403));

    await confirmDeletion(LAB);

    expect(await screen.findByRole('alert')).toHaveTextContent(ACT_FAILURES.role);
    expect(screen.getByText(DELETION_TEXTS.waiting(LARGE))).toBeVisible();
  });

  it('gives the focus to the line of the removed model once its row leaves', async () => {
    arrange(deletingApi(ACT_IDS.detectorLarge));

    await confirmDeletion(LARGE);

    await waitFor(() => {
      expect(screen.getByText(/se borró/).closest('[tabindex="-1"]')).toHaveFocus();
    });
  });

  it('takes no focus while the row of the removed model is still listed', async () => {
    const api = actsApi();
    const release = hold(api, '/models/get_model_removal');
    arrange(api);
    await confirmDeletion(LARGE);
    const opener = screen.getByRole('button', { name: DELETION_TEXTS.rowLabel(LARGE) });
    await waitFor(() => {
      expect(opener).toHaveFocus();
    });
    act(() => {
      opener.blur();
    });

    await release();

    expect(await screen.findByText(/se borró/)).toBeVisible();
    expect(document.body).toHaveFocus();
  });

  it('leaves the focus where she moved it once the row leaves', async () => {
    const api = deletingApi(ACT_IDS.detectorLarge);
    const release = hold(api, '/models/get_model_removal');
    arrange(api);
    await confirmDeletion(LARGE);
    const opener = screen.getByRole('button', { name: DELETION_TEXTS.rowLabel(LARGE) });
    await waitFor(() => {
      expect(opener).toHaveFocus();
    });
    const search = screen.getByRole('searchbox', { name: TEXTS.search });
    await user.click(search);

    await release();

    await waitFor(() => {
      expect(opener).not.toBeInTheDocument();
    });
    expect(screen.getByText(/se borró/)).toBeVisible();
    expect(search).toHaveFocus();
  });

  it('forgets an earlier failure when she asks again', async () => {
    const api = actsApi().answer('/models/delete_model', refusal(403));
    arrange(api);
    await confirmDeletion(LARGE);
    await screen.findByRole('alert');

    await askToDelete(LARGE);

    expect(screen.queryByRole('alert', { hidden: true })).not.toBeInTheDocument();
  });

  it('asks again while the core cannot answer about the removal, whatever uses it names', async () => {
    const api = actsApi()
      .answer('/models/get_model_removal', refusal(503))
      .answer('/models/list_model_uses', answered([use('CurrentModelOfJob')]));
    arrange(api);
    await confirmDeletion(LARGE);

    await pass(2);

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(screen.getByText(DELETION_TEXTS.waiting(LARGE))).toBeVisible();
  });

  it.each(['/models/get_model_removal', '/models/list_model_uses'] as const)(
    'asks nothing more when the screen closes while %s is in flight',
    async (path) => {
      const api = actsApi().answer('/models/get_model_removal', notRemovedYet());
      const release = hold(api, path);
      const view = arrange(api);
      await confirmDeletion(LARGE);
      await waitFor(() => {
        expect(paths(api)).toContain(path);
      });
      view.unmount();
      const asked = api.calls.length;

      await release();
      await pass();

      expect(api.calls).toHaveLength(asked);
    },
  );

  it('asks the core nothing more once the screen closes', async () => {
    const api = actsApi().answer('/models/get_model_removal', notRemovedYet());
    const view = arrange(api);
    await confirmDeletion(LARGE);
    await screen.findByText(DELETION_TEXTS.waiting(LARGE));
    view.unmount();
    const asked = api.calls.length;

    await pass(3);

    expect(api.calls).toHaveLength(asked);
  });
});

describe('a model that something uses is kept (UC-28 E9)', () => {
  it('names what uses it and asks the cloud store nothing', async () => {
    const api = actsApi()
      .answer('/models/delete_model', refusal(409, 'ModelInUse'))
      .answer(
        '/models/list_model_uses',
        answered([
          use('CurrentModelOfJob'),
          use('DetectorOfClassifier', { otherModel: ACT_IDS.speciesV4 }),
        ]),
      );
    arrange(api);

    await confirmDeletion('MegaDetector v6');

    const dialog = await screen.findByRole('dialog', {
      name: DELETION_TEXTS.keptTitle('MegaDetector v6'),
    });
    expect(dialog).toHaveAccessibleDescription(
      'Es el detector actual y SpeciesNet v4 lee sus cajas. PACHA conserva los dos modelos.',
    );
    expect(paths(api)).not.toContain('/models/get_model_removal');
  });

  it('closes on «Entendido» and keeps the model in the list', async () => {
    const api = actsApi()
      .answer('/models/delete_model', refusal(409, 'ModelInUse'))
      .answer('/models/list_model_uses', answered([use('Evaluation')]));
    arrange(api);
    await confirmDeletion(LARGE);

    await user.click(await screen.findByRole('button', { name: DELETION_TEXTS.understood }));

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: DELETION_TEXTS.rowLabel(LARGE) })).toHaveFocus();
  });

  it('says why when it cannot read the uses', async () => {
    const api = actsApi()
      .answer('/models/delete_model', refusal(409, 'ModelInUse'))
      .answer('/models/list_model_uses', { outcome: CallOutcome.CoreUnavailable });
    arrange(api);

    await confirmDeletion(LARGE);

    expect(await screen.findByRole('alert')).toHaveTextContent(
      DELETION_TEXTS.failed(ACT_FAILURES.noCore),
    );
  });

  it('says why when the core refuses the act for the role', async () => {
    const api = actsApi().answer('/models/delete_model', refusal(403));
    arrange(api);

    await confirmDeletion(LARGE);

    expect(await screen.findByRole('alert')).toHaveTextContent(
      DELETION_TEXTS.failed(ACT_FAILURES.role),
    );
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });
});

describe('the cloud store refuses the deletion on arrival (UC-28 E10)', () => {
  it('says since when the model is current and removes nothing', async () => {
    const api = actsApi()
      .answer('/models/get_model_removal', notRemovedYet())
      .answer('/models/list_model_uses', answered([use('CurrentModelOfJob')]));
    arrange(api);

    await confirmDeletion(LARGE);

    const dialog = await screen.findByRole('dialog', { name: DELETION_TEXTS.refusedTitle });
    expect(dialog).toHaveAccessibleDescription(
      'MegaDetector v6 large es el detector actual desde las 10:01 del 3 de octubre. Su registro y sus pesos se quedan en todas las computadoras.',
    );
    expect(screen.queryByText(/se borró/)).not.toBeInTheDocument();
    expect(screen.queryByText(DELETION_TEXTS.waiting(LARGE))).not.toBeInTheDocument();
    const about = { ml_practitioner: MEMBER, model: ACT_IDS.detectorLarge };
    expect(inputOf(api, '/models/get_model_removal')).toEqual(about);
    expect(inputOf(api, '/models/list_model_uses')).toEqual(about);
    // The model was used meanwhile, so the list is read again and agrees with the dialog.
    expect(paths(api).filter((path) => path === '/models/list_registered_models')).toHaveLength(2);
  });
});

async function openMapping(label: string): Promise<HTMLElement> {
  await user.click(await screen.findByRole('button', { name: MAPPING_TEXTS.rowLabel(label) }));
  return screen.getByRole('dialog', { name: MAPPING_TEXTS.title(label) });
}

const selectOf = (category: string) =>
  screen.findByRole('combobox', { name: MAPPING_TEXTS.selectLabel(category) });

async function choose(category: string, option: string): Promise<void> {
  await user.click(await selectOf(category));
  await user.click(screen.getByRole('option', { name: option }));
}

const PUDU = 'pudú del norte · Pudu mephistophiles · especie';

// Makes the core's answer to one operation wait until the test lets it go, so a test can act
// while the call is in flight.
function hold(api: FakeLocalApi, path: OperationPath): () => Promise<void> {
  const call = api.call.bind(api);
  let release: () => void = () => undefined;
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  api.call = async (asked, input) => {
    const answer = await call(asked, input);
    if (asked === path) {
      await gate;
    }
    return answer;
  };
  return async () => {
    await act(async () => {
      release();
      await gate;
    });
  };
}

describe('the change of a mapping (UC-28 V4)', () => {
  it('shows each category with the name of its value', async () => {
    const api = actsApi();
    arrange(api);

    await openMapping(LAB);

    expect(await selectOf('Pudu mephistophiles')).toHaveTextContent('animal, sin especie');
    expect(await selectOf('Puma concolor')).toHaveTextContent('puma · Puma concolor · especie');
    expect(inputOf(api, '/annotation/list_job_values')).toEqual({
      ml_practitioner: MEMBER,
      job: JOBS.species,
    });
    expect(inputOf(api, '/models/list_category_mappings')).toEqual({
      ml_practitioner: MEMBER,
      model: ACT_IDS.labValle,
    });
  });

  it('offers the change on a model trained here too', async () => {
    arrange(actsApi());

    expect(
      await screen.findByRole('button', { name: MAPPING_TEXTS.rowLabel('Selvanet v3') }),
    ).toBeVisible();
  });

  it('sends only the line that she changed and shows what the core holds', async () => {
    const api = actsApi();
    arrange(api);
    await openMapping(LAB);
    await choose('Pudu mephistophiles', PUDU);
    expect(screen.getByText('Antes: «animal, sin especie»')).toBeVisible();
    const after: readonly CategoryMapping[] = [
      { model_category: 'Pudu mephistophiles', mapped_value: VALUE_IDS.pudu },
      { model_category: 'Puma concolor', mapped_value: VALUE_IDS.puma },
    ];
    api.answer('/models/list_category_mappings', answered(after));

    await user.click(screen.getByRole('button', { name: MAPPING_TEXTS.save }));

    expect(await screen.findByText(MAPPING_TEXTS.saved)).toBeVisible();
    expect(inputOf(api, '/models/update_category_mappings')).toEqual({
      ml_practitioner: MEMBER,
      model: ACT_IDS.labValle,
      mapping: [{ model_category: 'Pudu mephistophiles', mapped_value: VALUE_IDS.pudu }],
    });
    expect(screen.getByText(PUDU)).toBeVisible();
    expect(screen.getByText('Antes: «animal, sin especie»')).toBeVisible();
    expect(screen.queryByRole('combobox')).not.toBeInTheDocument();
    expect(screen.getByText(MAPPING_TEXTS.saved).closest('[tabindex="-1"]')).toHaveFocus();
  });

  it('saves nothing while she has changed no value', async () => {
    const api = actsApi();
    arrange(api);
    await openMapping(LAB);
    await choose('Pudu mephistophiles', PUDU);
    await choose('Pudu mephistophiles', 'animal, sin especie');

    await user.click(screen.getByRole('button', { name: MAPPING_TEXTS.save }));

    expect(screen.getByRole('alert')).toHaveTextContent(MAPPING_TEXTS.nothingChanged);
    expect(paths(api)).not.toContain('/models/update_category_mappings');
  });

  it('keeps her choice after a refused save and saves it on the next press', async () => {
    const api = actsApi().answer('/models/update_category_mappings', refusal(403));
    arrange(api);
    await openMapping(LAB);
    await choose('Pudu mephistophiles', PUDU);

    await user.click(screen.getByRole('button', { name: MAPPING_TEXTS.save }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      MAPPING_TEXTS.failed(ACT_FAILURES.role),
    );
    expect(await selectOf('Pudu mephistophiles')).toHaveTextContent(PUDU);
    expect(screen.queryByText(MAPPING_TEXTS.saved)).not.toBeInTheDocument();
    api.answer('/models/update_category_mappings', {
      outcome: CallOutcome.Done,
      answer: undefined,
    });

    await user.click(screen.getByRole('button', { name: MAPPING_TEXTS.save }));

    expect(await screen.findByText(MAPPING_TEXTS.saved)).toBeVisible();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: MAPPING_TEXTS.understood }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('stays open while the core saves and takes no second press', async () => {
    const api = actsApi();
    const release = hold(api, '/models/update_category_mappings');
    arrange(api);
    await openMapping(LAB);
    await choose('Pudu mephistophiles', PUDU);
    await user.click(screen.getByRole('button', { name: MAPPING_TEXTS.save }));

    await user.keyboard('{Escape}');
    await user.click(screen.getByRole('button', { name: MAPPING_TEXTS.save }));

    expect(screen.getByRole('dialog', { name: MAPPING_TEXTS.title(LAB) })).toBeVisible();
    expect(paths(api).filter((path) => path === '/models/update_category_mappings')).toHaveLength(
      1,
    );
    await release();
    expect(await screen.findByText(MAPPING_TEXTS.saved)).toBeVisible();
  });

  it('keeps her choices when she clicks beside the dialog', async () => {
    arrange(actsApi());
    await openMapping(LAB);
    const veil = document.querySelector<HTMLElement>('.dialog-veil');
    if (veil === null) {
      throw new Error('The dialog has no veil.');
    }

    await user.click(veil);

    expect(screen.getByRole('dialog', { name: MAPPING_TEXTS.title(LAB) })).toBeVisible();
  });

  it('takes the warning away once she chooses a value', async () => {
    arrange(actsApi());
    await openMapping(LAB);
    await selectOf('Puma concolor');
    await user.click(screen.getByRole('button', { name: MAPPING_TEXTS.save }));
    expect(screen.getByRole('alert')).toBeVisible();

    await choose('Pudu mephistophiles', PUDU);

    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('changes nothing when she cancels, and gives the focus back to the row', async () => {
    const api = actsApi();
    arrange(api);
    await openMapping(LAB);
    await choose('Pudu mephistophiles', PUDU);

    await user.click(screen.getByRole('button', { name: MAPPING_TEXTS.cancel }));

    await waitFor(() => {
      expect(screen.getByRole('button', { name: MAPPING_TEXTS.rowLabel(LAB) })).toHaveFocus();
    });
    expect(paths(api)).not.toContain('/models/update_category_mappings');
  });

  it('offers a retired value only to the category that holds it', async () => {
    const api = actsApi().answer(
      '/models/list_category_mappings',
      answered([
        { model_category: 'Lycalopex', mapped_value: VALUE_IDS.oldFox },
        { model_category: 'Puma concolor', mapped_value: VALUE_IDS.puma },
      ]),
    );
    arrange(api);
    await openMapping(LAB);
    expect(await selectOf('Lycalopex')).toHaveTextContent('zorro antiguo (retirado)');

    await user.click(await selectOf('Puma concolor'));

    expect(screen.queryByRole('option', { name: /zorro antiguo/ })).not.toBeInTheDocument();
  });

  it('says that a value of a field she cannot see is one', async () => {
    const api = actsApi().answer('/annotation/list_job_values', answered([]));
    arrange(api);

    await openMapping(LAB);

    expect(await selectOf('Puma concolor')).toHaveTextContent(MAPPING_TEXTS.unseenValue);
  });

  it('reads the values of every field of the model', async () => {
    const api = actsApi([
      actRow({
        model: ACT_IDS.labValle,
        name: 'Lab-Valle',
        version: '1.2',
        jobs: [JOBS.species, JOBS.detection],
      }),
    ]);
    const call = api.call.bind(api);
    // Each field holds its own values: the species field the first two, the other one the rest.
    api.call = (async (path, input) => {
      if (path !== '/annotation/list_job_values') {
        return call(path, input);
      }
      await call(path, input);
      const own = (input as { job: string }).job === JOBS.species ? [0, 1] : [2];
      return answered(SPECIES_VALUES.filter((_, index) => own.includes(index)));
    }) as typeof api.call;
    arrange(api);

    await openMapping(LAB);

    expect(await selectOf('Puma concolor')).toHaveTextContent('puma · Puma concolor · especie');
    expect(await selectOf('Pudu mephistophiles')).toHaveTextContent('animal, sin especie');
    expect(
      api.calls
        .filter((call) => call.path === '/annotation/list_job_values')
        .map((call) => call.input),
    ).toEqual([
      { ml_practitioner: MEMBER, job: JOBS.species },
      { ml_practitioner: MEMBER, job: JOBS.detection },
    ]);
  });

  it.each(['/models/list_category_mappings', '/annotation/list_job_values'] as const)(
    'says why %s failed and reads again on request',
    async (path) => {
      const api = actsApi().answer(path, { outcome: CallOutcome.CoreUnavailable });
      arrange(api);
      await openMapping(LAB);
      expect(await screen.findByRole('alert')).toHaveTextContent(ACT_FAILURES.noCore);
      expect(screen.getByRole('button', { name: MAPPING_TEXTS.save })).toBeDisabled();
      api.answer('/models/list_category_mappings', answered(MAPPING));
      api.answer('/annotation/list_job_values', answered(SPECIES_VALUES));

      await user.click(screen.getByRole('button', { name: MAPPING_TEXTS.retry }));

      expect(await selectOf('Puma concolor')).toHaveTextContent('puma · Puma concolor · especie');
      expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    },
  );

  it('says that it reads while the mapping is on its way', async () => {
    const api = actsApi();
    const release = hold(api, '/models/list_category_mappings');
    arrange(api);
    await openMapping(LAB);
    expect(screen.getByText(MAPPING_TEXTS.reading)).toBeVisible();

    await release();

    expect(await selectOf('Puma concolor')).toBeVisible();
    expect(screen.queryByText(MAPPING_TEXTS.reading)).not.toBeInTheDocument();
  });

  it('shows eight categories at a time and finds the others by name or value', async () => {
    const many: CategoryMapping[] = Array.from({ length: 11 }, (_, index) => ({
      model_category: `categoría ${String(index + 1).padStart(2, '0')}`,
      mapped_value: index === 10 ? VALUE_IDS.pudu : VALUE_IDS.animal,
    }));
    arrange(actsApi().answer('/models/list_category_mappings', answered(many)));
    await openMapping(LAB);
    await selectOf('categoría 01');
    expect(screen.getAllByRole('combobox')).toHaveLength(8);

    await user.click(screen.getByRole('button', { name: 'Página siguiente' }));
    expect(screen.getAllByRole('combobox')).toHaveLength(3);
    await user.type(screen.getByRole('searchbox', { name: MAPPING_TEXTS.search }), 'pudú');

    expect(screen.getAllByRole('combobox')).toHaveLength(1);
    expect(await selectOf('categoría 11')).toBeVisible();
    await user.type(screen.getByRole('searchbox', { name: MAPPING_TEXTS.search }), 'z');
    expect(screen.getByText(MAPPING_TEXTS.noMatch)).toBeVisible();
  });

  it('says that a model with no category has none', async () => {
    arrange(actsApi().answer('/models/list_category_mappings', answered([])));

    await openMapping(LAB);

    expect(await screen.findByText(MAPPING_TEXTS.noLines)).toBeVisible();
  });
});
