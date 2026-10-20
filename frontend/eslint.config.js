import js from '@eslint/js';
import boundaries from 'eslint-plugin-boundaries';
import reactHooks from 'eslint-plugin-react-hooks';
import globals from 'globals';
import tseslint from 'typescript-eslint';

/**
 * Layers, top to bottom. A layer may import from the layers listed for it and
 * from itself, never upwards. This is what keeps a change in one place from
 * rippling through the app; the rule below fails the build when it is broken.
 */
const LAYERS = {
  app: ['pages', 'features', 'exercises', 'content-blocks', 'music', 'shared'],
  pages: ['features', 'exercises', 'content-blocks', 'music', 'shared'],
  features: ['exercises', 'content-blocks', 'music', 'shared'],
  exercises: ['music', 'shared'],
  'content-blocks': ['music', 'shared'],
  music: ['shared'],
  shared: [],
};

export default tseslint.config(
  // ui: a package of its own, with its own configuration (ui/eslint.config.js).
  { ignores: ['dist', 'node_modules', 'src/shared/api/generated', 'playwright-report', 'test-results', 'ui'] },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  {
    files: ['src/**/*.{ts,tsx}'],
    languageOptions: { globals: globals.browser },
    plugins: { 'react-hooks': reactHooks, boundaries },
    settings: {
      'boundaries/elements': Object.keys(LAYERS).map((type) => ({
        type,
        pattern: `src/${type}`,
      })),
      'import/resolver': { typescript: { alwaysTryTypes: true } },
    },
    rules: {
      ...reactHooks.configs.recommended.rules,
      'boundaries/dependencies': [
        'error',
        {
          default: 'disallow',
          policies: Object.entries(LAYERS).map(([type, allowed]) => ({
            from: { element: { type } },
            allow: { to: { element: { types: { anyOf: [type, ...allowed] } } } },
          })),
        },
      ],
      // Only the adapters may touch the engraving and audio libraries.
      'no-restricted-imports': [
        'error',
        {
          patterns: [
            { group: ['vexflow', 'vexflow/*'], message: 'Use the notation port (music/notation/renderer).' },
            { group: ['tone'], message: 'Use the audio port (music/audio/engine).' },
            // One folder binds the application to the UI kit; replacing the kit is a change there.
            { group: ['@easymusic/ui', '@easymusic/ui/*'], message: 'Use the application\'s components (shared/ui).' },
            // One file speaks to the error tracker; replacing the tracker is a change there.
            { group: ['@sentry/*'], message: 'Use the error reporter (shared/lib/errorReporting).' },
          ],
        },
      ],
      '@typescript-eslint/no-unused-vars': [
        'error',
        { argsIgnorePattern: '^_', varsIgnorePattern: '^_', ignoreRestSiblings: true },
      ],
    },
  },
  {
    files: ['src/music/notation/vexflowRenderer.ts', 'src/music/audio/toneEngine.ts'],
    rules: { 'no-restricted-imports': 'off' },
  },
  {
    // The seam with the UI kit, and the entry point that loads its styles.
    files: ['src/shared/ui/**/*.{ts,tsx}', 'src/main.tsx', 'src/shared/lib/errorReporting.ts'],
    rules: { 'no-restricted-imports': 'off' },
  },
  {
    // The static front page: a page of its own, apart from the application.
    files: ['site/**/*.ts'],
    languageOptions: { globals: globals.browser },
  },
  {
    files: ['*.config.{js,ts}', 'e2e/**/*.ts', 'scripts/**/*.mjs', 'site/plugin.ts', 'site/**/*.test.ts'],
    languageOptions: { globals: globals.node },
  },
);
