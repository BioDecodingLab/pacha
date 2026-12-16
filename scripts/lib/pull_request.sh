#!/usr/bin/env bash
# The body of the pull request that a check run belongs to, which the check «docs-rules» reads
# before a reviewer does (D-1112, D-1117). Two sources give it, in this order:
#
# 1. PACHA_PR_BODY_FILE names a file that holds the body. The program sets it where it knows
#    the pull request, and an agent sets it to check a body before it opens the pull request.
# 2. gh asks GitHub for the open pull request whose branch is the current one, then for the
#    open pull request whose head commit is HEAD, since the program checks a detached commit.
#    GitHub's search by commit lists every pull request that holds the commit, a stacked
#    branch's among them, so the filter keeps only the one whose head is HEAD.
#
# A run that no pull request carries has no body, which is no fault: an agent runs the checks
# before it opens its pull request.

# Print the body and succeed, or print nothing and fail with 1 when no pull request carries
# this commit, with 2 when PACHA_PR_BODY_FILE names no file, or with 3 when gh fails to list the
# pull requests. A mistake in that setting and a failure of the network or of the sign-in must
# never read as «no pull request», so each fails apart. The first call to gh fails whenever the
# branch has no pull request, so its status says nothing; the second succeeds with an empty
# list when none matches. Each call to gh stops after 30 seconds, and a computer without
# timeout, such as a Mac, calls gh without a limit.
pull_request_body() {
  local body head limit=()
  if [ -n "${PACHA_PR_BODY_FILE:-}" ]; then
    if [ ! -f "$PACHA_PR_BODY_FILE" ]; then
      echo "PACHA_PR_BODY_FILE names no file: $PACHA_PR_BODY_FILE" >&2
      return 2
    fi
    cat -- "$PACHA_PR_BODY_FILE"
    return
  fi
  if command -v timeout >/dev/null 2>&1; then
    limit=(timeout 30)
  fi
  body=$(${limit[@]+"${limit[@]}"} gh pr view --json body --jq .body 2>/dev/null)
  if [ -z "$body" ]; then
    head=$(git rev-parse HEAD)
    # The commit's hash holds hexadecimal digits only, so it stands inside the filter's quotes.
    if ! body=$(${limit[@]+"${limit[@]}"} gh pr list --state open --search "$head" \
      --json body,headRefOid \
      --jq "map(select(.headRefOid == \"$head\")) | .[0].body // empty"); then
      echo "gh could not list the open pull requests, so the body goes unchecked" >&2
      return 3
    fi
  fi
  [ -n "$body" ] || return 1
  printf '%s\n' "$body"
}
