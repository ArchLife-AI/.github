# Local helper scripts

## Evaluation report scripts

`emit_eval_report.py` builds `eval_report.json` from pytest JUnit XML and/or a
Jest/Vitest JSON summary, and validates it against
`schemas/eval_report.schema.json`. For pytest, also pass the actual deselected
count with `--pytest-deselected` or a JSON count file from
`pytest_eval_report_plugin.py`; JUnit XML does not contain this count. Pass
`--ci-job-status failure` when the CI job itself failed, even if a test summary
is green.

`publish_eval_report.sh` publishes only `eval_report.json` to the orphan
`eval-reports` branch. It refuses to run except for a `push` to `main`, and
requires `GITHUB_TOKEN` and `GITHUB_REPOSITORY`. Neither job uses
`actions/checkout`; both fetch the exact event SHA anonymously with `git fetch`
(`GIT_TERMINAL_PROMPT=0` and `-c credential.helper=`). The write token is passed
only to the publish step, and the helper hands it only to the final push through
a temporary Git askpass program while disabling credential helpers for every
network operation; it does not store the token in repository configuration.
Existing report branches are checked for orphan history and a single-file tree;
an identical report is a successful no-op.

See [`docs/EVAL_REPORT.md`](../docs/EVAL_REPORT.md) for the contract and
copy-paste Actions wiring.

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
