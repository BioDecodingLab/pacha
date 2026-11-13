#!/usr/bin/env bash
# Run commitlint with the rules of .commitlintrc.yml, which ask for Conventional Commits (C6 of
# D-1063, C21 of D-1066).
#
# commitlint 21.2.4 and its shared rules come from the npm package in tools/commitlint/, whose
# lock file fixes every version, so every computer runs one version (D-1051). scripts/check.sh
# installs that package. commitlint looks for the shared rules beside the rules file, at the
# repository's root, where no node_modules folder exists; it then falls back to whatever
# version npx last left in npm's cache. NODE_PATH points Node at the pinned package first.
#
# Usage: bash scripts/commitlint.sh --from <commit> --to HEAD
#        bash scripts/commitlint.sh --edit <file of a commit message>

set -euo pipefail

root=$(cd "$(dirname "$0")/.." && pwd)
package="$root/tools/commitlint"

if [ ! -x "$package/node_modules/.bin/commitlint" ]; then
  echo "commitlint is not installed; run: npm ci --prefix tools/commitlint" >&2
  exit 1
fi

# The rules file's path is absolute, so --cwd may name another repository, as a test does.
NODE_PATH="$package/node_modules" exec "$package/node_modules/.bin/commitlint" \
  --config "$root/.commitlintrc.yml" "$@"
