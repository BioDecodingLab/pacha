/**
 * The Spanish texts of the boxes, the tracks and the timeline (UC-02 V1, V7, V9, V13, V14 and
 * V17; Figma frames 47:157 to 47:3368 and 292:39204 to 292:40690).
 */

/** The texts of the tools, the timeline, the band and the tab «Pistas y cajas». */
export const TRACK_TEXTS = {
  select: 'Seleccionar',
  draw: 'Dibujar caja',
  pan: 'Mover la vista',
  undo: 'Deshacer',
  redo: 'Rehacer',
  toolsGroup: 'Cajas y pistas',
  confirm: 'Confirmar caja',
  gone: 'Ya no se ve',
  split: 'Dividir',
  join: 'Unir animales',
  joinTwo: 'Unir estos 2 animales',
  behaviour: 'Comportamiento',
  markStart: 'Tramo: inicio',
  markEnd: 'Tramo: fin',
  fill: 'Rellenar tramo',
  fillShort: 'Rellenar',
  move: 'Mover a…',
  remove: 'Borrar caja',
  removeShort: 'Borrar',
  newAnimal: 'Animal nuevo',
  boxBar: (name: string): string => `Actos de la caja de ${name}`,
  boxAnimal: (name: string): string => `${name}: mover esta caja a otro animal`,
  closeStretch: 'Quitar el tramo',
  position: 'Posición en la secuencia',
  timeline: 'Línea de tiempo',
  timelineZoom: 'Zoom de la línea de tiempo',
  timelineZoomOut: 'Reducir la línea de tiempo',
  timelineZoomIn: 'Ampliar la línea de tiempo',
  timelineFit: 'Ver la línea de tiempo entera',
  noneMarked: 'Marca un animal con su casilla para ir a sus cajas.',
  stillPreparing: 'PACHA todavía prepara la secuencia. Podrás cambiar sus cajas cuando termine.',
  detectorStays: 'PACHA todavía no puede cambiar las cajas del detector. No se cambió nada.',
  oneImageOnly: 'Tramo de una sola imagen: «Mover a…» envía su caja a otro animal.',
  nothingBetween: 'Entre esas dos cajas no hay cuadros que rellenar.',
  fillKey: 'L lo rellena.',
  drawHint:
    'Arrastra desde una esquina hasta la opuesta. Shift mantiene la proporción; Esc cancela.',
  draftSize: (width: number, height: number): string => `${String(width)} × ${String(height)} px`,
  removeAnimal: 'Quitar el animal',
  marked: 'Tramo marcado',
  stretchReminder: 'Varias cajas malas seguidas se marcan como un tramo y se rellenan de una vez.',
  goneBetween: (first: string, last: string): string => `ya no se ve ${first}–${last}`,
  spanStart: (value: string, name: string): string => `Inicio de «${value}» en ${name}`,
  spanEnd: (value: string, name: string): string => `Fin de «${value}» en ${name}`,
  // Each tool says what it does beside its button (UC-02 step 2, D-435).
  tips: {
    select: 'Elige una caja para moverla o ajustarla.',
    draw: 'Dibuja la caja de un animal.',
    pan: 'Arrastra la foto acercada.',
    undo: 'Deshace tu último cambio.',
    redo: 'Rehace el cambio que deshiciste.',
    confirm: 'Deja como tuya la caja o la sugerencia de los animales marcados.',
    gone: 'El animal salió: borra sus cajas desde aquí hasta el próximo hueco.',
    split: 'Desde este cuadro, o en el tramo marcado, es otro animal.',
    join: 'Une enteros los dos animales marcados.',
    behaviour: 'Dice qué hace el animal en el tramo marcado o en toda la pista.',
    markStart: 'El tramo empieza en este cuadro.',
    markEnd: 'El tramo termina en este cuadro.',
    fill: 'PACHA rehace las cajas entre los dos extremos del tramo.',
    move: 'Pasa el tramo marcado a otro animal.',
    remove: 'Borra la caja de este cuadro o las del tramo marcado.',
  },
  stretch: (animal: string, first: string, last: string, seconds: string): string =>
    `Tramo de ${animal}: ${first} → ${last} · ${seconds} s`,
  oneImage: (animal: string, frame: string): string =>
    `Tramo de ${animal}: solo ${frame} · una imagen`,
  photo: (number: number): string => `foto ${String(number)}`,
  photoShort: (number: number): string => `F${String(number)}`,
  seconds: (number: number): string => `${String(number)}s`,
  clipAt: (milliseconds: number): string => {
    const tenths = Math.round(milliseconds / 100);
    const minutes = Math.floor(tenths / 600);
    const rest = (tenths % 600) / 10;
    return `${String(minutes)}:${rest.toFixed(1).padStart(4, '0').replace('.', ',')}`;
  },
  seen: (name: string): string => `Ver las cajas de ${name}`,
  // The panel has a checkbox of each animal by its name, so this one says which track it marks.
  mark: (number: number): string => `Marcar la pista ${String(number)}`,
  drawYours: 'Dibuja tu caja',
  blindBatch: 'lote ciego',
  behaviourRow: 'Comportamiento',
  legend: {
    placed: 'caja colocada por ti',
    detector: 'caja del detector',
    filled: 'tramo rellenado por PACHA',
    suggestion: 'sugerencia: no se guarda',
    gone: 'ya no se ve',
  },
  following: (name: string, percent: number): string =>
    `EdgeTAM sigue a ${name} · ${String(percent)}\u00a0%`,
  boxLabel: (name: string, x: number, y: number, width: number, height: number): string =>
    `Caja de ${name}: x ${String(x)}, y ${String(y)}, ancho ${String(width)}, alto ${String(height)}`,
  suggestionLabel: (name: string): string => `Sugerencia para ${name}, sin guardar`,
  draftLabel: 'Caja nueva: flechas para moverla, Enter para colocarla, Esc para cancelar',
  blindNotice:
    'Lote a ciegas: el modelo no propone nada aquí. Dibuja cada animal y elige su especie; ' +
    'PACHA lo sigue desde tu caja.',
  tabs: 'Panel de la secuencia',
  labelTab: 'Etiquetar',
  tracksTab: 'Pistas y cajas',
  tracksTitle: 'Pistas de esta secuencia',
  tracksHint: 'Una pista es un mismo animal a lo largo de las fotos y el video',
  boxCount: (boxes: number, mine: number): string =>
    `${String(boxes)} ${boxes === 1 ? 'caja' : 'cajas'} · ${String(mine)} ${mine === 1 ? 'tuya' : 'tuyas'}`,
  boxTitle: 'Caja en este cuadro',
  noBox: 'El animal marcado no tiene caja en este cuadro.',
  origin: {
    PlacedByPerson: 'colocada por ti',
    ProposedByDetector: 'del detector',
    FilledByPacha: 'rellenada por PACHA',
  },
  x: 'X',
  y: 'Y',
  width: 'Ancho',
  height: 'Alto',
  boxHint:
    'Arrastra un borde o una esquina para ajustar. Flechas: mover 1 px; Shift + flechas: 10 px.',
  method:
    'PACHA rellena con EdgeTAM, que sigue al animal entre tus cajas. Mientras trabaja ves una ' +
    'curva suave por tus cajas.',
  did: {
    drew: (name: string, frame: string): string =>
      `Dibujaste la caja de ${name} en ${frame}. PACHA lo sigue desde tu caja.`,
    moved: (name: string, frame: string): string =>
      `Moviste la caja de ${name} en ${frame}: ahora es tuya.`,
    confirmed: (name: string, frame: string): string =>
      `Confirmaste la caja de ${name} en ${frame}: ahora es tuya.`,
    confirmedAll: (boxes: number, frame: string): string =>
      `Confirmaste ${String(boxes)} cajas en ${frame}: ahora son tuyas.`,
    gone: (name: string, frame: string): string =>
      `${name} ya no se ve desde ${frame}. PACHA no sugiere cajas en ese hueco.`,
    split: (frame: string): string =>
      `Dividiste la pista en ${frame}: desde aquí es otro animal. Elige su especie.`,
    splitStretch: 'El tramo es ahora un animal nuevo. Elige su especie.',
    gave: (name: string): string => `El tramo es ahora de ${name}.`,
    splitBox: 'La caja es ahora de un animal nuevo. Elige su especie.',
    gaveBox: (name: string): string => `La caja es ahora de ${name}.`,
    joined: (first: string, second: string): string => `Uniste ${second} con ${first}.`,
    filling: 'PACHA rellena el tramo: primero ves una curva entre tus cajas.',
    removedFrame: (name: string, frame: string): string =>
      `Borraste la caja de ${name} en ${frame}.`,
    removedStretch: (name: string): string => `Borraste las cajas del tramo de ${name}.`,
    removedAnimal: (name: string): string => `Quitaste ${name} con sus cajas.`,
    marked: (first: string, last: string): string => `Tramo marcado: de ${first} a ${last}.`,
    behaviour: (value: string, name: string): string => `Marcaste «${value}» en ${name}.`,
    movedBehaviour: (name: string): string => `Cambiaste el tramo de comportamiento de ${name}.`,
    undone: 'Deshiciste el último cambio.',
    redone: 'Rehiciste el cambio.',
  },
  shortcuts: {
    keys: {
      arrows: '← · →',
      longArrows: 'Shift + ← · →',
      placed: 'Alt + ← · →',
      ends: 'Inicio · Fin',
      remove: 'Supr',
      removeAnimal: 'Shift + Supr',
      history: 'Ctrl + Z · Y',
    },
    tools: 'Seleccionar, dibujar caja',
    pan: 'Mover la vista con la foto acercada',
    fit: 'Ver la foto entera',
    escape: 'Quitar el resaltado y el tramo',
    arrows: 'Un cuadro o una foto atrás o adelante',
    longArrows: 'Un salto, del largo que dice «Salto»',
    placed: 'Ir a la caja anterior o siguiente, tuya o del detector',
    ends: 'Ir al principio o al final',
    marks: 'Tramo: inicio y fin, en el cuadro que ves',
    confirm: 'Colocar la sugerencia o confirmar la caja',
    gone: 'Ya no se ve desde aquí',
    remove: 'Borrar la caja de este cuadro o el tramo marcado',
    removeAnimal: 'Quitar el animal entero',
    fill: 'Rellenar el tramo marcado: una curva entre sus extremos y luego las cajas',
    split: 'Dividir la pista desde este cuadro, o hacer del tramo marcado un animal nuevo',
    join: 'Unir enteros los dos animales marcados con su casilla',
    behaviour: 'Comportamiento del animal marcado: del tramo marcado o de toda la pista',
    history: 'Deshacer, rehacer',
  },
  failed: 'No se guardó el cambio.',
  partlySaved: 'Solo se guardó una parte del cambio.',
  savedUnread: 'El cambio se guardó, pero PACHA no pudo leer las pistas.',
  refused: {
    AssignmentNoLongerOpen: 'Tu asignación de este lote ya no está abierta.',
    SequenceNoLongerInBatch: 'La coordinación sacó esta secuencia de tu lote.',
    FrameAlreadyBoxed: 'Ese animal ya tiene una caja en uno de esos cuadros.',
  },
  sharedFrames: (receiver: string, frames: string): string =>
    `${receiver} ya tiene una caja en ${frames}. Un animal tiene una sola caja por cuadro.`,
  needsEnds: 'Para rellenar, el tramo necesita una caja en su primer y en su último cuadro.',
} as const;
