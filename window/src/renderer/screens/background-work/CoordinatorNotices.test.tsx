/**
 * The coordinator's notices of UC-10 on the screen «Avisos» and in the dialog «Avisos para
 * coordinadoras», against a fake core: what each notice says, which person it names, which act
 * it offers and which calls it makes.
 */

import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';

import { CurrentPersonProvider } from '../../api/current-person.tsx';
import type { OperationInput, OperationPath, OperationResult } from '../../api/local-api.ts';
import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import { done, MARIO, NORA, SIGNED_IN_PATH } from '../../api/sign-in-fixtures.ts';
import { SignInProvider } from '../../api/sign-in.tsx';
import { ShellList } from '../../../shared/api/shell-lists.ts';
import { Glyph, type GlyphName } from '../../components/icons.tsx';
import {
  ACCESS,
  DRIVE_ACCESS,
  NOT_SHARED,
  ADDED,
  aKindNotice,
  aRefusedAct,
  BRUNO,
  CoordinatorCore,
  type CoordinatorLists,
  FORGED_FILE,
  ITEMS,
  KEPT,
  KEY,
  NEW_KEY,
  NORA_ID,
  NOW,
  nth,
  REFUSED_ACTS,
  REFUSED_KEY,
  SILENCE,
  TANIA,
} from './fixtures.ts';
import { NoticesScreen } from './NoticesScreen.tsx';

const DIALOG = 'Avisos para coordinadoras';

beforeEach(() => {
  window.localStorage.clear();
});

function show(api: CoordinatorCore): { unmount: () => void } {
  return render(
    <LocalApiProvider api={api}>
      <SignInProvider api={api}>
        <CurrentPersonProvider person={NORA_ID}>
          <NoticesScreen now={NOW} />
        </CurrentPersonProvider>
      </SignInProvider>
    </LocalApiProvider>,
  );
}

function called(api: CoordinatorCore, path: string): unknown[] {
  return api.calls.filter((call) => call.path === path).map((call) => call.input);
}

async function cards(): Promise<readonly string[]> {
  const dialog = await screen.findByRole('dialog', { name: DIALOG });
  return within(dialog)
    .getAllByRole('listitem')
    .map((card) => card.querySelector('p')?.textContent ?? '');
}

async function rows(): Promise<readonly string[]> {
  const list = await screen.findByRole('region', { name: 'Tus avisos' });
  return within(list)
    .getAllByRole('listitem')
    .map((row) => row.textContent);
}

/** A coordinator's core that holds each answer of one operation until the test releases it. */
class HeldCore extends CoordinatorCore {
  readonly held: (() => void)[] = [];
  private readonly path: OperationPath;

  constructor(path: OperationPath, lists: CoordinatorLists = {}) {
    super(lists);
    this.path = path;
  }

  override call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    // The answer is the one that the core holds at the call, however late it leaves.
    const result = super.call(path, input);
    return path === this.path
      ? new Promise((resolve) => {
          this.held.push(() => {
            resolve(result);
          });
        })
      : result;
  }
}

/** Lets one held answer leave, and the screen draw it. */
async function release(api: HeldCore, index: number): Promise<void> {
  await act(async () => {
    nth(api.held, index)();
    await Promise.resolve();
  });
}

function glyphMarkup(name: GlyphName): string {
  const drawn = render(<Glyph name={name} />);
  const markup = drawn.container.innerHTML;
  drawn.unmount();
  return markup;
}

const untilSigned = (files: string): string =>
  `Antes de aplicar los archivos ${files}, las demás computadoras esperan la firma de una computadora de la coordinación.`;

describe('the dialog of the coordinators’ notices', () => {
  it('names the member who added a computer and marks her card read (UC-10 V6)', async () => {
    const api = new CoordinatorCore({ notices: [ADDED] });
    show(api);
    const dialog = await screen.findByRole('dialog', { name: DIALOG });
    await within(dialog).findByText(/Tania Rosero/u);
    // The sentence describes the button, so two cards of one title tell apart by ear.
    expect(
      within(dialog).getByRole('button', { name: 'Entendido: Computadora nueva' }),
    ).toHaveAccessibleDescription(/Tania Rosero añadió una computadora/u);

    await userEvent.click(
      within(dialog).getByRole('button', { name: 'Entendido: Computadora nueva' }),
    );

    expect(called(api, '/synchronisation/get_person')).toEqual([
      { coordinator: NORA_ID, person: TANIA },
    ]);
    expect(called(api, '/desktop_shell/mark_notices_read')).toEqual([
      { member: NORA_ID, notices: [ADDED.notice] },
    ]);
    expect(dialog).toHaveTextContent(
      'En la computadora de Nora Salcedo, coordinador. Cada coordinador recibe estos avisos en la suya.',
    );
  });

  it('words each cause of a card, with its person and its time (UC-10 V6, E9.1, E12, E15, E27)', async () => {
    const api = new CoordinatorCore({
      notices: [ADDED, NEW_KEY, FORGED_FILE, REFUSED_KEY, ITEMS, KEPT],
    });

    show(api);
    await screen.findAllByText(/La computadora de Bruno Salas/u);

    expect(await cards()).toEqual([
      `Computadora nueva. Tania Rosero añadió una computadora. ${untilSigned('de la computadora nueva')} Llegó a las 9:10.`,
      `Llave nueva. La computadora de Bruno Salas tiene una llave nueva: se restauró desde una copia o se clonó. ${untilSigned('firmados con la llave nueva')} Llegó a las 9:10.`,
      'Archivo rechazado. Un archivo nombra la computadora con la llave 56b11927…, pero su firma no es la de esa computadora. No se aplicó nada de él; sigue en la nube tal como está.',
      'Registro de llave rechazado. Una computadora de la coordinación no firmó el registro de una llave, porque lo escribió una cuenta ajena o porque no prueba la contraseña de PACHA de la persona. Ninguna computadora confía en esa llave.',
      'Quedan pocos elementos en la nube. La carpeta de la organización llegó al 80 % del límite de elementos de su unidad compartida. Quedan 100.000. Se sigue importando y respondiendo.',
      'Actos guardados que no cuentan. Tania Rosero envió 3 actos que llegaron después de que terminara su acceso. Se guardan sin contar, y la coordinación puede contarlos.',
    ]);
  });

  it('draws the files that no coordinator can count, one card per file (UC-10 E18, E23)', async () => {
    const api = new CoordinatorCore({ refused: REFUSED_ACTS });

    show(api);
    await screen.findByRole('dialog', { name: DIALOG });
    await screen.findAllByText(/Bruno Salas con 2 registros/u);

    expect(await cards()).toEqual([
      'Archivo que no cuenta. Un archivo de Bruno Salas con 2 registros llegó a las 9:05, firmado con la llave 56b11927…, que estaba revocada. Se guarda marcado «no contado», con su razón, y ninguna coordinadora puede contarlo.',
      'Acto que no cuenta. Tania Rosero envió, con la llave 56b11927…, un acto que no podía hacer. El acto llegó a las 9:05. Se guarda marcado «no contado», con su razón, y ninguna coordinadora puede contarlo.',
    ]);
    expect(called(api, '/synchronisation/list_refused_acts')[0]).toEqual({ coordinator: NORA_ID });
  });

  it('does not show a file again once she understood it, though the list keeps it', async () => {
    const api = new CoordinatorCore({ refused: [aRefusedAct(7, 'KeyRevoked')] });
    const first = show(api);
    await userEvent.click(
      within(await screen.findByRole('dialog', { name: DIALOG })).getByRole('button', {
        name: 'Entendido: Archivo que no cuenta',
      }),
    );
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    first.unmount();

    show(new CoordinatorCore({ refused: [aRefusedAct(7, 'KeyRevoked')] }));

    const list = await screen.findByRole('region', { name: 'Actos que no cuentan' });
    expect(within(list).getByRole('listitem')).toHaveTextContent('Archivo que no cuenta');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('opens once, so a notice that arrives later shows as a row', async () => {
    const api = new CoordinatorCore({ notices: [ADDED] });
    show(api);
    await userEvent.click(
      nth(
        within(await screen.findByRole('dialog', { name: DIALOG })).getAllByRole('button', {
          name: 'Cerrar',
        }),
        0,
      ),
    );
    api.answer('/desktop_shell/list_notices', { outcome: 'done', answer: [ADDED, ITEMS] });

    act(() => {
      api.announce(ShellList.Notices);
    });

    expect(await screen.findByText('Quedan pocos elementos en la nube')).toBeInTheDocument();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('stays closed when the first list holds no card', async () => {
    const api = new CoordinatorCore();
    show(api);
    await screen.findByText('No tienes avisos sin leer.');
    // Without a file that does not count, its heading stays away too.
    expect(screen.queryByRole('region', { name: 'Actos que no cuentan' })).not.toBeInTheDocument();
    api.answer('/desktop_shell/list_notices', { outcome: 'done', answer: [ADDED] });

    act(() => {
      api.announce(ShellList.Notices);
    });

    expect(await screen.findByText('Computadora nueva')).toBeInTheDocument();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('draws no card for a notice that she read before', async () => {
    const api = new CoordinatorCore({ notices: [{ ...ADDED, read: true }] });

    show(api);

    expect(await screen.findByText('Computadora nueva')).toBeInTheDocument();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('stays closed once she understood its last card', async () => {
    const api = new CoordinatorCore({ notices: [ADDED] });
    show(api);
    const dialog = await screen.findByRole('dialog', { name: DIALOG });
    api.answer('/desktop_shell/list_notices', { outcome: 'done', answer: [] });
    await userEvent.click(
      within(dialog).getByRole('button', { name: 'Entendido: Computadora nueva' }),
    );
    await screen.findByText('No tienes avisos sin leer.');
    api.answer('/desktop_shell/list_notices', { outcome: 'done', answer: [ITEMS] });

    act(() => {
      api.announce(ShellList.Notices);
    });

    expect(await screen.findByText('Quedan pocos elementos en la nube')).toBeInTheDocument();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('opens for the waiting notices though no core lists the files', async () => {
    const api = new CoordinatorCore({ notices: [ADDED] }).answer(
      '/synchronisation/list_refused_acts',
      { outcome: 'core-unavailable' },
    );

    show(api);

    expect(await screen.findByRole('dialog', { name: DIALOG })).toBeInTheDocument();
  });

  it('waits for the notices when the files are listed first', async () => {
    const api = new HeldCore('/desktop_shell/list_notices', { notices: [ADDED] });
    show(api);
    await waitFor(() => {
      expect(called(api, '/synchronisation/list_refused_acts')).toHaveLength(1);
    });
    // The answer of the files is already on its way, so one turn lets the screen take it.
    await act(async () => {
      await Promise.resolve();
    });

    await release(api, 0);

    expect(await screen.findByRole('dialog', { name: DIALOG })).toBeInTheDocument();
  });

  it('gives a coordinator no card for the silence of the coordination (UC-10 E28)', async () => {
    show(new CoordinatorCore({ notices: [SILENCE] }));

    expect((await rows())[0]).toContain('Están detenidos');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it.each([
    ['Inactive', 'una persona anonimizada'],
    ['Active', 'una persona del equipo'],
  ])('names a person without a name, who is %s, as «%s»', async (status, name) => {
    const api = new CoordinatorCore({
      refused: [aRefusedAct(7, 'KeyRevoked', NORA.person)],
    }).answer('/synchronisation/get_person', {
      outcome: 'done',
      answer: { full_name: '', display_name: null, status },
    } as unknown as OperationResult<'/synchronisation/get_person'>);

    show(api);
    await screen.findByRole('dialog', { name: DIALOG });
    await waitFor(() => {
      expect(called(api, '/synchronisation/get_person')).toHaveLength(1);
    });
    // The words before the answer also read «una persona del equipo», so the answer goes first.
    await act(async () => {
      await Promise.resolve();
    });

    expect(
      screen.getAllByText(new RegExp(`^Un archivo de ${name} con un registro`, 'u')),
    ).not.toHaveLength(0);
  });

  it('holds the reviewed access alone, whatever else waits unread', async () => {
    const api = new CoordinatorCore({ notices: [ADDED, ACCESS], refused: REFUSED_ACTS });
    show(api);
    await userEvent.click(
      nth(
        within(await screen.findByRole('dialog', { name: DIALOG })).getAllByRole('button', {
          name: 'Cerrar',
        }),
        0,
      ),
    );

    await userEvent.click(screen.getByRole('button', { name: /^Revisar el acceso/u }));

    expect(await cards()).toEqual([
      expect.stringMatching(/^PACHA quitó un acceso que no debería existir\./u),
    ]);
  });

  it('names no link and no cloud to a coordinator whose folders sit on a drive (D-812)', async () => {
    show(new CoordinatorCore({ notices: [DRIVE_ACCESS], onDrive: true }));

    const row = await screen.findByText(/los permisos de la unidad/u);

    expect(row).toHaveTextContent('para los demás usuarios de la unidad');
    expect(row).not.toHaveTextContent(/enlace|nube/u);
  });

  it('names the person whose folders she shares herself in the storage', async () => {
    show(new CoordinatorCore({ notices: [NOT_SHARED] }));

    expect(
      await screen.findByText(
        /No pudo compartir la carpeta compartida y la tercera carpeta con Bruno Salas\./u,
      ),
    ).toBeVisible();
  });

  it('closes the reviewed card once the list drops its notice, and stays closed', async () => {
    const api = new CoordinatorCore({ notices: [ACCESS] });
    show(api);
    await userEvent.click(await screen.findByRole('button', { name: /^Revisar el acceso/u }));
    await screen.findByRole('dialog', { name: DIALOG });
    api.answer('/desktop_shell/list_notices', { outcome: 'done', answer: [] });
    act(() => {
      api.announce(ShellList.Notices);
    });
    await screen.findByText('No tienes avisos sin leer.');
    api.answer('/desktop_shell/list_notices', { outcome: 'done', answer: [ACCESS] });

    act(() => {
      api.announce(ShellList.Notices);
    });

    expect(await screen.findByRole('button', { name: /^Revisar el acceso/u })).toBeInTheDocument();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('says inside the dialog that a mark failed, and keeps the card', async () => {
    const api = new CoordinatorCore({ notices: [ADDED] }).answer(
      '/desktop_shell/mark_notices_read',
      { outcome: 'core-unavailable' },
    );
    show(api);
    const dialog = await screen.findByRole('dialog', { name: DIALOG });

    await userEvent.click(
      within(dialog).getByRole('button', { name: 'Entendido: Computadora nueva' }),
    );

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      'PACHA no pudo marcar los avisos.',
    );
    expect(within(dialog).getByRole('listitem')).toHaveTextContent('Computadora nueva.');
  });
});

describe('the rows of the coordinators’ notices', () => {
  it('leaves a file rejected for another cause as a plain row (UC-10 E13)', async () => {
    const api = new CoordinatorCore({
      notices: [
        aKindNotice('409', 'RecordFileRejected', {
          computer_key: KEY,
          reason: 'the file does not follow the form of a record file',
        }),
      ],
    });

    show(api);

    expect((await rows())[0]).toContain('does not follow the form');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('names each folder and access, and opens them to review (UC-10 E10)', async () => {
    const api = new CoordinatorCore({ notices: [ACCESS] });
    show(api);
    await screen.findByText(/Bruno Salas/u);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    const words =
      'Quitó el acceso de Bruno Salas a la carpeta de la coordinación. Apagó «los editores pueden compartir» en la carpeta compartida. No pudo quitar el enlace de la carpeta compartida abierto a cualquiera. Lo que no puede quitar, quítalo en la nube: el aviso se repite.';
    // The row follows its frame, and the card adds who granted each access.
    expect(await screen.findByText(words)).toBeInTheDocument();

    await userEvent.click(
      screen.getByRole('button', {
        name: 'Revisar el acceso: PACHA quitó un acceso que no debería existir',
      }),
    );
    const dialog = await screen.findByRole('dialog', { name: DIALOG });
    await within(dialog).findByText(/lo dio Tania Rosero/u);
    expect(within(dialog).getByRole('listitem')).toHaveTextContent(
      `${words} El acceso de Bruno Salas a la carpeta de la coordinación: lo dio Tania Rosero ayer a las 18:05. El enlace de la carpeta compartida abierto a cualquiera: lo dio alguien@ejemplo.org.`,
    );
    await userEvent.click(within(dialog).getByRole('button', { name: /^Entendido/u }));

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(called(api, '/desktop_shell/mark_notices_read')).toEqual([
      { member: NORA_ID, notices: [ACCESS.notice] },
    ]);
  });

  it('lets her review a read access again, without marking it', async () => {
    const api = new CoordinatorCore({ notices: [{ ...ACCESS, read: true }] });
    show(api);

    await userEvent.click(await screen.findByRole('button', { name: /^Revisar el acceso/u }));
    await userEvent.click(await screen.findByRole('button', { name: /^Entendido/u }));

    expect(called(api, '/desktop_shell/mark_notices_read')).toEqual([]);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('offers a member who is no coordinator the mark on her access alert', async () => {
    const api = new CoordinatorCore({ notices: [ACCESS] });
    api.answer(SIGNED_IN_PATH, done(MARIO));
    show(api);

    await userEvent.click(await screen.findByRole('button', { name: /^Marcar como leído:/u }));

    expect(screen.queryByRole('button', { name: /^Revisar el acceso/u })).not.toBeInTheDocument();
    expect(called(api, '/desktop_shell/mark_notices_read')).toEqual([
      { member: NORA_ID, notices: [ACCESS.notice] },
    ]);
  });

  it('draws the tile and the glyph of each kind, and a ring once read (D-1106)', async () => {
    show(new CoordinatorCore({ notices: [ACCESS, { ...ADDED, read: true }] }));
    await rows();
    const list = screen.getByRole('region', { name: 'Tus avisos' });
    const drawn = within(list)
      .getAllByRole('listitem')
      .map((row) => ({
        tile: row.querySelector('.notice-row__tile')?.className,
        glyph: row.querySelector('.notice-row__tile')?.innerHTML,
        dot: row.querySelector('.notice-row__dot')?.className,
      }));

    expect(drawn).toEqual([
      {
        tile: 'notice-row__tile notice-row__tile--error',
        glyph: glyphMarkup('warning-circle'),
        dot: 'notice-row__dot notice-row__dot--unread',
      },
      {
        tile: 'notice-row__tile notice-row__tile--warning',
        glyph: glyphMarkup('key'),
        dot: 'notice-row__dot notice-row__dot--ring',
      },
    ]);
  });

  it('says to everyone which checks stopped, with no act on the row (UC-10 E28)', async () => {
    const api = new CoordinatorCore({ notices: [SILENCE] });
    api.answer(SIGNED_IN_PATH, done(MARIO));

    show(api);

    expect((await rows())[0]).toBe(
      'Ninguna computadora de coordinación sincronizó en tres díasEstán detenidos: la revisión de accesos, la constancia de los archivos pendientes y el paquete semanal. Se pide a la coordinación que deje una computadora en línea.Sin leer',
    );
    const list = screen.getByRole('region', { name: 'Tus avisos' });
    expect(within(list).queryByRole('button')).not.toBeInTheDocument();
  });

  it('gives a member who is no coordinator no dialog and asks for no coordinator’s read', async () => {
    const api = new CoordinatorCore({ notices: [ADDED], refused: REFUSED_ACTS });
    api.answer(SIGNED_IN_PATH, done(MARIO));

    show(api);
    await screen.findByText('Computadora nueva');

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(called(api, '/synchronisation/list_refused_acts')).toEqual([]);
    expect(called(api, '/synchronisation/get_person')).toEqual([]);
  });

  it('marks a row read with «Entendido», and offers none on a read one', async () => {
    const api = new CoordinatorCore({ notices: [ADDED, { ...ITEMS, read: true }] });
    show(api);
    await userEvent.click(
      nth(
        within(await screen.findByRole('dialog', { name: DIALOG })).getAllByRole('button', {
          name: 'Cerrar',
        }),
        0,
      ),
    );
    expect((await rows())[1]).toContain('Leído');
    expect(screen.queryByRole('button', { name: /^Entendido: Quedan/u })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Entendido: Computadora nueva' }));

    expect(called(api, '/desktop_shell/mark_notices_read')).toEqual([
      { member: NORA_ID, notices: [ADDED.notice] },
    ]);
  });

  it('words a lost backup place as a row, apart from the items left (UC-15 V6.2)', async () => {
    const api = new CoordinatorCore({
      notices: [aKindNotice('410', 'ItemsRemaining', { deployments: 1 })],
    });

    show(api);

    expect((await rows())[0]).toContain(
      'Desde que se registró la pérdida, un despliegue necesita una copia verificada nueva.',
    );
    expect(
      screen.getByRole('button', { name: 'Marcar como leído: Se perdió un lugar de respaldo' }),
    ).toBeInTheDocument();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('names those who wait for a role that nobody invited (UC-10 E10.1)', async () => {
    const api = new CoordinatorCore({
      notices: [aKindNotice('411', 'MemberAwaitingRole', { members: [TANIA] })],
    });

    show(api);

    expect(
      await screen.findByText(/^Tania Rosero espera un rol, y ninguna coordinadora envió/u),
    ).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^Marcar como leído/u })).toBeInTheDocument();
  });

  it('calls a person by the name that she chose to be shown', async () => {
    const api = new CoordinatorCore({
      notices: [aKindNotice('413', 'MemberAwaitingRole', { members: [NORA.person] })],
    }).answer('/synchronisation/get_person', {
      outcome: 'done',
      answer: { full_name: 'Nora Salcedo', display_name: 'Norita' },
    } as unknown as OperationResult<'/synchronisation/get_person'>);

    show(api);

    expect(await screen.findByText(/^Norita espera un rol/u)).toBeInTheDocument();
  });

  it('asks each name once, though a later list names more people', async () => {
    const api = new CoordinatorCore({ notices: [ADDED] });
    show(api);
    await screen.findAllByText(/Tania Rosero/u);
    api.answer('/desktop_shell/list_notices', { outcome: 'done', answer: [ADDED, NEW_KEY] });

    act(() => {
      api.announce(ShellList.Notices);
    });
    await screen.findAllByText(/La computadora de Bruno Salas/u);

    expect(called(api, '/synchronisation/get_person')).toEqual([
      { coordinator: NORA_ID, person: TANIA },
      { coordinator: NORA_ID, person: BRUNO },
    ]);
  });

  it('asks a name again after the core did not give it', async () => {
    const api = new CoordinatorCore({
      notices: [aKindNotice('412', 'MemberAwaitingRole', { members: [NORA.person] })],
    });
    show(api);
    await screen.findByText(/^Una persona del equipo espera/u);
    api.answer('/desktop_shell/list_notices', { outcome: 'done', answer: [ADDED] });

    act(() => {
      api.announce(ShellList.Notices);
    });
    await screen.findByText(/Tania Rosero/u);
    api.answer('/desktop_shell/list_notices', {
      outcome: 'done',
      answer: [aKindNotice('412', 'MemberAwaitingRole', { members: [NORA.person] })],
    });
    act(() => {
      api.announce(ShellList.Notices);
    });

    await waitFor(() => {
      expect(
        called(api, '/synchronisation/get_person').filter(
          (input) => (input as { person: string }).person === NORA.person,
        ),
      ).toHaveLength(2);
    });
  });

  it.each([
    ['an exchange ends', ShellList.BackgroundTasks],
    ['a notice arrives', ShellList.Notices],
  ])('reads the files that do not count again when %s', async (_, list) => {
    const api = new CoordinatorCore();
    show(api);
    await screen.findByText('No tienes avisos sin leer.');
    api.answer('/synchronisation/list_refused_acts', {
      outcome: 'done',
      answer: [aRefusedAct(9, 'Unreadable')],
    });

    act(() => {
      api.announce(list);
    });

    const files = await screen.findByRole('region', { name: 'Actos que no cuentan' });
    expect(files).toHaveTextContent('PACHA no pudo leer un registro de un archivo de');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('drops a list of files that arrives after a newer one', async () => {
    const api = new HeldCore('/synchronisation/list_refused_acts');
    show(api);
    await waitFor(() => {
      expect(api.held).toHaveLength(1);
    });
    api.answer('/synchronisation/list_refused_acts', {
      outcome: 'done',
      answer: [aRefusedAct(9, 'Unreadable')],
    });
    act(() => {
      api.announce(ShellList.BackgroundTasks);
    });
    await waitFor(() => {
      expect(api.held).toHaveLength(2);
    });

    await release(api, 1);
    await release(api, 0);

    // The dialog of the new file hides the list behind it.
    expect(
      screen.getByRole('region', { name: 'Actos que no cuentan', hidden: true }),
    ).toBeInTheDocument();
  });

  it('says that the files that do not count could not be read', async () => {
    const api = new CoordinatorCore().answer('/synchronisation/list_refused_acts', {
      outcome: 'core-unavailable',
    });

    show(api);

    expect(
      await screen.findByText(/PACHA no pudo leer los actos que no cuentan/u),
    ).toBeInTheDocument();
  });
});
