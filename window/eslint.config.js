// The window's linter: typescript-eslint's strict and type-checked rules, React's hook rules,
// the strict accessibility rules for JSX and Storybook's rules for stories (D-1105, D-1106).

import js from '@eslint/js';
import { defineConfig, globalIgnores } from 'eslint/config';
import jsxA11y from 'eslint-plugin-jsx-a11y-x';
import reactHooks from 'eslint-plugin-react-hooks';
import storybook from 'eslint-plugin-storybook';
import globals from 'globals';
import tseslint from 'typescript-eslint';

export default defineConfig(
  // Build output and reports are made by tools; their sources are linted. The types generated
  // from the OpenAPI document are linted too, because the pre-commit hook hands ESLint each
  // changed file by name, and ESLint warns on a named file that it ignores (D-1105).
  globalIgnores(['out/', 'coverage/', 'storybook-static/', 'test-results/', 'playwright-report/']),
  js.configs.recommended,
  tseslint.configs.strictTypeChecked,
  tseslint.configs.stylisticTypeChecked,
  {
    languageOptions: {
      parserOptions: {
        project: ['./tsconfig.node.json', './tsconfig.web.json', './tsconfig.e2e.json'],
        tsconfigRootDir: import.meta.dirname,
      },
    },
  },
  {
    files: ['src/renderer/**/*.{ts,tsx}', '.storybook/**/*.tsx'],
    extends: [reactHooks.configs.flat['recommended-latest'], jsxA11y.configs.strict],
    languageOptions: { globals: globals.browser },
  },
  {
    files: [
      'src/main/**/*.ts',
      'src/preload/**/*.ts',
      'scripts/**/*.ts',
      'e2e/**/*.ts',
      '*.ts',
      '*.js',
    ],
    languageOptions: { globals: globals.node },
  },
  storybook.configs['flat/recommended'],
  {
    // The core writes some records under an identifier that the window chose, and it refuses one
    // that is not a UUID version 7 (D-580). randomUUID makes version 4, so the rule refuses it on
    // crypto, window.crypto and globalThis.crypto alike.
    files: ['src/**/*.{ts,tsx}'],
    rules: {
      'no-restricted-properties': [
        'error',
        {
          property: 'randomUUID',
          message:
            'randomUUID makes a UUID version 4, which the core refuses as a record identifier. ' +
            'Take newRecordId of renderer/api/record-id.ts, which makes version 7 (D-580).',
        },
      ],
    },
  },
  {
    // The stories of a screen, and the frames that they share, draw the sidebar in the screen's
    // pictures. The live route table would put the row of each new screen into the pictures of
    // every other screen, so they take their rows from storyRows (D-1114, D-1119). The block
    // covers each story and each file of a screen's folder, so a new frame is covered too; the
    // component tests take no pictures.
    files: ['src/renderer/**/*.stories.tsx', 'src/renderer/screens/**/*.{ts,tsx}'],
    ignores: ['**/*.test.{ts,tsx}'],
    rules: {
      'no-restricted-imports': [
        'error',
        {
          patterns: [
            {
              group: ['**/routes.tsx'],
              importNames: ['ROUTES'],
              message:
                'The live route table changes the pictures of other screens with each new row. ' +
                'Take the rows of your stories from storyRows of shell/story-rows.ts.',
            },
          ],
        },
      ],
    },
  },
  {
    files: ['src/renderer/**/*texts.en.ts'],
    rules: {
      // Spanish grammar needs values that English does not, such as the gender of a noun. The
      // twin names such a parameter with a leading underscore, which tells the check
      // window-texts that the value is left out on purpose (ADR-0046). Any other parameter that a
      // twin leaves unread is still an error.
      '@typescript-eslint/no-unused-vars': ['error', { argsIgnorePattern: '^_' }],
    },
  },
  {
    files: ['src/shared/api/schema.ts'],
    rules: {
      // openapi-typescript writes a response's headers as an index signature, and the check
      // window-generated requires the file exactly as the generator writes it.
      '@typescript-eslint/consistent-indexed-object-style': 'off',
    },
  },
  {
    files: ['e2e/**/*.ts'],
    rules: {
      // Playwright's test function hands its fixtures in as the first argument, and a test
      // that needs only testInfo must still take that argument as an empty pattern.
      'no-empty-pattern': 'off',
    },
  },
  {
    // axe's builder opens a second page for its last step unless a journey asks it not to, and a
    // journey runs out of its 30 s when that page stops answering (D-1119). axe-scan.ts asks for
    // the scan inside the page, so every journey scans through it.
    files: ['e2e/**/*.ts'],
    ignores: ['e2e/axe-scan.ts'],
    rules: {
      'no-restricted-imports': [
        'error',
        {
          name: '@axe-core/playwright',
          message: 'Scan the page with scanAccessibility of e2e/axe-scan.ts.',
        },
      ],
    },
  },
);
