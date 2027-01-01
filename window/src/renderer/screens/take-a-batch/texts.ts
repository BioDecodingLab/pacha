/**
 * Every Spanish text of the screen «Elige tu próximo lote» (UC-01), in sentence case, as the
 * Figma frames 48:1817, 48:2109, 51:2738 and 51:2767 write them. A text that the frames do not
 * draw follows the text of the use case's variant or exception that the comment names
 * (CODING_RULES, section 3; D-1117).
 *
 * The core returns values and keys, never sentences, so each word that a person reads lives here.
 */

import type { components } from '../../../shared/api/schema.ts';

type Schemas = components['schemas'];

/** The title of the page and of its route's entry. */
export const PAGE_TITLE = 'Elige tu próximo lote';

/** The Spanish label of the route in the sidebar and in the window's title. */
export const ROUTE_LABEL = 'Anotar';

/**
 * Writes a count with its noun in the singular or the plural.
 *
 * @param count - The number to write.
 * @param one - The noun for exactly one.
 * @param many - The noun for any other number.
 * @returns The count and its noun, such as «1 lote» or «24 secuencias».
 */
export function counted(count: number, one: string, many: string): string {
  return `${String(count)} ${count === 1 ? one : many}`;
}

/**
 * Writes the line under the title.
 *
 * @param total - How many batches the person can take, with no filter.
 * @returns The sentence of frame 48:1817, in the singular for one batch.
 */
export function subtitle(total: number): string {
  const there =
    total === 1 ? 'Hay 1 lote con secuencias' : `Hay ${String(total)} lotes con secuencias`;
  return `${there} que aún no respondiste. Puedes tener uno a la vez.`;
}

/** The words of the filter chips (UC-01 V3), keyed by the core's filter. */
export const FILTER_LABELS: Readonly<Record<Schemas['BatchFilter'], string>> = {
  All: 'Todos',
  Day: 'De día',
  Night: 'De noche',
  WithProposals: 'Con propuestas',
  WithoutProposals: 'Sin propuestas',
};

/** The name of the group of filter chips, which a screen reader announces with the group. */
export const FILTER_GROUP = 'Filtrar los lotes';

/**
 * Writes the line that says how many batches match and what «de noche» and «con propuestas» mean.
 *
 * @param shown - How many batches the list shows.
 * @param total - How many batches the person can take, or undefined when the core could not count
 *   them, so the line names only the batches on the list.
 * @returns The line of frame 48:1817 (UC-01 V3.1).
 */
export function filterRule(shown: number, total: number | undefined): string {
  const matching =
    total === undefined
      ? counted(shown, 'lote', 'lotes')
      : `${String(shown)} de ${counted(total, 'lote', 'lotes')}`;
  return (
    `${matching} · un lote es de noche cuando más de la mitad de sus fotos son de noche, y con ` +
    'propuestas cuando más de la mitad de sus secuencias las llevan.'
  );
}

// What «Todos» brings back, in the words that follow «vuelve a mostrar».
function wholeList(total: number | undefined): string {
  if (total === undefined) {
    return 'todos';
  }
  return total === 1 ? 'el lote' : `los ${String(total)}`;
}

/**
 * Writes the line under the title while a chip other than «Todos» filters the list.
 *
 * @param shown - How many batches match the chip.
 * @param total - How many batches the person can take, or undefined when the core could not count
 *   them.
 * @returns The lines of frame 237:16733: the matches, the meaning of the chips, the way back to
 *   the whole list and that PACHA records nothing (UC-01 V3, step 2).
 */
export function filteredLine(shown: number, total: number | undefined): string {
  return (
    `${filterRule(shown, total)} «Todos» vuelve a mostrar ${wholeList(total)}.\n` +
    'PACHA no guarda nada al filtrar.'
  );
}

/** The crumb that the screen adds after the sidebar's entry (frames 48:1817 and 48:2109). */
export const TRAIL_CRUMB = 'Tomar un lote';

/**
 * Writes the chip of the disk's free space (frame 48:1817).
 *
 * @param size - The free space, such as «1,1 GB».
 * @returns The chip's text.
 */
export function roomChip(size: string): string {
  return `${size} libres en esta computadora`;
}

/** The line that stands in place of the list while the first offers load. */
export const LOADING = 'Buscando los lotes que puedes tomar…';

/** The headings of the list card. */
export const LIST = {
  /** The name of the list of batches, for a screen reader. */
  name: 'Lotes que puedes tomar',
  /** The group of the recommended batch. */
  recommended: 'Recomendado para ti',
  /** The group of the other batches. */
  others: 'Los demás lotes',
  /** The order of the other batches, which the core sorts as it picks the recommendation. */
  order: 'En el orden de la recomendación',
  /** A filter that matches no batch while others exist (UC-01 V3.2). */
  nothingMatches: 'Ningún lote coincide con este filtro. Elige otro o vuelve a «Todos».',
} as const;

/**
 * Gives the words that stand before one item of a list in Spanish prose: commas between the
 * items and «y» before the last.
 *
 * The join has this one home, so the cameras and the deployments of a batch read alike.
 *
 * @param index - The position of the item, from 0.
 * @param count - How many items the list holds.
 * @returns Nothing before the first item, «, » before a middle one and « y » before the last.
 */
export function separatorBefore(index: number, count: number): string {
  if (index === 0) {
    return '';
  }
  return index === count - 1 ? ' y ' : ', ';
}

/**
 * Writes a list of codes as Spanish prose: commas between them and «y» before the last.
 *
 * @param items - The codes, in the order to write them.
 * @returns For example «RIV03», «RIV03 y RIV04» or «RIV03, RIV04 y RIV05».
 */
export function listed(items: readonly string[]): string {
  return items.map((item, index) => `${separatorBefore(index, items.length)}${item}`).join('');
}

/**
 * Writes the name of a batch's origin under its code: the survey, the cameras, then the period.
 *
 * The cameras join as frame 48:1817 joins them («MPC03 y MPC04»), and « · » separates the three
 * parts, so the period never reads as one more camera.
 *
 * @param survey - The survey's name, or undefined while it is unknown.
 * @param cameras - The codes of the cameras that took the batch's media.
 * @param period - The period in words, or undefined when the offer gives none.
 * @returns The line of a row, such as «Monitoreo 2025 · RIV03 y RIV04 · 20–25 jun».
 */
export function origin(
  survey: string | undefined,
  cameras: readonly string[],
  period: string | undefined,
): string {
  return [survey, listed(cameras), period]
    .filter((part) => part !== undefined && part !== '')
    .join(' · ');
}

/**
 * Writes the word that opens the line of a batch's deployments.
 *
 * @param count - How many deployments the batch has.
 * @returns «Despliegue:» for one and «Despliegues:» for any other number.
 */
export function deploymentsLabel(count: number): string {
  return count === 1 ? 'Despliegue:' : 'Despliegues:';
}

/**
 * Writes the sequences a batch holds for the person.
 *
 * @param count - The sequences left for her.
 * @returns For example «24 secuencias».
 */
export function sequencesLeft(count: number): string {
  return counted(count, 'secuencia', 'secuencias');
}

/** The short names of the months, January first, which the period of a batch uses. */
export const MONTHS = [
  'ene',
  'feb',
  'mar',
  'abr',
  'may',
  'jun',
  'jul',
  'ago',
  'sep',
  'oct',
  'nov',
  'dic',
] as const;

/** The words of the three difficulty classes. */
export const DIFFICULTY_LABELS = { Easy: 'Fácil', Medium: 'Medio', Hard: 'Difícil' } as const;

/**
 * Writes the night share of a row.
 *
 * @param percent - The share of media taken at night, from 0 to 100.
 * @returns For example «Noche 4 %», with a no-break space before the sign.
 */
export function nightRow(percent: number): string {
  return `Noche ${String(percent)}\u00a0%`;
}

/** Whether a batch carries proposals, in a row. */
export function proposalsRow(carries: boolean): string {
  return carries ? 'Con propuestas' : 'Sin propuestas';
}

/** The words of the detail pane. */
export const DETAIL = {
  /** The badge of the recommended batch. */
  recommendedBadge: 'Recomendado para ti',
  /** The heading of the reasons. */
  why: 'Por qué te lo recomendamos',
  /** The label of the sequences left. */
  forYou: 'Para ti',
  /** The label of the estimated time. */
  time: 'Tiempo',
  /** The label of the night share. */
  night: 'De noche',
  /** The label of the proposals. */
  proposals: 'Propuestas',
  /** The value of a batch that carries proposals. */
  withProposals: 'Con cajas del detector',
  /** The value of a batch without proposals. */
  withoutProposals: 'Sin propuestas',
  /** The label of the people who hold the batch. */
  people: 'Personas en el lote',
  /** The value for a batch that nobody holds. */
  nobody: 'Nadie aún',
  /** The label of the media's size. */
  room: 'Espacio',
  /** The label of the difficulty. */
  difficulty: 'Dificultad',
  /** The label of the fields that the batch asks her to answer. */
  asks: 'Este lote te pide',
  /** The button that takes the batch. */
  take: 'Tomar este lote',
  /** The note under the button. */
  takeNote: 'Sus fotos y videos llegan a esta computadora para que trabajes rápido.',
  /** The name of the detail pane, for a screen reader. */
  name: 'Detalle del lote',
} as const;

/**
 * Writes the time that a batch should take.
 *
 * @param duration - The duration in words, such as «20 min».
 * @returns For example «Unos 20 min».
 */
export function aboutDuration(duration: string): string {
  return `Unos ${duration}`;
}

/**
 * Writes the batch's share of night media for the detail pane.
 *
 * @param percent - The share, from 0 to 100.
 * @returns For example «4 % de las fotos y videos».
 */
export function nightDetail(percent: number): string {
  return `${String(percent)}\u00a0% de las fotos y videos`;
}

/**
 * Writes how many people hold the batch.
 *
 * @param count - The people counted sequence by sequence.
 * @returns «Nadie aún», «1 persona» or «3 personas».
 */
export function peopleDetail(count: number): string {
  return count === 0 ? DETAIL.nobody : counted(count, 'persona', 'personas');
}

/**
 * Writes the disk's free space under the media's size (frame 48:1817).
 *
 * @param free - The free space, such as «1,1 GB».
 * @returns For example «De tus 1,1 GB libres».
 */
export function roomLeft(free: string): string {
  return `De tus ${free} libres`;
}

// The conjunction of a list of words, which the locale turns into «e» before a sound of «i».
const SPANISH_LIST = new Intl.ListFormat('es', { type: 'conjunction' });

// A field's name as it reads inside a sentence: lower case at the start, except in an acronym
// such as «ADN», whose second letter is a capital too.
function inSentence(name: string): string {
  return /^\p{Lu}\p{Ll}/u.test(name) ? `${name.charAt(0).toLowerCase()}${name.slice(1)}` : name;
}

/**
 * Writes the fields that a batch asks, as frame 48:1817 writes them: «Especie, cuántos y qué
 * hace».
 *
 * @param names - The names of the fields, in the core's order.
 * @returns The names as one phrase; the first keeps its capital.
 */
export function askedWords(names: readonly string[]): string {
  return SPANISH_LIST.format(names.map((name, index) => (index === 0 ? name : inSentence(name))));
}

/** One product of the time estimate, as words need it. */
export interface TermWords {
  /** The sequences of the kind that wait for her. */
  readonly sequences: number;
  /** The median time of one sequence, such as «44 s», or undefined while nobody has timed one. */
  readonly median: string | undefined;
  /** Whether the median is hers rather than the organisation's. */
  readonly own: boolean;
  /** Whether the sequences carry proposals. */
  readonly withProposals: boolean;
}

// One product in the form of frame 48:1817, with the states that the frame does not draw: the
// organisation's median, and a kind that nobody has timed
// ([D-1117](../../../../../docs/decisions.md#how-the-coding-runs)).
function termWords({ sequences, median, own, withProposals }: TermWords): string {
  const kind = withProposals ? 'con propuestas' : 'sin propuestas';
  if (median === undefined) {
    return `${String(sequences)} × una mediana por medir ${kind}`;
  }
  const whose = own ? 'tu mediana' : 'la mediana de la organización';
  return `${String(sequences)} × ${whose} de ${median} ${kind}`;
}

/**
 * Writes how PACHA estimated the time of a batch, which names the method of the figure above it.
 *
 * @param terms - The products of the estimate, only those of a kind with sequences.
 * @returns For example «24 × tu mediana de 44 s con propuestas», joined by « + » when both kinds
 *   wait, or undefined when no kind waits.
 */
export function timeLine(terms: readonly TermWords[]): string | undefined {
  return terms.length === 0 ? undefined : terms.map(termWords).join(' + ');
}

/** One line of the reasons: the label that frame 48:1817 sets in bold, and the rest of the line. */
export interface ReasonText {
  /** The criterion's number and name, or «Decide» for the criterion that decided. */
  readonly label: string;
  /** What the criterion did, in plain words. */
  readonly rest: string;
}

/**
 * The reasons of the recommendation, one line per criterion that PACHA consulted, in the order
 * of UC-01 main flow, step 2: the experts' priority, then the kind she answers best, then the
 * time. The criterion that decided closes the list, labelled «Decide» as frame 48:1817 does.
 *
 * `recommended_by` names only the criterion that decided. An earlier criterion may have kept
 * every batch or set some aside, and the core does not say which, so its line says only that it
 * did not decide and what it compares.
 */
export const REASONS = {
  /** Criterion 1 decided. */
  priorityDecides: {
    label: '1 · Decide:',
    rest: 'tiene la prioridad más alta que fijaron los expertos.',
  },
  /** Criterion 1 did not decide. */
  priorityPasses: { label: '1 · Prioridad:', rest: 'no decidió; la fijan los expertos.' },
  /** Criterion 2 decided for a day batch. */
  kindDecidesDay: {
    label: '2 · Decide:',
    rest: 'es de día, lo que mejor respondes, más que de noche.',
  },
  /** Criterion 2 decided for a night batch. */
  kindDecidesNight: {
    label: '2 · Decide:',
    rest: 'es de noche, lo que mejor respondes, más que de día.',
  },
  /** Criterion 2 did not decide. */
  kindPasses: {
    label: '2 · Tipo:',
    rest: 'no decidió; compara si respondes mejor de día o de noche.',
  },
  /** Criterion 3 decided, among the batches that the earlier criteria left. */
  timeDecides: {
    label: '3 · Decide:',
    rest: 'es el que menos tiempo te toma de los lotes que quedaban.',
  },
} as const satisfies Readonly<Record<string, ReasonText>>;

/** The texts of «Lote tomado» (frame 48:2109). */
export const TAKEN = {
  /** The badge above the title. */
  badge: 'Asignación emitida',
  /** The button that starts the work, when a screen of UC-02 exists. */
  start: 'Empezar a anotar',
  /** The button that goes back to the home screen, when it exists. */
  home: 'Volver al inicio',
  /** The heading of the card of next steps. */
  next: 'Qué sigue',
  /** The first step, which is done. */
  issued: 'Asignación emitida',
  /** The detail of the first step. */
  issuedDetail: 'A tu nombre: la anotas tú y la emitiste tú.',
  /** The second step, which is under way. */
  arriving: 'Fotos y videos llegando',
  /** The second step once every medium is on this computer. */
  arrived: 'Fotos y videos llegaron',
  /** The words before the chips of the fields that the batch asks (frame 48:2109). */
  asks: 'Este lote te pide:',
  /** What a screen reader says of the large photo of the batch (frame 48:2109). */
  photo: 'Primera foto de la secuencia con la que empiezas',
  /** The name that a screen reader gives the bar of the media that have arrived. */
  arrivalBar: 'Avance de la descarga del lote',
  /** The fourth step. */
  finish: 'Terminar el lote',
  /** The detail of the fourth step (UC-01 main flow, step 4). */
  finishDetail:
    'Cuando todas tengan respuesta. Sus fotos y videos salen de tu computadora; la nube los guarda. Si la coordinación borra un archivo de «Papelera», sale de tu computadora y de la nube en la próxima actualización, aunque tu asignación siga abierta.',
} as const;

/**
 * The word that a screen reader hears before each step of «Qué sigue», keyed by how far the step
 * has come, so that the state never rests on the icon alone (D-1106).
 */
export const STEP_STATE_WORDS = {
  done: 'Hecho: ',
  doing: 'En curso: ',
  waiting: 'Pendiente: ',
} as const;

/**
 * Writes the title of «Lote tomado».
 *
 * @param code - The batch's code.
 * @returns For example «El lote RIV25-1003-a71f es tuyo».
 */
export function takenTitle(code: string): string {
  return `El lote ${code} es tuyo`;
}

/**
 * Writes the paragraph under the title of «Lote tomado».
 *
 * @param left - The sequences that wait for her.
 * @param size - The media's size, such as «0,6 GB», or undefined while it is unknown.
 * @param arrived - Whether every medium is already on this computer.
 * @returns The sentence of frame 48:2109, which says «ya están en» once the media have arrived,
 *   a state that the frame does not draw.
 */
export function takenLead(left: number, size: string | undefined, arrived = false): string {
  const wait = left === 1 ? '1 secuencia te espera' : `${String(left)} secuencias te esperan`;
  const media = size === undefined ? 'Sus fotos y videos' : `Sus fotos y videos, ${size},`;
  const where = arrived ? 'ya están en' : 'ya están llegando a';
  return `${wait}. ${media} ${where} esta computadora para que trabajes rápido, incluso sin conexión.`;
}

/**
 * Writes the detail of the step that brings the media.
 *
 * @param figures - What has arrived, such as «0,4 de 0,6 GB», or the media's size alone while
 *   the figures are unknown, or undefined while the size is unknown.
 * @returns The line under «Fotos y videos llegando».
 */
export function arrivingDetail(figures: string | undefined): string {
  const rest = 'Puedes empezar con las secuencias que ya llegaron.';
  return figures === undefined ? rest : `${figures}. ${rest}`;
}

/**
 * Writes the line above the bar while media still arrive, as frame 48:2109 does without its time.
 *
 * @param figures - What has arrived, such as «0,4 de 0,6 GB».
 * @returns For example «Descargando 0,4 de 0,6 GB».
 */
export function downloadingText(figures: string): string {
  return `Descargando ${figures}`;
}

/**
 * Writes the line above the full bar, once every medium has arrived.
 *
 * @param size - The media's size, such as «0,6 GB».
 * @returns For example «Llegaron los 0,6 GB de fotos y videos».
 */
export function arrivedText(size: string): string {
  return `Llegaron los ${size} de fotos y videos`;
}

/**
 * Writes the detail of the step that brought the media.
 *
 * @param size - The media's size, such as «0,6 GB».
 * @returns The line under «Fotos y videos llegaron».
 */
export function arrivedDetail(size: string): string {
  return `${size}. Ya puedes anotar todo el lote.`;
}

/**
 * Writes the step that asks her to answer.
 *
 * @param left - The sequences left.
 * @returns For example «Anotar 24 secuencias».
 */
export function answerStep(left: number): string {
  return `Anotar ${sequencesLeft(left)}`;
}

/**
 * Writes the detail of the step that asks her to answer.
 *
 * @param duration - The duration in words, or undefined when the offer is no longer known.
 * @returns The line under the step.
 */
export function answerDetail(duration: string | undefined): string {
  const rest = 'Puedes dejar una para luego y volver a ella.';
  return duration === undefined ? rest : `Unos ${duration} a tu ritmo. ${rest}`;
}

/** The dialog and the banners of the exceptions (UC-01 E1 to E9). */
export const EXCEPTIONS = {
  /** E1: the title of the dialog and of the empty state behind it. */
  openTitle: 'Ya tienes un lote abierto',
  /** The button that closes a dialog or a banner that only informs. */
  understood: 'Entendido',
  /** E1: the button of the dialog that opens her unfinished batch (Figma frame 51:2738). */
  goToMine: 'Ir a mi lote',
  /** E3: the title. */
  noneTitle: 'No hay lotes para tomar',
  /** E3: the explanation (UC-01 E3). */
  noneText:
    'Todos están completos, ya los respondiste, solo te quedan campos que tus roles no pueden responder, o ya tienen las personas que necesitan. PACHA no emite ninguna asignación.',
  /** E4: the title. */
  roleTitle: 'Ya no puedes tomar lotes',
  /** E4: the explanation (UC-01 E4). */
  roleText:
    'La coordinación cambió tu rol o marcó tu cuenta como inactiva mientras elegías. PACHA no emitió ninguna asignación.',
  /** E5: the title of the dialog. */
  roomTitle: 'Falta espacio en esta computadora',
  /** E5: the title when some room is free above the floor (frame 907:120709). */
  roomSmallerTitle: 'No hay espacio para las fotos del lote',
  /** E5: the action that returns her to the list, to take a batch that fits. */
  seeSmaller: 'Ver lotes más pequeños',
  /** E5: the name of the bar of the disk. */
  roomBar: 'Espacio usado del disco',
  /** E6: the title. */
  cloudTitle: 'Tomar un lote necesita la nube',
  /** E6: the explanation (UC-01 E6). */
  cloudText:
    'PACHA solo emite una asignación mientras la nube responde, como con cada acto. No guardó nada.',
  /** E6 and others: the button that reads again. */
  retry: 'Volver a intentarlo',
  /** A failure that no exception names. */
  faultTitle: 'PACHA no pudo tomar el lote',
  /** A failure that no exception names: the explanation. */
  faultText: 'El núcleo de PACHA respondió con un fallo. No se emitió ninguna asignación.',
  /** The core does not answer. */
  noCoreText: 'PACHA aún no responde. Espera unos segundos y vuelve a intentarlo.',
  /** The call never left the window. */
  notSentText: 'La ventana no pudo enviar la petición al núcleo de PACHA.',
  /** Nobody has signed in. */
  noPersonTitle: 'Falta saber quién eres',
  /** Nobody has signed in: the explanation. */
  noPersonText: 'PACHA necesita saber qué persona toma el lote antes de ofrecértelo.',
} as const;

/**
 * Writes E1: the unfinished assignment.
 *
 * @param left - The sequences left in it.
 * @param code - The batch's code.
 * @returns The text of frame 51:2738.
 */
export function openText(left: number | null, code: string | null): string {
  const what =
    left === null || code === null
      ? 'Tienes un lote de anotación sin terminar.'
      : `Te faltan ${sequencesLeft(left)} de ${code}.`;
  return `${what} Puedes tener un lote de anotación a la vez: termínalo o devuélvelo.`;
}

/**
 * Writes E2: nothing is left in the batch she chose.
 *
 * @param code - The batch's code.
 * @returns The banner's text, which covers a batch completed meanwhile and one that already has
 *   the people its consensus rule needs, since the core's refusal names both alike.
 */
export function nothingLeftText(code: string): BannerText {
  return plainBanner(
    `Ya no queda nada para ti en ${code}, o el lote ya tiene las personas que su regla de consenso necesita. Esta es la lista otra vez.`,
  );
}

/**
 * A banner above the list: a bold lead that names the batch, then the rest of the sentence, as
 * frames 728:99369, 908:120023 and 908:120510 set them. A banner with no lead is one sentence.
 */
export interface BannerText {
  /** The part that frames set in bold, or undefined for a banner of one sentence. */
  readonly lead: string | undefined;
  /** The rest of the banner, in regular weight when a lead comes first. */
  readonly rest: string;
}

/**
 * Gives a sentence the shape of a banner that has no lead.
 *
 * @param text - The whole sentence.
 * @returns The banner.
 */
export function plainBanner(text: string): BannerText {
  return { lead: undefined, rest: text };
}

/**
 * Writes E7: the batch left the offer.
 *
 * @param code - The batch's code.
 * @returns The banner of frame 730:100216, which says the batch left the offer. The frame also
 *   names the coordinator who acted; the core's refusal does not, so the text lists the causes
 *   that UC-01 E7.1 names.
 */
export function leftOfferText(code: string): BannerText {
  return {
    lead: `${code} ya no está en la oferta:`,
    rest: 'la coordinación lo borró, canceló o cambió, o lo está cambiando. Esta es la lista otra vez.',
  };
}

/** A piece of a sentence; the frames set the figures that are `strong` in bold. */
export interface Piece {
  readonly words: string;
  readonly strong?: boolean;
}

/** The figures of E5 as the dialog writes them, when some room is free above the floor. */
export interface ShortageWords {
  /** The batch's code. */
  readonly code: string;
  /** The size of the batch's media, such as «1,8 GB». */
  readonly needs: string;
  /** The free space of this computer, such as «3,0 GB». */
  readonly free: string;
  /** The room above the 2 GB that PACHA keeps free, such as «1,0 GB». */
  readonly above: string;
  /** How much of the media would not arrive, such as «0,8 GB». */
  readonly short: string;
}

/**
 * Writes E5 when some room is free above the floor and the batch still does not fit.
 *
 * @param figures - The batch's code and the figures of the room check.
 * @returns The sentences of frame 907:120709, in pieces, so the dialog sets three figures in bold.
 */
export function roomSmallerText({
  code,
  needs,
  free,
  above,
  short,
}: ShortageWords): readonly Piece[] {
  return [
    { words: `${code} necesita ` },
    { words: needs, strong: true },
    { words: ' y tu computadora tiene ' },
    { words: free, strong: true },
    { words: ' libres. PACHA guarda 2 GB libres, así que quedan ' },
    { words: above, strong: true },
    {
      words: ` y las fotos dejarían de llegar ${short} antes del final. Libera espacio o toma un lote más pequeño, de hasta ${above}.`,
    },
  ];
}

/**
 * Writes E5 when the room check after a refused take finds that the media now fit.
 *
 * @param code - The batch's code.
 * @returns The banner above the list, which has returned her to step 1.
 */
export function roomBackText(code: string): BannerText {
  return plainBanner(`Ya hay espacio para las fotos y videos de ${code}. Puedes tomarlo.`);
}

/**
 * Writes E5 when no room is free above the floor.
 *
 * @param needs - The media's size, such as «1,8 GB».
 * @param free - The disk's free space, such as «1,1 GB».
 * @returns The text of the dialog.
 */
export function roomNoneText(needs: string, free: string): string {
  return `Este lote necesita ${needs} y quedan ${free} libres. Libera espacio primero: con menos de 2 GB libres no llegan más fotos ni videos.`;
}

/** The figures of the disk that holds the local store, in words. */
export interface DiskWords {
  /** The disk's drive on Windows, such as «C:», or its mount point elsewhere, such as «/». */
  readonly name: string;
  /** The bytes in use, without their unit, such as «254,9». */
  readonly used: string;
  /** The disk's size, without its unit, such as «256». */
  readonly size: string;
  /** The free space with its unit, such as «1,1 GB». */
  readonly free: string;
}

/**
 * Writes the line under the bar of the disk (frame 51:2767).
 *
 * @param disk - The disk's name and figures.
 * @returns For example «Disco C: 254,9 de 256 GB usados · quedan 1,1 GB».
 */
export function diskLine({ name, used, size, free }: DiskWords): string {
  const titled = name.endsWith(':') ? name : `${name}:`;
  return `Disco ${titled} ${used} de ${size} GB usados · quedan ${free}`;
}

/**
 * Writes E8: another take came first.
 *
 * @param code - The batch's code.
 * @returns The banner of frame 908:120023: the batch already has its people, and the other take
 *   reached the cloud store first. The batch's code leads, as the frame sets it.
 */
export function anotherTakeText(code: string): BannerText {
  return {
    lead: `${code} ya tiene las personas que su regla de consenso necesita:`,
    rest: 'la toma de otra persona llegó antes a la nube. No se emitió ninguna asignación y no llegó ninguna foto a esta computadora. Esta es la lista otra vez.',
  };
}

/**
 * Writes E9: the take may or may not have counted.
 *
 * @param code - The batch's code.
 * @returns The banner of frame 908:120510. PACHA reads the cloud store again by itself, so the
 *   banner offers no button.
 */
export function waitingText(code: string): BannerText {
  return {
    lead: `Aún no sabemos si tu toma de ${code} contó.`,
    rest: 'Se cortó tu conexión. No te emitimos nada ni te enviamos fotos todavía. Cuando vuelva la conexión, PACHA lo revisa.',
  };
}

/** The title and the text that each failure of the core gets, for the page and for a banner. */
export const PROBLEM_TEXTS = {
  role: { title: EXCEPTIONS.roleTitle, text: EXCEPTIONS.roleText },
  cloud: { title: EXCEPTIONS.cloudTitle, text: EXCEPTIONS.cloudText },
  'no-core': { title: 'PACHA aún no responde', text: EXCEPTIONS.noCoreText },
  'not-sent': { title: 'La petición no salió de la ventana', text: EXCEPTIONS.notSentText },
  fault: { title: EXCEPTIONS.faultTitle, text: EXCEPTIONS.faultText },
} as const;

/**
 * The texts of the review variant (UC-01 V1): an expert chooses a review batch of doubtful fields.
 * Frame 237:16511 draws the page of her new assignment; no frame draws the list, so its words
 * follow the use case's V1.2 and the words of the annotation list above (CODING_RULES, section 3).
 */
export const REVIEW = {
  /** The title of the page. */
  title: 'Elige tu próximo lote de revisión',
  /** The name of the list of review batches, for a screen reader. */
  listName: 'Lotes de revisión que puedes tomar',
  /** The name of the detail pane, for a screen reader. */
  detailName: 'Detalle del lote de revisión',
  /** The label of the doubtful fields. */
  fields: 'Campos con duda',
  /** The label of the answers that the fields still need. */
  needs: 'Respuestas que faltan',
  /** The method of the count, in plain words (CODING_RULES, section 1, 28 October 2026). */
  needsMethod:
    'PACHA cuenta, campo por campo, las respuestas que la regla de consenso de tu organización aún pide antes de que el campo pase a Final.',
  /** E3 for an expert: the explanation (UC-01 E3). */
  noneText:
    'Ningún lote de revisión tiene un campo con duda que te quede, todos están llenos, o sus campos esperan en la lista de la coordinación como «necesita otro experto o un especialista». PACHA no emite ninguna asignación.',
  /** The button that starts the review, once a screen of UC-16 can start it (frame 237:16511). */
  start: 'Empezar a revisar',
  /** The line that says whose assignment it is, in the words of «Lote tomado». */
  owner: 'A tu nombre: la revisas tú y la emitiste tú.',
} as const;

/**
 * Writes the line under the title of the review list.
 *
 * @param total - How many review batches the expert can take.
 * @returns The sentence, in the singular for one batch.
 */
export function reviewSubtitle(total: number): string {
  const there =
    total === 1
      ? 'Hay 1 lote de revisión con campos con duda'
      : `Hay ${String(total)} lotes de revisión con campos con duda`;
  return `${there} que aún no respondiste. Puedes tener uno a la vez.`;
}

/**
 * Writes how many doubtful fields a review batch holds for the expert.
 *
 * @param count - The doubtful fields she has not answered.
 * @returns For example «62 campos con duda».
 */
export function doubtfulFields(count: number): string {
  return counted(count, 'campo con duda', 'campos con duda');
}

/**
 * Writes how many fields still need the same number of answers.
 *
 * @param fields - The fields of the group.
 * @param answers - The answers that each still needs.
 * @returns For example «40 campos piden 1 respuesta más», or «3 campos no piden más respuestas».
 */
export function needLine(fields: number, answers: number): string {
  if (answers === 0) {
    return fields === 1
      ? '1 campo no pide más respuestas'
      : `${String(fields)} campos no piden más respuestas`;
  }
  const who = fields === 1 ? '1 campo pide' : `${String(fields)} campos piden`;
  return `${who} ${counted(answers, 'respuesta', 'respuestas')} más`;
}

/**
 * Writes who holds a review batch, in a row.
 *
 * @param count - The people who hold it.
 * @returns «Nadie lo tiene aún», «Lo tiene 1 persona» or «Lo tienen 2 personas».
 */
export function holdersRow(count: number): string {
  if (count === 0) {
    return 'Nadie lo tiene aún';
  }
  return count === 1 ? 'Lo tiene 1 persona' : `Lo tienen ${String(count)} personas`;
}

/**
 * Writes the paragraph under the title of the new review assignment (frame 237:16511).
 *
 * @param fields - The doubtful fields that wait for her.
 * @returns The sentence of the frame, in the singular for one field.
 */
export function reviewTakenLead(fields: number): string {
  const wait =
    fields === 1 ? '1 campo con duda te espera' : `${String(fields)} campos con duda te esperan`;
  return `${wait}. Las fotos y videos de sus secuencias ya están llegando a esta computadora para que trabajes rápido.`;
}

/**
 * Writes E1 for an expert: the unfinished review assignment.
 *
 * @param code - The batch's code, or null when the core could not read it.
 * @returns The text of the dialog.
 */
export function openReviewText(code: string | null): string {
  const what =
    code === null
      ? 'Tienes un lote de revisión sin terminar.'
      : `Te espera el lote de revisión ${code}.`;
  return `${what} Puedes tener un lote de revisión a la vez: termínalo o devuélvelo.`;
}
