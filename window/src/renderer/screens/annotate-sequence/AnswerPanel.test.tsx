import { act, render, screen, within } from '@testing-library/react';
import { createRef } from 'react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import { CallOutcome } from '../../api/local-api.ts';
import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import type { FieldToAnswer, TrackView } from './answer-draft.ts';
import { ANSWER_TEXTS } from './answer-texts.ts';
import { COMMENT_TEXTS } from './changes-texts.ts';
import { AnswerArea } from './AnswerArea.tsx';
import {
  type AnnotationCore,
  ANNOTATOR,
  ASSIGNMENT,
  FIELD_IDS,
  FIELD_STATUSES,
  FIELDS,
  PERSON_TRACK,
  SEQUENCE,
  sequenceCore,
  SPECIES_CHOICES,
  TRACKS,
  VEHICLE_TRACK,
  required,
} from './fixtures.ts';
import type { SequenceToAnswer } from './sequence-view.ts';

// The panel's tests press no letter key, so the screen element that the keys listen on is empty.
const SCOPE = createRef<HTMLElement>();

const SEX = required(FIELDS[3]);
const MALE = required(SEX.choices[0]);

function arrange(
  options: {
    readonly sequence?: SequenceToAnswer | null;
    readonly fields?: readonly FieldToAnswer[];
    readonly core?: AnnotationCore;
  } = {},
): { readonly core: AnnotationCore; readonly view: ReturnType<typeof render> } {
  const sequence = options.sequence === undefined ? SEQUENCE : options.sequence;
  const core = options.core ?? sequenceCore({}, sequence, options.fields);
  const view = render(
    <LocalApiProvider api={core}>
      <AnswerArea
        annotator={ANNOTATOR}
        assignment={ASSIGNMENT}
        sequence={sequence}
        scope={SCOPE}
        noticeSlot={null}
        onNext={() => undefined}
      />
    </LocalApiProvider>,
  );
  return { core, view };
}

// Reads the panel once the fields of the batch arrive.
async function arranged(
  options: Parameters<typeof arrange>[0] = {},
): Promise<ReturnType<typeof arrange>> {
  const made = arrange(options);
  await screen.findByRole('region', { name: 'Especie' });
  return made;
}

const footer = (): HTMLElement => screen.getByLabelText('Acciones de la secuencia');

function group(name: string): HTMLElement {
  return screen.getByRole('radiogroup', { name });
}

const statusesWith = (done: readonly string[]): SequenceToAnswer['fields'] =>
  FIELD_STATUSES.map((status) =>
    done.includes(status.field) ? { ...status, progress: 'Done' as const } : status,
  );

describe('the band that names a missing field (UC-02 E8)', () => {
  it('stands where the area is when the canvas gives it no place', async () => {
    const core = sequenceCore({}, SEQUENCE);
    core.answer('/annotation/list_rule_violations', {
      outcome: CallOutcome.Done,
      answer: [
        {
          rule: 'asked field without an answer',
          field: FIELD_IDS.sex,
          track: required(TRACKS[0]).track,
          severity: 'Error',
        },
      ],
    });
    await arranged({ core });

    await userEvent.click(screen.getByRole('button', { name: /^Listo, siguiente/ }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Falta responder «Sexo». Elige un valor, «No se ve» o marca una duda: todavía no se guardó nada.',
    );
  });
});

describe('the panel reads the fields of her batch (UC-02 step 3)', () => {
  it('asks list_fields_to_answer once for her assignment and draws a card for each field', async () => {
    const { core } = await arranged();

    const reads = core.calls.filter((call) => call.path === '/annotation/list_fields_to_answer');
    expect(reads.map((call) => call.input)).toEqual([
      { annotator: ANNOTATOR, assignment: ASSIGNMENT },
    ]);
    for (const name of [
      ANSWER_TEXTS.tracksTitle,
      ANSWER_TEXTS.yourTitle,
      'Especie',
      ANSWER_TEXTS.fieldsTitle,
    ]) {
      expect(screen.getByRole('region', { name })).toBeVisible();
    }
    expect(screen.getByRole('radio', { name: ANSWER_TEXTS.tab })).toBeChecked();
    expect(screen.getByText('Lista de la organización · 12 valores')).toBeVisible();
  });

  it('shows a notice that the fields are being read before the core answers', () => {
    arrange();

    expect(screen.getByRole('status')).toHaveTextContent(ANSWER_TEXTS.loading);
  });

  it('shows why the read failed and reads again after «Volver a intentarlo»', async () => {
    const core = sequenceCore({}, SEQUENCE).answer('/annotation/list_fields_to_answer', {
      outcome: CallOutcome.CoreUnavailable,
    });
    arrange({ core });

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'PACHA no pudo leer los campos de tu lote. PACHA todavía no responde.',
    );
    core.answer('/annotation/list_fields_to_answer', {
      outcome: CallOutcome.Done,
      answer: [...FIELDS],
    });
    await userEvent.click(screen.getByRole('button', { name: ANSWER_TEXTS.retry }));

    expect(await screen.findByRole('region', { name: 'Especie' })).toBeVisible();
    expect(
      core.calls.filter((call) => call.path === '/annotation/list_fields_to_answer'),
    ).toHaveLength(2);
  });

  it('draws no panel while no sequence shows', () => {
    arrange({ sequence: null });

    expect(screen.queryByRole('region', { name: 'Especie' })).toBeNull();
  });

  it('reads the list again once for a sequence that names a field or a value it lacks', async () => {
    const lacking: SequenceToAnswer = {
      ...SEQUENCE,
      sequence: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f600099',
      fields: [...SEQUENCE.fields, { field: 'a-new-field', progress: 'Missing', choices: [] }],
    };
    const core = sequenceCore({}, SEQUENCE);
    const { view } = await arranged({ core });
    const reads = (): number =>
      core.calls.filter((call) => call.path === '/annotation/list_fields_to_answer').length;
    expect(reads()).toBe(1);
    // The second answer renames the sex, so its card shows that the second read ended. It still
    // lacks the new field, since the core answers the same list.
    core.answer('/annotation/list_fields_to_answer', {
      outcome: CallOutcome.Done,
      answer: FIELDS.map((field) =>
        field.field === FIELD_IDS.sex ? { ...field, name: 'Sexo del animal' } : field,
      ),
    });

    view.rerender(
      <LocalApiProvider api={core}>
        <AnswerArea
          annotator={ANNOTATOR}
          assignment={ASSIGNMENT}
          sequence={lacking}
          scope={SCOPE}
          noticeSlot={null}
          onNext={() => undefined}
        />
      </LocalApiProvider>,
    );

    await screen.findByRole('radiogroup', { name: 'Sexo del animal' });
    // A third read would start in an effect of the render that shows this answer, so the act
    // runs that effect before the count.
    await act(async () => {
      await Promise.resolve();
    });
    expect(reads()).toBe(2);
  });
});

describe('she selects one animal or several (UC-02 step 3)', () => {
  it('starts with the first animal selected and says that nothing is answered yet', async () => {
    await arranged();

    const rows = within(screen.getByRole('list', { name: ANSWER_TEXTS.tracksList })).getAllByRole(
      'checkbox',
    );
    expect(rows.map((row) => (row as HTMLInputElement).checked)).toEqual([true, false, false]);
    expect(screen.getByText(ANSWER_TEXTS.noSpeciesYet)).toBeVisible();
    expect(screen.getByText(ANSWER_TEXTS.selectionHint)).toBeVisible();
  });

  it('applies one choice to the one animal that is selected', async () => {
    await arranged();

    await userEvent.click(
      within(group('Los primeros de la lista')).getByRole('radio', { name: /Tapir de montaña/ }),
    );

    const yours = screen.getByRole('region', { name: ANSWER_TEXTS.yourTitle });
    expect(within(yours).getByText('Cuántos 1, de las pistas')).toBeVisible();
    expect(within(yours).getByText('Tapir de montaña')).toBeVisible();
    expect(screen.getByRole('checkbox', { name: /Animal 1 Tapir de montaña/ })).toBeChecked();
    expect(screen.getByRole('checkbox', { name: /Animal 2 sin especie/ })).not.toBeChecked();
  });

  it('applies one choice to every animal that she selects, and counts them from the tracks', async () => {
    await arranged();
    await userEvent.click(screen.getByRole('button', { name: ANSWER_TEXTS.markAll }));

    await userEvent.click(
      within(group('Los primeros de la lista')).getByRole('radio', { name: /Tapir de montaña/ }),
    );

    const yours = screen.getByRole('region', { name: ANSWER_TEXTS.yourTitle });
    expect(within(yours).getByText('Cuántos 3, de las pistas')).toBeVisible();
    expect(within(yours).getByText('Animal 1, Animal 2, Animal 3')).toBeVisible();
    expect(footer()).toHaveTextContent('Especie, Cuántos');
    expect(footer()).toHaveTextContent('Falta: Qué hace, Sexo');
    expect(screen.getByRole('button', { name: ANSWER_TEXTS.markNone })).toBeVisible();
  });

  it('counts each species apart', async () => {
    await arranged();
    const first = group('Los primeros de la lista');
    await userEvent.click(within(first).getByRole('radio', { name: /Tapir de montaña/ }));
    await userEvent.click(screen.getByRole('checkbox', { name: /Animal 1/ }));
    await userEvent.click(screen.getByRole('checkbox', { name: /Animal 2/ }));

    await userEvent.click(within(first).getByRole('radio', { name: /Oso andino/ }));

    const yours = screen.getByRole('region', { name: ANSWER_TEXTS.yourTitle });
    expect(within(yours).getAllByText('Cuántos 1, de las pistas')).toHaveLength(2);
    expect(within(yours).getByText('Oso andino')).toBeVisible();
  });

  it('shows a mixed choice when the selected animals answered differently', async () => {
    await arranged();
    await userEvent.click(within(group('Sexo')).getByRole('radio', { name: 'Macho' }));
    await userEvent.click(screen.getByRole('checkbox', { name: /Animal 2/ }));

    expect(within(group('Sexo')).getByRole('radio', { name: 'Macho' })).not.toBeChecked();
    expect(within(group('Sexo')).getByRole('radio', { name: 'Macho' })).toHaveAttribute(
      'data-mixed',
    );
    expect(screen.getByText(new RegExp(ANSWER_TEXTS.mixed))).toBeVisible();
  });

  it('asks for a selection when none is left, and disables the choices', async () => {
    await arranged();

    await userEvent.click(screen.getByRole('checkbox', { name: /Animal 1/ }));

    expect(screen.getByText(ANSWER_TEXTS.noSelection)).toBeVisible();
    expect(within(group('Sexo')).getByRole('radio', { name: 'Macho' })).toBeDisabled();
    expect(
      within(group('Los primeros de la lista')).getByRole('radio', { name: /Tapir de montaña/ }),
    ).toBeDisabled();
  });

  it('says that a sequence without tracks has none to select', async () => {
    await arranged({ sequence: { ...SEQUENCE, tracks: [] } });

    expect(screen.getByText(ANSWER_TEXTS.noTracks)).toBeVisible();
    expect(footer()).not.toHaveTextContent('Falta');
  });

  it('offers no «Marcar todas» for one animal', async () => {
    await arranged({ sequence: { ...SEQUENCE, tracks: [required(TRACKS[0])] } });

    expect(screen.queryByRole('button', { name: ANSWER_TEXTS.markAll })).toBeNull();
  });
});

describe('a field with several values (D-688)', () => {
  it('keeps each value that she marks and lets her unmark one', async () => {
    await arranged();
    const behaviour = (): HTMLElement => screen.getByRole('toolbar', { name: 'Qué hace' });

    await userEvent.click(within(behaviour()).getByRole('button', { name: 'Camina' }));
    await userEvent.click(within(behaviour()).getByRole('button', { name: 'Come' }));

    expect(within(behaviour()).getByRole('button', { name: 'Camina' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    expect(within(behaviour()).getByRole('button', { name: 'Come' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    expect(
      within(screen.getByRole('region', { name: ANSWER_TEXTS.yourTitle })).getByText(
        'Qué hace: Camina, Come',
      ),
    ).toBeVisible();

    await userEvent.click(within(behaviour()).getByRole('button', { name: 'Camina' }));

    expect(within(behaviour()).getByRole('button', { name: 'Camina' })).toHaveAttribute(
      'aria-pressed',
      'false',
    );
    expect(within(behaviour()).getByRole('button', { name: 'Come' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
  });

  it('says that a value left unmarked counts as not seen', async () => {
    await arranged();

    expect(screen.getByText(new RegExp(ANSWER_TEXTS.severalNote))).toBeVisible();
  });

  it('shows the definition of a value in one line and ties it to the value', async () => {
    await arranged();

    const walks = within(screen.getByRole('toolbar', { name: 'Qué hace' })).getByRole('button', {
      name: 'Camina',
    });

    expect(screen.getByText('Avanza al paso.')).toBeVisible();
    expect(walks).toHaveAccessibleDescription(/Avanza al paso\./);
  });

  it('shows a Spanish translation of a definition when the author gave one', async () => {
    const fields = FIELDS.map((field) =>
      field.field === FIELD_IDS.behaviour
        ? {
            ...field,
            choices: field.choices.map((choice, index) =>
              index === 0
                ? {
                    ...choice,
                    definition: 'Moves at a walk.',
                    definition_translations: [
                      { language: 'Spanish' as const, text: 'Avanza despacio.' },
                    ],
                  }
                : choice,
            ),
          }
        : field,
    );
    await arranged({ fields });

    expect(screen.getByText('Avanza despacio.')).toBeVisible();
    expect(screen.queryByText('Moves at a walk.')).toBeNull();
  });
});

describe('«No se ve» is an answer that counts (D-564)', () => {
  it('marks it on the field and shows it in her answer', async () => {
    await arranged();

    await userEvent.click(
      within(group('Sexo')).getByRole('radio', { name: ANSWER_TEXTS.notVisible }),
    );

    expect(
      within(group('Sexo')).getByRole('radio', { name: ANSWER_TEXTS.notVisible }),
    ).toBeChecked();
    const yours = screen.getByRole('region', { name: ANSWER_TEXTS.yourTitle });
    expect(yours).toHaveTextContent('Sexo: No se ve');
    expect(footer()).not.toHaveTextContent('Falta: Sexo');
  });

  it('says beside the choices that it counts and that a doubt goes to an expert', async () => {
    await arranged();

    expect(screen.getAllByText(ANSWER_TEXTS.notVisibleNote)).toHaveLength(2);
    expect(group('Sexo')).toHaveAccessibleDescription(new RegExp(ANSWER_TEXTS.notVisibleNote));
  });

  it('marks «No se ve» for the species with its own button, and takes it away on a second press', async () => {
    await arranged();
    const hidden = within(screen.getByRole('region', { name: 'Especie' })).getByRole('button', {
      name: ANSWER_TEXTS.notVisible,
    });

    await userEvent.click(hidden);
    expect(hidden).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('region', { name: ANSWER_TEXTS.yourTitle })).toHaveTextContent(
      'No se ve',
    );

    await userEvent.click(hidden);
    expect(hidden).toHaveAttribute('aria-pressed', 'false');
  });

  it('marks the species button as mixed when only some selected animals have «No se ve»', async () => {
    await arranged();
    const hidden = within(screen.getByRole('region', { name: 'Especie' })).getByRole('button', {
      name: ANSWER_TEXTS.notVisible,
    });
    await userEvent.click(hidden);

    await userEvent.click(screen.getByRole('checkbox', { name: /Animal 2/ }));

    expect(hidden).toHaveAttribute('aria-pressed', 'mixed');
  });

  it('replaces the answer of a field that she marked before', async () => {
    await arranged();
    await userEvent.click(within(group('Sexo')).getByRole('radio', { name: 'Macho' }));

    await userEvent.click(
      within(group('Sexo')).getByRole('radio', { name: ANSWER_TEXTS.notVisible }),
    );
    expect(within(group('Sexo')).getByRole('radio', { name: 'Macho' })).not.toBeChecked();

    await userEvent.click(within(group('Sexo')).getByRole('radio', { name: 'Hembra' }));
    expect(
      within(group('Sexo')).getByRole('radio', { name: ANSWER_TEXTS.notVisible }),
    ).not.toBeChecked();
  });
});

describe('a field that depends on another (D-805)', () => {
  it('asks the species with the sex while the species is not Final', async () => {
    await arranged();

    const cards = screen.getAllByRole('region').map((card) => card.getAttribute('aria-label'));
    expect(cards.indexOf('Especie')).toBeLessThan(cards.indexOf(ANSWER_TEXTS.fieldsTitle));
    expect(screen.getByRole('searchbox', { name: ANSWER_TEXTS.searchLabel })).toBeVisible();
    expect(within(group('Sexo')).getByRole('radio', { name: 'Macho' })).toBeEnabled();
  });

  it('shows a species that is Done as done, asks only the sex and counts the species as answered', async () => {
    await arranged({ sequence: { ...SEQUENCE, fields: statusesWith([FIELD_IDS.species]) } });

    const species = screen.getByRole('region', { name: 'Especie' });
    expect(within(species).getByText(ANSWER_TEXTS.done)).toBeVisible();
    expect(within(species).queryByRole('searchbox')).toBeNull();
    expect(within(group('Sexo')).getByRole('radio', { name: 'Macho' })).toBeEnabled();
    expect(footer()).toHaveTextContent('Especie, Cuántos');
    expect(footer()).toHaveTextContent('Falta: Qué hace, Sexo');
    // The panel sends her to the list only while the list shows, and names no «sin especie» for
    // a species that is Final (UC-02 step 2).
    expect(screen.queryByText(ANSWER_TEXTS.noSpeciesYet)).toBeNull();
    expect(screen.queryByText(ANSWER_TEXTS.noSpecies)).toBeNull();
  });

  it('writes her other answers under «Especie resuelta» while the species is Done', async () => {
    await arranged({ sequence: { ...SEQUENCE, fields: statusesWith([FIELD_IDS.species]) } });

    await userEvent.click(within(group('Sexo')).getByRole('radio', { name: 'Macho' }));

    const yours = screen.getByRole('region', { name: ANSWER_TEXTS.yourTitle });
    expect(within(yours).getByText(ANSWER_TEXTS.speciesDoneGroup)).toBeVisible();
    expect(within(yours).queryByText(ANSWER_TEXTS.withoutSpecies)).toBeNull();
    expect(yours).toHaveTextContent('Sexo: Macho');
  });
});

describe('a field that is Done asks nothing', () => {
  it('draws the field as done, with no value to choose', async () => {
    await arranged({ sequence: { ...SEQUENCE, fields: statusesWith([FIELD_IDS.sex]) } });

    expect(screen.queryByRole('radiogroup', { name: 'Sexo' })).toBeNull();
    const card = screen.getByRole('region', { name: ANSWER_TEXTS.fieldsTitle });
    expect(within(card).getByText(ANSWER_TEXTS.doneNote)).toBeVisible();
    expect(footer()).toHaveTextContent('Especie');
    expect(footer()).not.toHaveTextContent('Falta: Sexo');
  });
});

describe('the species field (UC-02 step 3)', () => {
  const species = (): HTMLElement => screen.getByRole('region', { name: 'Especie' });

  it('puts her recent answers first, the latest at the head', async () => {
    await arranged();

    const recent = within(group(ANSWER_TEXTS.recent)).getAllByRole('radio');

    expect(recent.map((chip) => chip.textContent)).toEqual([
      'Tapir de montaña',
      'Venado de cola blanca',
      'Zorro andino',
    ]);
  });

  it('lists the values that the coordination shows first, with the scientific name and the rank', async () => {
    await arranged();

    const rows = within(group(ANSWER_TEXTS.firstOfList)).getAllByRole('radio');

    expect(rows).toHaveLength(9);
    expect(rows[0]).toHaveTextContent('Tapir de montaña');
    expect(rows[0]).toHaveTextContent('Tapirus pinchaque');
    expect(rows[0]).toHaveTextContent('especie');
    expect(
      within(group(ANSWER_TEXTS.firstOfList)).getByRole('radio', { name: /Felinos pequeños/ }),
    ).toHaveTextContent('género');
    expect(
      within(group(ANSWER_TEXTS.firstOfList)).getByRole('radio', { name: /Aves/ }),
    ).toHaveTextContent('clase');
    expect(screen.getByText(ANSWER_TEXTS.firstNote)).toBeVisible();
  });

  it('lists every value marked shown first, and gives the keys 1 to 9 to the first nine only', async () => {
    const choices = SPECIES_CHOICES.map((choice, index) =>
      index < 10 ? { ...choice, shown_first: true } : choice,
    );
    const fields = FIELDS.map((field) =>
      field.field === FIELD_IDS.species ? { ...field, choices } : field,
    );
    await arranged({ fields });
    const rows = within(group(ANSWER_TEXTS.firstOfList)).getAllByRole('radio');

    expect(rows).toHaveLength(10);
    expect(rows.map((row) => row.getAttribute('aria-keyshortcuts'))).toEqual([
      '1',
      '2',
      '3',
      '4',
      '5',
      '6',
      '7',
      '8',
      '9',
      null,
    ]);
    expect(required(rows[9])).toHaveTextContent('Águila mora');
    required(rows[0]).focus();
    await userEvent.keyboard('9');
    expect(screen.getByRole('checkbox', { name: /Animal 1 Aves/ })).toBeChecked();
    await userEvent.click(required(rows[9]));
    expect(screen.getByRole('checkbox', { name: /Animal 1 Águila mora/ })).toBeChecked();
  });

  it('searches the whole list by name without regard to accents, and by scientific name', async () => {
    await arranged();
    const search = screen.getByRole('searchbox', { name: ANSWER_TEXTS.searchLabel });

    await userEvent.type(search, 'aguila');
    expect(within(group(ANSWER_TEXTS.results)).getAllByRole('radio')).toHaveLength(1);
    expect(
      within(group(ANSWER_TEXTS.results)).getByRole('radio', { name: /Águila mora/ }),
    ).toBeVisible();
    expect(screen.queryByRole('radiogroup', { name: ANSWER_TEXTS.recent })).toBeNull();

    await userEvent.clear(search);
    await userEvent.type(search, 'pinchaque');
    expect(
      within(group(ANSWER_TEXTS.results)).getByRole('radio', { name: /Tapir de montaña/ }),
    ).toBeVisible();
  });

  it('chooses a value of a rank above the species, since the answer reaches only that rank', async () => {
    await arranged();
    await userEvent.type(
      screen.getByRole('searchbox', { name: ANSWER_TEXTS.searchLabel }),
      'mustelidae',
    );

    await userEvent.click(
      within(group(ANSWER_TEXTS.results)).getByRole('radio', { name: /Comadrejas/ }),
    );

    expect(screen.getByRole('region', { name: ANSWER_TEXTS.yourTitle })).toHaveTextContent(
      'Comadrejas y afines',
    );
    expect(screen.getByText(new RegExp('elige un género, una familia o un orden'))).toBeVisible();
  });

  it('says when no value matches', async () => {
    await arranged();

    await userEvent.type(screen.getByRole('searchbox', { name: ANSWER_TEXTS.searchLabel }), 'zzz');

    expect(screen.getByText(ANSWER_TEXTS.noResults)).toBeVisible();
  });

  it('chooses the value of a recent answer with one press', async () => {
    await arranged();

    await userEvent.click(
      within(group(ANSWER_TEXTS.recent)).getByRole('radio', { name: 'Zorro andino' }),
    );

    expect(screen.getByRole('checkbox', { name: /Animal 1 Zorro andino/ })).toBeChecked();
  });

  it('chooses the nth value of the first list with the key n while the focus is in the card', async () => {
    await arranged();
    required(within(group(ANSWER_TEXTS.firstOfList)).getAllByRole('radio')[0]).focus();

    await userEvent.keyboard('2');

    expect(screen.getByRole('checkbox', { name: /Animal 1 Oso andino/ })).toBeChecked();
  });

  it('ignores a digit while no animal is selected', async () => {
    await arranged();
    await userEvent.click(screen.getByRole('checkbox', { name: /Animal 1/ }));
    required(within(group(ANSWER_TEXTS.firstOfList)).getAllByRole('radio')[0]).focus();

    await userEvent.keyboard('2');

    expect(screen.getByRole('region', { name: ANSWER_TEXTS.yourTitle })).toHaveTextContent(
      ANSWER_TEXTS.noSpeciesYet,
    );
  });

  it('leaves a digit typed in the search box as text', async () => {
    await arranged();
    const search = screen.getByRole('searchbox', { name: ANSWER_TEXTS.searchLabel });

    await userEvent.type(search, '2');

    expect(search).toHaveValue('2');
    expect(screen.getByRole('checkbox', { name: /Animal 1 sin especie/ })).toBeChecked();
  });

  it('moves the focus to the search with «/» and leaves the key alone inside a text box', async () => {
    await arranged();
    within(group('Sexo')).getByRole('radio', { name: 'Macho' }).focus();

    await userEvent.keyboard('/');
    expect(screen.getByRole('searchbox', { name: ANSWER_TEXTS.searchLabel })).toHaveFocus();
    expect(screen.getByRole('searchbox', { name: ANSWER_TEXTS.searchLabel })).toHaveValue('');

    await userEvent.keyboard('/');
    expect(screen.getByRole('searchbox', { name: ANSWER_TEXTS.searchLabel })).toHaveValue('/');
  });

  it('names the species by its Spanish translation when the author gave one', async () => {
    const choices = SPECIES_CHOICES.map((choice, index) =>
      index === 0
        ? {
            ...choice,
            name: 'Mountain tapir',
            name_translations: [{ language: 'Spanish' as const, text: 'Tapir de montaña' }],
          }
        : choice,
    );
    const fields = FIELDS.map((field) =>
      field.field === FIELD_IDS.species ? { ...field, choices } : field,
    );
    await arranged({ fields });

    expect(within(species()).getAllByText('Tapir de montaña').length).toBeGreaterThan(0);
    expect(within(species()).queryByText('Mountain tapir')).toBeNull();
  });
});

describe('the fields the panel cannot ask by value', () => {
  it('draws the count from the tracks and never as a box to type in', async () => {
    await arranged();

    expect(screen.queryByRole('spinbutton', { name: 'Cuántos' })).toBeNull();
    expect(screen.queryByRole('radiogroup', { name: 'Cuántos' })).toBeNull();
  });

  it('lets her type a number that the organisation added, within its range', async () => {
    const tail: FieldToAnswer = {
      ...required(FIELDS[1]),
      field: 'tail',
      name: 'Largo de la cola',
      depends_on: [],
      unit: 'cm',
      range: { lowest: 0, highest: 200 },
    };
    await arranged({
      fields: [...FIELDS, tail],
      sequence: {
        ...SEQUENCE,
        fields: [...SEQUENCE.fields, { field: 'tail', progress: 'Missing', choices: [] }],
      },
    });
    const box = screen.getByRole('spinbutton', { name: 'Largo de la cola' });

    await userEvent.type(box, '42');

    expect(box).toHaveValue(42);
    expect(box).toHaveAttribute('min', '0');
    expect(box).toHaveAttribute('max', '200');
    expect(screen.getByRole('region', { name: ANSWER_TEXTS.yourTitle })).toHaveTextContent(
      'Largo de la cola: 42 cm',
    );
    expect(screen.getByText(/Entre 0 y 200/)).toBeVisible();

    await userEvent.clear(box);
    expect(screen.getByRole('region', { name: ANSWER_TEXTS.yourTitle })).not.toHaveTextContent(
      'Largo de la cola',
    );
  });

  it('says that the selected animals hold different numbers', async () => {
    const tail: FieldToAnswer = {
      ...required(FIELDS[1]),
      field: 'tail',
      name: 'Largo de la cola',
      depends_on: [],
      unit: 'cm',
    };
    await arranged({
      fields: [...FIELDS, tail],
      sequence: {
        ...SEQUENCE,
        fields: [...SEQUENCE.fields, { field: 'tail', progress: 'Missing', choices: [] }],
      },
    });
    const box = screen.getByRole('spinbutton', { name: 'Largo de la cola' });
    await userEvent.type(box, '40');
    await userEvent.click(screen.getByRole('checkbox', { name: /Animal 2/ }));

    expect(box).toHaveValue(null);
    expect(screen.getByText(ANSWER_TEXTS.mixed)).toBeVisible();
  });

  it('lets her answer «No se ve» for a number that the media do not show', async () => {
    const tail: FieldToAnswer = {
      ...required(FIELDS[1]),
      field: 'tail',
      name: 'Largo de la cola',
      depends_on: [],
      unit: 'cm',
    };
    await arranged({
      fields: [...FIELDS, tail],
      sequence: {
        ...SEQUENCE,
        tracks: [required(TRACKS[0])],
        fields: [...SEQUENCE.fields, { field: 'tail', progress: 'Missing', choices: [] }],
      },
    });
    const section = screen.getByRole('group', { name: 'Largo de la cola' });
    const hidden = within(section).getByRole('button', { name: ANSWER_TEXTS.notVisible });
    const box = within(section).getByRole('spinbutton');
    expect(footer()).toHaveTextContent('Falta: Especie, Cuántos, Qué hace, Sexo, Largo de la cola');
    await userEvent.type(box, '42');

    await userEvent.click(hidden);

    expect(hidden).toHaveAttribute('aria-pressed', 'true');
    expect(hidden).toHaveAccessibleDescription(new RegExp(ANSWER_TEXTS.notVisibleNote));
    expect(box).toHaveValue(null);
    expect(screen.getByRole('region', { name: ANSWER_TEXTS.yourTitle })).toHaveTextContent(
      'Largo de la cola: No se ve',
    );
    expect(footer()).toHaveTextContent('Falta: Especie, Cuántos, Qué hace, Sexo');
    expect(footer()).not.toHaveTextContent(/Falta:.*Largo de la cola/u);
    expect(footer()).toHaveTextContent('Largo de la cola');

    await userEvent.type(box, '7');
    expect(hidden).toHaveAttribute('aria-pressed', 'false');
    expect(box).toHaveValue(7);
    await userEvent.click(hidden);
    expect(hidden).toHaveAttribute('aria-pressed', 'true');
    await userEvent.click(hidden);
    expect(hidden).toHaveAttribute('aria-pressed', 'false');
  });

  it('says that the individual has no screen yet and leaves it out of the missing fields', async () => {
    const who: FieldToAnswer = {
      ...SEX,
      field: 'who',
      name: 'Individuo',
      kind: 'individual',
      choices: [],
    };
    await arranged({
      fields: [...FIELDS, who],
      sequence: {
        ...SEQUENCE,
        fields: [...SEQUENCE.fields, { field: 'who', progress: 'Missing', choices: [] }],
      },
    });

    expect(screen.getByText(ANSWER_TEXTS.notBuilt)).toBeVisible();
    expect(footer()).not.toHaveTextContent('Individuo');
  });
});

describe('her saved answers show when she opens the sequence again', () => {
  it('starts from the answers that the tracks carry', async () => {
    const track: TrackView = {
      ...required(TRACKS[0]),
      field_answers: [
        {
          field: FIELD_IDS.species,
          kind: 'value',
          value: required(SPECIES_CHOICES[0]).value,
          doubt: null,
          model: null,
          origin: 'ChosenByAnnotator',
        },
        {
          field: FIELD_IDS.sex,
          kind: 'value',
          value: MALE.value,
          doubt: null,
          model: null,
          origin: 'ChosenByAnnotator',
        },
      ],
      behaviour_spans: [
        { behaviour: required(required(FIELDS[2]).choices[0]).value, start: 'PT0S', end: 'PT2S' },
      ],
    };
    await arranged({ sequence: { ...SEQUENCE, tracks: [track] } });

    expect(within(group('Sexo')).getByRole('radio', { name: 'Macho' })).toBeChecked();
    expect(
      within(screen.getByRole('toolbar', { name: 'Qué hace' })).getByRole('button', {
        name: 'Camina',
      }),
    ).toHaveAttribute('aria-pressed', 'true');
    expect(footer()).toHaveTextContent('Especie, Cuántos, Qué hace, Sexo');
    expect(footer()).not.toHaveTextContent('Falta');
  });
});

describe('a person or a vehicle takes no field (frame 490:948)', () => {
  const yours = (): HTMLElement => screen.getByRole('region', { name: ANSWER_TEXTS.yourTitle });

  it('lists the person without a box and selects the animal only', async () => {
    await arranged({ sequence: { ...SEQUENCE, tracks: [required(TRACKS[0]), PERSON_TRACK] } });

    const list = screen.getByRole('list', { name: ANSWER_TEXTS.tracksList });
    expect(within(list).getAllByRole('checkbox')).toHaveLength(1);
    expect(within(list).getByText('Persona 2')).toBeVisible();
    expect(screen.queryByRole('button', { name: ANSWER_TEXTS.markAll })).toBeNull();
    expect(within(group('Sexo')).getByRole('radio', { name: 'Macho' })).toBeEnabled();
  });

  it('counts the person from the track and says that it takes no field', async () => {
    await arranged({
      sequence: { ...SEQUENCE, tracks: [required(TRACKS[0]), PERSON_TRACK, VEHICLE_TRACK] },
    });

    expect(within(yours()).getByText('Persona')).toBeVisible();
    expect(within(yours()).getByText('Vehículo')).toBeVisible();
    expect(within(yours()).getAllByText('Cuántos 1, de las pistas')).toHaveLength(2);
    expect(within(yours()).getByText(ANSWER_TEXTS.noFieldsOfPeople)).toBeVisible();
    expect(within(yours()).getByText(ANSWER_TEXTS.peopleNotPublic)).toBeVisible();
  });

  it('says nothing of people or of not public photos while the sequence holds animals only', async () => {
    await arranged({});

    expect(within(yours()).queryByText(ANSWER_TEXTS.noFieldsOfPeople)).toBeNull();
    expect(within(yours()).queryByText(ANSWER_TEXTS.peopleNotPublic)).toBeNull();
  });

  it('writes no hint on the count while no animal has a species, as the state «Personas» draws', async () => {
    await arranged({
      sequence: { ...SEQUENCE, tracks: [required(TRACKS[0]), PERSON_TRACK, VEHICLE_TRACK] },
    });

    expect(within(yours()).getByText(ANSWER_TEXTS.noSpeciesYet)).toBeVisible();
    expect(screen.queryByText(ANSWER_TEXTS.countHint('Cuántos'))).toBeNull();
  });

  it('writes no hint on the count for a sequence that holds only a person', async () => {
    await arranged({ sequence: { ...SEQUENCE, tracks: [PERSON_TRACK] } });

    expect(within(yours()).getByText('Cuántos 1, de las pistas')).toBeVisible();
    expect(screen.queryByText(ANSWER_TEXTS.countHint('Cuántos'))).toBeNull();
  });

  it('writes the hint once under all the boxes when an animal has a species and a person is there', async () => {
    await arranged({ sequence: { ...SEQUENCE, tracks: [required(TRACKS[0]), PERSON_TRACK] } });

    await userEvent.click(
      within(group('Los primeros de la lista')).getByRole('radio', { name: /Tapir de montaña/ }),
    );

    const hint = within(yours()).getByText(ANSWER_TEXTS.countHint('Cuántos'));
    expect(hint).toBeVisible();
    // The camera setup mark stands above the note on persons, which says what the mark is for,
    // and after the hint comes only the comment (frames 47:3888 and 490:948).
    const mark = within(yours()).getByRole('checkbox', { name: COMMENT_TEXTS.cameraSetup });
    expect(mark.parentElement?.nextElementSibling).toHaveTextContent(ANSWER_TEXTS.teamAtCamera);
    expect(hint.nextElementSibling).toBe(
      within(yours()).getByRole('button', { name: COMMENT_TEXTS.add }).parentElement,
    );
  });

  it('leaves the person out of the missing fields once the animal has every answer', async () => {
    await arranged({ sequence: { ...SEQUENCE, tracks: [required(TRACKS[0]), PERSON_TRACK] } });

    await userEvent.click(
      within(group('Los primeros de la lista')).getByRole('radio', { name: /Tapir de montaña/ }),
    );
    const behaviour = screen.getByRole('toolbar', { name: 'Qué hace' });
    await userEvent.click(within(behaviour).getByRole('button', { name: 'Camina' }));
    await userEvent.click(within(group('Sexo')).getByRole('radio', { name: 'Macho' }));

    expect(footer()).toHaveTextContent('Especie, Cuántos, Qué hace, Sexo');
    expect(footer()).not.toHaveTextContent('Falta');
    expect(yours()).not.toHaveTextContent('Persona 2 Sexo');
  });

  it('asks nothing of a sequence that holds only a person', async () => {
    await arranged({ sequence: { ...SEQUENCE, tracks: [PERSON_TRACK] } });

    expect(within(yours()).getByText('Persona')).toBeVisible();
    expect(screen.queryByText(ANSWER_TEXTS.noSpeciesYet)).toBeNull();
    expect(screen.queryByText(ANSWER_TEXTS.noSelection)).toBeNull();
    expect(footer()).not.toHaveTextContent('Falta');
    expect(within(group('Sexo')).getByRole('radio', { name: 'Macho' })).toBeDisabled();
  });

  it('keeps an answer that the core holds for a person out of the draft', async () => {
    const answered: TrackView = {
      ...PERSON_TRACK,
      field_answers: [
        {
          field: FIELD_IDS.sex,
          kind: 'value',
          value: MALE.value,
          doubt: null,
          model: null,
          origin: 'ChosenByAnnotator',
        },
      ],
    };
    await arranged({ sequence: { ...SEQUENCE, tracks: [required(TRACKS[0]), answered] } });

    expect(yours()).not.toHaveTextContent('Sexo: Macho');
  });
});
