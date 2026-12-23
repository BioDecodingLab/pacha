/**
 * What the screen says about her lock: another coordinator holds a level that she asks for, or
 * her own lock lapsed (UC-06 E3 and E6, frames 237:23659, 925:142754 and 925:143103).
 */

import type { ReactNode } from 'react';

import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import type { components } from '../../../shared/api/schema.ts';
import type { SurveyPlaces } from './calls.ts';
import { freeDeployments, hourOf, levelWords } from './locks.ts';
import { LOCK_MS, type PartitionScope } from './partition-view.ts';
import { fewWords, LANDING, LOCKED, NOTICES, PHRASE } from './texts.ts';
import { Loss, type PartitionNotice } from './use-partition.ts';

type Schemas = components['schemas'];

/** What the banner of another's lock needs to name the levels and the ways on. */
export interface LockedBannerProps {
  /** The level that she asked for. */
  readonly scope: PartitionScope;
  /** The other's lock, or undefined when the core could not say whose it is. */
  readonly conflict: Schemas['LockConflict'] | undefined;
  /** Every lock of the others, which the narrower request must avoid. */
  readonly locks: readonly Schemas['LockConflict'][];
  readonly places: SurveyPlaces;
  readonly people: ReadonlyMap<string, string>;
  /** Her lapsed lock, when the level was taken while it lapsed (UC-06 E6). */
  readonly lapsed: Extract<PartitionNotice, { kind: 'lapsed' }> | undefined;
  readonly onNarrow: (deployments: readonly string[]) => void;
  readonly onRetry: () => void;
  /** Opens the options of the scope, for a level taken while her lock lapsed (UC-06 E6). */
  readonly onChangeScope: () => void;
}

/**
 * Says whose lock keeps her out and what she may still do (UC-06 E3).
 *
 * @param props - The levels, the locks and the ways on.
 * @returns The banner with its buttons.
 */
export function LockedBanner(props: LockedBannerProps): ReactNode {
  const { scope, conflict, places, lapsed } = props;
  if (conflict === undefined) {
    return (
      <>
        <div className="lock-banner">
          <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />} role="alert">
            <strong>{LOCKED.title}</strong> {LOCKED.unknown}
          </Banner>
        </div>
        <div>
          <Button variant={ButtonVariant.Soft} onClick={props.onRetry}>
            {LANDING.retry}
          </Button>
        </div>
      </>
    );
  }
  const holder = props.people.get(conflict.holder) ?? PHRASE.someone;
  const hers = levelWords([scope], places);
  const asked = levelWords([conflict.asked_for], places);
  const shared = levelWords(conflict.shared_levels, places);
  const free = freeDeployments(scope, [conflict, ...props.locks], places);
  const codes = free === undefined ? undefined : fewWords(free.map((item) => item.code));
  // The frame of a level taken while her lock lapsed offers to wait or to change the scope
  // (925:142754); the one of a level that was never hers offers the free part (237:23659).
  const ways =
    lapsed === undefined ? (
      <>
        {free === undefined || codes === undefined ? null : (
          <Button
            variant={ButtonVariant.Secondary}
            onClick={() => {
              props.onNarrow(free.map((item) => item.deployment));
            }}
          >
            {LOCKED.only(codes)}
          </Button>
        )}
        <Button variant={ButtonVariant.Text} onClick={props.onRetry}>
          {LOCKED.wait}
        </Button>
      </>
    ) : (
      <>
        <Button variant={ButtonVariant.Secondary} onClick={props.onRetry}>
          {LOCKED.wait}
        </Button>
        <Button variant={ButtonVariant.Text} onClick={props.onChangeScope}>
          {LOCKED.changeScope}
        </Button>
      </>
    );
  return (
    <div className="lock-banner">
      <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />} role="alert">
        <strong>
          {lapsed === undefined
            ? LOCKED.taken(holder, asked, hourOf(conflict.since))
            : NOTICES.takenTitle(hers)}
        </strong>
        <span className="lock-banner__text">
          {lapsed === undefined
            ? LOCKED.body(hers, shared, codes)
            : NOTICES.taken(
                hourOf(lapsed.since),
                hourOf(lapsed.since + LOCK_MS),
                holder,
                asked,
                hourOf(conflict.since),
                shared,
                lapsed.acceptedAt === undefined ? undefined : hourOf(lapsed.acceptedAt),
              )}
        </span>
        <span className="lock-banner__actions">{ways}</span>
      </Banner>
    </div>
  );
}

// The title says that her lock lapsed only when it did, and that nobody touched the level only
// when the screen saw no other coordinator on it (UC-06 E6.1, frame 925:143103).
function againTitle(loss: Loss, same: boolean, hers: string): string {
  if (loss === Loss.Taken) {
    return NOTICES.heldTitle;
  }
  if (!same) {
    return NOTICES.changedTitle;
  }
  return loss === Loss.Lapsed ? NOTICES.untouchedTitle(hers) : NOTICES.sameTitle;
}

/**
 * Says what became of her last act: a refusal of the core, or a lost lock and what PACHA did
 * about it (UC-06 E6).
 *
 * @param props - The notice and the survey's places, which name its level.
 * @returns The banner.
 */
export function NoticeBanner({
  notice,
  places,
}: {
  readonly notice: PartitionNotice;
  readonly places: SurveyPlaces;
}): ReactNode {
  if (notice.kind === 'refused') {
    return (
      <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />} role="alert">
        {notice.message}
      </Banner>
    );
  }
  if (notice.kind === 'lapsed') {
    return (
      <div className="lock-banner">
        <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />} role="alert">
          {NOTICES.lapsed}
        </Banner>
      </div>
    );
  }
  const { loss, scope, change, lostChanges, reserved } = notice;
  const figures = (side: typeof change.before): string =>
    NOTICES.counted(side.sequences, side.batches);
  const sameCounts = figures(change.before) === figures(change.after);
  let what = NOTICES.nothingChanged;
  if (!change.same) {
    what = sameCounts
      ? NOTICES.sameFigures
      : NOTICES.figures(figures(change.before), figures(change.after));
  }
  const said = reserved
    ? [NOTICES.again, what, lostChanges ? NOTICES.lostChanges : '']
    : [NOTICES.emptied, lostChanges ? NOTICES.lostForGood : ''];
  return (
    <div className="lock-banner">
      <Banner tone={BannerTone.Info} icon={<Glyph name="info" />} role="alert">
        <strong>{againTitle(loss, change.same, levelWords([scope], places))}</strong>
        <span className="lock-banner__text">{said.join(' ').trim()}</span>
      </Banner>
    </div>
  );
}
