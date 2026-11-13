#!/usr/bin/env bash
# Run Pylint on the core, the tools and the tests, as the pre-commit hook «pylint» and the
# pull-request checks do (D-1047).
#
# A test's name states its behaviour, and pytest hands each fixture in under its own name, so
# for the tests two messages would only repeat what the test already says: a missing function
# docstring and a fixture's name that matches an outer one.

set -euo pipefail

cd "$(dirname "$0")/../.."

uv run --frozen --quiet pylint src tools
PYTHONPATH=. uv run --frozen --quiet pylint --disable=missing-function-docstring,redefined-outer-name tests
