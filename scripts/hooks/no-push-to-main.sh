#!/usr/bin/env bash
# Refuse a push to main. Every change reaches main through a pull request, which the checks
# and a reviewer pass first (C21 of D-1066, D-1084, D-1103). Since 1 December 2026 a ruleset
# on main refuses such a push on GitHub too; the hook stops it earlier, on the agent's machine,
# and says where to push instead, so ADR-0044 keeps it beside the rulesets. pre-commit names the
# branch that a push updates in PRE_COMMIT_REMOTE_BRANCH.

set -euo pipefail

if [ "${PRE_COMMIT_REMOTE_BRANCH:-}" = "refs/heads/main" ]; then
  echo "Push to your task's branch and open a pull request: main takes changes only through one."
  exit 1
fi
