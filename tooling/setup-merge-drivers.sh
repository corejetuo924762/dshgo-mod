#!/usr/bin/env bash
# Define the merge driver named in .gitattributes for the protected paths.
#
# Git has no built-in "ours": a merge=<name> attribute only does something when
# .git/config defines merge.<name>.driver, and .git/config does not travel with a
# clone. Run this once per checkout (and in the sync job) before merging upstream.
#
#   tooling/setup-merge-drivers.sh [--repo DIR]
#
# "true" ignores its arguments, exits 0 and leaves %A (our version) in place, so
# git records a clean merge that keeps the local file. The driver is silent on
# purpose: tooling/sync_upstream.py lists the upstream changes it overwrote.
set -euo pipefail

repo=.
if [ "$#" -ge 1 ] && [ "$1" = "--repo" ]; then
  shift
  if [ "$#" -eq 0 ]; then
    echo "setup-merge-drivers: --repo needs a directory" >&2
    exit 2
  fi
  repo=$1
fi

git -C "$repo" config merge.ours.name "keep local protected path (ADR 0001/0002)"
git -C "$repo" config merge.ours.driver true
