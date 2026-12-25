#!/usr/bin/env bash
# The whole try of the hooks, which scripts/check.sh and scripts/nightly.sh share. Both scripts
# source the queues of scripts/lib/browsers.sh and scripts/lib/advisories.sh and define `run`, which
# starts a command in the project's environment.
#
# The check «pre-commit» of scripts/check.sh leaves out each hook that another check of its run
# covers. Such a run shows what the tools find and never whether the hooks themselves still start,
# which every commit needs. scripts/check.sh therefore tries every hook when the run changes a file
# that starts them, and scripts/nightly.sh tries them every night (D-1114).

# Run every hook of the stage «pre-commit» on every tracked file, and fail when one of them fails,
# after every hook ran.
#
# The hook vitest starts Chromium for the stories, so it runs after the other hooks, in the queue of
# the browsers. The hook cargo-deny runs last and alone, in the queue of the advisories, because
# every run on the node shares its advisory database; it runs again within its turn while its
# download of that database fails (D-1119). Each call sets SKIP, the variable in which pre-commit
# reads the ids of the hooks to leave out, so a value from the environment leaves no hook out.
#
# pre-commit splits each hook's files into groups of at least four and runs one group per core, 16
# on the node. A hook that checks a whole project, such as tsc or clippy, then repeats its check
# once per group: 14 runs of the window's typecheck at once. PRE_COMMIT_NO_CONCURRENCY runs one
# process per hook at a time, so each project's check runs once and the try stays within the cores
# that the test strategy gives its run (D-1119). Most hooks start their tool through `uv run`, which
# would sync the environment while other checks or steps read it; UV_NO_SYNC forbids that.
try_every_hook() {
  local status=0
  local -x PRE_COMMIT_NO_CONCURRENCY=1 UV_NO_SYNC=1
  SKIP=cargo-deny,vitest run pre-commit run --color never --all-files || status=1
  SKIP='' in_browser_queue run pre-commit run vitest --color never --all-files || status=1
  SKIP='' in_advisory_queue with_fetch_retries run pre-commit run cargo-deny --color never \
    --all-files || status=1
  return "$status"
}
