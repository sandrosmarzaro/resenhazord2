#!/usr/bin/env bash
# One CodeRabbit review for up to three local branches, before any of them is pushed.
# Usage: uv run task review <branch> [<branch> <branch>]
set -euo pipefail

BASE=origin/develop
MAX_BRANCHES=3 # the PRs one review covers, as docs/git-flow.md says
MAX_FILES=150  # CodeRabbit's free plan

if (($# < 1 || $# > MAX_BRANCHES)); then
  echo "Usage: uv run task review <branch> [...], up to ${MAX_BRANCHES} branches" >&2
  exit 2
fi

git fetch --quiet origin develop
CHECKOUT=$(mktemp -d)
trap 'git worktree remove --force "$CHECKOUT"' EXIT
git worktree add --quiet --detach "$CHECKOUT" "$BASE"

for BRANCH in "$@"; do
  if ! git -C "$CHECKOUT" merge --quiet --no-edit "$BRANCH"; then
    echo "${BRANCH} does not merge into the batch. If it conflicts, stack it or review it apart." >&2
    exit 1
  fi
done

FILES=$(git -C "$CHECKOUT" diff --name-only "$BASE"...HEAD | wc -l)
echo "Reviewing ${FILES} files from: $*"
if ((FILES == 0 || FILES > MAX_FILES)); then
  echo "A review takes 1 to ${MAX_FILES} files. Change the batch." >&2
  exit 1
fi

cd "$CHECKOUT"
coderabbit review --agent --committed --base "$BASE"
