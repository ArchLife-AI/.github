#!/usr/bin/env bash
set -euo pipefail

if [ "${GITHUB_REF:-}" != "refs/heads/main" ]; then
  printf 'Error: publishing is allowed only for refs/heads/main.\n' >&2
  exit 1
fi

if [ "${GITHUB_EVENT_NAME:-}" != "push" ]; then
  printf 'Error: publishing is allowed only for push events.\n' >&2
  exit 1
fi

if [ -z "${GITHUB_TOKEN:-}" ]; then
  printf 'Error: GITHUB_TOKEN is required.\n' >&2
  exit 1
fi

if [ -z "${GITHUB_REPOSITORY:-}" ]; then
  printf 'Error: GITHUB_REPOSITORY is required.\n' >&2
  exit 1
fi

REPORT_PATH="${1:-eval_report.json}"
if [ ! -f "$REPORT_PATH" ]; then
  printf 'Error: report file not found: %s\n' "$REPORT_PATH" >&2
  exit 1
fi

if ! printf '%s\n' "$GITHUB_REPOSITORY" |
  grep -Eq '^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$'; then
  printf 'Error: GITHUB_REPOSITORY must be owner/name.\n' >&2
  exit 1
fi

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
REPO_ROOT="$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)"
TEMP_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/eval-report.XXXXXX")"
WORKTREE="$TEMP_ROOT/worktree"
ASKPASS="$TEMP_ROOT/askpass.sh"

cleanup() {
  if [ -d "$WORKTREE" ]; then
    git -C "$REPO_ROOT" worktree remove --force "$WORKTREE" >/dev/null 2>&1 || true
  fi
  rm -f "$ASKPASS"
  rmdir "$TEMP_ROOT" 2>/dev/null || true
}
trap cleanup EXIT HUP INT TERM

cat > "$ASKPASS" <<'EOF'
#!/bin/sh
case "$1" in
  *Username*) printf '%s\n' 'x-access-token' ;;
  *) printf '%s\n' "$GITHUB_TOKEN" ;;
esac
EOF
chmod 700 "$ASKPASS"

export GIT_ASKPASS="$ASKPASS"
export GIT_TERMINAL_PROMPT=0
REMOTE_URL="https://github.com/${GITHUB_REPOSITORY}.git"

git -C "$REPO_ROOT" worktree add --detach "$WORKTREE" HEAD >/dev/null
if git -C "$REPO_ROOT" ls-remote --exit-code "$REMOTE_URL" refs/heads/eval-reports >/dev/null 2>&1; then
  git -C "$WORKTREE" fetch "$REMOTE_URL" \
    refs/heads/eval-reports:refs/remotes/publish/eval-reports
  git -C "$WORKTREE" checkout -B eval-reports refs/remotes/publish/eval-reports
else
  git -C "$WORKTREE" checkout --orphan eval-reports
  git -C "$WORKTREE" rm -rf --ignore-unmatch . >/dev/null
fi

cp "$REPORT_PATH" "$WORKTREE/eval_report.json"
git -C "$WORKTREE" add -- eval_report.json
git -C "$WORKTREE" -c user.name="github-actions[bot]" \
  -c user.email="41898282+github-actions[bot]@users.noreply.github.com" \
  commit -m "Publish evaluation report"
git -C "$WORKTREE" push "$REMOTE_URL" HEAD:refs/heads/eval-reports
