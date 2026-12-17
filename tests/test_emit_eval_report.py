import importlib.util
import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import jsonschema


ROOT = Path(__file__).resolve().parents[1]
EMITTER = ROOT / "scripts" / "emit_eval_report.py"
SCHEMA_PATH = ROOT / "schemas" / "eval_report.schema.json"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
COMMIT = "a" * 40


def load_validator():
    spec = importlib.util.spec_from_file_location("emit_eval_report", EMITTER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    return module, schema


def valid_report():
    return {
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
                "status": "pass",
                "passed": 1,
                "failed": 0,
                "skipped": 0,
                "deselected": 0,
            }
        ],
        "overall_status": "pass",
        "abstention": "Only this suite is covered.",
    }


def run_emitter(tmp_path, *arguments, **environment):
    env = os.environ.copy()
    env.pop("GITHUB_REPOSITORY", None)
    env.pop("GITHUB_SHA", None)
    env.pop("GITHUB_REF", None)
    env.pop("EVAL_REPORT_LANGUAGE", None)
    env.pop("EVAL_REPORT_LANGUAGE_VERSION", None)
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
    module, schema = load_validator()
    report = valid_report()
    suite = report["suites"][0]
    suite.update({"status": "partial", "passed": 0, "skipped": 1})
    report["overall_status"] = "partial"

    try:
        module.validate_report(report, schema)
    except ValueError as exc:
        assert "schema" in str(exc)
    else:
        raise AssertionError("partial report without notes must be rejected")


def test_schema_rejects_invalid_calendar_and_inconsistent_statuses():
    module, schema = load_validator()
    report = valid_report()
    report["generated_at"] = "2026-99-99T99:99:99Z"
    try:
        module.validate_report(report, schema)
    except ValueError:
        pass
    else:
        raise AssertionError("impossible calendar time must be rejected")

    report = valid_report()
    report["suites"][0].update({"status": "fail", "failed": 1, "notes": "failed"})
    try:
        module.validate_report(report, schema)
    except ValueError:
        pass
    else:
        raise AssertionError("overall pass with a failed suite must be rejected")

    report = valid_report()
    report["suites"][0].update(
        {"status": "pass", "passed": 1, "failed": 1, "notes": "inconsistent"}
    )
    try:
        module.validate_report(report, schema)
    except ValueError:
        pass
    else:
        raise AssertionError("pass status with failed count must be rejected")


def test_schema_is_valid_json_schema_2020_12():
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    validator_type = jsonschema.Draft202012Validator
    validator_type.check_schema(schema)
    validator = validator_type(schema)
    report = valid_report()
    assert list(validator.iter_errors(report)) == []

    report["suites"][0].update({"status": "fail", "failed": 1, "notes": "failed"})
    assert list(validator.iter_errors(report))


def test_missing_runner_identity_fails_without_writing_report(tmp_path):
    result, output = run_emitter(
        tmp_path,
        "--junit-xml",
        FIXTURES / "pytest.xml",
        "--pytest-deselected",
        "0",
        GITHUB_REPOSITORY="",
        GITHUB_SHA="",
        GITHUB_REF="",
    )

    assert result.returncode != 0
    assert "repo is required" in result.stderr
    assert not output.exists()


def test_junit_requires_deselected_count(tmp_path):
    result, output = run_emitter(
        tmp_path, "--junit-xml", FIXTURES / "pytest.xml"
    )

    assert result.returncode != 0
    assert "--pytest-deselected-file" in result.stderr
    assert not output.exists()


def test_pytest_plugin_reports_actual_deselection_count(tmp_path):
    sample = tmp_path / "test_sample.py"
    sample.write_text(
        "def test_kept_one():\n    assert True\n\n"
        "def test_deselected():\n    assert True\n\n"
        "def test_kept_two():\n    assert True\n",
        encoding="utf-8",
    )
    deselection_file = tmp_path / "deselections.json"
    junit_file = tmp_path / "junit.xml"
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "scripts") + os.pathsep + env.get(
        "PYTHONPATH", ""
    )
    env["EVAL_REPORT_PYTEST_DESELECTED_FILE"] = str(deselection_file)
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-p",
            "pytest_eval_report_plugin",
            "--junitxml",
            str(junit_file),
            "--deselect",
            "test_sample.py::test_deselected",
            str(sample),
        ],
        check=False,
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env=env,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads(deselection_file.read_text(encoding="utf-8")) == {
        "deselected": 1
    }
    emitted, output = run_emitter(
        tmp_path,
        "--junit-xml",
        junit_file,
        "--pytest-deselected-file",
        deselection_file,
    )
    assert emitted.returncode == 0, emitted.stderr
    suite = json.loads(output.read_text(encoding="utf-8"))["suites"][0]
    assert suite["passed"] == 2
    assert suite["deselected"] == 1
    assert suite["status"] == "partial"


def test_jest_only_infers_javascript_and_requires_runtime_version(tmp_path):
    fixture = FIXTURES / "vitest-results.json"
    result, output = run_emitter(
        tmp_path,
        "--jest-json",
        fixture,
        LANGUAGE="en_US:en",
    )
    assert result.returncode != 0
    assert "language version is required for JavaScript" in result.stderr
    assert not output.exists()

    result, output = run_emitter(
        tmp_path,
        "--jest-json",
        fixture,
        "--language-version",
        "22.12.0",
        LANGUAGE="en_US:en",
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["runner"]["language"] == "JavaScript"
    assert report["runner"]["language_version"] == "22.12.0"
    assert report["suites"][0]["passed"] == 1
    assert report["suites"][0]["failed"] == 1
    assert report["suites"][0]["skipped"] == 2
    assert report["overall_status"] == "fail"


def test_jest_runner_failure_and_failed_ci_job_cannot_report_pass(tmp_path):
    result, output = run_emitter(
        tmp_path,
        "--jest-json",
        FIXTURES / "jest-success-false.json",
        "--language-version",
        "22.12.0",
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["suites"][0]["passed"] == 1
    assert report["suites"][0]["failed"] == 0
    assert report["suites"][0]["status"] == "fail"
    assert "success=false" in report["suites"][0]["notes"]
    assert report["overall_status"] == "fail"

    passing_summary = tmp_path / "passing-summary.json"
    passing_summary.write_text(
        json.dumps(
            {
                "success": True,
                "numTotalTests": 1,
                "numPassedTests": 1,
                "numFailedTests": 0,
                "numPendingTests": 0,
                "numTodoTests": 0,
            }
        ),
        encoding="utf-8",
    )
    result, output = run_emitter(
        tmp_path,
        "--jest-json",
        passing_summary,
        "--language-version",
        "22.12.0",
        "--ci-job-status",
        "failure",
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["suites"][0]["status"] == "pass"
    assert report["suites"][1]["name"] == "CI job"
    assert report["suites"][1]["status"] == "fail"
    assert report["overall_status"] == "fail"


def test_empty_abstention_is_rejected(tmp_path):
    result, output = run_emitter(
        tmp_path,
        "--junit-xml",
        FIXTURES / "pytest.xml",
        "--pytest-deselected",
        "0",
        "--abstention",
        "",
    )

    assert result.returncode != 0
    assert "--abstention must be a non-empty string" in result.stderr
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
            ["/bin/bash", str(ROOT / "scripts" / "publish_eval_report.sh")],
            check=False,
            capture_output=True,
            text=True,
            env=env,
        )
        assert result.returncode != 0
        assert expected_error in result.stderr


def test_publisher_creates_and_updates_only_orphan_branch(tmp_path):
    bare = tmp_path / "origin.git"
    seed = tmp_path / "seed"
    clone = tmp_path / "clone"
    report = tmp_path / "report with spaces.json"
    helper = ROOT / "scripts" / "publish_eval_report.sh"

    subprocess.run(["git", "init", "--bare", str(bare)], check=True)
    subprocess.run(["git", "init", str(seed)], check=True)
    subprocess.run(["git", "checkout", "-b", "main"], cwd=seed, check=True)
    subprocess.run(
        ["git", "config", "user.name", "Report Test"], cwd=seed, check=True
    )
    subprocess.run(
        ["git", "config", "user.email", "report-test@example.invalid"],
        cwd=seed,
        check=True,
    )
    (seed / "main.txt").write_text("main history\n", encoding="utf-8")
    (seed / "scripts").mkdir()
    shutil.copy2(helper, seed / "scripts" / helper.name)
    subprocess.run(["git", "add", "."], cwd=seed, check=True)
    subprocess.run(["git", "commit", "-m", "initial"], cwd=seed, check=True)
    subprocess.run(
        ["git", "remote", "add", "origin", str(bare)], cwd=seed, check=True
    )
    subprocess.run(["git", "push", "origin", "main"], cwd=seed, check=True)
    subprocess.run(
        ["git", "--git-dir", str(bare), "symbolic-ref", "HEAD", "refs/heads/main"],
        check=True,
    )
    subprocess.run(
        ["git", "clone", "--depth=1", bare.as_uri(), str(clone)], check=True
    )
    assert (
        subprocess.run(
            ["git", "rev-parse", "--is-shallow-repository"],
            cwd=clone,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        == "true"
    )
    credential_helper = tmp_path / "recording-credential-helper.sh"
    credential_helper_log = tmp_path / "credential-helper.log"
    credential_helper.write_text(
        "#!/bin/sh\n"
        "printf '%s\\n' \"$1\" >> \"$CREDENTIAL_HELPER_LOG\"\n"
        "cat >/dev/null\n"
        "if [ \"$1\" = get ]; then\n"
        "  printf 'username=synthetic\\npassword=%s\\n' \"${GITHUB_TOKEN:-}\"\n"
        "fi\n",
        encoding="utf-8",
    )
    credential_helper.chmod(0o755)
    subprocess.run(
        [
            "git",
            "config",
            "credential.helper",
            "!" + shlex.quote(str(credential_helper)),
        ],
        cwd=clone,
        check=True,
    )
    git_wrapper_dir = tmp_path / "git-wrapper"
    git_wrapper_dir.mkdir()
    git_call_log = tmp_path / "git-calls.log"
    git_wrapper = git_wrapper_dir / "git"
    real_git = shutil.which("git")
    assert real_git
    git_wrapper.write_text(
        "#!/bin/sh\n"
        "printf 'token=%s askpass=%s %s\\n' "
        "\"${GITHUB_TOKEN:+present}\" \"${GIT_ASKPASS:+present}\" \"$*\" "
        ">>\"$GIT_CALL_LOG\"\n"
        "exec " + shlex.quote(real_git) + " \"$@\"\n",
        encoding="utf-8",
    )
    git_wrapper.chmod(0o755)

    report.write_text('{"run": 1}\n', encoding="utf-8")
    token = "synthetic-token-never-persist-this"
    env = os.environ.copy()
    env.update(
        {
            "GITHUB_REF": "refs/heads/main",
            "GITHUB_EVENT_NAME": "push",
            "GITHUB_TOKEN": token,
            "GITHUB_REPOSITORY": "ArchLife-AI/.github",
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "url.{}.insteadOf".format(bare.as_uri()),
            "GIT_CONFIG_VALUE_0": "https://github.com/ArchLife-AI/.github.git",
            "GIT_CALL_LOG": str(git_call_log),
            "CREDENTIAL_HELPER_LOG": str(credential_helper_log),
            "PATH": str(git_wrapper_dir) + os.pathsep + os.environ.get("PATH", ""),
            "GIT_ASKPASS": "inherited-askpass-must-not-be-used",
        }
    )
    env.pop("PUSH_TOKEN", None)
    main_sha = subprocess.run(
        ["git", "--git-dir", str(bare), "rev-parse", "refs/heads/main"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()

    def publish():
        return subprocess.run(
            ["/bin/bash", str(clone / "scripts" / helper.name), str(report)],
            cwd=clone,
            check=False,
            capture_output=True,
            text=True,
            env=env,
        )

    result = publish()
    assert result.returncode == 0, result.stdout + result.stderr
    assert token not in result.stdout + result.stderr
    calls = git_call_log.read_text(encoding="utf-8").splitlines()
    network_calls = [
        line
        for line in calls
        if any(
            " {} ".format(command) in line
            for command in ("ls-remote", "fetch", "push")
        )
    ]
    assert network_calls
    assert all("-c credential.helper=" in line for line in network_calls)
    assert all(
        "token= askpass= " in line
        for line in network_calls
        if " ls-remote " in line or " fetch " in line
    )
    assert all(
        "token=present askpass=present " in line
        for line in network_calls
        if " push " in line
    )
    assert not credential_helper_log.exists()
    branch_sha = subprocess.run(
        ["git", "--git-dir", str(bare), "rev-parse", "refs/heads/eval-reports"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    files = subprocess.run(
        [
            "git",
            "--git-dir",
            str(bare),
            "ls-tree",
            "-r",
            "--name-only",
            "refs/heads/eval-reports",
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.splitlines()
    assert files == ["eval_report.json"]
    assert (
        subprocess.run(
            ["git", "--git-dir", str(bare), "rev-parse", "refs/heads/main"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        == main_sha
    )
    assert token not in (clone / ".git" / "config").read_text(encoding="utf-8")
    assert (
        subprocess.run(
            ["git", "worktree", "list", "--porcelain"],
            cwd=clone,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.count("worktree ")
        == 1
    )
    assert subprocess.run(
        [
            "git",
            "--git-dir",
            str(bare),
            "merge-base",
            "refs/heads/main",
            "refs/heads/eval-reports",
        ],
        check=False,
        capture_output=True,
        text=True,
    ).returncode == 1

    no_op = publish()
    assert no_op.returncode == 0, no_op.stdout + no_op.stderr
    assert "unchanged" in no_op.stdout
    assert sum(" push " in line for line in git_call_log.read_text().splitlines()) == 1
    assert (
        subprocess.run(
            ["git", "--git-dir", str(bare), "rev-parse", "refs/heads/eval-reports"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        == branch_sha
    )

    report.write_text('{"run": 2}\n', encoding="utf-8")
    update = publish()
    assert update.returncode == 0, update.stdout + update.stderr
    assert token not in update.stdout + update.stderr
    assert not credential_helper_log.exists()
    assert (
        subprocess.run(
            [
                "git",
                "--git-dir",
                str(bare),
                "ls-tree",
                "-r",
                "--name-only",
                "refs/heads/eval-reports",
            ],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.splitlines()
        == ["eval_report.json"]
    )
    assert subprocess.run(
        [
            "git",
            "--git-dir",
            str(bare),
            "merge-base",
            "refs/heads/main",
            "refs/heads/eval-reports",
        ],
        check=False,
        capture_output=True,
        text=True,
    ).returncode == 1

    main_tree_only_report = subprocess.run(
        ["git", "-C", str(seed), "hash-object", "-w", str(report)],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    tree = subprocess.run(
        ["git", "-C", str(seed), "mktree"],
        input="100644 blob {}\teval_report.json\n".format(main_tree_only_report),
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    non_orphan_commit = subprocess.run(
        [
            "git",
            "-C",
            str(seed),
            "commit-tree",
            tree,
            "-p",
            main_sha,
            "-m",
            "malformed report branch",
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    subprocess.run(
        [
            "git",
            "push",
            "--force",
            "origin",
            "{}:refs/heads/eval-reports".format(non_orphan_commit),
        ],
        cwd=seed,
        check=True,
    )
    rejected = publish()
    assert rejected.returncode != 0
    assert "not orphaned from main" in rejected.stderr
    assert (
        subprocess.run(
            ["git", "--git-dir", str(bare), "rev-parse", "refs/heads/main"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        == main_sha
    )
    assert (
        subprocess.run(
            ["git", "worktree", "list", "--porcelain"],
            cwd=clone,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.count("worktree ")
        == 1
    )
