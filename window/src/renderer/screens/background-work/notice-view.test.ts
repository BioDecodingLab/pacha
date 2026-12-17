import { describe, expect, it } from 'vitest';

import type { components } from '../../../shared/api/schema.ts';

import { aNotice, NOTICES, NOW } from './fixtures.ts';
import { dayLabel, groupByDay, noticeTitle, readStoreFinding } from './notice-view.ts';

type Notice = components['schemas']['Notice'];

describe('the days of the notices', () => {
  it('names today, yesterday and an older day in words', () => {
    expect(dayLabel(new Date(2026, 10, 16, 0, 1), NOW)).toBe('Hoy');
    expect(dayLabel(new Date(2026, 10, 15, 23, 59), NOW)).toBe('Ayer');
    expect(dayLabel(new Date(2026, 10, 14, 12, 0), NOW)).toBe('14 de noviembre de 2026');
  });

  it('groups the notices under «Hoy» and «Ayer» in the core’s order', () => {
    const days = groupByDay(NOTICES, NOW);

    expect(days.map((day) => [day.label, day.notices.length])).toEqual([
      ['Hoy', 2],
      ['Ayer', 1],
    ]);
  });

  it('keeps a notice without its time under the day before it', () => {
    const undated = {
      ...aNotice('00000000-0000-4000-8000-000000000109', 'Sin hora', NOW),
      raised_at: null,
    };

    const first = groupByDay([undated], NOW);
    const after = groupByDay([...NOTICES, undated], NOW);

    expect(first.map((day) => day.label)).toEqual(['Hoy']);
    expect(after.at(-1)?.notices).toHaveLength(2);
  });
});

/**
 * Makes the notice that the core lists for a finding of the check of the cloud store, with the
 * text that its Python side writes: JSON with sorted keys (the Media design, row SC11).
 */
function aFindingNotice(kind: Notice['kind'], text: string | null): Notice {
  return { ...aNotice('00000000-0000-4000-8000-000000000201', 'x', NOW), kind, text };
}

const KIND = {
  medium: 'MediumMissingOrAltered',
  planted: 'UnimportedFile',
  removed: 'CopyRemoved',
} as const satisfies Record<string, Notice['kind']>;

const ALTERED =
  '{"card":"CAM03_R1","file":"IMG_0003.JPG","folder":"SharedFolder","name":"3f2a","problem":"Altered"}';

describe('the words of the notices that the check of the cloud store gives', () => {
  it.each([
    [
      'a missing photo',
      KIND.medium,
      '{"card":"CAM03_R1","file":"IMG_0002.JPG","folder":"SharedFolder","name":"3f2a","problem":"Missing"}',
      'Falta la foto IMG_0002.JPG de la tarjeta CAM03_R1 en la carpeta compartida. PACHA la marcó sin verificar.',
    ],
    [
      'an altered photo',
      KIND.medium,
      ALTERED,
      'La foto IMG_0003.JPG de la tarjeta CAM03_R1 cambió en la carpeta compartida. PACHA la marcó sin verificar.',
    ],
    [
      'an altered original in the coordinators’ folder',
      KIND.medium,
      '{"card":"CAM03_R1","file":"IMG_0003.JPG","folder":"CoordinatorsFolder","name":"x/IMG_0003.JPG","problem":"Altered"}',
      'La foto IMG_0003.JPG de la tarjeta CAM03_R1 cambió en la carpeta de la coordinación. PACHA la marcó sin verificar.',
    ],
    [
      'a photo that no card holds',
      KIND.medium,
      '{"file":"referencia.jpg","folder":"SharedFolder","name":"3f2a","problem":"Altered"}',
      'La foto referencia.jpg cambió en la carpeta compartida. PACHA la marcó sin verificar.',
    ],
    [
      'a file that the store names and no photo',
      KIND.medium,
      '{"folder":"SharedFolder","name":"3f2a","problem":"Missing"}',
      'Falta el archivo 3f2a en la carpeta compartida. PACHA lo marcó sin verificar.',
    ],
    [
      'a file in a folder that this window does not know',
      KIND.medium,
      '{"folder":"Elsewhere","name":"3f2a","problem":"Missing"}',
      'Falta el archivo 3f2a en el almacenamiento. PACHA lo marcó sin verificar.',
    ],
    [
      'a planted file',
      KIND.planted,
      '{"folder":"SharedFolder","name":"puma.jpg","problem":"Planted"}',
      'Ninguna importación nombra el archivo puma.jpg, que está en la carpeta compartida. PACHA lo ignora y lo deja allí.',
    ],
    [
      'a deleted photo that came back',
      KIND.removed,
      '{"card":"CAM09","file":"IMG_0101.JPG","folder":"SharedFolder","name":"3f2a","problem":"ErasedAgain"}',
      'La foto IMG_0101.JPG de la tarjeta CAM09, que se borró con «Borrar el archivo», reapareció en la carpeta compartida. PACHA la borró otra vez.',
    ],
    [
      'a deleted file that no photo names',
      KIND.removed,
      '{"folder":"CoordinatorsFolder","name":"3f2a","problem":"ErasedAgain"}',
      'El archivo 3f2a, que se borró con «Borrar el archivo», reapareció en la carpeta de la coordinación. PACHA lo borró otra vez.',
    ],
  ])('words %s in Spanish', (_case, kind, text, words) => {
    expect(noticeTitle(aFindingNotice(kind, text))).toBe(words);
  });

  it('keeps the text of a notice of another cause under the same kind', () => {
    expect(noticeTitle(aFindingNotice(KIND.removed, '48213'))).toBe('48213');
    expect(noticeTitle(aFindingNotice(KIND.medium, 'ST07_R2-0133'))).toBe('ST07_R2-0133');
  });

  it('does not read the JSON of another kind as a finding', () => {
    expect(noticeTitle(aFindingNotice('RecordFileRejected', ALTERED))).toBe(ALTERED);
  });

  it('keeps the text of a problem that this window does not know', () => {
    const unknown = '{"folder":"SharedFolder","name":"3f2a","problem":"Burnt"}';

    expect(noticeTitle(aFindingNotice(KIND.planted, unknown))).toBe(unknown);
  });

  it('shows «Aviso de PACHA» for a notice without text', () => {
    expect(noticeTitle(aFindingNotice(KIND.planted, null))).toBe('Aviso de PACHA');
  });

  it.each([
    ['null', null],
    ['text that is no JSON', 'una secuencia'],
    ['a JSON list', '["Altered"]'],
    ['a JSON number', '48213'],
    ['the JSON null', 'null'],
    ['a text without a problem', '{"folder":"SharedFolder","name":"x"}'],
    ['a text without a folder', '{"problem":"Planted","name":"x"}'],
    ['a text without a name', '{"problem":"Planted","folder":"SharedFolder"}'],
    ['a problem that is no text', '{"problem":3,"folder":"SharedFolder","name":"x"}'],
  ])('reads %s as no finding', (_case, text) => {
    expect(readStoreFinding(text)).toBeNull();
  });

  it('reads the keys of a finding', () => {
    expect(readStoreFinding(ALTERED)).toEqual({
      problem: 'Altered',
      folder: 'SharedFolder',
      name: '3f2a',
      file: 'IMG_0003.JPG',
      card: 'CAM03_R1',
    });
  });
});
