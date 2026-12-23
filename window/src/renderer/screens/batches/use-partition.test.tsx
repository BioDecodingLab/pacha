/**
 * The order of the partition's calls when one request replaces another before the core has
 * answered. The screen's sentence always passes through an incomplete state between two
 * levels, so these rules are tested on the hook, which must hold them for any caller.
 */

import { act, renderHook, waitFor } from '@testing-library/react';
import type { ReactNode } from 'react';
import { describe, expect, it } from 'vitest';

import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import { FakeLocalApi } from '../../api/fake-local-api.ts';
import {
  CallOutcome,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import { COORDINATOR, DRAFT, partitionApi, PROPOSAL, refused } from './fixtures.ts';
import { type PartitionRequest, requestOf, ScopeChoice } from './partition-view.ts';
import { type LockTiming, usePartition } from './use-partition.ts';

const QUIET: LockTiming = { heartbeatMs: 600_000, clock: () => 0 };
const STATIONS = must(requestOf(DRAFT));
const SURVEY = must(requestOf({ ...DRAFT, choice: ScopeChoice.Survey }));

function must(request: PartitionRequest | undefined): PartitionRequest {
  if (request === undefined) {
    throw new Error('the sentence of the fixtures is not whole');
  }
  return request;
}

// A core whose answers of one operation wait until the test lets each go, oldest first.
class Stepped extends FakeLocalApi {
  readonly inner = partitionApi();
  readonly waiting: (() => void)[] = [];
  readonly #path: OperationPath;

  constructor(path: OperationPath) {
    super();
    this.#path = path;
  }

  override async call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    const answer = this.inner.call(path, input);
    if (path === this.#path) {
      await new Promise<void>((resolve) => {
        this.waiting.push(resolve);
      });
    }
    // The core parses each reply, so no two answers are the same object.
    return structuredClone(await answer);
  }

  async release(): Promise<void> {
    await waitFor(() => {
      expect(this.waiting.length).toBeGreaterThan(0);
    });
    await act(async () => {
      this.waiting.shift()?.();
      await Promise.resolve();
    });
  }
}

function hook(api: FakeLocalApi, request: PartitionRequest, timing: LockTiming = QUIET) {
  return renderHook(
    ({ wanted }: { wanted: PartitionRequest }) => usePartition(COORDINATOR, wanted, timing),
    {
      initialProps: { wanted: request },
      wrapper: ({ children }: { children: ReactNode }) => (
        <LocalApiProvider api={api}>{children}</LocalApiProvider>
      ),
    },
  );
}

const inputs = (api: FakeLocalApi, path: OperationPath): { lock: string }[] =>
  api.calls.filter((call) => call.path === path).map((call) => call.input as { lock: string });

describe('a request that replaces another', () => {
  it('releases the old lock and takes a new one for another level', async () => {
    const api = partitionApi();
    const { result, rerender } = hook(api, STATIONS);
    await waitFor(() => {
      expect(result.current.state.kind).toBe('proposed');
    });

    rerender({ wanted: SURVEY });
    await waitFor(() => {
      expect(inputs(api, '/annotation/lock_partition')).toHaveLength(2);
    });

    const [first, second] = inputs(api, '/annotation/lock_partition');
    expect(second?.lock).not.toBe(first?.lock);
    expect(inputs(api, '/annotation/abandon_partition')).toEqual([
      { coordinator: COORDINATOR, lock: first?.lock },
    ]);
  });

  it('says nothing of the lapsed lock once she changed the sentence meanwhile', async () => {
    const api = new Stepped('/annotation/get_partition_proposal');
    api.inner.answer('/annotation/accept_partition', refused(409, 'PartitionLockLapsed'));
    const { result, rerender } = hook(api, STATIONS);
    await api.release();
    await waitFor(() => {
      expect(result.current.state.kind).toBe('proposed');
    });
    // The acceptance lasts until PACHA has proposed again, which the core holds back.
    act(() => {
      void result.current.accept();
    });
    await waitFor(() => {
      expect(api.waiting).toHaveLength(1);
    });

    rerender({ wanted: SURVEY });
    await api.release();
    await api.release();

    await waitFor(() => {
      expect(result.current.state).toMatchObject({ kind: 'proposed', request: SURVEY });
    });
    expect(result.current.notice).toBeUndefined();
  });

  it('drops the change of a proposal that the new sentence replaced', async () => {
    const api = new Stepped('/annotation/get_adjusted_proposal');
    api.inner.answer('/annotation/get_adjusted_proposal', {
      outcome: CallOutcome.Done,
      answer: { ...PROPOSAL, batches: [] },
    });
    const { result, rerender } = hook(api, STATIONS);
    await waitFor(() => {
      expect(result.current.state.kind).toBe('proposed');
    });
    let adjusted: Promise<unknown> = Promise.resolve();
    act(() => {
      adjusted = result.current.adjust({
        kind: 'Merge',
        batches: [],
        sequences: [],
        difficulty: null,
        warning_confirmed: false,
      });
    });

    await waitFor(() => {
      expect(api.waiting).toHaveLength(1);
    });
    rerender({ wanted: SURVEY });
    await api.release();
    await act(async () => {
      await adjusted;
    });
    await expect(adjusted).resolves.toBe('failed');
    await waitFor(() => {
      expect(result.current.state).toMatchObject({ kind: 'proposed', request: SURVEY });
    });

    expect(result.current.state).toMatchObject({ proposal: { batches: PROPOSAL.batches } });
  });

  it('sends no acceptance that waited while the sentence changed', async () => {
    const api = new Stepped('/annotation/get_adjusted_proposal');
    const { result, rerender } = hook(api, STATIONS);
    await waitFor(() => {
      expect(result.current.state.kind).toBe('proposed');
    });
    // The acceptance waits in the queue behind a change that the core holds back.
    act(() => {
      void result.current.adjust({
        kind: 'Merge',
        batches: [],
        sequences: [],
        difficulty: null,
        warning_confirmed: false,
      });
      void result.current.accept();
    });
    await waitFor(() => {
      expect(api.waiting).toHaveLength(1);
    });

    rerender({ wanted: SURVEY });
    await api.release();
    await waitFor(() => {
      expect(result.current.state).toMatchObject({ kind: 'proposed', request: SURVEY });
    });

    expect(inputs(api.inner, '/annotation/accept_partition')).toEqual([]);
  });

  it('takes a new lock for a sentence that changed after the old one lapsed', async () => {
    const api = partitionApi();
    let now = 0;
    const { result, rerender } = hook(api, STATIONS, { heartbeatMs: 600_000, clock: () => now });
    await waitFor(() => {
      expect(result.current.state.kind).toBe('proposed');
    });

    now = 11 * 60_000;
    rerender({ wanted: { ...STATIONS, batch_size: 20 } });
    await waitFor(() => {
      expect(inputs(api, '/annotation/lock_partition')).toHaveLength(2);
    });

    const [first, second] = inputs(api, '/annotation/lock_partition');
    expect(second?.lock).not.toBe(first?.lock);
  });

  it('compares with the proposal of the core and says that her merge was lost', async () => {
    const api = partitionApi();
    api.answer('/annotation/get_adjusted_proposal', {
      outcome: CallOutcome.Done,
      answer: { ...PROPOSAL, batches: PROPOSAL.batches.slice(0, 1) },
    });
    let now = 0;
    const { result } = hook(api, STATIONS, { heartbeatMs: 600_000, clock: () => now });
    await waitFor(() => {
      expect(result.current.state.kind).toBe('proposed');
    });
    await act(async () => {
      await result.current.adjust({
        kind: 'Merge',
        batches: [],
        sequences: [],
        difficulty: null,
        warning_confirmed: false,
      });
    });

    now = 11 * 60_000;
    await act(async () => {
      await result.current.accept();
    });

    expect(result.current.notice).toMatchObject({
      kind: 'proposed-again',
      change: { same: true },
      lostChanges: true,
    });
  });
});
