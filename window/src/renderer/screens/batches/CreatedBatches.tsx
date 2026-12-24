/**
 * The batches that the acceptance created, each with its code, its figures and, on request, the
 * sequences that still wait and who holds it (UC-06 main.4).
 */

import { Dialog } from 'radix-ui';
import { type ReactNode, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { CallOutcome, type LocalApi } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { type Loaded, useLoaded } from '../../api/loaded.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { type DataColumn, DataTable } from '../../components/DataTable.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import type { components } from '../../../shared/api/schema.ts';
import { failureText } from './calls.ts';
import {
  difficultyOf,
  difficultyWords,
  minutesOf,
  NO_FILTERS,
  percent,
  periodLabel,
} from './partition-view.ts';
import { fieldLine, reasonLine } from './review-view.ts';
import { CREATED, listWords, sequencesCount, TABLE } from './texts.ts';

type Schemas = components['schemas'];

/** What the page shows and where it leads. */
export interface CreatedBatchesProps {
  readonly coordinator: PersonId;
  readonly result: Schemas['BatchChangeResult'];
  readonly batches: readonly Schemas['BatchSummary'][];
  /** The names of the surveys, fields, cameras and people, by identifier. */
  readonly surveys: ReadonlyMap<string, string>;
  readonly fields: ReadonlyMap<string, string>;
  readonly cameras: ReadonlyMap<string, string>;
  readonly people: ReadonlyMap<string, string>;
  readonly onAgain: () => void;
  readonly onDone: () => void;
}

function named(names: ReadonlyMap<string, string>, id: string): string {
  return names.get(id) ?? id.slice(0, 8);
}

interface Waiting {
  readonly sequences: readonly Schemas['WaitingSequence'][];
  readonly codes: ReadonlyMap<string, string>;
}

// The sequences that wait, with the codes that the listing of UC-09 gives them.
async function readWaiting(
  api: LocalApi,
  coordinator: PersonId,
  batch: Schemas['BatchSummary'],
): Promise<Loaded<Waiting>> {
  const [waiting, listed] = await Promise.all([
    api.call('/annotation/list_waiting_sequences', { coordinator, batch: batch.batch }),
    api.call('/annotation/get_sequence_listing', {
      coordinator,
      order: 'CameraOrder',
      filters: {
        answered_by: null,
        batch: batch.batch,
        card: null,
        code: null,
        where: null,
        partition_filters: NO_FILTERS,
      },
      scope: {
        surveys: [batch.survey],
        stations: [],
        deployments: [],
        period_start: null,
        period_end: null,
        prioritised_set: null,
      },
    }),
  ]);
  if (waiting.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failureText(waiting) };
  }
  const lines = listed.outcome === CallOutcome.Done ? listed.answer.lines : [];
  return {
    kind: 'ready',
    value: {
      sequences: waiting.answer,
      codes: new Map(lines.map((line) => [line.sequence, line.code])),
    },
  };
}

// The codes of the sequences that wait for each field, in the order of the batch's fields.
function byField(
  batch: Schemas['BatchSummary'],
  waiting: Waiting,
): readonly { readonly field: string; readonly codes: readonly string[] }[] {
  return batch.fields
    .map((field) => ({
      field,
      codes: waiting.sequences
        .filter((item) => item.waiting_fields.includes(field))
        .map((item) => waiting.codes.get(item.sequence) ?? item.sequence.slice(0, 8)),
    }))
    .filter((group) => group.codes.length > 0);
}

/**
 * Draws the sequences of a batch that still wait, by field, and who holds it.
 *
 * @param props - The coordinator, the batch, the names and the dismissal.
 * @returns The open dialog.
 */
export function WaitingDialog({
  coordinator,
  batch,
  fields,
  people,
  onClose,
}: Pick<CreatedBatchesProps, 'coordinator' | 'fields' | 'people'> & {
  readonly batch: Schemas['BatchSummary'];
  readonly onClose: () => void;
}): ReactNode {
  const api = useLocalApi();
  const waiting = useLoaded(() => readWaiting(api, coordinator, batch), batch.batch);
  const holders = listWords(batch.holders.map((holder) => named(people, holder)));
  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open) {
          onClose();
        }
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-veil">
          <Dialog.Content className="dialog dialog--plain held-dialog">
            <div className="dialog__head">
              <span className="dialog__icon" aria-hidden="true">
                <Glyph name="stack" />
              </span>
              <div className="dialog__texts">
                <Dialog.Title className="dialog__title">
                  {CREATED.waitingTitle(batch.code)}
                </Dialog.Title>
                <Dialog.Description className="dialog__description">
                  {CREATED.holders(holders)}
                </Dialog.Description>
              </div>
              <Dialog.Close className="dialog__close" aria-label={CREATED.close}>
                <Glyph name="close" />
              </Dialog.Close>
            </div>
            {waiting.kind === 'loading' ? <p role="status">{CREATED.reading}</p> : null}
            {waiting.kind === 'failed' ? <p role="alert">{waiting.message}</p> : null}
            {waiting.kind !== 'ready' ? null : waiting.value.sequences.length === 0 ? (
              <p>{CREATED.nothingWaiting}</p>
            ) : (
              <ul className="waiting-list">
                {byField(batch, waiting.value).map((group) => (
                  <li key={group.field}>
                    <strong>
                      {CREATED.waitingField(named(fields, group.field), group.codes.length)}
                    </strong>
                    <span>{group.codes.join(', ')}</span>
                  </li>
                ))}
              </ul>
            )}
          </Dialog.Content>
        </Dialog.Overlay>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

function columnsOf(
  props: CreatedBatchesProps,
  onWaiting: (batch: Schemas['BatchSummary']) => void,
): readonly DataColumn<Schemas['BatchSummary']>[] {
  const { surveys, fields, cameras } = props;
  const stacked = (main: ReactNode, ...rest: readonly ReactNode[]): ReactNode => (
    <span className="proposal-stack">
      <span className="data-cell__main">{main}</span>
      {rest.map((line, index) => (
        <span key={index} className="data-cell__sub">
          {line}
        </span>
      ))}
    </span>
  );
  // Six columns, since the eight figures of main.4 do not fit side by side in the medium
  // layout (D-403): the priority goes under the difficulty, and the button under the progress.
  return [
    {
      key: 'code',
      header: CREATED.code,
      width: 210,
      render: (batch) => stacked(batch.code, named(surveys, batch.survey)),
    },
    {
      key: 'card',
      header: CREATED.card,
      width: 150,
      render: (batch) =>
        stacked(
          batch.kind === 'Review'
            ? (batch.species_group ?? surveys.get(batch.survey) ?? TABLE.noCard)
            : (batch.card_or_station ?? TABLE.noCard),
          TABLE.camera(batch.cameras.map((id) => named(cameras, id)).join(', ')),
        ),
    },
    {
      key: 'period',
      header: CREATED.period,
      width: 130,
      render: (batch) => stacked(periodLabel(batch.period), sequencesCount(batch.sequences)),
    },
    {
      key: 'asks',
      header: CREATED.asks,
      width: 170,
      // A review batch asks doubtful fields, which main.4 lists by field and by reason.
      render: (batch) =>
        batch.kind === 'Review'
          ? stacked(fieldLine(batch, fields), reasonLine(batch))
          : stacked(
              batch.fields.map((id) => named(fields, id)).join(', '),
              batch.carries_proposals ? CREATED.carries : CREATED.carriesNone,
            ),
    },
    {
      key: 'difficulty',
      header: CREATED.difficulty,
      width: 180,
      render: (batch) =>
        stacked(
          `${percent(batch.night_share)} · ${difficultyOf(batch.difficulty).name}`,
          difficultyWords(batch),
          batch.priority === null ? CREATED.noPriority : TABLE.rank(batch.priority),
        ),
    },
    {
      key: 'progress',
      header: CREATED.progress,
      width: 220,
      render: (batch) =>
        stacked(
          CREATED.complete(percent(batch.share_complete)),
          ...batch.progress.map((figure) =>
            CREATED.final(named(fields, figure.field), figure.final, figure.asked),
          ),
          CREATED.needed(batch.answers_still_needed, minutesOf(batch.expected_minutes)),
          <Button
            variant={ButtonVariant.Text}
            aria-label={CREATED.seeWaitingOf(batch.code)}
            onClick={() => {
              onWaiting(batch);
            }}
          >
            {CREATED.seeWaiting}
          </Button>,
        ),
    },
  ];
}

/**
 * Draws the created batches, and the warning when another coordinator's records reached the
 * store first and they do not count.
 *
 * @param props - The result of the acceptance, its batches, the names and the ways on.
 * @returns The page.
 */
export function CreatedBatches(props: CreatedBatchesProps): ReactNode {
  const { result, batches, onAgain, onDone } = props;
  const [waiting, setWaiting] = useState<Schemas['BatchSummary']>();
  return (
    <>
      <PageHeader
        title={result.counted ? CREATED.title(batches.length) : CREATED.notCountedTitle}
        {...(result.counted ? { description: CREATED.subtitle } : {})}
      />
      {result.counted ? null : (
        <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />} role="alert">
          {CREATED.notCounted}
          {result.earlier_act === null ? null : ` ${CREATED.earlier(result.earlier_act)}`}
        </Banner>
      )}
      <div className="created-batches">
        <DataTable
          title={CREATED.list}
          columns={columnsOf(props, setWaiting)}
          rows={batches}
          rowKey={(batch) => batch.batch}
        />
      </div>
      <div className="batches-footer">
        <span />
        <Button variant={ButtonVariant.Soft} onClick={onAgain}>
          {CREATED.again}
        </Button>
        <Button
          variant={ButtonVariant.Primary}
          icon={<Glyph name="check-circle" />}
          onClick={onDone}
        >
          {CREATED.done}
        </Button>
      </div>
      {waiting === undefined ? null : (
        <WaitingDialog
          coordinator={props.coordinator}
          batch={waiting}
          fields={props.fields}
          people={props.people}
          onClose={() => {
            setWaiting(undefined);
          }}
        />
      )}
    </>
  );
}
