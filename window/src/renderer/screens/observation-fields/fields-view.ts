/**
 * The pure rules of the screen of the observation fields and the species list (UC-43).
 *
 * The screen reads a file of values into a table before it calls the core, groups the species
 * by genus for the tree and keeps the changes she has not saved. None of this calls the core,
 * so a test checks each rule on plain values.
 */

import type { components } from '../../../shared/api/schema.ts';
import { PAGE_LANGUAGE, pageLocale, type Language } from '../../language.ts';
import { foldText } from '../../text/fold-text.ts';

type Schemas = components['schemas'];

/** A value of a field as the core shows it. */
export type Value = Schemas['FieldValueView'];

/** The changes of a field that she has not saved (UC-43 main-update.1). */
export type Changes = Schemas['ObservationFieldChange'];

/** A draft with no change. */
export const NO_CHANGES: Changes = {
  added_values: [],
  depends_on: null,
  field_retired: false,
  retired_values: [],
  species_joining_list: [],
  species_leaving_list: [],
  text_changes: [],
};

/**
 * Counts the changes that the bar announces.
 *
 * @param changes - The draft.
 * @returns One for each added, retired or rewritten value, and one for each other change.
 */
export function countChanges(changes: Changes): number {
  return (
    changes.added_values.length +
    changes.retired_values.length +
    changes.text_changes.length +
    (changes.depends_on === null ? 0 : 1) +
    (changes.field_retired ? 1 : 0)
  );
}

/** The language that the page does not show, in which a name or a definition may also be read. */
export const OTHER_LANGUAGE: Language = PAGE_LANGUAGE === 'English' ? 'Spanish' : 'English';

/**
 * Tells the language in which a name was first written, which no read gives (D-807).
 *
 * A translation tells it, because the core holds none in the language of the original. A name
 * with no translation is read as written in the page's language.
 *
 * @param translations - The translations of the name.
 * @returns The language of the original.
 */
export function originalLanguage(translations: Schemas['LocalisedText'][]): Language {
  return translations.some((each) => each.language === PAGE_LANGUAGE)
    ? OTHER_LANGUAGE
    : PAGE_LANGUAGE;
}

/**
 * Gives a name as one language reads it.
 *
 * @param name - The name in its original language.
 * @param translations - The translations of the name.
 * @param language - The language asked for.
 * @returns The original or the translation, and an empty text when the name has none in that
 *     language.
 */
export function nameIn(
  name: string,
  translations: Schemas['LocalisedText'][],
  language: Language,
): string {
  return language === originalLanguage(translations)
    ? name
    : (translations.find((each) => each.language === language)?.text ?? '');
}

/**
 * Lists every name that the draft of a new value gives, any of which another may hold (E1).
 *
 * @param draft - The new value.
 * @returns Its name, its translations and its scientific name.
 */
export function namesOfDraft(draft: Schemas['ValueDraft']): readonly string[] {
  return [
    draft.name,
    ...draft.name_translations.map((each) => each.text),
    ...(draft.scientific_name === null ? [] : [draft.scientific_name]),
  ];
}

/**
 * Lists the names that a draft gives, which another field or value may already hold (E1).
 *
 * @param changes - The draft.
 * @returns The new names, the scientific names among them.
 */
export function namesGiven(changes: Changes): readonly string[] {
  return [
    ...changes.added_values.flatMap(namesOfDraft),
    ...changes.text_changes.filter((each) => each.purpose === 'name').map((each) => each.text),
  ];
}

/**
 * Makes the draft of one new value, which carries only what she typed, in the page's language.
 *
 * @param given - The name and, where she gives them, the name and the definition in the other
 *     language, the scientific name, the definition and the Camtrap DP term; an empty text
 *     gives nothing.
 * @returns The draft that the core takes.
 */
export function valueDraft(given: {
  readonly name: string;
  readonly otherName?: string;
  readonly otherDefinition?: string;
  readonly scientificName?: string;
  readonly definition?: string;
  readonly camtrapTerm?: string;
}): Schemas['ValueDraft'] {
  const written = (text: string | undefined): string | null => {
    const trimmed = (text ?? '').trim();
    return trimmed === '' ? null : trimmed;
  };
  const inLanguage = (text: string | undefined, language: Language): Schemas['LocalisedText'][] => {
    const value = written(text);
    return value === null ? [] : [{ language, text: value }];
  };
  return {
    name: given.name.trim(),
    original_language: PAGE_LANGUAGE,
    name_translations: inLanguage(given.otherName, OTHER_LANGUAGE),
    definitions: [
      ...inLanguage(given.definition, PAGE_LANGUAGE),
      ...inLanguage(given.otherDefinition, OTHER_LANGUAGE),
    ],
    camtrap_term: written(given.camtrapTerm),
    scientific_name: written(given.scientificName),
    feeding_guild: null,
    iucn_category: null,
    national_category: null,
    taxon_class: null,
    taxon_family: null,
    taxon_order: null,
  };
}

/**
 * Drops from a draft what it says about values that the field no longer holds, such as one
 * that she deleted while the draft waited.
 *
 * @param changes - The draft.
 * @param values - The values that the field holds now.
 * @returns The draft that the core can still save.
 */
export function withoutDeleted(changes: Changes, values: readonly Value[]): Changes {
  const held = new Set(values.map((each) => each.value));
  return {
    ...changes,
    retired_values: changes.retired_values.filter((each) => held.has(each)),
    text_changes: changes.text_changes.filter(
      (each) => each.value === null || held.has(each.value),
    ),
  };
}

/**
 * Finds a name that a list of new values gives twice. The core refuses it (E1), but no read of
 * the core names a value that does not exist yet.
 *
 * @param names - The names as she typed them.
 * @returns The second writing of the first repeated name, whatever its capitals, or null.
 */
export function repeatedName(names: readonly string[]): string | null {
  const seen = new Set<string>();
  for (const name of names) {
    const compared = name.trim().replace(/\s+/gu, ' ').toLocaleLowerCase(pageLocale('es'));
    if (seen.has(compared)) {
      return name;
    }
    seen.add(compared);
  }
  return null;
}

// A hyphen right after a digit parts two numbers, as in «0-120», and is no minus sign.
const NUMBERS = /(?<!\d)-?\d+(?:[.,]\d+)?/gu;

/**
 * Reads a number as a Spanish writer types it, with a decimal comma or point.
 *
 * @param text - The text, such as «2,5».
 * @returns The number, or null when the text holds no single number.
 */
export function numberIn(text: string): number | null {
  const found = text.match(NUMBERS);
  if (found?.length !== 1) {
    return null;
  }
  return Number(found[0].replace(',', '.'));
}

/**
 * Reads the range of a number field, as the frame writes it: «de 0 a 120».
 *
 * @param text - The text with two numbers, the lowest first.
 * @returns The range, or null when the text holds no two numbers in rising order.
 */
export function rangeIn(text: string): Schemas['NumberRange'] | null {
  const found = text.match(NUMBERS);
  if (found?.length !== 2) {
    return null;
  }
  const [lowest = 0, highest = 0] = found.map((each) => Number(each.replace(',', '.')));
  return lowest < highest ? { lowest, highest } : null;
}

// The headings that name the column of the values' names and of the scientific names, as the
// core reads them.
const NAME_HEADINGS: readonly string[] = ['nombre', 'nombre comun', 'name', 'common name'];
const SCIENTIFIC_HEADINGS: readonly string[] = ['nombre cientifico', 'scientific name'];

// The core reads «_» and «-» in a heading as spaces, so that «nombre_comun» names a column.
const headingOf = (cell: string): string =>
  foldText(cell)
    .replace(/[_\s-]+/gu, ' ')
    .trim();

/** A column that a table needs and may lack (E7). */
export type NeededColumn = 'name' | 'scientific name';

/**
 * Names the column that a table refused by the core lacks (E7).
 *
 * @param columns - The table's headings.
 * @param species - Whether the table goes to the species list, which needs scientific names.
 * @returns The missing column, or null when both headings are there.
 */
export function missingColumn(columns: readonly string[], species: boolean): NeededColumn | null {
  const headings = columns.map(headingOf);
  if (!headings.some((each) => NAME_HEADINGS.includes(each))) {
    return 'name';
  }
  return species && !headings.some((each) => SCIENTIFIC_HEADINGS.includes(each))
    ? 'scientific name'
    : null;
}

/**
 * Reads the bytes of a chosen file as text.
 *
 * A Spanish spreadsheet often saves a CSV file in Windows-1252, whose accents are no valid
 * UTF-8. Bytes that are not UTF-8 are therefore read in that encoding.
 *
 * @param bytes - The bytes of the file.
 * @returns The text.
 */
export function textOfBytes(bytes: ArrayBuffer): string {
  try {
    return new TextDecoder('utf-8', { fatal: true }).decode(bytes);
  } catch {
    return new TextDecoder('windows-1252').decode(bytes);
  }
}

// Fields of a delimited line may be quoted, and a quoted field may hold the delimiter, a line
// break or a doubled quote (RFC 4180).
function cellsOf(text: string, delimiter: string): string[][] | null {
  const rows: string[][] = [[]];
  let cell = '';
  let quoted = false;
  for (let place = 0; place < text.length; place += 1) {
    const each = text.charAt(place);
    if (quoted) {
      if (each === '"' && text.charAt(place + 1) === '"') {
        cell += '"';
        place += 1;
      } else if (each === '"') {
        quoted = false;
      } else {
        cell += each;
      }
    } else if (each === '"' && cell === '') {
      quoted = true;
    } else if (each === delimiter || each === '\n') {
      rows.at(-1)?.push(cell);
      cell = '';
      if (each === '\n') {
        rows.push([]);
      }
    } else if (each !== '\r') {
      cell += each;
    }
  }
  rows.at(-1)?.push(cell);
  return quoted ? null : rows;
}

/**
 * Reads the text of a file or a paste into the table that the core takes (V2, E7).
 *
 * The first line names the columns, split by a tab, a semicolon or a comma, whichever it holds
 * first in that order. A list field also takes a plain list, one name per line, which the
 * table writes under the heading «nombre».
 *
 * @param text - The text of the file.
 * @param plainList - Whether a list of names alone may stand for a table.
 * @returns The table, or null when the text is empty, is no text or leaves a quote open.
 */
export function tableOf(text: string, plainList: boolean): Schemas['ValueTable'] | null {
  // A file in another encoding or a spreadsheet's own format shows as replacement characters
  // or null characters.
  if (text.includes('�') || text.includes('\u0000')) {
    return null;
  }
  const body = text.replace(/^\uFEFF/u, '').trim();
  const [heading = ''] = body.split('\n');
  const delimiter = ['\t', ';', ','].find((each) => heading.includes(each));
  const headed = heading
    .split(delimiter ?? '\n')
    .some((cell) => NAME_HEADINGS.includes(headingOf(cell)));
  // A comma in a plain list belongs to its value; a tab or a semicolon still makes a table,
  // which then lacks its name column (E7).
  const list = plainList && !headed && (delimiter === undefined || delimiter === ',');
  const cells = cellsOf(body, list ? '\u0001' : (delimiter ?? '\u0001'));
  if (cells === null) {
    return null;
  }
  const written = cells.filter((row) => row.some((cell) => cell.trim() !== ''));
  const [columns, ...rows] = list ? [['nombre'], ...written] : written;
  if (columns === undefined || rows.length === 0) {
    return null;
  }
  return { column_names: columns, rows: rows.map((row) => ({ cells: row })) };
}

/** The rank that a species list entry's name shows. */
export type ShownRank = 'species' | 'family' | null;

/**
 * Tells the rank that a scientific name shows by itself, since no read gives the rank.
 *
 * @param scientificName - The entry's scientific name.
 * @returns The species rank for two words or more, the family rank for a name ending in
 *     «idae», and null for any other single word.
 */
export function rankOf(scientificName: string): ShownRank {
  const words = scientificName.trim().split(/\s+/u);
  if (words.length > 1) {
    return 'species';
  }
  return words[0]?.endsWith('idae') === true ? 'family' : null;
}

/** The entries whose scientific names share a first word, as the tree shows them. */
export interface Genus {
  readonly genus: string;
  readonly species: readonly Value[];
  // No read gives a rank: the shared word is a genus only when one of the entries is a
  // species. A family or an order that stands alone must not read «género».
  readonly isGenus: boolean;
}

/**
 * Groups the entries of the species list by the first word of their scientific name.
 *
 * @param values - The entries of the species field.
 * @param query - The words that she searches, which match any name or earlier name.
 * @returns The genera in alphabetical order, each with its entries in that order.
 */
export function generaOf(values: readonly Value[], query: string): readonly Genus[] {
  const sought = foldText(query.trim());
  const found = values.filter((value) =>
    [value.name, value.scientific_name ?? '', ...value.earlier_names].some((name) =>
      foldText(name).includes(sought),
    ),
  );
  const genera = new Map<string, Value[]>();
  for (const value of found) {
    const genus = (value.scientific_name ?? value.name).split(/\s+/u)[0] ?? '';
    genera.set(genus, [...(genera.get(genus) ?? []), value]);
  }
  const byName = (first: string, second: string): number =>
    first.localeCompare(second, pageLocale('es'));
  return [...genera]
    .sort(([first], [second]) => byName(first, second))
    .map(([genus, species]) => ({
      genus,
      isGenus: species.some(
        (value) => value.scientific_name !== null && rankOf(value.scientific_name) === 'species',
      ),
      species: [...species].sort((first, second) =>
        byName(first.scientific_name ?? first.name, second.scientific_name ?? second.name),
      ),
    }));
}
