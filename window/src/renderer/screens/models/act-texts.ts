/**
 * The Spanish texts of the two acts on a model's row: the change of its mapping and its
 * deletion (frames 880:113885, 881:114010, 881:115051 and 881:115398, D-1117).
 *
 * The texts of a screen live apart from its code, so the code stays in English (D-1063).
 */

import type { FailureTexts } from './calls.ts';
import type { ModelRemoval, ModelUse } from './model-acts.ts';
import { fullModelName } from './model-acts.ts';
import type { ModelRow } from './model-view.ts';

/**
 * How each way of failing reads, in a read and in an act. Each act prefixes what did not happen.
 */
export const ACT_FAILURES: FailureTexts = {
  role: 'Solo quien practica el aprendizaje automático puede hacer esto.',
  unknown: 'PACHA ya no encuentra el modelo.',
  notBuilt: 'Esta parte de PACHA todavía no está construida.',
  unavailable: 'PACHA no puede responder ahora. Vuelve a intentarlo en un momento.',
  noCore: 'PACHA todavía no responde. Vuelve a intentarlo en un momento.',
  notSent: 'La ventana no envió la petición.',
  fault: 'PACHA encontró un error.',
};

/** The texts of the deletion of a model, from the row to the refusal of the cloud store. */
export const DELETION_TEXTS = {
  row: 'Borrar el modelo',
  rowLabel: (label: string): string => `Borrar el modelo ${label}`,
  confirmTitle: (label: string): string => `¿Borrar ${label}?`,
  confirmText:
    'PACHA quita su registro y sus pesos cuando la nube acepta el borrado. Las otras computadoras quitan sus copias en su siguiente sincronización.',
  confirmLabel: 'Borrar el modelo',
  waiting: (label: string): string =>
    `PACHA pidió borrar ${label}. El modelo sale de la lista cuando la nube acepta el borrado; para eso hace falta conexión.`,
  removed: (removal: ModelRemoval): string =>
    `${fullModelName(removal)} se borró: PACHA quitó su registro y sus ${megabytes(removal.weights_size)} de pesos. Las otras computadoras quitan sus copias en su siguiente sincronización.`,
  keptTitle: (label: string): string => `No se puede borrar ${label}`,
  refusedTitle: 'La nube rechazó el borrado',
  understood: 'Entendido',
  close: 'Cerrar',
  failed: (reason: string): string => `PACHA no borró el modelo. ${reason}`,
} as const;

/** The texts of the dialog that changes a mapping. */
export const MAPPING_TEXTS = {
  row: 'Emparejar',
  rowLabel: (label: string): string => `Emparejar las categorías de ${label}`,
  title: (label: string): string => `Emparejamiento de ${label}`,
  subtitle: 'Cambia a qué valor de PACHA corresponde cada categoría del modelo.',
  categoryColumn: 'Categoría del modelo',
  valueColumn: 'Valor de PACHA',
  selectLabel: (category: string): string => `Valor de PACHA para ${category}`,
  before: (value: string): string => `Antes: «${value}»`,
  onlyExisting: 'Solo puedes elegir valores que los campos ya tienen.',
  laterOnly:
    'El cambio vale para las propuestas que haga el modelo desde ahora. Las anteriores se quedan como estaban, con la categoría del modelo junto a su valor.',
  signed: 'PACHA registra el cambio con tu firma y su fecha.',
  cancel: 'Cancelar',
  save: 'Guardar',
  close: 'Cerrar',
  understood: 'Entendido',
  saved: 'PACHA guardó el cambio con tu firma y su fecha.',
  nothingChanged: 'Cambia al menos un valor antes de guardar.',
  reading: 'Leyendo el emparejamiento…',
  noLines: 'Este modelo no tiene categorías.',
  search: 'Buscar categoría',
  noMatch: 'Ninguna categoría coincide.',
  retry: 'Volver a intentarlo',
  failed: (reason: string): string => `PACHA no guardó el cambio. ${reason}`,
  unseenValue: 'Un valor de un campo que no puedes ver',
  retired: (value: string): string => `${value} (retirado)`,
} as const;

/**
 * Writes a size in megabytes as Spanish writes numbers.
 *
 * @param size - The size in MB.
 * @returns Such as «610 MB».
 */
function megabytes(size: number): string {
  return `${size.toLocaleString('es', { maximumFractionDigits: 1 })} MB`;
}

const TIME = new Intl.DateTimeFormat('es', { hour: '2-digit', minute: '2-digit' });
const DAY = new Intl.DateTimeFormat('es', { day: 'numeric', month: 'long' });
const DAY_AND_YEAR = new Intl.DateTimeFormat('es', {
  day: 'numeric',
  month: 'long',
  year: 'numeric',
});

// The verb of each past use, in the order the sentence says them.
const DONE_WORDS = {
  Acceptance: 'se aceptó',
  Evaluation: 'se evaluó',
  Run: 'se usó en una ejecución',
} as const;

/** What the uses of a model say, apart from the verbs that each sentence takes. */
interface UseClauses {
  /** What the model itself did or is, such as «es el detector actual». */
  readonly own: readonly string[];
  /** The classifiers that read its boxes, by their labels. */
  readonly readers: readonly string[];
}

// Says each use once, however many records hold it, in the same order every time.
function clausesOf(
  uses: readonly ModelUse[],
  model: ModelRow,
  models: readonly ModelRow[],
  withSince: boolean,
): UseClauses {
  const own: string[] = [];
  const current = uses.find((use) => use.use_kind === 'CurrentModelOfJob');
  if (current !== undefined) {
    const noun = model.model_kind === 'Detector' ? 'detector' : 'clasificador';
    const since = new Date(current.since);
    // Only a refusal on arrival says since when, because the deletion met an act it had not seen.
    const when = withSince ? ` desde las ${TIME.format(since)} del ${DAY.format(since)}` : '';
    own.push(`es el ${noun} actual${when}`);
  }
  const kinds = new Set(uses.map((use) => use.use_kind));
  for (const kind of ['Acceptance', 'Evaluation', 'Run'] as const) {
    if (kinds.has(kind)) {
      own.push(DONE_WORDS[kind]);
    }
  }
  const base = baseClause(uses);
  if (base !== undefined) {
    own.push(base);
  }
  const readers = uses
    .filter((use) => use.use_kind === 'DetectorOfClassifier')
    .map((use) => {
      const reader = models.find((row) => row.model === use.other_model);
      return reader === undefined ? 'otro clasificador' : fullModelName(reader);
    });
  return { own, readers };
}

// Names the configured training runs that take the model as their base (UC-28 E9.1). No operation
// gives a run's name or number, so each run is named by the day on which it was configured.
function baseClause(uses: readonly ModelUse[]): string | undefined {
  const days = uses
    .filter((use) => use.use_kind === 'BaseOfConfiguredRun')
    .map((use) => dayOf(new Date(use.since)));
  if (days.length === 0) {
    return undefined;
  }
  const said = listed([...new Set(days)].map((day) => `el ${day}`));
  const runs = days.length === 1 ? 'un entrenamiento configurado' : 'entrenamientos configurados';
  return `es la base de ${runs} ${said}`;
}

// A date without its year reads as this year's, so a day of an earlier year gives its year.
function dayOf(moment: Date): string {
  return (moment.getFullYear() === new Date().getFullYear() ? DAY : DAY_AND_YEAR).format(moment);
}

// Joins the parts as Spanish lists them: «a», «a y b», «a, b y c».
function listed(parts: readonly string[]): string {
  const last = parts.at(-1) ?? '';
  return parts.length < 2 ? last : `${parts.slice(0, -1).join(', ')} y ${last}`;
}

function sentence(text: string): string {
  return `${text.charAt(0).toUpperCase()}${text.slice(1)}.`;
}

// Whether a use keeps the weights even once the model is Rejected or Superseded: a configured
// training run that takes it as its base (UC-27 E2), or a current or accepted classifier that reads
// its boxes (UC-27 E6). A classifier that the list does not hold counts as one, since its state is
// unknown.
function keepsWeights(uses: readonly ModelUse[], models: readonly ModelRow[]): boolean {
  return uses.some((use) => {
    if (use.use_kind === 'BaseOfConfiguredRun') {
      return true;
    }
    if (use.use_kind !== 'DetectorOfClassifier') {
      return false;
    }
    const reader = models.find((row) => row.model === use.other_model);
    return reader === undefined || reader.state === 'Current' || reader.state === 'Accepted';
  });
}

// Where the weights of a kept model may go. UC-27 removes them of a Rejected or Superseded model
// that no run needs, and the sentence is left out while a use keeps them, so PACHA promises no
// removal that UC-27 refuses.
function weightsSentence(
  uses: readonly ModelUse[],
  model: ModelRow,
  models: readonly ModelRow[],
): string {
  const subject = `Los pesos de ${fullModelName(model)}`;
  if (model.weights_retired) {
    return `${subject} ya están retirados.`;
  }
  if (keepsWeights(uses, models)) {
    return '';
  }
  if (model.state !== 'Rejected' && model.state !== 'Superseded') {
    return `${subject} se pueden borrar cuando quede «Rechazado» o «Reemplazado».`;
  }
  // The core does not say whether a run of the model has ended, and UC-27 E2 keeps the weights
  // while one has not.
  const ran = uses.some((use) => use.use_kind === 'Run' || use.use_kind === 'Evaluation');
  return ran
    ? `${subject} se pueden borrar si ninguna ejecución ni evaluación sin terminar los necesita.`
    : `${subject} se pueden borrar.`;
}

/**
 * Says why a model is kept, when the core refuses its deletion at once (UC-28 E9).
 *
 * @param uses - What uses the model, as `list_model_uses` answers it.
 * @param model - The model.
 * @param models - Every model of the organisation, which names the classifiers that read it and
 *   gives their states.
 * @returns The uses, that PACHA keeps the model and, unless a use keeps them, when its weights may
 *   go.
 */
export function keptText(
  uses: readonly ModelUse[],
  model: ModelRow,
  models: readonly ModelRow[],
): string {
  const { own, readers } = clausesOf(uses, model, models, false);
  const clauses = [...own, ...readers.map((reader) => `${reader} lee sus cajas`)];
  // A use that the screen cannot name still keeps the model.
  const why = clauses.length === 0 ? 'PACHA lo usa.' : sentence(listed(clauses));
  const kept =
    readers.length === 0
      ? 'PACHA conserva el modelo.'
      : readers.length === 1
        ? 'PACHA conserva los dos modelos.'
        : 'PACHA conserva los modelos.';
  return [why, kept, weightsSentence(uses, model, models)].filter((part) => part !== '').join(' ');
}

/**
 * Says why the cloud store refused the deletion on arrival (UC-28 E10).
 *
 * @param uses - What uses the model now, as `list_model_uses` answers it.
 * @param model - The model.
 * @param models - Every model of the organisation, which names the classifiers that read it.
 * @returns The uses with the time of the current one, and that nothing was removed.
 */
export function refusedText(
  uses: readonly ModelUse[],
  model: ModelRow,
  models: readonly ModelRow[],
): string {
  const { own, readers } = clausesOf(uses, model, models, true);
  const label = fullModelName(model);
  const about = own.length === 0 ? '' : `${label} ${listed(own)}.`;
  const reading =
    readers.length === 0
      ? ''
      : readers.map((reader) => `${reader} lee las cajas de ${label}.`).join(' ');
  return [about, reading, 'Su registro y sus pesos se quedan en todas las computadoras.']
    .filter((part) => part !== '')
    .join(' ');
}
