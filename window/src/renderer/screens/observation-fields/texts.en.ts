/**
 * The English twin of `texts.ts`: an English page shows these texts in place of the Spanish
 * ones, and the two files stand side by side so that a change of one shows the other
 * (D-466, ADR-0046).
 */

import { pageLocale } from '../../language.ts';
import type { TwinOf } from '../../text/text-twin.ts';
import type { NeededColumn } from './fields-view.ts';
import type * as Spanish from './texts.ts';

const counted = (count: number, one: string, many: string): string =>
  `${count.toLocaleString(pageLocale('es'))} ${count === 1 ? one : many}`;

// A retirement and a deletion warn in the same words of the proposals that name it (E2).
const proposals = (count: number): string =>
  `${counted(count, 'proposal names it. It stays', 'proposals name it. They stay')} as made, and from now on no annotator will see it in ${count === 1 ? 'that proposal' : 'them'}. The ML practitioner can map the model’s category again.`;

export const FIELDS_TEXTS: TwinOf<typeof Spanish.FIELDS_TEXTS> = {
  title: 'Organisation settings',
  description: 'What batches ask, how a field becomes Final, and the catalogues.',
  tabsLabel: 'Settings',
  tabs: { fields: 'Observation fields', individuals: 'Individuals', campaigns: 'Surveys' },
  fields: 'Fields',
  fieldsNote: 'What annotators answer about each animal',
  newField: 'New field',
  values: (count: number): string => counted(count, 'value', 'values'),
  list: 'list',
  number: 'number',
  species: 'species list',
  individual: 'individual',
  pacha: 'PACHA’s, fixed',
  restricted: 'restricted',
  hidden: 'hidden',
  retired: 'retired',
  noRole: 'Only an expert or a coordinator defines the observation fields.',
  loading: 'Reading the fields…',
  hiddenField: 'This field’s restricted mark does not admit you, so you do not see its values.',
  fixedField: 'PACHA keeps this field fixed: nobody changes or deletes it.',
  kindOf: (kind: string, readers: string): string => `${kind} field · ${readers}`,
  seenBy: {
    'every member': 'annotators see it',
    'coordinators only': 'only coordinators see it',
    'coordinators, experts and specialists': 'coordinators, experts and specialists see it',
  },
  name: 'Name',
  otherName: 'Name in Spanish',
  otherDefinition: 'Definition in Spanish',
  kind: 'Type',
  listKind: 'List of values',
  numberKind: 'Number',
  numberOption: 'Number:',
  numberNote: 'with its unit, its range and how far two answers may differ.',
  whatItRecords: 'What it records',
  severalValues: 'One answer takes several values',
  oneValue: 'One answer takes one value',
  granularity: 'How it is answered',
  perAnimal: 'One answer per animal',
  perTime: 'Time ranges along the track',
  numberOnce: 'A number takes only one answer per animal.',
  unit: 'Unit',
  range: 'Range',
  rangeValue: (lowest: string, highest: string): string => `from ${lowest} to ${highest}`,
  tolerance: 'How far two answers may differ',
  rangeInRule: 'A coordinator changes the range and the difference in the consensus rule.',
  openRule: 'Open the consensus rule',
  dependsOn: 'Depends on',
  dependsHint: 'It may depend on any field.',
  valuesHeading: (count: number): string =>
    `${counted(count, 'value', 'values')} · the marked ones show first`,
  showFirst: (name: string): string => `Show ‘${name}’ first`,
  retiredAnswers: (count: number): string =>
    `retired · still readable in its ${counted(count, 'answer', 'answers')}`,
  editValue: (name: string): string => `Change ‘${name}’`,
  answers: (count: number): string => counted(count, 'answer uses it', 'answers use it'),
  earlier: (names: string): string => `formerly ‘${names}’`,
  added: 'new',
  toRetire: 'will be retired',
  toRetireUsed: (uses: string): string => `retire: ${uses}`,
  inOther: (name: string): string => `in Spanish ‘${name}’`,
  quoted: (text: string): string => `‘${text}’`,
  addValue: 'Add a value',
  pasteList: 'Paste a list',
  regroup: 'Split or merge values',
  onlyCoordinator: 'Only a coordinator can mark a field as restricted.',
  restrict: 'Mark as restricted',
  changeReaders: 'Change who reads it or lift the mark',
  retireField: 'Retire the field',
  keepField: 'Do not retire the field',
  deleteField: 'Delete the field',
  preview: 'Preview: how an annotator will see it',
  previewMany: 'You can choose more than one · the marked ones appear first',
  definitionOf: (name: string, definition: string): string => `${name}: ${definition}`,
  unsaved: (count: number, field: string): string =>
    `You have ${counted(count, 'unsaved change', 'unsaved changes')} in ‘${field}’`,
  discard: 'Discard',
  discardTitle: 'Discard the unsaved changes?',
  discardText: 'Nothing that is saved changes.',
  save: 'Save',
  saved: (field: string): string => `Saved: ‘${field}’.`,
  cancel: 'Cancel',
  close: 'Close',
  createTitle: 'New field',
  createDescription: 'PACHA adds the field to your organisation under your signature.',
  otherNote: (name: string): string => `Without it, Spanish readers of PACHA see ‘${name}’.`,
  listValues: 'Values, one per line; the definition goes after ‘;’',
  perAnswer: 'Values per answer',
  retiredValues: (count: number): string => counted(count, 'retired', 'retired'),
  create: 'Create field',
  created: (name: string): string => `Field created: ‘${name}’.`,
  firstSetting:
    'The range and the difference count as the field’s first setting in the consensus rule, under your signature.',
  needsName: 'Type a name.',
  needsValues: 'Type at least one value.',
  needsDescription: 'Type what the field records.',
  needsDefinition: 'Type the definition.',
  needsNumber: 'Type the unit, the range (‘from 0 to 120’) and the difference, 0 or more.',
  repeatedValue: (name: string): string => `Two values are named ‘${name}’.`,
  needsScientific: 'Type the scientific name.',
  valueTitle: (name: string): string => `Value ‘${name}’`,
  addValueTitle: 'New value',
  valueDescription: 'Answers follow the current name; the history keeps earlier names.',
  scientificName: 'Scientific name',
  definition: 'One-line definition',
  camtrapTerm: 'Camtrap DP term',
  keepValue: 'Save the value',
  retireValue: 'Retire',
  restoreValue: 'Do not retire',
  deleteValue: 'Delete',
  proposalsTitle: (name: string): string => `The model still proposes ‘${name}’`,
  proposalsText: proposals,
  retireAnyway: 'Retire anyway',
  deleteTitle: (name: string): string => `Delete ‘${name}’?`,
  deleteText: 'PACHA deletes it only if no answer uses it.',
  deleteProposals: (count: number): string => `The model still proposes it: ${proposals(count)}`,
  removed: (name: string, sequences: number, batches: readonly string[]): string =>
    [
      `Deleted: ‘${name}’.`,
      sequences === 0 ? '' : `PACHA judges ${counted(sequences, 'sequence', 'sequences')} again.`,
      batches.length === 0 ? '' : `It left the batches ${batches.join(', ')}.`,
    ]
      .filter(Boolean)
      .join(' '),
  inUse: 'Answers use it: retire it instead of deleting it. Nothing was deleted.',
  dependents: (names: string): string => `These fields depend on it: ${names}. Nothing changed.`,
  restrictDependents: (names: string): string =>
    `These fields depend on it: ${names}. Their answers could reveal what it hides, so nothing was marked.`,
  circle: (names: string): string => `The change would make a circle of dependencies: ${names}.`,
  nameHeldValue: (name: string, holder: string, field: string): string =>
    `The value ‘${holder}’ of the field ‘${field}’ already holds ‘${name}’.`,
  nameHeldField: (name: string, field: string): string =>
    `The field ‘${field}’ already holds ‘${name}’.`,
  nameHeldRetired: ' It is retired.',
  nameHeld: (name: string): string => `‘${name}’ is already in use.`,
  changedMeanwhile: 'Someone else changed this field. This is how it is now.',
  identified: 'Identified individually',
  individualNameHeld:
    'Another field is already called ‘Individuo’ or ‘Individual’, the name of the field that identifies each animal. Rename that field and try again.',
  leaveTitle: (name: string): string => `Stop identifying ‘${name}’ individually`,
  leaveCounted: (count: number): string =>
    `The catalogue keeps ${counted(count, 'individual of this species. It stays', 'individuals of this species. They stay')} out of sight until the species is back on the list.`,
  leaveUncounted:
    'The catalogue may keep individuals of this species. They stay out of sight until the species is back on the list.',
  leaveConfirm: 'Take off the list',
  tableTitle: 'Import a list (CSV)',
  tableDescription:
    'The first line names the columns. Each value needs a name and, if it is a species, its scientific name.',
  tableColumns:
    'Columns that PACHA reads: name, scientific name, definition, class, order, family, feeding guild, IUCN category and national category.',
  file: 'CSV file',
  pasted: 'Or paste the table here',
  importRows: 'Add the values',
  unreadable: 'PACHA could not read the list: save the table as CSV UTF-8. It added nothing.',
  lacksColumn: (column: NeededColumn | null): string =>
    column === null
      ? 'PACHA did not find a column that it needs. Nothing was added.'
      : `The table lacks the column of ${column === 'name' ? 'names' : 'scientific names'}. Nothing was added.`,
  importDone: (added: number, rows: number, species: boolean): string =>
    `${added.toLocaleString(pageLocale('es'))} of ${counted(rows, species ? 'species' : 'value', species ? 'species' : 'values')} added`,
  importInField: (field: string): string => `In the field ‘${field}’.`,
  importRefused: 'Refused because the name is already in use:',
  importIncomplete: (count: number): string =>
    `${counted(count, 'more row was not added', 'more rows were not added')}: a name or scientific name is missing, or a name repeats.`,
  importThreats: 'Threat categories proposed. A coordinator accepts them in the consensus rule:',
  threat: (list: string, category: string): string => `${list}: ${category}`,
  lists: { IUCN: 'IUCN list', national: 'National list' },
  categories: {
    Extinct: 'Extinct',
    'Extinct in the Wild': 'Extinct in the Wild',
    'Critically Endangered': 'Critically Endangered',
    Endangered: 'Endangered',
    Vulnerable: 'Vulnerable',
    'Near Threatened': 'Near Threatened',
    'Least Concern': 'Least Concern',
    'Data Deficient': 'Data Deficient',
    'Not Evaluated': 'Not Evaluated',
  },
  splitTitle: 'Split or merge values',
  splitDescription: 'Answers stay as given.',
  splitThreats: {
    split:
      'The new values take the threat category of the old one and its place on the sensitive list until a coordinator changes them in the consensus rule.',
    merge:
      'The new value takes the threat category and the place on the sensitive list of the most threatened of the merged values until a coordinator changes them in the consensus rule.',
  },
  split: 'Split a value',
  merge: 'Merge values',
  splitWhich: 'Value to split',
  mergeWhich: 'Values to merge',
  newNames: 'New names, one per line; the definition goes after ‘;’',
  newSpecies: 'New species, one per line: name; scientific name',
  mergedName: 'New name',
  needsSplit: 'Choose a value and type at least two new names.',
  needsMerge: 'Choose at least two values and type the new name.',
  regrouped: (before: string, after: string): string =>
    `Changed: ${before} is now ${after}. Answers stay as given.`,
  restrictTitle: (field: string): string => `Mark ‘${field}’ as restricted`,
  restrictValues: (names: readonly string[]): string =>
    `Its values: ${names.map((each) => `‘${each}’`).join(', ')}.`,
  readers: 'Who sees and answers it',
  coordinatorsOnly: 'Coordinators only',
  expertsToo: 'Experts and specialists too',
  agreeing: 'Answers that make it Final',
  agreeingHint: 'One, unless you change it.',
  onlyCoordinatorMarks:
    'Only a coordinator can mark it, because the mark decides who sees its answers. ‘Count’ and ‘Observation type’ cannot be marked.',
  whenMarked:
    'Only the people whom the mark admits see the field. PACHA takes it out of the open batches that ask it.',
  needsAgreeing: 'Type a whole number from 1 to 10.',
  restrictNumber: 'It is a number field.',
  markingHeading: 'When you mark it',
  signed: 'The mark is recorded under your signature.',
  markKeeps: (folder: string, values: number): string => {
    const kept =
      values === 0
        ? 'The name stays'
        : values === 1
          ? 'The name and its value stay'
          : `The name and the ${values.toLocaleString(pageLocale('es'))} values stay`;
    return `Its new answers go to ${folder}. ${kept} in the signed configuration.`;
  },
  mark: 'Mark it as restricted',
  hasAnswers: (count: number): string =>
    `The field already has ${counted(count, 'answer', 'answers')}. Their values stay readable in the shared folder, to any member outside PACHA, unless you blank them.`,
  datasetVersions: (names: string): string => `Dataset versions that carry it: ${names}.`,
  packages: (names: string): string =>
    `Packages already exported that cannot be recalled: ${names}.`,
  blank: 'Blank the answers, in dataset versions too',
  restrictedDone: (field: string): string => `‘${field}’ is now restricted.`,
  backups: (names: string): string => `Backups that PACHA has not cleaned yet: ${names}.`,
  readersTitle: (field: string): string => `Change who reads ‘${field}’`,
  readersNow: {
    'every member': 'Every member reads it now.',
    'coordinators only': 'Only coordinators read it now.',
    'coordinators, experts and specialists': 'Coordinators, experts and specialists read it now.',
  },
  moves: (count: number, from: string, to: string): string =>
    `${counted(count, 'answer moves', 'answers move')} from ${from} to ${to}.`,
  confirmingHeading: 'When you confirm',
  changeSigned: 'The change is recorded under your signature.',
  losesAccess:
    'Those who lose access no longer see the field. Their computers delete its copy at their next update.',
  liftHeading: 'If you lift the mark',
  lift: 'Lift the mark',
  wouldBeRead: (count: number): string =>
    `${counted(count, 'answer', 'answers')} would move to the shared folder, where every member can read ${count === 1 ? 'it' : 'them'} outside PACHA.`,
  folders: {
    'every member': 'the shared folder',
    'coordinators only': 'the coordinators’ folder',
    'coordinators, experts and specialists':
      'the folder that coordinators, experts and specialists share',
  },
  readersDone: (field: string): string => `Changed who reads ‘${field}’.`,
  confirm: 'Confirm',
  speciesTitle: 'Species: the organisation’s list',
  speciesDescription:
    'A hierarchy of class, order, family, genus and species. Annotators can answer at any rank when unsure.',
  importButton: 'Import a list (CSV)',
  newValue: 'New value',
  taxonomy: 'Taxonomy',
  taxonomyNote: (count: number): string =>
    `${counted(count, 'value', 'values')} · the star marks the ones shown first`,
  search: 'Search the list',
  noValues: 'The list has no species yet. Import your species table so that people can annotate.',
  noMatch: 'Nothing in the list matches.',
  ranks: { species: 'species', genus: 'genus', family: 'family' },
  fieldRecords: (description: string, answer: string): string => `${description} · ${answer}`,
  first: 'Shown first',
  firstNote: 'They appear first when annotating.',
  noneFirst: 'Mark with the star the ones you want to see first.',
  changes: 'When the taxonomy changes',
  changesNote: 'Split or merge a value without losing answers',
  changesText:
    'When you split a value, its answers stay as given; each Final field stays Final at the rank the new values share, and its species question goes to the experts.',
  speciesCrumb: 'Species',
  failures: {
    noCore: 'PACHA does not answer yet. Try again in a moment.',
    notSent: 'The command was not sent. Close PACHA, open it and repeat the step.',
    role: 'Your role does not allow this step.',
    notBuilt: 'This part of PACHA is not built yet.',
    unavailable: 'PACHA cannot do it now. Connect to the internet and try again.',
    fault: 'PACHA could not do it. Nothing changed; try again.',
  },
};
