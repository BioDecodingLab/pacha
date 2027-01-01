/**
 * The large photo of «Lote tomado» (frame 48:2109, node 48:2293): the first photo that the page
 * may show of the sequence that «Empezar a anotar» opens. The batch's media arrive only after the
 * take counts
 * ([D-414](../../../../../docs/decisions.md#phase-2-requirements-september-to-november-2026)),
 * so a grey tile stands in its place until that photo is on this computer.
 */

import { type ReactNode, useEffect, useEffectEvent, useRef, useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { ShellList } from '../../../shared/api/shell-lists.ts';
import type { PersonId } from '../../api/current-person.tsx';
import { useListChanges, useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { Glyph } from '../../components/icons.tsx';
import { asksForFile } from '../annotate-sequence/sequence-view.ts';
import { useMediumFile } from '../annotate-sequence/use-medium-file.ts';
import { TAKEN } from './texts.ts';
import './take-a-batch.css';

type Schemas = components['schemas'];

// The identifier of the first photo to show of the sequence that the canvas would open. A photo
// in «Papelera» or erased is left out, as the canvas leaves it out (UC-02 E14, asksForFile). The
// answer is undefined for a sequence with no such photo, for no sequence left and until the first
// read ends. A failed read says nothing of the sequence, so it keeps what the earlier read found.
function useFirstPhoto(person: PersonId, assignment: string): string | undefined {
  const api = useLocalApi();
  const [photo, setPhoto] = useState<string | undefined>(undefined);
  const latest = useRef(0);

  async function read(): Promise<void> {
    latest.current += 1;
    const mine = latest.current;
    const next = await api.call('/annotation/get_next_sequence', {
      annotator: person,
      assignment,
    });
    if (mine === latest.current && next.outcome === CallOutcome.Done) {
      setPhoto(
        next.answer?.media.find((medium) => medium.kind === 'still' && asksForFile(medium))?.medium,
      );
    }
  }

  // The first read runs when the page shows; an effect event gives it the latest client and
  // person without making each new client a new read.
  const first = useEffectEvent(read);
  useEffect(() => {
    void first();
  }, []);
  // The copy of the media is a background task, so each of its steps is a change of that list
  // ([D-1059](../../../../../docs/decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).
  useListChanges(ShellList.BackgroundTasks, () => {
    void read();
  });
  return photo;
}

function Tile(): ReactNode {
  return (
    <span className="taken__tile" aria-hidden="true">
      <Glyph name="camera" />
    </span>
  );
}

interface PhotoFileProps {
  readonly person: PersonId;
  readonly medium: string;
}

// The photo of one medium. get_medium fetches the file from the cloud store when this computer
// holds none, and gives no bytes only when that store does not answer, lacks the file or holds
// another in its place (UC-02 E1.1), so a later read may succeed and a change of the background
// work asks for one. A change that comes while a read runs waits for its end, because a second
// read would drop the first one and could fetch the same file twice.
function PhotoFile({ person, medium }: PhotoFileProps): ReactNode {
  // The changes heard so far, and how many of them came before the current read began. The
  // second count also names that read for useMediumFile.
  const [heard, setHeard] = useState(0);
  const [heardAtRead, setHeardAtRead] = useState(0);
  // Set when the page cannot draw the bytes that get_medium gave, so no broken image shows.
  const [undrawable, setUndrawable] = useState(false);
  const shown = useMediumFile(person, { medium }, heardAtRead);
  useListChanges(ShellList.BackgroundTasks, () => {
    setHeard((before) => before + 1);
  });
  // A read that ended without a photo starts again if a change came since it began.
  if ((shown.kind === 'failed' || shown.kind === 'broken') && heard > heardAtRead) {
    setHeardAtRead(heard);
  }
  if (shown.kind !== 'ready' || undrawable) {
    return <Tile />;
  }
  return (
    <img
      className="taken__image"
      src={shown.url}
      alt={TAKEN.photo}
      onError={() => {
        setUndrawable(true);
      }}
    />
  );
}

/** What the photo needs. */
export interface TakenPhotoProps {
  /** The person who holds the assignment, whom each read names. */
  readonly person: PersonId;
  /** The assignment that the take issued, or undefined when the core could not read it. */
  readonly assignment: Schemas['AssignmentSummary'] | undefined;
}

// The reads of one assignment, apart so that they start only once the assignment is known.
function AssignmentPhoto({
  person,
  assignment,
}: {
  readonly person: PersonId;
  readonly assignment: string;
}): ReactNode {
  const medium = useFirstPhoto(person, assignment);
  return medium === undefined ? (
    <Tile />
  ) : (
    <PhotoFile key={medium} person={person} medium={medium} />
  );
}

/**
 * Draws the large photo of the new assignment, or the tile that stands in until it arrives.
 *
 * @param props - The person and her new assignment.
 * @returns The column beside the cards.
 */
export function TakenPhoto({ person, assignment }: TakenPhotoProps): ReactNode {
  return (
    <div className="taken__photo">
      {assignment === undefined ? (
        <Tile />
      ) : (
        <AssignmentPhoto
          key={assignment.assignment}
          person={person}
          assignment={assignment.assignment}
        />
      )}
    </div>
  );
}
