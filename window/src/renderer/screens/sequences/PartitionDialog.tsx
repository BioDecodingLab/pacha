/**
 * The dialog «Partir estas secuencias» (UC-52 V3): what the partition of «Lotes» can carry of the
 * list and what it cannot, before it opens.
 */

import type { ReactNode } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { useLoaded } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { FrameDialog } from '../../components/FrameDialog.tsx';
import { Glyph } from '../../components/icons.tsx';
import { screenId } from '../../shell/navigation.ts';
import { hashOf } from '../../shell/screen-route.ts';
import { handOverPartition } from '../batches/handover.ts';
import { failureText } from '../batches/calls.ts';
import { REASONS } from '../batches/review-texts.ts';
import type { Applied } from './Filters.tsx';
import type { Names } from './calls.ts';
import { LIST, PARTITION } from './texts.ts';
import {
  EMPTY_QUERY,
  filtersOf,
  partitionDraft,
  periodWords,
  type Query,
  type Schemas,
  scopeOf,
} from './view.ts';

/** What narrows the review queue when she makes review batches of its doubtful fields. */
export interface Doubt {
  readonly reason: Schemas['ReviewReason'] | undefined;
  readonly field: string | undefined;
  /** The code she searches the queue by, which no partition carries. */
  readonly code: string;
}

// The core names each filter it cannot carry. Each name has its sentence, which starts with the
// words of the filter's chip, so that she reads the value that stays behind (frame 980:188055).
function uncarriedWords(name: string, applied: readonly Applied[]): string {
  const words: Readonly<Record<string, { title: string; reason: string }>> =
    PARTITION.uncarriedNames;
  const found = words[name];
  if (found === undefined) {
    return name;
  }
  const chip = applied.find((each) => each.name === name)?.label;
  return PARTITION.uncarriedWords(chip ?? found.title, found.reason);
}

function scopeWords(query: Query, names: Names): string {
  if (query.deployments.length > 0) {
    const codes = query.deployments.map((each) => names.deployments.get(each) ?? '');
    return PARTITION.deployments(codes.join(', '));
  }
  if (query.stations.length === 0) {
    return PARTITION.wholeSurvey;
  }
  const codes = query.stations.map((station) => names.stations.get(station) ?? '');
  return PARTITION.stations(codes.join(', '));
}

/**
 * Draws the dialog.
 *
 * @param props - The coordinator, the list, the chips of the tab she came from, the names, the
 *   doubt when she cuts doubtful fields and what to do when she closes it.
 * @returns The dialog.
 */
export function PartitionDialog({
  coordinator,
  query,
  applied,
  names,
  doubt,
  onClose,
}: {
  readonly coordinator: PersonId;
  readonly query: Query;
  readonly applied: readonly Applied[];
  readonly names: Names;
  readonly doubt: Doubt | undefined;
  readonly onClose: () => void;
}): ReactNode {
  const api = useLocalApi();
  const review = doubt !== undefined;
  const uncarried = useLoaded(
    async () => {
      // A review partition starts from the queue, where the list's filters play no part.
      const asked = doubt === undefined ? query : { ...EMPTY_QUERY, code: doubt.code };
      const result = await api.call('/annotation/list_uncarried_filters', {
        coordinator,
        scope: scopeOf(query),
        filters: filtersOf(asked),
        partition_kind: review ? 'ReviewBatches' : 'AnnotationBatches',
      });
      return result.outcome === CallOutcome.Done
        ? { kind: 'ready', value: result.answer }
        : { kind: 'failed', message: failureText(result) };
    },
    JSON.stringify([query, doubt]),
  );
  const days = periodWords(query.from, query.to);
  const chosen = scopeWords(query, names);
  const scope = days === '' ? chosen : PARTITION.withPeriod(chosen, days);
  // Until the core answers, the screen says neither what passes nor what stays behind.
  const unsettled = uncarried.kind === 'failed' ? PARTITION.unknown : LIST.loading;
  const listed =
    uncarried.kind === 'ready'
      ? applied.filter((each) => !uncarried.value.includes(each.name)).map((each) => each.label)
      : undefined;
  const carried = review
    ? [doubt.reason && REASONS[doubt.reason], doubt.field && names.fields.get(doubt.field)].filter(
        (each) => each !== undefined,
      )
    : listed;
  let passed: string = unsettled;
  if (carried !== undefined) {
    passed = carried.length === 0 ? PARTITION.nothing : carried.join(' · ');
  }
  let behind: string = unsettled;
  if (uncarried.kind === 'ready') {
    behind =
      uncarried.value.length === 0
        ? PARTITION.everything
        : uncarried.value.map((name) => uncarriedWords(name, applied)).join(' ');
  }
  return (
    <FrameDialog
      onClose={onClose}
      title={review ? PARTITION.reviewTitle : PARTITION.title}
      description={PARTITION.description}
      icon={<Glyph name="scissors" />}
      iconTone="green"
    >
      {uncarried.kind === 'failed' ? <p role="alert">{uncarried.message}</p> : null}
      <dl className="seq-pairs">
        <dt>{PARTITION.scope}</dt>
        <dd>{scope}</dd>
        <dt>{PARTITION.carried}</dt>
        <dd>{passed}</dd>
        <dt>{PARTITION.uncarried}</dt>
        <dd>{behind}</dd>
      </dl>
      <p className="seq-note">{review ? PARTITION.reviewNote : PARTITION.note}</p>
      <div className="seq-dialog-actions">
        <Button variant={ButtonVariant.Soft} icon={<Glyph name="arrow-left" />} onClick={onClose}>
          {PARTITION.back}
        </Button>
        <Button
          variant={ButtonVariant.Primary}
          icon={<Glyph name="scissors" />}
          disabled={uncarried.kind !== 'ready'}
          onClick={() => {
            handOverPartition(partitionDraft(query, doubt));
            window.location.hash = hashOf(screenId('lotes'));
          }}
        >
          {PARTITION.open}
        </Button>
      </div>
    </FrameDialog>
  );
}
