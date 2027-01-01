/**
 * The page that adds the card's visits to PACHA before the import goes on (UC-14 V11).
 *
 * Frame 887:116045 draws the deployment proposed from the field register beside the station of
 * the card's folder. The screen asks the station first (`StationCard.tsx`), because the station
 * decides which entries PACHA proposes.
 */

import { type ReactNode, useEffect, useRef, useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonSize, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { TextField } from '../../components/TextField.tsx';
import {
  entriesToRegister,
  entrySetProblem,
  takingOutEntry,
  withLocalOffset,
} from './before-copy.ts';
import { dayLabel } from './format.ts';
import type { Reading } from './import-flow.ts';
import { ACTION_TITLES, VISITS } from './texts.ts';

type Schemas = components['schemas'];
type EntryOffer = Schemas['EntryOffer'];

/** The entries that PACHA proposes and the other entries of the station that she may add. */
export interface Entries {
  /** The entries of the proposed deployment (UC-14 V11.1). */
  readonly proposal: readonly EntryOffer[];
  /** The unregistered entries of the station that she may add (V11.2). */
  readonly others: readonly EntryOffer[];
}

/** What the proposal card shows and offers. */
export interface ProposalCardProps {
  /** The card's name, such as `ST03_R4`. */
  readonly card: string;
  /** The name of the folder's station. */
  readonly station: string;
  /** Reads the entries for the time of the card's first photo. */
  readonly onPropose: (firstPhoto: string) => Promise<Reading<Entries>>;
  /** Registers the deployment; gives the text of the problem, or undefined once registered. */
  readonly onConfirm: (entries: readonly string[]) => Promise<string | undefined>;
  /** Returns to step 2, once another computer registered the card's visit (UC-14 V11.4). */
  readonly onRegistered: () => void;
  readonly onCancel: () => void;
}

// How an entry reads: its action, the day of its visit and its camera. A station that held two
// cameras at once proposes entries of both, so only the camera tells them apart (D-683).
function entryName(entry: EntryOffer): string {
  return VISITS.entry(
    ACTION_TITLES[entry.action] ?? entry.action,
    dayLabel(entry.moment),
    entry.camera_label,
  );
}

/** Where the focus goes once a press removed its own button: the button now at that place. */
interface NextFocus {
  readonly list: 'kept' | 'addable';
  readonly index: number;
}

/**
 * Proposes the deployment of a card whose visits are not in PACHA yet, which she trims and
 * confirms (UC-14 V11).
 *
 * @param props - The station, the reading of the entries and the registration.
 * @returns The page.
 */
export function ProposalCard({
  card,
  station,
  onPropose,
  onConfirm,
  onRegistered,
  onCancel,
}: ProposalCardProps): ReactNode {
  const [typed, setTyped] = useState('');
  const [entries, setEntries] = useState<Entries>();
  const [firstPhoto, setFirstPhoto] = useState<string>();
  const [removed, setRemoved] = useState<ReadonlySet<string>>(new Set());
  const [added, setAdded] = useState<readonly EntryOffer[]>([]);
  const [adding, setAdding] = useState(false);
  const [proposing, setProposing] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const busy = proposing || confirming;
  const [nextFocus, setNextFocus] = useState<NextFocus>();
  const keptList = useRef<HTMLUListElement>(null);
  const addableList = useRef<HTMLUListElement>(null);
  const addButton = useRef<HTMLButtonElement>(null);
  const [problem, setProblem] = useState<string>();
  const real = withLocalOffset(typed);
  const shown = [...(entries?.proposal ?? []), ...added].toSorted(
    (first, second) => Date.parse(first.moment) - Date.parse(second.moment),
  );
  const kept = shown.filter((entry) => !removed.has(entry.entry));
  const toRegister = entriesToRegister(shown, removed);
  const taking = firstPhoto === undefined ? undefined : takingOutEntry(kept, firstPhoto);
  const entryProblem = entrySetProblem(kept);
  const cameras = [...new Set((entries?.proposal ?? []).map((entry) => entry.camera_label))];
  const addable = (entries?.others ?? []).filter(
    (other) => !kept.some((entry) => entry.entry === other.entry),
  );

  // «Quitar» and «Añadir» remove their own button, so the focus moves on to the button that takes
  // its place, or to «Añadir otra entrada» when none follows (D-1106).
  useEffect(() => {
    if (nextFocus !== undefined) {
      const list = nextFocus.list === 'kept' ? keptList.current : addableList.current;
      (list?.querySelectorAll('button')[nextFocus.index] ?? addButton.current)?.focus();
    }
  }, [nextFocus]);

  // The place of the pressed button among the buttons of its list.
  function placeOf(button: HTMLButtonElement, list: NextFocus['list']): NextFocus {
    const buttons = (list === 'kept' ? keptList : addableList).current?.querySelectorAll('button');
    return { list, index: [...(buttons ?? [])].indexOf(button) };
  }

  async function propose(time: string): Promise<void> {
    setProposing(true);
    setProblem(undefined);
    const reading = await onPropose(time);
    setProposing(false);
    if (reading.ok) {
      setEntries(reading.answer);
      setFirstPhoto(time);
      setRemoved(new Set());
      setAdded([]);
      setAdding(false);
    } else {
      setProblem(reading.problem);
    }
  }

  async function confirm(): Promise<void> {
    setConfirming(true);
    const failure = await onConfirm(toRegister);
    // Another computer may have registered an entry meanwhile (UC-13 E11), so PACHA reads the
    // lists again, which marks that entry, and her removals and additions stay.
    if (failure !== undefined && firstPhoto !== undefined) {
      const reading = await onPropose(firstPhoto);
      if (reading.ok) {
        const { proposal, others } = reading.answer;
        const visit = takingOutEntry(
          proposal.filter((entry) => !removed.has(entry.entry)),
          firstPhoto,
        );
        // With the card's visit in PACHA, nothing is left for this page to do (V11.4).
        if (proposal.some((entry) => entry.entry === visit && entry.registered)) {
          onRegistered();
          return;
        }
        setEntries(reading.answer);
        setAdded(added.filter((entry) => others.some((other) => other.entry === entry.entry)));
      }
    }
    setProblem(failure);
    setConfirming(false);
  }

  return (
    <>
      {/* Frame 887:116045 sets both acts in the page's header. */}
      <PageHeader
        title={VISITS.title(card)}
        description={VISITS.subtitle}
        actions={
          <>
            <Button
              variant={ButtonVariant.Soft}
              icon={<Glyph name="close" />}
              disabled={busy}
              onClick={onCancel}
            >
              {VISITS.cancel}
            </Button>
            <Button
              variant={ButtonVariant.Primary}
              icon={<Glyph name="check" />}
              busy={confirming}
              disabled={proposing || entryProblem !== undefined || toRegister.length === 0}
              onClick={() => {
                void confirm();
              }}
            >
              {VISITS.confirm}
            </Button>
          </>
        }
      />
      {problem === undefined ? null : (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
          {problem}
        </Banner>
      )}
      <section className="import-card" aria-labelledby="import-proposal-title">
        <h2 id="import-proposal-title" className="import-card__title">
          <span className="import-card__title-icon" aria-hidden="true">
            <Glyph name="calendar" />
          </span>
          {VISITS.proposed}
        </h2>
        {cameras.length === 0 ? null : (
          <p className="import-card__note">{VISITS.cameras(cameras, station)}</p>
        )}
        <p className="import-card__subtitle">{VISITS.intro(station)}</p>
        <form
          className="import-question"
          onSubmit={(event) => {
            event.preventDefault();
            if (real !== undefined && !busy) {
              void propose(real);
            }
          }}
        >
          <TextField
            label={VISITS.firstPhoto}
            type="datetime-local"
            value={typed}
            readOnly={busy}
            onChange={(event) => {
              setTyped(event.currentTarget.value);
            }}
          />
          <Button
            variant={ButtonVariant.Soft}
            size={ButtonSize.Medium}
            type="submit"
            icon={<Glyph name="search" />}
            busy={proposing}
            disabled={confirming || real === undefined}
          >
            {VISITS.propose}
          </Button>
        </form>
        <p className="import-card__note">{VISITS.firstPhotoNote}</p>
        {entries === undefined ? null : (
          <>
            {entries.proposal.length === 0 ? (
              <p className="import-card__note" role="status">
                {VISITS.noEntries}
              </p>
            ) : null}
            <ul className="import-entries" ref={keptList}>
              {kept.map((entry) => (
                <li key={entry.entry} className="import-entry">
                  <span>{entryName(entry)}</span>
                  <span className="import-entry__end">
                    {entry.entry === taking ? (
                      <span className="import-chip import-chip--success">
                        {VISITS.cardVisit(card)}
                      </span>
                    ) : null}
                    {entry.registered ? (
                      <span className="import-chip">{VISITS.registered}</span>
                    ) : (
                      <Button
                        variant={ButtonVariant.Text}
                        size={ButtonSize.Medium}
                        aria-label={VISITS.removeName(entryName(entry))}
                        disabled={busy}
                        onClick={(event) => {
                          setNextFocus(placeOf(event.currentTarget, 'kept'));
                          setRemoved(new Set([...removed, entry.entry]));
                          setAdded(added.filter((other) => other.entry !== entry.entry));
                        }}
                      >
                        {VISITS.remove}
                      </Button>
                    )}
                  </span>
                </li>
              ))}
            </ul>
            <div>
              <Button
                ref={addButton}
                variant={ButtonVariant.Soft}
                size={ButtonSize.Medium}
                icon={<Glyph name="plus" />}
                aria-expanded={adding}
                disabled={busy}
                onClick={() => {
                  setAdding(!adding);
                }}
              >
                {VISITS.addOther}
              </Button>
            </div>
            {adding ? (
              <ul className="import-entries" ref={addableList} aria-label={VISITS.addOther}>
                {addable.length === 0 ? (
                  <li className="import-card__note">{VISITS.noOther}</li>
                ) : null}
                {addable.map((entry) => (
                  <li key={entry.entry} className="import-entry">
                    <span>{entryName(entry)}</span>
                    <Button
                      variant={ButtonVariant.Soft}
                      size={ButtonSize.Medium}
                      aria-label={VISITS.addName(entryName(entry))}
                      disabled={busy}
                      onClick={(event) => {
                        setNextFocus(placeOf(event.currentTarget, 'addable'));
                        setRemoved(new Set([...removed].filter((id) => id !== entry.entry)));
                        if (!entries.proposal.some((other) => other.entry === entry.entry)) {
                          setAdded([...added, entry]);
                        }
                      }}
                    >
                      {VISITS.add}
                    </Button>
                  </li>
                ))}
              </ul>
            ) : null}
            <p className="import-card__note">{VISITS.filtered}</p>
            <div className="import-card__note" role="status">
              {entryProblem === undefined ? null : <p>{VISITS.cannotConfirm[entryProblem]}</p>}
              {shown.length > 0 && taking === undefined ? <p>{VISITS.noTaking(card)}</p> : null}
            </div>
          </>
        )}
        <p className="import-card__note">{VISITS.byHand}</p>
        <p className="import-card__note">{VISITS.others}</p>
      </section>
    </>
  );
}
