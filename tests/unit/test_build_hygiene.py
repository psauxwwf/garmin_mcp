"""Exercise packaging safeguards without starting a server or contacting Garmin."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import pytest


REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("filename", ["garmin_email.txt", "garmin_password.txt"])
def test_documented_secret_files_are_gitignored(filename):
    result = subprocess.run(
        ["git", "check-ignore", "--no-index", f"secrets/{filename}"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr


def test_documented_secrets_directory_is_excluded_from_docker_context():
    patterns = (REPO_ROOT / ".dockerignore").read_text().splitlines()
    assert "secrets/" in patterns


def _executable(path, body):
    path.write_text(f"#!{sys.executable}\n" + body)
    path.chmod(0o755)


def test_task_runs_offline_tests_from_project_directory(tmp_path):
    project = tmp_path / "checkout"
    project.mkdir()
    shutil.copy(REPO_ROOT / "Taskfile.yml", project)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls = tmp_path / "calls.jsonl"
    _executable(
        bin_dir / "uv",
        "import json, pathlib, sys\n"
        f"project = pathlib.Path({str(project)!r})\n"
        f"calls = pathlib.Path({str(calls)!r})\n"
        "with calls.open('a') as out: out.write(json.dumps(sys.argv[1:]) + '\\n')\n"
        "assert pathlib.Path.cwd() == project\n"
        "assert sys.argv[1:] == ['run', 'pytest', 'tests/unit', 'tests/integration', '-q', '-p', 'no:cacheprovider', '-x']\n",
    )
    result = subprocess.run(
        ["task", "--taskfile", str(project / "Taskfile.yml"), "test", "--", "-x"],
        cwd=tmp_path,
        env={**os.environ, "PATH": str(bin_dir) + os.pathsep + os.environ["PATH"]},
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert len(calls.read_text().splitlines()) == 1


@pytest.mark.parametrize(
    "case", ["success", "missing_version", "missing_binary", "gh_error"]
)
def test_release_task_uses_existing_binary_without_publishing(tmp_path, case):
    project = tmp_path / "checkout"
    project.mkdir()
    shutil.copy(REPO_ROOT / "Taskfile.yml", project)
    dist = project / "dist"
    dist.mkdir()
    if case != "missing_binary":
        binary = dist / "garmin-mcp"
        binary.write_bytes(b"existing binary")
        binary.chmod(0o755)

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls = tmp_path / "gh.json"
    _executable(
        bin_dir / "git",
        "import sys\n"
        "if sys.argv[1:] in (['rev-parse', '--verify', 'HEAD'], ['rev-parse', 'HEAD']):\n"
        "    print('a' * 40)\n"
        "elif sys.argv[1:] != ['check-ref-format', 'refs/tags/v1.2.3']:\n"
        "    raise SystemExit(1)\n",
    )
    _executable(
        bin_dir / "gh",
        "import json, os, pathlib, sys, tarfile\n"
        "args = sys.argv[1:]\n"
        "assert args[:3] == ['release', 'create', 'v1.2.3']\n"
        "assert args[4:] == ['--target', 'a' * 40, '--generate-notes']\n"
        "with tarfile.open(args[3], 'r:gz') as archive:\n"
        "    assert archive.getnames() == ['garmin-mcp']\n"
        "    assert archive.extractfile('garmin-mcp').read() == b'existing binary'\n"
        f"pathlib.Path({str(calls)!r}).write_text(json.dumps(args))\n"
        "if os.environ.get('TEST_GH_ERROR'): raise SystemExit(9)\n",
    )
    env = {**os.environ, "PATH": str(bin_dir) + os.pathsep + os.environ["PATH"]}
    env.pop("VERSION", None)
    env.pop("RELEASE_VERSION", None)
    if case == "gh_error":
        env["TEST_GH_ERROR"] = "1"
    command = ["task", "--taskfile", str(project / "Taskfile.yml"), "release"]
    if case != "missing_version":
        command.append("VERSION=v1.2.3")
    result = subprocess.run(
        command, cwd=tmp_path, env=env, capture_output=True, text=True, timeout=10
    )

    assert (result.returncode == 0) == (case == "success"), result.stderr
    assert calls.exists() == (case in {"success", "gh_error"})
    if calls.exists():
        archive_path = Path(json.loads(calls.read_text())[3])
        assert not archive_path.exists()


def _installation_step():
    workflow = (REPO_ROOT / ".github" / "workflows" / "pr-validation.yml").read_text()
    step = workflow.split("    - name: Test package installation\n", 1)[1]
    step = step.split("\n  pr-info:", 1)[0]
    lines = step.split("      run: |\n", 1)[1].splitlines()
    commands = []
    for line in lines:
        if line and not line.startswith("        "):
            break
        commands.append(line[8:])
    return step, "\n".join(commands)


@pytest.mark.parametrize("failure", ["", "help", "import"])
def test_installation_smoke_fails_on_errors_without_starting_server(tmp_path, failure):
    step, commands = _installation_step()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls = tmp_path / "calls.jsonl"
    _executable(
        bin_dir / "uv",
        "import json, os, pathlib, subprocess, sys\n"
        f"calls = pathlib.Path({str(calls)!r})\n"
        "with calls.open('a') as output: output.write(json.dumps(sys.argv[1:]) + '\\n')\n"
        "args = sys.argv[1:]\n"
        "if args in (['python', 'install', '3.13'], ['sync']): raise SystemExit(0)\n"
        "if args == ['run', 'garmin-mcp-auth', '--help']:\n"
        "    raise SystemExit(7 if os.environ['SMOKE_FAILURE'] == 'help' else 0)\n"
        "if args[:3] == ['run', 'python', '-c']:\n"
        "    if os.environ['SMOKE_FAILURE'] == 'import': raise SystemExit(8)\n"
        "    raise SystemExit(subprocess.run([sys.executable, *args[2:]]).returncode)\n"
        "raise SystemExit('unexpected invocation, including server startup: ' + repr(args))\n",
    )
    result = subprocess.run(
        ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", commands],
        cwd=REPO_ROOT,
        env={
            **os.environ,
            "PATH": str(bin_dir) + os.pathsep + os.environ["PATH"],
            "SMOKE_FAILURE": failure,
        },
        capture_output=True,
        text=True,
        timeout=20,
    )
    invocations = [json.loads(line) for line in calls.read_text().splitlines()]
    assert ["run", "garmin-mcp", "--help"] not in invocations
    assert re.search(r"timeout-minutes: [1-9]\d*", step)
    assert (result.returncode != 0) if failure else (result.returncode == 0), (
        result.stderr
    )
