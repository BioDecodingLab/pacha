/**
 * The dialog that splits, merges, moves or takes out the sequences of a batch that nobody holds
 * (frames 578:92755 and 603:93057, UC-06 V9).
 */

import { Dialog } from 'radix-ui';
import { type ReactNode, useId, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { CallOutcome, type LocalApi, type OperationResult } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import type { components } from '../../../shared/api/schema.ts';
import { type FailedCall, type Loaded, useLoaded } from '../../api/loaded.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph, type GlyphName } from '../../components/icons.tsx';
import { SegmentedControl } from '../../components/SegmentedControl.tsx';
import type { ActDialogProps } from './ActDialogs.tsx';
import { failureText, readPlaces, type SurveyPlaces } from './calls.ts';
import { dayLabel } from './MoveDialog.tsx';
import { type BatchSequences, readSequences, useChangeLock } from './change-reads.ts';
import { CHANGE, ACTS } from './follow-texts.ts';
import { dayRange, halves, partnersOf, type BatchRow } from './follow-view.ts';
import { hourOf, levelWords } from './locks.ts';
import { periodsCross } from './partition-view.ts';
import { listWords, PHRASE, TABLE } from './texts.ts';
import { actFailure } from './verdicts.ts';

type Schemas = components['schemas'];
type Kind = Schemas['ChangeKind'];

export interface ChangeDialogProps extends ActDialogProps {
  readonly coordinator: PersonId;
  readonly rows: readonly BatchRow[];
  readonly people: ReadonlyMap<string, string>;
  readonly heartbeatMs: number;
  /**
   * Sends the change and follows it: the words of its failure, or nothing once it arrived.
   * `sent` names the kind of the change and, for a merge or a move, the code of the other batch.
   * `failed` words a refusal.
   */
  readonly send: (
    call: () => Promise<OperationResult<'/annotation/change_batch'>>,
    sent: { readonly kind: Kind; readonly partner: string | undefined },
    failed: (failure: FailedCall) => string,
  ) => Promise<string | undefined>;
}

/** What the core shows after a change, with that change, so that it never stands for another. */
interface Preview {
  readonly of: string;
  readonly batches: readonly Schemas['BatchSummary'][] | undefined;
}

// The four choices with their icons, in the order of the frame.
const CHOICES: readonly {
  readonly kind: Kind;
  readonly name: string;
  readonly icon: GlyphName;
}[] = [
  { kind: 'Split', name: CHANGE.split, icon: 'scissors' },
  { kind: 'Merge', name: CHANGE.merge, icon: 'merge' },
  { kind: 'Move', name: CHANGE.move, icon: 'arrow-right' },
  { kind: 'TakeOut', name: CHANGE.takeOut, icon: 'upload' },
];

/**
 * Draws the dialog of a change, which holds the batches from its opening to its closing.
 *
 * @param props - The batch, the other rows, the lock's timing and the way out.
 * @returns The open dialog.
 */
export function ChangeDialog(props: ChangeDialogProps): ReactNode {
  const { batch, coordinator, rows, onClose, opener } = props;
  const api = useLocalApi();
  const [kind, setKind] = useState<Kind>('Split');
  const partners = partnersOf(rows, batch);
  const [chosenPartner, setPartner] = useState<string>();
  const partner = partners.find((item) => item.batch === chosenPartner) ?? partners[0];
  const [marked, setMarked] = useState<ReadonlySet<string>>(new Set());
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<string>();
  // The take-out has a view of its own (frame 603:93057), which a button opens, so that the
  // arrow keys on the choices never change the view under her (WCAG 2.2, 3.2.2).
  const [listing, setListing] = useState(false);
  const takingOut = kind === 'TakeOut' && listing;
  const picking = kind === 'Move' || takingOut;
  const joining = kind === 'Merge' || kind === 'Move';
  const held = joining && partner !== undefined ? [batch.batch, partner.batch] : [batch.batch];
  const lock = useChangeLock(coordinator, held, batch.kind, props.heartbeatMs);
  const sequences = useLoaded(() => readSequences(api, coordinator, batch), batch.batch);
  const lines = sequences.kind === 'ready' ? sequences.value.lines : [];
  const change = changeOf(kind, batch, partner, lines, marked, reason.trim());
  const asked = JSON.stringify(change ?? null);
  const preview = useLoaded(async (): Promise<Loaded<Preview>> => {
    if (change === undefined) {
      return { kind: 'ready', value: { of: asked, batches: undefined } };
    }
    const listed = await api.call('/annotation/list_batches_after_change', { coordinator, change });
    return listed.outcome === CallOutcome.Done
      ? { kind: 'ready', value: { of: asked, batches: listed.answer } }
      : { kind: 'failed', message: failureText(listed) };
  }, asked);
  // While the core has not answered for this change, the preview of the one before does not count.
  const after =
    preview.kind === 'ready' && preview.value.of === asked ? preview.value.batches : undefined;
  // A move that makes the days of two batches cross needs her warning, which confirming under
  // it gives (UC-06 V1.1, V9.1). A batch with a rank was not cut in the camera's order.
  const [source, target] = after ?? [];
  const crosses =
    kind === 'Move' &&
    partner !== undefined &&
    batch.priority === null &&
    partner.priority === null &&
    source !== undefined &&
    target !== undefined &&
    !periodsCross(batch.period, partner.period) &&
    periodsCross(source.period, target.period);
  const conflict = lock.kind === 'refused' ? lock.conflict : undefined;
  const places = useLoaded(
    async () => ({
      kind: 'ready' as const,
      value:
        conflict === undefined
          ? undefined
          : await placesOf(api, coordinator, conflict, batch.survey),
    }),
    JSON.stringify(conflict ?? null),
  );
  const heldBy =
    conflict === undefined || places.kind !== 'ready' || places.value === undefined
      ? undefined
      : lockWords(conflict, places.value, rows, props.people);
  const reasonMissing = picking && reason.trim() === '';
  const ready =
    change !== undefined && lock.kind === 'held' && after !== undefined && !reasonMissing;
  const apply = (): void => {
    if (!ready) {
      return;
    }
    setBusy(true);
    setFailure(undefined);
    void props
      .send(
        () =>
          api.call('/annotation/change_batch', {
            coordinator,
            lock: lock.lock,
            change: { ...change, warning_confirmed: crosses },
          }),
        { kind: change.kind, partner: joining ? partner?.code : undefined },
        (failed) => {
          const lapsed = failed.outcome === CallOutcome.Refused && failed.refusal.status === 409;
          return lapsed ? CHANGE.lapsed : actFailure(failed);
        },
      )
      .then((problem) => {
        setFailure(problem);
        setBusy(false);
      });
  };
  const card = batch.card_or_station ?? TABLE.noCard;
  const half = halves(lines.map((line) => line.sequence));
  const problem = (icon: GlyphName, message: string | undefined): ReactNode =>
    message === undefined ? null : (
      <p className="follow-problem" role="alert">
        <Glyph name={icon} />
        {message}
      </p>
    );
  const choices = (
    <>
      <Banner tone={BannerTone.Info} icon={<Glyph name="lock" />}>
        {CHANGE.held(batch.sequences)}
      </Banner>
      <fieldset className="follow-question">
        <legend>{CHANGE.what}</legend>
        {CHOICES.map((choice) => {
          const none = (choice.kind === 'Merge' || choice.kind === 'Move') && !partner;
          // The core moves and takes out sequences of annotation batches only, since only
          // those batches hold the memberships that a freeing ends (UC-06 V9).
          const unfit =
            batch.kind === 'Review' && (choice.kind === 'Move' || choice.kind === 'TakeOut');
          return (
            <label key={choice.kind}>
              <input
                type="radio"
                name="change-kind"
                checked={kind === choice.kind}
                disabled={unfit || none || (choice.kind === 'Split' && batch.sequences < 2)}
                onChange={() => {
                  setKind(choice.kind);
                  setMarked(new Set());
                }}
              />
              <span className="follow-choice__icon" aria-hidden="true">
                <Glyph name={choice.icon} />
              </span>
              <span>
                <strong>{choice.name}</strong>
                <span>
                  {unfit ? CHANGE.annotationOnly : noteOf(choice.kind, half, partner !== undefined)}
                </span>
              </span>
            </label>
          );
        })}
      </fieldset>
      {joining && partner !== undefined ? (
        <Partner partners={partners} chosen={partner.batch} onChoose={setPartner} />
      ) : null}
    </>
  );
  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open && !busy) {
          onClose();
        }
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-veil">
          <Dialog.Content
            className="dialog dialog--plain follow-change"
            onCloseAutoFocus={(event) => {
              event.preventDefault();
              opener?.focus();
            }}
          >
            <div className="dialog__form">
              <div className="dialog__head">
                <span className="dialog__icon" aria-hidden="true">
                  <Glyph name={takingOut ? 'upload' : 'pencil'} />
                </span>
                <div className="dialog__texts">
                  <Dialog.Title className="dialog__title">
                    {takingOut ? CHANGE.takeOutTitle(batch.code) : CHANGE.title(batch.code)}
                  </Dialog.Title>
                  <Dialog.Description className="dialog__description">
                    {takingOut
                      ? CHANGE.takeOutSubtitle(
                          `${card} · ${dayRange(batch.period)}`,
                          batch.sequences,
                        )
                      : CHANGE.subtitle(card, batch.sequences)}
                  </Dialog.Description>
                </div>
              </div>
              {problem('lock', lock.kind === 'refused' ? (heldBy ?? lock.message) : undefined)}
              {takingOut ? null : choices}
              {picking ? (
                <>
                  <SequencePicker state={sequences} marked={marked} onMarked={setMarked} />
                  <Reason value={reason} onChange={setReason} />
                </>
              ) : null}
              {problem('warning', preview.kind === 'failed' ? preview.message : undefined)}
              {takingOut || after === undefined ? null : (
                <Outcome
                  kind={kind}
                  codes={partner === undefined ? [batch.code] : [batch.code, partner.code]}
                  after={after}
                />
              )}
              {crosses ? (
                <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />} role="alert">
                  <span>
                    <strong>{CHANGE.crossTitle}</strong>
                    {CHANGE.crossText(batch.code, partner.code)}
                  </span>
                </Banner>
              ) : null}
              {problem('warning', failure)}
              <div className="follow-actions follow-actions--end">
                {takingOut ? (
                  <Button
                    variant={ButtonVariant.Soft}
                    icon={<Glyph name="arrow-left" />}
                    onClick={() => {
                      setListing(false);
                    }}
                  >
                    {ACTS.back}
                  </Button>
                ) : (
                  <Dialog.Close asChild>
                    <Button variant={ButtonVariant.Soft} icon={<Glyph name="arrow-left" />}>
                      {CHANGE.leave}
                    </Button>
                  </Dialog.Close>
                )}
                {kind === 'TakeOut' && !takingOut ? (
                  <Button
                    variant={ButtonVariant.Primary}
                    icon={<Glyph name="arrow-right" />}
                    onClick={() => {
                      setListing(true);
                    }}
                  >
                    {CHANGE.pick}
                  </Button>
                ) : (
                  <Button
                    variant={ButtonVariant.Primary}
                    icon={<Glyph name={takingOut ? 'upload' : 'check'} />}
                    busy={busy}
                    disabled={!ready}
                    onClick={apply}
                  >
                    {takingOut ? CHANGE.confirmTakeOut(marked.size) : CHANGE.apply}
                  </Button>
                )}
              </div>
            </div>
            <Dialog.Close className="dialog__close" aria-label={CHANGE.close}>
              <Glyph name="close" />
            </Dialog.Close>
          </Dialog.Content>
        </Dialog.Overlay>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

// The stations and deployments whose codes word a lock, which only an annotation or review
// request over them holds; a lock of batches needs none.
async function placesOf(
  api: LocalApi,
  coordinator: PersonId,
  conflict: Schemas['LockConflict'],
  survey: string,
): Promise<SurveyPlaces> {
  const empty = { stations: [], deployments: [] };
  const levels = [conflict.asked_for, ...conflict.shared_levels];
  if (!levels.some((level) => level.level === 'Stations' || level.level === 'Deployments')) {
    return empty;
  }
  const read = await readPlaces(api, coordinator, survey);
  return read.kind === 'ready' ? read.value : empty;
}

// Whose lock keeps the batches from her: who, since when, what was asked and what both share
// (UC-06 E3.1).
function lockWords(
  conflict: Schemas['LockConflict'],
  places: SurveyPlaces,
  rows: readonly BatchRow[],
  people: ReadonlyMap<string, string>,
): string {
  const codes = new Map(rows.map(({ summary }) => [summary.batch, summary.code]));
  const words = (levels: readonly Schemas['PartitionScope'][]): string => {
    const batches = [...new Set(levels.flatMap((level) => level.batches))];
    return batches.length > 0
      ? CHANGE.someBatches(batches.map((id) => codes.get(id) ?? id.slice(0, 8)))
      : levelWords(levels, places);
  };
  return CHANGE.lockedBy(
    people.get(conflict.holder) ?? PHRASE.someone,
    words(conflict.shared_levels),
    words([conflict.asked_for]),
    hourOf(conflict.since),
  );
}

// The line under each choice, which says what would happen.
function noteOf(kind: Kind, half: readonly (readonly string[])[], hasPartner: boolean): string {
  if (kind === 'Split') {
    return CHANGE.splitNote(half[0]?.length ?? 0, half[1]?.length ?? 0);
  }
  if (kind === 'TakeOut') {
    return CHANGE.takeOutNote;
  }
  // The frame words the need of a partner once, below the two choices that need one.
  return hasPartner || kind === 'Merge' ? '' : CHANGE.partnerNeeded;
}

/**
 * Builds the change that the choices describe.
 *
 * @param kind - The kind of change.
 * @param batch - The batch she changes.
 * @param partner - The other batch of a merge or a move, if any.
 * @param lines - The sequences of the batch in the camera's order.
 * @param marked - The sequences she marked.
 * @param reason - Why she changes it, which a move and a take-out keep.
 * @returns The change, or undefined while the choices do not describe one.
 */
export function changeOf(
  kind: Kind,
  batch: Schemas['BatchSummary'],
  partner: Schemas['BatchSummary'] | undefined,
  lines: readonly Schemas['SequenceLine'][],
  marked: ReadonlySet<string>,
  reason: string,
): Schemas['BatchChange'] | undefined {
  const change = (
    batches: string[],
    parts: Schemas['BatchPart'][],
    sequences: string[],
  ): Schemas['BatchChange'] => ({
    kind,
    batches,
    parts,
    sequences,
    reason: reason === '' ? null : reason,
    warning_confirmed: false,
  });
  // A move and a take-out leave at least one sequence in the batch (UC-06 V1, V9).
  const moving = lines.map((line) => line.sequence).filter((id) => marked.has(id));
  const leaves = moving.length > 0 && moving.length < lines.length;
  switch (kind) {
    case 'Split':
      return lines.length < 2
        ? undefined
        : change(
            [batch.batch],
            halves(lines.map((line) => line.sequence)).map((part) => ({ sequences: [...part] })),
            [],
          );
    case 'Merge':
      return partner === undefined ? undefined : change([batch.batch, partner.batch], [], []);
    case 'Move':
      return partner === undefined || !leaves
        ? undefined
        : change([batch.batch, partner.batch], [], moving);
    case 'TakeOut':
      return leaves ? change([batch.batch], [], moving) : undefined;
  }
}

function Partner({
  partners,
  chosen,
  onChoose,
}: {
  readonly partners: readonly Schemas['BatchSummary'][];
  readonly chosen: string;
  readonly onChoose: (batch: string) => void;
}): ReactNode {
  const id = useId();
  return (
    <div className="follow-reason">
      <label htmlFor={id}>{CHANGE.partner}</label>
      <select
        id={id}
        value={chosen}
        onChange={(event) => {
          onChoose(event.target.value);
        }}
      >
        {partners.map((partner) => (
          <option key={partner.batch} value={partner.batch}>
            {`${partner.code} · ${CHANGE.count(partner.sequences)}`}
          </option>
        ))}
      </select>
    </div>
  );
}

function Reason({
  value,
  onChange,
}: {
  readonly value: string;
  readonly onChange: (value: string) => void;
}): ReactNode {
  const id = useId();
  return (
    <div className="follow-reason">
      <label htmlFor={id}>{ACTS.reason}</label>
      <textarea
        id={id}
        rows={2}
        required
        value={value}
        onChange={(event) => {
          onChange(event.target.value);
        }}
      />
      {value.trim() === '' ? <p>{CHANGE.reasonNeeded}</p> : null}
    </div>
  );
}

type Light = 'all' | 'day' | 'night';

// The sequences she marks, one by one or a stretch with the shift key.
function SequencePicker({
  state,
  marked,
  onMarked,
}: {
  readonly state: Loaded<BatchSequences>;
  readonly marked: ReadonlySet<string>;
  readonly onMarked: (marked: ReadonlySet<string>) => void;
}): ReactNode {
  const [light, setLight] = useState<Light>('all');
  const [anchor, setAnchor] = useState<number>();
  if (state.kind === 'loading') {
    return <p role="status">{CHANGE.loading}</p>;
  }
  if (state.kind === 'failed') {
    return (
      <p className="follow-problem" role="alert">
        <Glyph name="warning" />
        {`${CHANGE.unread} ${state.message}`}
      </p>
    );
  }
  const { lines, night } = state.value;
  const isNight = (line: Schemas['SequenceLine']): boolean => night?.has(line.sequence) === true;
  const shown = lines.filter((line) => light === 'all' || isNight(line) === (light === 'night'));
  const nightCount = lines.filter(isNight).length;
  const allShown = shown.length > 0 && shown.every((line) => marked.has(line.sequence));
  const someShown = shown.some((line) => marked.has(line.sequence));
  // A shift click marks or clears every line between the last click and this one.
  const toggle = (index: number, stretch: boolean): void => {
    const next = new Set(marked);
    const target = shown[index];
    if (target === undefined) {
      return;
    }
    const on = !next.has(target.sequence);
    const from = stretch && anchor !== undefined ? anchor : index;
    for (const line of shown.slice(Math.min(from, index), Math.max(from, index) + 1)) {
      if (on) {
        next.add(line.sequence);
      } else {
        next.delete(line.sequence);
      }
    }
    setAnchor(index);
    onMarked(next);
  };
  const toggleShown = (): void => {
    const next = new Set(marked);
    for (const line of shown) {
      if (allShown) {
        next.delete(line.sequence);
      } else {
        next.add(line.sequence);
      }
    }
    onMarked(next);
  };
  return (
    <>
      {night === undefined ? null : (
        <SegmentedControl
          label={CHANGE.tabs}
          value={light}
          options={[
            { value: 'all', label: `${CHANGE.all} · ${String(lines.length)}` },
            { value: 'day', label: `${CHANGE.day} · ${String(lines.length - nightCount)}` },
            { value: 'night', label: `${CHANGE.night} · ${String(nightCount)}` },
          ]}
          onValueChange={(value) => {
            setLight(value);
            setAnchor(undefined);
          }}
        />
      )}
      <div className="move-list follow-picker">
        <div className="move-list__head">
          <label>
            <input
              type="checkbox"
              checked={allShown}
              ref={(box) => {
                if (box !== null) {
                  box.indeterminate = someShown && !allShown;
                }
              }}
              onChange={toggleShown}
            />
            {CHANGE.markAll(shown.length)}
          </label>
          <span className="follow-picker__count" role="status">
            {CHANGE.marked(marked.size)}
          </span>
        </div>
        <ul>
          {shown.map((line, index) => (
            <li key={line.sequence}>
              <label>
                <input
                  type="checkbox"
                  checked={marked.has(line.sequence)}
                  onChange={(event) => {
                    const native = event.nativeEvent;
                    toggle(index, native instanceof MouseEvent && native.shiftKey);
                  }}
                />
                {night === undefined ? null : (
                  <span
                    className={
                      isNight(line) ? 'move-list__time' : 'move-list__time follow-picker__sun'
                    }
                    aria-hidden="true"
                  >
                    <Glyph name={isNight(line) ? 'moon' : 'sun'} />
                  </span>
                )}
                <span className="proposal-stack">
                  <span className="data-cell__main">{line.code}</span>
                  <span className="data-cell__sub">
                    {night === undefined
                      ? dayLabel(line.captured_at)
                      : `${dayLabel(line.captured_at)} · ${(isNight(line) ? CHANGE.night : CHANGE.day).toLowerCase()}`}
                  </span>
                </span>
                <span className="move-list__proposal">
                  {line.best_proposal === null ? (
                    CHANGE.noProposal
                  ) : (
                    <>
                      {line.best_proposal.value}{' '}
                      <strong>{CHANGE.confidence(line.best_proposal.confidence)}</strong>
                    </>
                  )}
                </span>
              </label>
            </li>
          ))}
        </ul>
      </div>
      <p className="follow-note">
        {CHANGE.shiftHint} (<Glyph name="arrow-fat-up" />) {CHANGE.shiftHintRest}
      </p>
    </>
  );
}

// What a split, a merge or a move leaves: the new batches, or the two that exchange sequences.
function Outcome({
  kind,
  codes,
  after,
}: {
  readonly kind: Kind;
  /** The code of the batch she changes, and that of its partner. */
  readonly codes: readonly string[];
  readonly after: readonly Schemas['BatchSummary'][];
}): ReactNode {
  const renewed = kind === 'Split' || kind === 'Merge';
  return (
    <section className="follow-after" aria-label={CHANGE.after}>
      <h3>{CHANGE.after}</h3>
      <dl>
        {after.map((left, index) => (
          <div key={left.batch}>
            <dt>
              {renewed ? CHANGE.newBatch(index, left.card_or_station ?? TABLE.noCard) : left.code}
            </dt>
            <dd>{CHANGE.count(left.sequences)}</dd>
          </div>
        ))}
      </dl>
      {kind === 'Split' ? <p className="follow-note">{CHANGE.splitEnds(codes[0] ?? '')}</p> : null}
      {kind === 'Merge' ? (
        <p className="follow-note">{CHANGE.mergeEnds(listWords(codes))}</p>
      ) : null}
    </section>
  );
}
