import { render, screen } from '@testing-library/react';
import { userEvent } from '@testing-library/user-event';
import { type ReactNode, useState } from 'react';
import { describe, expect, it, vi } from 'vitest';

import { FakeLocalApi } from './fake-local-api.ts';
import { CallOutcome } from './local-api.ts';
import { LocalApiProvider, useListChanges, useLocalApi } from './LocalApiContext.tsx';
import { ShellList } from '../../shared/api/shell-lists.ts';

const MEMBER = '0190f2a4-7c3e-7d1a-9b2c-3d4e5f607182';

function NoticeCount(): ReactNode {
  const api = useLocalApi();
  const [count, setCount] = useState<number | undefined>(undefined);
  const read = (): void => {
    void api
      .call('/desktop_shell/list_notices', { member: MEMBER, filter: 'All' })
      .then((result) => {
        if (result.outcome === CallOutcome.Done) {
          setCount(result.answer.length);
        }
      });
  };
  useListChanges(ShellList.Notices, read);
  return (
    <button type="button" onClick={read}>
      {count === undefined ? 'Sin leer' : `${String(count)} avisos`}
    </button>
  );
}

describe('useLocalApi', () => {
  it('refuses a component that no provider surrounds', () => {
    vi.spyOn(console, 'error').mockImplementation(() => undefined);

    expect(() => render(<NoticeCount />)).toThrow('useLocalApi needs a LocalApiProvider');
  });

  it('gives the provider’s client, which the screen calls', async () => {
    const api = new FakeLocalApi().answer('/desktop_shell/list_notices', {
      outcome: CallOutcome.Done,
      answer: [],
    });
    render(
      <LocalApiProvider api={api}>
        <NoticeCount />
      </LocalApiProvider>,
    );

    await userEvent.click(screen.getByRole('button', { name: 'Sin leer' }));

    expect(await screen.findByRole('button', { name: '0 avisos' })).toBeVisible();
    expect(api.calls).toEqual([
      { path: '/desktop_shell/list_notices', input: { member: MEMBER, filter: 'All' } },
    ]);
  });
});

describe('useListChanges', () => {
  it('reads the list again when the core announces it, and ignores the other lists', async () => {
    const api = new FakeLocalApi().answer('/desktop_shell/list_notices', {
      outcome: CallOutcome.Done,
      answer: [],
    });
    render(
      <LocalApiProvider api={api}>
        <NoticeCount />
      </LocalApiProvider>,
    );

    api.announce(ShellList.BackgroundTasks);
    api.announce(ShellList.Notices);

    expect(await screen.findByRole('button', { name: '0 avisos' })).toBeVisible();
    expect(api.calls).toHaveLength(1);
  });

  it('stops listening when the component unmounts', () => {
    const api = new FakeLocalApi();
    const { unmount } = render(
      <LocalApiProvider api={api}>
        <NoticeCount />
      </LocalApiProvider>,
    );
    expect(api.listenerCount).toBe(1);

    unmount();

    expect(api.listenerCount).toBe(0);
  });

  it('answers that no core is available for an operation without a set result', async () => {
    const api = new FakeLocalApi();

    const result = await api.call('/desktop_shell/list_notices', { member: MEMBER, filter: 'All' });

    expect(result).toEqual({ outcome: CallOutcome.CoreUnavailable });
  });
});
