/**
 * The route table of the window: one row per screen that exists.
 *
 * A screen task adds one row to ROUTES, and the sidebar shows the screen's entry from then on,
 * so no working code changes when a screen arrives (C13 of D-1066). The sidebar groups the
 * entries by what the person does, in the order of the Figma's navigation rules: «Mi trabajo»,
 * «Coordinar», «Analizar», «Modelos» and «Organización».
 *
 * The stories of a new screen take their rows from `storyRows` of `story-rows.ts`, so the row of
 * the screen changes no picture of another screen (D-1114).
 */

import type { ComponentType, ReactNode } from 'react';

import type { Crumb } from '../components/Breadcrumbs.tsx';
import { Glyph } from '../components/icons.tsx';
import { NOTICES_SCREEN } from '../screens/background-work/BackgroundWorkTools.tsx';
import { NoticesScreen } from '../screens/background-work/NoticesScreen.tsx';
import { REPORT_SCREEN } from '../screens/assignments-report/address.ts';
import { AssignmentsReportScreen } from '../screens/assignments-report/AssignmentsReport.tsx';
import { REPORT } from '../screens/assignments-report/texts.ts';
import { BatchesScreen } from '../screens/batches/Batches.tsx';
import { SEQUENCES_SCREEN } from '../screens/sequences/address.ts';
import { SequencesScreen } from '../screens/sequences/Sequences.tsx';
import { LIST as SEQUENCES } from '../screens/sequences/texts.ts';
import { CamerasScreen } from '../screens/cameras/Cameras.tsx';
import { ConsensusRuleScreen } from '../screens/consensus-rule/ConsensusRule.tsx';
import { FIELDS_SCREEN, SPECIES_SCREEN } from '../screens/observation-fields/address.ts';
import { ObservationFieldsScreen } from '../screens/observation-fields/ObservationFields.tsx';
import { SpeciesListScreen } from '../screens/observation-fields/SpeciesList.tsx';
import { CONVERSATIONS_SCREEN } from '../screens/conversation/address.ts';
import { Conversations } from '../screens/conversation/Conversations.tsx';
import { TEXTS as CONVERSATION } from '../screens/conversation/texts.ts';
import { CardsScreen } from '../screens/card-media/CardsScreen.tsx';
import { CampaignsScreen } from '../screens/deployments/CampaignsScreen.tsx';
import { ExportPackageScreen } from '../screens/export-package/ExportPackage.tsx';
import { HomeScreen } from '../screens/home/Home.tsx';
import { HOME_LABEL } from '../screens/home/texts.ts';
import { DatasetVersionsScreen } from '../screens/dataset-versions/DatasetVersions.tsx';
import { IndividualsScreen } from '../screens/individuals/Individuals.tsx';
import { ModelsScreen } from '../screens/models/Models.tsx';
import { OwnRecordScreen, People } from '../screens/people/People.tsx';
import { TEXTS as PEOPLE_TEXTS } from '../screens/people/texts.ts';
import { ReviewScreen } from '../screens/review-field/ReviewScreen.tsx';
import { ROUTE_TEXTS as REVIEW_ROUTE } from '../screens/review-field/review-texts.ts';
import { RESUME_SCREEN } from '../screens/start-to-annotate/address.ts';
import {
  ResumeToAnnotate,
  StartToAnnotate,
} from '../screens/start-to-annotate/StartToAnnotate.tsx';
import { ROUTE_LABEL } from '../screens/take-a-batch/texts.ts';
import { LaterPart, type LaterPartRow } from './later-parts.ts';
import { type NavigationGroup, type ScreenId, screenId } from './navigation.ts';
import { FAULT_TEXTS, GROUP_TEXTS, SCREEN_TEXTS } from './shell-texts.ts';

/** The groups of the sidebar, in the order that the sidebar shows them. */
export const ScreenGroup = {
  /** The person's own work, such as the home screen and annotation. */
  MyWork: GROUP_TEXTS.myWork,
  /** The coordination of batches, people, surveys, cameras and cards. */
  Coordinate: GROUP_TEXTS.coordinate,
  /** The analyses, the dataset versions and the exports. */
  Analyse: GROUP_TEXTS.analyse,
  /** The models, their training and evaluation, and inference. */
  Models: GROUP_TEXTS.models,
  /** The organisation's settings. */
  Organisation: GROUP_TEXTS.organisation,
} as const;

/** One of the groups of the sidebar. */
export type ScreenGroup = (typeof ScreenGroup)[keyof typeof ScreenGroup];

const GROUP_ORDER: readonly ScreenGroup[] = Object.values(ScreenGroup);

/**
 * The address of «Tu registro», `#/tu-registro`, which the person's card opens. It is a screen of
 * every person, the coordinator among them, whom `#/personas` shows the listing (UC-36 V6, V8).
 */
export const OWN_RECORD_SCREEN = screenId('tu-registro');

/** One screen of the window and its entry in the sidebar. */
export interface ScreenRoute {
  /** The screen's identifier, which its address `#/<id>` carries. */
  readonly id: ScreenId;
  /** The sidebar group of the entry. */
  readonly group: ScreenGroup;
  /** The entry's label in the page's language, which the breadcrumbs and the title repeat. */
  readonly label: string;
  /**
   * The screen's last crumb when it differs from the label, as the Figma's «Modelos › Registro»
   * for the entry «Modelos» (frame 60:4739); the label serves when absent.
   */
  readonly crumb?: string | undefined;
  /** A level between the group and the screen in the trail, such as «Ajustes» (frame 793:106668). */
  readonly section?: string | undefined;
  /** A decorative icon of 20 by 20 px; the label carries the meaning. */
  readonly icon: ReactNode;
  /** The screen, which reaches the core through useLocalApi. */
  readonly Screen: ComponentType;
  /**
   * Whether the sidebar shows the entry; a screen that a control of the top bar opens, such as
   * the notices behind the bell, sets false and never becomes the start screen.
   */
  readonly listed?: boolean | undefined;
  /** The entry that the sidebar marks while a screen without one of its own is on view. */
  readonly shownUnder?: ScreenId | undefined;
  /**
   * The later part that the screen belongs to. While the table of later parts names it, the
   * window drops the screen, so its address opens the first screen (D-1114).
   */
  readonly laterPart?: LaterPart | undefined;
}

/** The screens that exist; each screen task adds its row here. */
export const ROUTES: readonly ScreenRoute[] = [
  // The first row of the sidebar is the screen the window opens at its start, so a volunteer
  // sees the next step with no click (UC-51, QA-1).
  {
    id: screenId('inicio'),
    group: ScreenGroup.MyWork,
    label: HOME_LABEL,
    icon: <Glyph name="house" />,
    Screen: HomeScreen,
  },
  {
    id: screenId('anotar'),
    group: ScreenGroup.MyWork,
    label: ROUTE_LABEL,
    icon: <Glyph name="pencil" />,
    Screen: StartToAnnotate,
  },
  {
    id: screenId('revisar'),
    group: ScreenGroup.MyWork,
    label: REVIEW_ROUTE.label,
    icon: <Glyph name="eye" />,
    Screen: ReviewScreen,
  },
  {
    id: CONVERSATIONS_SCREEN,
    group: ScreenGroup.MyWork,
    label: CONVERSATION.title,
    icon: <Glyph name="chat" />,
    Screen: Conversations,
  },
  // The person's card opens her record, so the sidebar holds no entry for it. The route sits in
  // «Mi trabajo» because `trailOf` names no group there, and the page belongs to every person.
  {
    id: OWN_RECORD_SCREEN,
    group: ScreenGroup.MyWork,
    label: PEOPLE_TEXTS.ownTitle,
    icon: null,
    Screen: OwnRecordScreen,
    listed: false,
  },
  {
    id: screenId('lotes'),
    group: ScreenGroup.Coordinate,
    label: SCREEN_TEXTS.batches,
    icon: <Glyph name="stack" />,
    Screen: BatchesScreen,
  },
  // «Lotes» opens the report with a button, so the sidebar keeps «Lotes» marked (frame 52:3857).
  {
    id: REPORT_SCREEN,
    group: ScreenGroup.Coordinate,
    label: REPORT.title,
    section: REPORT.batches,
    icon: null,
    Screen: AssignmentsReportScreen,
    listed: false,
    shownUnder: screenId('lotes'),
  },
  {
    id: SEQUENCES_SCREEN,
    group: ScreenGroup.Coordinate,
    label: SEQUENCES.title,
    icon: <Glyph name="search" />,
    Screen: SequencesScreen,
  },
  {
    id: screenId('personas'),
    group: ScreenGroup.Coordinate,
    label: SCREEN_TEXTS.people,
    icon: <Glyph name="users" />,
    Screen: People,
  },
  {
    id: screenId('campanas'),
    group: ScreenGroup.Coordinate,
    label: SCREEN_TEXTS.surveys,
    icon: <Glyph name="map-pin" />,
    Screen: CampaignsScreen,
  },
  {
    id: screenId('camaras'),
    group: ScreenGroup.Coordinate,
    label: SCREEN_TEXTS.cameras,
    icon: <Glyph name="camera" />,
    Screen: CamerasScreen,
  },
  {
    id: screenId('tarjetas'),
    group: ScreenGroup.Coordinate,
    label: SCREEN_TEXTS.cards,
    icon: <Glyph name="stack" />,
    Screen: CardsScreen,
  },
  {
    id: screenId('conjuntos'),
    group: ScreenGroup.Analyse,
    label: SCREEN_TEXTS.datasets,
    icon: <Glyph name="database" />,
    Screen: DatasetVersionsScreen,
    laterPart: LaterPart.DatasetVersions,
  },
  {
    id: screenId('exportar'),
    group: ScreenGroup.Analyse,
    label: SCREEN_TEXTS.export,
    icon: <Glyph name="upload" />,
    Screen: ExportPackageScreen,
  },
  {
    id: screenId('modelos'),
    group: ScreenGroup.Models,
    label: SCREEN_TEXTS.models,
    crumb: SCREEN_TEXTS.modelRegistry,
    icon: <Glyph name="brain" />,
    Screen: ModelsScreen,
  },
  {
    id: screenId('regla'),
    group: ScreenGroup.Organisation,
    section: SCREEN_TEXTS.settings,
    label: SCREEN_TEXTS.consensusRule,
    icon: <Glyph name="gear" />,
    Screen: ConsensusRuleScreen,
  },
  {
    id: FIELDS_SCREEN,
    group: ScreenGroup.Organisation,
    section: SCREEN_TEXTS.settings,
    label: SCREEN_TEXTS.fieldsAndSpecies,
    crumb: SCREEN_TEXTS.observationFields,
    icon: <Glyph name="list-checks" />,
    Screen: ObservationFieldsScreen,
  },
  {
    id: screenId('individuos'),
    group: ScreenGroup.Organisation,
    section: SCREEN_TEXTS.settings,
    label: SCREEN_TEXTS.individualCatalogue,
    crumb: SCREEN_TEXTS.individuals,
    icon: <Glyph name="fingerprint" />,
    Screen: IndividualsScreen,
  },
  // «Seguir anotando» of the home opens the canvas on the held batch, under the row «Anotar».
  {
    id: RESUME_SCREEN,
    group: ScreenGroup.MyWork,
    label: ROUTE_LABEL,
    icon: null,
    Screen: ResumeToAnnotate,
    listed: false,
    shownUnder: screenId('anotar'),
  },
  // The species list is a page of the fields, which the home's founding step also opens.
  {
    id: SPECIES_SCREEN,
    group: ScreenGroup.Organisation,
    section: SCREEN_TEXTS.settings,
    label: SCREEN_TEXTS.speciesEntry,
    crumb: SCREEN_TEXTS.observationFields,
    icon: null,
    Screen: SpeciesListScreen,
    listed: false,
    shownUnder: FIELDS_SCREEN,
  },
  // The bell of the top bar opens the notices, and the Figma's sidebar has no entry for them
  // (frame 128:13338).
  {
    id: NOTICES_SCREEN,
    group: ScreenGroup.MyWork,
    label: SCREEN_TEXTS.notices,
    icon: null,
    Screen: NoticesScreen,
    listed: false,
  },
];

function isListed(route: ScreenRoute): boolean {
  return route.listed !== false;
}

/** The screens of the window, which the constructor checks for one row per identifier. */
export class RouteTable {
  readonly #routes: readonly ScreenRoute[];

  /**
   * Orders the routes as the sidebar shows them: by group, then in the order given.
   *
   * @param routes - The rows of the table.
   * @throws Error when two rows share an identifier, since an address must open one screen.
   */
  constructor(routes: readonly ScreenRoute[]) {
    const seen = new Set<ScreenId>();
    for (const { id } of routes) {
      if (seen.has(id)) {
        throw new Error(FAULT_TEXTS.twoRoutes(id));
      }
      seen.add(id);
    }
    this.#routes = GROUP_ORDER.flatMap((group) => routes.filter((route) => route.group === group));
  }

  /**
   * Leaves out the screens of later parts, whose entries and addresses the window does not
   * have yet.
   *
   * @param later - The rows of the later parts.
   * @returns The table of the screens that the rows do not name.
   */
  without(later: readonly LaterPartRow[]): RouteTable {
    const parts = new Set(later.map(({ part }) => part));
    return new RouteTable(
      this.#routes.filter(({ laterPart }) => laterPart === undefined || !parts.has(laterPart)),
    );
  }

  /** The first screen of the sidebar, which the window opens at its start, if any exists. */
  get first(): ScreenRoute | undefined {
    return this.#routes.find(isListed);
  }

  /** The sidebar's groups, each holding the entries of its screens; empty groups drop out. */
  get navigation(): readonly NavigationGroup[] {
    return GROUP_ORDER.map((group) => ({
      label: group,
      entries: this.#routes
        .filter((route) => route.group === group && isListed(route))
        .map(({ id, label, icon }) => ({ id, label, icon })),
    })).filter((group) => group.entries.length > 0);
  }

  /**
   * Finds the screen of an identifier.
   *
   * @param id - The identifier that the address names, or none.
   * @returns The screen, or undefined when no screen has the identifier.
   */
  find(id: ScreenId | undefined): ScreenRoute | undefined {
    return this.#routes.find((route) => route.id === id);
  }
}

/**
 * Gives the breadcrumbs of a screen's top level.
 *
 * The Figma's top bars show the group before the screen, as in «Coordinar › Lotes», except for
 * the person's own work, where «Inicio» and «Anotar» stand alone. A group has no screen of its
 * own, so its crumb is text, never a link. A route that sets `crumb` names its screen by it,
 * as «Modelos › Registro» does.
 *
 * @param route - The screen on view.
 * @returns The crumbs, the screen's own last.
 */
export function trailOf(route: ScreenRoute): readonly Crumb[] {
  const screen: Crumb = { label: route.crumb ?? route.label };
  if (route.group === ScreenGroup.MyWork) {
    return [screen];
  }
  const section: Crumb[] = route.section === undefined ? [] : [{ label: route.section }];
  return [{ label: route.group }, ...section, screen];
}
