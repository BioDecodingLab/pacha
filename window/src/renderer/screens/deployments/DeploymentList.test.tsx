/**
 * Component tests of the list's pages: eight deployments a page, and the page that shows after the
 * person narrows the list or the core reads fewer deployments (UC-13 Listing).
 */

import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest';

import { CallOutcome } from '../../api/local-api.ts';
import { DeploymentList, type DeploymentListProps } from './DeploymentList.tsx';
import {
  type CameraSummary,
  DeploymentAccess,
  type DeploymentSummary,
  filterInput,
  NO_FILTERS,
  type SurveyListItem,
} from './deployment-view.ts';
import { deploymentsApi, MEMBER } from './fixtures.ts';

// Radix's select asks the browser for pointer capture and scrolls its options into view; jsdom
// lacks them, so the stand-ins exist only while these tests run.
const POINTER = ['hasPointerCapture', 'releasePointerCapture', 'scrollIntoView'] as const;
beforeAll(() => {
  for (const name of POINTER) {
    Object.defineProperty(Element.prototype, name, { value: () => false, configurable: true });
  }
});
afterAll(() => {
  for (const name of POINTER) {
    Reflect.deleteProperty(Element.prototype, name);
  }
});

interface Lookups {
  readonly rows: readonly DeploymentSummary[];
  readonly cameras: readonly CameraSummary[];
  readonly surveys: readonly SurveyListItem[];
}

// The invented core gives the deployments, the cameras and the surveys; the rows repeat until
// they number `count`, each with an identifier and a code of its own.
async function lookups(count: number): Promise<Lookups> {
  const api = deploymentsApi();
  const listed = await api.call('/field_register/list_deployments', {
    member: MEMBER,
    filter: filterInput(NO_FILTERS),
  });
  const cameras = await api.call('/field_register/list_cameras', {
    member: MEMBER,
    owner: null,
    state: null,
  });
  const surveys = await api.call('/field_register/list_surveys', { member: MEMBER });
  if (
    listed.outcome !== CallOutcome.Done ||
    cameras.outcome !== CallOutcome.Done ||
    surveys.outcome !== CallOutcome.Done
  ) {
    throw new Error('The invented core answers every read that these tests make.');
  }
  const rows: DeploymentSummary[] = [];
  for (let index = 0; index < count; index += 1) {
    const model = listed.answer[index % listed.answer.length];
    if (model === undefined) {
      throw new Error('The invented core lists deployments.');
    }
    rows.push({
      ...model,
      deployment: `00000000-0000-4000-8000-${String(index).padStart(12, '0')}`,
      code: `D ${String(index + 1)}`,
    });
  }
  return { rows, cameras: cameras.answer, surveys: surveys.answer };
}

function propsOf(
  found: Lookups,
  rows: readonly DeploymentSummary[],
  onFilters: DeploymentListProps['onFilters'] = () => undefined,
): DeploymentListProps {
  return {
    rows,
    cameras: found.cameras,
    surveys: found.surveys,
    filters: NO_FILTERS,
    onFilters,
    access: DeploymentAccess.Coordinator,
    selected: undefined,
    onSelect: () => undefined,
    onNew: () => undefined,
    showDeleted: false,
    onToggleDeleted: () => undefined,
  };
}

describe('UC-13 Listing: the pages of the list', () => {
  it('shows eight deployments a page and moves to the rest with the pager', async () => {
    const found = await lookups(10);
    render(<DeploymentList {...propsOf(found, found.rows)} />);
    expect(screen.getByText('Mostrando 8 de 10')).toBeVisible();

    await userEvent.click(screen.getByRole('button', { name: 'Página 2' }));

    expect(screen.getByText('Mostrando 2 de 10')).toBeVisible();
    expect(screen.getByText('D 9')).toBeVisible();
    expect(screen.queryByText('D 1')).toBeNull();
  });

  it('goes back to the first page when she narrows the list', async () => {
    const found = await lookups(10);
    const onFilters = vi.fn();
    render(<DeploymentList {...propsOf(found, found.rows, onFilters)} />);
    await userEvent.click(screen.getByRole('button', { name: 'Página 2' }));

    await userEvent.click(screen.getByRole('combobox', { name: 'Estado' }));
    await userEvent.click(await screen.findByRole('option', { name: 'Activo' }));

    expect(onFilters).toHaveBeenCalledWith(expect.objectContaining({ state: 'Active' }));
    // The parent keeps the same ten rows here, so only the page tells that she is back at the
    // start of the list.
    expect(screen.getByText('Mostrando 8 de 10')).toBeVisible();
  });

  it('shows the last page that exists when the core reads fewer deployments', async () => {
    const found = await lookups(10);
    const { rerender } = render(<DeploymentList {...propsOf(found, found.rows)} />);
    await userEvent.click(screen.getByRole('button', { name: 'Página 2' }));

    rerender(<DeploymentList {...propsOf(found, found.rows.slice(0, 3))} />);

    expect(screen.getByText('Mostrando 3 de 3')).toBeVisible();
  });
});
