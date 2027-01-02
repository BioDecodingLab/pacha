/**
 * The screen texts of the catalogue of individuals, in Spanish (UC-49). Words come from the
 * ubiquitous language, and the flank names are the frames' own.
 */

import type { components } from '../../../shared/api/schema.ts';

/** The sides of an animal that a reference photo shows. */
export type Flank = components['schemas']['Flank'];

/** The state of the individual that holds a code. */
export type IndividualState = components['schemas']['IndividualState'];

/** The two flanks, left first, as every frame draws them. */
export const FLANKS: readonly Flank[] = ['left', 'right'];

export const FLANK_LABELS: Readonly<Record<Flank, string>> = {
  left: 'Lado izquierdo',
  right: 'Lado derecho',
};

const count = (amount: number, one: string, many: string): string =>
  `${String(amount)} ${amount === 1 ? one : many}`;

// What get_code_proposal says of the individual that holds a taken code (UC-49 E1).
const CODE_HOLDERS: Readonly<Record<IndividualState, string>> = {
  Proposed: 'ya es de un individuo propuesto',
  Confirmed: 'ya es de un individuo del catálogo',
  Merged: 'fue de un individuo que se unió con otro y no se vuelve a dar',
  Deleted: 'fue de un individuo borrado y no se vuelve a dar',
};

export const TEXTS = {
  title: 'Catálogo de individuos',
  lead: 'Por especie: cada individuo con su código, sus características, su mejor foto de referencia y sus avistamientos.',
  expertOnly: 'El catálogo de individuos lo llevan las personas expertas.',
  loading: 'Leyendo el catálogo…',
  create: 'Nuevo individuo',
  filter: 'Filtrar por características',
  noSpecies: 'La organización aún no identifica ninguna especie por individuo.',
  toSpeciesList: 'Ir a la lista de especies',
  noneMatch: 'Ningún individuo tiene esas características.',
  emptySpecies: 'Aún no hay individuos de esta especie.',
  groupTitle: (name: string, amount: number): string =>
    `${name} · ${count(amount, 'individuo', 'individuos')}`,
  sightingCount: (amount: number): string =>
    amount === 0 ? 'Sin avistamientos' : count(amount, 'avistamiento', 'avistamientos'),
  noPhoto: 'Sin foto',
  back: 'Volver al catálogo',
  version: (species: string, version: number): string =>
    `${species === '' ? 'Versión' : `${species} · versión`} ${String(version)}. Cada cambio queda como una versión nueva y las anteriores se conservan.`,
  photos: 'Fotos de referencia',
  inList: 'Se muestra en la lista',
  noFlankPhoto: 'No hay foto de este lado.',
  lostFlank: (flank: Flank): string =>
    `El ${FLANK_LABELS[flank].toLowerCase()} ya no tiene foto de referencia que puedas abrir. Puedes añadir una al actualizar el individuo.`,
  notInList: 'Toca «Editar» para cambiarla o elegirla para la lista.',
  erasedEveryVersion: 'El registro «borrado» se muestra en cada versión que tiene este archivo.',
  photosNote: 'PACHA guarda las fotos sin sus metadatos, ni la posición GPS.',
  showsPerson:
    'No pública: muestra una persona. Elige otra foto o pide a una coordinadora que la envíe a «Papelera».',
  marks: 'Características y marcas',
  noCharacteristics: 'Sin características.',
  description: 'Descripción',
  noDescription: 'Sin descripción.',
  versions: 'Versiones',
  currentVersion: (version: number): string => `Versión ${String(version)} · la actual`,
  olderVersions: 'Las versiones anteriores se conservan.',
  sightings: (amount: number): string => `Avistamientos · ${String(amount)}`,
  sightingsNone: 'Aún no hay avistamientos.',
  sightingsNote:
    'Cada lugar se muestra con su estación y su franja de altura de 500 m. El nombre de la localidad, el hábitat y las coordenadas quedan en la carpeta de las coordinadoras.',
  mediaCount: (amount: number): string => count(amount, 'archivo', 'archivos'),
  showMedia: (station: string, when: string): string => `Ver los archivos de ${station}, ${when}`,
  notHere: 'Sus medios no están en esta computadora. Llegan cuando vuelva la conexión.',
  retry: 'Volver a intentar',
  pending: (amount: number, code: string): string =>
    amount === 1
      ? `1 secuencia tiene una respuesta que nombra a «${code}» y su campo aún no es Final. PACHA no dice cuál: ese campo se responde a ciegas.`
      : `${String(amount)} secuencias tienen respuestas que nombran a «${code}» y su campo aún no es Final. PACHA no dice cuáles: esos campos se responden a ciegas.`,
  edit: 'Editar',
  delete: 'Borrar el individuo',
  mediumOf: (code: string): string => `Foto de referencia de ${code}`,
  sightingMedium: (station: string, when: string): string => `Archivo de ${station}, ${when}`,
  marksOfFile: {
    erased: 'borrado',
    'in the recycle bin': 'En «Papelera»',
    retained: 'Retenido',
    lost: 'Perdida',
    unreadable: 'No se puede leer',
  },
  // What a person without the coordinator's role reads under a mark.
  markNotes: {
    'in the recycle bin': 'Solo una coordinadora lo ve mientras espera ahí, 30 días.',
    retained: 'Las coordinadoras lo retienen; solo una coordinadora puede abrirlo.',
  },
  // What a coordinator reads under a file that the others cannot open.
  keptAside: {
    'in the recycle bin':
      'En «Papelera»: solo las coordinadoras lo ven mientras espera ahí, 30 días.',
    retained: 'Retenido: solo las coordinadoras pueden abrirlo.',
  },
  eraseReason: (reason: string): string => `Motivo de la coordinadora: ${reason}`,
  opening: 'Abriendo la foto…',
  unopened: 'No se puede mostrar la foto.',
  // The dialogs.
  newTitle: 'Nuevo individuo',
  newLead:
    'Da su especie, su código, sus características, una descripción de sus marcas y una foto de referencia de cada flanco que tengas.',
  editTitle: (code: string): string => `Editar ${code}`,
  editLead: 'Cada cambio queda como una versión nueva y las anteriores se conservan.',
  species: 'Especie',
  speciesAndCode: 'Elige la especie y escribe el código.',
  speciesHint: 'Solo las especies que la organización identifica por individuo.',
  code: 'Código',
  codeHint: 'PACHA propone el siguiente código que nunca se usó.',
  codeTaken: (code: string, holder: IndividualState): string =>
    `El código «${code}» ${CODE_HOLDERS[holder]}.`,
  takeCode: (code: string): string => `Usar «${code}»`,
  characteristics: 'Características',
  chooseSpecies: 'Elige una especie para ver su lista.',
  listNote:
    'La lista es de la especie: la llevan los expertos y cada cambio queda firmado por quien lo hizo.',
  emptyList: 'La lista de esta especie está vacía.',
  addCharacteristic: 'Añadir una característica',
  newWording: 'Nueva característica',
  add: 'Añadir',
  correctList: 'Corregir la lista',
  correct: (wording: string): string => `Corregir «${wording}»`,
  wordingOf: (wording: string): string => `Nueva redacción de «${wording}»`,
  saveWording: 'Guardar la redacción',
  alreadyListed: (wording: string): string => `«${wording}» ya está en la lista.`,
  marksDescription: 'Descripción de sus marcas',
  chooseFile: (flank: Flank): string => `Elegir archivo del ${FLANK_LABELS[flank].toLowerCase()}`,
  chooseOther: (flank: Flank): string =>
    `Elegir otro archivo del ${FLANK_LABELS[flank].toLowerCase()}`,
  keepPrevious: (flank: Flank): string =>
    `Conservar también las fotos anteriores del ${FLANK_LABELS[flank].toLowerCase()}`,
  showInList: (flank: Flank, place: number, total: number): string =>
    `Mostrar en la lista la foto ${total === 1 ? '' : `${String(place)} `}del ${FLANK_LABELS[flank].toLowerCase()}`,
  unreadableFile: 'No se puede leer como imagen. No se guardó nada de este archivo.',
  chooseAnother: 'Elegir otro archivo',
  readingPhoto: 'Leyendo la foto…',
  noPreview: 'Sin vista previa',
  readingList: 'Leyendo la lista…',
  detectorNote:
    'PACHA guarda las fotos sin sus metadatos, ni la posición GPS. Al guardar, el detector revisa cada foto: si muestra una persona, la foto queda no pública y te lo decimos.',
  cancel: 'Cancelar',
  save: 'Guardar',
  understood: 'Entendido',
  refusedTitle: (code: string): string => `«${code}» no se puede borrar`,
  refusedBody: (sightings: number, answers: number): string =>
    `Lo nombran ${count(sightings, 'avistamiento', 'avistamientos')} y ${count(answers, 'respuesta que aún cuenta', 'respuestas que aún cuentan')}. Puedes unirlo con otro individuo.`,
  confirmTitle: (code: string): string => `¿Borrar «${code}»?`,
  confirmBody:
    'El individuo sale de la lista. Su registro se conserva y su código no se vuelve a dar.',
  confirmDelete: 'Borrar',
  created: (code: string): string => `«${code}» quedó guardado.`,
  saved: (code: string): string => `«${code}» quedó guardado como una versión nueva.`,
  removed: (code: string, corrected: boolean): string =>
    corrected
      ? `«${code}» se quitó del catálogo. La especie de su avistamiento se corrigió.`
      : `«${code}» se quitó del catálogo.`,
  changedMeanwhile: (code: string): string =>
    `Otra persona cambió «${code}». PACHA lo muestra como está ahora. Haz tu cambio otra vez.`,
  goneMeanwhile: (code: string): string =>
    `Otra persona ya borró o unió «${code}». El catálogo se muestra como está ahora.`,
} as const;

export const FAILURE_TEXTS = {
  noCore: 'No hay respuesta de PACHA. Vuelve a intentar.',
  notSent: 'PACHA no envió el pedido. Vuelve a intentar.',
  role: 'Solo una persona experta puede hacer esto.',
  unknown: 'Eso ya no está en el catálogo.',
  notBuilt: 'Esta parte de PACHA todavía no está construida.',
  unavailable: 'PACHA no puede hacerlo ahora. Vuelve a intentar.',
  fault: 'Algo falló en PACHA. Vuelve a intentar.',
  unreadable: (file: string) => `«${file}» no se puede leer como imagen. No se guardó nada.`,
} as const;
