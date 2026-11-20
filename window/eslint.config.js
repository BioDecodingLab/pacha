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
);
