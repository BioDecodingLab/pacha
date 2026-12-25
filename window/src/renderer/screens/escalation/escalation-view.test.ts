import { describe, expect, it } from 'vitest';

import type { components } from '../../../shared/api/schema.ts';
import {
  escalationNotice,
  holderOptions,
  lostLines,
  outcomeLines,
  refusalLines,
  senderOf,
} from './escalation-view.ts';
import { noticeTitle } from '../background-work/notice-view.ts';
import { CANDIDATES, HENRIK } from './fixtures.ts';
import { ESCALATE_TEXTS } from './texts.ts';

type Schemas = components['schemas'];

const NAMES: Readonly<Record<string, string>> = { a: 'Especie', b: 'Cuántos' };
const nameOf = (field: string): string | undefined => NAMES[field];

function escalation(from: string, at: string, holder = 'Greta'): Schemas['EscalationRecord'] {
  return {
    assigned_by: from,
    holder,
    escalated_at: at,
    doubt: { reason: null, text: null },
  };
}

describe('holderOptions', () => {
  it('lists a person with two roles once, with both', () => {
    const options = holderOptions([
      ...CANDIDATES,
      { person: HENRIK, display_name: 'Henrik', role: 'coordinator' },
      // The same role again, as a second field's read gives it.
      { person: HENRIK, display_name: 'Henrik', role: 'expert' },
    ]);
    expect(options.map((one) => one.label)).toEqual([
      'Henrik · experta, coordinadora',
      'Wanda · especialista invitada',
    ]);
  });
});

describe('senderOf', () => {
  it('names the sender of the latest escalation, whatever the order', () => {
    const history = [
      escalation('Wanda', '2025-10-03T10:00:00Z'),
      escalation('Henrik', '2025-10-02T10:00:00Z'),
    ];
    expect(senderOf(history, 'Greta')).toBe('Wanda');
  });

  it('names nobody when the latest escalation was to somebody else', () => {
    const history = [
      escalation('Wanda', '2025-10-03T10:00:00Z', 'Nadia'),
      escalation('Henrik', '2025-10-02T10:00:00Z'),
    ];
    expect(senderOf(history, 'Greta')).toBeUndefined();
  });

  it('names nobody for a field that nobody escalated', () => {
    expect(senderOf([], 'Greta')).toBeUndefined();
  });
});

describe('refusalLines', () => {
  it('says why one field cannot go and who can receive it', () => {
    const lines = refusalLines(
      [{ field: 'a', reason: 'AlreadyAnswered' }],
      1,
      'Henrik',
      ['Wanda'],
      nameOf,
    );
    expect(lines).toEqual([
      'No puede recibirlo: Henrik ya lo respondió. Elige a otra persona.',
      'Pueden recibirlo: Wanda.',
    ]);
  });

  it('names nobody else when nobody else can receive the field', () => {
    const lines = refusalLines([{ field: 'a', reason: 'AccessEnded' }], 1, 'Wanda', [], nameOf);
    expect(lines).toEqual([
      'No puede recibirlo: el acceso de Wanda terminó. Elige a otra persona.',
    ]);
  });

  it('names only the field that stays when others go', () => {
    const lines = refusalLines([{ field: 'b', reason: 'AlreadyFlagged' }], 2, 'Henrik', [], nameOf);
    expect(lines).toEqual([
      'Cuántos: no se escala, porque Henrik ya lo marcó con duda. Sigue contigo.',
    ]);
  });

  it('says nothing when the person can receive every field', () => {
    expect(refusalLines([], 2, 'Henrik', ['Wanda'], nameOf)).toEqual([]);
  });
});

describe('outcomeLines', () => {
  it('tells where each field went and which stayed', () => {
    const lines = outcomeLines(
      {
        assignment: null,
        holder: 'Henrik',
        escalated_count: 3,
        escalated: [
          { field: 'a', waits_for: 'NamedPerson' },
          { field: 'b', waits_for: 'NextReviewBatch' },
          { field: 'c', waits_for: 'CoordinatorsList' },
        ],
        refused: [{ field: 'a', reason: 'FieldNotVisible' }],
      },
      nameOf,
    );
    expect(lines).toEqual([
      'Especie: espera en el trabajo de Henrik, antes de sus otras dudas.',
      'Cuántos: vuelve a la cola de revisión, para el próximo lote de la coordinación.',
      'El campo: queda en la lista de la coordinación como «necesita otro experto o un especialista».',
      'Especie: no se escala, porque Henrik no puede ver este campo. Sigue contigo.',
    ]);
  });
});

describe('lostLines', () => {
  it('says why she lost the field and who holds it', () => {
    expect(lostLines({ holder: 'Henrik', reason: 'Replaced' })).toEqual([
      'Motivo: la coordinación te reemplazó.',
      'Ahora lo tiene Henrik.',
    ]);
  });

  it('names no holder when nobody has it', () => {
    expect(lostLines({ holder: null, reason: 'FieldBecameFinal' })).toEqual([
      'Motivo: el campo ya es Final.',
    ]);
  });
});

describe('escalationNotice', () => {
  const notice = (kind: Schemas['NoticeKind'], field: string | null): Schemas['Notice'] => ({
    kind,
    field,
    assignment: null,
    notice: null,
    raised_at: null,
    read: false,
    reason: null,
    text: 'No se distingue el lomo',
  });

  it('leaves a completed assignment as the core words it when it gives a sentence', () => {
    expect(escalationNotice(notice('Completed', null))).toBeUndefined();
  });

  it('leaves a batch handed back on another computer as the core words it', () => {
    expect(escalationNotice(notice('HandedBackElsewhere', null))).toBeUndefined();
  });

  it('leaves a batch that was assigned to her as the core words it', () => {
    expect(escalationNotice(notice('BatchAssigned', null))).toBeUndefined();
  });

  // Each row carries the text that the core sends with its kind: PACHA's own reason for a time
  // limit, the reason that a person wrote for the others, and none for a completion.
  it.each([
    [
      'TimeLimitPassed',
      'a',
      'her time ran out',
      'Se acabó el tiempo límite de un campo escalado. Volvió a la cola de revisión.',
    ],
    [
      'TimeLimitPassed',
      null,
      'her time ran out',
      'Se acabó el tiempo límite de un lote de revisión. El lote se devolvió.',
    ],
    ['Completed', null, null, 'Una asignación se completó. No queda nada que responder en ella.'],
    [
      'Replaced',
      null,
      'Se va de viaje',
      'La coordinación reemplazó a la persona de una asignación: «Se va de viaje».',
    ],
    [
      'AssignmentCancelled',
      null,
      'Se va de viaje',
      // Also the row of a cancelled batch of sequences, which never enters the review queue.
      'La coordinación canceló una asignación: «Se va de viaje».',
    ],
    [
      'BatchAssigned',
      'a',
      'Se va de viaje',
      'La coordinación te asignó un campo escalado: «Se va de viaje». Espera en tu trabajo.',
    ],
    [
      'HandedBackElsewhere',
      'a',
      'No conozco la especie',
      'Devolvieron un campo que escalaste: «No conozco la especie». Volvió a la cola de revisión.',
    ],
  ] as const)('words a %s row of «Avisos» with the field %s', (kind, field, text, title) => {
    expect(noticeTitle({ ...notice(kind, field), text })).toBe(title);
  });
});

describe('the words that name a field', () => {
  it('names each field that would go back, and says so for one or several', () => {
    const one = ESCALATE_TEXTS.fieldLabel('Especie');
    const unnamed = ESCALATE_TEXTS.fieldLabel(undefined);

    expect(ESCALATE_TEXTS.senderText('Henrik', [one])).toBe(
      'Henrik te asignó «Especie». Si sigues, vuelve a su trabajo.',
    );
    expect(ESCALATE_TEXTS.senderText('Henrik', [one, unnamed])).toBe(
      'Henrik te asignó «Especie» y este campo. Si sigues, vuelven a su trabajo.',
    );
  });

  it.each([
    [
      1,
      false,
      /este campo.*«necesita otro experto o un especialista»\. También puedes responderlo tú\.$/u,
    ],
    [1, true, /este campo.*«necesita otro experto o un especialista»\.$/u],
    [
      2,
      false,
      /estos campos.*«necesita otro experto o un especialista»\. También puedes responder tú los que aún no hayas respondido\.$/u,
    ],
  ])('says where %i fields go that nobody can receive, answered %s', (fields, answered, words) => {
    expect(ESCALATE_TEXTS.noCandidate(fields, answered)).toMatch(words);
  });
});
