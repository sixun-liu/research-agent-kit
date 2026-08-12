#!/usr/bin/env python3
"""Read-only syntax, whitespace, and configured checks for research code."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml


RISK_LEVELS = ("low", "analysis", "runtime")
MANUAL_OBLIGATIONS = {
    "low": [
        "The script ran once on the smallest real or fixture input and produced validated nonempty output.",
        "Generated outputs use a new path or require an explicit overwrite flag.",
        "Evidence-facing derivatives retain source paths, selection policy, and hashes.",
    ],
    "analysis": [
        "Metric units, windows, aggregation, seeds, and missing-value behavior are asserted.",
        "Headline numbers have a fixed fixture or an independent recomputation path.",
        "Boundary cases cover empty, partial, non-finite, and terminal inputs where applicable.",
    ],
    "runtime": [
        "Refactors and behavior changes are separate commits with a behavior anchor for parity.",
        "Compatibility or diagnostic patches are default-off and recorded in expanded config.",
        "A smallest-cost smoke verifies the expected action before formal compute.",
        "Algorithm changes include a mechanism-level check such as gradient, loss, or transition parity.",
    ],
}


def run(
    command: list[str],
    *,
    cwd: Path,
    timeout: int | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=cwd,
        text=True,
        capture_output=True,
        check=False,
        timeout=timeout,
    )


def git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return run(["git", "-C", str(root), *args], cwd=root)


def source_files(root: Path) -> list[Path]:
    result = subprocess.run(
        [
            "git",
            "-C",
            str(root),
            "ls-files",
            "--cached",
            "--others",
            "--exclude-standard",
            "-z",
        ],
        capture_output=True,
        check=False,
    )
    if result.returncode:
        return []
    return sorted(
        root / os.fsdecode(value)
        for value in result.stdout.split(b"\0")
        if value
        and (root / os.fsdecode(value)).is_file()
        and not (root / os.fsdecode(value)).is_symlink()
    )


def script_kind(path: Path) -> str | None:
    if path.suffix == ".py":
        return "python"
    if path.suffix == ".sh":
        return "shell"
    try:
        with path.open("rb") as handle:
            first_line = handle.readline(256)
    except OSError:
        return None
    if first_line.startswith(b"#!") and b"python" in first_line.lower():
        return "python"
    if first_line.startswith(b"#!") and any(
        shell in first_line.lower()
        for shell in (b"bash", b"/sh", b" sh", b" zsh", b"/zsh")
    ):
        return "shell"
    return None


def relative(root: Path, path: Path) -> str:
    return str(path.relative_to(root))


def check_python(root: Path, paths: list[Path]) -> tuple[dict[str, Any], list[str]]:
    failures = []
    for path in paths:
        try:
            compile(path.read_bytes(), str(path), "exec")
        except (OSError, SyntaxError, UnicodeError) as error:
            failures.append(f"{relative(root, path)}: {error}")
    return (
        {"name": "python_syntax", "files": len(paths), "passed": not failures},
        failures,
    )


def check_shell(root: Path, paths: list[Path]) -> tuple[dict[str, Any], list[str]]:
    failures = []
    if paths and not shutil.which("bash"):
        failures.append("bash is unavailable; shell syntax was not checked")
    else:
        for path in paths:
            result = run(["bash", "-n", str(path)], cwd=root)
            if result.returncode:
                detail = (result.stderr or result.stdout).strip()
                failures.append(f"{relative(root, path)}: {detail or 'bash -n failed'}")
    return (
        {"name": "shell_syntax", "files": len(paths), "passed": not failures},
        failures,
    )

def check_whitespace(root: Path) -> tuple[list[dict[str, Any]], list[str]]:
    checks = []
    failures = []
    for name, arguments in (
        ("unstaged_whitespace", ("diff", "--check")),
        ("staged_whitespace", ("diff", "--cached", "--check")),
    ):
        result = git(root, *arguments)
        passed = result.returncode == 0
        checks.append({"name": name, "passed": passed})
        if not passed:
            detail = (result.stdout or result.stderr).strip()
            failures.append(f"{name}: {detail or 'git diff --check failed'}")
    return checks, failures


def load_config(path: Path) -> dict[str, Any]:
    value = yaml.safe_load(path.read_text(encoding="utf-8"))
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError("code quality config must be a mapping")
    if value.get("schema_version") != 1:
        raise ValueError("code quality config requires schema_version: 1")
    return value


def validate_commands(config: dict[str, Any]) -> list[dict[str, Any]]:
    commands = config.get("commands", [])
    if not isinstance(commands, list):
        raise ValueError("commands must be a list")
    validated = []
    names: set[str] = set()
    for index, item in enumerate(commands):
        if not isinstance(item, dict):
            raise ValueError(f"commands[{index}] must be a mapping")
        name = item.get("name")
        command = item.get("command")
        risks = item.get("risk_levels", list(RISK_LEVELS))
        timeout = item.get("timeout_seconds", 300)
        if not isinstance(name, str) or not name.strip() or name in names:
            raise ValueError(f"commands[{index}].name must be unique and non-empty")
        if not isinstance(command, list) or not command or not all(
            isinstance(value, str) and value for value in command
        ):
            raise ValueError(f"commands[{index}].command must be a non-empty argv list")
        if not isinstance(risks, list) or not risks or any(value not in RISK_LEVELS for value in risks):
            raise ValueError(f"commands[{index}].risk_levels must use {RISK_LEVELS}")
        if not isinstance(timeout, int) or timeout < 1:
            raise ValueError(f"commands[{index}].timeout_seconds must be a positive integer")
        names.add(name)
        validated.append(
            {"name": name, "command": command, "risk_levels": risks, "timeout_seconds": timeout}
        )
    return validated


def run_project_commands(
    root: Path,
    commands: list[dict[str, Any]],
    risk_level: str,
    max_command_seconds: int,
    skip: bool,
) -> tuple[list[dict[str, Any]], list[str]]:
    def output_tail(value: str | bytes | None) -> str:
        if isinstance(value, bytes):
            value = value.decode("utf-8", errors="replace")
        return (value or "")[-4000:]

    records = []
    failures = []
    for item in commands:
        if risk_level not in item["risk_levels"]:
            continue
        record = {
            "name": item["name"],
            "command": item["command"],
            "configured_timeout_seconds": item["timeout_seconds"],
        }
        if skip:
            record.update({"status": "skipped", "passed": None})
            records.append(record)
            continue
        timeout = min(item["timeout_seconds"], max_command_seconds)
        record["effective_timeout_seconds"] = timeout
        try:
            result = run(item["command"], cwd=root, timeout=timeout)
            record.update(
                {
                    "status": "passed" if result.returncode == 0 else "failed",
                    "passed": result.returncode == 0,
                    "returncode": result.returncode,
                    "stdout_tail": output_tail(result.stdout),
                    "stderr_tail": output_tail(result.stderr),
                }
            )
        except subprocess.TimeoutExpired as error:
            record.update(
                {
                    "status": "timed_out",
                    "passed": False,
                    "stdout_tail": output_tail(error.stdout),
                    "stderr_tail": output_tail(error.stderr),
                }
            )
        except OSError as error:
            record.update(
                {
                    "status": "launch_error",
                    "passed": False,
                    "stdout_tail": "",
                    "stderr_tail": str(error),
                }
            )
        records.append(record)
        if record["passed"] is False:
            failures.append(f"project command failed: {item['name']} ({record['status']})")
    return records, failures


def obligations(risk_level: str) -> list[str]:
    result = list(MANUAL_OBLIGATIONS["low"])
    if risk_level in {"analysis", "runtime"}:
        result.extend(MANUAL_OBLIGATIONS["analysis"])
    if risk_level == "runtime":
        result.extend(MANUAL_OBLIGATIONS["runtime"])
    return result


def audit(args: argparse.Namespace) -> dict[str, Any]:
    root = args.root.resolve()
    errors: list[str] = []
    warnings: list[str] = []
    if not root.is_dir():
        errors.append(f"project root does not exist: {root}")
        return {
            "root": str(root),
            "errors": errors,
            "warnings": warnings,
            "ok": False,
            "strict_ok": False,
        }

    git_root_result = git(root, "rev-parse", "--show-toplevel")
    if git_root_result.returncode:
        errors.append("project root is not inside a Git repository")
        return {
            "root": str(root),
            "errors": errors,
            "warnings": warnings,
            "ok": False,
            "strict_ok": False,
        }
    git_root = Path(git_root_result.stdout.strip()).resolve()
    if git_root != root:
        errors.append(f"project root must be the Git root for code checks: {git_root}")

    config_path = (
        args.config.resolve()
        if args.config and args.config.is_absolute()
        else root / args.config
        if args.config
        else root / "research" / "code_quality.yaml"
    )
    config: dict[str, Any] = {}
    commands: list[dict[str, Any]] = []
    if config_path.is_file():
        try:
            config = load_config(config_path)
            commands = validate_commands(config)
        except (OSError, UnicodeError, yaml.YAMLError, ValueError) as error:
            errors.append(f"invalid code quality config {config_path}: {error}")
    elif args.config:
        errors.append(f"code quality config does not exist: {config_path}")

    risk_level = args.risk_level or config.get("risk_level", "low")
    if risk_level not in RISK_LEVELS:
        errors.append(f"risk_level must be one of: {', '.join(RISK_LEVELS)}")
        risk_level = "low"

    paths = source_files(root) if not errors else []
    python_paths = [path for path in paths if script_kind(path) == "python"]
    shell_paths = [path for path in paths if script_kind(path) == "shell"]
    built_in_checks = []
    python_record, python_failures = check_python(root, python_paths)
    shell_record, shell_failures = check_shell(root, shell_paths)
    whitespace_records, whitespace_failures = check_whitespace(root)
    built_in_checks.extend([python_record, shell_record, *whitespace_records])
    errors.extend(f"Python syntax: {value}" for value in python_failures)
    errors.extend(f"Shell syntax: {value}" for value in shell_failures)
    errors.extend(whitespace_failures)

    command_records, command_failures = run_project_commands(
        root,
        commands,
        risk_level,
        args.max_command_seconds,
        args.skip_project_commands,
    )
    errors.extend(command_failures)
    applicable_commands = [item for item in commands if risk_level in item["risk_levels"]]
    if risk_level in {"analysis", "runtime"} and not applicable_commands:
        warnings.append(
            f"{risk_level} risk has no configured project validation command; syntax checks alone do not validate scientific behavior"
        )
    if args.skip_project_commands and applicable_commands:
        warnings.append("configured project validation commands were skipped")

    return {
        "schema_version": 1,
        "root": str(root),
        "git_root": str(git_root),
        "risk_level": risk_level,
        "config": str(config_path) if config_path.is_file() else None,
        "scanned": {
            "candidate_files": len(paths),
            "python_files": len(python_paths),
            "shell_files": len(shell_paths),
        },
        "built_in_checks": built_in_checks,
        "project_commands": command_records,
        "manual_obligations": obligations(risk_level),
        "errors": errors,
        "warnings": warnings,
        "ok": not errors,
        "strict_ok": not errors and not warnings,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--risk-level", choices=RISK_LEVELS)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--skip-project-commands", action="store_true")
    parser.add_argument("--max-command-seconds", type=int, default=300)
    parser.add_argument("--strict", action="store_true", help="Treat advisory warnings as failure")
    parser.add_argument("--json", action="store_true", dest="json_output")
    args = parser.parse_args()
    if args.max_command_seconds < 1:
        raise SystemExit("--max-command-seconds must be positive")
    result = audit(args)
    if args.json_output:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"Research code checks: {result['root']}")
        print(f"Risk: {result.get('risk_level', '-')} | config: {result.get('config') or 'none'}")
        scanned = result.get("scanned", {})
        print(
            f"Scanned: Python {scanned.get('python_files', 0)}, "
            f"Shell {scanned.get('shell_files', 0)}"
        )
        for check in result.get("built_in_checks", []):
            status = "PASS" if check["passed"] else "FAIL"
            print(f"{status}: {check['name']}")
        for check in result.get("project_commands", []):
            print(f"{str(check['status']).upper()}: project command {check['name']}")
        print(f"Errors: {len(result['errors'])}; warnings: {len(result['warnings'])}")
        for value in result["errors"]:
            print(f"ERROR: {value}")
        for value in result["warnings"]:
            print(f"WARN: {value}")
        print("Manual obligations:")
        for value in result.get("manual_obligations", []):
            print(f"- {value}")
    return int(bool(result["errors"] or (args.strict and result["warnings"])))


if __name__ == "__main__":
    raise SystemExit(main())
