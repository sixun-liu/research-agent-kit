#!/usr/bin/env python3
"""Update the current primary problem without refreezing stage or baseline provenance."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from research_state_lib import attribution_fields, load_yaml, update_project_state


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--primary-problem", required=True)
    candidate = parser.add_mutually_exclusive_group()
    candidate.add_argument("--active-candidate")
    candidate.add_argument("--clear-active-candidate", action="store_true")
    parser.add_argument("--created-by")
    args = parser.parse_args()

    root = args.root.resolve()
    state_path = root / "research" / "project_state.yaml"
    if not state_path.exists():
        raise SystemExit("Research state is missing; run init_research_state.py first")
    state = load_yaml(state_path)
    if state.get("active_experiment_id"):
        raise SystemExit("Refusing to change project focus while an experiment is active")

    primary_problem = args.primary_problem.strip()
    if not primary_problem:
        raise SystemExit("--primary-problem cannot be empty")
    changes = {"primary_problem": primary_problem}
    if args.active_candidate is not None:
        changes["active_candidate"] = args.active_candidate.strip() or None
    elif args.clear_active_candidate:
        changes["active_candidate"] = None
    attribution = attribution_fields(args.created_by)
    changes["updated_by"] = attribution.get("created_by")

    old = {
        "primary_problem": state.get("primary_problem"),
        "active_candidate": state.get("active_candidate"),
    }
    updated = update_project_state(root, **changes)
    print(
        json.dumps(
            {
                "old": old,
                "new": {
                    "primary_problem": updated.get("primary_problem"),
                    "active_candidate": updated.get("active_candidate"),
                },
                "stage": updated.get("stage"),
                "canonical_baseline": updated.get("canonical_baseline"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
