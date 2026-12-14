#!/usr/bin/env bash
set -euo pipefail
if gh release view "$VERSION" --json isDraft --jq .isDraft >/dev/null 2>&1; then
  gh release upload "$VERSION" "$ASSET" --clobber
  gh release edit "$VERSION" --title "CMake $VERSION" --notes-file "$NOTES" --prerelease=false
else
  gh release create "$VERSION" --draft --title "CMake $VERSION" --notes-file "$NOTES"
  gh release upload "$VERSION" "$ASSET" --clobber
  gh release edit "$VERSION" --draft=false --title "CMake $VERSION" --notes-file "$NOTES" --prerelease=false
fi
