/**
 * The list card of Figma frame 48:1817: the filter chips with their counts, then the recommended
 * batch and the others, one row each (UC-01 main flow, steps 1 to 3; V3).
 *
 * A Radix radio group holds the rows, so Tab enters the list once, the arrow keys move the
 * choice and a screen reader announces each batch as one option of a group (D-1106). The choice
 * only fills the detail pane; the batch is taken by the button there.
 */

import { RadioGroup } from 'radix-ui';
import { type ReactNode } from 'react';

import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Glyph } from '../../components/icons.tsx';
import '../../components/choice-chips.css';
import { DeploymentsLine } from './DeploymentsLine.tsx';
import type { Names } from './reading.ts';
import {
  type BatchFilter,
  type BatchOffer,
  type ChipCounts,
  difficultyClass,
  estimateOf,
  grouped,
  nightPercent,
  periodWords,
} from './take-flow.ts';
import {
  DIFFICULTY_LABELS,
  FILTER_GROUP,
  FILTER_LABELS,
  LIST,
  nightRow,
  origin,
  proposalsRow,
  sequencesLeft,
} from './texts.ts';
import './take-a-batch.css';

const FILTERS: readonly BatchFilter[] = [
  'All',
  'Day',
  'Night',
  'WithProposals',
  'WithoutProposals',
];

/** What the chips show and do. */
export interface FilterChipsProps {
  /** The chosen chip. */
  readonly filter: BatchFilter;
  /** The count of each chip, or undefined while the core could not count them. */
  readonly counts: ChipCounts | undefined;
  /** Whether the chips are off, as while a take waits for the cloud store (UC-01 E9). */
  readonly disabled?: boolean;
  /** Called with the chip that the person picks. */
  readonly onFilter: (filter: BatchFilter) => void;
}

/**
 * Draws the chips of UC-01 V3: all, day, night, with and without proposals.
 *
 * @param props - The chosen chip, the counts, whether they are off and the handler.
 * @returns A radio group of chips; each chip names its filter and its count.
 */
export function FilterChips({
  filter,
  counts,
  disabled = false,
  onFilter,
}: FilterChipsProps): ReactNode {
  return (
    <RadioGroup.Root
      className="choice-chips take-chips"
      aria-label={FILTER_GROUP}
      orientation="horizontal"
      disabled={disabled}
      value={filter}
      onValueChange={(value) => {
        const chosen = FILTERS.find((candidate) => candidate === value);
        if (chosen !== undefined) {
          onFilter(chosen);
        }
      }}
    >
      {FILTERS.map((value) => (
        <RadioGroup.Item key={value} value={value} className="choice-chip take-chip">
          {FILTER_LABELS[value]}
          {counts === undefined ? null : (
            <>
              {' '}
              <span className="take-chip__count">{counts[value]}</span>
            </>
          )}
        </RadioGroup.Item>
      ))}
    </RadioGroup.Root>
  );
}

const DIFFICULTY_TONES = {
  Easy: BadgeTone.Success,
  Medium: BadgeTone.Warning,
  Hard: BadgeTone.Error,
} as const;

/** What one row shows. */
interface OfferRowProps {
  readonly offer: BatchOffer;
  readonly names: Names;
}

function originOf(offer: BatchOffer, names: Names): string {
  const cameras = offer.cameras
    .map((camera) => names.cameras.get(camera))
    .filter((code): code is string => code !== undefined)
    .toSorted();
  const survey = names.surveys.get(offer.survey);
  return origin(survey, cameras, periodWords(offer.period));
}

function OfferRow({ offer, names }: OfferRowProps): ReactNode {
  const difficulty = difficultyClass(offer.difficulty);
  const duration = estimateOf(offer);
  return (
    <RadioGroup.Item
      value={offer.batch}
      className="offer-row"
      data-recommended={offer.recommended_by === null ? undefined : ''}
    >
      <span className="offer-row__photo" aria-hidden="true">
        <Glyph name="camera" />
      </span>
      <span className="offer-row__name">
        <span className="offer-row__code">{offer.code}</span>
        <span className="offer-row__origin">{originOf(offer, names)}</span>
        <span className="offer-row__origin">
          <DeploymentsLine codes={offer.deployment_codes} />
        </span>
      </span>
      <span className="offer-row__amount">
        <span className="offer-row__sequences">{sequencesLeft(offer.sequences_left)}</span>
        {duration === undefined ? null : <span>{`≈ ${duration}`}</span>}
      </span>
      <span className="offer-row__signals">
        <span className="offer-row__signal">
          <span className="offer-row__signal-icon" aria-hidden="true">
            <Glyph name="moon" />
          </span>
          {nightRow(nightPercent(offer.night_share))}
        </span>
        <span className="offer-row__signal">
          <span className="offer-row__signal-icon" aria-hidden="true">
            <Glyph name={offer.carries_proposals ? 'sparkle' : 'selection-plus'} />
          </span>
          {proposalsRow(offer.carries_proposals)}
        </span>
      </span>
      <span className="offer-row__difficulty">
        <Badge tone={DIFFICULTY_TONES[difficulty]}>{DIFFICULTY_LABELS[difficulty]}</Badge>
      </span>
    </RadioGroup.Item>
  );
}

/** What the list shows and does. */
export interface OfferListProps {
  /** The offers under the chosen filter, in the core's order. */
  readonly offers: readonly BatchOffer[];
  /** The names of the surveys and cameras that are known. */
  readonly names: Names;
  /** The identifier of the batch that the detail pane shows. */
  readonly selected: string | undefined;
  /** Called with the identifier of the batch that the person chooses. */
  readonly onSelect: (batch: string) => void;
}

/**
 * Draws the recommended batch under its heading, then the other batches under theirs.
 *
 * @param props - The offers, the known names, the chosen batch and the handler.
 * @returns The card with its radio group, or the line that says no batch matches the filter.
 */
export function OfferList({ offers, names, selected, onSelect }: OfferListProps): ReactNode {
  const { recommended, others } = grouped(offers);
  if (offers.length === 0) {
    return (
      <div className="offer-list">
        <p className="offer-list__empty">{LIST.nothingMatches}</p>
      </div>
    );
  }
  return (
    <div className="offer-list">
      <RadioGroup.Root
        className="offer-list__group"
        aria-label={LIST.name}
        value={selected ?? ''}
        onValueChange={onSelect}
      >
        {recommended === undefined ? null : (
          <>
            <p className="offer-list__heading">{LIST.recommended}</p>
            <OfferRow offer={recommended} names={names} />
          </>
        )}
        {others.length === 0 ? null : (
          <>
            {recommended === undefined ? null : (
              <div className="offer-list__others">
                <p className="offer-list__heading">{LIST.others}</p>
                <p className="offer-list__order">
                  <span className="offer-list__order-icon" aria-hidden="true">
                    <Glyph name="sort-ascending" />
                  </span>
                  {LIST.order}
                </p>
              </div>
            )}
            {others.map((offer) => (
              <OfferRow key={offer.batch} offer={offer} names={names} />
            ))}
          </>
        )}
      </RadioGroup.Root>
    </div>
  );
}
