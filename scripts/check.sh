#!/usr/bin/env bash
# Run the pull-request checks of the test strategy in parallel and print a short summary.
#
# The checks cover the Python core, the Rust loops, the Electron window, whose checks live in
# scripts/lib/window.sh, and the repository itself: its prose, secrets, private files, names
# and commit messages (D-1105, C22 of D-1066, D-1082).
#
# The program on the node runs this script on every pull request, and every agent runs it before
# opening one (D-1119, D-1103). Each check writes its log under build/checks/, and the script exits
# 1 when any check fails or writes no status. On a branch that changes none of their inputs, seven
# checks write «skipped», which fails nothing: the six checks of dependencies in every run, and
# window-tests in an own run and in the check of a pull request. mypy and the Rust checks keep
# lasting caches, which scripts/lib/caches.sh describes. When a signal stops the run, the log names
# it and the trap of scripts/lib/stop.sh stops the checks. The Rust checks need cargo;
# scripts/install-rust-tools.sh adds the cargo subcommands they use. The check «pre-commit» leaves
# out each hook of .pre-commit-config.yaml that another check below covers, and gives the other hooks
# the files that the branch changes, or on main those of the last merge. When the run changes a file
# that starts the hooks, the check tries every hook on every tracked file (D-1114). A later task adds
# its tool as a check function and one start line above the wait that comes before the journeys, and
# as a hook only when a person edits the hooks file. The journeys and the benchmarks measure time,
# so the benchmarks run alone at the end, and the journeys start after every other check, unless the
# run gives them cores of their own.
#
# Usage: bash scripts/check.sh
#
# Two variables set the number of test workers, six without either, as the strategy gives one
# check run six cores. The program sets PACHA_CHECK_JOBS on every run that it starts, as in
# PACHA_CHECK_JOBS=6 bash scripts/check.sh. A non-empty value also marks a run of the program,
# whose browser steps take their turns before an own run's, as scripts/lib/browsers.sh explains.
# A coder's run before the commit, an own run, may set PACHA_OWN_JOBS, as in
# PACHA_OWN_JOBS=12 bash scripts/check.sh. The run then ends sooner on a node with idle cores and
# stays an own run, since PACHA_OWN_JOBS marks nothing. PACHA_CHECK_JOBS wins over PACHA_OWN_JOBS,
# so a run of the program keeps the number that the program chose, whatever the node's environment
# holds. An empty value counts as none (D-1114).
#
# PACHA_JOURNEY_CORES gives the journeys a number of whole physical cores, as in
# PACHA_JOURNEY_CORES=8 bash scripts/check.sh. The journeys then run beside the other checks, which
# keep off those cores, so the run ends sooner. The program sets the variable on the merge queue's
# check alone, since every run of one computer would choose the same cores. Without it, or with an
# empty value, the journeys wait for the other checks (D-1114).

set -uo pipefail

# All agents on the node run under one account, whose soft limit of processes is 4,096, and
# Linux counts each thread against it. rclone, a Go program, ends with code 2 at its start when
# it cannot make a thread, so the cloud store's tests fail at setup, as on 26 November 2026.
# The run raises its soft limit to the hard limit, as scripts/nightly.sh does, which needs no
# privilege and changes no check (D-1119). The line comes before the `$(...)` of the `cd`,
# since bash's builtin starts no process and that subshell would.
ulimit -S -u hard

cd "$(dirname "$0")/.." || exit 1

# shellcheck source=scripts/lib/window.sh
. scripts/lib/window.sh
# shellcheck source=scripts/lib/stop.sh
. scripts/lib/stop.sh
# shellcheck source=scripts/lib/licences.sh
. scripts/lib/licences.sh
# shellcheck source=scripts/lib/advisories.sh
. scripts/lib/advisories.sh
# shellcheck source=scripts/lib/pins.sh
. scripts/lib/pins.sh
# shellcheck source=scripts/lib/base.sh
. scripts/lib/base.sh
# shellcheck source=scripts/lib/caches.sh
. scripts/lib/caches.sh
# shellcheck source=scripts/lib/browsers.sh
. scripts/lib/browsers.sh
# shellcheck source=scripts/lib/hooks.sh
. scripts/lib/hooks.sh
# shellcheck source=scripts/lib/pull_request.sh
. scripts/lib/pull_request.sh

# A signal that stops the run makes it print why and stop its checks (D-1119). The trap comes
# before the first check, because a signal that arrived between the two would end the run
# without it and leave the started checks running; a test keeps this order.
stop_on_signal

JOBS="${PACHA_CHECK_JOBS:-${PACHA_OWN_JOBS:-6}}"
OUT=build/checks
CHECKS=()
# Allure Report 3.33.0, released on 5 November 2026, gathers each run into one page (D-1047).
ALLURE_VERSION=3.33.0

rm -rf "$OUT"
mkdir -p "$OUT"


# Run one check in the background; its log and its status land in build/checks/. A check that
# skips on a branch writes its reason into a file beside its log; it ends «skipped» only when it
# also succeeds, so a failure is never read as a skip. CHECK_NAME tells skip_when_unchanged
# which check called it. A check that waited for the browsers carries its wait in its status,
# so the summary, which the node keeps, gives the wait apart from the check's time.
start() {
  local name=$1
  shift
  CHECKS+=("$name")
  (
    local began=$SECONDS
    CHECK_NAME=$name
    BROWSER_WAITS=$OUT/$name.browser-waits
    if ! "$@" >"$OUT/$name.log" 2>&1; then
      echo "failed $((SECONDS - began)) $(browser_waits_note "$BROWSER_WAITS")" \
        >"$OUT/$name.status"
    elif [ -f "$OUT/$name.skipped" ]; then
      echo "skipped $((SECONDS - began)) $(cat "$OUT/$name.skipped")" >"$OUT/$name.status"
    else
      echo "passed $((SECONDS - began)) $(browser_waits_note "$BROWSER_WAITS")" \
        >"$OUT/$name.status"
    fi
  ) &
}

# Skip the calling check when HEAD is on a branch that changes none of the given inputs, which
# hold everything that decides the check's verdict. main still runs it in full, and
# scripts/nightly.sh audits every night, so a flaw published since the last change still shows
# (D-1119). The check's log gets the reason either way. On a skip, the summary prints a short
# reason from the file that start reads, and the function succeeds; otherwise it fails, and the
# check runs.
skip_when_unchanged() {
  local reason
  if ! reason=$(inputs_unchanged "$@"); then
    echo "$reason"
    return 1
  fi
  echo "skipped: $reason"
  echo "the branch changes none of its inputs" >"$OUT/$CHECK_NAME.skipped"
}

# The checks import the locked versions only, so every computer runs the same tools. The sync
# also builds the Rust loops into the core's environment with maturin (ADR-0010, D-1046).
# Until 22 December 2026 the lock file held types-peewee, which installs the same file as Peewee,
# peewee-stubs/__init__.pyi. When uv takes types-peewee out of an environment of that time, it
# deletes the file, and a second sync does not bring it back, so mypy finds no types of Peewee
# (D-1105). The sync therefore installs Peewee again, which puts Peewee's own file in place.
if ! uv sync --frozen --quiet --reinstall-package peewee >"$OUT/install.log" 2>&1; then
  echo "uv sync failed; see $OUT/install.log"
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

# The node runs Linux, and GitHub's machines run Windows and macOS only on their schedule, by
# hand or on a version tag. This check therefore runs mypy as each of the three systems, and
# mypy reads `sys.platform` as the system named, so it finds a name that one system lacks,
# such as signal.SIGKILL on Windows (D-1119). Each line of mypy's output starts with its system.
# When the check «pre-commit» tries every hook, its hook «mypy» runs beside this check and keeps its
# cache in .mypy_cache. Two mypy runs on one cache can read each other's half-written entries, and
# on 20 November 2026 the hook crashed on main with an «INTERNAL ERROR» while this check passed.
# Each system therefore takes a slot of its own lasting cache, such as «mypy-win32», which no
# other run writes while this one holds it; without a free slot, it starts an empty cache under
# build/checks/, which each run clears. mypy reuses a cache entry without reading its file when
# the file's path, size and second of change equal the entry's. The check therefore hands mypy
# the absolute paths of the folders that pyproject.toml lists, so an entry that another worktree
# wrote names another path, and mypy compares the file's hash with the entry's first (D-1119).
# Without a cache, one system took 38 s in a full run, against 206 s for the tests, so the three
# run one after another.
check_mypy() {
  local system cache status=0 folders=("$PWD/src" "$PWD/tests" "$PWD/tools")
  for system in linux win32 darwin; do
    take_cache_slot "mypy-$system" cache "$OUT/mypy-cache-$system"
    run mypy --platform "$system" --cache-dir "$cache" "${folders[@]}" 2>&1 |
      sed "s/^/$system: /" || status=1
    let_go_of_cache_slot
  done
  return "$status"
}

# The hook's script holds the files and the options of both of Pylint's parts, so a commit and this
# check read the same. The check sets UV_NO_SYNC, which the script's `uv run` reads as the option
# --no-sync, because no check may install packages while the others run (D-1114).
check_pylint() {
  UV_NO_SYNC=1 bash scripts/hooks/pylint.sh
}

check_tests() {
  # No retries: a red check means a real failure or a flaky test, never a pass by luck.
  # Tests of outside services and of the organisation's real files run only at night, even
  # when PACHA_PRIVATE_DATA is set, because the strategy keeps both out of these checks (D-1119).
  # The benchmarks run alone after the other checks, so this run skips them. A test marked
  # nightly belongs to the nightly run only, as the strategy places its budget there (D-1119).
  # A test marked installer needs the packed core, which only scripts/installer.sh builds.
  # The log lists the 30 slowest phases of setup, call and teardown, so a slow test shows.
  # A test needs one thread, yet the libraries below started one per core, and a test worker
  # held a median of 97 threads on 48 cores of affinity on 27 November 2026 (D-1119).
  # OpenBLAS behind NumPy, OpenMP behind PyTorch and rayon behind the media digests read their
  # limit here, and the plugin tests.support.one_thread limits ONNX Runtime, DuckDB and x265;
  # the benchmarks and the nightly test runs keep each default. pytest-benchmark runs six git
  # commands as each worker starts, and git's reading of its configuration in the home folder
  # took 30 to 75 s on the node. The tests give git their own identity and need no such file.
  OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 RAYON_NUM_THREADS=1 GIT_CONFIG_GLOBAL=/dev/null \
    run pytest -n "$JOBS" --dist worksteal \
    -m "not network and not private_data and not nightly and not installer" \
    --benchmark-skip --durations=30 \
    -p tests.support.one_thread \
    -p no:cacheprovider \
    --cov --cov-branch --cov-report=term --cov-report="json:$OUT/coverage.json" \
    --alluredir="$OUT/allure-results" || return 1
  run python -m tools.coverage_floors "$OUT/coverage.json" | tee "$OUT/coverage-floors.txt"
}

# The files that decide the verdicts of pip-audit and pip-licenses: the lock file and the
# project file, which uv export reads, the lists of licences, and this script, which holds both
# checks. Every change of pyproject.toml counts, because its tables hold the dependency lists
# beside the tools' settings.
PYTHON_DEPENDENCY_INPUTS=(uv.lock pyproject.toml scripts/lib/licences.sh scripts/check.sh)
# pip-licenses also reads the licence of the Rust loops' package, which rust/pyproject.toml
# declares and uv rebuilds whenever that file changes. pip-audit leaves the loops out, as
# python_audit says, so a branch that changes only that file runs pip-licenses alone.
PYTHON_LICENCE_INPUTS=("${PYTHON_DEPENDENCY_INPUTS[@]}" rust/pyproject.toml)

# pip-audit also reads the exceptions that the coordinator's ruling of 22 December 2026 allows
# (D-1114), the filter that judges them, the module that reads their entries, and the script
# that holds python_audit.
PYTHON_AUDIT_INPUTS=(
  "${PYTHON_DEPENDENCY_INPUTS[@]}" audit-exceptions.json tools/pip_audit_exceptions.py
  tools/npm_audit_exceptions.py scripts/lib/advisories.sh
)

check_audit() {
  if skip_when_unchanged "${PYTHON_AUDIT_INPUTS[@]}"; then
    run python -m tools.pip_audit_exceptions --record audit-exceptions.json
    return
  fi
  python_audit "$OUT"
}

# Reads the licence file of a package of UNNAMED_LICENCES, which scripts/lib/licences.sh lists.
READ_LICENCE="import importlib.metadata as m, sys
print(m.distribution(sys.argv[1]).read_text('licenses/LICENSE') or '')"

check_licences() {
  local shipped index
  if skip_when_unchanged "${PYTHON_LICENCE_INPUTS[@]}"; then
    return 0
  fi
  # The shipped packages are the core's and those of the training pack, which a computer that
  # trains downloads (S5 of D-1061).
  shipped=$(uv export --frozen --no-default-groups --group training --format requirements-txt \
    --no-emit-project --no-hashes --quiet | sed -n 's/^\([A-Za-z0-9._-]*\)==.*/\1/p' |
    grep -vxF "${UNNAMED_LICENCES[@]/#/-e}" "${LGPL_PACKAGES[@]/#/-e}" "${CHOICE_PACKAGES[@]/#/-e}")
  # grep reads the whole text here. With -q it would stop at the first match, Python could lose its
  # pipe while it still writes, and pipefail would then fail the check of a good licence.
  for index in "${!UNNAMED_LICENCES[@]}"; do
    run python -c "$READ_LICENCE" "${UNNAMED_LICENCES[$index]}" |
      grep -F "${UNNAMED_TEXTS[$index]}" >/dev/null ||
      { echo "${UNNAMED_LICENCES[$index]}: its licence file lacks the expected text"; return 1; }
  done
  # shellcheck disable=SC2086 # the list must split into one argument per package.
  run pip-licenses --from=mixed --allow-only="$(joined "${SHIPPED_LICENCES[@]}")" \
    --packages $shipped || return 1
  run pip-licenses --from=mixed --allow-only="$LGPL_LICENCE" --packages "${LGPL_PACKAGES[@]}" ||
    return 1
  # text-unidecode offers the Artistic License or the GPL, and PACHA takes the Artistic License,
  # so only its own three names pass here (TC-2; the planner's decision of 3 December 2026).
  run pip-licenses --from=mixed --allow-only="$(joined "${CHOICE_LICENCES[@]}")" \
    --packages "${CHOICE_PACKAGES[@]}" || return 1
  run pip-licenses --from=mixed --allow-only="$(joined "${TOOL_LICENCES[@]}")" \
    --ignore-packages "${UNNAMED_LICENCES[@]}" "${CHOICE_PACKAGES[@]}"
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
# as cargo test builds it. The fuzz targets compile on the stable toolchain too. clippy, cargo
# test and the clippy hooks, when the check «pre-commit» tries every hook, build in the folder that
# take_rust_target chose below: the run's slot of the lasting cache «rust-target», or rust/target.
# This check covers both clippy hooks. The fuzz crate has no feature, so the hook with every feature
# would build nothing more of it, and a test fails once it gains one.
check_clippy() {
  echo "cargo builds in $RUST_TARGET"
  export CARGO_TARGET_DIR=$RUST_TARGET
  cargo clippy --manifest-path "$RUST" --all-targets --all-features -- -D warnings || return 1
  cargo clippy --manifest-path "$RUST" --all-targets -- -D warnings || return 1
  cargo clippy --manifest-path "$FUZZ" --all-targets -- -D warnings
}

# The files that decide the verdict of cargo-deny: the Cargo files and the deny.toml of both
# crates, the script that pins the version of cargo-deny, the one that holds its queue and its
# retries, and this script, which holds the check.
RUST_DEPENDENCY_INPUTS=(
  rust/Cargo.toml rust/Cargo.lock rust/deny.toml
  rust/fuzz/Cargo.toml rust/fuzz/Cargo.lock rust/fuzz/deny.toml
  scripts/install-rust-tools.sh scripts/lib/advisories.sh scripts/check.sh
)

# cargo-deny reads the crate of the loops and the fuzz crate, each with the deny.toml beside
# its manifest (D-1047). The fuzz crate never ships, but its own crates, such as
# libfuzzer-sys, build on the node. A branch that changes none of the inputs skips the check, so a
# newly published flaw or a yanked version never holds the merge of such a branch. The step
# rust-audit of scripts/nightly.sh runs the same check on both crates every night, so the flaw still
# shows (D-1114). The skip comes first, so a skipped check waits for no turn. Each call waits for
# its own turn in the queue of scripts/lib/advisories.sh, because every check run on the node shares
# cargo-deny's advisory database. Within its turn, a call whose download of that database fails
# runs again. A failed audit of the loops ends the check before the fuzz crate's turn.
check_cargo_deny() {
  if skip_when_unchanged "${RUST_DEPENDENCY_INPUTS[@]}"; then
    return 0
  fi
  in_advisory_queue with_fetch_retries cargo deny --manifest-path "$RUST" check || return 1
  in_advisory_queue with_fetch_retries cargo deny --manifest-path "$FUZZ" check
}

# proptest draws 256 cases per property here and 4,096 in the nightly run (D-1119).
check_cargo_test() {
  echo "cargo builds in $RUST_TARGET"
  PROPTEST_CASES=256 CARGO_TARGET_DIR=$RUST_TARGET cargo test --manifest-path "$RUST" -- \
    --test-threads=4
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
# When the check «pre-commit» tries every hook, its hook «mypy» can open those files at the same
# time. stubtest once failed there with «database is locked», when the check «mypy» still used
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
# history, which anyone can read now that the repository is public (C22 of D-1066, ADR-0044).
# --redact keeps a found secret out of the log.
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

# The check holds the lines of docs/ that the branch writes, and the pull request's body, to the
# writing rules that a script decides (D-1105, D-1112, D-1117). Each decision links to its
# heading, and the body carries no emoji and no attribution footer. The check reads only the
# lines that the branch wrote since its base. The pages held 238 table cells of more than two
# sentences and 567 lists and tables without a colon before them when the check began. This pull
# request did not write them. The check needs a base like the check «pre-commit» and fails
# without one. The body comes from scripts/lib/pull_request.sh. A branch that no pull request
# carries yet has no body, so the check reads docs/ alone. A failure of gh fails the check.
check_docs_rules() {
  local base status=0 body="$OUT/pull-request-body.md" options=()
  base=$(run_base) || {
    echo "$base"
    return 1
  }
  pull_request_body >"$body" || status=$?
  case $status in
    0) options=(--body "$body") ;;
    1) echo "no pull request carries this commit, so only docs/ is read" ;;
    *) return 1 ;;
  esac
  run python -m tools.docs_rules --since "$base" ${options[@]+"${options[@]}"} docs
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

# Lists the scenarios, passing, failing or pending, of the use cases that the branch's commit
# messages or its pull request's body name, so that a coder and both reviewers see a missing flow
# before the review (D-1047, D-1119). The scenario list informs and fails nothing; the check
# fails only when pytest stops before it reports.
#
# The check reads the messages of the commits since main, then the body of the branch's pull
# request. The program checks a detached worktree, where «gh pr view» cannot tell the branch. The
# check therefore asks GitHub for the open pull request that holds the branch's last commit that
# is no merge. The program's own merge of main into the branch exists only on the node, so GitHub
# knows no such commit. Before the pull request exists, the search exits with status 0 and prints
# nothing. Where gh is absent, offline or not signed in, it fails, and its error stays unseen.
# In both cases the text holds the commit messages alone. The status of gh decides nothing,
# since the tool's status is the check's.
#
# The check takes half the workers of the check tests, rounded up, and the same thread limits,
# so that it adds little to the load that the strategy gives each run (D-1119).
check_flow_coverage() {
  local text="$OUT/flow-coverage-text.txt" base range=HEAD commit
  : >"$text"
  if base=$(branch_base 2>/dev/null); then
    range="$base..HEAD"
    git log --format=%B "$range" >>"$text"
  fi
  commit=$(git rev-list --no-merges --max-count=1 "$range")
  if [ -n "$commit" ]; then
    GH_PROMPT_DISABLED=1 timeout 30 gh pr list --state open --search "$commit" --json body \
      --jq '.[0].body // empty' >>"$text" 2>/dev/null
  fi
  PYTEST_ADDOPTS="-p tests.support.one_thread" \
    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 RAYON_NUM_THREADS=1 \
    run python -m tools.flow_coverage --jobs "$(((JOBS + 1) / 2))" --named-in "$text"
}

# The files that decide the verdict of commitlint-packages: commitlint's package file and lock
# file, those of the window, which pin the licence checker, scripts/lib/window.sh, which holds the
# licence list for tools, scripts/lib/advisories.sh, which holds the audit, and this script.
COMMITLINT_DEPENDENCY_INPUTS=(
  tools/commitlint/package.json tools/commitlint/package-lock.json
  window/package.json window/package-lock.json
  scripts/lib/window.sh scripts/lib/advisories.sh scripts/check.sh
)

# commitlint's package never ships, so its locked packages meet the window's rules for tools:
# npm audit fails on a known flaw of high or critical severity, and license-checker-rseidelsohn
# fails on a licence outside the window's list for tools (D-1119, TC-2). The licence checker
# runs from the window's packages, because commitlint's package holds commitlint alone. On 30
# December 2026, one new flaw of js-yaml in this package failed eleven checks of the merge queue,
# although none of the branches had brought it. A branch that changes none of the inputs therefore
# skips the check, and the step commitlint-audit of scripts/nightly.sh runs the same audit every
# night (D-1114).
check_commitlint_packages() {
  if skip_when_unchanged "${COMMITLINT_DEPENDENCY_INPUTS[@]}"; then
    return 0
  fi
  commitlint_audit || return 1
  local IFS=';'
  (
    cd "$WINDOW" &&
      npx --no-install license-checker-rseidelsohn --start "../$COMMITLINT" \
        --excludePrivatePackages --onlyAllow "${WINDOW_TOOL_LICENCES[*]}" --summary
  )
}

# Each hook that a check of this run covers, followed by that check, which reads at least the files
# that the hook would read, by the same rules. The check «pre-commit» leaves these hooks out, since
# they would run their tools a second time: in seven checks of the merge queue on 24 December 2026
# it took 460 to 1,241 s (D-1114). The checks «cargo-deny» and «window-tests» may skip, yet only on
# a branch that changes no file that their hooks read. tests/unit/architecture/test_covered_hooks.py
# holds a row for each pair and fails when the hook or its check changes, so a person then judges
# the pair again.
# gitleaks has no pair, because that hook alone reads the text that git has staged.
COVERED_HOOKS=(
  "ruff-lint ruff-lint"
  "ruff-format ruff-format"
  "mypy mypy"
  "pylint pylint"
  "bandit bandit"
  "import-linter import-linter"
  "prettier window-prettier"
  "eslint window-eslint"
  "tsc window-types"
  "vitest window-tests"
  "rustfmt rust-format"
  "clippy clippy"
  "clippy-default-features clippy"
  "cargo-deny cargo-deny"
  "vale vale"
  "markdownlint markdownlint"
  "actionlint actionlint"
  "forbidden-paths forbidden-paths"
  "names names"
  "silenced-checks silenced-checks"
  "scenario-flows scenario-flows"
)

# The files that start the hooks: their settings, the scripts that they call, and the helper that
# starts eight of them in the folder of their project. A change of one can break a hook whose check
# still passes, so the check «pre-commit» then tries every hook.
HOOK_STARTERS=(.pre-commit-config.yaml scripts/hooks tools/run_in_project.py)

# The check leaves out the hooks of COVERED_HOOKS and hands every other hook each tracked file that
# differs on disk from the base of scripts/lib/base.sh: on a branch, what the branch changed since
# main; on main, the files of the last merge. A commit likewise hands its hooks only the files it
# changes. A hook without a pair, such as one that a person adds, thus never drops out by itself.
# The script sets SKIP, in which pre-commit reads the hooks to leave out, so a value from the
# environment leaves no hook out (D-1114).
#
# When a file of HOOK_STARTERS differs on disk from the base, committed or not and a deleted one
# included, the check tries every hook on every tracked file, as try_every_hook of
# scripts/lib/hooks.sh says. The check does the same when git cannot compare the files, so a doubt
# never leaves a hook out. That try builds Rust code in the run's slot of the lasting cache.
#
# pre-commit 4.7.0 stashes the changes that are not staged unless it runs with --files or
# --all-files: it saves them as a patch and checks out the index until its hooks end. With
# --from-ref and --to-ref it would therefore hide those changes from the checks that run beside
# it. With --files, it hands the list to its hooks as given and drops a name that is not on
# disk. Given no name, it would read only the staged files and stash the rest, so a run that
# changed no file runs the hooks with --all-files instead: they then read every tracked file, and a
# wrong base never passes without a hook. The 2,397 paths of the repository took 127 KB on
# 27 November 2026, against Linux's 2 MB for one command.
#
# scripts/lib/hooks.sh gives the reasons of PRE_COMMIT_NO_CONCURRENCY and UV_NO_SYNC. The hooks of
# commit messages and of pushes run at their own stages, which the checks «names» and «commitlint»
# cover here.
check_pre_commit() {
  local base files selection pair hook check left_out='' list="$OUT/hook-files" compared=0
  base=$(run_base) || {
    echo "$base"
    return 1
  }
  export CARGO_TARGET_DIR=$RUST_TARGET
  # git diff --quiet exits with 1 on a difference and with 128 on an error.
  git diff --quiet --no-renames --no-ext-diff "$base" -- "${HOOK_STARTERS[@]}" || compared=$?
  if [ "$compared" -ne 0 ]; then
    if [ "$compared" -eq 1 ]; then
      echo "a file that starts the hooks changed since $base"
    else
      echo "git could not compare the files that start the hooks with $base"
    fi
    echo "every hook reads every tracked file"
    try_every_hook
    return
  fi
  for pair in "${COVERED_HOOKS[@]}"; do
    read -r hook check <<<"$pair"
    echo "the hook $hook is left out, since the check $check covers it"
    left_out+=${left_out:+,}$hook
  done
  changed_files "$base" >"$list" || return 1
  mapfile -d '' -t files <"$list"
  if [ "${#files[@]}" -eq 0 ]; then
    echo "no file changed since $base, so the other hooks read every tracked file"
    selection=(--all-files)
  else
    echo "the other hooks read the ${#files[@]} files changed since $base"
    selection=(--files "${files[@]}")
  fi
  SKIP=$left_out PRE_COMMIT_NO_CONCURRENCY=1 UV_NO_SYNC=1 \
    run pre-commit run --color never "${selection[@]}"
}

# The files that decide the verdicts of npm-audit and npm-licences: the window's lock file and
# package file, the exceptions file with its filter and the two modules that the filter imports,
# scripts/lib/window.sh, which holds both checks, and this script, which starts them.
WINDOW_DEPENDENCY_INPUTS=(
  window/package-lock.json window/package.json window/audit-exceptions.json
  tools/npm_audit_exceptions.py tools/npm_lock.py tools/npm_registry.py scripts/lib/window.sh
  scripts/check.sh
)

# A skipped audit still prints the dated record of the exceptions, which the coding rules ask
# every run to print (CODING_RULES §2).
check_npm_audit() {
  if skip_when_unchanged "${WINDOW_DEPENDENCY_INPUTS[@]}"; then
    run python -m tools.npm_audit_exceptions --record "$WINDOW/audit-exceptions.json"
    return
  fi
  window_audit "$OUT"
}

check_npm_licences() {
  if skip_when_unchanged "${WINDOW_DEPENDENCY_INPUTS[@]}"; then
    return 0
  fi
  window_licences
}

# The files that decide the verdict of window-tests: the folder of the window, the modules of the
# core whose strings its tests match word for word, and the scripts that hold the step and its
# queue. A test of the window that reads another file outside window/ needs a line here and writes
# the path whole, in one quoted text. tests/unit/architecture/test_window_test_inputs.py then fails
# until the line stands, yet that file can miss a path joined from parts.
WINDOW_TEST_INPUTS=(
  window
  src/pacha/desktop_shell/changes.py
  src/pacha/shared_kernel/enumerations.py
  src/pacha/synchronisation/act_check.py
  src/pacha/synchronisation/arrival_check.py
  src/pacha/synchronisation/coordinator_days.py
  src/pacha/synchronisation/file_findings.py
  scripts/check.sh
  scripts/lib/window.sh
  scripts/lib/browsers.sh
)

# An own run and the check of a pull request skip the window's tests when the branch changes none
# of their inputs, since the tests could then only repeat main's verdict or fail by chance. On 1
# January 2027, the own runs of three branches that changed no file of window/ waited 13, 20 and 30
# minutes for the browsers, and each then ran 8,514 tests for about 10 minutes. The arbiter ruled
# the skip that day (D-1114). Every other run of the program runs the tests whole, so they still
# gate each merge. The kind of run is asked first, because skip_when_unchanged would take the
# merge queue's candidate, a commit that origin/main does not hold yet, for a branch.
check_window_tests() {
  if ! run_of_the_program || [ "${PACHA_CHECK_KIND:-}" = pr ]; then
    if skip_when_unchanged "${WINDOW_TEST_INPUTS[@]}"; then
      return 0
    fi
  fi
  in_browser_queue window_tests "$OUT"
}

# Take a slot of the lasting Rust build folder and set RUST_TARGET to it, or to rust/target when no
# slot serves the run. cargo counts a crate of this repository as built when none of its files is
# newer than the folder's last build, whichever worktree made that build, and the names of its
# artefacts leave out the worktree's path. A slot that another worktree filled could therefore
# hand clippy and cargo test that worktree's crate. The run therefore removes the crates of both
# workspaces, the loops and the fuzz crate, from its slot before the first build, so cargo builds
# them from this worktree's files and reuses only the registry's crates, whose content each
# version fixes (D-1119). When cargo cannot clean the slot, the run lets go of it.
take_rust_target() {
  take_cache_slot rust-target RUST_TARGET "$PWD/rust/target"
  if [ -z "$CACHE_LOCK" ]; then
    return 0
  fi
  if cargo clean --workspace --manifest-path "$RUST" --target-dir "$RUST_TARGET" &&
    cargo clean --workspace --manifest-path "$FUZZ" --target-dir "$RUST_TARGET"; then
    echo "cargo builds this repository's crates anew in $RUST_TARGET"
    return 0
  fi
  let_go_of_cache_slot
  RUST_TARGET=$PWD/rust/target
  echo "cargo could not clean the slot, so the Rust checks build in $RUST_TARGET"
}

# From here on, each check inherits the CPUs that this move leaves to the checks beside the
# journeys. The installs above end before it, since the tool that chooses the CPUs runs in the
# environment that they build.
if ! set_journey_cores_aside; then
  echo "PACHA_JOURNEY_CORES is «${PACHA_JOURNEY_CORES:-}», and the run could not set those cores" \
    "aside, so it stops before its first check."
  exit 1
fi

# The three checks that build the Rust crate start while the run holds its slot of the lasting
# Rust build folder, and each keeps the lock that it inherits until it ends. The check «pre-commit»
# builds the crate only when it tries every hook, yet a run cannot tell that before it starts the
# check. The run then lets go of its own descriptor before any other check starts, so no other
# check, nor a process that one leaves behind, keeps the slot from the next run.
take_rust_target >"$OUT/rust-target.log" 2>&1
start clippy check_clippy
start cargo-test check_cargo_test
start pre-commit check_pre_commit
let_go_of_cache_slot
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
start cargo-deny check_cargo_deny
start cargo-mutants check_rust_mutants
start stubtest check_stubtest
start window-types window_types
start window-eslint window_lint
start window-prettier window_format
start window-generated window_generated
start window-texts window_texts
start window-tests check_window_tests
start storybook window_storybook "$OUT"
STORYBOOK=$!
start npm-audit check_npm_audit
start npm-licences check_npm_licences
start vale check_vale
start gitleaks check_gitleaks
start forbidden-paths check_forbidden_paths
start names check_names
start silenced-checks check_silenced
start docs-rules check_docs_rules
start scenario-flows run python -m tools.scenario_flows --all
start flow-coverage check_flow_coverage
start commitlint check_commitlint
start commitlint-packages check_commitlint_packages

# Each journey has 30 s of wall time, Electron's start included. Where the other checks use the same
# cores, Electron waits for them and the journeys measure the load instead of the window: two
# journeys on main ran out of their 30 s that way on 13 November 2026, while the same five passed
# in 3.5 s alone (D-1119). The journeys therefore start after every other check, and other runs on
# the node drive browsers too, so they also wait for their turn in the browser queue. The limit
# stays at 30 s, except in the spec files that name a longer one with its reason, such as
# smoke.spec.ts, and no journey retries.
#
# On the evening of 24 December 2026, the journeys added 489 to 682 s to each merge queue's check
# that way. Journeys with cores of their own therefore wait for the check «storybook» alone, whose
# build the design-system journeys open. They also take no turn in the browser queue, where they
# would wait 6 to 8 minutes for window-tests of their own run. The arbiter ruled this order that day
# under D-1114.
#
# On 15 December 2026 the journeys ran about 14 minutes in each turn, while other runs waited
# up to 48 minutes for theirs. The program therefore runs the check of a pull request with
# PACHA_CHECK_KIND=pr, and that check runs only the spec files that tools/journey_scope.py
# chooses from the files changed since the branch left main; the log gives each spec's choice
# and reason. A change that reaches no spec takes no turn and ends «skipped». The other runs of
# the program, the checks of main, the merge queue's check and the nightly run, run every journey,
# so the whole set still gates each merge (D-1119).
#
# An own run chooses its journeys from its own change too, since the strategy scopes an agent's
# run to what it touched and the merge queue's check still runs every journey before each merge.
# On 16 December 2026 about six coding sessions started an hour. At the turns measured in the
# merge queue's checks, 49 to 97 s for window-tests and 178 to 361 s for the journeys, their own
# runs asked the queue for roughly 23 to 46 minutes of each hour. The arbiter ruled this choice on
# 17 December 2026 under D-1114. An own run that changed nothing runs every journey, as a check of
# main does, so a person can still run the whole set on main.
check_journeys() {
  local chosen="$OUT/journeys.chosen" specs=()
  if [ -n "$JOURNEY_CPUS" ]; then
    move_to_journey_cores || return 1
    # The assignment stays in this check's subshell, so window-tests still takes its turn.
    STEP_HAS_OWN_CORES=yes
  fi
  if choose_journeys "$chosen"; then
    mapfile -t specs <"$chosen"
    if [ "${#specs[@]}" -eq 0 ]; then
      echo "the change reaches no journey" >"$OUT/$CHECK_NAME.skipped"
      return 0
    fi
  fi
  in_browser_queue window_journeys "$OUT" 0 ${specs[@]+"${specs[@]}"}
}

# Write the spec files that the run chooses into the file that the argument names, one per line,
# and succeed. The check of a pull request measures its change from run_base, and an own run from
# branch_point, so that before its first commit it reads only its uncommitted and untracked files,
# never main's last merge. Fail, with the reason, when every journey must run: in another run of
# the program, in an own run that changed nothing, or when the base or the choice fails, since a
# doubt never skips a journey.
choose_journeys() {
  local base
  if ! run_of_the_program; then
    base=$(branch_point) || {
      echo "$base, so every journey runs"
      return 1
    }
    if ! differs_on_disk "$base"; then
      echo "the own run changed no file since $base, so every journey runs"
      return 1
    fi
  elif [ "${PACHA_CHECK_KIND:-}" != pr ]; then
    echo "PACHA_CHECK_KIND is not «pr» in a run of the program, so every journey runs"
    return 1
  elif ! base=$(run_base); then
    echo "$base, so every journey runs"
    return 1
  fi
  if ! run python -m tools.journey_scope --base "$base" --chosen "$1"; then
    echo "the choice of journeys failed, so every journey runs"
    return 1
  fi
}
if [ -n "$JOURNEY_CPUS" ]; then
  wait "$STORYBOOK"
else
  wait
fi
start journeys check_journeys
wait

# The benchmarks run alone and pinned to four cores, because pytest-benchmark switches
# itself off under pytest-xdist and other work would distort its timings (D-1119). The pin
# takes one hardware thread on each of four physical cores: four threads on four cores
# approach the four cores of TC-4's reference laptop, while two threads of one core share its
# execution units. tools/benchmark_cores.py holds the rule, which the nightly run follows too,
# and pins nothing where the process may use fewer than 16 CPUs or eight physical cores. When
# the rule fails, the check fails before its first benchmark.
check_benchmarks() {
  local pin=()
  pin_for benchmarks pin || return 1
  ${pin[@]+"${pin[@]}"} uv run --no-sync pytest -p no:xdist -p no:cacheprovider \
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

# The check flow-coverage writes its scenario list to its log, and the summary below gives one
# line to each check, so the scenario list prints here, above the summary, which stays the last
# lines of the output (D-1119).
print_flow_coverage() {
  echo
  echo "Scenarios of the use cases that the branch names; the scenario list fails nothing:"
  cat "$OUT/flow-coverage.log"
}

# Print one line per check, with the reason of each skip, then the last lines of the log of each
# check that failed or wrote no status, and fail when any did. A skipped check fails nothing.
# Each check's status starts as «missing», so a check that died before it wrote its status
# file fails the run; read would otherwise keep the verdict of the check before.
summarise_checks() {
  local name status seconds reason failed=()
  echo
  echo "PACHA checks, $JOBS test workers:"
  for name in "${CHECKS[@]}"; do
    status=missing
    seconds=-
    reason=
    read -r status seconds reason <"$OUT/$name.status"
    printf '  %-19s %-7s %4ss%s\n' "$name" "$status" "$seconds" "${reason:+  $reason}"
    case $status in
      passed | skipped) ;;
      *) failed+=("$name") ;;
    esac
  done
  for name in ${failed[@]+"${failed[@]}"}; do
    echo
    echo "--- $name: last 40 lines of $OUT/$name.log"
    tail -n 40 "$OUT/$name.log"
  done
  [ "${#failed[@]}" -eq 0 ]
}

print_flow_coverage

if ! summarise_checks; then
  echo
  echo "Some checks failed."
  exit 1
fi

sed 's/^/  coverage of /' "$OUT/coverage-floors.txt"
echo "  $REPORT"
echo "Every check passed."
