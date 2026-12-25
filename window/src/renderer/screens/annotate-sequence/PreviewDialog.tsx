/**
 * The frames of one animal, which «Ver» shows before she answers: only the frames on which the
 * detector found it, each with its box, and no other animal (UC-02 V5).
 *
 * The dialog reads the frames with get_animal_preview and each medium with get_medium. It plays
 * the frames once as it opens, until she pauses them or the last one shows (UC-02 V5.2). With
 * reduced motion set, it opens on the first frame and plays only when she asks.
 */

import { Dialog } from 'radix-ui';
import { type ReactNode, useEffect, useRef, useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { type Loaded, useLoaded } from '../surveys/loading.ts';
import { failure } from './failure.ts';
import { PREVIEW_TEXTS } from './proposal-texts.ts';
import { durationSeconds } from './preview-rules.ts';
import type { MediaView } from './sequence-view.ts';
import { useMediumFile } from './use-medium-file.ts';

import '../../components/dialog.css';
import './end-batch.css';
import './proposals.css';

type Preview = components['schemas']['AnimalPreview'];
type BoxView = components['schemas']['BoxView'];

/** How long each frame stays on screen while the frames play, in milliseconds. */
export const FRAME_MILLISECONDS = 700;

/** What the dialog needs. */
export interface PreviewDialogProps {
  /** The person who annotates. */
  readonly annotator: string;
  /** The sequence on the canvas. */
  readonly sequence: string;
  /** The animal's track. */
  readonly track: string;
  /** The animal's name, such as «Animal 2». */
  readonly animal: string;
  /** The media of the sequence, which the frames are part of. */
  readonly media: readonly MediaView[];
  /** Closes the dialog. */
  readonly onClose: () => void;
  /** Where the focus goes once the dialog closes. */
  readonly returnTo: () => HTMLElement | null;
}

/**
 * Draws the dialog of the frames of one animal.
 *
 * @param props - The sequence, the animal and how to close.
 * @returns The dialog.
 */
export function PreviewDialog({
  annotator,
  sequence,
  track,
  animal,
  media,
  onClose,
  returnTo,
}: PreviewDialogProps): ReactNode {
  const api = useLocalApi();
  const read = useLoaded<Preview>(async () => {
    const result = await api.call('/annotation/get_animal_preview', {
      annotator,
      sequence,
      track,
    });
    return result.outcome === CallOutcome.Done
      ? { kind: 'ready', value: result.answer }
      : { kind: 'failed', message: failure(result) };
  }, `${annotator}/${sequence}/${track}`);
  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open) {
          onClose();
        }
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-veil">
          {/* The dialog has no Radix trigger, so the focus is sent back by hand, or it would
              fall to the page, where no key of the screen works (WCAG 2.2, 2.4.3; D-1106). */}
          <Dialog.Content
            className="end-dialog"
            onCloseAutoFocus={(event) => {
              event.preventDefault();
              returnTo()?.focus();
            }}
          >
            <Dialog.Title className="end-dialog__title">{PREVIEW_TEXTS.title(animal)}</Dialog.Title>
            <Dialog.Description className="end-dialog__text">
              {PREVIEW_TEXTS.subtitle}
            </Dialog.Description>
            <PreviewBody read={read} annotator={annotator} animal={animal} media={media} />
            <Button variant={ButtonVariant.Soft} onClick={onClose}>
              {PREVIEW_TEXTS.close}
            </Button>
          </Dialog.Content>
        </Dialog.Overlay>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

function PreviewBody({
  read,
  annotator,
  animal,
  media,
}: {
  readonly read: Loaded<Preview>;
  readonly annotator: string;
  readonly animal: string;
  readonly media: readonly MediaView[];
}): ReactNode {
  if (read.kind === 'loading') {
    return <p role="status">{PREVIEW_TEXTS.loading}</p>;
  }
  if (read.kind === 'failed') {
    return (
      <p role="alert">
        {PREVIEW_TEXTS.failed} {read.message}
      </p>
    );
  }
  if (read.value.frames.length === 0) {
    return <p role="status">{PREVIEW_TEXTS.none}</p>;
  }
  return <Frames frames={read.value.frames} annotator={annotator} animal={animal} media={media} />;
}

function Frames({
  frames,
  annotator,
  animal,
  media,
}: {
  readonly frames: readonly BoxView[];
  readonly annotator: string;
  readonly animal: string;
  readonly media: readonly MediaView[];
}): ReactNode {
  const [at, setAt] = useState(0);
  // Motion that starts by itself respects the reduced-motion setting (CODING_RULES section 3).
  const [playing, setPlaying] = useState(
    () => !window.matchMedia('(prefers-reduced-motion: reduce)').matches,
  );
  const last = frames.length - 1;
  useEffect(() => {
    if (!playing) {
      return undefined;
    }
    const timer = setTimeout(() => {
      if (at < last) {
        setAt(at + 1);
      } else {
        setPlaying(false);
      }
    }, FRAME_MILLISECONDS);
    return () => {
      clearTimeout(timer);
    };
  }, [playing, at, last]);
  const frame = frames[at];
  const medium = media.find((one) => one.medium === frame?.medium);
  return (
    <>
      <div className="preview__frame">
        {frame === undefined || medium === undefined ? null : (
          <Frame
            key={frame.medium}
            annotator={annotator}
            medium={medium}
            frame={frame}
            label={PREVIEW_TEXTS.frameImage(animal, at + 1, frames.length)}
          />
        )}
      </div>
      <p className="preview__count" aria-live="polite">
        {PREVIEW_TEXTS.frame(at + 1, frames.length)}
      </p>
      <div className="preview__controls">
        <Button
          variant={ButtonVariant.Text}
          icon={<Glyph name="caret-line-left" />}
          disabled={at === 0}
          onClick={() => {
            setPlaying(false);
            setAt(at - 1);
          }}
        >
          {PREVIEW_TEXTS.previous}
        </Button>
        <Button
          variant={ButtonVariant.Soft}
          icon={<Glyph name={playing ? 'player-pause' : 'player-play'} />}
          onClick={() => {
            // A preview that ended starts again from the first frame.
            if (!playing && at === last) {
              setAt(0);
            }
            setPlaying(!playing);
          }}
        >
          {playing ? PREVIEW_TEXTS.pause : PREVIEW_TEXTS.play}
        </Button>
        <Button
          variant={ButtonVariant.Text}
          icon={<Glyph name="caret-line-right" />}
          disabled={at >= last}
          onClick={() => {
            setPlaying(false);
            setAt(at + 1);
          }}
        >
          {PREVIEW_TEXTS.next}
        </Button>
      </div>
    </>
  );
}

function Frame({
  annotator,
  medium,
  frame,
  label,
}: {
  readonly annotator: string;
  readonly medium: MediaView;
  readonly frame: BoxView;
  readonly label: string;
}): ReactNode {
  const shown = useMediumFile(annotator, medium);
  const seconds = durationSeconds(frame.instant);
  const video = useRef<HTMLVideoElement>(null);
  // Frames of one clip share a video, which loads once, so each later frame seeks here.
  useEffect(() => {
    if (video.current !== null) {
      video.current.currentTime = seconds;
    }
  }, [seconds]);
  const lost = shown.kind === 'failed' || shown.kind === 'broken';
  if (shown.kind !== 'ready') {
    return (
      <p role={lost ? 'alert' : 'status'}>{lost ? PREVIEW_TEXTS.failed : PREVIEW_TEXTS.loading}</p>
    );
  }
  return (
    <div className="preview__picture">
      {medium.kind === 'clip' ? (
        <video
          ref={video}
          src={shown.url}
          aria-label={label}
          muted
          playsInline
          onLoadedMetadata={(event) => {
            event.currentTarget.currentTime = seconds;
          }}
        />
      ) : (
        <img src={shown.url} alt={label} />
      )}
      <span
        className="preview__box"
        aria-hidden="true"
        style={{
          left: `${String(frame.box.bbox_x * 100)}%`,
          top: `${String(frame.box.bbox_y * 100)}%`,
          width: `${String(frame.box.bbox_width * 100)}%`,
          height: `${String(frame.box.bbox_height * 100)}%`,
        }}
      />
    </div>
  );
}
