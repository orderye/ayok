#!/bin/bash
export PATH="/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"
cd "$(dirname "$0")/.." || exit 1

git pull --rebase origin main || exit 1
python3 scripts/fetch_github_contributions.py || exit 1

if git diff --quiet -- data/github-activity.json; then
  exit 0
fi

git add data/github-activity.json
git commit -m "chore: update GitHub contribution heatmap data" || exit 1
git push origin main
