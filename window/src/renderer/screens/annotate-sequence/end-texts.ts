/**
 * The Spanish texts of the end of a batch, in sentence case (CODING_RULES, section 3).
 *
 * The texts come from the Figma frames 183:17881 and 512:91681. The texts that the frames lack,
 * such as the question while it cannot read her counts or an end that the cloud store refuses,
 * follow UC-02 V12 and its exceptions.
 */

import { countLabel } from '../import-card/format.ts';

function sequencesOf(size: number | null): string {
  if (size === null) {
    return 'todas las secuencias';
  }
  return size === 1 ? 'la secuencia' : `las ${countLabel(size)} secuencias`;
}

/** The texts of the question «¿Quieres terminar el lote?» and of «Lote terminado». */
export const END_TEXTS = {
  /** The button of the canvas that asks the question again. */
  askAgain: 'Terminar el lote',
  question: '¿Quieres terminar el lote?',
  hint: 'Revisa los conteos. Hasta que lo termines puedes volver a tus respuestas.',
  countsLabel: 'Tus conteos',
  answered: (count: number) => (count === 1 ? 'respondida' : 'respondidas'),
  flagged: 'con duda',
  blank: (count: number) => (count === 1 ? 'vacía' : 'vacías'),
  /** Her answers and the batch: «Respondiste las 40 secuencias del lote KUY26-0516-5b02.» */
  summary: (size: number | null, code: string | null) =>
    `Respondiste ${sequencesOf(size)} ${code === null ? 'de tu lote' : `del lote ${code}`}.`,
  consequence:
    'Después de terminar ya no puedes cambiar estas respuestas, y las fotos y videos del lote salen de tu computadora; la nube los guarda. Enter no termina el lote.',
  end: 'Terminar el lote',
  review: 'Revisar mis respuestas',
  retry: 'Volver a intentarlo',
  readFailed: 'PACHA no pudo contar tus respuestas.',
  ended: '¡Terminaste tu lote!',
  completed: (code: string | null) =>
    code === null
      ? 'Tu asignación quedó Completada.'
      : `Tu asignación de ${code} quedó Completada.`,
  doubtsWithExperts: (count: number) =>
    count === 1
      ? 'Tu duda ya está con los expertos.'
      : `Tus ${countLabel(count)} dudas ya están con los expertos.`,
  freed: (size: string) =>
    `PACHA liberó ${size} de tu computadora; la nube guarda las fotos y videos.`,
  nothingToFree: 'Este lote no tenía fotos ni videos en tu computadora; la nube los guarda.',
  takeAnother: 'Tomar otro lote',
  home: 'Volver al inicio',
  /** The cloud store does not answer: UC-02 V12 step 3 and D-370. */
  needsConnection:
    'Terminar el lote necesita conexión. PACHA no terminó nada y tu asignación sigue abierta.',
  /** The cloud store refuses this computer's writes or is full. */
  cloudRefuses:
    'La nube no recibe ahora lo que escribe esta computadora. PACHA no terminó nada y tu asignación sigue abierta.',
  notEnded: 'No se terminó el lote.',
  fault: 'PACHA encontró un error al terminar el lote.',
} as const;
