/**
 * The pure rules of the recompute: what her settings send, what the card adds and what the tasks
 * say of the run (UC-02 V16).
 */

import { describe, expect, it } from 'vitest';

import { inferenceTask, NIGHT, RECOMPUTED } from './recompute-fixtures.ts';
import {
  noteOf,
  progressOf,
  type RecomputedProposal,
  settingsOf,
  thresholdLabel,
  USUAL_POSITION,
  withRecomputed,
} from './recompute.ts';
import { TRACKS } from './fixtures.ts';
import type { SequenceToAnswer } from './sequence-view.ts';

const ANIMAL: SequenceToAnswer = { ...NIGHT, tracks: [...TRACKS] };

const again = (probability: number, threshold: number): RecomputedProposal => ({
  ...RECOMPUTED,
  proposal: { ...RECOMPUTED.proposal, probability },
  detection_threshold: threshold,
});

describe('the settings of a recompute', () => {
  it('sends nothing while both controls are as usual, since the run would repeat the result', () => {
    expect(settingsOf(USUAL_POSITION, false)).toBeUndefined();
  });

  it('keeps the detector’s own threshold when she only asks for the brighter copy', () => {
    expect(settingsOf(USUAL_POSITION, true)).toEqual({
      detection_threshold: null,
      brighter_copy: true,
    });
  });

  it('sends the threshold that she lowered, with or without the brighter copy', () => {
    expect(settingsOf(USUAL_POSITION - 0.01, false)).toEqual({
      detection_threshold: USUAL_POSITION - 0.01,
      brighter_copy: false,
    });
    expect(settingsOf(0.1, true)).toEqual({ detection_threshold: 0.1, brighter_copy: true });
  });

  it('names the usual threshold in words and a lowered one with a decimal comma', () => {
    expect(thresholdLabel(USUAL_POSITION)).toBe('el de siempre');
    expect(thresholdLabel(0.1)).toBe('0,10');
  });
});

describe('the recomputed proposals on a sequence', () => {
  it('adds a new value to the proposals and lists it with how it was made', () => {
    const added = withRecomputed(ANIMAL, [RECOMPUTED]);

    expect(added.sequence.proposals).toEqual([RECOMPUTED.proposal]);
    expect(added.made).toEqual([RECOMPUTED]);
    expect(noteOf(RECOMPUTED)).toBe('Recalculada: umbral 0,10, copia con más brillo');
  });

  it('names the media as taken when the brighter copy was not used', () => {
    expect(noteOf({ ...RECOMPUTED, input: 'AsTaken' })).toBe(
      'Recalculada: umbral 0,10, imagen guardada',
    );
  });

  it('lists a value that a usual proposal names, and leaves the usual one alone', () => {
    const usual = { ...ANIMAL, proposals: [{ ...RECOMPUTED.proposal, probability: 0.3 }] };

    const added = withRecomputed(usual, [RECOMPUTED]);

    expect(added.sequence).toBe(usual);
    expect(added.made).toEqual([RECOMPUTED]);
  });

  it('leaves out an animal that the sequence does not hold', () => {
    const added = withRecomputed(NIGHT, [RECOMPUTED]);

    expect(added.sequence).toBe(NIGHT);
    expect(added.made).toEqual([]);
  });

  it('lists each result that reads differently, and one of two that read the same', () => {
    const first = again(0.9, 0.15);
    const otherChance = again(0.4, 0.15);
    const otherThreshold = again(0.4, 0.05);
    const otherValue = { ...first, proposal: { ...first.proposal, value: 'another' } };
    const different = [first, otherChance, otherThreshold, otherValue];

    const added = withRecomputed(ANIMAL, [...different, { ...first }]);

    expect(added.made).toEqual(different);
  });
});

describe('the run that she asked for', () => {
  const before = new Set<string>();

  it('runs while a new inference task is still to end', () => {
    expect(progressOf(before, [inferenceTask('Running')])).toBe('running');
    expect(progressOf(before, [inferenceTask('Queued')])).toBe('running');
  });

  it('ends once the new task finishes, and fails when the task ends badly', () => {
    expect(progressOf(before, [inferenceTask('Finished')])).toBe('ended');
    for (const state of ['Failed', 'Interrupted', 'Cancelled'] as const) {
      expect(progressOf(before, [inferenceTask(state)])).toBe('failed');
    }
  });

  it('waits for every new task, and fails when one of them ends badly', () => {
    const second = { ...inferenceTask('Finished'), task: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f600603' };

    expect(progressOf(before, [inferenceTask('Running'), second])).toBe('running');
    expect(progressOf(before, [inferenceTask('Failed'), second])).toBe('failed');
  });

  it('ignores the tasks that the list held before her request, and other kinds of task', () => {
    const old = inferenceTask('Running');

    expect(progressOf(new Set([old.task]), [old])).toBe('ended');
    expect(progressOf(before, [{ ...old, kind: 'Upload' }])).toBe('ended');
  });
});
