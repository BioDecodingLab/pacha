/**
 * The band of the list that names the assignment silent the longest, with the way to replace its
 * person (frame 52:2737; UC-07 V6).
 *
 * PACHA changes nothing by itself (D-519), so the band only says what it knows and offers the act.
 * Each row of the list names its own silent people, so one band is enough.
 */

import { type MouseEvent, type ReactNode, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { useLoaded } from '../../api/loaded.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { type BatchRow, namesOf } from '../batches/follow-view.ts';
import type { ActedAssignment } from './PersonActDialog.tsx';
import { PEOPLE, SILENT } from './texts.ts';
import { dayWord } from './view.ts';

/** What the band takes. */
export interface SilentBannerProps {
  readonly coordinator: PersonId;
  readonly rows: readonly BatchRow[];
  /** Each person's display name, by identifier. */
  readonly people: ReadonlyMap<string, string>;
  /** Opens the replacement of the silent person, with the button that gets the focus back. */
  readonly onReplace: (batch: string, assignment: ActedAssignment, opener: HTMLElement) => void;
}

/**
 * Draws the band, or nothing when no assignment is silent.
 *
 * @param props - The coordinator, the rows of the list, the names and the replacement.
 * @returns The band, or null.
 */
export function SilentBanner({
  coordinator,
  rows,
  people,
  onReplace,
}: SilentBannerProps): ReactNode {
  const api = useLocalApi();
  const [longest] = rows
    .flatMap(({ summary, figures }) =>
      figures.silent_assignments.map((silent) => ({ ...silent, code: summary.code })),
    )
    .sort((first, second) => first.since.localeCompare(second.since));
  // The count can fall while the silence stays the longest, as other people's answers make fields
  // Final. Each new reading of the list therefore reads the count again (UC-07 V6, D-519).
  const [listing, setListing] = useState({ rows, reading: 0 });
  if (listing.rows !== rows) {
    setListing({ rows, reading: listing.reading + 1 });
  }
  const read = useLoaded(async () => {
    if (longest === undefined) {
      return { kind: 'ready', value: undefined };
    }
    const listed = await api.call('/annotation/list_open_assignments', {
      member: coordinator,
      holder: longest.person,
    });
    // The band stands without the count when the core cannot give it.
    const found =
      listed.outcome === CallOutcome.Done
        ? listed.answer.find((each) => each.assignment === longest.assignment)
        : undefined;
    return {
      kind: 'ready',
      value: { of: longest.assignment, left: found?.sequences_left ?? null },
    };
  }, String(listing.reading));
  if (longest === undefined) {
    return null;
  }
  const name = namesOf([longest.person], people);
  // useLoaded keeps the last answer while a new one loads, so only this assignment's count shows.
  const left =
    read.kind === 'ready' && read.value?.of === longest.assignment ? read.value.left : null;
  return (
    <Banner tone={BannerTone.Warning} icon={<Glyph name="clock" />}>
      <div className="batches-notice batch-list__silent">
        <span>
          <strong>{SILENT.title(name, longest.code, dayWord(longest.since))}</strong>
          {left === null ? '' : `${SILENT.left(left)} `}
          {SILENT.note}
        </span>
        <Button
          variant={ButtonVariant.Secondary}
          icon={<Glyph name="arrow-right" />}
          onClick={(event: MouseEvent<HTMLButtonElement>) => {
            onReplace(
              longest.batch,
              { assignment: longest.assignment, holder: longest.person },
              event.currentTarget,
            );
          }}
        >
          {PEOPLE.replace(name)}
        </Button>
      </div>
    </Banner>
  );
}
