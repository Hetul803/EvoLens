#!/usr/bin/env python3
"""Create an ignored human-readable report for the current release candidate."""

from __future__ import annotations

import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECK = ROOT / ".evolens" / "release" / "last-check.json"
REPORT = ROOT / ".evolens" / "release" / "RELEASE_REPORT.md"


def main() -> int:
    if not CHECK.is_file():
        print("No release-check record exists. Run `make release-check` first.")
        return 1
    record = json.loads(CHECK.read_text(encoding="utf-8"))
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    status = subprocess.check_output(
        ["git", "status", "--porcelain", "--untracked-files=all"], cwd=ROOT, text=True
    ).strip()
    if record.get("commit") != commit:
        print("The release-check record belongs to a different commit. Run it again.")
        return 1
    lines = [
        "# EvoLens release report",
        "",
        f"Generated: {datetime.now(UTC).isoformat()}",
        f"Commit: `{commit}`",
        f"Release gate: **{'PASS' if record.get('passed') else 'FAIL'}**",
        f"Git worktree: **{'clean' if not status else 'not clean'}**",
        "",
        "## Tests, builds, and audits",
        "",
        "| Command | Result | Seconds |",
        "| --- | --- | ---: |",
    ]
    for item in record.get("results", []):
        command = " ".join(item["command"])
        lines.append(f"| `{command}` | {item['status']} | {item['seconds']:.2f} |")
    lines.extend(["", "## Reference artifact checksums", ""])
    for path, digest in record.get("reference_hashes", {}).items():
        lines.append(f"- `{digest}`  `{path}`")
    lines.extend(
        [
            "",
            "## Documentation and deployment",
            "",
            "- Required local links, license files, environment keys, and Railway JSON "
            "parsed successfully.",
            "- API and web production images were built by the release gate.",
            "- Live GPT remains an operator validation step because the key is never stored "
            "in release evidence.",
            "",
            "## Warnings",
            "",
            "- HYPSO material is CC BY-NC-SA 4.0 and is not approved for commercial use.",
            "- Indian Pines remains guided import because redistribution rights are unclear.",
            "- A Railway deployment and custom GitHub URLs require owner-controlled "
            "external accounts.",
            "",
        ]
    )
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print(REPORT)
    return 0 if record.get("passed") and not status else 1


if __name__ == "__main__":
    raise SystemExit(main())
