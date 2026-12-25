/**
 * The dialog that moves media to another deployment (UC-14 V3 and V12, Figma frame 791:106769).
 *
 * Before the move it asks get_media_move_warning what the move changes. Media that nobody
 * answered and no open batch holds are regrouped (V3). A held sequence moves whole with its
 * answers, and the others are still regrouped (V12, D-681). After the move,
 * get_media_move_result says where they ended up.
 */

import { type ReactNode, useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { type Loaded, useLoaded } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { FrameDialog } from '../../components/FrameDialog.tsx';
import { Glyph } from '../../components/icons.tsx';
import { SelectField } from '../../components/SelectField.tsx';
import { type Deployments, failureText } from './calls.ts';
import { deploymentName, stationName } from './card-view.ts';
import { MOVE_TEXTS, MOVED_TEXTS } from './texts.ts';

type Schemas = components['schemas'];

/** A move that happened, with what the core says of it. */
export interface Moved {
  /** The target deployment. */
  readonly target: string;
  /** The media that she moved. */
  readonly media: readonly string[];
  /** Whether the card went with them, which happens when all its media moved. */
  readonly cardMoved: boolean;
  /** Where they ended up, or undefined when the result could not be read. */
  readonly result: Schemas['MediaMoveResult'] | undefined;
}

const Which = { Card: 'card', Selected: 'selected' } as const;
type Which = (typeof Which)[keyof typeof Which];

interface Prepared {
  // The choice that the warning answers; a later choice hides an earlier answer.
  readonly key: string;
  readonly media: readonly string[];
  readonly warning: Schemas['MediaMoveWarning'];
}

/** What the dialog needs. */
export interface MoveDialogProps {
  /** The coordinator. */
  readonly person: string;
  /** The card's station code. */
  readonly station: string;
  /** The deployment that holds the card now. */
  readonly holder: string;
  /** Where each medium that an earlier move took away from the card's deployment is now. */
  readonly away: ReadonlyMap<string, string>;
  /** Every deployment, so the dialog offers the others. */
  readonly deployments: Deployments;
  /** The media that she selected; none when she moves the whole card. */
  readonly selected: readonly string[];
  /** How many files the card holds. */
  readonly files: number;
  /** Reads every medium of the card. */
  readonly wholeCard: () => Promise<Loaded<readonly string[]>>;
  /** Called when she closes the dialog without moving. */
  readonly onClose: () => void;
  /** Called once the media moved. */
  readonly onMoved: (moved: Moved) => void;
}

/**
 * Draws the dialog that moves media.
 *
 * @param props - What may move and where to.
 * @returns The dialog.
 */
export function MoveDialog(props: MoveDialogProps): ReactNode {
  const { person, holder, deployments, selected, files, onClose, onMoved } = props;
  const api = useLocalApi();
  const [which, setWhich] = useState<Which>(selected.length > 0 ? Which.Selected : Which.Card);
  const [picked, setTarget] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string>();
  // P4 of move_media: media do not move to the deployment that already holds them, so the dialog
  // leaves it out when every chosen medium is in the same one (UC-14 V3.1).
  const places = new Set(
    which === Which.Card
      ? [holder, ...props.away.values()]
      : selected.map((medium) => props.away.get(medium) ?? holder),
  );
  const others = [...deployments.values()].filter(
    (each) => places.size > 1 || !places.has(each.deployment),
  );
  // A choice of media can rule out the deployment that she had picked for the earlier choice.
  const target = others.some((each) => each.deployment === picked) ? picked : undefined;
  const key = `${which}:${target ?? ''}`;
  const prepared = useLoaded(async (): Promise<Loaded<Prepared>> => {
    if (target === undefined) {
      return { kind: 'loading' };
    }
    const media: Loaded<readonly string[]> =
      which === Which.Selected ? { kind: 'ready', value: selected } : await props.wholeCard();
    if (media.kind !== 'ready') {
      return media;
    }
    const result = await api.call('/media/get_media_move_warning', {
      coordinator: person,
      media: [...media.value],
      deployment: target,
    });
    return result.outcome === CallOutcome.Done
      ? { kind: 'ready', value: { key, media: media.value, warning: result.answer } }
      : { kind: 'failed', message: failureText(result) };
  }, key);
  const ready =
    prepared.kind === 'ready' && prepared.value.key === key ? prepared.value : undefined;

  async function move(chosen: Prepared, deployment: string): Promise<void> {
    setBusy(true);
    setProblem(undefined);
    const act = { coordinator: person, media: [...chosen.media], deployment };
    const moved = await api.call('/media/move_media', act);
    if (moved.outcome !== CallOutcome.Done) {
      setBusy(false);
      setProblem(failureText(moved));
      return;
    }
    const read = await api.call('/media/get_media_move_result', act);
    const result = read.outcome === CallOutcome.Done ? read.answer : undefined;
    // The card also moves with the last of its media, when earlier moves took the others there.
    const there = new Set([
      ...chosen.media,
      ...[...props.away].flatMap(([medium, place]) => (place === deployment ? [medium] : [])),
    ]);
    onMoved({
      target: deployment,
      media: chosen.media,
      // card_moved_to names the visit that took the card out, and it is empty while the target
      // has no such visit, so a move of every file also counts.
      cardMoved: there.size === files || (result?.card_moved_to ?? null) !== null,
      result,
    });
  }

  const whole = which === Which.Card || selected.length === files;
  const untouched =
    ready?.warning.sequences_with_answers === 0 && ready.warning.sequences_in_open_batches === 0;
  return (
    <FrameDialog
      title={MOVE_TEXTS.title}
      description={MOVE_TEXTS.description(props.station, files)}
      width="form"
      // A move under way cannot be taken back, so the dialog waits for its answer.
      onClose={busy ? () => undefined : onClose}
    >
      <div className="card-move">
        <SelectField<Which>
          label={MOVE_TEXTS.which}
          value={which}
          onValueChange={setWhich}
          disabled={busy}
          options={[
            ...(selected.length > 0
              ? [{ value: Which.Selected, label: MOVE_TEXTS.chosen(selected.length) }]
              : []),
            { value: Which.Card, label: MOVE_TEXTS.whole(files) },
          ]}
        />
        {others.length === 0 ? (
          <p>{MOVE_TEXTS.noTarget}</p>
        ) : (
          <SelectField
            label={MOVE_TEXTS.target}
            placeholder={MOVE_TEXTS.targetPlaceholder}
            value={target}
            onValueChange={setTarget}
            disabled={busy}
            options={others.map((each) => ({
              value: each.deployment,
              label: deploymentName(each),
            }))}
          />
        )}
        {target !== undefined && ready === undefined && prepared.kind !== 'failed' ? (
          <p role="status">{MOVE_TEXTS.reading}</p>
        ) : null}
        {prepared.kind === 'failed' ? (
          <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
            {prepared.message}
          </Banner>
        ) : null}
        {ready === undefined ? null : (
          <section aria-labelledby="move-what">
            <h3 id="move-what">{MOVE_TEXTS.what}</h3>
            <ul className="card-move__what">
              {untouched ? (
                MOVE_TEXTS.regroups.map((line) => <li key={line}>{line}</li>)
              ) : (
                <>
                  <li>{MOVE_TEXTS.held(ready.warning.sequences_with_answers)}</li>
                  {ready.warning.sequences_in_open_batches > 0 ? (
                    <li>{MOVE_TEXTS.openBatches(ready.warning.sequences_in_open_batches)}</li>
                  ) : null}
                  {/* The warning counts no unheld sequence, and the core cuts each one again
                      (D-681), so the line holds whether or not the choice has one. */}
                  <li>{MOVE_TEXTS.others}</li>
                  <li>{MOVE_TEXTS.versions}</li>
                </>
              )}
              <li>{MOVE_TEXTS.figures}</li>
              {whole ? <li>{MOVE_TEXTS.cardGoes}</li> : null}
              <li>{MOVE_TEXTS.sensitive}</li>
            </ul>
          </section>
        )}
        {problem === undefined ? null : (
          <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
            {problem}
          </Banner>
        )}
        <div className="card-move__acts">
          <Button
            variant={ButtonVariant.Primary}
            busy={busy}
            disabled={ready === undefined || busy}
            onClick={() => {
              if (ready !== undefined && target !== undefined) {
                void move(ready, target);
              }
            }}
          >
            {MOVE_TEXTS.move}
          </Button>
          <Button variant={ButtonVariant.Soft} disabled={busy} onClick={onClose}>
            {MOVE_TEXTS.cancel}
          </Button>
        </div>
      </div>
    </FrameDialog>
  );
}

/** What the summary of a move needs. */
export interface MovedSummaryProps {
  /** The move. */
  readonly moved: Moved;
  /** Every deployment, so the summary names the stations. */
  readonly deployments: Deployments;
}

/**
 * Says what a move did: the figures of both deployments, the card, the station that became
 * protected and the dataset versions that PACHA marked.
 *
 * @param props - The move and the deployments.
 * @returns The summary, as a status that a screen reader reads out.
 */
export function MovedSummary({ moved, deployments }: MovedSummaryProps): ReactNode {
  const name = (deployment: string): string => stationName(deployments.get(deployment));
  const { result, target } = moved;
  if (result === undefined) {
    return (
      <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />} role="status">
        {MOVE_TEXTS.resultUnread}
      </Banner>
    );
  }
  const marked = result.marked_dataset_versions;
  return (
    <Banner tone={BannerTone.Success} icon={<Glyph name="check" />} role="status">
      <p>{MOVED_TEXTS.done(result.moved_media, name(target))}</p>
      <ul>
        {[result.source, result.target].map((figures) => (
          <li key={figures.deployment}>
            {MOVED_TEXTS.figures(
              name(figures.deployment),
              figures.sequence_count,
              figures.media_count,
              figures.night_share,
              figures.state,
            )}
          </li>
        ))}
        {moved.cardMoved ? <li>{MOVED_TEXTS.cardMoved(name(target))}</li> : null}
        {result.target_station_protected ? <li>{MOVED_TEXTS.protected(name(target))}</li> : null}
        {marked.length === 0 ? null : (
          <li>
            {MOVED_TEXTS.marked(
              marked.length,
              new Set(marked.flatMap((each) => each.media_now_elsewhere)).size,
              marked.reduce((total, each) => total + each.evaluations.length, 0),
            )}
          </li>
        )}
      </ul>
    </Banner>
  );
}
