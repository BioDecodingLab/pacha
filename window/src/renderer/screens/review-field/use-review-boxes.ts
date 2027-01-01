/**
 * Her boxes on a doubtful field before she answers (UC-16 V1 and V8).
 *
 * The box commands of the annotation screen are open to annotators only, so an expert's boxes live
 * in the window until she saves her answer, and `record_answer` then takes them as its `tracks`.
 * The annotators' boxes stay as they were, because each of her boxes is a new box of her answer
 * (D-241). `BoxSummary` carries no instant, so the screen offers her boxes on photos only.
 */

import { useState } from 'react';

import type { components as ApiComponents } from '../../../shared/api/schema.ts';
import type { BoxTools } from '../annotate-sequence/BoxLayer.tsx';
import type { Box } from '../annotate-sequence/track-shapes.ts';
import { Tool } from '../annotate-sequence/use-track-editing.ts';
import { BOX_TEXTS } from './flow-texts.ts';
import type { SequenceUnderReview } from './review-view.ts';

type Schemas = ApiComponents['schemas'];

/** The kind of thing that a box shows. */
export type TrackKind = Schemas['TrackKind'];

/** The boxes that her answer adds to a track, as `record_answer` takes them. */
export type TrackEdit = Schemas['TrackEdit'];

type Tracks = SequenceUnderReview['tracks'];

/** A box that she fixed or drew and has not saved. */
export interface HerBox {
  /** The track it shows on: an existing track, or `new:N` for one that she started. */
  readonly key: string;
  readonly medium: string;
  readonly box: Box;
  readonly kind: TrackKind;
}

const NEW = 'new:';

// Once her answer shows, of several saved boxes on one photo the one that a person placed shows.
const SHOWN_FIRST: Readonly<Record<Schemas['BoxOrigin'], number>> = {
  PlacedByPerson: 2,
  FilledByPacha: 1,
  ProposedByDetector: 0,
};

/**
 * Tells whether she may change a track's box: the animal of her field, or a box that she drew.
 *
 * The core refuses a box of another animal in her answer, because that box belongs to her answer
 * on that animal (UC-16 V1.1).
 */
export function mayChange(key: string, animal: string | null): boolean {
  return key === animal || key.startsWith(NEW);
}

/**
 * Finds the box of a track on one photo: hers when she changed it, or else the saved one.
 *
 * @param tracks - The tracks of the sequence under review.
 * @param hers - Her unsaved boxes.
 * @param key - The track, or one that she started.
 * @param medium - The photo.
 * @param blind - Set while the track's boxes of other people are hidden. Only the detector's
 *   saved box shows then, because a box that a person placed is part of that person's hidden
 *   answer (UC-16 step 2, D-241, D-735).
 * @returns The box, or undefined when the track has none on that photo.
 */
export function boxShown(
  tracks: Tracks,
  hers: readonly HerBox[],
  key: string,
  medium: string,
  blind: boolean,
): Box | undefined {
  const own = hers.find((one) => one.key === key && one.medium === medium);
  if (own !== undefined) {
    return own.box;
  }
  const saved = (tracks.find((one) => one.track === key)?.boxes ?? [])
    .filter((one) => one.media === medium && (!blind || one.origin === 'ProposedByDetector'))
    .toSorted((left, right) => SHOWN_FIRST[left.origin] - SHOWN_FIRST[right.origin])
    .at(-1);
  return saved === undefined
    ? undefined
    : {
        bbox_x: saved.bbox_x,
        bbox_y: saved.bbox_y,
        bbox_width: saved.bbox_width,
        bbox_height: saved.bbox_height,
      };
}

// Puts a box in place of her earlier one on the same track and photo.
function placed(hers: readonly HerBox[], next: HerBox): readonly HerBox[] {
  return [...hers.filter((one) => one.key !== next.key || one.medium !== next.medium), next];
}

/**
 * Words her boxes as the edits of her answer, one for each track and kind.
 *
 * A box of a track that she started names no track, and the core keeps it on the track of her
 * answer; its kind still marks the photo of a person or a vehicle as not public (UC-16 V8.2).
 *
 * @param hers - Her unsaved boxes.
 * @returns The edits, empty when she changed no box.
 */
export function editsOf(hers: readonly HerBox[]): TrackEdit[] {
  const edits = new Map<string, TrackEdit>();
  for (const one of hers) {
    const track = one.key.startsWith(NEW) ? null : one.key;
    const group = `${track ?? ''}/${one.kind}`;
    const edit = edits.get(group) ?? { track, kind: one.kind, boxes: [] };
    edits.set(group, {
      ...edit,
      boxes: [...edit.boxes, { media: one.medium, ...one.box, origin: 'PlacedByPerson' }],
    });
  }
  return [...edits.values()];
}

/** Her work on the boxes of the field on screen. */
export interface ReviewBoxes {
  /** Set once her boxes can change no more: her answer is saved, saving, or not hers to give. */
  readonly locked: boolean;
  readonly tool: Tool;
  readonly setTool: (tool: Tool) => void;
  /** What the next box that she draws shows. */
  readonly kind: TrackKind;
  readonly setKind: (kind: TrackKind) => void;
  /** Her boxes as `record_answer` and `set_aside_field` take them. */
  readonly edits: TrackEdit[];
  /** Drops every box that she changed or drew on this field. */
  readonly discard: () => void;
  readonly setSize: (medium: string, size: { width: number; height: number }) => void;
  /** What the box layer works with on one photo. */
  readonly layerFor: (medium: string) => BoxTools;
}

/** What the hook needs. */
export interface ReviewBoxesInput {
  /** The field that she answers, or undefined while none shows. */
  readonly field: string | undefined;
  /** The animal of that field, or null when the field is not answered for one animal. */
  readonly animal: string | null;
  readonly tracks: Tracks;
  /** Set once her boxes can change no more: her answer is saved, saving, or not hers to give. */
  readonly locked: boolean;
  /** Tells whether the boxes that people placed on a track stay hidden from her. */
  readonly hidesPlacedBoxes: (track: string) => boolean;
}

interface Kept {
  readonly tool: Tool;
  readonly kind: TrackKind;
  readonly picked: readonly string[];
  readonly drawn: number;
}

const FRESH: Kept = { tool: Tool.Select, kind: 'animal', picked: [], drawn: 0 };

/**
 * Keeps her boxes of each field of the sequence until she saves her answer on it.
 *
 * @param input - The field, its animal, the tracks and what her answer showed and locked.
 * @returns Her work on the boxes of the field.
 */
export function useReviewBoxes(input: ReviewBoxesInput): ReviewBoxes {
  const { field, animal, tracks, locked, hidesPlacedBoxes } = input;
  const [boxes, setBoxes] = useState<Readonly<Record<string, readonly HerBox[]>>>({});
  const [views, setViews] = useState<Readonly<Record<string, Kept>>>({});
  const [sizes, setSizes] = useState<Readonly<Record<string, { width: number; height: number }>>>(
    {},
  );
  const id = field ?? '';
  const hers = boxes[id] ?? [];
  const view = views[id] ?? FRESH;
  const look = (change: Partial<Kept>): void => {
    setViews((before) => ({ ...before, [id]: { ...(before[id] ?? FRESH), ...change } }));
  };
  const keep = (next: HerBox): void => {
    setBoxes((before) => ({ ...before, [id]: placed(before[id] ?? [], next) }));
  };
  const keys = [
    ...new Set([...tracks.map((one) => one.track), ...hers.map((one) => one.key)]),
  ] as const;
  const kindOf = (key: string): TrackKind =>
    tracks.find((one) => one.track === key)?.kind ??
    hers.find((one) => one.key === key)?.kind ??
    'animal';
  const nameOf = (key: string): string => {
    const found = tracks.find((one) => one.track === key);
    const number = found?.number ?? Number(key.slice(NEW.length));
    return found === undefined
      ? BOX_TEXTS.newBox(kindOf(key), number)
      : BOX_TEXTS.track(found.kind, number);
  };
  const layerFor = (medium: string): BoxTools => ({
    at: 0,
    // The bar of the box in hand reaches the commands of annotators, so this layer has none.
    boxInHand: undefined,
    clearStretch: () => {
      // A photo sequence has no stretch of a clip to clear.
    },
    draw: (box) => {
      // A draft that stayed open while her answer saved would add a box that never travels.
      if (locked) {
        return;
      }
      // A box of an animal fixes the animal of her field; any other box starts a track.
      const own = view.kind === 'animal' && animal !== null;
      const key = own ? animal : `${NEW}${String(view.drawn + 1)}`;
      keep({ key, medium, box, kind: own ? kindOf(animal) : view.kind });
      look({ picked: [key], drawn: own ? view.drawn : view.drawn + 1 });
    },
    fixed: (key) => !mayChange(key, animal),
    held: locked,
    hidden: [],
    move: (key, box) => {
      if (!locked && mayChange(key, animal)) {
        keep({ key, medium, box, kind: kindOf(key) });
      }
    },
    nameOf,
    notify: () => {
      // The layer only notifies what the annotation screen says while PACHA prepares a sequence.
    },
    select: (picked) => {
      look({ picked });
    },
    selected: view.picked,
    shownAt: (key) => {
      const box = boxShown(tracks, hers, key, medium, hidesPlacedBoxes(key));
      return box === undefined ? undefined : { box, suggestion: false };
    },
    size: sizes[medium],
    tool: locked ? Tool.Select : view.tool,
    tracks: keys.map((track) => ({ track })),
  });
  return {
    locked,
    tool: view.tool,
    setTool: (tool) => {
      look({ tool });
    },
    kind: view.kind,
    setKind: (kind) => {
      look({ kind });
    },
    edits: editsOf(hers),
    discard: () => {
      setBoxes((before) => ({ ...before, [id]: [] }));
      look({ picked: [] });
    },
    setSize: (medium, size) => {
      if (size.width > 0 && size.height > 0) {
        setSizes((before) => ({ ...before, [medium]: size }));
      }
    },
    layerFor,
  };
}
