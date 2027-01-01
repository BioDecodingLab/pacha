/**
 * The helper that presses every screen finds a control or a screen whose part the window forgot
 * to hide (D-1114), on invented pages.
 */

import { expect, type Page, test } from '@playwright/test';

import { type Finding, pressEveryScreen, SKIPPED, type WindowWatch } from './every-screen.ts';
import type { FailedAnswer } from './running-core.ts';

const NOT_BUILT = 'Esta parte de PACHA todavía no está construida.';
// The words that the helper looks for, which it names as the problem.
const NOT_BUILT_TEXT = 'todavía no está construida';

// A press records the failing answer that it stands for, as the relay of a journey does.
function answering(path: string, status: number): string {
  return `window.failed.push({ path: '${path}', status: ${String(status)} })`;
}

// An element that only a key press works, as a control with a role of its own does.
function keyed(role: string, name: string, press: string): string {
  const onEnter = `if (event.key === 'Enter') { ${press} }`;
  return `<span role="${role}" tabindex="0" onkeydown="${onEnter}">${name}</span>`;
}

// The entry «Inicio» draws the controls, and «Otra» a screen that says on opening that it is not
// built, so each return to «Inicio» starts from the controls as they first stood. The two tabs
// hold a button of one name each, and their names carry a count that changes on every visit.
const CONTROLS = `
  <button onclick="${answering('/media/invented_part', 501)}">Parte inventada</button>
  <button onclick="${answering('/media/get_preparation_progress', 501)}">Parte conocida</button>
  <button onclick="${answering('/media/invented_store', 503)}">Sin nube</button>
  <button onclick="${answering('/media/get_preparation_progress', 500)}">Fallo conocido</button>
  <button onclick="this.insertAdjacentHTML('afterend', '<p>${NOT_BUILT}</p>')">Muestra</button>
  <button aria-disabled="true" onclick="${answering('/media/invented_disabled', 501)}">Apagado</button>
  <button onclick="window.pressed.push('print')">Imprimir el código</button>
  <a href="#" onclick="${answering('/media/invented_link', 501)}; return false">Enlace</a>
  ${keyed('button', 'Botón de papel', answering('/media/invented_role_button', 501))}
  ${keyed('link', 'Enlace de papel', answering('/media/invented_role_link', 501))}
  <label>Recibir<button role="switch"></button></label>
  <label>Recibir<button role="switch" onclick="${answering('/media/invented_switch', 501)}"></button></label>
  <div role="tablist">
    ${keyed('tab', 'Primera', "openPanel(this, 'first')")}
    ${keyed('tab', 'Segunda', "openPanel(this, 'second')")}
  </div>
  <div class="panel"></div>
`;

const PAGE = `
  <script>
    // An answer from before the helper ran, which no control of the page brought.
    window.failed = [{ path: '/media/invented_before', status: 501 }];
    window.pressed = [];
    let visits = 0;
    function show(entry) {
      document.querySelector('main').innerHTML = document.getElementById(entry).innerHTML;
      visits += 1;
      for (const [place, tab] of [...document.querySelectorAll('[role="tab"]')].entries()) {
        tab.id = 'tab-' + place;
        tab.textContent += ' ' + visits;
      }
    }
    function openPanel(tab, which) {
      const button = document.createElement('button');
      button.textContent = 'Bajo la pestaña';
      button.onclick = () => window.failed.push({ path: '/media/invented_' + which, status: 501 });
      const panel = document.querySelector('.panel');
      panel.setAttribute('role', 'tabpanel');
      panel.setAttribute('aria-labelledby', tab.id);
      panel.replaceChildren(button);
    }
  </script>
  <header><button onclick="window.pressed.push('top')">Arriba</button></header>
  <nav aria-label="Navegación principal">
    <button onclick="show('start')">Inicio</button><button onclick="show('other')">Otra</button>
  </nav>
  <template id="start">${CONTROLS}</template>
  <template id="other"><p>${NOT_BUILT}</p><button>Nada</button></template>
  <main></main>
`;

// The watch of a page that keeps its failing answers in `window.failed`.
function watchOf(page: Page): WindowWatch {
  return {
    failures: () =>
      page.evaluate(() => (window as unknown as { failed: readonly FailedAnswer[] }).failed),
    settled: () => Promise.resolve(),
  };
}

function named(findings: readonly Finding[]): readonly string[] {
  return findings.map(({ screen, control, problem }) => `${screen} · ${control} · ${problem}`);
}

test('names each control that leads to an unknown part, and no other', async ({ page }) => {
  await page.setContent(PAGE);

  const findings = await pressEveryScreen(page, watchOf(page));

  expect(named(findings)).toEqual([
    `Otra · Otra · ${NOT_BUILT_TEXT}`,
    'Inicio · Parte inventada · 501 /media/invented_part',
    'Inicio · Fallo conocido · 500 /media/get_preparation_progress',
    `Inicio · Muestra · ${NOT_BUILT_TEXT}`,
    'Inicio · Enlace · 501 /media/invented_link',
    'Inicio · Botón de papel · 501 /media/invented_role_button',
    'Inicio · Enlace de papel · 501 /media/invented_role_link',
    'Inicio · Recibir · 501 /media/invented_switch',
    'Inicio · Bajo la pestaña · 501 /media/invented_first',
    'Inicio · Bajo la pestaña · 501 /media/invented_second',
  ]);
  expect(SKIPPED.map(({ name }) => name)).toContain('Imprimir el código');
  // The top bar's control counts once for the two screens, and the skipped one never.
  const pressed = await page.evaluate(() => (window as unknown as { pressed: string[] }).pressed);
  expect(pressed).toEqual(['top']);
});

// Three screens that each say on opening that they are not built, of which «B» also answers 501.
const OPENINGS = `
  <script>
    window.failed = [];
    function show(entry) {
      if (entry === 'B') window.failed.push({ path: '/media/invented_opening', status: 501 });
      document.querySelector('main').innerHTML = '<p>${NOT_BUILT}</p>' +
        (entry === 'A' ? '<button>uno</button><button>dos</button>' : '');
    }
  </script>
  <nav aria-label="Navegación principal">
    <button onclick="show('A')">A</button><button onclick="show('B')">B</button>
    <button onclick="show('C')">C</button>
  </nav>
  <main></main>
`;

test('blames the screen that failed on opening, and each screen that says it is not built', async ({
  page,
}) => {
  await page.setContent(OPENINGS);

  const findings = await pressEveryScreen(page, watchOf(page));

  expect(named(findings)).toEqual([
    'B · B · 501 /media/invented_opening',
    `B · B · ${NOT_BUILT_TEXT}`,
    `A · A · ${NOT_BUILT_TEXT}`,
    `C · C · ${NOT_BUILT_TEXT}`,
  ]);
});

// A dialog that ignores Escape and covers the sidebar, a control after it, and a control that
// renames itself. The page keeps what it saw in the session's storage, which outlives a reload,
// and each reload answers 501.
const STUCK = `
  <script>
    function failed(path) {
      const paths = JSON.parse(sessionStorage.getItem('failed') ?? '[]');
      sessionStorage.setItem('failed', JSON.stringify([...paths, path]));
    }
    if (sessionStorage.getItem('loaded') !== null) failed('/media/invented_reload');
    sessionStorage.setItem('loaded', 'yes');
  </script>
  <nav aria-label="Navegación principal"><button>Inicio</button><button>Otra</button></nav>
  <main>
    <button onclick="document.querySelector('nav').hidden = true;
      this.insertAdjacentHTML('afterend', '<div role=dialog>Abierto</div>')">Abre un diálogo</button>
    <button onclick="failed('/media/invented_part')">Después</button>
    <button hidden>Oculto</button><button disabled>Sin uso</button>
    <button onclick="this.textContent += '.';
      sessionStorage.setItem('renamed', Number(sessionStorage.getItem('renamed')) + 1)">Cambia</button>
  </main>
`;

test('starts the page again under a dialog, and gives up a control that renames itself', async ({
  page,
}) => {
  // The control that renames itself takes every press that a screen allows.
  test.slow();
  await page.route('http://pacha.test/', (route) =>
    route.fulfill({ contentType: 'text/html; charset=utf-8', body: STUCK }),
  );
  await page.goto('http://pacha.test/');
  const watch: WindowWatch = {
    failures: async () => {
      const paths = await page.evaluate(() => sessionStorage.getItem('failed') ?? '[]');
      return (JSON.parse(paths) as string[]).map((path) => ({ path, status: 501 }));
    },
    settled: () => Promise.resolve(),
  };

  const findings = await pressEveryScreen(page, watch);

  expect(named(findings)).toEqual([
    'Inicio · Inicio · 501 /media/invented_reload',
    'Inicio · Después · 501 /media/invented_part',
    'Otra · Otra · 501 /media/invented_reload',
    'Otra · Después · 501 /media/invented_part',
  ]);
  // Each of the two screens allows 80 presses. «Abre un diálogo» and «Después» take two of them,
  // and the hidden and the disabled button take none.
  expect(await page.evaluate(() => sessionStorage.getItem('renamed'))).toBe('156');
});
