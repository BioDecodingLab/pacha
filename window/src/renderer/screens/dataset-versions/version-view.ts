/**
 * The pure rules of the screen «Conjuntos de datos»: the request that the sentence builds, what
 * each report and preview says, and the words of the checks and warnings (UC-08, UC-38).
 *
 * The rules take the core's answers and the names that the screen read, and give plain text, so
 * that a test checks each rule without a window.
 */

import type { components } from '../../../shared/api/schema.ts';
import {
  BLOCKER_TEXTS,
  counted,
  day,
  EVIDENCE_TEXTS,
  figure,
  listed,
  MODEL_STATE_TEXTS,
  percent,
  RANK_TEXTS,
  ROLE_TEXTS,
  TEXTS,
  WARNING_TEXTS,
} from './texts.ts';

type Schemas = components['schemas'];

/** A dataset version as UC-38 reports it. */
export type Report = Schemas['DatasetVersionReport'];
/** What a version would hold, as UC-08 previews it. */
export type Preview = Schemas['DatasetPreview'];
/** One category of a preview. */
export type Category = Schemas['CategoryPreview'];
/** The request of a preview and of a new version. */
export type Request = Schemas['DatasetRequest'];
/** What the actor decided for one category (UC-08 V2, E2, E7). */
export type Decision = Schemas['CategoryDecision'];
/** What PACHA proposes for a thin category (UC-08 V2). */
export type Proposal = Schemas['DatasetCategoryProposal'];
/** The saved version that the screen reads after saving. */
export type Saved = Schemas['DatasetVersionSummary'];

/** One category by its field and value. */
export type CategoryRef = Schemas['CategoryRef'];

/** The action that merges a category into its coarser rank (UC-08 V2). */
export const MERGE = 'merge into coarser rank';
/** The action that caps the training crops of the larger categories (UC-08 V2). */
export const CAP = 'cap training crops';

/** The name of a value, such as a species (CODING_RULES, section 3). */
export interface ValueName {
  readonly name: string;
  readonly scientificName: string | null;
  readonly rank: Schemas['TaxonRank'] | null;
}

/** The names that the screen reads for the identifiers of a preview or a report. */
export interface Names {
  readonly fields: ReadonlyMap<string, string>;
  readonly values: ReadonlyMap<string, ValueName>;
  /** The station codes that the reader's role can read, by station identifier. */
  readonly stations: ReadonlyMap<string, string>;
  /** The name and version of each detector that the reader's role reads. */
  readonly detectors: ReadonlyMap<string, string>;
  /** Why a read of names failed, in words; a refusal for her role leaves it undefined. */
  readonly problem: string | undefined;
}

/** The choices of the sentence «Quiero un conjunto de …». */
export interface Draft {
  readonly surveys: readonly string[];
  readonly deployments: readonly string[];
  /** The first day of the period as `YYYY-MM-DD`, or empty. */
  readonly from: string;
  /** The last day of the period as `YYYY-MM-DD`, or empty. */
  readonly to: string;
  /** The target fields, one or several (D-555). */
  readonly fields: readonly string[];
  readonly evidence: Schemas['EvidenceLevel'];
  /** The decisions, as the request sends them, so that each dialog shows what the core gets. */
  readonly decisions: readonly Decision[];
  /** The values that each earlier merge took together, so that taking one back takes all. */
  readonly merged: readonly (readonly string[])[];
  /** The caps that merged species had, which taking a merge back gives them again. */
  readonly passedCaps: readonly PassedCap[];
}

/** The cap that a species had when it merged into its coarser rank (UC-08 V2.1). */
export interface PassedCap {
  readonly from: CategoryRef;
  /** The category whose cap decision holds it meanwhile, or null when none can. */
  readonly to: CategoryRef | null;
  readonly cap: number;
  /** Whether that category is capped only by merges, so that taking the last back ends it. */
  readonly lent: boolean;
}

/** The sentence's start: no scope or field yet, and Final fields only (UC-08 main 1). */
export const EMPTY_DRAFT: Draft = {
  surveys: [],
  deployments: [],
  from: '',
  to: '',
  fields: [],
  evidence: 'Final fields',
  decisions: [],
  merged: [],
  passedCaps: [],
};

/**
 * Says what keeps the sentence from asking for a preview.
 *
 * @param draft - The choices of the sentence.
 * @returns The first problem in words, or undefined when the sentence is complete.
 */
export function draftProblem(draft: Draft): string | undefined {
  // A scope is surveys, deployments or a period, so any one of the three will do (UC-08 main 1).
  const chosen = draft.surveys.length + draft.deployments.length;
  if (chosen === 0 && draft.from === '' && draft.to === '') {
    return TEXTS.noScope;
  }
  if (draft.fields.length === 0) {
    return TEXTS.noField;
  }
  if ((draft.from === '') !== (draft.to === '')) {
    return TEXTS.halfPeriod;
  }
  // Two dates written YYYY-MM-DD compare as text in the order of the calendar.
  return draft.from > draft.to ? TEXTS.backwardPeriod : undefined;
}

/**
 * Builds the request of a preview and of a new version from a complete sentence.
 *
 * Media that show people stay out: no read tells the screen the organisation's signed choice, and
 * a copy that includes them without it would break D-961.
 *
 * @param draft - The choices of the sentence, with no problem.
 * @param confirmedWithoutFairSplit - Whether the actor confirmed the warning of E3.
 * @returns The request of a version drawn afresh.
 */
export function requestOf(draft: Draft, confirmedWithoutFairSplit = false): Request {
  return {
    scope: {
      surveys: [...draft.surveys],
      deployments: [...draft.deployments],
      period: draft.from === '' ? null : { start: draft.from, end: draft.to },
    },
    target_fields: [...draft.fields],
    evidence_level: draft.evidence,
    decisions: [...draft.decisions],
    left_out_media: [],
    parent_version: null,
    retraining_request: null,
    people_media: 'LeaveOut',
    confirmed_without_fair_split: confirmedWithoutFairSplit,
  };
}

// The genus of a species, which the first word of its scientific name of two words or more gives.
function genusOf(value: string, names: Names): string | undefined {
  const words = names.values.get(value)?.scientificName?.split(' ') ?? [];
  return words.length > 1 ? words[0] : undefined;
}

/**
 * Finds the other categories that a merge of one category takes with it (UC-08 V2.1).
 *
 * The core merges only the categories that carry a decision, so the screen sends one for each.
 * A proposal names the categories of a thin category's rank. For another species, the categories
 * of its genus are those whose scientific names start with the same word. No read tells the screen
 * the family of a genus, so a merge of a higher rank finds only what a proposal names.
 *
 * @param category - The category that the actor merges.
 * @param preview - The preview.
 * @param proposals - Every proposal of the preview.
 * @param names - The names read.
 * @returns The other categories of its rank in the scope.
 */
export function mergeMates(
  category: CategoryRef,
  preview: Preview,
  proposals: readonly Proposal[],
  names: Names,
): readonly CategoryRef[] {
  const other = (found: CategoryRef): boolean => found.value !== category.value;
  const proposed = proposals
    .filter((proposal) => proposal.proposed_action === MERGE)
    .map((proposal) => [proposal.category, ...proposal.merged_with])
    .find((group) => group.some((found) => found.value === category.value));
  if (proposed !== undefined) {
    return proposed.filter(other);
  }
  const species = preview.categories
    .filter((found) => found.rank === 'species' && found.category.field === category.field)
    .map((found) => found.category);
  const genus = species.some((found) => !other(found)) ? genusOf(category.value, names) : undefined;
  return genus === undefined
    ? []
    : species.filter((found) => other(found) && genusOf(found.value, names) === genus);
}

/**
 * Says whether two species of one field share a genus, even when one has left the preview.
 *
 * @param one - A category.
 * @param other - Another category.
 * @param names - The names read.
 * @returns Whether both are species of one genus.
 */
export function shareGenus(one: CategoryRef, other: CategoryRef, names: Names): boolean {
  const genus = genusOf(one.value, names);
  return one.field === other.field && genus !== undefined && genus === genusOf(other.value, names);
}

/** What a merge of a category does to the others, which the preview and its names tell. */
export interface RankRules {
  /** Gives the other categories that a merge of one category takes with it. */
  readonly matesOf: (category: CategoryRef) => readonly CategoryRef[];
  /** Says whether two species share a genus, even when one has left the preview. */
  readonly sameGenus: (one: CategoryRef, other: CategoryRef) => boolean;
  /** Gives the category of the coarser rank that a merge turns a category into, when known. */
  readonly coarserOf: (category: CategoryRef) => CategoryRef | undefined;
}

const NO_RANKS: RankRules = {
  matesOf: () => [],
  sameGenus: () => false,
  coarserOf: () => undefined,
};

/**
 * Builds the rules of the ranks that a preview shows.
 *
 * A proposal names the coarser category of a thin one. For another species, it is the value that
 * bears the genus as its scientific name, or as its name when it has none.
 *
 * @param preview - The preview.
 * @param proposals - Every proposal of the preview.
 * @param names - The names read.
 * @returns The rules.
 */
export function rankRules(
  preview: Preview,
  proposals: readonly Proposal[],
  names: Names,
): RankRules {
  return {
    matesOf: (category) => mergeMates(category, preview, proposals, names),
    sameGenus: (one, other) => shareGenus(one, other, names),
    coarserOf: (category) => {
      const named = proposals.find((proposal) =>
        [proposal.category, ...proposal.merged_with].some(
          (found) => found.value === category.value,
        ),
      )?.coarser_category;
      if (named != null) {
        return named;
      }
      const genus = genusOf(category.value, names);
      const bearer = [...names.values].find(
        ([, known]) => genus !== undefined && (known.scientificName ?? known.name) === genus,
      );
      return bearer === undefined ? undefined : { field: category.field, value: bearer[0] };
    },
  };
}

/**
 * Adds decisions to the draft, the newer one of a category replacing the older one.
 *
 * A merge takes every category of its rank with it, and taking one of them back takes all back, so
 * that no category holds another (UC-08 V2.1). Only a drop holds against a merge, and a dropped
 * species that comes back joins the merge of its genus. A version keeps one cap for its larger
 * categories (Q17 of `generate_dataset_version`), so the newest number holds for every capped
 * category, and a capped species passes its cap to the category that it merges into.
 *
 * @param draft - The draft.
 * @param decisions - The new decisions.
 * @param kept - Categories that the actor left as they are, whose older decision goes too.
 * @param ranks - What a merge does to the other categories of its rank.
 * @returns The draft with them.
 */
export function withDecisions(
  draft: Draft,
  decisions: readonly Decision[],
  kept: readonly CategoryRef[] = [],
  ranks: RankRules = NO_RANKS,
): Draft {
  const valueOf = (decision: Decision): string => decision.category.value;
  const dropped = new Set(decisions.filter((d) => d.action === 'drop').map(valueOf));
  const unmerged = new Set([
    ...kept.map((category) => category.value),
    ...decisions.filter((d) => d.action !== MERGE).map(valueOf),
  ]);
  const released = draft.merged.filter((group) => group.some((value) => unmerged.has(value)));
  const freed = new Set(released.flat());
  const isFreed = (decision: Decision): boolean =>
    decision.action === MERGE && freed.has(valueOf(decision));
  const chosen = decisions.filter((d) => d.action === MERGE && !isFreed(d));
  const merges = chosen.map((decision) => ({
    category: decision.category,
    mates: ranks.matesOf(decision.category).filter((mate) => !dropped.has(mate.value)),
  }));
  const taken = merges.flatMap((merge) => merge.mates);
  const standing = [
    ...draft.decisions.filter((d) => d.action === MERGE && !isFreed(d)),
    ...chosen,
  ].map((decision) => decision.category);
  // A species whose drop she takes back would stand beside the genus that holds its mates.
  const back = draft.decisions
    .filter((d) => d.action === 'drop' && unmerged.has(valueOf(d)) && !dropped.has(valueOf(d)))
    .flatMap((decision) => {
      const mate = standing.find((found) => ranks.sameGenus(found, decision.category));
      return mate === undefined ? [] : [{ category: decision.category, mate }];
    });
  // Two chosen merges may share a mate, so each absorbed category counts once, by its value.
  const absorbed = new Map(
    [...taken, ...back.map((found) => found.category)].map((found) => [found.value, found]),
  );
  const merged = (category: CategoryRef): Decision => ({
    category,
    action: MERGE,
    training_crop_cap: null,
  });
  const replaced = new Set([...decisions.map(valueOf), ...absorbed.keys(), ...unmerged]);
  const decided = [
    ...draft.decisions.filter((d) => !replaced.has(valueOf(d)) && !isFreed(d)),
    ...decisions.filter((d) => !isFreed(d) && !absorbed.has(valueOf(d))),
    ...[...absorbed.values()].map(merged),
  ];
  // A species absorbed in this apply may have had its cap chosen in the same dialog. One that
  // she left as it was passes none, because leaving it removes its cap (Q17).
  const keptValues = new Set(kept.map((category) => category.value));
  const capBefore = (value: string): number | null =>
    keptValues.has(value)
      ? null
      : ([...decisions, ...draft.decisions].find((d) => valueOf(d) === value && d.action === CAP)
          ?.training_crop_cap ?? null);
  const caps = passCaps(draft.passedCaps, decided, capBefore, ranks);
  const newest = decisions.find((decision) => decision.action === CAP)?.training_crop_cap;
  // The dialog of all categories sends an earlier merge again. A second group for it could
  // outlive the undo of the first and then cancel a new merge of its categories (UC-08 main 4).
  const grouped = new Set(draft.merged.flat());
  const groups = [
    ...draft.merged.filter((group) => !released.includes(group)),
    ...merges
      .filter((merge) => !grouped.has(merge.category.value))
      .map((merge) => [merge.category, ...merge.mates].map((category) => category.value)),
  ];
  return {
    ...draft,
    decisions: caps.decisions.map((decision) =>
      decision.action === CAP && newest != null
        ? { ...decision, training_crop_cap: newest }
        : decision,
    ),
    merged: groups.map((group) => [
      ...group,
      ...back.filter((found) => group.includes(found.mate.value)).map((f) => f.category.value),
    ]),
    passedCaps: caps.passedCaps.map((passed) => ({ ...passed, cap: newest ?? passed.cap })),
  };
}

// Moves caps between merged species and the categories that hold them: a species that merges
// passes its cap on, and one that leaves its merge gets it back, unless she removed the cap from
// the category that held it.
function passCaps(
  earlier: readonly PassedCap[],
  decided: readonly Decision[],
  capBefore: (value: string) => number | null,
  ranks: RankRules,
): Pick<Draft, 'decisions' | 'passedCaps'> {
  const decisionOn = (category: CategoryRef): Decision | undefined =>
    decided.find((decision) => decision.category.value === category.value);
  const standing = earlier.filter(
    (passed) => passed.to === null || decisionOn(passed.to)?.action === CAP,
  );
  const held = standing.filter((passed) => decisionOn(passed.from)?.action === MERGE);
  // A species that no decision names has left its merge, and she chose nothing else for it.
  const returned = standing
    .filter((passed) => decisionOn(passed.from) === undefined)
    .map((passed): Decision => ({
      category: passed.from,
      action: CAP,
      training_crop_cap: passed.cap,
    }));
  // A category that takes its own cap back in this apply holds it before a species passes one.
  const settled = [...decided, ...returned];
  const holderDecision = (category: CategoryRef): Decision | undefined =>
    settled.find((decision) => decision.category.value === category.value);

  const passing = decided.flatMap(({ category, action }): PassedCap[] => {
    const cap = action === MERGE ? capBefore(category.value) : null;
    if (cap === null) {
      return [];
    }
    const coarser = ranks.coarserOf(category);
    const holder = coarser === undefined ? undefined : holderDecision(coarser);
    // A dropped or merged category holds no cap, since a request has one decision for each.
    if (coarser === undefined || (holder !== undefined && holder.action !== CAP)) {
      return [{ from: category, to: null, cap, lent: false }];
    }
    const lent =
      holder === undefined ||
      earlier.some((passed) => passed.lent && passed.to?.value === coarser.value);
    return [{ from: category, to: coarser, cap, lent }];
  });
  const passedCaps = [...held, ...passing];

  // Two species may pass their caps to one category, which takes one decision.
  const added = new Map(
    passing.flatMap(({ to, cap }) =>
      to === null || holderDecision(to) !== undefined
        ? []
        : [[to.value, { category: to, action: CAP, training_crop_cap: cap }] as const],
    ),
  );
  // A category capped only by merges ends its cap with the last species that passed one to it.
  const ended = new Set(
    standing
      .filter((passed) => passed.lent)
      .map((passed) => passed.to?.value)
      .filter((value) => !passedCaps.some((passed) => passed.to?.value === value)),
  );
  const decisions = [...settled, ...added.values()].filter(
    (decision) => !ended.has(decision.category.value),
  );
  return { decisions, passedCaps };
}

/**
 * Makes each lent cap on an answered category the actor's own (UC-08 V2.2).
 *
 * Only the dialog of the proposals asks about one category's cap. The dialog of all categories
 * sends every cap again with the one number of the version, so it answers for no category.
 *
 * @param draft - The draft.
 * @param answers - The decisions that the dialog of the proposals sends.
 * @returns The draft whose caps on those categories no longer end with a merge taken back.
 */
export function ownAnswers(draft: Draft, answers: readonly Decision[]): Draft {
  const answered = new Set(answers.map((decision) => decision.category.value));
  return {
    ...draft,
    passedCaps: draft.passedCaps.map((passed) =>
      passed.to !== null && answered.has(passed.to.value) ? { ...passed, lent: false } : passed,
    ),
  };
}

/**
 * Says whether the actor's own decision answers a proposal for a category.
 *
 * @param draft - The draft.
 * @param category - The category.
 * @returns Whether it has a decision other than a cap that merges alone put on it (UC-08 V2).
 */
export function hasOwnDecision(draft: Draft, category: CategoryRef): boolean {
  return (
    draft.decisions.some((decision) => decision.category.value === category.value) &&
    !draft.passedCaps.some((passed) => passed.lent && passed.to?.value === category.value)
  );
}

/**
 * Names a value, such as a species.
 *
 * @param value - The value's identifier.
 * @param names - The names read.
 * @returns Its common name, or words that say the reader cannot see it (D-955).
 */
export function valueName(value: string, names: Names): string {
  const unnamed = names.problem === undefined ? TEXTS.unnamedValue : TEXTS.unreadName;
  return names.values.get(value)?.name ?? unnamed;
}

/**
 * Names an observation field.
 *
 * @param field - The field's identifier.
 * @param names - The names read.
 * @returns Its name, or words that say why the screen has none.
 */
export function fieldName(field: string, names: Names): string {
  const unnamed = names.problem === undefined ? TEXTS.unnamedField : TEXTS.unreadName;
  return names.fields.get(field) ?? unnamed;
}

/**
 * Words the scientific name and rank that follow a species' common name.
 *
 * @param value - The value's identifier.
 * @param rank - The rank that the preview gives, which wins over the value's own.
 * @param names - The names read.
 * @returns Such as «Tapirus pinchaque · especie», or empty for a value that has neither.
 */
export function valueDetail(
  value: string,
  rank: Schemas['TaxonRank'] | null,
  names: Names,
): string {
  const known = names.values.get(value);
  const shownRank = rank ?? known?.rank ?? null;
  return [known?.scientificName ?? null, shownRank === null ? null : RANK_TEXTS[shownRank]]
    .filter((part) => part !== null)
    .join(' · ');
}

/**
 * Names a station of a preview.
 *
 * A role that reads no station code, as an ML practitioner's, gets the station's place in the
 * draw's random order, so that two mentions of one station read the same.
 *
 * @param station - The station's identifier.
 * @param split - The preview's split.
 * @param names - The names read.
 * @returns The station's code, or such as «estación 3».
 */
export function stationName(station: string, split: Schemas['SplitPreview'], names: Names): string {
  const code = names.stations.get(station);
  if (code !== undefined) {
    return code;
  }
  const drawn = split.random_order.indexOf(station);
  const place =
    drawn >= 0 ? drawn : split.station_places.findIndex((found) => found.station === station);
  return `estación ${String(place + 1)}`;
}

/** The totals of a preview, which its title and its checks read. */
export interface Totals {
  readonly categories: number;
  readonly photos: number;
  readonly tracks: number;
  readonly testTracks: number;
}

/**
 * Adds up the categories of a preview.
 *
 * @param preview - The preview.
 * @returns The number of categories, their photos, their tracks and those that test.
 */
export function totalsOf(preview: Preview): Totals {
  return preview.categories.reduce<Totals>(
    (sum, found) => ({
      categories: sum.categories + 1,
      photos: sum.photos + found.frames,
      tracks: sum.tracks + found.tracks,
      testTracks: sum.testTracks + found.test_tracks,
    }),
    { categories: 0, photos: 0, tracks: 0, testTracks: 0 },
  );
}

/**
 * Words the warnings of a category, once each.
 *
 * @param found - The category.
 * @returns The words, or none when the category is fine.
 */
export function warningsOf(found: Category): readonly string[] {
  return [...new Set(found.warnings.map((warning) => WARNING_TEXTS[warning]))];
}

/** One check of the draw and whether the preview's split passes it. */
export interface Check {
  readonly passes: boolean;
  readonly text: string;
}

const HALF = 0.5;

/**
 * Words the checks of a draw: what each tests and whether it passes (D-556, D-627, D-642).
 *
 * The first check is the share of tracks held back, which the draw reaches by construction and
 * the preview lists in no `SplitCheck`.
 *
 * @param preview - The preview, with a fair split.
 * @param names - The names read.
 * @returns The checks in the order of the frame 713:97639, with habitats and localities apart, and
 *     last the check of the two groups, which the frame lacks.
 */
export function checksOf(preview: Preview, names: Names): readonly Check[] {
  const { split } = preview;
  const totals = totalsOf(preview);
  const failed = (check: Schemas['SplitCheck']): boolean =>
    preview.failed_checks.some((found) => found.check === check);
  const held = split.held_back_stations.length;
  const spreadFailed = failed('SpreadOverLocalitiesAndHabitats');
  // The core names one check for habitats and localities, so each line tests its own reach: a
  // draw holds back a few stations and must reach as many values as it can with them (D-627).
  const spread = (of: (place: Schemas['DatasetStationPlace']) => string): Check => {
    const all = new Set(split.station_places.map(of));
    const tested = new Set(
      split.station_places
        .filter((place) => split.held_back_stations.includes(place.station))
        .map(of),
    );
    const missing = [...all].filter((found) => !tested.has(found));
    const passes = !spreadFailed || tested.size >= Math.min(all.size, held);
    return {
      passes,
      text: passes
        ? `Prueba en ${listed([...tested])}`
        : `Prueba solo en ${listed([...tested])}: falta ${listed(missing)}`,
    };
  };
  const reached = [spread((place) => place.habitat), spread((place) => place.locality)];
  const spreadChecks =
    spreadFailed && reached.every((check) => check.passes)
      ? [{ passes: false, text: 'La prueba no se reparte entre los hábitats y las localidades' }]
      : reached;
  const over = preview.failed_checks.find(
    (found) => found.check === 'NoStationOverHalfOfTestTracks',
  );
  const unplaced = preview.unplaced_categories.map((found) => {
    const stations = [...found.stations].map((station) => stationName(station, split, names));
    return (
      `${valueName(found.category.value, names)} queda sin prueba: ` +
      `solo está en ${listed(stations.sort((left, right) => left.localeCompare(right, 'es')))}`
    );
  });
  return [
    {
      // The share is a fact of the split: the core names no check that it could fail.
      passes: true,
      text:
        `${figure(totals.testTracks)} de ${figure(totals.tracks)} pistas a prueba ` +
        `(${percent(totals.tracks === 0 ? 0 : totals.testTracks / totals.tracks)})`,
    },
    {
      passes: !failed('MinimumHeldBackStations'),
      text:
        `${counted(held, 'lugar', 'lugares')} de prueba: ` +
        (failed('MinimumHeldBackStations') ? 'no llega al mínimo' : 'llega al mínimo'),
    },
    {
      passes: !failed('NoStationOverHalfOfTestTracks'),
      text:
        over?.station == null
          ? 'Ninguno con más de la mitad de las pistas de prueba'
          : `${stationName(over.station, split, names)} tiene el ` +
            `${percent(over.test_share ?? HALF)} de las pistas de prueba`,
    },
    ...spreadChecks,
    {
      passes: unplaced.length === 0,
      text:
        unplaced.length === 0
          ? 'Cada categoría tiene un lugar de prueba donde se puede'
          : unplaced.join('; '),
    },
    {
      passes: !failed('EachCategoryInTwoGroups'),
      text: 'Cada categoría está en dos de los cinco grupos donde se puede',
    },
  ];
}

/** The stations of each of the three parts of a split, as its codes. */
export interface Parts {
  readonly test: readonly string[];
  readonly validation: readonly string[];
  readonly training: readonly string[];
}

/**
 * Sorts the stations of a split by the part of their group (D-819).
 *
 * Group 1 is held back, group 2 validates and groups 3 to 5 train. A version with no groups trains
 * on every station (D-659).
 *
 * @param split - The split.
 * @param names - The names read.
 * @returns The stations of each part.
 */
export function partsOf(split: Schemas['SplitPreview'], names: Names): Parts {
  const inGroups = (wanted: (group: number) => boolean): string[] =>
    split.groups
      .filter((group) => wanted(group.group))
      .flatMap((group) => group.stations)
      .map((station) => stationName(station, split, names))
      .sort((left, right) => left.localeCompare(right, 'es'));
  const training =
    split.groups.length === 0
      ? split.station_places.map((place) => stationName(place.station, split, names))
      : inGroups((group) => group > 2);
  return {
    test: split.held_back_stations
      .map((station) => stationName(station, split, names))
      .sort((left, right) => left.localeCompare(right, 'es')),
    validation: inGroups((group) => group === 2),
    training,
  };
}

/**
 * Says why a scope has no fair split (UC-08 E3).
 *
 * The core gives the same reason when a scope has stations enough but none of its draws can hold
 * back the minimum, so the words then count no shortage.
 *
 * @param warning - The warning of the preview.
 * @returns The reason as a sentence.
 */
export function unfairText(warning: Schemas['UnfairSplitWarning']): string {
  if (warning.reason === 'OneStationHoldsEverySequence') {
    return TEXTS.unfairOneStation;
  }
  const held = counted(warning.stations_in_scope, 'estación', 'estaciones');
  return warning.stations_in_scope < warning.minimum_stations
    ? `El alcance tiene ${held} y hacen falta ${figure(warning.minimum_stations)}.`
    : `El alcance tiene ${held}, pero ningún sorteo aparta ` +
        `${figure(warning.minimum_stations)} con la prueba equilibrada.`;
}

/** The two ways a preview's split needs the actor: a category left out of the test (E2, E7). */
export const PlacingProblem = {
  /** No draw passed with every category at a held-back station (E7). */
  NoDrawPasses: 'no-draw-passes',
  /** A category cannot go to any held-back station (E2). */
  CategoryUnplaced: 'category-unplaced',
} as const;

/** One of the two ways. */
export type PlacingProblem = (typeof PlacingProblem)[keyof typeof PlacingProblem];

/**
 * Tells E2 from E7.
 *
 * A search that passed every check draws once or more and leaves unplaced only the categories that
 * no draw could place (E2). A search that ran to the cap keeps the check of every category failed
 * (E7).
 *
 * @param preview - The preview.
 * @returns The exception to show, or undefined when every category has a place.
 */
export function placingProblem(preview: Preview): PlacingProblem | undefined {
  if (preview.unplaced_categories.length === 0) {
    return undefined;
  }
  return preview.failed_checks.some((found) => found.check === 'EveryCategoryAtHeldBackStation')
    ? PlacingProblem.NoDrawPasses
    : PlacingProblem.CategoryUnplaced;
}

/**
 * Words the fix that PACHA proposes for one thin category, as the banner of V2 writes it.
 *
 * @param proposal - The proposal.
 * @param names - The names read.
 * @returns Such as «Margay tiene 94 recortes para entrenar, menos de 150: PACHA propone …».
 */
export function proposalText(proposal: Proposal, names: Names): string {
  const name = valueName(proposal.category.value, names);
  const start =
    `${name} tiene ${counted(proposal.training_crops, 'recorte', 'recortes')} ` +
    'para entrenar, menos de 150: PACHA propone';
  switch (proposal.proposed_action) {
    case 'merge into coarser rank': {
      const others = proposal.merged_with.map((other) => valueName(other.value, names));
      const coarser =
        proposal.coarser_category === null
          ? 'su rango superior'
          : valueName(proposal.coarser_category.value, names);
      return `${start} unirla${others.length === 0 ? '' : ` con ${listed(others)}`} en ${coarser}.`;
    }
    case 'drop':
      return `${start} quitarla.`;
    case 'cap training crops':
      return `${start} limitar las categorías grandes.`;
  }
}

/**
 * Says what each kind of absent media means for a run on the version (UC-38 V2.1; frame
 * 398:88265).
 *
 * Each kind has its own count and consequence, and the «Papelera» one line for each erasure day.
 *
 * @param report - The report.
 * @returns One sentence for each kind, or none when nothing is absent.
 */
export function repeatText(report: Report): readonly string[] {
  const absent = report.absent_media;
  if (absent === null) {
    return [];
  }
  const never = `${report.name} nunca se podrá repetir entera`;
  const media = (count: number): string => counted(count, 'medio', 'medios');
  const lines: string[] = [];
  const add = (count: number, one: string, many: string): void => {
    if (count > 0) {
      lines.push(count === 1 ? one : many);
    }
  };
  add(
    absent.awaiting_restore,
    `1 medio espera una restauración: nada puede repetirse sobre ${report.name} hasta que ` +
      'la coordinación lo restaure.',
    `${media(absent.awaiting_restore)} esperan una restauración: nada puede repetirse sobre ` +
      `${report.name} hasta que la coordinación los restaure.`,
  );
  add(
    absent.lost,
    `1 medio perdido: la coordinación lo marcó como perdido, así que ${never}.`,
    `${figure(absent.lost)} medios perdidos: la coordinación los marcó como perdidos, ` +
      `así que ${never}.`,
  );
  add(
    absent.erased,
    `1 medio borrado: una restauración lo salta, así que ${never}.`,
    `${figure(absent.erased)} medios borrados: una restauración los salta, así que ${never}.`,
  );
  add(
    absent.retained,
    `1 medio retenido con «retener»: salió de la carpeta compartida, la única que lee una ` +
      `versión, así que ${never}.`,
    `${figure(absent.retained)} medios retenidos con «retener»: salieron de la carpeta ` +
      `compartida, la única que lee una versión, así que ${never}.`,
  );
  const days = new Map<string, number>();
  for (const found of absent.in_bin) {
    days.set(found.erase_on, (days.get(found.erase_on) ?? 0) + found.count);
  }
  for (const [date, count] of [...days].sort(([left], [right]) => left.localeCompare(right))) {
    const restore = count === 1 ? 'restaurarlo' : 'restaurarlos';
    lines.push(
      `${media(count)} en la «Papelera»: la coordinación puede ${restore} hasta el ${day(date)}; ` +
        `después, ${never}.`,
    );
  }
  return lines;
}

/**
 * Counts what used a version, for the «Uso» column.
 *
 * @param report - The report.
 * @returns Such as «2 entrenamientos · 1 evaluación», or «sin uso todavía».
 */
export function usageText(report: Report): string {
  const parts = [
    report.runs.length === 0 ? '' : counted(report.runs.length, 'entrenamiento', 'entrenamientos'),
    report.evaluations.length === 0
      ? ''
      : counted(report.evaluations.length, 'evaluación', 'evaluaciones'),
  ].filter((part) => part !== '');
  return parts.length === 0 ? TEXTS.noUse : parts.join(' · ');
}

/**
 * Gives the codes of the stations of a report in one part of the split.
 *
 * @param report - The report.
 * @param part - The part.
 * @returns The codes, in order.
 */
export function stationCodes(report: Report, part: Schemas['SplitPart']): readonly string[] {
  return report.stations
    .filter((station) => station.part === part)
    .map((station) => station.station)
    .sort((left, right) => left.localeCompare(right, 'es'));
}

/**
 * Adds one count over the categories of a version.
 *
 * @param categories - The category counts.
 * @param count - The count to add, such as the frames.
 * @returns The sum; a category without the figure adds nothing.
 */
export function sumOf(
  categories: readonly Schemas['CategoryCount'][],
  count: 'frames' | 'crops' | 'tracks' | 'examples',
): number {
  return categories.reduce((sum, found) => sum + (found[count] ?? 0), 0);
}

/**
 * Words the scope of a version: its surveys, its deployments and its period.
 *
 * @param scope - The scope.
 * @param surveys - The survey names by identifier.
 * @returns Such as «Monitoreo 2026 · 2 despliegues · 1 feb 2026 a 30 jun 2026».
 */
export function scopeText(
  scope: Schemas['DatasetScope'],
  surveys: ReadonlyMap<string, string>,
): string {
  const named = scope.surveys.map((survey) => surveys.get(survey) ?? 'una campaña');
  // A report names no deployment, so the scope says how many it holds.
  const deployments =
    scope.deployments.length === 0
      ? ''
      : counted(scope.deployments.length, 'despliegue', 'despliegues');
  const period =
    scope.period === null ? '' : `${day(scope.period.start)} a ${day(scope.period.end)}`;
  return [listed(named), deployments, period].filter((part) => part !== '').join(' · ');
}

/** One row of a report or of the saved version: its term and its lines. */
export interface Row {
  readonly term: string;
  readonly lines: readonly string[];
}

function row(term: string, ...lines: readonly string[]): Row {
  return { term, lines: lines.filter((line) => line !== '') };
}

function parentLine(report: Report): string {
  if (report.parent !== null) {
    return `Línea de ${report.line}; su madre es ${report.parent}`;
  }
  const old =
    report.replaces_line === null
      ? ''
      : ` Sus cifras y las de la línea de ${report.replaces_line} no se comparan.`;
  return `Ninguna: empezó una línea nueva con un sorteo nuevo.${old}`;
}

function categoriesLine(report: Report, names: Names): string {
  const photos = sumOf(report.categories, 'frames');
  const named = report.categories.map((found) => {
    const counts = [
      found.frames === null ? '' : counted(found.frames, 'foto', 'fotos'),
      found.tracks === null ? '' : counted(found.tracks, 'pista', 'pistas'),
    ].filter((part) => part !== '');
    const name = valueName(found.category.value, names);
    return counts.length === 0 ? name : `${name} (${counts.join(', ')})`;
  });
  return (
    `${figure(report.categories.length)}, en ${counted(photos, 'foto', 'fotos')}: ` + listed(named)
  );
}

// Each station by its code, with its locality where her role reads one (UC-38 main 2).
function stationLabels(report: Report, part: Schemas['SplitPart']): readonly string[] {
  return report.stations
    .filter((station) => station.part === part)
    .map((found) =>
      found.locality === null ? found.station : `${found.station} (${found.locality})`,
    )
    .sort((left, right) => left.localeCompare(right, 'es'));
}

function stationRow(report: Report): Row {
  const unseen = stationLabels(report, 'Unseen');
  const validation = stationLabels(report, 'Validation');
  const taught = stationLabels(report, 'Taught');
  const base = stationLabels(report, 'SeenThroughBase');
  const some = (found: readonly string[], one: string, many: string): string =>
    `${figure(found.length)} ${found.length === 1 ? one : many}: ${listed(found)}`;
  return row(
    'Estaciones',
    unseen.length === 0
      ? 'Ninguna apartada: sin prueba en un lugar nuevo, y su modelo no se acepta'
      : some(unseen, 'apartada', 'apartadas'),
    validation.length === 0
      ? ''
      : some(validation, 'del grupo 2, que valida', 'del grupo 2, que validan'),
    taught.length === 0 ? '' : some(taught, 'que entrena', 'que entrenan'),
    base.length === 0 ? '' : `${listed(base)}: vistas a través del modelo base`,
  );
}

function runsRow(report: Report): Row {
  const models = report.runs.map((run) =>
    run.model === null || run.model_state === null
      ? 'una ejecución sin modelo'
      : `${run.model}, ${MODEL_STATE_TEXTS[run.model_state]}`,
  );
  return row('Entrenamientos', models.length === 0 ? 'Ninguno' : models.join('; '));
}

function changesRow(report: Report, names: Names): Row | undefined {
  const changes = report.changes_from_parent;
  if (changes === null) {
    return undefined;
  }
  const added = changes.categories_added.map((value) => valueName(value, names));
  const removed = changes.categories_removed.map((value) => valueName(value, names));
  const examples = changes.examples.map(
    (change) =>
      `${valueName(change.category, names)} ${figure(change.in_parent)} → ` +
      figure(change.in_version),
  );
  return row(
    `Cambios frente a ${report.parent ?? 'la madre'}`,
    added.length === 0 ? '' : `Se añadió ${listed(added)}`,
    removed.length === 0 ? '' : `Se quitó ${listed(removed)}`,
    examples.length === 0 ? '' : `Ejemplos: ${examples.join(', ')}`,
    changes.kept_stations.length === 0
      ? ''
      : `Lugares de prueba conservados: ${listed(changes.kept_stations)}`,
    ...changes.new_stations.map(
      (found) =>
        `${found.station}, nueva en la línea: sorteada en ${found.draw.toFixed(2).replace('.', ',')}, ` +
        `${found.to_test ? 'bajo' : 'sobre'} la parte de ` +
        `${found.share.toFixed(2).replace('.', ',')}, ${found.to_test ? 'va a prueba' : 'entrena'}`,
    ),
    counted(changes.answers_used, 'respuesta usada', 'respuestas usadas'),
  );
}

function movedRow(report: Report): Row | undefined {
  if (report.media_moved.length === 0) {
    return undefined;
  }
  const moves = new Map<string, number>();
  for (const moved of report.media_moved) {
    const move = `estaban en ${moved.station_then} y ahora en ${moved.station_now}`;
    moves.set(move, (moves.get(move) ?? 0) + 1);
  }
  return row(
    'Medios movidos',
    ...[...moves].map(([move, count]) => `${counted(count, 'medio', 'medios')} ${move}`),
  );
}

/**
 * Builds the rows of the report of one version (UC-38 main 2).
 *
 * @param report - The report.
 * @param names - The names of its categories.
 * @param surveys - The survey names by identifier.
 * @returns The rows with something to say, in the order of the frame 921:128763.
 */
export function reportRows(
  report: Report,
  names: Names,
  surveys: ReadonlyMap<string, string>,
): readonly Row[] {
  const rows: readonly (Row | undefined)[] = [
    row('Línea y madre', parentLine(report)),
    row(
      'Generada por',
      `${report.generated_by} (${ROLE_TEXTS[report.generated_by_role]}), ` +
        day(report.generated_on),
    ),
    row('Identificador y hash', report.name, report.hash),
    report.request === null
      ? undefined
      : row('Pedido que atiende', `«Atendido»: ${report.request.reason}`),
    row('Alcance', scopeText(report.scope, surveys)),
    row('Nivel de evidencia', EVIDENCE_TEXTS[report.evidence_level]),
    row(
      'Campo objetivo',
      listed(report.target_fields),
      report.other_fields.length === 0 ? '' : `Lleva sin comprobar: ${listed(report.other_fields)}`,
      ...report.restricted_fields.map((field) => `${field}: restringido, sin valores ni conteos`),
    ),
    row(TEXTS.categories, categoriesLine(report, names)),
    report.media_showing_people === null
      ? undefined
      : row(
          'Fotos con personas',
          `${figure(report.media_showing_people)}, incluidas por elección de la organización`,
        ),
    row(
      'Detector y umbral',
      report.detector.detector === ''
        ? 'Sin detector'
        : `${report.detector.detector}, ${String(report.detector.threshold).replace('.', ',')}`,
    ),
    stationRow(report),
    runsRow(report),
    row(
      'Evaluaciones',
      report.evaluations.length === 0
        ? 'Ninguna'
        : report.evaluations.map((found) => `sobre ${found.model}`).join('; '),
    ),
    row(
      'Borrado',
      report.deletable
        ? 'Se puede borrar'
        : `No se puede borrar: ${listed(report.deletion_blockers.map((b) => BLOCKER_TEXTS[b]))}`,
    ),
    changesRow(report, names),
    report.labels_changed === 0
      ? undefined
      : row(
          'Etiquetas',
          `${counted(report.labels_changed, 'etiqueta cambió', 'etiquetas cambiaron')} desde que ` +
            'se guardó',
        ),
    movedRow(report),
    report.blanked_values === 0
      ? undefined
      : row('Valores', counted(report.blanked_values, 'valor borrado', 'valores borrados')),
    repeatText(report).length === 0 ? undefined : row('Medios', ...repeatText(report)),
  ];
  return rows.filter((found) => found !== undefined);
}

/**
 * Words what the split and the labels of a version lack (UC-38 main 2, last point).
 *
 * @param report - The report.
 * @param names - The names of its categories.
 * @returns One line for each note.
 */
export function splitNoteTexts(report: Report, names: Names): readonly string[] {
  return report.split_notes.map((note) => {
    switch (note.kind) {
      case 'NoFairSplit':
        return 'Sin reparto justo: no tiene prueba en un lugar nuevo.';
      case 'CategoryWithoutHeldBackStation':
        return (
          `${note.category === null ? 'Una categoría' : valueName(note.category, names)} ` +
          'no tiene lugar de prueba.'
        );
      case 'NoAgreementFigure':
        return 'Sin cifra de acuerdo entre personas.';
      case 'KeptSplitFailsCheck':
        return note.station === null || note.test_share === null
          ? 'El reparto conservado ya no pasa una comprobación.'
          : `${note.station} tiene el ${percent(note.test_share)} de las pistas de prueba: ` +
              'el reparto conservado ya no pasa la comprobación.';
      case 'FreshDrawNotComparable':
        return 'Sus cifras no se comparan con las de la línea anterior.';
    }
  });
}
