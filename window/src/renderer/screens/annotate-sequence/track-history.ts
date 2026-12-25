/**
 * The acts on boxes and tracks as data, the act that reverses each, and the calls that carry them
 * out (UC-02 V1, V7 and V14).
 *
 * The core has no operation that undoes, so the window reverses an act with the operations
 * themselves. It compares the tracks before the act with the tracks that list_tracks gives after
 * it, so undo restores exactly the boxes that the core took (UC-02 V14.3, «Undo is always
 * available»). Each act names its frames by medium and instant, never by their place in the
 * timeline, which moves when the player reads the length of a clip.
 */

import { CallOutcome, type LocalApi } from '../../api/local-api.ts';
import type { FailedCall } from '../surveys/loading.ts';
import {
  type Box,
  type BoxView,
  frameKey,
  type FrameRef,
  type MediaView,
  runsOf,
  type Span,
  type TrackView,
} from './track-shapes.ts';

/** How far a removal of boxes reaches (UC-02 V14.3). */
export type Reach = 'OneFrame' | 'FromFrameOn' | 'Stretch' | 'WholeAnimal';

/** Two frames of one animal, both included. */
export interface FrameSpan {
  readonly first: FrameRef;
  readonly last: FrameRef;
}

/**
 * One act on the boxes. An animal is named by its identifier, or by a name that the window made
 * up for an animal that does not exist yet; the runner finds its identifier once it does.
 */
export type Command =
  | {
      readonly kind: 'place';
      readonly track: string;
      readonly frame: FrameRef;
      readonly box: Box;
    }
  | {
      readonly kind: 'remove';
      readonly track: string;
      readonly reach: Reach;
      readonly span: FrameSpan;
    }
  | { readonly kind: 'fill'; readonly track: string; readonly span: FrameSpan }
  | {
      readonly kind: 'give';
      readonly track: string;
      readonly span: FrameSpan;
      readonly to: string;
    }
  | { readonly kind: 'join'; readonly first: string; readonly second: string };

/** The names that the window made up, and the replaced identifiers, with what they stand for. */
export type Aliases = Map<string, string>;

/**
 * Follows a name through every identifier that replaced it, since an animal that an undo started
 * again may be started again later.
 */
export function resolved(aliases: Aliases, name: string): string {
  const next = aliases.get(name);
  return next === undefined ? name : resolved(aliases, next);
}

/**
 * Gives her box of each frame of an animal, the latest when the core keeps several. The
 * detector's boxes are left out, since no box command changes them.
 *
 * @param media - The media of the sequence, which order the frames.
 * @param tracks - The animals.
 * @param track - The animal.
 * @returns The boxes by the order of their frames.
 */
export function herBoxes(
  media: readonly MediaView[],
  tracks: readonly TrackView[],
  track: string,
): ReadonlyMap<number, BoxView> {
  const boxes = tracks.find((one) => one.track === track)?.boxes ?? [];
  return new Map(
    boxes
      .filter((box) => !box.suggestion && box.origin !== 'ProposedByDetector')
      .map((box) => [frameKey(media, box), box] as const)
      .sort(([one], [other]) => one - other),
  );
}

/** A run of places of one animal, as the watched fills keep them. */
type OwnSpan = Span & { readonly track: string };

// The frames whose boxes an act takes from an animal.
function takenBy(command: Command, place: (ref: FrameRef) => number): OwnSpan | undefined {
  switch (command.kind) {
    case 'remove':
      return {
        track: command.track,
        first: place(command.span.first),
        last: command.reach === 'FromFrameOn' ? Number.POSITIVE_INFINITY : place(command.span.last),
      };
    case 'give':
      return {
        track: command.track,
        first: place(command.span.first),
        last: place(command.span.last),
      };
    case 'join':
      return { track: command.second, first: 0, last: Number.POSITIVE_INFINITY };
    case 'place':
    case 'fill':
      return undefined;
  }
}

/**
 * The fills to watch after some acts. A frame whose box an act takes is watched no more, because
 * a removed box would otherwise count as one that PACHA still has to draw, and would come back as
 * a curve. The other frames of a running fill are still watched.
 *
 * @param fills - The fills under way before the acts.
 * @param commands - The acts.
 * @param place - The place of a frame in the timeline.
 * @returns The fills, cut around the frames that the acts take.
 */
export function watchedAfter<Fill extends OwnSpan>(
  fills: readonly Fill[],
  commands: readonly Command[],
  place: (ref: FrameRef) => number,
): readonly Fill[] {
  return commands.reduce((watched, command) => {
    const taken = takenBy(command, place);
    if (taken === undefined) {
      return watched;
    }
    return watched.flatMap((fill): readonly Fill[] =>
      fill.track !== taken.track || fill.last < taken.first || fill.first > taken.last
        ? [fill]
        : [
            { ...fill, last: taken.first - 1 },
            { ...fill, first: taken.last + 1 },
          ].filter((part) => part.first <= part.last),
    );
  }, fills);
}

const refOfBox = ({ medium, instant }: BoxView): FrameRef => ({ medium, instant });

const restore = (track: string, boxes: readonly BoxView[]): readonly Command[] =>
  boxes.map((box) => ({ kind: 'place', track, frame: refOfBox(box), box: box.box }));

const oneFrame = (frame: FrameRef): FrameSpan => ({ first: frame, last: frame });

// Gives the moved boxes back in runs that hold none of the boxes that the receiver had, so the
// receiver keeps its own (D-440).
function giveBack(
  from: string,
  to: string,
  moved: ReadonlyMap<number, BoxView>,
  others: ReadonlyMap<number, BoxView>,
): readonly Command[] {
  return runsOf([...moved.keys()], [...others.keys()]).flatMap((run): readonly Command[] => {
    const first = moved.get(run.first);
    const last = moved.get(run.last);
    return first === undefined || last === undefined
      ? []
      : [{ kind: 'give', track: from, span: { first: refOfBox(first), last: refOfBox(last) }, to }];
  });
}

/** The tracks on both sides of one act, with the media that order their frames. */
export interface Around {
  readonly media: readonly MediaView[];
  readonly before: readonly TrackView[];
  readonly after: readonly TrackView[];
  /** Finds the identifier that a name stands for. */
  readonly named: (name: string) => string;
}

/**
 * Plans the acts that reverse one act that the core took.
 *
 * @param command - The act.
 * @param around - The tracks before and after it.
 * @returns The acts that bring the boxes back; a box that returns counts as placed by her.
 */
export function reverseOf(command: Command, around: Around): readonly Command[] {
  const { media, before, after, named } = around;
  const hers = (tracks: readonly TrackView[], track: string) =>
    herBoxes(media, tracks, named(track));
  switch (command.kind) {
    case 'place': {
      const anew = { kind: 'remove', track: command.track, span: oneFrame(command.frame) } as const;
      // An animal that the act started leaves her answer whole, so no command reverses it.
      if (!before.some((one) => one.track === named(command.track))) {
        return [];
      }
      const old = hers(before, command.track).get(frameKey(media, command.frame));
      return old === undefined ? [{ ...anew, reach: 'OneFrame' }] : restore(command.track, [old]);
    }
    case 'remove': {
      const left = hers(after, command.track);
      const taken = [...hers(before, command.track)].filter(([key]) => !left.has(key));
      return restore(
        command.track,
        taken.map(([, box]) => box),
      );
    }
    case 'fill': {
      const low = frameKey(media, command.span.first);
      const high = frameKey(media, command.span.last);
      const stood = [...hers(before, command.track)].filter(([key]) => key >= low && key <= high);
      return [
        { kind: 'remove', track: command.track, reach: 'Stretch', span: command.span },
        ...restore(
          command.track,
          stood.map(([, box]) => box),
        ),
      ];
    }
    case 'give': {
      const low = frameKey(media, command.span.first);
      const high = frameKey(media, command.span.last);
      const moved = new Map(
        [...hers(before, command.track)].filter(([key]) => key >= low && key <= high),
      );
      return giveBack(command.to, command.track, moved, hers(before, command.to));
    }
    case 'join':
      return giveBack(
        command.first,
        command.second,
        hers(before, command.second),
        hers(before, command.first),
      );
  }
}

/** What running the acts gave: the tracks as they stand, and why an act stopped. */
export interface Ran {
  readonly tracks: readonly TrackView[];
  /** The acts that reverse the ones that the core took, the last one first. */
  readonly reverse: readonly Command[];
  /** How many of the acts the core took, also when the tracks could not be read after one. */
  readonly taken: number;
  readonly failed?: FailedCall | undefined;
}

/** Who acts, on which sequence, and what the runner knows before the first act. */
export interface Running {
  readonly annotator: string;
  readonly sequence: string;
  readonly media: readonly MediaView[];
  readonly tracks: readonly TrackView[];
  /** The names that stand for identifiers, which the runner adds to. */
  readonly aliases: Aliases;
  /**
   * Every identifier that list_tracks has given for the sequence, which the runner adds to. It
   * keeps the removed animals, which the core still lists and the screen leaves out.
   */
  readonly listed: Set<string>;
}

/**
 * Carries out acts one after another with the operations of the core, and reads the tracks
 * again. A receiving animal that does not exist is started by the act, and the runner notes the
 * identifier that the core gave it.
 *
 * @param core - The local API.
 * @param commands - The acts, in order.
 * @param running - Who acts, the sequence and the tracks before the first act.
 * @returns The tracks after the acts, or after the last one that the core took.
 */
export async function runCommands(
  core: LocalApi,
  commands: readonly Command[],
  { annotator, sequence, media, tracks, aliases, listed }: Running,
): Promise<Ran> {
  let current = tracks;
  let reverse: readonly Command[] = [];
  let taken = 0;
  const remember = (read: readonly TrackView[]): void => {
    for (const one of read) {
      listed.add(one.track);
    }
  };
  remember(tracks);
  const named = (name: string): string => resolved(aliases, name);
  const existing = (name: string): string | null => {
    const id = named(name);
    return current.some((one) => one.track === id) ? id : null;
  };
  const stretch = (track: string, span: FrameSpan) => ({ track: named(track), ...span });
  const send = (command: Command) => {
    switch (command.kind) {
      case 'place':
        return core.call('/annotation/place_box', {
          annotator,
          sequence,
          placement: { track: existing(command.track), frame: command.frame, box: command.box },
        });
      case 'remove':
        return core.call('/annotation/delete_boxes', {
          annotator,
          sequence,
          deletion: {
            track: named(command.track),
            reach: command.reach,
            from_frame:
              command.reach === 'OneFrame' || command.reach === 'FromFrameOn'
                ? command.span.first
                : null,
            stretch: command.reach === 'Stretch' ? stretch(command.track, command.span) : null,
          },
        });
      case 'fill':
        return core.call('/annotation/fill_stretch', {
          annotator,
          sequence,
          stretch: stretch(command.track, command.span),
        });
      case 'give':
        return core.call('/annotation/give_stretch', {
          annotator,
          sequence,
          stretch: stretch(command.track, command.span),
          receiving_track: existing(command.to),
        });
      case 'join':
        return core.call('/annotation/join_tracks', {
          annotator,
          sequence,
          first_track: named(command.first),
          second_track: named(command.second),
        });
    }
  };
  for (const command of commands) {
    const target = command.kind === 'place' ? command.track : undefined;
    const receiver = command.kind === 'give' ? command.to : target;
    const born = receiver !== undefined && existing(receiver) === null ? receiver : undefined;
    const before = current;
    const result = await send(command);
    if (result.outcome !== CallOutcome.Done) {
      return { tracks: current, reverse, taken, failed: result };
    }
    taken += 1;
    const read = await core.call('/annotation/list_tracks', { annotator, sequence });
    if (read.outcome !== CallOutcome.Done) {
      return { tracks: current, reverse, taken, failed: read };
    }
    current = read.answer;
    // Only an identifier that no earlier read gave is the new animal, so a removed one, which
    // stays in the list with no box, is never taken for it (UC-02 V14.3).
    const made = current.find((one) => !listed.has(one.track));
    remember(current);
    if (born !== undefined && made !== undefined) {
      aliases.set(named(born), made.track);
    }
    reverse = [...reverseOf(command, { media, before, after: current, named }), ...reverse];
  }
  return { tracks: current, reverse, taken };
}
