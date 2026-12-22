#!/bin/bash
# Pregame snapshot probe: python/nhl_raw_03_pregame_snapshot.py, one probe per run.
#
# Scheduled by sdv-orch (Prefect), not cron: the nhl-pregame flow's two deployments, UTC,
# October to June (the stage writes nothing on a date without NHL games):
#
#   nhl-pregame/nhl-pregame-probe    */30 11-23,0-2 * 10-12,1-6 *   one probe, no commit
#   nhl-pregame/nhl-pregame-commit   0 3 * 10-12,1-6 *              COMMIT=1: probe, then commit
#
# The day's file is committed once a day, not per probe, so the probes never race each other
# or the daily scrape on a push. Both runs hold the repo-writer slot daily-nhl's scrape holds;
# a probe that waits more than 25 min for it skips, the commit run waits (a skipped commit
# would leave the day uncommitted).
#
#   bash scripts/nhl_pregame_snapshot.sh               # one probe of today's ET game date
#   COMMIT=1 bash scripts/nhl_pregame_snapshot.sh      # probe, then commit + push nhl/pregame
#
# Watch scheduled runs: journalctl -u sdv-orch-flows -f | grep -i pregame

set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1

# the systemd unit's PATH has no ~/.local/bin, where uv lives on the droplet
UV="${UV:-$(command -v uv || echo /root/.local/bin/uv)}"
export PYTHONUNBUFFERED=1 PYTHONIOENCODING=utf-8

# ESPN Site API refusing both of its hosts: sportsdataverse-py then tries the
# request through ProxyBonanza, then Decodo (SDV_PY_ESPN_PROXY, sdv-py #1517).
# Credentials come from ~/.Renviron at call time (Python never reads it); an
# already-exported value wins, and nothing is printed.
export SDV_PY_ESPN_PROXY="${SDV_PY_ESPN_PROXY:-1}"
RENV="${HOME:-/root}/.Renviron"
for v in PROXY_KEY PROXY_PKG DECODO_USER_NAME DECODO_PASSWORD; do
  if [ -z "${!v:-}" ] && [ -f "$RENV" ]; then
    export "$v=$(grep -E "^$v=" "$RENV" | head -1 | cut -d= -f2- | tr -d '"\r')"
  fi
done

"$UV" run --frozen python python/nhl_raw_03_pregame_snapshot.py "$@"
RC=$?

if [ "${COMMIT:-0}" = "1" ] || [ "$(date -u +%H)" = "03" ]; then
  # pathspec-limited throughout: this is a shared checkout, and nothing else may ride along
  git add -- nhl/pregame >/dev/null 2>&1 || true
  if [ "$(git rev-parse --abbrev-ref HEAD)" != "main" ]; then
    echo "::error ::checkout is not on main; not committing nhl/pregame"; RC=1
  else
    if git diff --cached --quiet -- nhl/pregame; then
      echo "nothing new to commit under nhl/pregame"
    else
      git commit -m "chore(pregame): NHL pregame snapshot $(TZ=America/New_York date +%Y-%m-%d)" -- nhl/pregame >/dev/null || RC=1
    fi
    # push whenever main is ahead of origin, so a commit an earlier run failed to push is retried
    git fetch --quiet origin main || true
    if [ "$(git rev-list --count origin/main..HEAD)" != "0" ]; then
      pushed=0
      for attempt in 1 2 3; do
        if git push origin HEAD:main >/dev/null 2>&1; then pushed=1; echo "pushed (attempt $attempt)"; break; fi
        echo "push rejected (attempt $attempt); syncing with origin"
        git fetch --quiet origin main || true
        git rebase --autostash --merge origin/main >/dev/null 2>&1 || { git rebase --abort >/dev/null 2>&1; break; }
      done
      [ "$pushed" = "1" ] || { echo "::error ::pregame commit did not reach origin"; RC=1; }
    fi
  fi
fi

echo "EXIT=$RC"
exit "$RC"
