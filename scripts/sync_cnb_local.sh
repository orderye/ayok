#!/bin/bash
export PATH="/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"
cd "$(dirname "$0")/.." || exit 1

git pull --rebase origin main || exit 1
python3 scripts/fetch_cnb_activity.py || exit 1

if git diff --quiet -- data/cnb-activity.json; then
  exit 0
fi

git add data/cnb-activity.json
git commit -m "chore: update CNB activity heatmap data" || exit 1
git push origin main
