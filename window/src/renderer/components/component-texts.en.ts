/**
 * The English twin of `component-texts.ts`: an English page shows these texts in place of the
 * Spanish ones, and the two files stand side by side so that a change of one shows the other
 * (D-466, ADR-0046).
 */

import type { TwinOf } from '../text/text-twin.ts';
import type * as Spanish from './component-texts.ts';

export const COMPONENT_TEXTS: TwinOf<typeof Spanish.COMPONENT_TEXTS> = {
  breadcrumbs: 'Breadcrumbs',
  briefNotice: 'Brief notice',
  briefNotices: 'Brief notices ({hotkey})',
  close: 'Close',
  cancel: 'Cancel',
  toConfirm: (name: string) => `To confirm, type ${name}`,
  pages: 'Pages',
  previousPage: 'Previous page',
  page: (page: number) => `Page ${String(page)}`,
  nextPage: 'Next page',
  unread: ' (Unread)',
  closeNotice: 'Close the notice',
  search: 'Search PACHA',
};
