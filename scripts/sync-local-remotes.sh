#!/usr/bin/env bash
set -euo pipefail

# Audit local git clones and optionally update stale GitHub origin URLs.
# Only `git remote get-url` / `git remote set-url` are used; working trees and
# repository content are never touched.

MODE="dry-run"
MODE_FLAG=""
APPLY_RENAMES=0
SCAN_DIR="${PROJECTS_DIR:-$HOME/Projects}"

usage() {
  cat <<'EOF'
Usage: scripts/sync-local-remotes.sh [--dry-run | --apply] [--dir <path>] [--include-renames] [--help]

Audit each git clone under the projects directory: print its current `origin`
URL and flag stale remotes that match the built-in transfer map.

Options:
  --dry-run          Print planned changes without editing git config (default).
  --apply            Update mapped stale origins with `git remote set-url origin`.
  --dir <path>       Directory to scan (default: ${PROJECTS_DIR:-$HOME/Projects}).
  --include-renames  With --apply, also update flagged optional-rename candidates.
  --help             Show this help and exit.

Never runs checkout, pull, reset, clean, or fetch, and never edits working-tree
files. Exit codes: 0 ok, 1 runtime error, 2 usage error.
EOF
}

fail_usage() {
  printf 'Error: %s\n\n' "$1" >&2
  usage >&2
  exit 2
}

while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run)
      if [ "$MODE_FLAG" = "apply" ]; then
        fail_usage "use either --dry-run or --apply, not both"
      fi
      MODE="dry-run"
      MODE_FLAG="dry-run"
      shift
      ;;
    --apply)
      if [ "$MODE_FLAG" = "dry-run" ]; then
        fail_usage "use either --dry-run or --apply, not both"
      fi
      MODE="apply"
      MODE_FLAG="apply"
      shift
      ;;
    --include-renames)
      APPLY_RENAMES=1
      shift
      ;;
    --dir)
      if [ $# -lt 2 ] || [ -z "$2" ]; then
        fail_usage "--dir requires a non-empty path"
      fi
      SCAN_DIR="$2"
      shift 2
      ;;
    --dir=*)
      SCAN_DIR="${1#--dir=}"
      if [ -z "$SCAN_DIR" ]; then
        fail_usage "--dir requires a non-empty path"
      fi
      shift
      ;;
    --help|-h)
      usage
      exit 0
      ;;
    *)
      fail_usage "unknown option: $1"
      ;;
  esac
done

url_to_slug() {
  local url="$1"
  local rest="" owner="" repo="" port=""

  case "$url" in
    *[[:space:]]*) return 1 ;;
  esac

  case "$url" in
    https://github.com/*)
      rest="${url#https://github.com/}"
      ;;
    git@github.com:*)
      rest="${url#git@github.com:}"
      ;;
    ssh://git@github.com:*)
      rest="${url#ssh://git@github.com:}"
      case "$rest" in
        */*) ;;
        *) return 1 ;;
      esac
      port="${rest%%/*}"
      case "$port" in
        ''|*[!0-9]*) return 1 ;;
      esac
      rest="${rest#*/}"
      ;;
    ssh://git@github.com/*)
      rest="${url#ssh://git@github.com/}"
      ;;
    *)
      return 1
      ;;
  esac

  case "$rest" in
    *.git) rest="${rest%.git}" ;;
  esac

  case "$rest" in
    */*/*) return 1 ;;
    */*) ;;
    *) return 1 ;;
  esac

  owner="${rest%%/*}"
  repo="${rest#*/}"
  [ -n "$owner" ] || return 1
  [ -n "$repo" ] || return 1
  [ "$owner" != "." ] && [ "$owner" != ".." ] || return 1
  [ "$repo" != "." ] && [ "$repo" != ".." ] || return 1
  case "$owner" in
    *[!A-Za-z0-9_.-]*) return 1 ;;
  esac
  case "$repo" in
    *[!A-Za-z0-9_.-]*) return 1 ;;
  esac

  printf '%s/%s\n' "$owner" "$repo"
  return 0
}

is_valid_github_url() {
  local url="$1"
  local slug=""

  case "$url" in
    *[[:space:]]*) return 1 ;;
  esac

  case "$url" in
    https://github.com/*)
      printf '%s\n' "$url" | grep -Eq '^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(\.git)?$' || return 1
      ;;
    git@github.com:*)
      printf '%s\n' "$url" | grep -Eq '^git@github\.com:[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(\.git)?$' || return 1
      ;;
    ssh://git@github.com/*|ssh://git@github.com:*)
      printf '%s\n' "$url" | grep -Eq '^ssh://git@github\.com(:[0-9]+)?/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(\.git)?$' || return 1
      ;;
    *)
      return 1
      ;;
  esac

  slug=$(url_to_slug "$url") || return 1
  case "$slug" in
    ./*|../*|*/.|*/..) return 1 ;;
  esac
  return 0
}

rewrite_url() {
  local origin="$1"
  local new_slug="$2"
  local suffix=""
  local rest="" port=""

  case "$origin" in
    *.git) suffix=".git" ;;
  esac

  case "$origin" in
    https://github.com/*)
      printf 'https://github.com/%s%s\n' "$new_slug" "$suffix"
      ;;
    git@github.com:*)
      printf 'git@github.com:%s%s\n' "$new_slug" "$suffix"
      ;;
    ssh://git@github.com:*)
      rest="${origin#ssh://git@github.com:}"
      port="${rest%%/*}"
      printf 'ssh://git@github.com:%s/%s%s\n' "$port" "$new_slug" "$suffix"
      ;;
    ssh://git@github.com/*)
      printf 'ssh://git@github.com/%s%s\n' "$new_slug" "$suffix"
      ;;
    *)
      return 1
      ;;
  esac
}

lookup_mapping() {
  local slug="$1"
  case "$slug" in
    dr-ishaanwadhwa/.github)
      printf 'transfer %s\n' 'ArchLife-AI/.github'
      ;;
    dr-ishaanwadhwa/medevolv-mentor)
      printf 'transfer %s\n' 'ArchLife-AI/medevolv-mentor'
      ;;
    dr-ishaanwadhwa/hospital-simulator)
      printf 'transfer %s\n' 'ArchLife-AI/hospital-simulator'
      ;;
    dr-ishaanwadhwa/archlife-website)
      printf 'transfer %s\n' 'ArchLife-AI/archlife-website'
      ;;
    dr-ishaanwadhwa/careshield-showcase)
      printf 'transfer %s\n' 'ArchLife-AI/careshield-showcase'
      ;;
    ArchLife-AI/ps11-copilot)
      printf 'transfer %s\n' 'dr-ishaanwadhwa/ps11-copilot'
      ;;
    ArchLife-AI/sandbox-v1)
      printf 'rename %s\n' 'ArchLife-AI/dental-lab-os'
      ;;
    ArchLife-AI/v0-website)
      printf 'rename %s\n' 'ArchLife-AI/medevolv-web'
      ;;
    *)
      return 1
      ;;
  esac
}

main() {
  local dirs_scanned=0 git_repos=0 non_git=0 no_origin=0 unsupported=0 unchanged=0
  local transfers=0 rename_flags=0 rename_included=0 updated=0 failed=0
  local folder="" name="" origin_url="" slug="" mapping="" kind="" new_slug="" new_url=""

  if [ ! -d "$SCAN_DIR" ]; then
    printf 'Error: scan directory not found: %s\n' "$SCAN_DIR" >&2
    exit 1
  fi

  if [ -n "${ZSH_VERSION:-}" ]; then
    setopt null_glob 2>/dev/null || true
  else
    shopt -s nullglob 2>/dev/null || true
  fi

  printf '=== Local git remote audit (%s) ===\n' "$MODE"
  printf 'Scan directory: %s\n\n' "$SCAN_DIR"

  for folder in "$SCAN_DIR"/*; do
    [ -d "$folder" ] || continue
    dirs_scanned=$((dirs_scanned + 1))
    name="${folder##*/}"

    if [ ! -e "$folder/.git" ]; then
      non_git=$((non_git + 1))
      continue
    fi

    git_repos=$((git_repos + 1))
    origin_url=""
    if origin_url=$(git -C "$folder" remote get-url origin 2>/dev/null); then
      :
    else
      origin_url=""
    fi

    if [ -z "$origin_url" ]; then
      no_origin=$((no_origin + 1))
      printf '[SKIP-NO-ORIGIN] %s origin=(none) (skipped)\n' "$name"
      continue
    fi

    slug=""
    if ! slug=$(url_to_slug "$origin_url"); then
      unsupported=$((unsupported + 1))
      printf '[SKIP-UNSUPPORTED] %s origin=%s (not a recognized GitHub URL; left unchanged)\n' "$name" "$origin_url"
      continue
    fi

    mapping=""
    if ! mapping=$(lookup_mapping "$slug"); then
      unchanged=$((unchanged + 1))
      printf '[OK] %s origin=%s\n' "$name" "$origin_url"
      continue
    fi

    kind="${mapping%% *}"
    new_slug="${mapping#* }"
    new_url=""
    if ! new_url=$(rewrite_url "$origin_url" "$new_slug"); then
      failed=$((failed + 1))
      printf '[ERROR] %s could not rewrite origin=%s for target %s\n' "$name" "$origin_url" "$new_slug" >&2
      continue
    fi

    if ! is_valid_github_url "$new_url"; then
      failed=$((failed + 1))
      printf '[ERROR] %s refusing to use invalid URL: %s\n' "$name" "$new_url" >&2
      continue
    fi

    if [ "$kind" = "rename" ] && [ "$APPLY_RENAMES" -ne 1 ]; then
      rename_flags=$((rename_flags + 1))
      printf '[RENAME-FLAG] %s origin=%s -> candidate %s (optional rename; not applied)\n' "$name" "$origin_url" "$new_url"
      continue
    fi

    if [ "$kind" = "transfer" ]; then
      transfers=$((transfers + 1))
      printf '[TRANSFER] %s origin=%s -> %s\n' "$name" "$origin_url" "$new_url"
    else
      rename_included=$((rename_included + 1))
      printf '[RENAME] %s origin=%s -> %s\n' "$name" "$origin_url" "$new_url"
    fi

    if [ "$MODE" = "apply" ]; then
      printf '  [APPLY] git -C "%s" remote set-url origin "%s"\n' "$folder" "$new_url"
      if git -C "$folder" remote set-url origin "$new_url"; then
        updated=$((updated + 1))
      else
        failed=$((failed + 1))
        printf '  [ERROR] git remote set-url failed for %s\n' "$name" >&2
      fi
    else
      printf '  [DRY-RUN] git -C "%s" remote set-url origin "%s"\n' "$folder" "$new_url"
    fi
  done

  printf '\n=== Summary (%s) ===\n' "$MODE"
  printf 'Scan directory: %s\n' "$SCAN_DIR"
  printf 'Directories scanned: %d (git clones: %d, non-git skipped: %d)\n' "$dirs_scanned" "$git_repos" "$non_git"
  printf 'Skipped: %d without origin, %d unsupported origin\n' "$no_origin" "$unsupported"
  printf 'Unchanged (no mapping match): %d\n' "$unchanged"
  printf 'Stale transfer remotes: %d\n' "$transfers"
  if [ "$APPLY_RENAMES" -eq 1 ]; then
    printf 'Optional-rename remotes included: %d\n' "$rename_included"
  else
    printf 'Optional-rename flags (left unchanged): %d\n' "$rename_flags"
  fi
  if [ "$MODE" = "apply" ]; then
    printf 'Updated: %d, failed: %d\n' "$updated" "$failed"
  else
    printf 'Would update: %d, failed: %d\n' "$((transfers + rename_included))" "$failed"
  fi

  if [ "$failed" -gt 0 ]; then
    return 1
  fi
  return 0
}

main "$@"
