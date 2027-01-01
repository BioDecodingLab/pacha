import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import type { SignedInPerson } from '../../api/sign-in.tsx';
import { renderWithAnswers } from '../../testing/render-with-answers.ts';
import { tabStops } from '../../testing/tab-stops.ts';
import { ObservationFields } from './ObservationFields.tsx';
import {
  ANNOTATOR,
  answered,
  COORDINATOR,
  DOING,
  EXPERT,
  FieldsCore,
  NEST,
  refused,
  SPECIES,
  TAIL,
} from './fixtures.ts';
import {
  ADD,
  confirmInDialog,
  dialog,
  fieldRow,
  onEachTest,
  openFields,
  openSpecies,
  press,
  RESULT,
  sent,
  type,
  UPDATE,
} from '../../testing/fields-pages.tsx';

onEachTest();

describe('the list of fields (UC-43)', () => {
  it('tells a person who is no expert or coordinator that she defines no field', async () => {
    const api = new FieldsCore();

    await openFields(api, ANNOTATOR);

    expect(screen.getByText(/Solo una experta o una coordinadora/u)).toBeVisible();
    expect(api.calls).toEqual([]);
  });

  it('shows the values of a field with their uses, and the species list on its own page', async () => {
    await openFields(new FieldsCore());

    expect(fieldRow(/^Qué hace lista · 3 valores/u)).toBeVisible();
    expect(screen.getByText('40 respuestas lo usan')).toBeVisible();
    await userEvent.click(fieldRow(/^Especie/u));

    expect(window.location.hash).toBe('#/especies');
  });

  it('shows a fixed field with no act that changes it (D-802)', async () => {
    await openFields(new FieldsCore());

    await userEvent.click(fieldRow(/^Cuántos/u));

    expect(screen.getByText(/PACHA mantiene este campo fijo/u)).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Borrar el campo' })).not.toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: 'Marcar como restringido' }),
    ).not.toBeInTheDocument();
  });

  it('offers the restricted mark to a coordinator alone', async () => {
    await openFields(new FieldsCore(), EXPERT);

    expect(
      screen.queryByRole('button', { name: 'Marcar como restringido' }),
    ).not.toBeInTheDocument();
    expect(screen.getByText(/Solo una coordinadora puede marcar/u)).toBeVisible();
  });
});

describe('the acts of the mark before version 0.4.0 (D-1114)', () => {
  // The page as the window draws it, which asks the table of later parts.
  async function openToday(person: SignedInPerson): Promise<void> {
    await renderWithAnswers(() => {
      render(
        <LocalApiProvider api={new FieldsCore([DOING, { ...NEST, readers: 'coordinators only' }])}>
          <ObservationFields person={person} />
        </LocalApiProvider>,
      );
    });
  }

  it.each([
    ['an unmarked field', /^Qué hace/u, 'Marcar como restringido'],
    ['a marked field', /^Lugar/u, 'Cambiar quién lo lee o levantar la marca'],
  ])('offers a coordinator no act of the mark on %s', async (_, row, act) => {
    await openToday(COORDINATOR);
    await userEvent.click(fieldRow(row));

    expect(screen.queryByRole('button', { name: act })).not.toBeInTheDocument();
    expect(await tabStops(userEvent.setup())).not.toContain(act);
  });

  it('tells an expert nothing about who marks a field', async () => {
    await openToday(EXPERT);

    expect(screen.queryByText(/Solo una coordinadora puede marcar/u)).not.toBeInTheDocument();
  });
});

describe('the changes of a list field (UC-43 update, V1, E1, E2, E4, E9, E11)', () => {
  async function addValue(api: FieldsCore, name: string): Promise<void> {
    await openFields(api);
    await press('Agregar un valor');
    await type('Nombre', name);
    await userEvent.click(within(dialog()).getByRole('button', { name: 'Agregar un valor' }));
  }

  it('saves nothing until she saves, and discarding changes nothing (V1)', async () => {
    const api = new FieldsCore().answer(
      '/annotation/get_field_as_asked',
      answered({ name: 'Qué hace', values: [{ name: 'Se revuelca', definition: null }] }),
    );

    await addValue(api, 'Se revuelca');
    expect(screen.getByText('Tienes 1 cambio sin guardar en «Qué hace»')).toBeVisible();
    await press('Descartar');

    expect(screen.queryByText(/sin guardar/u)).not.toBeInTheDocument();
    expect(sent(api, UPDATE)).toEqual([]);
  });

  it('saves the draft with the new value (main-update)', async () => {
    const api = new FieldsCore()
      .answer('/annotation/get_field_as_asked', answered({ name: 'Qué hace', values: [] }))
      .answer(UPDATE, answered(undefined));

    await addValue(api, 'Se revuelca');
    await press('Guardar');

    expect(sent(api, UPDATE)).toEqual([
      expect.objectContaining({
        field: DOING.field,
        changes: expect.objectContaining({
          added_values: [expect.objectContaining({ name: 'Se revuelca' })],
        }) as unknown,
      }),
    ]);
    expect(screen.getByText('Guardado: «Qué hace».')).toBeVisible();
  });

  it('names the value that already holds a new name, and stops the save (E1)', async () => {
    const api = new FieldsCore()
      .answer('/annotation/get_field_as_asked', refused('NameAlreadyHeld'))
      .answer(
        '/annotation/get_name_holder',
        answered({ field: DOING.name, value: 'Come', retired: true }),
      );

    await addValue(api, 'come');

    expect(
      screen.getByText('«come» ya lo tiene el valor «Come» del campo «Qué hace». Está retirado.'),
    ).toBeVisible();
    expect(screen.getByRole('button', { name: 'Guardar' })).toBeDisabled();
  });

  it('warns how many proposals name a value before it retires it (E2)', async () => {
    const api = new FieldsCore()
      .answer('/annotation/count_proposals_naming', answered(5))
      .answer('/annotation/get_field_as_asked', answered({ name: 'Qué hace', values: [] }));
    await openFields(api);

    await press('Cambiar «Descansa»');
    await press('Retirar');
    expect(screen.getByText(/5 propuestas lo nombran/u)).toBeVisible();
    await confirmInDialog('Retirar de todos modos');

    expect(screen.getByText('retirar: 3 respuestas lo usan')).toBeVisible();
  });

  it('names the circle that a new dependency would make (E9)', async () => {
    const api = new FieldsCore()
      .answer('/annotation/get_field_as_asked', refused('DependencyCircle'))
      .answer('/annotation/list_dependency_circle', answered([TAIL.name, DOING.name]));
    await openFields(api);

    await userEvent.click(screen.getByRole('button', { name: TAIL.name }));

    expect(
      screen.getByText('El cambio haría un círculo de dependencias: Largo de la cola → Qué hace.'),
    ).toBeVisible();
    expect(sent(api, '/annotation/list_dependency_circle')).toEqual([
      expect.objectContaining({ field: DOING.field, depends_on: [TAIL.field] }),
    ]);
  });

  it('shows the field as it is now when someone else changed it (E4)', async () => {
    const api = new FieldsCore().answer(
      '/annotation/get_field_as_asked',
      refused('FieldChangedMeanwhile'),
    );

    await addValue(api, 'Se revuelca');

    expect(screen.getByText('Otra persona cambió este campo. Así está ahora.')).toBeVisible();
    expect(screen.queryByText(/sin guardar/u)).not.toBeInTheDocument();
  });

  it('names the fields that depend on the field it would retire (E11)', async () => {
    const api = new FieldsCore()
      .answer('/annotation/get_field_as_asked', refused('FieldHasCurrentDependents'))
      .answer('/annotation/list_dependent_fields', answered([TAIL.name]));
    await openFields(api);

    await press('Retirar el campo');

    expect(
      screen.getByText('Dependen de este campo: Largo de la cola. No cambió nada.'),
    ).toBeVisible();
  });

  it('marks a value to be seen first, keeping the others that already are (V4)', async () => {
    const api = new FieldsCore().answer('/annotation/mark_values_shown_first', answered(undefined));
    await openFields(api);

    await press('Mostrar primero «Descansa»');

    expect(sent(api, '/annotation/mark_values_shown_first')).toEqual([
      expect.objectContaining({ values: ['v-camina', 'v-come', 'v-descansa'] }),
    ]);
  });
});

describe('the deletion of a field or value (UC-43 delete, E3)', () => {
  it('shows what it removed', async () => {
    const api = new FieldsCore()
      .answer('/annotation/delete_field_value', answered(undefined))
      .answer(
        '/annotation/get_removal_summary',
        answered({
          removed_value: 'Come',
          removed_field: null,
          sequences_judged_again: 2,
          open_batches_left: ['RIV25-01'],
        }),
      );
    await openFields(api);

    await press('Cambiar «Come»');
    await press('Borrar');
    await confirmInDialog('Borrar');

    expect(
      screen.getByText(
        'Borrado: «Come». PACHA revisa de nuevo 2 secuencias. Salió de los lotes RIV25-01.',
      ),
    ).toBeVisible();
  });

  it('says to retire what answers use, and deletes nothing (E3)', async () => {
    const api = new FieldsCore().answer(
      '/annotation/delete_field_value',
      refused('FieldOrValueInUse'),
    );
    await openFields(api);

    await press('Cambiar «Camina»');
    await press('Borrar');
    await confirmInDialog('Borrar');

    expect(screen.getByText(/retíralo en vez de borrarlo/u)).toBeVisible();
    expect(sent(api, '/annotation/get_removal_summary')).toEqual([]);
  });
});

describe('a new field (UC-43 create, E1)', () => {
  it('creates a number field from its unit, range and difference', async () => {
    const api = new FieldsCore().answer(
      '/annotation/create_observation_field',
      answered(undefined),
    );
    await openFields(api);

    await press('Nuevo campo');
    await type('Nombre', 'Altura');
    await type('Qué registra', 'Cuánto mide');
    await userEvent.click(screen.getByRole('radio', { name: /^Número/u }));
    await type('Unidad', 'cm');
    await type('Rango', 'de 0 a 120,5');
    await type('Cuánto pueden diferir dos respuestas', '2 cm');
    await press('Crear campo');

    expect(sent(api, '/annotation/create_observation_field')).toEqual([
      expect.objectContaining({
        field: expect.objectContaining({
          name: 'Altura',
          kind: 'number',
          unit: 'cm',
          range: { lowest: 0, highest: 120.5 },
          tolerance: 2,
          values: [],
        }) as unknown,
      }),
    ]);
    expect(screen.getByText('Campo creado: «Altura».')).toBeVisible();
  });

  it('names the field that holds the name, and keeps the form (E1)', async () => {
    const api = new FieldsCore()
      .answer('/annotation/create_observation_field', refused('NameAlreadyHeld'))
      .answer(
        '/annotation/get_name_holder',
        answered({ field: TAIL.name, value: null, retired: false }),
      );
    await openFields(api);

    await press('Nuevo campo');
    await type('Nombre', 'largo de la cola');
    await type('Qué registra', 'El largo');
    await type('Valores, uno por línea; la definición va después de «;»', 'Corta');
    await press('Crear campo');

    expect(
      screen.getByText('«largo de la cola» ya lo tiene el campo «Largo de la cola».'),
    ).toBeVisible();
    expect(screen.getByRole('textbox', { name: 'Nombre' })).toHaveValue('largo de la cola');
  });
});

describe('the restricted mark (UC-43 V5, V7, E8, E12)', () => {
  const impact = (answers: number): ReturnType<typeof answered> =>
    answered({ answers, dataset_versions: ['Riachuelo v1'], packages: [] });

  it('warns of the answers before it marks, and blanks them if she chooses (E8)', async () => {
    const api = new FieldsCore()
      .answer('/annotation/get_restriction_impact', impact(7))
      .answer('/annotation/restrict_observation_field', answered(undefined))
      .answer('/media/list_backups_holding_field_answers', answered(['Disco azul']));
    await openFields(api);

    await press('Marcar como restringido');
    expect(
      screen.getByText(
        /ya tiene 7 respuestas\. .*para cualquier miembro fuera de PACHA, si no las vacías\./u,
      ),
    ).toBeVisible();
    await userEvent.click(screen.getByRole('switch', { name: /Vaciar las respuestas/u }));
    await press('Marcarlo como restringido');

    expect(sent(api, '/annotation/restrict_observation_field')).toEqual([
      expect.objectContaining({
        readers: 'coordinators only',
        agreeing_answers: 1,
        blank_answers: true,
        warning_confirmed: true,
      }),
    ]);
    expect(
      screen.getByText(/Copias de respaldo que PACHA aún no limpia: Disco azul\./u),
    ).toBeVisible();
  });

  it('names the fields that depend on the field, and marks nothing (E12)', async () => {
    const api = new FieldsCore()
      .answer('/annotation/get_restriction_impact', impact(0))
      .answer('/annotation/restrict_observation_field', refused('DependentFieldsNotRestricted'))
      .answer('/annotation/list_dependent_fields', answered([TAIL.name]));
    await openFields(api);

    await press('Marcar como restringido');
    await press('Marcarlo como restringido');

    expect(
      screen.getByText(/Dependen de este campo: Largo de la cola\. Sus respuestas podrían/u),
    ).toBeVisible();
    expect(sent(api, '/annotation/restrict_observation_field')).toEqual([
      expect.objectContaining({ blank_answers: false, warning_confirmed: false }),
    ]);
  });

  it('shows how many answers would move before it lifts the mark (V7)', async () => {
    const api = new FieldsCore()
      .answer('/annotation/get_answers_to_move', answered({ answers: 2, to: 'every member' }))
      .answer('/annotation/lift_field_restriction', answered(undefined));
    await openFields(api);
    await userEvent.click(fieldRow(new RegExp(`^${NEST.name}`, 'u')));

    await press('Cambiar quién lo lee o levantar la marca');
    expect(
      screen.getByText(
        '2 respuestas pasarían a la carpeta compartida, donde cualquier miembro puede leerlas fuera de PACHA.',
      ),
    ).toBeVisible();
    await press('Levantar la marca');

    expect(sent(api, '/annotation/get_answers_to_move')).toContainEqual(
      expect.objectContaining({ field: NEST.field, readers: null }),
    );
    expect(sent(api, '/annotation/lift_field_restriction')).toEqual([
      expect.objectContaining({ field: NEST.field }),
    ]);
    expect(sent(api, '/annotation/change_field_readers')).toEqual([]);
  });
});

describe('the guards of the screen', () => {
  it('asks before another field drops an unsaved draft', async () => {
    const api = new FieldsCore().answer(
      '/annotation/get_field_as_asked',
      answered({ name: 'Qué hace', values: [] }),
    );
    await openFields(api);
    await press('Retirar el campo');

    await userEvent.click(fieldRow(/^Largo de la cola/u));
    expect(within(dialog()).getByText(/Descartar los cambios/u)).toBeVisible();
    await userEvent.click(within(dialog()).getByRole('button', { name: 'Descartar' }));

    expect(screen.getByRole('region', { name: TAIL.name })).toBeVisible();
    expect(screen.queryByText(/sin guardar/u)).not.toBeInTheDocument();
  });

  it('shows the values as the field holds them after an act', async () => {
    const api = new FieldsCore().answer('/annotation/mark_values_shown_first', answered(undefined));
    await openFields(api);
    api.change({ ...DOING, values: DOING.values.slice(0, 1) });

    await press('Mostrar primero «Camina»');

    const preview = within(
      screen.getByRole('region', { name: 'Vista previa: así lo verá quien anota' }),
    );
    expect(preview.getByText('Camina')).toBeVisible();
    expect(preview.queryByText('Come')).not.toBeInTheDocument();
  });

  it('changes no value of a fixed list field (D-802)', async () => {
    await openFields(new FieldsCore([{ ...DOING, fixed: true }]));

    expect(screen.queryByRole('button', { name: 'Agregar un valor' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Cambiar «Camina»' })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Mostrar primero «Camina»' })).toBeDisabled();
  });

  it('asks a new number field for what it records, its unit, range and difference', async () => {
    const api = new FieldsCore();
    await openFields(api);
    await press('Nuevo campo');
    await type('Nombre', 'Altura');
    await userEvent.click(screen.getByRole('radio', { name: /^Número/u }));
    await press('Crear campo');
    expect(screen.getByText('Escribe qué registra el campo.')).toBeVisible();

    await type('Qué registra', 'Cuánto mide');
    await type('Unidad', 'cm');
    await type('Rango', 'de 120 a 0');
    await type('Cuánto pueden diferir dos respuestas', '2');
    await press('Crear campo');

    expect(screen.getByText(/Escribe la unidad, el rango/u)).toBeVisible();
    expect(sent(api, '/annotation/create_observation_field')).toEqual([]);
  });

  it('asks a new species for its scientific name, and a split for two of them', async () => {
    const api = new FieldsCore();
    await openSpecies(api);
    await press('Nuevo valor');
    await type('Nombre', 'Puma');
    await userEvent.click(within(dialog()).getByRole('button', { name: 'Agregar un valor' }));
    expect(screen.getByText('Escribe el nombre científico.')).toBeVisible();
    await press('Cancelar');

    await press('Dividir un valor');
    await userEvent.click(screen.getByRole('combobox', { name: 'Valor que se divide' }));
    await userEvent.click(screen.getByRole('option', { name: 'Oso andino' }));
    await type('Especies nuevas, una por línea: nombre; nombre científico', 'Oso; Ursus');
    await press('Confirmar');
    expect(screen.getByText(/escribe al menos dos nombres nuevos/u)).toBeVisible();

    await type('Especies nuevas, una por línea: nombre; nombre científico', '{enter}Otro oso');
    await press('Confirmar');

    expect(screen.getByText('Escribe el nombre científico.')).toBeVisible();
    expect(sent(api, UPDATE)).toEqual([]);
    expect(sent(api, '/annotation/split_value')).toEqual([]);
  });

  it('reads no species table from one line, which names no species', async () => {
    const api = new FieldsCore();
    await openSpecies(api);
    await press('Importar una lista (CSV)');
    await type('O pega la tabla aquí', 'Puma');
    await press('Agregar los valores');

    expect(screen.getByText(/PACHA no pudo leer la lista/u)).toBeVisible();
    expect(sent(api, ADD)).toEqual([]);
  });

  it('keeps a staged rename when she opens the value again', async () => {
    const api = new FieldsCore()
      .answer('/annotation/get_field_as_asked', answered({ name: 'Qué hace', values: [] }))
      .answer(UPDATE, answered(undefined));
    await openFields(api);
    await press('Cambiar «Come»');
    await userEvent.clear(screen.getByRole('textbox', { name: 'Nombre' }));
    await type('Nombre', 'Pasta');
    await press('Guardar el valor');

    await press('Cambiar «Pasta»');
    await press('Guardar el valor');
    await press('Guardar');

    expect(sent(api, UPDATE)).toEqual([
      expect.objectContaining({
        changes: expect.objectContaining({
          text_changes: [expect.objectContaining({ purpose: 'name', text: 'Pasta' })],
        }) as unknown,
      }),
    ]);
  });

  it('drops the draft of a field that it deletes, so that no other field takes it', async () => {
    const api = new FieldsCore()
      .answer('/annotation/delete_observation_field', answered(undefined))
      .answer('/annotation/get_field_as_asked', answered({ name: 'Qué hace', values: [] }))
      .answer(
        '/annotation/get_removal_summary',
        answered({
          removed_value: null,
          removed_field: 'Qué hace',
          sequences_judged_again: 0,
          open_batches_left: [],
        }),
      );
    await openFields(api);
    await press('Cambiar «Come»');
    await userEvent.clear(screen.getByRole('textbox', { name: 'Nombre' }));
    await type('Nombre', 'Pasta');
    await press('Guardar el valor');
    expect(screen.getByText(/sin guardar/u)).toBeVisible();
    await press('Borrar el campo');
    api.remove(DOING.field);

    await confirmInDialog('Borrar');

    await waitFor(() => {
      expect(screen.queryByText(/sin guardar/u)).not.toBeInTheDocument();
    });
  });

  it('lets her delete a retired field that no answer uses', async () => {
    await openFields(new FieldsCore([{ ...DOING, retired: true }]));

    expect(screen.getByRole('button', { name: 'Borrar el campo' })).toBeEnabled();
    expect(screen.queryByRole('button', { name: 'Retirar el campo' })).not.toBeInTheDocument();
  });

  it('confirms no restricted mark before it knows the answers, or with no agreeing one', async () => {
    const api = new FieldsCore();
    await openFields(api);

    await press('Marcar como restringido');
    expect(screen.getByRole('button', { name: 'Marcarlo como restringido' })).toBeDisabled();
    await press('Cancelar');
    api.answer(
      '/annotation/get_restriction_impact',
      answered({ answers: 0, dataset_versions: [], packages: [] }),
    );
    await press('Marcar como restringido');
    await userEvent.clear(screen.getByRole('textbox', { name: /Respuestas que lo dan/u }));
    await type('Respuestas que lo dan por Final', '0');
    await press('Marcarlo como restringido');

    expect(screen.getByText('Escribe un número entero de 1 a 10.')).toBeVisible();
    expect(sent(api, '/annotation/restrict_observation_field')).toEqual([]);
  });

  it('creates a list field with each value’s definition and what it depends on', async () => {
    const api = new FieldsCore().answer(
      '/annotation/create_observation_field',
      answered(undefined),
    );
    await openFields(api);
    await press('Nuevo campo');
    await type('Nombre', 'Cola');
    await type('Qué registra', 'La cola');
    await press('Crear campo');
    expect(screen.getByText('Escribe al menos un valor.')).toBeVisible();

    await type('Valores, uno por línea; la definición va después de «;»', 'Corta; Menos de 10 cm');
    await userEvent.click(within(dialog()).getByRole('button', { name: 'Especie' }));
    await press('Crear campo');

    expect(sent(api, '/annotation/create_observation_field')).toEqual([
      expect.objectContaining({
        field: expect.objectContaining({
          depends_on: [SPECIES.field],
          values_per_answer: false,
          values: [
            expect.objectContaining({
              name: 'Corta',
              definitions: [{ language: 'Spanish', text: 'Menos de 10 cm' }],
            }),
          ],
        }) as unknown,
      }),
    ]);
  });

  it('merges only two values or more into one name', async () => {
    const api = new FieldsCore()
      .answer('/annotation/merge_values', answered(undefined))
      .answer(
        '/annotation/get_value_change_result',
        answered({ old_values: [{ name: 'Come' }], new_values: [{ name: 'Pasta' }] }),
      );
    await openFields(api);
    await press('Dividir o unir valores');
    await userEvent.click(screen.getByRole('radio', { name: 'Unir valores' }));
    await userEvent.click(within(dialog()).getByRole('button', { name: 'Come' }));
    await type('Nombre nuevo', 'Pasta');
    await press('Confirmar');
    expect(screen.getByText(/Elige al menos dos valores/u)).toBeVisible();

    await userEvent.click(within(dialog()).getByRole('button', { name: 'Camina' }));
    await press('Confirmar');

    expect(sent(api, '/annotation/merge_values')).toEqual([
      expect.objectContaining({ replaced_values: ['v-camina', 'v-come'] }),
    ]);
  });
});

describe('the species list (UC-43 V2, V3, E1, E7)', () => {
  const table = (text: string): Promise<void> =>
    userEvent.type(screen.getByRole('textbox', { name: 'O pega la tabla aquí' }), text);

  it('shows each species under its genus, with its earlier name and rank', async () => {
    await openSpecies(new FieldsCore());

    const tree = within(screen.getByRole('region', { name: 'Taxonomía' }));
    expect(tree.getByText('Lycalopex', { exact: true })).toBeVisible();
    expect(
      tree.getByText('Zorro andino · antes «Lobo de páramo» · 0 respuestas lo usan'),
    ).toBeVisible();
    expect(tree.getByText('familia')).toBeVisible();
    // The three genera carry their badge, and the family that stands alone does not.
    expect(tree.getAllByText('género')).toHaveLength(3);

    await userEvent.type(tree.getByRole('searchbox', { name: 'Buscar en la lista' }), 'paramo');

    expect(tree.queryByText('Tremarctos ornatus')).not.toBeInTheDocument();
    expect(tree.getByText('Lycalopex culpaeus')).toBeVisible();
  });

  it('sends the table that she pastes and names what it refuses (V2, E1)', async () => {
    const api = new FieldsCore().answer(ADD, answered(undefined)).answer(
      RESULT,
      answered({
        added: ['Puma'],
        refused: ['Oso andino'],
        threat_proposals: [
          {
            scientific_name: 'Puma concolor',
            iucn_category: 'Endangered',
            national_category: 'Near Threatened',
          },
        ],
      }),
    );
    await openSpecies(api);

    await press('Importar una lista (CSV)');
    await table(
      'nombre;nombre científico{enter}Puma;Puma concolor{enter}Oso andino;Tremarctos ornatus{enter};Sin nombre',
    );
    await press('Agregar los valores');

    expect(sent(api, ADD)).toEqual([
      expect.objectContaining({
        field: SPECIES.field,
        table: expect.objectContaining({
          column_names: ['nombre', 'nombre científico'],
        }) as unknown,
      }),
    ]);
    const result = within(dialog());
    expect(result.getByRole('heading', { name: 'Se agregó 1 de 3 especies' })).toBeVisible();
    expect(result.getByText('Oso andino')).toBeVisible();
    expect(result.getByText(/^1 fila más no se agregó/u)).toBeVisible();
    expect(
      result.getByText(
        'Puma concolor · Lista de la UICN: En peligro · Lista nacional: Casi amenazada',
      ),
    ).toBeVisible();
  });

  it('adds nothing when a needed column is missing (E7)', async () => {
    const api = new FieldsCore().answer(ADD, refused('ValueTableLacksColumn', 422));
    await openSpecies(api);

    await press('Importar una lista (CSV)');
    await table('nombre{enter}Puma');
    await press('Agregar los valores');

    expect(screen.getByText(/le falta la columna de nombres científicos/u)).toBeVisible();
    expect(sent(api, RESULT)).toEqual([]);
  });

  it('says when the list cannot be read, and sends nothing (E7)', async () => {
    const api = new FieldsCore();
    await openSpecies(api);

    await press('Importar una lista (CSV)');
    await press('Agregar los valores');

    expect(screen.getByText(/PACHA no pudo leer la lista/u)).toBeVisible();
    expect(sent(api, ADD)).toEqual([]);
  });

  it('splits a species into two new ones and says what changed (V3)', async () => {
    const api = new FieldsCore().answer('/annotation/split_value', answered(undefined)).answer(
      '/annotation/get_value_change_result',
      answered({
        old_values: [{ name: 'Oso andino' }],
        new_values: [{ name: 'Oso del norte' }, { name: 'Oso del sur' }],
      }),
    );
    await openSpecies(api);

    await press('Dividir un valor');
    await userEvent.click(screen.getByRole('combobox', { name: 'Valor que se divide' }));
    await userEvent.click(screen.getByRole('option', { name: 'Oso andino' }));
    await userEvent.type(
      screen.getByRole('textbox', { name: /Especies nuevas/u }),
      'Oso del norte; Ursus norte{enter}Oso del sur; Ursus sur',
    );
    await press('Confirmar');

    expect(sent(api, '/annotation/split_value')).toEqual([
      expect.objectContaining({
        replaced_value: 's-oso',
        new_values: [
          expect.objectContaining({ name: 'Oso del norte', scientific_name: 'Ursus norte' }),
          expect.objectContaining({ name: 'Oso del sur', scientific_name: 'Ursus sur' }),
        ],
      }),
    ]);
    expect(screen.getByText(/Oso andino ahora es Oso del norte, Oso del sur\./u)).toBeVisible();
  });

  it('adds one species at once, with its scientific name', async () => {
    const api = new FieldsCore().answer(UPDATE, answered(undefined));
    await openSpecies(api);

    await press('Nuevo valor');
    await type('Nombre', 'Puma');
    await type('Nombre científico', 'Puma concolor');
    await userEvent.click(within(dialog()).getByRole('button', { name: 'Agregar un valor' }));

    expect(sent(api, UPDATE)).toEqual([
      expect.objectContaining({
        field: SPECIES.field,
        changes: expect.objectContaining({
          added_values: [expect.objectContaining({ scientific_name: 'Puma concolor' })],
        }) as unknown,
      }),
    ]);
  });
});

describe('the guards against a lost draft or a misread act', () => {
  const asAsked = (): FieldsCore =>
    new FieldsCore().answer(
      '/annotation/get_field_as_asked',
      answered({ name: 'Qué hace', values: [] }),
    );

  async function stageRename(name: string): Promise<void> {
    await press('Cambiar «Come»');
    await userEvent.clear(screen.getByRole('textbox', { name: 'Nombre' }));
    await type('Nombre', name);
    await press('Guardar el valor');
  }

  it('asks before the species list takes her away from an unsaved draft (V1)', async () => {
    await openFields(asAsked());
    await press('Retirar el campo');

    await userEvent.click(fieldRow(/^Especie/u));

    expect(window.location.hash).toBe('');
    await confirmInDialog('Descartar');
    expect(window.location.hash).toBe('#/especies');
  });

  it('asks before another settings tab takes her away from an unsaved draft (V1)', async () => {
    await openFields(asAsked());
    await press('Retirar el campo');

    await userEvent.click(screen.getByRole('radio', { name: 'Individuos' }));

    expect(window.location.hash).toBe('');
    await confirmInDialog('Descartar');
    expect(window.location.hash).toBe('#/individuos');
  });

  it('keeps the draft when she selects the field that she is on', async () => {
    await openFields(asAsked());
    await press('Retirar el campo');

    await userEvent.click(fieldRow(/^Qué hace/u));

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(screen.getByText(/sin guardar/u)).toBeVisible();
  });

  it('drops from the draft a value that she deletes', async () => {
    const api = asAsked()
      .answer('/annotation/delete_field_value', answered(undefined))
      .answer(
        '/annotation/get_removal_summary',
        answered({
          removed_value: 'Come',
          removed_field: null,
          sequences_judged_again: 0,
          open_batches_left: [],
        }),
      );
    await openFields(api);
    await stageRename('Pasta');
    await press('Cambiar «Pasta»');
    await press('Borrar');
    api.change({ ...DOING, values: DOING.values.filter((each) => each.value !== 'v-come') });

    await confirmInDialog('Borrar');

    await waitFor(() => {
      expect(screen.queryByText(/sin guardar/u)).not.toBeInTheDocument();
    });
  });

  it.each([
    ['a list field', /^Qué hace/u],
    ['a number field', /^Largo de la cola/u],
  ])('asks for a name when a rename of %s leaves it empty', async (_, row) => {
    await openFields(asAsked());
    await userEvent.click(fieldRow(row));

    await userEvent.clear(screen.getByRole('textbox', { name: 'Nombre' }));

    expect(screen.getByText('Escribe un nombre.')).toBeVisible();
    expect(screen.getByRole('button', { name: 'Guardar' })).toBeDisabled();
  });

  it('names a value that a new field repeats, and sends nothing (E1)', async () => {
    const api = new FieldsCore();
    await openFields(api);
    await press('Nuevo campo');
    await type('Nombre', 'Orejas');
    await type('Qué registra', 'La forma de las orejas');
    await type('Valores, uno por línea; la definición va después de «;»', 'Cortas{enter}cortas');

    await press('Crear campo');

    expect(screen.getByText('Dos valores se llaman «cortas».')).toBeVisible();
    expect(sent(api, '/annotation/create_observation_field')).toEqual([]);
  });

  it('asks again for a difference below zero', async () => {
    const api = new FieldsCore();
    await openFields(api);
    await press('Nuevo campo');
    await type('Nombre', 'Orejas');
    await type('Qué registra', 'El largo de las orejas');
    await userEvent.click(screen.getByRole('radio', { name: /^Número/u }));
    await type('Unidad', 'cm');
    await type('Rango', 'de 0 a 20');
    await type('Cuánto pueden diferir dos respuestas', '-1');

    await press('Crear campo');

    expect(screen.getByText(/^Escribe la unidad, el rango/u)).toBeVisible();
    expect(sent(api, '/annotation/create_observation_field')).toEqual([]);
  });

  it('splits a value of a list field into two named with their definitions (V3)', async () => {
    const api = new FieldsCore()
      .answer('/annotation/split_value', answered(undefined))
      .answer(
        '/annotation/get_value_change_result',
        answered({ old_values: [{ name: 'Come' }], new_values: [{ name: 'Pasta' }] }),
      );
    await openFields(api);
    await press('Dividir o unir valores');
    await userEvent.click(screen.getByRole('combobox', { name: 'Valor que se divide' }));
    await userEvent.click(screen.getByRole('option', { name: 'Come' }));
    await type(
      'Nombres nuevos, uno por línea; la definición va después de «;»',
      'Pasta; Hierba{enter}Ramonea',
    );

    await press('Confirmar');

    expect(sent(api, '/annotation/split_value')).toEqual([
      expect.objectContaining({
        new_values: [
          expect.objectContaining({
            name: 'Pasta',
            scientific_name: null,
            definitions: [{ language: 'Spanish', text: 'Hierba' }],
          }),
          expect.objectContaining({ name: 'Ramonea', definitions: [] }),
        ],
      }),
    ]);
  });

  it('asks for at most ten agreeing answers (V5)', async () => {
    const api = new FieldsCore().answer(
      '/annotation/get_restriction_impact',
      answered({ answers: 0, dataset_versions: [], packages: [] }),
    );
    await openFields(api);
    await press('Marcar como restringido');
    const agreeing = screen.getByRole('textbox', {
      name: 'Respuestas que lo dan por Final',
    });
    await userEvent.clear(agreeing);
    await userEvent.type(agreeing, '11');

    await press('Marcarlo como restringido');

    expect(screen.getByText('Escribe un número entero de 1 a 10.')).toBeVisible();
    expect(sent(api, '/annotation/restrict_observation_field')).toEqual([]);
  });

  it('reads the fields again when a table was added but its result cannot be read', async () => {
    const api = new FieldsCore()
      .answer(ADD, answered(undefined))
      .answer(RESULT, refused('Unexpected', 500));
    await openFields(api);
    await press('Pegar una lista');
    await type('O pega la tabla aquí', 'Trota');
    await press('Agregar los valores');
    const before = sent(api, '/annotation/list_observation_fields').length;

    await press('Cancelar');

    await waitFor(() => {
      expect(sent(api, '/annotation/list_observation_fields').length).toBeGreaterThan(before);
    });
  });

  it('writes nothing when she keeps a species as it is', async () => {
    const api = new FieldsCore();
    await openSpecies(api);
    await userEvent.click(screen.getByRole('button', { name: /^Tremarctos ornatus/u }));

    await press('Guardar el valor');

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(sent(api, UPDATE)).toEqual([]);
  });

  it('shows the species list as it is now when another change came first (E4)', async () => {
    const api = new FieldsCore().answer(UPDATE, refused('FieldChangedMeanwhile'));
    await openSpecies(api);
    const before = sent(api, '/annotation/list_observation_fields').length;
    await press('Nuevo valor');
    await type('Nombre', 'Puma');
    await type('Nombre científico', 'Puma concolor');

    await userEvent.click(within(dialog()).getByRole('button', { name: 'Agregar un valor' }));

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent('Otra persona cambió este campo.');
    expect(sent(api, '/annotation/list_observation_fields').length).toBeGreaterThan(before);
  });

  it('leaves a retired species out of those seen first (D-241)', async () => {
    const values = SPECIES.values.map((each) =>
      each.value === 's-tapir' ? { ...each, status: 'Retired' as const } : each,
    );
    await openSpecies(new FieldsCore([{ ...SPECIES, values }]));

    expect(screen.getByText(/Marca con la estrella/u)).toBeVisible();
  });
});

describe('what each act of the screen leaves out or keeps', () => {
  const asAsked = (fields = new FieldsCore()): FieldsCore =>
    fields.answer('/annotation/get_field_as_asked', answered({ name: 'Qué hace', values: [] }));

  const retiredCome = {
    ...DOING,
    values: DOING.values.map((each) =>
      each.value === 'v-come' ? { ...each, status: 'Retired' as const } : each,
    ),
  };

  async function startNewField(name: string): Promise<void> {
    await press('Nuevo campo');
    if (name !== '') {
      await type('Nombre', name);
    }
    await type('Qué registra', 'El largo de las orejas');
  }

  async function chooseNumber(unit: string): Promise<void> {
    await userEvent.click(screen.getByRole('radio', { name: /^Número/u }));
    if (unit !== '') {
      await type('Unidad', unit);
    }
    await type('Rango', 'de 0 a 20');
    await type('Cuánto pueden diferir dos respuestas', '1');
  }

  it('says a hidden field is restricted, and counts none of its values', async () => {
    await openFields(new FieldsCore([DOING, { ...NEST, hidden: true }]));

    expect(fieldRow(/^Lugar de la madriguera restringido · oculto$/u)).toBeVisible();
  });

  it('drops the draft when the save finds the field changed (E4)', async () => {
    const api = asAsked().answer(UPDATE, refused('FieldChangedMeanwhile'));
    await openFields(api);
    await press('Retirar el campo');

    await press('Guardar');

    expect(screen.queryByText(/sin guardar/u)).not.toBeInTheDocument();
  });

  it('counts no change when she writes the saved name back', async () => {
    await openFields(asAsked());
    const name = screen.getByRole('textbox', { name: 'Nombre' });

    await userEvent.type(name, 's');
    await userEvent.type(name, '{backspace}');

    expect(screen.queryByText(/sin guardar/u)).not.toBeInTheDocument();
  });

  it('counts no change when she puts the dependencies back', async () => {
    await openFields(asAsked());
    const chip = screen.getByRole('button', { name: 'Especie' });

    await userEvent.click(chip);
    await userEvent.click(chip);

    expect(screen.queryByText(/sin guardar/u)).not.toBeInTheDocument();
  });

  it('offers no star and no retirement on a retired value', async () => {
    await openFields(new FieldsCore([retiredCome]));

    expect(screen.getByRole('button', { name: 'Mostrar primero «Come»' })).toBeDisabled();
    await press('Cambiar «Come»');

    expect(within(dialog()).queryByRole('button', { name: 'Retirar' })).not.toBeInTheDocument();
  });

  it('offers a number field no value to add, split or paste', async () => {
    await openFields(new FieldsCore([TAIL]));

    expect(screen.queryByRole('button', { name: 'Agregar un valor' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Pegar una lista' })).not.toBeInTheDocument();
  });

  it.each([
    ['no name', '', 'cm', 'Escribe un nombre.'],
    ['a number with no unit', 'Orejas', '', /^Escribe la unidad/u],
  ])('sends no new field with %s', async (_, name, unit, words) => {
    const api = new FieldsCore();
    await openFields(api);
    await startNewField(name);
    await chooseNumber(unit);

    await press('Crear campo');

    expect(screen.getByText(words)).toBeVisible();
    expect(sent(api, '/annotation/create_observation_field')).toEqual([]);
  });

  it('sends a number with one answer per animal and its English name', async () => {
    const api = new FieldsCore().answer('/annotation/create_observation_field', answered('f-new'));
    await openFields(api);
    await startNewField('Orejas');
    await type('Nombre en inglés', 'Ears');
    await userEvent.click(screen.getByRole('radio', { name: /Rangos de tiempo/u }));
    await chooseNumber('cm');

    await press('Crear campo');

    expect(sent(api, '/annotation/create_observation_field')).toEqual([
      expect.objectContaining({
        field: expect.objectContaining({
          answer_granularity: 'one answer per animal',
          name_translations: [{ language: 'English', text: 'Ears' }],
        }) as unknown,
      }),
    ]);
  });

  it('names a value that a split repeats, and sends nothing (E1)', async () => {
    const api = new FieldsCore();
    await openSpecies(api);
    await press('Dividir un valor');
    await userEvent.click(screen.getByRole('combobox', { name: 'Valor que se divide' }));
    await userEvent.click(screen.getByRole('option', { name: 'Oso andino' }));
    await userEvent.type(
      screen.getByRole('textbox', { name: /Especies nuevas/u }),
      'Oso; Ursus norte{enter}oso; Ursus sur',
    );

    await press('Confirmar');

    expect(screen.getByText('Dos valores se llaman «oso».')).toBeVisible();
    expect(sent(api, '/annotation/split_value')).toEqual([]);
  });

  it('asks a value for a name before it keeps its rename', async () => {
    await openFields(new FieldsCore());
    await press('Cambiar «Come»');
    await userEvent.clear(screen.getByRole('textbox', { name: 'Nombre' }));

    await press('Guardar el valor');

    expect(within(dialog()).getByText('Escribe un nombre.')).toBeVisible();
  });

  it('saves a new definition of a value', async () => {
    const api = asAsked().answer(UPDATE, answered(undefined));
    await openFields(api);
    await press('Cambiar «Come»');
    await type('Definición en una línea', 'Ingiere');
    await press('Guardar el valor');

    await press('Guardar');

    expect(sent(api, UPDATE)).toEqual([
      expect.objectContaining({
        changes: expect.objectContaining({
          text_changes: [
            expect.objectContaining({ purpose: 'definition', text: 'Ingiere', value: 'v-come' }),
          ],
        }) as unknown,
      }),
    ]);
  });
});

describe('the notes of a draft’s rows (frame 53:3441)', () => {
  const asAsked = (): FieldsCore =>
    new FieldsCore().answer(
      '/annotation/get_field_as_asked',
      answered({ name: 'Qué hace', values: [] }),
    );

  it('notes a new value with its English name and definition', async () => {
    await openFields(asAsked());
    await press('Agregar un valor');
    await type('Nombre', 'Se revuelca');
    await type('Nombre en inglés', 'Wallows');
    await type('Definición en una línea', 'Se tumba en el barro');

    await userEvent.click(within(dialog()).getByRole('button', { name: 'Agregar un valor' }));

    expect(screen.getByText('nuevo · en inglés «Wallows» · «Se tumba en el barro»')).toBeVisible();
  });

  it('notes that a value no answer uses will be retired', async () => {
    await openFields(asAsked());
    await press('Cambiar «Come»');

    await userEvent.click(within(dialog()).getByRole('button', { name: 'Retirar' }));

    expect(screen.getByText('se retirará')).toBeVisible();
  });
});

describe('the preview of a saved field (V4)', () => {
  it('draws the values seen first before the others', async () => {
    const values = DOING.values.map((each) => ({
      ...each,
      shown_first: each.value === 'v-descansa',
    }));

    await openFields(new FieldsCore([{ ...DOING, values }]));

    const preview = screen.getByRole('region', { name: /^Vista previa/u });
    expect(
      within(preview)
        .getAllByRole('listitem')
        .map((each) => each.textContent),
    ).toEqual(['Descansa', 'Camina', 'Come']);
  });
});
