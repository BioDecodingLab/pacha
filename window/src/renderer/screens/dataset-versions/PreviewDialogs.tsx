/**
 * The dialogs of the preview: what to do with categories (UC-08 main 4, V2, E2 and E7; frames
 * 605:93485, 963:184019 and 963:184099) and the name of the new line (main 4, D-643).
 */

import { type ReactNode, useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { Glyph } from '../../components/icons.tsx';
import { TextField } from '../../components/TextField.tsx';
import { Modal } from './Modal.tsx';
import { counted, listed, TEXTS } from './texts.ts';
import {
  CAP,
  type Category,
  type Decision,
  MERGE,
  type Names,
  type Preview,
  type Proposal,
  shareGenus,
  stationName,
  valueName,
} from './version-view.ts';

type Schemas = components['schemas'];

type Action = Decision['action'];

/** What the actor can choose for a category; «keep» sends no decision. */
export type Choice = Action | 'keep';

const WHOLE = /^[1-9]\d*$/u;

type Words = readonly [label: string, text: string];

const CHOICE_TEXTS: Readonly<Record<Choice, Words>> = {
  keep: [TEXTS.keep, TEXTS.keepText],
  [MERGE]: [TEXTS.merge, TEXTS.mergeText],
  drop: [TEXTS.drop, TEXTS.dropText],
  [CAP]: [TEXTS.cap, TEXTS.capText],
};

// A category that left the preview is merged or dropped, or keeps a cap that the actor put on a
// coarser category before she took its merge back.
const GONE_NOTES: Readonly<Record<Action, string>> = {
  [MERGE]: TEXTS.mergedNote,
  drop: TEXTS.droppedNote,
  [CAP]: TEXTS.cappedNote,
};

// How the rank above a category's own is named, such as a species' genus.
const RANK_ABOVE: Readonly<Partial<Record<Schemas['TaxonRank'], string>>> = {
  species: 'el género',
  genus: 'la familia',
  family: 'el orden',
  order: 'la clase',
};

/** One category that a dialog asks about. */
export interface Entry {
  readonly category: Decision['category'];
  /** What the actor needs to know of the category, such as where it was recorded. */
  readonly note: string;
  /** The words of the category's status pill, such as «menos de 150 recortes». */
  readonly tag?: string | undefined;
  readonly choices: readonly Choice[];
  readonly initial: Choice;
  /** The action that PACHA proposes, which the dialog marks (V2). */
  readonly proposed?: Action | undefined;
  /** The words of «keep» when it means more than leaving the category alone. */
  readonly keep?: Words | undefined;
  /** The words of a merge when the screen knows the rank above or its other categories. */
  readonly merge?: Words | undefined;
}

// A class has no coarser rank, and a value without a rank has none either.
function hasCoarserRank(rank: Category['rank'] | undefined): boolean {
  return rank != null && rank !== 'class';
}

// Names the rank above and the categories that merge along, as the frame 605:93485 does (V2.1).
function mergeWords(
  coarser: string | undefined,
  rank: Category['rank'] | undefined,
  mates: readonly Decision['category'][],
  names: Names,
): Words {
  const above = rank == null ? '' : `${RANK_ABOVE[rank] ?? ''} `;
  const label = coarser === undefined ? TEXTS.merge : `${TEXTS.merge}, ${above}${coarser}`;
  const others = mates.map((mate) => valueName(mate.value, names));
  const text =
    others.length === 0
      ? TEXTS.mergeText
      : `PACHA une también ${listed(others)}, para que ninguna categoría contenga a otra.`;
  return [label, text];
}

/**
 * Builds the entries of the thin categories, each at PACHA's proposal (UC-08 V2).
 *
 * @param proposals - The proposals.
 * @param preview - The preview, whose groups say which stations train.
 * @param names - The names read.
 * @returns The entries.
 */
export function proposalEntries(
  proposals: readonly Proposal[],
  preview: Preview,
  names: Names,
): readonly Entry[] {
  // A version with no five groups trains on every station (UC-08 E3).
  const trained = preview.split.groups.length === 0 ? 'todas las estaciones' : 'los grupos 3 a 5';
  return proposals.map((proposal) => {
    const rank = preview.categories.find(
      (found) => found.category.value === proposal.category.value,
    )?.rank;
    const coarser = proposal.coarser_category;
    return {
      category: proposal.category,
      tag: TEXTS.thinTag,
      note:
        `${counted(proposal.training_crops, 'recorte', 'recortes')} para entrenar en ` +
        `${trained}.`,
      choices: coarser === null ? ['drop', CAP] : [MERGE, 'drop', CAP],
      initial: proposal.proposed_action,
      proposed: proposal.proposed_action,
      merge:
        coarser === null
          ? undefined
          : mergeWords(valueName(coarser.value, names), rank, proposal.merged_with, names),
    };
  });
}

/**
 * Builds the entries of the categories that no held-back station records, each kept at first
 * (UC-08 E2, E7).
 *
 * @param preview - The preview.
 * @param names - The names read.
 * @param matesOf - Gives the categories that merge along with one.
 * @returns The entries.
 */
export function unplacedEntries(
  preview: Preview,
  names: Names,
  matesOf: MatesOf,
): readonly Entry[] {
  return preview.unplaced_categories.map((found) => {
    const rank = preview.categories.find(
      (category) => category.category.value === found.category.value,
    )?.rank;
    const stations = found.stations.map((station) => stationName(station, preview.split, names));
    return {
      category: found.category,
      tag: TEXTS.unplacedTag,
      note: `Registrada en ${listed(stations)}.`,
      choices: hasCoarserRank(rank) ? ['keep', 'drop', MERGE] : ['keep', 'drop'],
      initial: 'keep',
      // A category of one station has no result of the five groups either (E2.2, D-645).
      keep: [TEXTS.keep, stations.length === 1 ? TEXTS.keepOneStationText : TEXTS.keepText],
      merge: mergeWords(undefined, rank, matesOf(found.category), names),
    };
  });
}

/**
 * Builds the entries of every category, each as the draft left it (UC-08 main 4).
 *
 * A merged or dropped category has left the preview, so the dialog lists it from the draft's
 * decisions, where the actor takes it back.
 *
 * @param preview - The preview.
 * @param decisions - The decisions that the draft already holds.
 * @param names - The names read.
 * @param matesOf - Gives the categories that merge along with one.
 * @returns The entries of the preview's categories, then of those decided away.
 */
export function categoryEntries(
  preview: Preview,
  decisions: readonly Decision[],
  names: Names,
  matesOf: MatesOf,
): readonly Entry[] {
  const shown = preview.categories.map((found): Entry => {
    const earlier = decisions.find((decision) => decision.category.value === found.category.value);
    return {
      category: found.category,
      note: `${counted(found.tracks, 'pista', 'pistas')} en ${counted(found.stations, 'lugar', 'lugares')}.`,
      choices: hasCoarserRank(found.rank) ? ['keep', MERGE, 'drop', CAP] : ['keep', 'drop', CAP],
      initial: earlier?.action ?? 'keep',
      keep: [TEXTS.leave, TEXTS.leaveText],
      merge: mergeWords(undefined, found.rank, matesOf(found.category), names),
    };
  });
  const gone = decisions.filter(
    (decision) =>
      !preview.categories.some((found) => found.category.value === decision.category.value),
  );
  const merged = gone.filter((decision) => decision.action === MERGE);
  // A species whose drop she takes back joins the merge of its genus, and the choice says so.
  const undoText = (decision: Decision): string => {
    if (decision.action === CAP) {
      return TEXTS.undoCapText;
    }
    return decision.action === 'drop' &&
      merged.some((found) => shareGenus(found.category, decision.category, names))
      ? TEXTS.undoJoinsText
      : TEXTS.undoText;
  };
  return [
    ...shown,
    ...gone.map((decision): Entry => ({
      category: decision.category,
      note: GONE_NOTES[decision.action],
      choices: ['keep', decision.action],
      initial: decision.action,
      keep: [TEXTS.undo, undoText(decision)],
    })),
  ];
}

/** Gives the categories that a merge of one category takes with it. */
export type MatesOf = (category: Decision['category']) => readonly Decision['category'][];

/**
 * Asks what to do with each category and gives the decisions (UC-08 V2, E2, E7).
 *
 * @param props - The texts, the entries, the version's cap, the names and what runs on «Aplicar»,
 *     with the decisions and the categories kept, and on «Volver».
 * @returns The dialog.
 */
export function DecisionsDialog({
  title,
  description,
  closing,
  entries,
  initialCap,
  names,
  onApply,
  onClose,
}: {
  readonly title: string;
  readonly description: string;
  readonly closing: string;
  readonly entries: readonly Entry[];
  readonly initialCap: number | null | undefined;
  readonly names: Names;
  readonly onApply: (decisions: readonly Decision[], kept: readonly Decision['category'][]) => void;
  readonly onClose: () => void;
}): ReactNode {
  const [chosen, setChosen] = useState<readonly Choice[]>(entries.map((entry) => entry.initial));
  // A version keeps one cap for its larger categories, so the dialog asks for one number (Q17).
  const [cap, setCap] = useState(initialCap?.toString() ?? '');
  const [checked, setChecked] = useState(false);
  const firstCapped = chosen.indexOf(CAP);
  const wrongCap = firstCapped >= 0 && !WHOLE.test(cap);
  const apply = (): void => {
    if (wrongCap) {
      setChecked(true);
      return;
    }
    onApply(
      entries.flatMap((entry, index) => {
        const action = chosen[index] ?? entry.initial;
        return action === 'keep'
          ? []
          : [
              {
                category: entry.category,
                action,
                training_crop_cap: action === CAP ? Number(cap) : null,
              },
            ];
      }),
      entries.filter((_, index) => chosen[index] === 'keep').map((entry) => entry.category),
    );
  };
  return (
    <Modal
      title={title}
      description={description}
      icon={<Glyph name="warning" />}
      note={closing}
      action={TEXTS.apply}
      onAction={apply}
      onClose={onClose}
    >
      {entries.map((entry, index) => {
        const name = valueName(entry.category.value, names);
        return (
          <section key={entry.category.value}>
            <div className="versions-dialog__category">
              <h3>{name}</h3>
              {entry.tag === undefined ? null : (
                <span className="versions-tag versions-tag--warn">
                  <Glyph name="warning" /> {entry.tag}
                </span>
              )}
              <p>{entry.note}</p>
            </div>
            <fieldset className="versions-options">
              <legend>{`${TEXTS.whatToDo} ${name}`}</legend>
              {entry.choices.map((choice) => {
                const own = choice === 'keep' ? entry.keep : choice === MERGE ? entry.merge : null;
                const [label, text] = own ?? CHOICE_TEXTS[choice];
                return (
                  <div className="versions-option" key={choice}>
                    <label>
                      <input
                        type="radio"
                        name={`category-${String(index)}`}
                        checked={chosen[index] === choice}
                        onChange={() => {
                          setChosen(chosen.map((old, at) => (at === index ? choice : old)));
                        }}
                      />
                      <span className="versions-option__text">
                        <strong>{label}</strong>
                        {choice === entry.proposed ? (
                          <span className="versions-tag versions-tag--fine">
                            <Glyph name="check" /> {TEXTS.proposalMark}
                          </span>
                        ) : null}
                        <span>{text}</span>
                      </span>
                    </label>
                    {choice !== CAP || chosen[index] !== CAP ? null : index === firstCapped ? (
                      <TextField
                        label={TEXTS.capLabel}
                        inputMode="numeric"
                        value={cap}
                        check={
                          checked && wrongCap
                            ? { kind: 'error', message: TEXTS.capRequired }
                            : undefined
                        }
                        onChange={(event) => {
                          setCap(event.target.value);
                        }}
                      />
                    ) : (
                      <p>{`${TEXTS.capShared} ${valueName(entries[firstCapped]?.category.value ?? '', names)}.`}</p>
                    )}
                  </div>
                );
              })}
            </fieldset>
          </section>
        );
      })}
    </Modal>
  );
}

/**
 * Asks the name of the new line before PACHA saves the version (UC-08 main 4, D-643).
 *
 * @param props - The error that the core's refusal left, whether the save is under way, and what
 *     runs on save and on close.
 * @returns The dialog.
 */
export function LineDialog({
  error,
  busy,
  onSave,
  onClose,
}: {
  readonly error: string | undefined;
  readonly busy: boolean;
  readonly onSave: (line: string) => void;
  readonly onClose: () => void;
}): ReactNode {
  const [line, setLine] = useState('');
  const [empty, setEmpty] = useState(false);
  const message = empty ? TEXTS.lineRequired : error;
  return (
    <Modal
      title={TEXTS.lineTitle}
      description={TEXTS.lineText}
      action={TEXTS.save}
      busy={busy}
      onAction={() => {
        const name = line.trim();
        setEmpty(name === '');
        if (name !== '') {
          onSave(name);
        }
      }}
      onClose={onClose}
    >
      <TextField
        label={TEXTS.lineLabel}
        value={line}
        check={message === undefined ? undefined : { kind: 'error', message }}
        onChange={(event) => {
          setLine(event.target.value);
          setEmpty(false);
        }}
      />
    </Modal>
  );
}
