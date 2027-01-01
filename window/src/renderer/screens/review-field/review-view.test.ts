import { describe, expect, it } from 'vitest';

import { BadgeTone } from '../../components/Badge.tsx';
import { AvatarTone } from '../../components/Avatar.tsx';
import { required } from '../annotate-sequence/fixtures.ts';
import { asksForFile, headerLine } from '../annotate-sequence/sequence-view.ts';
import {
  answeredOf,
  BLOCKING_RULE,
  COUNT_FIELD,
  COUNT_OF_ZERO,
  COUNT_WARNING,
  doubtfulField,
  fieldOf,
  MAIN,
  outcomeOf,
  PEOPLE,
  SPECIES,
  SPECIES_FIELD,
  STAGE,
  VALUES,
} from './fixtures.ts';
import {
  answerOf,
  answersNeeded,
  answerText,
  blockedText,
  canvasOf,
  checkOf,
  choiceText,
  doubtOf,
  earlierRows,
  fieldInfoOf,
  fieldsLeft,
  namesOf,
  outcomeFacts,
  percentLabel,
  pointsLabel,
  secondLookOf,
  standingLines,
  stateLine,
  thresholdLabel,
  whyLines,
} from './review-view.ts';

const NAMES = namesOf(SPECIES);

describe('canvasOf', () => {
  it('hands the canvas the media with the state of each file and the place of the deployment', () => {
    const canvas = canvasOf({
      ...MAIN,
      media: [
        { ...required(MAIN.media[0]), status: null },
        { ...required(MAIN.media[1]), status: 'InRecycleBin' },
        { ...required(MAIN.media[2]), status: 'Erased', taken_at: null },
      ],
    });
    expect(canvas.media.map((medium) => medium.state)).toEqual([
      'available',
      'in the recycle bin',
      'erased',
    ]);
    expect(canvas.media[2]?.taken_at).toBeNull();
    expect(canvas.deployment).toEqual({
      station_code: 'MPC04',
      date: '2025-05-18',
      time: '03:16:14',
      height_band: null,
    });
  });

  it.each([
    ['NotOnThisComputer', 'unverified'],
    ['Missing', 'lost'],
    ['Damaged', 'unreadable'],
  ] as const)(
    'keeps a medium with the status %s on the canvas, which then asks for its file (UC-16 E10)',
    (status, state) => {
      const canvas = canvasOf({ ...MAIN, media: [{ ...required(MAIN.media[0]), status }] });
      const [medium] = canvas.media;

      expect(medium?.state).toBe(state);
      expect(asksForFile(required(medium))).toBe(true);
    },
  );

  it.each(['InRecycleBin', 'Erased'] as const)(
    'hides a medium with the status %s from the canvas, which never asks for its file',
    (status) => {
      const canvas = canvasOf({ ...MAIN, media: [{ ...required(MAIN.media[0]), status }] });

      expect(asksForFile(required(canvas.media[0]))).toBe(false);
    },
  );

  it('hands the canvas the height band of the station, which the line above the stage names', () => {
    const band = { from_metres: 3000, to_metres: 3500 };
    const canvas = canvasOf({ ...MAIN, place: { ...MAIN.place, height_band: band } });

    expect(canvas.deployment.height_band).toEqual(band);
    // The numbers and the unit hold no-break spaces, so the pattern takes any space.
    expect(headerLine(canvas, 0)).toMatch(/ · MPC04 · 3\s000 a 3\s500\sm$/u);
  });

  it('leaves the time out of the line above the stage when the medium has none', () => {
    const canvas = canvasOf({ ...MAIN, media: [{ ...required(MAIN.media[0]), taken_at: null }] });
    expect(headerLine(canvas, 0)).toBe('Foto 1 de 1 · MPC04');
  });
});

describe('fieldInfoOf and namesOf', () => {
  it('offers the Current values and names a Retired one for the old answers', () => {
    const retired = {
      ...SPECIES,
      values: [
        ...SPECIES.values,
        {
          ...required(SPECIES.values[0]),
          value: 'retired-id',
          name: 'jaguarundi',
          scientific_name: null,
          status: 'Retired' as const,
        },
      ],
    };
    expect(fieldInfoOf(retired).values.map((value) => value.name)).not.toContain('jaguarundi');
    expect(namesOf(retired).labelOf('retired-id')).toBe('jaguarundi');
    expect(NAMES.labelOf('unknown-id')).toBe('unknown-id');
  });

  it('writes a species as its scientific name and its common name, and a plain value as its name', () => {
    expect(NAMES.labelOf(VALUES.margay)).toBe('Leopardus wiedii · margay');
    // A genus whose scientific name is its own name shows once.
    expect(NAMES.labelOf(VALUES.leopardus)).toBe('Leopardus');
    expect(namesOf(STAGE).labelOf('0190f2a4-7c3e-7d1a-9b2c-3d4e5f6a0031')).toBe('adulto');
    expect(fieldInfoOf(SPECIES).name).toBe('Especie');
  });

  it('prefers the Spanish translation of a name', () => {
    const translated = {
      ...SPECIES,
      name: 'Species',
      name_translations: [{ language: 'Spanish' as const, text: 'Especie' }],
    };
    expect(fieldInfoOf(translated).name).toBe('Especie');
  });
});

describe('whyLines', () => {
  it('words each reason, a flag with the person who set it', () => {
    const field = doubtfulField('f', undefined, {
      reasons: ['flag', 'answers disagree', 'sensitive species'],
    });
    expect(whyLines(field, 'Especie')).toEqual([
      'Marcado con una duda por Marta Quispe en Especie.',
      'Las respuestas de Especie no coinciden.',
      'Especie sensible: la especie espera a una experta o un experto.',
    ]);
  });

  it('words a flag without a name, and the doubt in its author’s words once she answered', () => {
    const field = doubtfulField('f', undefined, { flagged_by: null });
    expect(whyLines(field, 'Especie')).toEqual(['Marcado con una duda en Especie.']);
    expect(whyLines(field, 'Especie', { who: 'Nadia', text: 'cola larga' })).toEqual([
      'Duda de Nadia en Especie: «cola larga»',
    ]);
    expect(whyLines(field, 'Especie', { who: 'Nadia', text: null })).toEqual([
      'Duda de Nadia en Especie.',
    ]);
  });
});

describe('answersNeeded', () => {
  it('says how many more answers and from whom, as frame 50:1784 does', () => {
    expect(
      answersNeeded([
        { annotators: 1, experts_or_specialists: 1 },
        { annotators: 0, experts_or_specialists: 2 },
      ]),
    ).toBe(
      'Con 2 respuestas más que coincidan, el campo queda Final: una de experta o especialista y una de anotadora, o dos de expertas o especialistas.',
    );
  });

  it('writes the singular for one answer and names the value only when it is given', () => {
    expect(answersNeeded([{ annotators: 0, experts_or_specialists: 1 }], 'margay')).toBe(
      'Con 1 respuesta más que coincida con margay, el campo queda Final: una de experta o especialista.',
    );
  });

  it('says «al menos» when the mixes need different numbers of answers', () => {
    expect(
      answersNeeded([
        { annotators: 3, experts_or_specialists: 0 },
        { annotators: 0, experts_or_specialists: 1 },
      ]),
    ).toBe(
      'Con al menos 1 respuesta más que coincidan, el campo queda Final: tres de anotadoras, o una de experta o especialista.',
    );
  });

  it('says that a Final field is Final, since no answer is still needed', () => {
    expect(answersNeeded([])).toBe('El campo ya es Final. Tu respuesta lo comprueba.');
  });

  it('writes a number above ten in digits', () => {
    expect(answersNeeded([{ annotators: 12, experts_or_specialists: 0 }])).toContain(
      '12 de anotadoras',
    );
  });
});

describe('pointsLabel, percentLabel and thresholdLabel', () => {
  it('writes millionths of a point with a decimal comma and at most two decimals', () => {
    expect(pointsLabel(3_480_000)).toBe('3,48');
    expect(pointsLabel(2_940_000)).toBe('2,94');
    expect(pointsLabel(2_090_000)).toBe('2,09');
    expect(pointsLabel(1_000_000)).toBe('1');
    expect(pointsLabel(1_234_567)).toBe('1,23');
  });

  it('writes a probability as a whole percentage and the threshold with a comma', () => {
    expect(percentLabel(0.54)).toBe('54 %');
    expect(percentLabel(0.545)).toBe('55 %');
    expect(thresholdLabel(0.2)).toBe('0,2');
  });
});

describe('standingLines', () => {
  it('words the value ahead, the next one and the lead against the lead that the rule asks', () => {
    expect(standingLines(outcomeOf('f').standing, NAMES)).toEqual([
      'Va adelante Leopardus wiedii · margay con 3,48 puntos.',
      'El siguiente, Leopardus pardalis · tigrillo, suma 1,39.',
      'La ventaja es de 2,09 puntos y la regla pide 2,94.',
    ]);
  });

  it('words a lone value and an empty standing', () => {
    const standing = outcomeOf('f').standing;
    expect(standingLines({ ...standing, options: standing.options.slice(0, 1) }, NAMES)).toEqual([
      'Va adelante Leopardus wiedii · margay con 3,48 puntos.',
      'Ningún otro valor suma puntos. La regla pide una ventaja de 2,94.',
    ]);
    expect(standingLines({ ...standing, options: [] }, NAMES)).toEqual([
      'Todavía ningún valor suma puntos.',
    ]);
  });

  it('names a count by its own number, since a number field has no value names', () => {
    const standing = {
      agreeing_people: 2,
      retirement_threshold: 2_940_000,
      options: [{ value: '3', points: 6_960_000, agreeing_people: 2 }],
    };
    expect(standingLines(standing, NAMES)[0]).toBe('Va adelante 3 con 6,96 puntos.');
  });
});

describe('stateLine and outcomeFacts', () => {
  it('says whether the rule decided', () => {
    expect(stateLine(outcomeOf('f'))).toBe('La regla de consenso aún no decide.');
    expect(stateLine(outcomeOf('f', { state: 'Final' }))).toBe(
      'La regla de consenso decidió: el campo quedó Final.',
    );
  });

  it('lists each fact that applies and none that does not', () => {
    expect(outcomeFacts(outcomeOf('f'))).toEqual(['El campo sigue en la cola de revisión.']);
    expect(
      outcomeFacts(
        outcomeOf('f', {
          in_review_queue: false,
          waits_for_another_expert: true,
          was_final_when_answered: true,
        }),
      ),
    ).toEqual([
      'El campo ya era Final cuando respondiste.',
      'Necesita a otra experta o un especialista.',
    ]);
    expect(outcomeFacts(outcomeOf('f', { state: 'Final' }))).toEqual([]);
  });
});

describe('earlierRows', () => {
  const rows = earlierRows(answeredOf('f'), { ...NAMES, field: 'Especie' });

  it('marks a flagged answer «duda», a counted answer «voto» and a proposal «propuesta»', () => {
    expect(rows.map((row) => [row.who, row.badges.map((badge) => badge.label)])).toEqual([
      [PEOPLE.flagger, ['duda']],
      [PEOPLE.annotator, ['voto']],
      ['Modelo', ['propuesta']],
    ]);
    expect(rows[0]?.badges[0]?.tone).toBe(BadgeTone.Warning);
  });

  it('writes what each row says: the doubt, the value with its comment, the proposal with its figures', () => {
    expect(rows[0]?.detail).toBe('Duda en Especie');
    expect(rows[1]?.detail).toBe('Leopardus pardalis · tigrillo');
    expect(rows[1]?.comment).toBe('La cola es corta.');
    expect(rows[2]?.detail).toBe('Leopardus pardalis · tigrillo 54 % · umbral del detector 0,2');
  });

  it('gives a person the avatar of her role and a model none', () => {
    expect(rows[0]?.tone).toBe(AvatarTone.Amber);
    expect(rows[2]?.tone).toBeUndefined();
  });

  it.each([
    ['annotator', AvatarTone.Amber],
    ['expert', AvatarTone.Violet],
    ['specialist', AvatarTone.Violet],
    ['coordinator', AvatarTone.Leaf],
    ['ML practitioner', AvatarTone.Blue],
  ] as const)('gives an answer by a %s the avatar of that role', (role, tone) => {
    const view = answeredOf('f');
    const [first] = view.earlier_answers;
    const [row] = earlierRows(
      { ...view, earlier_answers: [{ ...required(first), author_role: role }], proposals: [] },
      NAMES,
    );

    expect(row?.tone).toBe(tone);
  });

  it('marks an answer that the rule does not count «sin voto», and an untested model «sin probar»', () => {
    const view = answeredOf('f');
    const [first] = view.earlier_answers;
    const changed = earlierRows(
      {
        ...view,
        earlier_answers: [
          { ...required(first), flagged: false, counted_as_vote: false, author_role: 'expert' },
        ],
        proposals: [{ ...required(view.proposals[0]), untested: true, detection_threshold: null }],
      },
      NAMES,
    );
    expect(changed[0]?.badges[0]?.label).toBe('sin voto');
    expect(changed[0]?.tone).toBe(AvatarTone.Violet);
    expect(changed[1]?.badges.map((badge) => badge.label)).toEqual(['propuesta', 'sin probar']);
    expect(changed[1]?.detail).toBe('Leopardus pardalis · tigrillo 54 %');
  });
});

describe('doubtOf', () => {
  it('finds the person who flagged and her words, or none', () => {
    expect(doubtOf(answeredOf('f'))).toEqual({
      who: PEOPLE.flagger,
      text: '¿tigrillo o margay? La cola se ve larga',
    });
    expect(doubtOf({ ...answeredOf('f'), earlier_answers: [] })).toBeUndefined();
  });

  it('picks the flagged answer, never an unflagged one that comes before it', () => {
    const [flag, vote] = answeredOf('f').earlier_answers;
    if (flag === undefined || vote === undefined) {
      throw new Error('the scene lacks its answers');
    }

    expect(doubtOf({ ...answeredOf('f'), earlier_answers: [vote, flag] })).toEqual({
      who: PEOPLE.flagger,
      text: '¿tigrillo o margay? La cola se ve larga',
    });
  });

  it('keeps no words when the flag carries none, and none for a flag with no doubt record', () => {
    const [flag, ...others] = answeredOf('f').earlier_answers;
    if (flag === undefined) {
      throw new Error('the scene lacks its flagged answer');
    }

    expect(
      doubtOf({
        ...answeredOf('f'),
        earlier_answers: [{ ...flag, doubt: { reason: 'flag', text: null } }, ...others],
      }),
    ).toEqual({ who: PEOPLE.flagger, text: null });
    expect(
      doubtOf({ ...answeredOf('f'), earlier_answers: [{ ...flag, doubt: null }, ...others] }),
    ).toEqual({ who: PEOPLE.flagger, text: null });
  });
});

describe('answerText and choiceText', () => {
  it('words a value, a count, an unknown and a not-visible answer', () => {
    const answer = outcomeOf('f').answer;
    expect(answerText(answer, NAMES)).toBe('Leopardus wiedii · margay');
    expect(answerText({ ...answer, value: null, count: 2 }, NAMES)).toBe('2');
    expect(answerText({ ...answer, kind: 'unknown', value: null }, NAMES)).toBe('No sabe');
    expect(answerText({ ...answer, kind: 'not visible', value: null }, NAMES)).toBe('No se ve');
    expect(
      answerText({ ...answer, value: `${VALUES.margay}, ${VALUES.puma}`, count: 1 }, NAMES),
    ).toBe('Leopardus wiedii · margay, Puma concolor · puma · 1');
  });

  it('words what she chose', () => {
    expect(choiceText({ kind: 'value', value: VALUES.puma }, NAMES)).toBe('Puma concolor · puma');
    expect(choiceText({ kind: 'number', count: 12 }, NAMES)).toBe('12');
    expect(choiceText({ kind: 'unknown' }, NAMES)).toBe('Tampoco sé');
  });
});

describe('answerOf', () => {
  it('builds the answer that record_answer takes: a value, a count or an unknown, never both', () => {
    const base = { rank: null, comment: null, tracks: [] };
    expect(answerOf({ kind: 'value', value: 'v' })).toEqual({
      kind: 'value',
      value: 'v',
      count: null,
      ...base,
    });
    expect(answerOf({ kind: 'number', count: 2 })).toEqual({
      kind: 'value',
      value: null,
      count: 2,
      ...base,
    });
    expect(answerOf({ kind: 'unknown' })).toEqual({
      kind: 'unknown',
      value: null,
      count: null,
      ...base,
    });
  });
});

describe('checkOf and secondLookOf', () => {
  it('splits the broken rules by level', () => {
    const error = { ...COUNT_WARNING, severity: 'Error' as const };
    expect(checkOf([COUNT_WARNING, error])).toEqual({ errors: [error], warnings: [COUNT_WARNING] });
    expect(checkOf([])).toEqual({ errors: [], warnings: [] });
  });

  it('words the count above the tracks with the numbers, and any other warning without one', () => {
    const counted = answerOf({ kind: 'number', count: 3 });
    expect(secondLookOf([COUNT_WARNING], counted, 2)).toMatchObject({
      title: 'Mira otra vez la cuenta',
      keep: 'Guardar con 3',
      review: 'Revisar la cuenta',
    });
    expect(secondLookOf([COUNT_WARNING], counted, 2).description).toContain(
      'Subiste la cuenta a 3, y la secuencia tiene 2 pistas.',
    );
    expect(secondLookOf([{ ...COUNT_WARNING, rule: 'another rule' }], counted, 2).title).toBe(
      'Mira otra vez tu respuesta',
    );
    expect(secondLookOf([COUNT_WARNING], answerOf({ kind: 'unknown' }), 2).title).toBe(
      'Mira otra vez tu respuesta',
    );
  });
});

describe('blockedText', () => {
  const COUNT_SENTENCE =
    'Tu respuesta rompe la regla «un animal con cuenta cero» en «Cuántos»: la cuenta no puede ser cero.';

  it('names the rule, the part that breaks it and that nothing saved (UC-16 E5.1)', () => {
    expect(blockedText([COUNT_OF_ZERO], COUNT_FIELD, 'Cuántos')).toBe(
      `${COUNT_SENTENCE} Todavía no se guardó nada.`,
    );
  });

  it('words a rule that it does not know and still names the field', () => {
    expect(blockedText([BLOCKING_RULE], SPECIES_FIELD, 'Especie')).toBe(
      'Tu respuesta rompe una regla de PACHA en «Especie». Todavía no se guardó nada.',
    );
  });

  it('names no field when the rule names another part than the field on screen', () => {
    expect(blockedText([COUNT_OF_ZERO], SPECIES_FIELD, 'Especie')).toBe(
      'Tu respuesta rompe la regla «un animal con cuenta cero»: la cuenta no puede ser cero. Todavía no se guardó nada.',
    );
  });

  it('names no field while the screen has not read its name', () => {
    expect(blockedText([BLOCKING_RULE], SPECIES_FIELD, undefined)).toBe(
      'Tu respuesta rompe una regla de PACHA. Todavía no se guardó nada.',
    );
  });

  it('says each sentence once, whatever the number of rules that give it', () => {
    expect(blockedText([COUNT_OF_ZERO, COUNT_OF_ZERO, BLOCKING_RULE], COUNT_FIELD, 'Cuántos')).toBe(
      `${COUNT_SENTENCE} Tu respuesta rompe una regla de PACHA. Todavía no se guardó nada.`,
    );
  });
});

describe('fieldsLeft', () => {
  it('subtracts what she answered and escalated, and never goes below zero', () => {
    expect(fieldsLeft(62, 9, 3)).toBe(50);
    expect(fieldsLeft(5, 4, 3)).toBe(0);
  });
});

it('reads the field of the scene', () => {
  expect(fieldOf(MAIN).reasons).toEqual(['flag']);
});

describe('the options of a standing that are no value of the field', () => {
  it.each([
    ['unknown', 'desconocido'],
    ['not visible', 'no se ve'],
  ])('names the option %s in Spanish', (option, name) => {
    expect(namesOf(SPECIES).labelOf(option)).toBe(name);
  });
});
