#!/usr/bin/env python3
"""Shared helpers for the research experiment lifecycle commands."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any


REGISTRIES = {
    "experiments.jsonl": "EXP",
    "insights.jsonl": "I",
    "claims.jsonl": "C",
    "artifacts.jsonl": "ART",
}
TERMINAL_EXPERIMENT_STATUSES = {"complete", "archived", "blocked"}
VALID_CONFIRMATIONS = {"pending", "confirmed", "disagreed", "not_required"}
VALID_STAGES = {
    "understanding",
    "reproduction",
    "exploration",
    "attack",
    "convergence",
    "writing",
    "complete",
}
VALID_DECISIONS = {
    "promote",
    "promising_unresolved",
    "needs_more_evidence",
    "negative",
    "inconclusive",
    "invalid_provenance",
}
VALID_WORK_MODES = {"theory", "practice", "mixed", "instrumentation"}
VALID_PROGRESS_TYPES = {"metric", "uncertainty_reduction", "route_closed", "efficiency", "none"}
VALID_TASK_ACTIONS = {
    "INTEGRITY",
    "BREAKTHROUGH",
    "REFLECT",
    "INTUITION",
    "THEORY_SYNC",
    "PRACTICE_SYNC",
    "SYNTHESIS",
    "HUMAN_REVIEW",
    "EFFICIENCY_REVIEW",
}
TERMINAL_TASK_STATUSES = {"complete", "cancelled", "waived", "merged"}
VALID_TASK_EVENT_STATUSES = TERMINAL_TASK_STATUSES | {"deferred"}


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_utc(value: str) -> dt.datetime:
    parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def elapsed_hours(start: str, end: str | None = None) -> float:
    end_value = parse_utc(end) if end else dt.datetime.now(dt.timezone.utc)
    return max(0.0, (end_value - parse_utc(start)).total_seconds() / 3600.0)


def load_yaml(path: Path) -> dict[str, Any]:
    try:
        import yaml
    except ImportError as exc:
        raise SystemExit("PyYAML is required for research state commands") from exc
    value = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise SystemExit(f"Expected a YAML mapping: {path}")
    return value


def write_yaml(path: Path, value: dict[str, Any]) -> None:
    try:
        import yaml
    except ImportError as exc:
        raise SystemExit("PyYAML is required for research state commands") from exc
    path.write_text(
        yaml.safe_dump(value, allow_unicode=True, sort_keys=False, width=1000),
        encoding="utf-8",
    )


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError as exc:
            raise SystemExit(f"{path}:{number}: invalid JSON: {exc}") from exc
        if not isinstance(value, dict):
            raise SystemExit(f"{path}:{number}: expected an object")
        records.append(value)
    return records


def append_jsonl(path: Path, record: dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")


def next_id(path: Path, prefix: str) -> str:
    maximum = 0
    for record in load_jsonl(path):
        value = str(record.get("id", ""))
        if not value.startswith(f"{prefix}-"):
            continue
        suffix = value.removeprefix(f"{prefix}-")
        if suffix.isdigit():
            maximum = max(maximum, int(suffix))
    return f"{prefix}-{maximum + 1:04d}"


def experiment_records(root: Path) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    records = load_jsonl(root / "research" / "experiments.jsonl")
    experiments = {
        str(record["id"]): record
        for record in records
        if record.get("record_type") == "experiment" and record.get("id")
    }
    events = [record for record in records if record.get("record_type") == "experiment_event"]
    return experiments, events


def task_records(root: Path) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    path = root / "research" / "tasks.jsonl"
    if not path.exists():
        return {}, []
    records = load_jsonl(path)
    tasks = {
        str(record["id"]): record
        for record in records
        if record.get("record_type") == "research_task" and record.get("id")
    }
    events = [record for record in records if record.get("record_type") == "task_event"]
    return tasks, events


def latest_experiment_state(
    experiment: dict[str, Any], events: list[dict[str, Any]]
) -> dict[str, Any]:
    value = dict(experiment)
    for event in sorted(
        events,
        key=lambda item: (str(item.get("created_at") or ""), str(item.get("id") or "")),
    ):
        if event.get("experiment_id") != experiment.get("id"):
            continue
        for key in (
            "status",
            "verdict",
            "decision",
            "human_visual_confirmation",
            "user_acknowledgement",
        ):
            if event.get(key) is not None:
                value[key] = event[key]
        value["updated_at"] = event.get("created_at", value.get("updated_at"))
    return value


def latest_task_state(task: dict[str, Any], events: list[dict[str, Any]]) -> dict[str, Any]:
    value = dict(task)
    for event in sorted(
        events,
        key=lambda item: (str(item.get("created_at") or ""), str(item.get("id") or "")),
    ):
        if event.get("task_id") != task.get("id"):
            continue
        for key in (
            "status",
            "result",
            "artifact_ids",
            "insight_ids",
            "resume_condition",
            "merge_into",
        ):
            if event.get(key) is not None:
                value[key] = event[key]
        value["updated_at"] = event.get("created_at", value.get("updated_at"))
    return value


def resolve_experiment_id(root: Path, requested: str | None) -> str:
    state = load_yaml(root / "research" / "project_state.yaml")
    experiment_id = requested or state.get("active_experiment_id")
    if not experiment_id:
        raise SystemExit("No experiment id supplied and project has no active experiment")
    experiments, _ = experiment_records(root)
    if experiment_id not in experiments:
        raise SystemExit(f"Unknown experiment id: {experiment_id}")
    return str(experiment_id)


def git_snapshot(repo: Path) -> dict[str, Any]:
    def run(*args: str) -> tuple[int, str]:
        result = subprocess.run(
            ["git", "-C", str(repo), *args],
            text=True,
            capture_output=True,
            check=False,
        )
        return result.returncode, result.stdout.strip()

    code, commit = run("rev-parse", "HEAD")
    if code:
        raise SystemExit(f"Canonical repo is not a usable Git repository: {repo}")
    _, top_level = run("rev-parse", "--show-toplevel")
    _, branch = run("rev-parse", "--abbrev-ref", "HEAD")
    _, tracked = run("status", "--porcelain", "--untracked-files=no")
    _, worktree = run("status", "--porcelain", "--untracked-files=normal")
    remote = None
    for remote_name in ("origin", "upstream"):
        remote_code, remote_value = run("remote", "get-url", remote_name)
        if not remote_code and remote_value:
            remote = re.sub(r"^(https?://)[^/@]+@", r"\1", remote_value)
            break
    return {
        "repo": top_level or str(repo.resolve()),
        "branch": branch or "unknown",
        "commit": commit,
        "tracked_clean": tracked == "",
        "worktree_clean": worktree == "",
        "untracked_count": sum(1 for line in worktree.splitlines() if line.startswith("??")),
        "remote": remote,
    }


def attribution_fields(
    created_by: str | None = None,
    approved_by: str | None = None,
) -> dict[str, str]:
    """Return optional stable actor metadata without forcing per-command repetition."""
    actor = created_by or os.environ.get("RESEARCH_ACTOR")
    approver = approved_by or os.environ.get("RESEARCH_APPROVER")
    result: dict[str, str] = {}
    if actor:
        result["created_by"] = actor
    if approver:
        result["approved_by"] = approver
    return result


def repository_manifest_path(root: Path, state: dict[str, Any] | None = None) -> Path | None:
    state = state or load_yaml(root / "research" / "project_state.yaml")
    value = state.get("repository_manifest")
    if value:
        path = Path(str(value)).expanduser()
        return path.resolve() if path.is_absolute() else (root / path).resolve()
    default = root / "research" / "repositories.yaml"
    return default.resolve() if default.is_file() else None


def _repository_entries(manifest: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    entries: list[tuple[str, dict[str, Any]]] = []
    if isinstance(manifest.get("repositories"), dict):
        for role, value in manifest["repositories"].items():
            if isinstance(value, dict) and value.get("path"):
                entries.append((str(role), value))
    roles = manifest.get("roles")
    if isinstance(roles, dict):
        for role in ("control", "runtime", "workflow"):
            value = roles.get(role)
            if isinstance(value, dict) and value.get("path"):
                entries.append((role, value))
        third_party = roles.get("third_party")
        if isinstance(third_party, dict):
            for name, value in third_party.items():
                if isinstance(value, dict) and value.get("path"):
                    entries.append((f"third_party/{name}", value))
    third_party = manifest.get("third_party")
    if isinstance(third_party, dict):
        for name, value in third_party.items():
            if isinstance(value, dict) and value.get("path"):
                entries.append((f"third_party/{name}", value))
    deduplicated: dict[str, dict[str, Any]] = {}
    for role, value in entries:
        deduplicated[role] = value
    return list(deduplicated.items())


def repository_snapshots(
    root: Path,
    state: dict[str, Any] | None = None,
) -> dict[str, dict[str, Any]]:
    state = state or load_yaml(root / "research" / "project_state.yaml")
    manifest_path = repository_manifest_path(root, state)
    if not manifest_path:
        return {"canonical": git_snapshot(canonical_repo(root, state))}
    if not manifest_path.is_file():
        raise SystemExit(f"Repository manifest does not exist: {manifest_path}")
    manifest = load_yaml(manifest_path)
    entries = _repository_entries(manifest)
    if not entries:
        raise SystemExit(f"Repository manifest has no Git repository entries: {manifest_path}")
    snapshots: dict[str, dict[str, Any]] = {}
    for role, descriptor in entries:
        declared = Path(str(descriptor["path"])).expanduser()
        path = declared.resolve() if declared.is_absolute() else (root / declared).resolve()
        snapshot = git_snapshot(path)
        expected_commit = str(descriptor.get("commit") or "")
        snapshot.update(
            {
                "role": role,
                "declared_path": str(declared),
                "declared_remote": descriptor.get("remote"),
                "expected_commit": expected_commit or None,
                "commit_matches_manifest": (
                    not expected_commit or snapshot["commit"].startswith(expected_commit)
                ),
                "required_clean": bool(descriptor.get("required_clean", True)),
                "version": descriptor.get("version"),
            }
        )
        snapshots[role] = snapshot
    return snapshots


def primary_repository_snapshot(snapshots: dict[str, dict[str, Any]]) -> dict[str, Any]:
    for role in ("control", "canonical", "runtime"):
        if role in snapshots:
            return snapshots[role]
    return next(iter(snapshots.values()))


def repository_snapshot_issues(
    snapshots: dict[str, dict[str, Any]],
    *,
    require_clean: bool,
) -> list[str]:
    issues: list[str] = []
    for role, snapshot in snapshots.items():
        if not snapshot.get("commit_matches_manifest", True):
            issues.append(
                f"{role} commit drift: expected {snapshot.get('expected_commit')}, "
                f"current {snapshot.get('commit')}"
            )
        if require_clean and snapshot.get("required_clean", True) and not snapshot["tracked_clean"]:
            issues.append(f"{role} has tracked changes: {snapshot['repo']}")
    return issues


def canonical_repo(root: Path, state: dict[str, Any] | None = None) -> Path:
    state = state or load_yaml(root / "research" / "project_state.yaml")
    value = state.get("canonical_repo", {})
    if not isinstance(value, dict) or not value.get("path"):
        raise SystemExit("project_state.yaml lacks canonical_repo.path")
    path = Path(str(value["path"])).expanduser()
    return path.resolve() if path.is_absolute() else (root / path).resolve()


def update_project_state(root: Path, **changes: Any) -> dict[str, Any]:
    path = root / "research" / "project_state.yaml"
    state = load_yaml(path)
    state.update(changes)
    state["updated_at"] = utc_now()
    write_yaml(path, state)
    return state


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def resolve_project_path(root: Path, value: Path) -> Path:
    return value.resolve() if value.is_absolute() else (root / value).resolve()


def configured_path_aliases(root: Path, state: dict[str, Any]) -> list[tuple[Path, Path]]:
    workspace = state.get("workspace", {})
    if not isinstance(workspace, dict):
        return []
    aliases: list[tuple[Path, Path]] = []
    history = workspace.get("historical_roots", [])
    if isinstance(history, list):
        for value in history:
            source = Path(str(value)).expanduser()
            if source.is_absolute():
                pair = (source.resolve(), root.resolve())
                if pair not in aliases:
                    aliases.append(pair)
    values = workspace.get("path_aliases", [])
    if not isinstance(values, list):
        values = []
    for value in values:
        if not isinstance(value, dict) or not value.get("from") or not value.get("to"):
            continue
        source = Path(str(value["from"])).expanduser()
        target = Path(str(value["to"])).expanduser()
        if not source.is_absolute():
            continue
        if not target.is_absolute():
            target = root / target
        pair = (source.resolve(), target.resolve())
        if pair not in aliases:
            aliases.append(pair)
    aliases.sort(key=lambda pair: len(pair[0].parts), reverse=True)
    return aliases


def apply_path_aliases(root: Path, path: Path, state: dict[str, Any]) -> Path:
    current = path.expanduser().resolve()
    aliases = configured_path_aliases(root, state)
    for _ in range(len(aliases) + 1):
        replacement: Path | None = None
        for source, target in aliases:
            try:
                relative = current.relative_to(source)
            except ValueError:
                continue
            replacement = (target / relative).resolve()
            break
        if replacement is None or replacement == current:
            return current
        current = replacement
    raise SystemExit(f"Path alias cycle detected while resolving {path}")


def resolve_recorded_path(root: Path, value: str | Path, state: dict[str, Any]) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = root / path
    if path.exists():
        return path.resolve()
    return apply_path_aliases(root, path, state)
