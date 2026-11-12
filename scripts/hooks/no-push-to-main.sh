#!/usr/bin/env bash
# Refuse a push to main. Every change reaches main through a pull request, which the checks
# and a reviewer pass first, and GitHub's free plan cannot enforce that rule on a private
# repository (C21 of D-1066, D-1084, D-1103). pre-commit names the branch that a push
# updates in PRE_COMMIT_REMOTE_BRANCH.

set -euo pipefail

if [ "${PRE_COMMIT_REMOTE_BRANCH:-}" = "refs/heads/main" ]; then
  echo "Push to your task's branch and open a pull request: main takes changes only through one."
  exit 1
fi
