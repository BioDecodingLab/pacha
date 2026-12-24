import { describe, expect, it } from 'vitest';

import { CLOSING, PREVIEW } from './fixtures.ts';
import {
  type BatchKindShown,
  closingSentence,
  freedWords,
  type HandBackPreview,
  lossOf,
  mayHandBack,
} from './hand-back-view.ts';
import { TEXTS } from './texts.ts';

const SEQUENCE = { kind: 'sequence', sequence: 'open', number: 14 } as const;

describe('lossOf', () => {
  it('names the open sequence by its number and counts those she set aside', () => {
    const loss = lossOf('annotation', PREVIEW, SEQUENCE);

    expect(loss).toEqual({
      summary: 'La secuencia 14, que tienes abierta, y 2 secuencias que dejaste para luego.',
      detail: 'Lo que hiciste en ellas no se guardó como respuesta.',
      finishFirst: 'Terminarlas primero',
    });
  });

  it('counts once a sequence that is open and was also set aside', () => {
    const preview = { ...PREVIEW, set_aside: ['open'] };

    const loss = lossOf('annotation', preview, { ...SEQUENCE, number: undefined });

    expect(loss).toEqual({
      summary: 'La secuencia que tienes abierta.',
      detail: 'Lo que hiciste en ella no se guardó como respuesta.',
      finishFirst: 'Terminarla primero',
    });
  });

  it('counts the fields of a review batch, not its sequences', () => {
    const preview = { ...PREVIEW, set_aside_fields: ['a', 'open'], open_field: null };

    const loss = lossOf('review', preview, { kind: 'field', field: 'open' });

    expect(loss).toEqual({
      summary: 'El campo que tienes abierto, y 1 campo que dejaste para luego.',
      detail: 'Lo que hiciste en ellos no se guardó como respuesta.',
      finishFirst: 'Terminarlos primero',
    });
  });

  it('takes the open field that the core reports when the screen holds none', () => {
    const preview = { ...PREVIEW, set_aside_fields: [], open_field: 'kept' };

    expect(lossOf('review', preview, { kind: 'none' }).summary).toBe(
      'El campo que tienes abierto.',
    );
  });

  it('takes the open sequence that the core reports when the screen holds none', () => {
    const preview = { ...PREVIEW, set_aside: [], open_sequence: 'kept' };

    expect(lossOf('annotation', preview, { kind: 'none' }).summary).toBe(
      'La secuencia que tienes abierta.',
    );
  });

  it.each<[BatchKindShown, Partial<HandBackPreview>, string, string, string]>([
    [
      'annotation',
      { set_aside: ['a'] },
      '1 secuencia que dejaste para luego.',
      'ella',
      'Terminarla primero',
    ],
    [
      'review',
      { set_aside_fields: ['a', 'b'] },
      '2 campos que dejaste para luego.',
      'ellos',
      'Terminarlos primero',
    ],
    ['review', { open_field: 'a' }, 'El campo que tienes abierto.', 'él', 'Terminarlo primero'],
  ])(
    'words a loss in a %s batch with %o in its number',
    (kind, held, summary, them, finishFirst) => {
      const preview = { ...PREVIEW, set_aside: [], ...held };

      const loss = lossOf(kind, preview, { kind: 'none' });

      expect(loss).toEqual({
        summary,
        detail: `Lo que hiciste en ${them} no se guardó como respuesta.`,
        finishFirst,
      });
    },
  );

  it('counts one kept answer in the singular', () => {
    expect(TEXTS.keptCount(1)).toBe('1 respuesta');
  });

  it('says that nothing is lost with nothing open or set aside', () => {
    const loss = lossOf('annotation', { ...PREVIEW, set_aside: [] }, { kind: 'none' });

    expect(loss.detail).toBeNull();
    expect(loss.finishFirst).toBeNull();
    expect(loss.summary).toMatch(/^Nada:/u);
  });
});

const read = (pieces: ReturnType<typeof closingSentence>): string =>
  pieces.map((piece) => piece.text).join('');

describe('closingSentence', () => {
  const at = new Date(CLOSING.closed_at);
  const day = new Intl.DateTimeFormat('es', { day: 'numeric', month: 'long' }).format(at);
  const clock = new Intl.DateTimeFormat('es', { hour: '2-digit', minute: '2-digit' }).format(at);
  const when = `el ${day} a las ${clock}`;

  it('quotes the words of a coordinator', () => {
    expect(read(closingSentence('B-1', CLOSING))).toBe(
      `Tu asignación de B-1 se cerró como Reasignada ${when}. ` +
        'Motivo: «Nora sale a un trabajo de campo». Nada cambia.',
    );
  });

  it('names a reason of a hand-back in Spanish', () => {
    const closing = { ...CLOSING, state: 'Handed back', reason: 'no time' } as const;

    expect(read(closingSentence(undefined, closing))).toBe(
      `Tu asignación del lote se cerró como Devuelta ${when} con el motivo ` +
        '«No tengo tiempo». Nada cambia.',
    );
  });

  it('says that the time limit passed', () => {
    const closing = { ...CLOSING, state: 'Handed back', reason: 'her time ran out' } as const;

    expect(read(closingSentence('B-1', closing))).toContain(`${when} porque pasó tu plazo.`);
  });

  it('writes the batch code and the state in bold', () => {
    const bold = closingSentence('B-1', CLOSING)
      .filter((piece) => piece.bold)
      .map((piece) => piece.text);

    expect(bold).toEqual(['B-1', 'Reasignada']);
  });

  it('leaves the reason out when the closing has none', () => {
    const closing = { ...CLOSING, state: 'Cancelled', reason: null } as const;

    expect(read(closingSentence('B-1', closing))).toBe(
      `Tu asignación de B-1 se cerró como Cancelada ${when}. Nada cambia.`,
    );
  });
});

describe('mayHandBack', () => {
  it.each([
    [undefined, 'a note', false],
    ['no time', '', true],
    ['another reason', '   ', false],
    ['another reason', 'My computer is being repaired.', true],
  ] as const)('reason %s with note «%s» gives %s', (reason, note, expected) => {
    expect(mayHandBack(reason, note)).toBe(expected);
  });
});

describe('freedWords', () => {
  it('says nothing for no bytes', () => {
    expect(freedWords(0)).toBeUndefined();
    expect(TEXTS.mediaGone(freedWords(0))).toBe(
      'Sus fotos y videos salieron de tu computadora; la nube los guarda.',
    );
    expect(freedWords(644_245_094)).toBe('0,6 GB');
  });
});
