/**
 * The rules of UC-43 that the two pages keep: what each dialog sends and refuses, what the list
 * and the card say, and what a removal warns of.
 */

import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';

import type { components } from '../../../shared/api/schema.ts';
import type { OperationPath } from '../../api/local-api.ts';
import {
  answered,
  COORDINATOR,
  COUNT,
  DOING,
  EXPERT,
  FieldsCore,
  NEST,
  refused,
  SPECIES,
  TAIL,
} from './fixtures.ts';
import { generaOf } from './fields-view.ts';
import { FIELDS_TEXTS } from './texts.ts';
import {
  confirmInDialog,
  dialog,
  fieldRow,
  onEachTest,
  openFields,
  openSpecies,
  press,
  sent,
  type,
  UPDATE,
} from '../../testing/fields-pages.tsx';
import { renderWithAnswers } from '../../testing/render-with-answers.ts';

onEachTest();

type Schemas = components['schemas'];

const CREATE = '/annotation/create_observation_field';
const HOLDER = '/annotation/get_name_holder';
const COUNTED = '/annotation/count_proposals_naming';
const IMPACT = '/annotation/get_restriction_impact';
const RESTRICT = '/annotation/restrict_observation_field';
const MOVING = '/annotation/get_answers_to_move';
const CHANGE_READERS = '/annotation/change_field_readers';
const TABLE = '/annotation/add_field_values';

/** A fake core that answers the preview of any draft, and takes its save. */
const drafting = (fields = new FieldsCore()): FieldsCore =>
  fields
    .answer('/annotation/get_field_as_asked', answered({ name: 'Qué hace', values: [] }))
    .answer(UPDATE, answered(undefined));

const removing = (): FieldsCore =>
  new FieldsCore()
    .answer('/annotation/delete_field_value', answered(undefined))
    .answer('/annotation/delete_observation_field', answered(undefined));

// Only `name` is held, so a screen that leaves it out of its question names no holder.
function holding(api: FieldsCore, name: string, holder: Schemas['NameHolder']): void {
  const call = api.call.bind(api);
  vi.spyOn(api, 'call').mockImplementation(
    <P extends OperationPath>(path: P, input: Parameters<typeof call<P>>[1]) => {
      const answer = call(path, input);
      if (path !== HOLDER) {
        return answer;
      }
      return Promise.resolve(
        (input as { readonly name: string }).name === name
          ? answered<P>(holder)
          : refused<P>('UnknownIdentifier'),
      );
    },
  );
}

const textChanges = (api: FieldsCore): unknown =>
  (sent(api, UPDATE).at(-1) as { readonly changes: Schemas['ObservationFieldChange'] }).changes
    .text_changes;

async function replace(label: string, text: string): Promise<void> {
  const box = screen.getByRole('textbox', { name: label });
  await userEvent.clear(box);
  if (text !== '') {
    await userEvent.type(box, text);
  }
}

const inDialog = async (name: string): Promise<void> => {
  await userEvent.click(within(dialog()).getByRole('button', { name }));
};

const openRow = async (name: string): Promise<void> => {
  await userEvent.click(fieldRow(new RegExp(`^${name}`, 'u')));
};

const openEntry = async (scientific: string): Promise<void> => {
  await userEvent.click(screen.getByRole('button', { name: new RegExp(`^${scientific}`, 'u') }));
};

describe('what a field depends on (UC-43 update, D-805)', () => {
  it('keeps the dependency that it had when she adds one', async () => {
    const api = drafting();
    await openFields(api);
    await openRow(TAIL.name);
    expect(screen.getByRole('button', { name: 'Especie' })).toHaveAttribute('aria-pressed', 'true');

    await userEvent.click(screen.getByRole('button', { name: DOING.name }));
    await press('Guardar');

    expect(sent(api, UPDATE)).toEqual([
      expect.objectContaining({
        changes: expect.objectContaining({
          depends_on: [SPECIES.field, DOING.field],
        }) as unknown,
      }),
    ]);
  });

  it.each([
    ['a fixed field', COUNT],
    ['a retired field', { ...TAIL, retired: true }],
  ])('lets her change no text and no dependency of %s (D-802)', async (_, field) => {
    await openFields(new FieldsCore([SPECIES, { ...field, depends_on: ['Especie'] }]));

    for (const name of ['Nombre', 'Nombre en inglés', 'Qué registra']) {
      expect(screen.getByRole('textbox', { name })).toHaveAttribute('readonly');
    }

    expect(screen.getByRole('textbox', { name: 'Depende de' })).toHaveValue('Especie');
    expect(screen.queryByRole('button', { name: 'Especie' })).not.toBeInTheDocument();
  });
});

describe('the names in both languages (UC-43 update, D-807)', () => {
  const english: Schemas['LocalisedText'][] = [{ language: 'English', text: 'What it does' }];

  it('shows the English name of a field and changes it alone', async () => {
    const api = drafting(new FieldsCore([{ ...DOING, name_translations: english }]));
    await openFields(api);
    expect(screen.getByRole('textbox', { name: 'Nombre' })).toHaveValue('Qué hace');
    expect(screen.getByRole('textbox', { name: 'Nombre en inglés' })).toHaveValue('What it does');

    await replace('Nombre en inglés', 'Doing');
    await press('Guardar');

    expect(textChanges(api)).toEqual([
      { language: 'English', purpose: 'name', text: 'Doing', value: null },
    ]);
  });

  it('lets her take an English name away, and asks for the name first written', async () => {
    await openFields(drafting(new FieldsCore([{ ...DOING, name_translations: english }])));

    await replace('Nombre en inglés', '');
    expect(screen.getByRole('button', { name: 'Guardar' })).toBeEnabled();
    await replace('Nombre', '');

    expect(screen.getByRole('button', { name: 'Guardar' })).toBeDisabled();
  });

  it('writes in English the field that was first written in English', async () => {
    const api = drafting(
      new FieldsCore([
        { ...DOING, name: 'Doing', name_translations: [{ language: 'Spanish', text: 'Hace' }] },
      ]),
    );
    await openFields(api);
    expect(screen.getByRole('textbox', { name: 'Nombre' })).toHaveValue('Hace');
    expect(screen.getByRole('textbox', { name: 'Nombre en inglés' })).toHaveValue('Doing');

    await type('Qué registra', 'What the animal does');
    await press('Guardar');

    expect(textChanges(api)).toEqual([
      { language: 'English', purpose: 'description', text: 'What the animal does', value: null },
    ]);
  });

  it('keeps both changes when she writes both names of a field', async () => {
    const api = drafting(new FieldsCore([{ ...DOING, name_translations: english }]));
    await openFields(api);

    await replace('Nombre', 'Conducta');
    await replace('Nombre en inglés', 'Behaviour');
    await press('Guardar');

    expect(textChanges(api)).toEqual([
      { language: 'Spanish', purpose: 'name', text: 'Conducta', value: null },
      { language: 'English', purpose: 'name', text: 'Behaviour', value: null },
    ]);
  });

  it('asks for what the field records when she empties it', async () => {
    await openFields(drafting(new FieldsCore([{ ...DOING, description: 'La conducta' }])));

    await replace('Qué registra', '');

    expect(screen.getByText('Escribe qué registra el campo.')).toBeVisible();
    expect(screen.getByRole('button', { name: 'Guardar' })).toBeDisabled();
  });

  const described = {
    ...DOING,
    values: [
      {
        ...DOING.values[1],
        name_translations: [{ language: 'English', text: 'Eats' }],
        definitions: [
          { language: 'Spanish', text: 'Ingiere' },
          { language: 'English', text: 'Takes food' },
        ],
      },
    ] as Schemas['FieldValueView'][],
  };

  it('shows both names and definitions of a value, and changes the English definition', async () => {
    const api = drafting(new FieldsCore([described]));
    await openFields(api);
    await press('Cambiar «Come»');
    expect(screen.getByRole('textbox', { name: 'Nombre en inglés' })).toHaveValue('Eats');

    await replace('Definición en inglés', 'Feeds');
    await press('Guardar el valor');
    await press('Guardar');

    expect(textChanges(api)).toEqual([
      { language: 'English', purpose: 'definition', text: 'Feeds', value: 'v-come' },
    ]);
  });

  it('keeps the row of a value whose English name alone she changes', async () => {
    await openFields(drafting(new FieldsCore([described])));
    await press('Cambiar «Come»');
    await replace('Nombre en inglés', 'Feeds');

    await press('Guardar el valor');

    expect(screen.getByRole('button', { name: 'Cambiar «Come»' })).toBeVisible();
  });

  it('previews a saved value with the definition of the page’s language', async () => {
    const values = described.values.map((each) => ({
      ...each,
      definitions: each.definitions.toReversed(),
    }));

    await openFields(new FieldsCore([{ ...DOING, values }]));

    expect(screen.getByText('Come: Ingiere')).toBeVisible();
  });

  it('asks for the definition first written when she empties it', async () => {
    await openFields(new FieldsCore([described]));
    await press('Cambiar «Come»');

    await replace('Definición en una línea', '');
    await press('Guardar el valor');

    expect(within(dialog()).getByText('Escribe la definición.')).toBeVisible();
  });

  it('adds a value with its English name and definition, written in Spanish', async () => {
    const api = drafting();
    await openFields(api);
    await press('Agregar un valor');
    await type('Nombre', 'Bebe');
    await type('Nombre en inglés', 'Drinks');
    await type('Definición en una línea', 'Toma agua');
    await type('Definición en inglés', 'Takes water');
    await inDialog('Agregar un valor');

    await press('Guardar');

    expect(sent(api, UPDATE)).toEqual([
      expect.objectContaining({
        changes: expect.objectContaining({
          added_values: [
            expect.objectContaining({
              original_language: 'Spanish',
              name_translations: [{ language: 'English', text: 'Drinks' }],
              definitions: [
                { language: 'Spanish', text: 'Toma agua' },
                { language: 'English', text: 'Takes water' },
              ],
            }),
          ],
        }) as unknown,
      }),
    ]);
  });
});

describe('the holder of a name (UC-43 E1)', () => {
  const held = { field: 'Especie', value: 'Oso andino', retired: false };
  const holderWords = (name: string): string =>
    `«${name}» ya lo tiene el valor «Oso andino» del campo «Especie».`;

  async function splitSpecies(api: FieldsCore): Promise<void> {
    await openSpecies(api);
    await press('Dividir un valor');
    await userEvent.click(screen.getByRole('combobox', { name: 'Valor que se divide' }));
    await userEvent.click(screen.getByRole('option', { name: 'Zorro andino' }));
    await userEvent.type(
      screen.getByRole('textbox', { name: /Especies nuevas/u }),
      'Oso del norte; Ursus norte{enter}Oso del sur; Tremarctos ornatus',
    );
    await press('Confirmar');
  }

  it('names the holder of the scientific name of the second new species', async () => {
    const api = new FieldsCore().answer('/annotation/split_value', refused('NameAlreadyHeld'));
    holding(api, 'Tremarctos ornatus', held);

    await splitSpecies(api);

    expect(screen.getByText(holderWords('Tremarctos ornatus'))).toBeVisible();
  });

  it('names the holder of an English name, and keeps the form of the new species', async () => {
    const api = new FieldsCore().answer(UPDATE, refused('NameAlreadyHeld'));
    holding(api, 'Andean bear', held);
    await openSpecies(api);
    await press('Nuevo valor');
    await type('Nombre', 'Oso de anteojos');
    await type('Nombre en inglés', 'Andean bear');
    await type('Nombre científico', 'Ursus norte');

    await inDialog('Agregar un valor');

    expect(within(dialog()).getByText(holderWords('Andean bear'))).toBeVisible();
    expect(screen.getByRole('textbox', { name: 'Nombre' })).toHaveValue('Oso de anteojos');
  });

  it('keeps the form of a species whose new name the core refuses (E1)', async () => {
    const api = new FieldsCore().answer(UPDATE, refused('NameAlreadyHeld'));
    holding(api, 'Oso de anteojos', held);
    await openSpecies(api);
    await openEntry('Tremarctos ornatus');
    await replace('Nombre', 'Oso de anteojos');

    await press('Guardar el valor');

    expect(within(dialog()).getByText(holderWords('Oso de anteojos'))).toBeVisible();
    expect(screen.getByRole('textbox', { name: 'Nombre' })).toHaveValue('Oso de anteojos');
  });

  it('names the holder of the second value that a draft adds', async () => {
    const api = new FieldsCore().answer(
      '/annotation/get_field_as_asked',
      refused('NameAlreadyHeld'),
    );
    holding(api, 'Segundo', held);
    await openFields(api);

    for (const name of ['Primero', 'Segundo']) {
      await press('Agregar un valor');
      await type('Nombre', name);
      await inDialog('Agregar un valor');
    }

    expect(screen.getByText(holderWords('Segundo'))).toBeVisible();
  });

  it.each([
    ['its English name', 'Nombre en inglés', 'Ears', 'Ears'],
    [
      'the name of a value',
      'Valores, uno por línea; la definición va después de «;»',
      '{enter}Larga',
      'Larga',
    ],
  ])('names the holder of %s of a new field', async (_, label, typed, name) => {
    const api = new FieldsCore().answer(CREATE, refused('NameAlreadyHeld'));
    holding(api, name, held);
    await openFields(api);
    await press('Nuevo campo');
    await type('Nombre', 'Orejas');
    await type('Qué registra', 'Las orejas');
    await type('Valores, uno por línea; la definición va después de «;»', 'Corta');
    await type(label, typed);

    await press('Crear campo');

    expect(screen.getByText(holderWords(name))).toBeVisible();
  });

  it('names the holder of a rename of a value', async () => {
    const api = new FieldsCore().answer(
      '/annotation/get_field_as_asked',
      refused('NameAlreadyHeld'),
    );
    holding(api, 'Pasta', held);
    await openFields(api);
    await press('Cambiar «Come»');
    await replace('Nombre', 'Pasta');

    await press('Guardar el valor');

    expect(screen.getByText(holderWords('Pasta'))).toBeVisible();
  });
});

describe('the warning before a removal (UC-43 E2)', () => {
  const proposed =
    /El modelo aún lo propone: 88 propuestas lo nombran\. Quedan como se hicieron, y desde ahora ninguna anotadora lo verá en ellas\. La especialista en aprendizaje automático/u;

  it('speaks of one proposal in the singular', async () => {
    await openFields(removing().answer(COUNTED, answered(1)));

    await press('Borrar el campo');

    expect(
      within(dialog()).getByText(/1 propuesta lo nombra\. Queda como se hizo, .* en ella\./u),
    ).toBeVisible();
  });

  it.each([
    ['a value', async () => press('Cambiar «Come»').then(() => inDialog('Borrar')), 'v-come'],
    ['a field', async () => press('Borrar el campo'), null],
  ])('says how many proposals name %s before it deletes it', async (_, ask, value) => {
    const api = removing().answer(COUNTED, answered(88));
    await openFields(api);

    await ask();

    expect(within(dialog()).getByText(proposed)).toBeVisible();
    expect(sent(api, COUNTED)).toEqual([expect.objectContaining({ field: DOING.field, value })]);
    expect(sent(api, '/annotation/delete_field_value')).toEqual([]);
    expect(sent(api, '/annotation/delete_observation_field')).toEqual([]);
  });

  it.each([
    ['delete_field_value', 'Cambiar «Come»', 'Borrar', { value: 'v-come' }],
    ['delete_observation_field', 'Borrar el campo', undefined, {}],
  ])('sends %s with the identifiers of what she chose', async (operation, first, then, ids) => {
    const api = removing();
    await openFields(api);
    await press(first);
    if (then !== undefined) {
      await inDialog(then);
    }

    expect(screen.getByRole('dialog', { name: /^¿Borrar «.+»\?$/u })).toBeVisible();
    expect(within(dialog()).queryByText(/El modelo/u)).not.toBeInTheDocument();
    await confirmInDialog('Borrar');

    expect(sent(api, `/annotation/${operation}`)).toEqual([
      expect.objectContaining({ field: DOING.field, ...ids }),
    ]);
  });

  it('says that it deleted even when the summary cannot be read', async () => {
    const api = removing().answer('/annotation/get_removal_summary', refused('x', 500));
    await openFields(api);
    await press('Cambiar «Come»');
    await inDialog('Borrar');

    await confirmInDialog('Borrar');

    expect(screen.getByText('Borrado: «Come».')).toBeVisible();
  });

  it('says that the proposals cannot be counted, and asks nothing', async () => {
    await openFields(removing().answer(COUNTED, refused('x', 503)));

    await press('Borrar el campo');

    expect(screen.getByRole('alert')).toHaveTextContent('PACHA no puede hacerlo ahora.');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });
});

describe('the count before a retirement (UC-43 E2)', () => {
  it.each([
    [
      'a value',
      () => openFields(new FieldsCore()),
      async () => press('Cambiar «Come»').then(() => inDialog('Retirar')),
      { field: DOING.field, value: 'v-come' },
    ],
    [
      'a species',
      () => openSpecies(new FieldsCore()),
      async () => openEntry('Tremarctos ornatus').then(() => inDialog('Retirar')),
      { field: SPECIES.field, value: 's-oso' },
    ],
    [
      'a field',
      () => openFields(new FieldsCore()),
      () => press('Retirar el campo'),
      { field: DOING.field, value: null },
    ],
  ])('counts the proposals that name %s alone', async (_, open, retire, counted) => {
    const call = vi.spyOn(FieldsCore.prototype, 'call');
    await open();

    await retire();

    expect(call.mock.calls.filter(([path]) => path === COUNTED).map(([, input]) => input)).toEqual([
      expect.objectContaining(counted),
    ]);
    call.mockRestore();
  });
});

describe('the acts on a species (UC-43 update, delete, V4)', () => {
  const ENTRY = 'Tremarctos ornatus';

  it('deletes the species that she chose, and not the field', async () => {
    const api = removing();
    await openSpecies(api);
    await openEntry(ENTRY);
    await inDialog('Borrar');

    await confirmInDialog('Borrar');

    expect(sent(api, '/annotation/delete_field_value')).toEqual([
      expect.objectContaining({ field: SPECIES.field, value: 's-oso' }),
    ]);
    expect(sent(api, '/annotation/delete_observation_field')).toEqual([]);
  });

  it('retires a species after the warning of the proposals (E2)', async () => {
    const api = drafting().answer(COUNTED, answered(5));
    await openSpecies(api);
    await openEntry(ENTRY);
    expect(within(dialog()).getByText(/4 respuestas lo usan/u)).toBeVisible();
    await inDialog('Retirar');
    expect(within(dialog()).getByText(/5 propuestas lo nombran/u)).toBeVisible();

    await confirmInDialog('Retirar de todos modos');

    expect(sent(api, UPDATE)).toEqual([
      expect.objectContaining({
        changes: expect.objectContaining({ retired_values: ['s-oso'] }) as unknown,
      }),
    ]);
  });

  it('sends the new name of a species', async () => {
    const api = drafting();
    await openSpecies(api);
    await openEntry(ENTRY);
    await replace('Nombre', 'Oso de anteojos');

    await press('Guardar el valor');

    expect(textChanges(api)).toEqual([
      { language: 'Spanish', purpose: 'name', text: 'Oso de anteojos', value: 's-oso' },
    ]);
  });

  it.each([
    ['Oso andino', ['s-tapir', 's-oso']],
    ['Tapir de montaña', []],
  ])('keeps the other stars when she presses the star of %s', async (name, values) => {
    const api = new FieldsCore().answer('/annotation/mark_values_shown_first', answered(undefined));
    await openSpecies(api);

    await press(`Mostrar primero «${name}»`);

    expect(sent(api, '/annotation/mark_values_shown_first')).toEqual([
      expect.objectContaining({ field: SPECIES.field, values }),
    ]);
  });

  it.each([
    [false, 'un valor'],
    [true, 'varios valores'],
  ])('shows what the list records and how many values an answer takes: %#', async (many, words) => {
    const list = { ...SPECIES, description: 'El animal que se ve', several_values: many };

    await openSpecies(new FieldsCore([list]));

    expect(screen.getByText(`El animal que se ve · Una respuesta toma ${words}`)).toBeVisible();
  });

  it('lists the genera in alphabetical order', () => {
    expect(generaOf(SPECIES.values, '').map((each) => each.genus)).toEqual([
      'Lycalopex',
      'Mustelidae',
      'Tapirus',
      'Tremarctos',
    ]);
  });

  it('shows a retired species with its readable answers and no star', async () => {
    const values = SPECIES.values.map((each) =>
      each.value === 's-oso' ? { ...each, status: 'Retired' as const } : each,
    );

    await openSpecies(new FieldsCore([{ ...SPECIES, values }]));

    expect(screen.getByText(/retirado · sigue legible en sus 4 respuestas/u)).toBeVisible();
    // The badge of the entry, beside its note.
    expect(screen.getByText('retirado', { exact: true })).toBeVisible();
    expect(
      screen.queryByRole('button', { name: 'Mostrar primero «Oso andino»' }),
    ).not.toBeInTheDocument();
  });

  it('offers no change of a hidden list, and says why', async () => {
    await openSpecies(new FieldsCore([{ ...SPECIES, hidden: true, values: [] }]));

    expect(screen.getByText(/La marca de restringido de este campo no te admite/u)).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Nuevo valor' })).not.toBeInTheDocument();
  });
});

describe('a table of values (UC-43 V2, E7)', () => {
  const upload = async (bytes: Uint8Array<ArrayBuffer>): Promise<void> => {
    await press('Importar una lista (CSV)');
    await userEvent.upload(screen.getByLabelText('Archivo CSV'), new File([bytes], 'lista.csv'));
  };

  const taking = (): FieldsCore =>
    new FieldsCore()
      .answer(TABLE, answered(undefined))
      .answer(
        '/annotation/get_value_import_result',
        answered({ added: ['Puma'], refused: [], threat_proposals: [] }),
      );

  // «nombre;nombre científico» as a Spanish spreadsheet saves it in Windows-1252, where «í» is
  // the single byte 0xED.
  const windows = Uint8Array.from('nombre;nombre cient\u00edfico\nPuma;Puma concolor', (letter) =>
    letter.charCodeAt(0),
  );

  it.each([
    ['UTF-8', new TextEncoder().encode('nombre;nombre cient\u00edfico\nPuma;Puma concolor')],
    ['the Windows-1252 of a Spanish spreadsheet', windows],
  ])('reads a file that she chooses in %s', async (_, bytes) => {
    const api = taking();
    await openSpecies(api);
    await upload(bytes);
    await press('Agregar los valores');

    expect(sent(api, TABLE)).toEqual([
      expect.objectContaining({
        table: expect.objectContaining({
          column_names: ['nombre', 'nombre científico'],
        }) as unknown,
      }),
    ]);
  });

  it('says that a file cannot be read, until she picks another', async () => {
    await openSpecies(taking());
    await press('Importar una lista (CSV)');
    const broken = new File([], 'lista.csv');
    vi.spyOn(broken, 'arrayBuffer').mockRejectedValue(new Error('no access'));
    await userEvent.upload(screen.getByLabelText('Archivo CSV'), broken);
    expect(within(dialog()).getByRole('alert')).toHaveTextContent('no pudo leer la lista');

    await userEvent.upload(screen.getByLabelText('Archivo CSV'), new File([windows], 'otra.csv'));

    expect(within(dialog()).queryByRole('alert')).not.toBeInTheDocument();
  });

  it('says that a spreadsheet’s own format cannot be read', async () => {
    const api = taking();
    await openSpecies(api);
    await upload(Uint8Array.from([80, 75, 3, 4, 0, 0]));

    await press('Agregar los valores');

    expect(screen.getByText(/guarda la tabla como CSV UTF-8/u)).toBeVisible();
    expect(sent(api, TABLE)).toEqual([]);
  });

  it('reads the list again after an import', async () => {
    const api = taking();
    await openSpecies(api);
    await press('Importar una lista (CSV)');
    await type('O pega la tabla aquí', 'nombre;nombre científico{enter}Puma;Puma concolor');
    await press('Agregar los valores');
    const before = sent(api, '/annotation/list_observation_fields').length;
    expect(screen.getByText('En el campo «Especie».')).toBeVisible();
    expect(screen.getByText('Se agregó 1 de 1 especie')).toBeVisible();

    // The dialog's cross is a «Cerrar» too, and the button under the result is the last one.
    await userEvent.click(within(screen.getByRole('status')).getByRole('button'));

    await waitFor(() => {
      expect(sent(api, '/annotation/list_observation_fields').length).toBeGreaterThan(before);
    });
  });
});

describe('a new field, a split and a merge (UC-43 create, V3)', () => {
  it('sends several values per answer and time ranges', async () => {
    const api = new FieldsCore().answer(CREATE, answered(undefined));
    await openFields(api);
    await press('Nuevo campo');
    await type('Nombre', 'Orejas');
    await type('Qué registra', 'Las orejas');
    await type('Valores, uno por línea; la definición va después de «;»', 'Cortas');
    await userEvent.click(screen.getByRole('radio', { name: 'Una respuesta toma varios valores' }));
    await userEvent.click(screen.getByRole('radio', { name: /Rangos de tiempo/u }));

    await press('Crear campo');

    expect(sent(api, CREATE)).toEqual([
      expect.objectContaining({
        field: expect.objectContaining({
          values_per_answer: true,
          answer_granularity: 'time ranges along the track',
        }) as unknown,
      }),
    ]);
  });

  it('opens the field that it has just added', async () => {
    const api = new FieldsCore()
      .answer(CREATE, answered(undefined))
      .answer('/annotation/get_observation_field_by_name', answered(TAIL));
    await openFields(api);
    await press('Nuevo campo');
    await type('Nombre', TAIL.name);
    await type('Qué registra', 'El largo');
    await type('Valores, uno por línea; la definición va después de «;»', 'Corta');

    await press('Crear campo');

    expect(screen.getByRole('region', { name: TAIL.name })).toBeVisible();
    expect(screen.getByRole('textbox', { name: 'Unidad' })).toHaveValue('cm');
  });

  it('asks before the new field takes her away from an unsaved draft', async () => {
    const api = drafting(
      new FieldsCore()
        .answer(CREATE, answered(undefined))
        .answer('/annotation/get_observation_field_by_name', answered(TAIL)),
    );
    await openFields(api);
    await press('Retirar el campo');
    await press('Nuevo campo');
    await type('Nombre', TAIL.name);
    await type('Qué registra', 'El largo');
    await type('Valores, uno por línea; la definición va después de «;»', 'Corta');

    await press('Crear campo');

    expect(within(dialog()).getByText(/Descartar los cambios/u)).toBeVisible();
    await confirmInDialog('Descartar');
    expect(screen.getByRole('region', { name: TAIL.name })).toBeVisible();
    expect(screen.queryByText(/sin guardar/u)).not.toBeInTheDocument();
  });

  async function openMerge(api: FieldsCore): Promise<void> {
    await openFields(api);
    await press('Dividir o unir valores');
    await userEvent.click(screen.getByRole('radio', { name: 'Unir valores' }));
  }

  it('sends the new name of a merge, and takes only one', async () => {
    const api = new FieldsCore()
      .answer('/annotation/merge_values', answered(undefined))
      .answer('/annotation/get_value_change_result', answered({ old_values: [], new_values: [] }));
    await openMerge(api);
    await inDialog('Come');
    await inDialog('Camina');
    await type('Nombre nuevo', 'Pasta{enter}Hierba');
    await press('Confirmar');
    expect(screen.getByText(/Elige al menos dos valores/u)).toBeVisible();

    await replace('Nombre nuevo', 'Pasta');
    await press('Confirmar');

    expect(sent(api, '/annotation/merge_values')).toEqual([
      expect.objectContaining({ new_value: expect.objectContaining({ name: 'Pasta' }) as unknown }),
    ]);
  });

  it('says which threat category the new species of a split or a merge take', async () => {
    await openSpecies(new FieldsCore());
    await press('Dividir un valor');
    expect(screen.getByText(/Los valores nuevos toman la categoría de amenaza/u)).toBeVisible();

    await userEvent.click(screen.getByRole('radio', { name: 'Unir valores' }));

    expect(screen.getByText(/del más amenazado de los que se unen/u)).toBeVisible();
  });

  it('says nothing of threat categories for the values of a list field', async () => {
    await openMerge(new FieldsCore());

    expect(screen.queryByText(/categoría de amenaza/u)).not.toBeInTheDocument();
  });

  it('offers no retired value to merge', async () => {
    const values = DOING.values.map((each) =>
      each.value === 'v-come' ? { ...each, status: 'Retired' as const } : each,
    );

    await openMerge(new FieldsCore([{ ...DOING, values }]));

    expect(within(dialog()).queryByRole('button', { name: 'Come' })).not.toBeInTheDocument();
  });

  it('offers and sends the Camtrap DP term of a field whose values name one', async () => {
    const values = DOING.values.map((each) => ({ ...each, camtrap_term: 'adult' }));
    const api = drafting(new FieldsCore([{ ...DOING, values }]));
    await openFields(api);
    await press('Agregar un valor');
    await type('Nombre', 'Cría');
    await type('Término de Camtrap DP', 'juvenile');
    await inDialog('Agregar un valor');

    await press('Guardar');

    expect(sent(api, UPDATE)).toEqual([
      expect.objectContaining({
        changes: expect.objectContaining({
          added_values: [expect.objectContaining({ camtrap_term: 'juvenile' })],
        }) as unknown,
      }),
    ]);
  });
});

describe('the restricted mark and its readers (UC-43 V5, V7, E8)', () => {
  const impact = (answers: number): ReturnType<typeof answered> =>
    answered({ answers, dataset_versions: ['Riachuelo v1'], packages: ['Monitoreo 1.0'] });

  const toCoordinators = 'Sus respuestas nuevas van a la carpeta de coordinadores.';

  it.each([
    [DOING, 'Sus valores: «Camina», «Come», «Descansa».', 'El nombre y los 3 valores siguen'],
    [
      { ...DOING, values: DOING.values.slice(0, 1) },
      'Sus valores: «Camina».',
      'El nombre y su valor siguen',
    ],
    [TAIL, 'Es un campo de número.', 'El nombre sigue'],
  ])('says what the field that she marks takes: %#', async (field, words, kept) => {
    await openFields(new FieldsCore([field]));

    await press('Marcar como restringido');

    expect(screen.getByText(words)).toBeVisible();
    expect(
      screen.getByText(`${toCoordinators} ${kept} en la configuración firmada.`),
    ).toBeVisible();
    expect(screen.getByText('Una, si no la cambias.')).toBeVisible();
  });

  it('sends the readers that she chose, with the dataset versions and packages shown', async () => {
    const api = new FieldsCore().answer(IMPACT, impact(3)).answer(RESTRICT, answered(undefined));
    await openFields(api);
    await press('Marcar como restringido');
    expect(screen.getByText(/conjunto de datos que lo llevan: Riachuelo v1\./u)).toBeVisible();
    expect(screen.getByText(/no se pueden recuperar: Monitoreo 1\.0\./u)).toBeVisible();

    await userEvent.click(screen.getByRole('radio', { name: 'También expertas y especialistas' }));
    expect(screen.getByText(/van a la carpeta que comparten coordinadoras/u)).toBeVisible();
    await press('Marcarlo como restringido');

    expect(sent(api, RESTRICT)).toEqual([
      expect.objectContaining({
        readers: 'coordinators, experts and specialists',
        blank_answers: false,
      }),
    ]);
    expect(sent(api, '/media/list_backups_holding_field_answers')).toEqual([]);
  });

  // The lift asks with no readers, and gets a count that no other question gets.
  const moving = (): FieldsCore => {
    const api = new FieldsCore()
      .answer(MOVING, answered({ answers: 1, to: 'coordinators, experts and specialists' }))
      .answer(CHANGE_READERS, answered(undefined));
    const call = api.call.bind(api);
    vi.spyOn(api, 'call').mockImplementation(
      <P extends OperationPath>(path: P, input: Parameters<typeof call<P>>[1]) => {
        const answer = call(path, input);
        return path === MOVING && (input as { readonly readers: unknown }).readers === null
          ? Promise.resolve(answered<P>({ answers: 7, to: 'every member' }))
          : answer;
      },
    );
    return api;
  };

  async function openReaders(api: FieldsCore): Promise<void> {
    await openFields(api);
    await openRow(NEST.name);
    await press('Cambiar quién lo lee o levantar la marca');
  }

  it('changes the readers and lifts nothing', async () => {
    const api = moving();
    await openReaders(api);
    expect(screen.getByRole('radio', { name: 'Solo coordinadoras' })).toBeDisabled();
    expect(
      screen.getByText(
        '1 respuesta pasa de la carpeta de coordinadores a la carpeta que comparten coordinadoras, expertas y especialistas.',
      ),
    ).toBeVisible();
    expect(screen.getByText(/^7 respuestas pasarían a la carpeta compartida/u)).toBeVisible();
    expect(screen.queryByText(/pierden el acceso/u)).not.toBeInTheDocument();

    await press('Confirmar');

    expect(sent(api, MOVING)).toContainEqual(
      expect.objectContaining({ readers: 'coordinators, experts and specialists' }),
    );
    expect(sent(api, CHANGE_READERS)).toEqual([
      expect.objectContaining({ readers: 'coordinators, experts and specialists' }),
    ]);
    expect(sent(api, '/annotation/lift_field_restriction')).toEqual([]);
  });

  it('takes a field that admits experts to the coordinators alone (V7)', async () => {
    const readers = 'coordinators, experts and specialists';
    const api = new FieldsCore([{ ...NEST, readers }])
      .answer(MOVING, answered({ answers: 120, to: 'coordinators only' }))
      .answer(CHANGE_READERS, answered(undefined));
    await openReaders(api);
    expect(
      screen.getByText('Ahora lo leen coordinadoras, expertas y especialistas.'),
    ).toBeVisible();
    expect(screen.getByRole('radio', { name: 'Solo coordinadoras' })).toBeChecked();
    expect(screen.getByRole('radio', { name: 'También expertas y especialistas' })).toBeDisabled();
    expect(screen.getByText(/pierden el acceso .* borran su copia/u)).toBeVisible();

    await press('Confirmar');

    expect(sent(api, CHANGE_READERS)).toEqual([
      expect.objectContaining({ readers: 'coordinators only' }),
    ]);
  });

  it('shows why the core refused a change of readers', async () => {
    await openReaders(moving().answer(CHANGE_READERS, refused('x', 403)));

    await press('Confirmar');

    expect(within(dialog()).getByRole('alert')).toHaveTextContent('Tu rol no permite este paso.');
  });

  it('confirms nothing while the answers cannot be counted', async () => {
    await openReaders(new FieldsCore().answer(MOVING, refused('x', 503)));

    expect(screen.getByRole('button', { name: 'Confirmar' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Levantar la marca' })).toBeDisabled();
    expect(within(dialog()).getByRole('alert')).toHaveTextContent('PACHA no puede hacerlo ahora.');
  });

  it.each([
    ['coordinators only', 'solo lo ven las coordinadoras'],
    ['coordinators, experts and specialists', 'lo ven las coordinadoras, expertas y especialistas'],
  ] as const)('says who reads a field kept to %s, and marks its row', async (readers, words) => {
    await openFields(new FieldsCore([{ ...NEST, readers }]));

    expect(screen.getByText(`Campo de lista · ${words}`)).toBeVisible();
    expect(fieldRow(/^Lugar de la madriguera lista · restringido$/u)).toBeVisible();
    expect(fieldRow(/^Lugar/u).querySelector('svg')).not.toBeNull();
  });

  it('says why a hidden field shows nothing, and offers no act', async () => {
    // The core keeps the readers of a field from a person whom its mark does not admit.
    await openFields(new FieldsCore([{ ...NEST, hidden: true, readers: null, values: [] }]));

    expect(screen.getByText(/La marca de restringido de este campo no te admite/u)).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Borrar el campo' })).not.toBeInTheDocument();
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument();
    expect(fieldRow(/^Lugar/u).querySelector('svg')).not.toBeNull();
  });

  it('offers no mark on a retired field', async () => {
    await openFields(new FieldsCore([{ ...DOING, retired: true }]));

    expect(
      screen.queryByRole('button', { name: 'Marcar como restringido' }),
    ).not.toBeInTheDocument();
  });
});

describe('the list and the card (UC-43 retrieve, listing)', () => {
  it('lets a coordinator who is no expert change a field', async () => {
    await openFields(new FieldsCore(), { ...COORDINATOR, roles: ['coordinator'] });

    expect(screen.getByRole('button', { name: 'Agregar un valor' })).toBeEnabled();
    expect(screen.queryByText(/Solo una coordinadora puede marcar/u)).not.toBeInTheDocument();
  });

  it('leaves a retired value out of the preview', async () => {
    const values = DOING.values.map((each) =>
      each.value === 'v-come' ? { ...each, status: 'Retired' as const } : each,
    );

    await openFields(new FieldsCore([{ ...DOING, values }]));

    const preview = within(screen.getByRole('region', { name: /^Vista previa/u }));
    expect(preview.queryByText('Come')).not.toBeInTheDocument();
    expect(preview.getByText(/Puedes elegir más de uno/u)).toBeVisible();
  });

  it('switches time ranges off for a number field', async () => {
    await openFields(new FieldsCore());
    await press('Nuevo campo');

    await userEvent.click(screen.getByRole('radio', { name: /^Número/u }));

    expect(screen.getByRole('radio', { name: /Rangos de tiempo/u })).toBeDisabled();
    expect(screen.getByRole('group', { name: 'Cómo se responde' })).toBeVisible();
  });

  it('says that a field and some of its values are retired', async () => {
    const values = DOING.values.map((each) =>
      each.value === 'v-come' ? { ...each, status: 'Retired' as const } : each,
    );

    await openFields(new FieldsCore([{ ...DOING, values, retired: true }]));

    expect(fieldRow(/^Qué hace lista · 2 valores · retirado · 1 retirado$/u)).toBeVisible();
    const card = within(screen.getByRole('region', { name: DOING.name }));
    // The badge of the field, and the note of the retired value.
    expect(card.getAllByText('retirado')).toHaveLength(2);
  });

  it('shows the unit, range and tolerance of a number field', async () => {
    await openFields(new FieldsCore([TAIL]));

    expect(screen.getByRole('textbox', { name: 'Rango' })).toHaveValue('de 0 a 120');
    expect(screen.getByRole('textbox', { name: 'Unidad' })).toHaveValue('cm');
    expect(
      screen.getByRole('textbox', { name: 'Cuánto pueden diferir dos respuestas' }),
    ).toHaveValue('2');
  });

  it('opens the consensus rule for a coordinator, after asking about the draft', async () => {
    await openFields(drafting(new FieldsCore([TAIL])));
    await replace('Nombre', 'Largo');

    await press('Abrir la regla de consenso');
    expect(window.location.hash).toBe('');
    await confirmInDialog('Descartar');

    expect(window.location.hash).toBe('#/regla');
  });

  it('offers an expert no way to the consensus rule', async () => {
    await openFields(new FieldsCore([TAIL]), EXPERT);

    expect(
      screen.queryByRole('button', { name: 'Abrir la regla de consenso' }),
    ).not.toBeInTheDocument();
  });

  it('opens the surveys from their tab', async () => {
    await openFields(new FieldsCore());

    await userEvent.click(screen.getByRole('radio', { name: 'Campañas' }));

    expect(window.location.hash).toBe('#/campanas');
  });

  it('shows why one field cannot be read', async () => {
    const api = new FieldsCore();
    const call = api.call.bind(api);
    vi.spyOn(api, 'call').mockImplementation(
      <P extends OperationPath>(path: P, input: Parameters<typeof call<P>>[1]) =>
        path === '/annotation/get_observation_field'
          ? Promise.resolve(refused<P>('x', 503))
          : call(path, input),
    );

    await openFields(api);

    expect(screen.getByRole('alert')).toHaveTextContent('PACHA no puede hacerlo ahora.');
  });

  it('drops the notice of an act when she opens another field', async () => {
    const api = new FieldsCore().answer('/annotation/mark_values_shown_first', answered(undefined));
    await openFields(api);
    await press('Mostrar primero «Descansa»');
    expect(screen.getByText('Guardado: «Qué hace».')).toBeVisible();

    await openRow(TAIL.name);

    expect(screen.queryByText('Guardado: «Qué hace».')).not.toBeInTheDocument();
  });
});

describe('the draft of a list field (UC-43 update, V1)', () => {
  it('saves a new description, and then holds no draft', async () => {
    const api = drafting();
    await openFields(api);
    await type('Qué registra', 'La conducta');

    await press('Guardar');

    expect(textChanges(api)).toEqual([
      { language: 'Spanish', purpose: 'description', text: 'La conducta', value: null },
    ]);
    expect(screen.queryByText(/sin guardar/u)).not.toBeInTheDocument();
  });

  it('keeps the staged name of one value when she renames another', async () => {
    const api = drafting();
    await openFields(api);
    for (const [old, renamed] of [
      ['Come', 'Pasta'],
      ['Camina', 'Anda'],
    ] as const) {
      await press(`Cambiar «${old}»`);
      await replace('Nombre', renamed);
      await press('Guardar el valor');
    }

    await press('Guardar');

    expect(textChanges(api)).toEqual([
      expect.objectContaining({ value: 'v-come', text: 'Pasta' }),
      expect.objectContaining({ value: 'v-camina', text: 'Anda' }),
    ]);
  });

  it('colours the note of a value that the draft retires', async () => {
    await openFields(drafting());
    await press('Cambiar «Descansa»');

    await inDialog('Retirar');

    // The words say it too, so the colour is no sole carrier of the meaning.
    expect(screen.getByText(/^retirar: 3 respuestas/u)).toHaveClass('fields-value-note--retiring');
  });

  it('keeps the draft when the save is refused', async () => {
    await openFields(drafting().answer(UPDATE, refused('x', 500)));
    await type('Qué registra', 'La conducta');

    await press('Guardar');

    expect(screen.getByText('Tienes 1 cambio sin guardar en «Qué hace»')).toBeVisible();
  });

  it('takes a retirement of the field back', async () => {
    await openFields(drafting());
    await press('Retirar el campo');

    await press('No retirar el campo');

    expect(screen.queryByText(/sin guardar/u)).not.toBeInTheDocument();
  });

  it('takes a retirement of a value back', async () => {
    await openFields(drafting());
    await press('Cambiar «Come»');
    await inDialog('Retirar');
    await press('Cambiar «Come»');

    await inDialog('No retirar');

    expect(screen.queryByText(/sin guardar/u)).not.toBeInTheDocument();
  });

  it('drops from the draft the retirement of a value that she deletes', async () => {
    const api = drafting(removing());
    await openFields(api);
    await press('Cambiar «Come»');
    await inDialog('Retirar');
    await press('Cambiar «Come»');
    await inDialog('Borrar');
    api.change({ ...DOING, values: DOING.values.filter((each) => each.value !== 'v-come') });

    await confirmInDialog('Borrar');

    await waitFor(() => {
      expect(screen.queryByText(/sin guardar/u)).not.toBeInTheDocument();
    });
  });
});

describe('an English page (D-466, D-807)', () => {
  afterEach(() => {
    window.history.replaceState(null, '', '/');
    vi.resetModules();
  });

  // The page's language and its texts are read as a module loads, so the page loads afresh.
  async function openInEnglish(api: FieldsCore): Promise<void> {
    window.history.replaceState(null, '', '/?language=en');
    vi.resetModules();
    const [{ ObservationFields }, { LocalApiProvider }] = await Promise.all([
      import('./ObservationFields.tsx'),
      import('../../api/LocalApiContext.tsx'),
    ]);
    await renderWithAnswers(() => {
      render(
        <LocalApiProvider api={api}>
          <ObservationFields person={COORDINATOR} />
        </LocalApiProvider>,
      );
    });
  }

  it('writes a new field in English, with its other name in Spanish', async () => {
    const api = new FieldsCore().answer(CREATE, answered(undefined));
    await openInEnglish(api);
    await press('New field');
    await type('Name', 'Ears');
    await type('Name in Spanish', 'Orejas');
    await type('What it records', 'The ears');
    await type('Values, one per line; the definition goes after ‘;’', 'Short');

    await press('Create field');

    expect(sent(api, CREATE)).toEqual([
      expect.objectContaining({
        field: expect.objectContaining({
          original_language: 'English',
          name_translations: [{ language: 'Spanish', text: 'Orejas' }],
          values: [expect.objectContaining({ original_language: 'English' })],
        }) as unknown,
      }),
    ]);
  });

  it('writes a new value in English', async () => {
    const api = drafting();
    await openInEnglish(api);
    await press('Add a value');
    await type('Name', 'Rolls');
    await inDialog('Add a value');

    await press('Save');

    expect(sent(api, UPDATE)).toEqual([
      expect.objectContaining({
        changes: expect.objectContaining({
          added_values: [expect.objectContaining({ original_language: 'English' })],
        }) as unknown,
      }),
    ]);
  });
});

describe('a value first written in English (D-807)', () => {
  it('lets her empty its Spanish name, and not its English one', async () => {
    const values = DOING.values.map((each) =>
      each.value === 'v-come'
        ? {
            ...each,
            name: 'Eats',
            name_translations: [{ language: 'Spanish' as const, text: 'Come' }],
          }
        : each,
    );
    await openFields(drafting(new FieldsCore([{ ...DOING, values }])));
    await press('Cambiar «Eats»');
    await replace('Nombre en inglés', '');
    await press('Guardar el valor');
    expect(screen.getByText('Escribe un nombre.')).toBeVisible();

    await replace('Nombre en inglés', 'Eats');
    await replace('Nombre', '');
    await press('Guardar el valor');

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });
});

describe('the numbers in the words of the screen', () => {
  it('speaks of one answer that a lift would move in the singular', () => {
    expect(FIELDS_TEXTS.wouldBeRead(1)).toMatch(/puede leerla fuera de PACHA/u);
  });

  it('groups the thousands as Spanish writes them', () => {
    expect(FIELDS_TEXTS.answers(12_000)).toMatch(/^12\.000 respuestas/u);
  });
});
