import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EMITTER = ROOT / "scripts" / "emit_eval_report.py"
SCHEMA_PATH = ROOT / "schemas" / "eval_report.schema.json"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
COMMIT = "a" * 40


def run_emitter(tmp_path, *arguments, **environment):
    env = os.environ.copy()
    env.pop("GITHUB_REPOSITORY", None)
    env.pop("GITHUB_SHA", None)
    env.pop("GITHUB_REF", None)
    env.update(
        {
            "GITHUB_REPOSITORY": "ArchLife-AI/.github",
            "GITHUB_SHA": COMMIT,
            "GITHUB_REF": "refs/heads/main",
        }
    )
    env.update(environment)
    output = tmp_path / "eval_report.json"
    result = subprocess.run(
        [sys.executable, str(EMITTER), *map(str, arguments), "--output", str(output)],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    return result, output


def test_combines_junit_and_vitest_summaries(tmp_path):
    result, output = run_emitter(
        tmp_path,
        "--junit-xml",
        FIXTURES / "pytest.xml",
        "--pytest-deselected",
        "2",
        "--pytest-notes",
        "Synthetic fixture includes a skipped case and two separately reported deselections.",
        "--jest-json",
        FIXTURES / "vitest.json",
        "--jest-notes",
        "Synthetic fixture marks pending and todo cases.",
        "--runner-os",
        "ubuntu-24.04",
        "--language",
        "Python",
        "--language-version",
        "3.12.8",
    )

    assert result.returncode == 0, result.stderr
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["schema_version"] == "1.0"
    assert report["repo"] == "ArchLife-AI/.github"
    assert report["commit_sha"] == COMMIT
    assert report["ref"] == "refs/heads/main"
    assert report["runner"] == {
        "os": "ubuntu-24.04",
        "language": "Python",
        "language_version": "3.12.8",
    }
    assert report["suites"][0] == {
        "name": "pytest",
        "status": "fail",
        "passed": 3,
        "failed": 1,
        "skipped": 1,
        "deselected": 2,
        "notes": (
            "Synthetic fixture includes a skipped case and two separately "
            "reported deselections."
        ),
    }
    assert report["suites"][1] == {
        "name": "jest/vitest",
        "status": "partial",
        "passed": 4,
        "failed": 0,
        "skipped": 2,
        "deselected": 0,
        "notes": "Synthetic fixture marks pending and todo cases.",
    }
    assert report["overall_status"] == "fail"
    assert report["abstention"]


def test_requires_notes_for_incomplete_suites():
    spec = importlib.util.spec_from_file_location("emit_eval_report", EMITTER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    report = {
        "schema_version": "1.0",
        "repo": "ArchLife-AI/.github",
        "commit_sha": COMMIT,
        "ref": "refs/heads/main",
        "generated_at": "2026-01-02T03:04:05Z",
        "runner": {
            "os": "ubuntu-24.04",
            "language": "Python",
            "language_version": "3.12.8",
        },
        "suites": [
            {
                "name": "pytest",
                "status": "partial",
                "passed": 1,
                "failed": 0,
                "skipped": 1,
                "deselected": 0,
            }
        ],
        "overall_status": "partial",
        "abstention": None,
    }

    try:
        module.validate_report(report, schema)
    except ValueError as exc:
        assert "schema" in str(exc)
    else:
        raise AssertionError("partial report without notes must be rejected")


def test_missing_runner_identity_fails_without_writing_report(tmp_path):
    result, output = run_emitter(
        tmp_path,
        "--junit-xml",
        FIXTURES / "pytest.xml",
        GITHUB_REPOSITORY="",
        GITHUB_SHA="",
        GITHUB_REF="",
    )

    assert result.returncode != 0
    assert "repo is required" in result.stderr
    assert not output.exists()


def test_publisher_refuses_non_main_push(tmp_path):
    cases = (
        (
            {
                "GITHUB_REF": "refs/heads/feat/test",
                "GITHUB_EVENT_NAME": "push",
                "GITHUB_TOKEN": "synthetic",
            },
            "only for refs/heads/main",
        ),
        (
            {
                "GITHUB_REF": "refs/heads/main",
                "GITHUB_EVENT_NAME": "pull_request",
                "GITHUB_TOKEN": "synthetic",
            },
            "only for push events",
        ),
        (
            {
                "GITHUB_REF": "refs/heads/main",
                "GITHUB_EVENT_NAME": "push",
                "GITHUB_TOKEN": "",
            },
            "GITHUB_TOKEN is required",
        ),
    )
    for values, expected_error in cases:
        env = os.environ.copy()
        env.update(values)
        env["GITHUB_REPOSITORY"] = "ArchLife-AI/.github"
        result = subprocess.run(
            ["bash", str(ROOT / "scripts" / "publish_eval_report.sh")],
            check=False,
            capture_output=True,
            text=True,
            env=env,
        )
        assert result.returncode != 0
        assert expected_error in result.stderr
