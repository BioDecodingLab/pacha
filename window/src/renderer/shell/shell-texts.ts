/**
 * The Spanish texts of the frame of the window: its sidebar, its wait for the person, the titles
 * of the window outside the frame and the faults that the frame's code raises.
 *
 * The texts stand here so that no screen text hides in the code (C1 of D-1063) and each of them
 * has an English twin (ADR-0046). The labels of the sidebar follow the frame «Sistema de diseño ·
 * Navegación» [73:450].
 */

/** The names of the frame's controls, which a screen reader announces, and its skip link. */
export const SHELL_TEXTS = {
  skipToContent: 'Saltar al contenido',
  openMenu: 'Abrir el menú',
  menu: 'Menú',
  closeMenu: 'Cerrar el menú',
  mainNavigation: 'Navegación principal',
} as const;

/** The titles of the screens that stand outside the frame, which the window's title repeats. */
export const WINDOW_TITLES = {
  founding: 'Fundar la organización',
  replaceClient: 'Reemplazar el cliente',
} as const;

/** The states of the wait for the person, in the words that the background work's pill uses. */
export const HOLD_TEXTS = {
  loading: {
    title: 'Buscando quién usa PACHA',
    text: 'PACHA lee quién usa esta computadora.',
  },
  unavailable: {
    title: 'PACHA todavía no responde',
    text: 'Esta pantalla aparece en cuanto el núcleo de PACHA arranque. PACHA lo intenta otra vez sola.',
  },
} as const;

/** The names of the five groups of the sidebar, which the breadcrumbs repeat. */
export const GROUP_TEXTS = {
  myWork: 'Mi trabajo',
  coordinate: 'Coordinar',
  analyse: 'Analizar',
  models: 'Modelos',
  organisation: 'Organización',
} as const;

/**
 * The labels that the route table takes from no screen's text file, twelve of the sixteen entries
 * of frame 73:450 among them, and the crumbs that stand in for a label. The other four entries,
 * such as «Inicio», come from their screens' text files.
 */
export const SCREEN_TEXTS = {
  batches: 'Lotes',
  people: 'Personas',
  surveys: 'Campañas y despliegues',
  cameras: 'Cámaras',
  cards: 'Tarjetas y medios',
  analysis: 'Análisis',
  datasets: 'Conjuntos de datos',
  export: 'Exportar',
  models: 'Modelos',
  training: 'Entrenar y evaluar',
  inference: 'Inferencia',
  settings: 'Ajustes',
  modelRegistry: 'Registro',
  consensusRule: 'Regla de consenso',
  fieldsAndSpecies: 'Campos y especies',
  observationFields: 'Campos de observación',
  speciesEntry: 'Especie',
  individualCatalogue: 'Catálogo de individuos',
  individuals: 'Individuos',
  notices: 'Avisos',
} as const;

/**
 * The faults of the frame's code, which stop the window and which only a developer reads. They
 * stand here because the check of the texts reads «…» as Spanish, and the English twin writes the
 * English marks “…” instead.
 */
export const FAULT_TEXTS = {
  notAScreenId: (text: string) =>
    `«${text}» is not a screen identifier: use lower-case letters, digits and hyphens.`,
  twoRoutes: (id: string) => `Two routes share the identifier «${id}»; each screen needs its own.`,
  noRouteForStory: (own: string) =>
    `No route has the identifier «${own}», so the story would open no screen.`,
  notAPersonId: (text: string) =>
    `«${text}» is no person's identifier; a canonical lower-case UUID is needed.`,
} as const;
