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
only from those inputs. JUnit XML does
not include pytest deselections, so pass their actual runner-reported count via
`--pytest-deselected`; never estimate or infer that number. Jest/Vitest pending,
skipped, and todo assertions are reported as skipped because their JSON summary
does not reliably distinguish deselection from skipping. Use `--pytest-notes`
and `--jest-notes` to explain exclusions and skips. The default abstention
limits the report to the supplied summaries; it does not claim coverage of
other checks, integration behavior, or runtime safety.

## Wire into GitHub Actions

Keep the test job read-only. Put report publication in a separate job that
runs only for pushes to `main`, and grant `contents: write` only to that job.
The artifact transfers the JUnit output from the actual test run to the
publisher job:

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
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12.8"
      - run: python -m pip install pytest
      - name: Run tests
        run: |
          mkdir -p reports
          pytest --junitxml=reports/junit.xml
      - uses: actions/upload-artifact@v4
        if: always()
        with:
          name: junit-xml
          path: reports/junit.xml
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
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12.8"
      - uses: actions/download-artifact@v4
        with:
          name: junit-xml
          path: reports
      - name: Emit report from this run's JUnit output
        run: python scripts/emit_eval_report.py --junit-xml reports/junit.xml
      - name: Publish report to eval-reports
        env:
          GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
        run: bash scripts/publish_eval_report.sh eval_report.json
```

The emitter reads `GITHUB_REPOSITORY`, `GITHUB_SHA`, and `GITHUB_REF` from the
Actions environment, and records the actual runner OS and Python version. For
additional test runners, pass both summaries to the emitter or adapt the job to
preserve each runner's own output. Add `--pytest-deselected` only when that
count is available from the pytest run, and provide notes describing why tests
were deselected or skipped.

The publish helper refuses any event other than a `push` to
`refs/heads/main`. It creates or updates only the orphan `eval-reports` branch,
committing only `eval_report.json`; it never checks out or pushes to `main`.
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
