/**
 * One medium of a card: its picture, its name and, for a clip, its length (Figma frame
 * 137:13475). A still opens through get_medium; a clip shows its mark without opening the whole
 * file, and a medium whose file is gone shows its state in words.
 */

import type { ReactNode } from 'react';

import { Glyph } from '../../components/icons.tsx';
import { useMediumFile } from '../annotate-sequence/use-medium-file.ts';
import { durationSeconds } from '../import-card/format.ts';
import type { Medium } from './card-view.ts';
import { CARD_TEXTS } from './texts.ts';

// The states in which no file of the medium can open on this computer.
const NO_FILE: ReadonlySet<string> = new Set([
  'NotOnThisComputer',
  'Missing',
  'InRecycleBin',
  'Erased',
]);

/**
 * Writes the length of a clip as minutes and seconds.
 *
 * @param duration - The length as the core sends it, or null.
 * @returns Text such as «0:15», or the empty text.
 */
export function clipLength(duration: string | null): string {
  const seconds = duration === null ? undefined : durationSeconds(duration);
  if (seconds === undefined) {
    return '';
  }
  const whole = Math.round(seconds);
  return `${String(Math.floor(whole / 60))}:${String(whole % 60).padStart(2, '0')}`;
}

function Still({ person, medium, name, noteId }: PictureProps): ReactNode {
  const file = useMediumFile(person, { medium: medium.medium });
  if (file.kind === 'ready') {
    return <img className="media-picture__image" src={file.url} alt={name} />;
  }
  return (
    <span className="media-picture__note" id={noteId}>
      {file.kind === 'opening' || file.kind === 'again' ? CARD_TEXTS.opening : CARD_TEXTS.failed}
    </span>
  );
}

/** What the picture of a medium needs. */
export interface PictureProps {
  /** The person who looks. */
  readonly person: string;
  /** The medium. */
  readonly medium: Medium;
  /** The picture's accessible name, such as «Foto 14:12:18». */
  readonly name: string;
  /**
   * The id of the words that stand in place of the picture, such as «Abriendo…», so that a
   * button around the picture can put them in its name. A clip's note takes none, since it is
   * the picture's own name, which the button's name holds already.
   */
  readonly noteId?: string | undefined;
}

/**
 * Draws the picture of a medium, or says why none shows.
 *
 * @param props - The medium and its name.
 * @returns The picture.
 */
export function Picture({ person, medium, name, noteId }: PictureProps): ReactNode {
  const gone = medium.status !== null && NO_FILE.has(medium.status) ? medium.status : undefined;
  return (
    <span className="media-picture">
      {gone !== undefined ? (
        <span className="media-picture__note" id={noteId}>
          {CARD_TEXTS.statuses[gone]}
        </span>
      ) : medium.kind === 'clip' ? (
        <span className="media-picture__note">
          <Glyph name="film" />
          {name}
        </span>
      ) : (
        <Still person={person} medium={medium} name={name} noteId={noteId} />
      )}
    </span>
  );
}
