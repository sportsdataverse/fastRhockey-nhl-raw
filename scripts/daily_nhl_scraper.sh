#!/bin/bash
# Scrape raw NHL game JSON and schedules
# Usage: bash scripts/daily_nhl_scraper.sh -s 2025 -e 2025


# Commit + push, surviving a remote that moved while the build was running.
#
# Pulling BEFORE staging can only abort: the build has just rewritten tracked
# parquet/csv/json, so `git pull` refuses with "Your local changes would be
# overwritten by merge". The old form then committed anyway, pushed into a
# non-fast-forward rejection, and swallowed it -- a GREEN job that published
# nothing (wehoop-wnba-data 32192069433/32192069566, hoopR-nba-data 32204419012).
#
# Stage and commit FIRST so the tree is clean, then reconcile. `rebase --merge`
# rather than `pull --rebase`: the default am backend base64-encodes every blob
# it replays, which crawls on these binary-asset repos.
sdv_commit_push() {
  local msg="$1"; shift
  # Rotate any tracked *.log over 50 MiB before staging: GitHub's pre-receive hook rejects a
  # push carrying a blob over 100 MiB, and every later push then carries it too (2026-09-30,
  # cfb_player_stats_logfile_2026.log at 105 MB). A no-op where the droplet helper is absent.
  [ -x "${SDV_ROTATE_LOGS:-/mnt/sdv_repos/bin/rotate_tracked_logs.sh}" ] && "${SDV_ROTATE_LOGS:-/mnt/sdv_repos/bin/rotate_tracked_logs.sh}" -- "$@"
  git add -- "$@" >/dev/null 2>&1 || true
  # Pathspec-limited diff and commit too, not just add: something else staged in this shared
  # checkout (a pregame commit that failed halfway) must not ride along in this commit.
  if git diff --cached --quiet -- "$@"; then
    echo "nothing to commit for: $msg"
    return 0
  fi
  git commit -m "$msg" -- "$@" >/dev/null || { echo "::warning ::commit failed: $msg"; return 1; }
  local attempt
  for attempt in 1 2 3; do
    if git push origin HEAD >/dev/null 2>&1; then
      echo "pushed: $msg (attempt $attempt)"
      return 0
    fi
    echo "push rejected (attempt $attempt); syncing with origin"
    git fetch --quiet origin main || true
    if ! git rebase --merge origin/main >/dev/null 2>&1; then
      git rebase --abort >/dev/null 2>&1 || true
      echo "::error ::cannot rebase onto origin/main for: $msg"
      return 1
    fi
  done
  echo "::error ::push still rejected after 3 attempts: $msg"
  return 1
}

while getopts s:e:r: flag
do
    case "${flag}" in
        s) START_YEAR=${OPTARG};;
        e) END_YEAR=${OPTARG};;
        r) RESCRAPE=${OPTARG};;
    esac
done

RESCRAPE=${RESCRAPE:-TRUE}
echo "Rescrape set to: $RESCRAPE"
mkdir -p logs

PY="${NHL_RAW_PYTHON:-}"
if [ -z "${PY}" ]; then
  for cand in .venv/Scripts/python.exe .venv/bin/python; do
    if [ -x "${cand}" ]; then PY="${cand}"; break; fi
  done
fi
if [ -z "${PY}" ]; then
  echo "FATAL: no venv python found (uv sync first, or set NHL_RAW_PYTHON)" >&2
  exit 1
fi
RESCRAPE_FLAG=""
[ "$RESCRAPE" != "TRUE" ] && RESCRAPE_FLAG="--no-rescrape"
for i in $(seq "${START_YEAR}" "${END_YEAR}")
do
    LOGFILE="logs/fastRhockey_nhl_raw_logfile_${i}.log"
    TMPLOG=$(mktemp "/tmp/fastRhockey_nhl_raw_logfile_${i}.XXXXXX.log")
    echo "=== Processing season $i ==="
    # Tee inside the block writes to /tmp (untracked) so the `git pull` calls
    # don't trip over their own log output being written to a tracked file.
    # The piped block runs in a subshell, so a variable set inside it is lost: its exit
    # codes travel out through $RCDIR instead (a scrape failure used to leave the job green).
    RCDIR=$(mktemp -d "/tmp/fastRhockey_nhl_raw_rc_${i}.XXXXXX")
    {
        git pull >> /dev/null
        git config --local user.email "action@github.com"
        git config --local user.name "Github Action"
        PYTHONPATH=python "${PY}" -m nhl_raw_01_scrape -s $i -e $i $RESCRAPE_FLAG
        echo $? > "$RCDIR/scrape"
        # Commit even when the scraper failed: every game it wrote is complete (one game, or
        # the master rebuild, failing does not void the others), and holding them back would
        # only delay good data. The run still exits non-zero below, so the failure is seen.
        # A crash after a season file is written but before the master rebuild commits a
        # master one run stale; the run goes red and the next run rebuilds it. A kill
        # mid-write cannot commit a truncated file: write_r_parquet writes a temp + rename.
        # nhl/pregame belongs to the pregame job (sdv-orch nhl-pregame-commit, 03:00 UTC), which
        # commits it on its own; the daily scrape never sweeps it into its commit.
        sdv_commit_push "NHL Raw Updated (Start: $i End: $i)" nhl ':!nhl/pregame' || echo 1 > "$RCDIR/push"
    } 2>&1 | tee "$TMPLOG"
    [ -s "$RCDIR/push" ] && PUSH_RC=1
    SEASON_RC=$(cat "$RCDIR/scrape" 2>/dev/null || echo 1)
    if [ "$SEASON_RC" != "0" ]; then
        # tee -a: the error line also lands in the tracked per-season log copied below
        echo "::error ::season $i: nhl_raw_01_scrape exited $SEASON_RC (data it wrote was still pushed)" | tee -a "$TMPLOG"
        SCRAPE_RC=1
    fi
    rm -rf "$RCDIR"

    # Block is finished and pushed; tee has closed $TMPLOG. Now copy the log
    # into its tracked location and commit/push it on its own.
    cp "$TMPLOG" "$LOGFILE"
    sdv_commit_push "NHL Raw log update (Start: $i End: $i)" $LOGFILE || PUSH_RC=1
    rm -f "$TMPLOG"
done

# A rejected push is a FAILED run, not a green one. Release assets upload on a
# separate path and can succeed while the repo mirror is left stale.
if [ "${PUSH_RC:-0}" != "0" ]; then
  echo "::error ::At least one commit failed to reach origin; the repo mirror is stale."
  exit 1
fi
# So is a failed scrape (a game, the schedule, or the master rebuild), checked after
# every season has had its turn and its data pushed.
if [ "${SCRAPE_RC:-0}" != "0" ]; then
  echo "::error ::At least one season's scrape failed; see the per-season log."
  exit 1
fi
