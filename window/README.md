<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters -->

# The Electron window

The window draws PACHA's screens with React and TypeScript, built by Vite, and
reaches the Python core only through its main process, which holds the launch
key. The [layout page](../docs/repository-layout.md) shows the path of a call,
the three layouts and every check.

## What each folder holds

The following table lists the folders of the window:

| Folder | What it holds |
| --- | --- |
| `src/main/` | The main process: the launch key, the core's start and stop, the client of the local API, the WebSocket to the core, the tray and the window's options. |
| `src/preload/` | The preload script, which hands every page `window.pacha`. |
| `src/shared/` | The bridge's types, the OpenAPI document and the TypeScript types generated from it. |
| `src/renderer/` | The page: the shell of the three layouts, the basic components of the design system, their styles, stories and tests. |
| `design/`, `scripts/` | The Figma's design tokens and the script that writes them as CSS variables; the plugin that shows each text in the language of the page, and the check of the texts. |
| `e2e/` | The Playwright journeys: the built window through Electron, and the design system through the built Storybook, with its visual baselines. |

## Commands

Run each command in this folder after `npm ci`:

| Command | What it does |
| --- | --- |
| `npm run dev` | Starts the window with Vite's development server. |
| `npm run build` | Builds the main process, the preload script and the page into `out/`. |
| `npm run typecheck`, `npm run lint`, `npm run format:check` | Runs `tsc`, ESLint and Prettier. |
| `npm test` | Runs the unit, component and story tests; the story tests need Playwright's Chromium. |
| `npm run storybook` | Opens the catalogue of components on port 6006. |
| `npm run e2e` | Runs the journeys on the built window; on Linux without a screen, run it under `xvfb-run`. |
| `bash ../scripts/installer.sh` | Builds the AppImage with the packed core and rclone, then runs its smoke tests. |
| `npm run tokens` | Writes `src/renderer/styles/tokens.css` again after `design/tokens.json` changes. |
| `npm run texts:check` | Names each screen text that lacks its English, with its file and its line. |
| `npm run api:types` | Writes `src/shared/api/schema.ts` again after `python -m tools.openapi_document`. |

## Why openapi-typescript runs on TypeScript 6

openapi-typescript 7.13.0 asks for TypeScript 5 as its peer, while
typescript-eslint's type-checked rules need TypeScript below 6.1. The window
therefore runs on TypeScript 6.0.3, and `overrides` in `package.json` lends the
same compiler to openapi-typescript, whose generated types compile under it.
