/**
 * The media of the sequence under discussion, one on view at a time (UC-45 V5).
 *
 * A message's reference opens its medium here, a clip at the moment that the message points to.
 */

import { type ReactNode, useEffect, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { bytesOfBase64 } from '../annotate-sequence/sequence-view.ts';
import { TEXTS } from './texts.ts';
import { type NamedMedium, secondsOfDuration, type Schemas } from './view.ts';

type Shown =
  | { readonly kind: 'opening' }
  | { readonly kind: 'failed' }
  | { readonly kind: 'ready'; readonly url: string; readonly clip: boolean };

function useMediumUrl(member: PersonId, medium: string): Shown {
  const api = useLocalApi();
  const [shown, setShown] = useState<{ readonly medium: string; readonly value: Shown }>({
    medium,
    value: { kind: 'opening' },
  });
  useEffect(() => {
    let current = true;
    let url: string | undefined;
    void api.call('/media/get_medium', { member, medium }).then((result) => {
      if (!current) {
        return;
      }
      const file = result.outcome === CallOutcome.Done ? result.answer : undefined;
      if (file?.content === null || file?.content === undefined || !file.opens) {
        setShown({ medium, value: { kind: 'failed' } });
        return;
      }
      url = URL.createObjectURL(new Blob([bytesOfBase64(file.content)]));
      setShown({ medium, value: { kind: 'ready', url, clip: file.kind === 'clip' } });
    });
    return () => {
      current = false;
      // The address holds the file's bytes in memory until the page lets it go.
      if (url !== undefined) {
        URL.revokeObjectURL(url);
      }
    };
  }, [api, member, medium]);
  return shown.medium === medium ? shown.value : { kind: 'opening' };
}

function Medium({
  member,
  medium,
  instant,
}: {
  readonly member: PersonId;
  readonly medium: NamedMedium;
  readonly instant: string | null;
}): ReactNode {
  const shown = useMediumUrl(member, medium.medium);
  const start = instant === null ? 0 : secondsOfDuration(instant);
  if (shown.kind !== 'ready') {
    return (
      <p className="conversation-media__wait">
        {shown.kind === 'failed' ? TEXTS.unopened : TEXTS.opening}
      </p>
    );
  }
  // The file's own kind decides the element, since a citation alone may not say it.
  if (!shown.clip) {
    return <img className="conversation-media__shown" src={shown.url} alt={medium.name} />;
  }
  // The fragment opens the player at the cited moment. A camera-trap clip has no speech to
  // caption, so the muted player loses nothing.
  return (
    <video
      key={start}
      className="conversation-media__shown"
      src={start === 0 ? shown.url : `${shown.url}#t=${String(start)}`}
      aria-label={medium.name}
      muted
      controls
    />
  );
}

/** What the viewer draws. */
export interface SequenceMediaProps {
  readonly member: PersonId;
  readonly media: readonly NamedMedium[];
  /** The medium and moment on view; the first medium when none is chosen. */
  readonly view: Schemas['MediaReference'] | undefined;
  readonly onView: (view: Schemas['MediaReference']) => void;
  /** How many messages cite each medium. */
  readonly citations: ReadonlyMap<string, number>;
}

/**
 * Draws the medium on view and one button per medium.
 *
 * @param props - The media, the one on view and the messages that cite each.
 * @returns The viewer, or a sentence when the sequence has no media here.
 */
export function SequenceMedia({
  member,
  media,
  view,
  onView,
  citations,
}: SequenceMediaProps): ReactNode {
  const shown = media.find((each) => each.medium === view?.medium) ?? media[0];
  if (shown === undefined) {
    return <p className="conversation-note">{TEXTS.noMedia}</p>;
  }
  return (
    <div className="conversation-media">
      <Medium
        member={member}
        medium={shown}
        instant={shown.medium === view?.medium ? view.instant : null}
      />
      <div className="conversation-media__choices" role="group" aria-label={TEXTS.media}>
        {media.map((each) => {
          const count = citations.get(each.medium) ?? 0;
          return (
            <button
              key={each.medium}
              type="button"
              className="conversation-chip"
              aria-pressed={each.medium === shown.medium}
              onClick={() => {
                onView({ medium: each.medium, instant: null });
              }}
            >
              {count === 0 ? each.name : `${each.name} · ${TEXTS.cited(count)}`}
            </button>
          );
        })}
      </div>
    </div>
  );
}
