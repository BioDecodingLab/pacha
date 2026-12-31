/**
 * A card that nobody will annotate, read with the models' proposals alone (UC-14 V13).
 *
 * While the run of the models goes on, the view follows it and offers to cancel it, as frame
 * 886:116242 draws it (D-1117). Once the run ends, the view lists the proposals, labelled as the
 * models' alone, and names the models that made them (D-833, D-851).
 */

import { type ReactNode, useState } from 'react';

import { ShellList } from '../../../shared/api/shell-lists.ts';
import type { components } from '../../../shared/api/schema.ts';
import { useLoaded } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { useListChanges, useLocalApi } from '../../api/LocalApiContext.tsx';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { DataTable } from '../../components/DataTable.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TileTone } from '../../components/IconTile.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { shareLabel } from './format.ts';
import { AGAIN, MODELS_ONLY, RESULT } from './texts.ts';

type Schemas = components['schemas'];
type TaskState = Schemas['TaskState'];
type Label = Schemas['SequenceLabel'];

// A run in any other state still waits, runs or stops, so its proposals are not all written.
const ENDED: ReadonlySet<TaskState> = new Set(['Finished', 'Failed', 'Interrupted', 'Cancelled']);

/** What the view needs. */
export interface ModelsOnlyProps {
  /** The person who reads the card. */
  readonly person: string;
  /** The card's name. */
  readonly card: string;
  /** What the import created, which names the run of the models and the card. */
  readonly result: Schemas['CardImportResult'];
  /** Called when she returns to the result of the import. */
  readonly onBack: () => void;
}

/**
 * Draws the card as the models alone read it.
 *
 * @param props - The person, the card, the import's result and the way back.
 * @returns The run while it goes on, and its proposals once it ends.
 */
export function ModelsOnly({ person, card, result, onBack }: ModelsOnlyProps): ReactNode {
  const api = useLocalApi();
  const [revision, setRevision] = useState(0);
  const [problem, setProblem] = useState<string | undefined>(undefined);
  const { task, models, sequence_count: sequences } = result.classification;
  // The core announces each change of a task, so the view reads the run's state only then
  // (D-1059).
  useListChanges(ShellList.BackgroundTasks, () => {
    setRevision((now) => now + 1);
  });
  const state = useLoaded<TaskState>(
    async () => {
      const read = await api.call('/desktop_shell/get_background_task', { member: person, task });
      if (read.outcome === CallOutcome.Done) {
        return { kind: 'ready', value: read.answer.state };
      }
      // Only a run that ended can be dismissed from the list, so a task that the list no longer
      // holds is over (UC-50).
      return read.outcome === CallOutcome.Refused && read.refusal.status === 404
        ? { kind: 'ready', value: 'Finished' }
        : { kind: 'failed', message: MODELS_ONLY.unreadTask };
    },
    `${task}:${String(revision)}`,
  );
  const names = models.map((model) => model.name);

  async function cancel(): Promise<void> {
    setProblem(undefined);
    const done = await api.call('/desktop_shell/cancel_task', { member: person, task });
    if (done.outcome !== CallOutcome.Done) {
      setProblem(MODELS_ONLY.cancelFailed);
    }
  }

  return (
    <>
      <PageHeader
        title={RESULT.title(card)}
        description={MODELS_ONLY.subtitle}
        actions={
          <Button variant={ButtonVariant.Soft} onClick={onBack}>
            {MODELS_ONLY.back}
          </Button>
        }
      />
      {problem === undefined ? null : (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
          {problem}
        </Banner>
      )}
      {state.kind === 'failed' ? (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
          {state.message}
        </Banner>
      ) : null}
      {state.kind !== 'ready' ? null : ENDED.has(state.value) ? (
        <Proposals person={person} result={result} state={state.value} models={names} />
      ) : (
        <div className="import-result">
          <section className="import-card" aria-label={MODELS_ONLY.running}>
            <CardHeader
              title={MODELS_ONLY.running}
              subtitle={MODELS_ONLY.runningSubtitle}
              icon={<Glyph name="cpu" />}
              iconTone={TileTone.Warning}
            />
            <p className="import-card__text">{MODELS_ONLY.runningText(names, sequences)}</p>
            <ModelNames models={models} />
            <div className="import-actions">
              <Button
                variant={ButtonVariant.Text}
                disabled={state.value === 'Stopping'}
                onClick={() => {
                  void cancel();
                }}
              >
                {MODELS_ONLY.cancel}
              </Button>
            </div>
          </section>
          <section className="import-card" aria-label={MODELS_ONLY.later}>
            <CardHeader
              title={MODELS_ONLY.later}
              icon={<Glyph name="chart-bar" />}
              iconTone={TileTone.Warning}
            />
            <p className="import-card__text">{MODELS_ONLY.laterText}</p>
            <Banner tone={BannerTone.Warning} icon={<Glyph name="info" />}>
              {MODELS_ONLY.laterWarning}
            </Banner>
          </section>
        </div>
      )}
    </>
  );
}

// Marks a public model that nobody tried on the organisation's photos, as the result does.
function ModelNames({ models }: { readonly models: readonly Schemas['ModelInUse'][] }): ReactNode {
  return models.some((model) => model.untested) ? (
    <>
      <ul className="import-models">
        {models.map((model) => (
          <li key={model.job} className="import-models__model">
            <span className="import-models__name">{model.name}</span>
            {model.untested ? <Badge tone={BadgeTone.Error}>{RESULT.untested}</Badge> : null}
          </li>
        ))}
      </ul>
      <p className="import-card__note">{RESULT.untestedNote}</p>
    </>
  ) : null;
}

interface ProposalsProps {
  readonly person: string;
  readonly result: Schemas['CardImportResult'];
  // How the run ended.
  readonly state: TaskState;
  // The names of the models.
  readonly models: readonly string[];
}

// Reads the proposals once the run ended and draws them with the method that made them.
function Proposals({ person, result, state, models }: ProposalsProps): ReactNode {
  const api = useLocalApi();
  const loaded = useLoaded<Schemas['CardModelResult']>(async () => {
    const read = await api.call('/models/get_card_model_result', {
      member: person,
      card: result.card,
    });
    return read.outcome === CallOutcome.Done
      ? { kind: 'ready', value: read.answer }
      : { kind: 'failed', message: MODELS_ONLY.unread };
  }, `${result.card}:${state}`);

  if (loaded.kind === 'loading') {
    return null;
  }
  if (loaded.kind === 'failed') {
    return (
      <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
        {loaded.message}
      </Banner>
    );
  }
  const { labelled_sequences: counted, listed_apart: apart } = loaded.value;
  const { detector_found_nothing: empty, without_result: without } = loaded.value;
  // One sequence keeps one number across the four lists, so she can tell them apart.
  const numbers = new Map(
    [...new Set([...counted, ...apart].map((label) => label.sequence).concat(empty, without))].map(
      (sequence, index) => [sequence, index + 1],
    ),
  );
  const link = (sequence: string): ReactNode => (
    <a
      className="import-link"
      href={`#/secuencias/${sequence}`}
      aria-label={MODELS_ONLY.open(numbers.get(sequence) ?? 0)}
    >
      {AGAIN.sequence(numbers.get(sequence) ?? 0)}
    </a>
  );
  const nameOf = (model: string): string =>
    result.classification.models.find((each) => each.model === model)?.name ??
    MODELS_ONLY.unknownModel;
  const table = (title: string, rows: readonly Label[], none: string): ReactNode =>
    rows.length === 0 ? (
      <p className="import-card__text">{none}</p>
    ) : (
      <DataTable<Label>
        title={title}
        rows={rows}
        rowKey={(label) => `${label.sequence}:${label.model}:${label.scientific_name}`}
        columns={[
          {
            key: 'sequence',
            header: MODELS_ONLY.sequence,
            width: 140,
            render: (label) => link(label.sequence),
          },
          {
            key: 'species',
            header: MODELS_ONLY.species,
            width: 220,
            render: (label) => <i>{label.scientific_name}</i>,
          },
          {
            key: 'model',
            header: MODELS_ONLY.model,
            width: 200,
            render: (label) => nameOf(label.model),
          },
          {
            key: 'probability',
            header: MODELS_ONLY.probability,
            width: 100,
            render: (label) => shareLabel(label.probability),
          },
        ]}
      />
    );
  const links = (title: string, text: string, rows: readonly string[]): ReactNode =>
    rows.length === 0 ? null : (
      <section className="import-card" aria-label={title}>
        <CardHeader title={title} icon={<Glyph name="info" />} iconTone={TileTone.Warning} />
        <p className="import-card__text">{text}</p>
        <ul className="import-sequences">
          {rows.map((sequence) => (
            <li key={sequence}>{link(sequence)}</li>
          ))}
        </ul>
      </section>
    );
  return (
    <>
      <p className="import-card__text">
        <Badge tone={BadgeTone.Info}>{MODELS_ONLY.level}</Badge>{' '}
        {/* A run that wrote no label has no label whose method to name. */}
        {counted.length + apart.length > 0 ? MODELS_ONLY.method(models) : null}
      </p>
      {state === 'Finished' ? null : (
        <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />} role="status">
          {state === 'Cancelled' ? MODELS_ONLY.cancelled : MODELS_ONLY.failed}
        </Banner>
      )}
      {table(MODELS_ONLY.counted, counted, MODELS_ONLY.noneCounted)}
      {table(MODELS_ONLY.apart, apart, MODELS_ONLY.noneApart)}
      {links(MODELS_ONLY.nothingTitle, MODELS_ONLY.nothing(empty.length), empty)}
      {links(MODELS_ONLY.without, MODELS_ONLY.withoutText(without.length), without)}
    </>
  );
}
