#!/usr/bin/env python3
"""Rotate an oversized hot DEVLOG into a dated archive volume."""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

from research_state_lib import load_yaml, sha256_file, utc_now


def tracked_doc_is_clean(root: Path, path: Path) -> bool:
    relative = path.relative_to(root)
    completed = subprocess.run(
        ["git", "-C", str(root), "status", "--porcelain", "--", str(relative)],
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode:
        raise SystemExit(completed.stderr.strip() or "Unable to inspect DEVLOG Git state")
    return not completed.stdout.strip()


def next_archive_path(archive_dir: Path, date: str) -> Path:
    for part in range(1, 1000):
        candidate = archive_dir / f"DEVLOG.through-{date}.part{part:02d}.md"
        if not candidate.exists():
            return candidate
    raise SystemExit("Unable to allocate a DEVLOG archive volume")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--max-lines", type=int, default=2000)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--created-by", default="codex")
    args = parser.parse_args()

    root = args.root.resolve()
    state_path = root / "research" / "project_state.yaml"
    devlog = root / "DEVLOG.md"
    if not state_path.exists() or not devlog.exists():
        raise SystemExit("project_state.yaml and DEVLOG.md are required")
    if args.max_lines < 1:
        raise SystemExit("--max-lines must be positive")
    state = load_yaml(state_path)
    if state.get("active_experiment_id"):
        raise SystemExit("Refusing to rotate DEVLOG while an experiment is active")
    if not tracked_doc_is_clean(root, devlog):
        raise SystemExit("Refusing to rotate a dirty DEVLOG; commit the current volume first")

    text = devlog.read_text(encoding="utf-8")
    line_count = len(text.splitlines())
    if line_count <= args.max_lines and not args.force:
        print(
            json.dumps(
                {"rotated": False, "lines": line_count, "max_lines": args.max_lines},
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    now = utc_now()
    date = now[:10]
    archive_dir = root / "docs" / "archive" / "devlog"
    archive_dir.mkdir(parents=True, exist_ok=True)
    archive = next_archive_path(archive_dir, date)
    devlog.replace(archive)
    digest = sha256_file(archive)
    relative_archive = archive.relative_to(root).as_posix()
    devlog.write_text(
        "# DEVLOG\n\n"
        f"> Updated: {now}\n"
        f"> Maintainer: {args.created_by}\n"
        "> Source of truth: decision synthesis linked to research IDs\n"
        "> Current volume: `DEVLOG.md`\n"
        f"> Previous volume: `{relative_archive}`\n\n"
        "本文件只追加当前卷的持久决策、协议变化和正式裁决。逐实验机器事实见 "
        "`research/*.jsonl`；旧卷从上方路径或 `docs/archive/devlog/README.md` 进入。\n\n"
        f"## {date}\n\n"
        f"### {now} | workflow | DEVLOG rotation\n\n"
        f"- Actor: {args.created_by}\n"
        f"- Summary: 旧 DEVLOG 共 {line_count} 行，已轮转为 `{relative_archive}`。\n"
        f"- Evidence: sha256 `{digest}`\n"
        "- Next: 当前卷达到行数阈值后再轮转；普通 run 不逐条追加。\n"
        "- Approval: user-confirmed\n",
        encoding="utf-8",
    )

    index = archive_dir / "README.md"
    if not index.exists():
        index.write_text(
            "# DEVLOG Archive\n\n历史卷只读保存；当前热入口始终是项目根目录 `DEVLOG.md`。\n",
            encoding="utf-8",
        )
    with index.open("a", encoding="utf-8") as handle:
        handle.write(
            f"\n- `{archive.name}`：{line_count} 行，轮转于 {now}，sha256 `{digest}`。\n"
        )

    print(
        json.dumps(
            {
                "rotated": True,
                "lines": line_count,
                "archive": str(archive),
                "sha256": digest,
                "new_devlog": str(devlog),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
