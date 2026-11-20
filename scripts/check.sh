#!/usr/bin/env bash
# Run the pull-request checks of the test strategy in parallel and print a short summary.
#
# The checks cover the Python core, the Rust loops, the Electron window, whose checks live in
# scripts/lib/window.sh, and the repository itself: its prose, secrets, private files, names
# and commit messages (D-1105, C22 of D-1066, D-1082).
#
# The program on the node runs this script on every pull request, and every agent runs it
# before opening one (D-1119, D-1103). PACHA_CHECK_JOBS sets the number of test workers, six
# by default, as the strategy gives one check run six cores. Each check writes its log under
# build/checks/, and the script exits 1 when any check fails or writes no status. When a signal
# stops the run, the log names it and the trap of scripts/lib/stop.sh stops the checks. The Rust
# checks need cargo; scripts/install-rust-tools.sh adds the cargo subcommands they use. The
# check «pre-commit» runs every hook of .pre-commit-config.yaml on the whole repository, so a
# hook that would stop a commit fails the pull request first. A later task adds its tool as a
# check function and one start line before the first wait below, and as a hook only when a
# person edits the hooks file. The journeys and then the benchmarks run alone after that wait,
# since both measure time.
#
# Usage: PACHA_CHECK_JOBS=6 bash scripts/check.sh

set -uo pipefail

cd "$(dirname "$0")/.." || exit 1

# shellcheck source=scripts/lib/window.sh
. scripts/lib/window.sh
# shellcheck source=scripts/lib/stop.sh
. scripts/lib/stop.sh

# A signal that stops the run makes it print why and stop its checks (D-1119). The trap comes
# before the first check, because a signal that arrived between the two would end the run
# without it and leave the started checks running; a test keeps this order.
stop_on_signal

JOBS="${PACHA_CHECK_JOBS:-6}"
OUT=build/checks
CHECKS=()
# Allure Report 3.33.0, released on 5 November 2026, gathers each run into one page (D-1047).
ALLURE_VERSION=3.33.0

rm -rf "$OUT"
mkdir -p "$OUT"

# Licences that the shipped core may carry, as the locked packages name them: permissive
# licences and the MPL, a weak copyleft that keeps PACHA's Apache licence intact (TC-2). The
# tools may also carry the LGPL and the GPL, since they never ship. pip-licenses compares each
# name whole, because a fragment such as «MIT» also matches «permitted» inside a licence given
# as text. A new name therefore fails until a person adds it here with its reason. MIT-CMU is
# the licence of Pillow, which reads the photos (D-1048): a permissive licence that asks only to
# keep its notice with the code, so it ships beside Apache-2.0 code (TC-2).
SHIPPED_LICENCES=(
  "MIT" "MIT License" "MIT-CMU"
  "BSD-2-Clause" "BSD-3-Clause" "BSD License"
  "Apache-2.0" "Apache Software License" "Apache-2.0 OR BSD-2-Clause"
  "PSF-2.0" "Python Software Foundation License"
  "MPL-2.0" "Mozilla Public License 2.0 (MPL 2.0)"
  # cryptography signs the record files, and cffi comes with it; both licences are permissive
  # and approved by the OSI, as TC-2 asks (D-581).
  "Apache-2.0 OR BSD-3-Clause" "MIT-0"
  # ONNX Runtime runs the models in the worker and brings NumPy and protobuf (C49 of D-1075).
  # protobuf names the BSD-3-Clause licence in words. NumPy joins its BSD-3-Clause licence with
  # those of the code it bundles: 0BSD, MIT, Zlib and CC0, which gives that code to the public
  # domain. Each lets PACHA ship it beside Apache-2.0 code (TC-2).
  "3-Clause BSD License" "BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0"
  # The training pack ships to computers that train (S5 of D-1061). PyTorch joins Apache-2.0
  # with the licences of the code it bundles: Apache-2.0 with LLVM's exception, BSD, the Boost
  # licence, ISC, MIT and Zlib, each permissive and approved by the OSI. torchvision's metadata
  # says only «BSD», and its licence file holds the BSD-3-Clause text (TC-2).
  "Apache-2.0 AND Apache-2.0 WITH LLVM-exception AND BSD-2-Clause AND BSD-3-Clause AND BSL-1.0 AND ISC AND MIT AND Zlib"
  "BSD"
)
# The two exact GNU names keep out the AGPL, which the fragment «GPL» would admit.
TOOL_LICENCES=("${SHIPPED_LICENCES[@]}" "LGPL-2.1-or-later" "GPL-2.0-or-later")

# Join names with «;», the separator that pip-licenses reads in --allow-only.
joined() {
  local IFS=';'
  echo "$*"
}

# Run one check in the background; its log and its status land in build/checks/.
start() {
  local name=$1
  shift
  CHECKS+=("$name")
  (
    local began=$SECONDS
    if "$@" >"$OUT/$name.log" 2>&1; then
      echo "passed $((SECONDS - began))" >"$OUT/$name.status"
    else
      echo "failed $((SECONDS - began))" >"$OUT/$name.status"
    fi
  ) &
}

# The checks import the locked versions only, so every computer runs the same tools. The sync
# also builds the Rust loops into the core's environment with maturin (ADR-0010, D-1046).
if ! uv sync --frozen --quiet >"$OUT/install.log" 2>&1; then
  echo "uv sync failed; see $OUT/install.log"
  exit 1
fi
# Publication reads the modules' files with DuckDB through its sqlite extension, which PACHA
# never downloads while it runs (C17 of D-1066). The tests take it from this folder, filled
# once here, so no test reaches the network (D-1119).
if ! uv run --no-sync python -m tools.duckdb_extensions build/duckdb-extensions \
  >>"$OUT/install.log" 2>&1; then
  echo "DuckDB's sqlite extension failed to install; see $OUT/install.log"
  exit 1
fi
if ! window_install >>"$OUT/install.log" 2>&1; then
  echo "The window's install failed; see $OUT/install.log"
  exit 1
fi

# commitlint runs from its own locked npm package (scripts/commitlint.sh). npm ci rebuilds
# node_modules from scratch, so the stamp of the lock file's digest skips it while the lock
# file stays the same, as for the window.
COMMITLINT=tools/commitlint
commitlint_install() {
  local stamp="$COMMITLINT/node_modules/.pacha-lock-sha256"
  local digest
  digest=$(sha256sum "$COMMITLINT/package-lock.json" | cut -d' ' -f1)
  if [ ! -f "$stamp" ] || [ "$(cat "$stamp")" != "$digest" ]; then
    npm ci --prefix "$COMMITLINT" --no-audit --no-fund || return 1
    echo "$digest" >"$stamp"
  fi
}
if ! commitlint_install >>"$OUT/install.log" 2>&1; then
  echo "commitlint's install failed; see $OUT/install.log"
  exit 1
fi

# The Rust checks start in parallel, so their cargo subcommands must exist before any starts.
if ! bash scripts/install-rust-tools.sh >"$OUT/rust-tools.log" 2>&1; then
  echo "the Rust tools failed to install; see $OUT/rust-tools.log"
  exit 1
fi

run() {
  uv run --no-sync "$@"
}

# The hook «mypy», which the check «pre-commit» runs, starts within seconds of this check and
# keeps its cache in .mypy_cache. Two mypy runs on one cache can read each other's
# half-written entries, and on 20 November 2026 the hook crashed on main with an «INTERNAL
# ERROR» while this check passed. This check therefore keeps its cache under build/checks/,
# which each run clears. Without a cache, this check took 38 s in a full run, against 206 s for
# the tests (D-1119).
check_mypy() {
  run mypy --cache-dir "$OUT/mypy-cache"
}

check_pylint() {
  run pylint src tools || return 1
  # A test's name states its behaviour, and pytest hands each fixture in under its own
  # name, so these two messages would only repeat what the test already says.
  PYTHONPATH=. run pylint --disable=missing-function-docstring,redefined-outer-name tests
}

check_tests() {
  # No retries: a red check means a real failure or a flaky test, never a pass by luck.
  # Tests of outside services and of the organisation's real files run only at night, even
  # when PACHA_PRIVATE_DATA is set, because the strategy keeps both out of these checks (D-1119).
  # The benchmarks run alone after the other checks, so this run skips them. A test marked
  # nightly belongs to the nightly run only, as the strategy places its budget there (D-1119).
  run pytest -n "$JOBS" --dist worksteal -m "not network and not private_data and not nightly" \
    --benchmark-skip \
    -p no:cacheprovider \
    --cov --cov-branch --cov-report=term --cov-report="json:$OUT/coverage.json" \
    --alluredir="$OUT/allure-results" || return 1
  run python -m tools.coverage_floors "$OUT/coverage.json" | tee "$OUT/coverage-floors.txt"
}

check_audit() {
  # The Rust loops come from this repository, so they have no hash to require; cargo-deny
  # audits their crates instead.
  uv export --frozen --all-groups --format requirements-txt --no-emit-project --no-emit-local \
    --quiet -o "$OUT/requirements.txt" || return 1
  run pip-audit -r "$OUT/requirements.txt" --disable-pip --require-hashes \
    --progress-spinner off
}

# Peewee's metadata names no licence, so pip-licenses reads it as UNKNOWN. Its licence file holds
# the MIT text, so the check reads that file instead and leaves Peewee out of both lists.
UNNAMED_LICENCES=(peewee)
MIT_TEXT="Permission is hereby granted, free of charge, to any person obtaining a copy"
READ_LICENCE="import importlib.metadata as m, sys
print(m.distribution(sys.argv[1]).read_text('licenses/LICENSE') or '')"

check_licences() {
  local shipped package
  # The shipped packages are the core's and those of the training pack, which a computer that
  # trains downloads (S5 of D-1061).
  shipped=$(uv export --frozen --no-default-groups --group training --format requirements-txt \
    --no-emit-project --no-hashes --quiet | sed -n 's/^\([A-Za-z0-9._-]*\)==.*/\1/p' |
    grep -vxF "${UNNAMED_LICENCES[@]/#/-e}")
  for package in "${UNNAMED_LICENCES[@]}"; do
    run python -c "$READ_LICENCE" "$package" | grep -qF "$MIT_TEXT" ||
      { echo "$package: no MIT licence file"; return 1; }
  done
  # shellcheck disable=SC2086 # the list must split into one argument per package.
  run pip-licenses --from=mixed --allow-only="$(joined "${SHIPPED_LICENCES[@]}")" \
    --packages $shipped || return 1
  run pip-licenses --from=mixed --allow-only="$(joined "${TOOL_LICENCES[@]}")" \
    --ignore-packages "${UNNAMED_LICENCES[@]}"
}

# The repository's README stays out: it centres the logo with HTML, which markdownlint
# refuses, and C31 of D-1070 asks CI to check the pages of docs/. npx runs markdownlint-cli2
# from its cache and never installs it. Given no version, npx asks the registry for the latest
# release and refuses when its cache lacks it, as on 20 November 2026, when 0.24.2 came out.
# The check therefore runs the version that the hook «markdownlint» pins, and a test keeps the
# two equal, so a hook and this check use one version of the tool (D-1051).
MARKDOWNLINT_VERSION=0.24.1
check_markdown() {
  npx --no-install "markdownlint-cli2@$MARKDOWNLINT_VERSION" "docs/**/*.md" "src/**/*.md" \
    "tests/**/*.md" "rust/*.md" "window/**/*.md" "#window/node_modules"
}

RUST=rust/Cargo.toml
FUZZ=rust/fuzz/Cargo.toml

check_rust_format() {
  cargo fmt --manifest-path "$RUST" --check || return 1
  cargo fmt --manifest-path "$FUZZ" --check
}

# clippy reads the crate twice: with the Python binding, as maturin builds it, and without,
# as cargo test builds it. The fuzz targets compile on the stable toolchain too.
check_clippy() {
  cargo clippy --manifest-path "$RUST" --all-targets --all-features -- -D warnings || return 1
  cargo clippy --manifest-path "$RUST" --all-targets -- -D warnings || return 1
  cargo clippy --manifest-path "$FUZZ" --all-targets -- -D warnings
}

# proptest draws 256 cases per property here and 4,096 in the nightly run (D-1119).
check_cargo_test() {
  PROPTEST_CASES=256 cargo test --manifest-path "$RUST" -- --test-threads=4
}

# cargo-mutants tests only the lines of rust/src that this branch changed since main,
# committed or not; the nightly run tests the whole crate (D-1119). A file that git does not
# track yet enters the diff whole. Any missed mutant fails the check.
check_rust_mutants() {
  local base
  local diff="$OUT/rust-src.diff"
  if ! base=$(git merge-base HEAD origin/main 2>/dev/null ||
    git merge-base HEAD main 2>/dev/null); then
    echo "no main branch to compare with, so every mutant of the crate runs"
    run_cargo_mutants
    return
  fi
  (
    cd rust || exit 1
    git diff --relative "$base" -- src
    git ls-files --others --exclude-standard -- src | while read -r file; do
      git diff --no-index -- /dev/null "$file"
    done
  ) >"$diff"
  if [ ! -s "$diff" ]; then
    echo "rust/src is unchanged since main, so no mutant runs"
    return 0
  fi
  run_cargo_mutants --in-diff "$diff"
}

# A mutant that makes a test hang counts as caught (D-1119). cargo-mutants exits with 3 for
# such a mutant and with 2 for a missed one, and reports 3 when both occur. Status 3 therefore
# passes only when the list of missed mutants exists and is empty; any other status but 0
# fails.
run_cargo_mutants() {
  local status=0
  local missed="$OUT/mutants.out/missed.txt"
  cargo mutants --dir rust -j 2 --output "$OUT" "$@" || status=$?
  if [ "$status" -eq 3 ] && [ -f "$missed" ] && [ ! -s "$missed" ]; then
    echo "a mutant made a test hang, which counts as caught, and no mutant was missed"
    return 0
  fi
  return "$status"
}

# stubtest imports the built module and compares each function with the stub that mypy reads.
# stubtest builds the stub with mypy, which keeps its cache in SQLite files under .mypy_cache.
# The hook «mypy» of the check «pre-commit» starts in the same second and opens those files
# too. stubtest once failed there with «database is locked», when the check «mypy» still used
# them. stubtest reads no mypy settings unless it is given a file, so its own file moves its
# cache under build/checks/ (D-1119).
check_stubtest() {
  local settings="$OUT/stubtest-mypy.ini"
  printf '[mypy]\ncache_dir = %s\n' "$OUT/stubtest-mypy-cache" >"$settings"
  run python -m mypy.stubtest pacha_loops --allowlist rust/stubtest-allowlist.txt \
    --mypy-config-file "$settings"
}

# The repository's files, committed or not: every file that git tracks or would track, each
# ended by a NUL byte. A tracked file deleted from the disk drops out, since no check can read
# it.
repository_files() {
  git ls-files -z --cached --others --exclude-standard | while IFS= read -r -d '' file; do
    if [ -f "$file" ]; then
      printf '%s\0' "$file"
    fi
  done
}

# The commit where this branch left main, so the commit checks read only the branch's own
# commits. origin/main comes first, because the local main may lag behind it.
branch_base() {
  git merge-base HEAD origin/main 2>/dev/null || git merge-base HEAD main 2>/dev/null || {
    echo "no main branch to compare with, so the branch's commits are unknown"
    return 1
  }
}

# Vale fails on a rule of level error, which the banned list of the writing directive gives
# (D-1105, C31 of D-1070). A warning shows the writer a sentence to read again and fails
# nothing, so the log lists errors only.
check_vale() {
  vale --no-wrap --minAlertLevel=error docs
}

# gitleaks reads every file that git lists, committed or not, from a copy, because gitleaks
# reads no .gitignore and would search node_modules and every build folder. It then reads
# every commit that HEAD holds, because a key that a later commit deletes stays in the
# history, which goes public with the preprint (C22 of D-1066, D-1065). --redact keeps a found
# secret out of the log.
check_gitleaks() {
  local copy="$OUT/gitleaks-files"
  rm -rf "$copy"
  mkdir -p "$copy"
  repository_files | tar --null --files-from=- -cf - | tar -xf - -C "$copy" || return 1
  gitleaks dir --redact --no-banner --no-color --exit-code 1 "$copy" || return 1
  rm -rf "$copy"
  gitleaks git --redact --no-banner --no-color --exit-code 1 --log-opts=HEAD .
}

# Keys, databases, model weights, real media and the private folder stay out (C22 and C23 of
# D-1066). A file that .gitignore hides still fails here once git add -f stages it.
check_forbidden_paths() {
  local files
  mapfile -d '' -t files < <(repository_files)
  run python -m tools.forbidden_paths "${files[@]}"
}

# No file and no commit message of the branch names the organisation, the university or a
# person of the documents (D-1082). The README stays out, because D-1082 keeps its authorship
# line, which names both institutions. The digests come from the file that PACHA_NAMES_FILE
# names, or from ~/.config/pacha/forbidden-names.sha256, so the names never enter the
# repository. A finding gives the place and never the name.
check_names() {
  local files messages="$OUT/commit-messages" base commit failed=0
  mapfile -d '' -t files < <(repository_files | grep -z -v -x 'README.md')
  run python -m tools.names_check "${files[@]}" || failed=1
  base=$(branch_base) || {
    echo "$base"
    return 1
  }
  rm -rf "$messages"
  mkdir -p "$messages"
  for commit in $(git rev-list "$base..HEAD"); do
    git log -1 --format=%B "$commit" >"$messages/$commit.txt"
  done
  mapfile -d '' -t files < <(find "$messages" -type f -print0)
  if [ "${#files[@]}" -gt 0 ]; then
    run python -m tools.names_check "${files[@]}" || failed=1
  fi
  return "$failed"
}

# A silenced check states its reason in words on the same line (CODING_RULES §2, D-1063).
check_silenced() {
  local files
  mapfile -d '' -t files < <(repository_files)
  run python -m tools.silenced_checks "${files[@]}"
}

# Each commit of the branch since it left main is a Conventional Commit (C6 of D-1063, C21 of
# D-1066). commitlint refuses an empty range, so a branch without commits of its own passes.
check_commitlint() {
  local base
  base=$(branch_base) || {
    echo "$base"
    return 1
  }
  if [ "$(git rev-list --count "$base..HEAD")" -eq 0 ]; then
    echo "the branch holds no commit since main"
    return 0
  fi
  bash scripts/commitlint.sh --from "$base" --to HEAD --verbose --color false
}

# commitlint's package never ships, so its locked packages meet the window's rules for tools:
# npm audit fails on a known flaw of high or critical severity, and license-checker-rseidelsohn
# fails on a licence outside the window's list for tools (D-1119, TC-2). The licence checker
# runs from the window's packages, because commitlint's package holds commitlint alone.
check_commitlint_packages() {
  local IFS=';'
  npm --prefix "$COMMITLINT" audit --audit-level=high || return 1
  (
    cd "$WINDOW" &&
      npx --no-install license-checker-rseidelsohn --start "../$COMMITLINT" \
        --excludePrivatePackages --onlyAllow "${WINDOW_TOOL_LICENCES[*]}" --summary
  )
}

# --all-files reads the files as they are on disk, and it keeps pre-commit from stashing
# changes that are not staged, which would disturb the checks that run beside it. pre-commit
# splits each hook's files into groups of at least four and runs one group per core, 16 on the
# node. A hook that checks a whole project, such as tsc or clippy, then repeats its check once
# per group: 14 runs of the window's typecheck at once. PRE_COMMIT_NO_CONCURRENCY runs one
# process per hook at a time, so each project's check runs once and the check stays within the
# six cores that the test strategy gives one check run (D-1119). The hooks of commit messages
# and of pushes run at their own stages, which the checks «names» and «commitlint» cover here.
check_pre_commit() {
  PRE_COMMIT_NO_CONCURRENCY=1 run pre-commit run --all-files --color never
}

start ruff-lint run ruff check .
start ruff-format run ruff format --check .
start mypy check_mypy
start pylint check_pylint
start bandit run bandit -q -c pyproject.toml -r src tools
start import-linter run lint-imports
start tests check_tests
start pip-audit check_audit
start pip-licenses check_licences
start markdownlint check_markdown
start actionlint run actionlint
start rust-format check_rust_format
start clippy check_clippy
start cargo-test check_cargo_test
start cargo-deny cargo deny --manifest-path "$RUST" check
start cargo-mutants check_rust_mutants
start stubtest check_stubtest
start window-types window_types
start window-eslint window_lint
start window-prettier window_format
start window-generated window_generated
start window-tests window_tests "$OUT"
start storybook window_storybook "$OUT"
start npm-audit window_audit "$OUT"
start npm-licences window_licences
start vale check_vale
start gitleaks check_gitleaks
start forbidden-paths check_forbidden_paths
start names check_names
start silenced-checks check_silenced
start scenario-flows run python -m tools.scenario_flows --all
start commitlint check_commitlint
start commitlint-packages check_commitlint_packages
start pre-commit check_pre_commit
wait

# The journeys run alone, after the other checks, because each journey has 30 s of wall time,
# Electron's start included. Beside the other checks, Electron waits for the cores and the
# journeys measure the load instead of the window: two journeys on main ran out of their 30 s
# that way, while the same five passed in 3.5 s alone (D-1119). The limit stays, and no
# journey retries.
start journeys window_journeys "$OUT" 0
wait

# The benchmarks run alone and pinned to four cores, because pytest-benchmark switches
# itself off under pytest-xdist and other work would distort its timings (D-1119). The pin
# takes the last four cores that this process may use, and the script pins only where
# taskset exists and the process may use at least 16 cores, as on the node.
check_benchmarks() {
  local pin=()
  local cores
  cores=$(run python -c 'import os; print(",".join(map(str, sorted(os.sched_getaffinity(0))[-4:])))')
  if command -v taskset >/dev/null && [ "$(nproc)" -ge 16 ]; then
    pin=(taskset -c "$cores")
  fi
  "${pin[@]}" uv run --no-sync pytest -p no:xdist -p no:cacheprovider \
    -m "not network and not private_data and not nightly" --benchmark-only -q
}
start benchmarks check_benchmarks
wait

# The page helps a reader and gates nothing, so a failure to make it changes no verdict.
if npx --yes "allure@$ALLURE_VERSION" generate "$OUT/allure-results" \
  --output "$OUT/allure-report" >"$OUT/report.log" 2>&1; then
  REPORT="Allure report: $OUT/allure-report/index.html"
else
  REPORT="No Allure report; see $OUT/report.log"
fi

# Each check's status starts as «missing», so a check that died before it wrote its status
# file fails the run; read would otherwise keep the verdict of the check before.
failed=0
echo
echo "PACHA checks, $JOBS test workers:"
for name in "${CHECKS[@]}"; do
  status=missing
  seconds=-
  read -r status seconds <"$OUT/$name.status"
  printf '  %-19s %-7s %4ss\n' "$name" "$status" "$seconds"
  if [ "$status" != passed ]; then
    failed=1
  fi
done

if [ "$failed" -ne 0 ]; then
  for name in "${CHECKS[@]}"; do
    status=missing
    # The summary above already reported a missing status file, so this read stays quiet.
    read -r status _ 2>/dev/null <"$OUT/$name.status"
    if [ "$status" != passed ]; then
      echo
      echo "--- $name: last 40 lines of $OUT/$name.log"
      tail -n 40 "$OUT/$name.log"
    fi
  done
  echo
  echo "Some checks failed."
  exit 1
fi

sed 's/^/  coverage of /' "$OUT/coverage-floors.txt"
echo "  $REPORT"
echo "Every check passed."
