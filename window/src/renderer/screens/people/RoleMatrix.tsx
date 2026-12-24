/**
 * What each role may do, frame 134:13675 (UC-36 V5). Every cell comes from the core's role
 * matrix, so a person sees why an act is refused (QA-5).
 */

import { Fragment, type ReactNode } from 'react';

import { useLoaded } from '../../api/loaded.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { type ScreenBar, useScreenBar } from '../../shell/screen-bar.tsx';
import { read } from './calls.ts';
import { cell, MATRIX, ROLES } from './people-view.ts';
import { ROLE_NAMES, TEXTS } from './texts.ts';
import type { components } from '../../../shared/api/schema.ts';

type Permissions = components['schemas']['RolePermissions'];
type Folder = components['schemas']['FolderKind'];

const FOLDERS: readonly Folder[] = ['SharedFolder', 'ThirdFolder', 'CoordinatorsFolder'];

// Frame 134:13675 draws the page's title after «Personas» in the top bar's path.
const MATRIX_BAR: ScreenBar = { crumbs: [{ label: TEXTS.matrixTitle }] };

// A mark carries its words for a screen reader, so neither colour nor shape speaks alone.
function Mark({ yes }: { readonly yes: boolean }): ReactNode {
  return yes ? (
    <span className="people__yes">
      <Glyph name="check" />
      <span className="people__hidden">{TEXTS.allowed}</span>
    </span>
  ) : (
    <span className="people__no">
      <span aria-hidden="true">—</span>
      <span className="people__hidden">{TEXTS.notAllowed}</span>
    </span>
  );
}

function ActionCell({
  permissions,
  useCases,
}: {
  readonly permissions: Permissions;
  readonly useCases: readonly string[];
}): ReactNode {
  const said = cell(permissions, useCases);
  if (said.kind !== 'part') {
    return <Mark yes={said.kind === 'whole'} />;
  }
  return (
    <>
      <span className="people__part">
        <Badge tone={BadgeTone.Warning}>{TEXTS.partly}</Badge>
      </span>
      {said.parts.length === 0 ? null : (
        <span className="people__sub">{said.parts.join('; ')}</span>
      )}
    </>
  );
}

/**
 * Draws the matrix.
 *
 * @param props - The coordinator who consults it and the way back.
 * @returns The page with its table.
 */
export function RoleMatrix({
  coordinator,
  onBack,
}: {
  readonly coordinator: string;
  readonly onBack: () => void;
}): ReactNode {
  const api = useLocalApi();
  useScreenBar(MATRIX_BAR);
  const permissions = useLoaded(
    () => read(api, '/synchronisation/list_role_permissions', { coordinator }),
    coordinator,
  );
  const columns =
    permissions.kind === 'ready'
      ? ROLES.flatMap((role) => permissions.value.filter((one) => one.role === role))
      : [];
  const group = (name: string): ReactNode => (
    <tr className="people__group">
      <th scope="colgroup" colSpan={columns.length + 1}>
        {name}
      </th>
    </tr>
  );
  return (
    <>
      <PageHeader
        title={TEXTS.matrixTitle}
        description={TEXTS.matrixLead}
        actions={
          <Button variant={ButtonVariant.Soft} icon={<Glyph name="arrow-left" />} onClick={onBack}>
            {TEXTS.backToPeople}
          </Button>
        }
      />
      {permissions.kind === 'loading' && <p role="status">{TEXTS.reading}</p>}
      {permissions.kind === 'failed' && <p role="alert">{permissions.message}</p>}
      {permissions.kind === 'ready' && (
        // A narrow window scrolls the table sideways, and the keyboard must reach every column.
        // eslint-disable-next-line jsx-a11y-x/no-noninteractive-tabindex -- a region that scrolls takes the keyboard
        <div className="people__matrix" role="region" aria-label={TEXTS.matrixTitle} tabIndex={0}>
          <table>
            <thead>
              <tr>
                <th scope="col">{TEXTS.action}</th>
                {columns.map((one) => (
                  <th key={one.role} scope="col">
                    {ROLE_NAMES[one.role]}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {MATRIX.map(({ name, rows }) => (
                <Fragment key={name}>
                  {group(name)}
                  {rows.map((row) => (
                    <tr key={row.action}>
                      <th scope="row">{row.action}</th>
                      {columns.map((one) => (
                        <td key={one.role}>
                          <ActionCell permissions={one} useCases={row.useCases} />
                        </td>
                      ))}
                    </tr>
                  ))}
                </Fragment>
              ))}
              {group(TEXTS.folderGroup)}
              {FOLDERS.map((folder) => (
                <tr key={folder}>
                  <th scope="row">{TEXTS.folderRows[folder]}</th>
                  {columns.map((one) => (
                    <td key={one.role}>
                      <Mark yes={one.folders.includes(folder)} />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
