<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0046: Put an English twin beside each Spanish text file

## Overview

This record chooses how the window shows its texts in two languages. [D-466](../decisions.md#phase-2-requirements-september-to-november-2026) ships PACHA in Spanish and English, and the window held 38 text files in Spanish alone. The [arbiter's ruling of 30 December 2026](../decisions.md#how-the-coding-runs) puts an English file beside each Spanish one, and a plugin of the build shows one of the two by the address of the page. This record also gives the two ways that the arbiter rejected, and the best argument against the choice.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- UC-nn: a use case, such as [UC-44](../use-cases/UC-44.md), the sign-up.

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| text file | The file that holds the Spanish texts of one screen, named `texts.ts` or with a name that ends in `-texts.ts`. | `window/src/renderer/shell/opening-texts.ts` holds the warnings of the opening. |
| twin | The file that holds the same texts in English, beside the Spanish one. | `opening-texts.en.ts` stands beside `opening-texts.ts`. |
| page | The document that the Electron window loads. | The page of an English window has `?language=en` in its address. |
| Vite plugin | Code that Vite, the window's build tool, runs while it reads the files. | The plugin of React turns JSX into JavaScript. |
| translation library | A package that looks up each text by a key and a language while the page runs. | A component asks for the text of the key `home.title`. |

## Status

Accepted. The arbiter decided it on 30 December 2026 under [D-1114](../decisions.md#how-the-coding-runs), and the project lead may reopen it.

## Context

Each person chooses her language and may change it later ([D-466](../decisions.md#phase-2-requirements-september-to-november-2026), [D-775](../decisions.md#phase-2-requirements-september-to-november-2026)). The Spanish texts are TypeScript constants, and many are functions, such as the text of «3 de 12 secuencias». Components import these constants by name, and 49 open tasks were about to add or change a screen. The choice therefore had to leave the text files and the components as they were.

## Decision

Each text file gets a twin beside it, with the same exports. The following parts complete the choice:

- **The plugin.** `window/scripts/text-twins.ts` answers the import of a text file that has a twin with a small module that imports both. For each name, that module exports the text in the language of the page. The window, Storybook and vitest use the plugin, so one build holds both languages.
- **The language of the page.** Only `window/src/renderer/language.ts` reads the address. The page is English when the address says `?language=en`, and Spanish otherwise. The same file writes the root element's `lang`, which WCAG 2.2 asks for ([D-1106](../decisions.md#rules-of-the-code)).
- **The locale.** A Spanish page keeps the locale that a call names, and an English page writes with `en-GB`. British dates put the day before the month, as the Spanish ones do, so 4/5 names the same day in both languages.
- **The check.** `npm --prefix window run texts:check` names each text without its English, each Spanish text outside a Spanish text file and each one that a twin takes from there ([checks](../checks.md#each-check-fails-on-one-kind-of-fault)).
- **The main process.** The one exception is `window/src/main/texts.ts`. The main process has no page, so this file holds both languages side by side and takes no twin. Its type asks for each text in each language, so `tsc` refuses a missing one, and `texts:check` skips the file.

The arbiter rejected two other options:

- A translation library would change the 38 text files and each component that reads them. The texts that are functions today would have to become patterns with keys.
- One build for each language would build the window and Storybook twice in each check. Storybook alone takes about a minute.

## Consequences

A screen gains English by one new file, and its Spanish texts stay as they are. No person reaches an English page yet: the switch of [UC-44](../use-cases/UC-44.md) comes once every text file has its twin. The guide for contributors shows [a pair of texts](../contributing.md#each-screen-text-has-an-english-twin-beside-its-spanish-file).

The choice has the following costs:

- **The page loads again when the language changes.** This cost is the best argument against the choice, because a translation library would change the texts in place and keep a half-filled form. On the first screen, the change will empty a pasted join code. The choice stands because a library would rewrite every text file and component to spare a reload that a person seldom meets.
- Every page loads both languages. In a trial with a twin beside each of the 38 files, the page's script grew from 4.12 to 4.66 MB, which the window reads from the local disk.
- Node scripts and Playwright specs read a text file without Vite, so they see the Spanish texts only.
- The compiler checks each component against the Spanish file alone. The type `TwinOf` and the check of the texts therefore hold the twin to the same shape.
- The check knows Spanish by its letters and by a list of words, and it reads the forms of one text together, such as singular and plural. A reviewer therefore still compares each twin with its Spanish text.
- A text file must give each export a name, because the plugin lists them. The build refuses `export default` and `export *` in a text file that has a twin.

## Governance

The check `window-texts` of `scripts/check.sh` and the nightly run start `texts:check`. `window/scripts/text-twins.test.ts` tests the plugin in a small project that Vite serves. `window/scripts/text-faults.test.ts` and `window/scripts/text-values.test.ts` test the rules of the check on small pairs of files, and `window/scripts/check-texts.test.ts` runs its command. `window/src/renderer/shell/OpeningNotice.test.tsx` reads one component in both languages.

`window/scripts/texts-waiting.json` excuses the texts that had no English when the check reached main. The task that adds the switch of the language deletes the list, and the check then excuses nothing.

## Notes

[ADR-0013](0013-electron-window-and-python-core.md) chooses Electron, TypeScript and React for the window.
