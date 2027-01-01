/**
 * The English twin of `shell-texts.ts`: an English page shows these texts in place of the
 * Spanish ones, and the two files stand side by side so that a change of one shows the other
 * (D-466, ADR-0046).
 */

import type { TwinOf } from '../text/text-twin.ts';
import type * as Spanish from './shell-texts.ts';

export const SHELL_TEXTS: TwinOf<typeof Spanish.SHELL_TEXTS> = {
  skipToContent: 'Skip to content',
  openMenu: 'Open the menu',
  menu: 'Menu',
  closeMenu: 'Close the menu',
  mainNavigation: 'Main navigation',
};

export const WINDOW_TITLES: TwinOf<typeof Spanish.WINDOW_TITLES> = {
  founding: 'Found an organisation',
  replaceClient: 'Replace the client',
};

export const HOLD_TEXTS: TwinOf<typeof Spanish.HOLD_TEXTS> = {
  loading: {
    title: 'Finding out who is using PACHA',
    text: 'PACHA is checking who uses this computer.',
  },
  unavailable: {
    title: 'PACHA is not responding yet',
    text: 'This screen appears as soon as PACHA’s core starts. PACHA tries again by itself.',
  },
};

export const GROUP_TEXTS: TwinOf<typeof Spanish.GROUP_TEXTS> = {
  myWork: 'My work',
  coordinate: 'Coordinate',
  analyse: 'Analyse',
  models: 'Models',
  organisation: 'Organisation',
};

export const SCREEN_TEXTS: TwinOf<typeof Spanish.SCREEN_TEXTS> = {
  batches: 'Batches',
  people: 'People',
  surveys: 'Surveys & deployments',
  cameras: 'Cameras',
  cards: 'Cards and media',
  analysis: 'Analysis',
  datasets: 'Datasets',
  export: 'Export',
  models: 'Models',
  training: 'Train and evaluate',
  inference: 'Inference',
  settings: 'Settings',
  modelRegistry: 'Registry',
  consensusRule: 'Consensus rule',
  fieldsAndSpecies: 'Fields and species',
  observationFields: 'Observation fields',
  speciesEntry: 'Species',
  individualCatalogue: 'Catalogue of individuals',
  individuals: 'Individuals',
  notices: 'Notices',
};

export const FAULT_TEXTS: TwinOf<typeof Spanish.FAULT_TEXTS> = {
  notAScreenId: (text: string) =>
    `“${text}” is not a screen identifier: use lower-case letters, digits and hyphens.`,
  twoRoutes: (id: string) => `Two routes share the identifier “${id}”; each screen needs its own.`,
  noRouteForStory: (own: string) =>
    `No route has the identifier “${own}”, so the story would open no screen.`,
  notAPersonId: (text: string) =>
    `“${text}” is no person’s identifier; a canonical lower-case UUID is needed.`,
};
