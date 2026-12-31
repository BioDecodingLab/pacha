import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import {
  CallOutcome,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable, ScreenGroup } from '../../shell/routes.tsx';
import { ShellList } from '../../../shared/api/shell-lists.ts';
import { renderWithAnswers } from '../../testing/render-with-answers.ts';
import { AnnotateSequence, type AnnotateSequenceProps } from './AnnotateSequence.tsx';
import {
  assignmentIn,
  changesCore,
  exchangeOf,
  notice,
  OTHER_BATCH,
  OtherBatchCore,
  outboxOf,
  RefetchingCore,
  RepairingCore,
  stalled,
  waitOf,
  withChanges,
} from './changes-fixtures.ts';
import {
  COMMENT_TEXTS,
  DOUBT_TEXTS,
  NOTICE_TEXTS,
  OFFLINE_TEXTS,
  REPAIR_TEXTS,
} from './changes-texts.ts';
import { ANSWER_TEXTS } from './answer-texts.ts';
import { minutesLabel, minutesOf } from './duration-label.ts';
import { END_TEXTS } from './end-texts.ts';
import {
  AnnotationCore,
  ANNOTATOR,
  ASSIGNMENT,
  BEHAVIOUR_CHOICES,
  FIELD_IDS,
  FIELDS,
  fileOf,
  MEDIA,
  NEXT_SEQUENCE,
  PERSON_TRACK,
  required,
  SEQUENCE,
  SPECIES_CHOICES,
  sequenceCore,
  TRACKS,
  SavingCore,
} from './fixtures.ts';
import { ALL_PARTS, PROPOSED, proposalsCore, RUNNING_STAGES } from './proposal-fixtures.ts';
import { blankAnswer } from './save-answer.ts';
import { HER_TRACKS } from './track-fixtures.ts';
import { TRACK_TEXTS } from './track-texts.ts';
import type { SequenceToAnswer } from './sequence-view.ts';
import { SAVE_TEXTS, SHORTCUT_TEXTS, TEXTS } from './texts.ts';

const CONTENTS = Object.fromEntries(MEDIA.map((view) => [view.medium, 'AAEC']));
const RECORD = '/annotation/record_sequence_answers';
const done = <T,>(answer: T) => ({ outcome: CallOutcome.Done, answer }) as const;

// On the node's loaded checks, timed waits for what the canvas shows first ran past their 1 s. The
// opening therefore ends once the fake core's answers are on screen, however long the renders take
// (rule 12 of docs/testing.md, D-1119).
async function arrange(
  core: AnnotationCore = changesCore(CONTENTS),
  props: Partial<AnnotateSequenceProps> = {},
): Promise<AnnotationCore> {
  const routes = new RouteTable([
    {
      id: screenId('anotar'),
      group: ScreenGroup.MyWork,
      label: 'Anotar',
      icon: null,
      Screen: () => <AnnotateSequence annotator={ANNOTATOR} assignment={ASSIGNMENT} {...props} />,
    },
  ]);
  await renderWithAnswers(() => {
    render(<ApplicationFrame routes={routes} api={core} />);
  });
  return core;
}

// The core announces that the list of notices changed. The screen then reads what the change touches,
// one operation after another, and renders at each answer. On the node's loaded checks, timed waits
// for the last of these renders also ran past their 1 s, so this function ends once the answers are
// on screen (rule 12 of docs/testing.md, D-1119).
async function announceNotices(core: AnnotationCore): Promise<void> {
  await renderWithAnswers(() => {
    core.announce(ShellList.Notices);
  });
}

function inputsOf<P extends OperationPath>(core: AnnotationCore, path: P): OperationInput<P>[] {
  return core.calls
    .filter((call) => call.path === path)
    .map((call) => call.input as OperationInput<P>);
}

const panel = () => screen.findByRole('region', { name: 'Especie' });
const tapir = () =>
  within(screen.getByRole('radiogroup', { name: 'Los primeros de la lista' })).getByRole('radio', {
    name: /Tapir de montaña/u,
  });
const doneAct = () => screen.getByRole('button', { name: /^Listo, siguiente/u });
const blankAct = () => screen.getByRole('button', { name: new RegExp(`^${TEXTS.blank}`, 'u') });
const chooseTapir = () => userEvent.click(tapir());

// A sequence that comes with her saved «Come» from 0:00,1 to 0:00,2 of the clip.
const EATS = required(BEHAVIOUR_CHOICES[2]).value;
const savedEating: SequenceToAnswer = {
  ...SEQUENCE,
  tracks: [
    {
      ...required(HER_TRACKS[0]),
      field_answers: [
        {
          field: FIELD_IDS.behaviour,
          kind: 'value',
          value: EATS,
          doubt: null,
          model: null,
          origin: 'ChosenByAnnotator',
        },
      ],
      behaviour_spans: [{ behaviour: EATS, start: 'PT3.1S', end: 'PT3.2S' }],
    },
  ],
};
const endOfEating = () =>
  screen.findByRole('slider', { name: TRACK_TEXTS.spanEnd('Come', 'Animal 1') });
const moveEnd = async (): Promise<void> => {
  fireEvent.keyDown(await endOfEating(), { key: 'ArrowRight' });
};

describe('a changed assignment reaches her screen (UC-02 V19, E4, E9, E10, E13)', () => {
  it.each([
    ['Replaced', NOTICE_TEXTS.replacedTitle],
    ['BatchCancelled', NOTICE_TEXTS.batchCancelledTitle],
    ['AssignmentCancelled', NOTICE_TEXTS.assignmentCancelledTitle],
    ['HandedBackElsewhere', NOTICE_TEXTS.handedBackTitle],
  ] as const)('says %s, takes the canvas away and ignores Escape', async (kind, title) => {
    const onTakeAnother = vi.fn();
    await arrange(
      changesCore(CONTENTS)
        .answer('/annotation/get_assignment_notice', done(notice({ kind })))
        .answer('/annotation/get_assignment', assignmentIn('Reassigned')),
      { onTakeAnother },
    );
    const dialog = screen.getByRole('dialog', { name: title });

    await userEvent.keyboard('{Escape}');

    expect(dialog).toBeVisible();
    expect(screen.queryByRole('button', { name: /^Listo, siguiente/u, hidden: true })).toBeNull();
    expect(screen.queryByRole('img', { hidden: true, name: /^Foto/u })).toBeNull();
    await userEvent.click(within(dialog).getByRole('button', { name: NOTICE_TEXTS.takeBatch }));
    expect(onTakeAnother).toHaveBeenCalledOnce();
    expect(screen.getByRole('heading', { name: title })).toBeVisible();
  });

  it.each(['Replaced', 'BatchCancelled', 'AssignmentCancelled'] as const)(
    'gives the reason of %s and says that discarded answers stay in the history',
    async (kind) => {
      await arrange(
        changesCore(CONTENTS)
          .answer(
            '/annotation/get_assignment_notice',
            done(notice({ kind, answers_counted: false })),
          )
          .answer('/annotation/get_assignment', assignmentIn('Cancelled')),
        { batch: { code: 'KUY26-0516-5b02', size: 120 } },
      );

      const dialog = await screen.findByRole('dialog');

      expect(dialog).toHaveTextContent('Motivo: «Reparto lo que falta».');
      expect(dialog).toHaveTextContent('una coordinadora puede contarlas más adelante');
      expect(dialog).toHaveTextContent('fotos y videos');
      expect(dialog).toHaveTextContent('Lote KUY26-0516-5b02');
    },
  );

  it.each([
    [1, 'La de tu bandeja de salida llegará'],
    [3, 'Las 3 de tu bandeja de salida llegarán'],
  ])('counts %i waiting answers of a closed assignment in their number', (count, words) => {
    expect(NOTICE_TEXTS.replaced(null, true, count)).toContain(words);
  });

  const reassigned = (): AnnotationCore =>
    changesCore(CONTENTS)
      .answer('/annotation/get_assignment_notice', done(notice()))
      .answer('/annotation/get_assignment', assignmentIn('Reassigned'));

  it('offers no way out that the opening screen does not give', async () => {
    await arrange(reassigned());

    const dialog = await screen.findByRole('dialog', { name: NOTICE_TEXTS.replacedTitle });

    expect(within(dialog).getByRole('button')).toHaveAccessibleName(NOTICE_TEXTS.understood);
  });

  it('takes her home from «Volver al inicio»', async () => {
    const onHome = vi.fn();
    await arrange(reassigned(), { onHome });

    await userEvent.click(await screen.findByRole('button', { name: NOTICE_TEXTS.home }));

    expect(onHome).toHaveBeenCalledOnce();
  });

  it.each([true, false])(
    'words a hand-back elsewhere only while she hands none back here (%s)',
    async (handingBack) => {
      const core = await arrange(
        changesCore(CONTENTS)
          .answer(
            '/annotation/get_assignment_notice',
            done(notice({ kind: 'HandedBackElsewhere' })),
          )
          .answer('/annotation/get_assignment', assignmentIn('Handed back')),
        { handingBack },
      );
      await waitFor(() => {
        expect(inputsOf(core, '/annotation/get_assignment')).not.toHaveLength(0);
      });

      if (handingBack) {
        await panel();
        expect(screen.queryByRole('dialog')).toBeNull();
      } else {
        expect(
          await screen.findByRole('dialog', { name: NOTICE_TEXTS.handedBackTitle }),
        ).toBeVisible();
      }
    },
  );

  it('tells her the reason and that the answers in her outbox will not count', async () => {
    await arrange(
      changesCore(CONTENTS)
        .answer('/annotation/get_assignment_notice', done(notice()))
        .answer('/annotation/get_assignment', assignmentIn('Reassigned'))
        .answer('/synchronisation/get_outbox_summary', outboxOf(3, 'PT0S')),
    );

    const dialog = await screen.findByRole('dialog', { name: NOTICE_TEXTS.replacedTitle });

    expect(dialog).toHaveAccessibleDescription(
      NOTICE_TEXTS.replaced('Reparto lo que falta', true, 3),
    );
  });

  it.each([
    ['HandedBackElsewhere', 0],
    ['Replaced', 1],
    ['BatchCancelled', 1],
  ] as const)(
    'while she hands the batch back here, tells %s in %i dialogs',
    async (kind, dialogs) => {
      const core = await arrange(
        changesCore(CONTENTS)
          .answer('/annotation/get_assignment_notice', done(notice({ kind })))
          .answer('/annotation/get_assignment', assignmentIn('Reassigned')),
        { handingBack: true },
      );
      await waitFor(() => {
        expect(inputsOf(core, '/annotation/get_assignment')).not.toHaveLength(0);
      });

      await (dialogs === 0 ? panel() : screen.findByRole('dialog'));
      expect(screen.queryAllByRole('dialog')).toHaveLength(dialogs);
    },
  );

  it('says of the answers in her outbox after a hand-back from another computer', async () => {
    await arrange(
      changesCore(CONTENTS)
        .answer(
          '/annotation/get_assignment_notice',
          done(notice({ kind: 'HandedBackElsewhere', reason: null })),
        )
        .answer('/annotation/get_assignment', assignmentIn('Handed back'))
        .answer('/synchronisation/get_outbox_summary', outboxOf(3, 'PT0S')),
    );

    expect(await screen.findByRole('dialog')).toHaveTextContent('Las 3 de tu bandeja de salida');
  });

  it('gives the answered count and the freed space when others completed her sequences', async () => {
    await arrange(
      changesCore(CONTENTS)
        .answer(
          '/annotation/get_assignment_notice',
          done(notice({ kind: 'Completed', reason: null, sequences_left: 0 })),
        )
        .answer('/annotation/get_assignment', assignmentIn('Complete')),
      { batch: { code: 'KUY26-0516-5b02', size: 120 }, onTakeAnother: vi.fn() },
    );

    const dialog = await screen.findByRole('dialog', { name: NOTICE_TEXTS.completedTitle });

    expect(dialog).toHaveTextContent('Tus 78 respuestas siguen registradas y cuentan.');
    expect(dialog).toHaveTextContent(/PACHA liberó 1,8 GB de tu computadora/u);
    expect(dialog).toHaveTextContent('en las que dejaste para luego se pierde');
    const tiles = within(dialog).getByRole('list', { name: 'Tus conteos' });
    expect(tiles).toHaveTextContent(/78.*4.*2/u);
    expect(within(dialog).queryByText(NOTICE_TEXTS.batch('KUY26-0516-5b02'))).toBeNull();
    expect(within(dialog).getByRole('button', { name: NOTICE_TEXTS.takeAnother })).toBeVisible();
  });

  it('counts no zero answers when the core refuses the counts', async () => {
    await arrange(
      changesCore(CONTENTS)
        .answer('/annotation/get_assignment_notice', done(notice({ kind: 'Completed' })))
        .answer('/annotation/get_assignment', assignmentIn('Complete'))
        .answer('/annotation/get_answer_counts', { outcome: CallOutcome.CoreUnavailable }),
    );

    expect(await screen.findByRole('dialog')).toHaveTextContent('Tus respuestas siguen');
  });

  it('gives no notice of «Completada» when the core refuses the assignment', async () => {
    const core = await arrange(
      changesCore(CONTENTS)
        .answer('/annotation/get_assignment_notice', done(notice({ kind: 'Completed' })))
        .answer('/annotation/get_assignment', { outcome: CallOutcome.CoreUnavailable }),
    );
    await panel();

    await waitFor(() => {
      expect(inputsOf(core, '/annotation/get_assignment')).not.toHaveLength(0);
    });

    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('gives no notice for an open assignment that she answered in full, which she ends herself', async () => {
    const core = await arrange(
      changesCore(CONTENTS)
        .answer('/annotation/get_assignment_notice', done(notice({ kind: 'Completed' })))
        .answer('/annotation/get_assignment', assignmentIn('Being worked')),
    );
    await panel();

    await waitFor(() => {
      expect(inputsOf(core, '/annotation/get_assignment').length).toBeGreaterThan(0);
    });

    expect(screen.queryByRole('dialog')).toBeNull();
  });

  const working = (): AnnotationCore =>
    changesCore(CONTENTS).answer('/annotation/get_assignment', assignmentIn('Being worked'));
  const free = async (core: AnnotationCore, reason = 'Reparto lo que falta'): Promise<void> => {
    core.answer(
      '/annotation/get_assignment_notice',
      done(notice({ kind: 'SequencesFreed', reason })),
    );
    await announceNotices(core);
  };
  const freedDialog = () => screen.findByRole('dialog', { name: NOTICE_TEXTS.freedTitle });
  const understood = () =>
    userEvent.click(screen.getByRole('button', { name: NOTICE_TEXTS.understood }));

  it('keeps her marks when her open sequence stays in her batch', async () => {
    const core = await arrange(working());
    await panel();
    await chooseTapir();
    core.answer('/annotation/count_sequences_left', done(57));
    await free(core);
    const dialog = screen.getByRole('dialog', { name: NOTICE_TEXTS.freedTitle });
    const asked = inputsOf(core, '/annotation/get_next_sequence').length;
    expect(dialog).toHaveTextContent('Motivo: «Reparto lo que falta».');
    expect(dialog).toHaveTextContent('Te quedan 57 por responder.');
    expect(dialog).not.toHaveTextContent('se descarta');

    await waitFor(() => {
      expect(screen.getByRole('banner', { hidden: true })).toHaveTextContent('57 por responder');
    });
    await understood();
    // Only the judgement read her next sequence, so «Entendido» asks for nothing more.
    expect(inputsOf(core, '/annotation/get_next_sequence')).toHaveLength(asked);
    await userEvent.click(doneAct());

    await waitFor(() => {
      expect(inputsOf(core, RECORD)).toHaveLength(1);
    });
    expect(required(inputsOf(core, RECORD)[0]).answer.track_answers).not.toHaveLength(0);
    expect(screen.getByRole('dialog', { name: 'Guardada' })).toBeVisible();
    // The check kept her open work, so that the core would give her sequence first.
    const [kept] = inputsOf(core, '/annotation/keep_partial_answer');
    expect(required(kept).partial_answer.sequence).toBe(SEQUENCE.sequence);
    expect(JSON.stringify(required(kept).partial_answer.track_answers)).toContain('value');
  });

  it('claims no loss of an accepted proposal when the core gives another sequence', async () => {
    const core = await arrange(
      withChanges(proposalsCore(CONTENTS)).answer(
        '/annotation/get_assignment',
        assignmentIn('Being worked'),
      ),
    );
    await panel();
    screen.getByRole('region', { name: /^Vista de la secuencia/u }).focus();
    await userEvent.keyboard('{Enter}');
    // The acceptance changed her answer, so PACHA keeps it, and the check must keep nothing more.
    await waitFor(() => {
      expect(inputsOf(core, '/annotation/keep_partial_answer')).toHaveLength(1);
    });
    core
      .answer('/annotation/get_current_answer', done(blankAnswer(SEQUENCE, 0)))
      .answer('/annotation/get_next_sequence', done(NEXT_SEQUENCE));
    await free(core);

    expect(await freedDialog()).not.toHaveTextContent('se descarta');
    expect(inputsOf(core, '/annotation/keep_partial_answer')).toHaveLength(1);
  });

  it.each([
    ['her saved answer', '/annotation/get_current_answer'],
    ['the keeping of her work', '/annotation/keep_partial_answer'],
    ['the next sequence', '/annotation/get_next_sequence'],
    ['the media wait', '/media/get_media_wait'],
  ] as const)('claims no loss and keeps her marks when %s fails', async (_, path) => {
    const core = await arrange(working());
    await panel();
    await chooseTapir();
    // Another next sequence would say that hers was freed, were every read to succeed.
    core
      .answer(
        '/annotation/get_next_sequence',
        done({ ...SEQUENCE, sequence: NEXT_SEQUENCE.sequence }),
      )
      .answer(path, { outcome: CallOutcome.CoreUnavailable });
    await free(core);

    expect(await freedDialog()).not.toHaveTextContent('se descarta');
    await understood();

    expect(tapir()).toBeChecked();
  });

  it('claims no loss while a sequence waits for photos that arrive during the check', async () => {
    class Arriving extends AnnotationCore {
      override call<P extends OperationPath>(
        path: P,
        input: OperationInput<P>,
      ): Promise<OperationResult<P>> {
        const result = super.call(path, input);
        if (path === '/annotation/get_next_sequence') {
          this.answer('/media/get_media_wait', waitOf(0));
        }
        return result;
      }
    }
    const core = await arrange(
      withChanges(sequenceCore(CONTENTS, SEQUENCE, undefined, new Arriving())).answer(
        '/annotation/get_assignment',
        assignmentIn('Being worked'),
      ),
    );
    await panel();
    await chooseTapir();
    // The core gives first the sequence whose photos arrived, ahead of the one that she has open.
    core
      .answer('/annotation/get_next_sequence', done(NEXT_SEQUENCE))
      .answer('/media/get_media_wait', waitOf(2, 40_000_000_000));
    await free(core);

    expect(await freedDialog()).not.toHaveTextContent('se descarta');
    const asked = inputsOf(core, '/annotation/get_next_sequence').length;
    await understood();

    expect(inputsOf(core, '/annotation/get_next_sequence')).toHaveLength(asked);
    expect(tapir()).toBeChecked();
  });

  it('says that her work is lost when nothing is left to answer, also while media wait', async () => {
    const core = await arrange(working());
    await panel();
    core
      .answer('/annotation/get_next_sequence', done(null))
      .answer('/media/get_media_wait', waitOf(2, 40_000_000_000));
    await free(core);

    expect(await freedDialog()).toHaveTextContent('se descarta');
  });

  it('keeps no work of hers before her fields are read, so none set aside is replaced', async () => {
    const core = await arrange(
      working().answer('/annotation/list_fields_to_answer', {
        outcome: CallOutcome.CoreUnavailable,
      }),
    );
    await screen.findByText(ANSWER_TEXTS.readFailed, { exact: false });
    await free(core);

    await freedDialog();

    expect(inputsOf(core, '/annotation/keep_partial_answer')).toHaveLength(0);
  });

  it('judges a sequence with no animal too, and keeps no blank of hers for it', async () => {
    const people = { ...SEQUENCE, tracks: [PERSON_TRACK] };
    const core = await arrange(
      changesCore(CONTENTS, people).answer(
        '/annotation/get_assignment',
        assignmentIn('Being worked'),
      ),
    );
    await screen.findByRole('button', { name: COMMENT_TEXTS.add });
    core.answer(
      '/annotation/get_next_sequence',
      done({ ...people, sequence: NEXT_SEQUENCE.sequence }),
    );
    await free(core);

    expect(await freedDialog()).toHaveTextContent('se descarta');
    expect(required(inputsOf(core, '/annotation/keep_partial_answer')[0])).toMatchObject({
      partial_answer: { sequence: SEQUENCE.sequence, blank: false, track_answers: [] },
    });
  });

  it('words no notice of a freeing before it knows whether her sequence was freed', async () => {
    class SlowKeeping extends AnnotationCore {
      override call<P extends OperationPath>(
        path: P,
        input: OperationInput<P>,
      ): Promise<OperationResult<P>> {
        const result = super.call(path, input);
        return path === '/annotation/keep_partial_answer'
          ? new Promise<never>(() => undefined)
          : result;
      }
    }
    const core = await arrange(
      withChanges(sequenceCore(CONTENTS, SEQUENCE, undefined, new SlowKeeping())).answer(
        '/annotation/get_assignment',
        assignmentIn('Being worked'),
      ),
    );
    await panel();
    await free(core);

    await waitFor(() => {
      expect(inputsOf(core, '/annotation/keep_partial_answer')).toHaveLength(1);
    });
    await expect(screen.findByRole('dialog', undefined, { timeout: 100 })).rejects.toThrow();
  });

  it('says that her work is lost when the freeing closed the assignment (UC-02 E10)', async () => {
    const core = await arrange(working());
    await panel();
    // The core keeps no work of hers for a closed assignment.
    core
      .answer('/annotation/get_assignment', assignmentIn('Complete'))
      .answer('/annotation/keep_partial_answer', {
        outcome: CallOutcome.Refused,
        refusal: { status: 409, body: { exception: 'AssignmentNoLongerOpen' } },
      } as const);
    await free(core);

    expect(await freedDialog()).toHaveTextContent('se descarta');
  });

  it('speaks of no lost work when no sequence was open at the freeing', async () => {
    const core = await arrange(changesCore(CONTENTS, null));
    core.answer('/annotation/get_assignment', assignmentIn('Complete'));
    await free(core);

    expect(await freedDialog()).not.toHaveTextContent('se descarta');
  });

  it('says that her work is lost and shows the next sequence when hers was freed', async () => {
    const core = await arrange(working());
    await panel();
    core.answer(
      '/annotation/get_next_sequence',
      done({ ...SEQUENCE, sequence: NEXT_SEQUENCE.sequence }),
    );
    await free(core);
    const dialog = await freedDialog();
    expect(dialog).toHaveTextContent('Lo que hiciste en esta secuencia se descarta');
    const asked = inputsOf(core, '/annotation/get_next_sequence').length;
    const counted = inputsOf(core, '/annotation/count_sequences_left').length;
    expect(counted).toBeGreaterThan(1);

    await understood();

    await waitFor(() => {
      expect(inputsOf(core, '/annotation/get_next_sequence')).toHaveLength(asked + 1);
    });
    await panel();
    expect(screen.getByRole('region', { name: TEXTS.screenLabel })).toHaveFocus();
  });

  it('judges a second freeing with another reason anew', async () => {
    const core = await arrange(working());
    await panel();
    core.answer(
      '/annotation/get_next_sequence',
      done({ ...SEQUENCE, sequence: NEXT_SEQUENCE.sequence }),
    );
    await free(core);
    expect(await freedDialog()).toHaveTextContent('se descarta');
    await understood();
    await panel();

    await free(core, 'Otra persona las toma');

    const second = await screen.findByRole('dialog');
    expect(second).toHaveTextContent('Otra persona las toma');
    expect(second).not.toHaveTextContent('se descarta');
  });

  it('keeps a notice that she has not closed when a later read finds none', async () => {
    const core = await arrange(working());
    await panel();
    await free(core);
    await freedDialog();
    const read = inputsOf(core, '/media/get_media_wait').length;
    core.answer('/annotation/get_assignment_notice', { outcome: CallOutcome.CoreUnavailable });

    await announceNotices(core);

    await waitFor(() => {
      expect(inputsOf(core, '/media/get_media_wait').length).toBeGreaterThan(read);
    });
    expect(screen.getByRole('dialog', { name: NOTICE_TEXTS.freedTitle })).toBeVisible();
  });

  it('reads the notice and the waits again at each next sequence', async () => {
    const core = await arrange();
    await panel();
    const notices = inputsOf(core, '/annotation/get_assignment_notice').length;
    const waits = inputsOf(core, '/media/get_media_wait').length;
    core.answer('/annotation/get_next_sequence', done(NEXT_SEQUENCE));
    await userEvent.click(blankAct());

    await userEvent.click(await screen.findByRole('button', { name: SAVE_TEXTS.next }));

    await waitFor(() => {
      expect(inputsOf(core, '/media/get_media_wait').length).toBeGreaterThan(waits);
    });
    expect(inputsOf(core, '/annotation/get_assignment_notice').length).toBeGreaterThan(notices);
  });

  it('closes the assignment when the freed sequences were all she had left', async () => {
    await arrange(
      changesCore(CONTENTS)
        .answer(
          '/annotation/get_assignment_notice',
          done(notice({ kind: 'SequencesFreed', sequences_left: 0 })),
        )
        .answer('/annotation/get_assignment', assignmentIn('Complete')),
    );

    const dialog = await screen.findByRole('dialog', { name: NOTICE_TEXTS.freedTitle });

    expect(dialog).toHaveTextContent('tu asignación quedó Completada');
    expect(screen.queryByRole('button', { name: /^Listo, siguiente/u, hidden: true })).toBeNull();
  });

  it('gives no notice for the batch that she ended herself (UC-02 V12)', async () => {
    const core = await arrange(
      changesCore(CONTENTS, null)
        .answer('/annotation/get_assignment', assignmentIn('Being worked'))
        .answer('/annotation/end_batch', done(undefined)),
    );
    const question = await screen.findByRole('dialog', { name: END_TEXTS.question });
    await userEvent.click(await within(question).findByRole('button', { name: END_TEXTS.end }));
    await screen.findByRole('dialog', { name: END_TEXTS.ended });
    const read = inputsOf(core, '/annotation/get_assignment_notice').length;
    core
      .answer('/annotation/get_assignment_notice', done(notice({ kind: 'Completed' })))
      .answer('/annotation/get_assignment', assignmentIn('Complete'));

    await announceNotices(core);

    await waitFor(() => {
      expect(inputsOf(core, '/annotation/get_assignment_notice').length).toBeGreaterThan(read);
    });
    expect(screen.queryByRole('dialog', { name: NOTICE_TEXTS.completedTitle })).toBeNull();
  });

  it('opens no dialog for a kind of notice that the canvas does not show', async () => {
    const core = await arrange(
      changesCore(CONTENTS).answer(
        '/annotation/get_assignment_notice',
        done(notice({ kind: 'ComputerAdded' })),
      ),
    );
    await panel();

    await waitFor(() => {
      expect(inputsOf(core, '/annotation/get_assignment_notice')).not.toHaveLength(0);
    });

    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('says nothing of freed space when others completed it and nothing was freed', async () => {
    await arrange(
      changesCore(CONTENTS)
        .answer('/annotation/get_assignment_notice', done(notice({ kind: 'Completed' })))
        .answer('/annotation/get_assignment', assignmentIn('Complete'))
        .answer('/annotation/get_space_freed', done(0)),
    );

    const dialog = await screen.findByRole('dialog', { name: NOTICE_TEXTS.completedTitle });

    expect(dialog).not.toHaveTextContent('liberó');
  });

  it('closes a freeing notice of an open assignment with Escape', async () => {
    await arrange(
      changesCore(CONTENTS)
        .answer('/annotation/get_assignment_notice', done(notice({ kind: 'SequencesFreed' })))
        .answer('/annotation/get_assignment', assignmentIn('Being worked')),
    );
    await screen.findByRole('dialog', { name: NOTICE_TEXTS.freedTitle });

    await userEvent.keyboard('{Escape}');

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).toBeNull();
    });
  });

  it('takes «Luego» and «Devolver el lote» away from a closed assignment', async () => {
    const core = await arrange(changesCore(CONTENTS), { onHandBack: vi.fn() });
    await panel();
    expect(screen.getByRole('button', { name: /^Luego/u })).toBeVisible();
    core
      .answer('/annotation/get_assignment_notice', done(notice()))
      .answer('/annotation/get_assignment', assignmentIn('Reassigned'));

    await announceNotices(core);

    await screen.findByRole('dialog', { name: NOTICE_TEXTS.replacedTitle });
    expect(screen.queryByRole('button', { name: /^Luego/u, hidden: true })).toBeNull();
    expect(screen.queryByRole('button', { name: /^Devolver el lote/u, hidden: true })).toBeNull();
  });

  it('reads the notice again when the notices list changes', async () => {
    const core = await arrange();
    await panel();
    core
      .answer('/annotation/get_assignment_notice', done(notice()))
      .answer('/annotation/get_assignment', assignmentIn('Reassigned'));

    await announceNotices(core);

    expect(await screen.findByRole('dialog', { name: NOTICE_TEXTS.replacedTitle })).toBeVisible();
  });

  it('says that a field became restricted and takes it off her panel (UC-02 E15)', async () => {
    const core = await arrange();
    await screen.findByRole('radiogroup', { name: 'Sexo' });
    core.answer(
      '/annotation/list_fields_to_answer',
      done(FIELDS.filter((field) => field.name !== 'Sexo')),
    );

    await announceNotices(core);

    const dialog = await screen.findByRole('dialog', { name: NOTICE_TEXTS.restrictedTitle });
    expect(dialog).toHaveTextContent('La coordinadora marcó «Sexo» como restringido.');
    expect(screen.queryByRole('radiogroup', { name: 'Sexo', hidden: true })).toBeNull();
  });

  it('tells a restriction that came before the canvas opened and keeps her sequence (UC-02 E15)', async () => {
    const core = await arrange(
      changesCore(CONTENTS)
        .answer(
          '/annotation/get_assignment_notice',
          done(notice({ kind: 'FieldRestricted', reason: null })),
        )
        .answer('/annotation/get_assignment', assignmentIn('Being worked')),
    );
    const dialog = await screen.findByRole('dialog', { name: NOTICE_TEXTS.restrictedTitle });
    expect(dialog).toHaveTextContent(NOTICE_TEXTS.restricted([], 0));
    const asked = inputsOf(core, '/annotation/get_next_sequence').length;
    const read = inputsOf(core, '/annotation/get_assignment_notice').length;

    await userEvent.click(
      within(dialog).getByRole('button', { name: NOTICE_TEXTS.keepAnnotating }),
    );
    await announceNotices(core);

    await waitFor(() => {
      expect(inputsOf(core, '/annotation/get_assignment_notice').length).toBeGreaterThan(read);
    });
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(inputsOf(core, '/annotation/get_next_sequence')).toHaveLength(asked);
    expect(screen.getByRole('button', { name: /^Listo, siguiente/u })).toBeVisible();
  });

  const restrict = async (core: AnnotationCore): Promise<void> => {
    core.answer(
      '/annotation/get_assignment_notice',
      done(notice({ kind: 'FieldRestricted', reason: null })),
    );
    await announceNotices(core);
  };
  const keepAnnotating = () =>
    userEvent.click(screen.getByRole('button', { name: NOTICE_TEXTS.keepAnnotating }));
  const another = done({ ...SEQUENCE, sequence: NEXT_SEQUENCE.sequence });

  it.each([
    ['reads the next sequence', 'nothing is left to answer on it', another, 0, 1],
    ['keeps her sequence', 'other fields of it are open', done(SEQUENCE), 0, 0],
    ['keeps her sequence', 'another one comes while a sequence waits', another, 2, 0],
  ] as const)('%s after a restriction when %s (UC-02 E15)', async (_, __, next, waiting, reads) => {
    const core = await arrange(
      changesCore(CONTENTS)
        .answer('/annotation/get_assignment', assignmentIn('Being worked'))
        .answer('/synchronisation/get_outbox_summary', outboxOf(2, 'PT0S')),
    );
    await panel();
    core
      .answer('/annotation/get_next_sequence', next)
      .answer('/media/get_media_wait', waitOf(waiting, 40_000_000_000));
    await restrict(core);
    const dialog = await screen.findByRole('dialog', { name: NOTICE_TEXTS.restrictedTitle });
    expect(dialog).toHaveTextContent('Lo que tu bandeja de salida traiga en ese campo');
    const asked = inputsOf(core, '/annotation/get_next_sequence').length;

    await keepAnnotating();

    await panel();
    expect(inputsOf(core, '/annotation/get_next_sequence')).toHaveLength(asked + reads);
  });

  it('judges a later restriction anew', async () => {
    class SecondCheckNeverEnds extends AnnotationCore {
      private kept = 0;

      override call<P extends OperationPath>(
        path: P,
        input: OperationInput<P>,
      ): Promise<OperationResult<P>> {
        const result = super.call(path, input);
        if (path !== '/annotation/keep_partial_answer') {
          return result;
        }
        this.kept += 1;
        return this.kept === 1 ? result : new Promise<never>(() => undefined);
      }
    }
    const core = await arrange(
      withChanges(sequenceCore(CONTENTS, SEQUENCE, undefined, new SecondCheckNeverEnds())).answer(
        '/annotation/get_assignment',
        assignmentIn('Being worked'),
      ),
    );
    await screen.findByRole('radiogroup', { name: 'Sexo' });
    const without = (...names: string[]) =>
      done(FIELDS.filter((field) => !names.includes(field.name)));
    core.answer('/annotation/list_fields_to_answer', without('Sexo'));
    await announceNotices(core);
    await screen.findByRole('dialog', { name: NOTICE_TEXTS.restrictedTitle });
    await keepAnnotating();

    core.answer('/annotation/list_fields_to_answer', without('Sexo', 'Qué hace'));
    await announceNotices(core);

    await waitFor(() => {
      expect(inputsOf(core, '/annotation/keep_partial_answer')).toHaveLength(2);
    });
    await expect(screen.findByRole('dialog', undefined, { timeout: 100 })).rejects.toThrow();
  });

  it('tells a restriction once when the fields read and the core both report it (UC-02 E15)', async () => {
    const core = await arrange(
      changesCore(CONTENTS).answer('/annotation/get_assignment', assignmentIn('Being worked')),
    );
    await screen.findByRole('radiogroup', { name: 'Sexo' });
    core
      .answer(
        '/annotation/list_fields_to_answer',
        done(FIELDS.filter((field) => field.name !== 'Sexo')),
      )
      .answer(
        '/annotation/get_assignment_notice',
        done(notice({ kind: 'FieldRestricted', reason: null })),
      );
    await announceNotices(core);
    const dialog = await screen.findByRole('dialog', { name: NOTICE_TEXTS.restrictedTitle });
    await waitFor(() => {
      expect(dialog).toHaveTextContent('«Sexo» como restringido');
    });
    const read = inputsOf(core, '/annotation/get_assignment_notice').length;

    await userEvent.click(
      within(dialog).getByRole('button', { name: NOTICE_TEXTS.keepAnnotating }),
    );
    await announceNotices(core);

    await waitFor(() => {
      expect(inputsOf(core, '/annotation/get_assignment_notice').length).toBeGreaterThan(read);
    });
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('names two restricted fields in the plural and what the outbox brings (UC-02 E15)', () => {
    const words = NOTICE_TEXTS.restricted(['Sexo', 'Conducta'], 2);

    expect(words).toMatch(/^La coordinadora marcó «Sexo», «Conducta» como restringidos/u);
    expect(words).toContain('en el historial, sin contar');
    expect(NOTICE_TEXTS.restricted(['Sexo'], 0)).not.toContain('bandeja');
  });
});

describe('the waits of a lost connection and of missing media (UC-02 E3, E11)', () => {
  const offlineCore = (waiting = 2, due = true): AnnotationCore =>
    changesCore(CONTENTS)
      .answer('/synchronisation/get_exchange_status', exchangeOf('NotConnected'))
      .answer('/synchronisation/get_outbox_summary', outboxOf(waiting, 'PT1H5M', due));
  const line = /hora sin conexión/u;

  it('reminds her once after an hour offline and explains the wait in «Por enviar»', async () => {
    const core = await arrange(offlineCore());
    expect(await screen.findByText(OFFLINE_TEXTS.reminder(1, 2))).toBeVisible();
    await userEvent.click(screen.getByRole('button', { name: OFFLINE_TEXTS.see(2) }));
    const dialog = screen.getByRole('dialog', { name: OFFLINE_TEXTS.title });
    expect(dialog).toHaveAccessibleDescription(OFFLINE_TEXTS.explain(2, '1 h 05 min'));
    await userEvent.click(within(dialog).getByRole('button', { name: OFFLINE_TEXTS.understood }));
    await userEvent.click(screen.getByRole('button', { name: 'Cerrar el aviso' }));
    const read = inputsOf(core, '/media/get_media_wait').length;

    await announceNotices(core);

    await waitFor(() => {
      expect(inputsOf(core, '/media/get_media_wait').length).toBeGreaterThan(read);
    });
    expect(screen.queryByText(line)).toBeNull();
  });

  it.each([
    [
      'a connected computer',
      () => offlineCore().answer('/synchronisation/get_exchange_status', exchangeOf('Succeeded')),
    ],
    [
      'a full cloud store',
      () => offlineCore().answer('/synchronisation/get_exchange_status', exchangeOf('StoreFull')),
    ],
    [
      'an exchange that stopped halfway',
      () =>
        offlineCore().answer('/synchronisation/get_exchange_status', exchangeOf('StoppedHalfway')),
    ],
    ['no answer to send', () => offlineCore(0)],
    ['less than an hour', () => offlineCore(2, false)],
    [
      'a closed assignment',
      () =>
        offlineCore()
          .answer('/annotation/get_assignment_notice', done(notice()))
          .answer('/annotation/get_assignment', assignmentIn('Reassigned')),
    ],
  ])('reminds her of nothing with %s', async (why, make) => {
    const core = await arrange(make());

    await (why === 'a closed assignment'
      ? screen.findByRole('dialog', { name: NOTICE_TEXTS.replacedTitle })
      : panel());
    await waitFor(() => {
      expect(inputsOf(core, '/synchronisation/get_exchange_status')).not.toHaveLength(0);
    });

    await expect(screen.findByText(line, undefined, { timeout: 100 })).rejects.toThrow();
  });

  const stalledCore = (core = new AnnotationCore()): AnnotationCore =>
    stalled(withChanges(sequenceCore(CONTENTS, SEQUENCE, undefined, core)));
  const waitingTitle = (count = 12) =>
    screen.findByRole('heading', { name: OFFLINE_TEXTS.waitingTitle(count) });

  it('says why sequences wait when the next one has no photo here and no connection', async () => {
    const core = await arrange(stalledCore());

    expect(await waitingTitle()).toBeVisible();

    expect(
      screen.getByText(`${OFFLINE_TEXTS.waitingOffline} ${OFFLINE_TEXTS.needConnection}`),
    ).toBeVisible();
    // She answers no sequence that she cannot see, and no photo of it counts as broken.
    expect(screen.queryByRole('button', { name: /^Listo, siguiente/u })).toBeNull();
    expect(inputsOf(core, '/media/send_sequence_to_repair')).toHaveLength(0);
  });

  it('shows the photos once the connection is back', async () => {
    const core = await arrange(stalledCore());
    await waitingTitle();
    for (const view of SEQUENCE.media) {
      core.file(view.medium, done(fileOf(view, 'AAEC')));
    }
    core
      .answer('/synchronisation/get_exchange_status', exchangeOf('Succeeded'))
      .answer('/media/get_media_wait', waitOf(0));

    await announceNotices(core);

    expect(await screen.findByRole('img', { name: /^Foto 1/u })).toBeVisible();
  });

  it.each([
    ['sends to repair', 'a file that is here does not open', 'AAEC', exchangeOf('NotConnected'), 1],
    ['sends to repair', 'no file comes while connected', null, exchangeOf('Succeeded'), 1],
    [
      'sends nothing to repair',
      'the connection cannot be read',
      null,
      { outcome: CallOutcome.CoreUnavailable },
      0,
    ],
  ] as const)('%s when %s', async (_, __, content, status, repairs) => {
    const [first] = MEDIA;
    const core = await arrange(
      changesCore(CONTENTS)
        .file(required(first).medium, done(fileOf(required(first), content, false)))
        .answer('/synchronisation/get_exchange_status', status),
    );

    await waitFor(() => {
      expect(inputsOf(core, '/synchronisation/get_exchange_status')).not.toHaveLength(0);
    });
    await screen.findByRole('alert').catch(() => undefined);

    await waitFor(() => {
      expect(inputsOf(core, '/media/send_sequence_to_repair')).toHaveLength(repairs);
    });
  });

  it('sends to repair a photo that still does not come once the connection is back', async () => {
    const core = await arrange(stalledCore());
    await waitingTitle();
    core.answer('/synchronisation/get_exchange_status', exchangeOf('Succeeded'));

    await announceNotices(core);

    await waitFor(() => {
      expect(inputsOf(core, '/media/send_sequence_to_repair')).toHaveLength(1);
    });
  });

  it('reads the waits again when a photo turns out not to be here', async () => {
    class LateWait extends AnnotationCore {
      private fetches = 0;

      override call<P extends OperationPath>(
        path: P,
        input: OperationInput<P>,
      ): Promise<OperationResult<P>> {
        this.fetches += path === '/media/get_medium' ? 1 : 0;
        // The photo is missed after the reads of the new sequence, when the screen last read the
        // waits.
        if (path === '/synchronisation/get_exchange_status' && this.fetches >= 2) {
          this.answer('/media/get_media_wait', waitOf(12));
        }
        return super.call(path, input);
      }
    }
    const core = stalledCore(new LateWait()).answer('/media/get_media_wait', waitOf(0));

    await arrange(core);

    expect(await waitingTitle()).toBeVisible();
  });

  it('keeps the sequence and says that a later photo waits for the connection', async () => {
    const [, second] = MEDIA;
    const core = await arrange(
      changesCore(CONTENTS)
        .file(required(second).medium, done(fileOf(required(second), null, false)))
        .answer('/synchronisation/get_exchange_status', exchangeOf('NotConnected'))
        .answer('/media/get_media_wait', waitOf(12)),
    );
    await panel();

    await userEvent.click(screen.getByRole('button', { name: TEXTS.nextMedium }));

    expect(await screen.findByText(OFFLINE_TEXTS.awaited('still'))).toBeVisible();
    await waitFor(() => {
      expect(screen.getByRole('banner')).toHaveTextContent('12 esperan sus fotos');
    });
    expect(screen.queryByRole('heading', { name: OFFLINE_TEXTS.waitingTitle(12) })).toBeNull();
    expect(inputsOf(core, '/media/send_sequence_to_repair')).toHaveLength(0);
  });

  const screenRegion = () => screen.getByRole('region', { name: TEXTS.screenLabel });
  const toMedium = (name: string) => userEvent.click(screen.getByRole('button', { name }));
  // She goes back to a photo that is not here any more. The screen then reads the file, the
  // connection and the waits, and renders at each answer. With five runs to a processor, a timed
  // wait for what it says took up to 1 s (rule 12 of docs/testing.md, D-1119).
  const backToLostPhoto = async (): Promise<void> => {
    const back = screen.getByRole('button', { name: TEXTS.previousMedium });
    // A real click also gives its button the focus, and `fireEvent` does not.
    back.focus();
    await renderWithAnswers(() => {
      fireEvent.click(back);
    });
  };
  // She looks at the second photo, the connection drops and she goes back to the first one.
  const dropAndGoBack = async (core: AnnotationCore): Promise<void> => {
    const [first] = MEDIA;
    await toMedium(TEXTS.nextMedium);
    await screen.findByRole('img', { name: /^Foto 2/u });
    core
      .file(required(first).medium, done(fileOf(required(first), null, false)))
      .answer('/synchronisation/get_exchange_status', exchangeOf('NotConnected'))
      .answer('/media/get_media_wait', waitOf(12));
    await backToLostPhoto();
  };
  const reconnect = (core: AnnotationCore): void => {
    for (const view of SEQUENCE.media) {
      core.file(view.medium, done(fileOf(view, 'AAEC')));
    }
    core
      .answer('/synchronisation/get_exchange_status', exchangeOf('Succeeded'))
      .answer('/media/get_media_wait', waitOf(0));
  };
  const savedTapir: SequenceToAnswer = {
    ...SEQUENCE,
    tracks: [
      {
        ...required(TRACKS[0]),
        field_answers: [
          {
            field: FIELD_IDS.species,
            kind: 'value',
            value: required(SPECIES_CHOICES[0]).value,
            doubt: null,
            model: null,
            origin: 'ChosenByAnnotator',
          },
        ],
      },
    ],
  };
  const setupMark = () => screen.getByRole('checkbox', { name: COMMENT_TEXTS.cameraSetup });

  it.each([
    ['chose a species', SEQUENCE, chooseTapir, () => expect(tapir()).toBeChecked()],
    [
      'raised the count of a saved answer',
      savedTapir,
      () => userEvent.click(screen.getByRole('button', { name: ANSWER_TEXTS.biggerGroup })),
      () => expect(screen.getByRole('spinbutton', { name: 'Cuántos' })).toHaveValue(2),
    ],
    [
      'opened the box of a comment',
      SEQUENCE,
      () => userEvent.click(screen.getByRole('button', { name: COMMENT_TEXTS.add })),
      () => expect(screen.getByRole('textbox', { name: COMMENT_TEXTS.label })).toBeVisible(),
    ],
    [
      'ticked the camera mark',
      SEQUENCE,
      () => userEvent.click(setupMark()),
      () => expect(setupMark()).toBeChecked(),
    ],
    [
      'moved the end of a saved stretch',
      savedEating,
      moveEnd,
      () =>
        expect(
          screen.getByRole('slider', { name: TRACK_TEXTS.spanEnd('Come', 'Animal 1') }),
        ).toHaveAttribute('aria-valuetext', '0:00,3'),
    ],
  ] as const)(
    'keeps what she marked through a wait when she %s (UC-02 E3)',
    async (_, sequence, act, stillMarked) => {
      const core = await arrange(
        changesCore(CONTENTS, sequence).answer(
          '/annotation/get_people_in_sequence',
          done({ media_not_public: [], people_count: 1 }),
        ),
      );
      await panel();
      await screen.findByRole('checkbox', { name: COMMENT_TEXTS.cameraSetup });
      await act();

      await dropAndGoBack(core);

      expect(await screen.findByText(OFFLINE_TEXTS.awaited('still'))).toBeVisible();
      await waitFor(() => {
        expect(screen.getByRole('banner')).toHaveTextContent('12 esperan sus fotos');
      });
      stillMarked();
      reconnect(core);
      await announceNotices(core);
      // The photo comes without a move of hers once the connection is back.
      expect(await screen.findByRole('img', { name: /^Foto 1/u })).toBeVisible();
      stillMarked();
    },
  );

  it('gives the focus to the screen when the stage of a wait takes the photo away', async () => {
    const core = await arrange(changesCore(CONTENTS));
    await panel();

    await dropAndGoBack(core);

    expect(await waitingTitle()).toBeVisible();
    await waitFor(() => {
      expect(screenRegion()).toHaveFocus();
    });
  });

  it.each([
    ['gives the screen', OFFLINE_TEXTS.retry, TEXTS.screenLabel],
    ['leaves «Atajos»', SHORTCUT_TEXTS.buttonLabel, SHORTCUT_TEXTS.buttonLabel],
  ])('%s the focus when the connection ends the stage of a wait', async (_, from, to) => {
    const core = await arrange(stalledCore());
    await waitingTitle();
    screen.getByRole('button', { name: from }).focus();
    reconnect(core);

    await announceNotices(core);

    await screen.findByRole('img', { name: /^Foto 1/u });
    expect(document.activeElement).toHaveAccessibleName(to);
  });

  it.each([
    [
      'a failed read',
      () =>
        changesCore(CONTENTS).answer('/annotation/get_next_sequence', {
          outcome: CallOutcome.CoreUnavailable,
        }),
      TEXTS.retry,
    ],
    ['the stage of a wait', () => stalledCore(), OFFLINE_TEXTS.retry],
  ])('gives the focus to the screen when she reads again after %s', async (_, make, button) => {
    const core = await arrange(make());
    const retry = await screen.findByRole('button', { name: button });
    reconnect(core);
    core.answer('/annotation/get_next_sequence', done(SEQUENCE));

    retry.focus();
    await userEvent.keyboard('{Enter}');

    await screen.findByRole('img', { name: /^Foto 1/u });
    await waitFor(() => {
      expect(screenRegion()).toHaveFocus();
    });
  });

  it('shows the stage of the wait when the first photo with a file to ask for is not here', async () => {
    const [first, second] = MEDIA;
    const erased: SequenceToAnswer = {
      ...SEQUENCE,
      media: [{ ...required(first), state: 'erased' }, ...MEDIA.slice(1)],
    };
    await arrange(
      changesCore(CONTENTS, erased)
        .file(required(second).medium, done(fileOf(required(second), null, false)))
        .answer('/synchronisation/get_exchange_status', exchangeOf('NotConnected'))
        .answer('/media/get_media_wait', waitOf(12)),
    );
    await panel();

    await toMedium(TEXTS.nextMedium);

    expect(await waitingTitle()).toBeVisible();
  });

  it('reads the next sequence after a freeing over the stage of a wait', async () => {
    const photo = { ...required(MEDIA[0]), medium: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f600999' };
    const core = await arrange(
      stalledCore()
        .answer('/annotation/get_assignment', assignmentIn('Being worked'))
        .file(photo.medium, done(fileOf(photo, 'AAEC'))),
    );
    await waitingTitle();
    core
      .answer('/annotation/get_next_sequence', done({ ...NEXT_SEQUENCE, media: [photo] }))
      .answer(
        '/annotation/get_assignment_notice',
        done(notice({ kind: 'SequencesFreed', reason: null })),
      );
    await announceNotices(core);

    await userEvent.click(await screen.findByRole('button', { name: NOTICE_TEXTS.understood }));

    expect(await screen.findByRole('img', { name: /^Foto 1/u })).toBeVisible();
  });

  const refused = (status: number, exception: string) =>
    ({ outcome: CallOutcome.Refused, refusal: { status, body: { exception } } }) as const;

  it.each([
    [
      'waits for a file that is not here',
      'the store does not answer',
      null,
      refused(503, 'CloudStoreUnavailable'),
      OFFLINE_TEXTS.waitingTitle(12),
    ],
    [
      'calls broken a file that is here',
      'the store does not answer',
      'AAEC',
      refused(503, 'CloudStoreUnavailable'),
      'Esta foto no se abre.',
    ],
    [
      'calls broken a file that is not here',
      'the repair is refused for another reason',
      null,
      refused(503, 'CoreStopping'),
      'Esta foto no se abre.',
    ],
  ])('%s when %s (UC-02 E3)', async (_, __, content, refusal, words) => {
    const [first] = MEDIA;
    const core = await arrange(
      changesCore(CONTENTS)
        .file(required(first).medium, done(fileOf(required(first), content, false)))
        .answer('/media/send_sequence_to_repair', refusal as never)
        .answer('/media/get_media_wait', waitOf(12, 40_000_000_000)),
    );

    await waitFor(() => {
      expect(inputsOf(core, '/media/send_sequence_to_repair')).toHaveLength(1);
    });
    await waitFor(() => {
      expect(screen.getByRole('banner')).toHaveTextContent('12 esperan sus fotos');
    });

    expect(await screen.findByText(words)).toBeVisible();
  });

  // The core refuses the repair as it does once the store stopped answering, while the last
  // exchange still says that it connected.
  const silentStore = (): AnnotationCore =>
    changesCore(CONTENTS)
      .answer('/media/send_sequence_to_repair', refused(503, 'CloudStoreUnavailable') as never)
      .answer('/media/get_media_wait', waitOf(12, 40_000_000_000));
  const loseFirstPhoto = (core: AnnotationCore): void => {
    const [first] = MEDIA;
    core.file(required(first).medium, done(fileOf(required(first), null, false)));
  };
  // She chooses a species, looks at the second photo and comes back to a first one that is gone.
  const chooseAndLoseFirst = async (core: AnnotationCore): Promise<void> => {
    await panel();
    await chooseTapir();
    await toMedium(TEXTS.nextMedium);
    await screen.findByRole('img', { name: /^Foto 2/u });
    loseFirstPhoto(core);
    await backToLostPhoto();
    expect(screen.getByText(OFFLINE_TEXTS.awaited('still'))).toBeVisible();
  };

  it.each([
    [
      'the stage of the wait',
      async (core: AnnotationCore) => {
        loseFirstPhoto(core);
        await arrange(core);
        await waitingTitle();
      },
      (): void => undefined,
    ],
    [
      'the wait of a photo after her choice',
      async (core: AnnotationCore) => {
        await arrange(core);
        await chooseAndLoseFirst(core);
      },
      () => expect(tapir()).toBeChecked(),
    ],
  ] as const)(
    'ends %s at a change of the notices list, although no exchange failed (UC-02 E3)',
    async (_, meetTheWait, stillMarked) => {
      const core = silentStore();
      await meetTheWait(core);
      reconnect(core);
      // Sequences still wait, so the end of every wait is not what ends this one.
      core.answer('/media/get_media_wait', waitOf(11, 40_000_000_000));

      await announceNotices(core);

      expect(await screen.findByRole('img', { name: /^Foto 1/u })).toBeVisible();
      stillMarked();
    },
  );

  it('asks for no file at a change of the notices list while offline (UC-02 E3)', async () => {
    const core = await arrange(stalledCore());
    await waitingTitle();
    const photos = inputsOf(core, '/media/get_medium').length;
    const reads = inputsOf(core, '/media/get_media_wait').length;

    await announceNotices(core);

    // A photo that the screen asked for again would be asked for before the waits are read.
    await waitFor(() => {
      expect(inputsOf(core, '/media/get_media_wait').length).toBeGreaterThan(reads);
    });
    expect(inputsOf(core, '/media/get_medium')).toHaveLength(photos);
  });

  it('calls broken a damaged photo while another photo waits (UC-02 E1, E3)', async () => {
    const [, second] = MEDIA;
    const core = await arrange(silentStore());
    await chooseAndLoseFirst(core);
    core.file(required(second).medium, done(fileOf(required(second), 'AAEC', false)));

    await toMedium(TEXTS.nextMedium);

    expect(await screen.findByText('Esta foto no se abre.')).toBeVisible();
  });

  it('shows a clip that arrived once she moves back to it (UC-02 E3)', async () => {
    const clip = required(MEDIA[3]);
    const core = await arrange(
      changesCore(CONTENTS)
        .file(clip.medium, done(fileOf(clip, null, false)))
        .answer('/synchronisation/get_exchange_status', exchangeOf('NotConnected'))
        .answer('/media/get_media_wait', waitOf(12)),
    );
    await panel();
    await toMedium(TEXTS.nextMedium);
    await toMedium(TEXTS.nextMedium);
    await toMedium(TEXTS.nextMedium);
    expect(await screen.findByText('Este video espera la conexión.')).toBeVisible();
    // No change of the notices list follows, so only her move can show the clip.
    reconnect(core);

    await toMedium(TEXTS.previousMedium);
    await screen.findByRole('img', { name: /^Foto 3/u });
    await toMedium(TEXTS.nextMedium);

    expect(await screen.findByLabelText(/^Video 1 de 1/u)).toBeVisible();
  });

  it('asks her once to free room, and counts the waiting sequences in the top bar', async () => {
    const core = await arrange(changesCore(CONTENTS).answer('/media/get_media_wait', waitOf(10)), {
      batch: { code: 'KUY26-0516-5b02', size: 120, mediaSize: 1_800_000_000 },
    });
    const dialog = await screen.findByRole('dialog', { name: '10 secuencias esperan sus fotos' });
    expect(dialog).toHaveTextContent('de 1,8 GB');
    expect(dialog).toHaveTextContent('tu computadora no recibe más fotos');
    // Of the 106 sequences left, the 10 that wait are none that she can go on with.
    expect(dialog).toHaveTextContent('sigues con las 96 secuencias');
    expect(dialog).toHaveTextContent('Terminas el lote solo después de responder las 120.');
    await userEvent.click(
      within(dialog).getByRole('button', { name: NOTICE_TEXTS.keepAnnotating }),
    );
    const read = inputsOf(core, '/media/get_media_wait').length;

    await announceNotices(core);

    await waitFor(() => {
      expect(inputsOf(core, '/media/get_media_wait').length).toBeGreaterThan(read);
    });
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(screen.getByRole('banner')).toHaveTextContent('10 esperan sus fotos');
  });

  it.each([
    ['the photos are on their way', waitOf(12, 40_000_000_000), 'Succeeded'],
    ['they take exactly the free room', waitOf(12, 800_000_000), 'Succeeded'],
    ['she is offline', waitOf(12), 'NotConnected'],
  ] as const)('asks for no room while %s', async (_, wait, outcome) => {
    const core = await arrange(
      changesCore(CONTENTS)
        .answer('/synchronisation/get_exchange_status', exchangeOf(outcome))
        .answer('/media/get_media_wait', wait),
    );
    await panel();
    await waitFor(() => {
      expect(screen.getByRole('banner')).toHaveTextContent('12 esperan sus fotos');
    });

    expect(screen.queryByRole('dialog')).toBeNull();
    expect(inputsOf(core, '/annotation/list_open_assignments')).toHaveLength(0);
  });

  it.each([
    ['the notice of a freeing', { kind: 'SequencesFreed' }, 'Being worked'],
    ['the notice of a restriction', { kind: 'FieldRestricted' }, 'Being worked'],
  ] as const)('asks for no room over %s', async (_, change, state) => {
    await arrange(
      changesCore(CONTENTS)
        .answer('/media/get_media_wait', waitOf(12))
        .answer('/annotation/get_assignment', assignmentIn(state))
        .answer('/annotation/get_assignment_notice', done(notice({ ...change, reason: null }))),
    );

    await screen.findByRole('dialog');

    expect(screen.getAllByRole('dialog', { hidden: true })).toHaveLength(1);
  });

  it('asks for no room over the guide of her first sequence', async () => {
    // The guide scrolls to the part that it names, which jsdom cannot do.
    Object.defineProperty(Element.prototype, 'scrollIntoView', {
      value: () => undefined,
      configurable: true,
    });
    const core = await arrange(
      changesCore(CONTENTS)
        .answer('/media/get_media_wait', waitOf(12))
        .answer('/annotation/list_guide_parts', done(ALL_PARTS)),
    );
    await waitFor(() => {
      expect(inputsOf(core, '/media/get_media_wait')).not.toHaveLength(0);
    });
    await screen.findByRole('dialog');

    expect(screen.queryByRole('dialog', { name: /esperan sus fotos/u, hidden: true })).toBeNull();
    Reflect.deleteProperty(Element.prototype, 'scrollIntoView');
  });

  it('asks for no room once a closed assignment was acknowledged', async () => {
    await arrange(
      changesCore(CONTENTS)
        .answer('/media/get_media_wait', waitOf(12))
        .answer('/annotation/get_assignment', assignmentIn('Reassigned'))
        .answer('/annotation/get_assignment_notice', done(notice())),
    );

    await userEvent.click(await screen.findByRole('button', { name: NOTICE_TEXTS.understood }));

    expect(screen.queryByRole('dialog')).toBeNull();
  });

  const waitingCore = (core = new OtherBatchCore()): OtherBatchCore => {
    stalledCore(core).answer('/annotation/list_open_assignments', done([OTHER_BATCH]));
    return core;
  };

  it('offers her other batch, whose media are here, once nothing but waits is left', async () => {
    const onContinue = vi.fn();
    await arrange(waitingCore(), { onContinue });

    await userEvent.click(
      await screen.findByRole('button', { name: `Seguir con ${OTHER_BATCH.code}` }),
    );

    expect(onContinue).toHaveBeenCalledWith(OTHER_BATCH);
    expect(screen.getByText(/seguir con tu otro lote, KUY26-0625-a71f/u)).toBeVisible();
  });

  it('names no other batch where the canvas cannot open it', async () => {
    const core = await arrange(waitingCore());
    await screen.findByRole('heading', { name: '12 secuencias esperan sus fotos' });
    await waitFor(() => {
      expect(inputsOf(core, '/annotation/list_open_assignments')).not.toHaveLength(0);
    });

    await expect(screen.findByText(/tu otro lote/u, undefined, { timeout: 100 })).rejects.toThrow();
  });

  it.each([
    ['its own media wait too', OTHER_BATCH, 'none'],
    ['nothing is left in it', { ...OTHER_BATCH, sequences_left: 0 }, OTHER_BATCH.assignment],
    ['it is this assignment', { ...OTHER_BATCH, assignment: ASSIGNMENT }, ASSIGNMENT],
    ['it is a review', { ...OTHER_BATCH, kind: 'review' as const }, OTHER_BATCH.assignment],
    ['it has no code yet', { ...OTHER_BATCH, code: null }, OTHER_BATCH.assignment],
  ])('offers no other batch when %s', async (_, other, here) => {
    const fake = new OtherBatchCore();
    fake.here = here;
    const core = waitingCore(fake).answer('/annotation/list_open_assignments', done([other]));
    await arrange(core, { onContinue: vi.fn() });
    await screen.findByRole('heading', { name: '12 secuencias esperan sus fotos' });
    await waitFor(() => {
      expect(inputsOf(core, '/annotation/list_open_assignments')).not.toHaveLength(0);
    });

    await expect(
      screen.findByRole('button', { name: /^Seguir con/u }, { timeout: 100 }),
    ).rejects.toThrow();
  });

  it('reads the waits and the photos again at «Volver a intentarlo»', async () => {
    const core = await arrange(stalledCore());
    await waitingTitle();
    const asked = inputsOf(core, '/media/get_medium').length;
    core.answer('/media/get_media_wait', waitOf(3));

    await userEvent.click(screen.getByRole('button', { name: OFFLINE_TEXTS.retry }));

    expect(await waitingTitle(3)).toBeVisible();
    expect(inputsOf(core, '/media/get_medium').length).toBeGreaterThan(asked);
  });

  it('asks the end of the batch once nothing is left, also with a photo that never came', async () => {
    const core = await arrange(
      changesCore(CONTENTS, null).answer('/media/get_media_wait', waitOf(1)),
    );

    expect(await screen.findByRole('dialog', { name: END_TEXTS.question })).toBeVisible();

    expect(screen.queryByRole('heading', { name: OFFLINE_TEXTS.waitingTitle(1) })).toBeNull();
    expect(inputsOf(core, '/annotation/get_answer_counts')).not.toHaveLength(0);
  });

  it('words one answer and one sequence in the singular, and counts no zero answers', () => {
    expect(NOTICE_TEXTS.completed(1, undefined)).toContain('Tu respuesta sigue registrada');
    expect(NOTICE_TEXTS.completed(0, undefined)).not.toContain('Tus 0 respuestas');
    expect(NOTICE_TEXTS.freed(null, 1, false, false)).toContain('Te queda 1 por responder.');
    expect(OFFLINE_TEXTS.meanwhile(1, undefined)).toContain('la secuencia que ya tiene sus fotos');
    expect(OFFLINE_TEXTS.reminder(1, 1)).toContain('Tu respuesta cuenta cuando llegue');
    expect(OFFLINE_TEXTS.see(1)).toBe('Verla');
  });
});

describe('a photo that does not open sends its sequence to repair (UC-02 E1)', () => {
  const [first] = MEDIA;
  const broken = () =>
    changesCore(CONTENTS).file(required(first).medium, done(fileOf(required(first), null, false)));

  it('fetches it twice, sends the sequence with her work and reads the next one', async () => {
    const core = await arrange(broken());

    expect(await screen.findByText(REPAIR_TEXTS.sent('still', 1, 3))).toBeVisible();
    await userEvent.click(screen.getByRole('button', { name: REPAIR_TEXTS.dismiss }));
    expect(screen.queryByText(REPAIR_TEXTS.sent('still', 1, 3))).toBeNull();
    expect(screen.getByRole('region', { name: TEXTS.screenLabel })).toHaveFocus();

    const asked = inputsOf(core, '/media/get_medium').filter(
      (input) => input.medium === required(first).medium,
    );
    expect(asked.length).toBeGreaterThanOrEqual(2);
    expect(required(inputsOf(core, '/media/send_sequence_to_repair')[0])).toEqual({
      member: ANNOTATOR,
      sequence: SEQUENCE.sequence,
      unsaved_work: null,
    });
    await waitFor(() => {
      expect(inputsOf(core, '/annotation/get_next_sequence').length).toBeGreaterThan(1);
    });
    // The fake core gives the same sequence again, whose photo fails again and is not sent anew.
    await waitFor(() => {
      expect(
        inputsOf(core, '/media/get_medium').filter(
          (input) => input.medium === required(first).medium,
        ).length,
      ).toBeGreaterThanOrEqual(4);
    });
    expect(inputsOf(core, '/media/send_sequence_to_repair')).toHaveLength(1);
  });

  it('takes the focus to the next sequence after a repair', async () => {
    await arrange(
      withChanges(sequenceCore(CONTENTS, SEQUENCE, undefined, new RepairingCore())).file(
        required(first).medium,
        done(fileOf(required(first), null, false)),
      ),
    );
    await screen.findByText(REPAIR_TEXTS.sent('still', 1, 3));

    await waitFor(() => {
      expect(screen.getByRole('region', { name: TEXTS.screenLabel })).toHaveFocus();
    });
  });

  it.each([
    ['still', 'La foto 1 de 1 no abre', 'PACHA la trae otra vez', 'Trayendo la foto 1 otra vez'],
    ['clip', 'El video 1 de 1 no abre', 'PACHA lo trae otra vez', 'Trayendo el video 1 otra vez'],
  ] as const)(
    'says what it does while it fetches a %s again',
    async (kind, title, explanation, band) => {
      const view = required(MEDIA.find((one) => one.kind === kind));
      await arrange(
        withChanges(
          sequenceCore(CONTENTS, { ...SEQUENCE, media: [view] }, undefined, new RefetchingCore()),
        ).file(view.medium, done(fileOf(view, null, false))),
      );

      expect(await screen.findByText(title)).toBeVisible();
      expect(screen.getByText(explanation, { exact: false })).toBeVisible();
      expect(screen.getByText(band, { exact: false })).toBeVisible();
    },
  );

  it('names the second photo when that one fails, in the stage and in the band', async () => {
    class HeldReads extends AnnotationCore {
      held = false;

      override call<P extends OperationPath>(
        path: P,
        input: OperationInput<P>,
      ): Promise<OperationResult<P>> {
        const result = super.call(path, input);
        return this.held && path === '/media/get_medium'
          ? new Promise<never>(() => undefined)
          : result;
      }
    }
    const fake = new HeldReads();
    // A file that is here and does not decode is broken also without a connection.
    await arrange(
      withChanges(sequenceCore(CONTENTS, SEQUENCE, undefined, fake)).answer(
        '/synchronisation/get_exchange_status',
        exchangeOf('NotConnected'),
      ),
    );
    await panel();
    await userEvent.click(screen.getByRole('button', { name: TEXTS.nextMedium }));
    const photo = () => screen.findByRole('img', { name: /^Foto 2/u });
    fake.held = true;
    fireEvent.error(await photo());
    // The page could not decode it, so the stage explains the second fetch.
    expect(await screen.findByText('La foto 2 de 3 no abre')).toBeVisible();
    fake.held = false;
    await userEvent.click(screen.getByRole('button', { name: TEXTS.previousMedium }));
    await userEvent.click(screen.getByRole('button', { name: TEXTS.nextMedium }));
    const before = await photo();
    fireEvent.error(before);
    await waitFor(async () => {
      expect(await photo()).not.toBe(before);
    });

    const again = await photo();
    // The screen sends the sequence to repair and renders at each answer, so the test reads the band
    // once the answers are on screen (rule 12 of docs/testing.md, D-1119).
    await renderWithAnswers(() => {
      fireEvent.error(again);
    });

    expect(screen.getByText(REPAIR_TEXTS.sent('still', 2, 3))).toBeVisible();
  });

  it('starts no repair when the core refuses the photo', async () => {
    const core = await arrange(
      changesCore(CONTENTS).file(required(first).medium, { outcome: CallOutcome.CoreUnavailable }),
    );

    expect(await screen.findByRole('alert')).toHaveTextContent('Esta foto no se abre.');

    expect(inputsOf(core, '/media/send_sequence_to_repair')).toHaveLength(0);
  });

  it('keeps nothing while her sequence goes to repair, and keeps again after a refusal', async () => {
    const core = await arrange(changesCore(CONTENTS));
    let refuse: () => void = () => undefined;
    const answered = new Promise<void>((resolve) => {
      refuse = resolve;
    });
    const original = core.call.bind(core);
    vi.spyOn(core, 'call').mockImplementation(async (path, input) => {
      if (path === '/media/send_sequence_to_repair') {
        await answered;
        core.answer(path, { outcome: CallOutcome.CoreUnavailable });
      }
      return original(path, input);
    });
    await panel();
    await chooseTapir();
    const kept = () => inputsOf(core, '/annotation/keep_partial_answer');
    await waitFor(() => {
      expect(kept()).toHaveLength(1);
    });
    const photo = () => screen.getByRole('img', { name: /^Foto 1/u });
    const before = photo();
    fireEvent.error(before);
    await waitFor(() => {
      expect(photo()).not.toBe(before);
    });
    fireEvent.error(photo());

    await userEvent.click(
      within(screen.getByRole('toolbar', { name: 'Qué hace' })).getByRole('button', {
        name: 'Camina',
      }),
    );

    expect(kept()).toHaveLength(1);
    refuse();
    await waitFor(() => {
      expect(kept()).toHaveLength(2);
    });
  });

  it('sends the counts that she raised and the values that she accepted', async () => {
    const core = await arrange(withChanges(proposalsCore(CONTENTS)));
    await panel();
    screen.getByRole('region', { name: /^Vista de la secuencia/u }).focus();
    await userEvent.keyboard('{Enter}');
    await userEvent.click(await screen.findByRole('button', { name: /grupo más grande/u }));
    const photo = () => screen.getByRole('img', { name: /^Foto 1/u });
    const before = photo();
    fireEvent.error(before);
    await waitFor(() => {
      expect(photo()).not.toBe(before);
    });

    fireEvent.error(photo());

    await waitFor(() => {
      expect(inputsOf(core, '/media/send_sequence_to_repair')).toHaveLength(1);
    });
    const [sent] = inputsOf(core, '/media/send_sequence_to_repair');
    const values = JSON.stringify(required(sent).unsaved_work);
    expect(values).toContain('"2"');
    expect(values).toMatch(/"model":"[^"]+/u);
  });

  it('shows the photo that opens at the second fetch, with no repair', async () => {
    const view = required(first);
    class OpensAgain extends AnnotationCore {
      override call<P extends OperationPath>(
        path: P,
        input: OperationInput<P>,
      ): Promise<OperationResult<P>> {
        const result = super.call(path, input);
        if (path === '/media/get_medium') {
          this.file(view.medium, done(fileOf(view, 'AAEC', true)));
        }
        return result;
      }
    }
    const core = await arrange(
      withChanges(sequenceCore(CONTENTS, SEQUENCE, undefined, new OpensAgain())).file(
        view.medium,
        done(fileOf(view, null, false)),
      ),
    );

    expect(await screen.findByRole('img', { name: /^Foto 1/u })).toBeVisible();

    expect(inputsOf(core, '/media/send_sequence_to_repair')).toHaveLength(0);
  });

  it('asks the repair again when a refused one meets the photo anew', async () => {
    const core = await arrange(
      broken().answer('/media/send_sequence_to_repair', { outcome: CallOutcome.CoreUnavailable }),
    );
    await screen.findByRole('alert');

    await userEvent.click(screen.getByRole('button', { name: TEXTS.nextMedium }));
    await screen.findByRole('img', { name: /^Foto 2/u });
    await userEvent.click(screen.getByRole('button', { name: TEXTS.previousMedium }));

    await waitFor(() => {
      expect(inputsOf(core, '/media/send_sequence_to_repair')).toHaveLength(2);
    });
  });

  it('keeps the sequence when the core refuses the repair', async () => {
    const core = await arrange(
      broken().answer('/media/send_sequence_to_repair', { outcome: CallOutcome.CoreUnavailable }),
    );

    expect(await screen.findByRole('alert')).toHaveTextContent('Esta foto no se abre.');

    expect(inputsOf(core, '/annotation/get_next_sequence')).toHaveLength(1);
    expect(screen.queryByText(/fue a reparación/u)).toBeNull();
  });

  it('sends what she marked when a photo fails to decode after her first choice', async () => {
    const core = await arrange();
    await panel();
    await chooseTapir();
    const photo = () => screen.getByRole('img', { name: /^Foto 1/u });
    const before = photo();
    fireEvent.error(before);
    await waitFor(() => {
      expect(photo()).not.toBe(before);
    });

    fireEvent.error(photo());

    await waitFor(() => {
      expect(inputsOf(core, '/media/send_sequence_to_repair')).toHaveLength(1);
    });
    const [sent] = inputsOf(core, '/media/send_sequence_to_repair');
    expect(required(sent).unsaved_work?.track_answers[0]?.track).toBe(required(TRACKS[0]).track);
  });

  it('sends the stretches as she left them when a photo fails to decode', async () => {
    const core = await arrange(changesCore(CONTENTS, savedEating));
    await panel();
    await moveEnd();
    const photo = () => screen.getByRole('img', { name: /^Foto 1/u });
    const before = photo();
    fireEvent.error(before);
    await waitFor(() => {
      expect(photo()).not.toBe(before);
    });

    fireEvent.error(photo());

    await waitFor(() => {
      expect(inputsOf(core, '/media/send_sequence_to_repair')).toHaveLength(1);
    });
    const [sent] = inputsOf(core, '/media/send_sequence_to_repair');
    expect(required(sent).unsaved_work?.track_answers[0]?.behaviour_spans).toEqual([
      { behaviour: EATS, start: 'PT3.1S', end: 'PT3.3S' },
    ]);
  });
});

describe('her comment travels with her answer once she confirms it (UC-02 V20)', () => {
  async function write(): Promise<HTMLElement> {
    await panel();
    await userEvent.click(screen.getByRole('button', { name: COMMENT_TEXTS.add }));
    await userEvent.type(
      screen.getByRole('textbox', { name: COMMENT_TEXTS.label }),
      'La cola se ve larga.',
    );
    await userEvent.click(screen.getByRole('button', { name: COMMENT_TEXTS.review }));
    return screen.findByRole('dialog', { name: COMMENT_TEXTS.title });
  }

  it('says who reads it, starts on «Corregir» and saves nothing at Enter', async () => {
    const core = await arrange();
    const dialog = await write();

    expect(within(dialog).getByRole('button', { name: COMMENT_TEXTS.correct })).toHaveFocus();
    expect(dialog).toHaveTextContent(
      COMMENT_TEXTS.readers(['coordinator', 'expert', 'specialist']),
    );
    within(dialog).getByRole('button', { name: COMMENT_TEXTS.keep }).focus();
    await userEvent.keyboard('{Enter}');

    expect(dialog).toBeVisible();
    expect(inputsOf(core, '/annotation/get_comment_preview')).toEqual([
      { annotator: ANNOTATOR, sequence: SEQUENCE.sequence, comment: 'La cola se ve larga.' },
    ]);
  });

  it('holds «Listo, siguiente» while the box is open and then sends the kept comment', async () => {
    const core = await arrange();
    await panel();
    await userEvent.click(screen.getByRole('button', { name: COMMENT_TEXTS.add }));
    expect(doneAct()).toBeDisabled();
    expect(blankAct()).toBeDisabled();
    expect(screen.getByRole('button', { name: COMMENT_TEXTS.review })).toBeDisabled();
    await userEvent.type(screen.getByRole('textbox', { name: COMMENT_TEXTS.label }), 'Larga.');
    await userEvent.click(screen.getByRole('button', { name: COMMENT_TEXTS.review }));
    await userEvent.click(screen.getByRole('button', { name: COMMENT_TEXTS.keep }));
    await chooseTapir();

    await userEvent.click(doneAct());

    await waitFor(() => {
      expect(inputsOf(core, RECORD)).toHaveLength(1);
    });
    expect(required(inputsOf(core, RECORD)[0]).answer.comment).toBe('La cola se ve larga.');
  });

  it('keeps her comment, camera mark and time on screen with her open work', async () => {
    const core = await arrange(
      changesCore(CONTENTS)
        .answer('/annotation/get_assignment', assignmentIn('Being worked'))
        .answer(
          '/annotation/get_people_in_sequence',
          done({ media_not_public: [], people_count: 1 }),
        ),
    );
    await keep(await write());
    await userEvent.click(screen.getByRole('checkbox', { name: COMMENT_TEXTS.cameraSetup }));
    core.answer(
      '/annotation/get_assignment_notice',
      done(notice({ kind: 'SequencesFreed', reason: null })),
    );

    await announceNotices(core);

    await screen.findByRole('dialog', { name: NOTICE_TEXTS.freedTitle });
    const kept = inputsOf(core, '/annotation/keep_partial_answer').at(-1);
    expect(required(kept).partial_answer).toMatchObject({
      comment: 'La cola se ve larga.',
      marked_camera_setup: true,
    });
    expect(required(kept).partial_answer.time_on_screen).not.toBe('PT0S');
  });

  it('leaves the focus where it is when a sequence opens', async () => {
    await arrange();

    const button = await screen.findByRole('button', { name: COMMENT_TEXTS.add });

    expect(button).not.toHaveFocus();
  });

  it('holds «Duda» and its key while the box is open', async () => {
    await arrange();
    await panel();
    await chooseTapir();
    await userEvent.click(screen.getByRole('button', { name: COMMENT_TEXTS.add }));
    const act = screen.getByRole('button', { name: /^Duda/u });
    expect(act).toBeDisabled();
    // Out of the box, a letter key reaches the screen again.
    screen.getByRole('button', { name: TEXTS.nextMedium }).focus();

    await userEvent.keyboard('d');

    expect(screen.queryByRole('dialog')).toBeNull();
  });

  const keep = async (dialog: HTMLElement): Promise<void> => {
    await userEvent.click(within(dialog).getByRole('button', { name: COMMENT_TEXTS.keep }));
  };
  const box = () => screen.getByRole('textbox', { name: COMMENT_TEXTS.label });
  const press = (name: string) => userEvent.click(screen.getByRole('button', { name }));

  it('removes a kept comment at «Quitar» in the box, with the words', async () => {
    const core = await arrange();
    await keep(await write());
    await press(COMMENT_TEXTS.change);
    expect(box()).toHaveValue('La cola se ve larga.');

    await press(COMMENT_TEXTS.remove);

    expect(screen.queryByText(/^Comentario:/u)).toBeNull();
    await press(COMMENT_TEXTS.add);
    expect(box()).toHaveValue('');
    await press(COMMENT_TEXTS.remove);
    await chooseTapir();
    await userEvent.click(doneAct());
    await waitFor(() => {
      expect(inputsOf(core, RECORD)).toHaveLength(1);
    });
    expect(required(inputsOf(core, RECORD)[0]).answer.comment).toBeNull();
  });

  it('reads the comment without its outer spaces, and says when nobody can be named', async () => {
    const core = await arrange(
      changesCore(CONTENTS).answer('/annotation/get_comment_preview', {
        outcome: CallOutcome.CoreUnavailable,
      }),
    );
    await panel();
    await press(COMMENT_TEXTS.add);
    await userEvent.type(box(), '  Larga.  ');

    await press(COMMENT_TEXTS.review);

    const dialog = await screen.findByRole('dialog', { name: COMMENT_TEXTS.title });
    expect(dialog).toHaveTextContent(COMMENT_TEXTS.unread);
    expect(required(inputsOf(core, '/annotation/get_comment_preview')[0]).comment).toBe('Larga.');
  });

  it('names the experts only when one of them may read the comment (V20.2)', () => {
    expect(COMMENT_TEXTS.readers(['coordinator', 'annotator'])).not.toContain('experta');
    expect(COMMENT_TEXTS.readers(['coordinator', 'specialist'])).toContain('experta');
  });

  it.each(['a', 'b'])('saves nothing at the key «%s» while the box is open', async (key) => {
    const core = await arrange();
    await panel();
    await chooseTapir();
    await press(COMMENT_TEXTS.add);
    screen.getByRole('button', { name: TEXTS.nextMedium }).focus();

    await userEvent.keyboard(key);

    await expect(screen.findByRole('dialog', undefined, { timeout: 100 })).rejects.toThrow();
    expect(inputsOf(core, RECORD)).toHaveLength(0);
  });

  it.each([
    ['a blank', CallOutcome.Done],
    ['«Luego»', CallOutcome.Done],
  ])('carries the comment and the camera mark with %s', async (act) => {
    const later = act === '«Luego»';
    const sequence = { ...SEQUENCE, tracks: [required(TRACKS[0]), PERSON_TRACK] };
    const core = changesCore(CONTENTS, sequence).answer(
      '/annotation/set_aside_sequence',
      done(undefined),
    );
    if (later) {
      core.answer('/media/get_preparation_progress', done(RUNNING_STAGES));
    }
    await arrange(core);
    await keep(await write());
    await userEvent.click(screen.getByRole('checkbox', { name: COMMENT_TEXTS.cameraSetup }));
    if (later) {
      await screen.findByRole('button', { name: /^Luego/u });
    }

    await userEvent.click(later ? screen.getByRole('button', { name: /^Luego/u }) : blankAct());

    const path = later ? '/annotation/set_aside_sequence' : RECORD;
    await waitFor(() => {
      expect(inputsOf(core, path)).toHaveLength(1);
    });
    const sent = JSON.stringify(inputsOf(core, path)[0]);
    expect(sent).toContain('"comment":"La cola se ve larga."');
    expect(sent).toContain('"marked_camera_setup":true');
  });

  it.each([
    ['keeps it', [COMMENT_TEXTS.review, COMMENT_TEXTS.keep], COMMENT_TEXTS.change],
    [
      'removes it in the second look',
      [COMMENT_TEXTS.review, COMMENT_TEXTS.remove],
      COMMENT_TEXTS.add,
    ],
    ['removes it in the box', [COMMENT_TEXTS.remove], COMMENT_TEXTS.add],
  ])('gives the focus to the button of the comment when she %s', async (_, presses, button) => {
    await arrange();
    await panel();
    await userEvent.click(screen.getByRole('button', { name: COMMENT_TEXTS.add }));
    await userEvent.type(screen.getByRole('textbox', { name: COMMENT_TEXTS.label }), 'Cola');

    for (const name of presses) {
      await userEvent.click(await screen.findByRole('button', { name }));
    }

    await waitFor(() => {
      expect(screen.getByRole('button', { name: button })).toHaveFocus();
    });
  });

  it('sends no comment that she removed', async () => {
    const core = await arrange();
    const dialog = await write();
    await userEvent.click(within(dialog).getByRole('button', { name: COMMENT_TEXTS.remove }));
    await chooseTapir();

    await userEvent.click(doneAct());

    await waitFor(() => {
      expect(inputsOf(core, RECORD)).toHaveLength(1);
    });
    expect(required(inputsOf(core, RECORD)[0]).answer.comment).toBeNull();
  });
});

describe('a doubt flags the fields that she chooses (UC-02 V4)', () => {
  const ask = async (): Promise<HTMLElement> => {
    await userEvent.click(screen.getByRole('button', { name: /^Duda/u }));
    return screen.findByRole('dialog', { name: DOUBT_TEXTS.title });
  };
  const chip = (dialog: HTMLElement, name: string) =>
    userEvent.click(within(dialog).getByRole('button', { name }));
  const send = (dialog: HTMLElement) => chip(dialog, DOUBT_TEXTS.send);

  it('flags no field that she unticked', async () => {
    // With one animal, the line of what is missing speaks of her alone.
    const one = { ...SEQUENCE, tracks: [required(SEQUENCE.tracks[0])] };
    await arrange(withChanges(sequenceCore(CONTENTS, one)));
    await panel();
    const dialog = await ask();
    await chip(dialog, 'Sexo');
    await chip(dialog, 'Sexo');
    expect(within(dialog).getByRole('button', { name: DOUBT_TEXTS.send })).toBeDisabled();
    await chip(dialog, 'Qué hace');

    await send(dialog);

    expect(screen.getByText(/^Falta.*Sexo/u)).toBeVisible();
    expect(screen.queryByText(/^Falta.*Qué hace/u)).toBeNull();
  });

  it('saves nothing at a doubt before the sequence is ready (E7)', async () => {
    const core = await arrange(
      changesCore(CONTENTS).answer('/media/get_preparation_progress', done(RUNNING_STAGES)),
    );
    await panel();
    await screen.findByRole('button', { name: /^Luego/u });
    const act = screen.getByRole('button', { name: /^Duda/u });

    expect(act).toBeDisabled();
    await userEvent.keyboard('d');
    expect(inputsOf(core, RECORD)).toHaveLength(0);
  });

  it('saves nothing when the preparation shows itself while the dialog is open (E7)', async () => {
    let release = (): void => undefined;
    const held = new Promise<void>((resolve) => {
      release = resolve;
    });
    class LatePreparation extends AnnotationCore {
      override async call<P extends OperationPath>(
        path: P,
        input: OperationInput<P>,
      ): Promise<OperationResult<P>> {
        if (path === '/media/get_preparation_progress') {
          await held;
        }
        return super.call(path, input);
      }
    }
    const one = { ...SEQUENCE, tracks: [required(SEQUENCE.tracks[0])] };
    const late = withChanges(sequenceCore(CONTENTS, one, undefined, new LatePreparation()));
    const core = await arrange(
      late.answer('/media/get_preparation_progress', done(RUNNING_STAGES)),
    );
    await panel();
    const dialog = await ask();
    await chip(dialog, DOUBT_TEXTS.all);
    await renderWithAnswers(() => {
      release();
    });
    // Here «Luego» shows only once the screen knows that the preparation runs, and the open dialog
    // hides it from a role query.
    expect(screen.getByRole('button', { name: /^Luego/u, hidden: true })).toBeVisible();

    await send(dialog);

    expect(inputsOf(core, RECORD)).toHaveLength(0);
  });

  it('keeps the accepted proposals marked with their model, and says after it saves', async () => {
    // With one animal, the doubt leaves nothing else to answer, so it saves at once.
    const only = required(PROPOSED.tracks[0]);
    const alone = {
      ...PROPOSED,
      tracks: [only],
      proposals: PROPOSED.proposals.filter((one) => one.track === only.track),
    };
    const saving = withChanges(sequenceCore(CONTENTS, alone, undefined, new SavingCore()));
    const core = await arrange(saving.answer('/annotation/accept_proposals', done(undefined)));
    await panel();
    screen.getByRole('region', { name: /^Vista de la secuencia/u }).focus();
    await userEvent.keyboard('{Enter}');
    await waitFor(() => {
      expect(inputsOf(core, '/annotation/accept_proposals')).toHaveLength(1);
    });
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /^Duda/u })).toBeEnabled();
    });
    const dialog = await ask();
    await chip(dialog, DOUBT_TEXTS.all);

    await send(dialog);

    await waitFor(() => {
      expect(inputsOf(core, RECORD)).toHaveLength(1);
    });
    expect(JSON.stringify(inputsOf(core, RECORD)[0])).toMatch(/"model":"[^"]+/u);
    expect(await screen.findByText(DOUBT_TEXTS.saved)).toBeVisible();
  });

  it('says nothing of the experts after an answer with no doubt', async () => {
    await arrange();
    await panel();

    await userEvent.click(blankAct());

    await screen.findByRole('dialog', { name: SAVE_TEXTS.saved });
    expect(screen.queryByText(DOUBT_TEXTS.saved)).toBeNull();
    expect(screen.queryByText(SAVE_TEXTS.overrode)).toBeNull();
  });
});

describe('«No hay animal» clears the proposals first (UC-02 V6)', () => {
  it('clears them, then saves the blank and says that the answer replaces them', async () => {
    const core = await arrange(changesCore(CONTENTS, PROPOSED));
    await panel();

    await userEvent.click(blankAct());

    expect(
      await screen.findByText(/Las propuestas del detector quedan registradas/u),
    ).toBeVisible();
    const order = core.calls
      .map((call) => call.path)
      .filter((path) => path === '/annotation/clear_proposals' || path === RECORD);
    expect(order).toEqual(['/annotation/clear_proposals', RECORD]);
  });

  it('clears and saves once when she presses the act twice', async () => {
    const core = await arrange(changesCore(CONTENTS, PROPOSED));
    await panel();

    fireEvent.click(blankAct());
    fireEvent.click(blankAct());

    await waitFor(() => {
      expect(inputsOf(core, RECORD)).toHaveLength(1);
    });
    expect(inputsOf(core, '/annotation/clear_proposals')).toHaveLength(1);
  });

  it('says nothing of replaced proposals after an answer that is no blank', async () => {
    await arrange(
      changesCore(CONTENTS, PROPOSED).answer('/annotation/accept_proposals', done(undefined)),
    );
    await panel();
    await chooseTapir();

    await userEvent.click(doneAct());

    await screen.findByRole('dialog', { name: SAVE_TEXTS.saved });
    expect(screen.queryByText(SAVE_TEXTS.overrode)).toBeNull();
  });

  it('holds «Listo, siguiente» while it clears them', async () => {
    class SlowClearing extends AnnotationCore {
      override call<P extends OperationPath>(
        path: P,
        input: OperationInput<P>,
      ): Promise<OperationResult<P>> {
        const result = super.call(path, input);
        return path === '/annotation/clear_proposals'
          ? new Promise<never>(() => undefined)
          : result;
      }
    }
    await arrange(withChanges(sequenceCore(CONTENTS, PROPOSED, undefined, new SlowClearing())));
    await panel();

    await userEvent.click(blankAct());

    expect(blankAct()).toHaveAttribute('aria-busy', 'true');
    expect(doneAct()).toBeDisabled();
    expect(screen.getByRole('button', { name: TEXTS.later })).toBeDisabled();
    screen.getByRole('region', { name: /^Vista de la secuencia/u }).focus();
    // The keys of the footer wait too: «a» would say what is missing, and «d» would ask.
    await userEvent.keyboard('a');
    await userEvent.keyboard('d');
    expect(screen.queryByRole('alert')).toBeNull();
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('clears the message of a refusal at her next mark, and lets her try again', async () => {
    const core = await arrange(
      changesCore(CONTENTS, PROPOSED).answer('/annotation/clear_proposals', {
        outcome: CallOutcome.CoreUnavailable,
      }),
    );
    await panel();
    await userEvent.click(blankAct());
    await screen.findByRole('alert');

    await chooseTapir();

    expect(screen.queryByRole('alert')).toBeNull();
    core.answer('/annotation/clear_proposals', done(undefined));
    await userEvent.click(blankAct());
    await waitFor(() => {
      expect(inputsOf(core, RECORD)).toHaveLength(1);
    });
  });

  it('saves no blank when the core refuses to clear them', async () => {
    const core = await arrange(
      changesCore(CONTENTS, PROPOSED).answer('/annotation/clear_proposals', {
        outcome: CallOutcome.CoreUnavailable,
      }),
    );
    await panel();

    await userEvent.click(blankAct());

    expect(await screen.findByRole('alert')).toHaveTextContent('No se guardó');
    expect(inputsOf(core, RECORD)).toHaveLength(0);
  });

  it('clears nothing for a sequence with no proposal', async () => {
    const core = await arrange();
    await panel();

    await userEvent.click(blankAct());

    await waitFor(() => {
      expect(inputsOf(core, RECORD)).toHaveLength(1);
    });
    expect(inputsOf(core, '/annotation/clear_proposals')).toHaveLength(0);
  });
});

describe('a person in the sequence offers the camera setup mark (UC-02 V8)', () => {
  const withPerson = { ...SEQUENCE, tracks: [required(TRACKS[0]), PERSON_TRACK] };

  it('saves the mark that she ticks', async () => {
    const core = await arrange(changesCore(CONTENTS, withPerson));
    await panel();
    await chooseTapir();
    await userEvent.click(screen.getByRole('checkbox', { name: COMMENT_TEXTS.cameraSetup }));

    await userEvent.click(doneAct());

    await waitFor(() => {
      expect(inputsOf(core, RECORD)).toHaveLength(1);
    });
    expect(required(inputsOf(core, RECORD)[0]).answer.marked_camera_setup).toBe(true);
  });

  it('offers it when the core counts a person that no track of hers shows', async () => {
    await arrange(
      changesCore(CONTENTS).answer(
        '/annotation/get_people_in_sequence',
        done({ media_not_public: [], people_count: 1 }),
      ),
    );

    expect(await screen.findByRole('checkbox', { name: COMMENT_TEXTS.cameraSetup })).toBeVisible();
  });

  it('offers none where no person shows', async () => {
    await arrange();
    await panel();

    expect(screen.queryByRole('checkbox', { name: COMMENT_TEXTS.cameraSetup })).toBeNull();
  });
});

describe('a sequence with no field to flag (UC-02 V4)', () => {
  it('offers no «Duda» once every field is Done', async () => {
    const settled = {
      ...SEQUENCE,
      fields: SEQUENCE.fields.map((status) => ({ ...status, progress: 'Done' as const })),
    };
    await arrange(changesCore(CONTENTS, settled));

    await screen.findByRole('button', { name: /^Listo, siguiente/u });

    expect(screen.queryByRole('button', { name: /^Duda/u })).toBeNull();
  });
});

describe('the duration of the time offline', () => {
  it.each([
    ['PT0S', 0, '0 min'],
    ['PT59S', 0, '0 min'],
    ['PT1H', 60, '1 h'],
    ['PT1H5M30S', 65, '1 h 05 min'],
    ['P1DT2M', 1442, '24 h 02 min'],
    ['soon', 0, '0 min'],
  ])('reads %s as %d minutes, «%s»', (text, minutes, words) => {
    expect(minutesOf(text)).toBe(minutes);
    expect(minutesLabel(minutesOf(text))).toBe(words);
  });
});
