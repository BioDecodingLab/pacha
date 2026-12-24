/**
 * The recompute on the annotation screen: the tool, the dialog, the run and the new proposals,
 * against a fake core (UC-02 V16 and V17).
 */

import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { ShellList } from '../../../shared/api/shell-lists.ts';
import { CallOutcome, type LocalApi, type OperationPath } from '../../api/local-api.ts';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable, ScreenGroup } from '../../shell/routes.tsx';
import { AnnotateSequence } from './AnnotateSequence.tsx';
import { failure } from './failure.ts';
import { ANNOTATOR, ASSIGNMENT, FIELD_IDS, FIELDS, PERSON_TRACK, required } from './fixtures.ts';
import { PROPOSAL_TEXTS, RECOMPUTE_TEXTS } from './proposal-texts.ts';
import { CONTENTS, PROPOSED, proposalsCore } from './proposal-fixtures.ts';
import {
  FOUND_TRACK,
  inferenceTask,
  NIGHT,
  RECOMPUTED,
  RECOMPUTED_SPECIES,
  RecomputeCore,
} from './recompute-fixtures.ts';
import type { BackgroundTask, RecomputedProposal } from './recompute.ts';
import { SAVE_TEXTS, TEXTS } from './texts.ts';
import { RECOMPUTE_POLL_MS } from './use-recompute.ts';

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
const TOOL = { name: RECOMPUTE_TEXTS.tool } as const;
const NOTE = 'Recalculada: umbral 0,10, copia con más brillo';
const DONE = CallOutcome.Done;
const UNAVAILABLE = { outcome: CallOutcome.CoreUnavailable } as const;
const RECOMPUTE = '/models/recompute_proposals';
const LISTED = '/models/list_recomputed_proposals';
const TASKS = '/desktop_shell/list_background_tasks';
const NEXT = '0190f2a4-7c3e-7d1a-9b2c-3d4e5f600801';
const OTHER_TASK = '0190f2a4-7c3e-7d1a-9b2c-3d4e5f600802';
const AGREED = { name: /^Aceptar lo que coincide/ } as const;
// The proposal of the usual run that a recompute of the species meets on the first animal.
const USUAL = required(PROPOSED.proposals[0]);
// A recomputed value on a field that the batch asks and for which the usual run proposed none.
const RECOMPUTED_SEX = {
  ...RECOMPUTED,
  proposal: {
    ...RECOMPUTED.proposal,
    field: FIELD_IDS.sex,
    value: required(required(FIELDS[3]).choices[0]).value,
  },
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
    createObjectURL: () => 'blob:test/1',
    revokeObjectURL: () => undefined,
  });
});

afterEach(() => {
  cleanup();
  for (const name of POINTER) {
    Reflect.deleteProperty(Element.prototype, name);
  }
  vi.unstubAllGlobals();
});

function arrange(api: LocalApi): void {
  const routes = new RouteTable([
    {
      id: screenId('anotar'),
      group: ScreenGroup.MyWork,
      label: 'Anotar',
      icon: null,
      Screen: () => <AnnotateSequence annotator={ANNOTATOR} assignment={ASSIGNMENT} />,
    },
  ]);
  render(<ApplicationFrame routes={routes} api={api} />);
}

function inputs(api: RecomputeCore, path: string): readonly unknown[] {
  return api.core.calls.filter((call) => call.path === path).map((call) => call.input);
}

// Opens the dialog, turns on the brighter copy and asks.
async function recompute(): Promise<void> {
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', TOOL));
  const dialog = await screen.findByRole('dialog', { name: RECOMPUTE_TEXTS.title });
  await user.click(within(dialog).getByRole('switch', { name: RECOMPUTE_TEXTS.brighter }));
  await user.click(within(dialog).getByRole('button', { name: RECOMPUTE_TEXTS.confirm }));
}

// Found by its role, since a screen reader hears it only as a live region.
function status(): HTMLElement {
  return required(
    screen
      .getAllByRole('status', { hidden: true })
      .find((one) => one.classList.contains('recompute__status')),
  );
}

async function made(): Promise<HTMLElement> {
  return screen.findByRole('list', { name: RECOMPUTE_TEXTS.listTitle });
}

function announce(api: RecomputeCore): void {
  act(() => {
    api.core.announce(ShellList.BackgroundTasks);
  });
}

// Holds the answer of each call that matches until the test releases it, as a slow core would.
function hold(
  api: RecomputeCore,
  matches: (path: OperationPath, input: unknown) => boolean,
): { readonly held: () => number; readonly release: () => Promise<void> } {
  const answer = api.call.bind(api);
  const waiting: (() => void)[] = [];
  vi.spyOn(api, 'call').mockImplementation(async (path, input) => {
    const holds = matches(path, input);
    const result = await answer(path, input);
    if (holds) {
      await new Promise<void>((resolve) => {
        waiting.push(resolve);
      });
    }
    return result;
  });
  return {
    held: () => waiting.length,
    release: async () => {
      // A macrotask lets every step that follows the answer run.
      await act(async () => {
        for (const resolve of waiting.splice(0)) {
          resolve();
        }
        await new Promise((resolve) => setTimeout(resolve, 0));
      });
    },
  };
}

// Adds tasks to each answer of the background list, as other runs on the computer would.
function alongside(
  api: RecomputeCore,
  others: (asked: boolean) => readonly BackgroundTask[],
): void {
  const answer = api.call.bind(api);
  let asked = false;
  vi.spyOn(api, 'call').mockImplementation(async (path, input) => {
    const result = await answer(path, input);
    asked ||= path === RECOMPUTE;
    if (path === TASKS && result.outcome === DONE) {
      const listed = result.answer as unknown as readonly BackgroundTask[];
      return { ...result, answer: [...listed, ...others(asked)] };
    }
    return result;
  });
}

function of(input: unknown): string | undefined {
  return (input as { readonly sequence?: string }).sequence;
}

// Saves «No hay animal» and waits for the next sequence, which the core gives from then on.
async function moveOn(api: RecomputeCore, next: typeof NIGHT): Promise<void> {
  api.core.answer('/annotation/get_next_sequence', { outcome: DONE, answer: next });
  await userEvent.click(screen.getByRole('button', { name: TEXTS.blank }));
  await userEvent.click(await screen.findByRole('button', { name: SAVE_TEXTS.next }));
  await waitFor(() => {
    expect(inputs(api, '/media/get_preparation_progress')).toContainEqual({
      annotator: ANNOTATOR,
      sequence: next.sequence,
    });
  });
}

// The walks of this file open the canvas, ask for a recompute and wait for its result. The first
// takes 1.0 s alone, and six more take up to 2.6 s, because they wait for the look that the screen
// takes by itself every RECOMPUTE_POLL_MS. On 24 December 2026, the node's parallel checks cut three
// shorter walks at vitest's default of 5 s, so rule 10 of docs/testing.md gives each test up to 20 s.
// The waits keep their own limits, and a walk that hangs still fails (D-1119).
const WALK = { timeout: 20_000 };

describe('the recompute of a sequence', WALK, () => {
  it('opens with «R», asks for one setting at least and returns the focus when she leaves', async () => {
    const api = new RecomputeCore();
    arrange(api);
    const user = userEvent.setup();
    const tool = await screen.findByRole('button', TOOL);
    tool.focus();

    await user.keyboard('r');
    const dialog = await screen.findByRole('dialog', { name: RECOMPUTE_TEXTS.title });

    const confirm = within(dialog).getByRole('button', { name: RECOMPUTE_TEXTS.confirm });
    expect(confirm).toBeDisabled();
    expect(confirm).toHaveAccessibleDescription(RECOMPUTE_TEXTS.unchanged);
    expect(within(dialog).getByText(RECOMPUTE_TEXTS.unchanged)).toBeInTheDocument();
    expect(within(dialog).getByText(RECOMPUTE_TEXTS.help)).toBeInTheDocument();
    await user.keyboard('{Escape}');
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(document.activeElement?.classList.contains('annotate')).toBe(true);
    expect(inputs(api, '/models/recompute_proposals')).toEqual([]);
  });

  it('sends the brighter copy at the detector’s own threshold, and allows no second run', async () => {
    const api = new RecomputeCore({ runningReads: Infinity });
    arrange(api);

    await recompute();

    await waitFor(() => {
      expect(status()).toHaveTextContent(RECOMPUTE_TEXTS.running);
    });
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(inputs(api, '/models/recompute_proposals')).toEqual([
      {
        annotator: ANNOTATOR,
        sequence: PROPOSED.sequence,
        settings: { detection_threshold: null, brighter_copy: true },
      },
    ]);
    expect(screen.getByRole('button', TOOL)).toBeDisabled();
    await userEvent.keyboard('r');
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('sends the threshold that she lowers with the arrow keys', async () => {
    const api = new RecomputeCore({ runningReads: Infinity });
    arrange(api);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', TOOL));
    const dialog = await screen.findByRole('dialog');
    const slider = within(dialog).getByRole('slider', { name: RECOMPUTE_TEXTS.threshold });

    slider.focus();
    await user.keyboard('{ArrowLeft}{ArrowLeft}');
    expect(slider).toHaveAttribute('aria-valuetext', '0,18');
    await user.click(within(dialog).getByRole('button', { name: RECOMPUTE_TEXTS.confirm }));

    await waitFor(() => {
      expect(inputs(api, '/models/recompute_proposals')).toHaveLength(1);
    });
    expect(inputs(api, '/models/recompute_proposals')[0]).toMatchObject({
      settings: { detection_threshold: 0.18, brighter_copy: false },
    });
  });

  it('lists the detector’s new proposal with its threshold and input once the run ends', async () => {
    const api = new RecomputeCore({ runningReads: 1 });
    arrange(api);
    await recompute();
    await waitFor(() => {
      expect(status()).toHaveTextContent(RECOMPUTE_TEXTS.running);
    });

    announce(api);

    const item = within(await made()).getByRole('listitem');
    expect(item).toHaveTextContent('Animal 1 · Tipo de observación: animal, 61 %');
    expect(item).toHaveTextContent(NOTE);
    expect(status()).toHaveTextContent(RECOMPUTE_TEXTS.found);
    expect(screen.getByRole('button', TOOL)).toBeEnabled();
    expect(screen.getByRole('group', { name: 'Animal 1' })).toBeInTheDocument();
  });

  it('looks again by itself when the core announces nothing', async () => {
    arrange(new RecomputeCore({ runningReads: 1 }));

    await recompute();

    await screen.findByText(RECOMPUTE_TEXTS.found, {}, { timeout: RECOMPUTE_POLL_MS * 2 });
  });

  it.each([
    ['Finished', RECOMPUTE_TEXTS.nothing],
    ['Failed', RECOMPUTE_TEXTS.failed],
  ] as const)('says how a run that ends %s with no proposal ended', async (end, line) => {
    arrange(new RecomputeCore({ runningReads: 0, end, found: [] }));

    await recompute();

    await screen.findByText(line);
  });

  it('counts no proposal of an earlier recompute as the result of this one', async () => {
    // The core lists the earlier result and then the equal one of the new run.
    const api = new RecomputeCore({ runningReads: 0, found: [RECOMPUTED, { ...RECOMPUTED }] });
    api.core.answer('/models/list_recomputed_proposals', {
      outcome: CallOutcome.Done,
      answer: [RECOMPUTED],
    });
    arrange(api);

    await recompute();

    await screen.findByText(RECOMPUTE_TEXTS.nothing);
  });

  it.each([
    '/annotation/list_tracks',
    '/models/list_recomputed_proposals',
    '/desktop_shell/list_background_tasks',
  ] as const)('keeps waiting while %s is refused after the request', async (path) => {
    const api = new RecomputeCore({ runningReads: 0 });
    const answer = api.call.bind(api);
    let refusing = true;
    let asked = false;
    let refused = 0;
    vi.spyOn(api, 'call').mockImplementation(async (called, input) => {
      const result = await answer(called, input);
      if (refusing && asked && called === path) {
        refused += 1;
        return { outcome: CallOutcome.CoreUnavailable };
      }
      asked ||= called === '/models/recompute_proposals';
      return result;
    });
    arrange(api);
    await recompute();
    await waitFor(() => {
      expect(refused).toBeGreaterThan(0);
    });
    await act(() => Promise.resolve());
    expect(status()).toHaveTextContent(RECOMPUTE_TEXTS.running);

    // Nothing is announced, so only the screen's own next look can find the result.
    refusing = false;
    await screen.findByText(RECOMPUTE_TEXTS.found, {}, { timeout: RECOMPUTE_POLL_MS * 2 });
  });

  it('asks for one run when she presses «Recalcular» twice', async () => {
    const api = new RecomputeCore({ runningReads: Infinity });
    arrange(api);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', TOOL));
    const dialog = await screen.findByRole('dialog');
    await user.click(within(dialog).getByRole('switch'));
    const confirm = within(dialog).getByRole('button', { name: RECOMPUTE_TEXTS.confirm });

    act(() => {
      fireEvent.click(confirm);
      fireEvent.click(confirm);
    });

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).toBeNull();
    });
    expect(inputs(api, '/models/recompute_proposals')).toHaveLength(1);
  });

  it.each([RECOMPUTE, TASKS, LISTED] as const)(
    'keeps the dialog with the reason when %s gets no answer',
    async (path) => {
      const api = new RecomputeCore();
      api.core.answer(path, UNAVAILABLE);
      arrange(api);

      await recompute();

      const dialog = await screen.findByRole('dialog');
      expect(await within(dialog).findByRole('alert')).toHaveTextContent(
        `${RECOMPUTE_TEXTS.refused} ${failure(UNAVAILABLE)}`,
      );
      expect(status()).toBeEmptyDOMElement();
      // With a read refused, her earlier recomputes could pass for this one, so none is asked.
      expect(inputs(api, RECOMPUTE)).toHaveLength(path === RECOMPUTE ? 1 : 0);
    },
  );

  it('asks again after a refusal, and drops the old reason while it asks', async () => {
    const api = new RecomputeCore({ runningReads: Infinity });
    api.core.answer(RECOMPUTE, UNAVAILABLE);
    arrange(api);
    await recompute();
    const dialog = await screen.findByRole('dialog');
    await within(dialog).findByRole('alert');
    api.core.answer(RECOMPUTE, { outcome: DONE, answer: undefined });
    const core = hold(api, (path) => path === RECOMPUTE);
    const confirm = within(dialog).getByRole('button', { name: RECOMPUTE_TEXTS.confirm });

    await userEvent.click(confirm);

    await waitFor(() => {
      expect(core.held()).toBe(1);
    });
    expect(within(dialog).queryByRole('alert')).toBeNull();
    expect(confirm).toHaveAttribute('aria-busy', 'true');
    // The panel drops the old reason too, for her who closes the dialog meanwhile.
    await userEvent.keyboard('{Escape}');
    expect(status()).toBeEmptyDOMElement();
    await core.release();
    expect(status()).toHaveTextContent(RECOMPUTE_TEXTS.running);
  });

  it('gives on the panel the reason of a refusal whose dialog she had closed', async () => {
    const api = new RecomputeCore();
    api.core.answer(RECOMPUTE, UNAVAILABLE);
    arrange(api);
    const core = hold(api, (path) => path === RECOMPUTE);
    await recompute();
    await waitFor(() => {
      expect(core.held()).toBe(1);
    });

    await userEvent.keyboard('{Escape}');
    await core.release();

    expect(status()).toHaveTextContent(`${RECOMPUTE_TEXTS.refused} ${failure(UNAVAILABLE)}`);
  });

  it('keeps on the panel the reason of a refusal when the tasks change', async () => {
    const api = new RecomputeCore();
    api.core.answer(RECOMPUTE, UNAVAILABLE);
    arrange(api);
    await recompute();
    await userEvent.keyboard('{Escape}');
    const reason = `${RECOMPUTE_TEXTS.refused} ${failure(UNAVAILABLE)}`;
    await waitFor(() => {
      expect(status()).toHaveTextContent(reason);
    });
    const reads = inputs(api, LISTED).length;

    announce(api);
    await waitFor(() => {
      expect(inputs(api, LISTED)).toHaveLength(reads + 1);
    });
    await act(() => Promise.resolve());

    expect(status()).toHaveTextContent(reason);
  });

  it('names what a recompute lacks when the core finds no detector or no media', async () => {
    const api = new RecomputeCore();
    api.core.answer('/models/recompute_proposals', {
      outcome: CallOutcome.Refused,
      refusal: { status: 404, body: { exception: 'UnknownIdentifier' } },
    });
    arrange(api);

    await recompute();

    const dialog = await screen.findByRole('dialog');
    expect(await within(dialog).findByRole('alert')).toHaveTextContent(RECOMPUTE_TEXTS.missing);
  });

  it('lists the proposals of an earlier recompute when the sequence opens', async () => {
    const api = new RecomputeCore();
    api.core
      .answer(LISTED, { outcome: DONE, answer: [RECOMPUTED] })
      .answer('/annotation/get_next_sequence', {
        outcome: DONE,
        answer: { ...PROPOSED, proposals: [] },
      });

    arrange(api);

    expect(await made()).toHaveTextContent(NOTE);
  });

  it('lists what the detector found of a person by the track of that person', async () => {
    const api = new RecomputeCore();
    const person = {
      ...RECOMPUTED,
      proposal: { ...RECOMPUTED.proposal, track: PERSON_TRACK.track },
    };
    api.core
      .answer(LISTED, { outcome: DONE, answer: [person] })
      .answer('/annotation/get_next_sequence', {
        outcome: DONE,
        answer: { ...PROPOSED, tracks: [...PROPOSED.tracks, PERSON_TRACK] },
      });

    arrange(api);

    // One item: a result stands under its own track alone.
    const item = within(await made()).getByRole('listitem');
    expect(item).toHaveTextContent('Persona 3 · Tipo de observación: persona, 61 %');
  });

  it('lists a value that the usual run proposed too, whose row keeps its probability', async () => {
    const api = new RecomputeCore({
      runningReads: 0,
      found: [{ ...RECOMPUTED, proposal: { ...USUAL, probability: 0.99 } }],
    });
    api.core.answer('/annotation/get_next_sequence', { outcome: DONE, answer: PROPOSED });
    arrange(api);

    await recompute();

    expect(await made()).toHaveTextContent(/Especie: .+, 99\s?%/);
    expect(status()).toHaveTextContent(RECOMPUTE_TEXTS.found);
    expect(
      screen.getByRole('button', { name: /92\s% · modelo 1: aceptar en Especie de Animal 1/ }),
    ).toBeInTheDocument();
  });

  it('calls two values of one model its results, and no two opinions', async () => {
    const api = new RecomputeCore({ runningReads: 0, found: [RECOMPUTED_SPECIES] });
    api.core.answer('/annotation/get_next_sequence', {
      outcome: DONE,
      answer: { ...PROPOSED, proposals: [USUAL] },
    });
    arrange(api);
    const region = await screen.findByRole('region', { name: PROPOSAL_TEXTS.cardLabel });

    await recompute();

    await made();
    expect(region).toHaveTextContent(PROPOSAL_TEXTS.oneModelTitle);
    expect(region).toHaveTextContent(PROPOSAL_TEXTS.oneModelSubtitle);
    expect(region).not.toHaveTextContent(PROPOSAL_TEXTS.disagreementTitle);
  });

  it('records the acceptance of a recomputed value as her own answer', async () => {
    const api = new RecomputeCore({ runningReads: 0, found: [RECOMPUTED_SPECIES] });
    arrange(api);
    await recompute();

    await userEvent.click(
      await screen.findByRole('button', { name: /aceptar en Especie de Animal 1/ }),
    );

    await waitFor(() => {
      expect(inputs(api, '/annotation/accept_proposals')).toHaveLength(1);
    });
    expect(inputs(api, '/annotation/accept_proposals')[0]).toMatchObject({
      acceptance: {
        scope: 'OneValue',
        track: FOUND_TRACK.track,
        field: FIELD_IDS.species,
        value: RECOMPUTED_SPECIES.proposal.value,
      },
    });
  });

  it.each<[string, readonly RecomputedProposal[] | undefined, boolean, BackgroundTask[]]>([
    ['holds a recomputed proposal', [RECOMPUTED_SEX], false, []],
    ['has not listed them', undefined, false, []],
    ['runs a recompute', [], true, []],
    ['opens beside an unfinished inference task', [], false, [inferenceTask('Queued')]],
  ])('accepts one value at a time while the sequence %s', async (_, listed, runs, tasks) => {
    const api = new RecomputeCore({ runningReads: Infinity });
    api.core
      .answer('/annotation/get_next_sequence', { outcome: DONE, answer: PROPOSED })
      .answer(TASKS, { outcome: DONE, answer: tasks })
      .answer(LISTED, listed === undefined ? UNAVAILABLE : { outcome: DONE, answer: [...listed] });
    arrange(api);
    const region = await screen.findByRole('region', { name: PROPOSAL_TEXTS.cardLabel });
    await waitFor(() => {
      expect(inputs(api, '/media/get_preparation_progress')).not.toHaveLength(0);
    });
    if (runs) {
      await recompute();
    }
    await act(() => Promise.resolve());

    await userEvent.click(within(region).getByRole('button', AGREED));

    await waitFor(() => {
      expect(inputs(api, '/annotation/accept_proposals').length).toBeGreaterThan(1);
    });
    for (const sent of inputs(api, '/annotation/accept_proposals')) {
      expect(sent).toMatchObject({ acceptance: { scope: 'OneValue' } });
    }
  });

  it('accepts all that agrees at once while no inference task goes', async () => {
    const api = new RecomputeCore();
    const upload = { ...inferenceTask('Running'), task: OTHER_TASK, kind: 'Upload' as const };
    api.core
      .answer('/annotation/get_next_sequence', { outcome: DONE, answer: PROPOSED })
      .answer(TASKS, { outcome: DONE, answer: [inferenceTask('Finished'), upload] });
    arrange(api);
    const region = await screen.findByRole('region', { name: PROPOSAL_TEXTS.cardLabel });
    await waitFor(() => {
      expect(inputs(api, '/media/get_preparation_progress')).not.toHaveLength(0);
    });
    await act(() => Promise.resolve());

    await userEvent.click(within(region).getByRole('button', AGREED));

    await waitFor(() => {
      expect(inputs(api, '/annotation/accept_proposals')).not.toHaveLength(0);
    });
    expect(inputs(api, '/annotation/accept_proposals')[0]).toMatchObject({
      acceptance: { scope: 'AgreedValues' },
    });
  });

  it('shows what her run brought after she left the canvas and came back while it went', async () => {
    const api = new RecomputeCore({ runningReads: 2 });
    arrange(api);
    await recompute();
    // The opening, the request and the first look of the run have each read the tasks.
    await waitFor(() => {
      expect(inputs(api, TASKS)).toHaveLength(3);
    });

    cleanup();
    arrange(api);

    // Nothing is announced, so only the screen's own next look finds the end of the run.
    const list = await screen.findByRole(
      'list',
      { name: RECOMPUTE_TEXTS.listTitle },
      { timeout: RECOMPUTE_POLL_MS * 2 },
    );
    expect(list).toHaveTextContent(NOTE);
    expect(screen.getByRole('group', { name: 'Animal 1' })).toBeInTheDocument();
  });

  it('asks again after a refused read of a sequence that she only opened', async () => {
    const api = new RecomputeCore();
    api.core.answer(LISTED, UNAVAILABLE).answer('/annotation/get_next_sequence', {
      outcome: DONE,
      answer: { ...PROPOSED, proposals: [] },
    });
    arrange(api);
    await waitFor(() => {
      expect(inputs(api, LISTED)).not.toHaveLength(0);
    });

    api.core.answer(LISTED, { outcome: DONE, answer: [RECOMPUTED] });

    // Nothing is announced, so only the screen's own next look reads the list.
    const list = await screen.findByRole(
      'list',
      { name: RECOMPUTE_TEXTS.listTitle },
      { timeout: RECOMPUTE_POLL_MS * 2 },
    );
    expect(list).toHaveTextContent(NOTE);
  });

  it('accepts one value at a time when an inference task starts after the opening', async () => {
    const api = new RecomputeCore();
    api.core.answer('/annotation/get_next_sequence', { outcome: DONE, answer: PROPOSED });
    arrange(api);
    const region = await screen.findByRole('region', { name: PROPOSAL_TEXTS.cardLabel });
    await waitFor(() => {
      expect(inputs(api, '/media/get_preparation_progress')).not.toHaveLength(0);
    });
    await waitFor(() => {
      expect(inputs(api, LISTED)).toHaveLength(1);
    });
    api.core.answer(TASKS, { outcome: DONE, answer: [inferenceTask('Running')] });
    announce(api);
    await waitFor(() => {
      expect(inputs(api, LISTED).length).toBeGreaterThan(1);
    });
    await act(() => Promise.resolve());

    await userEvent.click(within(region).getByRole('button', AGREED));

    await waitFor(() => {
      expect(inputs(api, '/annotation/accept_proposals').length).toBeGreaterThan(1);
    });
    for (const sent of inputs(api, '/annotation/accept_proposals')) {
      expect(sent).toMatchObject({ acceptance: { scope: 'OneValue' } });
    }
  });

  it('lists the earlier results that her request read after a refused first read', async () => {
    const api = new RecomputeCore({ runningReads: Infinity });
    api.core.answer(LISTED, UNAVAILABLE);
    api.core.answer('/annotation/get_next_sequence', {
      outcome: DONE,
      answer: { ...PROPOSED, proposals: [] },
    });
    arrange(api);
    await screen.findByRole('button', TOOL);
    await waitFor(() => {
      expect(inputs(api, LISTED)).toHaveLength(1);
    });
    api.core.answer(LISTED, { outcome: DONE, answer: [RECOMPUTED] });

    await recompute();

    expect(await made()).toHaveTextContent(NOTE);
  });

  it('shows the new proposals while another run still goes', async () => {
    const api = new RecomputeCore({ runningReads: 0 });
    alongside(api, (asked) => (asked ? [{ ...inferenceTask('Running'), task: OTHER_TASK }] : []));
    arrange(api);

    await recompute();

    expect(await made()).toHaveTextContent(NOTE);
    expect(status()).toHaveTextContent(RECOMPUTE_TEXTS.found);
  });

  it('judges the run by the tasks that appeared after her request alone', async () => {
    const api = new RecomputeCore({ runningReads: 0, found: [] });
    alongside(api, () => [{ ...inferenceTask('Failed'), task: OTHER_TASK }]);
    arrange(api);

    await recompute();

    await screen.findByText(RECOMPUTE_TEXTS.nothing);
  });

  it('keeps the proposals of her earlier recompute while a new run goes', async () => {
    const api = new RecomputeCore({ runningReads: Infinity });
    api.core
      .answer(LISTED, { outcome: DONE, answer: [RECOMPUTED] })
      .answer('/annotation/get_next_sequence', {
        outcome: DONE,
        answer: { ...PROPOSED, proposals: [] },
      });
    arrange(api);
    await made();

    await recompute();

    await waitFor(() => {
      expect(status()).toHaveTextContent(RECOMPUTE_TEXTS.running);
    });
    expect(screen.getByRole('list', { name: RECOMPUTE_TEXTS.listTitle })).toBeInTheDocument();
  });

  it('keeps what a run brought when the read of the opening answers after it', async () => {
    const api = new RecomputeCore({ runningReads: 0 });
    let reads = 0;
    const core = hold(api, (path) => path === LISTED && (reads += 1) === 1);
    arrange(api);
    await recompute();
    await made();

    await core.release();

    expect(screen.getByRole('list', { name: RECOMPUTE_TEXTS.listTitle })).toBeInTheDocument();
  });

  it('keeps the proposals that the preparation brought when a run adds tracks', async () => {
    const added = { ...FOUND_TRACK, track: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f600803' };
    const found = { ...RECOMPUTED, proposal: { ...RECOMPUTED.proposal, track: added.track } };
    const api = new RecomputeCore({ runningReads: 0, found: [found] });
    const answer = api.call.bind(api);
    // The first read of the sequence has no track, and the preparation reads it again.
    vi.spyOn(api, 'call').mockImplementation(async (path, input) => {
      const result = await answer(path, input);
      if (path === '/annotation/get_next_sequence') {
        api.core.answer(path, { outcome: DONE, answer: PROPOSED });
      }
      if (path === '/annotation/list_tracks' && result.outcome === DONE) {
        return { ...result, answer: [...PROPOSED.tracks, added] };
      }
      return result;
    });
    arrange(api);
    const usual = { name: /92\s% · modelo 1: aceptar en Especie de Animal 1/ };
    await screen.findByRole('button', usual);

    await recompute();

    await made();
    expect(screen.getByRole('button', usual)).toBeInTheDocument();
  });

  it('keeps the next sequence ready when the tracks of the last one arrive late', async () => {
    const api = new RecomputeCore({ runningReads: 0 });
    arrange(api);
    const core = hold(api, (path) => path === '/annotation/list_tracks');
    await recompute();
    await waitFor(() => {
      expect(core.held()).toBe(1);
    });
    await moveOn(api, { ...NIGHT, sequence: NEXT });
    await waitFor(() => {
      expect(screen.getByRole('button', { name: TEXTS.blank })).toBeEnabled();
    });

    await core.release();

    expect(screen.getByRole('button', { name: TEXTS.blank })).toBeEnabled();
  });

  it('shows nothing of the run that she left on the next sequence', async () => {
    const api = new RecomputeCore({ runningReads: 0 });
    arrange(api);
    let asked = false;
    const core = hold(api, (path, input) => {
      asked ||= path === RECOMPUTE;
      return asked && path === LISTED && of(input) === NIGHT.sequence;
    });
    await recompute();
    await waitFor(() => {
      expect(core.held()).toBe(1);
    });

    await moveOn(api, { ...PROPOSED, sequence: NEXT, proposals: [] });

    expect(status()).toBeEmptyDOMElement();
    await made();
    await core.release();
    expect(screen.getByRole('list', { name: RECOMPUTE_TEXTS.listTitle })).toBeInTheDocument();
  });

  it('leaves the next sequence as it is when a late refusal arrives', async () => {
    const api = new RecomputeCore();
    api.core.answer(RECOMPUTE, UNAVAILABLE).answer(LISTED, { outcome: DONE, answer: [RECOMPUTED] });
    arrange(api);
    const core = hold(api, (path) => path === RECOMPUTE);
    await recompute();
    await waitFor(() => {
      expect(core.held()).toBe(1);
    });
    await userEvent.keyboard('{Escape}');
    await moveOn(api, { ...PROPOSED, sequence: NEXT, proposals: [] });
    await made();

    await core.release();

    expect(screen.getByRole('list', { name: RECOMPUTE_TEXTS.listTitle })).toBeInTheDocument();
    expect(status()).toBeEmptyDOMElement();
  });

  it('offers no recompute in a blind batch', async () => {
    const api = new RecomputeCore();
    api.core.answer('/annotation/get_next_sequence', {
      outcome: CallOutcome.Done,
      answer: { ...PROPOSED, blind: true, proposals: [] },
    });
    arrange(api);
    await screen.findByText(PROPOSAL_TEXTS.blindTitle);

    await userEvent.keyboard('r');

    expect(screen.queryByRole('button', TOOL)).toBeNull();
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(inputs(api, '/models/list_recomputed_proposals')).toEqual([]);
  });

  it('lists «R» among the keys only where she can recompute', async () => {
    const keys = async (core: LocalApi): Promise<HTMLElement> => {
      arrange(core);
      await screen.findByRole('region', { name: 'Especie' });
      await userEvent.click(screen.getByRole('button', { name: 'Atajos de teclado' }));
      return screen.findByRole('dialog', { name: 'Atajos de teclado' });
    };
    const open = await keys(proposalsCore(CONTENTS));
    expect(within(open).getByText('Recalcular las propuestas')).toBeInTheDocument();
    cleanup();

    const blind = await keys(proposalsCore(CONTENTS, { ...PROPOSED, blind: true, proposals: [] }));
    expect(within(blind).queryByText('Recalcular las propuestas')).toBeNull();
  });
});
