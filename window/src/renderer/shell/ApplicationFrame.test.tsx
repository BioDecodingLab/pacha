import { act, render, screen, within } from '@testing-library/react';
import { userEvent } from '@testing-library/user-event';
import { type ReactNode, useState } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { FakeLocalApi } from '../api/fake-local-api.ts';
import { CallOutcome } from '../api/local-api.ts';
import { useLocalApi } from '../api/LocalApiContext.tsx';
import { AvatarTone } from '../components/Avatar.tsx';
import { ApplicationFrame } from './ApplicationFrame.tsx';
import { screenId } from './navigation.ts';
import { RouteTable, ScreenGroup } from './routes.tsx';
import { useScreenBar } from './screen-bar.tsx';

const MEMBER = '0190f2a4-7c3e-7d1a-9b2c-3d4e5f607182';

// A screen that reads the notices through the frame's client, as a screen task's screen does.
function NoticesScreen(): ReactNode {
  const api = useLocalApi();
  const [text, setText] = useState('Leyendo los avisos');
  const read = async (): Promise<void> => {
    const result = await api.call('/desktop_shell/list_notices', { member: MEMBER, filter: 'All' });
    setText(
      result.outcome === CallOutcome.Done ? `${String(result.answer.length)} avisos` : 'Sin núcleo',
    );
  };
  return (
    <>
      <h1>Inicio</h1>
      <button type="button" onClick={() => void read()}>
        Leer
      </button>
      <p>{text}</p>
    </>
  );
}

// A screen that hands the top bar a deeper level, a status and its own control, as the annotation
// canvas does with its batch, its sequence and «Atajos» (frames 395:689 and 305:39864).
const SEQUENCE_BAR = {
  crumbs: [{ label: 'Lote KUY26-0516-5b02' }, { label: 'Secuencia 15 de 120' }],
  detail: '106 por responder',
  status: <span>106 por responder</span>,
  tools: <button type="button">Atajos</button>,
};

function SequenceScreen(): ReactNode {
  useScreenBar(SEQUENCE_BAR);
  return <h1>Secuencia</h1>;
}

const routes = new RouteTable([
  {
    id: screenId('lotes'),
    group: ScreenGroup.Coordinate,
    label: 'Lotes',
    icon: null,
    Screen: () => <h1>Lotes</h1>,
  },
  {
    id: screenId('inicio'),
    group: ScreenGroup.MyWork,
    label: 'Inicio',
    icon: null,
    Screen: NoticesScreen,
  },
  {
    id: screenId('anotar'),
    group: ScreenGroup.MyWork,
    label: 'Anotar',
    icon: null,
    Screen: SequenceScreen,
  },
]);

function renderFrame(width: number, api = new FakeLocalApi()): FakeLocalApi {
  vi.stubGlobal('innerWidth', width);
  render(
    <ApplicationFrame
      routes={routes}
      api={api}
      person={{ name: 'Nora Salcedo', roles: 'Coordinadora · experta', tone: AvatarTone.Amber }}
    />,
  );
  return api;
}

async function visit(hash: string): Promise<void> {
  await act(async () => {
    window.location.hash = hash;
    await new Promise((settled) => {
      window.addEventListener('hashchange', settled, { once: true });
    });
  });
}

afterEach(() => {
  vi.unstubAllGlobals();
  window.location.hash = '';
  document.title = '';
});

describe('ApplicationFrame', () => {
  it('opens the sidebar’s first screen at the start, with its entry marked', () => {
    renderFrame(1440);

    expect(screen.getByRole('heading', { name: 'Inicio' })).toBeVisible();
    expect(screen.getByRole('button', { name: 'Inicio' })).toHaveAttribute('aria-current', 'page');
    expect(document.title).toBe('Inicio · PACHA');
  });

  it('shows one entry per route, under its group', () => {
    renderFrame(1440);

    const navigation = screen.getByRole('navigation', { name: 'Navegación principal' });
    expect(within(navigation).getByRole('list', { name: 'Mi trabajo' })).toHaveTextContent(
      'Inicio',
    );
    expect(within(navigation).getByRole('list', { name: 'Coordinar' })).toHaveTextContent('Lotes');
    expect(within(navigation).getByText('Nora Salcedo')).toBeVisible();
  });

  it('opens the screen of the entry that the person picks, with its breadcrumbs and title', async () => {
    renderFrame(1440);

    await userEvent.click(screen.getByRole('button', { name: 'Lotes' }));
    await screen.findByRole('heading', { name: 'Lotes' });

    expect(window.location.hash).toBe('#/lotes');
    const crumbs = screen.getByRole('navigation', { name: 'Migas de pan' });
    expect(within(crumbs).getByText('Coordinar')).toBeVisible();
    expect(within(crumbs).getByText('Lotes')).toHaveAttribute('aria-current', 'page');
    expect(document.title).toBe('Lotes · PACHA');
  });

  it('adds the levels, the status and the controls that the screen hands up, and drops them when it leaves', async () => {
    renderFrame(1440);

    await userEvent.click(screen.getByRole('button', { name: 'Anotar' }));
    await screen.findByRole('heading', { name: 'Secuencia' });
    const crumbs = screen.getByRole('navigation', { name: 'Migas de pan' });
    expect(
      within(crumbs)
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual(['Anotar', 'Lote KUY26-0516-5b02', 'Secuencia 15 de 120']);
    expect(within(crumbs).getByText('Secuencia 15 de 120')).toHaveAttribute('aria-current', 'page');
    expect(screen.getByText('106 por responder')).toBeVisible();
    expect(screen.getByRole('button', { name: 'Atajos' })).toBeVisible();
    await userEvent.click(screen.getByRole('button', { name: 'Lotes' }));
    await screen.findByRole('heading', { name: 'Lotes' });

    // A screen that hands no bar keeps the trail of its route alone.
    expect(
      within(screen.getByRole('navigation', { name: 'Migas de pan' }))
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual(['Coordinar', 'Lotes']);
    expect(screen.queryByText('106 por responder')).toBeNull();
    expect(screen.queryByRole('button', { name: 'Atajos' })).toBeNull();
  });

  it('shows the screen’s last level and its detail below 1024 px', async () => {
    renderFrame(800);
    await visit('#/anotar');

    expect(await screen.findByText('Secuencia 15 de 120')).toBeVisible();
    expect(screen.getByText('106 por responder')).toBeVisible();
  });

  it('opens the first screen for an address that names no screen', async () => {
    renderFrame(1440);

    await visit('#/camaras');

    expect(screen.getByRole('heading', { name: 'Inicio' })).toBeVisible();
  });

  it('hands the screen the client of the local API', async () => {
    const api = new FakeLocalApi().answer('/desktop_shell/list_notices', {
      outcome: CallOutcome.Done,
      answer: [],
    });
    renderFrame(1440, api);

    await userEvent.click(screen.getByRole('button', { name: 'Leer' }));

    expect(await screen.findByText('0 avisos')).toBeVisible();
    expect(api.calls).toEqual([
      { path: '/desktop_shell/list_notices', input: { member: MEMBER, filter: 'All' } },
    ]);
  });

  it('shows the icon rail from 1024 px, whose buttons carry their labels as names', () => {
    renderFrame(1024);

    const navigation = screen.getByRole('navigation', { name: 'Navegación principal' });
    expect(navigation).toHaveClass('sidebar--rail');
    expect(within(navigation).getByRole('button', { name: 'Lotes' })).toBeVisible();
    // The rail's Figma frame shows no person's card.
    expect(within(navigation).queryByText('Nora Salcedo')).toBeNull();
  });

  it('shows the menu button and the screen’s name below 1024 px', async () => {
    renderFrame(1023);

    expect(screen.queryByRole('navigation', { name: 'Navegación principal' })).toBeNull();
    expect(screen.getByText('Inicio', { selector: '.top-bar__name' })).toBeVisible();
    await userEvent.click(screen.getByRole('button', { name: 'Abrir el menú' }));
    const menu = await screen.findByRole('dialog', { name: 'Menú' });
    await userEvent.click(within(menu).getByRole('button', { name: 'Lotes' }));

    expect(await screen.findByText('Lotes', { selector: '.top-bar__name' })).toBeVisible();
    expect(screen.queryByRole('dialog', { name: 'Menú' })).toBeNull();
  });

  it('draws an empty frame named PACHA while no screen exists', () => {
    vi.stubGlobal('innerWidth', 1440);
    document.title = 'Otra';

    render(<ApplicationFrame routes={new RouteTable([])} api={new FakeLocalApi()} />);

    expect(screen.getByRole('main')).toBeEmptyDOMElement();
    expect(screen.queryByRole('navigation', { name: 'Migas de pan' })).toBeNull();
    expect(document.title).toBe('PACHA');
  });
});
