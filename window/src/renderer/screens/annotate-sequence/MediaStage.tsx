/**
 * The stage of the annotation canvas: the shown photo or clip, its zoom, its view filter and
 * the magnifier (UC-02 step 2; Figma frames 46:841 and 47:2461).
 *
 * The stage asks get_medium for the file and shows it from a blob: address made from the bytes,
 * so the page reads no folder of the computer and the rule of get_medium on files in the
 * recycle bin applies to every medium (D-1049, ADR-0013). Each tool changes only the view.
 */

import {
  type CSSProperties,
  type ReactNode,
  type RefObject,
  useEffect,
  useState,
  useEffectEvent,
} from 'react';

import {
  asksForFile,
  type CanvasMedium,
  type Levels,
  levelsOfLuminance,
  type ViewSettings,
  viewFilter,
} from './sequence-view.ts';
import { TEXTS } from './texts.ts';
import { Glyph } from '../../components/icons.tsx';
import { OFFLINE_TEXTS, REPAIR_TEXTS } from './changes-texts.ts';
import './changes.css';
import { useMediumFile } from './use-medium-file.ts';

/** How far the magnifier enlarges what lies under the pointer. */
export const MAGNIFICATION = 2.5;

/** The radius of the magnifier's circle, in CSS pixels, as frame 47:2461 draws it. */
export const LENS_RADIUS = 94;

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
  /** The boxes of the animals on this medium, which a photo draws over itself. */
  readonly boxes?: readonly StageBox[];
  /** Her boxes over the medium, which she can change; they replace the fixed boxes. */
  readonly overlay?: ReactNode;
  /** Takes the width and height of the medium in pixels once the stage opens it. */
  readonly onSize?: (medium: string, size: { width: number; height: number }) => void;
  /** Where in the clip she is, in milliseconds, which a paused clip shows. */
  readonly clipTime?: number | undefined;
  /** Follows the clip while it plays. */
  readonly onClipTime?: (milliseconds: number) => void;
  /** Takes the length of the clip, in milliseconds. */
  readonly onClipLength?: (medium: string, milliseconds: number) => void;
  /** Called once when the medium did not open twice (UC-02 E1 step 2). */
  readonly onBroken?: ((medium: string, held: boolean) => void) | undefined;
  /** The medium's number among those of its kind, which the words of a failed file name. */
  readonly place: { readonly number: number; readonly count: number };
  /** Whether the file waits for the connection, so the stage does not call it broken. */
  readonly waits?: boolean | undefined;
}

/** One animal's box on one medium, with the label that the stage writes over it. */
export interface StageBox {
  /** The medium that the box is on. */
  readonly medium: string;
  /** The animal's name, and its species once one stands out, such as «Animal 1 · tapir 92 %». */
  readonly label: string;
  /** The box, as fractions of the photo's width and height. */
  readonly box: {
    readonly bbox_x: number;
    readonly bbox_y: number;
    readonly bbox_width: number;
    readonly bbox_height: number;
  };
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
  boxes = [],
  overlay,
  onSize,
  clipTime,
  onClipTime,
  onClipLength,
  onBroken,
  place,
  waits = false,
}: MediaStageProps): ReactNode {
  // The photo's width over its height, by which the layer of the boxes matches the fitted photo.
  const [ratio, setRatio] = useState<number>();
  // The page may fail to decode a file that the core handed over, which PACHA fetches once more
  // before it counts as broken, as for a file that the core says does not open (UC-02 E1).
  const [decodeFailures, setDecodeFailures] = useState(0);
  // The end of a wait asks for the file once more, so it shows without a move of hers.
  const [waited, setWaited] = useState(waits);
  const [returns, setReturns] = useState(0);
  if (waited !== waits) {
    setWaited(waits);
    if (!waits) {
      setReturns((count) => count + 1);
    }
  }
  const shown = useMediumFile(annotator, medium, Math.min(decodeFailures, 1) + 2 * returns);
  const broken = decodeFailures >= 2;
  const lost = broken || shown.kind === 'broken';
  const report = useEffectEvent(() =>
    onBroken?.(medium.medium, shown.kind === 'broken' ? shown.held : true),
  );
  useEffect(() => {
    if (lost) {
      report();
    }
  }, [lost]);
  // Each clip gets a new element, which starts at its default speed, so the stage sets her speed
  // on every clip it shows. The default speed holds her speed if the element loads again.
  useEffect(() => {
    const video = videoRef.current;
    if (video !== null) {
      video.defaultPlaybackRate = speed;
      video.playbackRate = speed;
    }
  }, [videoRef, speed, shown.kind]);
  // A paused clip stands on the frame of the timeline; a playing clip leads it.
  useEffect(() => {
    const video = videoRef.current;
    if (
      video !== null &&
      clipTime !== undefined &&
      video.paused &&
      Math.abs(video.currentTime * 1000 - clipTime) > 50
    ) {
      video.currentTime = clipTime / 1000;
    }
  }, [videoRef, clipTime, shown.kind]);
  const [levels, setLevels] = useState<Levels | undefined>(undefined);
  const [lens, setLens] = useState<{ readonly size: string; readonly position: string }>();
  const [lensAt, setLensAt] = useState<{ readonly x: number; readonly y: number }>();
  const filter = viewFilter(view, levels);
  // The stage explains the second fetch also when the page, not the core, could not open it.
  if (shown.kind === 'again' || (decodeFailures === 1 && shown.kind === 'opening')) {
    return (
      <div className="annotate-stage__place" role="status">
        <span className="change-stage__icon" aria-hidden="true">
          <Glyph name="warning" />
        </span>
        <p>{REPAIR_TEXTS.failedTitle(medium.kind, place.number, place.count)}</p>
        <p className="annotate-stage__line">{REPAIR_TEXTS.explain(medium.kind)}</p>
        <p className="change-again__band">
          <Glyph name="arrows-clockwise" />
          {REPAIR_TEXTS.again(medium.kind, place.number)}
        </p>
      </div>
    );
  }
  if (shown.kind === 'opening') {
    return (
      <div className="annotate-stage__place" role="status">
        <p>{TEXTS.opening(medium.kind)}</p>
      </div>
    );
  }
  if (waits && lost) {
    // A file that waits is not broken, so the stage says what it waits for (UC-02 E3 step 2).
    return (
      <div className="annotate-stage__place" role="status">
        <p>{OFFLINE_TEXTS.awaited(medium.kind)}</p>
        <p className="annotate-stage__line">{line}</p>
      </div>
    );
  }
  if (shown.kind === 'failed' || shown.kind === 'broken' || broken) {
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
            const video = event.currentTarget;
            setLevels(sampleLevels(video));
            if (video.videoHeight > 0) {
              setRatio(video.videoWidth / video.videoHeight);
              onSize?.(medium.medium, { width: video.videoWidth, height: video.videoHeight });
            }
            onClipLength?.(medium.medium, video.duration * 1000);
          }}
          onTimeUpdate={(event) => {
            if (!event.currentTarget.paused) {
              onClipTime?.(event.currentTarget.currentTime * 1000);
            }
          }}
          onPlay={() => {
            onPlayingChange(true);
          }}
          onPause={(event) => {
            onPlayingChange(false);
            // The last time update comes before the shown frame, so a box that she draws after
            // a pause would go to an earlier one (UC-02 V9).
            onClipTime?.(event.currentTarget.currentTime * 1000);
          }}
          onError={() => {
            setDecodeFailures((count) => count + 1);
          }}
        />
        {overlay === undefined ? null : <Layer ratio={ratio}>{overlay}</Layer>}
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
          const image = event.currentTarget;
          setLevels(sampleLevels(image));
          if (image.naturalHeight > 0) {
            setRatio(image.naturalWidth / image.naturalHeight);
            onSize?.(medium.medium, {
              width: image.naturalWidth,
              height: image.naturalHeight,
            });
          }
        }}
        onError={() => {
          setDecodeFailures((count) => count + 1);
        }}
      />
      {overlay === undefined && boxes.length > 0 ? <Boxes boxes={boxes} ratio={ratio} /> : null}
      {overlay === undefined ? null : <Layer ratio={ratio}>{overlay}</Layer>}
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

// The layer of her boxes covers the medium as object-fit: contain draws it.
function Layer({
  ratio,
  children,
}: {
  readonly ratio: number | undefined;
  readonly children: ReactNode;
}): ReactNode {
  const size = ratio === undefined ? {} : ({ '--photo-ratio': String(ratio) } as CSSProperties);
  return (
    <div className="annotate-stage__boxes annotate-stage__boxes--editable" style={size}>
      {children}
    </div>
  );
}

// The layer covers the photo as object-fit: contain draws it, so the fractions of each box are
// fractions of the photo at any zoom and window size.
function Boxes({
  boxes,
  ratio,
}: {
  readonly boxes: readonly StageBox[];
  readonly ratio: number | undefined;
}): ReactNode {
  const percent = (part: number): string => `${String(part * 100)}%`;
  const size = ratio === undefined ? {} : ({ '--photo-ratio': String(ratio) } as CSSProperties);
  return (
    <div className="annotate-stage__boxes" style={size}>
      {boxes.map(({ label, box }) => (
        <div
          key={label}
          className="annotate-stage__track"
          style={{
            left: percent(box.bbox_x),
            top: percent(box.bbox_y),
            width: percent(box.bbox_width),
            height: percent(box.bbox_height),
          }}
        >
          <span className="annotate-stage__track-label">{label}</span>
        </div>
      ))}
    </div>
  );
}
