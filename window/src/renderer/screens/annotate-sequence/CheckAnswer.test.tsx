import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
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
  countAboveTracks,
  FIELD_IDS,
  MEDIA,
  missingField,
  type SavingCore,
  savingCore,
  SEQUENCE,
  SPECIES_CHOICES,
  TRACKS,
  required,
} from './fixtures.ts';
import type { TrackView } from './answer-draft.ts';
import { SHORTCUT_ROWS } from './shortcuts.ts';
import { CHECK_TEXTS, SHORTCUT_TEXTS, TEXTS } from './texts.ts';

// Each medium's file is a few invented bytes; jsdom decodes no image, so any bytes serve.
const CONTENTS = Object.fromEntries(MEDIA.map((view) => [view.medium, 'AAEC']));

// A test that walks the screen through a check, a dialog and a save runs several times slower on
// the node's parallel checks than alone, so each may run for up to 20 s while its waits keep
// testing-library's 1 s (rule 10 of docs/testing.md, D-1119).
const WALK = 20_000;

// The keys of the boxes and tracks, which stand after the answer's acts on a sequence.
const BOX_KEYS = [
  'V · N',
  'H',
  '0',
  'Esc',
  '← · →',
  'Shift + ← · →',
  'Alt + ← · →',
  'Inicio · Fin',
  'I · F',
  'K',
  'O',
  'Supr',
  'Shift + Supr',
  'L',
  'S',
  'U',
  'T',
  'Ctrl + Z · Y',
];
const CHECK = '/annotation/list_rule_violations';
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
const ANIMALS = TRACKS.map((track) => track.track);

// She selects the three animals and marks the tapir for all of them.
async function markTheTapir(): Promise<void> {
  await userEvent.click(await screen.findByRole('button', { name: 'Marcar todas' }));
  const first = screen.getByRole('radiogroup', { name: ANSWER_TEXTS.firstOfList });
  await userEvent.click(within(first).getByRole('radio', { name: /Tapir de montaña/ }));
}

const doneButton = (): HTMLElement =>
  screen.getByRole('button', { name: new RegExp(`^${TEXTS.done}`, 'u') });

const blankButton = (): HTMLElement =>
  screen.getByRole('button', { name: new RegExp(`^${TEXTS.blank}`, 'u') });

const yours = (): HTMLElement => screen.getByRole('region', { name: ANSWER_TEXTS.yourTitle });

function callsTo(core: SavingCore, path: OperationPath): readonly { readonly input: unknown }[] {
  return core.calls.filter((call) => call.path === path);
}

function inputOf<P extends OperationPath>(core: SavingCore, path: P): OperationInput<P> {
  return required(callsTo(core, path)[0]).input as OperationInput<P>;
}

// Raises the tapir's count above its three tracks to the number given.
async function raiseTo(count: number): Promise<void> {
  await userEvent.click(within(yours()).getByRole('button', { name: ANSWER_TEXTS.biggerGroup }));
  for (let now = 4; now < count; now += 1) {
    await userEvent.click(within(yours()).getByRole('button', { name: ANSWER_TEXTS.raiseCount }));
  }
}

const MISSING_BEHAVIOUR = ANIMALS.map((track) => missingField(FIELD_IDS.behaviour, track));
const MISSING_SEX = ANIMALS.map((track) => missingField(FIELD_IDS.sex, track));

describe('a field without an answer blocks the save and is named (UC-02 E8)', () => {
  it(
    'checks the answer before it saves, names the missing fields at the foot of the stage and saves nothing',
    async () => {
      const core = arrange();
      core.answer(CHECK, {
        outcome: CallOutcome.Done,
        answer: [...MISSING_BEHAVIOUR, ...MISSING_SEX],
      });
      await markTheTapir();

      await userEvent.click(doneButton());

      const notice = await screen.findByRole('alert');
      expect(notice).toHaveTextContent(
        'Falta responder «Qué hace» y «Sexo». Elige un valor, «No se ve» o marca una duda: todavía no se guardó nada.',
      );
      expect(notice.closest('.annotate-canvas__notice')).not.toBeNull();
      expect(callsTo(core, CHECK)).toHaveLength(1);
      expect(inputOf(core, CHECK)).toEqual(
        expect.objectContaining({ annotator: ANNOTATOR, sequence: SEQUENCE.sequence }),
      );
      expect(callsTo(core, RECORD)).toHaveLength(0);
      expect(doneButton()).not.toHaveAttribute('aria-busy');
    },
    WALK,
  );

  it(
    'scrolls the band into view when it comes, since the footer lies far below the photo on a narrow screen',
    async () => {
      const scrolled = vi.fn();
      Object.defineProperty(Element.prototype, 'scrollIntoView', {
        value: scrolled,
        configurable: true,
      });
      const core = arrange();
      core.answer(CHECK, { outcome: CallOutcome.Done, answer: MISSING_BEHAVIOUR });
      await markTheTapir();

      await userEvent.click(doneButton());

      const notice = await screen.findByRole('alert');
      expect(scrolled).toHaveBeenCalledWith({ block: 'nearest' });
      expect(scrolled.mock.contexts[0]).toBe(notice.parentElement);
    },
    WALK,
  );

  it(
    'sends the check the answer that the save would send',
    async () => {
      const core = arrange();
      await markTheTapir();

      await userEvent.click(doneButton());

      await waitFor(() => {
        expect(callsTo(core, RECORD)).toHaveLength(1);
      });
      const checked = inputOf(core, CHECK).answer;
      const saved = inputOf(core, RECORD).answer;
      expect(checked).toEqual(saved);
      expect(checked.track_answers.map((given) => given.track)).toEqual(ANIMALS);
    },
    WALK,
  );

  it(
    'offers the flag in the sentence when the missing field is the species, which «Duda» flags',
    async () => {
      const core = arrange();
      core.answer(CHECK, {
        outcome: CallOutcome.Done,
        answer: ANIMALS.map((track) => missingField(FIELD_IDS.species, track)),
      });
      await screen.findByRole('region', { name: 'Especie' });

      await userEvent.click(doneButton());

      expect(await screen.findByRole('alert')).toHaveTextContent(
        'Falta responder «Especie». Elige un valor, «No se ve» o marca una duda: todavía no se guardó nada.',
      );
    },
    WALK,
  );

  it(
    'keeps the band and her answer when she opens «Duda» with the key D and cancels it',
    async () => {
      const core = arrange();
      core.answer(CHECK, {
        outcome: CallOutcome.Done,
        answer: [...MISSING_BEHAVIOUR, ...MISSING_SEX],
      });
      await markTheTapir();
      await userEvent.click(doneButton());
      expect(await screen.findByRole('alert')).toHaveTextContent(
        /^Falta responder «Qué hace» y «Sexo»/u,
      );
      screen.getByRole('region', { name: TEXTS.screenLabel }).focus();

      await userEvent.keyboard('d');
      await userEvent.click(await screen.findByRole('button', { name: DOUBT_TEXTS.cancel }));

      expect(screen.getByRole('alert')).toHaveTextContent(/^Falta responder «Qué hace» y «Sexo»/u);
      expect(within(yours()).getByText('Tapir de montaña')).toBeVisible();
      expect(within(yours()).queryByText(ANSWER_TEXTS.doubt)).toBeNull();
    },
    WALK,
  );

  it(
    'takes the notice away when she changes her answer, and saves once the check passes',
    async () => {
      const core = arrange();
      core.answer(CHECK, { outcome: CallOutcome.Done, answer: MISSING_BEHAVIOUR });
      await markTheTapir();
      await userEvent.click(doneButton());
      await screen.findByRole('alert');

      core.answer(CHECK, { outcome: CallOutcome.Done, answer: [] });
      await userEvent.click(
        within(screen.getByRole('toolbar', { name: 'Qué hace' })).getByRole('button', {
          name: 'Camina',
        }),
      );

      expect(screen.queryByRole('alert')).toBeNull();
      await userEvent.click(doneButton());
      expect(await screen.findByRole('dialog', { name: 'Guardada' })).toBeVisible();
      expect(callsTo(core, CHECK)).toHaveLength(2);
      expect(callsTo(core, RECORD)).toHaveLength(1);
    },
    WALK,
  );

  it(
    'says that a rule it does not know is broken, and saves nothing',
    async () => {
      const core = arrange();
      core.answer(CHECK, {
        outcome: CallOutcome.Done,
        answer: [{ rule: 'another rule', field: null, track: null, severity: 'Error' }],
      });
      await markTheTapir();

      await userEvent.click(doneButton());

      expect(await screen.findByRole('alert')).toHaveTextContent(
        'Tu respuesta rompe una regla de PACHA: todavía no se guardó nada.',
      );
      expect(callsTo(core, RECORD)).toHaveLength(0);
    },
    WALK,
  );

  it.each([
    [{ outcome: CallOutcome.CoreUnavailable } as const, 'PACHA todavía no responde.'],
    [
      { outcome: CallOutcome.Refused, refusal: { status: 403 } } as const,
      'Tu rol no permite anotar este lote.',
    ],
    [
      { outcome: CallOutcome.Refused, refusal: { status: 500 } } as const,
      'PACHA encontró un error al guardar.',
    ],
  ])(
    'saves nothing when the check itself fails (%j)',
    async (result, cause) => {
      const core = arrange();
      core.answer(CHECK, result as never);
      await markTheTapir();

      await userEvent.click(doneButton());

      expect(await screen.findByRole('alert')).toHaveTextContent(`${CHECK_TEXTS.failed} ${cause}`);
      expect(callsTo(core, RECORD)).toHaveLength(0);
    },
    WALK,
  );

  it(
    'lets her try again after the check failed',
    async () => {
      const core = arrange();
      core.answer(CHECK, { outcome: CallOutcome.CoreUnavailable });
      await markTheTapir();
      await userEvent.click(doneButton());
      await screen.findByRole('alert');

      core.answer(CHECK, { outcome: CallOutcome.Done, answer: [] });
      await userEvent.click(doneButton());

      expect(await screen.findByRole('dialog', { name: 'Guardada' })).toBeVisible();
      expect(callsTo(core, CHECK)).toHaveLength(2);
      expect(callsTo(core, RECORD)).toHaveLength(1);
    },
    WALK,
  );

  it(
    'checks the blank answer too, before «No hay animal» saves it',
    async () => {
      const core = arrange();
      await screen.findByRole('region', { name: 'Especie' });

      await userEvent.click(blankButton());

      expect(await screen.findByRole('dialog', { name: 'Guardada' })).toBeVisible();
      expect(inputOf(core, CHECK).answer).toEqual(
        expect.objectContaining({ blank: true, track_answers: [] }),
      );
      expect(callsTo(core, RECORD)).toHaveLength(1);
    },
    WALK,
  );

  it(
    'names the missing field and asks for no second look when the core also warns of a raised count',
    async () => {
      const core = arrange();
      core.answer(CHECK, {
        outcome: CallOutcome.Done,
        answer: [countAboveTracks(FIELD_IDS.count, ANIMALS[0] ?? ''), ...MISSING_SEX],
      });
      await markTheTapir();
      await raiseTo(7);

      await userEvent.click(doneButton());

      // An error blocks the save until she fixes it, whatever warning comes with it (UC-02 E5.1).
      expect(await screen.findByRole('alert')).toHaveTextContent(
        'Falta responder «Sexo». Elige un valor, «No se ve» o marca una duda: todavía no se guardó nada.',
      );
      expect(screen.queryByRole('dialog')).toBeNull();
      expect(callsTo(core, RECORD)).toHaveLength(0);
    },
    WALK,
  );
});

describe('a count that she raises asks for a second look (UC-02 step 3, E5)', () => {
  it(
    'raises the count above the tracks, never below them, and takes the raise away',
    async () => {
      arrange();
      await markTheTapir();
      expect(within(yours()).getByText('Cuántos 3, de las pistas')).toBeVisible();

      await userEvent.click(
        within(yours()).getByRole('button', { name: ANSWER_TEXTS.biggerGroup }),
      );

      const box = within(yours()).getByRole('spinbutton', { name: 'Cuántos' });
      expect(box).toHaveValue(4);
      expect(box).toHaveFocus();
      expect(within(yours()).getByText('Cuántos 4, más que las pistas')).toBeVisible();
      const lower = within(yours()).getByRole('button', { name: ANSWER_TEXTS.lowerCount });
      expect(lower).toHaveAttribute('aria-disabled', 'true');
      await userEvent.click(lower);
      expect(box).toHaveValue(4);
      await userEvent.click(within(yours()).getByRole('button', { name: ANSWER_TEXTS.raiseCount }));
      expect(box).toHaveValue(5);
      await userEvent.click(lower);
      expect(box).toHaveValue(4);

      await userEvent.click(
        within(yours()).getByRole('button', { name: ANSWER_TEXTS.backToTracks }),
      );

      expect(within(yours()).getByText('Cuántos 3, de las pistas')).toBeVisible();
      expect(within(yours()).queryByRole('spinbutton')).toBeNull();
      expect(within(yours()).getByRole('button', { name: ANSWER_TEXTS.biggerGroup })).toHaveFocus();
    },
    WALK,
  );

  it(
    'takes a typed count that passes the tracks and drops one that does not when she leaves the box',
    async () => {
      arrange();
      await markTheTapir();
      await userEvent.click(
        within(yours()).getByRole('button', { name: ANSWER_TEXTS.biggerGroup }),
      );
      const box = within(yours()).getByRole('spinbutton', { name: 'Cuántos' });

      await userEvent.clear(box);
      await userEvent.type(box, '12');
      expect(within(yours()).getByText('Cuántos 12, más que las pistas')).toBeVisible();

      for (const typed of ['2', '3']) {
        await userEvent.clear(box);
        await userEvent.type(box, typed);
        expect(within(yours()).getByText('Cuántos 12, más que las pistas')).toBeVisible();
      }
      fireEvent.blur(box);

      expect(box).toHaveValue(12);
    },
    WALK,
  );

  it(
    'offers no raise before a species is chosen or for animals answered «No se ve»',
    async () => {
      arrange();
      await userEvent.click(await screen.findByRole('button', { name: 'Marcar todas' }));
      expect(screen.queryByRole('button', { name: ANSWER_TEXTS.biggerGroup })).toBeNull();

      const species = screen.getByRole('region', { name: 'Especie' });
      await userEvent.click(within(species).getByRole('button', { name: ANSWER_TEXTS.notVisible }));

      expect(within(yours()).getByText('Cuántos 3, de las pistas')).toBeVisible();
      expect(screen.queryByRole('button', { name: ANSWER_TEXTS.biggerGroup })).toBeNull();
    },
    WALK,
  );

  it(
    'takes the band of a failed save away when she raises the count',
    async () => {
      const core = arrange();
      core.answer(RECORD, { outcome: CallOutcome.CoreUnavailable });
      await markTheTapir();
      await userEvent.click(doneButton());
      await screen.findByRole('alert');

      await userEvent.click(
        within(yours()).getByRole('button', { name: ANSWER_TEXTS.biggerGroup }),
      );

      expect(screen.queryByRole('alert')).toBeNull();
    },
    WALK,
  );

  it(
    'shows the count that her saved answer raised, and keeps it on the next save',
    async () => {
      const given = (field: string, value: string): TrackView['field_answers'][number] => ({
        field,
        kind: 'value',
        value,
        doubt: null,
        origin: 'ChosenByAnnotator',
        model: null,
      });
      const answered = {
        ...SEQUENCE,
        tracks: TRACKS.map((track) => ({
          ...track,
          field_answers: [given(FIELD_IDS.species, TAPIR), given(FIELD_IDS.count, '7')],
        })),
      };
      const core = savingCore(CONTENTS).answer('/annotation/get_next_sequence', {
        outcome: CallOutcome.Done,
        answer: answered,
      });
      arrange(core);

      expect(await screen.findByText('Cuántos 7, más que las pistas')).toBeVisible();
      await userEvent.click(doneButton());

      await screen.findByRole('dialog', { name: 'Guardada' });
      expect(inputOf(core, RECORD).answer.raised_counts).toEqual([{ species: TAPIR, count: 7 }]);
    },
    WALK,
  );

  it(
    'leaves the raise once the tracks of its species reach the count',
    async () => {
      arrange();
      await userEvent.click(await screen.findByRole('button', { name: 'Marcar todas' }));
      await userEvent.click(screen.getByRole('checkbox', { name: /Animal 3/ }));
      const first = screen.getByRole('radiogroup', { name: ANSWER_TEXTS.firstOfList });
      await userEvent.click(within(first).getByRole('radio', { name: /Tapir de montaña/ }));
      await userEvent.click(
        within(yours()).getByRole('button', { name: ANSWER_TEXTS.biggerGroup }),
      );
      expect(within(yours()).getByText('Cuántos 3, más que las pistas')).toBeVisible();

      await userEvent.click(screen.getByRole('checkbox', { name: /Animal 3/ }));
      await userEvent.click(within(first).getByRole('radio', { name: /Tapir de montaña/ }));

      expect(within(yours()).getByText('Cuántos 3, de las pistas')).toBeVisible();
      expect(within(yours()).queryByRole('spinbutton')).toBeNull();

      // The raise does not come back when an animal leaves the species and the tracks fall below it.
      await userEvent.click(screen.getByRole('button', { name: ANSWER_TEXTS.markNone }));
      await userEvent.click(screen.getByRole('checkbox', { name: /Animal 3/ }));
      await userEvent.click(within(first).getByRole('radio', { name: /Oso andino/ }));

      expect(within(yours()).getByText('Cuántos 2, de las pistas')).toBeVisible();
      expect(within(yours()).queryByText(/más que las pistas/)).toBeNull();
    },
    WALK,
  );

  it(
    'asks for a second look, saves nothing, and keeps the answer when she reviews the count',
    async () => {
      const core = arrange();
      core.answer(CHECK, {
        outcome: CallOutcome.Done,
        answer: [countAboveTracks(FIELD_IDS.count, ANIMALS[0] ?? '')],
      });
      await markTheTapir();
      await raiseTo(7);

      await userEvent.click(doneButton());

      const dialog = await screen.findByRole('dialog', { name: 'Mira otra vez la cuenta' });
      expect(dialog).toHaveAccessibleDescription(
        'Subiste la cuenta de Tapir de montaña a 7, y hay 3 pistas. Si el grupo es más grande de lo que puedes marcar uno por uno, guarda otra vez y se queda 7. Si no, revisa la cuenta. Enter no guarda.',
      );
      const review = within(dialog).getByRole('button', { name: 'Revisar la cuenta' });
      expect(review).toHaveFocus();
      expect(callsTo(core, RECORD)).toHaveLength(0);
      expect(inputOf(core, CHECK).answer.raised_counts).toEqual([{ species: TAPIR, count: 7 }]);

      await userEvent.keyboard('{Enter}');

      await waitFor(() => {
        expect(screen.queryByRole('dialog')).toBeNull();
      });
      expect(callsTo(core, RECORD)).toHaveLength(0);
      expect(screen.getByRole('spinbutton', { name: 'Cuántos' })).toHaveFocus();
      expect(screen.getByRole('spinbutton', { name: 'Cuántos' })).toHaveValue(7);
      expect(doneButton()).not.toHaveAttribute('aria-busy');
    },
    WALK,
  );

  it(
    'names each raised count with the tracks of its own species',
    async () => {
      const core = arrange();
      core.answer(CHECK, {
        outcome: CallOutcome.Done,
        answer: [countAboveTracks(FIELD_IDS.count, ANIMALS[0] ?? '')],
      });
      // The tapir has two tracks and the bear one, and she raises each to a count of its own.
      await userEvent.click(await screen.findByRole('button', { name: 'Marcar todas' }));
      await userEvent.click(screen.getByRole('checkbox', { name: /Animal 3/ }));
      const list = (): HTMLElement =>
        screen.getByRole('radiogroup', { name: ANSWER_TEXTS.firstOfList });
      await userEvent.click(within(list()).getByRole('radio', { name: /Tapir de montaña/ }));
      for (const name of [/Animal 1/, /Animal 2/, /Animal 3/]) {
        await userEvent.click(screen.getByRole('checkbox', { name }));
      }
      await userEvent.click(within(list()).getByRole('radio', { name: /Oso andino/ }));
      const raiseSpecies = async (name: string, tracks: number, count: number): Promise<void> => {
        const box = within(
          within(yours())
            .getByText(name, { selector: 'strong' })
            .closest<HTMLElement>('.answer-group-box') ?? yours(),
        );
        await userEvent.click(box.getByRole('button', { name: ANSWER_TEXTS.biggerGroup }));
        for (let now = tracks + 1; now < count; now += 1) {
          await userEvent.click(box.getByRole('button', { name: ANSWER_TEXTS.raiseCount }));
        }
      };
      await raiseSpecies('Tapir de montaña', 2, 7);
      await raiseSpecies('Oso andino', 1, 4);

      await userEvent.click(doneButton());

      const dialog = await screen.findByRole('dialog', { name: 'Mira otra vez las cuentas' });
      expect(dialog).toHaveAccessibleDescription(
        /Subiste la cuenta de Tapir de montaña a 7, y hay 2 pistas\./u,
      );
      expect(dialog).toHaveAccessibleDescription(
        /Subiste la cuenta de Oso andino a 4, y hay 1 pista\./u,
      );
      expect(inputOf(core, CHECK).answer.raised_counts).toHaveLength(2);
    },
    WALK,
  );

  it(
    'goes back to the answer on Escape and on the cross, saving nothing',
    async () => {
      const core = arrange();
      core.answer(CHECK, {
        outcome: CallOutcome.Done,
        answer: [countAboveTracks(FIELD_IDS.count, ANIMALS[0] ?? '')],
      });
      await markTheTapir();
      await raiseTo(5);

      await userEvent.click(doneButton());
      await screen.findByRole('dialog', { name: 'Mira otra vez la cuenta' });
      await userEvent.keyboard('{Escape}');
      await waitFor(() => {
        expect(screen.queryByRole('dialog')).toBeNull();
      });
      await userEvent.click(doneButton());
      await userEvent.click(
        within(await screen.findByRole('dialog')).getByRole('button', {
          name: CHECK_TEXTS.close,
        }),
      );
      await waitFor(() => {
        expect(screen.queryByRole('dialog')).toBeNull();
      });

      expect(callsTo(core, RECORD)).toHaveLength(0);
      expect(callsTo(core, CHECK)).toHaveLength(2);
    },
    WALK,
  );

  it(
    'stays on the dialog when she clicks on the veil, since a stray click would answer the question for her',
    async () => {
      const core = arrange();
      core.answer(CHECK, {
        outcome: CallOutcome.Done,
        answer: [countAboveTracks(FIELD_IDS.count, ANIMALS[0] ?? '')],
      });
      await markTheTapir();
      await raiseTo(5);
      await userEvent.click(doneButton());
      await screen.findByRole('dialog', { name: 'Mira otra vez la cuenta' });

      await userEvent.click(document.querySelector('.dialog-veil') ?? document.body);

      expect(screen.getByRole('dialog', { name: 'Mira otra vez la cuenta' })).toBeVisible();
      expect(callsTo(core, RECORD)).toHaveLength(0);
    },
    WALK,
  );

  it(
    'saves the answer with the second look confirmed when she keeps the count',
    async () => {
      const core = arrange();
      core.answer(CHECK, {
        outcome: CallOutcome.Done,
        answer: [countAboveTracks(FIELD_IDS.count, ANIMALS[0] ?? '')],
      });
      await markTheTapir();
      await raiseTo(7);
      await userEvent.click(doneButton());
      const dialog = await screen.findByRole('dialog', { name: 'Mira otra vez la cuenta' });

      await userEvent.click(within(dialog).getByRole('button', { name: 'Guardar con 7' }));

      const saved = await screen.findByRole('dialog', { name: 'Guardada' });
      expect(callsTo(core, RECORD)).toHaveLength(1);
      expect(callsTo(core, CHECK)).toHaveLength(1);
      const answer = inputOf(core, RECORD).answer;
      expect(answer.second_look_confirmed).toBe(true);
      expect(answer.raised_counts).toEqual([{ species: TAPIR, count: 7 }]);
      expect(
        answer.track_answers.map(
          (given) => given.field_answers.find((one) => one.field === FIELD_IDS.count)?.value,
        ),
      ).toEqual(['7', '7', '7']);
      expect(within(saved).getByText('7')).toBeVisible();
      expect(within(saved).queryByText('3, de las pistas')).toBeNull();
    },
    WALK,
  );

  it(
    'asks again for a second look on the next «Listo, siguiente», since the answer is not yet saved',
    async () => {
      const core = arrange();
      core.answer(CHECK, {
        outcome: CallOutcome.Done,
        answer: [countAboveTracks(FIELD_IDS.count, ANIMALS[0] ?? '')],
      });
      await markTheTapir();
      await raiseTo(4);
      await userEvent.click(doneButton());
      await userEvent.click(
        within(await screen.findByRole('dialog')).getByRole('button', {
          name: 'Revisar la cuenta',
        }),
      );
      await waitFor(() => {
        expect(screen.queryByRole('dialog')).toBeNull();
      });

      await userEvent.click(doneButton());

      expect(await screen.findByRole('dialog', { name: 'Mira otra vez la cuenta' })).toBeVisible();
      expect(callsTo(core, RECORD)).toHaveLength(0);
      expect(callsTo(core, CHECK).map((call) => (call.input as { answer: object }).answer)).toEqual(
        [expect.anything(), expect.anything()],
      );
    },
    WALK,
  );

  it(
    'asks for a second look without a count when a warning names none',
    async () => {
      const core = arrange();
      core.answer(CHECK, {
        outcome: CallOutcome.Done,
        answer: [{ rule: 'another rule', field: null, track: null, severity: 'Warning' }],
      });
      await markTheTapir();

      await userEvent.click(doneButton());

      const dialog = await screen.findByRole('dialog', { name: 'Mira otra vez tu respuesta' });
      await userEvent.click(within(dialog).getByRole('button', { name: 'Revisar la respuesta' }));
      await waitFor(() => {
        expect(screen.queryByRole('dialog')).toBeNull();
      });
      expect(doneButton()).toHaveFocus();
      await userEvent.click(doneButton());
      await userEvent.click(
        within(await screen.findByRole('dialog')).getByRole('button', { name: 'Guardar así' }),
      );
      await screen.findByRole('dialog', { name: 'Guardada' });
      expect(inputOf(core, RECORD).answer.second_look_confirmed).toBe(true);
    },
    WALK,
  );

  it(
    'lets the keys act once while the check runs, so a held key saves one answer',
    async () => {
      const core = arrange();
      await markTheTapir();
      screen.getByRole('region', { name: TEXTS.screenLabel }).focus();

      fireEvent.keyDown(document.activeElement ?? document.body, { key: 'a' });
      fireEvent.keyDown(document.activeElement ?? document.body, { key: 'a' });

      await screen.findByRole('dialog', { name: 'Guardada' });
      expect(callsTo(core, CHECK)).toHaveLength(1);
      expect(callsTo(core, RECORD)).toHaveLength(1);
    },
    WALK,
  );
});

describe('the dialog «Atajos de teclado» lists the keys of the screen (UC-02, frame 51:2644)', () => {
  const opener = (): HTMLElement =>
    screen.getByRole('button', { name: SHORTCUT_TEXTS.buttonLabel });

  it('shows the button «Atajos» from the first paint, with the batch or without it', async () => {
    arrange();
    expect(opener()).toBeVisible();
    await screen.findByRole('region', { name: 'Especie' });
    expect(opener()).toHaveTextContent(SHORTCUT_TEXTS.button);
    cleanup();

    arrange(undefined, { batch: undefined });
    await screen.findByRole('region', { name: 'Especie' });
    expect(opener()).toBeVisible();
  });

  // Below 1440 px the word leaves the page, so the name «Atajos de teclado» shows in a tooltip
  // that must open for a person who moves with the keyboard as for one who uses the pointer.
  it.each(['focus', 'hover'] as const)('names the button in a tooltip on %s', async (how) => {
    arrange();
    await screen.findByRole('region', { name: 'Especie' });

    if (how === 'focus') {
      opener().focus();
    } else {
      await userEvent.hover(opener());
    }

    expect(await screen.findByRole('tooltip')).toHaveTextContent(SHORTCUT_TEXTS.buttonLabel);
    expect(opener()).not.toHaveAttribute('title');
  });

  it(
    'opens from the top bar, lists each key with its text and closes on «Entendido» with the focus back',
    async () => {
      arrange();
      await screen.findByRole('region', { name: 'Especie' });

      await userEvent.click(opener());

      const dialog = await screen.findByRole('dialog', { name: SHORTCUT_TEXTS.title });
      const keys = [...dialog.querySelectorAll('dt')].map((one) => one.textContent);
      expect(keys).toEqual([
        '+ y −',
        SHORTCUT_TEXTS.space,
        'Z',
        'C',
        'R',
        '1 … 9',
        '/',
        'D',
        'B',
        'A',
        ...BOX_KEYS,
      ]);
      expect(dialog).toHaveAccessibleDescription(SHORTCUT_TEXTS.subtitle);
      expect(within(dialog).getByText(SHORTCUT_TEXTS.keys.done)).toBeVisible();
      await userEvent.click(
        within(dialog).getByRole('button', { name: SHORTCUT_TEXTS.understood }),
      );
      await waitFor(() => {
        expect(screen.queryByRole('dialog')).toBeNull();
      });
      expect(opener()).toHaveFocus();
    },
    WALK,
  );

  it(
    'lists the keys of the screen, «D» for «Duda» among them, and closes on Escape',
    async () => {
      arrange();
      await screen.findByRole('region', { name: 'Especie' });

      await userEvent.click(opener());

      const dialog = await screen.findByRole('dialog', { name: SHORTCUT_TEXTS.title });
      expect([...dialog.querySelectorAll('dt')].map((one) => one.textContent)).toEqual([
        '+ y −',
        SHORTCUT_TEXTS.space,
        'Z',
        'C',
        'R',
        '1 … 9',
        '/',
        'D',
        'B',
        'A',
        ...BOX_KEYS,
      ]);
      await userEvent.keyboard('{Escape}');
      await waitFor(() => {
        expect(screen.queryByRole('dialog')).toBeNull();
      });
      expect(opener()).toHaveFocus();
    },
    WALK,
  );

  it(
    'gives every listed key a control that the pointer reaches',
    async () => {
      arrange();
      await screen.findByRole('region', { name: 'Especie' });

      for (const row of SHORTCUT_ROWS) {
        for (const key of row.controls) {
          const control = document.querySelector<HTMLElement>(`[aria-keyshortcuts~="${key}"]`);
          expect(control, `the control of the key ${key}`).not.toBeNull();
          expect(control?.closest('[aria-hidden="true"]')).toBeNull();
        }
      }
    },
    WALK,
  );
});
