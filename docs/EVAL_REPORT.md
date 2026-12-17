# Evaluation report contract

The shared report format is defined by
[`schemas/eval_report.schema.json`](../schemas/eval_report.schema.json), using
JSON Schema 2020-12 and `schema_version: "1.0"`. Each report identifies the
repository, full commit SHA, ref, UTC generation time, runner OS/language
versions, test suites, overall status, and an `abstention` that states what the
report does not cover. Suite counts are non-negative integers; status is
`pass`, `fail`, `partial`, or `not_run`. `notes` is required when tests failed,
were skipped or deselected, or a suite is partial/failed.

[`examples/eval_report.json`](../examples/eval_report.json) is generated from
this repository's actual local pytest JUnit output; it is not a hosted CI result.

`scripts/emit_eval_report.py` uses only the Python standard library. Pass it one
or both of `--junit-xml` (pytest JUnit XML) and `--jest-json` (Jest/Vitest JSON
summary). It validates its output against the schema with a small built-in
validator for the schema keywords used here. It counts test cases/assertions
only from those inputs. JUnit XML does not include pytest deselections, so a
JUnit input must be paired with `--pytest-deselected` or
`--pytest-deselected-file`; never estimate or infer that number. The included
`scripts/pytest_eval_report_plugin.py` writes the actual deselection count as
JSON when `EVAL_REPORT_PYTEST_DESELECTED_FILE` is set. A Jest/Vitest summary
with `success: false` is reported as failed even if its test counts show no
failed assertions. Jest/Vitest pending,
skipped, and todo assertions are reported as skipped because their JSON summary
does not reliably distinguish deselection from skipping. Use `--pytest-notes`
and `--jest-notes` to explain exclusions and skips. The default abstention
limits the report to the supplied summaries; it does not claim coverage of
other checks, integration behavior, or runtime safety.

The `runner` describes the CI job's OS and primary language/runtime version,
not every suite's runtime. Set `--language` and `--language-version` explicitly
for mixed-language jobs. The emitter infers Python for JUnit-only input and
JavaScript for Jest/Vitest-only input; non-Python versions must be supplied
with `--language-version` or `EVAL_REPORT_LANGUAGE_VERSION`. Use
`EVAL_REPORT_LANGUAGE` for the environment override; the locale variable
`LANGUAGE` is intentionally ignored.

## Wire into GitHub Actions

Keep the test job read-only. Put report publication in a separate job that
runs only for pushes to `main`, and grant `contents: write` only to that job.
Both jobs fetch the exact event SHA anonymously because this repository is
public; no checkout action writes a temporary authorization header. The
artifact transfers the JUnit output and actual deselection count from the test
run to the publisher job:

```yaml
name: Tests and evaluation report
on:
  pull_request:
  push:
    branches: [main]

permissions:
  contents: read

jobs:
  tests:
    runs-on: ubuntu-24.04
    steps:
      - name: Fetch event commit anonymously
        env:
          GITHUB_REPOSITORY: ${{ github.repository }}
          GITHUB_SHA: ${{ github.sha }}
        run: |
          git init .
          GIT_TERMINAL_PROMPT=0 git -c credential.helper= fetch --no-tags --depth=1 \
            "https://github.com/${GITHUB_REPOSITORY}.git" "$GITHUB_SHA"
          git checkout --detach FETCH_HEAD
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12.8"
      - run: python -m pip install pytest==8.3.5 jsonschema==4.26.0
      - name: Run tests
        env:
          EVAL_REPORT_PYTEST_DESELECTED_FILE: reports/pytest-deselected.json
          PYTHONPATH: scripts
        run: |
          mkdir -p reports
          pytest -p pytest_eval_report_plugin --junitxml=reports/junit.xml
      - uses: actions/upload-artifact@v4
        if: always()
        with:
          name: junit-xml
          path: |
            reports/junit.xml
            reports/pytest-deselected.json
          if-no-files-found: error

  publish-eval-report:
    needs: tests
    if: ${{ always() && github.event_name == 'push' && github.ref == 'refs/heads/main' && needs.tests.result != 'cancelled' }}
    concurrency:
      group: eval-report-${{ github.repository }}
      cancel-in-progress: false
    runs-on: ubuntu-24.04
    permissions:
      contents: write
    steps:
      - name: Fetch event commit anonymously
        env:
          GITHUB_REPOSITORY: ${{ github.repository }}
          GITHUB_SHA: ${{ github.sha }}
        run: |
          git init .
          GIT_TERMINAL_PROMPT=0 git -c credential.helper= fetch --no-tags --depth=1 \
            "https://github.com/${GITHUB_REPOSITORY}.git" "$GITHUB_SHA"
          git checkout --detach FETCH_HEAD
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12.8"
      - uses: actions/download-artifact@v4
        with:
          name: junit-xml
          path: reports
      - name: Emit report from this run's JUnit output
        run: >-
          python scripts/emit_eval_report.py
          --junit-xml reports/junit.xml
          --pytest-deselected-file reports/pytest-deselected.json
          --language Python
          --language-version 3.12.8
          --ci-job-status "${{ needs.tests.result }}"
      - name: Publish report to eval-reports
        env:
          GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
        run: bash scripts/publish_eval_report.sh eval_report.json
```

The emitter reads `GITHUB_REPOSITORY`, `GITHUB_SHA`, and `GITHUB_REF` from the
Actions environment, and records the actual runner OS and explicitly selected
primary language/version. `--ci-job-status` propagates a failed test job into
the report even if the runner summary appears green. The report artifact
contains both JUnit XML and the pytest hook's count file from the same run. For
additional test runners, pass their summaries to the emitter and set runner
metadata to the job's actual primary runtime. The `format: date-time` schema
keyword is an annotation by default in JSON Schema 2020-12; independent schema
consumers must enable date-time format assertion. The emitter's built-in
validator always checks calendar validity.

The publish helper uses its token only for the report-branch push and disables
Git credential helpers for every network operation. It refuses any event
other than a `push` to `refs/heads/main`. It creates or updates only the orphan
`eval-reports` branch, and refuses an existing branch that shares history with
`main` or contains files other than `eval_report.json`. Identical reports are a
successful no-op. It never checks out or pushes to `main`.
The resulting report is available at:

```text
https://raw.githubusercontent.com/<owner>/<repo>/eval-reports/eval_report.json
```

## Honesty rules

- Report only counts present in actual runner output; JUnit deselections must
  be supplied separately from an actual pytest count.
- Keep synthetic examples and fixtures synthetic; never include real PHI, PII,
  credentials, or patient data.
- `partial` is not a pass. Explain skipped or deselected tests in `notes`.
- `abstention` must name meaningful scope limits. A passing test summary is not
  a claim that unrun tests, external services, deployment, or clinical use are
  validated.
- Publish from main pushes only. Pull-request runs must not write the report
  branch or receive a write-scoped token.
