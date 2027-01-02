import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

import { CallOutcome, type OperationPath } from '../../api/local-api.ts';
import { MEDIA, required } from '../annotate-sequence/fixtures.ts';
import { TEXTS } from '../annotate-sequence/texts.ts';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable, ScreenGroup } from '../../shell/routes.tsx';
import { renderWithAnswers } from '../../testing/render-with-answers.ts';
import {
  BLOCKING_RULE,
  COUNT,
  COUNT_FIELD,
  COUNT_OF_ZERO,
  COUNT_WARNING,
  doubtfulField,
  EXPERT,
  FINAL_PROGRESS,
  MAIN,
  OPEN_REVIEW,
  REVIEW_ASSIGNMENT,
  SPECIES,
  SPECIES_FIELD,
  STAGE_FIELD,
  type ReviewCore,
  reviewCore,
  SECOND,
  STAGE,
  under,
  VALUES,
  answeredOf,
  fieldOf,
} from './fixtures.ts';
import { ReviewDoubtfulField, type ReviewDoubtfulFieldProps } from './ReviewDoubtfulField.tsx';
import {
  ANSWER_FAILURE_TEXTS,
  CARD_TEXTS,
  END_REVIEW_TEXTS,
  REVIEW_TEXTS,
} from './review-texts.ts';

// Each medium's file is a few invented bytes; jsdom decodes no image, so any bytes serve.
const CONTENTS = Object.fromEntries(MEDIA.map((view) => [view.medium, 'AAEC']));

// Radix's select and slider need what jsdom lacks, as the canvas's own tests arrange.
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

function arrange(
  api: ReviewCore = reviewCore(CONTENTS),
  props: Partial<ReviewDoubtfulFieldProps> = {},
): ReviewCore {
  const routes = new RouteTable([
    {
      id: screenId('revisar'),
      group: ScreenGroup.MyWork,
      label: 'Revisar',
      icon: null,
      Screen: () => <ReviewDoubtfulField member={EXPERT} {...props} />,
    },
  ]);
  render(<ApplicationFrame routes={routes} api={api} />);
  return api;
}

function callsTo(core: ReviewCore, path: OperationPath): readonly { readonly input: unknown }[] {
  return core.calls.filter((call) => call.path === path);
}

const MAIN_FIELD = { name: 'Campo con duda: especie' } as const;

const shown = (): Promise<HTMLElement> => screen.findByRole('region', MAIN_FIELD);

// Chooses a species by its row in the list that the search shows.
async function choose(name: RegExp): Promise<void> {
  await userEvent.click(await screen.findByRole('radio', { name }));
}

const done = (): HTMLElement => screen.getByRole('button', { name: /^Listo, siguiente/u });

// Answers the main field with margay and waits for the reveal.
async function answerMargay(core: ReviewCore): Promise<void> {
  await shown();
  await choose(/margay/u);
  await userEvent.click(done());
  await screen.findByText(/Tu respuesta quedó guardada/u);
  expect(core.received).toHaveLength(1);
}

// With four runs to a processor, the file's first opening of the canvas took longer than 1 s, and a
// wait then had 1 s. One opening before the tests pays that cost without a timed wait, and the later
// openings take well under 1 s (rule 12 of docs/testing.md, D-1119).
beforeAll(async () => {
  await renderWithAnswers(() => {
    arrange();
  });
  // The query also pays the first look by role and name, and it fails here if the opening ends
  // before the field is on screen.
  screen.getByRole('region', MAIN_FIELD);
  // vitest.setup.ts unmounts only after each test, and the first test would read a canvas left here
  // as its own.
  cleanup();
  expect(document.body).toBeEmptyDOMElement();
});

describe('the field that waits for her, blind (UC-16 steps 1 and 2)', () => {
  it('asks for her next field and shows why it is here, who flagged it and what it needs', async () => {
    const core = arrange();
    const card = await shown();
    expect(callsTo(core, '/annotation/get_next_doubtful_field')[0]?.input).toEqual({
      member: EXPERT,
      assignment: null,
      local_media_only: false,
    });
    expect(screen.getByText('Marcado con una duda por Marta Quispe en Especie.')).toBeVisible();
    expect(within(card).getByText('Marcado por Marta Quispe')).toBeVisible();
    expect(
      within(card).getByText(
        'Con 2 respuestas más que coincidan, el campo queda Final: una de experta o especialista y una de anotadora, o dos de expertas o especialistas. El valor no se nombra.',
      ),
    ).toBeVisible();
  });

  it('hides the doubt, the proposals, the earlier answers and the conversation, and reads none', async () => {
    const core = arrange();
    await shown();
    expect(screen.getByText(CARD_TEXTS.hiddenUntilAnswer)).toBeVisible();
    expect(screen.queryByText(CARD_TEXTS.earlierTitle)).toBeNull();
    // Frame 50:1784 draws the tab, out of reach, before her answer.
    expect(screen.getByRole('radio', { name: REVIEW_TEXTS.tabConversation })).toBeDisabled();
    expect(screen.getByRole('radio', { name: REVIEW_TEXTS.tabLabel })).toBeEnabled();
    expect(callsTo(core, '/annotation/get_answered_field')).toHaveLength(0);
  });

  it('puts the batch, her place and what is left in the top bar', async () => {
    arrange();
    await shown();
    await waitFor(() => {
      expect(screen.getByText('Lote MPC25-1003-5b02')).toBeVisible();
    });
    expect(screen.getByText('Revisión · 12 de 62 dudas')).toBeVisible();
    // 62 fields, none answered before this session and 3 escalated, so 59 are left.
    expect(screen.getAllByText('59 dudas por responder').length).toBeGreaterThan(0);
  });

  it('leaves the focus where it is when the first field shows', async () => {
    arrange();
    await shown();

    expect(screen.getByRole('region', { name: REVIEW_TEXTS.screenLabel })).not.toHaveFocus();
  });

  it('shows the crumbs without the count while the count is on its way', async () => {
    const core = reviewCore(CONTENTS);
    const release = core.hold('/annotation/get_review_progress');
    arrange(core);
    await shown();

    await waitFor(() => {
      expect(screen.getByText('Lote MPC25-1003-5b02')).toBeVisible();
    });
    expect(screen.getByText('Revisión · 12 de 62 dudas')).toBeVisible();
    expect(screen.queryByText(/dudas por responder/u)).toBeNull();
    release();
    expect(await screen.findByText('59 dudas por responder')).toBeVisible();
  });

  it('puts the count under the title in a narrow window', async () => {
    vi.stubGlobal('innerWidth', 640);
    arrange();
    await shown();

    const detail = await screen.findByText('59 dudas por responder');
    expect(detail).toHaveClass('top-bar__detail');
    expect(screen.getByText('Revisión · 12 de 62 dudas')).toHaveClass('top-bar__name');
  });

  it('counts what is left again for the next field, and shows no count while it reads', async () => {
    const core = arrange();
    await answerMargay(core);
    await waitFor(() => {
      expect(screen.getAllByText('59 dudas por responder').length).toBeGreaterThan(0);
    });
    const release = core.hold('/annotation/get_review_progress');
    await userEvent.click(done());
    await waitFor(() => {
      expect(screen.getByText('Revisión · 13 de 62 dudas')).toBeVisible();
    });

    // The count of the field she left must not stand for the new one.
    expect(screen.queryByText(/dudas por responder/u)).toBeNull();
    release();
    // 62 fields, 1 answered and 3 escalated leave 58, and one paw of the twenty is behind her.
    expect(await screen.findByText('58 dudas por responder')).toBeVisible();
    expect(document.querySelectorAll('.annotate-progress__paw--done')).toHaveLength(1);
  });

  it('drops the code of the earlier assignment while the next field is read', async () => {
    const elsewhere = { ...SECOND, assignment: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f6a0099' };
    const core = arrange(reviewCore(CONTENTS, [MAIN, elsewhere]));
    await answerMargay(core);
    await waitFor(() => {
      expect(screen.getByText('Lote MPC25-1003-5b02')).toBeVisible();
    });
    core.hold('/annotation/get_assignment');

    await userEvent.click(done());

    await waitFor(() => {
      expect(screen.getByText('Revisión · 13 de 62 dudas')).toBeVisible();
    });
    expect(screen.queryByText('Lote MPC25-1003-5b02')).toBeNull();
  });

  it('says why a field with another reason is here', async () => {
    const field = doubtfulField('0190f2a4-7c3e-7d1a-9b2c-3d4e5f6c0090', undefined, {
      reasons: ['random check'],
      flagged_by: null,
      answers_needed: [],
      state: 'Final',
    });
    arrange(reviewCore(CONTENTS, [under(9, 5, field)]));
    await shown();
    expect(
      screen.getByText(
        'Comprobación al azar: el campo ya es Final y PACHA lo elige para comprobarlo.',
      ),
    ).toBeVisible();
    expect(screen.getByText(/El campo ya es Final. Tu respuesta lo comprueba./u)).toBeVisible();
  });

  it('finds a species by its name or its scientific name', async () => {
    arrange();
    await shown();
    await userEvent.type(screen.getByRole('searchbox', { name: CARD_TEXTS.searchLabel }), 'wiedii');
    expect(await screen.findByRole('radio', { name: /margay/u })).toBeVisible();
    expect(screen.queryByRole('radio', { name: /tigrillo/u })).toBeNull();
    await userEvent.clear(screen.getByRole('searchbox'));
    await userEvent.type(screen.getByRole('searchbox'), 'zzz');
    expect(await screen.findByText(CARD_TEXTS.noResults)).toBeVisible();
  });

  it('shows a core that does not answer, and reads again', async () => {
    const core = arrange(
      reviewCore(CONTENTS).force('/annotation/get_next_doubtful_field', {
        outcome: CallOutcome.CoreUnavailable,
      }),
    );
    expect(
      await screen.findByText('PACHA todavía no responde. Vuelve a intentarlo en un momento.'),
    ).toBeVisible();
    // With no field, the top bar has no assignment to read.
    expect(callsTo(core, '/annotation/get_assignment')).toHaveLength(0);
    expect(callsTo(core, '/annotation/get_review_progress')).toHaveLength(0);
    await userEvent.click(screen.getByRole('button', { name: REVIEW_TEXTS.retry }));
    await waitFor(() => {
      expect(callsTo(core, '/annotation/get_next_doubtful_field')).toHaveLength(2);
    });
  });

  it('treats a sequence with no doubtful field as nothing left, and draws no field', async () => {
    arrange(
      reviewCore(CONTENTS).force('/annotation/get_next_doubtful_field', {
        outcome: CallOutcome.Done,
        answer: { ...MAIN, fields: [] },
      }),
    );

    expect(await screen.findByText(REVIEW_TEXTS.nothingLeft)).toBeVisible();
    expect(screen.queryByRole('region', { name: 'Campo con duda: especie' })).toBeNull();
  });

  it('says that a closed assignment is closed', async () => {
    arrange(
      reviewCore(CONTENTS).force('/annotation/get_next_doubtful_field', {
        outcome: CallOutcome.Refused,
        refusal: { status: 409, body: { exception: 'AssignmentNoLongerOpen' } },
      }),
    );
    expect(await screen.findByText('Tu asignación de revisión ya no está abierta.')).toBeVisible();
  });
});

describe('the reads that the screen waits for', () => {
  it('shows the reading state at once when she reads again, and drops the failure', async () => {
    const core = arrange(
      reviewCore(CONTENTS).force('/annotation/get_next_doubtful_field', {
        outcome: CallOutcome.CoreUnavailable,
      }),
    );
    expect(
      await screen.findByText('PACHA todavía no responde. Vuelve a intentarlo en un momento.'),
    ).toBeVisible();
    core.hold('/annotation/get_next_doubtful_field');

    await userEvent.click(screen.getByRole('button', { name: REVIEW_TEXTS.retry }));

    expect(await screen.findByText(REVIEW_TEXTS.loading)).toBeVisible();
    expect(
      screen.queryByText('PACHA todavía no responde. Vuelve a intentarlo en un momento.'),
    ).toBeNull();
  });

  it('says that it reads the field while the names are on their way', async () => {
    const core = reviewCore(CONTENTS);
    const release = core.hold('/annotation/get_observation_field');
    arrange(core);

    expect(await screen.findByText(REVIEW_TEXTS.loadingField)).toBeVisible();
    // Nothing can be saved before the field has a name to check against.
    expect(screen.queryByRole('button', { name: /^Listo, siguiente/u })).toBeNull();
    release();
    await shown();
    expect(done()).toBeVisible();
    expect(screen.queryByText(REVIEW_TEXTS.loadingField)).toBeNull();
  });

  it('says why the names cannot be read, and reads them again', async () => {
    const core = arrange(
      reviewCore(CONTENTS).force('/annotation/get_observation_field', {
        outcome: CallOutcome.CoreUnavailable,
      }),
    );
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('PACHA no pudo leer los valores de este campo.');
    expect(screen.queryByText(REVIEW_TEXTS.loadingField)).toBeNull();

    await userEvent.click(screen.getByRole('button', { name: REVIEW_TEXTS.retry }));

    await waitFor(() => {
      expect(callsTo(core, '/annotation/get_observation_field')).toHaveLength(2);
    });
  });
});

describe('her answer and what follows (UC-16 steps 3 and 4)', () => {
  it('checks the rules, saves the value, then reads the earlier answers, in that order', async () => {
    const core = arrange();
    await answerMargay(core);
    const order = core.calls
      .map((call) => call.path)
      .filter((path) =>
        [
          '/annotation/list_broken_consistency_rules',
          '/annotation/record_answer',
          '/annotation/get_answered_field',
        ].includes(path),
      );
    expect(order).toEqual([
      '/annotation/list_broken_consistency_rules',
      '/annotation/record_answer',
      '/annotation/get_answered_field',
    ]);
    const field = fieldOf(MAIN).field;
    expect(core.received).toEqual([
      {
        field,
        answer: {
          kind: 'value',
          value: VALUES.margay,
          count: null,
          rank: null,
          comment: null,
          tracks: [],
        },
      },
    ]);
    expect(callsTo(core, '/annotation/record_answer')[0]?.input).toMatchObject({ member: EXPERT });
  });

  it('shows the saved answer, the doubt, the earlier answers and the model proposal', async () => {
    const core = arrange();
    await answerMargay(core);
    expect(
      screen.getByText('Tu respuesta quedó guardada: Leopardus wiedii · margay'),
    ).toBeVisible();
    expect(
      screen.getByText(
        /Duda de Marta Quispe en Especie: «¿tigrillo o margay\? La cola se ve larga»/u,
      ),
    ).toBeVisible();
    const rows = within(screen.getByRole('list', { name: CARD_TEXTS.earlierRows }));
    const flagged = rows.getByText('Marta Quispe').closest('li');
    expect(flagged).not.toBeNull();
    expect(within(flagged as HTMLElement).getByText(CARD_TEXTS.rowDoubt)).toBeVisible();
    const vote = rows.getByText('Gabriel R.').closest('li') as HTMLElement;
    expect(within(vote).getByText(CARD_TEXTS.rowVote)).toBeVisible();
    expect(within(vote).getByText('«La cola es corta.»')).toBeVisible();
    const model = rows.getByText(CARD_TEXTS.model).closest('li') as HTMLElement;
    expect(
      within(model).getByText(/Leopardus pardalis · tigrillo 54 % · umbral del detector 0,2/u),
    ).toBeVisible();
    expect(within(model).getByText(CARD_TEXTS.rowProposal)).toBeVisible();
    expect(within(model).queryByText(CARD_TEXTS.rowVote)).toBeNull();
    // A model has an icon and no comment, and a person has an avatar.
    expect(model.querySelector('.review-row__model')).not.toBeNull();
    expect(model.querySelector('.avatar')).toBeNull();
    expect(model.querySelector('.review-row__comment')).toBeNull();
    expect(vote.querySelector('.avatar')).not.toBeNull();
    expect(vote.querySelector('.review-row__model')).toBeNull();
  });

  it('says that nobody else answered when the field has no earlier answer and no proposal', async () => {
    const field = fieldOf(MAIN).field;
    const core = reviewCore(CONTENTS).force('/annotation/get_answered_field', {
      outcome: CallOutcome.Done,
      answer: answeredOf(field, { earlier_answers: [], proposals: [] }),
    });
    arrange(core);
    await answerMargay(core);

    expect(screen.getByText(CARD_TEXTS.earlierNone)).toBeVisible();
    expect(screen.queryByRole('list', { name: CARD_TEXTS.earlierRows })).toBeNull();
  });

  it('shows her answer as the core saved it, in the note and in the locked card', async () => {
    const field = fieldOf(MAIN).field;
    const view = answeredOf(field);
    const core = reviewCore(CONTENTS).force('/annotation/get_answered_field', {
      outcome: CallOutcome.Done,
      answer: {
        ...view,
        outcome: { ...view.outcome, answer: { ...view.outcome.answer, value: VALUES.tigrillo } },
      },
    });
    arrange(core);
    await answerMargay(core);

    expect(
      screen.getByText('Tu respuesta quedó guardada: Leopardus pardalis · tigrillo'),
    ).toBeVisible();
    const locked = screen.getByRole('region', { name: CARD_TEXTS.yourAnswerTitle });
    expect(within(locked).getByText('Leopardus pardalis · tigrillo')).toBeVisible();
  });

  it('shows her own choice in the locked card when neither read answers', async () => {
    const core = arrange(
      reviewCore(CONTENTS)
        .force('/annotation/get_answered_field', { outcome: CallOutcome.CoreUnavailable })
        .force('/annotation/get_field_outcome', { outcome: CallOutcome.CoreUnavailable }),
    );
    await answerMargay(core);

    const locked = screen.getByRole('region', { name: CARD_TEXTS.yourAnswerTitle });
    expect(within(locked).getByText('Leopardus wiedii · margay')).toBeVisible();
  });

  it('says that nobody wrote in the field when its conversation is empty', async () => {
    const field = fieldOf(MAIN).field;
    const core = reviewCore(CONTENTS).force('/annotation/get_answered_field', {
      outcome: CallOutcome.Done,
      answer: answeredOf(field, { conversation: [] }),
    });
    arrange(core);
    await answerMargay(core);

    await userEvent.click(screen.getByRole('radio', { name: REVIEW_TEXTS.tabConversation }));

    expect(screen.getByText(CARD_TEXTS.conversationNone)).toBeVisible();
    // The tab links to the screen that holds the sequence's whole conversation (UC-45).
    expect(screen.getByRole('link', { name: CARD_TEXTS.conversationOpen })).toHaveAttribute(
      'href',
      `#/conversaciones/${MAIN.sequence}`,
    );
  });

  it('marks a message that waits to be sent or is addressed to her, and words one with no text', async () => {
    const field = fieldOf(MAIN).field;
    const view = answeredOf(field);
    const base = required(view.conversation[0]);
    const core = reviewCore(CONTENTS).force('/annotation/get_answered_field', {
      outcome: CallOutcome.Done,
      answer: {
        ...view,
        conversation: [
          { ...base, author: 'Ana', text: 'Ya voy.', waiting_to_be_sent: true },
          { ...base, author: 'Beto', text: 'Mira la foto 2.', addressed_to_me: true },
          { ...base, author: 'Carla', text: null, text_erased: false },
          { ...base, author: 'Dora', text: 'Sin marcas.' },
        ],
      },
    });
    arrange(core);
    await answerMargay(core);
    await userEvent.click(screen.getByRole('radio', { name: REVIEW_TEXTS.tabConversation }));

    const row = (text: string): HTMLElement => screen.getByText(text).closest('li') as HTMLElement;
    expect(within(row('Ya voy.')).getByText(CARD_TEXTS.messageWaiting)).toBeVisible();
    expect(within(row('Ya voy.')).queryByText(CARD_TEXTS.messageToYou)).toBeNull();
    expect(within(row('Mira la foto 2.')).getByText(CARD_TEXTS.messageToYou)).toBeVisible();
    expect(within(row('Mira la foto 2.')).queryByText(CARD_TEXTS.messageWaiting)).toBeNull();
    expect(within(row('Sin marcas.')).queryByText(CARD_TEXTS.messageWaiting)).toBeNull();
    expect(within(row('Sin marcas.')).queryByText(CARD_TEXTS.messageToYou)).toBeNull();
    expect(screen.getByText(CARD_TEXTS.messageErased)).toBeVisible();
    expect(screen.queryByText('null')).toBeNull();
  });

  it('names the consensus rule: the value ahead, its lead and the answers still needed', async () => {
    const core = arrange();
    await answerMargay(core);
    const card = screen.getByRole('region', { name: CARD_TEXTS.outcomeTitle });
    expect(within(card).getByText(CARD_TEXTS.method)).toBeVisible();
    expect(
      within(card).getByText(
        'Va adelante Leopardus wiedii · margay con 3,48 puntos. El siguiente, Leopardus pardalis · tigrillo, suma 1,39. La ventaja es de 2,09 puntos y la regla pide 2,94.',
      ),
    ).toBeVisible();
    expect(
      within(card).getByText(
        'Con al menos 1 respuesta más que coincidan con Leopardus wiedii · margay, el campo queda Final: una de experta o especialista, o dos de anotadoras.',
      ),
    ).toBeVisible();
    expect(within(card).getByText(CARD_TEXTS.inQueue)).toBeVisible();
  });

  it('locks her answer: no list, a note, and a tab that shows the conversation', async () => {
    const core = arrange();
    await answerMargay(core);
    expect(screen.queryByRole('radio', { name: /margay/u })).toBeNull();
    expect(screen.getByText(CARD_TEXTS.locked)).toBeVisible();
    await userEvent.click(screen.getByRole('radio', { name: REVIEW_TEXTS.tabConversation }));
    expect(
      screen.getByText('Parece un tigrillo, pero podría ser un margay; la cola se ve larga.'),
    ).toBeVisible();
    expect(screen.getByRole('radio', { name: REVIEW_TEXTS.tabConversation })).toBeChecked();
    expect(screen.getByRole('radio', { name: REVIEW_TEXTS.tabLabel })).not.toBeChecked();
  });

  it('moves to the next field when she presses the same button again', async () => {
    const core = arrange();
    await answerMargay(core);
    await userEvent.click(done());
    await waitFor(() => {
      expect(screen.getByText('Revisión · 13 de 62 dudas')).toBeVisible();
    });
    expect(callsTo(core, '/annotation/get_next_doubtful_field')).toHaveLength(2);
    expect(screen.getByText(CARD_TEXTS.hiddenUntilAnswer)).toBeVisible();
  });

  it('opens the conversation tab and drops what the field still needed once she answered', async () => {
    const core = arrange();
    const card = await shown();
    expect(within(card).getByText(/El valor no se nombra\./u)).toBeVisible();

    await answerMargay(core);

    expect(screen.getByRole('radio', { name: REVIEW_TEXTS.tabConversation })).toBeEnabled();
    // Frame 235:16388 draws the card of the field with the doubt's quote and no sentence of the
    // answers still needed, since the outcome card says it with the value named.
    const after = screen.getByRole('region', { name: 'Campo con duda: especie' });
    expect(within(after).queryByText(/El valor no se nombra\./u)).toBeNull();
    expect(within(after).queryByText(/respuestas más que coincidan/u)).toBeNull();
    expect(within(after).getByText('«¿tigrillo o margay? La cola se ve larga»')).toBeVisible();
  });

  it('gives the screen the focus once the next field shows, since the button that she pressed left', async () => {
    const core = arrange();
    await answerMargay(core);
    await userEvent.click(done());
    await waitFor(() => {
      expect(screen.getByText('Revisión · 13 de 62 dudas')).toBeVisible();
    });

    expect(screen.getByRole('region', { name: REVIEW_TEXTS.screenLabel })).toHaveFocus();
  });

  it('saves once and keeps the answers on screen when she double-clicks the button', async () => {
    const core = arrange();
    await shown();
    await choose(/margay/u);
    await userEvent.dblClick(done());
    await screen.findByText(/Tu respuesta quedó guardada/u);
    expect(core.received).toHaveLength(1);
    // The second click must not move on before she has read what the answer revealed.
    expect(callsTo(core, '/annotation/get_next_doubtful_field')).toHaveLength(1);
    expect(screen.getByText('Revisión · 12 de 62 dudas')).toBeVisible();
  });

  it('saves a letter key press once, as the button does', async () => {
    const core = arrange();
    await shown();
    await choose(/margay/u);
    await userEvent.keyboard('a');
    await screen.findByText(/Tu respuesta quedó guardada/u);
    expect(core.received).toHaveLength(1);
  });

  it('asks for a value when she saves with none, and saves nothing', async () => {
    const core = arrange();
    await shown();
    await userEvent.click(done());
    expect(
      await screen.findByText(
        'Falta responder Especie. Elige un valor o «Tampoco sé»: todavía no se guardó nada.',
      ),
    ).toBeVisible();
    expect(callsTo(core, '/annotation/record_answer')).toHaveLength(0);
  });

  it('presses «Tampoco sé» on and off', async () => {
    arrange();
    await shown();
    const chip = screen.getByRole('button', { name: CARD_TEXTS.unknown });

    await userEvent.click(chip);
    expect(chip).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByText('Especie', { selector: '.annotate-footer__answered' })).toBeVisible();

    await userEvent.click(chip);
    expect(chip).toHaveAttribute('aria-pressed', 'false');
    expect(screen.getByText('Falta: Especie')).toBeVisible();
  });

  it('saves «Tampoco sé» as an unknown with no value (V2)', async () => {
    const core = arrange();
    await shown();
    await userEvent.click(screen.getByRole('button', { name: CARD_TEXTS.unknown }));
    await userEvent.click(done());
    await screen.findByText(/Tu respuesta quedó guardada/u);
    expect(core.received[0]?.answer).toMatchObject({ kind: 'unknown', value: null, count: null });
  });

  it('takes a count in a number field and saves it without a value', async () => {
    const core = arrange(
      reviewCore(CONTENTS, [
        under(3, 4, doubtfulField('0190f2a4-7c3e-7d1a-9b2c-3d4e5f6c0003', COUNT_FIELD)),
      ]),
    );
    expect(COUNT.range).not.toBeNull();
    const box = await screen.findByRole('spinbutton', { name: 'Cuántos (animales)' });
    expect(box).toHaveAttribute('min', '1');
    expect(box).toHaveAttribute('max', '99');
    expect(box).toHaveAccessibleDescription('Entre 1 y 99');
    await userEvent.type(box, '2');
    // The number sits in its own box, so the amber box of a chosen value stays out.
    expect(screen.queryByText('2', { selector: '.review-chosen span' })).toBeNull();
    await userEvent.click(done());
    await screen.findByText(/Tu respuesta quedó guardada/u);
    expect(core.received[0]?.answer).toMatchObject({ kind: 'value', value: null, count: 2 });
  });
});

describe('a rule that her answer breaks (UC-16 E5)', () => {
  it('blocks the save on an error and saves nothing', async () => {
    const core = arrange(
      reviewCore(CONTENTS).force('/annotation/list_broken_consistency_rules', {
        outcome: CallOutcome.Done,
        answer: [BLOCKING_RULE],
      }),
    );
    await shown();
    await choose(/margay/u);
    await userEvent.click(done());
    // A rule that the screen has no words for still names the field that it broke on.
    expect(
      await screen.findByText(
        'Tu respuesta rompe una regla de PACHA en «Especie». Todavía no se guardó nada.',
      ),
    ).toBeVisible();
    expect(callsTo(core, '/annotation/record_answer')).toHaveLength(0);
  });

  it('names the rule of a count of zero and the field, and saves nothing (UC-16 E5.1)', async () => {
    const core = arrange(
      reviewCore(CONTENTS, [
        under(3, 4, doubtfulField('0190f2a4-7c3e-7d1a-9b2c-3d4e5f6c0003', COUNT_FIELD)),
      ]).force('/annotation/list_broken_consistency_rules', {
        outcome: CallOutcome.Done,
        answer: [COUNT_OF_ZERO],
      }),
    );
    await userEvent.type(await screen.findByRole('spinbutton'), '0');
    await userEvent.click(done());

    expect(
      await screen.findByText(
        'Tu respuesta rompe la regla «un animal con cuenta cero» en «Cuántos»: la cuenta no puede ser cero. Todavía no se guardó nada.',
      ),
    ).toBeVisible();
    expect(callsTo(core, '/annotation/list_broken_consistency_rules')[0]?.input).toMatchObject({
      answer: { kind: 'value', value: null, count: 0 },
    });
    expect(callsTo(core, '/annotation/record_answer')).toHaveLength(0);
  });

  it('asks for a second look at a count above the tracks, and saves the count if she keeps it', async () => {
    const core = arrange(
      reviewCore(CONTENTS, [
        under(3, 4, doubtfulField('0190f2a4-7c3e-7d1a-9b2c-3d4e5f6c0003', COUNT_FIELD)),
      ]).force('/annotation/list_broken_consistency_rules', {
        outcome: CallOutcome.Done,
        answer: [COUNT_WARNING],
      }),
    );
    await userEvent.type(await screen.findByRole('spinbutton'), '2');
    await userEvent.click(done());
    const dialog = await screen.findByRole('dialog', { name: 'Mira otra vez la cuenta' });
    expect(
      within(dialog).getByText(/Subiste la cuenta a 2, y la secuencia tiene 1 pista\./u),
    ).toBeVisible();
    expect(callsTo(core, '/annotation/record_answer')).toHaveLength(0);
    await userEvent.click(within(dialog).getByRole('button', { name: 'Guardar con 2' }));
    await screen.findByText(/Tu respuesta quedó guardada/u);
    expect(core.received).toHaveLength(1);
  });

  it('goes back to the answer when she reviews the count, and saves nothing', async () => {
    const core = arrange(
      reviewCore(CONTENTS).force('/annotation/list_broken_consistency_rules', {
        outcome: CallOutcome.Done,
        answer: [COUNT_WARNING],
      }),
    );
    await shown();
    await choose(/margay/u);
    await userEvent.click(done());
    const dialog = await screen.findByRole('dialog', { name: 'Mira otra vez tu respuesta' });
    await userEvent.click(within(dialog).getByRole('button', { name: 'Revisar la respuesta' }));
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).toBeNull();
    });
    expect(callsTo(core, '/annotation/record_answer')).toHaveLength(0);
    expect(screen.getByRole('searchbox', { name: CARD_TEXTS.searchLabel })).toHaveValue(
      'Leopardus wiedii · margay',
    );
  });

  it('saves nothing when the check cannot run', async () => {
    const core = arrange(
      reviewCore(CONTENTS).force('/annotation/list_broken_consistency_rules', {
        outcome: CallOutcome.Refused,
        refusal: { status: 503, body: { exception: 'CoreStarting' } } as never,
      }),
    );
    await shown();
    await choose(/margay/u);
    await userEvent.click(done());
    expect(
      await screen.findByText(/No se pudo revisar tu respuesta, y todavía no se guardó nada\./u),
    ).toBeVisible();
    expect(callsTo(core, '/annotation/record_answer')).toHaveLength(0);
  });
});

describe('an answer that does not save or a read that fails after it', () => {
  it('turns the search box off while the answer saves', async () => {
    const core = arrange();
    await shown();
    await choose(/margay/u);
    const release = core.hold('/annotation/record_answer');

    await userEvent.click(done());

    expect(screen.getByRole('searchbox', { name: CARD_TEXTS.searchLabel })).toBeDisabled();
    expect(done()).toHaveAttribute('aria-busy', 'true');
    release();
    await screen.findByText(/Tu respuesta quedó guardada/u);
  });

  it('says why a refused answer did not save, and keeps her choice', async () => {
    arrange(
      reviewCore(CONTENTS).force('/annotation/record_answer', {
        outcome: CallOutcome.Refused,
        refusal: { status: 409, body: { exception: 'AnswerLocked' } },
      }),
    );
    await shown();
    await choose(/margay/u);
    await userEvent.click(done());
    expect(
      await screen.findByText(
        'No se guardó tu respuesta. Tu respuesta en este campo ya está bloqueada.',
      ),
    ).toBeVisible();
    expect(screen.getByRole('searchbox', { name: CARD_TEXTS.searchLabel })).toHaveValue(
      'Leopardus wiedii · margay',
    );
  });

  it('says that saving needs the connection when the cloud store is refused', async () => {
    arrange(
      reviewCore(CONTENTS).force('/annotation/record_answer', {
        outcome: CallOutcome.Refused,
        refusal: { status: 507, body: { exception: 'CloudNeeded', store: 'Full' } } as never,
      }),
    );
    await shown();
    await choose(/margay/u);
    await userEvent.click(done());
    expect(
      await screen.findByText(new RegExp(ANSWER_FAILURE_TEXTS.needsConnection, 'u')),
    ).toBeVisible();
  });

  it('shows what her answer did even when the earlier answers cannot be read', async () => {
    const core = arrange(
      reviewCore(CONTENTS).force('/annotation/get_answered_field', {
        outcome: CallOutcome.CoreUnavailable,
      }),
    );
    await answerMargay(core);
    expect(screen.getByText(CARD_TEXTS.unreadAnswers)).toBeVisible();
    // The conversation arrives with the earlier answers, so the tab stays out of reach.
    expect(screen.getByRole('radio', { name: REVIEW_TEXTS.tabConversation })).toBeDisabled();
    expect(callsTo(core, '/annotation/get_field_outcome')).toHaveLength(1);
    expect(screen.getByRole('region', { name: CARD_TEXTS.outcomeTitle })).toBeVisible();
    expect(screen.queryByText(CARD_TEXTS.earlierTitle)).toBeNull();
  });

  it('claims no outcome when neither read answers', async () => {
    const core = arrange(
      reviewCore(CONTENTS)
        .force('/annotation/get_answered_field', { outcome: CallOutcome.CoreUnavailable })
        .force('/annotation/get_field_outcome', { outcome: CallOutcome.CoreUnavailable }),
    );
    await answerMargay(core);
    expect(
      screen.getByText('Tu respuesta quedó guardada: Leopardus wiedii · margay'),
    ).toBeVisible();
    expect(screen.queryByRole('region', { name: CARD_TEXTS.outcomeTitle })).toBeNull();
  });

  it('says that the field was Final when she answered (UC-16 E6)', async () => {
    const core = reviewCore(CONTENTS).force('/annotation/get_answered_field', {
      outcome: CallOutcome.Done,
      answer: answeredOf(fieldOf(MAIN).field, {
        outcome: {
          ...answeredOf(fieldOf(MAIN).field).outcome,
          state: 'Final',
          was_final_when_answered: true,
          answers_needed: [],
        },
      }),
    });
    arrange(core);
    await answerMargay(core);
    expect(screen.getByText(CARD_TEXTS.becameFinalBefore)).toBeVisible();
    expect(screen.getByText(CARD_TEXTS.stateFinal)).toBeVisible();
  });
});

describe('a field that she sets aside (UC-16 V5)', () => {
  it('keeps her unsaved choice with the core and shows the next field', async () => {
    const core = arrange();
    await shown();
    await choose(/margay/u);
    await userEvent.click(screen.getByRole('button', { name: 'Luego' }));
    await waitFor(() => {
      expect(screen.getByText('Revisión · 13 de 62 dudas')).toBeVisible();
    });
    expect(core.setAside).toEqual([{ field: fieldOf(MAIN).field, chosen: VALUES.margay }]);
    expect(callsTo(core, '/annotation/record_answer')).toHaveLength(0);
  });

  it('sets the field aside with no value when she chose none', async () => {
    const core = arrange();
    await shown();
    await userEvent.click(screen.getByRole('button', { name: 'Luego' }));
    await waitFor(() => {
      expect(core.setAside).toHaveLength(1);
    });
    expect(core.setAside[0]?.chosen).toBeNull();
  });

  it('stays on the field and says why when the assignment closed meanwhile, and tries again at the next press', async () => {
    const core = arrange(
      reviewCore(CONTENTS).force('/annotation/set_aside_field', {
        outcome: CallOutcome.Refused,
        refusal: { status: 409, body: { exception: 'AssignmentNoLongerOpen' } },
      }),
    );
    await shown();
    await userEvent.click(screen.getByRole('button', { name: 'Luego' }));
    expect(
      await screen.findByText(
        'No se dejó la duda para después. Tu asignación de revisión ya no está abierta.',
      ),
    ).toBeVisible();
    expect(screen.getByText('Revisión · 12 de 62 dudas')).toBeVisible();

    // The refusal frees the button, so the next press asks the core again.
    await userEvent.click(screen.getByRole('button', { name: 'Luego' }));

    await waitFor(() => {
      expect(callsTo(core, '/annotation/set_aside_field')).toHaveLength(2);
    });
  });

  it('offers no «Luego» once she answered', async () => {
    const core = arrange();
    await answerMargay(core);
    expect(screen.queryByRole('button', { name: 'Luego' })).toBeNull();
  });
});

describe('a move to another field without answering (UC-16 V11)', () => {
  it('asks for the neighbour in the direction she presses and shows it blind', async () => {
    const core = arrange(reviewCore(CONTENTS, [under(1, 1), SECOND]));
    await shown();
    expect(screen.getByRole('button', { name: REVIEW_TEXTS.previousField })).toBeDisabled();
    await userEvent.click(screen.getByRole('button', { name: REVIEW_TEXTS.nextField }));
    await waitFor(() => {
      expect(screen.getByText('Revisión · 13 de 62 dudas')).toBeVisible();
    });
    expect(callsTo(core, '/annotation/get_adjacent_doubtful_field')[0]?.input).toEqual({
      member: EXPERT,
      field_of_a_sequence: fieldOf(MAIN).field,
      direction: 'Next',
    });
    expect(screen.getByText(CARD_TEXTS.hiddenUntilAnswer)).toBeVisible();
    expect(callsTo(core, '/annotation/record_answer')).toHaveLength(0);
    // The field she left keeps waiting: asking for the next one still gives it first.
    expect(screen.getByRole('button', { name: REVIEW_TEXTS.previousField })).toBeEnabled();
  });

  it('gives the screen the focus after an arrow of the pager, since the arrow leaves with the field', async () => {
    arrange(reviewCore(CONTENTS, [under(1, 1), SECOND]));
    await shown();
    await userEvent.click(screen.getByRole('button', { name: REVIEW_TEXTS.nextField }));
    await waitFor(() => {
      expect(screen.getByText('Revisión · 13 de 62 dudas')).toBeVisible();
    });

    expect(screen.getByRole('region', { name: REVIEW_TEXTS.screenLabel })).toHaveFocus();
  });

  it('starts the panel again for the neighbour, and the canvas on its first photo', async () => {
    arrange(reviewCore(CONTENTS, [under(1, 1), SECOND]));
    await shown();
    await choose(/margay/u);
    await userEvent.click(screen.getByRole('button', { name: TEXTS.nextMedium }));
    expect(screen.getByText(/^Foto 2 de 3 · \d+ \w+ 2025/u)).toBeVisible();

    await userEvent.click(screen.getByRole('button', { name: REVIEW_TEXTS.nextField }));
    await waitFor(() => {
      expect(screen.getByText('Revisión · 13 de 62 dudas')).toBeVisible();
    });

    // Her unsaved choice stays with the field she left, and the new canvas starts at photo 1.
    expect(screen.getByRole('searchbox', { name: CARD_TEXTS.searchLabel })).toHaveValue('');
    expect(screen.getByText('Falta: Especie')).toBeVisible();
    expect(screen.getByText(/^Foto 1 de 3 · \d+ \w+ 2025/u)).toBeVisible();
  });

  it('shows a neighbour that she already answered with her answer and the earlier ones', async () => {
    const core = arrange();
    await answerMargay(core);
    await userEvent.click(screen.getByRole('button', { name: REVIEW_TEXTS.nextField }));
    await waitFor(() => {
      expect(screen.getByText('Revisión · 13 de 62 dudas')).toBeVisible();
    });
    await userEvent.click(screen.getByRole('button', { name: REVIEW_TEXTS.previousField }));
    await waitFor(() => {
      expect(screen.getByText('Revisión · 12 de 62 dudas')).toBeVisible();
    });
    expect(await screen.findByText(/Tu respuesta quedó guardada/u)).toBeVisible();
    expect(screen.getByText(CARD_TEXTS.locked)).toBeVisible();
    // She chose nothing in this visit to the field, yet the footer counts it as answered.
    expect(screen.getByText('Especie', { selector: '.annotate-footer__answered' })).toBeVisible();
    expect(screen.queryByText('Falta: Especie')).toBeNull();
    expect(SECOND.position.position).toBe(13);
  });

  it('says that the field is no longer hers when the core knows no neighbour', async () => {
    arrange(
      reviewCore(CONTENTS).force('/annotation/get_adjacent_doubtful_field', {
        outcome: CallOutcome.Refused,
        refusal: { status: 404, body: { exception: 'UnknownIdentifier' } },
      }),
    );
    await shown();
    await userEvent.click(screen.getByRole('button', { name: REVIEW_TEXTS.nextField }));
    expect(
      await screen.findByText('Ese campo ya no es tuyo o ya no existe en PACHA.'),
    ).toBeVisible();
  });
});

describe('the end of her review batch (UC-16 V6)', () => {
  // A batch of one field: answering it leaves nothing, so the next read gives none.
  async function answerLast(core: ReviewCore): Promise<void> {
    await answerMargay(core);
    await userEvent.click(done());
  }

  const question = (): Promise<HTMLElement> =>
    screen.findByRole('dialog', { name: END_REVIEW_TEXTS.question });

  it('shows her counts and asks whether she ends the batch, and ends nothing by itself', async () => {
    const core = arrange(reviewCore(CONTENTS, [MAIN]));
    await answerLast(core);
    const dialog = await question();
    // 62 in the batch: the fixture counts the one answer now and 3 escalated before.
    expect(within(dialog).getByText('1')).toBeVisible();
    expect(within(dialog).getByText('3')).toBeVisible();
    expect(within(dialog).getByText('respondido')).toBeVisible();
    expect(within(dialog).getByText('escalados')).toBeVisible();
    // The sentence counts both: 1 answered and 3 escalated make 4 fields.
    expect(
      within(dialog).getByText(END_REVIEW_TEXTS.summary(4, 'MPC25-1003-5b02'), { exact: false }),
    ).toBeVisible();
    expect(within(dialog).getByRole('button', { name: END_REVIEW_TEXTS.review })).toHaveFocus();
    expect(callsTo(core, '/annotation/end_batch')).toHaveLength(0);
    expect(callsTo(core, '/annotation/get_review_progress').at(-1)?.input).toEqual({
      member: EXPERT,
      assignment: REVIEW_ASSIGNMENT,
    });
  });

  it('shows no button that ends the batch while the question reads her counts for the first time', async () => {
    const core = arrange(reviewCore(CONTENTS, [MAIN]));
    await answerMargay(core);
    const release = core.hold('/annotation/get_review_progress');

    await userEvent.click(done());

    expect(await screen.findByText(REVIEW_TEXTS.nothingLeft)).toBeVisible();
    expect(screen.queryByRole('button', { name: END_REVIEW_TEXTS.end, hidden: true })).toBeNull();
    release();
    expect(await question()).toBeVisible();
  });

  it('ends the batch once and shows the assignment Complete with her counts', async () => {
    const core = arrange(reviewCore(CONTENTS, [MAIN]));
    await answerLast(core);
    const dialog = await question();
    await userEvent.dblClick(within(dialog).getByRole('button', { name: END_REVIEW_TEXTS.end }));
    const ended = await screen.findByRole('dialog', { name: END_REVIEW_TEXTS.completedTitle });
    expect(callsTo(core, '/annotation/end_batch')).toHaveLength(1);
    expect(callsTo(core, '/annotation/end_batch')[0]?.input).toEqual({
      holder: EXPERT,
      assignment: REVIEW_ASSIGNMENT,
    });
    expect(
      within(ended).getByText(END_REVIEW_TEXTS.finished('MPC25-1003-5b02'), { exact: false }),
    ).toBeVisible();
    expect(within(ended).getByText(END_REVIEW_TEXTS.freed, { exact: false })).toBeVisible();
  });

  it('claims no Complete assignment when the read after the end fails', async () => {
    const core = arrange(reviewCore(CONTENTS, [MAIN]));
    await answerLast(core);
    const dialog = await question();
    core.force('/annotation/get_assignment', { outcome: CallOutcome.CoreUnavailable });
    await userEvent.click(within(dialog).getByRole('button', { name: END_REVIEW_TEXTS.end }));
    expect(await screen.findByRole('dialog', { name: END_REVIEW_TEXTS.endedTitle })).toBeVisible();
    expect(screen.queryByRole('dialog', { name: END_REVIEW_TEXTS.completedTitle })).toBeNull();
  });

  it('ends nothing without a connection and says the assignment stays open', async () => {
    const core = arrange(
      reviewCore(CONTENTS, [MAIN]).force('/annotation/end_batch', {
        outcome: CallOutcome.Refused,
        refusal: { status: 503, body: { exception: 'CloudStoreUnavailable' } },
      }),
    );
    await answerLast(core);
    const dialog = await question();
    await userEvent.click(within(dialog).getByRole('button', { name: END_REVIEW_TEXTS.end }));
    expect(await within(dialog).findByText(END_REVIEW_TEXTS.needsConnection)).toBeVisible();
    expect(screen.queryByRole('dialog', { name: END_REVIEW_TEXTS.completedTitle })).toBeNull();

    // The refusal frees the button, so the next press asks the core again.
    await userEvent.click(within(dialog).getByRole('button', { name: END_REVIEW_TEXTS.end }));
    await waitFor(() => {
      expect(callsTo(core, '/annotation/end_batch')).toHaveLength(2);
    });
  });

  it('leaves the batch open when she has no answer to go back to, and asks again from a button', async () => {
    // She holds her assignment but answered no field on this visit, so no field waits for her.
    const core = arrange(reviewCore(CONTENTS, []), { assignment: REVIEW_ASSIGNMENT });
    const dialog = await question();
    const reads = callsTo(core, '/annotation/get_review_progress').length;
    await userEvent.click(within(dialog).getByRole('button', { name: END_REVIEW_TEXTS.review }));
    expect(callsTo(core, '/annotation/end_batch')).toHaveLength(0);
    const again = await screen.findByRole('button', { name: END_REVIEW_TEXTS.end });
    // The focus goes back to the button that asks again.
    expect(again).toHaveFocus();
    const release = core.hold('/annotation/get_review_progress');

    await userEvent.click(again);

    // The question reads her counts afresh, so the button stays, busy, until they arrive.
    expect(screen.getByRole('button', { name: END_REVIEW_TEXTS.end })).toHaveAttribute(
      'aria-busy',
      'true',
    );
    expect(screen.queryByRole('dialog', { name: END_REVIEW_TEXTS.question })).toBeNull();
    release();
    expect(await question()).toBeVisible();
    expect(callsTo(core, '/annotation/get_review_progress').length).toBeGreaterThan(reads);
    // The dialog holds the one button that ends the batch, and none waits behind it.
    expect(
      screen.getAllByRole('button', { name: END_REVIEW_TEXTS.end, hidden: true }),
    ).toHaveLength(1);
  });

  it('leaves the question with Escape when she has no answer to go back to', async () => {
    const core = arrange(reviewCore(CONTENTS, []), { assignment: REVIEW_ASSIGNMENT });
    await question();

    await userEvent.keyboard('{Escape}');

    // The question leaves and the button that asks again stays, so Escape never traps her.
    expect(await screen.findByRole('button', { name: END_REVIEW_TEXTS.end })).toBeVisible();
    expect(screen.queryByRole('dialog', { name: END_REVIEW_TEXTS.question })).toBeNull();
    expect(callsTo(core, '/annotation/end_batch')).toHaveLength(0);
  });

  it('takes her back to the last answered field, with her answer and the pager (V6.2)', async () => {
    const core = arrange(reviewCore(CONTENTS, [MAIN]));
    await answerLast(core);
    const dialog = await question();
    await userEvent.click(within(dialog).getByRole('button', { name: END_REVIEW_TEXTS.review }));

    expect(
      await screen.findByText('Tu respuesta quedó guardada: Leopardus wiedii · margay'),
    ).toBeVisible();
    expect(screen.getByText(CARD_TEXTS.locked)).toBeVisible();
    expect(screen.getByText('Duda 12 de 62')).toBeVisible();
    expect(screen.getByRole('button', { name: REVIEW_TEXTS.previousField })).toBeEnabled();
    expect(screen.getByRole('button', { name: REVIEW_TEXTS.nextField })).toBeEnabled();
    expect(callsTo(core, '/annotation/get_answered_field').at(-1)?.input).toEqual({
      member: EXPERT,
      field_of_a_sequence: fieldOf(MAIN).field,
    });
    expect(callsTo(core, '/annotation/end_batch')).toHaveLength(0);
    expect(screen.getByRole('region', { name: REVIEW_TEXTS.screenLabel })).toHaveFocus();

    // From there the same button asks the question again, with her counts read afresh.
    const reads = callsTo(core, '/annotation/get_review_progress').length;
    await userEvent.click(done());
    expect(await question()).toBeVisible();
    expect(callsTo(core, '/annotation/get_review_progress').length).toBeGreaterThan(reads);
  });

  it('takes her back to the last answered field with Escape too (V6.2)', async () => {
    const core = arrange(reviewCore(CONTENTS, [MAIN]));
    await answerLast(core);
    await question();

    await userEvent.keyboard('{Escape}');

    expect(
      await screen.findByText('Tu respuesta quedó guardada: Leopardus wiedii · margay'),
    ).toBeVisible();
    expect(screen.getByText('Duda 12 de 62')).toBeVisible();
    expect(callsTo(core, '/annotation/end_batch')).toHaveLength(0);
  });

  it('says why her answers cannot be read, and never shows her field blind', async () => {
    const core = arrange(reviewCore(CONTENTS, [MAIN]));
    await answerLast(core);
    const dialog = await question();
    core.force('/annotation/get_answered_field', { outcome: CallOutcome.CoreUnavailable });
    await userEvent.click(within(dialog).getByRole('button', { name: END_REVIEW_TEXTS.review }));

    expect(
      await screen.findByText('PACHA todavía no responde. Vuelve a intentarlo en un momento.'),
    ).toBeVisible();
    expect(screen.getByRole('button', { name: REVIEW_TEXTS.retry })).toBeVisible();
    expect(screen.queryByText(CARD_TEXTS.hiddenUntilAnswer)).toBeNull();
  });

  it('counts a field that she answered earlier once she reaches it with the arrows (V6.2)', async () => {
    const core = arrange(
      reviewCore(CONTENTS).force('/annotation/get_answered_field', {
        outcome: CallOutcome.Done,
        answer: answeredOf(fieldOf(SECOND).field),
      }),
    );
    await shown();
    await userEvent.click(screen.getByRole('button', { name: REVIEW_TEXTS.nextField }));
    await screen.findByText(/Tu respuesta quedó guardada/u);
    core.force('/annotation/get_next_doubtful_field', { outcome: CallOutcome.Done, answer: null });
    await userEvent.click(done());
    await question();

    await userEvent.keyboard('{Escape}');

    expect(await screen.findByText(/Tu respuesta quedó guardada/u)).toBeVisible();
    expect(screen.getByText('Duda 13 de 62')).toBeVisible();
  });

  it('goes back to the last answered field, never to one that she only saw', async () => {
    const core = arrange(reviewCore(CONTENTS, [MAIN, SECOND]));
    await answerMargay(core);
    await userEvent.click(done());
    await waitFor(() => {
      expect(screen.getByText('Revisión · 13 de 62 dudas')).toBeVisible();
    });
    // She sets the blind field aside, and the core then holds nothing more for her.
    core.force('/annotation/get_next_doubtful_field', { outcome: CallOutcome.Done, answer: null });
    await userEvent.click(screen.getByRole('button', { name: 'Luego' }));
    const dialog = await question();
    await userEvent.click(within(dialog).getByRole('button', { name: END_REVIEW_TEXTS.review }));

    expect(
      await screen.findByText('Tu respuesta quedó guardada: Leopardus wiedii · margay'),
    ).toBeVisible();
    expect(screen.getByText('Duda 12 de 62')).toBeVisible();
  });

  it('gives the ended card a control that closes it when the screen has no way home', async () => {
    const core = arrange(reviewCore(CONTENTS, [MAIN]));
    await answerLast(core);
    const dialog = await question();
    await userEvent.click(within(dialog).getByRole('button', { name: END_REVIEW_TEXTS.end }));
    const ended = await screen.findByRole('dialog', { name: END_REVIEW_TEXTS.completedTitle });

    // The screen has no way home, so «Cerrar» is the one control, and it holds the focus.
    expect(within(ended).queryByRole('button', { name: END_REVIEW_TEXTS.home })).toBeNull();
    const close = within(ended).getByRole('button', { name: END_REVIEW_TEXTS.close });
    expect(close).toHaveFocus();
    expect(close).toHaveAttribute('data-first-focus');
    expect(close).toHaveClass('button--primary');
    await userEvent.click(close);

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).toBeNull();
    });
    const settled = screen.getByRole('heading', {
      name: END_REVIEW_TEXTS.finished('MPC25-1003-5b02'),
    });
    expect(settled.closest('.annotate__state')).toHaveFocus();
    // The batch ended, so nothing offers to end it again.
    expect(screen.queryByRole('button', { name: END_REVIEW_TEXTS.end })).toBeNull();
    expect(callsTo(core, '/annotation/end_batch')).toHaveLength(1);
  });

  it('closes the ended card with Escape too', async () => {
    const core = arrange(reviewCore(CONTENTS, [MAIN]));
    await answerLast(core);
    const dialog = await question();
    await userEvent.click(within(dialog).getByRole('button', { name: END_REVIEW_TEXTS.end }));
    await screen.findByRole('dialog', { name: END_REVIEW_TEXTS.completedTitle });

    await userEvent.keyboard('{Escape}');

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).toBeNull();
    });
  });

  it('puts the way home first on the ended card when the screen has one', async () => {
    const onHome = vi.fn();
    const core = arrange(reviewCore(CONTENTS, [MAIN]), { onHome });
    await answerLast(core);
    const dialog = await question();
    await userEvent.click(within(dialog).getByRole('button', { name: END_REVIEW_TEXTS.end }));
    const ended = await screen.findByRole('dialog', { name: END_REVIEW_TEXTS.completedTitle });

    const home = within(ended).getByRole('button', { name: END_REVIEW_TEXTS.home });
    expect(home).toHaveFocus();
    const close = within(ended).getByRole('button', { name: END_REVIEW_TEXTS.close });
    expect(close).toBeVisible();
    // «Volver al inicio» is the amber button that takes the focus, and «Cerrar» is the soft one.
    expect(close).not.toHaveAttribute('data-first-focus');
    expect(close).toHaveClass('button--soft');
    await userEvent.click(home);
    expect(onHome).toHaveBeenCalledTimes(1);
  });

  it('claims no Complete assignment when the core still holds it open after the end', async () => {
    const core = arrange(reviewCore(CONTENTS, [MAIN]));
    await answerLast(core);
    const dialog = await question();
    core.force('/annotation/get_assignment', { outcome: CallOutcome.Done, answer: OPEN_REVIEW });
    await userEvent.click(within(dialog).getByRole('button', { name: END_REVIEW_TEXTS.end }));

    expect(await screen.findByRole('dialog', { name: END_REVIEW_TEXTS.endedTitle })).toBeVisible();
    expect(screen.queryByRole('dialog', { name: END_REVIEW_TEXTS.completedTitle })).toBeNull();
  });

  it('asks nothing of an assignment that is no longer open', async () => {
    const core = arrange(
      reviewCore(CONTENTS, [MAIN]).force('/annotation/get_assignment', {
        outcome: CallOutcome.Done,
        answer: { ...OPEN_REVIEW, state: 'Complete' },
      }),
    );
    await answerLast(core);
    expect(await screen.findByText(END_REVIEW_TEXTS.closedAssignment)).toBeVisible();
    expect(screen.queryByRole('dialog', { name: END_REVIEW_TEXTS.question })).toBeNull();
  });

  it('says there is nothing to answer when she never held a field', async () => {
    const core = arrange(reviewCore(CONTENTS, []));
    expect(await screen.findByText(REVIEW_TEXTS.nothingLeft)).toBeVisible();
    expect(callsTo(core, '/annotation/get_review_progress')).toHaveLength(0);
    expect(FINAL_PROGRESS.answered).toBe(59);
  });
});

describe('what stops a second act and what a wrong input does', () => {
  it('asks inside the assignment it was given, and keeps to the assignment of the first field', async () => {
    const core = arrange(reviewCore(CONTENTS), { assignment: REVIEW_ASSIGNMENT });
    await answerMargay(core);
    await userEvent.click(done());
    await waitFor(() => {
      expect(callsTo(core, '/annotation/get_next_doubtful_field')).toHaveLength(2);
    });
    expect(callsTo(core, '/annotation/get_next_doubtful_field').map((call) => call.input)).toEqual([
      { member: EXPERT, assignment: REVIEW_ASSIGNMENT, local_media_only: false },
      { member: EXPERT, assignment: REVIEW_ASSIGNMENT, local_media_only: false },
    ]);
  });

  it('keeps to the assignment of the field it saw when it was given none', async () => {
    const core = arrange();
    await answerMargay(core);
    await userEvent.click(done());
    await waitFor(() => {
      expect(callsTo(core, '/annotation/get_next_doubtful_field')).toHaveLength(2);
    });
    expect(callsTo(core, '/annotation/get_next_doubtful_field')[1]?.input).toMatchObject({
      assignment: REVIEW_ASSIGNMENT,
    });
  });

  it('lists the field as missing until she chooses, and as answered after', async () => {
    arrange();
    await shown();
    expect(screen.getByText('Falta: Especie')).toBeVisible();
    expect(screen.queryByText('Especie', { selector: '.annotate-footer__answered' })).toBeNull();
    await choose(/margay/u);
    expect(screen.queryByText('Falta: Especie')).toBeNull();
    expect(screen.getByText('Especie', { selector: '.annotate-footer__answered' })).toBeVisible();
  });

  it('sets the field aside once when she double-clicks «Luego»', async () => {
    const core = arrange();
    await shown();
    core.hold('/annotation/set_aside_field');
    await userEvent.dblClick(screen.getByRole('button', { name: 'Luego' }));
    expect(callsTo(core, '/annotation/set_aside_field')).toHaveLength(1);
  });

  it('does not check or save with the letter key while the field cannot be read', async () => {
    const core = arrange(
      reviewCore(CONTENTS).force('/annotation/get_observation_field', {
        outcome: CallOutcome.CoreUnavailable,
      }),
    );
    // A click on the screen gives it the focus, where its letter keys listen.
    await userEvent.click(await screen.findByText(/PACHA no pudo leer los valores de este campo/u));
    await userEvent.keyboard('a');
    expect(callsTo(core, '/annotation/list_broken_consistency_rules')).toHaveLength(0);
    expect(screen.queryByText(/Falta responder/u)).toBeNull();
  });

  it('clears the message of a failed save when she chooses another value', async () => {
    arrange(
      reviewCore(CONTENTS).force('/annotation/record_answer', {
        outcome: CallOutcome.Refused,
        refusal: { status: 409, body: { exception: 'AnswerLocked' } },
      }),
    );
    await shown();
    await choose(/margay/u);
    await userEvent.click(done());
    expect(await screen.findByText(/Tu respuesta en este campo ya está bloqueada/u)).toBeVisible();
    await userEvent.type(screen.getByRole('searchbox', { name: CARD_TEXTS.searchLabel }), 'tigri');
    await choose(/tigrillo/u);
    expect(screen.queryByText(/Tu respuesta en este campo ya está bloqueada/u)).toBeNull();
  });

  it('offers the values that the coordination shows first, and all of them when it marks none', async () => {
    arrange();
    await shown();
    expect(screen.getByRole('radio', { name: /tigrillo/u })).toBeVisible();
    expect(screen.queryByRole('radio', { name: /puma/u })).toBeNull();
  });

  it('shows no failed search for a species field that lists no value', async () => {
    arrange(
      reviewCore(CONTENTS).force('/annotation/get_observation_field', {
        outcome: CallOutcome.Done,
        answer: { ...SPECIES, values: [] },
      }),
    );
    await shown();

    expect(screen.queryByText(CARD_TEXTS.noResults)).toBeNull();
    expect(screen.queryByRole('radio', { name: /margay|tigrillo/u })).toBeNull();
  });

  it('lists every value when none is marked to show first', async () => {
    arrange(
      reviewCore(CONTENTS).force('/annotation/get_observation_field', {
        outcome: CallOutcome.Done,
        answer: {
          ...SPECIES,
          values: SPECIES.values.map((value) => ({ ...value, shown_first: false })),
        },
      }),
    );
    await shown();
    expect(await screen.findByRole('radio', { name: /puma/u })).toBeVisible();
  });

  it('lists every value of a list field, the marked one first, and saves another (UC-43 V4)', async () => {
    const values = STAGE.values.map((value) => ({
      ...value,
      shown_first: value.name === 'juvenil',
    }));
    const core = arrange(
      reviewCore(CONTENTS, [
        under(4, 5, doubtfulField('0190f2a4-7c3e-7d1a-9b2c-3d4e5f6c0004', STAGE_FIELD)),
      ]).force('/annotation/get_observation_field', {
        outcome: CallOutcome.Done,
        answer: { ...STAGE, values },
      }),
    );
    const rows = within(await screen.findByRole('radiogroup', { name: CARD_TEXTS.valuesLabel }));
    expect(rows.getAllByRole('radio').map((row) => row.textContent.trim())).toEqual([
      'juvenil',
      'adulto',
    ]);

    await userEvent.click(rows.getByRole('radio', { name: 'adulto' }));
    await userEvent.click(done());

    await screen.findByText(/Tu respuesta quedó guardada/u);
    expect(core.received[0]?.answer).toMatchObject({ value: values[0]?.value });
  });

  it.each([
    { kind: 'a list field', field: STAGE_FIELD, view: STAGE, listed: 31 },
    { kind: 'a species field', field: SPECIES_FIELD, view: SPECIES, listed: 30 },
  ])('lists $listed of 31 unmarked values in $kind', async ({ field, view, listed }) => {
    const values = view.values.slice(0, 1).flatMap((first) =>
      Array.from({ length: 31 }, (_, index) => ({
        ...first,
        value: `0190f2a4-7c3e-7d1a-9b2c-3d4e5f6d${String(index).padStart(4, '0')}`,
        shown_first: false,
      })),
    );
    arrange(
      reviewCore(CONTENTS, [
        under(4, 5, doubtfulField('0190f2a4-7c3e-7d1a-9b2c-3d4e5f6c0004', field)),
      ]).force('/annotation/get_observation_field', {
        outcome: CallOutcome.Done,
        answer: { ...view, values },
      }),
    );

    const rows = within(await screen.findByRole('radiogroup', { name: CARD_TEXTS.valuesLabel }));
    expect(rows.getAllByRole('radio')).toHaveLength(listed);
  });

  it('names no range for a number field that has none', async () => {
    arrange(
      reviewCore(CONTENTS, [
        under(3, 4, doubtfulField('0190f2a4-7c3e-7d1a-9b2c-3d4e5f6c0003', COUNT_FIELD)),
      ]).force('/annotation/get_observation_field', {
        outcome: CallOutcome.Done,
        answer: { ...COUNT, range: null },
      }),
    );
    const box = await screen.findByRole('spinbutton');

    expect(box).not.toHaveAttribute('min');
    expect(box).not.toHaveAttribute('aria-describedby');
    expect(screen.queryByText(/^Entre /u)).toBeNull();
  });

  it('takes no decimal and no empty text as a count', async () => {
    const core = arrange(
      reviewCore(CONTENTS, [
        under(3, 4, doubtfulField('0190f2a4-7c3e-7d1a-9b2c-3d4e5f6c0003', COUNT_FIELD)),
      ]),
    );
    const box = await screen.findByRole('spinbutton');
    await userEvent.type(box, '1.5');
    await userEvent.click(done());
    expect(await screen.findByText(/Falta responder Cuántos/u)).toBeVisible();
    // The box keeps what she typed, so she can correct it.
    expect(box).toHaveValue(1.5);
    await userEvent.clear(box);
    await userEvent.type(box, '2');
    await userEvent.clear(box);
    await userEvent.click(done());
    expect(await screen.findByText(/Falta responder Cuántos/u)).toBeVisible();
    expect(callsTo(core, '/annotation/record_answer')).toHaveLength(0);
  });

  it('empties the number box when she presses «Tampoco sé», so it shows no number to save', async () => {
    arrange(
      reviewCore(CONTENTS, [
        under(3, 4, doubtfulField('0190f2a4-7c3e-7d1a-9b2c-3d4e5f6c0003', COUNT_FIELD)),
      ]),
    );
    const box = await screen.findByRole('spinbutton');
    const chip = screen.getByRole('button', { name: CARD_TEXTS.unknown });
    await userEvent.type(box, '2');

    await userEvent.click(chip);
    expect(box).toHaveValue(null);

    // Releasing the chip brings no number back, and the footer names the field as missing.
    await userEvent.click(chip);
    expect(box).toHaveValue(null);
    expect(screen.getByText('Falta: Cuántos')).toBeVisible();
  });

  it('says nothing of the answers still needed once the field is Final', async () => {
    const core = reviewCore(CONTENTS).force('/annotation/get_answered_field', {
      outcome: CallOutcome.Done,
      answer: answeredOf(fieldOf(MAIN).field, {
        outcome: { ...answeredOf(fieldOf(MAIN).field).outcome, state: 'Final', answers_needed: [] },
      }),
    });
    arrange(core);
    await answerMargay(core);
    const card = screen.getByRole('region', { name: CARD_TEXTS.outcomeTitle });
    expect(within(card).queryByText(/Tu respuesta lo comprueba/u)).toBeNull();
  });

  it('writes a message that its author erased without its text', async () => {
    const field = fieldOf(MAIN).field;
    const view = answeredOf(field);
    const core = reviewCore(CONTENTS).force('/annotation/get_answered_field', {
      outcome: CallOutcome.Done,
      answer: {
        ...view,
        conversation: [
          { ...required(view.conversation[0]), text: 'texto que no debe verse', text_erased: true },
        ],
      },
    });
    arrange(core);
    await answerMargay(core);
    await userEvent.click(screen.getByRole('radio', { name: REVIEW_TEXTS.tabConversation }));
    expect(screen.getByText(CARD_TEXTS.messageErased)).toBeVisible();
    expect(screen.queryByText('texto que no debe verse')).toBeNull();
  });

  it('turns the arrow off at the last place of the batch', async () => {
    arrange(reviewCore(CONTENTS, [under(1, 62)]));
    await shown();
    expect(screen.getByRole('button', { name: REVIEW_TEXTS.nextField })).toBeDisabled();
    expect(screen.getByRole('button', { name: REVIEW_TEXTS.previousField })).toBeEnabled();
  });
});

describe('the end of the batch while it is under way', () => {
  async function toTheQuestion(core: ReviewCore): Promise<HTMLElement> {
    await answerMargay(core);
    await userEvent.click(done());
    return screen.findByRole('dialog', { name: END_REVIEW_TEXTS.question });
  }

  it('ignores Escape and turns «Revisar mis respuestas» off while the core ends the batch', async () => {
    const core = arrange(reviewCore(CONTENTS, [MAIN]));
    const dialog = await toTheQuestion(core);
    const release = core.hold('/annotation/end_batch');
    await userEvent.click(within(dialog).getByRole('button', { name: END_REVIEW_TEXTS.end }));
    expect(within(dialog).getByRole('button', { name: END_REVIEW_TEXTS.review })).toBeDisabled();
    expect(within(dialog).getByRole('button', { name: END_REVIEW_TEXTS.end })).toHaveAttribute(
      'aria-busy',
      'true',
    );
    await userEvent.keyboard('{Escape}');
    expect(screen.getByRole('dialog', { name: END_REVIEW_TEXTS.question })).toBeVisible();
    release();
    await screen.findByRole('dialog', { name: END_REVIEW_TEXTS.completedTitle });
  });

  it('says that the cloud store refuses what this computer writes', async () => {
    const core = arrange(
      reviewCore(CONTENTS, [MAIN]).force('/annotation/end_batch', {
        outcome: CallOutcome.Refused,
        refusal: { status: 507, body: { exception: 'CloudNeeded', store: 'Full' } } as never,
      }),
    );
    const dialog = await toTheQuestion(core);
    await userEvent.click(within(dialog).getByRole('button', { name: END_REVIEW_TEXTS.end }));
    expect(await within(dialog).findByText(END_REVIEW_TEXTS.cloudRefuses)).toBeVisible();
  });

  it('says so when the read of her counts fails, and reads them again', async () => {
    const core = arrange(
      reviewCore(CONTENTS, [MAIN]).force('/annotation/get_review_progress', {
        outcome: CallOutcome.CoreUnavailable,
      }),
    );
    const dialog = await toTheQuestion(core);
    expect(
      within(dialog).getByText(/PACHA no pudo contar tus respuestas\. PACHA todavía no responde/u),
    ).toBeVisible();
    // The top bar read her counts too, so only a read after the press proves the retry.
    const reads = callsTo(core, '/annotation/get_review_progress').length;

    await userEvent.click(within(dialog).getByRole('button', { name: END_REVIEW_TEXTS.retry }));

    await waitFor(() => {
      expect(callsTo(core, '/annotation/get_review_progress').length).toBeGreaterThan(reads);
    });
  });

  it('says so when the read of her assignment fails, and offers no end', async () => {
    const core = arrange(
      reviewCore(CONTENTS, [MAIN]).force('/annotation/get_assignment', {
        outcome: CallOutcome.CoreUnavailable,
      }),
    );
    const dialog = await toTheQuestion(core);

    expect(
      within(dialog).getByText(/PACHA no pudo contar tus respuestas\. PACHA todavía no responde/u),
    ).toBeVisible();
    expect(within(dialog).getByRole('button', { name: END_REVIEW_TEXTS.retry })).toBeVisible();
    expect(within(dialog).queryByRole('button', { name: END_REVIEW_TEXTS.end })).toBeNull();
  });
});

describe('a field that takes an individual (UC-48)', () => {
  it('says that this screen offers no individual, and lists no value', async () => {
    arrange(
      reviewCore(CONTENTS).force('/annotation/get_observation_field', {
        outcome: CallOutcome.Done,
        answer: { ...SPECIES, kind: 'individual' },
      }),
    );
    await shown();

    expect(await screen.findByText(CARD_TEXTS.individualField)).toBeVisible();
    expect(screen.queryByRole('searchbox')).toBeNull();
    expect(screen.queryByRole('radio', { name: /margay/u })).toBeNull();
  });
});

describe('the search box of a species field (frame 50:1784)', () => {
  it('holds her choice under the amber line and lists the values only while she has none, types or browses', async () => {
    arrange();
    await shown();
    const box = screen.getByRole('searchbox', { name: CARD_TEXTS.searchLabel });
    const frame = box.closest('.review-search');
    expect(box).toHaveValue('');
    expect(frame).not.toHaveClass('review-search--chosen');
    expect(screen.getByRole('radio', { name: /tigrillo/u })).toBeVisible();

    await choose(/margay/u);

    // The focus stays on the row, so the arrow keys can still browse the list.
    expect(box).toHaveValue('Leopardus wiedii · margay');
    expect(frame).toHaveClass('review-search--chosen');
    expect(screen.getByRole('radio', { name: /margay/u })).toBeChecked();
    expect(screen.getByRole('radio', { name: /tigrillo/u })).toBeVisible();

    // Once the focus leaves, the box stands alone with her choice, as the frame draws it.
    await userEvent.click(screen.getByRole('heading', { name: CARD_TEXTS.yourAnswerTitle }));
    expect(screen.queryByRole('radio', { name: /margay|tigrillo/u })).toBeNull();
    expect(box).toHaveValue('Leopardus wiedii · margay');
    expect(frame).toHaveClass('review-search--chosen');

    // Her first key replaces the choice and lists what her words find.
    await userEvent.type(box, 'tigri');
    expect(box).toHaveValue('tigri');
    expect(frame).not.toHaveClass('review-search--chosen');
    expect(await screen.findByRole('radio', { name: /tigrillo/u })).toBeVisible();
    expect(screen.getByRole('radio', { name: /tigrillo/u })).not.toBeChecked();
  });

  it('lists the values again while the focus sits in the box or a row, and drops them when it leaves', async () => {
    arrange();
    await shown();
    const box = screen.getByRole('searchbox', { name: CARD_TEXTS.searchLabel });
    const title = screen.getByRole('heading', { name: CARD_TEXTS.yourAnswerTitle });
    await choose(/margay/u);
    await userEvent.click(title);
    expect(screen.queryByRole('radio', { name: /margay/u })).toBeNull();

    await userEvent.click(box);
    expect(await screen.findByRole('radio', { name: /margay/u })).toBeChecked();
    // A click in the box selects her choice and types nothing.
    expect(box).toHaveValue('Leopardus wiedii · margay');

    await userEvent.tab();
    expect(screen.getByRole('radio', { name: /margay/u })).toHaveFocus();

    await userEvent.click(title);
    expect(screen.queryByRole('radio', { name: /margay/u })).toBeNull();
  });

  it('selects her choice when the focus or a click reaches the box, so a key replaces it', async () => {
    arrange();
    await shown();
    const box = screen.getByRole<HTMLInputElement>('searchbox', { name: CARD_TEXTS.searchLabel });
    await choose(/margay/u);
    await userEvent.click(screen.getByRole('heading', { name: CARD_TEXTS.yourAnswerTitle }));
    const all = 'Leopardus wiedii · margay'.length;

    // The focus reaches the box without a click, as it does with a Tab.
    act(() => {
      box.focus();
    });
    expect(box).toHaveFocus();
    expect([box.selectionStart, box.selectionEnd]).toEqual([0, all]);

    // A click on a box that holds the focus selects the choice again, after a key moved the caret.
    await userEvent.keyboard('{ArrowRight}');
    expect(box.selectionStart).toBe(all);
    await userEvent.click(box);
    expect([box.selectionStart, box.selectionEnd]).toEqual([0, all]);

    // Words that she typed stay hers: a click that puts the caret in them selects nothing, so her
    // next key fixes a letter and does not wipe her search.
    await userEvent.type(box, 'tigri');
    await userEvent.click(box);
    expect(box).toHaveValue('tigri');
    expect(box.selectionStart).toBe(box.selectionEnd);
  });

  it('puts her choice in the box when she picks a row after searching', async () => {
    arrange();
    await shown();
    await userEvent.type(screen.getByRole('searchbox', { name: CARD_TEXTS.searchLabel }), 'wiedii');
    await choose(/margay/u);

    expect(screen.getByRole('searchbox', { name: CARD_TEXTS.searchLabel })).toHaveValue(
      'Leopardus wiedii · margay',
    );
  });

  it('saves nothing when she types over her choice and picks no row (UC-16 step 3)', async () => {
    const core = arrange();
    await shown();
    await choose(/margay/u);
    await userEvent.type(screen.getByRole('searchbox', { name: CARD_TEXTS.searchLabel }), 'tigri', {
      initialSelectionStart: 0,
      initialSelectionEnd: 'Leopardus wiedii · margay'.length,
    });
    expect(screen.getByText('Falta: Especie')).toBeVisible();

    await userEvent.click(done());

    expect(
      await screen.findByText(
        'Falta responder Especie. Elige un valor o «Tampoco sé»: todavía no se guardó nada.',
      ),
    ).toBeVisible();
    expect(callsTo(core, '/annotation/record_answer')).toHaveLength(0);
  });

  it('releases «Tampoco sé» when she types a search, since her words replace her choice', async () => {
    arrange();
    await shown();
    const chip = screen.getByRole('button', { name: CARD_TEXTS.unknown });
    await userEvent.click(chip);
    const box = screen.getByRole('searchbox', { name: CARD_TEXTS.searchLabel });
    expect(box.closest('.review-search')).not.toHaveClass('review-search--chosen');
    expect(screen.getByRole('radio', { name: /tigrillo/u })).toBeVisible();

    await userEvent.type(box, 'tigri');

    expect(chip).toHaveAttribute('aria-pressed', 'false');
    expect(screen.getByText('Falta: Especie')).toBeVisible();
  });

  it('drops her choice while she empties the box, and lists the values again', async () => {
    arrange();
    await shown();
    await choose(/margay/u);
    await userEvent.clear(screen.getByRole('searchbox', { name: CARD_TEXTS.searchLabel }));

    expect(await screen.findByRole('radio', { name: /margay/u })).not.toBeChecked();
    expect(screen.getByText('Falta: Especie')).toBeVisible();
    // An empty box searches nothing, so the list keeps its title and shows the starting values.
    expect(screen.getByText(CARD_TEXTS.valuesLabel)).toBeVisible();
    expect(screen.queryByText(CARD_TEXTS.results)).toBeNull();
    expect(screen.getByRole('radio', { name: /tigrillo/u })).toBeVisible();
  });

  it('keeps the list that her words found after the focus leaves, until she picks a row', async () => {
    arrange();
    await shown();
    await choose(/margay/u);
    await userEvent.click(screen.getByRole('heading', { name: CARD_TEXTS.yourAnswerTitle }));

    await userEvent.type(screen.getByRole('searchbox', { name: CARD_TEXTS.searchLabel }), 'tigri');
    await userEvent.click(screen.getByRole('heading', { name: CARD_TEXTS.yourAnswerTitle }));

    expect(screen.getByRole('radio', { name: /tigrillo/u })).toBeVisible();
    expect(screen.getByText(CARD_TEXTS.results)).toBeVisible();
  });

  it('keeps the focus on a row that her words found, so the letter key saves it (D-1106)', async () => {
    const core = arrange();
    await shown();
    await userEvent.type(screen.getByRole('searchbox', { name: CARD_TEXTS.searchLabel }), 'puma');

    await userEvent.tab();
    await userEvent.keyboard(' ');

    expect(screen.getByRole('radio', { name: /puma/u })).toHaveFocus();
    await userEvent.keyboard('a');
    await screen.findByText(/Tu respuesta quedó guardada/u);
    expect(callsTo(core, '/annotation/record_answer')).toHaveLength(1);
    expect(core.received[0]?.answer).toMatchObject({ value: VALUES.puma });
  });

  it('reaches every row that her words found with the arrow keys (UC-16 V3)', async () => {
    arrange();
    await shown();
    await userEvent.type(screen.getByRole('searchbox', { name: CARD_TEXTS.searchLabel }), 'a');
    await userEvent.tab();

    // Radix chooses the row that an arrow reaches only while the key is down, as the journey
    // test says, so each arrow stays down until its row is chosen.
    for (const name of [/margay/u, /^Leopardus Leopardus/u, /puma/u]) {
      await userEvent.keyboard('{ArrowDown>}');
      await waitFor(() => {
        expect(screen.getByRole('radio', { name })).toBeChecked();
      });
      await userEvent.keyboard('{/ArrowDown}');
    }
  });

  it('starts from the first values when she comes back after a pick among the rows of her words', async () => {
    arrange();
    await shown();
    const box = screen.getByRole('searchbox', { name: CARD_TEXTS.searchLabel });
    await userEvent.type(box, 'puma');
    await choose(/puma/u);

    await userEvent.click(screen.getByRole('heading', { name: CARD_TEXTS.yourAnswerTitle }));
    expect(screen.queryByRole('radio', { name: /puma|tigrillo/u })).toBeNull();
    await userEvent.click(box);

    expect(screen.getByRole('radio', { name: /tigrillo/u })).toBeVisible();
    expect(screen.queryByRole('radio', { name: /puma/u })).toBeNull();
  });

  it('keeps the rows while the pointer holds «Tampoco sé», then starts from the first values', async () => {
    const user = userEvent.setup();
    arrange();
    await shown();
    const box = screen.getByRole('searchbox', { name: CARD_TEXTS.searchLabel });
    await user.type(box, 'a');
    await user.click(screen.getByRole('radio', { name: /puma/u }));
    const chip = screen.getByRole('button', { name: CARD_TEXTS.unknown });

    // Rows that left at the press would move the chip from under the pointer.
    await user.pointer({ keys: '[MouseLeft>]', target: chip });
    expect(screen.getByRole('radio', { name: /puma/u })).toBeVisible();
    await user.pointer({ keys: '[/MouseLeft]', target: chip });

    expect(chip).toHaveAttribute('aria-pressed', 'true');
    expect(box).toHaveValue('');
    expect(screen.getByRole('radio', { name: /tigrillo/u })).toBeVisible();
    expect(screen.queryByRole('radio', { name: /puma/u })).toBeNull();
  });

  it('empties the words that she typed when she presses «Tampoco sé»', async () => {
    arrange();
    await shown();
    const box = screen.getByRole('searchbox', { name: CARD_TEXTS.searchLabel });
    await userEvent.type(box, 'puma');

    await userEvent.click(screen.getByRole('button', { name: CARD_TEXTS.unknown }));

    expect(box).toHaveValue('');
    expect(screen.getByRole('radio', { name: /tigrillo/u })).toBeVisible();
    expect(screen.queryByRole('radio', { name: /puma/u })).toBeNull();
  });

  it('brings no rows when the focus reaches «Tampoco sé» from outside, so the chip stays put', async () => {
    const user = userEvent.setup();
    arrange();
    await shown();
    await user.click(screen.getByRole('radio', { name: /margay/u }));
    await user.click(screen.getByRole('heading', { name: CARD_TEXTS.yourAnswerTitle }));
    const chip = screen.getByRole('button', { name: CARD_TEXTS.unknown });

    await user.pointer({ keys: '[MouseLeft>]', target: chip });

    expect(screen.queryByRole('radio', { name: /margay|tigrillo/u })).toBeNull();
    await user.pointer({ keys: '[/MouseLeft]', target: chip });
    expect(chip).toHaveAttribute('aria-pressed', 'true');
  });

  it('keeps the rows while the focus moves on to «Tampoco sé», and drops them when it leaves', async () => {
    arrange();
    await shown();
    await choose(/margay/u);

    await userEvent.tab();
    expect(screen.getByRole('button', { name: CARD_TEXTS.unknown })).toHaveFocus();
    expect(screen.getByRole('radio', { name: /margay/u })).toBeVisible();
    await userEvent.click(screen.getByRole('heading', { name: CARD_TEXTS.yourAnswerTitle }));

    expect(screen.queryByRole('radio', { name: /margay|tigrillo/u })).toBeNull();
  });

  it('keeps the rows when another window takes the focus from a row, which stays active', async () => {
    arrange();
    await shown();
    await userEvent.type(screen.getByRole('searchbox', { name: CARD_TEXTS.searchLabel }), 'puma');
    await choose(/puma/u);
    const row = screen.getByRole('radio', { name: /puma/u });
    expect(row).toHaveFocus();

    // A switch of window sends this event while the row stays the active element.
    fireEvent.focusOut(row);

    expect(screen.getByRole('radio', { name: /puma/u })).toBeVisible();
  });

  it('keeps the rows of a list field on screen after she chooses one', async () => {
    arrange(
      reviewCore(CONTENTS, [
        under(4, 5, doubtfulField('0190f2a4-7c3e-7d1a-9b2c-3d4e5f6c0004', STAGE_FIELD)),
      ]),
    );
    await userEvent.click(await screen.findByRole('radio', { name: 'adulto' }));

    expect(screen.getByRole('radio', { name: 'adulto' })).toBeChecked();
    expect(screen.getByRole('radio', { name: 'juvenil' })).toBeVisible();
    expect(screen.queryByRole('searchbox')).toBeNull();

    // The rows are the control of a list field, so they stay when the focus leaves.
    await userEvent.click(screen.getByRole('heading', { name: CARD_TEXTS.yourAnswerTitle }));
    expect(screen.getByRole('radio', { name: 'adulto' })).toBeChecked();
    expect(screen.getByRole('radio', { name: 'juvenil' })).toBeVisible();
  });
});
