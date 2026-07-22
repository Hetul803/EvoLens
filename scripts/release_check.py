#!/usr/bin/env python3
"""Run the reproducible public-release gate and record machine-readable results."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULT_PATH = ROOT / ".evolens" / "release" / "last-check.json"
TEXT_SUFFIXES = {
    "",
    ".css",
    ".dockerignore",
    ".example",
    ".html",
    ".ini",
    ".js",
    ".json",
    ".jsx",
    ".lock",
    ".md",
    ".py",
    ".sh",
    ".toml",
    ".ts",
    ".tsx",
    ".txt",
    ".yaml",
    ".yml",
}
REFERENCE_HASHES = {
    "data/showcases/hypso1-sea-land-cloud-v1.npz": (
        "84a949c2966094312ab34246249947b598ce21d61f17aa0c77236557a58bc2e5"
    ),
    "data/showcases/hypso1-sea-land-cloud-v1.preprocessing.json": (
        "348bfa82fe18456f3bb824a8ef2ffc877f936187a53ffc14640a61959bf71b02"
    ),
    "data/showcases/hypso1-sea-land-cloud-showcase.json": (
        "ea153e6502daee4e4530c7a9e4480ef80fb84c13019c14d729cf6dde5d4d9f89"
    ),
    "data/showcases/ossl-icraf-isric-visnir-v1.npz": (
        "3c85b8a38074a902101110fbbc809f8d0dddd91ddced2166e95bef7d9cadeb8a"
    ),
    "data/showcases/ossl-icraf-isric-visnir-v1.preprocessing.json": (
        "6521ed98370778f998ed7730330f4ef3d26926d525d9b4f968abcd12ef6cb27f"
    ),
    "data/showcases/ossl-icraf-isric-visnir-showcase.json": (
        "e144bab04670a54ff665d25bf583ab7b53fa9e2af0016dc603c4f04bf19090bb"
    ),
}


def tracked_files() -> list[Path]:
    output = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
    return [ROOT / os.fsdecode(item) for item in output.split(b"\0") if item]


def privacy_check() -> list[str]:
    findings: list[str] = []
    secret = re.compile(r"(?:sk-[A-Za-z0-9_-]{20,}|OPENAI_API_KEY[ \t]*=[ \t]*[^\s#]+)")
    private_path = re.compile(r"/(?:Users|home)/[^/\s]+/")
    forbidden_names = re.compile(
        r"(?:^|/)(?:\.env(?:\..+)?|node_modules|\.venv|\.next|[^/]+\.db(?:-wal|-shm)?|"
        r"data/(?:private|raw|processed|cache)/.+|exports/.+)$"
    )
    for path in tracked_files():
        rel = path.relative_to(ROOT).as_posix()
        if rel in {".env.example", "apps/web/.env.example", "data/private/.gitkeep"}:
            pass
        elif forbidden_names.search(rel):
            findings.append(f"forbidden tracked path: {rel}")
        if path.suffix.lower() not in TEXT_SUFFIXES and path.name not in {
            "Dockerfile",
            "Makefile",
            ".dockerignore",
            ".gitignore",
        }:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        if secret.search(text):
            findings.append(f"credential-shaped value: {rel}")
        if private_path.search(text):
            findings.append(f"personal absolute path: {rel}")
        if rel.startswith("apps/web/") and re.search(
            r"\b(?:hackathon|judge|judging|winning demo|acceptance project)\b", text, re.I
        ):
            findings.append(f"competition-facing product language: {rel}")

    for commit in subprocess.check_output(
        ["git", "rev-list", "main"], cwd=ROOT, text=True
    ).splitlines():
        for pattern, label in (
            (r"/(Users|home)/[^/[:space:]]+/", "personal path"),
            (r"sk-[A-Za-z0-9_-]{20,}", "key-shaped secret"),
        ):
            result = subprocess.run(
                ["git", "grep", "-I", "-n", "-E", pattern, commit],
                cwd=ROOT,
                text=True,
                capture_output=True,
                check=False,
            )
            if result.returncode == 0:
                findings.append(f"historical {label} in {commit[:12]}")
    return findings


def documentation_links() -> list[str]:
    findings: list[str] = []
    link_pattern = re.compile(r"(?<!!)\[[^\]]+\]\(([^)]+)\)")
    for path in tracked_files():
        if path.suffix.lower() != ".md":
            continue
        text = path.read_text(encoding="utf-8")
        for target in link_pattern.findall(text):
            target = target.strip().strip("<>").split("#", 1)[0]
            if not target or re.match(r"(?:https?|mailto):", target):
                continue
            candidate = (path.parent / target).resolve()
            if not candidate.exists():
                findings.append(f"dead documentation link: {path.relative_to(ROOT)} -> {target}")
    return findings


def license_and_artifact_check() -> list[str]:
    findings: list[str] = []
    required = [
        "LICENSE",
        "NOTICE",
        "THIRD_PARTY_NOTICES.md",
        "DATA_LICENSES.md",
        "docs/DATA_RIGHTS_AND_ATTRIBUTION.md",
        "data/showcases/HYPSO_LICENSE.txt",
        "data/showcases/OSSL_LICENSE.txt",
    ]
    for name in required:
        if not (ROOT / name).is_file():
            findings.append(f"missing license/notice: {name}")
    if "Apache License" not in (ROOT / "LICENSE").read_text(encoding="utf-8"):
        findings.append("LICENSE is not the Apache-2.0 text")
    for name, expected in REFERENCE_HASHES.items():
        path = ROOT / name
        if not path.is_file():
            findings.append(f"missing reference artifact: {name}")
            continue
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != expected:
            findings.append(f"reference artifact hash mismatch: {name}")
        if path.suffix == ".json" and path.name.endswith("showcase.json"):
            record = json.loads(path.read_text(encoding="utf-8"))
            if record.get("dataset", {}).get("private_data_included") is not False:
                findings.append(f"reference does not explicitly exclude private data: {name}")
            dataset_path = str(record.get("dataset_path", ""))
            if dataset_path.startswith("/"):
                findings.append(f"reference exposes an absolute path: {name}")
    return findings


def run(command: list[str], *, env: dict[str, str] | None = None) -> dict[str, object]:
    started = time.monotonic()
    print("+", " ".join(command), flush=True)
    result = subprocess.run(command, cwd=ROOT, env=env, check=False)
    return {
        "command": command,
        "status": "passed" if result.returncode == 0 else "failed",
        "returncode": result.returncode,
        "seconds": round(time.monotonic() - started, 2),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--privacy-only", action="store_true")
    args = parser.parse_args()
    failures = privacy_check() + license_and_artifact_check()
    if args.privacy_only:
        for finding in failures:
            print("ERROR:", finding)
        if not failures:
            print("Tracked-tree, history, license, and reference privacy checks passed.")
        return int(bool(failures))

    status = subprocess.check_output(
        ["git", "status", "--porcelain", "--untracked-files=all"], cwd=ROOT, text=True
    ).strip()
    if status:
        failures.append("Git worktree is not clean")
    failures.extend(documentation_links())
    required_targets = {
        "install",
        "start",
        "stop",
        "status",
        "test",
        "check",
        "security-check",
        "env-check",
        "release-check",
        "release-package",
    }
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    for target in sorted(required_targets):
        if not re.search(rf"^{re.escape(target)}:", makefile, re.M):
            failures.append(f"README-required Make target is missing: {target}")
    for config in ("deploy/railway/api.railway.json", "deploy/railway/web.railway.json"):
        try:
            json.loads((ROOT / config).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            failures.append(f"invalid Railway configuration {config}: {exc}")
    if failures:
        for finding in failures:
            print("ERROR:", finding)
        return 1

    commands: list[tuple[list[str], dict[str, str] | None]] = [
        (["git", "diff", "--check"], None),
        (
            [
                sys.executable,
                "scripts/env_check.py",
                "--env-file",
                ".env.example",
                "--template",
            ],
            None,
        ),
        ([sys.executable, "scripts/migrate.py", "--check"], None),
        ([sys.executable, "-m", "pytest"], None),
        ([sys.executable, "-m", "ruff", "check", "."], None),
        ([sys.executable, "-m", "ruff", "format", "--check", "."], None),
        ([sys.executable, "-m", "mypy", "packages/evolens_engine/src", "apps/api"], None),
        (["npm", "--prefix", "apps/web", "ci"], None),
        (["npm", "--prefix", "apps/web", "run", "lint"], None),
        (["npm", "--prefix", "apps/web", "run", "typecheck"], None),
        (["npm", "--prefix", "apps/web", "run", "build"], None),
        (["npm", "--prefix", "apps/web", "run", "test:e2e"], None),
        ([sys.executable, "-m", "pip_audit", "-r", "requirements.lock"], None),
        (["npm", "--prefix", "apps/web", "audit", "--audit-level=high"], None),
        (["docker", "compose", "config", "--quiet"], None),
        (
            [
                "docker",
                "build",
                "-f",
                "docker/api.Dockerfile",
                "-t",
                "evolens-api:release",
                ".",
            ],
            None,
        ),
        (
            [
                "docker",
                "build",
                "-f",
                "docker/web.Dockerfile",
                "--build-arg",
                "NEXT_PUBLIC_API_BASE_URL=https://api.example.invalid",
                "--build-arg",
                "NEXT_PUBLIC_DEPLOYMENT_MODE=hosted_reference",
                "-t",
                "evolens-web:release",
                ".",
            ],
            None,
        ),
    ]
    with tempfile.TemporaryDirectory(prefix="evolens-release-data-") as data_dir:
        migration_env = os.environ.copy()
        migration_env.update(
            {
                "EVOLENS_DEPLOYMENT_MODE": "local_full",
                "EVOLENS_DATA_DIR": data_dir,
                "EVOLENS_DATABASE_URL": f"sqlite:///{data_dir}/evolens.db",
            }
        )
        commands[2] = (commands[2][0], migration_env)
        results = [run(command, env=env) for command, env in commands]

    passed = all(item["status"] == "passed" for item in results)
    RESULT_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULT_PATH.write_text(
        json.dumps(
            {
                "schema": "evolens.release-check/v1",
                "commit": subprocess.check_output(
                    ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
                ).strip(),
                "passed": passed,
                "results": results,
                "reference_hashes": REFERENCE_HASHES,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    if not passed:
        print("Release check failed; inspect the first failed command above.")
        return 1
    print("Release check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
