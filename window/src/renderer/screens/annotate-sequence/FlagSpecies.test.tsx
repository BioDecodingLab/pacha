import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createRef } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { type OperationInput, type OperationPath } from '../../api/local-api.ts';
import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import type { FieldToAnswer } from './answer-draft.ts';
import { ANSWER_TEXTS } from './answer-texts.ts';
import { DOUBT_TEXTS } from './changes-texts.ts';
import { AnswerArea } from './AnswerArea.tsx';
import {
  type AnnotationCore,
  ANNOTATOR,
  ASSIGNMENT,
  FIELD_IDS,
  FIELD_STATUSES,
  FIELDS,
  SEQUENCE,
  sequenceCore,
  SPECIES_CHOICES,
  TRACKS,
  required,
} from './fixtures.ts';
import type { SequenceToAnswer } from './sequence-view.ts';
import { TEXTS } from './texts.ts';

// The panel's tests press no letter key, so the screen element that the keys listen on is empty.
const SCOPE = createRef<HTMLElement>();

const RECORD = '/annotation/record_sequence_answers';
const CHECK = '/annotation/list_rule_violations';

const [ONE] = TRACKS.map((track) => track.track) as [string];
const TAPIR = required(SPECIES_CHOICES[0]);
const rankOf = (rank: string) => required(SPECIES_CHOICES.find((choice) => choice.rank === rank));
const GENUS = rankOf('genus');
const FAMILY = rankOf('family');
const PERSON_ONLY: SequenceToAnswer = { ...SEQUENCE, tracks: [] };

function arrange(
  options: {
    readonly sequence?: SequenceToAnswer;
    readonly fields?: readonly FieldToAnswer[];
  } = {},
): AnnotationCore {
  const sequence = options.sequence ?? SEQUENCE;
  const core = sequenceCore({}, sequence, options.fields);
  render(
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
  return core;
}

// Waits for the fields of the batch, which the panel reads before it draws a card.
async function arranged(options: Parameters<typeof arrange>[0] = {}): Promise<AnnotationCore> {
  const core = arrange(options);
  await screen.findByRole('region', { name: 'Especie' });
  return core;
}

afterEach(() => {
  vi.restoreAllMocks();
});

const flagRow = (): HTMLElement => screen.getByRole('button', { name: ANSWER_TEXTS.flagTitle });
const doubtAct = (): HTMLElement => screen.getByRole('button', { name: /^Duda/u });
const doneAct = (): HTMLElement => screen.getByRole('button', { name: /^Listo, siguiente/u });
const yours = (): HTMLElement => screen.getByRole('region', { name: ANSWER_TEXTS.yourTitle });
const track = (name: string): HTMLElement =>
  screen.getByRole('checkbox', { name: new RegExp(name, 'u') });

function inputOf<P extends OperationPath>(core: AnnotationCore, path: P): OperationInput<P> {
  const [call] = core.calls.filter((one) => one.path === path);
  return required(call).input as OperationInput<P>;
}

function speciesAnswerOn(core: AnnotationCore, trackId: string): unknown {
  const answer = inputOf(core, RECORD).answer;
  const given = required(answer.track_answers.find((one) => one.track === trackId));
  return given.field_answers.find((one) => one.field === FIELD_IDS.species);
}

describe('she flags the species of an animal she cannot name (UC-02 V2)', () => {
  it('draws the row «No sé qué animal es» unpressed, with its hint and no note', async () => {
    await arranged();

    expect(flagRow()).toHaveAttribute('aria-pressed', 'false');
    expect(flagRow()).toHaveAccessibleDescription(ANSWER_TEXTS.flagHint);
    expect(screen.queryByText(ANSWER_TEXTS.flagNote)).toBeNull();
  });

  it('flags the selected animal when she presses the row, and says that a flag is no vote', async () => {
    await arranged();

    await userEvent.click(flagRow());

    expect(flagRow()).toHaveAttribute('aria-pressed', 'true');
    expect(flagRow().parentElement).toHaveAttribute('data-state', 'on');
    expect(screen.getByText(ANSWER_TEXTS.flagNote)).toBeVisible();
    expect(flagRow()).toHaveAccessibleDescription(
      `${ANSWER_TEXTS.flagHint} ${ANSWER_TEXTS.flagNote}`,
    );
  });

  it('shows the flag in the list of tracks and in «Tu respuesta», where the count still comes from the tracks', async () => {
    await arranged();

    await userEvent.click(flagRow());

    expect(track('Animal 1')).toHaveAccessibleName(/Animal 1 con duda/u);
    expect(within(yours()).getByText(ANSWER_TEXTS.doubt)).toBeVisible();
    expect(within(yours()).getByText('Cuántos 1, de las pistas')).toBeVisible();
    expect(within(yours()).getByText(/^Cuántos sale de las pistas/u)).toBeVisible();
    expect(within(yours()).queryByText(ANSWER_TEXTS.noSpeciesYet)).toBeNull();
  });

  it('takes the flag off when she presses the row again', async () => {
    await arranged();
    await userEvent.click(flagRow());

    await userEvent.click(flagRow());

    expect(flagRow()).toHaveAttribute('aria-pressed', 'false');
    expect(screen.queryByText(ANSWER_TEXTS.flagNote)).toBeNull();
    expect(within(yours()).queryByText(ANSWER_TEXTS.doubt)).toBeNull();
  });

  it('gives way to a value that she chooses in the list, which takes the flag off', async () => {
    await arranged();
    await userEvent.click(flagRow());

    const first = screen.getByRole('radiogroup', { name: ANSWER_TEXTS.firstOfList });
    await userEvent.click(within(first).getByRole('radio', { name: /Tapir de montaña/u }));

    expect(flagRow()).toHaveAttribute('aria-pressed', 'false');
    expect(within(yours()).queryByText(ANSWER_TEXTS.doubt)).toBeNull();
    expect(within(yours()).getByText('Tapir de montaña')).toBeVisible();
  });

  it('marks the row as mixed while only some of the selected animals hold the flag', async () => {
    await arranged();
    await userEvent.click(flagRow());

    await userEvent.click(screen.getByRole('button', { name: 'Marcar todas' }));

    expect(flagRow()).toHaveAttribute('aria-pressed', 'mixed');
    expect(flagRow().parentElement).toHaveAttribute('data-mixed');
    expect(screen.getByText(ANSWER_TEXTS.flagNote)).toBeVisible();
    await userEvent.click(flagRow());
    expect(flagRow()).toHaveAttribute('aria-pressed', 'true');
    expect(within(yours()).getByText('Cuántos 3, de las pistas')).toBeVisible();
  });

  it('reads «No se ve» as no flag, and a press of the row flags the animal in its place (UC-02 V4.1)', async () => {
    await arranged();
    const notVisible = within(screen.getByRole('region', { name: 'Especie' })).getByRole('button', {
      name: ANSWER_TEXTS.notVisible,
    });
    await userEvent.click(notVisible);
    expect(notVisible).toHaveAttribute('aria-pressed', 'true');
    expect(flagRow()).toHaveAttribute('aria-pressed', 'false');
    expect(screen.queryByText(ANSWER_TEXTS.flagNote)).toBeNull();

    await userEvent.click(flagRow());

    expect(flagRow()).toHaveAttribute('aria-pressed', 'true');
    expect(notVisible).toHaveAttribute('aria-pressed', 'false');
  });

  it('lists the flagged animals and the animals with no species as two boxes with their own keys', async () => {
    // React reports two children that share a key through console.error, and nothing else shows it.
    const problems = vi.spyOn(console, 'error');
    await arranged();
    await userEvent.click(screen.getByRole('button', { name: 'Marcar todas' }));
    const sex = screen.getByRole('radiogroup', { name: 'Sexo' });
    await userEvent.click(within(sex).getByRole('radio', { name: 'Macho' }));
    await userEvent.click(track('Animal 2'));
    await userEvent.click(track('Animal 3'));

    await userEvent.click(flagRow());

    expect(within(yours()).getByText(ANSWER_TEXTS.doubt)).toBeVisible();
    expect(within(yours()).getByText(ANSWER_TEXTS.withoutSpecies)).toBeVisible();
    expect(problems).not.toHaveBeenCalled();
  });

  it('waits while no animal is selected', async () => {
    await arranged();

    await userEvent.click(track('Animal 1'));

    expect(flagRow()).toBeDisabled();
  });

  it('saves a flag without words as an unknown answer with no doubt, and the count from the tracks', async () => {
    const core = await arranged();
    await userEvent.click(flagRow());

    await userEvent.click(doneAct());

    await waitFor(() => {
      expect(core.calls.filter((call) => call.path === RECORD)).toHaveLength(1);
    });
    const given = required(inputOf(core, RECORD).answer.track_answers[0]);
    expect(given.track).toBe(ONE);
    expect(given.field_answers).toEqual([
      {
        field: FIELD_IDS.species,
        kind: 'unknown',
        value: null,
        doubt: null,
        origin: 'ChosenByAnnotator',
        model: null,
      },
      {
        field: FIELD_IDS.count,
        kind: 'value',
        value: '1',
        doubt: null,
        origin: 'ChosenByAnnotator',
        model: null,
      },
    ]);
    expect(inputOf(core, CHECK).answer).toEqual(inputOf(core, RECORD).answer);
  });
});

describe('the act «Duda» asks which fields she doubts (UC-02 V4)', () => {
  const openDoubt = async (): Promise<HTMLElement> => {
    await userEvent.click(doubtAct());
    return screen.findByRole('dialog', { name: DOUBT_TEXTS.title });
  };
  const tick = async (dialog: HTMLElement, name: string): Promise<void> => {
    await userEvent.click(within(dialog).getByRole('button', { name }));
  };
  const send = async (dialog: HTMLElement): Promise<void> => {
    await userEvent.click(within(dialog).getByRole('button', { name: DOUBT_TEXTS.send }));
  };

  it('offers every field of the batch but the count, and sends nothing until one is ticked', async () => {
    await arranged();

    const dialog = await openDoubt();

    expect(within(dialog).getByRole('button', { name: 'Especie' })).toHaveAttribute(
      'aria-pressed',
      'false',
    );
    expect(within(dialog).getByRole('button', { name: 'Sexo' })).toHaveAttribute(
      'aria-pressed',
      'false',
    );
    expect(within(dialog).queryByRole('button', { name: 'Cuántos' })).toBeNull();
    expect(within(dialog).getByRole('button', { name: DOUBT_TEXTS.send })).toBeDisabled();
  });

  it('marks her doubt on the ticked field and saves nothing while other fields have no answer', async () => {
    const core = await arranged();
    const dialog = await openDoubt();
    await tick(dialog, 'Especie');

    await send(dialog);

    expect(screen.queryByRole('dialog')).toBeNull();
    expect(flagRow()).toHaveAttribute('aria-pressed', 'true');
    expect(core.calls.filter((call) => call.path === RECORD)).toHaveLength(0);
  });

  it('flags every field without an answer in her words, keeps her answers and saves at once', async () => {
    const core = await arranged({ sequence: { ...SEQUENCE, tracks: [required(TRACKS[0])] } });
    const first = screen.getByRole('radiogroup', { name: ANSWER_TEXTS.firstOfList });
    await userEvent.click(within(first).getByRole('radio', { name: /Tapir de montaña/u }));
    const dialog = await openDoubt();
    await tick(dialog, DOUBT_TEXTS.all);
    await userEvent.type(
      within(dialog).getByRole('textbox', { name: DOUBT_TEXTS.words }),
      '  Puede ser macho.  ',
    );

    await send(dialog);

    await waitFor(() => {
      expect(core.calls.filter((call) => call.path === RECORD)).toHaveLength(1);
    });
    expect(speciesAnswerOn(core, ONE)).toMatchObject({ kind: 'value', value: TAPIR.value });
    const given = required(inputOf(core, RECORD).answer.track_answers[0]).field_answers;
    expect(given.find((one) => one.field === FIELD_IDS.sex)).toMatchObject({
      kind: 'unknown',
      doubt: 'Puede ser macho.',
    });
  });

  it('takes the place of an answer on a field that she ticks', async () => {
    await arranged();
    const sex = screen.getByRole('radiogroup', { name: 'Sexo' });
    await userEvent.click(within(sex).getByRole('radio', { name: 'Macho' }));
    const dialog = await openDoubt();
    await tick(dialog, 'Sexo');

    await send(dialog);

    expect(within(sex).getByRole('radio', { name: 'Macho' })).not.toBeChecked();
  });

  it('closes without a change at «Cancelar»', async () => {
    await arranged();
    const dialog = await openDoubt();
    await tick(dialog, 'Especie');

    await userEvent.click(within(dialog).getByRole('button', { name: DOUBT_TEXTS.cancel }));

    expect(flagRow()).toHaveAttribute('aria-pressed', 'false');
  });

  it('waits while no animal is selected', async () => {
    await arranged();

    await userEvent.click(track('Animal 1'));

    expect(doubtAct()).toBeDisabled();
  });

  it('offers no species that is Done, which has no flag row either', async () => {
    const done = FIELD_STATUSES.map((status) =>
      status.field === FIELD_IDS.species ? { ...status, progress: 'Done' as const } : status,
    );
    await arranged({ sequence: { ...SEQUENCE, fields: done } });

    const dialog = await openDoubt();

    expect(within(dialog).queryByRole('button', { name: 'Especie' })).toBeNull();
    expect(screen.queryByRole('button', { name: ANSWER_TEXTS.flagTitle, hidden: true })).toBeNull();
  });

  it('has no «Duda» for a sequence with no animal, which only «No hay animal» answers', async () => {
    arrange({ sequence: PERSON_ONLY });
    await screen.findByRole('button', { name: new RegExp(`^${TEXTS.blank}`, 'u') });

    expect(screen.queryByRole('button', { name: /^Duda/u })).toBeNull();
  });
});

describe('she answers a genus, a family or an order when she cannot name the species (UC-02 V3)', () => {
  async function chooseBySearch(text: string, name: RegExp): Promise<void> {
    await userEvent.type(screen.getByRole('searchbox', { name: ANSWER_TEXTS.searchLabel }), text);
    const found = screen.getByRole('radiogroup', { name: ANSWER_TEXTS.results });
    await userEvent.click(within(found).getByRole('radio', { name }));
  }

  it('keeps a genus that she finds by search as her answer, with its rank and the note on how it counts', async () => {
    await arranged();

    await chooseBySearch('Leopardus', /Felinos pequeños/u);

    const row = screen.getByRole('list', { name: ANSWER_TEXTS.coarserLabel });
    expect(within(row).getByText(GENUS.name)).toBeVisible();
    expect(within(row).getByText('Leopardus · género · tu respuesta')).toBeVisible();
    expect(screen.getByText(ANSWER_TEXTS.coarserNote)).toBeVisible();
    expect(flagRow()).toHaveAttribute('aria-pressed', 'false');
  });

  it('writes the rank alone for a coarser value that has no scientific name', async () => {
    const nameless = FIELDS.map((field) =>
      field.kind === 'species'
        ? {
            ...field,
            choices: field.choices.map((one) =>
              one.value === GENUS.value ? { ...one, scientific_name: null } : one,
            ),
          }
        : field,
    );
    await arranged({ fields: nameless });

    const first = screen.getByRole('radiogroup', { name: ANSWER_TEXTS.firstOfList });
    await userEvent.click(within(first).getByRole('radio', { name: /Felinos pequeños/u }));

    const row = screen.getByRole('list', { name: ANSWER_TEXTS.coarserLabel });
    expect(within(row).getByText('género · tu respuesta')).toBeVisible();
  });

  it('keeps a family that she chooses in the list, and says that she flags nothing', async () => {
    await arranged();

    const first = screen.getByRole('radiogroup', { name: ANSWER_TEXTS.firstOfList });
    await userEvent.click(within(first).getByRole('radio', { name: /Comadrejas y afines/u }));

    const row = screen.getByRole('list', { name: ANSWER_TEXTS.coarserLabel });
    expect(within(row).getByText('Mustelidae · familia · tu respuesta')).toBeVisible();
    expect(screen.queryByText(ANSWER_TEXTS.flagNote)).toBeNull();
  });

  it('counts the animal at that rank, from the tracks, in «Tu respuesta»', async () => {
    await arranged();

    await chooseBySearch('Leopardus', /Felinos pequeños/u);

    expect(within(yours()).getByText(GENUS.name)).toBeVisible();
    expect(within(yours()).getByText('Cuántos 1, de las pistas')).toBeVisible();
  });

  it('shows no coarser answer and no note for a species', async () => {
    await arranged();

    const first = screen.getByRole('radiogroup', { name: ANSWER_TEXTS.firstOfList });
    await userEvent.click(within(first).getByRole('radio', { name: /Tapir de montaña/u }));

    expect(screen.queryByRole('list', { name: ANSWER_TEXTS.coarserLabel })).toBeNull();
    expect(screen.queryByText(ANSWER_TEXTS.coarserNote)).toBeNull();
  });

  it('takes the note away once she names the species', async () => {
    await arranged();
    await chooseBySearch('Leopardus', /Felinos pequeños/u);
    expect(screen.getByText(ANSWER_TEXTS.coarserNote)).toBeVisible();

    await userEvent.clear(screen.getByRole('searchbox', { name: ANSWER_TEXTS.searchLabel }));
    const first = screen.getByRole('radiogroup', { name: ANSWER_TEXTS.firstOfList });
    await userEvent.click(within(first).getByRole('radio', { name: /Tapir de montaña/u }));

    expect(screen.queryByText(ANSWER_TEXTS.coarserNote)).toBeNull();
  });

  it('lists the ranks of two animals that she answered differently, each once', async () => {
    await arranged();
    const first = screen.getByRole('radiogroup', { name: ANSWER_TEXTS.firstOfList });
    await userEvent.click(within(first).getByRole('radio', { name: /Comadrejas y afines/u }));
    await userEvent.click(track('Animal 1'));
    await userEvent.click(track('Animal 2'));
    await userEvent.click(within(first).getByRole('radio', { name: /Felinos pequeños/u }));
    await userEvent.click(track('Animal 1'));

    const row = screen.getByRole('list', { name: ANSWER_TEXTS.coarserLabel });
    expect(within(row).getAllByRole('listitem')).toHaveLength(2);
    expect(within(row).getByText('Mustelidae · familia · tu respuesta')).toBeVisible();
    expect(within(row).getByText('Leopardus · género · tu respuesta')).toBeVisible();
  });

  it.each([
    ['a genus', GENUS],
    ['a family', FAMILY],
  ])(
    'saves %s as a value of the species field, with no flag and no doubt',
    async (_name, choice) => {
      const core = await arranged();
      const first = screen.getByRole('radiogroup', { name: ANSWER_TEXTS.firstOfList });
      await userEvent.click(
        within(first).getByRole('radio', { name: new RegExp(choice.name, 'u') }),
      );

      await userEvent.click(doneAct());

      await waitFor(() => {
        expect(core.calls.filter((call) => call.path === RECORD)).toHaveLength(1);
      });
      expect(speciesAnswerOn(core, ONE)).toEqual({
        field: FIELD_IDS.species,
        kind: 'value',
        value: choice.value,
        doubt: null,
        origin: 'ChosenByAnnotator',
        model: null,
      });
    },
  );
});
