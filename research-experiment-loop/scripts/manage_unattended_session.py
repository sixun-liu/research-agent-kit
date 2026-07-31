#!/usr/bin/env python3
"""Manage an explicit, local unattended research session contract."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from research_state_lib import (
    TERMINAL_EXPERIMENT_STATUSES,
    experiment_records,
    latest_experiment_state,
    utc_now,
)


RUNTIME_DIR = ".research-runtime"
STATE_FILE = "unattended-session.json"
REPLAN_OUTCOMES = {"resumed", "no_legal_candidate", "needs_user"}


def state_path(root: Path) -> Path:
    return root / RUNTIME_DIR / STATE_FILE


def load_state(root: Path, *, required: bool = True) -> dict[str, Any] | None:
    path = state_path(root)
    if not path.exists():
        if required:
            raise SystemExit("No unattended session is armed for this project")
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Invalid unattended session state: {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise SystemExit(f"Expected an object in unattended session state: {path}")
    return value


def write_state(root: Path, value: dict[str, Any]) -> None:
    directory = root / RUNTIME_DIR
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=directory,
        prefix=".unattended-",
        suffix=".json",
        delete=False,
    ) as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(state_path(root))


def active_experiment_ids(root: Path) -> list[str]:
    path = root / "research" / "experiments.jsonl"
    if not path.exists():
        return []
    experiments, events = experiment_records(root)
    active = []
    for experiment in experiments.values():
        latest = latest_experiment_state(experiment, events)
        if latest.get("status") not in TERMINAL_EXPERIMENT_STATUSES:
            active.append(str(latest.get("id")))
    return sorted(active)


def print_state(value: dict[str, Any] | None) -> None:
    if value is None:
        print(json.dumps({"status": "disarmed"}, ensure_ascii=False, indent=2))
        return
    print(json.dumps(value, ensure_ascii=False, indent=2))


def arm_command(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    existing = load_state(root, required=False)
    if existing and existing.get("status") in {"armed", "shutdown_scheduled"} and not args.replace:
        raise SystemExit("An unattended session is already active; disarm it or pass --replace")
    value = {
        "schema_version": 1,
        "project_root": str(root),
        "status": "armed",
        "armed_at": utc_now(),
        "goal_scope": args.goal_scope,
        "on_terminal": args.on_terminal,
        "grace_minutes": args.grace_minutes,
        "minimum_blocked_replans": args.minimum_blocked_replans,
        "deadline": args.deadline,
        "fallback_lanes": args.fallback,
        "note": args.note,
        "replans": [],
    }
    write_state(root, value)
    print_state(value)
    return 0


def status_command(args: argparse.Namespace) -> int:
    print_state(load_state(args.root.resolve(), required=False))
    return 0


def replan_command(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    value = load_state(root)
    assert value is not None
    if value.get("status") != "armed":
        raise SystemExit(f"Cannot record a replan while session status is {value.get('status')}")
    if args.outcome not in REPLAN_OUTCOMES:
        raise SystemExit(f"Unsupported replan outcome: {args.outcome}")
    if len(args.candidate) > 3:
        raise SystemExit("A replanning interrupt may retain at most three candidates")
    if args.outcome == "resumed":
        if not args.selected:
            raise SystemExit("--selected is required when a replanning interrupt resumes work")
        if args.selected not in args.candidate:
            raise SystemExit("--selected must exactly match one of the retained --candidate values")
    attempt = {
        "attempt": len(value.get("replans", [])) + 1,
        "created_at": utc_now(),
        "trigger": args.trigger,
        "summary": args.summary,
        "evidence": args.evidence,
        "candidates": args.candidate,
        "selected": args.selected,
        "outcome": args.outcome,
    }
    value.setdefault("replans", []).append(attempt)
    value["last_replan_at"] = attempt["created_at"]
    write_state(root, value)
    print_state(attempt)
    return 0


def cancel_shutdown(*, dry_run: bool) -> dict[str, Any]:
    command = [shutil.which("shutdown") or "/sbin/shutdown", "-c"]
    if dry_run:
        return {"command": command, "dry_run": True, "returncode": 0}
    completed = subprocess.run(command, text=True, capture_output=True, check=False)
    return {
        "command": command,
        "dry_run": False,
        "returncode": completed.returncode,
        "stdout": completed.stdout.strip(),
        "stderr": completed.stderr.strip(),
    }


def disarm_command(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    value = load_state(root, required=False)
    if value is None:
        print_state(None)
        return 0
    cancellation = None
    if value.get("status") == "shutdown_scheduled":
        cancellation = cancel_shutdown(dry_run=args.dry_run)
        if cancellation["returncode"] != 0:
            raise SystemExit(f"Failed to cancel scheduled shutdown: {cancellation['stderr']}")
    value["status"] = "disarmed"
    value["disarmed_at"] = utc_now()
    value["disarm_reason"] = args.reason
    if cancellation:
        value["shutdown_cancellation"] = cancellation
    write_state(root, value)
    print_state(value)
    return 0


def validate_blocked_replans(value: dict[str, Any]) -> None:
    minimum = int(value.get("minimum_blocked_replans", 2))
    replans = value.get("replans", [])
    if len(replans) < minimum:
        raise SystemExit(
            f"Goal blocked requires at least {minimum} recorded replanning interrupts; "
            f"found {len(replans)}"
        )
    terminal_outcomes = {"no_legal_candidate", "needs_user"}
    recent = replans[-minimum:]
    if any(record.get("outcome") not in terminal_outcomes for record in recent):
        raise SystemExit(
            "Goal blocked requires the most recent replanning interrupts to end without a legal "
            "candidate"
        )


def terminal_command(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    value = load_state(root)
    assert value is not None
    if value.get("status") != "armed":
        raise SystemExit(f"Cannot close unattended session while status is {value.get('status')}")
    if not args.checkpoint_confirmed or not args.no_active_processes:
        raise SystemExit(
            "Terminal handling requires --checkpoint-confirmed and --no-active-processes"
        )
    active = active_experiment_ids(root)
    if active:
        raise SystemExit(f"Active research experiments prevent terminal handling: {', '.join(active)}")
    if args.goal_status == "blocked":
        validate_blocked_replans(value)

    value["goal_status"] = args.goal_status
    value["terminal_reason"] = args.reason
    value["terminal_at"] = utc_now()
    if value.get("on_terminal") != "shutdown":
        value["status"] = "terminal_stay_on"
        write_state(root, value)
        print_state(value)
        return 0

    command = [
        shutil.which("shutdown") or "/sbin/shutdown",
        "-h",
        f"+{int(value.get('grace_minutes', 3))}",
    ]
    value["status"] = "shutdown_scheduled"
    value["shutdown_command"] = command
    value["shutdown_dry_run"] = args.dry_run
    write_state(root, value)
    if args.dry_run:
        print_state(value)
        return 0

    completed = subprocess.run(command, text=True, capture_output=True, check=False)
    value["shutdown_returncode"] = completed.returncode
    value["shutdown_stdout"] = completed.stdout.strip()
    value["shutdown_stderr"] = completed.stderr.strip()
    if completed.returncode != 0:
        value["status"] = "shutdown_failed"
        write_state(root, value)
        raise SystemExit(f"Failed to schedule shutdown: {completed.stderr.strip()}")
    write_state(root, value)
    print_state(value)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Manage an explicit unattended research and shutdown contract"
    )
    parser.add_argument("--root", type=Path, default=Path.cwd())
    subparsers = parser.add_subparsers(dest="command", required=True)

    arm = subparsers.add_parser("arm", help="arm an unattended session")
    arm.add_argument("--root", type=Path, default=argparse.SUPPRESS)
    arm.add_argument("--goal-scope", required=True)
    arm.add_argument("--on-terminal", choices=("stay_on", "shutdown"), default="stay_on")
    arm.add_argument("--grace-minutes", type=int, choices=range(1, 61), default=3)
    arm.add_argument("--minimum-blocked-replans", type=int, choices=range(1, 6), default=2)
    arm.add_argument("--deadline")
    arm.add_argument("--fallback", action="append", default=[])
    arm.add_argument("--note")
    arm.add_argument("--replace", action="store_true")
    arm.set_defaults(handler=arm_command)

    status = subparsers.add_parser("status", help="show the current unattended session")
    status.add_argument("--root", type=Path, default=argparse.SUPPRESS)
    status.set_defaults(handler=status_command)

    replan = subparsers.add_parser("replan", help="record one replanning interrupt")
    replan.add_argument("--root", type=Path, default=argparse.SUPPRESS)
    replan.add_argument("--trigger", required=True)
    replan.add_argument("--summary", required=True)
    replan.add_argument("--evidence", action="append", default=[])
    replan.add_argument("--candidate", action="append", default=[])
    replan.add_argument("--selected")
    replan.add_argument("--outcome", choices=sorted(REPLAN_OUTCOMES), required=True)
    replan.set_defaults(handler=replan_command)

    terminal = subparsers.add_parser("terminal", help="apply the armed terminal policy")
    terminal.add_argument("--root", type=Path, default=argparse.SUPPRESS)
    terminal.add_argument("--goal-status", choices=("complete", "blocked"), required=True)
    terminal.add_argument("--reason", required=True)
    terminal.add_argument("--checkpoint-confirmed", action="store_true")
    terminal.add_argument("--no-active-processes", action="store_true")
    terminal.add_argument("--dry-run", action="store_true")
    terminal.set_defaults(handler=terminal_command)

    disarm = subparsers.add_parser("disarm", help="cancel shutdown and disarm the session")
    disarm.add_argument("--root", type=Path, default=argparse.SUPPRESS)
    disarm.add_argument("--reason", required=True)
    disarm.add_argument("--dry-run", action="store_true")
    disarm.set_defaults(handler=disarm_command)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    return args.handler(args)


if __name__ == "__main__":
    raise SystemExit(main())
