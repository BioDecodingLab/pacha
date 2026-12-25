import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { CallOutcome, type OperationInput, type OperationPath } from '../../api/local-api.ts';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable, ScreenGroup } from '../../shell/routes.tsx';
import { AnnotateSequence, type AnnotateSequenceProps } from './AnnotateSequence.tsx';
import { ANSWER_TEXTS } from './answer-texts.ts';
import { DOUBT_TEXTS } from './changes-texts.ts';
import {
  ANNOTATOR,
  ASSIGNMENT,
  BATCH,
  FIELD_IDS,
  HeldCore,
  MEDIA,
  NEXT_SEQUENCE,
  SavingCore,
  savingCore,
  SEQUENCE,
  SPECIES_CHOICES,
  BEHAVIOUR_CHOICES,
  TRACKS,
  required,
} from './fixtures.ts';
import { FOOTER_KEYS } from './SequenceFooter.tsx';
import { SAVE_TEXTS, TEXTS } from './texts.ts';

// Each medium's file is a few invented bytes; jsdom decodes no image, so any bytes serve.
const CONTENTS = Object.fromEntries(MEDIA.map((view) => [view.medium, 'AAEC']));

// A test that saves a sequence, reads it back and moves on walks a screen and its dialog, which
// runs several times slower on the node's parallel checks than alone. Each of these tests may run
// for up to 20 s, and its waits keep testing-library's 1 s (rule 10 of docs/testing.md, D-1119).
const WALK = 20_000;

const RECORD = '/annotation/record_sequence_answers';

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

// The time on screen reads performance.now(), which a test freezes and moves by hand, so no wait
// and no machine speed decides what the answer records.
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
  Reflect.deleteProperty(document, 'visibilityState');
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

function arrange(
  api: SavingCore = savingCore(CONTENTS),
  props: Partial<AnnotateSequenceProps> = {},
): SavingCore {
  const routes = new RouteTable([
    {
      id: screenId('anotar'),
      group: ScreenGroup.MyWork,
      label: 'Anotar',
      icon: null,
      Screen: () => (
        <AnnotateSequence annotator={ANNOTATOR} assignment={ASSIGNMENT} batch={BATCH} {...props} />
      ),
    },
  ]);
  render(<ApplicationFrame routes={routes} api={api} />);
  return api;
}

const TAPIR = required(SPECIES_CHOICES[0]).value;
const WALKS = required(BEHAVIOUR_CHOICES[0]).value;
const ANIMALS = TRACKS.map((track) => track.track);

// She selects the three animals and marks one species, one behaviour and «No se ve» for the sex,
// as frame 46:841 draws her answer.
async function answerEveryAnimal(): Promise<void> {
  await userEvent.click(await screen.findByRole('button', { name: 'Marcar todas' }));
  const first = screen.getByRole('radiogroup', { name: ANSWER_TEXTS.firstOfList });
  await userEvent.click(within(first).getByRole('radio', { name: /Tapir de montaña/ }));
  await userEvent.click(
    within(screen.getByRole('toolbar', { name: 'Qué hace' })).getByRole('button', {
      name: 'Camina',
    }),
  );
  await userEvent.click(
    within(screen.getByRole('radiogroup', { name: 'Sexo' })).getByRole('radio', {
      name: ANSWER_TEXTS.notVisible,
    }),
  );
}

const doneButton = (): HTMLElement =>
  screen.getByRole('button', { name: new RegExp(`^${TEXTS.done}`, 'u') });

const blankButton = (): HTMLElement =>
  screen.getByRole('button', { name: new RegExp(`^${TEXTS.blank}`, 'u') });

function callsTo(core: SavingCore, path: OperationPath): readonly { readonly input: unknown }[] {
  return core.calls.filter((call) => call.path === path);
}

// Holds the answer of one operation until the test releases it, so a test acts while a save is
// under way or while the fields are still read.
function holdCall(core: SavingCore, held: OperationPath): () => void {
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

// Sets the window's visibility and tells the screen, as the browser does when she switches away.
function setVisibility(state: 'visible' | 'hidden'): void {
  Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => state });
  document.dispatchEvent(new Event('visibilitychange'));
}

// The footer's acts stay in the page behind the dialog, which Radix hides from the accessibility
// tree, so a test that reads them there asks for hidden elements.
const actBehindTheDialog = (label: string): HTMLElement =>
  screen.getByRole('button', { name: new RegExp(`^${label}`, 'u'), hidden: true });

function saveInput(core: SavingCore): OperationInput<typeof RECORD> {
  const [call] = callsTo(core, RECORD);
  return required(call).input as OperationInput<typeof RECORD>;
}

function focusTheScreen(): void {
  screen.getByRole('region', { name: TEXTS.screenLabel }).focus();
}

const dialog = (): Promise<HTMLElement> => screen.findByRole('dialog', { name: SAVE_TEXTS.saved });

describe('«Listo, siguiente» saves her answer (UC-02 step 3)', () => {
  it(
    'calls record_sequence_answers with her answer on each animal and the time on screen',
    async () => {
      const core = arrange();
      await answerEveryAnimal();
      clock = 12_345;

      await userEvent.click(doneButton());

      await dialog();
      const answer = (field: string, value: string | null, kind = 'value'): object => ({
        field,
        kind,
        value,
        doubt: null,
        origin: 'ChosenByAnnotator',
        model: null,
      });
      expect(callsTo(core, RECORD)).toHaveLength(1);
      expect(saveInput(core)).toEqual({
        annotator: ANNOTATOR,
        assignment: ASSIGNMENT,
        sequence: SEQUENCE.sequence,
        answer: {
          sequence: SEQUENCE.sequence,
          blank: false,
          comment: null,
          marked_camera_setup: false,
          raised_counts: [],
          second_look_confirmed: false,
          time_on_screen: 'PT12.345S',
          track_answers: ANIMALS.map((track) => ({
            track,
            field_answers: [
              answer(FIELD_IDS.species, TAPIR),
              answer(FIELD_IDS.count, '3'),
              answer(FIELD_IDS.behaviour, WALKS),
              answer(FIELD_IDS.sex, null, 'not visible'),
            ],
            behaviour_spans: [],
          })),
        },
      });
    },
    WALK,
  );

  it(
    'shows a flagged species as «Duda» in the dialog «Guardada», with its count from the tracks (UC-02 V2)',
    async () => {
      arrange();
      await screen.findByRole('region', { name: 'Especie' });
      await userEvent.click(screen.getByRole('button', { name: /^Duda/u }));
      const doubt = await screen.findByRole('dialog', { name: DOUBT_TEXTS.title });
      await userEvent.click(within(doubt).getByRole('button', { name: 'Especie' }));
      await userEvent.click(within(doubt).getByRole('button', { name: DOUBT_TEXTS.send }));

      await userEvent.click(doneButton());

      const saved = await dialog();
      expect(within(saved).getByText(DOUBT_TEXTS.saved)).toBeVisible();
      const rows = within(within(saved).getByRole('group', { name: SAVE_TEXTS.rowsLabel }));
      expect(rows.getAllByRole('term').map((term) => term.textContent)).toEqual([
        'Especie',
        'Cuántos',
      ]);
      expect(rows.getAllByRole('definition').map((value) => value.textContent)).toEqual([
        SAVE_TEXTS.doubt,
        '1, de las pistas',
      ]);
    },
    WALK,
  );

  it(
    'adds nothing to the time on screen for the time that the window stays hidden',
    async () => {
      const core = arrange();
      await answerEveryAnimal();
      clock = 5000;

      setVisibility('hidden');
      clock = 65_000;
      setVisibility('visible');
      clock = 67_000;
      await userEvent.click(doneButton());

      await dialog();
      expect(saveInput(core).answer.time_on_screen).toBe('PT7S');
    },
    WALK,
  );

  it(
    'counts nothing for a sequence that shows while the window is hidden, until the window shows again',
    async () => {
      // The next sequence arrives while she has the window hidden, so its count must not start.
      setVisibility('hidden');
      const core = arrange();
      await answerEveryAnimal();
      clock = 90_000;

      setVisibility('visible');
      clock = 92_500;
      await userEvent.click(doneButton());

      await dialog();
      expect(saveInput(core).answer.time_on_screen).toBe('PT2.5S');
    },
    WALK,
  );

  it(
    'shows «Guardada» with her answer and the sequences left, read back from the core',
    async () => {
      const core = arrange();
      await answerEveryAnimal();
      const readsBefore = callsTo(core, '/annotation/count_sequences_left').length;

      await userEvent.click(doneButton());

      const saved = await dialog();
      expect(saved).toHaveAccessibleDescription(
        'Esto respondiste en esta secuencia. Te faltan 105.',
      );
      const rows = within(within(saved).getByRole('group', { name: SAVE_TEXTS.rowsLabel }));
      expect(rows.getAllByRole('term').map((term) => term.textContent)).toEqual([
        'Especie',
        'Cuántos',
        'Qué hace',
        'Sexo',
      ]);
      expect(rows.getAllByRole('definition').map((value) => value.textContent)).toEqual([
        'Tapir de montaña',
        '3, de las pistas',
        'Camina',
        'No se ve',
      ]);
      expect(callsTo(core, '/annotation/get_current_answer').map((call) => call.input)).toEqual([
        { annotator: ANNOTATOR, sequence: SEQUENCE.sequence },
      ]);
      // The save adds one read of the count, after the canvas's own.
      const reads = callsTo(core, '/annotation/count_sequences_left');
      expect(reads).toHaveLength(readsBefore + 1);
      expect(reads.at(-1)?.input).toEqual({ holder: ANNOTATOR, assignment: ASSIGNMENT });
      expect(saved).not.toHaveTextContent('Falta');
      // The three animals share one answer, so one group needs no names above its rows.
      expect(within(saved).queryByText(/^Animal/u)).toBeNull();
    },
    WALK,
  );

  it(
    'names the animals of each group above its rows when her answer holds two groups',
    async () => {
      arrange();
      await screen.findByRole('button', { name: 'Marcar todas' });
      const chooseSpecies = async (name: RegExp): Promise<void> => {
        const first = screen.getByRole('radiogroup', { name: ANSWER_TEXTS.firstOfList });
        await userEvent.click(within(first).getByRole('radio', { name }));
      };
      // Animal 1 starts selected; she adds Animal 2 for the tapir, then answers bear for Animal 3.
      await userEvent.click(screen.getByRole('checkbox', { name: /Animal 2/ }));
      await chooseSpecies(/Tapir de montaña/);
      await userEvent.click(screen.getByRole('checkbox', { name: /Animal 1/ }));
      await userEvent.click(screen.getByRole('checkbox', { name: /Animal 2/ }));
      await userEvent.click(screen.getByRole('checkbox', { name: /Animal 3/ }));
      await chooseSpecies(/Oso andino/);

      await userEvent.click(doneButton());

      const saved = await dialog();
      expect(
        within(saved)
          .getAllByText(/^Animal/u)
          .map((names) => names.textContent),
      ).toEqual(['Animal 1, Animal 2', 'Animal 3']);
    },
    WALK,
  );

  it(
    'gives the focus to «Siguiente secuencia» when the confirmation opens',
    async () => {
      arrange();
      await answerEveryAnimal();

      await userEvent.click(doneButton());

      await dialog();
      expect(screen.getByRole('button', { name: /^Siguiente secuencia/u })).toHaveFocus();
    },
    WALK,
  );

  it(
    'says that nothing is left when it was her last sequence',
    async () => {
      const core = arrange();
      core.afterSave('/annotation/count_sequences_left', { outcome: CallOutcome.Done, answer: 0 });
      await answerEveryAnimal();

      await userEvent.click(doneButton());

      expect(await dialog()).toHaveAccessibleDescription(
        'Esto respondiste en esta secuencia. No te falta ninguna.',
      );
    },
    WALK,
  );

  it(
    'says «Te falta 1.» in the singular when one sequence is left',
    async () => {
      const core = arrange();
      core.afterSave('/annotation/count_sequences_left', { outcome: CallOutcome.Done, answer: 1 });
      await answerEveryAnimal();

      await userEvent.click(doneButton());

      expect(await dialog()).toHaveAccessibleDescription(
        'Esto respondiste en esta secuencia. Te falta 1.',
      );
    },
    WALK,
  );

  it(
    'still says that her answer is saved when the core cannot read it back',
    async () => {
      const core = arrange();
      core
        .answer('/annotation/get_current_answer', { outcome: CallOutcome.CoreUnavailable })
        .afterSave('/annotation/count_sequences_left', { outcome: CallOutcome.CoreUnavailable });
      await answerEveryAnimal();

      await userEvent.click(doneButton());

      const saved = await dialog();
      expect(saved).toHaveAccessibleDescription('Tu respuesta quedó guardada.');
      expect(within(saved).queryByRole('group', { name: SAVE_TEXTS.rowsLabel })).toBeNull();
      expect(within(saved).getByRole('button', { name: /^Siguiente secuencia/u })).toBeEnabled();
    },
    WALK,
  );

  it(
    'saves once for a double click',
    async () => {
      const core = arrange();
      await answerEveryAnimal();
      const button = doneButton();

      fireEvent.click(button);
      fireEvent.click(button);

      await dialog();
      expect(callsTo(core, RECORD)).toHaveLength(1);
    },
    WALK,
  );

  it.each([
    [
      TEXTS.done,
      TEXTS.blank,
      async (): Promise<void> => {
        await answerEveryAnimal();
      },
    ],
    [
      TEXTS.blank,
      TEXTS.done,
      async (): Promise<void> => {
        await screen.findByRole('button', { name: 'Marcar todas' });
      },
    ],
  ])(
    'shows a spinner on «%s» while it saves, holds «%s» until the core answers, and frees both after',
    async (saving, other, mark) => {
      const core = arrange();
      const release = holdCall(core, RECORD);
      await mark();
      const label = (text: string): RegExp => new RegExp(`^${text}`, 'u');

      await userEvent.click(screen.getByRole('button', { name: label(saving) }));

      await waitFor(() => {
        expect(screen.getByRole('button', { name: label(saving) })).toHaveAttribute(
          'aria-busy',
          'true',
        );
      });
      expect(screen.getByRole('button', { name: label(other) })).toBeDisabled();
      release();
      await dialog();
      for (const text of [saving, other]) {
        expect(actBehindTheDialog(text)).toBeEnabled();
        expect(actBehindTheDialog(text)).not.toHaveAttribute('aria-busy');
      }
    },
    WALK,
  );

  it(
    'keeps the spinner when she changes her answer while the save is under way',
    async () => {
      const core = arrange();
      const release = holdCall(core, RECORD);
      await answerEveryAnimal();
      await userEvent.click(doneButton());
      await waitFor(() => {
        expect(doneButton()).toHaveAttribute('aria-busy', 'true');
      });

      await userEvent.click(
        within(screen.getByRole('radiogroup', { name: 'Sexo' })).getByRole('radio', {
          name: 'Macho',
        }),
      );

      expect(doneButton()).toHaveAttribute('aria-busy', 'true');
      expect(blankButton()).toBeDisabled();
      release();
      await dialog();
    },
    WALK,
  );

  it(
    'saves once for two presses of the key A before the core answers',
    async () => {
      const core = arrange();
      const release = holdCall(core, RECORD);
      await answerEveryAnimal();
      focusTheScreen();
      const screenElement = screen.getByRole('region', { name: TEXTS.screenLabel });

      fireEvent.keyDown(screenElement, { key: 'a' });
      fireEvent.keyDown(screenElement, { key: 'a' });
      fireEvent.keyDown(screenElement, { key: 'b' });
      release();

      await dialog();
      expect(callsTo(core, RECORD)).toHaveLength(1);
      expect(saveInput(core).answer.blank).toBe(false);
    },
    WALK,
  );
});

describe('the keys A and B save while the screen has the focus (WCAG 2.2, criterion 2.1.4)', () => {
  it(
    'saves her answer with the key A',
    async () => {
      const core = arrange();
      await answerEveryAnimal();
      focusTheScreen();

      await userEvent.keyboard('a');

      await dialog();
      expect(callsTo(core, RECORD)).toHaveLength(1);
      expect(saveInput(core).answer.blank).toBe(false);
    },
    WALK,
  );

  it(
    'answers «No hay animal» with the key B',
    async () => {
      const core = arrange();
      await screen.findByRole('button', { name: 'Marcar todas' });
      focusTheScreen();

      await userEvent.keyboard('b');

      await dialog();
      expect(saveInput(core).answer.blank).toBe(true);
    },
    WALK,
  );

  it(
    'saves nothing for a key that she holds down, and still keeps the browser from acting on it',
    async () => {
      const core = arrange();
      await answerEveryAnimal();
      focusTheScreen();

      const proceeded = fireEvent.keyDown(screen.getByRole('region', { name: TEXTS.screenLabel }), {
        key: FOOTER_KEYS.done,
        repeat: true,
      });

      expect(callsTo(core, RECORD)).toHaveLength(0);
      expect(proceeded).toBe(false);
    },
    WALK,
  );

  it(
    'saves her answer with a capital A, as a locked capital letter types it',
    async () => {
      const core = arrange();
      await answerEveryAnimal();
      focusTheScreen();

      fireEvent.keyDown(screen.getByRole('region', { name: TEXTS.screenLabel }), { key: 'A' });

      await dialog();
      expect(callsTo(core, RECORD)).toHaveLength(1);
    },
    WALK,
  );

  it.each([
    ['Control', { ctrlKey: true }],
    ['Meta', { metaKey: true }],
    ['Alt', { altKey: true }],
  ])(
    'saves nothing for the key A pressed with %s, which the system keeps for itself',
    async (_modifier, held) => {
      const core = arrange();
      await answerEveryAnimal();
      focusTheScreen();

      fireEvent.keyDown(screen.getByRole('region', { name: TEXTS.screenLabel }), {
        key: 'a',
        ...held,
      });

      expect(callsTo(core, RECORD)).toHaveLength(0);
    },
    WALK,
  );

  it(
    'saves nothing for a key that a control inside the screen already handled',
    async () => {
      const core = arrange();
      await answerEveryAnimal();
      const checkbox = screen.getByRole('checkbox', { name: /Animal 1/ });
      checkbox.addEventListener('keydown', (event) => {
        event.preventDefault();
      });

      fireEvent.keyDown(checkbox, { key: 'a' });

      expect(callsTo(core, RECORD)).toHaveLength(0);
    },
    WALK,
  );

  it(
    'saves nothing for the key A while the focus sits in the sidebar',
    async () => {
      const core = arrange();
      await answerEveryAnimal();
      const sidebar = screen.getByRole('navigation', { name: 'Navegación principal' });
      within(sidebar).getByRole('button', { name: 'Anotar' }).focus();

      await userEvent.keyboard('ab');

      expect(callsTo(core, RECORD)).toHaveLength(0);
    },
    WALK,
  );
});

describe('«No hay animal» saves the answer blank (UC-02 step 3, V6)', () => {
  it(
    'shows neither act and takes no key until the core says which fields she answers',
    async () => {
      // The screen reads the fields as it mounts, so the core holds the read before the render.
      const core = savingCore(CONTENTS);
      const release = holdCall(core, '/annotation/list_fields_to_answer');
      arrange(core);
      await screen.findByText(ANSWER_TEXTS.loading);
      focusTheScreen();

      await userEvent.keyboard('b');

      expect(screen.queryByRole('button', { name: new RegExp(`^${TEXTS.blank}`, 'u') })).toBeNull();
      expect(screen.queryByRole('button', { name: new RegExp(`^${TEXTS.done}`, 'u') })).toBeNull();
      expect(callsTo(core, RECORD)).toHaveLength(0);
      release();
      expect(await screen.findByRole('button', { name: /^No hay animal/u })).toBeEnabled();
    },
    WALK,
  );

  it(
    'calls record_sequence_answers with a blank answer that names no track, and asks no confirmation',
    async () => {
      const core = arrange();
      await screen.findByRole('button', { name: 'Marcar todas' });
      clock = 4200;

      await userEvent.click(blankButton());

      await dialog();
      expect(saveInput(core)).toEqual({
        annotator: ANNOTATOR,
        assignment: ASSIGNMENT,
        sequence: SEQUENCE.sequence,
        answer: {
          sequence: SEQUENCE.sequence,
          blank: true,
          comment: null,
          marked_camera_setup: false,
          raised_counts: [],
          second_look_confirmed: false,
          time_on_screen: 'PT4.2S',
          track_answers: [],
        },
      });
    },
    WALK,
  );

  it(
    'says that she answered no animal, with the sequences left, and reads no answer back',
    async () => {
      const core = arrange();
      await screen.findByRole('button', { name: 'Marcar todas' });

      await userEvent.click(blankButton());

      const saved = await dialog();
      expect(saved).toHaveAccessibleDescription(
        'Respondiste vacía: no hay ningún animal. Te faltan 105.',
      );
      // The one row says the answer itself (frame 513:91694).
      expect(within(saved).getByRole('group', { name: SAVE_TEXTS.rowsLabel })).toHaveTextContent(
        /^Respuesta\s*vacía$/u,
      );
      expect(callsTo(core, '/annotation/get_current_answer')).toHaveLength(0);
    },
    WALK,
  );
});

describe('«Siguiente secuencia» shows the next sequence (UC-02 step 4)', () => {
  it(
    'asks for the next sequence and shows it with its own animals and no mark of the last one',
    async () => {
      const core = arrange();
      await answerEveryAnimal();
      await userEvent.click(doneButton());

      await userEvent.click(
        within(await dialog()).getByRole('button', { name: /^Siguiente secuencia/u }),
      );

      expect(await screen.findByRole('checkbox', { name: /Animal 1/ })).toBeVisible();
      expect(screen.queryByRole('checkbox', { name: /Animal 2/ })).toBeNull();
      expect(screen.queryByRole('dialog')).toBeNull();
      expect(callsTo(core, '/annotation/get_next_sequence').map((call) => call.input)).toEqual([
        { annotator: ANNOTATOR, assignment: ASSIGNMENT },
        { annotator: ANNOTATOR, assignment: ASSIGNMENT },
      ]);
      expect(await screen.findByText('105 por responder')).toBeVisible();
      expect(screen.getByRole('region', { name: ANSWER_TEXTS.yourTitle })).toHaveTextContent(
        ANSWER_TEXTS.noSpeciesYet,
      );
      expect(screen.getByRole('region', { name: TEXTS.screenLabel })).toHaveFocus();
    },
    WALK,
  );

  it(
    'saves the next sequence under its own identifier, with a time that starts again',
    async () => {
      const core = arrange();
      await answerEveryAnimal();
      clock = 30_000;
      await userEvent.click(doneButton());
      await userEvent.click(
        within(await dialog()).getByRole('button', { name: /^Siguiente secuencia/u }),
      );
      await screen.findByRole('checkbox', { name: /Animal 1/ });
      clock = 34_000;

      await userEvent.click(blankButton());

      await dialog();
      const [, second] = callsTo(core, RECORD);
      expect(second?.input).toMatchObject({
        sequence: NEXT_SEQUENCE.sequence,
        answer: { sequence: NEXT_SEQUENCE.sequence, blank: true, time_on_screen: 'PT4S' },
      });
    },
    WALK,
  );

  it(
    'shows neither the sequence nor an act that saves while the next one is read, so nothing saves twice',
    async () => {
      const core = new HeldCore();
      arrange(savingCore(CONTENTS, core));
      await answerEveryAnimal();
      await userEvent.click(doneButton());

      await userEvent.click(
        within(await dialog()).getByRole('button', { name: /^Siguiente secuencia/u }),
      );

      expect(await screen.findByRole('status')).toHaveTextContent(TEXTS.loading);
      expect(screen.queryByRole('checkbox', { name: /Animal/ })).toBeNull();
      expect(screen.queryByRole('button', { name: new RegExp(`^${TEXTS.done}`, 'u') })).toBeNull();
      core.open();
      expect(await screen.findByRole('checkbox', { name: /Animal 1/ })).toBeVisible();
    },
    WALK,
  );

  it.each([
    [
      'the button',
      async (): Promise<void> => {
        await userEvent.click(screen.getByRole('button', { name: /^Siguiente secuencia/u }));
      },
    ],
    [
      'the cross',
      async (): Promise<void> => {
        await userEvent.click(screen.getByRole('button', { name: SAVE_TEXTS.close }));
      },
    ],
    [
      'Escape',
      async (): Promise<void> => {
        await userEvent.keyboard('{Escape}');
      },
    ],
  ])(
    'shows the next sequence when she leaves the confirmation with %s',
    async (_way, leave) => {
      const core = arrange();
      await answerEveryAnimal();
      await userEvent.click(doneButton());
      await dialog();

      await leave();

      expect(await screen.findByRole('checkbox', { name: /Animal 1/ })).toBeVisible();
      expect(callsTo(core, '/annotation/get_next_sequence')).toHaveLength(2);
      expect(callsTo(core, RECORD)).toHaveLength(1);
    },
    WALK,
  );

  it(
    'stays on the confirmation when she clicks on the veil, since a stray click could skip a sequence',
    async () => {
      const core = arrange();
      await answerEveryAnimal();
      await userEvent.click(doneButton());
      await dialog();

      const veil = document.querySelector('.dialog-veil');
      await userEvent.click(veil ?? document.body);

      expect(screen.getByRole('dialog', { name: SAVE_TEXTS.saved })).toBeVisible();
      expect(callsTo(core, '/annotation/get_next_sequence')).toHaveLength(1);
    },
    WALK,
  );

  it(
    'draws the button of the confirmation in medium size with no key, as frame 51:2451 sets «Con tecla» to false (D-1117)',
    async () => {
      const core = arrange();
      await answerEveryAnimal();
      await userEvent.click(doneButton());
      const saved = await dialog();
      const next = within(saved).getByRole('button', { name: SAVE_TEXTS.next });

      // The chip of a key is hidden from the accessibility tree, so only its element and the
      // button's key shortcut show it. The key A leaves the confirmation where it is.
      await userEvent.keyboard('a');

      expect(next).toHaveClass('button--medium');
      expect(next.querySelector('kbd')).toBeNull();
      expect(next).not.toHaveAttribute('aria-keyshortcuts');
      expect(callsTo(core, '/annotation/get_next_sequence')).toHaveLength(1);
    },
    WALK,
  );
});

describe('a save that fails keeps her answer on the screen and says why (UC-02 E4, E8, E10, E15; UC-48 E4, E5)', () => {
  it.each([
    ['AssignmentNoLongerOpen', 'Tu asignación en este lote ya no está abierta.'],
    ['SequenceNoLongerInBatch', 'La coordinación sacó esta secuencia de tu lote.'],
    ['FieldNoLongerAsked', 'La coordinación dejó de pedir un campo de este lote.'],
    [
      'FieldWithoutAnswer',
      'Falta responder un campo en alguna pista. Elige un valor o «No se ve» en cada campo.',
    ],
    [
      'IndividualOnTwoTracks',
      'Elegiste el mismo individuo para dos animales. Un individuo va en una sola pista de la secuencia.',
    ],
    [
      'IndividualMergedOrDeleted',
      'Otra persona ya unió o borró el individuo que elegiste. Elige otro.',
    ],
    [
      'NoRoomForAnswers',
      'Tu computadora tiene menos de 500 MB libres. Libera espacio y guarda otra vez.',
    ],
  ] as const)(
    'names the cause of a refusal «%s» and shows no confirmation',
    async (exception, reason) => {
      const core = arrange();
      core.answer(RECORD, {
        outcome: CallOutcome.Refused,
        refusal: { status: 409, body: { exception } },
      });
      await answerEveryAnimal();

      await userEvent.click(doneButton());

      expect(await screen.findByRole('alert')).toHaveTextContent(`${SAVE_TEXTS.failed} ${reason}`);
      expect(screen.queryByRole('dialog')).toBeNull();
      expect(callsTo(core, '/annotation/get_current_answer')).toHaveLength(0);
      expect(callsTo(core, '/annotation/get_next_sequence')).toHaveLength(1);
    },
    WALK,
  );

  it.each([
    [
      { outcome: CallOutcome.Refused, refusal: { status: 403, body: { role: 'Annotator' } } },
      'Tu rol no permite anotar este lote.',
    ],
    [
      { outcome: CallOutcome.Refused, refusal: { status: 404, body: { identifier: 'x' } } },
      'Ese lote ya no es tuyo o ya no existe en PACHA.',
    ],
    [
      { outcome: CallOutcome.Refused, refusal: { status: 501, body: { operation: 'x' } } },
      'Esta parte de PACHA todavía no está construida.',
    ],
    [
      { outcome: CallOutcome.Refused, refusal: { status: 422, body: { detail: 'x' } } },
      SAVE_TEXTS.fault,
    ],
    [
      { outcome: CallOutcome.CoreUnavailable },
      'PACHA todavía no responde. Vuelve a intentarlo en un momento.',
    ],
  ] as const)(
    'words every other failure of the call',
    async (result, cause) => {
      const core = arrange();
      core.answer(RECORD, result as never);
      await answerEveryAnimal();

      await userEvent.click(doneButton());

      expect(await screen.findByRole('alert')).toHaveTextContent(`${SAVE_TEXTS.failed} ${cause}`);
    },
    WALK,
  );

  it(
    'keeps what she marked and lets her save again once the cause is gone',
    async () => {
      const core = arrange();
      core.answer(RECORD, {
        outcome: CallOutcome.Refused,
        refusal: { status: 409, body: { exception: 'FieldWithoutAnswer' } },
      });
      await answerEveryAnimal();
      await userEvent.click(doneButton());
      await screen.findByRole('alert');

      // Her marks are where she left them, and both acts work again.
      expect(screen.getByText('Cuántos 3, de las pistas')).toBeVisible();
      expect(
        within(screen.getByRole('radiogroup', { name: ANSWER_TEXTS.firstOfList })).getByRole(
          'radio',
          {
            name: /Tapir de montaña/,
          },
        ),
      ).toBeChecked();
      expect(doneButton()).not.toHaveAttribute('aria-busy');
      expect(blankButton()).toBeEnabled();
      core.answer(RECORD, { outcome: CallOutcome.Done, answer: undefined });
      await userEvent.click(doneButton());

      await dialog();
      expect(callsTo(core, RECORD)).toHaveLength(2);
      expect(saveInput(core)).toEqual((callsTo(core, RECORD)[1] as { input: unknown }).input);
      expect(screen.queryByRole('alert')).toBeNull();
    },
    WALK,
  );

  it(
    'takes the cause off the screen when she changes her answer',
    async () => {
      const core = arrange();
      core.answer(RECORD, {
        outcome: CallOutcome.Refused,
        refusal: { status: 409, body: { exception: 'FieldWithoutAnswer' } },
      });
      await answerEveryAnimal();
      await userEvent.click(doneButton());
      await screen.findByRole('alert');

      await userEvent.click(
        within(screen.getByRole('radiogroup', { name: 'Sexo' })).getByRole('radio', {
          name: 'Macho',
        }),
      );

      expect(screen.queryByRole('alert')).toBeNull();
    },
    WALK,
  );

  it(
    'names the cause of a failed «No hay animal» too, and keeps the screen as it was',
    async () => {
      const core = arrange();
      core.answer(RECORD, { outcome: CallOutcome.CoreUnavailable });
      await screen.findByRole('button', { name: 'Marcar todas' });

      await userEvent.click(blankButton());

      expect(await screen.findByRole('alert')).toHaveTextContent(
        `${SAVE_TEXTS.failed} PACHA todavía no responde. Vuelve a intentarlo en un momento.`,
      );
      expect(saveInput(core).answer.blank).toBe(true);
      expect(screen.queryByRole('dialog')).toBeNull();
      expect(blankButton()).toBeEnabled();
    },
    WALK,
  );
});
