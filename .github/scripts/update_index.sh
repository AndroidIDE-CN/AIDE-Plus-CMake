#!/usr/bin/env bash
set -euo pipefail
# Re-fetch the moving main and regenerate from every published release on each attempt.
git config user.name 'github-actions[bot]'
git config user.email '41898282+github-actions[bot]@users.noreply.github.com'
for attempt in 1 2 3 4 5; do
  git fetch --quiet origin main
  git checkout --quiet -B main origin/main
  python3 -m packager index
  python3 -m packager check
  python3 -m packager failures
  git add index.json failed.json
  if git diff --cached --quiet; then exit 0; fi
  git commit -m 'chore: 更新 CMake 工具链索引与构建状态'
  if git push origin HEAD:main; then exit 0; fi
  sleep $((attempt * 5))
done
echo '更新工具链索引失败' >&2
exit 1
