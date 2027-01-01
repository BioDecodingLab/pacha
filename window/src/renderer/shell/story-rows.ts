/**
 * The sidebar rows of a screen's stories.
 *
 * A story draws the application frame around its screen, so its picture holds the sidebar. A
 * story that read the live route table would change its picture with each new screen, and git
 * cannot merge two versions of one picture. So the stories take a fixed set of entries and the
 * entry of their own screen (D-1114, D-1119), and the lint keeps the live table out of them.
 */

import { type ScreenId, screenId } from './navigation.ts';
import { ROUTES, type ScreenRoute } from './routes.tsx';
import { FAULT_TEXTS } from './shell-texts.ts';

// The entries that the pictures of every screen show: those of the sidebar when this list
// arrived. A new screen adds no identifier here, so its row changes no picture of another screen.
// Only a pull request that adds no screen may extend the list, and it redraws the pictures
// (D-1114). The list holds identifiers only, because a copy of a label or an icon would go stale.
const PICTURED_ENTRIES: ReadonlySet<ScreenId> = new Set(
  [
    'anotar',
    'revisar',
    'lotes',
    'personas',
    'campanas',
    'camaras',
    'tarjetas',
    'conjuntos',
    'exportar',
    'modelos',
    'regla',
    'individuos',
  ].map(screenId),
);

/**
 * Picks the rows that a story of one screen gives its sidebar.
 *
 * @param own - The entry under which the screen opens, such as `campanas` for the surveys.
 * @param rows - The route table to pick from.
 * @returns The own row, the pictured entries and the rows that the sidebar never shows, in the
 *   order of the table.
 * @throws Error when no row has the identifier `own`, since the story would open no screen.
 */
export function storyRows(
  own: ScreenId,
  rows: readonly ScreenRoute[] = ROUTES,
): readonly ScreenRoute[] {
  if (!rows.some((row) => row.id === own)) {
    throw new Error(FAULT_TEXTS.noRouteForStory(own));
  }
  // A row that the sidebar never shows changes no picture, such as the notices behind the bell.
  return rows.filter(
    (row) => row.id === own || row.listed === false || PICTURED_ENTRIES.has(row.id),
  );
}
