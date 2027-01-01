/**
 * The view that changes an earlier answer: the sequences she answered through her assignment, her
 * current answer, the new one and what each field still needs (UC-02 V10 and V12 step 2).
 */

import { act, fireEvent, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { CallOutcome, type OperationPath } from '../../api/local-api.ts';
import { ShellList } from '../../../shared/api/shell-lists.ts';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable, ScreenGroup } from '../../shell/routes.tsx';
import { renderWithAnswers } from '../../testing/render-with-answers.ts';
import { AnnotateSequence, type AnnotateSequenceProps } from './AnnotateSequence.tsx';
import { assignmentIn, changesCore, exchangeOf, notice, waitOf } from './changes-fixtures.ts';
import { COMMENT_TEXTS, NOTICE_TEXTS } from './changes-texts.ts';
import type { MediaSummary } from './earlier-sequence.ts';
import { END_TEXTS } from './end-texts.ts';
import {
  ANNOTATOR,
  ASSIGNMENT,
  type AnnotationCore,
  BEHAVIOUR_CHOICES,
  endingCore,
  FIELD_IDS,
  FINISHED_BATCH,
  MEDIA,
  required,
  SEQUENCE,
  sequenceCore,
} from './fixtures.ts';
import {
  answerWith,
  EARLIER,
  EARLIER_ANSWERS,
  EARLIER_MEDIA,
  EARLIER_NEEDS,
  OLDER,
  TAPIR_VALUE,
  withEarlierAnswers,
} from './revise-fixtures.ts';
import { failure } from './failure.ts';
import { REVISE_TEXTS } from './revise-texts.ts';
import { SHORTCUT_TEXTS, TEXTS } from './texts.ts';
import { TRACK_TEXTS } from './track-texts.ts';

const CONTENTS = Object.fromEntries(MEDIA.map((view) => [view.medium, 'AAEC']));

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

// The opening ends once the fake core's answers are on screen (rule 12 of docs/testing.md).
async function arrange(
  api: AnnotationCore,
  props: Partial<AnnotateSequenceProps> = {},
): Promise<AnnotationCore> {
  const routes = new RouteTable([
    {
      id: screenId('anotar'),
      group: ScreenGroup.MyWork,
      label: 'Anotar',
      icon: null,
      Screen: () => (
        <AnnotateSequence
          annotator={ANNOTATOR}
          assignment={ASSIGNMENT}
          batch={FINISHED_BATCH}
          {...props}
        />
      ),
    },
  ]);
  await renderWithAnswers(() => {
    render(<ApplicationFrame routes={routes} api={api} />);
  });
  return api;
}

function inputsOf(core: AnnotationCore, path: OperationPath): readonly unknown[] {
  return core.calls.filter((call) => call.path === path).map((call) => call.input);
}

// The media of the earlier sequence under identifiers of their own, so the next sequence, on the
// canvas first, opens its photos. The second photo of the earlier one does not open.
const OWN_MEDIA: readonly MediaSummary[] = EARLIER_MEDIA.map((one, place) => ({
  ...one,
  medium: `0190f2a4-7c3e-7d1a-9b2c-3d4e5f60099${String(place)}`,
}));

const DAMAGED_MEDIA: readonly MediaSummary[] = OWN_MEDIA.map((one, place) => ({
  ...one,
  status: place === 1 ? 'Damaged' : null,
}));

// What the core gives of a file: its content, and whether it opens.
function givenFile(
  core: AnnotationCore,
  { medium, kind }: MediaSummary,
  opens: boolean,
  content: string | null = 'AAEC',
): void {
  core.file(medium, { outcome: CallOutcome.Done, answer: { medium, kind, content, opens } });
}

function withBrokenPhoto(media: readonly MediaSummary[] = OWN_MEDIA): AnnotationCore {
  const core = withEarlierAnswers(sequenceCore(CONTENTS), { media });
  media.forEach((one, place) => {
    givenFile(core, one, place !== 1);
  });
  return core.answer('/media/send_sequence_to_repair', {
    outcome: CallOutcome.Done,
    answer: undefined,
  });
}

const answerAgain = (): HTMLElement | null =>
  screen.queryByRole('button', { name: /Responder de nuevo/u });

// A core that takes her removals of boxes and animals.
const removing = (core: AnnotationCore): AnnotationCore =>
  core.answer('/annotation/delete_boxes', { outcome: CallOutcome.Done, answer: undefined });

const opener = (): HTMLElement => screen.getByRole('button', { name: REVISE_TEXTS.openLabel });

async function openView(): Promise<void> {
  await userEvent.click(opener());
  await screen.findByRole('heading', { name: REVISE_TEXTS.heading });
}

const BY_SEQUENCE = (sequence: string) => ({ annotator: ANNOTATOR, sequence });

// The keys that change nothing, in the order of the dialog «Atajos de teclado».
const LOOKING_KEYS = [
  SHORTCUT_TEXTS.keys.zoom,
  SHORTCUT_TEXTS.keys.play,
  SHORTCUT_TEXTS.keys.magnifier,
  SHORTCUT_TEXTS.keys.brightness,
  TRACK_TEXTS.shortcuts.pan,
  TRACK_TEXTS.shortcuts.fit,
  TRACK_TEXTS.shortcuts.escape,
  TRACK_TEXTS.shortcuts.arrows,
  TRACK_TEXTS.shortcuts.longArrows,
  TRACK_TEXTS.shortcuts.placed,
  TRACK_TEXTS.shortcuts.ends,
];

async function listedKeys(): Promise<(string | null)[]> {
  const dialog = within(await screen.findByRole('dialog'));
  return dialog.getAllByRole('definition').map((row) => row.textContent);
}

describe('«Mis respuestas» lists the sequences she answered (UC-02 V10 steps 1 and 2)', () => {
  it('shows her current answer on the latest one, with its reads', async () => {
    const core = await arrange(withEarlierAnswers(sequenceCore(CONTENTS)));

    await openView();

    expect(screen.getByRole('heading', { name: REVISE_TEXTS.heading })).toHaveFocus();
    expect(screen.getByText(REVISE_TEXTS.position(1, 2))).toBeVisible();
    expect(screen.queryByRole('button', { name: REVISE_TEXTS.openLabel })).toBeNull();
    // The top bar names the view and no place in the batch, which nothing tells of an earlier one.
    const crumbs = screen.getByRole('navigation', { name: /Ruta|ruta|Breadcrumbs|Migas/u });
    expect(within(crumbs).getByText(REVISE_TEXTS.batchCrumb)).toBeVisible();
    expect(screen.queryByText(/^Secuencia \d/u)).toBeNull();
    // Nothing asks for proposals of an earlier sequence, which no operation gives.
    expect(inputsOf(core, '/models/list_recomputed_proposals')).not.toContainEqual(
      expect.objectContaining({ sequence: EARLIER }),
    );
    expect(screen.getByText('Especie: Zorro andino')).toBeVisible();
    expect(inputsOf(core, '/annotation/list_sequences_answered_in_assignment')[0]).toEqual({
      annotator: ANNOTATOR,
      assignment: ASSIGNMENT,
    });
    expect(inputsOf(core, '/annotation/get_current_answer')).toContainEqual(BY_SEQUENCE(EARLIER));
    expect(inputsOf(core, '/annotation/list_tracks')).toContainEqual(BY_SEQUENCE(EARLIER));
    expect(inputsOf(core, '/annotation/list_field_needs')).toContainEqual(BY_SEQUENCE(EARLIER));
    expect(inputsOf(core, '/media/list_sequence_media')).toContainEqual({
      member: ANNOTATOR,
      sequence: EARLIER,
    });
  });

  it('goes to the earlier one and back, and stops at both ends', async () => {
    const core = await arrange(withEarlierAnswers(sequenceCore(CONTENTS)));
    await openView();
    const newer = screen.getByRole('button', { name: REVISE_TEXTS.newer });
    expect(newer).toBeDisabled();

    await userEvent.click(screen.getByRole('button', { name: REVISE_TEXTS.older }));

    expect(await screen.findByText(REVISE_TEXTS.position(2, 2))).toBeVisible();
    expect(screen.getByRole('button', { name: REVISE_TEXTS.older })).toBeDisabled();
    expect(inputsOf(core, '/annotation/get_current_answer')).toContainEqual(BY_SEQUENCE(OLDER));

    await userEvent.click(screen.getByRole('button', { name: REVISE_TEXTS.newer }));

    expect(await screen.findByText(REVISE_TEXTS.position(1, 2))).toBeVisible();
  });

  it('keeps the focus on her answer as she moves to another sequence', async () => {
    await arrange(withEarlierAnswers(sequenceCore(CONTENTS)), { addressed: OLDER });
    await screen.findByText(REVISE_TEXTS.position(2, 2));

    await userEvent.click(screen.getByRole('button', { name: REVISE_TEXTS.newer }));

    await screen.findByText(REVISE_TEXTS.position(1, 2));
    expect(screen.getByRole('heading', { name: REVISE_TEXTS.heading })).toHaveFocus();
  });

  it('draws no handle on a box until she answers again, when it can change', async () => {
    await arrange(withEarlierAnswers(sequenceCore(CONTENTS)));
    await openView();
    await screen.findByRole('button', { name: /^Animal 1/u });
    expect(document.querySelector('.annotate-box__handle')).toBeNull();

    await userEvent.click(screen.getByRole('button', { name: /Responder de nuevo/u }));

    await vi.waitFor(() => {
      expect(document.querySelector('.annotate-box__handle')).not.toBeNull();
    });
  });

  it('draws each stretch of behaviour that she saved, before she answers again', async () => {
    const [walks, , eats] = BEHAVIOUR_CHOICES;
    const [tapir] = SEQUENCE.tracks;
    const core = withEarlierAnswers(sequenceCore(CONTENTS));
    core.answer('/annotation/list_tracks', {
      outcome: CallOutcome.Done,
      answer: [
        {
          ...required(tapir),
          field_answers: [walks, eats].map((choice) => ({
            ...required(EARLIER_ANSWERS[2]),
            value: choice?.value ?? '',
          })),
          behaviour_spans: [{ behaviour: eats?.value ?? '', start: 'PT1S', end: 'PT1S' }],
        },
      ],
    });
    await arrange(core);

    await openView();

    const row = await screen.findByRole('list', { name: 'Qué hace: Animal 1' });
    expect(
      within(row)
        .getAllByRole('listitem')
        .map((one) => one.textContent),
    ).toEqual(['Camina', 'Come', 'Camina']);
  });

  it('shows the comment of her current answer', async () => {
    await arrange(
      withEarlierAnswers(sequenceCore(CONTENTS)).answer('/annotation/get_current_answer', {
        outcome: CallOutcome.Done,
        answer: { ...answerWith(EARLIER_ANSWERS), comment: 'La cola se ve larga' },
      }),
    );

    await openView();

    expect(screen.getByText(COMMENT_TEXTS.kept('La cola se ve larga'))).toBeVisible();
  });

  it('lists the keys that change nothing while she only looks, with «A» to answer', async () => {
    await arrange(withEarlierAnswers(sequenceCore(CONTENTS)));
    await openView();

    await userEvent.click(screen.getByRole('button', { name: SHORTCUT_TEXTS.buttonLabel }));

    expect(await listedKeys()).toEqual([...LOOKING_KEYS, REVISE_TEXTS.answerAgain]);
  });

  it('holds the way to her answers while the box of a comment is open', async () => {
    await arrange(withEarlierAnswers(sequenceCore(CONTENTS)));

    await userEvent.click(await screen.findByRole('button', { name: COMMENT_TEXTS.add }));

    expect(opener()).toBeDisabled();
    await userEvent.click(screen.getByRole('button', { name: COMMENT_TEXTS.remove }));
    expect(opener()).toBeEnabled();
  });

  it('offers her answers once the first sequence that she answered gives way', async () => {
    const core = await arrange(withEarlierAnswers(sequenceCore(CONTENTS), { answered: [] }));
    expect(screen.queryByRole('button', { name: REVISE_TEXTS.openLabel })).toBeNull();
    core
      .answer('/annotation/list_sequences_answered_in_assignment', {
        outcome: CallOutcome.Done,
        answer: [EARLIER],
      })
      .answer('/annotation/get_next_sequence', {
        outcome: CallOutcome.Done,
        answer: { ...SEQUENCE, sequence: OLDER },
      });

    await userEvent.click(await screen.findByRole('button', { name: /^Luego/u }));

    expect(await screen.findByRole('button', { name: REVISE_TEXTS.openLabel })).toBeVisible();
  });

  it('says that it cannot read her answers when an address opens the view', async () => {
    const down = { outcome: CallOutcome.CoreUnavailable } as const;
    await arrange(
      withEarlierAnswers(sequenceCore(CONTENTS)).answer(
        '/annotation/list_sequences_answered_in_assignment',
        down,
      ),
      { addressed: OLDER },
    );

    expect(await screen.findByText(failure(down))).toBeVisible();
    expect(screen.getByRole('button', { name: TEXTS.retry })).toBeVisible();
  });

  it('takes her answer away once her assignment closes', async () => {
    const core = await arrange(
      withEarlierAnswers(changesCore(CONTENTS)).answer(
        '/annotation/get_assignment',
        assignmentIn('Being worked'),
      ),
    );
    await openView();
    core
      .answer('/annotation/get_assignment_notice', {
        outcome: CallOutcome.Done,
        answer: notice({ kind: 'BatchCancelled' }),
      })
      .answer('/annotation/get_assignment', assignmentIn('Cancelled'));

    await renderWithAnswers(() => {
      core.announce(ShellList.Notices);
    });

    await vi.waitFor(() => {
      expect(
        screen.queryByRole('heading', { name: REVISE_TEXTS.heading, hidden: true }),
      ).toBeNull();
    });
  });

  it('gives the screen the focus back at «Volver al lote»', async () => {
    await arrange(withEarlierAnswers(sequenceCore(CONTENTS)));
    await openView();

    await userEvent.click(screen.getByRole('button', { name: REVISE_TEXTS.back }));

    await vi.waitFor(() => {
      expect(screen.getByRole('region', { name: TEXTS.screenLabel })).toHaveFocus();
    });
  });

  it.each(['viewing', 'answering'])(
    'sends a photo that does not open to repair with none of her work, while %s',
    async (stage) => {
      const core = withBrokenPhoto();
      await arrange(core);
      await openView();
      if (stage === 'answering') {
        await userEvent.click(screen.getByRole('button', { name: /Responder de nuevo/u }));
        const [tapir] = await screen.findAllByRole('radio', { name: /Tapir de montaña/u });
        await userEvent.click(tapir ?? document.body);
      }

      await userEvent.click(screen.getByRole('button', { name: TEXTS.nextMedium }));

      expect(await screen.findByText(/fue a reparación/u)).toBeVisible();
      expect(inputsOf(core, '/media/send_sequence_to_repair')).toEqual([
        { member: ANNOTATOR, sequence: EARLIER, unsaved_work: null },
      ]);
      // The view leaves the broken sequence for the next of her batch.
      expect(screen.queryByText(REVISE_TEXTS.answering)).toBeNull();
      expect(screen.queryByRole('heading', { name: REVISE_TEXTS.heading })).toBeNull();

      // The core may not call the file damaged yet, and the view still offers no new answer.
      await openView();
      expect(screen.getByText(REVISE_TEXTS.inRepair)).toBeVisible();
      expect(answerAgain()).toBeNull();

      // The repair holds only the sequence that was sent.
      await userEvent.click(screen.getByRole('button', { name: REVISE_TEXTS.older }));
      expect(await screen.findByText(REVISE_TEXTS.position(2, 2))).toBeVisible();
      expect(answerAgain()).toBeVisible();
    },
  );

  it('keeps «Responder de nuevo» when the core refuses the repair', async () => {
    const core = withBrokenPhoto().answer('/media/send_sequence_to_repair', {
      outcome: CallOutcome.CoreUnavailable,
    });
    await arrange(core);
    await openView();

    await userEvent.click(screen.getByRole('button', { name: TEXTS.nextMedium }));

    await vi.waitFor(() => {
      expect(inputsOf(core, '/media/send_sequence_to_repair')).toHaveLength(1);
    });
    expect(screen.getByRole('heading', { name: REVISE_TEXTS.heading })).toBeVisible();
    expect(answerAgain()).toBeVisible();
  });

  it('offers to answer again once a repair that the core knew of is over', async () => {
    const core = await arrange(withBrokenPhoto());
    await openView();
    await userEvent.click(screen.getByRole('button', { name: TEXTS.nextMedium }));
    await screen.findByText(/fue a reparación/u);
    core.answer('/media/list_sequence_media', {
      outcome: CallOutcome.Done,
      answer: [...DAMAGED_MEDIA],
    });
    await openView();
    expect(screen.getByText(REVISE_TEXTS.inRepair)).toBeVisible();
    await userEvent.click(screen.getByRole('button', { name: REVISE_TEXTS.back }));

    // The coordinator restores the file. The view opens again on the photo that had failed.
    core.answer('/media/list_sequence_media', {
      outcome: CallOutcome.Done,
      answer: [...OWN_MEDIA],
    });
    givenFile(core, required(OWN_MEDIA[1]), true);
    await openView();

    expect(await screen.findByRole('button', { name: /Responder de nuevo/u })).toBeVisible();
    // A photo that fails again is sent again.
    givenFile(core, required(OWN_MEDIA[1]), false);
    await userEvent.click(screen.getByRole('button', { name: TEXTS.previousMedium }));
    await userEvent.click(screen.getByRole('button', { name: TEXTS.nextMedium }));
    await vi.waitFor(() => {
      expect(inputsOf(core, '/media/send_sequence_to_repair')).toHaveLength(2);
    });
  });

  it('offers to answer again a sequence that the batch sent to repair and she answered later', async () => {
    const core = sequenceCore(CONTENTS);
    const [first] = MEDIA;
    core.file(required(first).medium, {
      outcome: CallOutcome.Done,
      answer: {
        medium: required(first).medium,
        kind: required(first).kind,
        content: 'AAEC',
        opens: false,
      },
    });
    core.answer('/media/send_sequence_to_repair', {
      outcome: CallOutcome.Done,
      answer: undefined,
    });
    // Once restored, the sequence comes back, she answers it, and her list holds it.
    withEarlierAnswers(core, { answered: [SEQUENCE.sequence], media: OWN_MEDIA });
    await arrange(core);
    await screen.findByText(/fue a reparación/u);
    OWN_MEDIA.forEach((one) => {
      givenFile(core, one, true);
    });

    await openView();

    expect(answerAgain()).toBeVisible();
    expect(screen.queryByText(REVISE_TEXTS.inRepair)).toBeNull();
  });

  it('offers no new answer, by button or key, on a sequence in repair', async () => {
    const core = withBrokenPhoto(DAMAGED_MEDIA);
    await arrange(core);
    await openView();

    fireEvent.keyDown(screen.getByRole('heading', { name: REVISE_TEXTS.heading }), { key: 'a' });

    expect(screen.getByText(REVISE_TEXTS.inRepair)).toBeVisible();
    expect(screen.queryByRole('button', { name: /Responder de nuevo/u })).toBeNull();
    expect(screen.queryByText(REVISE_TEXTS.answering)).toBeNull();
    await userEvent.click(screen.getByRole('button', { name: SHORTCUT_TEXTS.buttonLabel }));
    expect(await listedKeys()).toEqual(LOOKING_KEYS);
    await userEvent.click(screen.getByRole('button', { name: SHORTCUT_TEXTS.understood }));
    fireEvent.keyDown(await screen.findByRole('button', { name: /^Animal 1/u }), { key: 'Delete' });
    // The panel and the notice of the box both say why, and neither names a button that is gone.
    expect(screen.getAllByText(REVISE_TEXTS.inRepair)).toHaveLength(2);
    expect(screen.queryByText(REVISE_TEXTS.readOnly)).toBeNull();
    // It is in repair already, so its photo that does not open sends nothing.
    await userEvent.click(screen.getByRole('button', { name: TEXTS.nextMedium }));
    expect(inputsOf(core, '/media/send_sequence_to_repair')).toEqual([]);
  });

  it('says that a photo waits for the connection on a sequence in repair too', async () => {
    const core = withBrokenPhoto(DAMAGED_MEDIA)
      .answer('/synchronisation/get_exchange_status', exchangeOf('NotConnected'))
      .answer('/media/get_media_wait', waitOf(1));
    givenFile(core, required(OWN_MEDIA[2]), false, null);
    await arrange(core);
    await openView();

    // The second photo is here and does not open, and the third is not here.
    await userEvent.click(screen.getByRole('button', { name: TEXTS.nextMedium }));
    await screen.findByText('Esta foto no se abre.');
    await userEvent.click(screen.getByRole('button', { name: TEXTS.nextMedium }));

    expect(await screen.findByText('Esta foto espera la conexión.')).toBeVisible();
    expect(inputsOf(core, '/media/send_sequence_to_repair')).toEqual([]);
  });

  it('undoes no box while she only looks, though the history holds an act', async () => {
    const core = await arrange(removing(withEarlierAnswers(sequenceCore(CONTENTS))));
    await openView();
    await userEvent.click(screen.getByRole('button', { name: /Responder de nuevo/u }));
    await screen.findByText(REVISE_TEXTS.answering);
    fireEvent.keyDown(await screen.findByRole('button', { name: /^Animal 1/u }), {
      key: 'Delete',
    });
    await vi.waitFor(() => {
      expect(screen.getAllByRole('button', { name: TRACK_TEXTS.undo })[0]).toBeEnabled();
    });
    await userEvent.click(screen.getByRole('button', { name: REVISE_TEXTS.cancel }));
    const heading = await screen.findByRole('heading', { name: REVISE_TEXTS.heading });

    await act(async () => {
      fireEvent.keyDown(heading, { key: 'z', ctrlKey: true });
      await Promise.resolve();
    });

    expect(screen.getByText(REVISE_TEXTS.readOnly)).toBeVisible();
    expect(inputsOf(core, '/annotation/place_box')).toEqual([]);
  });

  it('says that her answer is gone once she removed its animal and cancelled', async () => {
    const core = await arrange(removing(withEarlierAnswers(sequenceCore(CONTENTS))));
    await openView();
    await userEvent.click(screen.getByRole('button', { name: /Responder de nuevo/u }));
    // She reads what a removal does before she removes anything.
    expect(await screen.findByText(REVISE_TEXTS.removal)).toBeVisible();
    fireEvent.keyDown(await screen.findByRole('button', { name: /^Animal 1/u }), {
      key: 'Delete',
      shiftKey: true,
    });
    await vi.waitFor(() => {
      expect(inputsOf(core, '/annotation/delete_boxes')).toHaveLength(1);
    });
    // As the core, which deletes her answer with the animal and lists the sequence no more.
    core.answer('/annotation/list_sequences_answered_in_assignment', {
      outcome: CallOutcome.Done,
      answer: [OLDER],
    });

    await userEvent.click(screen.getByRole('button', { name: REVISE_TEXTS.cancel }));

    expect(await screen.findByRole('heading', { name: REVISE_TEXTS.answerGone })).toBeVisible();
    expect(screen.getByText(REVISE_TEXTS.answerGoneWhy)).toBeVisible();
    expect(screen.queryByRole('heading', { name: REVISE_TEXTS.notInBatch })).toBeNull();
  });

  it('names each box from her saved answer and changes none until she answers again', async () => {
    await arrange(withEarlierAnswers(sequenceCore(CONTENTS)));
    await openView();
    const heading = screen.getByRole('heading', { name: REVISE_TEXTS.heading });

    expect(await screen.findByText(/^Animal 1 · zorro andino/iu)).toBeVisible();
    fireEvent.keyDown(heading, { key: 'n' });
    fireEvent.keyDown(document.querySelector('.annotate-canvas') ?? document.body, {
      key: 'Enter',
    });

    expect(await screen.findByText(REVISE_TEXTS.readOnly)).toBeVisible();
  });

  it('drops the line of recovered work, which speaks of the next sequence alone', async () => {
    const recovered = {
      ...SEQUENCE,
      tracks: SEQUENCE.tracks.map((track) => ({ ...track, field_answers: [...EARLIER_ANSWERS] })),
      kept: {
        comment: null,
        marked_camera_setup: false,
        raised_counts: [],
        time_on_screen: 'PT8S',
      },
    };
    await arrange(withEarlierAnswers(sequenceCore(CONTENTS, recovered)));
    expect(await screen.findByText(TEXTS.recovered)).toBeVisible();

    await openView();

    expect(screen.queryByText(TEXTS.recovered)).toBeNull();
  });

  it('offers no way in while she has answered nothing through this assignment', async () => {
    await arrange(withEarlierAnswers(sequenceCore(CONTENTS), { answered: [] }));

    expect(screen.queryByRole('button', { name: REVISE_TEXTS.openLabel })).toBeNull();
  });

  it('says so when an address names a sequence that she did not answer here', async () => {
    const core = await arrange(withEarlierAnswers(sequenceCore(CONTENTS)), {
      addressed: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f600999',
    });

    expect(await screen.findByRole('heading', { name: REVISE_TEXTS.notInBatch })).toBeVisible();
    expect(inputsOf(core, '/annotation/get_current_answer')).toEqual([]);
    expect(screen.queryByRole('button', { name: REVISE_TEXTS.answerAgain })).toBeNull();
  });

  it('opens on the sequence that an address names', async () => {
    const core = await arrange(withEarlierAnswers(sequenceCore(CONTENTS)), { addressed: OLDER });

    expect(await screen.findByText(REVISE_TEXTS.position(2, 2))).toBeVisible();
    expect(inputsOf(core, '/annotation/get_current_answer')).toContainEqual(BY_SEQUENCE(OLDER));
    // The guide of a first sequence belongs to the canvas of the next one.
    expect(inputsOf(core, '/annotation/list_guide_parts')).toEqual([]);
  });

  it.each([
    ['a blank', { ...answerWith([]), blank: true, track_answers: [] }, REVISE_TEXTS.blank],
    ['no current answer', null, REVISE_TEXTS.noAnswer],
  ])('tells %s apart from the other', async (_, answer, text) => {
    await arrange(
      withEarlierAnswers(sequenceCore(CONTENTS)).answer('/annotation/get_current_answer', {
        outcome: CallOutcome.Done,
        answer,
      }),
    );

    await openView();

    expect(screen.getByText(text)).toBeVisible();
    expect(
      screen.queryByText(text === REVISE_TEXTS.blank ? REVISE_TEXTS.noAnswer : REVISE_TEXTS.blank),
    ).toBeNull();
  });

  it.each([
    '/annotation/list_tracks',
    '/media/list_sequence_media',
    '/annotation/get_current_answer',
    '/annotation/list_field_needs',
    '/annotation/list_fields_to_answer',
  ] as const)('says when %s fails and reads again at «Volver a intentarlo»', async (path) => {
    const core = await arrange(
      withEarlierAnswers(sequenceCore(CONTENTS)).answer(path, {
        outcome: CallOutcome.CoreUnavailable,
      }),
    );
    await userEvent.click(opener());
    const retry = await screen.findByRole('button', { name: TEXTS.retry });
    const before = inputsOf(core, path).length;

    await userEvent.click(retry);

    await vi.waitFor(() => {
      expect(inputsOf(core, path).length).toBeGreaterThan(before);
    });
  });

  it.each([
    [
      'a press on a box',
      (box: HTMLElement) => {
        // jsdom lays nothing out, and a press counts only on a stage that has a size.
        const layer = box.parentElement ?? box;
        layer.getBoundingClientRect = () => new DOMRect(0, 0, 100, 100);
        fireEvent.pointerDown(box, { clientX: 35, clientY: 50 });
      },
    ],
    [
      'a press that would draw a box',
      (box: HTMLElement) => {
        const layer = box.parentElement ?? box;
        layer.getBoundingClientRect = () => new DOMRect(0, 0, 100, 100);
        fireEvent.keyDown(box, { key: 'n' });
        fireEvent.pointerDown(layer, { clientX: 80, clientY: 80 });
      },
    ],
    [
      'the key that removes a box',
      (box: HTMLElement) => {
        fireEvent.keyDown(box, { key: 'Delete' });
      },
    ],
  ])('says why no box changes at %s', async (_, change) => {
    await arrange(withEarlierAnswers(sequenceCore(CONTENTS)));
    await openView();
    const box = await screen.findByRole('button', { name: /^Animal 1/u });

    change(box);

    expect(screen.getByText(REVISE_TEXTS.readOnly)).toBeVisible();
  });

  it('says that it looks for her answer, not for the next sequence, while it reads', async () => {
    const core = await arrange(withEarlierAnswers(sequenceCore(CONTENTS)));
    const answers = core.call.bind(core);
    vi.spyOn(core, 'call').mockImplementation((path, input) =>
      path === '/annotation/list_tracks' ? new Promise(() => undefined) : answers(path, input),
    );

    await userEvent.click(opener());

    expect(await screen.findByText(REVISE_TEXTS.loading)).toBeVisible();
  });

  it('leaves the view for the batch when her earlier answer cannot be read', async () => {
    const api = withEarlierAnswers(sequenceCore(CONTENTS)).answer('/annotation/list_tracks', {
      outcome: CallOutcome.CoreUnavailable,
    });
    await arrange(api);
    await userEvent.click(opener());

    await userEvent.click(await screen.findByRole('button', { name: REVISE_TEXTS.back }));

    expect(await screen.findByRole('button', { name: REVISE_TEXTS.openLabel })).toBeVisible();
  });
});

describe('«Responder de nuevo» opens the fields with her answer (UC-02 V10 steps 3 and 4)', () => {
  it('saves the new answer as the current one and says what each field needs', async () => {
    const core = await arrange(withEarlierAnswers(sequenceCore(CONTENTS)), {
      onHandBack: () => undefined,
    });
    await openView();

    fireEvent.keyDown(screen.getByRole('heading', { name: REVISE_TEXTS.heading }), { key: 'a' });

    // The line takes the focus that the button gave up, so her letter keys keep working.
    expect(await screen.findByText(REVISE_TEXTS.answering)).toHaveFocus();
    // A correction is neither set aside nor handed back from here.
    expect(screen.queryByRole('button', { name: /^Luego/u })).toBeNull();
    expect(screen.queryByRole('button', { name: /^Devolver el lote/u })).toBeNull();
    await userEvent.click(
      (await screen.findAllByRole('radio', { name: /Tapir de montaña/u }))[0] ?? document.body,
    );
    await userEvent.click(screen.getByRole('button', { name: /^Listo, siguiente/u }));

    const saved = await screen.findByRole('dialog');
    await userEvent.click(within(saved).getByRole('button', { name: REVISE_TEXTS.seeNeeds }));

    expect(await screen.findByRole('heading', { name: REVISE_TEXTS.needsTitle })).toHaveFocus();
    // Nothing answers a sequence here, so the dialog lists no key of the answer.
    await userEvent.click(screen.getByRole('button', { name: SHORTCUT_TEXTS.buttonLabel }));
    const keys = within(await screen.findByRole('dialog'));
    expect(keys.queryByText(SHORTCUT_TEXTS.keys.done)).toBeNull();
    expect(keys.queryByText(REVISE_TEXTS.answerAgain)).toBeNull();
    await userEvent.keyboard('{Escape}');
    expect(screen.getByText(REVISE_TEXTS.missing('Especie', 2))).toBeVisible();
    expect(screen.getByText(REVISE_TEXTS.final('Cuántos'))).toBeVisible();
    expect(screen.getByText(REVISE_TEXTS.notFinal('Qué hace'))).toBeVisible();
    expect(screen.getByText(REVISE_TEXTS.missing('Sexo', 1))).toBeVisible();
    // This panel has no «Responder de nuevo», so the notice of a box names the way back.
    fireEvent.keyDown(screen.getByRole('button', { name: /^Animal 1/u }), { key: 'Delete' });
    expect(await screen.findByText(REVISE_TEXTS.savedReadOnly)).toBeVisible();
    const [recorded] = inputsOf(core, '/annotation/record_sequence_answers');
    await userEvent.click(screen.getByRole('button', { name: REVISE_TEXTS.carryOn }));
    await vi.waitFor(() => {
      expect(inputsOf(core, '/annotation/get_next_sequence').length).toBeGreaterThan(1);
    });
    expect(screen.queryByRole('heading', { name: REVISE_TEXTS.needsTitle })).toBeNull();
    expect(recorded).toMatchObject({
      annotator: ANNOTATOR,
      assignment: ASSIGNMENT,
      sequence: EARLIER,
      answer: {
        sequence: EARLIER,
        track_answers: [
          {
            field_answers: expect.arrayContaining([
              expect.objectContaining({ field: FIELD_IDS.species, value: TAPIR_VALUE }),
            ]) as unknown,
          },
        ],
      },
    });
  });

  it('answers again the sequence on view, and reads its needs after the save', async () => {
    const core = await arrange(withEarlierAnswers(sequenceCore(CONTENTS)));
    await openView();
    await userEvent.click(screen.getByRole('button', { name: REVISE_TEXTS.older }));
    await screen.findByText(REVISE_TEXTS.position(2, 2));
    await userEvent.click(screen.getByRole('button', { name: /Responder de nuevo/u }));
    const done = await screen.findByRole('button', { name: /^Listo, siguiente/u });
    const before = inputsOf(core, '/annotation/list_field_needs').length;

    await userEvent.click(done);
    const saved = await screen.findByRole('dialog');
    await userEvent.click(within(saved).getByRole('button', { name: REVISE_TEXTS.seeNeeds }));
    await screen.findByRole('heading', { name: REVISE_TEXTS.needsTitle });

    expect(inputsOf(core, '/annotation/record_sequence_answers')[0]).toMatchObject({
      sequence: OLDER,
    });
    expect(inputsOf(core, '/annotation/list_field_needs').slice(before)).toEqual([
      BY_SEQUENCE(OLDER),
    ]);
  });

  it('keeps her comment and camera setup mark in the new answer', async () => {
    const core = await arrange(
      withEarlierAnswers(sequenceCore(CONTENTS)).answer('/annotation/get_current_answer', {
        outcome: CallOutcome.Done,
        answer: {
          ...answerWith(EARLIER_ANSWERS),
          comment: 'La cola se ve larga',
          marked_camera_setup: true,
        },
      }),
    );
    await openView();
    await userEvent.click(screen.getByRole('button', { name: /Responder de nuevo/u }));
    const done = await screen.findByRole('button', { name: /^Listo, siguiente/u });
    expect(screen.getByRole('button', { name: COMMENT_TEXTS.change })).toBeVisible();

    await userEvent.click(done);
    await screen.findByRole('dialog');

    expect(inputsOf(core, '/annotation/record_sequence_answers')[0]).toMatchObject({
      answer: { comment: 'La cola se ve larga', marked_camera_setup: true },
    });
  });

  it('says why the needs did not come, reads them again and names each', async () => {
    const down = { outcome: CallOutcome.CoreUnavailable } as const;
    const core = await arrange(withEarlierAnswers(sequenceCore(CONTENTS)));
    await openView();
    await userEvent.click(screen.getByRole('button', { name: /Responder de nuevo/u }));
    const done = await screen.findByRole('button', { name: /^Listo, siguiente/u });
    core.answer('/annotation/list_field_needs', down);
    await userEvent.click(done);
    const saved = await screen.findByRole('dialog');
    await userEvent.click(within(saved).getByRole('button', { name: REVISE_TEXTS.seeNeeds }));
    expect(await screen.findByRole('alert')).toHaveTextContent(failure(down));
    // The field of «Sexo» has no row here.
    core.answer('/annotation/list_field_needs', {
      outcome: CallOutcome.Done,
      answer: EARLIER_NEEDS.filter((need) => need.field !== FIELD_IDS.sex),
    });

    await userEvent.click(screen.getByRole('button', { name: TEXTS.retry }));

    expect(await screen.findByText(REVISE_TEXTS.notFinal('Sexo'))).toBeVisible();
    expect(screen.queryByRole('alert')).toBeNull();
    expect(screen.getByRole('heading', { name: REVISE_TEXTS.needsTitle })).toHaveFocus();
  });

  it('keeps her answer on screen when the list of notices changes', async () => {
    const api = withEarlierAnswers(sequenceCore(CONTENTS));
    const core = await arrange(api);
    await openView();
    await userEvent.click(screen.getByRole('button', { name: /Responder de nuevo/u }));
    await screen.findByText(REVISE_TEXTS.answering);
    const reads = inputsOf(core, '/annotation/list_sequences_answered_in_assignment').length;

    await renderWithAnswers(() => {
      api.announce(ShellList.Notices);
    });

    expect(inputsOf(core, '/annotation/list_sequences_answered_in_assignment')).toHaveLength(reads);
    expect(screen.getByText(REVISE_TEXTS.answering)).toBeVisible();
  });

  it('goes back to her current answer at «Cancelar» and saves nothing', async () => {
    const core = await arrange(withEarlierAnswers(sequenceCore(CONTENTS)));
    await openView();
    await userEvent.click(screen.getByRole('button', { name: /Responder de nuevo/u }));

    await userEvent.click(await screen.findByRole('button', { name: REVISE_TEXTS.cancel }));

    expect(await screen.findByRole('heading', { name: REVISE_TEXTS.heading })).toBeVisible();
    expect(inputsOf(core, '/annotation/record_sequence_answers')).toEqual([]);
  });

  it('keeps no unsaved work of an earlier sequence, which «Cancelar» must leave clean', async () => {
    const core = await arrange(withEarlierAnswers(sequenceCore(CONTENTS)));
    await openView();
    await userEvent.click(screen.getByRole('button', { name: /Responder de nuevo/u }));
    const [tapir] = await screen.findAllByRole('radio', { name: /Tapir de montaña/u });

    await userEvent.click(tapir ?? document.body);

    expect(tapir).toBeChecked();
    expect(inputsOf(core, '/annotation/keep_partial_answer')).toEqual([]);
  });

  it('keeps none either when a change of her batch asks whether it is still hers', async () => {
    // A sequence with no current answer of hers, as after she removed its only animal, is one
    // whose work the check of a change would keep.
    const core = await arrange(
      withEarlierAnswers(changesCore(CONTENTS))
        .answer('/annotation/get_current_answer', { outcome: CallOutcome.Done, answer: null })
        .answer('/annotation/get_assignment', assignmentIn('Being worked')),
    );
    await openView();
    await userEvent.click(screen.getByRole('button', { name: /Responder de nuevo/u }));
    await screen.findAllByRole('radio', { name: /Tapir de montaña/u });
    core.answer('/annotation/get_assignment_notice', {
      outcome: CallOutcome.Done,
      answer: notice({ kind: 'SequencesFreed' }),
    });

    await renderWithAnswers(() => {
      core.announce(ShellList.Notices);
    });

    // The check asks the core one call after another, and each ends before this timer runs.
    await act(
      () =>
        new Promise<void>((resolve) => {
          setTimeout(resolve, 0);
        }),
    );
    expect(screen.getByRole('dialog', { name: NOTICE_TEXTS.freedTitle })).toBeVisible();
    expect(inputsOf(core, '/annotation/keep_partial_answer')).toEqual([]);
  });

  it('shows a field of another batch as done and leaves it out of the save', async () => {
    const other = { ...answerWith(EARLIER_ANSWERS).track_answers[0]?.field_answers[0] };
    const answers = [
      ...EARLIER_ANSWERS,
      { ...(other as (typeof EARLIER_ANSWERS)[number]), field: FIELD_IDS.lifeStage },
    ];
    const core = await arrange(withEarlierAnswers(sequenceCore(CONTENTS), { answers }));
    await openView();

    expect(screen.getByText(REVISE_TEXTS.elsewhere(1))).toBeVisible();
    expect(REVISE_TEXTS.elsewhere(2)).toMatch(/^2 campos /u);
    await userEvent.click(screen.getByRole('button', { name: /Responder de nuevo/u }));
    await userEvent.click(await screen.findByRole('button', { name: /^Listo, siguiente/u }));
    await screen.findByRole('dialog');

    const [recorded] = inputsOf(core, '/annotation/record_sequence_answers') as {
      answer: { track_answers: { field_answers: { field: string }[] }[] };
    }[];
    const fields = recorded?.answer.track_answers[0]?.field_answers.map((one) => one.field);
    expect(fields).toContain(FIELD_IDS.species);
    expect(fields).not.toContain(FIELD_IDS.lifeStage);
  });
});

describe('«Revisar mis respuestas» opens the view, and the question comes again (UC-02 V12)', () => {
  it('asks again once she goes back with nothing left', async () => {
    const core = await arrange(withEarlierAnswers(endingCore(CONTENTS)));
    const question = await screen.findByRole('dialog', { name: END_TEXTS.question });

    await userEvent.click(within(question).getByRole('button', { name: END_TEXTS.review }));
    await screen.findByRole('heading', { name: REVISE_TEXTS.heading });
    await userEvent.click(screen.getByRole('button', { name: REVISE_TEXTS.back }));

    expect(await screen.findByRole('dialog', { name: END_TEXTS.question })).toBeVisible();
    expect(inputsOf(core, '/annotation/get_next_sequence').length).toBeGreaterThan(1);
  });

  it('only closes the question on Escape, and the batch stays on view', async () => {
    await arrange(withEarlierAnswers(endingCore(CONTENTS)));
    await screen.findByRole('dialog', { name: END_TEXTS.question });

    await userEvent.keyboard('{Escape}');

    expect(await screen.findByRole('button', { name: END_TEXTS.askAgain })).toBeVisible();
    expect(screen.queryByRole('heading', { name: REVISE_TEXTS.heading })).toBeNull();
  });
});
