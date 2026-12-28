/**
 * The Spanish texts of escalating a field and of answering an escalated field (UC-19 and UC-16
 * flow V9, CODING_RULES section 3).
 */
import type { components } from '../../../shared/api/schema.ts';

type Schemas = components['schemas'];

type RefusalReason = Schemas['RefusalReason'];
type HoldingLostReason = Schemas['HoldingLostReason'];
type WaitsFor = Schemas['WaitsFor'];
type Role = Schemas['Role'];

export const ESCALATE_TEXTS = {
  open: 'Escalar a otra experta',
  chip: 'Escalar',
  title: 'Escalar a otra experta',
  description:
    'El campo aparecerá en el trabajo de la persona que elijas, antes de sus otras dudas. Cuéntale qué necesitas.',
  holder: 'Para quién',
  holderPlaceholder: 'Elige una persona',
  nobody: 'A nadie',
  nobodyHint:
    'Si eliges «A nadie», el campo vuelve a la cola de revisión, o espera a otra experta si no hay ninguna.',
  // Nobody can take the field by name, so no other expert can answer it either: escalated to
  // nobody, it goes to the coordinators' list (UC-19 E2 and V4, D-941). Her own answer is offered
  // only for a field that she has not answered, since a saved one is locked (UC-16 V12). The
  // dialog knows that of the field on screen alone, so the words for several fields carry the
  // condition themselves.
  noCandidate: (fields: number, answered: boolean): string => {
    if (fields > 1) {
      return 'Ninguna otra experta ni especialista puede recibir estos campos por nombre. Si los escalas a nadie, quedan en la lista de la coordinación como «necesita otro experto o un especialista». También puedes responder tú los que aún no hayas respondido.';
    }
    const listed =
      'Ninguna otra experta ni especialista puede recibir este campo por nombre. Si lo escalas a nadie, queda en la lista de la coordinación como «necesita otro experto o un especialista».';
    return answered ? listed : `${listed} También puedes responderlo tú.`;
  },
  message: 'Mensaje',
  messageHint:
    'Tu duda queda como mensaje de la conversación del campo. Si ya respondiste el campo, tu respuesta queda como está y cuenta.',
  others: (count: number): string =>
    count === 1
      ? 'Escalar también el otro campo con duda de esta secuencia'
      : `Escalar también los otros ${String(count)} campos con duda de esta secuencia`,
  reading: 'Leyendo quién puede recibir el campo…',
  cancel: 'Cancelar',
  send: 'Escalar',
  sending: 'Escalando…',
  retry: 'Reintentar',
  offline:
    'Escalar necesita conexión con la nube. No se guardó nada, ni tu duda; el campo sigue contigo.',
  failed: 'PACHA no pudo escalar y no guardó nada.',
  refusalsUnread: 'PACHA no pudo leer si esa persona puede recibir lo que escalas.',
  done: 'Entendido',
  doneTitle: 'Escalado',
  doneText: 'Así quedó cada campo.',
  doneUnread: 'PACHA guardó tu escalamiento, pero no pudo leer dónde quedó cada campo.',
  lostTitle: 'Ya no tienes este campo',
  lostText: 'PACHA no guardó nada, ni tu duda.',
  // The history names who assigned the field, which after a replacement is the coordinator
  // (UC-19 E10), so the warning says «asignó» and never «escaló».
  senderTitle: 'Volvería a quien te lo asignó',
  senderText: (name: string, fields: readonly string[]): string =>
    `${name} te asignó ${new Intl.ListFormat('es').format(fields)}. Si sigues, ${fields.length === 1 ? 'vuelve' : 'vuelven'} a su trabajo.`,
  // The name of a field inside a sentence, for a field whose name the core gave or did not give.
  fieldLabel: (name: string | undefined): string =>
    name === undefined ? 'este campo' : `«${name}»`,
  historyOf: (field: string): string => `Historia de ${field}`,
  historyLine: (from: string, to: string, day: string): string => `${from} → ${to} · ${day}`,
  chooseAnother: 'Elegir a otra persona',
  sendAnyway: 'Escalar de todos modos',
} as const;

export const ROLE_WORDS: Readonly<Record<Role, string>> = {
  annotator: 'anotadora',
  expert: 'experta',
  specialist: 'especialista invitada',
  coordinator: 'coordinadora',
  'ML practitioner': 'especialista en modelos',
};

/** Why a person cannot receive a field, as the middle of a sentence. */
export const REFUSAL_WORDS: Readonly<Record<RefusalReason, (name: string) => string>> = {
  PersonInactive: (name) => `${name} no está activa`,
  RoleMissing: (name) => `${name} no tiene el rol que hace falta`,
  AccessEnded: (name) => `el acceso de ${name} terminó`,
  FieldNotVisible: (name) => `${name} no puede ver este campo`,
  AlreadyHoldsBatch: (name) => `${name} ya lo tiene en un lote`,
  NothingLeftToAnswer: () => 'el campo ya no espera respuesta',
  RuleNeedsNoMorePeople: () => 'la regla ya no necesita a nadie más',
  AlreadyAnswered: (name) => `${name} ya lo respondió`,
  AlreadyFlagged: (name) => `${name} ya lo marcó con duda`,
};

export const REFUSAL_TEXTS = {
  one: (why: string): string => `No puede recibirlo: ${why}. Elige a otra persona.`,
  can: (names: string): string => `Pueden recibirlo: ${names}.`,
  stays: (field: string, why: string): string =>
    `${field}: no se escala, porque ${why}. Sigue contigo.`,
} as const;

export const OUTCOME_WORDS: Readonly<
  Record<WaitsFor, (field: string, holder: string | null) => string>
> = {
  NamedPerson: (field, holder) =>
    `${field}: espera en el trabajo de ${holder ?? 'la persona elegida'}, antes de sus otras dudas.`,
  NextReviewBatch: (field) =>
    `${field}: vuelve a la cola de revisión, para el próximo lote de la coordinación.`,
  CoordinatorsList: (field) =>
    `${field}: queda en la lista de la coordinación como «necesita otro experto o un especialista».`,
};

export const LOST_WORDS: Readonly<Record<HoldingLostReason, string>> = {
  Replaced: 'la coordinación te reemplazó',
  AssignmentCancelled: 'la coordinación canceló tu asignación',
  BatchCancelled: 'la coordinación canceló el lote',
  HandedBack: 'la asignación se devolvió',
  FieldBecameFinal: 'el campo ya es Final',
  DoubtDiscarded: 'la duda se descartó',
  EscalatedFromAnotherComputer: 'lo escalaste desde otra computadora',
};

export const LOST_TEXTS = {
  why: (reason: string): string => `Motivo: ${reason}.`,
  holder: (name: string): string => `Ahora lo tiene ${name}.`,
} as const;

export const FIELD_WORD = 'El campo';

export const SPECIALIST_TEXTS = {
  // A coordinator who replaces the person named issues the new assignment (UC-19 E10), so the
  // words hold for her as for the expert who escalated.
  from: (name: string): string => `${name} te asignó este campo.`,
  originUnread: 'PACHA no pudo leer los datos de tu asignación, como el tiempo límite.',
  limit: (day: string): string => `Tiempo límite: ${day}.`,
  unread:
    'PACHA todavía no puede darle a una especialista el nombre ni los valores del campo. Puedes responder «Tampoco sé» o devolver el campo.',
  // A field of her review batch has no «Devolver el campo», so the sentence does not offer it.
  unreadInBatch:
    'PACHA todavía no puede darle a una especialista el nombre ni los valores del campo. Puedes responder «Tampoco sé».',
  saved: 'Tu respuesta quedó guardada.',
  pager: (position: number, total: number): string =>
    `Escalada ${String(position)} de ${String(total)}`,
} as const;

export const GIVE_BACK_TEXTS = {
  title: 'Devolver el campo',
  reason: 'Motivo',
  note: 'El campo vuelve a la cola de revisión. Tu respuesta no cuenta como voto.',
  act: 'Devolver el campo',
  needsConnection: 'Necesita conexión',
  offline:
    'Devolver el campo necesita conexión con la nube. No se guardó nada; el campo sigue contigo.',
  failed: 'PACHA no pudo devolver el campo.',
  lost: 'Ya no tienes este campo, así que no se devolvió nada.',
} as const;

// The words of a notice keep the reason that a person wrote, when the record carries one.
function quoted(lead: string, reason: string | null, tail: string): string {
  return reason === null ? `${lead}.${tail}` : `${lead}: «${reason}».${tail}`;
}

export const ESCALATION_NOTICES = {
  timeLimit: 'Se acabó el tiempo límite de un campo escalado. Volvió a la cola de revisión.',
  batchTimeLimit: 'Se acabó el tiempo límite de un lote de revisión. El lote se devolvió.',
  assigned: (reason: string | null): string =>
    quoted('La coordinación te asignó un campo escalado', reason, ' Espera en tu trabajo.'),
  completed: 'Una asignación se completó. No queda nada que responder en ella.',
  replaced: (reason: string | null): string =>
    quoted('La coordinación reemplazó a la persona de una asignación', reason, ''),
  // The row cannot tell a batch of sequences from escalated fields, so it names no destination
  // of the work (UC-07 V2 and UC-19 E10).
  cancelled: (reason: string | null): string =>
    quoted('La coordinación canceló una asignación', reason, ''),
  givenBack: (reason: string | null): string =>
    quoted('Devolvieron un campo que escalaste', reason, ' Volvió a la cola de revisión.'),
} as const;
