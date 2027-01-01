/**
 * Her work on the boxes and tracks of the sequence on the canvas: the frame she is on, the
 * animals she marked, the stretch, the acts with their undo, and the fills and followings that
 * the core still runs (UC-02 V1, V7, V9, V14 and V17).
 *
 * The state names each frame by its medium and instant, and the screen turns it into a place of
 * the timeline only to draw, since the list of frames grows when the player reads a clip.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import type { FailedCall } from '../surveys/loading.ts';
import { trackName } from './answer-draft.ts';
import { failure } from './failure.ts';
import type { SequenceToAnswer } from './sequence-view.ts';
import {
  anchorsOf,
  curveAt,
  fillAround,
  holeFrom,
  isPending,
  suggestionAt,
  type Watch,
  watchOf,
} from './track-guesses.ts';
import { type HistoryPort, type PanelChange, renamedChange } from './panel-history.ts';
import { TRACK_TEXTS } from './track-texts.ts';
import {
  type Aliases,
  type Command,
  type FrameSpan,
  herBoxes,
  type Ran,
  resolved,
  runCommands,
  watchedAfter,
} from './track-history.ts';
import {
  joinedMarks,
  type Marks,
  type MarksChange,
  redoneChange,
  renamedMarks,
  undoneStep,
} from './track-marks.ts';
import {
  boxesAlong,
  type Box,
  CLIP_STEP_MS,
  type Frame,
  frameIndex,
  frameKey,
  type FrameRef,
  framesOf,
  lastOfRun,
  type MediaView,
  type PlacedView,
  refOf,
  type Span,
  spanOf,
  splitSpan,
  type TrackView,
} from './track-shapes.ts';

/** How long the hook waits before it reads the tracks while the core may still draw boxes. */
export const FOLLOW_POLL_MS = 2000;

/** The tool of the pointer on the stage (frame 51:2644: V, N and H). */
export const Tool = {
  Select: 'select',
  Draw: 'draw',
  Pan: 'pan',
} as const;

export type Tool = (typeof Tool)[keyof typeof Tool];

/** A stretch of one animal that she marked, by the places of its ends in the timeline. */
export interface Stretch extends Span {
  readonly track: string;
}

/** A frame from which she said that an animal is no longer seen (UC-02 V14.3). */
export interface Gone {
  readonly track: string;
  readonly from: FrameRef;
}

// A watched fill as the state keeps it, with the frames of its ends.
type KeptWatch = Omit<Watch, keyof Span> & FrameSpan;

interface Entry {
  readonly forward: readonly Command[];
  readonly reverse: readonly Command[];
  /** What the act said the animal is gone from, which its undo takes back. */
  readonly gone?: Gone | undefined;
  /** Her marks that the act moved or took, or the behaviour that it marked. */
  readonly marks?: MarksChange | undefined;
  /** The animal that the act took out of her answer, which its undo brings back. */
  readonly removed?: string | undefined;
  /** The name of the animal that the act drew, which its undo takes out of her answer. */
  readonly drawn?: string | undefined;
  /** What an act in the answer panel changed (D-296). */
  readonly panel?: PanelChange | undefined;
  /**
   * The drag that moved the edge of a behaviour, or the number that she typed, whose steps count
   * as one act.
   */
  readonly gesture?: symbol | undefined;
}

// What the acts of one sequence work from. An act that still runs after she moved on keeps the
// session of its own sequence, so it never writes into that of the sequence on screen.
interface Session {
  // The tracks as the last act left them, which an act that waited its turn starts from.
  live: readonly TrackView[];
  // Aliases outlive the renders, since an undo can start an animal again under a new name.
  readonly aliases: Aliases;
  // Every identifier that list_tracks gave, the removed animals included.
  readonly listed: Set<string>;
  // The animals and frames of the boxes that she placed and the core has not listed yet.
  readonly placing: Set<string>;
  // The acts that run or wait to run, one after another.
  chain: Promise<void>;
  pending: number;
  // Counts her acts, so that a read that began before one never replaces what the act left.
  acted: number;
}

const newSession = (): Session => ({
  live: [],
  aliases: new Map(),
  listed: new Set(),
  placing: new Set(),
  chain: Promise.resolve(),
  pending: 0,
  acted: 0,
});

/** The width and height of a photo or a clip, in pixels. */
export interface PixelSize {
  readonly width: number;
  readonly height: number;
}

/** What the band at the foot of the stage says about her latest act. */
export interface Notice {
  readonly text: string;
  readonly problem?: boolean;
  /** Whether the text names her latest act, which «Deshacer» beside it then reverses. */
  readonly undoable?: boolean;
}

interface State {
  readonly sequence: string | undefined;
  readonly at?: FrameRef | undefined;
  readonly picked?: readonly string[] | undefined;
  readonly hidden: readonly string[];
  readonly tool?: Tool | undefined;
  readonly stretch?: (FrameSpan & { readonly track: string }) | undefined;
  readonly notice?: Notice | undefined;
  /** How many calls of her acts on the boxes and tracks the core took (UC-02 E2.1). */
  readonly acts: number;
  readonly done: readonly Entry[];
  readonly undone: readonly Entry[];
  /** The stretches that PACHA may be filling after a box that she placed or a fill. */
  readonly watches: readonly KeptWatch[];
  /** The animals that she said are no longer seen, which the core keeps no record of. */
  readonly gone: readonly Gone[];
  /** The new identifier of each animal that undo or redo started again, as the latest left them. */
  readonly renamed: Aliases;
}

const fresh = (sequence: string | undefined): State => ({
  sequence,
  hidden: [],
  acts: 0,
  done: [],
  undone: [],
  watches: [],
  gone: [],
  renamed: new Map(),
});

/** What the hook needs. */
export interface TrackEditingInput {
  readonly annotator: string;
  readonly sequence: SequenceToAnswer | null;
  /** Keeps the tracks that the core gave after an act. */
  readonly onTracks: (tracks: readonly TrackView[]) => void;
  /** Set while PACHA prepares the sequence, when she changes no box (UC-02 E7.2, D-460). */
  readonly held: boolean;
  /** Why no box changes while `held` is set, where that is not the preparation. */
  readonly heldWhy?: string | undefined;
  readonly marks: HistoryPort;
  /** Takes an animal out of her answer, as the panel does; gives why the core refused. */
  readonly onRemoveAnimal: (track: string) => Promise<string | undefined>;
  /** Brings back an animal that was taken out of her answer. */
  readonly onRestoreAnimal: (track: string) => void;
}

const EMPTY_TRACKS: readonly TrackView[] = [];
const EMPTY_MEDIA: readonly MediaView[] = [];

// The boxes that a record holds, so the suggestions are left out.
function saved(boxes: readonly PlacedView[]): readonly PlacedView[] {
  return boxes.filter((one) => !one.view.suggestion);
}

// The words of a refusal that the screen knows by its name, or else why the call failed.
function reasonOf(result: FailedCall): string {
  if (result.outcome === CallOutcome.Refused && 'body' in result.refusal) {
    const { body } = result.refusal;
    const named = Object.entries(TRACK_TEXTS.refused).find(
      ([exception]) =>
        typeof body === 'object' &&
        body !== null &&
        'exception' in body &&
        body.exception === exception,
    );
    if (named !== undefined) {
      return named[1];
    }
  }
  return failure(result);
}

// What the band says when an act stopped. It never says that nothing was saved once the core
// took one of its calls.
function failedText(ran: Ran, result: FailedCall, commands: readonly Command[]): string {
  if (ran.taken === commands.length) {
    return `${TRACK_TEXTS.savedUnread} ${failure(result)}`;
  }
  if (ran.taken > 0) {
    return `${TRACK_TEXTS.partlySaved} ${reasonOf(result)}`;
  }
  const reason = reasonOf(result);
  return reason === failure(result) ? `${TRACK_TEXTS.failed} ${reason}` : reason;
}

// The animal whose last box a removal took.
function emptiedBy(
  commands: readonly Command[],
  before: readonly TrackView[],
  after: readonly TrackView[],
  aliases: Aliases,
): string | undefined {
  const removal = commands.find((command) => command.kind === 'remove');
  if (removal === undefined) {
    return undefined;
  }
  const track = resolved(aliases, removal.track);
  const boxed = (tracks: readonly TrackView[]): boolean =>
    tracks.some((one) => one.track === track && one.boxes.some((box) => !box.suggestion));
  return boxed(before) && !boxed(after) ? track : undefined;
}

/** What the hook gives to the canvas, the timeline and the panel. */
export type TrackEditing = ReturnType<typeof useTrackEditing>;

/**
 * Holds her work on the boxes and tracks of one sequence; a new sequence starts afresh.
 *
 * @returns The state of her work and the acts that change the boxes.
 */
export function useTrackEditing(input: TrackEditingInput) {
  const { annotator, sequence, onTracks, held, marks, onRemoveAnimal, onRestoreAnimal } = input;
  const heldText = input.heldWhy ?? TRACK_TEXTS.stillPreparing;
  const api = useLocalApi();
  const id = sequence?.sequence;
  const tracks = sequence?.tracks ?? EMPTY_TRACKS;
  const media = sequence?.media ?? EMPTY_MEDIA;
  const [kept, setState] = useState<State>(() => fresh(undefined));
  const state = kept.sequence === id ? kept : fresh(id);
  // The sequence on screen, for an act that ends after she moved on.
  const onScreen = useRef(id);
  useEffect(() => {
    onScreen.current = id;
  }, [id]);
  const sessions = useRef(new Map<string | undefined, Session>());
  const sessionOf = useCallback((sequence: string | undefined): Session => {
    const session = sessions.current.get(sequence) ?? newSession();
    sessions.current.set(sequence, session);
    return session;
  }, []);
  const update = useCallback(
    (change: (earlier: State) => Partial<State>): void => {
      // What an act of a sequence that she left would write is dropped.
      if (onScreen.current !== id) {
        return;
      }
      setState((earlier) => {
        const mine = earlier.sequence === id ? earlier : fresh(id);
        return { ...mine, ...change(mine) };
      });
    },
    [id],
  );
  const [clipLengths, setClipLengths] = useState<Readonly<Record<string, number>>>({});
  const frames = useMemo(() => framesOf(media, clipLengths, tracks), [media, clipLengths, tracks]);
  // The width and height in pixels of each medium that the stage has opened, by which the
  // panel writes a box in pixels while the record keeps fractions.
  const [sizes, setSizes] = useState<Readonly<Record<string, PixelSize>>>({});
  const setSize = useCallback((medium: string, size: PixelSize): void => {
    if (size.width > 0 && size.height > 0) {
      setSizes((earlier) => ({ ...earlier, [medium]: size }));
    }
  }, []);
  const placeOf = (ref: FrameRef): number => Math.max(0, frameIndex(frames, ref));
  const at = state.at === undefined ? 0 : placeOf(state.at);
  const frame: Frame | undefined = frames[at];
  const spanRefs = (span: Span): FrameSpan | undefined => {
    const first = frames[span.first];
    const last = frames[span.last];
    return first === undefined || last === undefined
      ? undefined
      : { first: refOf(first), last: refOf(last) };
  };
  const keyAt = (index: number): number => {
    const one = frames[index];
    return one === undefined ? 0 : frameKey(media, refOf(one));
  };
  // Whether the animal has a box of the detector on a frame that the test takes. The box
  // commands change her own boxes only, so an act on such a box would change nothing.
  const detected = (track: string, takes: (key: number) => boolean): boolean =>
    (tracks.find((one) => one.track === track)?.boxes ?? []).some(
      (box) => box.origin === 'ProposedByDetector' && takes(frameKey(media, box)),
    );
  const detectedIn = (track: string, span: Span): boolean =>
    detected(track, (key) => key >= keyAt(span.first) && key <= keyAt(span.last));
  const places = (watch: KeptWatch): Watch => ({
    ...watch,
    first: placeOf(watch.first),
    last: placeOf(watch.last),
  });
  const watches = state.watches.map(places);
  // An animal that an undo started again keeps what she said of it under its earlier identifier.
  const goneNow = useMemo(
    () => state.gone.map((one) => ({ track: resolved(state.renamed, one.track), from: one.from })),
    [state.gone, state.renamed],
  );
  const gones = goneNow.map((one) => ({ track: one.track, from: placeOf(one.from) }));
  // The same default as the answer panel's: the first animal, until she marks others.
  const selected = useMemo((): readonly string[] => {
    const picked = state.picked;
    return picked === undefined
      ? tracks
          .filter((track) => track.observation_type === 'animal')
          .slice(0, 1)
          .map((track) => track.track)
      : picked.filter((one) => tracks.some((track) => track.track === one));
  }, [state.picked, tracks]);
  const active = tracks.find((track) => track.track === selected[0]);
  const listed = useMemo(
    () => new Map(tracks.map((track) => [track.track, boxesAlong(frames, track)])),
    [frames, tracks],
  );
  // A marked animal shows a suggestion on each frame where the core lists no box of it.
  const boxes = useMemo(
    () =>
      new Map(
        [...listed].map(([track, along]) => {
          if (!selected.includes(track)) {
            return [track, along];
          }
          const gone = goneNow
            .filter((one) => one.track === track)
            .map((one) => frameIndex(frames, one.from));
          const suggested = frames.flatMap((_, at) => suggestionAt(along, gone, at) ?? []);
          return [track, [...along, ...suggested].sort((one, other) => one.at - other.at)];
        }),
      ),
    [frames, listed, selected, goneNow],
  );
  const boxesOf = (track: string): readonly PlacedView[] => boxes.get(track) ?? [];
  // The box of an animal as she sees it: the curve while PACHA fills, or else what the list holds.
  const shownAt = (
    track: string,
    index: number,
  ): { readonly box: Box; readonly suggestion: boolean } | undefined => {
    const along = listed.get(track) ?? [];
    const hidden = gones.some((one) => {
      const hole = one.track === track ? holeFrom(along, one.from) : undefined;
      return hole !== undefined && hole.first <= index && index <= hole.last;
    });
    for (const watch of hidden ? [] : watches) {
      const box =
        watch.track === track && isPending(watch, along)
          ? curveAt(watch, frames, along, index)
          : undefined;
      if (box !== undefined) {
        return { box, suggestion: true };
      }
    }
    const view = boxesOf(track).find((one) => one.at === index)?.view;
    return view === undefined ? undefined : { box: view.box, suggestion: view.suggestion };
  };
  const holes = (track: string): readonly Span[] =>
    gones
      .filter((one) => one.track === track)
      .flatMap((one) => holeFrom(listed.get(track) ?? [], one.from) ?? []);
  const nameOf = (track: string): string => {
    const index = tracks.findIndex((one) => one.track === track);
    const found = tracks[index];
    return found === undefined ? TRACK_TEXTS.newAnimal : trackName(found, index);
  };
  const frameName = (index: number): string => {
    const one = frames[index];
    if (one === undefined) {
      return '';
    }
    const photo = media.filter((medium) => medium.kind === 'still');
    return one.instant === null
      ? TRACK_TEXTS.photo(photo.findIndex((medium) => medium.medium === one.medium) + 1)
      : TRACK_TEXTS.clipAt(one.instant);
  };
  const seek = (index: number): void => {
    const next = frames[Math.min(Math.max(0, index), frames.length - 1)];
    if (next !== undefined) {
      update(() => ({ at: refOf(next) }));
    }
  };
  // A stretch belongs to a marked animal, so «Dividir» and «Borrar» never reach the boxes of
  // an animal that she no longer has marked.
  const select = (next: readonly string[]): void => {
    update((earlier) => ({
      picked: next,
      stretch: next.includes(earlier.stretch?.track ?? '') ? earlier.stretch : undefined,
    }));
  };
  const born = useRef(0);
  // The sequence whose acts run or wait, by which its buttons are held.
  const [busyOn, setBusyOn] = useState<string>();
  const busy = busyOn !== undefined && busyOn === id;
  useEffect(() => {
    const session = sessionOf(id);
    session.live = tracks;
    for (const track of tracks) {
      session.listed.add(track.track);
    }
  }, [id, tracks, sessionOf]);
  const notify = (notice: Notice): void => {
    update(() => ({ notice }));
  };
  const refuse = (text: string): Promise<void> => {
    notify({ text, problem: true });
    return Promise.resolve();
  };
  const keep = useRef(onTracks);
  useEffect(() => {
    keep.current = onTracks;
  }, [onTracks]);

  const countAct = (): void => {
    update((earlier) => ({ acts: earlier.acts + 1 }));
  };
  // Each act plans its reverse from the tracks as the one before left them.
  const run = async (session: Session, commands: readonly Command[]): Promise<Ran> => {
    if (id === undefined || commands.length === 0) {
      return { tracks: session.live, reverse: [], taken: 0 };
    }
    const ran = await runCommands(api, commands, {
      annotator,
      sequence: id,
      media,
      tracks: session.live,
      aliases: session.aliases,
      listed: session.listed,
    });
    session.live = ran.tracks;
    onTracks(ran.tracks);
    if (ran.taken > 0) {
      countAct();
    }
    return ran;
  };
  // A box that she draws or moves waits its turn, since its draft is gone from the screen.
  const enqueue = (work: (session: Session) => Promise<void>): Promise<void> => {
    const session = sessionOf(id);
    session.pending += 1;
    session.acted += 1;
    setBusyOn(id);
    const next = session.chain
      .then(() => work(session))
      .finally(() => {
        session.pending -= 1;
        if (session.pending === 0) {
          setBusyOn((earlier) => (earlier === id ? undefined : earlier));
        }
      });
    session.chain = next.catch(() => undefined);
    return next;
  };
  // Any other act is dropped while one runs, and its button is disabled then.
  const exclusive = (work: (session: Session) => Promise<void>): Promise<void> =>
    sessionOf(id).pending > 0 ? Promise.resolve() : enqueue(work);
  // Takes an animal out of her answer; gives why the core refused.
  const drop = async (session: Session, track: string): Promise<string | undefined> => {
    const problem = await onRemoveAnimal(track);
    if (problem === undefined) {
      session.live = session.live.filter((one) => one.track !== track);
      countAct();
    }
    return problem;
  };
  // The watches after some acts: the boxes that an act takes are watched no more, and each box
  // that she places and each stretch that she fills is watched anew.
  const watchesAfter = (
    kept: readonly KeptWatch[],
    commands: readonly Command[],
    before: readonly TrackView[],
    after: readonly TrackView[],
  ): readonly KeptWatch[] => {
    const { aliases } = sessionOf(id);
    const named = commands.map((command) =>
      'track' in command ? { ...command, track: resolved(aliases, command.track) } : command,
    );
    const along = (from: readonly TrackView[], track: string): readonly PlacedView[] => {
      const found = from.find((one) => one.track === track);
      return found === undefined ? [] : boxesAlong(frames, found);
    };
    const added = named.flatMap((command): readonly Watch[] => {
      if (command.kind !== 'place' && command.kind !== 'fill') {
        return [];
      }
      const span =
        command.kind === 'fill'
          ? { first: placeOf(command.span.first), last: placeOf(command.span.last) }
          : fillAround(frames, along(after, command.track), placeOf(command.frame));
      return [
        watchOf(
          { track: command.track, ...span },
          along(before, command.track),
          along(after, command.track),
          Date.now(),
        ),
      ];
    });
    return [...watchedAfter(kept.map(places), named, placeOf), ...added].flatMap((watch) => {
      const span = spanRefs(watch);
      return span === undefined ? [] : [{ ...watch, ...span }];
    });
  };
  const record = (entry: Entry, notice: Notice, after: Partial<State> = {}): void => {
    update((earlier) => ({
      notice: { ...notice, undoable: true },
      done: [...earlier.done, entry],
      undone: [],
      stretch: undefined,
      gone: entry.gone === undefined ? earlier.gone : [...earlier.gone, entry.gone],
      ...after,
    }));
  };
  const act = (
    commands: readonly Command[],
    notice: Notice,
    options: {
      readonly after?: () => Partial<State>;
      readonly gone?: Gone;
      readonly joins?: readonly [string, string];
      readonly queue?: boolean;
      readonly drawn?: string | undefined;
    } = {},
  ): Promise<void> => {
    if (held) {
      return refuse(heldText);
    }
    const work = async (session: Session): Promise<void> => {
      const before = session.live;
      const named = commands
        .flatMap((command) =>
          command.kind === 'join' ? [command.first, command.second] : [command.track],
        )
        .map((name) => resolved(session.aliases, name));
      const taken = marks.snapshot([...new Set(named)]);
      const ran = await run(session, commands);
      const { failed } = ran;
      if (failed !== undefined && ran.reverse.length === 0) {
        notify({ text: failedText(ran, failed, commands), problem: true });
        return;
      }
      // A removal that takes an animal's last box takes the animal out of her answer, since a
      // label always belongs to a box (UC-02 V1.6).
      const emptied = emptiedBy(commands, before, session.live, session.aliases);
      const name = emptied === undefined ? '' : nameOf(emptied);
      const refusal = emptied === undefined ? undefined : await drop(session, emptied);
      const removed = refusal === undefined ? emptied : undefined;
      // The calls above finish her act on its own sequence. Her marks and the band now belong
      // to another one when she moved on.
      if (onScreen.current !== id) {
        return;
      }
      const ended = Object.entries(taken).filter(
        ([track]) => !session.live.some((one) => one.track === track),
      );
      let change: MarksChange | undefined;
      if (options.joins !== undefined) {
        const joined = joinedMarks(taken, ...options.joins);
        marks.restore({ from: taken, to: joined });
        change = { before: taken, after: joined };
      } else if (ended.length > 0) {
        change = { before: Object.fromEntries(ended) };
      }
      const { gone, drawn } = options;
      const forward = commands.slice(0, ran.taken);
      const entry = { forward, reverse: ran.reverse, gone, drawn, removed, marks: change };
      let said = removed === undefined ? notice : { text: TRACK_TEXTS.did.removedAnimal(name) };
      const problem =
        refusal ?? (failed === undefined ? undefined : failedText(ran, failed, commands));
      if (problem !== undefined) {
        said = { text: problem, problem: true };
      }
      record(entry, said, removed === undefined ? options.after?.() : { picked: undefined });
      update((earlier) => ({
        watches: watchesAfter(earlier.watches, commands, before, session.live),
      }));
    };
    return options.queue === true ? enqueue(work) : exclusive(work);
  };
  const newName = (): string => {
    born.current += 1;
    return `new:${String(born.current)}`;
  };
  // The animal that the act of a new name started, once the runner has learnt it.
  const startedBy = (name: string): readonly string[] => {
    const started = sessionOf(id).aliases.get(name);
    return started === undefined ? [] : [started];
  };

  const boxAt = (track: string, index: number): PlacedView | undefined =>
    boxesOf(track).find((one) => one.at === index);
  const placingKey = (track: string): string => `${track} ${String(at)}`;

  // The animal that a drawn box belongs to: the one marked animal while it has no box here,
  // and a new animal otherwise (UC-02 V1.2 and V14.1).
  const drawTarget = (): string | undefined =>
    selected.length === 1 &&
    active !== undefined &&
    !sessionOf(id).placing.has(placingKey(active.track)) &&
    saved(boxesOf(active.track)).every((one) => one.at !== at)
      ? active.track
      : undefined;

  // The core fills around her box by itself, on both sides of it (V14.2).
  const place = (track: string | undefined, box: Box, how: 'drew' | 'moved' | 'confirmed') => {
    if (frame === undefined) {
      return Promise.resolve();
    }
    const name = track ?? newName();
    const known = track !== undefined;
    const label = known ? nameOf(track) : TRACK_TEXTS.newAnimal;
    const said = TRACK_TEXTS.did[how](label, frameName(at));
    // A correction of the detector's box reminds her of the stretch, which repairs a run of them.
    const detectedHere =
      how === 'moved' &&
      known &&
      boxAt(track, at)?.view.origin === 'ProposedByDetector' &&
      boxAt(track, at)?.view.suggestion === false;
    const key = placingKey(name);
    const { placing } = sessionOf(id);
    placing.add(key);
    return act(
      [{ kind: 'place', track: name, frame: refOf(frame), box }],
      { text: detectedHere ? `${said} ${TRACK_TEXTS.stretchReminder}` : said },
      {
        queue: true,
        drawn: known ? undefined : name,
        after: () => (known ? {} : { picked: startedBy(name) }),
      },
    ).finally(() => {
      placing.delete(key);
    });
  };
  const keptStretch = state.stretch;
  const stretch: Stretch | undefined =
    keptStretch === undefined
      ? undefined
      : {
          track: keptStretch.track,
          first: placeOf(keptStretch.first),
          last: placeOf(keptStretch.last),
        };
  const activeBoxes = active === undefined ? [] : saved(boxesOf(active.track));
  const here = activeBoxes.find((one) => one.at === at);
  const shownHere = active === undefined ? undefined : shownAt(active.track, at);
  // What the marked animals show here without a saved box, which «K» confirms together (D-439).
  const suggested = selected.flatMap((track) => {
    const shown = shownAt(track, at);
    return shown?.suggestion === true ? [{ track, box: shown.box }] : [];
  });
  // «Dividir» moves the marked stretch, or else everything from this frame on (UC-02 V7.3).
  const split = stretch ?? splitSpan(activeBoxes, at);
  const joinable = selected.length === 2;
  const fillable =
    stretch !== undefined &&
    stretch.last - stretch.first > 1 &&
    [stretch.first, stretch.last].every((end) =>
      saved(boxesOf(stretch.track)).some((one) => one.at === end),
    );

  const confirm = (): Promise<void> => {
    const [first, ...others] = suggested;
    if (first !== undefined && frame !== undefined) {
      return act(
        suggested.map(({ track, box }) => ({ kind: 'place', track, frame: refOf(frame), box })),
        {
          text:
            others.length === 0
              ? TRACK_TEXTS.did.confirmed(nameOf(first.track), frameName(at))
              : TRACK_TEXTS.did.confirmedAll(suggested.length, frameName(at)),
        },
      );
    }
    return active === undefined || shownHere === undefined
      ? Promise.resolve()
      : place(active.track, shownHere.box, 'confirmed');
  };

  // The one frame on the canvas, as a removal names it.
  const hereSpan = (): FrameSpan | undefined => spanRefs({ first: at, last: at });

  const goneFromHere = (): Promise<void> => {
    const span = hereSpan();
    if (active === undefined || here === undefined || span === undefined) {
      return Promise.resolve();
    }
    // The act ends at the next gap, so only a detector's box before it would stay in the way.
    // The run of her boxes counts too, since the core removes them up to their own next gap.
    const from = keyAt(at);
    const all = (tracks.find((one) => one.track === active.track)?.boxes ?? []).filter(
      (box) => !box.suggestion,
    );
    const hers = all.filter((box) => box.origin !== 'ProposedByDetector');
    const end = Math.max(lastOfRun(media, all, from), lastOfRun(media, hers, from));
    if (detected(active.track, (key) => key >= from && key <= end)) {
      return refuse(TRACK_TEXTS.detectorStays);
    }
    return act(
      [{ kind: 'remove', track: active.track, reach: 'FromFrameOn', span }],
      { text: TRACK_TEXTS.did.gone(nameOf(active.track), frameName(at)) },
      { gone: { track: active.track, from: span.first } },
    );
  };

  const splitHere = (): Promise<void> => {
    const span = split === undefined ? undefined : spanRefs(split);
    if (active === undefined || split === undefined || span === undefined) {
      return Promise.resolve();
    }
    const track = stretch?.track ?? active.track;
    if (detectedIn(track, split)) {
      return refuse(TRACK_TEXTS.detectorStays);
    }
    const name = newName();
    return act(
      [{ kind: 'give', track, span, to: name }],
      {
        text:
          stretch === undefined
            ? TRACK_TEXTS.did.split(frameName(at))
            : TRACK_TEXTS.did.splitStretch,
      },
      { after: () => ({ picked: startedBy(name) }) },
    );
  };

  // An animal has one box on a frame, so the act that would give it two is refused with the
  // frames named, before the core is asked (UC-02 V7.4, D-440).
  const clashes = (receiver: string, moved: readonly PlacedView[]): boolean => {
    const taken = new Set(saved(boxesOf(receiver)).map((one) => one.at));
    const shared = moved.filter((one) => taken.has(one.at));
    if (shared.length === 0) {
      return false;
    }
    notify({
      text: TRACK_TEXTS.sharedFrames(
        nameOf(receiver),
        shared.map((one) => frameName(one.at)).join(', '),
      ),
      problem: true,
    });
    return true;
  };

  // Gives the boxes of a span of one animal to another one, or to a new one. The band says what
  // moved: a marked stretch, or the one box of the bar over the photo.
  const giveSpan = (
    moving: Stretch,
    to: string | undefined,
    said: { readonly split: string; readonly gave: (name: string) => string },
  ): Promise<void> => {
    const span = spanRefs(moving);
    if (span === undefined) {
      return Promise.resolve();
    }
    if (detectedIn(moving.track, moving)) {
      return refuse(TRACK_TEXTS.detectorStays);
    }
    const moved = saved(boxesOf(moving.track)).filter(
      (one) => one.at >= moving.first && one.at <= moving.last,
    );
    if (to !== undefined && clashes(to, moved)) {
      return Promise.resolve();
    }
    const name = to ?? newName();
    return act(
      [{ kind: 'give', track: moving.track, span, to: name }],
      { text: to === undefined ? said.split : said.gave(nameOf(to)) },
      { after: () => ({ picked: to === undefined ? startedBy(name) : [to] }) },
    );
  };

  const give = (to: string | undefined): Promise<void> =>
    stretch === undefined
      ? Promise.resolve()
      : giveSpan(stretch, to, {
          split: TRACK_TEXTS.did.splitStretch,
          gave: TRACK_TEXTS.did.gave,
        });

  // The box of this frame alone, as frame 292:40213 moves one image (UC-02 V7 and V14).
  const giveBox = (to: string | undefined): Promise<void> =>
    active === undefined || here === undefined
      ? Promise.resolve()
      : giveSpan({ track: active.track, first: at, last: at }, to, {
          split: TRACK_TEXTS.did.splitBox,
          gave: TRACK_TEXTS.did.gaveBox,
        });

  const join = (): Promise<void> => {
    // The animal listed first stays and keeps its label (D-442).
    const [first, second] = tracks
      .filter((track) => selected.includes(track.track))
      .map((track) => track.track);
    if (!joinable || first === undefined || second === undefined) {
      return Promise.resolve();
    }
    // The core moves her boxes alone, so a second animal of the detector would stay.
    if (detected(second, () => true)) {
      return refuse(TRACK_TEXTS.detectorStays);
    }
    if (clashes(first, saved(boxesOf(second)))) {
      return Promise.resolve();
    }
    return act(
      [{ kind: 'join', first, second }],
      { text: TRACK_TEXTS.did.joined(nameOf(first), nameOf(second)) },
      { joins: [first, second], after: () => ({ picked: [first] }) },
    );
  };

  // «Rellenar tramo» alone asks for a fill by name (V14.3). A stretch that it cannot fill says
  // why: one image, no frame between its ends, an end without a box, or boxes of the detector.
  const fill = (): Promise<void> => {
    if (stretch === undefined) {
      return Promise.resolve();
    }
    if (stretch.first === stretch.last) {
      return refuse(TRACK_TEXTS.oneImageOnly);
    }
    if (stretch.last - stretch.first === 1) {
      return refuse(TRACK_TEXTS.nothingBetween);
    }
    const span = spanRefs(stretch);
    if (!fillable || span === undefined) {
      return refuse(TRACK_TEXTS.needsEnds);
    }
    if (detectedIn(stretch.track, { first: stretch.first + 1, last: stretch.last - 1 })) {
      return refuse(TRACK_TEXTS.detectorStays);
    }
    return act([{ kind: 'fill', track: stretch.track, span }], {
      text: TRACK_TEXTS.did.filling,
    });
  };

  // The box of this frame alone, whatever stretch is marked, as the bar over it removes it.
  const removeHere = (): Promise<void> => {
    const span = hereSpan();
    if (active === undefined || here === undefined || span === undefined) {
      return Promise.resolve();
    }
    if (detectedIn(active.track, { first: at, last: at })) {
      return refuse(TRACK_TEXTS.detectorStays);
    }
    return act([{ kind: 'remove', track: active.track, reach: 'OneFrame', span }], {
      text: TRACK_TEXTS.did.removedFrame(nameOf(active.track), frameName(at)),
    });
  };

  const removeBox = (): Promise<void> => {
    if (stretch === undefined) {
      return removeHere();
    }
    const span = spanRefs(stretch);
    if (span === undefined) {
      return Promise.resolve();
    }
    if (detectedIn(stretch.track, stretch)) {
      return refuse(TRACK_TEXTS.detectorStays);
    }
    return act([{ kind: 'remove', track: stretch.track, reach: 'Stretch', span }], {
      text: TRACK_TEXTS.did.removedStretch(nameOf(stretch.track)),
    });
  };

  // The animal leaves her answer as the panel removes it: the core ends her boxes and answers,
  // but keeps the animal listed and keeps the detector's boxes. Undo brings it back with her
  // boxes (UC-02 V5 and V14.3, D-437). Gives why the animal stays.
  const takeOut = async (
    track: string,
    after: Partial<State> = {},
  ): Promise<string | undefined> => {
    if (held) {
      return heldText;
    }
    const text = TRACK_TEXTS.did.removedAnimal(nameOf(track));
    let problem: string | undefined;
    await exclusive(async (session) => {
      const taken = marks.snapshot([track]);
      const hers = [...herBoxes(media, session.live, track).values()];
      problem = await drop(session, track);
      if (problem !== undefined || onScreen.current !== id) {
        return;
      }
      const reverse = hers.map(({ medium, instant, box }): Command => ({
        kind: 'place',
        track,
        frame: { medium, instant },
        box,
      }));
      record({ forward: [], reverse, marks: { before: taken }, removed: track }, { text }, after);
    });
    return problem;
  };
  const removeAnimal = async (): Promise<void> => {
    if (active === undefined) {
      return;
    }
    const problem = await takeOut(active.track, { picked: undefined });
    if (problem !== undefined) {
      notify({ text: problem, problem: true });
    }
  };

  const step = (from: 'done' | 'undone'): Promise<void> => {
    const entry = (from === 'done' ? state.done : state.undone).at(-1);
    if (entry === undefined) {
      return Promise.resolve();
    }
    // Where she only looks at a sequence, such as at an earlier answer, its history stays but
    // nothing reverses (UC-02 V10 step 3). A preparation holds no undo: a behaviour and a choice
    // in the panel are recorded then, and their undo changes no box (UC-02 E7.2, D-460).
    if (input.heldWhy !== undefined) {
      return refuse(heldText);
    }
    return exclusive(async (session) => {
      // An animal that the act drew or removed leaves or returns as a whole. An undo may have
      // started it again under a new identifier since the act was recorded.
      const named = (track: string): string => resolved(session.aliases, track);
      const standing = (track: string | undefined): string | undefined =>
        track === undefined ? undefined : named(track);
      // Her marks on the act's animals before the first call, which she may change meanwhile.
      const start = marks.snapshot(Object.keys(entry.marks?.before ?? {}).map(named));
      const drawn = standing(entry.drawn);
      const removed = standing(entry.removed);
      const leaves = from === 'done' ? drawn : removed;
      const returns = from === 'done' ? removed : drawn;
      // The tracks on screen leave a removed animal out, so they are read again with it.
      if (returns !== undefined) {
        onRestoreAnimal(returns);
        const read = await api.call('/annotation/list_tracks', { annotator, sequence: id ?? '' });
        if (read.outcome === CallOutcome.Done) {
          session.live = read.answer;
          onTracks(read.answer);
        }
      }
      // «Quitar el animal» ends her boxes itself, so its entry holds no command for redo.
      const commands = from === 'done' ? entry.reverse : entry.forward;
      if (leaves !== undefined) {
        const problem = await drop(session, leaves);
        if (problem !== undefined) {
          notify({ text: problem, problem: true });
          return;
        }
      }
      const before = session.live;
      const ran = await run(session, commands);
      if (onScreen.current !== id) {
        return;
      }
      update(() => ({ renamed: new Map(session.aliases) }));
      if (ran.failed !== undefined) {
        notify({ text: failedText(ran, ran.failed, commands), problem: true });
        return;
      }
      const join = entry.forward.find((command) => command.kind === 'join');
      const change =
        from === 'undone' && entry.marks !== undefined
          ? redoneChange(
              entry.marks,
              start,
              join === undefined ? undefined : [named(join.first), named(join.second)],
            )
          : entry.marks;
      if (entry.panel !== undefined) {
        const { before, after } = renamedChange(entry.panel, named);
        marks.restorePanel(
          from === 'done' ? { from: after, to: before } : { from: before, to: after },
        );
      }
      if (change !== undefined) {
        const renamed = (written: Marks): Marks => renamedMarks(written, named);
        const before = renamed(change.before);
        const after = change.after === undefined ? undefined : renamed(change.after);
        if (from === 'done') {
          marks.restore(undoneStep({ before, after }, start));
        } else if (after !== undefined) {
          marks.restore({ from: before, to: after });
        }
      }
      // An undo may take away every marked animal, as after a split. The default marks
      // return then, so that the keys have an animal to work on.
      const lost =
        selected.length > 0 && !session.live.some((track) => selected.includes(track.track));
      update((earlier) => ({
        ...(lost ? { picked: undefined } : {}),
        // The entry that ran leaves its list, which a behaviour that she marked meanwhile may
        // have changed.
        done:
          from === 'done'
            ? earlier.done.filter((one) => one !== entry)
            : [...earlier.done, { ...entry, marks: change }],
        undone:
          from === 'done'
            ? [...earlier.undone, entry]
            : earlier.undone.filter((one) => one !== entry),
        notice: { text: from === 'done' ? TRACK_TEXTS.did.undone : TRACK_TEXTS.did.redone },
        stretch: undefined,
        watches: watchesAfter(earlier.watches, commands, before, session.live),
        gone:
          from === 'undone' && entry.gone !== undefined
            ? [...earlier.gone, entry.gone]
            : earlier.gone.filter((one) => one !== entry.gone),
      }));
    });
  };

  const mark = (end: 'first' | 'last'): void => {
    if (active === undefined) {
      return;
    }
    const own = stretch?.track === active.track ? stretch : { first: at, last: at };
    // An end marked past the other one leaves a stretch of this frame, so the ends stay in order.
    markStretch(
      active.track,
      end === 'first'
        ? { first: at, last: Math.max(at, own.last) }
        : { first: Math.min(at, own.first), last: at },
    );
  };
  const markedText = (span: Span): string => {
    if (span.first === span.last) {
      return TRACK_TEXTS.oneImageOnly;
    }
    const said = TRACK_TEXTS.did.marked(frameName(span.first), frameName(span.last));
    return span.last - span.first === 1 ? said : `${said} ${TRACK_TEXTS.fillKey}`;
  };
  const markStretch = (track: string, span: Span): void => {
    const ordered = spanOf(span.first, span.last);
    const refs = spanRefs(ordered);
    if (refs === undefined) {
      return;
    }
    update(() => ({
      stretch: { track, ...refs },
      picked: [track],
      notice: { text: markedText(ordered) },
    }));
  };

  // The core's boxes come later and unannounced, so the tracks are read again while it says
  // that it follows an animal, and for a while after each box or fill.
  const following = tracks.find((track) => track.following_progress !== null);
  const waiting = id !== undefined && (following !== undefined || state.watches.length > 0);
  useEffect(() => {
    if (!waiting) {
      return undefined;
    }
    let current = true;
    const session = sessionOf(id);
    const read = async (): Promise<void> => {
      const began = session.acted;
      const listed = await api.call('/annotation/list_tracks', { annotator, sequence: id });
      // A late answer about a sequence that she left changes nothing.
      const stale = session.pending > 0 || began !== session.acted;
      if (current && listed.outcome === CallOutcome.Done && !stale) {
        keep.current(listed.answer);
      }
    };
    const timer = setInterval(() => {
      setState((earlier) => {
        const live = earlier.watches.filter((watch) => watch.until > Date.now());
        return live.length === earlier.watches.length ? earlier : { ...earlier, watches: live };
      });
      void read();
    }, FOLLOW_POLL_MS);
    return () => {
      current = false;
      clearInterval(timer);
    };
  }, [api, annotator, id, waiting, sessionOf]);

  const jump = (side: 1 | -1, milliseconds: number): void => {
    seek(at + (side * milliseconds) / CLIP_STEP_MS);
  };
  const toKnownBox = (side: 1 | -1): void => {
    if (active === undefined) {
      notify({ text: TRACK_TEXTS.noneMarked });
      return;
    }
    const known = anchorsOf(boxesOf(active.track)).map((one) => one.at);
    const next = side > 0 ? known.find((one) => one > at) : known.filter((one) => one < at).at(-1);
    seek(next ?? at);
  };

  const hidden = state.hidden;
  const tool: Tool =
    state.tool ?? (sequence?.blind === true && tracks.length === 0 ? Tool.Draw : Tool.Select);

  return {
    frames,
    at,
    frame,
    seek,
    jump,
    toKnownBox,
    shownAt,
    holes,
    tracks,
    boxes,
    selected,
    select,
    active,
    hidden,
    toggleHidden: (track: string): void => {
      update((earlier) => ({
        hidden: earlier.hidden.includes(track)
          ? earlier.hidden.filter((one) => one !== track)
          : [...earlier.hidden, track],
      }));
    },
    tool,
    setTool: (next: Tool): void => {
      update(() => ({ tool: next }));
    },
    stretch,
    markStretch,
    markStart: () => {
      mark('first');
    },
    markEnd: () => {
      mark('last');
    },
    clearStretch: (): void => {
      update(() => ({ stretch: undefined }));
    },
    following,
    notice: state.notice,
    notify,
    busy,
    acts: state.acts,
    held,
    heldText,
    // Held for the whole look at an earlier answer, not only for a moment of a preparation.
    readOnly: input.heldWhy !== undefined,
    // The moves of one drag are one act, whose undo returns to where the drag began. A drag
    // also keeps the stretch that she marked, which any other act ends.
    record: (change: MarksChange, notice: Notice, gesture?: symbol): void => {
      update((earlier) => {
        const last = earlier.done.at(-1);
        const again = gesture !== undefined && last?.gesture === gesture;
        const marks = {
          before: again ? (last.marks?.before ?? {}) : change.before,
          after: change.after,
        };
        return {
          notice: { ...notice, undoable: true },
          done: [
            ...(again ? earlier.done.slice(0, -1) : earlier.done),
            { forward: [], reverse: [], marks, gesture },
          ],
          undone: [],
          stretch: gesture === undefined ? undefined : earlier.stretch,
        };
      });
    },
    // An act in the answer panel, which shows no message. A change with the gesture of the act
    // before takes its place, and no change takes it away, as when she clears a typed number.
    recordPanel: (change: PanelChange | undefined, gesture?: symbol): void => {
      update((earlier) => {
        const again = gesture !== undefined && earlier.done.at(-1)?.gesture === gesture;
        if (change === undefined && !again) {
          return {};
        }
        const done = again ? earlier.done.slice(0, -1) : earlier.done;
        return {
          // A message that offers «Deshacer» would now reverse this act, so it goes.
          notice: earlier.notice?.undoable === true ? undefined : earlier.notice,
          done:
            change === undefined
              ? done
              : [...done, { forward: [], reverse: [], panel: change, gesture }],
          undone: [],
        };
      });
    },
    // «Deshacer» stands only beside the message of the act that it reverses.
    reversible: state.notice?.undoable === true,
    nameOf,
    frameName,
    size: frame === undefined ? undefined : sizes[frame.medium],
    setSize,
    setClipLength: useCallback((medium: string, milliseconds: number): void => {
      // A clip whose length is no number yet would give the timeline no end.
      if (Number.isFinite(milliseconds) && milliseconds > 0) {
        setClipLengths((earlier) =>
          earlier[medium] === milliseconds
            ? earlier
            : { ...earlier, [medium]: Math.floor(milliseconds / CLIP_STEP_MS) * CLIP_STEP_MS },
        );
      }
    }, []),
    drawTarget,
    draw: (box: Box) => place(drawTarget(), box, 'drew'),
    move: (track: string, box: Box) => place(track, box, 'moved'),
    confirm,
    goneFromHere,
    splitHere,
    give,
    giveBox,
    // The one animal that she chose, on the photo or in a list. The default mark is no choice.
    boxInHand: state.picked?.length === 1 ? active?.track : undefined,
    join,
    fill,
    removeBox,
    removeHere,
    removeAnimal,
    takeOut,
    undo: () => step('done'),
    redo: () => step('undone'),
    can: {
      confirm: shownHere !== undefined || suggested.length > 0,
      gone: here !== undefined,
      split: split !== undefined,
      join: joinable,
      mark: active !== undefined,
      fill: fillable,
      move: stretch !== undefined,
      remove: stretch !== undefined || here !== undefined,
      undo: state.done.length > 0,
      redo: state.undone.length > 0,
    },
  };
}
