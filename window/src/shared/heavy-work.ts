/**
 * The one rule for when heavy work runs, during which PACHA keeps the computer awake (S8 of
 * D-1061).
 *
 * The pill of the top bar applies it while the window is open, and the main process applies it
 * while the window is closed (D-1060), so both keep the computer awake for the same work.
 */

import type { components } from './api/schema.ts';

/** One task of the background work, as the core gives it (UC-50 main.2). */
export type BackgroundTask = components['schemas']['BackgroundTask'];

// The long runs that hold the processor or the graphics card (HeavyTaskKind of the contract).
const HEAVY_KINDS: ReadonlySet<BackgroundTask['kind']> = new Set([
  'Training',
  'Evaluation',
  'Inference',
]);

/**
 * Tells whether heavy work runs.
 *
 * @param tasks - The whole list of one person.
 * @returns True while a training, an evaluation or an inference of hers runs or stops.
 */
export function heavyWorkRuns(tasks: readonly BackgroundTask[]): boolean {
  return tasks.some(
    (task) =>
      HEAVY_KINDS.has(task.kind) &&
      (task.state === 'Running' || task.state === 'Stopping') &&
      // A task behind another person's waits for her turn, so this list says nothing of it.
      !task.waits_for_other_person,
  );
}
