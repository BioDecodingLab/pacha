/**
 * The calibration of UC-47 on the consensus rule page, against a fake core: the main flow, V2,
 * V3 and the exceptions E1 to E7.
 */

import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent, { type UserEvent } from '@testing-library/user-event';
import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest';

import type { components } from '../../../shared/api/schema.ts';
import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import { CallOutcome, type OperationPath } from '../../api/local-api.ts';
import { renderWithAnswers } from '../../testing/render-with-answers.ts';
import { ConsensusRule, timeText } from '../consensus-rule/ConsensusRule.tsx';
import { greta, IDS, refused } from '../consensus-rule/fixtures.ts';
import { TEXTS as RULE_TEXTS } from '../consensus-rule/texts.ts';
import { sinceWhen } from './CalibrationDialogs.tsx';
import { dayText, timeOfDay } from './calibration-view.ts';
import {
  CalibrationCore,
  COMPUTED_AT,
  RESULT,
  type Fate,
  NEWER_AUDIT_LINE,
  NEWER_RULE,
  OTHER_ENTRY,
  PEOPLE_IDS,
  PREVIEW,
  previewId,
  REPORT,
  ROWS,
} from './fixtures.ts';
import { TEXTS } from './texts.ts';

const DEER = 'Venado de cola blanca (Odocoileus virginianus)';

// The rule page's sliders measure themselves with ResizeObserver, which jsdom lacks, so a
// stand-in exists only while these tests run.
beforeAll(() => {
  vi.stubGlobal(
    'ResizeObserver',
    class {
      observe(): void {
        return;
      }
      unobserve(): void {
        return;
      }
      disconnect(): void {
        return;
      }
    },
  );
});
afterAll(() => {
  vi.unstubAllGlobals();
});

interface Page {
  readonly api: CalibrationCore;
  readonly user: UserEvent;
}

// Opens the page with the core's answers on it, so that no test waits for the opening. The page
// renders whole at each answer. On one processor of the loaded node, its first opening took 1.2 to
// 1.6 s and its second up to 1.1 s, past the 1 s of a wait (rule 12 of docs/testing.md, D-1119).
// The first two tests read the card without a wait, so they fail if a timed opening returns here.
async function arrange(
  change: (api: CalibrationCore) => void = () => undefined,
  retryMs = 20,
  roles: readonly components['schemas']['Role'][] = ['coordinator', 'expert'],
): Promise<Page> {
  const api = new CalibrationCore();
  change(api);
  await renderWithAnswers(() => {
    render(
      <LocalApiProvider api={api}>
        <ConsensusRule person={greta(roles)} retryMs={retryMs} />
      </LocalApiProvider>,
    );
  });
  return { api, user: userEvent.setup({ delay: null }) };
}

const calls = (api: CalibrationCore, path: OperationPath): unknown[] =>
  api.calls.filter((call) => call.path === path).map((call) => call.input);

async function calibrate(page: Page): Promise<HTMLElement> {
  await page.user.click(await screen.findByRole('button', { name: TEXTS.calibrate }));
  return screen.findByRole('dialog');
}

async function accept(page: Page): Promise<void> {
  const dialog = await calibrate(page);
  await page.user.click(within(dialog).getByRole('button', { name: TEXTS.dialog.accept }));
}

const card = (): HTMLElement => screen.getByRole('region', { name: TEXTS.card.title });

// Holds the answers of one operation until the test releases them: every answer, or only as
// many of the next ones as `only` says.
function hold(api: CalibrationCore, path: OperationPath, only = Infinity): () => Promise<void> {
  let left = only;
  let release = (): void => undefined;
  const held = new Promise<void>((resolve) => {
    release = resolve;
  });
  const call = api.call.bind(api);
  api.call = new Proxy(call, {
    apply: (target, self, [asked, input]: [OperationPath, never]) =>
      asked === path && left-- > 0
        ? held.then(() => Reflect.apply(target, self, [asked, input]))
        : Reflect.apply(target, self, [asked, input]),
  });
  return () =>
    act(async () => {
      release();
      await held;
    });
}

async function openReport(page: Page): Promise<HTMLElement> {
  await page.user.click(await screen.findByRole('button', { name: TEXTS.card.report }));
  return screen.findByRole('region', { name: TEXTS.report.accuracy });
}

const answerReport = (
  api: CalibrationCore,
  change: Partial<components['schemas']['ValidationReport']>,
): void => {
  api.answer('/annotation/get_validation_report', {
    outcome: CallOutcome.Done,
    answer: { ...REPORT, ...change },
  });
};

// The walks of this file type a target, sign it or go through the dialogs, and the page renders
// whole at each key. The longest take 0.8 to 1.0 s alone, so rule 10 of docs/testing.md gives each
// test up to 20 s. The waits keep testing-library's 1 s, and a walk that hangs still fails (D-1119).
const WALK = { timeout: 20_000 };

describe('the card before she calibrates', WALK, () => {
  it('says who calibrated last and when', async () => {
    await arrange();

    expect(screen.getByText('Calibrada el 1 oct por Nora Salcedo')).toBeVisible();
    expect(within(card()).getByText(TEXTS.card.intro)).toBeVisible();
  });

  it('says that the starting values rule while no calibration counts', async () => {
    await arrange((api) => {
      api.counted = null;
    });

    expect(screen.getByText(TEXTS.card.startingValues)).toBeVisible();
  });
});

describe('the main flow', WALK, () => {
  it('shows what the answers teach in the dialog and the two tables', async () => {
    const page = await arrange();

    const dialog = await calibrate(page);

    expect(within(dialog).getByText(TEXTS.dialog.ready)).toBeVisible();
    expect(dialog).toHaveTextContent('1 campo pasaría a ser Final y 1 dejaría de serlo.');
    expect(dialog).toHaveTextContent('Olga Peña0,88 → 0,91Mamíferos medianos');
    expect(dialog).toHaveTextContent('Iker Salas0,70 → 0,62Felinos');
    expect(dialog).toHaveTextContent('Ilse Duarte0,97 → 0,995Mamíferos medianos');
    expect(dialog).toHaveTextContent('Olga Peña0,68 → 0,71Composición del grupo');
    expect(dialog).toHaveTextContent(`Modelo 0121${TEXTS.dialog.modelNote}`);
    expect(dialog).toHaveTextContent('1 campo donde un modelo estadístico');
    expect(dialog).toHaveTextContent('línea de auditoría: 70 %');
    expect(dialog).toHaveTextContent(TEXTS.audit.methods);
    // The values are of the version on screen, so the page reads the rule once, as it opens.
    expect(calls(page.api, '/annotation/get_consensus_rule')).toHaveLength(1);
  });

  it('counts the fields that would move each way', async () => {
    const page = await arrange((api) => {
      api.preview = {
        ...PREVIEW,
        become_final: [...PREVIEW.become_final, ...PREVIEW.stop_being_final],
        stop_being_final: [],
      };
    });

    const dialog = await calibrate(page);

    expect(dialog).toHaveTextContent('2 campos pasarían a ser Final y 0 dejarían de serlo.');
  });

  it('lists each person for each group and field, the flagged and the changes', async () => {
    const page = await arrange();

    await calibrate(page);
    await page.user.keyboard('{Escape}');

    const shown = card();
    expect(shown).toHaveTextContent(TEXTS.card.reviewed);
    expect(shown).toHaveTextContent(
      'Olga PeñaMamíferos medianos · acertó el 92 % · fáciles 0,92 · difíciles 0,75 · ' +
        'en uso 0,88',
    );
    expect(shown).toHaveTextContent('Olga PeñaComposición del grupo · acertó el 65 %');
    expect(shown).toHaveTextContent(TEXTS.card.boundNote('0,995'));
    expect(within(shown).getAllByText(TEXTS.card.atBound)).toHaveLength(1);
    expect(shown).toHaveTextContent(`${TEXTS.card.flagged}Bruno Prado`);
    expect(shown).not.toHaveTextContent(TEXTS.card.weights);
    expect(shown).toHaveTextContent(
      `${TEXTS.card.becomes}Campo de una secuencia (0141)` +
        'Pasaría a ser Final · 99,0 % seguro · la regla pide 95,0 %',
    );
    expect(shown).toHaveTextContent(
      'Dejaría de ser Final · 92,5 % seguro · la regla pide 97,5 % · ' +
        'cambió de estado 2 veces antes',
    );
    expect(shown).not.toHaveTextContent('cambió de estado 0');
    expect(shown).toHaveTextContent('Modelo 0121 · Venado de cola blanca');
    const falling = [...shown.querySelectorAll('li')].filter((row) =>
      row.querySelector('[data-falls]'),
    );
    expect(falling.map((row) => row.textContent)).toEqual([expect.stringContaining('Iker Salas')]);
    expect(await within(shown).findByText(/más probable/u)).toHaveTextContent(
      `Los dos modelos ven más probable «${DEER}» que la regla; el más seguro es MACE ` +
        '(81 %), por encima de la línea de auditoría del 70 %.',
    );
    expect(calls(page.api, '/annotation/open_field_answers')).toEqual([
      { coordinator: greta().person, fields_of_a_sequence: [ROWS.audited] },
    ]);
  });

  it('writes a drawing weight, 1 ÷ the average miss, rounded for reading', async () => {
    const page = await arrange((api) => {
      api.preview = {
        ...PREVIEW,
        drawing_weights: [{ person: PEOPLE_IDS.ilse, box_weight: 1 / 0.033, span_weight: 2.5 }],
      };
    });

    await calibrate(page);

    expect(document.body).toHaveTextContent(
      `${TEXTS.card.weights}Ilse Duartecajas 30 · tramos 2,5`,
    );
  });

  it('never writes the target for a field just under it', async () => {
    const page = await arrange((api) => {
      api.preview = {
        ...PREVIEW,
        stop_being_final: [
          { field: ROWS.stops, sureness: 0.9496, asked: 0.95, earlier_changes: 0 },
        ],
      };
    });

    await calibrate(page);

    expect(document.body).toHaveTextContent(
      `Dejaría de ser Final · ${RULE_TEXTS.sure('94,96 %', '95,0 %').replaceAll('\u00a0', ' ')}`,
    );
  });

  it('names a model once in the dialog and lists each of its categories on the card', async () => {
    const page = await arrange((api) => {
      api.preview = {
        ...PREVIEW,
        model_precisions: [
          ...PREVIEW.model_precisions,
          { model: PREVIEW.model_precisions[0]?.model ?? '', category: IDS.family, precision: 0.8 },
        ],
      };
    });

    const dialog = await calibrate(page);

    expect(within(dialog).getAllByText('Modelo 0121')).toHaveLength(1);
    await page.user.keyboard('{Escape}');
    await waitFor(() => {
      // Only a species is written with a scientific name.
      expect(card()).toHaveTextContent('Modelo 0121 · Familia80 %');
    });
    expect(card()).toHaveTextContent(`Modelo 0121 · ${DEER}96 %`);
    expect(card()).toHaveTextContent(TEXTS.card.precisionNote);
  });

  it('names the hierarchical model when it is the surest', async () => {
    const page = await arrange((api) => {
      api.preview = {
        ...PREVIEW,
        audit: PREVIEW.audit.map((each) => ({ ...each, found_by: 'hierarchical Dawid–Skene' })),
      };
    });

    await calibrate(page);
    await page.user.keyboard('{Escape}');

    await waitFor(() => {
      expect(card()).toHaveTextContent('el más seguro es Dawid–Skene jerárquico (81 %)');
    });
  });

  it('shows no audit value while PACHA records that she saw the fields', async () => {
    const page = await arrange();
    const release = hold(page.api, '/annotation/open_field_answers');

    await calibrate(page);
    await page.user.keyboard('{Escape}');

    expect(within(card()).getByText(TEXTS.card.auditOpening)).toBeVisible();
    expect(card()).not.toHaveTextContent('el más seguro es');
    await release();
    expect(await within(card()).findByText(/el más seguro es/u)).toBeVisible();
  });

  it('says that PACHA computes, with its button busy', async () => {
    const page = await arrange();
    const release = hold(page.api, '/annotation/get_calibration_preview');

    await page.user.click(await screen.findByRole('button', { name: TEXTS.calibrate }));

    expect(screen.getByText(TEXTS.calculating)).toBeVisible();
    expect(screen.getByRole('button', { name: TEXTS.calibrate })).toHaveAttribute(
      'aria-busy',
      'true',
    );
    await release();
    expect(await screen.findByRole('dialog')).toBeVisible();
    expect(screen.queryByText(TEXTS.calculating)).not.toBeInTheDocument();
  });

  it('hides the audit values when PACHA cannot record that she saw the fields', async () => {
    const page = await arrange((api) => {
      api.answer('/annotation/open_field_answers', refused(507));
    });

    await calibrate(page);
    await page.user.keyboard('{Escape}');

    expect(await within(card()).findByText(TEXTS.card.auditHidden)).toBeVisible();
    expect(card()).not.toHaveTextContent('más probable');
  });

  it('hides the values of a new audit until PACHA records that she saw its fields', async () => {
    const page = await arrange((api) => {
      api.fate = 'answersChanged';
    });
    const dialog = await calibrate(page);
    await screen.findByText(/el más seguro es/u);
    const release = hold(page.api, '/annotation/open_field_answers');
    // The values computed again audit another field, which no record covers yet.
    page.api.preview = {
      ...PREVIEW,
      audit: PREVIEW.audit.map((each) => ({ ...each, field: ROWS.stops })),
    };

    await page.user.click(within(dialog).getByRole('button', { name: TEXTS.dialog.accept }));
    await screen.findByRole('dialog', { name: TEXTS.dialog.recalculated });

    expect(screen.queryByText(/el más seguro es/u)).not.toBeInTheDocument();
    expect(screen.getByText(TEXTS.card.auditOpening)).toBeInTheDocument();
    await release();
    expect(await screen.findByText(/el más seguro es/u)).toBeInTheDocument();
  });

  it('keeps the values of a new audit when the record of an older one arrives late', async () => {
    const page = await arrange((api) => {
      api.fate = 'answersChanged';
    });
    const release = hold(page.api, '/annotation/open_field_answers', 1);
    const dialog = await calibrate(page);
    page.api.preview = {
      ...PREVIEW,
      audit: PREVIEW.audit.map((each) => ({ ...each, field: ROWS.stops })),
    };
    await page.user.click(within(dialog).getByRole('button', { name: TEXTS.dialog.accept }));
    await screen.findByText(/el más seguro es/u);

    await release();

    expect(screen.getByText(/el más seguro es/u)).toBeInTheDocument();
  });

  it('opens the dialog again without computing again once she closes it', async () => {
    const page = await arrange();
    await calibrate(page);
    await page.user.click(screen.getByRole('button', { name: TEXTS.close }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByRole('button', { name: TEXTS.calibrate })).toHaveFocus();
    });

    await page.user.click(screen.getByRole('button', { name: TEXTS.card.decide }));

    expect(await screen.findByRole('dialog')).toHaveTextContent(TEXTS.dialog.ready);
    expect(calls(page.api, '/annotation/get_calibration_preview')).toHaveLength(1);
  });

  it('saves the values she reviewed and shows what was judged again', async () => {
    const page = await arrange();

    await accept(page);

    const heading = await screen.findByRole('heading', { name: TEXTS.saved.title });
    expect(heading).toBeVisible();
    expect(heading.closest('.calibration-page')).toHaveFocus();
    expect(calls(page.api, '/annotation/accept_calibration')).toEqual([
      { coordinator: greta().person, preview: PREVIEW },
    ]);
    expect(document.body).toHaveTextContent(
      'firmada por Greta Rivas y enviada al momento. Reemplaza a la calibración anterior y se ' +
        'calculó con la versión 7 de la regla.',
    );
    expect(document.body).toHaveTextContent('Pasó a ser Final · 99,0 % seguro');
    expect(document.body).toHaveTextContent(TEXTS.change.stopped);
    expect(document.body).toHaveTextContent('1 discrepancia va a la cola de revisión.');
    expect(await screen.findByText(/ve más probable/u)).toHaveTextContent(`«${DEER}»`);
  });

  it('rounds down the sureness of a field that became Final', async () => {
    const page = await arrange((api) => {
      api.result = {
        ...RESULT,
        became_final: [{ field: ROWS.becomes, sureness: 0.9996, asked: 0.95, earlier_changes: 0 }],
      };
    });

    await accept(page);

    await screen.findByRole('heading', { name: TEXTS.saved.title });
    expect(document.body).toHaveTextContent('Pasó a ser Final · 99,96 % seguro');
  });

  it('lists a field that only stopped being Final', async () => {
    const page = await arrange((api) => {
      api.result = { ...RESULT, became_final: [] };
    });

    await accept(page);

    await screen.findByRole('heading', { name: TEXTS.saved.title });
    expect(document.body).toHaveTextContent(TEXTS.change.stopped);
    expect(screen.queryByText(TEXTS.saved.noChanges)).not.toBeInTheDocument();
  });

  it.each<[components['schemas']['Role'][], number]>([
    [['coordinator', 'expert'], 1],
    [['coordinator', 'specialist'], 1],
    [['coordinator'], 0],
  ])('as %s, says %s times that the fields miss her batches (D-782)', async (roles, times) => {
    const page = await arrange(undefined, 20, roles);

    await accept(page);

    await screen.findByText(/ve más probable/u);
    expect(screen.queryAllByText(TEXTS.saved.notYourBatches)).toHaveLength(times);
  });

  it('promises nothing about her batches when PACHA could not record what she saw', async () => {
    const page = await arrange((api) => {
      api.answer('/annotation/open_field_answers', refused(507));
    });

    await accept(page);
    await screen.findByRole('heading', { name: TEXTS.saved.title });

    expect(await screen.findByText(TEXTS.card.auditHidden)).toBeVisible();
    expect(screen.queryByText(TEXTS.saved.notYourBatches)).not.toBeInTheDocument();
  });

  it('writes the audit line of the rule on the saved page', async () => {
    const page = await arrange((api) => {
      api.version = {
        ...api.version,
        parameters: { ...api.version.parameters, audit_line: 0.6 },
      };
    });

    await accept(page);

    expect(await screen.findByText(/ve más probable/u)).toHaveTextContent(
      'línea de auditoría del 60 %',
    );
  });

  it('returns to the rule page from the saved calibration with the new card', async () => {
    const page = await arrange();
    await accept(page);

    await page.user.click(await screen.findByRole('button', { name: TEXTS.understood }));

    expect(await screen.findByText(/Calibrada el 19 oct por Greta Rivas/u)).toBeVisible();
    await waitFor(() => {
      expect(screen.getByRole('button', { name: TEXTS.calibrate })).toHaveFocus();
    });
  });

  it('waits for the cloud until the calibration counts', async () => {
    const page = await arrange((api) => {
      api.fate = 'waits';
    });
    await accept(page);
    expect(await screen.findByText(TEXTS.waiting.text, { exact: false })).toBeVisible();
    expect(screen.getByRole('button', { name: TEXTS.calibrate })).toHaveAttribute(
      'aria-busy',
      'true',
    );
    expect(screen.queryByRole('button', { name: TEXTS.card.decide })).not.toBeInTheDocument();

    page.api.counted = {
      calibration: PREVIEW.calibration,
      saved_at: COMPUTED_AT,
      saved_by: 'Greta Rivas',
      counted: true,
    };

    expect(await screen.findByRole('heading', { name: TEXTS.saved.title })).toBeVisible();
  });

  it('reads again when she asks while the cloud has not registered it', async () => {
    const page = await arrange((api) => {
      api.fate = 'waits';
    }, 60_000);
    await accept(page);
    await screen.findByRole('button', { name: TEXTS.waiting.readAgain });
    page.api.counted = {
      calibration: PREVIEW.calibration,
      saved_at: COMPUTED_AT,
      saved_by: 'Greta Rivas',
      counted: true,
    };

    await page.user.click(screen.getByRole('button', { name: TEXTS.waiting.readAgain }));

    expect(await screen.findByRole('heading', { name: TEXTS.saved.title })).toBeVisible();
  });

  it('leaves her calibration counted when a synchronisation lands between the reads', async () => {
    const page = await arrange((api) => {
      api.fate = 'waits';
    }, 60_000);
    const dialog = await calibrate(page);
    const call = page.api.call.bind(page.api);
    let landed = false;
    // Her calibration and a later version arrive together, right after the first of the reads.
    page.api.call = new Proxy(call, {
      apply: (target, self, [path, input]: [OperationPath, never]) => {
        const answer: unknown = Reflect.apply(target, self, [path, input]);
        const reads = ['/annotation/get_counted_calibration', '/annotation/get_latest_rule_change'];
        if (!landed && reads.includes(path)) {
          landed = true;
          page.api.counted = {
            calibration: PREVIEW.calibration,
            saved_at: COMPUTED_AT,
            saved_by: 'Greta Rivas',
            counted: true,
          };
          page.api.latest = NEWER_RULE;
        }
        return answer;
      },
    });

    await page.user.click(within(dialog).getByRole('button', { name: TEXTS.dialog.accept }));

    expect(await screen.findByRole('heading', { name: TEXTS.saved.title })).toBeVisible();
  });

  it('says that it could not read the state when the result cannot be read', async () => {
    const page = await arrange((api) => {
      api.unavailable.add('/annotation/get_calibration_result');
    });

    await accept(page);

    expect(await screen.findByText(TEXTS.unread.text, { exact: false })).toBeVisible();
  });

  it('says nothing of her calibration when the counted one cannot be read', async () => {
    const page = await arrange((api) => {
      api.fate = 'ruleFirst';
    });
    const dialog = await calibrate(page);
    page.api.unavailable.add('/annotation/get_counted_calibration');

    await page.user.click(within(dialog).getByRole('button', { name: TEXTS.dialog.accept }));

    expect(await screen.findByText(TEXTS.unread.text, { exact: false })).toBeVisible();
    expect(screen.queryByText(TEXTS.ruleFirst.title)).not.toBeInTheDocument();
  });

  it.each<[Fate, string]>([
    ['offline', TEXTS.failures.accept.needsCloud],
    ['silent', TEXTS.failures.accept.unconfirmed],
  ])('keeps the dialog with the reason when accepting fails as %s', async (fate, message) => {
    const page = await arrange((api) => {
      api.fate = fate;
    });

    await accept(page);

    expect(await screen.findByRole('alert')).toHaveTextContent(message);
    expect(screen.getByRole('dialog')).toHaveTextContent(TEXTS.dialog.ready);
  });

  it('says why the calibration could not be computed', async () => {
    const page = await arrange((api) => {
      api.unavailable.add('/annotation/get_calibration_preview');
    });

    await page.user.click(await screen.findByRole('button', { name: TEXTS.calibrate }));

    expect(await screen.findByRole('alert')).toBeVisible();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });
});

describe('V2, the validation report', WALK, () => {
  it('gives the figures of each method over the whole period', async () => {
    const page = await arrange();

    const accuracy = await openReport(page);

    expect(accuracy.closest('.calibration-page')).toHaveFocus();
    expect(accuracy).toHaveTextContent('412 secuencias comprobadas al azar');
    expect(screen.getByText(/Reproduce las 412 secuencias/u)).toBeVisible();
    const [shares, others] = within(accuracy).getAllByRole('table');
    expect(shares).toHaveTextContent('Regla en uso (versión vigente)96,8 %95,1 % a 98,5 %');
    expect(shares).toHaveTextContent('Estima cuántas veces cada persona confunde');
    expect(others).toHaveTextContent('Regla en uso (versión vigente)3396 %');
    expect(others).toHaveTextContent(`Mayoría simple114${TEXTS.report.noConfidence}`);
    expect(others).toHaveTextContent('MACE4594 %');
    expect(others).toHaveTextContent('Dawid–Skene jerárquico2697 %');
  });

  it('gives each method month by month, in the order of the months', async () => {
    const page = await arrange();

    const accuracy = await openReport(page);

    const months = within(accuracy).getByRole('table', { name: TEXTS.report.monthly });
    expect(months).toHaveTextContent(/Agosto de 2026.*Septiembre de 2026.*Octubre de 2026/u);
    expect(months).toHaveTextContent('Septiembre de 2026Regla en uso (versión vigente)95,2 %');
    expect(months).toHaveTextContent('MACE94,5 %92,5 % a 96,5 %');
  });

  it('gives the recall of each species by method, with the method in plain words', async () => {
    const page = await arrange();

    const accuracy = await openReport(page);

    const recall = within(accuracy).getByRole('table', { name: TEXTS.report.recall });
    expect(recall).toHaveTextContent(`${DEER}Regla en uso (versión vigente)97 %95 % a 99 %`);
    expect(recall).toHaveTextContent('MACE95 %93 % a 97 %');
    expect(recall).toHaveTextContent(
      'Oso andino (Tremarctos ornatus)Regla en uso (versión vigente)93 %',
    );
    expect(recall).toHaveTextContent(/Odocoileus virginianus.*Tremarctos ornatus/u);
  });

  it('draws no table of species when the checked fields name none', async () => {
    const page = await arrange((api) => {
      answerReport(api, {
        methods: REPORT.methods.map((each) => ({ ...each, recall_per_species: [] })),
      });
    });

    const accuracy = await openReport(page);

    expect(
      within(accuracy).queryByRole('table', { name: TEXTS.report.recall }),
    ).not.toBeInTheDocument();
  });

  it('gives each share of confirmations with its interval', async () => {
    const page = await arrange();

    const accuracy = await openReport(page);

    expect(accuracy).toHaveTextContent(
      'el 96 % de las propuestas aceptadas (intervalo al 95 %: 94 % a 98 %).',
    );
    expect(accuracy).toHaveTextContent(
      'el 94 % de las especies que eligieron las personas (intervalo al 95 %: 91 % a 96 %).',
    );
  });

  it('gives the experts, the detector, the strict rule and the size', async () => {
    const page = await arrange();
    await screen.findByRole('button', { name: TEXTS.card.report });
    // Another coordinator's version arrives after the page opened, and the report follows it.
    page.api.version = {
      ...page.api.version,
      parameters: { ...page.api.version.parameters, detector_blank_weight: 1.1 },
    };

    await openReport(page);

    const experts = screen.getByRole('region', { name: TEXTS.report.experts });
    expect(experts).toHaveTextContent(TEXTS.report.expertsNote);
    expect(experts).toHaveTextContent('Ilse Duarte92 de 9399 %, de 95 % a 100 %');
    expect(experts).toHaveTextContent('Olga Peña92 de 94');
    expect(experts).not.toHaveTextContent(TEXTS.report.twoExperts);
    expect(experts).toHaveTextContent(
      'umbral de 0,2, el detector no encontró nada en 2 de las 181 secuencias con animal de ' +
        'día y en 4 de las 87 de noche. Estos fallos dejan su voto fijo en 1,10 puntos.',
    );
    expect(experts).toHaveTextContent('6 campos más habrían ido a los expertos');
    expect(experts).toHaveTextContent('se basa en 412 secuencias');
  });

  it('gives two experts their agreement only and no size warning when large', async () => {
    const page = await arrange((api) => {
      answerReport(api, {
        sequences: 1,
        below_validation_size: false,
        expert_agreement: REPORT.expert_agreement.slice(0, 2),
      });
    });

    await openReport(page);

    const experts = screen.getByRole('region', { name: TEXTS.report.experts });
    expect(experts).toHaveTextContent(TEXTS.report.twoExperts);
    expect(experts).not.toHaveTextContent('validar la regla necesita');
    expect(screen.getByText(/Reproduce la secuencia que/u)).toBeVisible();
  });

  it('says that no expert error is measured while no experts were compared', async () => {
    const page = await arrange((api) => {
      answerReport(api, { expert_agreement: [] });
    });

    await openReport(page);

    const experts = screen.getByRole('region', { name: TEXTS.report.experts });
    expect(experts).toHaveTextContent(TEXTS.report.noExperts);
    expect(experts).not.toHaveTextContent(TEXTS.report.expertsNote);
    expect(experts).not.toHaveTextContent(TEXTS.report.expertsCompared);
    expect(experts).not.toHaveTextContent(TEXTS.report.twoExperts);
  });

  it('says that no sequence was checked at random, without empty figures', async () => {
    const page = await arrange((api) => {
      answerReport(api, {
        sequences: 0,
        methods: [],
        months: [],
        expert_agreement: [],
        confirmation_by_kind: { accepted_proposal: null, chosen_by_people: null },
      });
    });

    const accuracy = await openReport(page);

    expect(accuracy).toHaveTextContent(TEXTS.report.nothingChecked);
    expect(within(accuracy).queryByRole('table')).not.toBeInTheDocument();
    expect(screen.queryByText(/Reproduce/u)).not.toBeInTheDocument();
    expect(screen.queryByText(/el detector no encontró/u)).not.toBeInTheDocument();
  });

  it.each([
    ['accepted_proposal', TEXTS.report.confirmed.noAccepted],
    ['chosen_by_people', TEXTS.report.confirmed.noChosen],
  ] as const)('writes a sentence for a missing share of %s', async (kind, sentence) => {
    const page = await arrange((api) => {
      answerReport(api, {
        confirmation_by_kind: { ...REPORT.confirmation_by_kind, [kind]: null },
      });
    });

    const accuracy = await openReport(page);

    expect(accuracy).toHaveTextContent(sentence);
  });

  it.each<[OperationPath]>([
    ['/annotation/get_validation_report'],
    ['/annotation/get_consensus_rule'],
  ])('shows why the report cannot be read when %s fails', async (path) => {
    const page = await arrange();
    await screen.findByRole('button', { name: TEXTS.card.report });
    page.api.answer(path, refused(503));
    page.api.unreadable = true;

    await page.user.click(screen.getByRole('button', { name: TEXTS.card.report }));

    expect(await screen.findByRole('alert')).toHaveTextContent('PACHA no puede hacerlo ahora.');
  });

  it('returns to the card, on the link that she used', async () => {
    const page = await arrange();
    await page.user.click(await screen.findByRole('button', { name: TEXTS.card.report }));

    await page.user.click(await screen.findByRole('button', { name: TEXTS.report.back }));

    await waitFor(() => {
      expect(screen.getByRole('button', { name: TEXTS.card.report })).toHaveFocus();
    });
  });
});

describe('V3, keeping the values in use', WALK, () => {
  it('declines the calibration and says what still happens', async () => {
    const page = await arrange();
    const dialog = await calibrate(page);

    await page.user.click(within(dialog).getByRole('button', { name: TEXTS.dialog.keep }));

    expect(await screen.findByText(TEXTS.declined)).toBeVisible();
    expect(calls(page.api, '/annotation/decline_calibration')).toEqual([
      { coordinator: greta().person, preview: PREVIEW },
    ]);
    expect(calls(page.api, '/annotation/accept_calibration')).toEqual([]);
    await page.user.click(screen.getByRole('button', { name: TEXTS.understood }));
    expect(screen.queryByText(TEXTS.declined)).not.toBeInTheDocument();
  });

  it.each([
    ['without the cloud', refused(507), TEXTS.failures.decline.needsCloud],
    [
      'with a silent core',
      { outcome: CallOutcome.CoreUnavailable },
      TEXTS.failures.decline.unconfirmed,
    ],
  ])('words a failed decline %s as the audit that it saves', async (_case, result, message) => {
    const page = await arrange((api) => {
      api.answer('/annotation/decline_calibration', result);
    });
    const dialog = await calibrate(page);

    await page.user.click(within(dialog).getByRole('button', { name: TEXTS.dialog.keep }));

    expect(await screen.findByRole('alert')).toHaveTextContent(message);
    expect(screen.queryByText(TEXTS.declined)).not.toBeInTheDocument();
  });
});

describe('the exceptions', WALK, () => {
  it('E1: keeps the values when no expert has confirmed an answer', async () => {
    const page = await arrange((api) => {
      api.nothingToLearn = true;
    });

    const dialog = await calibrate(page);

    expect(dialog).toHaveTextContent(TEXTS.nothing.text);
    await page.user.click(within(dialog).getByRole('button', { name: TEXTS.understood }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('E2: says whose calibration counted and reviews the values again', async () => {
    const page = await arrange((api) => {
      api.fate = 'anotherFirst';
    });
    await accept(page);
    const notice = await screen.findByRole('dialog', { name: TEXTS.otherCounted.title });
    expect(notice).toHaveTextContent(
      TEXTS.otherCounted.text('Nora Salcedo', timeOfDay(OTHER_ENTRY.saved_at)),
    );

    await page.user.click(within(notice).getByRole('button', { name: TEXTS.dialog.review }));

    expect(await screen.findByRole('dialog', { name: TEXTS.dialog.ready })).toBeVisible();
    expect(calls(page.api, '/annotation/get_calibration_preview')).toHaveLength(2);
  });

  it('E2: keeps her on the page with the counted calibration once she closes', async () => {
    const page = await arrange((api) => {
      api.fate = 'anotherFirst';
    });
    await accept(page);
    const notice = await screen.findByRole('dialog', { name: TEXTS.otherCounted.title });

    await page.user.click(within(notice).getByRole('button', { name: TEXTS.close }));

    expect(await within(card()).findByText(/Calibrada el 19 oct por Nora Salcedo/u)).toBeVisible();
  });

  it('E3: names who changed the rule and computes again before she accepts', async () => {
    const page = await arrange((api) => {
      api.fate = 'ruleChanged';
    });

    await accept(page);

    const notice = await screen.findByRole('dialog', { name: TEXTS.dialog.ruleChanged });
    expect(notice).toHaveTextContent(
      TEXTS.dialog.newVersion('Nora Salcedo', 8, timeOfDay(NEWER_RULE.changed_at)),
    );
    expect(notice).toHaveTextContent(`línea de auditoría: ${String(NEWER_AUDIT_LINE * 100)} %`);
    expect(calls(page.api, '/annotation/get_consensus_rule')).toHaveLength(2);
    expect(document.body).toHaveTextContent(
      RULE_TEXTS.signed('Nora Salcedo', timeText(NEWER_RULE.changed_at)),
    );
    await page.user.keyboard('{Escape}');
    expect(await within(card()).findByText(/el más seguro es/u)).toHaveTextContent(
      `línea de auditoría del ${String(NEWER_AUDIT_LINE * 100)} %`,
    );
    await page.user.click(screen.getByRole('button', { name: TEXTS.card.decide }));
    const again = await screen.findByRole('dialog', { name: TEXTS.dialog.ruleChanged });
    await page.user.click(within(again).getByRole('button', { name: TEXTS.dialog.accept }));
    expect(await screen.findByRole('heading', { name: TEXTS.saved.title })).toBeVisible();
    expect(calls(page.api, '/annotation/accept_calibration')).toHaveLength(2);
  });

  it.each<[OperationPath]>([
    ['/annotation/get_latest_rule_change'],
    ['/annotation/get_consensus_rule'],
  ])('E3: says why it cannot compute again when %s fails', async (path) => {
    const page = await arrange((api) => {
      api.fate = 'ruleChanged';
    });
    const dialog = await calibrate(page);
    if (path === '/annotation/get_consensus_rule') {
      page.api.unreadable = true;
    } else {
      page.api.unavailable.add(path);
    }

    await page.user.click(within(dialog).getByRole('button', { name: TEXTS.dialog.accept }));

    expect(await screen.findByRole('alert')).toHaveTextContent('PACHA no puede hacerlo ahora.');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('E6: says why when the calibration that arrived cannot be read', async () => {
    const page = await arrange((api) => {
      api.fate = 'arrived';
    });
    const dialog = await calibrate(page);
    page.api.unavailable.add('/annotation/get_counted_calibration');

    await page.user.click(within(dialog).getByRole('button', { name: TEXTS.dialog.accept }));

    expect(await screen.findByRole('alert')).toHaveTextContent('PACHA no puede hacerlo ahora.');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('E6: computes nothing when she closes the notice, and shows the new card', async () => {
    const page = await arrange((api) => {
      api.fate = 'arrived';
    });
    await accept(page);
    const notice = await screen.findByRole('dialog', { name: TEXTS.arrived.title });

    await page.user.click(within(notice).getByRole('button', { name: TEXTS.close }));

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(calls(page.api, '/annotation/get_calibration_preview')).toHaveLength(1);
    expect(await within(card()).findByText(/Calibrada el 19 oct por Nora Salcedo/u)).toBeVisible();
  });

  it('E5: counts from the first values of the review through every recomputation', async () => {
    const page = await arrange((api) => {
      api.fate = 'ruleChanged';
    });
    const dialog = await calibrate(page);
    // Each computation has its own identifier, which holds its instant.
    page.api.preview = { ...PREVIEW, calibration: previewId('2026-10-19T16:00:00.000Z', 2) };
    await page.user.click(within(dialog).getByRole('button', { name: TEXTS.dialog.accept }));
    const changed = await screen.findByRole('dialog', { name: TEXTS.dialog.ruleChanged });
    page.api.fate = 'answersChanged';

    await page.user.click(within(changed).getByRole('button', { name: TEXTS.dialog.accept }));

    const again = await screen.findByRole('dialog', { name: TEXTS.dialog.recalculated });
    expect(again).toHaveTextContent(
      `Desde el ${dayText(COMPUTED_AT)} a las ${timeOfDay(COMPUTED_AT)}`,
    );
    expect(calls(page.api, '/annotation/get_calibration_preview').at(-1)).toEqual({
      coordinator: greta().person,
      first_computed_at: COMPUTED_AT,
    });
  });

  it('E5: says only that answers arrived when the core gives no summary', async () => {
    const page = await arrange((api) => {
      api.fate = 'answersChanged';
      api.since = null;
    });

    await accept(page);

    const notice = await screen.findByRole('dialog', { name: TEXTS.dialog.recalculated });
    expect(notice).toHaveTextContent(TEXTS.dialog.sinceUnknown);
  });

  it('E5: says what arrived since the values were computed', async () => {
    const page = await arrange((api) => {
      api.fate = 'answersChanged';
    });

    await accept(page);

    const notice = await screen.findByRole('dialog', { name: TEXTS.dialog.recalculated });
    expect(notice).toHaveTextContent(
      `Desde el ${dayText(COMPUTED_AT)} a las ${timeOfDay(COMPUTED_AT)} llegaron 15 campos ` +
        'confirmados por expertos, 1 campo Final cambió y llegaron 40 respuestas más.',
    );
    expect(calls(page.api, '/annotation/get_calibration_preview')).toContainEqual({
      coordinator: greta().person,
      first_computed_at: COMPUTED_AT,
    });
  });

  it('E6: shows the calibration that reached her computer and saves nothing of hers', async () => {
    const page = await arrange((api) => {
      api.fate = 'arrived';
    });

    await accept(page);

    const notice = await screen.findByRole('dialog', { name: TEXTS.arrived.title });
    expect(notice).toHaveTextContent(
      TEXTS.arrived.text('Nora Salcedo', timeOfDay(OTHER_ENTRY.saved_at)),
    );
    expect(calls(page.api, '/annotation/accept_calibration')).toHaveLength(1);
    expect(screen.queryByRole('heading', { name: TEXTS.saved.title })).not.toBeInTheDocument();
    await page.user.click(within(notice).getByRole('button', { name: TEXTS.dialog.review }));
    expect(await screen.findByRole('dialog', { name: TEXTS.dialog.ready })).toBeVisible();
  });

  it('E7: says that a newer rule reached the cloud first', async () => {
    const page = await arrange((api) => {
      api.fate = 'ruleFirst';
    });

    await accept(page);

    const notice = await screen.findByRole('dialog', { name: TEXTS.ruleFirst.title });
    expect(notice).toHaveTextContent(
      TEXTS.ruleFirst.text('Nora Salcedo', timeOfDay(NEWER_RULE.changed_at), 8, true),
    );
    expect(screen.queryByRole('heading', { name: TEXTS.saved.title })).not.toBeInTheDocument();
    // The page moves onto the newer version, as its signature line shows.
    expect(document.body).toHaveTextContent(
      RULE_TEXTS.signed('Nora Salcedo', timeText(NEWER_RULE.changed_at)),
    );
  });

  it('names the time alone for values of today, and the day for older ones', () => {
    const computed = new Date(2026, 9, 1, 6, 5).toISOString();

    expect(sinceWhen(computed, new Date(2026, 9, 1, 23, 0))).toBe('las 06:05');
    expect(sinceWhen(computed, new Date(2026, 9, 2, 0, 0))).toBe('el 1 oct a las 06:05');
  });

  it('keeps the dialog open while the acceptance is under way', async () => {
    const page = await arrange();
    const release = hold(page.api, '/annotation/accept_calibration');
    await accept(page);

    await page.user.keyboard('{Escape}');

    expect(screen.getByRole('dialog')).toHaveTextContent(TEXTS.dialog.ready);
    // The dialog hides the page from assistive technology, so the search asks for hidden ones.
    expect(screen.getByRole('button', { name: TEXTS.calibrate, hidden: true })).toHaveAttribute(
      'aria-busy',
      'true',
    );
    // A second press while the first one is sent must not send her values twice.
    await page.user.click(screen.getByRole('button', { name: TEXTS.dialog.accept }));
    await release();
    expect(await screen.findByRole('heading', { name: TEXTS.saved.title })).toBeVisible();
    expect(calls(page.api, '/annotation/accept_calibration')).toHaveLength(1);
  });
});

// She types a new target on the rule page and asks for its effect.
async function seeTargetEffect(page: Page): Promise<void> {
  const target = await screen.findByRole('textbox', { name: 'Confianza objetivo' });
  await page.user.clear(target);
  await page.user.type(target, '0,975');
  await page.user.click(screen.getByRole('button', { name: RULE_TEXTS.seeEffect }));
  await screen.findByRole('region', { name: RULE_TEXTS.effect });
}

async function confirmChange(page: Page): Promise<void> {
  const [confirm] = screen.getAllByRole('button', { name: RULE_TEXTS.confirm });
  await page.user.click(confirm ?? document.body);
}

// Another coordinator signs a version, and the calibration computes under it.
function arrives(
  api: CalibrationCore,
  version: number,
  parameters: Partial<components['schemas']['RuleParameters']>,
): void {
  api.version = {
    ...api.version,
    version,
    parameters: { ...api.version.parameters, ...parameters },
  };
  api.preview = { ...PREVIEW, rule_version: version };
}

describe('the rule page when the calibration meets a newer version', WALK, () => {
  it('drops the effect that she saw over the older one', async () => {
    const page = await arrange();
    await seeTargetEffect(page);
    // The other coordinator signed the very change that she was looking at.
    arrives(page.api, 8, { ordinary_target: 0.975 });

    await calibrate(page);
    await page.user.keyboard('{Escape}');

    expect(screen.queryByRole('region', { name: RULE_TEXTS.effect })).not.toBeInTheDocument();
  });

  it('leaves behind the card of her own confirmed change', async () => {
    const page = await arrange();
    await seeTargetEffect(page);
    await confirmChange(page);
    await screen.findByRole('region', { name: RULE_TEXTS.confirmedTitle });
    arrives(page.api, 9, { ordinary_target: 0.96 });

    await calibrate(page);
    await page.user.keyboard('{Escape}');

    expect(
      screen.queryByRole('region', { name: RULE_TEXTS.confirmedTitle }),
    ).not.toBeInTheDocument();
  });

  it('moves on from a change of hers that did not count', async () => {
    const page = await arrange((api) => {
      api.store = 'superseded';
    });
    await seeTargetEffect(page);
    await confirmChange(page);
    await screen.findByText(RULE_TEXTS.supersededTitle, { exact: false });
    arrives(page.api, 9, { audit_line: 0.9 });

    const dialog = await calibrate(page);

    expect(dialog).toHaveTextContent('línea de auditoría: 90 %');
    expect(
      screen.queryByText(RULE_TEXTS.supersededTitle, { exact: false }),
    ).not.toBeInTheDocument();
  });

  it('keeps a target that she typed and had not signed (UC-47 E3)', async () => {
    const page = await arrange();
    const target = await screen.findByRole('textbox', { name: 'Confianza objetivo' });
    await page.user.clear(target);
    await page.user.type(target, '0,975');
    arrives(page.api, 8, {});

    await calibrate(page);
    await page.user.keyboard('{Escape}');

    // The button names the version that the page is on now, and it differs from her values.
    expect(screen.getByRole('button', { name: RULE_TEXTS.backTo(8) })).toBeEnabled();
    expect(screen.getByRole('textbox', { name: 'Confianza objetivo' })).toHaveValue('0,975');
  });

  it('keeps a target that she types while PACHA reads the newer version', async () => {
    const page = await arrange();
    const target = await screen.findByRole('textbox', { name: 'Confianza objetivo' });
    arrives(page.api, 8, {});
    const release = hold(page.api, '/annotation/list_rule_parameters');
    await page.user.click(screen.getByRole('button', { name: TEXTS.calibrate }));
    await page.user.clear(target);
    await page.user.type(target, '0,975');

    await release();
    await screen.findByRole('dialog');
    await page.user.keyboard('{Escape}');

    expect(screen.getByRole('textbox', { name: 'Confianza objetivo' })).toHaveValue('0,975');
  });

  it('keeps the notice of a change that did not count for values of its version', async () => {
    const page = await arrange((api) => {
      api.store = 'superseded';
    });
    await seeTargetEffect(page);
    await confirmChange(page);
    await screen.findByText(RULE_TEXTS.supersededTitle, { exact: false });
    page.api.preview = { ...PREVIEW, rule_version: page.api.others.version };

    await calibrate(page);
    await page.user.keyboard('{Escape}');

    expect(screen.getByText(RULE_TEXTS.supersededTitle, { exact: false })).toBeVisible();
  });

  it('leaves a change that she signed to settle by itself', async () => {
    const page = await arrange((api) => {
      api.store = 'waits';
    }, 200);
    await seeTargetEffect(page);
    await confirmChange(page);
    await screen.findByText(RULE_TEXTS.waitingTitle, { exact: false });
    page.api.version = page.api.others;
    page.api.preview = { ...PREVIEW, rule_version: page.api.others.version };

    await calibrate(page);
    await page.user.keyboard('{Escape}');

    expect(await screen.findByText(RULE_TEXTS.supersededTitle, { exact: false })).toBeVisible();
  });
});

describe('a calibration that changes nothing', WALK, () => {
  it('says that no field would change and that the audit found none', async () => {
    const page = await arrange((api) => {
      const same = <Row extends { reliability: number }>(row: Row): Row => ({
        ...row,
        in_use: row.reliability,
      });
      api.preview = {
        ...PREVIEW,
        group_reliabilities: PREVIEW.group_reliabilities.map(same),
        field_reliabilities: PREVIEW.field_reliabilities.map(same),
        flagged_annotators: [],
        model_precisions: [],
        become_final: [],
        stop_being_final: [],
        audit: [],
      };
    });

    const dialog = await calibrate(page);

    expect(dialog).toHaveTextContent(TEXTS.dialog.noValueChanges);
    expect(dialog).toHaveTextContent(TEXTS.audit.none);
    await page.user.keyboard('{Escape}');
    // A bar is red for a value that falls, and none of these moves.
    expect(card().querySelector('[data-falls]')).toBeNull();
    expect(card()).toHaveTextContent(TEXTS.card.noChanges);
    expect(card()).not.toHaveTextContent(TEXTS.card.audit);
    expect(card()).not.toHaveTextContent(TEXTS.card.precision);
    expect(card()).not.toHaveTextContent(TEXTS.card.flagged);
    expect(card()).not.toHaveTextContent(TEXTS.card.becomes);
    expect(card()).not.toHaveTextContent(TEXTS.card.stops);
  });

  it('lists the model in the dialog when only its precision is new', async () => {
    const page = await arrange((api) => {
      api.preview = { ...PREVIEW, group_reliabilities: [], field_reliabilities: [] };
    });

    const dialog = await calibrate(page);

    expect(dialog).toHaveTextContent('Modelo 0121');
    expect(dialog).not.toHaveTextContent(TEXTS.dialog.noValueChanges);
    await page.user.keyboard('{Escape}');
    expect(card()).toHaveTextContent(TEXTS.card.nothingByGroup);
    expect(card()).toHaveTextContent(TEXTS.card.nothingByField);
  });

  it('says so once it is saved, as the first calibration', async () => {
    const page = await arrange((api) => {
      api.result = {
        ...RESULT,
        replaces: null,
        became_final: [],
        stopped_being_final: [],
        disagreements: [],
      };
    });

    await accept(page);

    expect(await screen.findByText(/Es la primera calibración/)).toBeVisible();
    expect(screen.getByText(TEXTS.saved.noChanges)).toBeVisible();
    expect(screen.getByText(TEXTS.saved.noDisagreements)).toBeVisible();
  });
});

describe('the reads that the page words', WALK, () => {
  it('says why the counted calibration cannot be read', async () => {
    await arrange((api) => {
      api.unavailable.add('/annotation/get_counted_calibration');
    });

    await screen.findByRole('button', { name: TEXTS.calibrate });

    await waitFor(() => {
      expect(card()).toHaveTextContent('PACHA no puede hacerlo ahora.');
    });
  });

  it('waits while the latest change of the rule cannot be read', async () => {
    const page = await arrange((api) => {
      api.unavailable.add('/annotation/get_latest_rule_change');
    });

    await accept(page);

    expect(await screen.findByText(TEXTS.unread.text, { exact: false })).toBeVisible();
    expect(card()).toHaveTextContent(TEXTS.card.reviewed);
  });

  it('words a field where the two models prefer different values', async () => {
    const page = await arrange((api) => {
      api.preview = {
        ...PREVIEW,
        audit: PREVIEW.audit.map((each) => ({
          ...each,
          sentence: 'ModelsFindSeveralOtherValues',
        })),
      };
    });

    await calibrate(page);
    await page.user.keyboard('{Escape}');

    await waitFor(() => {
      expect(card()).toHaveTextContent('Los dos modelos ven más probables valores distintos');
    });
  });
});

describe('a newer rule that beats the first calibration', WALK, () => {
  it('judges again with the starting value of each role (UC-47 E7)', async () => {
    const page = await arrange((api) => {
      api.counted = null;
      api.preview = { ...PREVIEW, replaces: null };
      api.fate = 'ruleFirst';
    });

    await accept(page);

    expect(await screen.findByText(/y el valor de partida de cada rol/)).toBeVisible();
  });
});

describe('a dialog that takes the place of another', WALK, () => {
  it('keeps the focus inside the new dialog', async () => {
    const page = await arrange((api) => {
      api.fate = 'arrived';
    });

    await accept(page);
    const dialog = await screen.findByRole('dialog', { name: TEXTS.arrived.title });
    await act(() => new Promise((resolve) => setTimeout(resolve, 20)));

    expect(dialog).toContainElement(document.activeElement as HTMLElement);
  });
});

describe('what no read names', WALK, () => {
  it('is written by the tail of its identifier', async () => {
    const page = await arrange((api) => {
      api.answer('/synchronisation/get_people_listing', refused(503));
      api.version = {
        ...api.version,
        parameters: { ...api.version.parameters, accepted_ranks: [] },
      };
      api.preview = {
        ...PREVIEW,
        audit: PREVIEW.audit.map((each) => ({
          ...each,
          preferred_value: '00000000-0000-4000-8000-000000000999',
        })),
      };
    });

    await calibrate(page);
    await page.user.keyboard('{Escape}');

    await waitFor(() => {
      expect(card()).toHaveTextContent('otro valor (0999)');
    });
    expect(card()).toHaveTextContent('Persona 0101Grupo 0111');
  });
});
