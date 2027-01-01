/**
 * The Spanish texts of the components that every screen shares: the names that a screen reader
 * announces, and the few words that they draw (C1 of D-1063, ADR-0046).
 */

/** The texts of the shared components. */
export const COMPONENT_TEXTS = {
  breadcrumbs: 'Migas de pan',
  briefNotice: 'Aviso breve',
  // The toast's own library writes the key that reaches the region in place of {hotkey}.
  briefNotices: 'Avisos breves ({hotkey})',
  close: 'Cerrar',
  cancel: 'Cancelar',
  toConfirm: (name: string) => `Para confirmar, escribe ${name}`,
  pages: 'Páginas',
  previousPage: 'Página anterior',
  page: (page: number) => `Página ${String(page)}`,
  nextPage: 'Página siguiente',
  // The space keeps the hidden words apart from the title that they follow.
  unread: ' (No leído)',
  closeNotice: 'Cerrar el aviso',
  search: 'Buscar en PACHA',
} as const;
