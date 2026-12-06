#!/usr/bin/env bash
# Poll DVK every POLL_INTERVAL seconds for up to POLL_MINUTES minutes.
# Each time DVK publishes something new, commit docs/data.json + state/ and push,
# then ask GitHub Pages to rebuild so the page picks it up quickly.
set -u
cd "$(dirname "$0")/.."

INTERVAL=${POLL_INTERVAL:-30}
DEADLINE=$(( $(date +%s) + ${POLL_MINUTES:-340} * 60 ))

git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"

while [ "$(date +%s)" -lt "$DEADLINE" ]; do
  if [ "${FORCE:-}" != "1" ] && ! python3 scripts/build.py --check; then
    echo "Nothing to poll; stopping."
    exit 0
  fi

  python3 scripts/build.py
  rc=$?
  if [ "$rc" -eq 0 ]; then
    git add docs/data.json state/
    ts=$(python3 -c 'import json;d=json.load(open("docs/data.json"));print(" ".join(r["ts"][11:16] for r in d["refs"]))')
    if git commit -q -m "DVK podatki ob ${ts}"; then
      for attempt in 1 2 3; do
        git pull -q --rebase origin main && git push -q origin HEAD:main && break
        echo "push failed (attempt $attempt)"; sleep 5
      done
      if [ -n "${GH_TOKEN:-}" ] && [ -n "${GITHUB_REPOSITORY:-}" ]; then
        gh api -X POST "repos/${GITHUB_REPOSITORY}/pages/builds" >/dev/null 2>&1 || echo "pages build request failed (ok if Pages builds on push)"
      fi
    fi
  fi
  sleep "$INTERVAL"
done
echo "Time budget used up; the next scheduled run continues."
