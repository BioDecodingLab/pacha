/**
 * Undo and redo of each act of the answer panel on the annotation screen, and what her save and
 * «Luego» send after an acceptance (UC-02 V5 step 4, V11.2; D-296, the arbiter's reopenable
 * decision under D-1114).
 */

import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { components } from '../../../shared/api/schema.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable, ScreenGroup } from '../../shell/routes.tsx';
import { renderWithAnswers } from '../../testing/render-with-answers.ts';
import { AnnotateSequence } from './AnnotateSequence.tsx';
import { ANSWER_TEXTS } from './answer-texts.ts';
import { withChanges } from './changes-fixtures.ts';
import { COMMENT_TEXTS, DOUBT_TEXTS } from './changes-texts.ts';
import {
  type AnnotationCore,
  ANNOTATOR,
  ASSIGNMENT,
  FIELD_IDS,
  FIELDS,
  PERSON_TRACK,
  required,
  SEQUENCE,
  sequenceCore,
  SPECIES_CHOICES,
  TRACKS,
} from './fixtures.ts';
import { CONTENTS, PROPOSED, proposalsCore, RUNNING_STAGES } from './proposal-fixtures.ts';
import { PROPOSAL_TEXTS } from './proposal-texts.ts';
import type { SequenceToAnswer } from './sequence-view.ts';
import { TEXTS } from './texts.ts';
import { BOXED, boxCore, HER_TRACKS } from './track-fixtures.ts';
import type { TrackView } from './track-shapes.ts';
import { TRACK_TEXTS } from './track-texts.ts';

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
// The walks draw the whole screen, which takes longer than the default limit on a loaded node.
const WALK = { timeout: 20_000 };
const user = userEvent.setup({ delay: null });
const WORDS = 'sin terminar';
// The words that the fake core's preview gives back for a comment that she keeps.
const KEPT = 'La cola se ve larga.';
// A number that the organisation added, which she types (UC-02 step 3).
const TAIL = {
  ...required(FIELDS[1]),
  field: 'tail',
  name: 'Largo de la cola',
  depends_on: [],
  unit: 'cm',
};
// A sequence with a person, so that the camera setup mark shows, and with the typed number.
const PLAIN: SequenceToAnswer = {
  ...SEQUENCE,
  tracks: [...TRACKS, PERSON_TRACK],
  fields: [...SEQUENCE.fields, { field: TAIL.field, progress: 'Missing', choices: [] }],
};

beforeEach(() => {
  for (const name of POINTER) {
    Object.defineProperty(Element.prototype, name, { value: () => false, configurable: true });
  }
  vi.stubGlobal('innerWidth', 1440);
  vi.stubGlobal('matchMedia', () => ({ matches: true }));
  vi.stubGlobal('ResizeObserver', StillObserver);
  vi.stubGlobal('URL', {
    ...URL,
    createObjectURL: () => 'blob:pacha',
    revokeObjectURL: () => undefined,
  });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

// Opens the screen and ends once it shows the fake core's answers (rule 12 of docs/testing.md).
async function arrange(api: AnnotationCore): Promise<AnnotationCore> {
  const routes = new RouteTable([
    {
      id: screenId('anotar'),
      group: ScreenGroup.MyWork,
      label: 'Anotar',
      icon: null,
      Screen: () => <AnnotateSequence annotator={ANNOTATOR} assignment={ASSIGNMENT} />,
    },
  ]);
  await renderWithAnswers(() => {
    render(<ApplicationFrame routes={routes} api={api} />);
  });
  return api;
}

const plain = (): Promise<AnnotationCore> =>
  arrange(
    withChanges(sequenceCore(CONTENTS, PLAIN)).answer('/annotation/list_fields_to_answer', {
      outcome: CallOutcome.Done,
      answer: [...FIELDS, TAIL],
    }),
  );

const inputs = (api: AnnotationCore, path: string): readonly unknown[] =>
  api.calls.filter((call) => call.path === path).map((call) => call.input);

const view = (): HTMLElement => screen.getByRole('region', { name: /^Vista de la secuencia/u });
const card = (): HTMLElement => screen.getByRole('region', { name: PROPOSAL_TEXTS.cardLabel });
const done = (): HTMLElement =>
  screen.getByRole('button', { name: new RegExp(`^${TEXTS.done}`, 'u') });

// The keys of undo and redo listen outside a text field, so the stage takes the focus first.
async function press(keys: string): Promise<void> {
  act(() => {
    view().focus();
  });
  await user.keyboard(keys);
}
const undo = (): Promise<void> => press('{Control>}z{/Control}');
const redo = (): Promise<void> => press('{Control>}y{/Control}');

const species = () => within(screen.getByRole('region', { name: 'Especie' }));
const tapir = (): HTMLElement =>
  required(species().getAllByRole('radio', { name: /Tapir de montaña/u })[0]);
const notVisible = (): HTMLElement =>
  species().getByRole('button', { name: ANSWER_TEXTS.notVisible });
// The behaviour takes several values, so each of its choices is a button that stays pressed.
const behaviour = (name: string): HTMLElement =>
  required(
    screen
      .getAllByRole('button')
      .find((one) => one.hasAttribute('aria-pressed') && one.textContent.includes(name)),
  );
const tail = (): HTMLElement => screen.getByRole('spinbutton', { name: TAIL.name });
const setupMark = (): HTMLElement =>
  screen.getByRole('checkbox', { name: COMMENT_TEXTS.cameraSetup });
const speciesOfSecond = (): HTMLElement | null =>
  screen.queryByRole('checkbox', { name: /Animal 2 Tapir/u });
const raisedCount = (): HTMLElement =>
  required(document.querySelector<HTMLElement>('.answer-count__input') ?? undefined);

async function keepComment(): Promise<void> {
  await user.click(screen.getByRole('button', { name: COMMENT_TEXTS.add }));
  await user.type(screen.getByRole('textbox', { name: COMMENT_TEXTS.label }), KEPT);
  await user.click(screen.getByRole('button', { name: COMMENT_TEXTS.review }));
  const dialog = await screen.findByRole('dialog', { name: COMMENT_TEXTS.title });
  await user.click(within(dialog).getByRole('button', { name: COMMENT_TEXTS.keep }));
}

interface PanelAct {
  readonly act: string;
  readonly before?: () => Promise<void>;
  readonly does: () => Promise<void>;
  /** Whether the panel shows what the act did. */
  readonly shows: () => boolean;
}

const ACTS: readonly PanelAct[] = [
  {
    act: 'marks a species',
    does: () => user.click(tapir()),
    shows: () => tapir().getAttribute('aria-checked') === 'true',
  },
  {
    act: 'unmarks a behaviour',
    before: () => user.click(behaviour('Camina')),
    does: () => user.click(behaviour('Camina')),
    shows: () => behaviour('Camina').getAttribute('aria-pressed') === 'false',
  },
  {
    act: 'marks a species for all the selected animals',
    does: async () => {
      await user.click(screen.getByRole('button', { name: ANSWER_TEXTS.markAll }));
      await user.click(tapir());
    },
    shows: () => speciesOfSecond() !== null,
  },
  {
    act: 'presses «No se ve»',
    does: () => user.click(notVisible()),
    shows: () => notVisible().getAttribute('aria-pressed') === 'true',
  },
  {
    act: 'types a number of two figures',
    does: () => user.type(tail(), '25'),
    // Undo empties the field: the two figures are one act, so no '2' stays behind.
    shows: () => (tail() as HTMLInputElement).value !== '',
  },
  {
    act: 'raises a count',
    before: () => user.click(tapir()),
    does: () => user.click(screen.getByRole('button', { name: ANSWER_TEXTS.biggerGroup })),
    shows: () => screen.queryByRole('button', { name: ANSWER_TEXTS.backToTracks }) !== null,
  },
  {
    act: 'flags her doubt',
    does: async () => {
      await user.click(screen.getByRole('button', { name: /^Duda/u }));
      const dialog = await screen.findByRole('dialog', { name: DOUBT_TEXTS.title });
      await user.click(within(dialog).getByRole('button', { name: 'Especie' }));
      await user.click(within(dialog).getByRole('button', { name: DOUBT_TEXTS.send }));
    },
    shows: () =>
      within(screen.getByRole('region', { name: ANSWER_TEXTS.yourTitle })).queryByText(
        ANSWER_TEXTS.doubt,
      ) !== null,
  },
  {
    act: 'ticks the camera mark',
    does: () => user.click(setupMark()),
    shows: () => (setupMark() as HTMLInputElement).checked,
  },
];

describe('undo and redo of each act in the panel (UC-02 V5 step 4, D-296)', () => {
  it.each(ACTS)(
    'takes back and repeats her act when she $act, and keeps what she wrote since',
    WALK,
    async ({ before, does, shows }) => {
      await plain();
      screen.getByRole('region', { name: 'Especie' });
      await before?.();
      expect(shows()).toBe(false);
      await does();
      await waitFor(() => {
        expect(shows()).toBe(true);
      });
      // Words that she has not kept are no act, so no undo touches them.
      await user.click(screen.getByRole('button', { name: COMMENT_TEXTS.add }));
      await user.type(screen.getByRole('textbox', { name: COMMENT_TEXTS.label }), WORDS);

      await undo();

      await waitFor(() => {
        expect(shows()).toBe(false);
      });
      expect(screen.getByRole('textbox', { name: COMMENT_TEXTS.label })).toHaveValue(WORDS);

      await redo();

      await waitFor(() => {
        expect(shows()).toBe(true);
      });
      expect(screen.getByRole('textbox', { name: COMMENT_TEXTS.label })).toHaveValue(WORDS);
    },
  );

  it(
    'takes back and repeats a comment that she keeps, and keeps her earlier choice',
    WALK,
    async () => {
      await plain();
      screen.getByRole('region', { name: 'Especie' });
      await user.click(tapir());
      await keepComment();

      await undo();

      await waitFor(() => {
        expect(screen.queryByText(COMMENT_TEXTS.kept(KEPT))).toBeNull();
      });
      expect(tapir()).toBeChecked();

      await redo();

      expect(await screen.findByText(COMMENT_TEXTS.kept(KEPT))).toBeVisible();
    },
  );

  it('takes one press that accepts several values back as one act', WALK, async () => {
    await arrange(proposalsCore(CONTENTS));
    screen.getByRole('region', { name: PROPOSAL_TEXTS.cardLabel });
    const accepted = (): number => within(card()).queryAllByText(PROPOSAL_TEXTS.accepted).length;
    await user.click(within(card()).getByRole('button', { name: /Aceptar lo que coincide/u }));
    const taken = accepted();
    expect(taken).toBeGreaterThan(1);

    await undo();

    await waitFor(() => {
      expect(accepted()).toBe(0);
    });

    await redo();

    await waitFor(() => {
      expect(accepted()).toBe(taken);
    });
  });

  it(
    'gives her earlier act back to undo once she erases the number that she typed',
    WALK,
    async () => {
      await plain();
      screen.getByRole('region', { name: 'Especie' });
      await user.click(tapir());
      await user.type(tail(), '2');
      await user.clear(tail());

      await undo();

      await waitFor(() => {
        expect(tapir()).not.toBeChecked();
      });
    },
  );

  it('offers no redo once she makes a new choice after an undo', WALK, async () => {
    await plain();
    screen.getByRole('region', { name: 'Especie' });
    await user.click(tapir());
    await undo();
    await waitFor(() => {
      expect(tapir()).not.toBeChecked();
    });
    await user.click(setupMark());

    await redo();

    expect(tapir()).not.toBeChecked();
    expect(setupMark()).toBeChecked();
  });

  it('keeps her work again at an undo and a redo of a choice (UC-02 E2.1)', WALK, async () => {
    const api = await plain();
    screen.getByRole('region', { name: 'Especie' });
    // How many species answers each kept copy of her work holds.
    const kept = (): readonly number[] =>
      (
        inputs(
          api,
          '/annotation/keep_partial_answer',
        ) as components['schemas']['KeepPartialAnswerInput'][]
      ).map(
        (input) =>
          input.partial_answer.track_answers
            .flatMap((track) => track.field_answers)
            .filter((given) => given.field === FIELD_IDS.species).length,
      );
    await user.click(tapir());
    await waitFor(() => {
      expect(kept()).toEqual([1]);
    });

    await undo();

    await waitFor(() => {
      expect(kept()).toEqual([1, 0]);
    });

    await redo();

    await waitFor(() => {
      expect(kept()).toEqual([1, 0, 1]);
    });
  });

  const leaveTheBox = (): void => {
    act(() => {
      view().focus();
    });
  };

  it('takes back one visit to the box of a number at a time', WALK, async () => {
    await plain();
    screen.getByRole('region', { name: 'Especie' });
    await user.type(tail(), '2');
    leaveTheBox();
    await user.type(tail(), '5');
    expect(tail()).toHaveValue(25);

    await undo();

    await waitFor(() => {
      expect(tail()).toHaveValue(2);
    });
  });

  it('takes back one visit to the box of a raised count at a time', WALK, async () => {
    await plain();
    screen.getByRole('region', { name: 'Especie' });
    await user.click(tapir());
    await user.click(screen.getByRole('button', { name: ANSWER_TEXTS.biggerGroup }));
    // Each number has two figures, and its first one differs from the count that it replaces, so
    // a figure that were an act of its own would show at the undo.
    for (const typed of ['35', '57']) {
      await user.clear(raisedCount());
      await user.type(raisedCount(), typed);
      leaveTheBox();
    }
    expect(raisedCount()).toHaveValue(57);

    await undo();

    await waitFor(() => {
      expect(raisedCount()).toHaveValue(35);
    });
  });

  it('ends a raised count once she takes its species off the last animal', WALK, async () => {
    await plain();
    screen.getByRole('region', { name: 'Especie' });
    await user.click(tapir());
    await user.click(screen.getByRole('button', { name: ANSWER_TEXTS.biggerGroup }));
    await user.click(required(species().getAllByRole('radio', { name: /Oso andino/u })[0]));

    await user.click(tapir());

    // Her new mark of the species starts from its tracks again.
    expect(screen.queryByRole('button', { name: ANSWER_TEXTS.backToTracks })).toBeNull();
  });

  it('keeps the words in the open box when an undo takes back her kept comment', WALK, async () => {
    await plain();
    screen.getByRole('region', { name: 'Especie' });
    await keepComment();
    await user.click(screen.getByRole('button', { name: COMMENT_TEXTS.change }));
    const box = screen.getByRole('textbox', { name: COMMENT_TEXTS.label });
    await user.clear(box);
    await user.type(box, WORDS);

    await undo();

    await waitFor(() => {
      expect(screen.getByRole('button', { name: COMMENT_TEXTS.review })).toBeEnabled();
    });
    expect(box).toHaveValue(WORDS);
  });

  it('keeps the message of a refused save while she only writes a comment', WALK, async () => {
    const api = await plain();
    api.answer('/annotation/record_sequence_answers', {
      outcome: CallOutcome.Refused,
      refusal: { status: 409, body: { exception: 'NoRoomForAnswers' } },
    });
    screen.getByRole('region', { name: 'Especie' });
    await user.click(screen.getByRole('button', { name: new RegExp(`^${TEXTS.blank}`, 'u') }));
    const refusal = await screen.findByRole('alert');

    await user.click(screen.getByRole('button', { name: COMMENT_TEXTS.add }));
    await user.type(screen.getByRole('textbox', { name: COMMENT_TEXTS.label }), WORDS);

    expect(refusal).toBeVisible();
  });

  it('keeps a message that offers no «Deshacer» once she chooses in the panel', WALK, async () => {
    // The boxes of the detector take no join, so the screen says that nothing changed.
    await arrange(boxCore(CONTENTS, BOXED));
    screen.getByRole('region', { name: 'Especie' });
    await user.click(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(2) }));
    await press('u');
    const refusal = await screen.findByText(/No se cambió nada/u);

    await user.click(tapir());

    expect(refusal).toBeVisible();
  });

  it(
    'drops the message that offers «Deshacer» for a box once she chooses in the panel',
    WALK,
    async () => {
      await arrange(boxCore(CONTENTS, { ...BOXED, tracks: [...HER_TRACKS] }));
      screen.getByRole('region', { name: 'Especie' });
      await user.click(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(2) }));
      await press('u');
      await waitFor(() => {
        expect(document.querySelector('.annotate-band__undo')).not.toBeNull();
      });

      await user.click(tapir());

      expect(document.querySelector('.annotate-band__undo')).toBeNull();
    },
  );
});

describe('undo after she removes an animal (UC-02 V5 step 4, D-296)', () => {
  const rows = (): number => screen.getAllByRole('checkbox', { name: /^Animal \d/u }).length;
  // Marks Animal 1 as a tapir; the boxes of her own are the ones that she may remove.
  async function markedTapir(): Promise<ReturnType<typeof boxCore>> {
    const api = boxCore(CONTENTS, { ...BOXED, tracks: [...HER_TRACKS] });
    await arrange(api);
    screen.getByRole('region', { name: 'Especie' });
    await user.click(tapir());
    return api;
  }
  async function removeAnimalOne(): Promise<void> {
    await press('{Shift>}{Delete}{/Shift}');
    await screen.findByText(/Quitaste Animal 1/u);
  }

  it.each([
    { act: 'a behaviour', choose: () => user.click(behaviour('Camina')) },
    { act: 'the same species', choose: () => user.click(tapir()) },
  ])(
    'brings the raised count back with its animal, after $act on the other one',
    WALK,
    async ({ choose }) => {
      await markedTapir();
      await user.click(screen.getByRole('button', { name: ANSWER_TEXTS.biggerGroup }));
      await user.click(screen.getByRole('button', { name: ANSWER_TEXTS.raiseCount }));
      expect(raisedCount()).toHaveValue(3);
      await removeAnimalOne();
      await choose();

      await undo();
      await undo();

      await waitFor(() => {
        expect(rows()).toBe(2);
      });
      await waitFor(() => {
        expect(raisedCount()).toHaveValue(3);
      });
    },
  );

  it('keeps her raised count through a join, its undo and its redo', WALK, async () => {
    // She may join only animals whose boxes are hers and share no photo.
    const apart = HER_TRACKS.map((track, at) => ({
      ...track,
      boxes: track.boxes.slice(at, at + 1),
    }));
    await arrange(boxCore(CONTENTS, { ...BOXED, tracks: apart }));
    screen.getByRole('region', { name: 'Especie' });
    const mark = (animal: number): Promise<void> =>
      user.click(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(animal) }));
    // Only Animal 2 is a tapir, so the raise must wait until the undo of the join has drawn
    // that animal again (D-296).
    await mark(2);
    await mark(1);
    await user.click(tapir());
    await user.click(screen.getByRole('button', { name: ANSWER_TEXTS.biggerGroup }));
    await user.click(screen.getByRole('button', { name: ANSWER_TEXTS.raiseCount }));
    await mark(1);

    await press('u');

    await waitFor(() => {
      expect(rows()).toBe(1);
    });
    expect(raisedCount()).toHaveValue(3);

    await undo();

    await waitFor(() => {
      expect(rows()).toBe(2);
    });
    expect(raisedCount()).toHaveValue(3);

    await redo();

    await waitFor(() => {
      expect(rows()).toBe(1);
    });
    expect(raisedCount()).toHaveValue(3);
  });

  it('brings back the count that her saved answer raised, with its animal', WALK, async () => {
    const given = (field: string, value: string): TrackView['field_answers'][number] => ({
      field,
      kind: 'value',
      value,
      doubt: null,
      origin: 'ChosenByAnnotator',
      model: null,
    });
    const answered = HER_TRACKS.map((track, at) =>
      at === 0
        ? {
            ...track,
            field_answers: [
              given(FIELD_IDS.species, required(SPECIES_CHOICES[0]).value),
              given(FIELD_IDS.count, '3'),
            ],
          }
        : track,
    );
    await arrange(boxCore(CONTENTS, { ...BOXED, tracks: answered }));
    screen.getByRole('region', { name: 'Especie' });
    expect(raisedCount()).toHaveValue(3);
    await removeAnimalOne();

    await undo();

    await waitFor(() => {
      expect(rows()).toBe(2);
    });
    expect(raisedCount()).toHaveValue(3);
  });

  it('takes her species off an animal that came back under a new identifier', WALK, async () => {
    const api = await markedTapir();
    await removeAnimalOne();
    // The core has ended the animal, so the undo starts it under a new identifier.
    api.replace(api.tracks.filter((one) => one.track !== required(TRACKS[0]).track));
    await undo();
    const tapirRow = (): HTMLElement | null =>
      screen.queryByRole('checkbox', { name: /Animal \d Tapir/u });
    await waitFor(() => {
      expect(tapirRow()).not.toBeNull();
    });

    await undo();

    await waitFor(() => {
      expect(tapirRow()).toBeNull();
    });
  });
});

describe('what her save and «Luego» send after an acceptance (UC-02 V5, V11.2)', () => {
  type Checked = components['schemas']['ListRuleViolationsInput'];
  const acceptedValues = (answer: Checked['answer']) =>
    answer.track_answers.flatMap((track) =>
      track.field_answers.filter((given) => given.origin === 'AcceptedProposal'),
    );

  it('names the model of an accepted value after she joins, undoes and redoes', WALK, async () => {
    // She may join only animals whose boxes are hers and share no photo.
    const hers = PROPOSED.tracks.map((track, at) => ({
      ...track,
      boxes: track.boxes
        .slice(at, at + 1)
        .map((box) => ({ ...box, origin: 'PlacedByPerson' as const })),
    }));
    const api = await arrange(boxCore(CONTENTS, { ...PROPOSED, tracks: hers }));
    screen.getByRole('region', { name: PROPOSAL_TEXTS.cardLabel });
    await user.click(within(card()).getByRole('button', { name: /Zorro.*modelo 2/u }));
    const second = (): HTMLElement | null =>
      screen.queryByRole('checkbox', { name: TRACK_TEXTS.mark(2) });
    await user.click(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(2) }));
    await press('u');
    await waitFor(() => {
      expect(second()).toBeNull();
    });
    await undo();
    await waitFor(() => {
      expect(within(card()).queryByText(PROPOSAL_TEXTS.accepted)).not.toBeNull();
    });
    await redo();
    await waitFor(() => {
      expect(second()).toBeNull();
    });

    await user.click(done());

    await waitFor(() => {
      expect(inputs(api, '/annotation/list_rule_violations')).toHaveLength(1);
    });
    const [checked] = inputs(api, '/annotation/list_rule_violations') as [Checked];
    expect(acceptedValues(checked.answer)).toHaveLength(1);
  });

  it('names the model again once she undoes a timeline choice that replaced it', WALK, async () => {
    // A field of one value with time ranges, so the timeline's choice replaces her value.
    const oneAtATime = FIELDS.map((field) =>
      field.several_values ? { ...field, several_values: false } : field,
    );
    const api = await arrange(
      proposalsCore(CONTENTS).answer('/annotation/list_fields_to_answer', {
        outcome: CallOutcome.Done,
        answer: oneAtATime,
      }),
    );
    screen.getByRole('region', { name: PROPOSAL_TEXTS.cardLabel });
    const first = within(card()).getByRole('group', { name: 'Animal 1' });
    await user.click(within(first).getByRole('button', { name: /^Aceptar el animal/u }));
    await press('t');
    await user.click(await screen.findByRole('menuitem', { name: 'Come' }));
    await undo();

    await user.click(done());

    await waitFor(() => {
      expect(inputs(api, '/annotation/list_rule_violations')).toHaveLength(1);
    });
    const [checked] = inputs(api, '/annotation/list_rule_violations') as [Checked];
    expect(acceptedValues(checked.answer)).toContainEqual(
      expect.objectContaining({ field: FIELD_IDS.behaviour }),
    );
  });

  it('asks for the field again at the save once she takes the acceptance back', WALK, async () => {
    const api = await arrange(proposalsCore(CONTENTS));
    screen.getByRole('region', { name: PROPOSAL_TEXTS.cardLabel });
    await user.click(within(card()).getByRole('button', { name: /Aceptar lo que coincide/u }));
    await undo();
    await waitFor(() => {
      expect(within(card()).queryByText(PROPOSAL_TEXTS.accepted)).toBeNull();
    });

    await user.click(done());

    await waitFor(() => {
      expect(inputs(api, '/annotation/list_rule_violations')).toHaveLength(1);
    });
    const [checked] = inputs(api, '/annotation/list_rule_violations') as [Checked];
    expect(acceptedValues(checked.answer)).toEqual([]);
    expect(document.querySelector('.annotate-footer')).toHaveTextContent(/Falta.*Especie/u);
  });

  it('keeps the message of a refused save at an Enter that takes nothing', WALK, async () => {
    const api = await arrange(proposalsCore(CONTENTS));
    api.answer('/annotation/record_sequence_answers', {
      outcome: CallOutcome.Refused,
      refusal: { status: 409, body: { exception: 'NoRoomForAnswers' } },
    });
    screen.getByRole('region', { name: PROPOSAL_TEXTS.cardLabel });
    await user.click(within(card()).getByRole('button', { name: /Aceptar lo que coincide/u }));
    await user.click(done());
    const refusal = await screen.findByRole('alert');

    // Enter accepts what agrees on the selected animal, which has no value left to take.
    await press('{Enter}');

    expect(refusal).toBeVisible();
  });

  it('sets the sequence aside at «Luego», and no answer reaches the core', WALK, async () => {
    const api = await arrange(
      proposalsCore(CONTENTS, PROPOSED).answer('/media/get_preparation_progress', {
        outcome: CallOutcome.Done,
        answer: RUNNING_STAGES,
      }),
    );
    screen.getByRole('region', { name: PROPOSAL_TEXTS.cardLabel });
    await user.click(within(card()).getByRole('button', { name: /Aceptar lo que coincide/u }));

    await user.click(screen.getByRole('button', { name: TEXTS.later }));

    await waitFor(() => {
      expect(inputs(api, '/annotation/set_aside_sequence')).toHaveLength(1);
    });
    const [aside] = inputs(api, '/annotation/set_aside_sequence') as [
      components['schemas']['SetAsideSequenceInput'],
    ];
    const kept = acceptedValues(aside.partial_answer);
    expect(kept).not.toHaveLength(0);
    expect(kept.every((given) => given.model !== null)).toBe(true);
    expect(inputs(api, '/annotation/accept_proposals')).toEqual([]);
    expect(inputs(api, '/annotation/record_sequence_answers')).toEqual([]);
  });
});
