#!/usr/bin/env python3
"""Record whether the user knows and accepts or disputes a closed result."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from research_state_lib import (
    TERMINAL_EXPERIMENT_STATUSES,
    VALID_CONFIRMATIONS,
    append_jsonl,
    attribution_fields,
    experiment_records,
    latest_experiment_state,
    next_id,
    resolve_experiment_id,
    utc_now,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--experiment-id")
    parser.add_argument("--status", choices=sorted(VALID_CONFIRMATIONS), required=True)
    parser.add_argument("--note", required=True)
    parser.add_argument("--visual-confirmation", choices=sorted(VALID_CONFIRMATIONS))
    parser.add_argument("--created-by")
    parser.add_argument("--approved-by")
    args = parser.parse_args()

    if not args.note.strip():
        raise SystemExit("--note must not be empty")

    root = args.root.resolve()
    experiment_id = resolve_experiment_id(root, args.experiment_id)
    experiments, events = experiment_records(root)
    experiment = experiments[experiment_id]
    latest = latest_experiment_state(experiment, events)
    if latest.get("status") not in TERMINAL_EXPERIMENT_STATUSES:
        raise SystemExit(f"Experiment is not terminal: {experiment_id}")

    registry = root / "research" / "experiments.jsonl"
    event = {
        "record_type": "experiment_event",
        "schema_version": 2,
        "id": next_id(registry, "EVT"),
        "experiment_id": experiment_id,
        "created_at": utc_now(),
        "event_type": "user_acknowledgement",
        "user_acknowledgement": args.status,
        "note": args.note.strip(),
    }
    if args.visual_confirmation is not None:
        event["human_visual_confirmation"] = args.visual_confirmation
    event.update(attribution_fields(args.created_by, args.approved_by))
    append_jsonl(registry, event)

    card = root / "research" / "cards" / f"{experiment_id}.md"
    if card.exists():
        with card.open("a", encoding="utf-8") as handle:
            handle.write(
                "\n## 用户确认事件\n\n"
                f"- 用户进展确认：`{args.status}`\n"
                f"- 说明：{args.note.strip()}\n"
            )
            if args.visual_confirmation is not None:
                handle.write(f"- 人工看图：`{args.visual_confirmation}`\n")

    print(json.dumps(event, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
