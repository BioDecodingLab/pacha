/**
 * Component tests of the consensus rule page against a fake core, one per flow of UC-37 and one
 * per rule that the page adds on top of the core. The fake core answers in the real core's
 * shape: people by their display names and the effect's batches by their codes.
 */

import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent, { type UserEvent } from '@testing-library/user-event';
import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest';

import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import {
  CallOutcome,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import type { SignedInPerson } from '../../api/sign-in.tsx';
import { ConsensusRule, timeText } from './ConsensusRule.tsx';
import { changeText } from './EffectSection.tsx';
import {
  EFFECT,
  greta,
  IDS,
  INFOS,
  OTHERS_VERSION,
  PARAMETERS,
  PROPOSAL,
  refused,
  RuleCore,
  signedOver,
  VERSION,
} from './fixtures.ts';
import { violationText } from './ParameterCard.tsx';
import type { Change, RuleParameters } from './rule-view.ts';
import { GROUP_TITLES, PARAMETERS as PARAMETER_TEXTS, TEXTS } from './texts.ts';

const PACA = 'Paca de montaña (Cuniculus taczanowskii)';
const BEAR = 'Oso andino (Tremarctos ornatus)';
const DEER = 'Venado de cola blanca (Odocoileus virginianus)';

const PARAMETERS_LABEL = PARAMETER_TEXTS.individual_needs_expert.label;

// Radix's select asks the browser for pointer capture and scrolls its options into view; jsdom
// lacks them, so the stand-ins exist only while these tests run.
const POINTER = ['hasPointerCapture', 'releasePointerCapture', 'scrollIntoView'] as const;
beforeAll(() => {
  for (const name of POINTER) {
    Object.defineProperty(Element.prototype, name, { value: () => false, configurable: true });
  }
  Object.defineProperty(globalThis, 'ResizeObserver', {
    value: class {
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
    configurable: true,
  });
});
afterAll(() => {
  for (const name of POINTER) {
    Reflect.deleteProperty(Element.prototype, name);
  }
  Reflect.deleteProperty(globalThis, 'ResizeObserver');
});

let view: ReturnType<typeof render> | undefined;
afterEach(() => {
  view?.unmount();
  view = undefined;
});

async function open(
  core: RuleCore = new RuleCore(),
  person: SignedInPerson = greta(),
  retryMs?: number,
): Promise<{ core: RuleCore; user: UserEvent }> {
  view = render(
    <LocalApiProvider api={core}>
      <ConsensusRule person={person} {...(retryMs === undefined ? {} : { retryMs })} />
    </LocalApiProvider>,
  );
  await screen.findByRole('region', { name: TEXTS.parameters });
  return { core, user: userEvent.setup() };
}

const input = (name: string): HTMLInputElement => screen.getByRole('textbox', { name });

async function type(user: UserEvent, name: string, text: string): Promise<void> {
  await user.clear(input(name));
  await user.type(input(name), text);
}

const button = (name: string): HTMLElement =>
  screen.getAllByRole('button', { name })[0] ?? document.body;

async function seeEffect(user: UserEvent): Promise<void> {
  await user.click(button(TEXTS.seeEffect));
  await screen.findByRole('region', { name: TEXTS.effect });
}

/** Lowers the minimum of agreeing people to 2 and raises the target to 0.975. */
async function changeTwo(user: UserEvent): Promise<void> {
  await type(user, 'Confianza objetivo', '0,975');
  await type(user, 'Personas de acuerdo, como mínimo', '2');
}

const sent = (core: RuleCore, path: string): unknown[] =>
  core.calls.filter((each) => each.path === path).map((each) => each.input);

/** A rule whose version 7 holds these parameters in place of the usual ones. */
function holding(parameters: Partial<RuleParameters>): RuleCore {
  const core = new RuleCore();
  core.version = { ...VERSION, parameters: { ...PARAMETERS, ...parameters } };
  return core;
}

const OPEN_RANGE = {
  number_field_limits: [
    { field: IDS.nestField, range_low: 0, range_high: null as never, tolerance: 2 },
  ],
};

async function choose(user: UserEvent, select: string, option: string): Promise<void> {
  await user.click(await screen.findByRole('combobox', { name: select }));
  await user.click(screen.getByRole('option', { name: option }));
}

const currentStep = (): string =>
  screen.getByRole('list', { name: TEXTS.stepsLabel }).querySelector('[aria-current]')
    ?.textContent ?? '';

// Most tests of this file walk the page: they type values, open the effect or sign. Each key
// renders the whole page again, about 50 ms alone, and the node's parallel checks cut a walk that
// takes 1.0 s alone. Rule 10 of docs/testing.md gives a longer limit to a walk of 0.8 s or more
// alone, because the checks can slow it past vitest's default of 5 s. Each test of this file may
// therefore run for up to 20 s, so the file's next walk has the limit too. The waits keep
// testing-library's 1 s, and a walk that hangs still fails (D-1119).
const WALK = { timeout: 20_000 };

describe('the rule in force and its parameters (UC-37 main.1)', WALK, () => {
  it('shows the version, its signer and every value as recommended', async () => {
    await open();

    const force = screen.getByRole('region', { name: TEXTS.inForce });
    expect(force).toHaveTextContent('Versión 7');
    expect(force).toHaveTextContent('firmada por Greta Rivas');
    expect(input('Confianza objetivo').value).toBe('0,95');
    expect(input('Parte de las vacías que se auditan').value).toBe('10');
    expect(screen.getByText(TEXTS.allRecommended)).toBeVisible();
    expect(screen.getByRole('button', { name: TEXTS.seeEffect })).toBeDisabled();
    expect(screen.getByRole('region', { name: TEXTS.voteTitle })).toHaveTextContent(
      TEXTS.voteIndividual,
    );
  });

  it('asks the core about no range before she changes a value', async () => {
    const { core } = await open();

    expect(sent(core, '/annotation/list_range_violations')).toEqual([]);
  });

  it('marks a changed value, with the version’s value, and returns it to the recommended', async () => {
    const { user } = await open();

    await type(user, 'Parte de las vacías que se auditan', '12,5');

    expect(screen.getByText('antes 10')).toBeVisible();
    expect(screen.getByText(TEXTS.apart(1))).toBeVisible();
    await user.click(screen.getByRole('button', { name: TEXTS.restoreAll }));
    expect(input('Parte de las vacías que se auditan').value).toBe('10');
    expect(screen.getByText(TEXTS.allRecommended)).toBeVisible();
  });

  it.each([
    ['over a changed value', ['60', '60x']],
    ['over the recommended value', ['abc']],
  ])('takes back a text that is no number %s', async (_case, texts) => {
    const { user } = await open();
    for (const text of texts) {
      await type(user, 'Línea de la auditoría', text);
    }

    await user.click(screen.getByRole('button', { name: TEXTS.restoreAll }));

    expect(input('Línea de la auditoría').value).toBe('70');
    expect(screen.queryByText(TEXTS.notANumber)).toBeNull();
    await changeTwo(user);
    await seeEffect(user);
  });

  it('shows the role of no coordinator nothing of the rule (D-701)', () => {
    const core = new RuleCore();

    view = render(
      <LocalApiProvider api={core}>
        <ConsensusRule person={greta(['expert'])} />
      </LocalApiProvider>,
    );

    expect(screen.getByText(TEXTS.noRole)).toBeVisible();
    expect(core.calls).toEqual([]);
  });

  it.each([
    '/annotation/list_rule_parameters',
    '/annotation/list_threat_category_proposals',
  ] as const)('shows no rule while %s cannot be read', async (path) => {
    const core = new RuleCore().answer(path, refused(503));
    view = render(
      <LocalApiProvider api={core}>
        <ConsensusRule person={greta()} />
      </LocalApiProvider>,
    );

    expect(await screen.findByRole('alert')).toHaveTextContent(TEXTS.failures.unavailable);
    expect(screen.queryByRole('region', { name: TEXTS.parameters })).toBeNull();
  });

  it.each([
    ['its parameters', '/annotation/list_rule_parameters'],
    ['the version in force', '/annotation/get_consensus_rule'],
  ] as const)('says why %s cannot be read and reads the rule again', async (_case, path) => {
    const core = new RuleCore();
    core.unreadable = path === '/annotation/get_consensus_rule';
    if (!core.unreadable) {
      core.answer(path, { outcome: CallOutcome.CoreUnavailable });
    }
    view = render(
      <LocalApiProvider api={core}>
        <ConsensusRule person={greta()} />
      </LocalApiProvider>,
    );
    expect(await screen.findByRole('alert')).toHaveTextContent(
      core.unreadable ? TEXTS.failures.unavailable : TEXTS.failures.noCore,
    );

    core.unreadable = false;
    core.answer('/annotation/list_rule_parameters', { outcome: CallOutcome.Done, answer: [] });
    await userEvent.click(screen.getByRole('button', { name: TEXTS.retry }));

    expect(await screen.findByRole('region', { name: TEXTS.parameters })).toBeVisible();
    expect(sent(core, '/annotation/list_observation_fields')).toHaveLength(2);
  });
});

describe('the effect before she signs (UC-37 main.2)', WALK, () => {
  it('shows what each case asks and the fields, batches and assignments that change', async () => {
    const { user } = await open();
    await changeTwo(user);

    await seeEffect(user);

    const needs = screen.getByRole('region', { name: TEXTS.requirements });
    expect(needs).toHaveTextContent(
      'Hace falta: 3 anotadoras (98,46 %), o 1 experta y 1 anotadora (99,23 %).',
    );
    expect(needs).toHaveTextContent('Una respuesta en contra pide 1 persona más de acuerdo.');
    expect(needs).toHaveTextContent('Una respuesta en contra no pide a nadie más.');
    expect(needs).toHaveTextContent('pide 1 anotadora más de acuerdo.');
    expect(needs).toHaveTextContent(
      'Hace falta: 4 anotadoras (98,46 %), con el detector sin hallar nada y nadie que avise de un animal.',
    );
    expect(needs).toHaveTextContent(TEXTS.againstBlank);
    const effect = screen.getByRole('region', { name: TEXTS.effect });
    expect(effect).toHaveTextContent('Confianza objetivo 0,95 → 0,975');
    const leaving = await within(effect).findByRole('table', { name: TEXTS.leaving(1) });
    await within(leaving).findByText('RIV06_R1-0035');
    expect(leaving).toHaveTextContent('«1»: 2 respuestas · «2»: 1 respuesta');
    expect(leaving).toHaveTextContent('96,9 % seguro · la regla pide 97,5 %');
    const [, now, then] = within(leaving).getAllByRole('cell');
    expect(now).toHaveTextContent(TEXTS.isFinal);
    expect(then).toHaveTextContent(TEXTS.needsPeople);
    expect(effect).toHaveTextContent('RIV06-1014-2c7d: necesitaría 1 persona más.');
    expect(effect).toHaveTextContent('RIV12-1020-9b3e: tendría 1 persona más de las que necesita.');
    expect(effect).toHaveTextContent('Iker Salas, en RIV12-1020-9b3e.');
  });

  it('counts only the counted answers and words those without a value in Spanish', async () => {
    const line = (value: string, counted: boolean) => ({
      author: IDS.iker,
      value,
      arrived_at: '2026-10-01T12:00:00Z',
      counted,
      not_counted_reason: null,
      not_blind: false,
    });
    const core = new RuleCore({
      countAnswers: [line('not visible', true), line('unknown', true), line('7', false)],
    });
    const { user } = await open(core);
    await changeTwo(user);

    await seeEffect(user);

    const leaving = screen.getByRole('table', { name: TEXTS.leaving(1) });
    await within(leaving).findAllByText('RIV06_R1-0035');
    expect(leaving).toHaveTextContent('«No se ve»: 1 respuesta · «No sé»: 1 respuesta');
    expect(leaving).not.toHaveTextContent('«7»');
  });

  it('says that a field whose answers do not count has none', async () => {
    const answer = {
      author: IDS.iker,
      value: '7',
      arrived_at: '2026-10-01T12:00:00Z',
      counted: false,
      not_counted_reason: null,
      not_blind: false,
    };
    const { user } = await open(new RuleCore({ countAnswers: [answer] }));
    await changeTwo(user);

    await seeEffect(user);

    const leaving = screen.getByRole('table', { name: TEXTS.leaving(1) });
    await within(leaving).findAllByText('RIV06_R1-0035');
    expect(leaving).toHaveTextContent(TEXTS.noAnswers);
  });

  it('says after how many answers a sensitive species with an expert goes to them', async () => {
    const core = new RuleCore().answer('/annotation/get_rule_preview', {
      outcome: CallOutcome.Done,
      answer: {
        effect: EFFECT,
        requirements: [
          {
            case: 'SensitiveSpeciesSpeciesWithExpert',
            combinations: [{ experts: 1, annotators: 1, confidence: 0.9921 }],
            disagreement: 1,
          },
        ],
      },
    });
    const { user } = await open(core);
    await changeTwo(user);

    await seeEffect(user);

    expect(screen.getByRole('region', { name: TEXTS.requirements })).toHaveTextContent(
      TEXTS.against(1, PARAMETERS.answers_before_experts),
    );
  });

  it('says that PACHA does not calculate yet what her change could touch', async () => {
    const { user } = await open();
    await type(user, 'Valor más alto de «Altura del nido»', '10');

    await seeEffect(user);

    const narrowed = screen.getByRole('region', { name: TEXTS.narrowed });
    expect(narrowed).toHaveTextContent('PACHA calculará esta parte en la versión 0.5.0.');
    expect(screen.getByRole('region', { name: TEXTS.stations })).toHaveTextContent(
      TEXTS.noStations,
    );
    expect(screen.queryByText(TEXTS.protectedStays)).toBeNull();
  });

  it('reads only the sequences of the rows on screen, five at a time', async () => {
    const many = Array.from({ length: 12 }, (_, index) => ({
      field: IDS.countField,
      asked: 0.975,
      sureness: 0.969,
      sequence: `${IDS.countSequence.slice(0, -2)}${String(70 + index)}`,
    }));
    const core = new RuleCore().answer('/annotation/get_rule_preview', {
      outcome: CallOutcome.Done,
      answer: { effect: { ...EFFECT, becoming_final: [], leaving_final: many }, requirements: [] },
    });
    const { user } = await open(core);
    await changeTwo(user);

    await seeEffect(user);
    await waitFor(() => {
      expect(sent(core, '/annotation/get_sequence_view')).toHaveLength(5);
    });
    const becoming = screen.getByRole('region', { name: TEXTS.becoming(0) });
    expect(becoming).toHaveTextContent(TEXTS.none);
    expect(within(becoming).queryByRole('table')).toBeNull();
    await user.click(screen.getByRole('button', { name: `${TEXTS.more}: ${TEXTS.leaving(12)}` }));
    await waitFor(() => {
      expect(sent(core, '/annotation/get_sequence_view')).toHaveLength(10);
    });

    await user.click(screen.getByRole('button', { name: `${TEXTS.more}: ${TEXTS.leaving(12)}` }));

    await waitFor(() => {
      expect(sent(core, '/annotation/get_sequence_view')).toHaveLength(12);
    });
    expect(screen.queryByRole('button', { name: new RegExp(`^${TEXTS.more}`) })).toBeNull();
  });

  it.each([
    [['coordinator', 'expert'] as const, '/annotation/open_field_answers', TEXTS.showExpert],
    [['coordinator'] as const, '/annotation/open_sequence_answers', TEXTS.showOwn],
  ])('shows one field’s hidden answers after a warning, for %s', async (roles, path, warning) => {
    const { core, user } = await open(new RuleCore(), greta(roles));
    await changeTwo(user);
    await seeEffect(user);
    const show = await screen.findByRole('button', {
      name: TEXTS.show('RIV06_R1-0091, Especie'),
    });
    expect(screen.queryByText('«Venado de cola blanca»: 2 respuestas')).toBeNull();

    await user.click(show);
    const dialog = screen.getByRole('dialog', { name: TEXTS.showTitle });
    expect(dialog).toHaveTextContent(warning);
    expect(sent(core, path)).toEqual([]);
    await user.click(within(dialog).getByRole('button', { name: TEXTS.showShort }));

    expect(await screen.findByText('«Venado de cola blanca»: 2 respuestas')).toBeVisible();
    expect(sent(core, path)).toEqual([
      path === '/annotation/open_field_answers'
        ? { coordinator: IDS.greta, fields_of_a_sequence: [IDS.deerRow] }
        : { coordinator: IDS.greta, sequence: IDS.deerSequence },
    ]);
  });

  it('warns that the active people cannot meet the rule, without blocking (E4)', async () => {
    const core = new RuleCore().answer('/annotation/get_rule_feasibility_warning', {
      outcome: CallOutcome.Done,
      answer: {
        kind: 'SensitiveSpeciesCannotFinish',
        fields_waiting_for_expert: 3,
        fields_waiting_on_coordinators_list: 12,
      },
    });
    const { user } = await open(core);
    await type(user, 'Anotadoras de acuerdo junto a una experta', '5');

    await seeEffect(user);

    expect(screen.getByRole('alert')).toHaveTextContent(
      '12 campos esperarían en la lista «necesita otro experto o un especialista».',
    );
    expect(screen.getByRole('alert')).toHaveTextContent(TEXTS.forExpert(3));
    expect(screen.getByRole('alert')).toHaveTextContent(
      'pide 2 expertas, o 1 experta y 5 anotadoras.',
    );
    expect(screen.getByRole('alert')).not.toHaveTextContent(TEXTS.keepOrChange);
    expect(button(TEXTS.confirm)).toBeEnabled();
  });

  it.each([
    ['AnnotatorsCannotFinishFields', [], 'Personas de acuerdo, como mínimo'],
    ['SensitiveSpeciesCannotFinish', [], 'Expertas de acuerdo'],
    ['SensitiveSpeciesCannotFinish', ['beside'], 'Anotadoras de acuerdo junto a una experta'],
    ['SensitiveSpeciesCannotFinish', ['beside', 'experts'], 'Expertas de acuerdo'],
  ] as const)('goes to the value behind %s after %j (E4)', async (kind, edits, label) => {
    const core = new RuleCore().answer('/annotation/get_rule_feasibility_warning', {
      outcome: CallOutcome.Done,
      answer: { kind, fields_waiting_for_expert: 3, fields_waiting_on_coordinators_list: 0 },
    });
    const { user } = await open(core);
    await changeTwo(user);
    for (const edit of edits) {
      await type(
        user,
        edit === 'beside' ? 'Anotadoras de acuerdo junto a una experta' : 'Expertas de acuerdo',
        '3',
      );
    }
    await seeEffect(user);

    await user.click(button(TEXTS.changeValue));

    expect(input(label)).toHaveFocus();
  });

  it('names the switch of the individual field among her changes', async () => {
    const { user } = await open();

    await user.click(screen.getByRole('switch', { name: PARAMETERS_LABEL }));
    await seeEffect(user);

    expect(screen.getByRole('region', { name: TEXTS.effect })).toHaveTextContent(
      `Cambias 1 valor: ${PARAMETERS_LABEL} sí → no.`,
    );
  });

  it('says that the stations are not calculated when only a species’ categories change', async () => {
    const { user } = await open();
    const deer = 'Venado de cola blanca (Odocoileus virginianus)';
    await user.click(await screen.findByRole('combobox', { name: TEXTS.editCategories }));
    await user.click(screen.getByRole('option', { name: deer }));
    await user.click(screen.getByRole('combobox', { name: `Lista de la UICN: ${deer}` }));
    await user.click(screen.getByRole('option', { name: 'Preocupación menor' }));

    await seeEffect(user);

    expect(screen.getByRole('region', { name: TEXTS.stations })).toHaveTextContent(
      'PACHA todavía no calcula esta parte.',
    );
  });

  it('says why an effect row cannot be read', async () => {
    const core = new RuleCore();
    core.viewsUnreadable = true;
    const { user } = await open(core);
    await changeTwo(user);

    await seeEffect(user);

    expect((await screen.findAllByText(TEXTS.unreadRow))[0]).toBeVisible();
  });

  it('says why her answers could not be shown', async () => {
    const core = new RuleCore().answer('/annotation/open_sequence_answers', refused(503));
    const { user } = await open(core);
    await changeTwo(user);
    await seeEffect(user);
    await user.click(
      await screen.findByRole('button', { name: TEXTS.show('RIV06_R1-0091, Especie') }),
    );

    await user.click(
      within(screen.getByRole('dialog', { name: TEXTS.showTitle })).getByRole('button', {
        name: TEXTS.showShort,
      }),
    );

    expect(await screen.findByRole('alert')).toHaveTextContent(TEXTS.failures.unavailable);
    core.answer('/annotation/open_sequence_answers', {
      outcome: CallOutcome.Done,
      answer: undefined,
    });
    await user.click(screen.getByRole('button', { name: TEXTS.show('RIV06_R1-0091, Especie') }));

    await user.click(
      within(screen.getByRole('dialog', { name: TEXTS.showTitle })).getByRole('button', {
        name: TEXTS.showShort,
      }),
    );

    await waitFor(() => {
      expect(screen.queryByRole('alert')).toBeNull();
    });
  });

  it('drops the effect once she edits a value', async () => {
    const { user } = await open();
    await changeTwo(user);
    await seeEffect(user);

    await type(user, 'Personas de acuerdo, como mínimo', '4');

    expect(screen.queryByRole('region', { name: TEXTS.effect })).toBeNull();
  });
});

describe('a value outside its range (E1)', WALK, () => {
  it('names each parameter and its range, keeps the other values and shows no effect', async () => {
    const core = new RuleCore().answer('/annotation/list_range_violations', {
      outcome: CallOutcome.Done,
      answer: [
        { parameter: 'ordinary_target', range: '0.51 to 0.995', dependent_on: null },
        {
          parameter: 'detector_blank_weight',
          range: '0 to 1.374',
          dependent_on: 'ordinary_target',
        },
        {
          parameter: `number_field_limits[${IDS.nestField}].range_low`,
          range: 'any value below 10',
          dependent_on: null,
        },
      ],
    });
    const { user } = await open(core);
    await type(user, 'Confianza objetivo', '1,2');
    await type(user, 'Personas de acuerdo, como mínimo', '2');

    await user.click(button(TEXTS.seeEffect));

    expect(screen.getByText('Confianza objetivo: debe estar entre 0,51 y 0,995.')).toBeVisible();
    expect(
      screen.getByText(
        'Tope del voto del detector: debe estar entre 0 y 1,374. Depende de «Confianza objetivo».',
      ),
    ).toBeVisible();
    expect(
      screen.getByText('Valor más bajo de «Altura del nido»: debe ser menor que 10.'),
    ).toBeVisible();
    expect(input('Personas de acuerdo, como mínimo').value).toBe('2');
    await waitFor(() => {
      expect(input('Confianza objetivo')).toHaveFocus();
    });
    expect(sent(core, '/annotation/get_rule_preview')).toEqual([]);
    core.answer('/annotation/list_range_violations', { outcome: CallOutcome.Done, answer: [] });
    await type(user, 'Confianza objetivo', '0,975');
    await seeEffect(user);
  });

  it('keeps a text that is no number out of the preview and says so', async () => {
    const { core, user } = await open();
    await changeTwo(user);

    await type(user, 'Línea de la auditoría', 'abc');
    await user.click(button(TEXTS.seeEffect));

    expect(screen.getByText(TEXTS.notANumber)).toBeVisible();
    expect(sent(core, '/annotation/get_rule_preview')).toEqual([]);
  });

  it('leaves an untouched number field with no highest value out of what it sends', async () => {
    const core = new RuleCore();
    core.version = {
      ...VERSION,
      parameters: {
        ...PARAMETERS,
        number_field_limits: [
          { field: IDS.nestField, range_low: 0, range_high: null as never, tolerance: 2 },
        ],
      },
    };
    const { user } = await open(core);
    await changeTwo(user);

    await seeEffect(user);

    expect(sent(core, '/annotation/get_rule_preview')).toEqual([
      {
        coordinator: IDS.greta,
        parameters: expect.objectContaining({ number_field_limits: [] }) as unknown,
      },
    ]);
    const checked = sent(core, '/annotation/list_range_violations') as {
      parameters: RuleParameters;
    }[];
    expect(checked.map((each) => each.parameters.number_field_limits)).toEqual(
      checked.map(() => []),
    );
    expect(checked.length).toBeGreaterThan(1);

    await user.click(button(TEXTS.confirm));

    await screen.findByRole('region', { name: TEXTS.confirmedTitle });
    expect(sent(core, '/annotation/update_consensus_rule')).toEqual([
      expect.objectContaining({
        parameters: expect.objectContaining({ number_field_limits: [] }) as unknown,
      }),
    ]);
  });
});

describe('the sensitive species and their categories (E5, V2, V3)', WALK, () => {
  it('keeps a species that a list gives as Vulnerable or worse, and says why', async () => {
    const { user } = await open();
    const bear = 'Oso andino (Tremarctos ornatus)';

    await user.click(await screen.findByRole('button', { name: TEXTS.locked(bear) }));

    expect(screen.getByRole('alert')).toHaveTextContent(TEXTS.stays);
    expect(screen.getByRole('button', { name: TEXTS.locked(bear) })).toBeVisible();
    expect(screen.getByRole('button', { name: TEXTS.seeEffect })).toBeDisabled();
  });

  it('removes a species added by hand and says what protection ends', async () => {
    const { core, user } = await open();
    const deer = 'Venado de cola blanca (Odocoileus virginianus)';

    const remove = await screen.findByRole('button', { name: TEXTS.remove(deer) });
    expect(screen.queryByText(TEXTS.lowered(deer))).toBeNull();
    expect(screen.queryByText(TEXTS.noSensitive)).toBeNull();

    await user.click(remove);
    await seeEffect(user);

    const stations = screen.getByRole('region', { name: TEXTS.stations });
    expect(stations).toHaveTextContent(TEXTS.notCalculated);
    expect(stations).toHaveTextContent(TEXTS.removedSpecies(deer));
    expect(screen.getByRole('region', { name: TEXTS.narrowed })).toHaveTextContent(
      TEXTS.noNarrowed,
    );
    expect(sent(core, '/annotation/get_rule_preview')).toEqual([
      {
        coordinator: IDS.greta,
        parameters: expect.objectContaining({
          sensitive_species: [IDS.tapir, IDS.bear],
        }) as unknown,
      },
    ]);
  });

  it('accepts a proposal into the preview and can undo it (V2)', async () => {
    const { core, user } = await open();
    const paca = 'Paca de montaña (Cuniculus taczanowskii)';

    await user.click(await screen.findByRole('button', { name: TEXTS.accept(paca) }));
    await seeEffect(user);

    expect(sent(core, '/annotation/get_rule_preview')).toEqual([
      {
        coordinator: IDS.greta,
        parameters: expect.objectContaining({
          accepted_proposals: [IDS.proposal],
          sensitive_species: [IDS.tapir, IDS.bear, IDS.deer, IDS.paca],
          threat_categories: expect.arrayContaining([
            { species: IDS.paca, iucn: null, national: 'Vulnerable', sensitive: false },
          ]) as unknown,
        }) as unknown,
      },
    ]);
    expect(screen.getByRole('region', { name: TEXTS.effect })).toHaveTextContent(
      TEXTS.changeProposals(1),
    );
    await user.click(screen.getByRole('button', { name: TEXTS.undo }));
    expect(screen.getByRole('button', { name: TEXTS.seeEffect })).toBeDisabled();
  });

  it('keeps the other accepted category of a species when she undoes one proposal (V2)', async () => {
    const second = { ...PROPOSAL, proposal: IDS.otherProposal, threat_list: 'IUCN' as const };
    const core = new RuleCore().answer('/annotation/list_threat_category_proposals', {
      outcome: CallOutcome.Done,
      answer: [PROPOSAL, { ...second, category: 'Endangered' }],
    });
    const { user } = await open(core);
    const paca = 'Paca de montaña (Cuniculus taczanowskii)';
    await screen.findAllByRole('button', { name: TEXTS.accept(paca) });
    await user.click(button(TEXTS.accept(paca)));
    await user.click(button(TEXTS.accept(paca)));

    await user.click(button(TEXTS.undo));
    await seeEffect(user);

    expect(sent(core, '/annotation/get_rule_preview')).toEqual([
      {
        coordinator: IDS.greta,
        parameters: expect.objectContaining({
          accepted_proposals: [IDS.otherProposal],
          sensitive_species: [IDS.tapir, IDS.bear, IDS.deer, IDS.paca],
          threat_categories: expect.arrayContaining([
            { species: IDS.paca, iucn: 'Endangered', national: null, sensitive: false },
          ]) as unknown,
        }) as unknown,
      },
    ]);
  });

  it('leaves a species that the version protects sensitive when she undoes its proposal', async () => {
    const core = new RuleCore().answer('/annotation/list_threat_category_proposals', {
      outcome: CallOutcome.Done,
      answer: [{ ...PROPOSAL, species: IDS.tapir }],
    });
    const { user } = await open(core);
    const tapir = 'Tapir de montaña (Tapirus pinchaque)';
    await user.click(await screen.findByRole('button', { name: TEXTS.accept(tapir) }));

    await user.click(button(TEXTS.undo));

    expect(screen.getByRole('button', { name: TEXTS.seeEffect })).toBeDisabled();
  });

  it('empties the reason and the failure when she opens the rejection again', async () => {
    const core = new RuleCore().answer('/annotation/reject_threat_category_proposal', refused(503));
    const { user } = await open(core);
    const paca = 'Paca de montaña (Cuniculus taczanowskii)';
    await user.click(await screen.findByRole('button', { name: TEXTS.reject(paca) }));
    await user.type(screen.getByRole('textbox', { name: TEXTS.reason }), 'Sin datos');
    await user.click(screen.getByRole('button', { name: TEXTS.rejectShort }));
    await screen.findByRole('alert');
    await user.click(screen.getByRole('button', { name: TEXTS.cancel }));

    await user.click(screen.getByRole('button', { name: TEXTS.reject(paca) }));

    expect(input(TEXTS.reason).value).toBe('');
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('says why the names cannot be read when the reads exist', async () => {
    const core = new RuleCore().answer('/annotation/list_observation_fields', refused(503));
    await open(core);

    const species = await screen.findByRole('region', { name: TEXTS.species });

    expect(await within(species).findByText(TEXTS.failures.unavailable)).toBeVisible();
    expect(within(species).queryByText(TEXTS.notBuilt)).toBeNull();
  });

  it('says beside a number field that its text is no number', async () => {
    const { user } = await open();

    await type(user, 'Valor más alto de «Altura del nido»', 'x');

    expect(screen.getByText(TEXTS.notANumber)).toBeVisible();
  });

  it('records a rejection with her reason and takes the proposal off the list (V3)', async () => {
    const { core, user } = await open();
    const paca = 'Paca de montaña (Cuniculus taczanowskii)';
    await user.click(await screen.findByRole('button', { name: TEXTS.reject(paca) }));
    const dialog = screen.getByRole('dialog', { name: TEXTS.rejectTitle });
    expect(within(dialog).getByRole('button', { name: TEXTS.rejectShort })).toBeDisabled();

    await user.type(within(dialog).getByRole('textbox', { name: TEXTS.reason }), '   ');
    expect(within(dialog).getByRole('button', { name: TEXTS.rejectShort })).toBeDisabled();
    await user.type(within(dialog).getByRole('textbox', { name: TEXTS.reason }), 'Otra lista ');
    // A form that the page does not stop would load the window again.
    const stopped: boolean[] = [];
    const note = (event: Event): void => {
      stopped.push(event.defaultPrevented);
    };
    window.addEventListener('submit', note);
    await user.click(within(dialog).getByRole('button', { name: TEXTS.rejectShort }));
    window.removeEventListener('submit', note);

    expect(await screen.findByText(TEXTS.noProposals)).toBeVisible();
    expect(sent(core, '/annotation/reject_threat_category_proposal')).toEqual([
      { coordinator: IDS.greta, threat_category_proposal: IDS.proposal, reason: 'Otra lista' },
    ]);
    expect(stopped).toEqual([true]);
  });

  it('says that another coordinator already decided the proposal', async () => {
    const core = new RuleCore().answer(
      '/annotation/reject_threat_category_proposal',
      refused(409, { exception: 'ProposalNoLongerPending' }),
    );
    const { user } = await open(core);
    await user.click(
      await screen.findByRole('button', {
        name: TEXTS.reject('Paca de montaña (Cuniculus taczanowskii)'),
      }),
    );
    const dialog = screen.getByRole('dialog', { name: TEXTS.rejectTitle });

    await user.type(within(dialog).getByRole('textbox', { name: TEXTS.reason }), 'Otra');
    await user.click(within(dialog).getByRole('button', { name: TEXTS.rejectShort }));

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(TEXTS.alreadyDecided);
  });

  it('says that nothing changes when she takes a category back', async () => {
    const { user } = await open();
    const list = `Lista de la UICN: ${PACA}`;
    await choose(user, TEXTS.editCategories, PACA);
    await choose(user, list, 'Casi amenazada');
    await choose(user, list, TEXTS.noCategory);

    await seeEffect(user);

    expect(screen.getByRole('region', { name: TEXTS.effect })).toHaveTextContent(TEXTS.noChanges);
  });

  it('sends no category for a list where she chooses none', async () => {
    const { core, user } = await open();
    const bear = 'Oso andino (Tremarctos ornatus)';
    await user.click(await screen.findByRole('combobox', { name: TEXTS.editCategories }));
    await user.click(screen.getByRole('option', { name: bear }));
    await user.click(screen.getByRole('combobox', { name: `Lista de la UICN: ${bear}` }));
    await user.click(screen.getByRole('option', { name: TEXTS.noCategory }));

    await seeEffect(user);

    expect(sent(core, '/annotation/get_rule_preview')).toEqual([
      {
        coordinator: IDS.greta,
        parameters: expect.objectContaining({
          threat_categories: expect.arrayContaining([
            expect.objectContaining({ species: IDS.bear, iucn: null }) as unknown,
          ]) as unknown,
        }) as unknown,
      },
    ]);
  });

  it('changes the agreeing answers of the one restricted field that she edits', async () => {
    const core = new RuleCore();
    const first = { field: IDS.countField, agreeing_answers: 1 };
    const other = { field: IDS.nestField, agreeing_answers: 2 };
    core.version = {
      ...VERSION,
      parameters: { ...PARAMETERS, restricted_field_agreements: [first, other] },
    };
    const { user } = await open(core);
    const label = screen.getAllByRole('textbox', { name: /^Respuestas de acuerdo en/ })[0];
    await user.clear(label ?? document.body);
    await user.type(label ?? document.body, '3');

    await seeEffect(user);

    expect(sent(core, '/annotation/get_rule_preview')).toEqual([
      {
        coordinator: IDS.greta,
        parameters: expect.objectContaining({
          restricted_field_agreements: [{ ...first, agreeing_answers: 3 }, other],
        }) as unknown,
      },
    ]);
  });

  it('says that the names are not built and sends her species back unchanged', async () => {
    const core = holding({
      restricted_field_agreements: [{ field: IDS.countField, agreeing_answers: 1 }],
    }).answer('/annotation/list_observation_fields', refused(501));
    const { user } = await open(core);
    expect(await screen.findByText(TEXTS.keptSpecies(3))).toBeVisible();
    const numbers = screen.getByRole('region', { name: TEXTS.numberFields });
    expect(within(numbers).getByText(TEXTS.notBuilt)).toBeVisible();
    const count = screen.getByRole('region', { name: GROUP_TITLES.count });
    expect(within(count).getByText(TEXTS.notBuilt)).toBeVisible();

    await changeTwo(user);
    await seeEffect(user);

    expect(sent(core, '/annotation/get_rule_preview')).toEqual([
      {
        coordinator: IDS.greta,
        parameters: expect.objectContaining({
          sensitive_species: PARAMETERS.sensitive_species,
          threat_categories: PARAMETERS.threat_categories,
        }) as unknown,
      },
    ]);
  });
});

describe('the guards of the page', WALK, () => {
  it('returns one value, and the switch, to the recommended', async () => {
    const { user } = await open();
    await type(user, 'Personas de acuerdo, como mínimo', '2');
    await user.click(
      screen.getByRole('button', { name: TEXTS.restore('Personas de acuerdo, como mínimo') }),
    );
    expect(input('Personas de acuerdo, como mínimo').value).toBe('3');
    const needsExpert = screen.getByRole('switch', { name: 'Experta entre quienes coinciden' });
    await user.click(needsExpert);
    expect(screen.getByText(TEXTS.apart(1))).toBeVisible();

    await user.click(screen.getByRole('button', { name: TEXTS.restoreAll }));

    expect(screen.getByRole('switch', { name: 'Experta entre quienes coinciden' })).toBeChecked();
  });

  it('names the range of a share in percent (E1)', async () => {
    const core = new RuleCore().answer('/annotation/list_range_violations', {
      outcome: CallOutcome.Done,
      answer: [{ parameter: 'audit_line', range: '0.51 to 0.99', dependent_on: null }],
    });
    const { user } = await open(core);

    await type(user, 'Línea de la auditoría', '40');

    expect(
      await screen.findByText('Línea de la auditoría: debe estar entre 51 y 99.'),
    ).toBeVisible();
  });

  it('asks the highest value of an open number field that she changes', async () => {
    const core = new RuleCore();
    core.version = {
      ...VERSION,
      parameters: {
        ...PARAMETERS,
        number_field_limits: [
          { field: IDS.nestField, range_low: 0, range_high: null as never, tolerance: 2 },
        ],
      },
    };
    const { user } = await open(core);
    await type(user, 'Tolerancia de «Altura del nido»', '3');

    await user.click(button(TEXTS.seeEffect));

    expect(screen.getByText(TEXTS.needsHighest('Altura del nido'))).toBeVisible();
    expect(sent(core, '/annotation/get_rule_preview')).toEqual([]);
    expect(input('Valor más alto de «Altura del nido»')).toHaveFocus();
  });

  it('says that a listed species cannot be left out when the core refuses the preview', async () => {
    const core = new RuleCore().answer(
      '/annotation/get_rule_preview',
      refused(409, { exception: 'SensitiveSpeciesStaysSensitive' }),
    );
    const { user } = await open(core);
    await changeTwo(user);

    await user.click(button(TEXTS.seeEffect));

    expect(await screen.findByRole('alert')).toHaveTextContent(TEXTS.staysRefused);
    core.answer('/annotation/get_rule_preview', {
      outcome: CallOutcome.Done,
      answer: { effect: EFFECT, requirements: [] },
    });

    await seeEffect(user);

    expect(screen.queryByText(TEXTS.staysRefused)).toBeNull();
  });

  it('does not sign while a text is no number', async () => {
    const { user } = await open();
    await changeTwo(user);
    await seeEffect(user);

    await type(user, 'Línea de la auditoría', 'abc');

    expect(button(TEXTS.confirm)).toBeDisabled();
  });

  it('takes the card of the rule in force away once she edits again', async () => {
    const { user } = await open();
    await changeTwo(user);
    await seeEffect(user);
    await user.click(button(TEXTS.confirm));
    await screen.findByRole('region', { name: TEXTS.confirmedTitle });

    await type(user, 'Personas de acuerdo, como mínimo', '4');

    expect(screen.queryByRole('region', { name: TEXTS.confirmedTitle })).toBeNull();
  });

  it('offers no retired species and none that is sensitive already', async () => {
    const { user } = await open(new RuleCore({ retired: IDS.paca }));

    await user.click(await screen.findByRole('combobox', { name: TEXTS.addSpecies }));

    expect(screen.queryAllByRole('option')).toEqual([]);
  });

  it('calls a boxes change uncalculated only when her change could touch them', async () => {
    const { user } = await open();
    await type(user, 'Parte de las vacías que se auditan', '20');
    await seeEffect(user);
    const boxes = screen.getByRole('region', { name: TEXTS.boxes });
    expect(boxes).toHaveTextContent(TEXTS.noBoxes);

    await type(user, 'Superposición para emparejar', '0,6');
    await seeEffect(user);

    expect(screen.getByRole('region', { name: TEXTS.boxes })).toHaveTextContent(
      'PACHA todavía no calcula esta parte.',
    );
  });

  it('warns that annotators alone cannot finish fields (E4)', async () => {
    const core = new RuleCore().answer('/annotation/get_rule_feasibility_warning', {
      outcome: CallOutcome.Done,
      answer: {
        kind: 'AnnotatorsCannotFinishFields',
        fields_waiting_for_expert: 37,
        fields_waiting_on_coordinators_list: 4,
      },
    });
    const { user } = await open(core);
    await type(user, 'Personas de acuerdo, como mínimo', '5');

    await seeEffect(user);

    expect(screen.getByRole('alert')).toHaveTextContent('37 campos esperarían a una experta.');
    expect(screen.getByRole('alert')).toHaveTextContent(TEXTS.onList(4));
    expect(screen.getByRole('alert')).toHaveTextContent(TEXTS.keepOrChange);
  });

  it('words no count of fields that would wait when the core counts none (E4)', async () => {
    const core = new RuleCore().answer('/annotation/get_rule_feasibility_warning', {
      outcome: CallOutcome.Done,
      answer: {
        kind: 'AnnotatorsCannotFinishFields',
        fields_waiting_for_expert: 0,
        fields_waiting_on_coordinators_list: 0,
      },
    });
    const { user } = await open(core);
    await changeTwo(user);

    await seeEffect(user);

    expect(screen.getByRole('alert')).not.toHaveTextContent('0 campos');
  });

  it('says beside a restricted field why its value is out of range (E1)', async () => {
    const core = holding({
      restricted_field_agreements: [{ field: IDS.countField, agreeing_answers: 1 }],
    }).answer('/annotation/list_range_violations', {
      outcome: CallOutcome.Done,
      answer: [
        {
          parameter: `restricted_field_agreements[${IDS.countField}].agreeing_answers`,
          range: '1 to 5',
          dependent_on: null,
        },
      ],
    });
    const { user } = await open(core);
    const label = TEXTS.agreements('Cuántos');
    await screen.findByRole('textbox', { name: label });

    await type(user, label, '9');

    await waitFor(() => {
      expect(input(label)).toHaveAccessibleDescription(TEXTS.between(label, '1', '5'));
    });
  });
});

describe('categories and warnings in words', WALK, () => {
  it('shows today’s categories beside a proposal (V2)', async () => {
    const { core } = await open();

    expect(
      await screen.findByText('Hoy: UICN, Casi amenazada; lista nacional, Sin categoría.'),
    ).toBeVisible();
    expect(sent(core, '/annotation/get_species_threat')).toEqual([
      { coordinator: IDS.greta, species: IDS.paca },
    ]);
  });

  it('keeps a species whose categories she lowers, and says when it may leave (V2)', async () => {
    const { user } = await open();
    const bear = 'Oso andino (Tremarctos ornatus)';

    await screen.findByRole('button', { name: TEXTS.locked(bear) });
    expect(screen.queryByText(TEXTS.lowered(bear))).toBeNull();
    await user.click(await screen.findByRole('combobox', { name: TEXTS.editCategories }));
    await user.click(screen.getByRole('option', { name: bear }));
    for (const list of ['Lista de la UICN', 'Lista nacional']) {
      await user.click(screen.getByRole('combobox', { name: `${list}: ${bear}` }));
      await user.click(screen.getByRole('option', { name: 'Preocupación menor' }));
    }

    expect(screen.getByText(TEXTS.lowered(bear))).toBeVisible();
    expect(screen.getByRole('button', { name: TEXTS.locked(bear) })).toBeVisible();
  });
});

describe('confirming the new version (UC-37 main.3 and main.4, V1, E2, E3)', WALK, () => {
  it('signs over the version she read and shows the rule in force', async () => {
    const { core, user } = await open();
    await changeTwo(user);
    await seeEffect(user);
    const effect = screen.getByRole('region', { name: TEXTS.effect });

    await user.click(within(effect).getByRole('button', { name: TEXTS.confirm }));

    const card = await screen.findByRole('region', { name: TEXTS.confirmedTitle });
    expect(card).toHaveTextContent('Versión 8 en vigor, firmada por Greta Rivas.');
    expect(card).toHaveTextContent('Reemplazó estos valores de la versión 7:');
    expect(card).toHaveTextContent('Personas de acuerdo, como mínimo: 3 → 2');
    expect(card).toHaveFocus();
    expect(sent(core, '/annotation/update_consensus_rule')).toEqual([
      {
        coordinator: IDS.greta,
        replaces: 7,
        parameters: expect.objectContaining({ minimum_agreeing_people: 2 }) as unknown,
      },
    ]);
  });

  it('keeps every replaced value marked, with no buttons, until she edits again', async () => {
    const agreements = TEXTS.agreements('Cuántos');
    const { user } = await open(
      holding({ restricted_field_agreements: [{ field: IDS.countField, agreeing_answers: 2 }] }),
    );
    await screen.findByRole('textbox', { name: agreements });
    await changeTwo(user);
    await user.click(screen.getByRole('switch', { name: PARAMETERS_LABEL }));
    await type(user, 'Valor más alto de «Altura del nido»', '30');
    await type(user, agreements, '3');
    await seeEffect(user);

    await user.click(button(TEXTS.confirm));

    await screen.findByRole('region', { name: TEXTS.confirmedTitle });
    const card = screen.getByRole('region', { name: TEXTS.parameters });
    expect(within(card).getByText('Valores de la versión 8')).toBeVisible();
    for (const mark of ['antes 0,95', 'antes 3', 'antes sí', 'antes 20', 'antes 2']) {
      expect(within(card).getByText(mark)).toBeVisible();
    }
    expect(input('Confianza objetivo').closest('.rule-param--changed')).not.toBeNull();
    expect(within(card).queryByRole('button', { name: TEXTS.seeEffect })).toBeNull();
    await type(user, 'Personas de acuerdo, como mínimo', '4');
    for (const mark of ['antes 0,95', 'antes sí', 'antes 20']) {
      expect(within(card).queryByText(mark)).toBeNull();
    }
    expect(within(card).getByText('antes 2')).toBeVisible();
    expect(within(card).getByRole('button', { name: TEXTS.seeEffect })).toBeEnabled();
  });

  it('lists as replaced only the values of the version before the last one', async () => {
    const { user } = await open();
    await choose(user, TEXTS.addSpecies, PACA);
    await seeEffect(user);
    await user.click(button(TEXTS.confirm));
    await screen.findByRole('region', { name: TEXTS.confirmedTitle });
    await user.click(screen.getByRole('button', { name: TEXTS.remove(DEER) }));
    await seeEffect(user);

    await user.click(button(TEXTS.confirm));

    const card = await screen.findByRole('region', { name: TEXTS.confirmedTitle });
    expect(card).toHaveTextContent('Versión 9 en vigor');
    const replaced = within(card).getAllByRole('list')[0] ?? document.body;
    expect(
      within(replaced)
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual([TEXTS.speciesRemoved(DEER)]);
  });

  it.each<[string, RuleCore, (user: UserEvent) => Promise<void>, string[]]>([
    [
      'a share in percent',
      new RuleCore(),
      (user) => type(user, 'Línea de la auditoría', '60'),
      ['Línea de la auditoría: 70 → 60'],
    ],
    [
      'the switch as yes or no',
      new RuleCore(),
      (user) => user.click(screen.getByRole('switch', { name: PARAMETERS_LABEL })),
      [`${PARAMETERS_LABEL}: sí → no`],
    ],
    [
      'each changed part of a number field',
      new RuleCore(),
      async (user) => {
        await type(user, 'Valor más bajo de «Altura del nido»', '1');
        await type(user, 'Tolerancia de «Altura del nido»', '3');
      },
      ['Valor más bajo de «Altura del nido»: 0 → 1', 'Tolerancia de «Altura del nido»: 2 → 3'],
    ],
    [
      'a range that had no upper end',
      holding(OPEN_RANGE),
      (user) => type(user, 'Valor más alto de «Altura del nido»', '30'),
      ['Valor más alto de «Altura del nido»: sin máximo → 30'],
    ],
    [
      'the species added and removed by hand',
      new RuleCore(),
      async (user) => {
        await choose(user, TEXTS.addSpecies, PACA);
        await user.click(screen.getByRole('button', { name: TEXTS.remove(DEER) }));
      },
      [TEXTS.speciesAdded(PACA), TEXTS.speciesRemoved(DEER)],
    ],
    [
      'the category of an accepted proposal (V2)',
      new RuleCore(),
      async (user) => {
        await user.click(await screen.findByRole('button', { name: TEXTS.accept(PACA) }));
      },
      [TEXTS.speciesAdded(PACA), `Lista nacional, ${PACA}: Sin categoría → Vulnerable`],
    ],
  ])('shows as replaced %s', async (_case, core, edit, lines) => {
    const { user } = await open(core);
    await edit(user);
    await seeEffect(user);

    await user.click(button(TEXTS.confirm));

    const card = await screen.findByRole('region', { name: TEXTS.confirmedTitle });
    const replaced = within(card).getAllByRole('list')[0] ?? document.body;
    expect(
      within(replaced)
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual(lines);
  });

  it('leaves the sentence of the replaced values out when no value changed', async () => {
    const core = new RuleCore().answer('/annotation/list_threat_category_proposals', {
      outcome: CallOutcome.Done,
      answer: [{ ...PROPOSAL, species: IDS.bear, category: 'Endangered' }],
    });
    const { user } = await open(core);
    await user.click(await screen.findByRole('button', { name: TEXTS.accept(BEAR) }));
    await seeEffect(user);

    await user.click(button(TEXTS.confirm));

    const card = await screen.findByRole('region', { name: TEXTS.confirmedTitle });
    expect(card).not.toHaveTextContent(TEXTS.replaced(7));
  });

  it('reads again by itself until the store stamps her change', async () => {
    const { core, user } = await open(new RuleCore(), greta(), 0);
    core.store = 'waits';
    await changeTwo(user);
    await seeEffect(user);
    core.unreadable = true;
    await user.click(button(TEXTS.confirm));
    await waitFor(() => {
      expect(sent(core, '/annotation/get_consensus_rule').length).toBeGreaterThan(3);
    });
    const [signed] = sent(core, '/annotation/update_consensus_rule') as {
      parameters: RuleParameters;
    }[];

    core.version = signedOver(VERSION, signed?.parameters ?? PARAMETERS);
    core.unreadable = false;

    expect(await screen.findByRole('region', { name: TEXTS.confirmedTitle })).toBeVisible();
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('keeps the new version’s card when a press restores nothing', async () => {
    const { user } = await open(holding({ minimum_agreeing_people: 2 }));
    await type(user, 'Personas de acuerdo, como mínimo', '3');
    await seeEffect(user);
    await user.click(button(TEXTS.confirm));
    await screen.findByRole('region', { name: TEXTS.confirmedTitle });

    await user.click(screen.getByRole('button', { name: TEXTS.restoreAll }));

    expect(screen.getByRole('region', { name: TEXTS.confirmedTitle })).toBeVisible();
  });

  it('ignores a late read once «Volver a leer» found the stamp', async () => {
    let answer: (() => void) | undefined;
    class SlowStamp extends RuleCore {
      override call<P extends OperationPath>(
        path: P,
        sentInput: OperationInput<P>,
      ): Promise<OperationResult<P>> {
        const result = super.call(path, sentInput);
        const reads = sent(this, '/annotation/get_consensus_rule').length;
        // The first read opens the page and the second follows her signature.
        if (path !== '/annotation/get_consensus_rule' || reads !== 3) {
          return result;
        }
        return new Promise((resolve) => {
          answer = () => {
            resolve({
              outcome: CallOutcome.Done,
              answer: { ...VERSION },
            } as unknown as OperationResult<P>);
          };
        });
      }
    }
    const { core, user } = await open(new SlowStamp(), greta(), 0);
    core.store = 'waits';
    await changeTwo(user);
    await seeEffect(user);
    await user.click(button(TEXTS.confirm));
    await waitFor(() => {
      expect(answer).toBeDefined();
    });
    const [signed] = sent(core, '/annotation/update_consensus_rule') as {
      parameters: RuleParameters;
    }[];
    core.version = signedOver(VERSION, signed?.parameters ?? PARAMETERS);
    await user.click(screen.getByRole('button', { name: TEXTS.readAgain }));
    await screen.findByRole('region', { name: TEXTS.confirmedTitle });

    await act(async () => {
      answer?.();
      await new Promise((resolve) => setTimeout(resolve, 0));
    });

    expect(screen.getByRole('region', { name: TEXTS.inForce })).toHaveTextContent('Versión 8');
  });

  it('marks the step that she is on', async () => {
    const { core, user } = await open();
    expect(currentStep()).toContain(TEXTS.steps[0]);
    await changeTwo(user);
    await seeEffect(user);
    expect(currentStep()).toContain(TEXTS.steps[1]);
    core.store = 'waits';
    await user.click(button(TEXTS.confirm));
    await screen.findByRole('alert');
    expect(currentStep()).toContain(TEXTS.steps[2]);

    core.version = signedOver(VERSION, {
      ...PARAMETERS,
      minimum_agreeing_people: 2,
      ordinary_target: 0.975,
    });
    await user.click(screen.getByRole('button', { name: TEXTS.readAgain }));

    await screen.findByRole('region', { name: TEXTS.confirmedTitle });
    expect(currentStep()).toContain(TEXTS.steps[3]);
  });

  it('changes nothing when she keeps the rule in force (V1)', async () => {
    const { core, user } = await open();
    await changeTwo(user);
    await seeEffect(user);

    await user.click(button(TEXTS.keep));

    expect(input('Personas de acuerdo, como mínimo').value).toBe('3');
    expect(screen.queryByRole('region', { name: TEXTS.effect })).toBeNull();
    expect(sent(core, '/annotation/update_consensus_rule')).toEqual([]);
  });

  it('keeps her values over another coordinator’s version and signs over it (E2)', async () => {
    const { core, user } = await open();
    core.store = 'meanwhile';
    await changeTwo(user);
    await seeEffect(user);

    await user.click(button(TEXTS.confirm));

    expect(await screen.findByText(/Rige la versión 8, de Ilse Mora/)).toBeVisible();
    expect(input('Personas de acuerdo, como mínimo').value).toBe('2');
    expect(screen.queryByRole('button', { name: TEXTS.reapply(8) })).toBeNull();
    expect(input('Respuestas antes de ir a expertas').value).toBe('6');
    await screen.findByRole('region', { name: TEXTS.effect });
    await user.click(button(TEXTS.confirm));
    expect(await screen.findByRole('region', { name: TEXTS.confirmedTitle })).toHaveTextContent(
      'Versión 9',
    );
    expect(sent(core, '/annotation/update_consensus_rule')[1]).toMatchObject({
      replaces: 8,
      parameters: { minimum_agreeing_people: 2, answers_before_experts: 6 },
    });
  });

  it('moves her values onto the version that made the core refuse her range (E2)', async () => {
    const { core, user } = await open();
    core.store = 'outOfRange';
    await changeTwo(user);
    await seeEffect(user);

    await user.click(button(TEXTS.confirm));

    expect(await screen.findByRole('alert')).toHaveTextContent(TEXTS.meanwhileTitle);
    expect(screen.getByRole('region', { name: TEXTS.inForce })).toHaveTextContent('Versión 8');
    expect(input('Personas de acuerdo, como mínimo').value).toBe('2');
  });

  it('says that the other change reached the cloud first, and loads it (E3)', async () => {
    const { core, user } = await open();
    core.store = 'superseded';
    core.others = {
      ...OTHERS_VERSION,
      parameters: { ...OTHERS_VERSION.parameters, blank_minimum_annotators: 5 },
    };
    await changeTwo(user);
    await seeEffect(user);

    await user.click(button(TEXTS.confirm));

    const when = timeText(OTHERS_VERSION.signed_at);
    expect(await screen.findByRole('alert')).toHaveTextContent(
      TEXTS.superseded(8, 'Ilse Mora', when),
    );
    const vote = screen.getByRole('region', { name: TEXTS.voteTitle });
    expect(vote).toHaveTextContent('Versión 8');
    expect(vote).toHaveTextContent(TEXTS.voteBlank('0,50', 5, '1,39'));
    expect(screen.getByRole('region', { name: TEXTS.inForce })).toHaveTextContent('Versión 8');
    expect(screen.queryByRole('button', { name: TEXTS.confirm })).toBeNull();
    expect(screen.queryByRole('button', { name: TEXTS.seeEffect })).toBeNull();
    expect(screen.queryByRole('region', { name: TEXTS.effect })).toBeNull();
    const steps = screen.getByRole('list', { name: TEXTS.stepsLabel });
    expect(steps.querySelector('[aria-current]')).toBeNull();
    await user.click(screen.getByRole('button', { name: TEXTS.reapply(8) }));
    await waitFor(() => {
      expect(screen.queryByRole('alert')).toBeNull();
    });
    expect(screen.getByRole('region', { name: TEXTS.inForce })).toHaveTextContent('Versión 8');
    expect(input('Personas de acuerdo, como mínimo').value).toBe('2');
    expect(input('Respuestas antes de ir a expertas').value).toBe('6');
  });

  it('turns its buttons off and computes once while the effect is on its way', async () => {
    class SlowPreview extends RuleCore {
      override call<P extends OperationPath>(
        path: P,
        sentInput: OperationInput<P>,
      ): Promise<OperationResult<P>> {
        const result = super.call(path, sentInput);
        return path === '/annotation/get_rule_preview' ? new Promise(() => undefined) : result;
      }
    }
    const { core, user } = await open(new SlowPreview());
    expect(button(TEXTS.backTo(7))).toBeDisabled();
    await changeTwo(user);
    await user.click(button(TEXTS.seeEffect));
    await screen.findByText(TEXTS.working);

    await user.click(button(TEXTS.seeEffect));

    expect(sent(core, '/annotation/get_rule_preview')).toHaveLength(1);
    expect(button(TEXTS.backTo(7))).toBeDisabled();
  });

  it('takes no edit while her change is on its way to the core', async () => {
    class SlowSigning extends RuleCore {
      override call<P extends OperationPath>(
        path: P,
        sentInput: OperationInput<P>,
      ): Promise<OperationResult<P>> {
        const result = super.call(path, sentInput);
        return path === '/annotation/update_consensus_rule' ? new Promise(() => undefined) : result;
      }
    }
    const { core, user } = await open(new SlowSigning());
    await changeTwo(user);
    await seeEffect(user);
    expect(input('Confianza objetivo').closest('[inert]')).toBeNull();

    await user.click(button(TEXTS.confirm));

    expect(input('Confianza objetivo').closest('[inert]')).not.toBeNull();
    expect(currentStep()).toContain(TEXTS.steps[2]);
    expect(screen.getByText(TEXTS.sending)).toBeVisible();
    expect(button(TEXTS.keep)).toBeDisabled();
    await user.click(button(TEXTS.confirm));
    expect(sent(core, '/annotation/update_consensus_rule')).toHaveLength(1);
  });

  it('waits for the store’s stamp, takes no edit meanwhile and reads again', async () => {
    const { core, user } = await open();
    core.store = 'waits';
    await changeTwo(user);
    await seeEffect(user);
    await user.click(button(TEXTS.confirm));
    expect(await screen.findByRole('alert')).toHaveTextContent(TEXTS.waiting);
    expect(button(TEXTS.confirm)).toBeDisabled();
    expect(button(TEXTS.keep)).toBeDisabled();
    expect(input('Confianza objetivo').closest('[inert]')).not.toBeNull();

    core.version = { ...VERSION, version: 8, parameters: { ...PARAMETERS } };
    await act(async () => {
      await user.click(screen.getByRole('button', { name: TEXTS.readAgain }));
    });

    expect(await screen.findByRole('alert')).toHaveTextContent(/La versión 8, de Greta Rivas, del/);
  });

  it('computes the effect afresh after she keeps the rule, even for the same change (V1)', async () => {
    const { user } = await open();
    await changeTwo(user);
    await seeEffect(user);
    await user.click(button(TEXTS.keep));

    await changeTwo(user);

    expect(screen.queryByRole('region', { name: TEXTS.effect })).toBeNull();
  });

  it('takes back a text that is no number when she keeps the rule in force (V1)', async () => {
    const { user } = await open();
    await changeTwo(user);
    await seeEffect(user);
    // A letter after the number leaves her value, so the effect stays on screen.
    await user.type(input('Línea de la auditoría'), 'x');

    await user.click(button(TEXTS.keep));

    expect(input('Línea de la auditoría').value).toBe('70');
    expect(screen.queryByText(TEXTS.notANumber)).toBeNull();
  });

  it('reads the ranges and proposals again and drops a text that is no number, onto another version', async () => {
    const { core, user } = await open();
    core.store = 'superseded';
    await changeTwo(user);
    await seeEffect(user);
    await user.click(button(TEXTS.confirm));
    const reapply = await screen.findByRole('button', { name: TEXTS.reapply(8) });
    await type(user, 'Línea de la auditoría', '60x');
    core
      .answer('/annotation/list_rule_parameters', {
        outcome: CallOutcome.Done,
        answer: [
          {
            parameter: 'ordinary_target',
            value: 0.95,
            default: 0.9,
            definition: '',
            effect: '',
            range: '0.51 to 0.995',
          },
        ],
      })
      .answer('/annotation/list_threat_category_proposals', {
        outcome: CallOutcome.Done,
        answer: [],
      });

    await user.click(reapply);

    expect(await screen.findByText(TEXTS.recommendedIs('0,90'))).toBeVisible();
    expect(screen.getByText(TEXTS.noProposals)).toBeVisible();
    expect(input('Línea de la auditoría').value).toBe('60');
    expect(screen.queryByText(TEXTS.notANumber)).toBeNull();
    await seeEffect(user);
  });

  it('forgets a text that is no number in a field that the other version no longer holds', async () => {
    const { core, user } = await open();
    core.store = 'waits';
    await changeTwo(user);
    await seeEffect(user);
    await user.click(button(TEXTS.confirm));
    await screen.findByText(TEXTS.waiting, { exact: false });
    core.version = {
      ...VERSION,
      version: 8,
      parameters: { ...PARAMETERS, number_field_limits: [] },
    };
    await user.click(screen.getByRole('button', { name: TEXTS.readAgain }));
    const reapply = await screen.findByRole('button', { name: TEXTS.reapply(8) });
    await type(user, 'Valor más alto de «Altura del nido»', 'x');

    await user.click(reapply);

    await waitFor(() => {
      expect(screen.queryByRole('textbox', { name: /Altura del nido/ })).toBeNull();
    });
    await seeEffect(user);
  });

  it('forgets such a text too when she returns to the version that lacks the field', async () => {
    const { core, user } = await open();
    core.store = 'waits';
    await type(user, 'Valor más alto de «Altura del nido»', '30');
    await changeTwo(user);
    await seeEffect(user);
    await user.click(button(TEXTS.confirm));
    await screen.findByText(TEXTS.waiting, { exact: false });
    core.version = {
      ...VERSION,
      version: 8,
      parameters: { ...PARAMETERS, number_field_limits: [] },
    };
    await user.click(screen.getByRole('button', { name: TEXTS.readAgain }));
    await user.click(await screen.findByRole('button', { name: TEXTS.reapply(8) }));
    await screen.findByRole('button', { name: TEXTS.backTo(8) });
    await type(user, 'Valor más alto de «Altura del nido»', 'x');

    await user.click(button(TEXTS.backTo(8)));
    await type(user, 'Personas de acuerdo, como mínimo', '4');

    await seeEffect(user);
  });

  it('takes the notice of the other change away when she keeps the rule in force (V1)', async () => {
    const { core, user } = await open();
    core.store = 'meanwhile';
    await changeTwo(user);
    await seeEffect(user);
    await user.click(button(TEXTS.confirm));
    await screen.findByText(TEXTS.meanwhileTitle, { exact: false });

    await screen.findByRole('region', { name: TEXTS.effect });

    await user.click(button(TEXTS.keep));

    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('waits when it cannot read whether her change counts', async () => {
    const { core, user } = await open();
    await changeTwo(user);
    await seeEffect(user);
    core.unreadable = true;

    await user.click(button(TEXTS.confirm));

    expect(await screen.findByText(TEXTS.waiting, { exact: false })).toBeVisible();
    expect(button(TEXTS.confirm)).toBeDisabled();
    expect(screen.getByText(TEXTS.failures.unavailable)).toBeVisible();
  });

  it('says that a listed species stays sensitive when the core refuses her change (E5)', async () => {
    const { core, user } = await open();
    core.store = 'stays';
    await changeTwo(user);
    await seeEffect(user);

    await user.click(button(TEXTS.confirm));

    expect(await screen.findByRole('alert')).toHaveTextContent(TEXTS.staysRefused);
  });

  it('shows no effect when the warning cannot be read', async () => {
    const core = new RuleCore().answer('/annotation/get_rule_feasibility_warning', refused(503));
    const { user } = await open(core);
    await changeTwo(user);

    await user.click(button(TEXTS.seeEffect));

    expect(await screen.findByRole('alert')).toHaveTextContent(TEXTS.failures.unavailable);
    expect(screen.queryByRole('region', { name: TEXTS.effect })).toBeNull();
  });

  it('keeps her values when there is no cloud', async () => {
    const { core, user } = await open();
    core.store = 'offline';
    await changeTwo(user);
    await seeEffect(user);

    await user.click(button(TEXTS.confirm));

    expect(await screen.findByRole('alert')).toHaveTextContent(TEXTS.cloudNeeded);
    expect(input('Personas de acuerdo, como mínimo').value).toBe('2');
    core.store = 'waits';

    await user.click(button(TEXTS.confirm));

    expect(await screen.findByText(TEXTS.waiting, { exact: false })).toBeVisible();
    expect(screen.queryByText(TEXTS.cloudNeeded)).toBeNull();
  });
});

describe('the parameters in words (UC-37 main.1, D-692)', WALK, () => {
  it('marks the switch that she changes and restores it', async () => {
    const { user } = await open();
    const individual = screen.getByRole('switch', { name: PARAMETERS_LABEL });

    await user.click(individual);

    expect(screen.getByText('Recomendado: sí')).toBeVisible();
    expect(screen.getByText('antes sí')).toBeVisible();
    expect(screen.getByText(TEXTS.apart(1))).toBeVisible();
    expect(individual.closest('.rule-param--changed')).not.toBeNull();
    await user.click(screen.getByRole('button', { name: TEXTS.restore(PARAMETERS_LABEL) }));
    expect(individual).toBeChecked();
    expect(screen.queryByText('antes sí')).toBeNull();
    expect(individual.closest('.rule-param--changed')).toBeNull();
  });

  it('marks each value against the recommended one and restores it, not the version’s', async () => {
    const { user } = await open(
      holding({ minimum_agreeing_people: 2, individual_needs_expert: false }),
    );
    const minimum = 'Personas de acuerdo, como mínimo';
    const individual = screen.getByRole('switch', { name: PARAMETERS_LABEL });
    expect(screen.getByText(TEXTS.apart(2))).toBeVisible();
    expect(screen.getByText('Recomendado: sí')).toBeVisible();
    await type(user, minimum, '4');

    await user.click(screen.getByRole('button', { name: TEXTS.restore(minimum) }));
    await user.click(screen.getByRole('button', { name: TEXTS.restore(PARAMETERS_LABEL) }));

    expect(input(minimum).value).toBe('3');
    expect(individual).toBeChecked();
    expect(screen.queryByText('Recomendado: 3')).toBeNull();
  });

  it('reads the recommended value of the switch from the core (D-692)', async () => {
    const core = new RuleCore().answer('/annotation/list_rule_parameters', {
      outcome: CallOutcome.Done,
      answer: INFOS.map((each) =>
        each.parameter === 'individual_needs_expert' ? { ...each, default: 0 } : each,
      ),
    });

    await open(core);

    expect(screen.getByText('Recomendado: no')).toBeVisible();
    expect(screen.getByText(TEXTS.apart(1))).toBeVisible();
  });

  it('gives a restricted field’s answers their recommended value and restores it', async () => {
    const label = TEXTS.agreements('Cuántos');
    const { user } = await open(
      holding({ restricted_field_agreements: [{ field: IDS.countField, agreeing_answers: 2 }] }),
    );
    await screen.findByRole('textbox', { name: label });
    expect(screen.getByText(TEXTS.apart(1))).toBeVisible();
    expect(screen.getByText('Recomendado: 1')).toBeVisible();
    expect(screen.getByText(TEXTS.agreementsEffect)).toBeVisible();
    expect(screen.queryByText(/^antes/)).toBeNull();

    await type(user, label, '3');
    expect(screen.getByText('antes 2')).toBeVisible();
    await user.click(screen.getByRole('button', { name: TEXTS.restore(label) }));
    expect(input(label).value).toBe('1');
    await type(user, label, '3');
    await user.click(screen.getByRole('button', { name: TEXTS.restoreAll }));

    expect(input(label).value).toBe('1');
    expect(screen.getByText(TEXTS.allRecommended)).toBeVisible();
    await user.click(screen.getByRole('button', { name: TEXTS.about(label) }));
    expect(screen.getByText(TEXTS.agreementsDefinition)).toBeVisible();
  });

  it('shows a percent’s help and slider in percent', async () => {
    const { user } = await open(holding({ audit_line: 0.57 }));
    const slider = screen.getByRole('slider', { name: 'Línea de la auditoría' });
    expect(slider).toHaveAttribute('aria-valuemin', '51');
    expect(slider).toHaveAttribute('aria-valuemax', '99');
    expect(slider).toHaveAttribute('aria-valuenow', '57');
    expect(input('Línea de la auditoría').nextElementSibling).toHaveTextContent('%');

    slider.focus();
    await user.keyboard('{ArrowRight}');

    expect(input('Línea de la auditoría').value).toBe('58');
    await user.click(screen.getByRole('button', { name: TEXTS.about('Línea de la auditoría') }));
    expect(screen.getByRole('dialog')).toHaveTextContent(PARAMETER_TEXTS.audit_line.definition);
    expect(screen.getByRole('dialog')).toHaveTextContent('Rango: de 51 a 99.');
  });

  it('says which points a target and a starting reliability stand for', async () => {
    await open();

    expect(screen.getByText(/^= 2,94 puntos de ventaja ·/)).toBeVisible();
    expect(screen.getByText(/^= 1,39 puntos por respuesta ·/)).toBeVisible();
  });

  it.each([
    ['with both ends', new RuleCore(), 'De 0 a 20 m · tolerancia de 2 m', 'antes 20'],
    [
      'with no upper end',
      holding(OPEN_RANGE),
      'De 0 a ∞ m · tolerancia de 2 m',
      'antes sin máximo',
    ],
  ])('keeps the range in force %s while she edits it', async (_case, core, line, before) => {
    const { user } = await open(core);
    const highest = 'Valor más alto de «Altura del nido»';
    await screen.findByRole('textbox', { name: highest });

    await type(user, highest, '30');

    expect(screen.getByText(line)).toBeVisible();
    expect(screen.getByText(before)).toBeVisible();
    expect(input(highest).closest('.rule-param--changed')).not.toBeNull();
    const lowest = input('Valor más bajo de «Altura del nido»');
    expect(lowest.closest('.rule-param--changed')).toBeNull();
  });

  it.each([
    ['tolerance', 'Tolerancia de «Altura»'],
    ['range_high', 'Valor más alto de «Altura»'],
    ['agreeing_answers', 'Respuestas de acuerdo en «Altura»'],
  ])('names the %s of a field that is out of range (E1)', (part, label) => {
    const list =
      part === 'agreeing_answers' ? 'restricted_field_agreements' : 'number_field_limits';
    const names = {
      kind: 'ready' as const,
      value: {
        species: new Map(),
        fields: new Map([['f1', 'Altura']]),
        units: new Map(),
        values: new Map(),
      },
    };

    const text = violationText(
      { parameter: `${list}[f1].${part}`, range: '0 to 5', dependent_on: null },
      names,
    );

    expect(text).toBe(TEXTS.between(label, '0', '5'));
  });

  it('words how the version in force votes, each value by its role', async () => {
    const { user } = await open(
      holding({
        ordinary_target: 0.9,
        sensitive_target: 0.99,
        annotator_starting_reliability: 0.7,
        expert_starting_reliability: 0.9,
        minimum_agreeing_people: 5,
        blank_answer_weight: 0.4,
        blank_minimum_annotators: 6,
        detector_blank_weight: 1.1,
        sensitive_species_experts: 3,
        annotators_beside_one_expert: 4,
        individual_needs_expert: false,
      }),
    );
    const card = screen.getByRole('region', { name: TEXTS.voteTitle });
    const rows = [
      TEXTS.voteAnswer('0,70', '0,85'),
      `${TEXTS.voteAnswer('0,90', '2,20')}.${TEXTS.voteExpert}`,
      TEXTS.voteAnswer('0,90', '2,20'),
      TEXTS.voteFinal('2,20', '90,0 %', '4,60', '99,0 %', 5),
      TEXTS.voteBlank('0,40', 6, '1,10'),
      TEXTS.voteSensitive(3, 4),
      TEXTS.voteNoIndividual,
      TEXTS.voteUnknown,
      TEXTS.voteNotVisible,
    ];
    const terms = [
      'annotator',
      'expert',
      'specialist',
      'final',
      'blank',
      'sensitive',
      'individual',
      'unknown',
      'notVisible',
    ] as const;
    const expected = terms.map((term, index) => [TEXTS.voteRows[term], rows[index]]);
    const shown = (): (string | null | undefined)[][] => {
      const definitions = within(card).getAllByRole('definition');
      return within(card)
        .getAllByRole('term')
        .map((term, index) => [term.textContent, definitions[index]?.textContent]);
    };
    expect(card).toHaveTextContent('Versión 7');
    expect(shown()).toEqual(expected);

    await changeTwo(user);

    expect(shown()).toEqual(expected);
  });
});

describe('the species in her hands (UC-37 main.1, V2, E5)', WALK, () => {
  it('says that no species is sensitive', async () => {
    await open(holding({ sensitive_species: [], threat_categories: [] }));

    expect(await screen.findByText(TEXTS.noSensitive)).toBeVisible();
  });

  it('says that the ranks are not built once the organisation has groups', async () => {
    await open(holding({ accepted_ranks: [{} as never] }));

    expect(screen.getByText(TEXTS.ranks).nextElementSibling).toHaveTextContent(TEXTS.notBuilt);
  });

  it('shows no categories of another species while it reads the ones she chose', async () => {
    class SlowThreat extends RuleCore {
      override call<P extends OperationPath>(
        path: P,
        sentInput: OperationInput<P>,
      ): Promise<OperationResult<P>> {
        const result = super.call(path, sentInput);
        const { species } = sentInput as { species?: string };
        return path === '/annotation/get_species_threat' && species === IDS.bear
          ? new Promise(() => undefined)
          : result;
      }
    }
    const { user } = await open(new SlowThreat());
    await choose(user, TEXTS.editCategories, PACA);
    await waitFor(() => {
      expect(screen.getAllByText(/^Hoy:/)).toHaveLength(2);
    });

    await choose(user, TEXTS.editCategories, BEAR);

    expect(screen.getAllByText(/^Hoy:/)).toHaveLength(1);
  });

  it('locks a species as soon as her category makes it Vulnerable or worse', async () => {
    const { user } = await open();
    await choose(user, TEXTS.editCategories, PACA);

    await choose(user, `Lista nacional: ${PACA}`, 'Vulnerable');

    expect(screen.getByRole('button', { name: TEXTS.locked(PACA) })).toBeVisible();
  });

  it('enters a national proposal on the national list and says who made it, and when', async () => {
    const { core, user } = await open();
    const proposals = await screen.findByRole('list', { name: TEXTS.proposals });
    expect(proposals).toHaveTextContent(`${PACA}: Vulnerable (Lista nacional)`);
    expect(proposals).toHaveTextContent(
      TEXTS.proposedBy('Olga Ruiz', timeText(PROPOSAL.proposed_at)),
    );

    await user.click(screen.getByRole('button', { name: TEXTS.accept(PACA) }));
    await seeEffect(user);

    expect(sent(core, '/annotation/get_rule_preview')).toEqual([
      {
        coordinator: IDS.greta,
        parameters: expect.objectContaining({
          threat_categories: expect.arrayContaining([
            expect.objectContaining({ species: IDS.paca, iucn: null, national: 'Vulnerable' }),
          ]) as unknown,
        }) as unknown,
      },
    ]);
  });

  it('lists the species in the alphabetical order of their names', async () => {
    await open();

    const list = await screen.findByRole('list', { name: TEXTS.sensitive });

    expect(
      within(list)
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual([BEAR, 'Tapir de montaña (Tapirus pinchaque)', DEER]);
  });

  it('takes the reason of a lock away once she removes another species', async () => {
    const { user } = await open();
    await user.click(await screen.findByRole('button', { name: TEXTS.locked(BEAR) }));

    await user.click(screen.getByRole('button', { name: TEXTS.remove(DEER) }));

    expect(screen.queryByText(TEXTS.staysTitle(BEAR))).toBeNull();
  });

  it('says why a field’s name cannot be read', async () => {
    class NoFieldRead extends RuleCore {
      override call<P extends OperationPath>(
        path: P,
        sentInput: OperationInput<P>,
      ): Promise<OperationResult<P>> {
        return path === '/annotation/get_observation_field'
          ? Promise.resolve(refused<P>(503))
          : super.call(path, sentInput);
      }
    }
    await open(new NoFieldRead());

    const species = await screen.findByRole('region', { name: TEXTS.species });

    expect(await within(species).findByText(TEXTS.failures.unavailable)).toBeVisible();
  });
});

describe('the words of the effect (UC-37 main.2)', WALK, () => {
  const names = {
    kind: 'ready' as const,
    value: {
      species: new Map([['s1', { name: 'Paca', scientificName: null, current: true }]]),
      fields: new Map([['f1', 'Altura']]),
      units: new Map(),
      values: new Map(),
    },
  };

  it.each<[Change, string]>([
    [{ kind: 'scalar', name: 'audit_line', before: 0.7 }, 'Línea de la auditoría 70 → 60'],
    [{ kind: 'species', added: ['s1'], removed: [] }, 'añades Paca a las especies sensibles'],
    [{ kind: 'species', added: [], removed: ['s1'] }, 'quitas Paca'],
    [{ kind: 'categories', species: 's1' }, 'categorías de Paca'],
    [{ kind: 'number', field: 'f1' }, 'rango o tolerancia de «Altura»'],
    [{ kind: 'agreements', field: 'f1' }, 'respuestas de acuerdo en «Altura»'],
  ])('words the change %j', (change, text) => {
    expect(changeText(change, { ...PARAMETERS, audit_line: 0.6 }, names)).toBe(text);
  });

  it('gives each table its own states and rows, and says which sequences close or reopen', async () => {
    const rows = (start: number) =>
      Array.from({ length: 7 }, (_, index) => ({
        field: IDS.countField,
        asked: 0.975,
        sureness: 0.969,
        sequence: `${IDS.countSequence.slice(0, -2)}${String(start + index)}`,
      }));
    const core = new RuleCore().answer('/annotation/get_rule_preview', {
      outcome: CallOutcome.Done,
      answer: {
        effect: {
          ...EFFECT,
          becoming_final: rows(60),
          leaving_final: rows(70),
          batches_needing_more: [],
          batches_holding_more: [],
          assignments_becoming_complete: [],
          sequences_done_changing: [
            { batch: 'RIV06-1014-2c7d', sequence: IDS.deerSequence, becomes_done: true },
            { batch: 'RIV06-1014-2c7d', sequence: IDS.countSequence, becomes_done: false },
          ],
        },
        requirements: [],
      },
    });
    const { user } = await open(core);
    await changeTwo(user);
    await seeEffect(user);
    const becoming = screen.getByRole('table', { name: TEXTS.becoming(7) });
    const [, now, then] = within(becoming).getAllByRole('cell');
    expect(now).toHaveTextContent(TEXTS.needsPeople);
    expect(then).toHaveTextContent(TEXTS.isFinal);
    expect(screen.getByRole('region', { name: TEXTS.batches })).toHaveTextContent(TEXTS.none);
    expect(screen.getByRole('region', { name: TEXTS.sequences(2) })).toHaveTextContent(
      'se cerraría · se reabriría',
    );

    await user.click(screen.getByRole('button', { name: `${TEXTS.more}: ${TEXTS.leaving(7)}` }));

    expect(within(becoming).getAllByRole('rowheader')).toHaveLength(5);
    expect(
      within(screen.getByRole('table', { name: TEXTS.leaving(7) })).getAllByRole('rowheader'),
    ).toHaveLength(7);
  });
});
