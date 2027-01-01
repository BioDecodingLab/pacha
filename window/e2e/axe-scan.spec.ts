/**
 * The scan that every journey runs: it stays inside the page that it reads, and it checks every
 * rule that axe has for WCAG 2.2 up to level AA (D-1106, D-1119).
 */

import { expect, test } from '@playwright/test';

import { scanAccessibility } from './axe-scan.ts';

// The body holds one fault for each level that axe has rules for, since the journeys would still pass
// if the scan lost a level (D-1106): an image without alternative text (WCAG 2.0 A), a pale text
// (2.0 AA), a button whose name leaves out its text (2.1 A), a field with an unknown autocomplete
// value (2.1 AA) and two small buttons side by side (2.2 AA). axe has no rule for what WCAG 2.2 adds
// at level A. Two kinds of fault lie beyond the scan: the grey text, at 5.7 to 1, meets level AA
// but not AAA, and only axe's best practices ask for the missing main landmark and heading.
const FAULTY_PAGE = `<!doctype html><html lang="es"><title>Foto</title>
  <img src="data:," width="9" height="9">
  <p style="color: #bbb; background: #fff">Pálido</p>
  <p style="color: #666; background: #fff">Gris</p>
  <button aria-label="Cerrar">Guardar</button>
  <input aria-label="Correo" autocomplete="nada">
  <div><button style="width: 9px">a</button><button style="width: 9px">b</button></div>`;

test('a scan opens no page beside the one that it reads', async ({ page }) => {
  await page.setContent(FAULTY_PAGE);
  const opened: string[] = [];
  page.context().on('page', (other) => {
    opened.push(other.url());
  });

  await scanAccessibility(page);

  expect(opened).toEqual([]);
});

test('a scan reports a fault of each level up to AA and nothing beyond', async ({ page }) => {
  await page.setContent(FAULTY_PAGE);

  const { violations } = await scanAccessibility(page);

  expect(violations.map((violation) => violation.id).sort()).toEqual([
    'autocomplete-valid',
    'color-contrast',
    'image-alt',
    'label-content-name-mismatch',
    'target-size',
  ]);
});
