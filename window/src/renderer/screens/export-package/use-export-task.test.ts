/**
 * Unit tests of how the export screen finds its own task among the background work.
 */

import { describe, expect, it } from 'vitest';

import { exportTask } from './fixtures.ts';
import { exportTasksOf, newExportTask } from './use-export-task.ts';

const OLD = exportTask('aaaaaaaa-0000-4000-8000-000000000001', 'Finished');
const NEW = exportTask('aaaaaaaa-0000-4000-8000-000000000002', 'Running');
const IMPORT = {
  ...exportTask('aaaaaaaa-0000-4000-8000-000000000003', 'Running'),
  kind: 'Import' as const,
};

describe('exportTasksOf', () => {
  it('lists the identifiers of the export tasks and none of the other kinds', () => {
    expect(exportTasksOf([OLD, IMPORT, NEW])).toEqual(new Set([OLD.task, NEW.task]));
  });
});

describe('newExportTask', () => {
  it('finds the export task that the list did not hold before', () => {
    expect(newExportTask([OLD, NEW], new Set([OLD.task]))).toBe(NEW);
  });

  it('finds nothing while the only export task is one of the known', () => {
    expect(newExportTask([OLD], new Set([OLD.task]))).toBeUndefined();
  });

  it('ignores a new task of another kind', () => {
    expect(newExportTask([IMPORT], new Set())).toBeUndefined();
  });

  it('finds nothing in an empty list', () => {
    expect(newExportTask([], new Set())).toBeUndefined();
  });
});
