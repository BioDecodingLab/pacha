/**
 * The Spanish texts of the answer panel, in sentence case (CODING_RULES, section 3).
 *
 * The texts come from the Figma frames 46:841, 490:948 and 368:43721. The texts that the frames
 * lack, such as the panel while it reads the batch's fields, follow UC-02 step 3. A field's name
 * and a value's name never appear here: they come from list_fields_to_answer.
 */

type TrackKind = 'animal' | 'person' | 'vehicle';

const TRACK_WORDS: Readonly<Record<TrackKind, string>> = {
  animal: 'Animal',
  person: 'Persona',
  vehicle: 'Vehículo',
};

/** The taxonomic ranks of a species value, as the badges of frame 46:841 write them. */
export const RANK_WORDS = {
  species: 'especie',
  genus: 'género',
  family: 'familia',
  order: 'orden',
  class: 'clase',
} as const;

/** The texts of the panel. */
export const ANSWER_TEXTS = {
  panelLabel: 'Panel de anotación',
  tab: 'Etiquetar',
  loading: 'Buscando los campos de tu lote…',
  retry: 'Volver a intentarlo',
  readFailed: 'PACHA no pudo leer los campos de tu lote.',
  tracksTitle: 'Pistas de esta secuencia',
  tracksSubtitle: 'Una pista es un mismo animal a lo largo de las fotos y el video',
  tracksList: 'Pistas de la secuencia',
  trackName: (kind: TrackKind, number: number) => `${TRACK_WORDS[kind]} ${String(number)}`,
  kindName: (kind: TrackKind) => TRACK_WORDS[kind],
  noSpecies: 'sin especie',
  withDoubt: 'con duda',
  doubt: 'Duda',
  markAll: 'Marcar todas',
  markNone: 'Quitar todas',
  noTracks: 'Esta secuencia no tiene pistas.',
  selectionHint: 'Cada elección vale para todas las pistas que marcaste.',
  noSelection: 'Marca al menos una pista para responder.',
  peopleNotPublic:
    'Las fotos con personas quedan como no públicas: ningún paquete para publicar las lleva.',
  teamAtCamera:
    'Las del equipo en la cámara le sirven a la coordinadora para corregir la hora de la cámara.',
  noFieldsOfPeople: 'Una persona o un vehículo no lleva especie, sexo, edad ni comportamiento.',
  speciesDoneGroup: 'Especie resuelta',
  yourTitle: 'Tu respuesta',
  yourSubtitle: 'Lo que guardaría PACHA para esta secuencia',
  noSpeciesYet: 'Todavía no hay especie. Elige en la lista.',
  withoutSpecies: 'Sin especie',
  count: (field: string, count: number) => `${field} ${String(count)}, de las pistas`,
  countHint: (field: string) =>
    `${field} sale de las pistas: no lo escribes. Si es un grupo que no puedes marcar uno por uno, lo subes; nunca baja de las pistas.`,
  biggerGroup: 'Es un grupo más grande',
  backToTracks: 'Volver a contar las pistas',
  lowerCount: 'Bajar la cuenta',
  raiseCount: 'Subir la cuenta',
  raisedCount: (field: string, count: number) => `${field} ${String(count)}, más que las pistas`,
  raisedCountLabel: (field: string, species: string) => `${field} de ${species}`,
  answerLine: (field: string, text: string) => `${field}: ${text}`,
  notVisible: 'No se ve',
  speciesSubtitle: (count: string) => `Lista de la organización · ${count} valores`,
  searchLabel: 'Buscar en toda la lista',
  searchKey: '/',
  recent: 'Tus últimas respuestas',
  firstOfList: 'Los primeros de la lista',
  firstNote: 'La coordinación elige cuáles aparecen aquí primero; el resto se busca.',
  results: 'Resultados de la búsqueda',
  resultCount: (shown: string, total: string) => `${shown} de ${total} resultados`,
  noResults: 'Ningún valor coincide con tu búsqueda.',
  flagTitle: 'No sé qué animal es',
  flagHint: 'Marcas la especie con una duda; PACHA cuenta el animal por sus pistas',
  flagNote:
    'Tu duda dice «No lo sé». No es un voto: la especie pasa a la revisión de los expertos.',
  yourRank: (rank: string, scientificName: string | null) =>
    `${scientificName === null ? '' : `${scientificName} · `}${rank} · tu respuesta`,
  coarserLabel: 'Tu respuesta en un rango más alto que la especie',
  coarserNote:
    'Tu respuesta es de un rango más alto que la especie. Cuenta como voto en ese rango y en los de arriba. Donde el lote pide la especie, PACHA la envía por sí sola a los expertos con la duda «No lo sé»: tú no tienes que marcarla.',
  rankHint:
    'Busca por nombre común o científico, en cualquier rango. Si no estás segura de la especie, elige un género, una familia o un orden: tu respuesta llega solo hasta ese rango.',
  fieldsTitle: 'Lo que pide el lote',
  notVisibleNote: '«No se ve» es una respuesta que cuenta. Una duda manda el campo a un experto.',
  severalNote: 'Marca todo lo que veas. Lo que no marques cuenta como no visto.',
  mixed: 'Las pistas que marcaste tienen respuestas distintas.',
  done: 'Listo',
  doneNote: 'Este campo ya está resuelto: PACHA no te lo pregunta.',
  numberRange: (lowest: string, highest: string) => `Entre ${lowest} y ${highest}`,
  notBuilt: 'Esta parte de PACHA todavía no está construida.',
} as const;
