from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_ROOT / "scripts" / "manage_unattended_session.py"
RESEARCHCTL = SKILL_ROOT / "scripts" / "researchctl.py"


class UnattendedSessionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tempdir.name)

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def run_script(self, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--root", str(self.root), *args],
            text=True,
            capture_output=True,
            check=check,
        )

    def load_state(self) -> dict:
        path = self.root / ".research-runtime" / "unattended-session.json"
        return json.loads(path.read_text(encoding="utf-8"))

    def arm(self, *extra: str) -> None:
        self.run_script("arm", "--goal-scope", "close the current research stage", *extra)

    def record_failed_replan(self, number: int) -> None:
        self.run_script(
            "replan",
            "--trigger",
            f"route {number} closed",
            "--summary",
            "reviewed evidence and found no legal candidate",
            "--evidence",
            f"EXP-{number:04d}",
            "--outcome",
            "no_legal_candidate",
        )

    def test_researchctl_dispatch_accepts_default_root_before_subcommand(self) -> None:
        completed = subprocess.run(
            [sys.executable, str(RESEARCHCTL), "unattended", "status"],
            cwd=self.root,
            text=True,
            capture_output=True,
            check=True,
        )
        self.assertEqual(json.loads(completed.stdout)["status"], "disarmed")

    def test_blocked_requires_two_recent_unsuccessful_replans(self) -> None:
        self.arm("--on-terminal", "shutdown")
        self.record_failed_replan(1)
        blocked = self.run_script(
            "terminal",
            "--goal-status",
            "blocked",
            "--reason",
            "no route remains",
            "--checkpoint-confirmed",
            "--no-active-processes",
            "--dry-run",
            check=False,
        )
        self.assertNotEqual(blocked.returncode, 0)
        self.assertIn("at least 2", blocked.stderr)

        self.record_failed_replan(2)
        self.run_script(
            "terminal",
            "--goal-status",
            "blocked",
            "--reason",
            "no route remains",
            "--checkpoint-confirmed",
            "--no-active-processes",
            "--dry-run",
        )
        state = self.load_state()
        self.assertEqual(state["status"], "shutdown_scheduled")
        self.assertTrue(state["shutdown_dry_run"])

    def test_resumed_replan_prevents_blocked_terminal(self) -> None:
        self.arm("--on-terminal", "shutdown")
        self.record_failed_replan(1)
        self.run_script(
            "replan",
            "--trigger",
            "new structural clue",
            "--summary",
            "selected a signed-influence probe",
            "--candidate",
            "signed influence",
            "--selected",
            "signed influence",
            "--outcome",
            "resumed",
        )
        blocked = self.run_script(
            "terminal",
            "--goal-status",
            "blocked",
            "--reason",
            "incorrect early block",
            "--checkpoint-confirmed",
            "--no-active-processes",
            "--dry-run",
            check=False,
        )
        self.assertNotEqual(blocked.returncode, 0)
        self.assertIn("most recent replanning interrupts", blocked.stderr)

    def test_active_experiment_fails_closed(self) -> None:
        research = self.root / "research"
        research.mkdir()
        (research / "experiments.jsonl").write_text(
            json.dumps(
                {
                    "record_type": "experiment",
                    "id": "EXP-0001",
                    "status": "running",
                    "created_at": "2026-01-01T00:00:00Z",
                }
            )
            + "\n",
            encoding="utf-8",
        )
        self.arm()
        completed = self.run_script(
            "terminal",
            "--goal-status",
            "complete",
            "--reason",
            "stage complete",
            "--checkpoint-confirmed",
            "--no-active-processes",
            check=False,
        )
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("EXP-0001", completed.stderr)

    def test_complete_can_stay_on_without_replanning(self) -> None:
        self.arm()
        self.run_script(
            "terminal",
            "--goal-status",
            "complete",
            "--reason",
            "stage complete",
            "--checkpoint-confirmed",
            "--no-active-processes",
        )
        self.assertEqual(self.load_state()["status"], "terminal_stay_on")

    def test_disarm_cancels_dry_run_shutdown_state(self) -> None:
        self.arm("--on-terminal", "shutdown")
        self.run_script(
            "terminal",
            "--goal-status",
            "complete",
            "--reason",
            "stage complete",
            "--checkpoint-confirmed",
            "--no-active-processes",
            "--dry-run",
        )
        self.run_script("disarm", "--reason", "user returned", "--dry-run")
        state = self.load_state()
        self.assertEqual(state["status"], "disarmed")
        self.assertEqual(state["shutdown_cancellation"]["returncode"], 0)


if __name__ == "__main__":
    unittest.main()
