/**
 * The files that a waiting card of an archive asks the coordinator to decide on (UC-14 V9.4, E2.1
 * and E7.1, Figma frame 791:106368). The core reads them from the card's folder, so a folder that
 * is gone leaves no list.
 */

import type { ReactNode } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { type Loaded, useLoaded } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Glyph } from '../../components/icons.tsx';
import { dayLabel } from '../import-card/format.ts';
import { failureText } from './calls.ts';
import { timeOfDay } from './card-view.ts';
import { FAILURE_TEXTS, WAITING_TEXTS as TEXTS } from './texts.ts';

type File = components['schemas']['FileView'];

/** Why a card waits for a decision on its files. A failed clock names no file. */
export type FilesReason = Exclude<components['schemas']['WaitingReason'], 'ClockFailed'>;

/** A waiting card's folder and why the card waits. */
export interface Waiting {
  /** What the card waits for. */
  readonly reason: FilesReason;
  /** The card's folder on this computer. */
  readonly folder: string;
}

const READS = {
  OtherCameraFiles: '/media/list_files_of_other_camera',
  FilesOutsidePeriod: '/media/list_files_outside_period',
} as const satisfies Record<FilesReason, string>;

/** What the list needs. */
export interface WaitingFilesProps {
  /** The coordinator. */
  readonly person: string;
  /** The card's folder and why it waits. */
  readonly waiting: Waiting;
  /** The deployment of the card, which the two reads judge the files against. */
  readonly deployment: string;
}

/**
 * Draws the files that she decides on.
 *
 * @param props - The card's folder, its deployment and why it waits.
 * @returns The files with their times, or why the folder can no longer be read.
 */
export function WaitingFiles({ person, waiting, deployment }: WaitingFilesProps): ReactNode {
  const api = useLocalApi();
  const { reason, folder } = waiting;
  const read = useLoaded(async (): Promise<Loaded<readonly File[]>> => {
    const result = await api.call(READS[reason], {
      coordinator: person,
      card_folder: folder,
      deployment,
    });
    if (result.outcome === CallOutcome.Done) {
      return { kind: 'ready', value: result.answer };
    }
    // The core answers 422 to a folder that it cannot read.
    const gone = result.outcome === CallOutcome.Refused && result.refusal.status === 422;
    return { kind: 'failed', message: gone ? TEXTS.gone(folder) : failureText(result) };
  }, `${folder}:${deployment}`);
  return (
    <section className="import-card" aria-labelledby="card-waiting">
      <h2 id="card-waiting" className="import-card__title">
        {TEXTS.titles[reason]}
      </h2>
      {/* The core reads every file of the card for this list, which takes long on a large card. */}
      {read.kind === 'loading' ? <p role="status">{FAILURE_TEXTS.loading}</p> : null}
      {read.kind === 'failed' ? (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
          {TEXTS.unread(read.message)}
        </Banner>
      ) : null}
      {read.kind === 'ready' ? (
        <>
          <p>{TEXTS.count(read.value.length)}</p>
          <ul className="card-media__waiting">
            {read.value.map(({ file, file_name, time }) => (
              <li key={file}>
                {TEXTS.file(
                  file_name,
                  time === null ? undefined : `${dayLabel(time)} ${timeOfDay(time)}`,
                )}
              </li>
            ))}
          </ul>
        </>
      ) : null}
    </section>
  );
}
