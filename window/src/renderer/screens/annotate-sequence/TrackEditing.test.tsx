/**
 * The boxes and tracks of the annotation screen against the fake core that keeps them (UC-02 V1,
 * V7, V9, V13, V14 and V17): each act, its call, its undo and the keys that work it.
 */

import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { CallOutcome, type OperationPath } from '../../api/local-api.ts';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable, ScreenGroup } from '../../shell/routes.tsx';
import { renderWithAnswers } from '../../testing/render-with-answers.ts';
import { AnnotateSequence } from './AnnotateSequence.tsx';
import {
  ANNOTATOR,
  ASSIGNMENT,
  BATCH,
  BEHAVIOUR_CHOICES,
  FIELD_IDS,
  SPECIES_CHOICES,
  FIELDS,
  MEDIA,
  required,
} from './fixtures.ts';
import { PROPOSED } from './proposal-fixtures.ts';
import { PROPOSAL_TEXTS } from './proposal-texts.ts';
import { EDIT_ROWS } from './shortcuts.ts';
import {
  BOXED,
  BOXED_TRACKS,
  boxCore,
  type BoxCore,
  boxView,
  HER_TRACKS,
} from './track-fixtures.ts';
import { TRACK_TEXTS } from './track-texts.ts';
import type { SequenceAnswer } from './save-answer.ts';
import { ANSWER_TEXTS } from './answer-texts.ts';
import { SHORTCUT_TEXTS, TEXTS } from './texts.ts';
import { FILL_WATCH_MS } from './track-guesses.ts';
import type { Box } from './track-shapes.ts';
import { FOLLOW_POLL_MS } from './use-track-editing.ts';

const CONTENTS = Object.fromEntries(MEDIA.map((view) => [view.medium, 'AAEC']));
const WALK = 20_000;
const KEEP = '/annotation/keep_partial_answer';
const CLIP = required(MEDIA[3]).medium;
const [FIRST, SECOND] = BOXED_TRACKS.map((track) => track.track);

// The places of the timeline: three photos, then the clip's frames a tenth of a second apart.
const PHOTO_1 = 0;
const clipFrame = (milliseconds: number): number => 3 + milliseconds / 100;

// jsdom lays nothing out, so no element ever changes size.
class StillObserver {
  observe(): void {
    // Nothing to report.
  }
  unobserve(): void {
    // Nothing to report.
  }
  disconnect(): void {
    // Nothing to report.
  }
}

const STUBS = ['hasPointerCapture', 'releasePointerCapture', 'scrollIntoView', 'setPointerCapture'];
const NATURAL = { naturalWidth: 1000, naturalHeight: 500 };

beforeEach(() => {
  for (const name of STUBS) {
    Object.defineProperty(Element.prototype, name, { value: () => false, configurable: true });
  }
  for (const [name, value] of Object.entries(NATURAL)) {
    Object.defineProperty(HTMLImageElement.prototype, name, { value, configurable: true });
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
  for (const name of STUBS) {
    Reflect.deleteProperty(Element.prototype, name);
  }
  for (const name of Object.keys(NATURAL)) {
    Reflect.deleteProperty(HTMLImageElement.prototype, name);
  }
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

// Every box is hers, so each act on boxes reaches them.
const DRAWN = { ...BOXED, tracks: [...HER_TRACKS] };

async function renderCanvas(core: BoxCore): Promise<void> {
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
  // A timed wait for the first photo ran past its 1 s on the loaded node, so act carries the fake
  // core's answers to the screen instead (rule 12 of docs/testing.md, D-1119).
  await renderWithAnswers(() => {
    render(<ApplicationFrame routes={routes} api={core} />);
  });
  fireEvent.load(screen.getByRole('img', { name: /^Foto 1 de \d/ }));
}

async function arrange(core: BoxCore = boxCore(CONTENTS, DRAWN)): Promise<BoxCore> {
  await renderCanvas(core);
  await screen.findByRole('region', { name: 'Especie' });
  return core;
}

const chooseTapir = async (): Promise<void> => {
  const species = screen.getByRole('radiogroup', { name: ANSWER_TEXTS.firstOfList });
  await userEvent.click(within(species).getByRole('radio', { name: /Tapir de montaña/u }));
};

const slider = (): HTMLElement => screen.getByRole('slider', { name: TRACK_TEXTS.position });

const goTo = (index: number): void => {
  fireEvent.change(slider(), { target: { value: String(index) } });
};

const stage = (): HTMLElement =>
  screen.getByRole('region', { name: new RegExp(`^${TEXTS.stageLabel('')}`, 'u') });

const press = (key: string, options: object = {}): void => {
  fireEvent.keyDown(stage(), { key, ...options });
};

const inputs = (core: BoxCore, path: OperationPath): readonly Record<string, unknown>[] =>
  core.calls
    .filter((call) => call.path === path)
    .map((call) => call.input as Record<string, unknown>);

const boxesOf = (core: BoxCore, track: string | undefined) =>
  core.tracks.find((one) => one.track === track)?.boxes ?? [];

// Lets a call that a key or a release started reach the core before a test counts the calls.
const settle = (): Promise<void> => act(() => Promise.resolve());

const said = async (text: string): Promise<void> => {
  await waitFor(() => {
    expect(
      screen
        .getAllByRole('status')
        .map((one) => one.textContent)
        .join(' '),
    ).toContain(text);
  });
};

const curveName = TRACK_TEXTS.suggestionLabel('Animal 1');

const drawHere = async (index: number): Promise<void> => {
  goTo(index);
  press('n');
  press('Enter');
  fireEvent.keyDown(await screen.findByRole('button', { name: TRACK_TEXTS.draftLabel }), {
    key: 'Enter',
  });
  await said('Dibujaste la caja de Animal nuevo');
};

// One animal whose frames between her boxes at 0,0 s and 0,6 s PACHA filled.
const filledClip = () => ({
  ...BOXED,
  tracks: [
    {
      ...required(BOXED_TRACKS[0]),
      boxes: [
        boxView(CLIP, 0, 'PlacedByPerson'),
        ...[100, 200, 300, 400, 500].map((at) => boxView(CLIP, at, 'FilledByPacha')),
        boxView(CLIP, 600, 'PlacedByPerson'),
      ],
    },
  ],
});

// Two animals with one box each, neither on the frame at 0,4 s.
const apart = () => ({
  ...BOXED,
  tracks: [
    { ...required(BOXED_TRACKS[0]), boxes: [boxView(CLIP, 0)] },
    { ...required(BOXED_TRACKS[1]), boxes: [boxView(CLIP, 800)] },
  ],
});

const undo = async (): Promise<void> => {
  press('z', { ctrlKey: true });
  await said(TRACK_TEXTS.did.undone);
};

describe('she draws a box (UC-02 V1, V17)', () => {
  const blindClip = () => boxCore(CONTENTS, { ...BOXED, blind: true, tracks: [] });
  const drawFirst = async (): Promise<void> => {
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /^No hay animal/u })).toBeEnabled();
    });
    press('Enter');
    fireEvent.keyDown(screen.getByRole('button', { name: TRACK_TEXTS.draftLabel }), {
      key: 'Enter',
    });
  };

  it(
    'keeps her work after a box alone, which leaves the answer as it was (UC-02 E2.1)',
    async () => {
      const core = await arrange(blindClip());

      await drawFirst();

      await said('Dibujaste la caja de Animal nuevo en foto 1.');
      await waitFor(() => {
        expect(inputs(core, KEEP)).toMatchObject([
          { partial_answer: { track_answers: [{ track: core.tracks[0]?.track }] } },
        ]);
      });
      // A box that she moves changes nothing of her answer, and is work of hers.
      const drawn = required(document.querySelector('.annotate-box') ?? undefined);
      fireEvent.keyDown(drawn, { key: 'ArrowRight' });
      fireEvent.keyDown(drawn, { key: 'Enter' });
      await waitFor(() => {
        expect(inputs(core, '/annotation/place_box')).toHaveLength(2);
      });
      await waitFor(() => {
        expect(inputs(core, KEEP)).toHaveLength(2);
      });
    },
    WALK,
  );

  it(
    'keeps no work after a box that the core refused',
    async () => {
      const core = blindClip().answer('/annotation/place_box', {
        outcome: CallOutcome.Refused,
        refusal: { status: 500, body: { exception: 'CoreFault' } },
      });
      await arrange(core);

      await drawFirst();

      await waitFor(() => {
        expect(inputs(core, '/annotation/place_box')).toHaveLength(1);
      });
      await settle();
      expect(inputs(core, KEEP)).toHaveLength(0);
    },
    WALK,
  );

  it(
    'keeps her work after she removes an animal and marks nothing (UC-02 E2.1, V5)',
    async () => {
      const core = await arrange(boxCore(CONTENTS, BOXED));

      await userEvent.click(screen.getByRole('tab', { name: TRACK_TEXTS.tracksTab }));
      await userEvent.click(screen.getByRole('button', { name: TRACK_TEXTS.removeAnimal }));

      await waitFor(() => {
        expect(inputs(core, KEEP).at(-1)).toMatchObject({
          partial_answer: { track_answers: [{ track: SECOND }] },
        });
      });
    },
    WALK,
  );

  it(
    'keeps her work again when she removes an animal that she labelled (UC-02 E2.1)',
    async () => {
      const core = await arrange(boxCore(CONTENTS, BOXED));
      await chooseTapir();
      await waitFor(() => {
        expect(inputs(core, KEEP)).toHaveLength(1);
      });

      await userEvent.click(screen.getByRole('tab', { name: TRACK_TEXTS.tracksTab }));
      await userEvent.click(screen.getByRole('button', { name: TRACK_TEXTS.removeAnimal }));

      await waitFor(() => {
        expect(inputs(core, KEEP)).toHaveLength(2);
      });
      expect(inputs(core, KEEP)[1]).toMatchObject({
        partial_answer: { track_answers: [{ track: SECOND }] },
      });
    },
    WALK,
  );

  it(
    'keeps nothing when a sequence set aside after a box act returns (UC-02 V11.2)',
    async () => {
      // The one sequence left comes back at once.
      const core = await arrange(
        boxCore(CONTENTS, BOXED).answer('/annotation/set_aside_sequence', {
          outcome: CallOutcome.Done,
          answer: undefined,
        }),
      );
      await userEvent.click(screen.getByRole('tab', { name: TRACK_TEXTS.tracksTab }));
      await userEvent.click(screen.getByRole('button', { name: TRACK_TEXTS.removeAnimal }));
      await waitFor(() => {
        expect(inputs(core, KEEP)).toHaveLength(1);
      });

      await userEvent.click(screen.getByRole('button', { name: TEXTS.later }));

      await waitFor(() => {
        expect(inputs(core, '/annotation/get_next_sequence')).toHaveLength(2);
      });
      await screen.findByRole('region', { name: 'Especie' });
      await settle();
      expect(inputs(core, KEEP)).toHaveLength(1);
    },
    WALK,
  );

  it(
    'keeps a box that she drew before the fields were read, once they are (UC-02 E2.1)',
    async () => {
      const core = blindClip();
      let release: () => void = () => undefined;
      const read = new Promise<void>((resolve) => {
        release = resolve;
      });
      const call = core.call.bind(core);
      vi.spyOn(core, 'call').mockImplementation(async (path, input) => {
        if (path === '/annotation/list_fields_to_answer') {
          await read;
        }
        return call(path, input);
      });
      await renderCanvas(core);
      press('Enter');
      fireEvent.keyDown(await screen.findByRole('button', { name: TRACK_TEXTS.draftLabel }), {
        key: 'Enter',
      });
      await said('Dibujaste la caja de Animal nuevo en foto 1.');
      expect(inputs(core, KEEP)).toHaveLength(0);

      release();

      await waitFor(() => {
        expect(inputs(core, KEEP)).toMatchObject([
          { partial_answer: { track_answers: [{ track: core.tracks[0]?.track }] } },
        ]);
      });
    },
    WALK,
  );

  it(
    'keeps her work after a box that the core took and then gave no tracks for (UC-02 E2.1)',
    async () => {
      // A moved box marks nothing of her answer, so only the act itself can start the keep.
      const core = boxCore(CONTENTS, DRAWN);
      // The fake's own answer to the read ignores a set result, so the call itself fails here.
      const call = core.call.bind(core);
      vi.spyOn(core, 'call').mockImplementation(async (path, input) => {
        const result = await call(path, input);
        return path === '/annotation/list_tracks'
          ? { outcome: CallOutcome.CoreUnavailable }
          : result;
      });
      await arrange(core);

      const box = required(document.querySelector('.annotate-box') ?? undefined);
      fireEvent.keyDown(box, { key: 'ArrowRight' });
      fireEvent.keyDown(box, { key: 'Enter' });

      await waitFor(() => {
        expect(inputs(core, KEEP)).toHaveLength(1);
      });
    },
    WALK,
  );

  it(
    'keeps no work after a removal that the core refused',
    async () => {
      const core = boxCore(CONTENTS, BOXED).answer('/annotation/delete_boxes', {
        outcome: CallOutcome.Refused,
        refusal: { status: 500, body: { exception: 'CoreFault' } },
      });
      await arrange(core);

      await userEvent.click(screen.getByRole('tab', { name: TRACK_TEXTS.tracksTab }));
      await userEvent.click(screen.getByRole('button', { name: TRACK_TEXTS.removeAnimal }));

      await waitFor(() => {
        expect(inputs(core, '/annotation/delete_boxes')).toHaveLength(1);
      });
      await settle();
      expect(inputs(core, KEEP)).toHaveLength(0);
    },
    WALK,
  );

  it(
    'holds the answer that PACHA kept when a box act reads the tracks again (UC-02 V11.2)',
    async () => {
      // A value that she accepted keeps its model, and a behaviour keeps its stretch.
      const tapir = {
        field: FIELD_IDS.species,
        kind: 'value',
        value: required(SPECIES_CHOICES[0]).value,
        doubt: null,
        origin: 'AcceptedProposal',
        model: 'modelo-inventado',
      } as const;
      const eats = {
        field: FIELD_IDS.behaviour,
        kind: 'value',
        value: required(BEHAVIOUR_CHOICES[2]).value,
        doubt: null,
        origin: 'ChosenByAnnotator',
        model: null,
      } as const;
      const stretch = { behaviour: eats.value, start: 'PT0.1S', end: 'PT0.3S' };
      const kept = {
        comment: null,
        marked_camera_setup: false,
        raised_counts: [],
        time_on_screen: 'PT1M',
      };
      const tracks = BOXED_TRACKS.map((track) =>
        track.track === FIRST
          ? { ...track, field_answers: [tapir, eats], behaviour_spans: [stretch] }
          : track,
      );
      const core = boxCore(CONTENTS, { ...BOXED, tracks, kept });
      // As the core's `list_tracks`, which gives her saved answers and none of the kept ones.
      core.replace(BOXED_TRACKS);
      await arrange(core);

      await drawHere(1);

      expect(screen.getByRole('region', { name: ANSWER_TEXTS.tracksTitle })).toHaveTextContent(
        /Animal 1\s*Tapir de montaña/u,
      );
      await waitFor(() => {
        expect(inputs(core, KEEP).at(-1)).toMatchObject({
          partial_answer: {
            track_answers: [
              {
                track: FIRST,
                field_answers: [tapir, {}, eats],
                behaviour_spans: [stretch],
              },
              {},
              {},
            ],
          },
        });
      });
    },
    WALK,
  );

  it(
    'places a centred box with Enter, moves it with the arrows and starts a new animal',
    async () => {
      const core = await arrange(boxCore(CONTENTS, { ...BOXED, blind: true, tracks: [] }));
      expect(screen.getByText(TRACK_TEXTS.blindNotice)).toBeVisible();
      expect(screen.getByRole('button', { name: TRACK_TEXTS.draw })).toHaveAttribute(
        'aria-pressed',
        'true',
      );
      expect(screen.queryByRole('button', { name: /Recalcular/ })).not.toBeInTheDocument();

      press('Enter');
      const draft = screen.getByRole('button', { name: TRACK_TEXTS.draftLabel });
      expect(draft).toHaveFocus();
      fireEvent.keyDown(draft, { key: 'ArrowRight' });
      fireEvent.keyDown(draft, { key: 'ArrowDown', shiftKey: true });
      fireEvent.keyDown(draft, { key: 'Enter' });

      await said('Dibujaste la caja de Animal nuevo en foto 1.');
      const [placed] = inputs(core, '/annotation/place_box');
      expect(placed).toMatchObject({ placement: { track: null, frame: { instant: null } } });
      const box = boxesOf(core, core.tracks[0]?.track)[0]?.box;
      expect(box?.bbox_x).toBeCloseTo(0.401);
      expect(box?.bbox_y).toBeCloseTo(0.42);
      expect(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(1) })).toBeChecked();
    },
    WALK,
  );

  it(
    'draws with the pointer, and Escape drops a box that she had not placed',
    async () => {
      const core = await arrange();
      press('n');
      press('Enter');
      fireEvent.keyDown(screen.getByRole('button', { name: TRACK_TEXTS.draftLabel }), {
        key: 'Escape',
      });
      expect(inputs(core, '/annotation/place_box')).toHaveLength(0);

      const layer = required(document.querySelector<HTMLElement>('.annotate-layer') ?? undefined);
      layer.getBoundingClientRect = () => new DOMRect(0, 0, 100, 100);
      fireEvent.pointerDown(layer, { clientX: 60, clientY: 70 });
      fireEvent.pointerMove(layer, { clientX: 10, clientY: 20 });
      fireEvent.pointerUp(layer);

      await waitFor(() => {
        expect(inputs(core, '/annotation/place_box')).toHaveLength(1);
      });
      // Animal 1 already holds a box on this photo, so the drawn box is a new animal.
      const [drawn] = inputs(core, '/annotation/place_box');
      expect(drawn).toMatchObject({ placement: { track: null } });
      const { box } = (drawn as { placement: { box: Record<string, number> } }).placement;
      expect(box['bbox_x']).toBeCloseTo(0.1);
      expect(box['bbox_y']).toBeCloseTo(0.2);
      expect(box['bbox_width']).toBeCloseTo(0.5);
      expect(box['bbox_height']).toBeCloseTo(0.5);
    },
    WALK,
  );

  it(
    'moves a box by dragging it and resizes it by a handle',
    async () => {
      const core = await arrange();
      const layer = required(document.querySelector<HTMLElement>('.annotate-layer') ?? undefined);
      layer.getBoundingClientRect = () => new DOMRect(0, 0, 100, 100);
      const box = screen.getByRole('button', { name: /^Caja de Animal 1/ });

      fireEvent.pointerDown(box, { clientX: 40, clientY: 40 });
      fireEvent.pointerMove(layer, { clientX: 50, clientY: 40 });
      fireEvent.pointerUp(layer);
      await said('Moviste la caja de Animal 1 en foto 1');
      expect(boxesOf(core, FIRST).at(-1)?.box.bbox_x).toBeCloseTo(0.4);

      fireEvent.pointerDown(
        required(document.querySelector<HTMLElement>('[data-handle="se"]') ?? undefined),
        { clientX: 80, clientY: 70 },
      );
      fireEvent.pointerMove(layer, { clientX: 90, clientY: 80 });
      fireEvent.pointerUp(layer);
      await waitFor(() => {
        expect(boxesOf(core, FIRST).at(-1)?.box.bbox_width).toBeCloseTo(0.5);
      });
    },
    WALK,
  );
});

const bar = (): HTMLElement | null =>
  screen.queryByRole('group', { name: TRACK_TEXTS.boxBar('Animal 1') });

const chooseBox = (): void => {
  fireEvent.focus(screen.getByRole('button', { name: /^Caja de Animal 1/ }));
};

describe('the bar of the box that she chose (UC-02 V7 and V14, frame 47:696)', () => {
  it(
    'shows for the one box that she chose, and hides while she draws',
    async () => {
      await arrange();
      // The first animal is marked from the start, which is no choice of hers.
      expect(bar()).toBeNull();

      chooseBox();
      expect(bar()).toBeVisible();

      const second = screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(2) });
      await userEvent.click(second);
      chooseBox();
      // Two marked animals stay marked for «Unir», and neither box takes the bar.
      expect(second).toBeChecked();
      expect(bar()).toBeNull();

      await userEvent.click(second);
      expect(bar()).toBeVisible();
      press('n');
      expect(bar()).toBeNull();
    },
    WALK,
  );

  it(
    'removes the box of the frame from the bar, not the marked stretch',
    async () => {
      const core = await arrange();
      goTo(clipFrame(400));
      press('i');
      goTo(clipFrame(500));
      press('f');
      goTo(clipFrame(100));
      // The clip's bytes arrive later, and its boxes with them.
      await screen.findByRole('button', { name: /^Caja de Animal 1/ });
      chooseBox();
      const before = boxesOf(core, FIRST).length;

      await userEvent.click(
        within(required(bar() ?? undefined)).getByRole('button', { name: TRACK_TEXTS.remove }),
      );

      await waitFor(() => {
        expect(boxesOf(core, FIRST)).toHaveLength(before - 1);
      });
    },
    WALK,
  );

  it(
    'gives the box of this frame alone to another animal',
    async () => {
      const core = await arrange();
      chooseBox();
      const before = boxesOf(core, FIRST).length;

      await userEvent.click(
        within(required(bar() ?? undefined)).getByRole('button', {
          name: TRACK_TEXTS.boxAnimal('Animal 1'),
        }),
      );
      await userEvent.click(screen.getByRole('menuitem', { name: 'Animal 2' }));

      await said(TRACK_TEXTS.did.gaveBox('Animal 2'));
      expect(boxesOf(core, FIRST)).toHaveLength(before - 1);
    },
    WALK,
  );
});

describe('what an act leaves behind (UC-02 V7 and V14)', () => {
  it(
    'shows no curve where she removes a box while a fill runs',
    async () => {
      const core = boxCore(CONTENTS, {
        ...BOXED,
        tracks: [
          {
            ...required(BOXED_TRACKS[0]),
            boxes: [
              boxView(CLIP, 0, 'PlacedByPerson'),
              boxView(CLIP, 200, 'PlacedByPerson'),
              boxView(CLIP, 600, 'ProposedByDetector', 0.2),
            ],
          },
        ],
      });
      await arrange(core);
      goTo(clipFrame(200));
      await screen.findByRole('button', { name: /^Caja de Animal 1/ });
      press('i');
      goTo(clipFrame(600));
      press('f');
      press('l');
      await said(TRACK_TEXTS.did.filling);

      goTo(clipFrame(200));
      press('Delete');
      await said(TRACK_TEXTS.did.removedFrame('Animal 1', '0:00,2'));

      // The frame suggests the last box, at 30 %, where the curve would have moved toward 50 %.
      const left = (): number =>
        Number.parseFloat(screen.getByRole('button', { name: curveName }).style.left);
      expect(left()).toBeCloseTo(30);
      // The fill still runs on the other frames, so their curve stays.
      goTo(clipFrame(400));
      expect(left()).toBeGreaterThan(35);
    },
    WALK,
  );

  it(
    'drops the marked stretch when she chooses another animal',
    async () => {
      await arrange();
      goTo(clipFrame(400));
      press('i');
      goTo(clipFrame(500));
      press('f');
      expect(screen.getByRole('group', { name: TRACK_TEXTS.marked })).toBeVisible();

      await userEvent.click(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(2) }));
      // Both animals are marked, the stretch's one among them.
      expect(screen.getByRole('group', { name: TRACK_TEXTS.marked })).toBeVisible();
      await userEvent.click(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(1) }));

      expect(screen.queryByRole('group', { name: TRACK_TEXTS.marked })).toBeNull();
    },
    WALK,
  );
});

describe('she repairs the boxes of a track (UC-02 V14)', () => {
  it(
    'leaves the fill to the core, and draws a curve over the old boxes until the new ones come',
    async () => {
      const core = boxCore(CONTENTS, filledClip());
      await arrange(core);
      vi.useFakeTimers({ shouldAdvanceTime: true });
      goTo(clipFrame(400));
      const box = await screen.findByRole('button', { name: /^Caja de Animal 1/ });
      fireEvent.keyDown(box, { key: 'ArrowLeft', shiftKey: true });
      fireEvent.keyDown(box, { key: 'Enter' });

      await said('Moviste la caja de Animal 1 en 0:00,4');
      // The position stays on the frame, since the box took the arrow.
      expect(slider()).toHaveAttribute('aria-valuetext', '0:00,4');
      // The curve covers the old boxes on both sides of hers.
      for (const instant of [200, 500]) {
        goTo(clipFrame(instant));
        expect(screen.getByRole('button', { name: curveName })).toBeVisible();
      }
      expect(inputs(core, '/annotation/fill_stretch')).toHaveLength(0);

      core.finishFilling();
      await vi.advanceTimersByTimeAsync(FOLLOW_POLL_MS);
      // «Alt» skips the boxes that PACHA filled.
      goTo(clipFrame(0));
      press('ArrowRight', { altKey: true });
      expect(slider()).toHaveAttribute('aria-valuetext', '0:00,4');
      press('ArrowRight', { altKey: true });
      expect(slider()).toHaveAttribute('aria-valuetext', '0:00,6');
      goTo(clipFrame(200));
      const filled = await screen.findByRole('button', { name: /^Caja de Animal 1/ });
      expect(Number.parseFloat(filled.style.left)).toBeCloseTo(35);
    },
    WALK,
  );

  it(
    'drops a read of the tracks that began before her last act',
    async () => {
      const core = boxCore(CONTENTS, filledClip());
      await arrange(core);
      vi.useFakeTimers({ shouldAdvanceTime: true });
      goTo(clipFrame(400));
      press('k');
      await said('Confirmaste la caja de Animal 1');
      const call = core.call.bind(core);
      const late: (() => void)[] = [];
      // The next read answers with the tracks as they stand now, but only when let go.
      vi.spyOn(core, 'call').mockImplementationOnce(async (path, input) => {
        const answer = await call(path, input);
        await new Promise<void>((release) => late.push(release));
        return answer;
      });
      await vi.advanceTimersByTimeAsync(FOLLOW_POLL_MS);
      press('Delete');
      await said('Borraste la caja de Animal 1 en 0:00,4');

      await act(async () => {
        late.forEach((release) => {
          release();
        });
        await Promise.resolve();
      });

      expect(screen.getByText(TRACK_TEXTS.boxCount(6, 2))).toBeVisible();
    },
    WALK,
  );

  it(
    'shows the saved boxes again after five minutes without new ones, and reads no more',
    async () => {
      const core = boxCore(CONTENTS, filledClip());
      await arrange(core);
      vi.useFakeTimers({ shouldAdvanceTime: true });
      goTo(clipFrame(400));
      press('k');
      await said('Confirmaste la caja de Animal 1 en 0:00,4');
      goTo(clipFrame(200));
      expect(screen.getByRole('button', { name: curveName })).toBeVisible();

      await vi.advanceTimersByTimeAsync(FILL_WATCH_MS - 2 * FOLLOW_POLL_MS);
      expect(screen.getByRole('button', { name: curveName })).toBeVisible();
      await vi.advanceTimersByTimeAsync(3 * FOLLOW_POLL_MS);

      expect(screen.getByRole('button', { name: /^Caja de Animal 1/ })).toBeVisible();
      const reads = inputs(core, '/annotation/list_tracks').length;
      await vi.advanceTimersByTimeAsync(FOLLOW_POLL_MS * 3);
      expect(inputs(core, '/annotation/list_tracks')).toHaveLength(reads);
    },
    WALK,
  );

  it(
    'reminds her of the stretch after she corrects a box of the detector',
    async () => {
      await arrange(boxCore(CONTENTS));
      // Confirming the detector's box changes none of it, so it brings no reminder.
      goTo(clipFrame(200));
      await screen.findByRole('button', { name: /^Caja de Animal 1/ });
      press('k');
      await said('Confirmaste la caja de Animal 1 en 0:00,2');
      expect(screen.queryByText(new RegExp(TRACK_TEXTS.stretchReminder, 'u'))).toBeNull();
      goTo(clipFrame(100));
      const box = await screen.findByRole('button', { name: /^Caja de Animal 1/ });
      fireEvent.keyDown(box, { key: 'ArrowUp' });
      fireEvent.keyDown(box, { key: 'Enter' });
      await said(TRACK_TEXTS.stretchReminder);

      // Moving the box that is now hers is no correction of the detector.
      fireEvent.keyDown(box, { key: 'ArrowUp' });
      fireEvent.keyDown(box, { key: 'Enter' });
      await waitFor(() => {
        expect(screen.queryByText(new RegExp(TRACK_TEXTS.stretchReminder, 'u'))).toBeNull();
      });
    },
    WALK,
  );

  it(
    'writes the box in pixels and moves it from the number typed in the tab',
    async () => {
      const core = await arrange();
      await userEvent.click(screen.getByRole('tab', { name: TRACK_TEXTS.tracksTab }));
      const x = screen.getByRole('spinbutton', { name: TRACK_TEXTS.x });
      expect(x).toHaveValue(300);
      expect(screen.getByRole('spinbutton', { name: TRACK_TEXTS.height })).toHaveValue(250);

      await userEvent.clear(x);
      await userEvent.type(x, '900{Enter}');

      await said('Moviste la caja de Animal 1');
      // The box stays inside the photo: 900 + its 400 pixels would pass the right edge.
      expect(boxesOf(core, FIRST).at(-1)?.box.bbox_x).toBeCloseTo(0.6);
      // Her next box is on the next photo, so no frame between them needs filling.
      expect(inputs(core, '/annotation/fill_stretch')).toHaveLength(0);
      expect(screen.getByRole('button', { name: /Animal 2.*3 cajas · 3 tuyas/ })).toBeVisible();
    },
    WALK,
  );

  it(
    'ends the track from the frame where the animal is gone, and undo brings the boxes back',
    async () => {
      const core = await arrange();
      goTo(clipFrame(300));
      press('o');

      await said('Animal 1 ya no se ve desde 0:00,3. PACHA no sugiere cajas en ese hueco.');
      expect(inputs(core, '/annotation/delete_boxes')[0]).toMatchObject({
        deletion: { reach: 'FromFrameOn', from_frame: { instant: 'PT0.3S' }, stretch: null },
      });
      expect(boxesOf(core, FIRST)).toHaveLength(6);
      // Only the legend says it: a track that ends there shows no mark (D-438).
      expect(screen.getAllByText(TRACK_TEXTS.legend.gone)).toHaveLength(1);

      await undo();
      expect(boxesOf(core, FIRST)).toHaveLength(9);
    },
    WALK,
  );

  it(
    'deletes the box of one frame with Delete, and redo deletes it again',
    async () => {
      const core = await arrange();
      // A second press while the first act runs is left out.
      press('Delete');
      press('Delete');
      await said('Borraste la caja de Animal 1 en foto 1');
      expect(boxesOf(core, FIRST)).toHaveLength(8);
      expect(inputs(core, '/annotation/delete_boxes')).toHaveLength(1);

      const band = required(screen.getByText(/Borraste la caja/).closest('div') ?? undefined);
      await userEvent.click(within(band).getByRole('button', { name: TRACK_TEXTS.undo }));
      await said(TRACK_TEXTS.did.undone);
      expect(boxesOf(core, FIRST)).toHaveLength(9);

      press('y', { ctrlKey: true });
      await said(TRACK_TEXTS.did.redone);
      expect(boxesOf(core, FIRST)).toHaveLength(8);
    },
    WALK,
  );

  it(
    'removes the whole animal with Shift and Delete, and undo draws it again',
    async () => {
      const core = await arrange();
      press('Delete', { shiftKey: true });
      await said('Quitaste Animal 1 con sus cajas.');
      // The core keeps the animal listed, and the screen leaves it out.
      expect(boxesOf(core, FIRST)).toEqual([]);
      expect(rows()).toBe(1);

      await undo();
      expect(rows()).toBe(2);
      expect(boxesOf(core, FIRST)).toHaveLength(9);
    },
    WALK,
  );

  it(
    'removes the whole animal from the button of the tab, for the pointer',
    async () => {
      const core = await arrange();

      await userEvent.click(screen.getByRole('tab', { name: TRACK_TEXTS.tracksTab }));
      await userEvent.click(screen.getByRole('button', { name: TRACK_TEXTS.removeAnimal }));

      await said('Quitaste Animal 1 con sus cajas.');
      expect(boxesOf(core, FIRST)).toEqual([]);
    },
    WALK,
  );

  it(
    'fills a marked stretch whose ends hold a box, and shows a curve until the boxes arrive',
    async () => {
      const core = boxCore(CONTENTS, {
        ...BOXED,
        tracks: [
          {
            ...required(BOXED_TRACKS[0]),
            boxes: [
              boxView(CLIP, 0),
              boxView(CLIP, 200),
              boxView(CLIP, 600, 'PlacedByPerson', 0.2),
            ],
          },
        ],
      });
      await arrange(core);
      vi.useFakeTimers({ shouldAdvanceTime: true });
      goTo(clipFrame(100));
      press('i');
      goTo(clipFrame(600));
      press('f');
      // The stretch needs a box at each end, and 0,1 s holds none.
      press('l');
      await said(TRACK_TEXTS.needsEnds);
      goTo(clipFrame(200));
      press('i');
      await said('Tramo marcado: de 0:00,2 a 0:00,6');
      press('l');
      await said(TRACK_TEXTS.did.filling);

      goTo(clipFrame(400));
      const curve = screen.getByRole('button', { name: curveName });
      expect(Number.parseFloat(curve.style.left)).toBeGreaterThan(30);
      expect(Number.parseFloat(curve.style.left)).toBeLessThan(50);
      // Choosing the curve shows no bar, since no record holds that box.
      fireEvent.focus(curve);
      expect(bar()).toBeNull();

      core.finishFilling();
      await vi.advanceTimersByTimeAsync(FOLLOW_POLL_MS);
      await screen.findByRole('button', { name: /^Caja de Animal 1/ });
    },
    WALK,
  );

  it(
    'shows how far EdgeTAM follows an animal and reads its boxes until it ends',
    async () => {
      const followed = { ...required(BOXED_TRACKS[1]), following_progress: 0.4 };
      const core = boxCore(CONTENTS, {
        ...BOXED,
        tracks: [required(BOXED_TRACKS[0]), followed],
      });
      vi.useFakeTimers({ shouldAdvanceTime: true });
      await arrange(core);
      expect(screen.getByText('EdgeTAM sigue a Animal 2 · 40 %')).toBeVisible();

      core.replace(BOXED_TRACKS);
      await vi.advanceTimersByTimeAsync(FOLLOW_POLL_MS);

      await waitFor(() => {
        expect(screen.queryByText(/EdgeTAM sigue/)).not.toBeInTheDocument();
      });
      const reads = inputs(core, '/annotation/list_tracks').length;
      await vi.advanceTimersByTimeAsync(FOLLOW_POLL_MS * 3);
      expect(inputs(core, '/annotation/list_tracks')).toHaveLength(reads);
    },
    WALK,
  );
});

describe('she draws again where an animal has no box (UC-02 V1, V14)', () => {
  const drawHere = async (index: number, spoken: string): Promise<void> => {
    goTo(index);
    press('n');
    press('Enter');
    fireEvent.keyDown(screen.getByRole('button', { name: TRACK_TEXTS.draftLabel }), {
      key: 'Enter',
    });
    await said(spoken);
  };

  it(
    'gives the box to the marked animal, and marks the hole only between two parts of the track',
    async () => {
      const core = await arrange();
      goTo(clipFrame(100));
      press('o');
      await said('PACHA no sugiere cajas en ese hueco');
      // The track only ends there, so it shows no mark, and nothing suggests its box.
      expect(screen.queryByText(/^ya no se ve 0/)).toBeNull();
      expect(screen.queryByRole('button', { name: curveName })).toBeNull();

      await drawHere(clipFrame(500), 'Dibujaste la caja de Animal 1 en 0:00,5');
      expect(inputs(core, '/annotation/place_box')[0]).toMatchObject({
        placement: { track: FIRST },
      });
      expect(screen.getByText('ya no se ve 0:00,1–0:00,4')).toBeInTheDocument();
      goTo(clipFrame(300));
      expect(screen.queryByRole('button', { name: curveName })).toBeNull();

      // Undoing the box keeps «Ya no se ve», which only its own undo takes back.
      await undo();
      expect(screen.queryByText(/^ya no se ve 0/)).toBeNull();
      expect(screen.queryByRole('button', { name: curveName })).toBeNull();
      await undo();
      goTo(clipFrame(300));
      expect(screen.getByRole('button', { name: /^Caja de Animal 1/ })).toBeVisible();
    },
    WALK,
  );
});

describe('she checks the suggestion of an animal where it has no box (UC-02 V1, D-432)', () => {
  it(
    'shows the last box of each marked animal without counting it, and «K» confirms them all',
    async () => {
      const core = await arrange(boxCore(CONTENTS, apart()));
      goTo(clipFrame(400));
      expect(await screen.findByRole('button', { name: curveName })).toBeVisible();
      // Each animal counts its one saved box, and no suggestion.
      expect(screen.getAllByText(TRACK_TEXTS.boxCount(1, 0))).toHaveLength(2);
      // An animal that she did not mark suggests nothing.
      const second = { name: TRACK_TEXTS.suggestionLabel('Animal 2') };
      expect(screen.queryByRole('button', second)).toBeNull();
      await userEvent.click(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(2) }));
      expect(screen.getByRole('button', second)).toBeVisible();
      // The tab of the tracks counts no suggestion either, and gives it no numbers to type over.
      await userEvent.click(screen.getByRole('tab', { name: TRACK_TEXTS.tracksTab }));
      expect(screen.getAllByText(TRACK_TEXTS.boxCount(1, 0))).toHaveLength(4);
      expect(screen.getByText(TRACK_TEXTS.noBox)).toBeVisible();

      press('k');

      await said('Confirmaste 2 cajas en 0:00,4');
      expect(inputs(core, '/annotation/place_box')).toMatchObject([
        { placement: { track: FIRST, frame: { instant: 'PT0.4S' } } },
        { placement: { track: SECOND, frame: { instant: 'PT0.4S' } } },
      ]);
    },
    WALK,
  );

  it(
    'unmarks the animals with «Escape», so her next box starts a new one',
    async () => {
      const core = await arrange();
      press('Escape');
      expect(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(1) })).not.toBeChecked();
      press('ArrowRight', { altKey: true });
      await said(TRACK_TEXTS.noneMarked);

      await drawHere(clipFrame(800));
      expect(inputs(core, '/annotation/place_box')[0]).toMatchObject({
        placement: { track: null },
      });

      // «Escape» on a box that she had not moved unmarks its animal too, a suggestion included.
      goTo(clipFrame(400));
      const box = screen.getByRole('button', {
        name: TRACK_TEXTS.suggestionLabel('Animal 3'),
      });
      box.focus();
      fireEvent.keyDown(box, { key: 'Escape' });
      expect(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(3) })).not.toBeChecked();
      expect(stage()).toHaveFocus();
    },
    WALK,
  );
});

describe('she works with two or more animals (UC-02 V7)', () => {
  it(
    'splits a track from the frame she is on, and undo joins the stretch back',
    async () => {
      const core = await arrange();
      goTo(clipFrame(300));
      press('s');

      await said('Dividiste la pista en 0:00,3');
      expect(inputs(core, '/annotation/give_stretch')[0]).toMatchObject({
        receiving_track: null,
        stretch: { track: FIRST, first: { instant: 'PT0.3S' }, last: { instant: 'PT0.5S' } },
      });
      expect(core.tracks).toHaveLength(3);
      expect(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(3) })).toBeChecked();

      await undo();
      expect(core.tracks).toHaveLength(2);
      expect(boxesOf(core, FIRST)).toHaveLength(9);

      // With a marked stretch, only the stretch leaves the animal (UC-02 V7.3).
      goTo(clipFrame(200));
      press('i');
      goTo(clipFrame(300));
      press('f');
      press('s');
      await said(TRACK_TEXTS.did.splitStretch);
      expect(inputs(core, '/annotation/give_stretch').at(-1)).toMatchObject({
        stretch: { first: { instant: 'PT0.2S' }, last: { instant: 'PT0.3S' } },
      });
    },
    WALK,
  );

  it(
    'gives a marked stretch to another animal from «Mover a…»',
    async () => {
      const core = await arrange();
      goTo(clipFrame(400));
      press('i');
      goTo(clipFrame(500));
      press('f');
      const line = screen.getByRole('group', { name: TRACK_TEXTS.marked });
      expect(line).toHaveTextContent('Tramo de Animal 1: 0:00,4 → 0:00,5 · 0,1 s');

      await userEvent.click(within(line).getByRole('button', { name: TRACK_TEXTS.move }));
      await userEvent.click(screen.getByRole('menuitem', { name: 'Animal 2' }));

      await said('El tramo es ahora de Animal 2.');
      expect(boxesOf(core, SECOND)).toHaveLength(5);
      expect(boxesOf(core, FIRST)).toHaveLength(7);
    },
    WALK,
  );

  it(
    'refuses to give or join boxes of a frame that the other animal holds, and names it',
    async () => {
      const core = boxCore(CONTENTS, {
        ...BOXED,
        tracks: [
          required(HER_TRACKS[0]),
          { ...required(HER_TRACKS[1]), boxes: [boxView(CLIP, 500, 'PlacedByPerson')] },
        ],
      });
      await arrange(core);
      await userEvent.click(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(2) }));
      press('u');
      await said('Animal 1 ya tiene una caja en 0:00,5.');
      expect(inputs(core, '/annotation/join_tracks')).toHaveLength(0);

      goTo(clipFrame(500));
      press('i');
      press('f');
      await userEvent.click(
        within(screen.getByRole('group', { name: TRACK_TEXTS.marked })).getByRole('button', {
          name: TRACK_TEXTS.move,
        }),
      );
      await userEvent.click(screen.getByRole('menuitem', { name: 'Animal 2' }));
      await said('Animal 2 ya tiene una caja en 0:00,5.');
      expect(inputs(core, '/annotation/give_stretch')).toHaveLength(0);

      // Two neighbouring frames leave none between them to fill.
      press('Escape');
      goTo(clipFrame(200));
      press('i');
      goTo(clipFrame(300));
      press('f');
      press('l');
      await said(TRACK_TEXTS.nothingBetween);
      expect(inputs(core, '/annotation/fill_stretch')).toHaveLength(0);
    },
    WALK,
  );

  it(
    'joins the two marked animals into the one listed first, and undo parts them',
    async () => {
      const core = await arrange();
      await userEvent.click(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(2) }));
      await userEvent.click(
        screen.getByRole('button', { name: new RegExp(TRACK_TEXTS.joinTwo, 'u') }),
      );

      await said('Uniste Animal 2 con Animal 1.');
      expect(core.tracks.map((one) => one.track)).toEqual([FIRST]);

      await undo();
      expect(core.tracks).toHaveLength(2);
      expect(boxesOf(core, FIRST)).toHaveLength(9);
      expect(core.tracks[1]?.boxes).toHaveLength(3);
    },
    WALK,
  );

  it(
    'says why the core refused an act',
    async () => {
      const core = boxCore(CONTENTS).answer('/annotation/delete_boxes', {
        outcome: CallOutcome.Refused,
        refusal: {
          status: 409,
          body: { exception: 'SequenceNoLongerInBatch', message: 'freed' },
        },
      } as never);
      await arrange(core);
      press('Delete');
      await said(TRACK_TEXTS.refused.SequenceNoLongerInBatch);
      expect(screen.queryByRole('button', { name: TRACK_TEXTS.undo })).toBeDisabled();
    },
    WALK,
  );
});

describe('she marks behaviour by stretches (UC-02 V13)', () => {
  it(
    'shows walking, eating and walking along the track and saves the span of the eating',
    async () => {
      const core = await arrange();
      press('t');
      await userEvent.click(await screen.findByRole('menuitem', { name: 'Camina' }));
      goTo(clipFrame(100));
      press('i');
      goTo(clipFrame(300));
      press('f');
      press('t');
      await userEvent.click(await screen.findByRole('menuitem', { name: 'Come' }));

      const row = screen.getByRole('list', { name: 'Qué hace: Animal 1' });
      expect(
        within(row)
          .getAllByRole('listitem')
          .map((one) => one.textContent),
      ).toEqual(['Camina', 'Come', 'Camina']);
      // Choosing a value that she already holds does not unmark it.
      press('Escape');
      press('t');
      await userEvent.click(await screen.findByRole('menuitem', { name: 'Camina' }));
      expect(
        within(row)
          .getAllByRole('listitem')
          .map((one) => one.textContent),
      ).toEqual(['Camina', 'Come', 'Camina']);
      await userEvent.click(screen.getByRole('tab', { name: TRACK_TEXTS.labelTab }));
      await userEvent.click(
        screen.getByRole('button', { name: new RegExp(`^${TEXTS.done}`, 'u') }),
      );

      await waitFor(() => {
        expect(inputs(core, '/annotation/record_sequence_answers')).toHaveLength(1);
      });
      const [saved] = inputs(core, '/annotation/record_sequence_answers');
      const answers = (saved as { answer: { track_answers: unknown[] } }).answer.track_answers;
      // The span runs from 0,1 s to 0,3 s of the clip, which starts 3 s after the first photo.
      expect(answers[0]).toMatchObject({
        behaviour_spans: [
          { behaviour: required(BEHAVIOUR_CHOICES[2]).value, start: 'PT3.1S', end: 'PT3.3S' },
        ],
      });
    },
    WALK,
  );
});

describe('she moves the edges of a behaviour (UC-02 V13, D-299)', () => {
  const eatingFrom = async (first: number, last: number): Promise<BoxCore> => {
    const core = await arrange();
    goTo(clipFrame(first));
    press('i');
    goTo(clipFrame(last));
    press('f');
    press('t');
    await userEvent.click(await screen.findByRole('menuitem', { name: 'Come' }));
    return core;
  };

  const edge = (name: string): HTMLElement => screen.getByRole('slider', { name });

  const savedSpan = async (core: BoxCore): Promise<unknown> => {
    await userEvent.click(screen.getByRole('button', { name: new RegExp(`^${TEXTS.done}`, 'u') }));
    await waitFor(() => {
      expect(inputs(core, '/annotation/record_sequence_answers')).toHaveLength(1);
    });
    const [saved] = inputs(core, '/annotation/record_sequence_answers');
    interface Answer {
      answer: { track_answers: { behaviour_spans: unknown[] }[] };
    }
    return (saved as unknown as Answer).answer.track_answers[0]?.behaviour_spans[0];
  };

  const start = TRACK_TEXTS.spanStart('Come', 'Animal 1');
  const end = TRACK_TEXTS.spanEnd('Come', 'Animal 1');

  it(
    'steps each edge with the arrows without moving the frame, and drags it with the pointer',
    async () => {
      const core = await eatingFrom(100, 300);
      const frame = slider().getAttribute('aria-valuetext');

      fireEvent.keyDown(edge(end), { key: 'ArrowRight' });
      fireEvent.keyDown(edge(start), { key: 'ArrowLeft' });

      expect(edge(end)).toHaveAttribute('aria-valuetext', '0:00,4');
      expect(edge(start)).toHaveAttribute('aria-valuetext', '0:00,0');
      expect(slider()).toHaveAttribute('aria-valuetext', frame);
      // The start stops at the end.
      for (let step = 0; step < 6; step += 1) {
        fireEvent.keyDown(edge(start), { key: 'ArrowRight' });
      }
      expect(edge(start)).toHaveAttribute('aria-valuetext', '0:00,4');
      // The end stops at the start.
      fireEvent.keyDown(edge(end), { key: 'ArrowLeft' });
      expect(edge(end)).toHaveAttribute('aria-valuetext', '0:00,4');
      for (let step = 0; step < 4; step += 1) {
        fireEvent.keyDown(edge(start), { key: 'ArrowLeft' });
      }

      // Twelve frames over 120 px: a pointer at 105 px stands on the clip's 0,7 s, after the
      // track's last box, where the edge stops.
      const bar = required(edge(end).parentElement ?? undefined);
      bar.getBoundingClientRect = () => new DOMRect(0, 0, 120, 20);
      fireEvent.pointerMove(edge(end), { clientX: 45 });
      expect(edge(end)).toHaveAttribute('aria-valuetext', '0:00,4');
      fireEvent.pointerDown(edge(end), { clientX: 45 });
      fireEvent.pointerMove(edge(end), { clientX: 105 });
      expect(edge(end)).toHaveAttribute('aria-valuetext', '0:00,5');
      fireEvent.pointerMove(edge(end), { clientX: 55 });
      expect(edge(end)).toHaveAttribute('aria-valuetext', '0:00,1');
      fireEvent.pointerUp(edge(end));
      fireEvent.pointerMove(edge(end), { clientX: 105 });

      expect(await savedSpan(core)).toMatchObject({ start: 'PT3S', end: 'PT3.1S' });
    },
    WALK,
  );

  it(
    'undoes a whole drag of an edge as one act',
    async () => {
      await eatingFrom(100, 300);
      const bar = required(edge(end).parentElement ?? undefined);
      bar.getBoundingClientRect = () => new DOMRect(0, 0, 120, 20);
      // A stretch marked for something else stays while she drags an edge.
      markStretch(clipFrame(600), clipFrame(800));
      fireEvent.pointerDown(edge(end), { clientX: 75 });
      fireEvent.pointerMove(edge(end), { clientX: 85 });
      fireEvent.pointerMove(edge(end), { clientX: 95 });
      fireEvent.pointerUp(edge(end));
      await said('Cambiaste el tramo de comportamiento de Animal 1.');
      expect(edge(end)).toHaveAttribute('aria-valuetext', '0:00,5');
      expect(screen.getByRole('group', { name: TRACK_TEXTS.marked })).toBeVisible();

      await undo();

      // The answer area hands the stretches back to the timeline one render later.
      const stands = (at: string): Promise<void> =>
        waitFor(() => {
          expect(edge(end)).toHaveAttribute('aria-valuetext', at);
        });
      await stands('0:00,3');
      await redo();
      await stands('0:00,5');

      // A second drag and each step with the arrows are acts of their own.
      fireEvent.pointerDown(edge(end), { clientX: 95 });
      fireEvent.pointerMove(edge(end), { clientX: 75 });
      fireEvent.pointerUp(edge(end));
      await stands('0:00,3');
      fireEvent.keyDown(edge(end), { key: 'ArrowLeft' });
      fireEvent.keyDown(edge(end), { key: 'ArrowLeft' });
      await stands('0:00,1');
      await stepped('z');
      await stands('0:00,2');
      await stepped('z');
      await stepped('z');
      await stands('0:00,5');

      // A new step of an edge leaves nothing to redo.
      fireEvent.keyDown(edge(end), { key: 'ArrowLeft' });
      expect(button(TRACK_TEXTS.redo)).toBeDisabled();
    },
    WALK,
  );

  it(
    'keeps her work at each move of a stretch (UC-02 E2.1, V13)',
    async () => {
      const core = await eatingFrom(100, 300);
      const ends = (): readonly unknown[] =>
        inputs(core, KEEP).map(
          (input) =>
            (input['partial_answer'] as SequenceAnswer).track_answers[0]?.behaviour_spans[0]?.end,
        );
      await waitFor(() => {
        expect(ends()).toHaveLength(1);
      });

      fireEvent.keyDown(edge(end), { key: 'ArrowRight' });
      fireEvent.keyDown(edge(end), { key: 'ArrowRight' });

      await waitFor(() => {
        expect(new Set(ends()).size).toBe(3);
      });
    },
    WALK,
  );

  it(
    'brings a behaviour back with its moved stretch when she took it off after the move',
    async () => {
      await eatingFrom(100, 300);
      fireEvent.keyDown(edge(end), { key: 'ArrowRight' });
      await userEvent.click(screen.getByRole('button', { name: 'Come', pressed: true }));

      await undo();

      // The pressed button can show one render before the stretch is back on the timeline (D-1119).
      expect(await screen.findByRole('button', { name: 'Come', pressed: true })).toBeVisible();
      await waitFor(() => {
        expect(edge(end)).toHaveAttribute('aria-valuetext', '0:00,3');
      });

      await userEvent.click(screen.getByRole('button', { name: 'Come', pressed: true }));
      await redo();

      expect(await screen.findByRole('button', { name: 'Come', pressed: true })).toBeVisible();
      await waitFor(() => {
        expect(edge(end)).toHaveAttribute('aria-valuetext', '0:00,4');
      });
    },
    WALK,
  );

  it(
    'stops a behaviour that she marks past the last box at that box, on the bar and saved',
    async () => {
      const core = await eatingFrom(300, 800);

      expect(edge(end)).toHaveAttribute('aria-valuetext', '0:00,5');
      expect(await savedSpan(core)).toMatchObject({ start: 'PT3.3S', end: 'PT3.5S' });
    },
    WALK,
  );
});

describe('redo writes a behaviour again (UC-02 V13 and V14.3)', () => {
  it(
    'shows the behaviour that undo took away',
    async () => {
      await arrange();
      press('t');
      await userEvent.click(await screen.findByRole('menuitem', { name: 'Come' }));
      await said('Marcaste «Come»');
      await undo();

      await redo();

      expect(await screen.findByRole('list', { name: 'Qué hace: Animal 1' })).toHaveTextContent(
        'Come',
      );
    },
    WALK,
  );
});

describe('she reads the timeline (UC-02 V9, D-435 and D-446)', () => {
  it(
    'numbers each photo and second, marks the frame she is on and widens the rows',
    async () => {
      await arrange();
      const ruler = required(document.querySelector('.annotate-ruler') ?? undefined);
      expect(ruler).toHaveTextContent('F1F2F30s');
      const head = required(document.querySelector('.annotate-playhead') ?? undefined);
      expect(head).toHaveTextContent('F1');
      const rows = required(
        document.querySelector<HTMLElement>('.annotate-scroll__content') ?? undefined,
      );
      expect(rows.style.width).toBe('100%');

      await userEvent.click(screen.getByRole('button', { name: TRACK_TEXTS.timelineZoomIn }));
      expect(rows.style.width).toBe('200%');
      await userEvent.click(screen.getByRole('button', { name: TRACK_TEXTS.timelineFit }));
      expect(rows.style.width).toBe('100%');
    },
    WALK,
  );

  it(
    'jumps by the length that she chose in «Salto», and says what a tool does',
    async () => {
      await arrange();
      goTo(clipFrame(0));
      const jump = screen.getByRole('combobox', { name: TEXTS.jump });
      expect(jump).toHaveTextContent('1 s');
      await userEvent.click(jump);
      await userEvent.click(screen.getByRole('option', { name: '0,5 s' }));

      press('ArrowRight', { shiftKey: true });
      expect(slider()).toHaveAttribute('aria-valuetext', '0:00,5');
      fireEvent.keyDown(slider(), { key: 'ArrowLeft', shiftKey: true });
      expect(slider()).toHaveAttribute('aria-valuetext', '0:00,0');

      fireEvent.focus(screen.getByRole('button', { name: new RegExp(TRACK_TEXTS.confirm, 'u') }));
      expect(await screen.findByRole('tooltip')).toHaveTextContent(TRACK_TEXTS.tips.confirm);
    },
    WALK,
  );
});

describe('she removes an animal that has proposals (UC-02 V7)', () => {
  it(
    'drops the proposals with the animal, so no key offers to accept them',
    async () => {
      const first = required(PROPOSED.tracks[0]).track;
      const only = PROPOSED.proposals.filter((one) => one.track === first);
      await arrange(boxCore(CONTENTS, { ...PROPOSED, proposals: only }));
      press('Delete', { shiftKey: true });
      await said('Quitaste Animal 1 con sus cajas.');

      await userEvent.click(screen.getByRole('button', { name: SHORTCUT_TEXTS.buttonLabel }));
      const keys = await screen.findByRole('dialog');
      expect(within(keys).queryByText(SHORTCUT_TEXTS.keys.accept)).toBeNull();
    },
    WALK,
  );
});

describe('she marks a field that the organisation created with time ranges (UC-02 V13)', () => {
  it(
    'offers its values beside the behaviours and saves the span of the one she marks',
    async () => {
      const behaviour = required(FIELDS.find((one) => one.field === FIELD_IDS.behaviour));
      const alert = {
        ...required(BEHAVIOUR_CHOICES[3]),
        value: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f600999',
        name: 'Alerta',
      };
      const posture = { ...behaviour, field: 'posture', name: 'Postura', choices: [alert] };
      const core = boxCore(CONTENTS);
      core.answer('/annotation/list_fields_to_answer', {
        outcome: CallOutcome.Done,
        answer: [...FIELDS, posture],
      });
      await arrange(core);
      goTo(clipFrame(100));
      press('i');
      goTo(clipFrame(300));
      press('f');
      press('t');
      await userEvent.click(await screen.findByRole('menuitem', { name: 'Alerta' }));

      const row = screen.getByRole('list', { name: 'Postura: Animal 1' });
      expect(within(row).getByRole('listitem')).toHaveTextContent('Alerta');
      await userEvent.click(
        screen.getByRole('button', { name: new RegExp(`^${TEXTS.done}`, 'u') }),
      );
      await waitFor(() => {
        expect(inputs(core, '/annotation/record_sequence_answers')).toHaveLength(1);
      });
      const [saved] = inputs(core, '/annotation/record_sequence_answers');
      const answers = (saved as { answer: { track_answers: unknown[] } }).answer.track_answers;
      expect(answers[0]).toMatchObject({
        behaviour_spans: [{ behaviour: alert.value, start: 'PT3.1S', end: 'PT3.3S' }],
      });
    },
    WALK,
  );
});

describe('the keys and the tools (frame 51:2644, D-1106)', () => {
  it(
    'gives each key of the list a control that names it',
    async () => {
      await arrange();
      // «Shift + Supr» has its control beside the list of animals, in the tab of the boxes.
      await userEvent.click(screen.getByRole('tab', { name: TRACK_TEXTS.tracksTab }));
      for (const row of EDIT_ROWS) {
        for (const key of row.controls) {
          const control = document.querySelector(`[aria-keyshortcuts~="${key}"]`);
          expect(control, `the control of the key ${key}`).not.toBeNull();
        }
      }
    },
    WALK,
  );

  it(
    'steps through the frames with the arrows, and goes to her boxes with Alt',
    async () => {
      await arrange();
      press('End');
      expect(slider()).toHaveAttribute('aria-valuetext', '0:00,8');
      // A second of the clip is ten steps, so from the last of twelve frames it reaches photo 2.
      press('ArrowLeft', { shiftKey: true });
      expect(slider()).toHaveAttribute('aria-valuetext', 'foto 2');
      press('ArrowRight');
      expect(slider()).toHaveAttribute('aria-valuetext', 'foto 3');
      // «Alt» goes to the boxes that she placed and to those of the detector (V9.1).
      press('ArrowLeft', { altKey: true });
      expect(slider()).toHaveAttribute('aria-valuetext', 'foto 2');
      press('ArrowLeft', { altKey: true });
      expect(slider()).toHaveAttribute('aria-valuetext', 'foto 1');
      press('Home');
      expect(slider()).toHaveAttribute('aria-valuetext', 'foto 1');
      fireEvent.keyDown(slider(), { key: 'ArrowRight', shiftKey: true });
      expect(Number((slider() as HTMLInputElement).value)).toBe(PHOTO_1 + 10);

      // On a zoomed photo the arrows scroll the stage and leave the frame as it is.
      press('Home');
      await userEvent.click(screen.getByRole('button', { name: TEXTS.zoomIn }));
      press('ArrowRight');
      expect(slider()).toHaveAttribute('aria-valuetext', 'foto 1');
    },
    WALK,
  );

  it(
    'hides the boxes of an animal with its eye, and goes back to selecting with Escape',
    async () => {
      await arrange();
      await userEvent.click(screen.getByRole('button', { name: TRACK_TEXTS.seen('Animal 1') }));
      expect(screen.queryByRole('button', { name: /^Caja de Animal 1/ })).not.toBeInTheDocument();
      press('h');
      expect(screen.getByRole('button', { name: TRACK_TEXTS.pan })).toHaveAttribute(
        'aria-pressed',
        'true',
      );
      press('Escape');
      expect(screen.getByRole('button', { name: TRACK_TEXTS.select })).toHaveAttribute(
        'aria-pressed',
        'true',
      );
    },
    WALK,
  );
});

const [OSO, TAPIR, PUMA] = [1, 0, 3].map(
  (index) => required(required(FIELDS[0]).choices[index]).value,
) as [string, string, string];
const [WALKS, EATS] = [0, 2].map((index) => required(BEHAVIOUR_CHOICES[index]).value) as [
  string,
  string,
];
const chooseSpecies = async (name: RegExp): Promise<void> => {
  const first = screen.getByRole('radiogroup', { name: 'Los primeros de la lista' });
  await userEvent.click(within(first).getByRole('radio', { name }));
};

// An animal of hers with a box on each of the named instants of the clip.
const clipTrack = (number: 0 | 1, instants: readonly number[]) => ({
  ...required(HER_TRACKS[number]),
  boxes: instants.map((at) => boxView(CLIP, at, 'PlacedByPerson')),
});

const withTracks = (...tracks: (typeof DRAWN)['tracks']) => boxCore(CONTENTS, { ...DRAWN, tracks });

const instantsOf = (core: BoxCore, track: number): readonly (string | null | undefined)[] => [
  ...new Set((core.tracks[track]?.boxes ?? []).map((box) => box.instant)),
];

const layerOf = (): HTMLElement => {
  const layer = required(document.querySelector<HTMLElement>('.annotate-layer') ?? undefined);
  layer.getBoundingClientRect = () => new DOMRect(0, 0, 100, 100);
  return layer;
};

const boxOf = (name = 'Animal 1'): HTMLElement =>
  screen.getByRole('button', { name: new RegExp(`^Caja de ${name}`, 'u') });

const drag = (from: HTMLElement, start: [number, number], end: [number, number]): void => {
  layerOf();
  fireEvent.pointerDown(from, { clientX: start[0], clientY: start[1] });
  fireEvent.pointerMove(layerOf(), { clientX: end[0], clientY: end[1] });
  fireEvent.pointerUp(layerOf());
};

// Marks a stretch of the active animal between two places of the timeline, with «I» and «F».
const markStretch = (first: number, last: number): void => {
  goTo(first);
  press('i');
  goTo(last);
  press('f');
};

const rows = (): number => document.querySelectorAll('.annotate-track').length;

const moveFromMenu = async (name: string): Promise<void> => {
  const marked = screen.getByRole('group', { name: TRACK_TEXTS.marked });
  await userEvent.click(within(marked).getByRole('button', { name: TRACK_TEXTS.move }));
  await userEvent.click(screen.getByRole('menuitem', { name }));
};

const WRITES: readonly OperationPath[] = [
  '/annotation/place_box',
  '/annotation/delete_boxes',
  '/annotation/give_stretch',
  '/annotation/join_tracks',
  '/annotation/fill_stretch',
];
const writes = (core: BoxCore): number =>
  WRITES.reduce((sum, path) => sum + inputs(core, path).length, 0);

// Makes the fake core refuse an operation from its nth call on, up to its last refused call.
const failFrom = (
  core: BoxCore,
  path: OperationPath,
  from: number,
  last = Number.POSITIVE_INFINITY,
): void => {
  const call = core.call.bind(core);
  let seen = 0;
  core.call = ((asked, input) => {
    seen += asked === path ? 1 : 0;
    return asked === path && seen >= from && seen <= last
      ? Promise.resolve({ outcome: CallOutcome.Refused, refusal: { status: 409, body: {} } })
      : call(asked, input);
  }) as BoxCore['call'];
};

// Holds every call to one operation until the test opens the gate.
const holdBack = (core: BoxCore, path: OperationPath): (() => void) => {
  let open = (): void => undefined;
  const gate = new Promise<void>((resolve) => {
    open = resolve;
  });
  const call = core.call.bind(core);
  core.call = async (asked, input) => {
    if (asked === path) {
      await gate;
    }
    return call(asked, input);
  };
  return () => {
    open();
  };
};

const saveAnswer = async (core: BoxCore): Promise<string> => {
  await userEvent.click(screen.getByRole('button', { name: new RegExp(`^${TEXTS.done}`, 'u') }));
  await waitFor(() => {
    expect(inputs(core, '/annotation/record_sequence_answers')).toHaveLength(1);
  });
  return JSON.stringify(inputs(core, '/annotation/record_sequence_answers')[0]);
};

describe('the boxes that the detector proposed, which no box command changes', () => {
  it(
    'shows the box that she moved, over the detector’s and then over her own',
    async () => {
      const core = await arrange(boxCore(CONTENTS));
      // A diamond marks her one box, and a dot each box of the detector.
      expect(document.querySelectorAll('.annotate-track__placed')).toHaveLength(1);
      expect(document.querySelectorAll('.annotate-track__detected')).toHaveLength(11);
      goTo(1);
      await screen.findByRole('img', { name: /^Foto 2/ });
      fireEvent.load(screen.getByRole('img', { name: /^Foto 2/ }));

      drag(boxOf(), [40, 40], [50, 40]);
      await said('Moviste la caja de Animal 1 en foto 2');
      await waitFor(() => {
        expect(boxOf().style.left).toBe('40%');
      });
      drag(boxOf(), [50, 40], [60, 40]);
      await waitFor(() => {
        expect(boxOf().style.left).toBe('50%');
      });
      // The core keeps the three boxes of the frame.
      expect(boxesOf(core, FIRST).filter((box) => box.medium === MEDIA[1]?.medium)).toHaveLength(3);
    },
    WALK,
  );

  it.each<readonly [string, () => void | Promise<void>]>([
    [
      '«Supr» on a box',
      () => {
        goTo(1);
        press('Delete');
      },
    ],
    [
      '«O»',
      () => {
        goTo(clipFrame(300));
        press('o');
      },
    ],
    [
      '«S»',
      () => {
        goTo(clipFrame(300));
        press('s');
      },
    ],
    [
      '«U»',
      async () => {
        await userEvent.click(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(2) }));
        press('u');
      },
    ],
    [
      '«Supr» on a stretch',
      () => {
        markStretch(clipFrame(100), clipFrame(300));
        press('Delete');
      },
    ],
    [
      '«L»',
      () => {
        markStretch(clipFrame(100), clipFrame(300));
        press('l');
      },
    ],
    [
      '«Mover a…»',
      async () => {
        markStretch(clipFrame(100), clipFrame(300));
        await moveFromMenu('Animal 2');
      },
    ],
  ])(
    'says that the detector’s boxes stay, and sends nothing, for %s',
    async (_act, work) => {
      const core = await arrange(boxCore(CONTENTS));

      await work();

      await said(TRACK_TEXTS.detectorStays);
      await settle();
      expect(writes(core)).toBe(0);
    },
    WALK,
  );

  it(
    'takes a detector’s animal out of her answer, and undo and redo follow',
    async () => {
      const core = await arrange(boxCore(CONTENTS));

      press('Delete', { shiftKey: true });
      await said('Quitaste Animal 1 con sus cajas.');
      expect(rows()).toBe(1);

      await undo();
      expect(rows()).toBe(2);
      // Her one box comes back on the same animal, beside the detector's.
      expect(inputs(core, '/annotation/place_box')).toMatchObject([
        { placement: { track: FIRST } },
      ]);

      press('y', { ctrlKey: true });
      await said(TRACK_TEXTS.did.redone);
      expect(rows()).toBe(1);
      expect(inputs(core, '/annotation/delete_boxes')).toHaveLength(2);
    },
    WALK,
  );
});

describe('she draws with two animals marked (UC-02 V1.2 and V7)', () => {
  it(
    'starts a new animal, although the first has no box on the frame',
    async () => {
      const core = await arrange();
      await userEvent.click(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(2) }));
      goTo(clipFrame(900));
      press('n');
      press('Enter');
      fireEvent.keyDown(await screen.findByRole('button', { name: TRACK_TEXTS.draftLabel }), {
        key: 'Enter',
      });
      await said('Dibujaste la caja');

      expect(inputs(core, '/annotation/place_box')).toMatchObject([{ placement: { track: null } }]);
    },
    WALK,
  );
});

describe('undo takes back an animal that she drew (UC-02 V14.3 and V14.1)', () => {
  it(
    'leaves it out, marks the first animal again, and redo brings it back with its box',
    async () => {
      const core = await arrange();
      await userEvent.click(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(2) }));
      goTo(clipFrame(900));
      press('n');
      press('Enter');
      fireEvent.keyDown(await screen.findByRole('button', { name: TRACK_TEXTS.draftLabel }), {
        key: 'Enter',
      });
      await said('Dibujaste la caja');
      expect(rows()).toBe(3);

      await undo();
      expect(rows()).toBe(2);
      expect(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(1) })).toBeChecked();

      press('y', { ctrlKey: true });
      await said(TRACK_TEXTS.did.redone);
      expect(rows()).toBe(3);
      expect(core.tracks[2]?.boxes).toHaveLength(1);
    },
    WALK,
  );
});

describe('she changes no box while PACHA prepares the sequence (UC-02 E7.2, D-460)', () => {
  it(
    'says why and sends nothing, for a key, a drawing and a drag',
    async () => {
      const core = boxCore(CONTENTS);
      core.answer('/media/get_preparation_progress', {
        outcome: CallOutcome.Done,
        answer: { stages: [], stages_left: 1 },
      });
      await arrange(core);

      layerOf();
      fireEvent.pointerDown(boxOf(), { clientX: 40, clientY: 40 });
      await said(TRACK_TEXTS.stillPreparing);
      fireEvent.pointerUp(layerOf());
      press('n');
      press('Enter');
      fireEvent.pointerDown(layerOf(), { clientX: 10, clientY: 10 });
      expect(
        screen.queryByRole('button', { name: TRACK_TEXTS.draftLabel }),
      ).not.toBeInTheDocument();
      press('v');
      drag(boxOf(), [40, 40], [60, 40]);
      press('Delete');
      press('k');
      press('o');
      press('Delete', { shiftKey: true });

      await settle();
      expect(writes(core)).toBe(0);
    },
    WALK,
  );
});

describe('she draws on a clip (UC-02 V9)', () => {
  it(
    'takes the instant of the clip that she sees, playing or paused',
    async () => {
      const core = await arrange();
      goTo(clipFrame(0));
      const video = await waitFor(() => required(document.querySelector('video') ?? undefined));
      for (const [name, value] of Object.entries({
        currentTime: 0,
        paused: true,
        duration: 1.55,
      })) {
        Object.defineProperty(video, name, { value, writable: true, configurable: true });
      }
      const at = (seconds: number, paused: boolean): void => {
        Object.assign(video, { currentTime: seconds, paused });
      };

      // A length of 1,55 s ends the timeline at its last tenth, after the three photos.
      fireEvent.loadedData(video);
      expect(slider()).toHaveAttribute('max', String(clipFrame(1500)));
      at(0.4, false);
      fireEvent.timeUpdate(video);
      expect(slider()).toHaveValue(String(clipFrame(400)));
      // A paused clip follows the timeline, and its time updates move nothing.
      Object.assign(video, { paused: true });
      goTo(clipFrame(200));
      await waitFor(() => {
        expect(video.currentTime).toBeCloseTo(0.2);
      });
      at(0.7, true);
      fireEvent.timeUpdate(video);
      expect(slider()).toHaveValue(String(clipFrame(200)));
      fireEvent.pause(video);
      expect(slider()).toHaveValue(String(clipFrame(700)));

      press('n');
      press('Enter');
      fireEvent.keyDown(await screen.findByRole('button', { name: TRACK_TEXTS.draftLabel }), {
        key: 'Enter',
      });
      await said('Dibujaste la caja');
      expect(inputs(core, '/annotation/place_box')).toMatchObject([
        { placement: { frame: { instant: 'PT0.7S' } } },
      ]);
    },
    WALK,
  );

  it(
    'places two boxes drawn in a row, the second as a new animal',
    async () => {
      const core = boxCore(CONTENTS, DRAWN);
      const open = holdBack(core, '/annotation/place_box');
      await arrange(core);
      goTo(clipFrame(600));
      press('n');
      for (let drawn = 0; drawn < 2; drawn += 1) {
        press('Enter');
        fireEvent.keyDown(await screen.findByRole('button', { name: TRACK_TEXTS.draftLabel }), {
          key: 'Enter',
        });
      }

      open();

      await waitFor(() => {
        expect(inputs(core, '/annotation/place_box')).toHaveLength(2);
      });
      expect(inputs(core, '/annotation/place_box')).toMatchObject([
        { placement: { track: FIRST } },
        { placement: { track: null } },
      ]);
    },
    WALK,
  );
});

describe('undo restores what the core took (UC-02 V14.3)', () => {
  it(
    'gives back sparse boxes up to the gap after «O», and redo marks the gap again',
    async () => {
      const core = withTracks(clipTrack(0, [0, 200, 400, 600, 1000]));
      await arrange(core);
      goTo(clipFrame(200));
      press('o');
      await said('ya no se ve desde');
      expect(instantsOf(core, 0)).toEqual(['PT0S', 'PT1S']);
      expect(screen.getByText(/^ya no se ve 0:00,2/)).toBeInTheDocument();

      await undo();
      expect(instantsOf(core, 0)).toHaveLength(5);
      expect(screen.queryByText(/^ya no se ve 0:00,2/)).not.toBeInTheDocument();

      press('y', { ctrlKey: true });
      await said(TRACK_TEXTS.did.redone);
      expect(screen.getByText(/^ya no se ve 0:00,2/)).toBeInTheDocument();
    },
    WALK,
  );

  it(
    'restores a removed stretch and a fill, and a new act ends the redo list',
    async () => {
      const core = boxCore(CONTENTS, filledClip());
      await arrange(core);
      markStretch(clipFrame(100), clipFrame(300));
      press('Delete');
      await said('Borraste las cajas del tramo');
      expect(inputs(core, '/annotation/delete_boxes')[0]).toMatchObject({
        deletion: { reach: 'Stretch' },
      });
      await undo();
      expect(instantsOf(core, 0)).toHaveLength(7);

      markStretch(clipFrame(0), clipFrame(600));
      press('l');
      await said(TRACK_TEXTS.did.filling);
      expect(instantsOf(core, 0)).toHaveLength(2);
      await undo();
      expect(instantsOf(core, 0)).toHaveLength(7);

      goTo(clipFrame(100));
      press('Delete');
      await said('Borraste la caja');
      const sent = writes(core);
      press('y', { ctrlKey: true });
      await settle();
      expect(writes(core)).toBe(sent);
    },
    WALK,
  );

  it(
    'puts the old box back where she had moved it',
    async () => {
      await arrange();
      drag(boxOf(), [40, 40], [50, 40]);
      await said('Moviste la caja');

      await undo();

      await waitFor(() => {
        expect(boxOf().style.left).toBe('30%');
      });
    },
    WALK,
  );

  it.each(['«Unir»', '«Mover a…»'])(
    'leaves the receiver its own box between the ones that %s moved',
    async (act) => {
      const core = withTracks(clipTrack(0, [100]), clipTrack(1, [0, 200]));
      await arrange(core);
      if (act === '«Unir»') {
        // She marks the second animal first; the one listed first still receives (D-442).
        await userEvent.click(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(1) }));
        await userEvent.click(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(2) }));
        await userEvent.click(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(1) }));
        press('u');
      } else {
        await userEvent.click(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(2) }));
        await userEvent.click(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(1) }));
        markStretch(clipFrame(0), clipFrame(200));
        await moveFromMenu('Animal 1');
      }
      await waitFor(() => {
        expect(core.tracks).toHaveLength(1);
      });
      expect(core.tracks[0]?.track).toBe(FIRST);
      // The receiver stays marked alone.
      expect(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(1) })).toBeChecked();

      await undo();
      expect(instantsOf(core, 0)).toEqual(['PT0.1S']);
      expect(instantsOf(core, 1)).toEqual(['PT0S', 'PT0.2S']);
    },
    WALK,
  );

  it(
    'undoes on the same frame after the player reads a clip’s length',
    async () => {
      const media = [required(MEDIA[0]), required(MEDIA[3]), required(MEDIA[1])];
      const photos = [MEDIA[0], MEDIA[1]].map((view) => ({
        ...boxView(required(view).medium, null, 'PlacedByPerson'),
      }));
      const core = boxCore(CONTENTS, {
        ...DRAWN,
        media,
        tracks: [{ ...required(HER_TRACKS[0]), boxes: photos }],
      });
      await arrange(core);
      goTo(2);
      press('Delete');
      await said('Borraste la caja');
      goTo(1);
      const video = await waitFor(() => required(document.querySelector('video') ?? undefined));
      Object.defineProperty(video, 'duration', { value: 1.5, configurable: true });
      fireEvent.loadedData(video);

      await undo();

      expect(inputs(core, '/annotation/place_box')).toMatchObject([
        { placement: { frame: { medium: MEDIA[1]?.medium, instant: null } } },
      ]);
    },
    WALK,
  );

  it(
    'restores every box of an animal whose clip she never opened',
    async () => {
      const core = withTracks(required(HER_TRACKS[0]));
      await arrange(core);
      press('Delete', { shiftKey: true });
      await said('Quitaste Animal 1');

      await undo();

      expect(core.tracks[0]?.boxes).toHaveLength(9);
    },
    WALK,
  );

  it(
    'keeps what an undo brought back when the core refuses its next act, and says so',
    async () => {
      const core = withTracks(required(HER_TRACKS[0]));
      failFrom(core, '/annotation/place_box', 3);
      await arrange(core);
      press('Delete', { shiftKey: true });
      await said('Quitaste Animal 1');

      press('z', { ctrlKey: true });

      await said(TRACK_TEXTS.partlySaved);
      expect(rows()).toBe(1);
      expect(core.tracks[0]?.boxes).toHaveLength(2);
    },
    WALK,
  );
});

describe('a join keeps a label, and undo parts the labels again (UC-02 V7.4, D-442)', () => {
  const species = (value: string) => ({
    field: FIELD_IDS.species,
    kind: 'value' as const,
    value,
    doubt: null,
    model: null,
    origin: 'ChosenByAnnotator' as const,
  });
  const labelled = (first: boolean) =>
    withTracks(
      { ...clipTrack(0, [0, 100]), field_answers: first ? [species(OSO)] : [] },
      {
        ...clipTrack(1, [200, 300]),
        field_answers: [species(TAPIR)],
        behaviour_spans: [{ behaviour: EATS, start: 'PT3.2S', end: 'PT3.3S' }],
      },
    );
  const join = async (): Promise<void> => {
    await userEvent.click(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(2) }));
    press('u');
    await said('Uniste Animal 2 con Animal 1.');
  };

  it.each([
    ['takes the second’s species and behaviour when the first has none', false, TAPIR, OSO],
    ['keeps the first’s own species', true, OSO, TAPIR],
  ])(
    '%s',
    async (_case, own, kept, dropped) => {
      const core = labelled(own);
      await arrange(core);
      await join();

      // The saved stretch of the second animal shows on the first.
      expect(await screen.findByRole('list', { name: 'Qué hace: Animal 1' })).toHaveTextContent(
        'Come',
      );
      const answer = await saveAnswer(core);
      expect(answer).toContain(kept);
      expect(answer).not.toContain(dropped);
      expect(answer).toContain('PT3.2S');
    },
    WALK,
  );

  it(
    'gives an animal that a split ended its labels back, and then the box of an older act',
    async () => {
      const core = labelled(false);
      await arrange(core);
      goTo(clipFrame(300));
      await userEvent.click(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(2) }));
      await userEvent.click(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(1) }));
      press('Delete');
      await said('Borraste la caja de Animal 2');
      markStretch(clipFrame(200), clipFrame(300));
      press('s');
      await said(TRACK_TEXTS.did.splitStretch);

      // The split ends Animal 2, so its undo starts it again under a new identifier.
      await undo();
      await undo();

      expect(core.tracks).toHaveLength(2);
      expect(core.tracks.find((one) => one.track !== FIRST)?.boxes).toHaveLength(2);
      const answer = await saveAnswer(core);
      expect(answer).toContain(TAPIR);
      expect(answer).toContain('PT3.2S');
    },
    WALK,
  );

  it(
    'gives the second animal its species and behaviour back on undo',
    async () => {
      const core = labelled(false);
      await arrange(core);
      await join();

      await undo();

      expect(await screen.findByRole('list', { name: 'Qué hace: Animal 2' })).toHaveTextContent(
        'Come',
      );
      expect(screen.queryByRole('list', { name: 'Qué hace: Animal 1' })).not.toBeInTheDocument();
      const answer = await saveAnswer(core);
      expect(answer.split(TAPIR)).toHaveLength(2);
    },
    WALK,
  );

  it(
    'writes the labels that a join moved again on redo',
    async () => {
      const core = labelled(false);
      await arrange(core);
      await join();
      await undo();

      press('y', { ctrlKey: true });
      await said(TRACK_TEXTS.did.redone);

      expect(await screen.findByRole('list', { name: 'Qué hace: Animal 1' })).toHaveTextContent(
        'Come',
      );
    },
    WALK,
  );

  it(
    'gives a redone join the label that she corrected after its undo',
    async () => {
      const core = labelled(false);
      await arrange(core);
      await join();
      await undo();
      await onlySecond();
      await chooseSpecies(/Puma/);

      await redo();

      expect(await screen.findByRole('checkbox', { name: /Animal 1 Puma/ })).toBeInTheDocument();
      // The undo of that redo takes the label off the first animal again.
      await stepped('z');
      const answer = await saveAnswer(core);
      expect(answer.split(PUMA)).toHaveLength(2);
      expect(answer).not.toContain(TAPIR);
    },
    WALK,
  );

  it(
    'gives a removed animal its species back when the core starts it under a new identifier',
    async () => {
      const core = labelled(true);
      await arrange(core);
      press('Delete', { shiftKey: true });
      await said('Quitaste Animal 1');
      core.replace(core.tracks.filter((one) => one.track !== FIRST));

      await undo();

      const answer = await saveAnswer(core);
      expect(answer).toContain(OSO);
    },
    WALK,
  );
});

describe('she marks and unmarks a behaviour (UC-02 V13.1 and V14.3)', () => {
  const eat = async (): Promise<void> => {
    press('t');
    await userEvent.click(await screen.findByRole('menuitem', { name: 'Come' }));
  };
  const band = (): HTMLElement =>
    required(document.querySelector<HTMLElement>('.annotate-band') ?? undefined);

  it(
    'means the whole track without a stretch, although a stretch had the value',
    async () => {
      const core = await arrange();
      press('Delete');
      await said('Borraste la caja');
      markStretch(clipFrame(100), clipFrame(300));
      // A marked stretch is no act, so its message offers no undo, although an act can be undone.
      expect(within(band()).queryByRole('button')).not.toBeInTheDocument();
      await eat();
      await said('Marcaste «Come»');
      await eat();

      expect(await saveAnswer(core)).not.toContain('PT3.1S');
    },
    WALK,
  );

  it(
    'keeps no old stretch of a behaviour that she unmarks and chooses again',
    async () => {
      const core = await arrange();
      markStretch(clipFrame(100), clipFrame(300));
      await eat();
      await said('Marcaste «Come»');

      await userEvent.click(screen.getByRole('button', { name: 'Come', pressed: true }));
      await userEvent.click(screen.getByRole('button', { name: 'Come', pressed: false }));

      expect(await saveAnswer(core)).not.toContain('PT3.1S');
    },
    WALK,
  );

  it(
    'takes back the behaviour that the band names, and leaves the act before it',
    async () => {
      const core = await arrange();
      press('Delete');
      await said('Borraste la caja');
      await eat();
      await said('Marcaste «Come» en Animal 1.');

      await userEvent.click(within(band()).getByRole('button', { name: TRACK_TEXTS.undo }));

      await said(TRACK_TEXTS.did.undone);
      expect(screen.queryByRole('list', { name: 'Qué hace: Animal 1' })).not.toBeInTheDocument();
      // The deleted box stays deleted.
      expect(inputs(core, '/annotation/place_box')).toHaveLength(0);
    },
    WALK,
  );

  it(
    'keeps the other stretches when she steps an edge of one',
    async () => {
      const spans = [
        { behaviour: EATS, start: 'PT3S', end: 'PT3.1S' },
        { behaviour: EATS, start: 'PT3.4S', end: 'PT3.5S' },
      ];
      const core = withTracks({ ...required(HER_TRACKS[0]), behaviour_spans: spans });
      await arrange(core);

      const [edge] = screen.getAllByRole('slider', { name: 'Fin de «Come» en Animal 1' });
      fireEvent.keyDown(required(edge), { key: 'ArrowRight' });

      const answer = await saveAnswer(core);
      expect(answer).toContain('PT3.2S');
      expect(answer).toContain('PT3.4S');
    },
    WALK,
  );

  it(
    'keeps her stretches after each change, also after an undo and a redo (UC-02 E2)',
    async () => {
      const core = await arrange();
      const last = (): string =>
        JSON.stringify(inputs(core, '/annotation/keep_partial_answer').at(-1) ?? null);
      markStretch(clipFrame(100), clipFrame(300));
      await eat();
      await waitFor(() => {
        expect(last()).toContain('"behaviour_spans":[{');
      });

      await undo();
      await waitFor(() => {
        expect(last()).not.toContain('"behaviour_spans":[{');
      });
      press('y', { ctrlKey: true });

      await waitFor(() => {
        expect(last()).toContain('"behaviour_spans":[{');
      });
    },
    WALK,
  );

  it(
    'sends the stretches with «Luego»',
    async () => {
      const core = boxCore(CONTENTS, DRAWN);
      core.answer('/media/get_preparation_progress', {
        outcome: CallOutcome.Done,
        answer: { stages: [], stages_left: 1 },
      });
      core.answer('/annotation/set_aside_sequence', {
        outcome: CallOutcome.Done,
        answer: undefined,
      });
      await arrange(core);
      markStretch(clipFrame(100), clipFrame(300));
      await eat();

      await userEvent.click(screen.getByRole('button', { name: /Luego/ }));

      await waitFor(() => {
        expect(JSON.stringify(inputs(core, '/annotation/set_aside_sequence'))).toContain('PT3.1S');
      });
    },
    WALK,
  );
});

describe('she draws and moves with care (UC-02 V9 and V14.2, frame 47:157)', () => {
  it(
    'shows the size, the lines and the hint, and «Escape» ends the drawing',
    async () => {
      const core = await arrange();
      press('n');
      fireEvent.pointerDown(layerOf(), { clientX: 60, clientY: 70 });
      fireEvent.pointerMove(layerOf(), { clientX: 10, clientY: 20 });
      expect(screen.getByText('500 × 250 px')).toBeVisible();
      expect(screen.getByText(TRACK_TEXTS.drawHint)).toBeVisible();
      expect(document.querySelectorAll('.annotate-cross')).toHaveLength(2);

      press('Escape');
      fireEvent.pointerMove(layerOf(), { clientX: 30, clientY: 30 });
      fireEvent.pointerUp(layerOf());

      expect(
        screen.queryByRole('button', { name: TRACK_TEXTS.draftLabel }),
      ).not.toBeInTheDocument();
      await settle();
      expect(writes(core)).toBe(0);
    },
    WALK,
  );

  it(
    'keeps the proportion of the new box while she holds «Shift»',
    async () => {
      const core = await arrange();
      press('n');
      fireEvent.pointerDown(layerOf(), { clientX: 10, clientY: 10 });
      fireEvent.pointerMove(layerOf(), { clientX: 50, clientY: 30 });
      fireEvent.pointerMove(layerOf(), { clientX: 90, clientY: 40, shiftKey: true });
      fireEvent.pointerUp(layerOf());

      await said('Dibujaste la caja');
      const [placed] = inputs(core, '/annotation/place_box');
      const { box } = (placed as { placement: { box: Record<string, number> } }).placement;
      expect(box['bbox_width']).toBeCloseTo(0.8);
      expect(box['bbox_height']).toBeCloseTo(0.4);
    },
    WALK,
  );

  it(
    'takes a click with a tremor for a click, on a box and on the photo',
    async () => {
      const core = await arrange();
      drag(boxOf(), [40, 40], [40.3, 40.2]);
      press('n');
      drag(layerOf(), [60, 60], [60.3, 60.3]);

      await settle();
      expect(writes(core)).toBe(0);
    },
    WALK,
  );

  it(
    'places a move when the box loses the focus, and drops it at «Escape»',
    async () => {
      const core = await arrange();
      fireEvent.keyDown(boxOf(), { key: 'ArrowRight' });
      fireEvent.keyDown(boxOf(), { key: 'Escape' });
      fireEvent.blur(boxOf());
      await settle();
      expect(writes(core)).toBe(0);

      // «Alt» and an arrow go to the next box and leave this one where it is.
      fireEvent.keyDown(boxOf(), { key: 'ArrowRight', altKey: true });
      expect(slider()).toHaveValue('1');
      press('Home');
      fireEvent.keyDown(await screen.findByRole('button', { name: /^Caja de Animal 1/ }), {
        key: 'ArrowRight',
      });
      fireEvent.blur(boxOf());
      await said('Moviste la caja');
    },
    WALK,
  );

  it(
    'moves no box with the hand, which scrolls the photo, and «0» fits it again',
    async () => {
      const core = await arrange();
      press('+');
      press('h');
      drag(boxOf(), [40, 40], [60, 40]);
      const scrolled = stage().scrollLeft;
      fireEvent.pointerDown(stage(), { clientX: 50, clientY: 50 });
      fireEvent.pointerMove(stage(), { clientX: 20, clientY: 40 });
      fireEvent.pointerUp(stage());

      await settle();
      expect(writes(core)).toBe(0);
      expect(stage().scrollLeft).toBe(scrolled + 30);
      expect(screen.getByRole('button', { name: TEXTS.zoomOut })).toBeEnabled();
      press('0');
      expect(screen.getByRole('button', { name: TEXTS.zoomOut })).toBeDisabled();
    },
    WALK,
  );

  it(
    'commits a typed number when the field loses the focus, and no empty one',
    async () => {
      const core = await arrange();
      await userEvent.click(screen.getByRole('tab', { name: TRACK_TEXTS.tracksTab }));
      const x = screen.getByRole('spinbutton', { name: TRACK_TEXTS.x });
      await userEvent.clear(x);
      await userEvent.tab();
      await settle();
      expect(writes(core)).toBe(0);

      await userEvent.clear(screen.getByRole('spinbutton', { name: TRACK_TEXTS.y }));
      await userEvent.type(screen.getByRole('spinbutton', { name: TRACK_TEXTS.y }), '150');
      await userEvent.tab();
      await said('Moviste la caja');
    },
    WALK,
  );

  it(
    'says whether the boxes of an animal show',
    async () => {
      await arrange();
      const eye = screen.getByRole('button', { name: TRACK_TEXTS.seen('Animal 1') });
      expect(eye).toHaveAttribute('aria-pressed', 'true');

      await userEvent.click(eye);

      expect(eye).toHaveAttribute('aria-pressed', 'false');
    },
    WALK,
  );

  it(
    'starts a new animal when two are marked, and «U» needs two',
    async () => {
      const core = await arrange();
      press('u');
      await settle();
      expect(writes(core)).toBe(0);
      await userEvent.click(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(2) }));
      goTo(clipFrame(600));
      await userEvent.click(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(1) }));
      await userEvent.click(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(1) }));
      press('n');
      press('Enter');
      fireEvent.keyDown(await screen.findByRole('button', { name: TRACK_TEXTS.draftLabel }), {
        key: 'Enter',
      });

      await said('Dibujaste la caja de Animal nuevo');
    },
    WALK,
  );
});

describe('she marks a stretch on the timeline (UC-02 V14.4, D-435)', () => {
  // Twelve places of the timeline on a bar of 120 px.
  const bar = (): HTMLElement => {
    const found = required(
      document.querySelector<HTMLElement>('.annotate-track__bar') ?? undefined,
    );
    found.getBoundingClientRect = () => new DOMRect(0, 0, 120, 20);
    return found;
  };
  const marked = (): HTMLElement => screen.getByRole('group', { name: TRACK_TEXTS.marked });

  it(
    'goes to the frame of a click, and names the times while she drags',
    async () => {
      await arrange();
      fireEvent.pointerDown(bar(), { clientX: 45 });
      expect(slider()).toHaveValue('4');
      fireEvent.pointerMove(bar(), { clientX: 47 });
      expect(screen.queryByRole('group', { name: TRACK_TEXTS.marked })).not.toBeInTheDocument();
      fireEvent.pointerMove(bar(), { clientX: 75 });
      expect(marked()).toHaveTextContent('0:00,1 → 0:00,4 · 0,3 s');
      fireEvent.pointerUp(bar(), { clientX: 75 });
      fireEvent.pointerMove(bar(), { clientX: 105 });
      expect(marked()).toHaveTextContent('0:00,1 → 0:00,4 · 0,3 s');

      // «Shift» and a click stretch from the frame that she looks at.
      goTo(8);
      fireEvent.pointerDown(bar(), { clientX: 55, shiftKey: true });
      expect(marked()).toHaveTextContent('0:00,2 → 0:00,5');
    },
    WALK,
  );

  it(
    'keeps the ends in order when an end passes the other',
    async () => {
      await arrange();
      markStretch(clipFrame(100), clipFrame(300));
      goTo(clipFrame(500));
      press('i');
      expect(marked()).toHaveTextContent('solo 0:00,5');
      markStretch(clipFrame(300), clipFrame(400));
      goTo(clipFrame(100));
      press('f');
      expect(marked()).toHaveTextContent('solo 0:00,1');
    },
    WALK,
  );

  it(
    'says why a stretch of one image fills nothing, and works from the slider',
    async () => {
      const core = await arrange();
      goTo(clipFrame(200));
      fireEvent.keyDown(slider(), { key: 'i' });
      await said(TRACK_TEXTS.oneImageOnly);

      fireEvent.keyDown(slider(), { key: 'l' });

      await said(TRACK_TEXTS.oneImageOnly);
      await settle();
      expect(writes(core)).toBe(0);
      // The arrows stay the slider's own.
      fireEvent.keyDown(slider(), { key: 'ArrowRight' });
      expect(slider()).toHaveValue(String(clipFrame(200)));
    },
    WALK,
  );
});

describe('the small rules of the canvas', () => {
  it(
    'repeats a held arrow, and stops the zoom of the timeline at eight',
    async () => {
      await arrange();
      press('ArrowRight', { repeat: true });
      expect(slider()).toHaveValue('1');
      const wider = screen.getByRole('button', { name: TRACK_TEXTS.timelineZoomIn });
      for (let click = 0; click < 9; click += 1) {
        await userEvent.click(wider);
      }
      expect(document.querySelector<HTMLElement>('.annotate-scroll__content')?.style.width).toBe(
        '800%',
      );
      expect(wider).toBeDisabled();
    },
    WALK,
  );

  it(
    'thins the numbers of the ruler on a long clip',
    async () => {
      await arrange(withTracks(clipTrack(0, [0, 60_000])));

      const ruler = required(document.querySelector('.annotate-ruler') ?? undefined);
      expect(ruler).toHaveTextContent('F1F2F30s4s8s');
    },
    WALK,
  );

  it(
    'says the general refusal when the core names none that PACHA knows',
    async () => {
      const core = boxCore(CONTENTS, DRAWN);
      failFrom(core, '/annotation/delete_boxes', 1);
      await arrange(core);

      press('Delete');

      await said(TRACK_TEXTS.failed);
    },
    WALK,
  );

  it(
    'offers no behaviour on «T» when her batch asks no field along the track',
    async () => {
      const core = boxCore(CONTENTS, DRAWN);
      core.answer('/annotation/list_fields_to_answer', {
        outcome: CallOutcome.Done,
        answer: [required(FIELDS[0])],
      });
      await arrange(core);

      press('t');

      expect(screen.queryByRole('menu')).not.toBeInTheDocument();
    },
    WALK,
  );
});

// Her two animals, the second with the boxes that a test gives it.
const withSecond = (...instants: readonly number[]) =>
  withTracks(required(HER_TRACKS[0]), clipTrack(1, instants));

// Marks the second animal alone, so the keys work on it.
const onlySecond = async (): Promise<void> => {
  await userEvent.click(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(2) }));
  await userEvent.click(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(1) }));
};

const redo = async (): Promise<void> => {
  press('y', { ctrlKey: true });
  await said(TRACK_TEXTS.did.redone);
};

const band = (): HTMLElement =>
  required(document.querySelector<HTMLElement>('.annotate-band') ?? undefined);

// The button «Deshacer» of the tools, apart from the one of the band.
const toolUndo = (): HTMLElement =>
  required(
    screen
      .getAllByRole('button', { name: TRACK_TEXTS.undo })
      .find((one) => !one.classList.contains('annotate-band__undo')),
  );

const button = (name: string): HTMLElement =>
  screen.getByRole('button', { name: new RegExp(`^${name}`, 'u') });

describe('a removed animal stays out of what she does next (UC-02 V14.3)', () => {
  it(
    'starts a new animal apart from it, which undo and redo take and give back',
    async () => {
      const core = await arrange();
      press('Delete', { shiftKey: true });
      await said('Quitaste Animal 1');
      await drawHere(clipFrame(700));
      expect(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(2) })).toBeChecked();

      await undo();
      expect(rows()).toBe(1);
      await redo();

      expect(rows()).toBe(2);
      expect(boxesOf(core, FIRST)).toHaveLength(0);
    },
    WALK,
  );

  it(
    'undoes a split that follows the removal',
    async () => {
      const core = await arrange();
      press('Delete', { shiftKey: true });
      await said('Quitaste Animal 1');
      goTo(clipFrame(700));
      press('s');
      await said('Dividiste la pista');

      await undo();

      expect(rows()).toBe(1);
      expect(boxesOf(core, SECOND)).toHaveLength(3);
    },
    WALK,
  );
});

describe('the bin of the proposals card removes as «Quitar el animal» does (D-437)', () => {
  const proposed = () => {
    const first = required(PROPOSED.tracks[0]).track;
    const proposals = PROPOSED.proposals
      .filter((one) => one.track === first)
      .map((one) => ({ ...one, track: FIRST ?? '' }));
    return boxCore(CONTENTS, { ...DRAWN, proposals });
  };
  const bin = async (): Promise<void> => {
    await userEvent.click(screen.getByRole('button', { name: 'Quitar Animal 1' }));
    await said('Quitaste Animal 1');
  };

  it(
    'lets undo bring the animal back with its boxes, and then reverse the older act',
    async () => {
      const core = await arrange(proposed());
      layerOf();
      // The label of a proposal stands before the name of its box.
      const boxed = (): HTMLElement => screen.getByRole('button', { name: /Caja de Animal 1:/ });
      const before = required(boxesOf(core, FIRST)[0]).box.bbox_x;
      fireEvent.keyDown(boxed(), { key: 'ArrowRight', shiftKey: true });
      fireEvent.keyDown(boxed(), { key: 'Enter' });
      await said('Moviste la caja');
      await bin();

      await undo();
      expect(rows()).toBe(2);
      await undo();

      expect(core.tracks).toHaveLength(2);
      expect(boxesOf(core, FIRST).at(-1)?.box.bbox_x).toBe(before);
    },
    WALK,
  );
});

describe('the bin of the card waits as the other acts on boxes do (UC-02 E7.2, D-460)', () => {
  it.each<readonly [string, number]>([
    ['is disabled while an act on boxes runs', 0],
    ['is refused while PACHA prepares', 1],
  ])(
    '%s',
    async (_, stages) => {
      const core = boxCore(CONTENTS, { ...DRAWN, proposals: PROPOSED.proposals });
      core.replace(
        DRAWN.tracks.map((track, index) => ({
          ...track,
          track: required(PROPOSED.tracks[index]).track,
        })),
      );
      const sequence = { ...DRAWN, proposals: PROPOSED.proposals, tracks: [...core.tracks] };
      core.answer('/annotation/get_next_sequence', {
        outcome: CallOutcome.Done,
        answer: sequence,
      });
      core.answer('/media/get_preparation_progress', {
        outcome: CallOutcome.Done,
        answer: { stages: [], stages_left: stages },
      });
      holdBack(core, '/annotation/place_box');
      await arrange(core);
      const bin = screen.getByRole('button', { name: 'Quitar Animal 1' });

      if (stages === 0) {
        press('k');
        await settle();
        expect(bin).toBeDisabled();
      } else {
        await userEvent.click(bin);
        expect(await screen.findByText(TRACK_TEXTS.stillPreparing)).toBeVisible();
      }
      expect(inputs(core, '/annotation/delete_boxes')).toHaveLength(0);
    },
    WALK,
  );
});

describe('an animal that loses its last box leaves her answer (UC-02 V1.6)', () => {
  it.each<readonly [string, readonly number[], () => void]>([
    [
      'by «Supr» on its only box',
      [700],
      () => {
        goTo(clipFrame(700));
        press('Delete');
      },
    ],
    [
      'by «Supr» on a stretch with all its boxes',
      [600, 700, 800],
      () => {
        markStretch(clipFrame(600), clipFrame(800));
        press('Delete');
      },
    ],
    [
      'by «Ya no se ve» on its first frame',
      [600, 700, 800],
      () => {
        goTo(clipFrame(600));
        press('o');
      },
    ],
  ])(
    '%s, and undo brings it back with its boxes',
    async (_, instants, take) => {
      const core = withSecond(...instants);
      await arrange(core);
      await onlySecond();

      take();
      await said('Quitaste Animal 2 con sus cajas.');
      expect(rows()).toBe(1);
      expect(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(1) })).toBeChecked();
      expect(inputs(core, '/annotation/delete_boxes').at(-1)).toMatchObject({
        deletion: { reach: 'WholeAnimal' },
      });
      await undo();

      expect(rows()).toBe(2);
      expect(boxesOf(core, SECOND)).toHaveLength(instants.length);
      await redo();
      expect(rows()).toBe(1);
    },
    WALK,
  );
});

describe('«Ya no se ve» looks for the detector’s boxes up to the next gap (UC-02 V14.4)', () => {
  const track = (hers: readonly number[], detected: readonly number[]) =>
    withTracks({
      ...required(BOXED_TRACKS[0]),
      boxes: [
        ...hers.map((at) => boxView(CLIP, at, 'PlacedByPerson')),
        ...detected.map((at) => boxView(CLIP, at)),
      ],
    });

  it(
    'ends the track when the detector’s boxes lie before the frame or after a gap',
    async () => {
      const core = track([100, 200, 300], [0, 800]);
      await arrange(core);
      goTo(clipFrame(200));

      press('o');

      await said('ya no se ve');
      expect(boxesOf(core, FIRST)).toHaveLength(3);
    },
    WALK,
  );

  it.each<readonly [string, readonly number[], readonly number[], number]>([
    ['on a later frame of the run', [0, 100, 200], [300], 100],
    ['between two of her sparse boxes', [0, 500, 1000], [300], 0],
  ])(
    'says that the detector’s box stays %s',
    async (_, hers, detected, from) => {
      const core = track(hers, detected);
      await arrange(core);
      goTo(clipFrame(from));

      press('o');

      await said(TRACK_TEXTS.detectorStays);
      expect(writes(core)).toBe(0);
    },
    WALK,
  );
});

describe('her animal joins one of the detector’s (UC-02 V7.4)', () => {
  it(
    'when the detector’s animal is listed first and so keeps its boxes',
    async () => {
      const core = await arrange(withTracks(required(BOXED_TRACKS[0]), required(HER_TRACKS[1])));
      await userEvent.click(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(2) }));

      press('u');

      await said('Uniste Animal 2 con Animal 1.');
      expect(core.tracks).toHaveLength(1);
    },
    WALK,
  );
});

describe('a drag on the bar marks what lies between its ends (D-435)', () => {
  it(
    'shrinks the stretch back to the one image where it began',
    async () => {
      const core = await arrange();
      const bar = required(
        document.querySelector<HTMLElement>('.annotate-track__bar') ?? undefined,
      );
      // Twelve frames: three photos and nine of the clip, ten pixels each.
      bar.getBoundingClientRect = () => new DOMRect(0, 0, 120, 10);
      fireEvent.pointerDown(bar, { clientX: 45 });
      fireEvent.pointerMove(bar, { clientX: 75 });
      fireEvent.pointerMove(bar, { clientX: 45 });
      fireEvent.pointerUp(bar, { clientX: 45 });

      await said(TRACK_TEXTS.oneImageOnly);
      press('Delete');
      await waitFor(() => {
        expect(boxesOf(core, FIRST)).toHaveLength(8);
      });
    },
    WALK,
  );
});

describe('the band says what the core took (UC-02 V14.3)', () => {
  it(
    'keeps the animal and gives the refusal of a removal, also to an undo',
    async () => {
      const core = await arrange();
      failFrom(core, '/annotation/delete_boxes', 1);
      press('Delete', { shiftKey: true });
      await said(PROPOSAL_TEXTS.removeFailed);
      // A refused removal is no act, so there is nothing to undo.
      expect(toolUndo()).toBeDisabled();
      await drawHere(clipFrame(400));

      press('z', { ctrlKey: true });
      await said(PROPOSAL_TEXTS.removeFailed);
      press('Delete', { shiftKey: true });
      await settle();

      expect(band()).toHaveTextContent(PROPOSAL_TEXTS.removeFailed);
      expect(rows()).toBe(3);
    },
    WALK,
  );

  it(
    'says that a part was saved, which «Deshacer» reverses',
    async () => {
      const core = boxCore(CONTENTS, apart());
      await arrange(core);
      await userEvent.click(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(2) }));
      goTo(clipFrame(400));
      failFrom(core, '/annotation/place_box', 2);

      press('k');
      await said(TRACK_TEXTS.partlySaved);
      expect(boxesOf(core, FIRST)).toHaveLength(2);
      await undo();

      expect(boxesOf(core, FIRST)).toHaveLength(1);
    },
    WALK,
  );

  it(
    'gives the refusal when the animal of a removed last box stays, and undo returns the box',
    async () => {
      const core = withSecond(700);
      await arrange(core);
      await onlySecond();
      goTo(clipFrame(700));
      failFrom(core, '/annotation/delete_boxes', 2);

      press('Delete');
      await said(PROPOSAL_TEXTS.removeFailed);
      expect(rows()).toBe(2);
      expect(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(2) })).toBeChecked();
      await undo();

      expect(boxesOf(core, SECOND)).toHaveLength(1);
    },
    WALK,
  );

  it(
    'says that the change was saved when the tracks cannot be read after it',
    async () => {
      const core = await arrange();
      failFrom(core, '/annotation/list_tracks', 1);

      press('Delete');

      await said(TRACK_TEXTS.savedUnread);
    },
    WALK,
  );

  it(
    'offers no «Deshacer» while a new box waits, and names L only for a frame between',
    async () => {
      await arrange();
      markStretch(clipFrame(100), clipFrame(200));
      await said('Tramo marcado');
      expect(band()).not.toHaveTextContent(TRACK_TEXTS.fillKey);
      markStretch(clipFrame(100), clipFrame(300));
      await said(TRACK_TEXTS.fillKey);

      press('Delete');
      await said('Borraste las cajas');
      expect(within(band()).getByRole('button', { name: TRACK_TEXTS.undo })).toBeVisible();
      press('n');
      press('Enter');

      expect(within(band()).queryByRole('button')).not.toBeInTheDocument();
    },
    WALK,
  );
});

describe('an act that still runs holds what would leave it out (UC-02 V7.4)', () => {
  it(
    'disables the saves and their key until the core answers',
    async () => {
      const core = await arrange();
      const release = holdBack(core, '/annotation/join_tracks');
      await userEvent.click(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(2) }));

      press('u');
      await settle();
      for (const name of [TEXTS.done, TEXTS.blank, TEXTS.later]) {
        expect(button(name)).toBeDisabled();
      }
      press('a');
      press('b');
      await settle();
      expect(inputs(core, '/annotation/record_sequence_answers')).toHaveLength(0);
      release();

      await waitFor(() => {
        expect(button(TEXTS.done)).toBeEnabled();
      });
    },
    WALK,
  );

  it(
    'keeps the buttons disabled until the last waiting act ends',
    async () => {
      const core = await arrange();
      const releases: (() => void)[] = [];
      const call = core.call.bind(core);
      core.call = async (path, input) => {
        if (path === '/annotation/place_box') {
          await new Promise<void>((resolve) => releases.push(resolve));
        }
        return call(path, input);
      };
      goTo(clipFrame(700));
      press('n');
      for (let drawn = 0; drawn < 2; drawn += 1) {
        press('Enter');
        fireEvent.keyDown(await screen.findByRole('button', { name: TRACK_TEXTS.draftLabel }), {
          key: 'Enter',
        });
      }

      await settle();
      await act(async () => {
        releases.shift()?.();
        await Promise.resolve();
      });
      await said('Dibujaste la caja');
      expect(toolUndo()).toBeDisabled();
      await act(async () => {
        releases.shift()?.();
        await Promise.resolve();
      });

      await waitFor(() => {
        expect(toolUndo()).toBeEnabled();
      });
    },
    WALK,
  );

  it.each<readonly [string, (core: BoxCore) => void]>([
    [
      'the preparation could not be read',
      (core) => {
        core.answer('/media/get_preparation_progress', {
          outcome: CallOutcome.Refused,
          refusal: { status: 503, body: { exception: 'CoreNotStarted' } },
        });
      },
    ],
    [
      'no answer about the preparation has come yet',
      (core) => {
        holdBack(core, '/media/get_preparation_progress');
      },
    ],
  ])(
    'changes no box while %s',
    async (_, arrangeCore) => {
      const core = boxCore(CONTENTS, { ...DRAWN, blind: true, tracks: [] });
      arrangeCore(core);
      await arrange(core);

      press('n');
      press('Enter');

      await said(TRACK_TEXTS.stillPreparing);
      expect(writes(core)).toBe(0);
    },
    WALK,
  );
});

describe('undo and redo leave the canvas as the act found it (UC-02 V14.3)', () => {
  it(
    'clears a marked stretch, and watches the fill of the box that it places again',
    async () => {
      const core = await arrange(boxCore(CONTENTS, filledClip()));
      vi.useFakeTimers({ shouldAdvanceTime: true });
      goTo(clipFrame(600));
      press('Delete');
      await said('Borraste la caja');
      markStretch(clipFrame(100), clipFrame(200));
      await said('Tramo marcado');

      await undo();
      expect(screen.queryByRole('group', { name: TRACK_TEXTS.marked })).not.toBeInTheDocument();
      const reads = inputs(core, '/annotation/list_tracks').length;
      await act(() => vi.advanceTimersByTimeAsync(FOLLOW_POLL_MS));

      expect(inputs(core, '/annotation/list_tracks').length).toBeGreaterThan(reads);
    },
    WALK,
  );
});

describe('the pointer on a box (UC-02 V1.2, D-436)', () => {
  const placed = (core: BoxCore) => {
    const sent = inputs(core, '/annotation/place_box')[0] as {
      readonly placement: { readonly box: Box };
    };
    return sent.placement.box;
  };
  const drawTool = async (): Promise<BoxCore> => {
    const core = await arrange();
    press('n');
    return core;
  };

  it.each<readonly [string, [number, number], [number, number], readonly number[]]>([
    ['is square in pixels from the start', [10, 10], [30, 15], [0.1, 0.1, 0.2, 0.4]],
    ['grows up and left towards the pointer', [60, 60], [40, 50], [0.4, 0.2, 0.2, 0.4]],
    ['keeps its ratio at the photo’s foot', [10, 60], [90, 90], [0.1, 0.6, 0.2, 0.4]],
    ['keeps its ratio at the photo’s right edge', [80, 10], [95, 90], [0.8, 0.1, 0.2, 0.4]],
    ['keeps its ratio at the photo’s left edge', [20, 10], [5, 90], [0, 0.1, 0.2, 0.4]],
    ['keeps its ratio at the photo’s top edge', [10, 40], [90, 10], [0.1, 0, 0.2, 0.4]],
  ])(
    'a box drawn with Shift %s',
    async (_, [x, y], [toX, toY], [left, top, width, height]) => {
      const core = await drawTool();
      fireEvent.pointerDown(layerOf(), { clientX: x, clientY: y });
      fireEvent.pointerMove(layerOf(), { clientX: toX, clientY: toY, shiftKey: true });
      fireEvent.pointerUp(layerOf());

      await waitFor(() => {
        expect(inputs(core, '/annotation/place_box')).toHaveLength(1);
      });
      expect(placed(core).bbox_x).toBeCloseTo(left ?? 0);
      expect(placed(core).bbox_y).toBeCloseTo(top ?? 0);
      expect(placed(core).bbox_width).toBeCloseTo(width ?? 0);
      expect(placed(core).bbox_height).toBeCloseTo(height ?? 0);
    },
    WALK,
  );

  it(
    'follows the pointer freely once she releases Shift',
    async () => {
      const core = await drawTool();
      fireEvent.pointerDown(layerOf(), { clientX: 10, clientY: 10 });
      fireEvent.pointerMove(layerOf(), { clientX: 30, clientY: 15, shiftKey: true });
      fireEvent.pointerMove(layerOf(), { clientX: 30, clientY: 15 });
      fireEvent.pointerUp(layerOf());

      await waitFor(() => {
        expect(inputs(core, '/annotation/place_box')).toHaveLength(1);
      });
      expect(placed(core).bbox_height).toBeCloseTo(0.05);
    },
    WALK,
  );

  it(
    'sends nothing when Escape ends a move',
    async () => {
      const core = await arrange();
      layerOf();
      fireEvent.pointerDown(boxOf(), { clientX: 40, clientY: 40 });
      fireEvent.pointerMove(layerOf(), { clientX: 60, clientY: 40 });
      fireEvent.keyDown(boxOf(), { key: 'Escape' });
      fireEvent.pointerUp(layerOf());

      await settle();
      expect(writes(core)).toBe(0);
    },
    WALK,
  );
});

// Presses the key of undo or redo and waits for its act to end, during which the saves wait.
const stepped = async (key: 'z' | 'y'): Promise<void> => {
  press(key, { ctrlKey: true });
  await settle();
  await waitFor(() => {
    expect(button(TEXTS.done)).toBeEnabled();
  });
};

describe('redo finds an animal that came back under a new identifier (UC-02 V14.3)', () => {
  // She divides Animal 1, acts on the new animal, and then undoes and redoes both acts.
  const redoBoth = async (split: number, act: () => void, done: string): Promise<BoxCore> => {
    const core = await arrange();
    goTo(clipFrame(split));
    press('s');
    await said('Dividiste la pista');
    act();
    await said(done);
    await stepped('z');
    await stepped('z');
    await stepped('y');
    await stepped('y');
    return core;
  };
  const newBoxes = (core: BoxCore) => core.tracks.at(-1)?.boxes ?? [];

  it(
    'removes it again with «Shift + Supr», and undo brings it back',
    async () => {
      const removeAll = (): void => {
        press('Delete', { shiftKey: true });
      };

      const core = await redoBoth(300, removeAll, 'Quitaste Animal 3');

      expect(rows()).toBe(2);
      expect(newBoxes(core)).toHaveLength(0);
      await stepped('z');
      expect(rows()).toBe(3);
    },
    WALK,
  );

  it(
    'removes it again with «Supr» on its only box',
    async () => {
      const removeOne = (): void => {
        press('Delete');
      };

      const core = await redoBoth(500, removeOne, 'Quitaste Animal 3');

      expect(rows()).toBe(2);
      expect(newBoxes(core)).toHaveLength(0);
    },
    WALK,
  );

  it(
    'suggests no box of it after «Ya no se ve»',
    async () => {
      const gone = (): void => {
        goTo(clipFrame(400));
        press('o');
      };

      await redoBoth(300, gone, 'ya no se ve');

      await userEvent.click(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(3) }));
      goTo(clipFrame(500));
      expect(
        screen.queryByRole('button', { name: TRACK_TEXTS.suggestionLabel('Animal 3') }),
      ).not.toBeInTheDocument();
    },
    WALK,
  );
});

describe('the history holds what she does while an act runs (UC-02 V14.3)', () => {
  it(
    'keeps a behaviour that she marks while an undo runs as the latest act',
    async () => {
      const core = await arrange();
      press('Delete');
      await said('Borraste la caja');
      const release = holdBack(core, '/annotation/place_box');
      press('z', { ctrlKey: true });
      press('t');
      await userEvent.click(await screen.findByRole('menuitem', { name: 'Come' }));
      await said('Marcaste «Come»');
      release();
      await said(TRACK_TEXTS.did.undone);

      await stepped('z');

      expect(screen.queryByRole('list', { name: 'Qué hace: Animal 1' })).not.toBeInTheDocument();
      expect(inputs(core, '/annotation/place_box')).toHaveLength(1);
      expect(toolUndo()).toBeDisabled();
    },
    WALK,
  );
});

describe('undo and redo change only what the act changed (UC-02 step 3, D-688)', () => {
  const stretch = (start: string, end: string): string => `"start":"${start}","end":"${end}"`;
  const eats = async (): Promise<void> => {
    press('t');
    await userEvent.click(await screen.findByRole('menuitem', { name: 'Come' }));
    await said('Marcaste «Come»');
  };
  // A choice of the panel, which enters no history.
  const toggle = async (name: string, pressed: boolean): Promise<void> => {
    await userEvent.click(screen.getByRole('button', { name, pressed }));
  };
  // Removes Animal 1 and undoes it, with the boxes held until the caller lets them come.
  const undoingRemoval = async (core: BoxCore): Promise<() => Promise<void>> => {
    press('Delete', { shiftKey: true });
    await said('Quitaste Animal 1');
    const release = holdBack(core, '/annotation/place_box');
    press('z', { ctrlKey: true });
    await waitFor(() => {
      expect(rows()).toBe(2);
    });
    return async () => {
      release();
      await said(TRACK_TEXTS.did.undone);
    };
  };

  it(
    'keeps the behaviour that she chose after a moved edge, through undo and redo',
    async () => {
      const core = await arrange();
      markStretch(clipFrame(100), clipFrame(300));
      await eats();
      const end = TRACK_TEXTS.spanEnd('Come', 'Animal 1');
      fireEvent.keyDown(screen.getByRole('slider', { name: end }), { key: 'ArrowRight' });
      await toggle('Camina', false);

      await stepped('z');
      await stepped('y');

      const answer = await saveAnswer(core);
      expect(answer).toContain(WALKS);
      expect(answer).toContain(stretch('PT3.1S', 'PT3.4S'));
    },
    WALK,
  );

  it(
    'takes back the behaviour of a stretch, and not the one that she chose after it',
    async () => {
      const core = await arrange();
      markStretch(clipFrame(100), clipFrame(300));
      await eats();
      await toggle('Camina', false);

      await stepped('z');

      const answer = await saveAnswer(core);
      expect(answer).toContain(WALKS);
      expect(answer).not.toContain(EATS);
    },
    WALK,
  );

  it(
    'takes a behaviour off an animal that came back under a new identifier',
    async () => {
      const core = await arrange();
      await eats();
      press('Delete', { shiftKey: true });
      await said('Quitaste Animal 1');
      // The core then starts the animal under a new identifier when it comes back.
      core.replace(core.tracks.filter((one) => one.boxes.length > 0));
      await stepped('z');

      await stepped('z');

      const answer = await saveAnswer(core);
      expect(answer).not.toContain(EATS);
    },
    WALK,
  );

  it(
    'keeps the species that she chooses while the undo of a removal runs',
    async () => {
      const core = await arrange();
      await chooseSpecies(/Oso andino/);
      const release = await undoingRemoval(core);
      await chooseSpecies(/Tapir de montaña/);

      await release();

      const answer = await saveAnswer(core);
      expect(answer).toContain(TAPIR);
      expect(answer).not.toContain(OSO);
    },
    WALK,
  );

  it(
    'keeps a behaviour that she marks while the undo of a removal runs, beside her earlier one',
    async () => {
      const core = await arrange();
      await toggle('Camina', false);
      const release = await undoingRemoval(core);
      await eats();

      await release();

      const answer = await saveAnswer(core);
      expect(answer).toContain(WALKS);
      expect(answer).toContain(EATS);
    },
    WALK,
  );

  it(
    'keeps the stretch that she marks while the undo of a removal runs',
    async () => {
      const core = await arrange();
      const release = await undoingRemoval(core);
      markStretch(clipFrame(100), clipFrame(300));
      await eats();

      await release();

      expect(await saveAnswer(core)).toContain(stretch('PT3.1S', 'PT3.3S'));
    },
    WALK,
  );

  it(
    'keeps off a value that she takes off while the undo of a removal runs',
    async () => {
      const core = await arrange();
      await toggle('Camina', false);
      const release = await undoingRemoval(core);
      await toggle('Camina', true);

      await release();

      expect(await saveAnswer(core)).not.toContain(WALKS);
    },
    WALK,
  );

  it(
    'keeps what she changes while a join runs, and while its undo runs',
    async () => {
      const core = await arrange();
      await toggle('Camina', false);
      await userEvent.click(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(2) }));
      const joined = holdBack(core, '/annotation/join_tracks');
      press('u');
      markStretch(clipFrame(100), clipFrame(200));
      await eats();
      await toggle('Camina', true);
      joined();
      await said('Uniste Animal 2 con Animal 1.');
      const parted = holdBack(core, '/annotation/give_stretch');
      press('z', { ctrlKey: true });
      markStretch(clipFrame(300), clipFrame(400));
      await eats();

      parted();
      await said(TRACK_TEXTS.did.undone);

      const answer = await saveAnswer(core);
      expect(answer).toContain(stretch('PT3.1S', 'PT3.2S'));
      expect(answer).toContain(stretch('PT3.3S', 'PT3.4S'));
      // What she took off while the join ran stays off.
      expect(answer).not.toContain(WALKS);
    },
    WALK,
  );

  it(
    'takes the species that she corrects after an undone removal, through redo and undo',
    async () => {
      const core = await arrange();
      await chooseSpecies(/Oso andino/);
      // The core then starts the animal under a new identifier when it comes back.
      const forget = (): void => {
        core.replace(core.tracks.filter((one) => one.boxes.length > 0));
      };
      press('Delete', { shiftKey: true });
      await said('Quitaste Animal 1');
      forget();
      await stepped('z');
      // The core lists the returned animal last, so it is now «Animal 2».
      await onlySecond();
      await chooseSpecies(/Puma/);

      await redo();
      forget();
      await stepped('z');

      const answer = await saveAnswer(core);
      expect(answer).toContain(PUMA);
      expect(answer).not.toContain(OSO);
    },
    WALK,
  );
});

describe('an act that the core takes in part, or that ends an animal (UC-02 V14.3)', () => {
  it(
    'redoes only the part that the core took',
    async () => {
      const core = withTracks(clipTrack(0, [0, 400]), clipTrack(1, [100]));
      failFrom(core, '/annotation/place_box', 2, 2);
      await arrange(core);
      await userEvent.click(screen.getByRole('checkbox', { name: TRACK_TEXTS.mark(2) }));
      goTo(clipFrame(300));
      press('k');
      await said(TRACK_TEXTS.partlySaved);

      await stepped('z');
      await stepped('y');

      // The refused call never reached the core: one box came from «K» and one from redo.
      expect(inputs(core, '/annotation/place_box')).toHaveLength(2);
    },
    WALK,
  );

  it(
    'gives the species back when undo starts the animal that «Supr» ended',
    async () => {
      const species = {
        field: FIELD_IDS.species,
        kind: 'value' as const,
        value: TAPIR,
        doubt: null,
        model: null,
        origin: 'ChosenByAnnotator' as const,
      };
      const core = withTracks(required(HER_TRACKS[0]), {
        ...clipTrack(1, [700]),
        field_answers: [species],
      });
      await arrange(core);
      await onlySecond();
      goTo(clipFrame(700));
      press('Delete');
      await said('Quitaste Animal 2');
      core.replace(core.tracks.filter((one) => one.track !== SECOND));

      await undo();

      expect(await saveAnswer(core)).toContain(TAPIR);
    },
    WALK,
  );
});
