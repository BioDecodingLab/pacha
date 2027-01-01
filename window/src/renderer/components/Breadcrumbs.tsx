/**
 * The breadcrumbs of the top bar, which follow the Figma component «Navegación/Migas».
 *
 * The crumbs say where the person is, from the widest level to the screen on view. A crumb that
 * leads back up a level is a button, so one press climbs to it; the last crumb is the current
 * place and carries `aria-current`.
 */

import type { ReactNode } from 'react';

import { COMPONENT_TEXTS } from './component-texts.ts';
import { Glyph } from './icons.tsx';
import './breadcrumbs.css';

/** One level of the breadcrumbs. */
export interface Crumb {
  /** The level's name in the page's language, such as «Lotes». */
  readonly label: string;
  /** Opens the level; a level without its own screen, such as a group, has none. */
  readonly onOpen?: (() => void) | undefined;
}

/** The levels to show. */
export interface BreadcrumbsProps {
  /** The crumbs, from the widest level to the current one. */
  readonly crumbs: readonly Crumb[];
}

function CrumbLabel({ crumb, current }: { crumb: Crumb; current: boolean }): ReactNode {
  if (current) {
    return (
      <span className="crumbs__current" aria-current="page">
        {crumb.label}
      </span>
    );
  }
  return crumb.onOpen === undefined ? (
    <span className="crumbs__level">{crumb.label}</span>
  ) : (
    <button type="button" className="crumbs__level crumbs__link" onClick={crumb.onOpen}>
      {crumb.label}
    </button>
  );
}

/**
 * Draws the crumbs in one line, each after a caret.
 *
 * @param props - The crumbs.
 * @returns The navigation landmark «Migas de pan».
 */
export function Breadcrumbs({ crumbs }: BreadcrumbsProps): ReactNode {
  return (
    <nav aria-label={COMPONENT_TEXTS.breadcrumbs} className="crumbs">
      <ol className="crumbs__list">
        {crumbs.map((crumb, index) => (
          <li key={`${String(index)}-${crumb.label}`} className="crumbs__item">
            {index > 0 ? (
              <span className="crumbs__caret">
                <Glyph name="chevron-right" />
              </span>
            ) : null}
            <CrumbLabel crumb={crumb} current={index === crumbs.length - 1} />
          </li>
        ))}
      </ol>
    </nav>
  );
}
