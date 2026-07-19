"""Dataset registry and restart-safe acquisition command for EvoLens."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_DIR = ROOT / "datasets" / "manifests"
RAW_ROOT = ROOT / "data" / "raw"
OSSL_BASE = "https://storage.googleapis.com/soilspec4gg-public"
DATAVERSE_FILE = "https://dataverse.no/api/access/datafile/{id}"


def manifests() -> dict[str, dict[str, Any]]:
    values = [json.loads(path.read_text()) for path in sorted(MANIFEST_DIR.glob("*.json"))]
    return {value["id"]: value for value in values}


def checksum(path: Path, algorithm: str) -> str:
    hasher = hashlib.new(algorithm)
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def download(url: str, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    part = destination.with_suffix(destination.suffix + ".part")
    offset = part.stat().st_size if part.exists() else 0
    headers = {"Range": f"bytes={offset}-"} if offset else {}
    with httpx.stream(
        "GET", url, headers=headers, follow_redirects=True, timeout=120.0
    ) as response:
        response.raise_for_status()
        if offset and response.status_code != 206:
            offset = 0
        mode = "ab" if offset and response.status_code == 206 else "wb"
        with part.open(mode) as handle:
            for chunk in response.iter_bytes(1024 * 1024):
                handle.write(chunk)
    part.replace(destination)


def fetch(dataset_id: str) -> None:
    manifest = manifests()[dataset_id]
    if manifest["download_method"] == "guided_user_import":
        raise SystemExit(
            "This adapter is guided-import only because redistribution rights are unclear. "
            "Inspect the manifest and place legally obtained files in data/raw/indian-pines/."
        )
    raw_dir = RAW_ROOT / ("hypso1" if dataset_id.startswith("hypso1") else "ossl")
    for expected in manifest["expected_files"]:
        destination = raw_dir / expected["name"]
        if dataset_id.startswith("hypso1"):
            url = DATAVERSE_FILE.format(id=expected["id"])
            algorithm, wanted = "md5", expected["md5"]
        else:
            url = f"{OSSL_BASE}/{expected['name']}"
            algorithm, wanted = "md5", expected["etag_md5"]
        if destination.exists() and checksum(destination, algorithm) == wanted:
            print(f"verified {destination.relative_to(ROOT)}")
            continue
        print(f"downloading {expected['name']} ({expected.get('bytes', 'unknown')} bytes)")
        download(url, destination)
        actual = checksum(destination, algorithm)
        if actual != wanted:
            destination.unlink(missing_ok=True)
            raise ValueError(f"Checksum mismatch for {expected['name']}: {actual} != {wanted}")
        print(f"verified {destination.relative_to(ROOT)}")


def prepare(dataset_id: str) -> None:
    if dataset_id.startswith("hypso1"):
        from prepare_hypso import prepare as run
    elif dataset_id.startswith("ossl"):
        from prepare_ossl import prepare as run
    elif dataset_id == "indian-pines":
        from prepare_indian_pines import prepare as run
    else:
        raise SystemExit(f"No preparation adapter is registered for {dataset_id}")
    result = run()
    print(json.dumps(result["output"], indent=2))


def reference(dataset_id: str) -> None:
    from build_showcase import build

    print(json.dumps(build(dataset_id), indent=2, allow_nan=False))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("list", "fetch", "prepare", "reference", "showcase"))
    parser.add_argument("--dataset")
    args = parser.parse_args()
    registry = manifests()
    if args.action == "list":
        for item in registry.values():
            print(
                f"{item['id']:<30} {item['task_type']:<14} "
                f"license={item['license_name']:<30} public_reference={item['public_reference']}"
            )
        return
    if not args.dataset or args.dataset not in registry:
        raise SystemExit(f"--dataset must be one of: {', '.join(registry)}")
    if args.action == "fetch":
        fetch(args.dataset)
    elif args.action in {"reference", "showcase"}:
        reference(args.dataset)
    else:
        prepare(args.dataset)


if __name__ == "__main__":
    main()
