/**
 * The pure rules of the catalogue screen: which species it offers, how the filter narrows the
 * list, what a photo's state shows and what an edit sends (UC-49).
 */

import type { components } from '../../../shared/api/schema.ts';
import type { Flank } from './texts.ts';

type Schemas = components['schemas'];

export type HeightBand = Schemas['HeightBand'];
export type FieldView = Schemas['ObservationFieldView'];
export type Characteristic = Schemas['CharacteristicView'];
export type Summary = Schemas['IndividualSummary'];
export type IndividualView = Schemas['IndividualView'];
export type Detail = Schemas['IndividualDetail'];
export type Photo = Schemas['PhotoView'];
export type FileState = Photo['file_state'];
export type PhotoUpload = Schemas['PhotoUpload'];
export type Change = Schemas['IndividualChange'];

/** A species that the catalogue offers. */
export interface Species {
  readonly id: string;
  readonly name: string;
  readonly scientificName: string | null;
}

/** One species with its list of characteristics and its individuals, as the list draws it. */
export interface SpeciesGroup {
  readonly species: Species;
  readonly characteristics: readonly Characteristic[];
  readonly individuals: readonly Summary[];
  /** True when the filter names no characteristic of this species, so its group is hidden. */
  readonly filteredOut: boolean;
}

/**
 * Gives the values of the species field that are still current. No operation lists the species
 * identified individually, so the screen reads every species of the field and then drops each one
 * that the catalogue's reads refuse (D-284).
 *
 * @param fields - The organisation's observation fields.
 * @returns The candidate species, in the field's order.
 */
export function speciesOfFields(fields: readonly FieldView[]): readonly Species[] {
  return fields
    .filter((field) => field.kind === 'species')
    .flatMap((field) => field.values)
    .filter((value) => value.status === 'Current')
    .map((value) => ({ id: value.value, name: value.name, scientificName: value.scientific_name }));
}

/**
 * Gives the characteristics of one species that the filter's words name. The words span species,
 * since each species keeps its own list.
 *
 * @param list - The species' list.
 * @param words - The words that the expert chose.
 * @returns The identifiers to narrow by.
 */
export function narrowedIds(
  list: readonly Characteristic[],
  words: readonly string[],
): readonly string[] {
  return list.filter((entry) => words.includes(entry.wording)).map((entry) => entry.characteristic);
}

/**
 * Gives the words of the characteristics that the filter holds. The filter keeps identifiers, so
 * a wording that an expert corrects keeps its place in the filter, under its new words (UC-49 V4).
 *
 * @param lists - The lists of every species.
 * @param chosen - The identifiers of the characteristics that the filter holds.
 * @returns Their wordings.
 */
export function wordsOfChosen(
  lists: readonly (readonly Characteristic[])[],
  chosen: readonly string[],
): readonly string[] {
  const held = lists.flat().filter((entry) => chosen.includes(entry.characteristic));
  return held.map((entry) => entry.wording);
}

/**
 * Gives the characteristics that carry the chosen words, of every species.
 *
 * @param lists - The lists of every species.
 * @param words - The words of the pressed chips.
 * @returns Their identifiers, which the filter keeps.
 */
export function idsOfWords(
  lists: readonly (readonly Characteristic[])[],
  words: readonly string[],
): readonly string[] {
  return lists.flatMap((list) => narrowedIds(list, words));
}

/**
 * Gives each wording of the lists once, in the order the lists give them.
 *
 * @param groups - The species groups.
 * @returns The words of the filter chips.
 */
export function filterWords(groups: readonly SpeciesGroup[]): readonly string[] {
  return [...new Set(groups.flatMap((group) => group.characteristics.map((c) => c.wording)))];
}

/**
 * Gives the words of an individual's characteristics, skipping an identifier that the list does
 * not hold yet.
 *
 * @param ids - The individual's characteristics.
 * @param list - The species' list.
 * @returns Their wording, in the list's order.
 */
export function wordingsOf(
  ids: readonly string[],
  list: readonly Characteristic[],
): readonly string[] {
  return list.filter((entry) => ids.includes(entry.characteristic)).map((entry) => entry.wording);
}

/** The states of a file that show a mark in its place (UC-49 V3, D-956, D-968, D-1012). */
export type MarkedState = 'erased' | 'in the recycle bin' | 'retained';

/**
 * Tells which mark stands in place of a file, if any. An erased file opens for nobody, while a
 * file in «Papelera» or marked «retener» opens for a coordinator alone (D-968, D-1012). The
 * screen asks for a lost or unreadable file too, since get_medium may still give it.
 *
 * @param state - The file's state.
 * @param coordinator - Whether the person who looks holds the coordinator's role.
 * @returns The state that marks the file, or undefined when the screen asks for the file.
 */
export function markOf(state: FileState, coordinator: boolean): MarkedState | undefined {
  if (state === 'erased') {
    return state;
  }
  return !coordinator && (state === 'in the recycle bin' || state === 'retained')
    ? state
    : undefined;
}

export type SightingMedium = Detail['sightings'][number]['media'][number];

/**
 * Tells whether the connection can ever bring a file. A lost one has no copy left to give (D-302),
 * and an unreadable one waits for a reader that opens it (D-1048).
 *
 * @param state - The file's state.
 * @returns False for a lost or unreadable file.
 */
export function canCome(state: FileState): boolean {
  return state !== 'lost' && state !== 'unreadable';
}

/**
 * Chooses the medium that a sighting's row draws. A file that only waits for the connection comes
 * first, since asking for it is what brings it from the cloud store and what tells that it cannot
 * come yet (E6). A file that is here comes next, and a lost or unreadable one leads only when no
 * other file can. A medium that only shows a mark stands in the row when the sighting has no other.
 *
 * @param media - The sighting's media.
 * @param coordinator - Whether the person who looks holds the coordinator's role.
 * @returns The medium, or undefined when the sighting has none.
 */
export function leadMedium(
  media: readonly SightingMedium[],
  coordinator: boolean,
): SightingMedium | undefined {
  const rank = (medium: SightingMedium): number => {
    if (markOf(medium.file_state, coordinator) !== undefined) {
      return 4;
    }
    if (!canCome(medium.file_state)) {
      return 3;
    }
    // The core counts a retained file as here when the store holds it, and never one in «Papelera».
    if (medium.on_this_computer) {
      return 1;
    }
    return medium.file_state === 'available' || medium.file_state === 'unverified' ? 0 : 2;
  };
  return [...media].sort((a, b) => rank(a) - rank(b))[0];
}

/**
 * Orders sightings with the newest first, as the frame lists them; the core gives the oldest
 * first.
 *
 * @param sightings - The individual's sightings.
 * @returns A sorted copy.
 */
export function newestFirst(sightings: Detail['sightings']): Detail['sightings'] {
  return [...sightings].sort((a, b) => Date.parse(b.seen_at) - Date.parse(a.seen_at));
}

/**
 * Gives every reference photo of a flank, since an individual keeps as many as experts add.
 *
 * @param photos - The individual's photos.
 * @param flank - The flank.
 * @returns The photos, in the order the view lists them.
 */
export function photosOfFlank(photos: readonly Photo[], flank: Flank): readonly Photo[] {
  return photos.filter((photo) => photo.flank === flank);
}

/**
 * Tells which photo the catalogue's list shows: the first of the view, since the core lists the
 * photo that an expert marked first and then the newest first (UC-49 main.update.1).
 *
 * @param photos - The individual's photos, in the order of the view.
 * @returns The photo, or undefined when the individual has none.
 */
export function shownInList(photos: readonly Photo[]): Photo | undefined {
  return photos[0];
}

/**
 * Gives the flanks that the page names as left with no photo to open (UC-49 V3): those with
 * photos, none of which she can see. The core also names a flank that never had a photo, and one whose file is lost,
 * unreadable or unverified, although get_medium may still give it.
 *
 * @param flanks - The flanks that the core names as without a photo to open.
 * @param photos - The individual's photos.
 * @param coordinator - Whether the person who looks holds the coordinator's role.
 * @param unopened - The media whose read ended without a picture.
 * @returns The flanks to name.
 */
export function flanksWithNothingToSee(
  flanks: Detail['flanks_without_photo'],
  photos: readonly Photo[],
  coordinator: boolean,
  unopened: readonly string[],
): Detail['flanks_without_photo'] {
  const unseen = (photo: Photo): boolean =>
    markOf(photo.file_state, coordinator) !== undefined || unopened.includes(photo.medium);
  return flanks.filter((flank) => {
    const held = photosOfFlank(photos, flank);
    return held.length > 0 && held.every(unseen);
  });
}

/** What the edit dialog holds. */
export interface EditDraft {
  readonly description: string;
  readonly characteristics: readonly string[];
  /** The new file of each flank that the expert chose, as a path on this computer. */
  readonly files: Partial<Readonly<Record<Flank, string>>>;
  /** The flanks whose earlier photos stay beside the new one. */
  readonly kept: readonly Flank[];
  /** The photo that the expert chose to show in the list; undefined when she chose none. */
  readonly best: string | undefined;
}

// The earlier photos that «Guardar» takes out: those of a flank with a new file, unless she keeps
// them.
function replacedBy(photos: readonly Photo[], draft: Pick<EditDraft, 'files' | 'kept'>): string[] {
  return photos
    .filter((photo) => draft.files[photo.flank] !== undefined && !draft.kept.includes(photo.flank))
    .map((photo) => photo.medium);
}

/**
 * Tells which radio button the edit dialog checks: the photo that the list would show after
 * «Guardar». With no mark, a new photo is the newest one, so no earlier photo stays checked. A
 * choice of a photo that the draft then replaces counts for nothing.
 *
 * @param photos - The individual's photos, in the order of the view.
 * @param draft - Her choice, the files that she added and the flanks whose photos she keeps.
 * @returns The medium to check, or undefined for none.
 */
export function checkedPhoto(
  photos: readonly Photo[],
  draft: Pick<EditDraft, 'best' | 'files' | 'kept'>,
): string | undefined {
  const replaced = replacedBy(photos, draft);
  const chosen = draft.best === undefined || replaced.includes(draft.best) ? undefined : draft.best;
  const marked = photos.find((photo) => photo.best)?.medium;
  const newest = uploadsOf(draft.files).length === 0 ? shownInList(photos)?.medium : undefined;
  return chosen ?? marked ?? newest;
}

/**
 * Builds the change that update_individual receives. A part she left alone travels as null or
 * empty, so another computer's change to it is not overwritten.
 *
 * @param view - The individual as she opened it.
 * @param draft - What the dialog holds.
 * @returns The change, or undefined when she changed nothing.
 */
export function changeOf(view: IndividualView, draft: EditDraft): Change | undefined {
  const photos = uploadsOf(draft.files);
  const replaced = replacedBy(view.photos, draft);
  const sameCharacteristics =
    draft.characteristics.length === view.characteristics.length &&
    draft.characteristics.every((id) => view.characteristics.includes(id));
  const marked = view.photos.find((photo) => photo.best)?.medium;
  const shownNow = photos.length === 0 ? shownInList(view.photos)?.medium : marked;
  const best =
    draft.best === undefined || draft.best === shownNow || replaced.includes(draft.best)
      ? null
      : draft.best;
  const description = draft.description === view.description ? null : draft.description;
  const characteristics = sameCharacteristics ? null : [...draft.characteristics];
  if (photos.length === 0 && best === null && description === null && characteristics === null) {
    return undefined;
  }
  return {
    individual: view.individual,
    based_on_version: view.version,
    photos,
    replaced,
    best,
    characteristics,
    description,
  };
}

/**
 * Turns the chosen files into uploads, left flank first.
 *
 * @param files - The path of each flank's file.
 * @returns One upload per chosen flank.
 */
export function uploadsOf(files: Partial<Readonly<Record<Flank, string>>>): PhotoUpload[] {
  return (['left', 'right'] as const).flatMap((flank) => {
    const file = files[flank];
    return file === undefined ? [] : [{ file, flank }];
  });
}

/**
 * Tells whether the window can judge that a file is not an image. Chromium decodes neither a HEIC
 * photo, which phones take, nor a TIFF one, while Media reads both, so the window passes those on
 * to the core unjudged.
 *
 * @param name - The file's name.
 * @returns True when a failed decoding means that the file cannot be read.
 */
export function judgesFile(name: string): boolean {
  return !/\.(?:hei[cf]|tiff?)$/iu.test(name);
}

/**
 * Writes a height band as the frames do, with a space between the thousands.
 *
 * @param band - The band in metres.
 * @returns For example «3 000 – 3 500 m».
 */
export function formatBand(band: HeightBand): string {
  const grouped = (metres: number): string => String(metres).replace(/(\d)(?=(\d{3})$)/u, '$1 ');
  return `${grouped(band.from_metres)} – ${grouped(band.to_metres)} m`;
}

const MONTHS = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];

/**
 * Writes the moment of a sighting in this computer's time, since the core keeps moments in UTC.
 *
 * @param moment - The moment as the core writes it.
 * @returns For example «10 mar 2026 · 15:34».
 */
export function formatSeen(moment: string): string {
  const date = new Date(moment);
  const two = (part: number): string => String(part).padStart(2, '0');
  const day = `${String(date.getDate())} ${MONTHS[date.getMonth()] ?? ''} ${String(date.getFullYear())}`;
  return `${day} · ${two(date.getHours())}:${two(date.getMinutes())}`;
}
