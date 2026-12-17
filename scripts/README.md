# Local helper scripts

## `sync-local-remotes.sh`

Audit helper for local git clones. It scans immediate subdirectories of
`${PROJECTS_DIR:-$HOME/Projects}` (or `--dir <path>`), prints each clone's current
`origin` URL, and flags origins that still use a stale slug from a built-in map.

```bash
bash scripts/sync-local-remotes.sh --dry-run
bash scripts/sync-local-remotes.sh --dir "$HOME/Projects" --dry-run
bash scripts/sync-local-remotes.sh --dir "$HOME/Projects" --apply
```

Compatible with macOS `/bin/bash` (3.2) and safe to invoke with `zsh` as well.

### Behavior

- `--dry-run` is the default and only prints planned `git -C <path> remote set-url origin <url>` commands.
- `--apply` updates mapped stale origins; re-running is idempotent because current origins no longer match the map.
- Skips folders that are not git clones and clones without an `origin` remote.
- Preserves HTTPS or SSH origin formatting and `.git` suffix.
- Validates each target URL against the GitHub HTTPS/SSH patterns before calling `set-url`.
- Never runs `checkout`, `pull`, `reset`, `clean`, or `fetch`, and never edits working-tree files.

### Built-in map

Stale public-repository origins remapped automatically:

- `dr-ishaanwadhwa/.github` -> `ArchLife-AI/.github`
- `dr-ishaanwadhwa/medevolv-mentor` -> `ArchLife-AI/medevolv-mentor`
- `dr-ishaanwadhwa/hospital-simulator` -> `ArchLife-AI/hospital-simulator`
- `dr-ishaanwadhwa/archlife-website` -> `ArchLife-AI/archlife-website`
- `dr-ishaanwadhwa/careshield-showcase` -> `ArchLife-AI/careshield-showcase`
- `ArchLife-AI/ps11-copilot` -> `dr-ishaanwadhwa/ps11-copilot`

Optional-rename candidates are flagged but left unchanged by default; pass
`--apply --include-renames` only after the rename has been confirmed on GitHub:

- `ArchLife-AI/sandbox-v1` -> `ArchLife-AI/dental-lab-os`
- `ArchLife-AI/v0-website` -> `ArchLife-AI/medevolv-web`
