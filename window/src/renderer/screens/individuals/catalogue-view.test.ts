import { describe, expect, it } from 'vitest';

import {
  changeOf,
  checkedPhoto,
  type FieldView,
  formatBand,
  type IndividualView,
  judgesFile,
  leadMedium,
  markOf,
  photosOfFlank,
  shownInList,
  type SightingMedium,
  speciesOfFields,
} from './catalogue-view.ts';

const photo = (medium: string, flank: 'left' | 'right', best: boolean) => ({
  medium,
  flank,
  best,
  file_public: true,
  file_state: 'available' as const,
  erase_reason: null,
});

const VIEW: IndividualView = {
  individual: 'i',
  species: 's',
  code: 'Oso 1',
  description: 'Banda',
  characteristics: ['a'],
  // The order of the core: the marked photo first.
  photos: [photo('r', 'right', true), photo('l', 'left', false)],
  version: 3,
};

const UNCHANGED = {
  description: 'Banda',
  characteristics: ['a'],
  files: {},
  kept: [],
  best: 'r',
} as const;

describe('changeOf', () => {
  it('sends nothing when she changed nothing', () => {
    expect(changeOf(VIEW, UNCHANGED)).toBeUndefined();
  });

  it('keeps the earlier photo of a flank when she asks to', () => {
    const change = changeOf(VIEW, {
      ...UNCHANGED,
      files: { left: '/a.jpg' },
      kept: ['left'],
      best: 'l',
    });

    expect(change).toMatchObject({ replaced: [], best: 'l', based_on_version: 3 });
  });

  it('sends nothing when she chooses the photo that the list already shows', () => {
    expect(changeOf(VIEW, { ...UNCHANGED, best: 'r' })).toBeUndefined();
  });

  it('never marks as best a photo that the change replaces', () => {
    const change = changeOf(VIEW, { ...UNCHANGED, files: { left: '/a.jpg' }, best: 'l' });

    expect(change).toMatchObject({ replaced: ['l'], best: null });
  });
});

describe('judgesFile', () => {
  // Chromium decodes no HEIC photo, so the window leaves a phone's photo to the core.
  it.each([
    ['foto.HEIC', false],
    ['foto.heif', false],
    ['foto.tif', false],
    ['foto.TIFF', false],
    ['foto.jpg', true],
  ])('judges %s: %s', (name, judged) => {
    expect(judgesFile(name)).toBe(judged);
  });
});

describe('formatBand', () => {
  it('spaces the thousands', () => {
    expect(formatBand({ from_metres: 3000, to_metres: 3500 })).toBe('3 000 – 3 500 m');
  });
});

describe('changeOf the characteristics', () => {
  it('sends a swap that keeps their number', () => {
    const change = changeOf(VIEW, { ...UNCHANGED, characteristics: ['b'] });

    expect(change).toMatchObject({ characteristics: ['b'] });
  });

  it('sends an empty list when she unchooses every one', () => {
    const change = changeOf(VIEW, { ...UNCHANGED, characteristics: [] });

    expect(change).toMatchObject({ characteristics: [], description: null });
  });
});

describe('shownInList', () => {
  it('takes the first photo, since the core lists the marked one and then the newest', () => {
    const photos = [photo('new', 'right', false), photo('old', 'left', false)];

    expect(shownInList(photos)?.medium).toBe('new');
    expect(shownInList([])).toBeUndefined();
  });
});

describe('the photo that the edit dialog checks', () => {
  const unmarked = [photo('new', 'right', false), photo('old', 'left', false)];

  it.each([
    ['her choice', unmarked, 'old', {}, [], 'old'],
    ['the newest while she adds none', unmarked, undefined, {}, [], 'new'],
    ['none once she adds a newer one', unmarked, undefined, { left: '/a.jpg' }, [], undefined],
    ['the marked one, which stays', VIEW.photos, undefined, { left: '/a.jpg' }, [], 'r'],
    ['the marked one once she replaces her choice', VIEW.photos, 'l', { left: '/a.jpg' }, [], 'r'],
    ['her choice of one that she keeps', VIEW.photos, 'l', { left: '/a.jpg' }, ['left'], 'l'],
  ] as const)('is %s', (_, photos, best, files, kept, checked) => {
    expect(checkedPhoto(photos, { best, files, kept })).toBe(checked);
  });

  it('sends her choice of the newest when a photo that she adds would take its place', () => {
    const view = { ...VIEW, photos: unmarked };

    const change = changeOf(view, {
      ...UNCHANGED,
      files: { left: '/a.jpg' },
      kept: ['left'],
      best: 'new',
    });

    expect(change).toMatchObject({ best: 'new' });
  });
});

describe('photosOfFlank', () => {
  it('gives every photo of the flank and none of the other', () => {
    const photos = [
      photo('a', 'left', false),
      photo('b', 'right', false),
      photo('c', 'left', false),
    ];

    expect(photosOfFlank(photos, 'left').map((each) => each.medium)).toEqual(['a', 'c']);
  });
});

describe('markOf', () => {
  it.each([
    ['erased', true, 'erased'],
    ['erased', false, 'erased'],
    ['in the recycle bin', false, 'in the recycle bin'],
    ['in the recycle bin', true, undefined],
    ['retained', false, 'retained'],
    ['retained', true, undefined],
    ['lost', false, undefined],
    ['unreadable', false, undefined],
    ['unverified', false, undefined],
    ['available', false, undefined],
  ] as const)('marks a file that is %s, for a coordinator %s: %s (V3)', (state, who, mark) => {
    expect(markOf(state, who)).toBe(mark);
  });
});

describe('leadMedium', () => {
  const medium = (name: string, file_state: SightingMedium['file_state'], here = false) => ({
    medium: name,
    file_state,
    erase_reason: null,
    on_this_computer: here,
  });
  const here = medium('here', 'available', true);
  const kept = medium('kept', 'retained');
  const lost = medium('lost', 'lost');

  it.each([
    ['a file only away before a retained one', [kept, medium('away', 'available')], 'away'],
    ['an unverified file away before one here', [here, medium('new', 'unverified')], 'new'],
    ['a file here before a retained one away', [kept, here], 'here'],
    ['a file here before a lost one', [lost, here], 'here'],
    ['a file here before an unreadable one', [medium('bad', 'unreadable'), here], 'here'],
    ['a retained file away before a lost one', [lost, kept], 'kept'],
    ['a lost file before a mark', [medium('gone', 'erased'), lost], 'lost'],
  ])('puts %s', (_, media, lead) => {
    expect(leadMedium(media, true)?.medium).toBe(lead);
  });
});

describe('speciesOfFields', () => {
  const value = (id: string, status: 'Current' | 'Retired', listed = true) => ({
    value: id,
    name: id,
    status,
    scientific_name: null,
    identified_individually: listed,
  });

  it('gives the current species on the list alone', () => {
    const fields = [
      {
        kind: 'species',
        values: [
          value('bear', 'Current'),
          value('old', 'Retired'),
          value('deer', 'Current', false),
        ],
      },
      { kind: 'list', values: [value('male', 'Current')] },
    ] as unknown as FieldView[];

    expect(speciesOfFields(fields).map((species) => species.id)).toEqual(['bear']);
  });
});
