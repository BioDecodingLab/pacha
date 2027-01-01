import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable, ScreenGroup } from '../../shell/routes.tsx';
import { answeredOf, EXPERT, outcomeOf, REVIEW_ASSIGNMENT } from '../review-field/fixtures.ts';
import { ReviewDoubtfulField } from '../review-field/ReviewDoubtfulField.tsx';
import { Reviewer } from '../review-field/ReviewPanel.tsx';
import { FAILURE_TEXTS, REVIEW_TEXTS } from '../review-field/review-texts.ts';
import {
  CANDIDATES,
  COUNT_ID,
  done,
  ESCALATED_TO_HER,
  EscalationCore,
  HENRIK,
  HISTORY,
  refused,
  SPECIES_ID,
  WANDA,
} from './fixtures.ts';
import { FLOW_TEXTS } from '../review-field/flow-texts.ts';
import { CARD_TEXTS } from '../review-field/review-texts.ts';
import { ESCALATE_TEXTS, GIVE_BACK_TEXTS, SPECIALIST_TEXTS } from './texts.ts';

// Radix's select needs what jsdom lacks.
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

beforeEach(() => {
  for (const name of POINTER) {
    Object.defineProperty(Element.prototype, name, { value: () => false, configurable: true });
  }
  vi.stubGlobal('innerWidth', 1440);
  vi.stubGlobal('ResizeObserver', StillObserver);
  vi.stubGlobal('URL', {
    ...URL,
    createObjectURL: () => 'blob:test/1',
    revokeObjectURL: () => undefined,
  });
});

afterEach(() => {
  for (const name of POINTER) {
    Reflect.deleteProperty(Element.prototype, name);
  }
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

// A field that Henrik escalated to her.
const sentByHenrik = (): EscalationCore =>
  new EscalationCore([ESCALATED_TO_HER]).escalatedBy(SPECIES_ID, HISTORY);

function arrange(
  core: EscalationCore = new EscalationCore(),
  reviewer: Reviewer = Reviewer.Expert,
): EscalationCore {
  const routes = new RouteTable([
    {
      id: screenId('revisar'),
      group: ScreenGroup.MyWork,
      label: 'Revisar',
      icon: null,
      Screen: () => <ReviewDoubtfulField member={EXPERT} reviewer={reviewer} />,
    },
  ]);
  render(<ApplicationFrame routes={routes} api={core} />);
  return core;
}

const dialog = (): Promise<HTMLElement> =>
  screen.findByRole('dialog', { name: ESCALATE_TEXTS.title });

async function open(): Promise<void> {
  await userEvent.click(await screen.findByRole('button', { name: ESCALATE_TEXTS.open }));
  await dialog();
}

async function choose(name: RegExp): Promise<void> {
  const select = await screen.findByRole('combobox', { name: ESCALATE_TEXTS.holder });
  await waitFor(() => {
    expect(select).toBeEnabled();
  });
  await userEvent.click(select);
  await userEvent.click(await screen.findByRole('option', { name }));
}

async function write(words: string): Promise<void> {
  await userEvent.type(screen.getByRole('textbox', { name: ESCALATE_TEXTS.message }), words);
}

const send = (): HTMLElement => screen.getByRole('button', { name: ESCALATE_TEXTS.send });

describe('EscalateDialog', () => {
  it('escalates the field to the named person with her doubt and shows where it went', async () => {
    const core = arrange();
    await open();
    await choose(/^Henrik/u);
    await write('  La cola está tapada.  ');
    await userEvent.click(send());

    expect(
      await screen.findByText(/espera en el trabajo de Henrik, antes de sus otras dudas/u),
    ).toBeVisible();
    expect(core.inputs('/annotation/escalate_fields')).toEqual([
      {
        member: EXPERT,
        fields_of_a_sequence: [SPECIES_ID],
        doubt: { reason: null, text: 'La cola está tapada.' },
        holder: HENRIK,
      },
    ]);
  });

  it('names nobody with a holder of null', async () => {
    const core = arrange();
    await open();
    await choose(/^A nadie/u);
    await write('Solo se ve el lomo.');
    await userEvent.click(send());

    await waitFor(() => {
      expect(core.inputs('/annotation/escalate_fields')).toMatchObject([{ holder: null }]);
    });
  });

  it('waits for a person and for words before it sends', async () => {
    arrange();
    await open();
    expect(send()).toBeDisabled();
    await choose(/^Henrik/u);
    expect(send()).toBeDisabled();
    await write('   ');
    expect(send()).toBeDisabled();
    await write('duda');
    expect(send()).toBeEnabled();
  });

  it('escalates every doubtful field of the sequence when she asks', async () => {
    const core = arrange();
    await open();
    await userEvent.click(screen.getByRole('switch', { name: ESCALATE_TEXTS.others(1) }));
    await choose(/^Wanda/u);
    await write('¿Cuál es?');
    await userEvent.click(send());

    await waitFor(() => {
      expect(core.inputs('/annotation/escalate_fields')).toMatchObject([
        { fields_of_a_sequence: [SPECIES_ID, COUNT_ID], holder: WANDA },
      ]);
    });
  });

  it('records nothing when she closes the dialog', async () => {
    const core = arrange();
    await open();
    await choose(/^Henrik/u);
    await write('duda');
    await userEvent.click(screen.getByRole('button', { name: ESCALATE_TEXTS.cancel }));

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(core.inputs('/annotation/escalate_fields')).toEqual([]);
  });

  it('refuses a person who already answered and names who can receive the field', async () => {
    arrange(
      new EscalationCore().reply(
        '/annotation/list_refused_fields',
        done([{ field: SPECIES_ID, reason: 'AlreadyAnswered' }]),
      ),
    );
    await open();
    await choose(/^Henrik/u);
    await write('duda');

    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('Henrik ya lo respondió');
    expect(alert).toHaveTextContent('Pueden recibirlo: Wanda · especialista invitada.');
    expect(send()).toBeDisabled();
  });

  it('says that nobody can receive the field by name and keeps «A nadie»', async () => {
    const core = arrange(
      new EscalationCore().reply('/annotation/list_escalation_candidates', done([])),
    );
    await open();
    expect(await screen.findByText(ESCALATE_TEXTS.noCandidate(1, false))).toBeVisible();
    await choose(/^A nadie/u);
    await write('duda');
    await userEvent.click(send());

    await waitFor(() => {
      expect(core.inputs('/annotation/escalate_fields')).toMatchObject([{ holder: null }]);
    });
  });

  it('warns before a field goes back to its sender and sends it once she confirms', async () => {
    const core = arrange(sentByHenrik());
    await open();
    await choose(/^Henrik/u);
    await write('duda');
    await userEvent.click(send());

    expect(
      await screen.findByRole('dialog', { name: ESCALATE_TEXTS.senderTitle }),
    ).toHaveTextContent('La cola está tapada.');
    expect(core.inputs('/annotation/escalate_fields')).toEqual([]);
    await userEvent.click(screen.getByRole('button', { name: ESCALATE_TEXTS.sendAnyway }));
    await waitFor(() => {
      expect(core.inputs('/annotation/escalate_fields')).toHaveLength(1);
    });
  });

  it('sends nothing when it cannot read whether the field would go back', async () => {
    const core = arrange(sentByHenrik().reply('/annotation/list_escalation_history', refused(503)));
    await open();
    await choose(/^Henrik/u);
    await write('duda');
    await userEvent.click(send());

    expect(await screen.findByRole('alert')).toHaveTextContent(ESCALATE_TEXTS.failed);
    expect(core.inputs('/annotation/escalate_fields')).toEqual([]);
  });

  it('returns to the form when she prefers another person than the sender', async () => {
    const core = arrange(sentByHenrik());
    await open();
    await choose(/^Henrik/u);
    await write('duda');
    await userEvent.click(send());
    await userEvent.click(
      await screen.findByRole('button', { name: ESCALATE_TEXTS.chooseAnother }),
    );

    expect(await dialog()).toHaveTextContent(ESCALATE_TEXTS.holderPlaceholder);
    expect(core.inputs('/annotation/escalate_fields')).toEqual([]);
  });

  it.each([503, 507] as const)(
    'keeps her doubt and saves nothing when the store answers %i',
    async (status) => {
      arrange(new EscalationCore().reply('/annotation/escalate_fields', refused(status)));
      await open();
      await choose(/^Henrik/u);
      await write('La cola está tapada.');
      await userEvent.click(send());

      expect(await screen.findByText(ESCALATE_TEXTS.offline)).toBeVisible();
      expect(screen.getByRole('textbox', { name: ESCALATE_TEXTS.message })).toHaveValue(
        'La cola está tapada.',
      );
    },
  );

  it('says why she no longer holds the field and who does', async () => {
    arrange(new EscalationCore().reply('/annotation/escalate_fields', refused(409)));
    await open();
    await choose(/^Henrik/u);
    await write('duda');
    await userEvent.click(send());

    expect(await screen.findByRole('dialog', { name: ESCALATE_TEXTS.lostTitle })).toHaveTextContent(
      'Motivo: la coordinación te reemplazó.Ahora lo tiene Henrik.',
    );
  });

  it('goes back to the choice of person when the person can no longer receive it', async () => {
    const core = new EscalationCore().reply(
      '/annotation/escalate_fields',
      refused(409, 'RecipientCannotReceive'),
    );
    arrange(core);
    await open();
    await choose(/^Henrik/u);
    await write('duda');
    core.reply(
      '/annotation/list_refused_fields',
      done([{ field: SPECIES_ID, reason: 'PersonInactive' }]),
    );
    core.reply('/annotation/list_escalation_candidates', done([...CANDIDATES].slice(1)));
    await userEvent.click(send());

    expect(await screen.findByRole('alert')).toHaveTextContent('Henrik no está activa');
    // She left the candidates, and the select still says whom the refusal names.
    expect(screen.getByRole('combobox', { name: ESCALATE_TEXTS.holder })).toHaveTextContent(
      'Henrik',
    );
    expect(core.inputs('/annotation/get_field_holding')).toEqual([]);
  });

  it('names a field as lost even when the chosen person cannot receive it either', async () => {
    const core = arrange(new EscalationCore().reply('/annotation/escalate_fields', refused(409)));
    await open();
    await choose(/^Henrik/u);
    await write('duda');
    core.reply(
      '/annotation/list_refused_fields',
      done([{ field: SPECIES_ID, reason: 'NothingLeftToAnswer' }]),
    );
    await userEvent.click(send());

    expect(await screen.findByRole('dialog', { name: ESCALATE_TEXTS.lostTitle })).toBeVisible();
  });

  it('reads the next field when she closes the result without its button', async () => {
    const core = arrange();
    await open();
    await choose(/^Henrik/u);
    await write('duda');
    await userEvent.click(send());
    await screen.findByRole('dialog', { name: ESCALATE_TEXTS.doneTitle });
    const before = core.inputs('/annotation/get_next_doubtful_field').length;
    await userEvent.keyboard('{Escape}');

    await waitFor(() => {
      expect(core.inputs('/annotation/get_next_doubtful_field')).toHaveLength(before + 1);
    });
  });

  it.each([
    ['Open', 1],
    ['Final', 0],
  ] as const)('offers to escalate an answered field that is %s %i times', async (state, offers) => {
    arrange(
      new EscalationCore()
        .reply(
          '/annotation/get_answered_field',
          done(answeredOf(SPECIES_ID, { outcome: outcomeOf(SPECIES_ID, { state }) })),
        )
        // The offer after her answer comes from the lock, which the core gives no Final field.
        .reply(
          '/annotation/get_answer_lock',
          done({ locked: true, may_add_comment: true, may_escalate: offers === 1 }),
        ),
    );
    await userEvent.click(await screen.findByRole('button', { name: 'Tampoco sé' }));
    await userEvent.click(screen.getByRole('button', { name: /^Listo, siguiente/u }));
    await screen.findByText('Respuesta bloqueada', { exact: false });

    expect(screen.queryAllByRole('button', { name: ESCALATE_TEXTS.open })).toHaveLength(offers);
    expect(screen.queryByRole('button', { name: ESCALATE_TEXTS.chip })).not.toBeInTheDocument();
  });

  it('never reads a specialist’s assignments for an expert', async () => {
    const core = arrange(new EscalationCore([ESCALATED_TO_HER]));
    await screen.findByRole('button', { name: ESCALATE_TEXTS.open });

    expect(core.inputs('/annotation/list_review_assignments')).toEqual([]);
    expect(screen.queryByRole('button', { name: GIVE_BACK_TEXTS.act })).not.toBeInTheDocument();
  });

  it('reads the next field once she has seen where the escalated one went', async () => {
    const core = arrange();
    await open();
    await choose(/^Henrik/u);
    await write('duda');
    await userEvent.click(send());
    const before = core.inputs('/annotation/get_next_doubtful_field').length;
    await userEvent.click(await screen.findByRole('button', { name: ESCALATE_TEXTS.done }));

    await waitFor(() => {
      expect(core.inputs('/annotation/get_next_doubtful_field')).toHaveLength(before + 1);
    });
  });
});

describe('a dialog at work', () => {
  it('cannot be closed while the core records the escalation', async () => {
    arrange(new EscalationCore().stall('/annotation/escalate_fields', () => true));
    await open();
    await choose(/^Henrik/u);
    await write('duda');
    await userEvent.click(send());
    await userEvent.keyboard('{Escape}');

    expect(screen.getByRole('dialog', { name: ESCALATE_TEXTS.title })).toBeVisible();
    expect(screen.getByRole('button', { name: ESCALATE_TEXTS.cancel })).toBeDisabled();
  });
});

const theSwitch = (): HTMLElement => screen.getByRole('switch', { name: ESCALATE_TEXTS.others(1) });

describe('several fields at once', () => {
  it('escalates the fields that the person can take and names the one that stays', async () => {
    const core = arrange(new EscalationCore().refusing(HENRIK, COUNT_ID, 'AlreadyAnswered'));
    await open();
    await userEvent.click(theSwitch());
    await choose(/^Henrik/u);
    await write('duda');

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Cuántos: no se escala, porque Henrik ya lo respondió. Sigue contigo.',
    );
    await userEvent.click(send());
    await screen.findByRole('dialog', { name: ESCALATE_TEXTS.doneTitle });
    const both = { fields_of_a_sequence: [SPECIES_ID, COUNT_ID] };
    expect(core.inputs('/annotation/escalate_fields')).toMatchObject([both]);
    expect(core.inputs('/annotation/get_escalation_outcome')).toMatchObject([both]);
  });

  it('asks again who can take what when she turns the switch', async () => {
    arrange(
      new EscalationCore()
        .refusing(HENRIK, COUNT_ID, 'AlreadyAnswered')
        .refusing(WANDA, SPECIES_ID, 'AlreadyFlagged'),
    );
    await open();
    await choose(/^Henrik/u);
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    await userEvent.click(theSwitch());

    expect(await screen.findByRole('alert')).toHaveTextContent('Cuántos: no se escala');
    await userEvent.click(screen.getByRole('combobox', { name: ESCALATE_TEXTS.holder }));
    expect(await screen.findByRole('option', { name: /^Wanda/u })).toBeVisible();
  });

  it('says of both fields that nobody can receive them', async () => {
    arrange(new EscalationCore().reply('/annotation/list_escalation_candidates', done([])));
    await open();
    await userEvent.click(theSwitch());

    expect(await screen.findByText(ESCALATE_TEXTS.noCandidate(2, false))).toBeVisible();
  });

  it('offers no switch on a sequence with one doubtful field', async () => {
    arrange(new EscalationCore([ESCALATED_TO_HER]));
    await open();

    expect(screen.queryByRole('switch')).not.toBeInTheDocument();
  });

  it('warns about the one field that the chosen person sent her', async () => {
    arrange(new EscalationCore().escalatedBy(COUNT_ID, HISTORY));
    await open();
    await userEvent.click(theSwitch());
    await choose(/^Henrik/u);
    await write('duda');
    await userEvent.click(send());

    const warning = await screen.findByRole('dialog', { name: ESCALATE_TEXTS.senderTitle });
    expect(warning).toHaveTextContent('Henrik te asignó «Cuántos». Si sigues, vuelve');
    expect(warning).toHaveTextContent('Historia de «Cuántos»');
    expect(warning).not.toHaveTextContent('Especie');
    expect(screen.getByRole('button', { name: ESCALATE_TEXTS.chooseAnother })).toHaveFocus();
  });

  it('warns about every field that the chosen person sent her, with each history', async () => {
    arrange(new EscalationCore().escalatedBy(SPECIES_ID, HISTORY).escalatedBy(COUNT_ID, HISTORY));
    await open();
    await userEvent.click(theSwitch());
    await choose(/^Henrik/u);
    await write('duda');
    await userEvent.click(send());

    const warning = await screen.findByRole('dialog', { name: ESCALATE_TEXTS.senderTitle });
    expect(warning).toHaveTextContent('Henrik te asignó «Especie» y «Cuántos». Si sigues, vuelven');
    expect(warning).toHaveTextContent('Historia de «Especie»');
    expect(warning).toHaveTextContent('Historia de «Cuántos»');
    expect(warning).toHaveTextContent('Henrik → Greta · 2 oct 2025');
  });

  it('says nothing about both fields while the second one is still read', async () => {
    arrange(
      new EscalationCore()
        .refusing(HENRIK, SPECIES_ID, 'AlreadyAnswered')
        .refusing(WANDA, SPECIES_ID, 'AlreadyAnswered')
        .stall('/annotation/list_escalation_candidates', (input) =>
          input.fields_of_a_sequence.includes(COUNT_ID),
        ),
    );
    await open();
    await screen.findByText(ESCALATE_TEXTS.noCandidate(1, false));
    await userEvent.click(theSwitch());

    expect(screen.queryByText(/Ninguna otra experta/u)).not.toBeInTheDocument();
    expect(screen.getByText(ESCALATE_TEXTS.reading)).toBeVisible();
  });

  it('gives no warning about a field that stays with her anyway', async () => {
    const core = arrange(
      new EscalationCore()
        .escalatedBy(COUNT_ID, HISTORY)
        .refusing(HENRIK, COUNT_ID, 'AlreadyAnswered'),
    );
    await open();
    await userEvent.click(theSwitch());
    await choose(/^Henrik/u);
    await write('duda');
    await screen.findByRole('alert');
    await userEvent.click(send());

    await screen.findByRole('dialog', { name: ESCALATE_TEXTS.doneTitle });
    expect(core.inputs('/annotation/escalate_fields')).toHaveLength(1);
  });
});

describe('the warning of a field that goes back', () => {
  async function sendTo(name: RegExp): Promise<void> {
    await open();
    await choose(name);
    await write('duda');
    await userEvent.click(send());
  }

  it.each([
    ['came from another person', /^Wanda/u, HISTORY],
    ['is in her batch since an older escalation', /^Henrik/u, [{ ...HISTORY[0], holder: 'Nadia' }]],
  ])('stays away when the field %s', async (_case, name, history) => {
    const core = arrange(new EscalationCore().escalatedBy(SPECIES_ID, history as typeof HISTORY));
    await sendTo(name);

    await screen.findByRole('dialog', { name: ESCALATE_TEXTS.doneTitle });
    expect(core.inputs('/annotation/escalate_fields')).toHaveLength(1);
  });

  it('sends nothing when it cannot read who she is', async () => {
    const core = arrange(
      sentByHenrik().reply('/synchronisation/get_signed_in_person', refused(503)),
    );
    await sendTo(/^Henrik/u);

    expect(await screen.findByRole('alert')).toHaveTextContent(ESCALATE_TEXTS.failed);
    expect(core.inputs('/annotation/escalate_fields')).toEqual([]);
  });

  it('keeps the field and the sequence when she closes it', async () => {
    const core = arrange(sentByHenrik());
    await sendTo(/^Henrik/u);
    await screen.findByRole('dialog', { name: ESCALATE_TEXTS.senderTitle });
    const before = core.inputs('/annotation/get_next_doubtful_field').length;
    await userEvent.keyboard('{Escape}');

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(core.inputs('/annotation/get_next_doubtful_field')).toHaveLength(before);
    expect(core.inputs('/annotation/escalate_fields')).toEqual([]);
  });

  // She confirms the warning, and the core then refuses the escalation.
  async function confirm(core: EscalationCore): Promise<void> {
    arrange(core);
    await sendTo(/^Henrik/u);
    await screen.findByRole('dialog', { name: ESCALATE_TEXTS.senderTitle });
    // What the core says of the person changes between the warning and her confirmation.
    core.reply(
      '/annotation/list_refused_fields',
      done([{ field: SPECIES_ID, reason: 'PersonInactive' }]),
    );
    await userEvent.click(screen.getByRole('button', { name: ESCALATE_TEXTS.sendAnyway }));
  }

  it('returns to the form when the confirmed escalation saves nothing', async () => {
    await confirm(sentByHenrik().reply('/annotation/escalate_fields', refused(503)));

    expect(await dialog()).toHaveTextContent(ESCALATE_TEXTS.offline);
  });

  it('returns to the form when the person can no longer receive the confirmed field', async () => {
    await confirm(
      sentByHenrik().reply('/annotation/escalate_fields', refused(409, 'RecipientCannotReceive')),
    );

    const form = await dialog();
    await waitFor(() => {
      expect(form).toHaveTextContent('Henrik no está activa');
      expect(form).toHaveTextContent('Pueden recibirlo: Wanda');
    });
  });

  it('returns to the form when it cannot read who holds the confirmed field', async () => {
    await confirm(
      sentByHenrik()
        .reply('/annotation/escalate_fields', refused(409))
        .reply('/annotation/get_field_holding', refused(503)),
    );

    expect(await dialog()).toHaveTextContent(ESCALATE_TEXTS.failed);
  });
});

describe('a read or an act that fails', () => {
  async function escalate(): Promise<void> {
    await open();
    await choose(/^Henrik/u);
    await write('duda');
    await userEvent.click(send());
  }

  it('opens from the chip too', async () => {
    arrange();
    await userEvent.click(await screen.findByRole('button', { name: ESCALATE_TEXTS.chip }));

    expect(await dialog()).toBeVisible();
  });

  it('reads the candidates again on «Reintentar»', async () => {
    const core = arrange(
      new EscalationCore().reply('/annotation/list_escalation_candidates', refused(503)),
    );
    await open();
    await screen.findByRole('alert');
    core.reply('/annotation/list_escalation_candidates', done([...CANDIDATES]));
    await userEvent.click(screen.getByRole('button', { name: ESCALATE_TEXTS.retry }));

    await choose(/^Henrik/u);
  });

  it('says nothing about who can receive the field before the read ends', async () => {
    arrange(new EscalationCore().stall('/annotation/list_escalation_candidates', () => true));
    await open();

    expect(screen.getByText(ESCALATE_TEXTS.reading)).toBeVisible();
    expect(screen.queryByText(/Ninguna otra experta/u)).not.toBeInTheDocument();
  });

  it.each([
    [
      'refusal',
      'Henrik ya lo respondió',
      (core: EscalationCore) => core.refusing(HENRIK, SPECIES_ID, 'AlreadyAnswered'),
    ],
    [
      'failed read of the refusals',
      ESCALATE_TEXTS.refusalsUnread,
      (core: EscalationCore) => core.reply('/annotation/list_refused_fields', refused(503)),
    ],
  ])('shows a %s under its person and never under the next', async (_case, words, prepare) => {
    arrange(
      prepare(
        new EscalationCore()
          .reply('/annotation/list_escalation_candidates', done([...CANDIDATES]))
          .stall('/annotation/list_refused_fields', (input) => input.holder === WANDA),
      ),
    );
    await open();
    await choose(/^Henrik/u);
    expect(await screen.findByRole('alert')).toHaveTextContent(words);
    await choose(/^Wanda/u);

    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('says that nothing was saved, and forgets it once she chooses again', async () => {
    arrange(new EscalationCore().reply('/annotation/escalate_fields', refused(500)));
    await escalate();

    expect(await screen.findByRole('alert')).toHaveTextContent(ESCALATE_TEXTS.failed);
    await choose(/^Wanda/u);
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('says that it saved the escalation and could not read where it went', async () => {
    arrange(new EscalationCore().reply('/annotation/get_escalation_outcome', refused(503)));
    await escalate();

    expect(await screen.findByText(ESCALATE_TEXTS.doneUnread)).toBeVisible();
  });

  it('keeps the form when it cannot read who holds a lost field', async () => {
    arrange(
      new EscalationCore()
        .reply('/annotation/escalate_fields', refused(409))
        .reply('/annotation/get_field_holding', refused(503)),
    );
    await escalate();

    expect(await screen.findByRole('alert')).toHaveTextContent(ESCALATE_TEXTS.failed);
    expect(screen.getByRole('dialog', { name: ESCALATE_TEXTS.title })).toBeVisible();
  });

  it('offers no answer of her own once she has given it', async () => {
    arrange(new EscalationCore().reply('/annotation/list_escalation_candidates', done([])));
    await userEvent.click(await screen.findByRole('button', { name: 'Tampoco sé' }));
    await userEvent.click(screen.getByRole('button', { name: /^Listo, siguiente/u }));
    await screen.findByText('Respuesta bloqueada', { exact: false });
    await open();

    expect(await screen.findByText(ESCALATE_TEXTS.noCandidate(1, true))).toBeVisible();
  });
});

describe('a specialist', () => {
  const nameless = (): EscalationCore =>
    new EscalationCore([ESCALATED_TO_HER]).force('/annotation/get_observation_field', refused(403));

  it('reads why the field came to her while the core gives her no names', async () => {
    arrange(nameless(), Reviewer.Specialist);

    expect(await screen.findByText(SPECIALIST_TEXTS.from('Greta'))).toBeVisible();
    expect(screen.getByText(SPECIALIST_TEXTS.limit('30 nov 2025'))).toBeVisible();
  });

  it('reads the field again on «Reintentar», and saves with the key A', async () => {
    const core = arrange(nameless(), Reviewer.Specialist);
    await screen.findByText(SPECIALIST_TEXTS.unread);
    const before = core.inputs('/annotation/get_observation_field').length;
    await userEvent.click(screen.getByRole('button', { name: REVIEW_TEXTS.retry }));
    await waitFor(() => {
      expect(core.inputs('/annotation/get_observation_field')).toHaveLength(before + 1);
    });
    await userEvent.click(await screen.findByRole('button', { name: 'Tampoco sé' }));
    await userEvent.keyboard('a');

    await waitFor(() => {
      expect(core.received).toHaveLength(1);
    });
  });

  it('keeps the words of a read that failed for another reason than her role', async () => {
    arrange(
      new EscalationCore([ESCALATED_TO_HER]).force(
        '/annotation/get_observation_field',
        refused(503),
      ),
      Reviewer.Specialist,
    );

    expect(await screen.findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.unavailable);
    expect(screen.queryByText(SPECIALIST_TEXTS.unread)).not.toBeInTheDocument();
  });

  it('says that it could not read her time limit', async () => {
    arrange(
      new EscalationCore([ESCALATED_TO_HER]).reply(
        '/annotation/list_review_assignments',
        refused(503),
      ),
      Reviewer.Specialist,
    );

    expect(await screen.findByText(SPECIALIST_TEXTS.originUnread)).toBeVisible();
  });

  async function writeReason(words: string): Promise<HTMLElement> {
    await userEvent.type(
      await screen.findByRole('textbox', { name: GIVE_BACK_TEXTS.reason }),
      words,
    );
    return screen.getByRole('button', { name: GIVE_BACK_TEXTS.act });
  }

  it('gives nothing back for a reason of spaces', async () => {
    arrange(new EscalationCore([ESCALATED_TO_HER]), Reviewer.Specialist);

    expect(await writeReason('   ')).toBeDisabled();
  });

  it('sends one call for two presses while the first one runs', async () => {
    const core = arrange(
      new EscalationCore([ESCALATED_TO_HER]).stall('/annotation/give_back_field', () => true),
      Reviewer.Specialist,
    );
    await userEvent.dblClick(await writeReason('No se ve.'));

    expect(core.inputs('/annotation/give_back_field')).toHaveLength(1);
  });

  it.each([
    [503, GIVE_BACK_TEXTS.offline],
    [500, GIVE_BACK_TEXTS.failed],
  ] as const)('says why a %i gave nothing back, and lets her try again', async (status, words) => {
    const core = arrange(
      new EscalationCore([ESCALATED_TO_HER]).reply('/annotation/give_back_field', refused(status)),
      Reviewer.Specialist,
    );
    const give = await writeReason('No se ve.');
    await userEvent.click(give);

    expect(await screen.findByRole('alert')).toHaveTextContent(words);
    await userEvent.click(give);
    expect(core.inputs('/annotation/give_back_field')).toHaveLength(2);
  });

  it('asks for the next field once she gave one back', async () => {
    const core = arrange(new EscalationCore([ESCALATED_TO_HER]), Reviewer.Specialist);
    const give = await writeReason('No se ve.');
    const before = core.inputs('/annotation/get_next_doubtful_field').length;

    await userEvent.click(give);

    await waitFor(() => {
      expect(core.inputs('/annotation/get_next_doubtful_field')).toHaveLength(before + 1);
    });
  });

  it('shows her comment and the lock note although the core gives her no names', async () => {
    const core = arrange(nameless(), Reviewer.Specialist);
    await userEvent.click(await screen.findByRole('button', { name: FLOW_TEXTS.addComment }));
    await userEvent.type(screen.getByRole('textbox', { name: FLOW_TEXTS.commentLabel }), 'sombra');
    await userEvent.click(screen.getByRole('button', { name: CARD_TEXTS.unknown }));
    await userEvent.click(screen.getByRole('button', { name: /^Listo, siguiente/u }));

    expect(await screen.findByText(FLOW_TEXTS.yourComment('sombra'))).toBeVisible();
    expect(
      await screen.findByText(FLOW_TEXTS.lockedIn('el campo'), { exact: false }),
    ).toBeVisible();
    expect(core.inputs('/annotation/record_answer')[0]).toMatchObject({
      answer: { comment: 'sombra' },
    });
  });

  it('reads who sent the field and its time limit, and cannot escalate', async () => {
    arrange(new EscalationCore([ESCALATED_TO_HER]), Reviewer.Specialist);

    expect(await screen.findByText(SPECIALIST_TEXTS.from('Greta'))).toBeVisible();
    expect(screen.getByText(SPECIALIST_TEXTS.limit('30 nov 2025'))).toBeVisible();
    expect(screen.queryByRole('button', { name: ESCALATE_TEXTS.open })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: ESCALATE_TEXTS.chip })).not.toBeInTheDocument();
    expect(screen.getByText(SPECIALIST_TEXTS.pager(1, 2))).toBeVisible();
  });

  it('offers no give-back on a field of her batch', async () => {
    arrange(new EscalationCore(), Reviewer.Specialist);
    await screen.findByRole('button', { name: 'Tampoco sé' });

    expect(screen.queryByRole('button', { name: GIVE_BACK_TEXTS.act })).not.toBeInTheDocument();
  });

  it('offers no give-back once she has answered', async () => {
    arrange(new EscalationCore([ESCALATED_TO_HER]), Reviewer.Specialist);
    await userEvent.click(await screen.findByRole('button', { name: 'Tampoco sé' }));
    await userEvent.click(screen.getByRole('button', { name: /^Listo, siguiente/u }));

    await waitFor(() => {
      expect(screen.queryByRole('button', { name: GIVE_BACK_TEXTS.act })).not.toBeInTheDocument();
    });
  });

  it('gives a field back with her reason and reads the next one', async () => {
    const core = arrange(new EscalationCore([ESCALATED_TO_HER]), Reviewer.Specialist);
    const give = await screen.findByRole('button', { name: GIVE_BACK_TEXTS.act });
    expect(give).toBeDisabled();
    await userEvent.type(
      screen.getByRole('textbox', { name: GIVE_BACK_TEXTS.reason }),
      ' Solo se ve el lomo. ',
    );
    const before = core.inputs('/annotation/get_next_doubtful_field').length;
    await userEvent.click(give);

    await waitFor(() => {
      expect(core.inputs('/annotation/get_next_doubtful_field')).toHaveLength(before + 1);
    });
    expect(core.inputs('/annotation/give_back_field')).toEqual([
      { specialist: EXPERT, field_of_a_sequence: SPECIES_ID, reason: 'Solo se ve el lomo.' },
    ]);
  });

  it('keeps the field when the store cannot take it back', async () => {
    arrange(
      new EscalationCore([ESCALATED_TO_HER]).reply('/annotation/give_back_field', refused(507)),
      Reviewer.Specialist,
    );
    await userEvent.type(
      await screen.findByRole('textbox', { name: GIVE_BACK_TEXTS.reason }),
      'No se ve.',
    );
    await userEvent.click(screen.getByRole('button', { name: GIVE_BACK_TEXTS.act }));

    expect(await screen.findByText(GIVE_BACK_TEXTS.offline)).toBeVisible();
  });

  it('says that a field which is no longer hers was not given back', async () => {
    arrange(
      new EscalationCore([ESCALATED_TO_HER]).reply('/annotation/give_back_field', refused(409)),
      Reviewer.Specialist,
    );
    await userEvent.type(
      await screen.findByRole('textbox', { name: GIVE_BACK_TEXTS.reason }),
      'No se ve.',
    );
    await userEvent.click(screen.getByRole('button', { name: GIVE_BACK_TEXTS.act }));

    expect(await screen.findByText(GIVE_BACK_TEXTS.lost)).toBeVisible();
  });

  it('is not told that a field of her review batch was escalated to her', async () => {
    const batchRow = {
      assignment: REVIEW_ASSIGNMENT,
      assigned_by: 'Nadia',
      batch: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f6a0003',
      field: null,
      time_limit: '2025-11-30',
    };
    arrange(
      new EscalationCore().reply('/annotation/list_review_assignments', done([batchRow])),
      Reviewer.Specialist,
    );

    expect(await screen.findByText(SPECIALIST_TEXTS.limit('30 nov 2025'))).toBeVisible();
    expect(screen.queryByText(SPECIALIST_TEXTS.from('Nadia'))).not.toBeInTheDocument();
  });

  it('reads the conversation once she has answered, with no names', async () => {
    arrange(nameless(), Reviewer.Specialist);
    await userEvent.click(await screen.findByRole('button', { name: 'Tampoco sé' }));
    await userEvent.click(screen.getByRole('button', { name: /^Listo, siguiente/u }));
    await screen.findByText(CARD_TEXTS.saved(CARD_TEXTS.ownUnknown));
    const tab = screen.getByRole('radio', { name: 'Conversación' });
    await waitFor(() => {
      expect(tab).toBeEnabled();
    });
    await userEvent.click(tab);

    expect(screen.getByText(answeredOf(SPECIES_ID).conversation[0]?.text ?? '')).toBeVisible();
  });

  it('offers no give-back in words either on a field of her batch with no names', async () => {
    arrange(
      new EscalationCore().force('/annotation/get_observation_field', refused(403)),
      Reviewer.Specialist,
    );

    expect(await screen.findByText(SPECIALIST_TEXTS.unreadInBatch)).toBeVisible();
    expect(screen.queryByText(SPECIALIST_TEXTS.unread)).not.toBeInTheDocument();
  });

  it('can say «Tampoco sé» while the core gives her no names', async () => {
    const core = arrange(nameless(), Reviewer.Specialist);
    await userEvent.click(await screen.findByRole('button', { name: 'Tampoco sé' }));
    expect(screen.getByText(SPECIALIST_TEXTS.unread)).toBeVisible();
    await userEvent.click(screen.getByRole('button', { name: /^Listo, siguiente/u }));

    await waitFor(() => {
      expect(core.received).toMatchObject([{ field: SPECIES_ID, answer: { kind: 'unknown' } }]);
    });
  });
});
