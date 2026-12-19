/**
 * The stage of the annotation canvas: the shown photo or clip, its zoom, its view filter and
 * the magnifier (UC-02 step 2; Figma frames 46:841 and 47:2461).
 *
 * The stage asks get_medium for the file and shows it from a blob: address made from the bytes,
 * so the page reads no folder of the computer and the rule of get_medium on files in the
 * recycle bin applies to every medium (D-1049, ADR-0013). Each tool changes only the view.
 */

import { type CSSProperties, type ReactNode, type RefObject, useEffect, useState } from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import {
  asksForFile,
  bytesOfBase64,
  type CanvasMedium,
  type Levels,
  levelsOfLuminance,
  type ViewSettings,
  viewFilter,
} from './sequence-view.ts';
import { TEXTS } from './texts.ts';

/** How far the magnifier enlarges what lies under the pointer. */
export const MAGNIFICATION = 2.5;

/** The radius of the magnifier's circle, in CSS pixels, as frame 47:2461 draws it. */
export const LENS_RADIUS = 94;

/** What the stage shows of its medium. */
type Shown =
  | { readonly kind: 'opening' }
  | { readonly kind: 'failed' }
  | { readonly kind: 'ready'; readonly url: string };

/** What the stage needs. */
export interface MediaStageProps {
  /** The person who annotates, who asks for the medium (UC-02 E1.1). */
  readonly annotator: string;
  /** The medium on the stage. */
  readonly medium: CanvasMedium;
  /** The line above the stage, which also names the medium for a screen reader. */
  readonly line: string;
  /** The zoom, in per cent of the fitted view. */
  readonly zoom: number;
  /** Her brightness, contrast and night levels. */
  readonly view: ViewSettings;
  /** Whether the magnifier follows the pointer. */
  readonly magnifier: boolean;
  /** The clip's speed, which every clip she opens keeps, such as 0.5 for half speed. */
  readonly speed: number;
  /** The clip's element, which the controls play and pause. */
  readonly videoRef: RefObject<HTMLVideoElement | null>;
  /** Called when the clip starts or stops playing. */
  readonly onPlayingChange: (playing: boolean) => void;
}

/** The rectangle where a photo shows inside its box, with `object-fit: contain`. */
interface Fitted {
  readonly left: number;
  readonly top: number;
  readonly width: number;
  readonly height: number;
}

/**
 * Finds where a photo shows inside its box when it fits the box whole.
 *
 * @param natural - The photo's own width and height.
 * @param box - The box's width and height.
 * @returns The photo's rectangle inside the box.
 */
export function fittedRect(
  natural: { readonly width: number; readonly height: number },
  box: { readonly width: number; readonly height: number },
): Fitted {
  const scale = Math.min(box.width / natural.width, box.height / natural.height);
  const width = natural.width * scale;
  const height = natural.height * scale;
  return { left: (box.width - width) / 2, top: (box.height - height) / 2, width, height };
}

/**
 * Places the magnifier's background, so the lens shows the point under the pointer enlarged.
 *
 * @param fitted - Where the photo shows in its box.
 * @param pointer - The pointer's position in the box.
 * @returns The background's size and position, or undefined when the pointer is off the photo.
 */
export function lensBackground(
  fitted: Fitted,
  pointer: { readonly x: number; readonly y: number },
): { readonly size: string; readonly position: string } | undefined {
  const x = pointer.x - fitted.left;
  const y = pointer.y - fitted.top;
  if (x < 0 || y < 0 || x > fitted.width || y > fitted.height) {
    return undefined;
  }
  const size = `${String(fitted.width * MAGNIFICATION)}px ${String(fitted.height * MAGNIFICATION)}px`;
  const left = LENS_RADIUS - x * MAGNIFICATION;
  const top = LENS_RADIUS - y * MAGNIFICATION;
  return { size, position: `${String(left)}px ${String(top)}px` };
}

// A sample of 64 by 64 points is enough to find the 2nd and the 98th percentiles of a photo.
const SAMPLE_SIDE = 64;

// Reads the luminance of a sample of the element's points; undefined where no canvas exists.
function sampleLevels(element: HTMLImageElement | HTMLVideoElement): Levels | undefined {
  const canvas = document.createElement('canvas');
  canvas.width = SAMPLE_SIDE;
  canvas.height = SAMPLE_SIDE;
  const context = canvas.getContext('2d', { willReadFrequently: true });
  if (context === null) {
    return undefined;
  }
  context.drawImage(element, 0, 0, SAMPLE_SIDE, SAMPLE_SIDE);
  const { data } = context.getImageData(0, 0, SAMPLE_SIDE, SAMPLE_SIDE);
  const luminances: number[] = [];
  for (let index = 0; index + 2 < data.length; index += 4) {
    // The weights of ITU-R BT.709, which the sRGB colours of a browser use.
    const red = data[index] ?? 0;
    const green = data[index + 1] ?? 0;
    const blue = data[index + 2] ?? 0;
    luminances.push((0.2126 * red + 0.7152 * green + 0.0722 * blue) / 255);
  }
  return levelsOfLuminance(luminances);
}

// Asks get_medium for the file and keeps its blob: address while the medium shows.
function useMediumFile(annotator: string, medium: CanvasMedium): Shown {
  const api = useLocalApi();
  const [shown, setShown] = useState<{ readonly id: string; readonly value: Shown }>({
    id: medium.medium,
    value: { kind: 'opening' },
  });
  useEffect(() => {
    let current = true;
    let url: string | undefined;
    void api
      .call('/media/get_medium', { member: annotator, medium: medium.medium })
      .then((result) => {
        if (!current) {
          return;
        }
        const file = result.outcome === CallOutcome.Done ? result.answer : undefined;
        if (file?.content === null || file?.content === undefined || !file.opens) {
          setShown({ id: medium.medium, value: { kind: 'failed' } });
          return;
        }
        url = URL.createObjectURL(new Blob([bytesOfBase64(file.content)]));
        setShown({ id: medium.medium, value: { kind: 'ready', url } });
      });
    return () => {
      current = false;
      // The address holds the file's bytes in memory until the page lets it go.
      if (url !== undefined) {
        URL.revokeObjectURL(url);
      }
    };
  }, [api, annotator, medium.medium]);
  return shown.id === medium.medium ? shown.value : { kind: 'opening' };
}

/**
 * Draws the stage with the medium, or the mark that stands in its place.
 *
 * @returns The stage.
 */
export function MediaStage(props: MediaStageProps): ReactNode {
  const { medium, line } = props;
  if (!asksForFile(medium)) {
    const erased = medium.state === 'erased';
    return (
      <div className="annotate-stage__place annotate-stage__place--hidden" role="status">
        {erased ? (
          <>
            <span className="annotate-stage__erased" aria-hidden="true">
              {TEXTS.erased}
            </span>
            <span className="visually-hidden">{TEXTS.erasedLabel(medium.kind)}</span>
          </>
        ) : (
          <p>{TEXTS.inTheBin(medium.kind)}</p>
        )}
        <p className="annotate-stage__line">{line}</p>
      </div>
    );
  }
  return <ShownMedium key={medium.medium} {...props} />;
}

function ShownMedium({
  annotator,
  medium,
  line,
  zoom,
  view,
  magnifier,
  speed,
  videoRef,
  onPlayingChange,
}: MediaStageProps): ReactNode {
  const shown = useMediumFile(annotator, medium);
  // Each clip gets a new element, which starts at its default speed, so the stage sets her speed
  // on every clip it shows. The default speed holds her speed if the element loads again.
  useEffect(() => {
    const video = videoRef.current;
    if (video !== null) {
      video.defaultPlaybackRate = speed;
      video.playbackRate = speed;
    }
  }, [videoRef, speed, shown.kind]);
  const [broken, setBroken] = useState(false);
  const [levels, setLevels] = useState<Levels | undefined>(undefined);
  const [lens, setLens] = useState<{ readonly size: string; readonly position: string }>();
  const [lensAt, setLensAt] = useState<{ readonly x: number; readonly y: number }>();
  const filter = viewFilter(view, levels);
  if (shown.kind === 'opening') {
    return (
      <div className="annotate-stage__place" role="status">
        <p>{TEXTS.opening(medium.kind)}</p>
      </div>
    );
  }
  if (shown.kind === 'failed' || broken) {
    return (
      <div className="annotate-stage__place annotate-stage__place--failed" role="alert">
        <p>{TEXTS.doesNotOpen(medium.kind)}</p>
        <p className="annotate-stage__line">{line}</p>
      </div>
    );
  }
  const sized: CSSProperties = { width: `${String(zoom)}%`, height: `${String(zoom)}%` };
  // The view's filter sits on the medium and on the lens's enlarged photo, never on their box.
  // On the box, the night levels would also stretch the lens's ring and shadow into a dark banded
  // halo over the fur, which frame 47:2461 does not draw (D-1117).
  const filtered: CSSProperties = { filter };
  if (medium.kind === 'clip') {
    return (
      <div className="annotate-stage__box" style={sized}>
        <video
          ref={videoRef}
          className="annotate-stage__medium"
          style={filtered}
          src={shown.url}
          aria-label={line}
          muted
          playsInline
          onLoadedData={(event) => {
            setLevels(sampleLevels(event.currentTarget));
          }}
          onPlay={() => {
            onPlayingChange(true);
          }}
          onPause={() => {
            onPlayingChange(false);
          }}
          onError={() => {
            setBroken(true);
          }}
        />
      </div>
    );
  }
  return (
    <div
      className="annotate-stage__box"
      style={sized}
      onPointerMove={(event) => {
        if (!magnifier) {
          return;
        }
        const image = event.currentTarget.querySelector('img');
        if (image === null || image.naturalWidth === 0) {
          return;
        }
        const box = event.currentTarget.getBoundingClientRect();
        const pointer = { x: event.clientX - box.left, y: event.clientY - box.top };
        const fitted = fittedRect(
          { width: image.naturalWidth, height: image.naturalHeight },
          { width: box.width, height: box.height },
        );
        setLens(lensBackground(fitted, pointer));
        setLensAt(pointer);
      }}
      onPointerLeave={() => {
        setLens(undefined);
      }}
    >
      <img
        className="annotate-stage__medium"
        style={filtered}
        src={shown.url}
        alt={line}
        onLoad={(event) => {
          setLevels(sampleLevels(event.currentTarget));
        }}
        onError={() => {
          setBroken(true);
        }}
      />
      {magnifier && lens !== undefined && lensAt !== undefined ? (
        <div
          className="annotate-stage__lens"
          aria-hidden="true"
          style={{ left: lensAt.x - LENS_RADIUS, top: lensAt.y - LENS_RADIUS }}
        >
          <div
            className="annotate-stage__lens-photo"
            style={{
              backgroundImage: `url(${shown.url})`,
              backgroundSize: lens.size,
              backgroundPosition: lens.position,
              filter,
            }}
          />
        </div>
      ) : null}
    </div>
  );
}
