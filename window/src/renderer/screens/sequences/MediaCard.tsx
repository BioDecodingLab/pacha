/**
 * The media of one sequence (frame 976:187118): one shown large, the others as thumbnails, and
 * what the screen says when a file cannot be shown (UC-52 E2 and E3).
 */

import { type ReactNode, type RefCallback, useCallback, useState } from 'react';

import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { Notice, NoticeKind } from '../../components/Notice.tsx';
import { hashOf } from '../../shell/screen-route.ts';
import { screenId } from '../../shell/navigation.ts';
import { bytesOfBase64, takenAtLabel } from '../annotate-sequence/sequence-view.ts';
import type { Sequence } from './calls.ts';
import { SEQUENCE } from './texts.ts';
import { type MediumFace, mediumFace, peopleWords, type Schemas } from './view.ts';

// The element gets an address of the file's bytes, which holds them in memory until the element
// leaves the page, so the callback frees it with the element.
function useSource<Element extends HTMLImageElement | HTMLVideoElement>(
  content: string,
): RefCallback<Element> {
  return useCallback(
    (element: Element | null) => {
      if (element === null) {
        return;
      }
      const url = URL.createObjectURL(new Blob([bytesOfBase64(content)]));
      element.src = url;
      return () => {
        URL.revokeObjectURL(url);
      };
    },
    [content],
  );
}

function Picture({
  content,
  clip,
  name,
  className,
}: {
  readonly content: string;
  readonly clip: boolean;
  /** The words of the picture, or empty where a text beside it names it. */
  readonly name: string;
  readonly className: string;
}): ReactNode {
  const video = useSource<HTMLVideoElement>(content);
  const still = useSource<HTMLImageElement>(content);
  // A camera-trap clip has no speech to caption, so the muted player loses nothing.
  return clip ? (
    <video ref={video} className={className} aria-label={name} muted controls />
  ) : (
    <img ref={still} className={className} alt={name} />
  );
}

interface Medium {
  readonly record: Schemas['MediumRecord'];
  readonly name: string;
  readonly summary: Schemas['MediaSummary'] | undefined;
  readonly face: MediumFace;
  /** The file's content, which only a medium that shows has. */
  readonly content: string | undefined;
}

// «Foto 2» or «Vídeo 1», numbered within the sequence as the camera took them.
function mediaOf(sequence: Sequence): readonly Medium[] {
  return sequence.view.media.map((record, index) => {
    const summary = sequence.summaries.get(record.media);
    const kind = summary?.kind === 'clip' ? SEQUENCE.clip : SEQUENCE.photo;
    return {
      record,
      name: `${kind} ${String(index + 1)}`,
      summary,
      face: mediumFace(record, sequence.files.get(record.media), sequence.away.has(record.media)),
      content: sequence.files.get(record.media)?.content ?? undefined,
    };
  });
}

function Missing({ title, text }: { readonly title: string; readonly text: string }): ReactNode {
  return (
    <div className="seq-media__missing">
      <span aria-hidden="true">
        <Glyph name="warning" />
      </span>
      <p className="seq-media__missing-title">{title}</p>
      <p>{text}</p>
    </div>
  );
}

function Stage({ medium }: { readonly medium: Medium }): ReactNode {
  switch (medium.face) {
    case 'erased':
      return (
        <Missing
          title={`${medium.name} · ${SEQUENCE.erased}`}
          text={SEQUENCE.erasedBecause(medium.record.erase_reason ?? '')}
        />
      );
    case 'lost':
      return <Missing title={SEQUENCE.lostTitle(medium.name)} text={SEQUENCE.lostText} />;
    case 'binned':
      return <Missing title={SEQUENCE.binnedTitle(medium.name)} text={SEQUENCE.binnedText} />;
    case 'away':
      return <Missing title={SEQUENCE.away} text={SEQUENCE.awayText} />;
    case 'unreadable':
      return <Missing title={SEQUENCE.unreadable(medium.name)} text={SEQUENCE.unreadableText} />;
    case 'shown':
      return (
        <Picture
          content={medium.content ?? ''}
          clip={medium.summary?.kind === 'clip'}
          name={medium.name}
          className="seq-media__shown"
        />
      );
  }
}

function marks(record: Schemas['MediumRecord']): ReactNode {
  if (record.file_state === 'in the recycle bin') {
    return <Badge tone={BadgeTone.Warning}>{SEQUENCE.inBin}</Badge>;
  }
  return record.file_state === 'lost' ? (
    <Badge tone={BadgeTone.Error}>{SEQUENCE.lost}</Badge>
  ) : null;
}

/**
 * Draws the media of the sequence.
 *
 * @param props - The sequence.
 * @returns The card, with the notices of a file that cannot be shown.
 */
export function MediaCard({ sequence }: { readonly sequence: Sequence }): ReactNode {
  const media = mediaOf(sequence);
  // The page opens on the first medium with a problem, so that the reader sees it (UC-52 E2.2).
  const failing = media.findIndex((each) => each.face === 'unreadable');
  const [chosen, setChosen] = useState(Math.max(failing, 0));
  const shown = media[chosen] ?? media[0];
  if (shown === undefined) {
    return null;
  }
  const boxes = media.reduce((sum, each) => sum + each.record.boxes.length, 0);
  const tracks = new Set(media.flatMap((each) => each.record.tracks)).size;
  const taken = shown.summary?.taken_at;
  // Each failing medium keeps the sequence out of batches, so the note names them all (E2).
  const unreadable = media.filter((each) => each.face === 'unreadable').map((each) => each.name);
  return (
    <>
      <section className="seq-card seq-media" aria-label={shown.name}>
        <p className="seq-media__title">
          {SEQUENCE.medium(
            shown.summary?.kind === 'clip' ? SEQUENCE.clip : SEQUENCE.photo,
            chosen + 1,
            media.length,
          )}
          {taken === null || taken === undefined ? null : ` · ${takenAtLabel(taken)}`}
          {marks(shown.record)}
        </p>
        <Stage medium={shown} />
        <ul className="seq-media__strip">
          {media.map((each, index) => (
            <li key={each.record.media}>
              <button
                type="button"
                className="seq-media__thumb"
                aria-pressed={index === chosen}
                onClick={() => {
                  setChosen(index);
                }}
              >
                {each.face === 'shown' && each.summary?.kind !== 'clip' ? (
                  <Picture
                    content={each.content ?? ''}
                    clip={false}
                    name=""
                    className="seq-media__small"
                  />
                ) : (
                  <span className="seq-media__blank" aria-hidden="true" />
                )}
                <span>{each.name}</span>
              </button>
            </li>
          ))}
        </ul>
        <p className="seq-note">
          {boxes === 0 ? SEQUENCE.noBoxes : SEQUENCE.boxes(boxes, media.length, tracks)}
        </p>
      </section>
      {unreadable.length === 0 ? null : (
        <div className="seq-problem">
          <Notice kind={NoticeKind.Warning} icon={<Glyph name="warning" />}>
            {SEQUENCE.unreadableNote(peopleWords(unreadable), unreadable.length > 1)}
          </Notice>
          <Button
            variant={ButtonVariant.Secondary}
            icon={<Glyph name="chevron-right" />}
            onClick={() => {
              window.location.hash = hashOf(screenId('tarjetas'));
            }}
          >
            {SEQUENCE.toImport}
          </Button>
        </div>
      )}
      {media.some((each) => each.face === 'away') ? (
        <Notice kind={NoticeKind.Warning} icon={<Glyph name="warning" />}>
          {SEQUENCE.awayNote}
        </Notice>
      ) : null}
    </>
  );
}
