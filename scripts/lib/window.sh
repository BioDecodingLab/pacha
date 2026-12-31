#!/usr/bin/env bash
# The checks of the Electron window, which scripts/check.sh and scripts/nightly.sh both run.
#
# Each function runs from the repository's root and writes its reports under the folder that
# its first argument names, so the pull-request checks and the nightly run keep their files
# apart. The window installs its locked packages once per change of its lock file.

WINDOW=window

# Licences that the window may ship, as npm's packages name them: the permissive licences, the
# MPL as in the core's list, the SIL Open Font License of the Bricolage Grotesque typeface, which
# allows a typeface inside any program, the Python Software Foundation's licence, which argparse
# carries inside js-yaml, and the Blue Oak Model License, which graceful-fs and sax carry; both
# packages come with electron-updater (TC-2, D-592). Each licence is permissive and asks only
# that the notice travel with the code.
WINDOW_SHIPPED_LICENCES=(
  "MIT" "ISC" "0BSD" "BSD-2-Clause" "BSD-3-Clause" "Apache-2.0" "MPL-2.0" "OFL-1.1" "Python-2.0"
  "BlueOak-1.0.0"
)
# The tools never ship, so they may also carry the Creative Commons licences that data packages
# such as browser tables use. electron-builder brings truncate-utf8-bytes under the WTFPL, a
# permissive licence that asks for nothing.
WINDOW_TOOL_LICENCES=(
  "${WINDOW_SHIPPED_LICENCES[@]}" "CC0-1.0" "CC-BY-3.0"
  "CC-BY-4.0" "(MIT AND CC-BY-3.0)" "(MIT OR CC0-1.0)" "WTFPL"
)

# Install the locked packages, Electron's binary and Playwright's headless Chromium. npm ci
# rebuilds node_modules from scratch, so the stamp of the lock file's digest skips it while
# the lock file stays the same.
window_install() {
  local stamp="$WINDOW/node_modules/.pacha-lock-sha256"
  local digest
  # macOS names its SHA-256 program shasum, and scripts/installer.sh also runs there.
  if command -v sha256sum >/dev/null; then
    digest=$(sha256sum "$WINDOW/package-lock.json" | cut -d' ' -f1)
  else
    digest=$(shasum -a 256 "$WINDOW/package-lock.json" | cut -d' ' -f1)
  fi
  if [ ! -f "$stamp" ] || [ "$(cat "$stamp")" != "$digest" ]; then
    npm ci --prefix "$WINDOW" --no-audit --no-fund || return 1
    echo "$digest" >"$stamp"
  fi
  # Electron fetches its binary on first use, so the install step fetches it before any check.
  if [ ! -f "$WINDOW/node_modules/electron/path.txt" ]; then
    (cd "$WINDOW" && node node_modules/electron/install.js) || return 1
  fi
  (cd "$WINDOW" && npx --no-install playwright install chromium --only-shell)
}

window_types() {
  npm --prefix "$WINDOW" run --silent typecheck
}

# The lint keeps no cache. ESLint's --cache reruns only the files that changed, while the type-
# checked rules of typescript-eslint read the types of the files that each file imports. The
# FAQ of typescript-eslint says that ESLint's cache ignores those links between files and
# advises against it, so a cached file could hide an error that a change elsewhere caused
# (D-1119).
window_lint() {
  npm --prefix "$WINDOW" run --silent lint
}

window_format() {
  npm --prefix "$WINDOW" run --silent format:check
}

# The generated files must equal a fresh run of their generators: the OpenAPI document of the
# local API, the TypeScript types built from it, and the style sheet of the design tokens.
window_generated() {
  uv run --no-sync python -m tools.openapi_document --check "$WINDOW/src/shared/api/openapi.json" \
    || return 1
  npm --prefix "$WINDOW" run --silent api:check || return 1
  npm --prefix "$WINDOW" run --silent tokens:check
}

# Each screen text must have its English beside it, and no Spanish may stand outside the Spanish
# text files, so that every screen can follow the language of its page (D-466, ADR-0046).
window_texts() {
  npm --prefix "$WINDOW" run --silent texts:check
}

# Unit, component and story tests, with the coverage floor of 80% of lines and of branches
# (D-1119). The stories run in headless Chromium with the accessibility add-on.
window_tests() {
  local out
  out=$(realpath -m "$1")
  (cd "$WINDOW" && PACHA_COVERAGE_DIR="$out/window-coverage" npx --no-install vitest run --coverage)
}

window_storybook() {
  local out
  out=$(realpath -m "$1")
  (cd "$WINDOW" && npx --no-install storybook build --quiet --output-dir "$out/storybook")
}

# Build the window, then drive it through Playwright on a virtual screen where one exists, as
# on the node. The second argument sets the retries: none in the pull-request checks, one at
# night, so Playwright marks a test that passes only on its retry as flaky (D-1119). Any further
# arguments name the spec files to run, such as e2e/cameras.spec.ts; without them, every journey
# runs.
window_journeys() {
  local out retries=${2:-0} specs=("${@:3}")
  out=$(realpath -m "$1")
  local screen=()
  if command -v xvfb-run >/dev/null; then
    screen=(xvfb-run -a -s "-screen 0 1920x1080x24")
  fi
  # The design-system journeys open the Storybook that window_storybook built into the same
  # folder, and they skip when that folder does not exist (D-1119).
  local storybook=()
  if [ -d "$out/storybook" ]; then
    storybook=("PACHA_STORYBOOK_DIR=$out/storybook")
  fi
  (
    cd "$WINDOW" &&
      npx --no-install electron-vite build &&
      env PACHA_E2E_OUTPUT="$out/journeys" "${storybook[@]}" "${screen[@]}" \
        npx --no-install playwright test --retries="$retries" ${specs[@]+"${specs[@]}"}
  )
}

# npm audit fails on a known flaw of high or critical severity, the tools' included, as the
# strategy's gate says. A tool's advisory without a fixed release would keep main red with
# nothing to update. tools/npm_audit_exceptions.py lets it pass only under the four conditions
# of the planner's rule of 17 November 2026 (D-1114), which its docstring lists.
# npm audit exits 1 whenever it finds a flaw, so the filter judges both reports instead.
window_audit() {
  local out
  out=$(realpath -m "$1")
  npm --prefix "$WINDOW" audit --json >"$out/npm-audit.json"
  npm --prefix "$WINDOW" audit --omit=dev --json >"$out/npm-audit-shipped.json"
  uv run --no-sync python -m tools.npm_audit_exceptions "$WINDOW/audit-exceptions.json" \
    "$out/npm-audit.json" "$out/npm-audit-shipped.json"
}

window_licences() {
  local IFS=';'
  (
    cd "$WINDOW" &&
      npx --no-install license-checker-rseidelsohn --production --excludePrivatePackages \
        --onlyAllow "${WINDOW_SHIPPED_LICENCES[*]}" --summary &&
      npx --no-install license-checker-rseidelsohn --development --excludePrivatePackages \
        --onlyAllow "${WINDOW_TOOL_LICENCES[*]}" --summary
  )
}
