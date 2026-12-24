/** The verdict on each act from what the core says of its batch (UC-06 V2.2, V9.4, V10.2). */

import { describe, expect, it } from 'vitest';

import type { components } from '../../../shared/api/schema.ts';
import { assignmentOf, batchOf } from './follow-fixtures.ts';
import { refused } from './fixtures.ts';
import { ACTS } from './follow-texts.ts';
import type { FailedCall } from '../../api/loaded.ts';
import { actFailure, type SentAct, type Verdict, verdictOf } from './verdicts.ts';

type Schemas = components['schemas'];

const result = (
  over: Partial<Schemas['BatchChangeResult']> = {},
): Schemas['BatchChangeResult'] => ({
  batches: [batchOf(3)],
  counted: false,
  earlier_act: null,
  answers_discarded: 0,
  assignments_closed: [],
  fields_reopened: 0,
  sequences_freed: 0,
  ...over,
});

// The core's answer before the act: a batch on which no act of hers was judged.
const act = (
  name: SentAct['act'],
  partner?: string,
  before: Partial<Schemas['BatchChangeResult']> = {},
): SentAct => ({
  batch: batchOf(3),
  act: name,
  partner,
  before: result(before),
  words: () => 'done',
});

describe('why an act did not go', () => {
  it.each([
    [403, 'Solo la coordinación cambia, borra o cancela lotes.'],
    [404, 'El lote ya no existe. Cierra y vuelve a abrir la lista.'],
    [501, 'PACHA todavía no puede hacer este cambio.'],
  ])('words a refusal %i for the act', (status, words) => {
    expect(actFailure(refused(status) as FailedCall)).toBe(words);
  });

  it('says that the act did not go when somebody may have taken the batch, and only then', () => {
    expect(actFailure(refused(500) as FailedCall)).toContain(ACTS.failed);
    expect(actFailure(refused(503) as FailedCall)).not.toContain(ACTS.failed);
  });
});

// Most answers below have the shapes that the real core gave for these cases.
const inState = (state: Schemas['BatchState']): Partial<Schemas['BatchChangeResult']> => ({
  counted: true,
  batches: [batchOf(3, { state })],
});
const deleted = inState('Deleted');
const cancelled = inState('Cancelled');
const split = { counted: true, batches: [batchOf(30), batchOf(31)] };
const merged = { counted: true, batches: [batchOf(30)] };
// Another coordinator's move, which the core keeps without its author and so counts as hers.
const moved = { counted: true, sequences_freed: 1 };
const held = { batches: [batchOf(3, { holders: ['h'] })] };
const answered = { batches: [batchOf(3, { share_complete: 0.5 })] };
const completed = { batches: [batchOf(3, { share_complete: 1, state: 'Complete' as const })] };
// Her first act lost, so the core names the earlier act before her second one.
const lostFirst = { earlier_act: 'change' as const };
// Her take-out of 2 sequences counted before her second act.
const tookOut = { counted: true, sequences_freed: 2 };

type Answer = Partial<Schemas['BatchChangeResult']>;

const ACTS_IN_ORDER = [
  'delete',
  'cancel',
  'free',
  'Split',
  'Merge',
  'Move',
  'TakeOut',
  'discard',
] as const;

describe('the verdict on an act', () => {
  // The first letter of each verdict, in the order of ACTS_IN_ORDER: done, refused or waiting.
  it.each<[string, Answer, string]>([
    ['nothing, or a hand-back', {}, 'wwwwwwww'],
    ['a deletion', deleted, 'drrrrrrr'],
    ['a cancellation', cancelled, 'rdrrrrrr'],
    ['a split', split, 'rrrdrrrr'],
    ['a merge', merged, 'rrrrdrrr'],
    ['a move, or her own earlier take-out', moved, 'wwdwwddw'],
    ["another coordinator's take-out", { batches: [batchOf(3, { sequences: 3 })] }, 'wwwwwwww'],
    ['an answer', answered, 'rwwrrrrw'],
    ['an assignment', held, 'rwwrrrrw'],
    ['the completion of the batch', completed, 'rwwrrrrw'],
    ['the name of an earlier act', { earlier_act: 'change' }, 'rrrrrrrr'],
  ])('judges every act when the answer shows %s', (_case, answer, letters) => {
    const verdicts = ACTS_IN_ORDER.map((name) => verdictOf(act(name), result(answer), []).kind);
    expect(verdicts.map((kind) => kind.charAt(0)).join('')).toBe(letters);
  });

  it('marks a refusal that no earlier act explains as inferred, so that a named act replaces it', () => {
    expect(verdictOf(act('delete'), result(held), []).inferred).toBe(true);
  });

  it.each<[string, SentAct['act'], Answer, Answer, Verdict['kind']]>([
    ['a deletion', 'delete', deleted, deleted, 'waiting'],
    ['a cancellation', 'cancel', cancelled, cancelled, 'waiting'],
    ['a split', 'Split', split, split, 'waiting'],
    ['a merge', 'Merge', merged, merged, 'waiting'],
    ['a freeing', 'free', tookOut, tookOut, 'waiting'],
    ['a freeing that then counts', 'free', tookOut, { ...tookOut, sequences_freed: 4 }, 'done'],
    ['a take-out', 'TakeOut', tookOut, tookOut, 'waiting'],
    ['a cancellation that then counts', 'cancel', tookOut, { ...tookOut, ...cancelled }, 'done'],
    ['an act after one that lost', 'delete', lostFirst, lostFirst, 'waiting'],
    [
      'an act whose batch changes its figures',
      'cancel',
      lostFirst,
      { ...lostFirst, ...answered },
      'waiting',
    ],
    ['an act that then counts', 'cancel', lostFirst, cancelled, 'done'],
    [
      'an act whose batch another one closed',
      'cancel',
      lostFirst,
      { ...lostFirst, batches: [batchOf(3, { state: 'Cancelled' })] },
      'refused',
    ],
    [
      'a discard',
      'discard',
      { counted: true, answers_discarded: 3 },
      { counted: true, answers_discarded: 3, fields_reopened: 1 },
      'waiting',
    ],
    ['a discard that then arrives', 'discard', {}, { counted: true, answers_discarded: 3 }, 'done'],
  ])('judges %s against the answer before it', (_case, name, before, answer, kind) => {
    expect(verdictOf(act(name, undefined, before), result(answer), []).kind).toBe(kind);
  });

  it.each([
    ['a deletion after an assignment', act('delete'), assignmentOf(batchOf(3)), 'refused'],
    [
      'a deletion after an answer in an assignment handed back',
      act('delete'),
      assignmentOf(batchOf(3), { state: 'Handed back', progress: { answered: 1, total: 4 } }),
      'refused',
    ],
    [
      'a deletion after a cancelled assignment',
      act('delete'),
      assignmentOf(batchOf(3), { state: 'Cancelled' }),
      'waiting',
    ],
    [
      'a merge whose partner somebody took',
      act('Merge', batchOf(4).code),
      assignmentOf(batchOf(4)),
      'refused',
    ],
    ['a split beside another batch taken', act('Split'), assignmentOf(batchOf(4)), 'waiting'],
    ['a cancellation of a held batch', act('cancel'), assignmentOf(batchOf(3)), 'waiting'],
  ] as const)('judges %s', (_case, sent, assignment, kind) => {
    expect(verdictOf(sent, result(), [assignment]).kind).toBe(kind);
  });
});
