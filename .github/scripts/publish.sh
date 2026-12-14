#!/usr/bin/env bash
set -euo pipefail
if ! gh release view "$VERSION" --json isDraft >/dev/null 2>&1; then
  gh release create "$VERSION" --draft --target "$GITHUB_SHA" --title "CMake $VERSION" --notes-file "$NOTES"
fi
gh release upload "$VERSION" "$ASSET" --clobber
gh release edit "$VERSION" --draft=false --title "CMake $VERSION" --notes-file "$NOTES" --prerelease=false
