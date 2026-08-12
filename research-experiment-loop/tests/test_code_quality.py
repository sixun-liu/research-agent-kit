from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml


SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL_ROOT / "scripts"


class ResearchCodeQualityTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tempdir.name)
        self.run_command("git", "init", "-q", str(self.root))
        self.run_command("git", "-C", str(self.root), "config", "user.name", "code-test")
        self.run_command(
            "git",
            "-C",
            str(self.root),
            "config",
            "user.email",
            "code-test@example.invalid",
        )
        (self.root / "valid.py").write_text("VALUE = 1\n", encoding="utf-8")
        (self.root / "valid.sh").write_text("#!/usr/bin/env bash\nset -euo pipefail\n", encoding="utf-8")
        (self.root / "env-sh").write_text("#!/usr/bin/env sh\nset -eu\n", encoding="utf-8")
        self.run_command(
            "git", "-C", str(self.root), "add", "valid.py", "valid.sh", "env-sh"
        )
        self.run_command("git", "-C", str(self.root), "commit", "-q", "-m", "init")

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def run_command(
        self, *command: str, check: bool = True
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(command, text=True, capture_output=True, check=check)

    def run_code(self, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        return self.run_command(
            sys.executable,
            str(SCRIPTS / "audit_research_code.py"),
            "--root",
            str(self.root),
            *args,
            check=check,
        )

    def write_config(self, value: dict) -> None:
        research = self.root / "research"
        research.mkdir(exist_ok=True)
        (research / "code_quality.yaml").write_text(
            yaml.safe_dump(value, sort_keys=False), encoding="utf-8"
        )

    def test_low_risk_builtin_checks_are_clean_and_read_only(self) -> None:
        before = self.run_command(
            "git", "-C", str(self.root), "status", "--porcelain=v1", "-z"
        ).stdout
        completed = self.run_code("--risk-level", "low", "--strict", "--json")
        value = json.loads(completed.stdout)
        self.assertTrue(value["strict_ok"])
        self.assertEqual(value["scanned"]["python_files"], 1)
        self.assertEqual(value["scanned"]["shell_files"], 2)
        self.assertEqual(value["project_commands"], [])
        after = self.run_command(
            "git", "-C", str(self.root), "status", "--porcelain=v1", "-z"
        ).stdout
        self.assertEqual(before, after)
        self.assertFalse((self.root / "__pycache__").exists())

    def test_untracked_python_and_shell_syntax_failures_are_reported(self) -> None:
        (self.root / "broken.py").write_text("def broken(:\n", encoding="utf-8")
        (self.root / "broken.sh").write_text("#!/usr/bin/env bash\nif true; then\n", encoding="utf-8")
        completed = self.run_code("--risk-level", "low", "--json", check=False)
        self.assertEqual(completed.returncode, 1)
        value = json.loads(completed.stdout)
        self.assertFalse(value["ok"])
        self.assertTrue(any("broken.py" in item for item in value["errors"]))
        self.assertTrue(any("broken.sh" in item for item in value["errors"]))

    def test_analysis_strict_requires_a_configured_behavior_check(self) -> None:
        non_strict = self.run_code("--risk-level", "analysis", "--json")
        value = json.loads(non_strict.stdout)
        self.assertTrue(value["ok"])
        self.assertFalse(value["strict_ok"])
        self.assertTrue(any("syntax checks alone" in item for item in value["warnings"]))
        strict = self.run_code("--risk-level", "analysis", "--strict", check=False)
        self.assertEqual(strict.returncode, 1)

    def test_configured_commands_are_argv_and_selected_by_risk(self) -> None:
        self.write_config(
            {
                "schema_version": 1,
                "risk_level": "analysis",
                "commands": [
                    {
                        "name": "fixture",
                        "command": [sys.executable, "-c", "assert 2 + 2 == 4"],
                        "risk_levels": ["analysis", "runtime"],
                        "timeout_seconds": 10,
                    },
                    {
                        "name": "runtime-only",
                        "command": [sys.executable, "-c", "raise SystemExit(9)"],
                        "risk_levels": ["runtime"],
                        "timeout_seconds": 10,
                    },
                ],
            }
        )
        completed = self.run_code("--strict", "--json")
        value = json.loads(completed.stdout)
        self.assertTrue(value["strict_ok"])
        self.assertEqual([item["name"] for item in value["project_commands"]], ["fixture"])
        self.assertEqual(value["project_commands"][0]["command"][0], sys.executable)

    def test_string_command_is_rejected_instead_of_using_a_shell(self) -> None:
        self.write_config(
            {
                "schema_version": 1,
                "risk_level": "low",
                "commands": [{"name": "unsafe", "command": "touch should-not-exist"}],
            }
        )
        completed = self.run_code("--json", check=False)
        self.assertEqual(completed.returncode, 1)
        value = json.loads(completed.stdout)
        self.assertTrue(any("argv list" in item for item in value["errors"]))
        self.assertFalse((self.root / "should-not-exist").exists())

    def test_relative_explicit_config_is_resolved_from_project_root(self) -> None:
        config = self.root / "quality.yaml"
        config.write_text(
            yaml.safe_dump({"schema_version": 1, "risk_level": "low", "commands": []}),
            encoding="utf-8",
        )
        completed = self.run_code("--config", "quality.yaml", "--strict", "--json")
        value = json.loads(completed.stdout)
        self.assertTrue(value["strict_ok"])
        self.assertEqual(value["config"], str(config))

    def test_failed_and_skipped_project_commands_are_visible(self) -> None:
        self.write_config(
            {
                "schema_version": 1,
                "risk_level": "analysis",
                "commands": [
                    {
                        "name": "failing-fixture",
                        "command": [sys.executable, "-c", "raise SystemExit(3)"],
                        "risk_levels": ["analysis"],
                    }
                ],
            }
        )
        failed = self.run_code("--json", check=False)
        self.assertEqual(failed.returncode, 1)
        failed_value = json.loads(failed.stdout)
        self.assertEqual(failed_value["project_commands"][0]["status"], "failed")
        skipped = self.run_code("--skip-project-commands", "--json")
        skipped_value = json.loads(skipped.stdout)
        self.assertTrue(skipped_value["ok"])
        self.assertFalse(skipped_value["strict_ok"])
        self.assertEqual(skipped_value["project_commands"][0]["status"], "skipped")

    def test_missing_project_command_returns_structured_failure(self) -> None:
        self.write_config(
            {
                "schema_version": 1,
                "risk_level": "analysis",
                "commands": [
                    {
                        "name": "missing-tool",
                        "command": ["definitely-not-a-real-research-command"],
                        "risk_levels": ["analysis"],
                    }
                ],
            }
        )
        completed = self.run_code("--json", check=False)
        self.assertEqual(completed.returncode, 1)
        value = json.loads(completed.stdout)
        self.assertEqual(value["project_commands"][0]["status"], "launch_error")
        self.assertTrue(any("missing-tool" in item for item in value["errors"]))


if __name__ == "__main__":
    unittest.main()
