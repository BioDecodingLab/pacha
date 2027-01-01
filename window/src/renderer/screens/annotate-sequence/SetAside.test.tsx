import { act, render, renderHook, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { CallOutcome, type OperationInput, type OperationPath } from '../../api/local-api.ts';
import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable, ScreenGroup } from '../../shell/routes.tsx';
import { renderWithAnswers } from '../../testing/render-with-answers.ts';
import { AnnotateSequence } from './AnnotateSequence.tsx';
import { ANSWER_TEXTS } from './answer-texts.ts';
import { COMMENT_TEXTS } from './changes-texts.ts';
import {
  type AnnotationCore,
  ANNOTATOR,
  ASSIGNMENT,
  BATCH,
  BEHAVIOUR_CHOICES,
  FIELD_IDS,
  MEDIA,
  NEXT_SEQUENCE,
  required,
  savingCore,
  SEQUENCE,
  sequenceCore,
  SPECIES_CHOICES,
  TRACKS,
} from './fixtures.ts';
import { PREPARING_TEXTS } from './proposal-texts.ts';
import type { SequenceAnswer } from './save-answer.ts';
import type { SequenceToAnswer } from './sequence-view.ts';
import { TEXTS } from './texts.ts';
import { BOXED, boxCore, HER_TRACKS } from './track-fixtures.ts';
import { TRACK_TEXTS } from './track-texts.ts';
import { useRecoveredWork } from './use-recovered-work.ts';

// Each medium's file is a few invented bytes; jsdom decodes no image, so any bytes serve.
const CONTENTS = Object.fromEntries(MEDIA.map((view) => [view.medium, 'AAEC']));
const KEEP = '/annotation/keep_partial_answer';
const SET_ASIDE = '/annotation/set_aside_sequence';
const RECORD = '/annotation/record_sequence_answers';
const CURRENT = '/annotation/get_current_answer';
const TAPIR = required(SPECIES_CHOICES[0]).value;
const DONE = { outcome: CallOutcome.Done, answer: undefined } as const;

// Radix's slider and select need what jsdom lacks, as the canvas's own tests arrange.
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

// The time on screen reads performance.now(), which a test freezes and moves by hand.
let clock = 0;

beforeEach(() => {
  clock = 0;
  vi.spyOn(performance, 'now').mockImplementation(() => clock);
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

// The sequence as an earlier session left it: one tapir on Animal 1, and what no track holds.
const KEPT: SequenceToAnswer = {
  ...SEQUENCE,
  tracks: SEQUENCE.tracks.map((track, index) =>
    index === 0
      ? {
          ...track,
          field_answers: [
            {
              field: FIELD_IDS.species,
              kind: 'value',
              value: TAPIR,
              doubt: null,
              origin: 'ChosenByAnnotator',
              model: null,
            },
          ],
        }
      : track,
  ),
  kept: {
    comment: 'La cola se ve larga.',
    marked_camera_setup: true,
    raised_counts: [{ species: TAPIR, count: 5 }],
    time_on_screen: 'PT42S',
  },
};

// The same work with one behaviour of Animal 1 and the stretch on which she saw it.
const EATS = required(BEHAVIOUR_CHOICES[2]).value;
const STRETCH = { behaviour: EATS, start: 'PT0.1S', end: 'PT0.3S' };
const STRETCHED: SequenceToAnswer = {
  ...KEPT,
  tracks: KEPT.tracks.map((track, index) =>
    index === 0
      ? {
          ...track,
          field_answers: [
            ...track.field_answers,
            {
              field: FIELD_IDS.behaviour,
              kind: 'value',
              value: EATS,
              doubt: null,
              origin: 'ChosenByAnnotator',
              model: null,
            },
          ],
          behaviour_spans: [STRETCH],
        }
      : track,
  ),
};

// The saved answer that names the same tapir, so nothing is unsaved.
const SAVED: SequenceAnswer = {
  sequence: KEPT.sequence,
  blank: false,
  comment: 'La cola se ve larga.',
  marked_camera_setup: true,
  raised_counts: [{ species: TAPIR, count: 5 }],
  second_look_confirmed: false,
  time_on_screen: 'PT42S',
  track_answers: [
    {
      track: required(TRACKS[0]).track,
      field_answers: required(KEPT.tracks[0]).field_answers,
      behaviour_spans: [],
    },
  ],
};

// The opening ends once the fake core's answers are on screen, however long the renders take, so no
// timed wait for the canvas's first answers runs out on the loaded node (rule 12 of docs/testing.md,
// D-1119).
async function arrange(api: AnnotationCore = savingCore(CONTENTS)): Promise<AnnotationCore> {
  // A person in the sequence brings the camera setup mark (UC-02 V8).
  api.answer('/annotation/get_people_in_sequence', {
    outcome: CallOutcome.Done,
    answer: { media_not_public: [], people_count: 1 },
  });
  const routes = new RouteTable([
    {
      id: screenId('anotar'),
      group: ScreenGroup.MyWork,
      label: 'Anotar',
      icon: null,
      Screen: () => (
        <AnnotateSequence annotator={ANNOTATOR} assignment={ASSIGNMENT} batch={BATCH} />
      ),
    },
  ]);
  await renderWithAnswers(() => {
    render(<ApplicationFrame routes={routes} api={api} />);
  });
  return api;
}

function opening(sequence: SequenceToAnswer = KEPT): AnnotationCore {
  return savingCore(CONTENTS).answer('/annotation/get_next_sequence', {
    outcome: CallOutcome.Done,
    answer: sequence,
  });
}

const species = (): Promise<HTMLElement> =>
  screen.findByRole('radiogroup', { name: ANSWER_TEXTS.firstOfList });

const chooseTapir = async (): Promise<void> => {
  await userEvent.click(within(await species()).getByRole('radio', { name: /Tapir de montaña/ }));
};

const laterButton = (): HTMLElement => screen.getByRole('button', { name: TEXTS.later });

const doneButton = (): HTMLElement =>
  screen.getByRole('button', { name: new RegExp(`^${TEXTS.done}`, 'u') });

function inputsOf<P extends OperationPath>(
  core: AnnotationCore,
  path: P,
): readonly OperationInput<P>[] {
  return core.calls
    .filter((call) => call.path === path)
    .map((call) => call.input as OperationInput<P>);
}

// Holds the answer of one operation until the test releases it, so a test acts while it runs.
function holdCall(core: AnnotationCore, held: OperationPath): () => void {
  let release: () => void = () => undefined;
  const answered = new Promise<void>((resolve) => {
    release = resolve;
  });
  const original = core.call.bind(core);
  vi.spyOn(core, 'call').mockImplementation(async (path, input) => {
    if (path === held) {
      await answered;
    }
    return original(path, input);
  });
  return release;
}

describe('PACHA keeps her answer after each change (UC-02 E2)', () => {
  it('keeps nothing until she changes something', async () => {
    const core = await arrange();

    await species();

    expect(inputsOf(core, KEEP)).toEqual([]);
  });

  it('keeps her answer and the time it was on screen after each change', async () => {
    const core = await arrange();
    await species();
    clock = 5000;

    await chooseTapir();

    await waitFor(() => {
      expect(inputsOf(core, KEEP)).toHaveLength(1);
    });
    const [kept] = inputsOf(core, KEEP);
    expect(kept).toMatchObject({
      annotator: ANNOTATOR,
      assignment: ASSIGNMENT,
      sequence: SEQUENCE.sequence,
      partial_answer: { time_on_screen: 'PT5S', blank: false },
    });
    expect(required(kept).partial_answer.track_answers[0]?.field_answers[0]).toMatchObject({
      field: FIELD_IDS.species,
      value: TAPIR,
    });

    clock = 9000;
    await userEvent.click(screen.getByRole('button', { name: COMMENT_TEXTS.add }));
    await userEvent.click(screen.getByRole('button', { name: COMMENT_TEXTS.remove }));
    expect(inputsOf(core, KEEP)).toHaveLength(1);
    await userEvent.click(screen.getByRole('checkbox', { name: COMMENT_TEXTS.cameraSetup }));

    await waitFor(() => {
      expect(inputsOf(core, KEEP)).toHaveLength(2);
    });
    expect(inputsOf(core, KEEP)[1]?.partial_answer.marked_camera_setup).toBe(true);
  });

  it('keeps nothing while she only writes in the comment box, and keeps the comment', async () => {
    const core = await arrange();
    await species();
    // The time runs on, and a longer time alone is no change of her answer.
    clock = 9000;

    await userEvent.click(screen.getByRole('button', { name: COMMENT_TEXTS.add }));
    await userEvent.type(screen.getByRole('textbox', { name: COMMENT_TEXTS.label }), 'Un rastro');
    expect(inputsOf(core, KEEP)).toEqual([]);
    await userEvent.click(screen.getByRole('button', { name: COMMENT_TEXTS.review }));
    const dialog = await screen.findByRole('dialog', { name: COMMENT_TEXTS.title });
    await userEvent.click(within(dialog).getByRole('button', { name: COMMENT_TEXTS.keep }));

    await waitFor(() => {
      expect(inputsOf(core, KEEP)[0]?.partial_answer.comment).toBe('Un rastro');
    });
  });

  it('sends a later keep only once the earlier one ends, so an old answer never wins', async () => {
    const core = await arrange();
    await species();
    const release = holdCall(core, KEEP);
    const calls = vi.spyOn(core, 'call');
    await chooseTapir();

    await userEvent.click(screen.getByRole('checkbox', { name: COMMENT_TEXTS.cameraSetup }));

    const started = calls.mock.calls.filter(([path]) => path === KEEP);
    expect(started).toHaveLength(1);
    release();
    await waitFor(() => {
      expect(inputsOf(core, KEEP).map((input) => input.partial_answer.marked_camera_setup)).toEqual(
        [false, true],
      );
    });
  });

  it('sends no keep while her save runs, and keeps the change once the save is refused', async () => {
    const core = await arrange();
    core.answer(RECORD, { outcome: CallOutcome.CoreUnavailable });
    await chooseTapir();
    await waitFor(() => {
      expect(inputsOf(core, KEEP)).toHaveLength(1);
    });
    const release = holdCall(core, RECORD);

    await userEvent.click(doneButton());
    await userEvent.click(screen.getByRole('checkbox', { name: COMMENT_TEXTS.cameraSetup }));
    expect(inputsOf(core, KEEP)).toHaveLength(1);
    release();

    await waitFor(() => {
      expect(inputsOf(core, KEEP)).toHaveLength(2);
    });
    expect(inputsOf(core, KEEP)[1]?.partial_answer.marked_camera_setup).toBe(true);
  });

  it('keeps a raised count at each step of it', async () => {
    const core = await arrange(opening());
    await species();
    const raise = screen.getByRole('button', { name: ANSWER_TEXTS.raiseCount });

    await userEvent.click(raise);
    await userEvent.click(raise);

    await waitFor(() => {
      expect(
        inputsOf(core, KEEP).map((input) => input.partial_answer.raised_counts[0]?.count),
      ).toEqual([6, 7]);
    });
  });
});

describe('«Luego» sets the sequence aside (UC-02 V11)', () => {
  it('keeps what she marked, without saving it, and shows the next sequence', async () => {
    const core = await arrange();
    await chooseTapir();
    core.answer('/annotation/get_next_sequence', {
      outcome: CallOutcome.Done,
      answer: NEXT_SEQUENCE,
    });
    clock = 8000;

    await userEvent.click(laterButton());

    await waitFor(() => {
      expect(inputsOf(core, '/annotation/get_next_sequence')).toHaveLength(2);
    });
    const [set] = inputsOf(core, SET_ASIDE);
    expect(set).toMatchObject({
      annotator: ANNOTATOR,
      assignment: ASSIGNMENT,
      sequence: SEQUENCE.sequence,
      partial_answer: { time_on_screen: 'PT8S', blank: false },
    });
    expect(required(set).partial_answer.track_answers[0]?.field_answers[0]?.value).toBe(TAPIR);
    expect(inputsOf(core, RECORD)).toEqual([]);
  });

  it('waits for the keep under way, so none arrives after it', async () => {
    const core = await arrange();
    await species();
    const release = holdCall(core, KEEP);
    await chooseTapir();

    await userEvent.click(laterButton());

    expect(inputsOf(core, SET_ASIDE)).toEqual([]);
    release();
    await waitFor(() => {
      expect(inputsOf(core, SET_ASIDE)).toHaveLength(1);
    });
    expect(core.calls.map((call) => call.path).lastIndexOf(KEEP)).toBeLessThan(
      core.calls.map((call) => call.path).indexOf(SET_ASIDE),
    );
  });

  it('says why when the core refuses it, and keeps her next change', async () => {
    const core = await arrange();
    core.answer(SET_ASIDE, { outcome: CallOutcome.CoreUnavailable });
    await chooseTapir();

    await userEvent.click(laterButton());

    expect(await screen.findByRole('alert')).toHaveTextContent(PREPARING_TEXTS.laterFailed);
    await userEvent.click(screen.getByRole('checkbox', { name: COMMENT_TEXTS.cameraSetup }));
    await waitFor(() => {
      expect(inputsOf(core, KEEP).at(-1)?.partial_answer.marked_camera_setup).toBe(true);
    });
  });

  it('waits for the fields of a sequence that is no longer in preparation', async () => {
    const core = opening();
    const release = holdCall(core, '/annotation/list_fields_to_answer');
    await arrange(core);

    const button = await screen.findByRole('button', { name: TEXTS.later });

    expect(button).toBeDisabled();
    release();
    await waitFor(() => {
      expect(button).toBeEnabled();
    });
  });

  // The fields and the stages of a sequence that this computer cannot read yet.
  const unread = (sequence: SequenceToAnswer): AnnotationCore => {
    const refused = { outcome: CallOutcome.CoreUnavailable } as const;
    return sequenceCore(CONTENTS, sequence)
      .answer('/annotation/list_fields_to_answer', refused)
      .answer('/media/get_preparation_progress', refused)
      .answer(SET_ASIDE, DONE);
  };

  it.each([
    [
      'the kept work that came with the sequence',
      STRETCHED,
      {
        comment: 'La cola se ve larga.',
        marked_camera_setup: true,
        raised_counts: [{ species: TAPIR, count: 5 }],
        time_on_screen: 'PT45S',
        track_answers: [
          {
            track: required(TRACKS[0]).track,
            field_answers: [{ value: TAPIR }, { value: EATS }],
            behaviour_spans: [STRETCH],
          },
        ],
      },
    ],
    [
      'no answer for a sequence that carries none',
      SEQUENCE,
      {
        comment: null,
        marked_camera_setup: false,
        raised_counts: [],
        time_on_screen: 'PT3S',
        track_answers: [],
      },
    ],
  ])('sends, before the fields are read, %s (UC-02 E7)', async (_, sequence, expected) => {
    const core = await arrange(unread(sequence));
    await waitFor(() => {
      expect(laterButton()).toBeEnabled();
    });
    clock = 3000;

    await userEvent.click(laterButton());

    await waitFor(() => {
      expect(inputsOf(core, SET_ASIDE)).toMatchObject([
        { partial_answer: { blank: false, ...expected } },
      ]);
    });
  });

  it('waits while her save runs, since a sequence is saved or set aside', async () => {
    const core = await arrange();
    await chooseTapir();
    const release = holdCall(core, RECORD);

    await userEvent.click(doneButton());

    expect(laterButton()).toBeDisabled();
    release();
  });

  it('waits while the comment box is open', async () => {
    await arrange();
    await species();

    await userEvent.click(screen.getByRole('button', { name: COMMENT_TEXTS.add }));

    expect(laterButton()).toBeDisabled();
  });
});

describe('a sequence comes back with her work (UC-02 V11 and E2)', () => {
  it('saves her answer, comment, mark and raised count, and the whole time on screen', async () => {
    const core = await arrange(opening());
    await species();
    clock = 3000;

    await userEvent.click(doneButton());

    await waitFor(() => {
      expect(inputsOf(core, RECORD)).toHaveLength(1);
    });
    const { answer } = required(inputsOf(core, RECORD)[0]);
    expect(answer).toMatchObject({
      comment: 'La cola se ve larga.',
      marked_camera_setup: true,
      raised_counts: [{ species: TAPIR, count: 5 }],
      time_on_screen: 'PT45S',
    });
    expect(answer.track_answers[0]?.field_answers[0]?.value).toBe(TAPIR);
  });

  it('saves the kept work when the sequence returns after a box act and «Luego»', async () => {
    const boxed: SequenceToAnswer = { ...BOXED, tracks: [...HER_TRACKS] };
    // What the core gives back after «Luego»: her work, without the animal that she removed.
    const returned: SequenceToAnswer = {
      ...boxed,
      tracks: [
        { ...required(HER_TRACKS[0]), field_answers: required(KEPT.tracks[0]).field_answers },
      ],
      kept: { ...required(KEPT.kept ?? undefined), raised_counts: [{ species: TAPIR, count: 3 }] },
    };
    const core = await arrange(boxCore(CONTENTS, boxed).answer(KEEP, DONE).answer(SET_ASIDE, DONE));
    await chooseTapir();
    await userEvent.click(screen.getByRole('button', { name: ANSWER_TEXTS.biggerGroup }));
    await userEvent.click(screen.getByRole('button', { name: ANSWER_TEXTS.raiseCount }));
    // She removes Animal 2, the act on a box after which the canvas holds its own copy.
    await userEvent.click(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(2) }));
    await userEvent.click(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(1) }));
    act(() => {
      screen.getByRole('region', { name: /^Vista de la secuencia/u }).focus();
    });
    await userEvent.keyboard('{Shift>}{Delete}{/Shift}');
    await screen.findByText(/Quitaste Animal 2/u);
    core.answer('/annotation/get_next_sequence', {
      outcome: CallOutcome.Done,
      answer: returned,
    });
    await userEvent.click(laterButton());
    await waitFor(() => {
      expect(inputsOf(core, '/annotation/get_next_sequence')).toHaveLength(2);
    });
    await species();

    await userEvent.click(doneButton());

    await waitFor(() => {
      expect(inputsOf(core, RECORD)).toHaveLength(1);
    });
    expect(required(inputsOf(core, RECORD)[0]).answer).toMatchObject({
      comment: 'La cola se ve larga.',
      marked_camera_setup: true,
      raised_counts: [{ species: TAPIR, count: 3 }],
      time_on_screen: 'PT42S',
    });
  });

  it('says that PACHA recovered the work that her saved answer does not hold', async () => {
    const core = opening();

    await arrange(core);

    expect((await screen.findByText(TEXTS.recovered)).closest('[role="status"]')).not.toBeNull();
    expect(inputsOf(core, CURRENT)).toEqual([{ annotator: ANNOTATOR, sequence: KEPT.sequence }]);
  });

  it('says nothing when her saved answer holds all of it', async () => {
    // A saved answer keeps no camera setup mark, so the sequence carries none either. The saving
    // fake answers the saved answer from what it saved, so the plain fake gives it here.
    const core = sequenceCore(CONTENTS, {
      ...KEPT,
      kept: { ...required(KEPT.kept ?? undefined), marked_camera_setup: false },
    }).answer(CURRENT, { outcome: CallOutcome.Done, answer: SAVED });

    await arrange(core);

    await species();
    await waitFor(() => {
      expect(inputsOf(core, CURRENT)).toHaveLength(1);
    });
    expect(screen.queryByText(TEXTS.recovered)).toBeNull();
  });

  it('says nothing when her saved answer cannot be read', async () => {
    const core = sequenceCore(CONTENTS, KEPT).answer(CURRENT, {
      outcome: CallOutcome.CoreUnavailable,
    });
    await arrange(core);

    await species();
    await waitFor(() => {
      expect(inputsOf(core, CURRENT)).toHaveLength(1);
    });

    expect(screen.queryByText(TEXTS.recovered)).toBeNull();
  });

  it('says it after a first read that failed and that she asked again', async () => {
    const core = opening();
    core.answer('/annotation/get_next_sequence', { outcome: CallOutcome.CoreUnavailable });
    await arrange(core);
    const retry = await screen.findByRole('button', { name: TEXTS.retry });
    core.answer('/annotation/get_next_sequence', { outcome: CallOutcome.Done, answer: KEPT });

    await userEvent.click(retry);

    expect(await screen.findByText(TEXTS.recovered)).toBeVisible();
  });

  it('ends the line once another sequence shows, so the first returns without it', async () => {
    const core = opening();
    const { result, rerender } = renderHook(
      (value: SequenceToAnswer) => useRecoveredWork(ANNOTATOR, { kind: 'ready', value }),
      {
        initialProps: KEPT,
        wrapper: ({ children }) => <LocalApiProvider api={core}>{children}</LocalApiProvider>,
      },
    );
    await waitFor(() => {
      expect(result.current.found).toBe(true);
    });

    rerender(NEXT_SEQUENCE);
    expect(result.current.found).toBe(false);
    rerender(KEPT);

    expect(result.current.found).toBe(false);
  });

  it('asks nothing and says nothing for a sequence that carries no work', async () => {
    const core = await arrange();

    await species();

    expect(inputsOf(core, CURRENT)).toEqual([]);
    expect(screen.queryByText(TEXTS.recovered)).toBeNull();
  });

  it('drops the line once she moves on, even when the same sequence returns', async () => {
    const core = opening().answer(SET_ASIDE, DONE);
    await arrange(core);
    await screen.findByText(TEXTS.recovered);

    await userEvent.click(laterButton());

    await waitFor(() => {
      expect(inputsOf(core, '/annotation/get_next_sequence')).toHaveLength(2);
    });
    await species();
    expect(screen.queryByText(TEXTS.recovered)).toBeNull();
  });
});
