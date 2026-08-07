from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL_ROOT / "scripts"


class EfficiencyMonitorTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tempdir.name)
        self.fake_smi = self.root / "fake-nvidia-smi.py"
        self.fake_smi.write_text(
            "#!/usr/bin/env python3\n"
            "import os, sys\n"
            "if any(value.startswith('--query-gpu=') for value in sys.argv):\n"
            "    print('0, Fake GPU, GPU-fake, 999.0, 10, N/A, 512, 1024, 20, 40')\n"
            "elif any(value.startswith('--query-compute-apps=') for value in sys.argv):\n"
            "    pid = os.environ.get('FAKE_TARGET_PID')\n"
            "    if pid:\n"
            "        print(f'{pid}, 123')\n",
            encoding="utf-8",
        )
        self.fake_smi.chmod(0o755)
        self.processes: list[subprocess.Popen[str]] = []

    def tearDown(self) -> None:
        for process in reversed(self.processes):
            if process.poll() is None:
                process.kill()
            process.wait(timeout=2)
        self.tempdir.cleanup()

    def start_target(self, code: str) -> subprocess.Popen[str]:
        process = subprocess.Popen([sys.executable, "-c", code], text=True)
        self.processes.append(process)
        return process

    def test_target_completes_without_signal_or_control(self) -> None:
        ready = self.root / "target.ready"
        completed = self.root / "target.completed"
        signaled = self.root / "target.signaled"
        target_code = (
            "import pathlib, signal, time\n"
            f"ready=pathlib.Path({str(ready)!r})\n"
            f"completed=pathlib.Path({str(completed)!r})\n"
            f"signaled=pathlib.Path({str(signaled)!r})\n"
            "signal.signal(signal.SIGTERM, lambda *_: signaled.write_text('term'))\n"
            "signal.signal(signal.SIGINT, lambda *_: signaled.write_text('int'))\n"
            "ready.write_text('ready')\n"
            "time.sleep(0.35)\n"
            "completed.write_text('completed')\n"
        )
        target = self.start_target(target_code)
        deadline = time.time() + 2
        while not ready.exists() and time.time() < deadline:
            time.sleep(0.01)
        self.assertTrue(ready.exists())
        output = self.root / "efficiency-normal"
        environment = dict(os.environ, FAKE_TARGET_PID=str(target.pid))
        monitor_started = time.monotonic()
        subprocess.run(
            [
                sys.executable,
                str(SCRIPTS / "researchctl.py"),
                "efficiency",
                "--pid",
                str(target.pid),
                "--label",
                "unit-target",
                "--output-dir",
                str(output),
                "--interval-s",
                "5",
                "--nvidia-smi",
                str(self.fake_smi),
            ],
            env=environment,
            text=True,
            capture_output=True,
            check=True,
        )
        monitor_wall_s = time.monotonic() - monitor_started
        self.assertEqual(target.wait(timeout=2), 0)
        self.assertTrue(completed.exists())
        self.assertFalse(signaled.exists())
        self.assertLess(monitor_wall_s, 2.0)
        summary = json.loads((output / "efficiency_summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["observer_mode"], "attach-only")
        self.assertEqual(summary["termination"]["reason"], "target_exited")
        self.assertTrue(summary["termination"]["target_was_never_signaled_or_controlled"])
        self.assertEqual(summary["gpu"]["process_memory_peak_mib"], 123.0)
        self.assertIsNone(summary["gpu"]["memory_controller_util_median_pct"])
        self.assertLess(summary["timing"]["monitor_wall_s"], 2.0)

    def test_stopping_monitor_leaves_target_running(self) -> None:
        target = self.start_target("import time; time.sleep(5)")
        output = self.root / "efficiency-stopped"
        monitor = subprocess.Popen(
            [
                sys.executable,
                str(SCRIPTS / "researchctl.py"),
                "efficiency",
                "--pid",
                str(target.pid),
                "--label",
                "signal-boundary",
                "--output-dir",
                str(output),
                "--interval-s",
                "0.05",
                "--nvidia-smi",
                str(self.fake_smi),
            ],
            text=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.processes.append(monitor)
        deadline = time.time() + 2
        while not (output / "monitor_start.json").exists() and time.time() < deadline:
            time.sleep(0.01)
        self.assertTrue((output / "monitor_start.json").exists())
        monitor.send_signal(signal.SIGTERM)
        self.assertEqual(monitor.wait(timeout=2), 0)
        self.assertIsNone(target.poll())
        summary = json.loads((output / "efficiency_summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["termination"]["reason"], "monitor_signal")
        self.assertEqual(summary["termination"]["monitor_received_signals"], [signal.SIGTERM])


if __name__ == "__main__":
    unittest.main()
